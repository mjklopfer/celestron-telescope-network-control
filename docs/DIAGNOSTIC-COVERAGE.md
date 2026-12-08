# Telescope and WiFly diagnostics

Open **Diagnostics** in Celestron Telescope Network Control. Use a normal read to check the connection, a deep read to investigate a specific device, or a configuration dump to save settings and firmware versions. The selected connection profile determines which devices the app can query.

<a id="modes"></a>

## Desktop Diagnostics tab: normal and deep reads

**Run read-only diagnostics** checks the core WiFly settings, both mount motors and optional GPS/RTC fields. On a modern AUX profile, the app skips the legacy WiFly ASCII commands.

**Deep Diagnostics Read** adds the WiFly settings and AUX status queries listed below. It is off by default and asks for confirmation each run. Run it with the mount stationary and other control clients disconnected because the extra queries occupy the link. Both modes use a catalog of commands specific to each destination. An AUX opcode can have a different meaning on another device.

## WiFly output commands available in the desktop app

Select the legacy SkyQLink profile and open **Diagnostics**. **Run read-only diagnostics** issues the 14 normal commands below. Select **Deep Diagnostics Read** before running to include 10 more, for 24 total. Each WiFly row shows the command and its reply, rejection or error. A recorded test on RN-171 firmware 2.40-CEL received replies to all 24. [Microchip WiFly Command Reference Manual DS50002230B, chapter 4](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=77)

| Available in | What it reads | Commands sent |
| --- | --- | --- |
| Normal | Firmware and network configuration | `ver`, `get mac`, `get wlan`, `get ip`, `get uart`, `get com`, `get sys`, `get option` |
| Normal | Link status, signal and traffic | `show net`, `show rssi`, `show stats` |
| Normal | Time configuration and adapter clock output | `get time`, `show time`, `show t t` |
| Deep additions | Additional configuration and current IP | `get apmode`, `get broadcast`, `get dns`, `get ftp`, `get everything`, `get ip a` |
| Deep additions | Socket state, GPIO levels, associated access-point MAC and file list | `show connection`, `show io`, `show net n`, `ls` |

Microchip’s status table lists `show q` for analog sampling. The app omits it because the sensor wiring and sampling behavior on this adapter are unverified. The suggested `show battery` command is absent from both the app catalog and the manual’s status table. The configuration dump below also attempts legacy and optional GET groups. A settings dump proves only the fields actually returned. [Microchip status commands, table 4-18](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=135)

**Other command groups.** Provisioning applies selected network settings and saves them after readback. Time synchronization and adapter restart are separate controls. An ordinary diagnostic run avoids network actions (join, leave, scan, open, close, ping and lookup), configuration or file writes, and firmware operations. CFM sends immediate UART-speed changes through its dedicated pass-through. [Physical SkyQLink command-mode behavior](engineering/CFM-WIFLY-AUX-PROGRAMMING.md#rn-171-command-mode-coverage)

### Additional device reads in Deep Diagnostics

| Interface | Deep-mode reads |
| --- | --- |
| Both motors | PEC record-completion status |
| Azimuth only | Index status, cordwrap enabled, cordwrap position |
| Altitude only | Level-completion status |
| GPS | Receiver status bits and hardware identification byte |

The AUX diagnostic catalog includes only the device and command combinations listed here. Additional accessories and firmware variants require their own evidence.

On the COSMOS 90GT, both PEC reads, the azimuth index read and the altitude level read returned raw `01`. The AUX reference describes `00` and `FF`; the app retains `01` as an unknown value.

## Dump configuration and versions

In **Diagnostics**, select **Dump configuration & versions**. The app writes a timestamped `report.json` and displays its path. On legacy SkyQLink it requests `ver`, every GET in Microchip’s table 4-17, the current-IP variant `get ip a`, and individually attempts `get adhoc` and `get qsensor`. It records rejected reads and timeouts alongside successful replies, with credential fields redacted. Successful `get everything` output is included in the same report. The dump omits file listings, analog sampling, encoder-motion checks and all writes. [Microchip WiFly Command Reference, table 4-17](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=132)

After leaving WiFly command mode, the app queries firmware for each cataloged AUX address, including the optional StarSense and dew-controller addresses. For the Cosmos motors it reads both directional backlash values, autoguide rate, GoTo approach, Custom Rate 9 configured and maximum speeds, and its enable flag. Azimuth also supplies the model identifier, cordwrap enable state and boundary. GPS and RTC queries report their available time, site and receiver information. Accessories with only a verified version query are listed at that level. AUX has no universal command for enumerating every private device setting. An unanswered query does not establish physical absence. The modern AUX profile skips WiFly ASCII commands.

**Example report from the COSMOS 90GT.** The Pi 5 pass-through returned 35 replies, including the physical RN-171 version, all 16 WiFly GET responses, Custom Rate 9 settings for both axes, NexStar+ application 5.36.6210 and motor firmware 5.24 on each axis. The report lists the 27 unanswered optional queries individually. Generating it leaves the mount stationary and its configuration unchanged.

<a id="december-3-aux-results-on-the-installed-mount"></a>

## Reading the AUX device inventory

The table shows the original 12-address COSMOS 90GT survey. The current dump also checks StarSense and dew-controller addresses. Use the destination and opcode together when interpreting a reply. [Survey and raw replies](https://github.com/mjklopfer/telescope-optical-tracking-control/tree/8c1eb5c/docs/evidence/2026-12-03-native-backlash)

| AUX destination | Version reply | Additional reads on the COSMOS 90GT |
| --- | --- | --- |
| Azimuth motor `0x10` | `05 18` (5.24) | Position, backlash 13/13, autoguide rate and GoTo approach replied. |
| Elevation motor `0x11` | `05 18` (5.24) | Position, backlash 17/17, autoguide rate and GoTo approach replied. |
| NexStar+ hand controller `0x0D` | `05 22 08 11` (5.34.2065 in Bridge formatting) | GET_VER is the only direct read addressed to this device in the probe catalog. This address also originated rate-9 motor requests. Those opcodes were addressed to the motors. |
| GPS `0xB0`, RTC `0xB2` | No reply | Their separate date reads also received no reply. |
| Main board `0x01`, legacy hand controller `0x04`, focuser `0x12`, Wi-Fi `0xB5`, battery `0xB6`, charger `0xB7`, light `0xBF` | No reply | Version only. WiFly network connectivity was independently confirmed. |

“No reply” records a timeout for that destination and command on this configuration. Accessory presence and support on other firmware remain unknown. The physical hand controller's serial API is a separate interface. Hand-controller alignment, site and time functions have no verified direct AUX mapping at `0x0D` in this catalog. Firmware readback verifies stored backlash settings; optical response to finite GoTo and persistence after power cycling still need separate tests.

<a id="cpwi-motor-settings-through-the-pi-bridge-december-7-2026"></a>

## CPWI motor settings through the Pi Bridge

For CPWI control through the Pi, release the dashboard’s motor connection and leave the Bridge running. Windows CPWI 2.5.9 identified both COSMOS 90GT motor controllers through this route. Use the communications log to see which axis received a setting, which bytes CPWI wrote and what the controller returned. [CPWI connection and dashboard handoff](USER-GUIDE.md#connect-cpwi-through-the-pi-bridge)

| Motor opcode | Observed request or reply | Usage on the tested mount |
| --- | --- | --- |
| `0x21` read Custom Rate 9 | AZ returned `08 DF 0C B2` | Two big-endian words in thousandths of a degree per second. CPWI logged configured **2.271°/s** and maximum **3.250°/s**, in that order. |
| `0x23` read enable | AZ returned `01` | CPWI reported Custom Rate 9 enabled. |
| `0x20` write Custom Rate 9 | Both axes received `0A F0`, later `09 C4` | Requested rates of 2.800 and 2.500°/s. Actual motor speed requires measurement. |
| `0x22` write enable | Both axes received `01`, later `00` | Enable and disable respectively. A motor reply of `01` followed both writes. Query `0x23` for the stored enable state. |

CPWI sent backlash, GoTo approach and cordwrap writes alongside the maximum-rate changes. Viewing the log by destination and direction separates a setting value in a request from an acknowledgment in a reply. The azimuth cordwrap boundary write `0x3A 80 00 00` matched CPWI’s log entry for 180°. This session established neither power-cycle retention nor a writable altitude slew-limit endpoint. Altitude limits are a separate setting from cordwrap and Custom Rate 9.

**Recognizing discovery traffic.** CPWI queried AZ with `0xFE`, `0x05`, `0x21`, `0x23` and `0x41`, and EL with `0xFE`. The application also reported the mount found on the physical WiFly. Its accessory search retried version queries to the dew heater (`0xBB`), focuser (`0x12`) and GPS (`0xB0`) ten times each without an answer. CPWI’s application log recorded those retries. The network capture covers mount identification only; StarSense discovery was incomplete. Backlash values are configurable: CPWI displayed RA/Dec 13/17 in one configuration and 15/17 in another.

## Reading WiFly time, timezone and observing-site fields

The legacy SkyQLink profile reads the RN-171 adapter’s own clock. Use `get time` for its time-server settings and zone, and `show time` or `show t t` for the clock and counters. The diagnostics report records the computer’s local time, UTC offset and timezone separately.

| WiFly output | How to interpret it |
| --- | --- |
| `Zone=7` | The adapter displays local time seven hours behind UTC. For example, 18:00 UTC displays as 11:00. This setting alone gives neither an observing location nor a daylight-saving rule. |
| `Time NOT SET` | The adapter has no established calendar time. Uptime measures seconds since power-on. The RTC and raw counter can advance even while the date is unknown. |
| `TimeEna=0` | Automatic time synchronization is disabled. A configured server address alone does not show that the clock has synchronized. |
| Calendar time and RTC value present | The app can convert RTC seconds since the Unix epoch to UTC and compare against the computer in UTC. One read-only comparison put the WiFly about 1.6 seconds ahead with startup synchronization enabled. The comparison itself leaves both clocks unchanged. |
| `RAW`, restart and wake counts | `RAW` is the adapter’s 32,768 Hz clock counter. Restart and wake counts describe the adapter’s operation. |

Microchip documents the zone encoding, clock output and counter units in the [WiFly Command Reference Manual DS50002230B, §3.11 “Using the Real-Time Clock Function,” p. 61](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=61).

**Where to look for site coordinates.** The tested WiFly settings dump supplied no latitude or longitude. The optional AUX GPS and RTC did not respond on that setup, and the main board did not answer its version query. Handset time/site, a GPS accessory and the host computer are separate sources. SkySafari documents sending time and location for Celestron Wi-Fi, but the destination and any effect on the RN-171 clock remain unverified. The Bridge AUX log decodes checksummed AUX frames and does not capture every non-AUX byte. [SkySafari scope setup](https://support.simulationcurriculum.com/hc/en-us/articles/115015943188-Scope-Setup-Help)

## NexStar+ USB position, GoTo and Sync coverage

Connect to the handset’s USB serial port at 9600 baud, 8N1. To verify the connection, send `Kq` and check for `q#`. Then read alignment with `J`; binary `00` followed by `23` (the `#` terminator) means unaligned. These are example position replies from the COSMOS handset in that state.

| Read | Coordinate pair | Actual USB reply |
| --- | --- | --- |
| `E` | Standard RA/Dec | `8000,0000#` |
| `e` | Precise RA/Dec | `80000000,00000000#` |
| `Z` | Standard azimuth/altitude | `EA6A,26B5#` |
| `z` | Precise azimuth/altitude | `EA6A7A00,26B52D00#` |

Both standard reads match the upper 16 bits of the corresponding precise fields. With the handset unaligned, azimuth/altitude is relative to power-on and the RA/Dec reply does not establish sky pointing. For a four-digit field, multiply the unsigned hex value by 360/2^16 to get degrees. For an eight-digit field, scale the full value by 360/2^32. Its upper 24 bits are significant.

| Documented operation | Standard | Precise | Cosmos USB hardware test |
| --- | --- | --- | --- |
| GoTo RA/Dec | `R` | `r` | Pending. Requires handset alignment. |
| GoTo azimuth/altitude | `B` | `b` | Pending. Verify final position independently of command acknowledgement. |
| Sync to a centered reference star | `S` | `s` | Pending. Changes the handset's pointing reference. |

The uppercase and lowercase commands have different field widths. GoTo and Sync accept comma-separated hexadecimal fields and return `#`. This record covers the handset serial interface; hardware tests through Wi-Fi/AUX are recorded separately above. [Celestron NexStar Communication Protocol, pp. 1–2](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf)

<a id="full-nexstar-hand-controller-serial-protocol-review"></a>

## NexStar+ USB serial commands and hardware support

Page numbers in the table refer to Celestron’s [NexStar Communication Protocol](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf). A verified read returned the expected format. The [INDI model table](https://github.com/indilib/indi/blob/master/drivers/telescope/celestrondriver.cpp) also identifies the Cosmos model, which postdates the Celestron PDF.

| PDF pages | Commands reviewed | Evidence on this USB connection |
| --- | --- | --- |
| 1 | Position `E/e`, `Z/z` | All four replied. Raw capture above. |
| 1–2 | GoTo `R/r`, `B/b` and Sync `S/s` | Pending hardware verification. |
| 2 | Native tracking mode `t/T` | Read `t` returned Off. The setter `T` is untested. |
| 2–4 | `P` fixed- and variable-rate slews, both signs on both axes | All eight forms and their rate-zero Stops passed on both Bridge transports with native tracking off. [USB motion tests](NEXSTAR-USB-ADAPTER.md#bounded-motor-tests-on-the-cosmos-mount) |
| 4–5 | Handset site `w/W` and local time `h/H` | Reads and writes unverified over USB. Their source is the handset's stored state. |
| 5–6 | `P` GPS link status, latitude, longitude, date, year and UTC time | USB accessory replies unverified. The earlier direct AUX survey timed out on GPS version and date. |
| 6–7 | `P` RTC date, year and time, each with read and write forms | Celestron specifies the CGE clock for this family. Applicability to Cosmos is unestablished. |
| 7–8 | Handset firmware `V`, model `m`, echo `K`, alignment `J`, GoTo status `L` | All five replied. Observed firmware 5.34 and model 21 (Cosmos). `J` returned binary zero. `L` returned ASCII `0`. |
| 8 | `P` device firmware query, GoTo cancel `M` | Both motor firmware reads passed through the USB adapter in both Bridge modes. Handset GoTo cancellation with `M` remains unverified. |

### Handset USB driver timing and reply framing

Celestron gives the timeout and pass-through error rules in [NexStar Communication Protocol, “Developer Notes,” page 8](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf#page=8). Keep one request outstanding and allow up to 3.5 seconds for a handset reply when a downstream device is slow. Validate the expected payload length and the trailing `#`, including for binary replies. A failed `P` transaction may return an extra byte before the terminator. Discard its payload and consume the terminator before issuing another request. A motion test must distinguish canceling a GoTo (`M`) from stopping a manual axis slew (rate zero) and verify that the mount actually stopped. The [standalone USB adapter](NEXSTAR-USB-ADAPTER.md) implements serialized requests and error framing. Both motor firmware reads and encoder reads have since passed through both Bridge modes over USB. Physical jog, Stop and moving-client reconnection were subsequently verified in both modes. Small motor GoTos moved both axes, with residuals recorded in the USB guide. Handset sky-coordinate GoTo and Sync remain open.

## References and scope

- [Microchip WiFly reference DS50002230B](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf), sections 4.4–4.7; newer than customized 2.40-CEL.
- [NexStar AUX observations](https://paquettefamily.ca/nexstar/NexStar_AUX_Commands_10.pdf), motor/GPS command tables.

Coverage is exhaustive only with respect to the explicitly listed, documented safe
query catalog. It cannot establish every private endpoint or every firmware variant.
Credential fields are redacted; private live captures are not committed.

The [hardware validation notes](VALIDATION.md) and [archived session detail](https://github.com/mjklopfer/celestron-telescope-network-control/blob/827d1af/docs/DIAGNOSTIC-COVERAGE.md) preserve the test conditions and chronology.
