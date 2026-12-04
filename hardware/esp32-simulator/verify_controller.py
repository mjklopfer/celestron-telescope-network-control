"""Exercise the network simulator through an isolated instance of the project's Bridge."""
import argparse
import datetime as dt
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bridge_mode import Bridge
from diagnostics import decode_time_site
from verify_simulator import reply


def manage(host, command):
    with socket.create_connection((host, 3000), timeout=3) as sock:
        sock.sendall(command.encode("ascii") + b"\n")
        with sock.makefile("rb") as stream:
            return stream.readline(512).decode("ascii").strip()


def read_clock(sock):
    for _ in range(2):
        date = reply(sock, 0xb2, 3)
        year = int.from_bytes(reply(sock, 0xb2, 4), "big")
        hms = reply(sock, 0xb2, 0x33)
        if date == reply(sock, 0xb2, 3):
            return dt.datetime(year, *date, *hms, tzinfo=dt.timezone.utc)
    raise ValueError("Calendar changed across both reads")


def exercise(host, native, set_utc):
    if not manage(host, "version").startswith("COSMOS-SIM-AMW007-0.3."):
        raise ValueError("Expected the sensor-equipped COSMOS-SIM identity")
    status = manage(host, "sim status")
    if "sham=1 aux_gpio=off" not in status or "site=manual" in status:
        raise ValueError("Requires an isolated simulator with automatic site selection")
    bridge = Bridge(host, bind_host="127.0.0.1", listen_port=0, management_port=0,
                    advertise=False, native_aux=native)
    bridge.start()
    try:
        if not bridge.ready.wait(10):
            raise RuntimeError(f"Bridge startup failed: {bridge.report.get('errors')}")
        with socket.create_connection(("127.0.0.1", bridge.listen_port), timeout=3) as sock:
            for axis, direction in ((0x10, 0x24), (0x11, 0x25)):
                start = int.from_bytes(reply(sock, axis, 1), "big")
                try:
                    reply(sock, axis, direction, bytes([6]))
                    time.sleep(.2)
                finally:
                    reply(sock, axis, 0x24, bytes([0]))
                stop = int.from_bytes(reply(sock, axis, 1), "big")
                delta = ((stop - start + 0x800000) % 0x1000000) - 0x800000
                assert delta > 0 if direction == 0x24 else delta < 0
                time.sleep(.1)
                assert int.from_bytes(reply(sock, axis, 1), "big") == stop
            print("Both virtual encoders moved in the requested direction and held after Stop.")
            targets = {}
            for axis, offset in ((0x10, 10000), (0x11, -12000)):
                position = int.from_bytes(reply(sock, axis, 1), "big")
                targets[axis] = (position + offset) & 0xffffff
                reply(sock, axis, 0x02, targets[axis].to_bytes(3, "big"))
            deadline = time.monotonic() + 3
            for axis, target in targets.items():
                while reply(sock, axis, 0x13) != bytes([255]):
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Virtual GoTo did not finish")
                    time.sleep(.025)
                assert int.from_bytes(reply(sock, axis, 1), "big") == target
            print("Both virtual GoTo targets reached their exact encoder counts.")
            latest = manage(host, "sim status")
            def nav_count(line):
                return int(dict(field.split("=", 1) for field in line.split())["nav_pvt"])
            if nav_count(latest) <= nav_count(status):
                time.sleep(1.5)
                latest = manage(host, "sim status")
            assert nav_count(latest) > nav_count(status) and "gps_fresh=1" in latest
            print("Live receiver", latest)
            linked = reply(sock, 0xb0, 0x37)
            assert linked in (b"\0", b"\1")
            if linked == b"\1":
                for cmd in (1, 2):
                    decode_time_site(cmd, reply(sock, 0xb0, cmd))
                print("Live GNSS coordinate fields decoded.")
            try:
                test_site = (12.5, -45.25)
                encoded = b"".join((round(deg * (1 << 24) / 360) & 0xffffff).to_bytes(3, "big")
                                   for deg in test_site)
                assert reply(sock, 0xee, 1, encoded) == b""
                assert "site=manual" in manage(host, "sim status")
                assert reply(sock, 0xb0, 0x37) == b"\1"
                for cmd, expected in ((1, 12.5), (2, -45.25)):
                    actual, _ = decode_time_site(cmd, reply(sock, 0xb0, cmd))
                    assert abs(actual - expected) < 360 / (1 << 24)
            finally:
                try:
                    assert reply(sock, 0xee, 2) == b""
                finally:
                    assert manage(host, "sim site clear") == "OK site=automatic"
            print("Manual site round-tripped through GPS AUX, automatic source restored.")
            if set_utc:
                utc = dt.datetime.now(dt.timezone.utc)
                for cmd, data in ((0x84, utc.year.to_bytes(2, "big")),
                                  (0x83, bytes([utc.month, utc.day])),
                                  (0xb3, bytes([utc.hour, utc.minute, utc.second]))):
                    assert reply(sock, 0xb2, cmd, data) == b""
            if set_utc or "rtc=valid" in status:
                first = read_clock(sock)
                time.sleep(1.1)
                second = read_clock(sock)
                assert second > first
                if set_utc:
                    assert abs((second - dt.datetime.now(dt.timezone.utc)).total_seconds()) < 3
                assert reply(sock, 0xb0, 0x36) == b"\1"
                print("DS3231 UTC advanced across two reads:", second.isoformat())
    finally:
        bridge.stop()
        bridge.thread.join(8)
        if bridge.thread.is_alive():
            raise RuntimeError("Bridge did not shut down")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("--legacy", action="store_true", help="Use the legacy Bridge relay")
    parser.add_argument("--set-utc", action="store_true", help="Set the physical bench DS3231 to current UTC")
    args = parser.parse_args()
    exercise(args.host, not args.legacy, args.set_utc)
