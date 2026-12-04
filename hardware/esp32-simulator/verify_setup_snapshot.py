"""Save a qualified real fix, reboot the USB-connected sham unit, then verify EEPROM recall."""
import argparse
import ipaddress
import socket
import time

import serial
from setup_snapshot import request
from verify_simulator import reply


def verify(host, port):
    # Require the USB console and network endpoint to be the same idle simulator.
    dev = serial.Serial(port=None, baudrate=115200, timeout=.4)
    dev.dtr = dev.rts = False
    dev.port = port
    with dev:
        dev.reset_input_buffer()
        dev.write(b"STATUS\n")
        lines = [dev.readline().decode("ascii", "replace").split() for _ in range(6)]
        if not any("simulator=1" in row and f"ip={host}" in row and "clients=0" in row for row in lines):
            raise RuntimeError("Expected the identified idle simulator on both USB and network")
        saved = request(host, "save")
        assert saved["status"] == "ok", saved["status"]
        assert saved["pointing_status"] == "ok"
        pose = request(host, "pointing")
        assert pose["setup_generation"] == saved["generation"]
        assert pose["reference_state"] == "continuous" and pose["encoder_delta_deg"] == [0, 0]
        assert len(pose["saved_compass_xyz"]) == 3
        fix = saved["last_good_fix"]
        assert fix and fix["fix_utc"] == saved["observation"]["fix_utc"], "Need a current qualifying real fix"
        with socket.create_connection((host, 2000), timeout=3) as sock:
            settings = saved["mount"]
            for axis, name in ((0x10, "az"), (0x11, "el")):
                for cmd, key in ((0x40, "backlash_positive"), (0x41, "backlash_negative"), (0xfc, "approach")):
                    assert reply(sock, axis, cmd) == bytes([settings[f"{name}_{key}"]])
            assert bool(reply(sock, 0x10, 0x3b)[0]) == settings["az_cordwrap_enabled"]
            assert int.from_bytes(reply(sock, 0x10, 0x3c), "big") == settings["az_cordwrap_position_counts"]
        dev.write(b"REBOOT\n")
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if b"BOOT COSMOS ESP32 sham telescope" in dev.readline():
                break
        else:
            raise TimeoutError("Did not observe simulator reboot")
        # DHCP can assign a different address after reset. Trust this board's USB console.
        while time.monotonic() < deadline:
            line = dev.readline().decode("ascii", "replace")
            if line.startswith("WIFI_CONNECTED simulator_ip="):
                host = str(ipaddress.IPv4Address(line.split("=", 1)[1].split()[0]))
                break
        else:
            raise TimeoutError("ESP32 did not report a station IP after reboot")
    while time.monotonic() < deadline:
        try:
            after = request(host, "read")
            break
        except OSError:
            time.sleep(.5)
    else:
        raise TimeoutError(f"Simulator did not respond at USB-reported address {host}")
    assert after["status"] == "ok" and after["site_state"] == "recent"
    for key in ("generation", "observation", "last_good_fix", "mount", "saved_utc", "hand_controller_time"):
        assert saved[key] == after[key], f"Mismatch after restart: {key}"
    assert request(host, "read", 0)["site_state"] == "stale"
    restored = request(host, "pointing")
    for key in ("saved_encoder_counts", "saved_compass_xyz", "captured_utc", "setup_generation"):
        assert restored[key] == pose[key]
    assert restored["reference_state"] == "unverified_after_reset_or_rebase"
    assert restored["encoder_delta_deg"] is None and not restored["alignment_verified"]
    print(f"ESP32 {host}: EEPROM generation {after['generation']} survived reboot, fix age {after['fix_age_s']} s,"
          f" {fix['satellites_used']} satellites, hAcc {fix['horizontal_accuracy_mm']} mm,"
          f" pDOP {fix['pdop_x100']/100:.2f}. All simulated mount settings matched AUX reads.")
    print("Separate compass and encoder record survived. Boot invalidated the encoder reference.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("--reboot-port", required=True)
    args = parser.parse_args()
    verify(args.host, args.reboot_port)
