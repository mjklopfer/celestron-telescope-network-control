"""Poll the ESP32 sham GPS through a Bridge data socket and optionally set its DS3231."""
import argparse
import json
import socket

from verify_controller import read_clock
from verify_simulator import reply


def degrees(raw):
    if len(raw) != 3:
        raise ValueError("Expected a 24-bit GPS coordinate")
    return int.from_bytes(raw, "big", signed=True) * (360 / (1 << 24))


def poll(host, port=2000, sync_rtc=False):
    with socket.create_connection((host, port), timeout=4) as sock:
        if reply(sock, 0xee, 0xfe) != b"CSIMGPS1":
            raise ValueError("Expected the sensor-equipped ESP32 sham controller (0.3.2+)")
        versions = {}
        for device, address in (("GPS", 0xb0), ("RTC", 0xb2)):
            version = reply(sock, address, 0xfe)
            if len(version) != 2:
                raise ValueError(f"Invalid emulated {device} version reply")
            versions[device] = f"{version[0]}.{version[1]}"
        source_byte = reply(sock, 0xee, 5)
        source = {0: "unavailable", 1: "gnss", 2: "manual"}[source_byte[0]]
        result = {"emulated_accessory_versions": versions, "current_site_source": source, "current_site": None}
        if reply(sock, 0xb0, 0x37) == b"\x01":
            result["current_site"] = {"latitude_deg": degrees(reply(sock, 0xb0, 1)),
                                      "longitude_deg": degrees(reply(sock, 0xb0, 2))}
        # Each field is polled separately. Report loss/source changes during the read.
        if reply(sock, 0xee, 5) != source_byte:
            result.update(current_site_source="changed_during_read", current_site=None)
        if sync_rtc:
            result["rtc_sync"] = {0: "verified", 1: "no_fresh_gps_utc", 2: "clock_write_failed",
                                  3: "clock_set_in_progress"}[reply(sock, 0xee, 3)[0]]
        cached = reply(sock, 0xee, 4)
        result["cached_site_state"] = {0: "recent", 1: "no_good_fix", 2: "untrusted_age",
                                       3: "stale", 5: "eeprom_error"}[cached[0]]
        if cached[0] == 0:
            if len(cached) != 11:
                raise ValueError("Incomplete cached site")
            result["cached_site"] = {"age_s": int.from_bytes(cached[1:5], "big"),
                                     "latitude_deg": degrees(cached[5:8]),
                                     "longitude_deg": degrees(cached[8:11])}
        try:
            result["rtc_utc"] = read_clock(sock).isoformat()
        except TimeoutError:
            result["rtc_utc"] = None
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="Bridge client-facing IP or ESP32 IP")
    parser.add_argument("--port", type=int, default=2000)
    parser.add_argument("--sync-rtc", action="store_true", help="Set the bench RTC from fresh GPS UTC and verify readback")
    args = parser.parse_args()
    result = poll(args.host, args.port, args.sync_rtc)
    print(json.dumps(result, indent=2))
    raise SystemExit(int(args.sync_rtc and result["rtc_sync"] != "verified"))
