# NexStar+ USB over Wi-Fi helper for the Control Bridge

Connect the Pi to the USB port on the bottom of the powered NexStar+ handset. The standalone program exposes a TCP telescope endpoint for the existing Control Bridge. Both transport modes use the same real motor processors. The adapter verifies the handset with an echo, firmware read and model read each time it opens the serial port.

```text
Control Bridge on a remote computer → Wi-Fi LAN → Pi helper → USB → NexStar+ → mount
Control Bridge on the same Pi       → localhost → Pi helper → USB → NexStar+ → mount
```

## Find the handset and start the adapter

The script runs directly with Python 3.7+ and pySerial 3.4+. On Raspberry Pi OS the dependency is `python3-serial`, and the service user needs access to the serial port (normally the `dialout` group). For an installed desktop package use the `usb` extra and the `cosmos90gt-usb-adapter` entry point.

```sh
python3 nexstar_usb_adapter.py list
python3 nexstar_usb_adapter.py probe
```

`list` enumerates ports without opening them. Automatic probing checks Prolific USB serial candidates. For another chipset or multiple responding handsets, pass `--device /dev/serial/by-id/...` (or a Windows COM port) to probe or serve. Prefer the stable device path printed by `probe`. A session pins the selected device path, model and firmware. Each TCP owner gets a fresh serial handshake.

## Connect a Bridge over Wi-Fi or localhost

Start with a read-only session. Run the **serve** command on the Pi from the Bridge checkout, using one of the examples below. If the helper already runs as a service, configure that instance using the service section below. Only one instance should own the selected handset.

| Where the Control Bridge runs | Serve command on the USB-connected Pi | Telescope host and port in the Bridge |
| --- | --- | --- |
| Another computer on the same trusted Wi-Fi LAN | `python3 nexstar_usb_adapter.py serve --mode direct-aux --bind 192.168.1.209 --port 2001 --read-only` | Pi's Wi-Fi address, port **2001**. Replace the example address in both places with the Pi's current address. |
| On the USB-connected Pi | `python3 nexstar_usb_adapter.py serve --mode direct-aux --bind 127.0.0.1 --port 2001 --read-only` | **127.0.0.1**, port **2001**. |

Before connecting the Bridge, run this on the **Bridge computer** from its checkout. For the same-Pi case substitute `127.0.0.1`. The first query reads the helper's access mode. The second reaches the physical handset.

```sh
python3 nexstar_usb_adapter.py query --host 192.168.1.209 --port 2001 --command '?'
python3 nexstar_usb_adapter.py query --host 192.168.1.209 --port 2001 --command m
```

Expect `HC1 RO` for the read-only helper. On the tested Cosmos, the model query printed hex `15` (decimal 21). When both succeed, connect the Bridge to that same host and port using the matching transport below. Its startup check reads firmware and encoder position from **both** motors. For operational use, disconnect the test client and restart the helper without `--read-only` before connecting the Bridge. To return to the telescope's Wi-Fi module, stop tracking and select its original Bridge profile.

| Adapter mode | Bridge profile transport | Behavior |
| --- | --- | --- |
| `direct-aux` | `direct-aux` (null Bridge) | Checksummed AUX data stream including an adapter identity frame at connection. |
| `legacy-wifly` | `legacy-wifly` | Same motor protocol, plus `*HELLO*` and read-only WiFly command mode (`$$$`, `ver`, `exit`). Configuration writes are rejected. |

The helper accepts TCP connections on the selected interface. A motion-enabled LAN listener is accessible to clients that can reach that port. Port 2001 keeps it separate from the Bridge's usual downstream listener on port 2000. For LAN discovery, scan the helper's port explicitly. For localhost, use a saved profile. The Pi dashboard can still serve its web page over Wi-Fi when its motor link uses localhost.

Use one active telescope route at a time. Selecting the USB profile transfers control to the wired path. Merely starting the adapter leaves the current Bridge route intact. A second connection to the occupied adapter is closed. To query a connected system use the downstream Bridge's available client slot, or use the existing client's AUX stream.

| Symptom | Check |
| --- | --- |
| `probe` lists no confirmed handset | Check mount power, use a USB data cable, and run `list`. If the port appears, try its explicit `--device` path and check the user's serial-port permissions. |
| Local query works but the remote computer cannot connect | Check the helper's reported listening address. For remote access it must bind to the Pi's LAN address. Check the IP, port, and LAN firewall from the Bridge computer. |
| A second client connects and immediately closes | Check whether the Bridge already owns the adapter. Release that connection before a standalone query. |
| Model read succeeds but the Bridge remains unready | Check both motor firmware and encoder replies in Bridge diagnostics. A model reply confirms the handset connection only. |

## Optional Pi user service

From the Bridge checkout on the Pi:

```sh
install -Dm644 nexstar_usb_adapter.py ~/.local/share/nexstar-usb-adapter/nexstar_usb_adapter.py
install -Dm644 packaging/systemd/user/nexstar-usb-adapter.service ~/.config/systemd/user/nexstar-usb-adapter.service
systemctl --user daemon-reload
systemctl --user start nexstar-usb-adapter
```

Use `systemctl --user enable nexstar-usb-adapter` for automatic startup. The default is direct AUX on localhost:2001. To change modes, stop tracking, disconnect the Bridge from this adapter, edit `~/.config/nexstar-usb-adapter.env`, and restart the adapter. Example values follow.

```ini
NEXSTAR_USB_MODE=legacy-wifly
NEXSTAR_USB_BIND=127.0.0.1
NEXSTAR_USB_PORT=2001
# Optional for a read-only session or a specific device:
# NEXSTAR_USB_OPTIONS=--read-only --device /dev/serial/by-id/YOUR-HANDSET
```

Use the matching Bridge transport in its telescope profile. Check the adapter with `journalctl --user -u nexstar-usb-adapter`.

## Supported motor requests

On the data socket each motor request uses normal AUX framing, an axis destination and an opcode. The adapter converts a supported request into a serialized handset `P` transaction. Each reply uses the original requester's return address and data from the physical device.

| Destination | Reads | Writes |
| --- | --- | --- |
| AZ `0x10`, EL `0x11` | `0xFE` motor firmware, `0x01` position, `0x13` slew status, `0x40/41` backlash, `0x47` autoguide rate, `0xFC` GoTo approach | `0x24/25` signed fixed slew (levels 0–9), `0x06/07` signed variable rate (two bytes), `0x02/17` fast/slow finite target (three bytes). |
| Handset `0x0D` | `0xFE` returns the two firmware bytes available through serial `V`. | None. |

Unrecognized AUX requests and unavailable motor reads receive no fabricated reply. On client loss or orderly shutdown, the adapter attempts to stop motion it issued. A failed cleanup Stop is logged and further clients are refused until the operator checks the mount and restarts the adapter. Pulling USB or power can prevent Stop delivery. An acknowledgement alone cannot verify the final physical position.

## HC1 extended commands

HC1 is an adapter-specific namespace carried in the same checksummed AUX stream in either mode. Send to virtual destination **0xE7**, opcode **0x70**. The request payload starts with the case-sensitive NexStar serial command byte and carries its arguments directly. The reply swaps source and destination. Its first payload byte is status: 0 success, 1 unsupported command or invalid arguments, 2 write blocked in read-only mode, 3 downstream device gave no reply. Remaining bytes on success are the handset result, excluding the serial terminator. A serial framing error closes the connection. No arbitrary pass-through or firmware-update tunnel is exposed.

| Request payload | Returned data or operation |
| --- | --- |
| `?` | ASCII `HC1 RO` or `HC1 RW` identifies access mode. |
| `K` + one byte, `V`, `m` | Echo byte, two-byte firmware version, one-byte model ID. |
| `E/e`, `Z/z` | Standard/precise RA–Dec and AZ–ALT coordinate pairs in ASCII. |
| `J`, `L`, `t` | Alignment (binary), GoTo in progress (ASCII), tracking mode (binary). |
| `h`, `w` | Eight-byte handset time/site fields in the Celestron protocol. |
| `T` + one binary byte 0–3 | Set native tracking mode. This changes persistent operating state for the session. |
| `R/r`, `B/b` + coordinate pair | Request a handset GoTo in equatorial or horizontal coordinates. Uppercase uses four hex digits per field, lowercase eight, separated by a comma. |
| `S/s` + coordinate pair | Sync the handset's sky reference to the supplied coordinates. |
| `M` | Cancel handset GoTo. Stop a native manual slew with axis rate zero. |

For example, through an available adapter client slot:

```sh
python3 nexstar_usb_adapter.py query --host 127.0.0.1 --port 2001 --command m
```

For a source address of 0x20 the full model-query frame is `3B 04 20 E7 70 6D 18`. The unsolicited connection identity frame from 0xE7 has an ASCII payload beginning with `HC1 ` and the configured transport name. Normal HC1 replies always start with the numeric status byte. HC1 does not enumerate LCD menus. Additional handset operations can be added when their request, result length and firmware scope are documented. [Official command reference](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf)

## Verified scope

On December 3, 2026 the Pi identified the Prolific USB device as NexStar 5.34, model 21 (Cosmos). Separate read-only runs of the real Bridge and adapter reached both 5.24 motor controllers in each mode. Both runs returned AZ 15362682, EL 2536749 and HC1 model 0x15 through the Bridge. Local regression tests also exercise both Bridge transports. The following hardware session adds encoder-verified motion over USB. [Serial protocol audit](DIAGNOSTIC-COVERAGE.md#full-nexstar-hand-controller-serial-protocol-review)

### Bounded motor tests on the Cosmos mount

On December 4 UTC (December 3 Pacific), the Pi temporarily stopped its optical dashboard and Wi-Fi Bridge for exclusive control through the NexStar+ USB adapter. Each test used the production Bridge in the named transport mode. Native tracking was off. Positive and negative pulses ran on each axis at fixed level 4 and at a variable rate of 100 arcseconds per second. Each Stop was followed by a settling interval and five encoder reads spanning at least one second.

| Hardware check | Direct AUX | Legacy WiFly emulation |
| --- | --- | --- |
| Fixed and variable jog, commanded direction and rate-zero Stop | 8/8 passed | 8/8 passed |
| Disconnect downstream TCP client during positive azimuth motion, reconnect and verify both encoders stationary | Passed | Passed |
| Autonomous slow finite GoTo (0x17), 0.055° outward and return, within 0.006° after settling | 1/4 | 0/4 |

The four jog directions worked at both rate types in each transport. Every post-Stop sample window had zero encoder-count spread on both axes. Both moving-client disconnects stopped without the independent watchdog intervening. These tests left USB connected and the Bridge running throughout the client disconnect.

In the first finite-target sequence, the test sent Stop on entry into a 0.004° band or after three seconds. The follow-up let the motor controller report completion and checked the settled position before sending Stop. All eight follow-up moves reported done, with absolute residuals from 0.003691° to 0.019677°. The sampled status never showed busy. Use fresh, settled encoder readback to evaluate small-target accuracy. The largest residual occurred on a legacy-mode azimuth move. These readings measure motor encoder position. Optical pointing, native tracking during a jog, sky-coordinate GoTo/Sync and physical USB removal during motion need their own tests.

The last return requested the original encoder positions on both axes. The measured final offsets were −0.010664° azimuth and −0.018497° elevation. The Wi-Fi route and dashboard were restored with fresh feedback and optical output off. [Per-trial encoder evidence](evidence/2026-12-04-usb-motion.jsonl)


### What passed in the GoTo repeat

**Hand-controller USB command transport passed the bounded GoTo checks.** The 08:01 UTC repeat used the real Cosmos motors with firmware backlash read back as AZ 13/13 and EL 17/17. All eight slow finite commands reached completion, drove the intended axis in the requested direction and produced settled encoder readings. Both Bridge transports returned both cleanup Stop replies.

**Return and settling accuracy remains a mount investigation.** Three of eight moves settled within 0.006°, compared with one of eight in the earlier run. Every repeat crossed its requested endpoint in the direction of travel. The worst absolute residual was 0.021822° on azimuth. These are encoder observations. Compare the same approaches under controlled gear loading with optical centroid readings to distinguish motor settling from lost motion at the telescope. Firmware compensation, mechanical backlash and final approach are hypotheses. Handset stability during idle operation is a separate test. [Repeat measurements](evidence/2026-12-04-usb-goto-repeat.jsonl)
