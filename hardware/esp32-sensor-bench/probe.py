"""Check local USB sensor-bench firmware without printing location or resetting it."""
import argparse
import re
import time
from functools import reduce
from operator import xor

import serial


def gps_summary(data):
    nmea = ubx = 0
    version = fix = None
    for sentence in re.finditer(rb"\$([^$*\r\n]{1,160})\*([0-9A-Fa-f]{2})\r?\n", data):
        body, checksum = sentence.groups()
        if reduce(xor, body, 0) != int(checksum, 16):
            continue
        nmea += 1
        fields = body.split(b",")
        if fields[0].endswith(b"GGA") and len(fields) > 6 and fields[6].isdigit():
            fix = "yes" if int(fields[6]) else "no"
    offset = 0
    while (start := data.find(b"\xb5\x62", offset)) >= 0:
        offset = start + 2
        if start + 8 > len(data):
            break
        end = start + 6 + int.from_bytes(data[start + 4:start + 6], "little")
        if end + 2 > len(data):
            continue
        a = b = 0
        for value in data[start + 2:end]:
            a = (a + value) & 255
            b = (b + a) & 255
        if data[end:end + 2] != bytes((a, b)):
            continue
        ubx += 1
        offset = end + 2
        payload = data[start + 6:end]
        kind = data[start + 2:start + 4]
        if kind == b"\x0a\x04" and len(payload) >= 40:
            version = payload[:30].split(b"\0")[0].decode("ascii", "replace")
        if kind == b"\x01\x07" and len(payload) >= 92:
            fix = "yes" if payload[21] & 1 and payload[20] in (2, 3, 4) else "no"
    return nmea, ubx, version, fix


def request(port, command):
    port.write((command + "\n").encode("ascii"))
    return port.readline().decode("ascii", "replace").strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--baud", type=int, help="only test this GPS baud")
    args = parser.parse_args()
    with serial.Serial(port=None, baudrate=115200, timeout=8) as port:
        port.dtr = port.rts = False
        port.port = args.port
        port.open()
        port.reset_input_buffer()
        identity = request(port, "STATUS")
        if not identity.startswith("SENSOR_BENCH "):
            raise SystemExit("Sensor bench did not identify itself. No sensor commands sent.")
        print(identity)
        print(request(port, "BUS"))
        for rate in ([args.baud] if args.baud else [115200, 38400, 9600, 57600, 19200, 230400, 460800, 4800]):
            header = request(port, f"GPS {rate}")
            match = re.fullmatch(r"GPS bytes=(\d+) baud=(\d+)", header)
            if not match or int(match[1]) > 8192 or int(match[2]) != rate:
                raise SystemExit(f"Unexpected capture header: {header!r}")
            data = port.read(int(match[1]))
            if len(data) != int(match[1]) or port.readline() != b"\r\n":
                raise SystemExit("Incomplete USB capture")
            nmea, ubx, version, fix = gps_summary(data)
            print(f"{header} valid_nmea={nmea} valid_ubx={ubx} "
                  f"version_reply={version or 'none'} satellite_fix={fix or 'unknown'}")
            if nmea or ubx:
                break
        for sample in range(3):
            if sample:
                time.sleep(1.1)
            for command in ("MAG", "RTC"):
                print(request(port, command))


if __name__ == "__main__":
    main()
