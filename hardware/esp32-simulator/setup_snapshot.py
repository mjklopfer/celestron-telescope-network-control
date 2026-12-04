"""Read a live GPS sample or save/recall a setup record on the ESP32 sham telescope."""
import argparse
import json
import socket


def request(host, operation="read", max_age=None, zone_byte=None, dst=None):
    if operation not in {"live", "save", "read", "pointing", "zone"}:
        raise ValueError("Expected live, save, read, pointing or zone")
    if operation == "zone":
        if zone_byte is None or zone_byte not in (*range(15), *range(244, 256)) or dst not in (0, 1):
            raise ValueError("Supply an HC zone byte for UTC-12 through UTC+14 and DST 0 or 1")
    elif zone_byte is not None or dst is not None:
        raise ValueError("Zone and DST apply to the zone operation only")
    if max_age is not None and (operation != "read" or not 0 <= max_age <= 0xffffffff):
        raise ValueError("Max age must be unsigned seconds for a read")
    with socket.create_connection((host, 3000), timeout=4) as sock, sock.makefile("rb") as stream:
        sock.sendall(b"version\n")
        if not stream.readline(256).startswith(b"COSMOS-SIM-AMW007-"):
            raise ValueError("Expected COSMOS-SIM firmware")
        if stream.read(2) != b"> ":
            raise ValueError("Missing simulator prompt")
        cmd = "snapshot " + operation
        if operation == "zone":
            hours = zone_byte if zone_byte < 128 else zone_byte - 256
            cmd += f" {hours} {dst}"
        if max_age is not None:
            cmd += f" {max_age}"
        sock.sendall((cmd + "\n").encode("ascii"))
        raw = stream.readline(4096)
        if raw.startswith(b"ERR"):
            raise RuntimeError("This firmware does not support setup snapshots")
        result = json.loads(raw)
        if stream.read(2) != b"> ":
            raise ValueError("Missing response prompt")
        sock.sendall(b"exit\n")
        stream.read(1)  # Wait until the single-client management session is released.
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("operation", choices=("live", "save", "read", "pointing", "zone"))
    parser.add_argument("--zone-byte", type=lambda v: int(v, 0), help="Celestron HC zone byte, e.g. 248 or 0xF8 for Pacific")
    parser.add_argument("--dst", type=int, choices=(0, 1), help="Celestron HC daylight time flag")
    parser.add_argument("--max-age", type=int, help="Maximum acceptable fix age in seconds for a read")
    args = parser.parse_args()
    data = request(args.host, args.operation, args.max_age, args.zone_byte, args.dst)
    print(json.dumps(data, indent=2))
    raise SystemExit(0 if data["status"] == "ok" else 1)
