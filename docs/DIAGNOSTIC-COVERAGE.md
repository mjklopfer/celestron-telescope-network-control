# Diagnostic coverage and live verification

The December 3 Pi survey covers every device address in the Bridge's version-query catalog. The November 16 Windows run below covers additional WiFly and motor diagnostics on the installed mount.

## CPWI motor settings through the Pi Bridge, December 7, 2026

CPWI 2.5.9 reached the two firmware 5.24 motor controllers through the Pi 5 Bridge. The following values correlate the Bridge packets with CPWI’s configuration log for the same connection. The Bridge relays these packets and labels them in the communications log. Connect one motor client at a time using the [CPWI handoff](USER-GUIDE.md#connect-cpwi-through-the-pi-bridge).

| Motor opcode | Observed request or reply | Usage on the tested mount |
| --- | --- | --- |
| `0x21` read Custom Rate 9 | AZ returned `08 DF 0C B2` | Two big-endian words in thousandths of a degree per second. CPWI logged configured **2.271°/s** and maximum **3.250°/s**, in that order. |
| `0x23` read enable | AZ returned `01` | CPWI reported Custom Rate 9 enabled. |
| `0x20` write Custom Rate 9 | Both axes received `0A F0`, later `09 C4` | Requested rates of 2.800 and 2.500°/s. Actual motor speed requires measurement. |
| `0x22` write enable | Both axes received `01`, later `00` | Enable and disable respectively. A motor reply of `01` followed both writes. Query `0x23` for the stored enable state. |

CPWI sent backlash, GoTo approach and cordwrap writes alongside the maximum-rate changes. Viewing the log by destination and direction separates a setting value in a request from an acknowledgment in a reply. The azimuth cordwrap boundary write `0x3A 80 00 00` matched CPWI’s log entry for 180°. This session established neither power-cycle retention nor a writable altitude slew-limit endpoint. Altitude limits are a separate setting from cordwrap and Custom Rate 9.

### CPWI check after the handset update

At 17:43 Pacific CPWI discovered the physical WiFly at `192.168.1.231:2000` and reported the mount found. The tail of the laptop capture contains azimuth requests `0xFE`, `0x05`, `0x21`, `0x23` and `0x41`, and an elevation `0xFE` request. These destinations and operations already have mappings. CPWI reported RA/Dec backlash **15/17** on this connection. The earlier **13/17** screenshot records the prior settings.

CPWI’s application log then recorded ten unanswered `0xFE` requests each to the dew heater (`0xBB`), focuser (`0x12`) and GPS (`0xB0`). Each destination/command pair also appears earlier in the same day’s CPWI log. CPWI closed during its StarSense search. The network capture ended during mount identification, so observations about the later accessory searches come from CPWI’s own log. No new AUX endpoint was established by this check.

## December 3 AUX results on the installed mount

Each of the 12 cataloged device addresses received one GET_VER (`0xFE`) request. Three returned a matching payload. The survey also sampled selected settings and positions. [Timestamped session record and raw replies](https://github.com/mjklopfer/telescope-optical-tracking-control/tree/8c1eb5c/docs/evidence/2026-12-03-native-backlash)

| AUX destination | Version reply | Other evidence from this session |
| --- | --- | --- |
| Azimuth motor `0x10` | `05 18` (5.24) | Position, backlash 13/13, autoguide rate and GoTo approach replied. |
| Elevation motor `0x11` | `05 18` (5.24) | Position, backlash 17/17, autoguide rate and GoTo approach replied. |
| NexStar+ hand controller `0x0D` | `05 22 08 11` (5.34.2065 in Bridge formatting) | GET_VER is the only direct read addressed to this device in the probe catalog. This address also originated rate-9 motor requests. Those opcodes were addressed to the motors. |
| GPS `0xB0`, RTC `0xB2` | No reply | Their separate date reads also received no reply. |
| Main board `0x01`, legacy hand controller `0x04`, focuser `0x12`, Wi-Fi `0xB5`, battery `0xB6`, charger `0xB7`, light `0xBF` | No reply | Version only. WiFly network connectivity was independently confirmed. |

“No reply” records a timeout for that destination and command on this configuration. Accessory presence and support on other firmware remain unknown. The physical hand controller's serial API is a separate interface. Hand-controller alignment, site and time functions have no verified direct AUX mapping at `0x0D` in this catalog. Firmware readback verifies stored backlash settings; optical response to finite GoTo and persistence after power cycling still need separate tests.

## NexStar+ USB position, GoTo and Sync coverage

The Pi queried the Cosmos hand controller over its USB serial port at 9600 baud, 8N1 on December 3, 2026 at 19:11 Pacific (03:11 UTC December 4). The echo `Kq` returned `q#`. Alignment query `J` returned bytes `00 23`, meaning unaligned. The following four reads returned correctly formatted replies in the same session.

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

## Full NexStar hand-controller serial protocol review

Reviewed all eight pages of [Celestron's NexStar Communication Protocol](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf) against the December 3, 2026 Cosmos USB sessions. The table covers the command families in that edition. A verified read means the handset returned a reply of the expected format. The unaligned position test above did not verify sky accuracy. The PDF predates the Cosmos entry in the [INDI model table](https://github.com/indilib/indi/blob/master/drivers/telescope/celestrondriver.cpp).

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
| 8 | `P` device firmware query, GoTo cancel `M` | USB pass-through and GoTo cancellation unverified. The AZ and EL firmware replies recorded above came through the Bridge's direct AUX connection. |

**Serial driver requirements from page 8.** Keep one request outstanding and allow up to 3.5 seconds for a handset reply when a downstream device is slow. Validate the expected payload length and the trailing `#`, including for binary replies. A failed `P` transaction may return an extra byte before the terminator. Discard its payload and consume the terminator before issuing another request. A motion test must distinguish canceling a GoTo (`M`) from stopping a manual axis slew (rate zero) and verify that the mount actually stopped. The [standalone USB adapter](NEXSTAR-USB-ADAPTER.md) implements serialized requests and error framing. Both motor firmware reads and encoder reads have since passed through both Bridge modes over USB. Physical jog, Stop and moving-client reconnection were subsequently verified in both modes. Small motor GoTos moved both axes, with residuals recorded in the USB guide. Handset sky-coordinate GoTo and Sync remain open.

## Modes

Normal diagnostics polls the core WiFly, motor, and optional GPS/RTC fields.
**Deep diagnostics** is unchecked by default and requires confirmation each run.
It adds extended WiFly configuration/status/file listings and model-dependent AUX
queries. Extra polling can interrupt controller traffic and takes longer; keep the
mount stationary and other controllers disconnected.

Both modes are destination-whitelisted. Neither performs an arbitrary 256-command
sweep. AUX command numbers have different meanings on different devices.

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

## Dump configuration and versions

In **Diagnostics**, select **Dump configuration & versions**. The app writes a timestamped `report.json` and displays its path. On legacy SkyQLink it requests `ver`, every GET in Microchip’s table 4-17, the current-IP variant `get ip a`, and individually attempts `get adhoc` and `get qsensor`. It records rejected reads and timeouts alongside successful replies, with credential fields redacted. Successful `get everything` output is included in the same report. The dump omits file listings, analog sampling, encoder-motion checks and all writes. [Microchip WiFly Command Reference, table 4-17](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=132)

After leaving WiFly command mode, the app queries firmware for each cataloged AUX address, including the optional StarSense and dew-controller addresses. For the Cosmos motors it reads both directional backlash values, autoguide rate, GoTo approach, Custom Rate 9 configured and maximum speeds, and its enable flag. Azimuth also supplies the model identifier, cordwrap enable state and boundary. GPS and RTC queries report their available time, site and receiver information. Accessories with only a verified version query are listed at that level. AUX has no universal command for enumerating every private device setting. An unanswered query does not establish physical absence. The modern AUX profile skips WiFly ASCII commands.

**Pi 5 hardware result, December 7, 2026.** Through the Pi pass-through the physical RN-171 returned its version and all 16 GET responses, including the full settings dump, legacy ad hoc settings and sensor configuration. Both axes returned their Custom Rate 9 settings. The handset reported its running application 5.36.6210 and both motors reported 5.24. The report contains 35 replies and 27 unanswered optional queries. No movement, configuration write, save or reset was sent. The private Wi-Fi configuration and raw log remain with the operator.

## Audited additions

| Interface | Deep-mode reads |
| --- | --- |
| WiFly | get apmode, broadcast, dns, ftp, everything, ip a; show connection, io, net n; ls |
| Both motors | PEC record-completion status |
| Azimuth only | Index status, cordwrap enabled, cordwrap position |
| Altitude only | Level-completion status |
| GPS | Receiver status bits and hardware identification byte |

The AUX diagnostic catalog includes only the device and command combinations listed here. Additional accessories and firmware variants require their own evidence.

## November 16 COSMOS results

- WiFly RN-171 firmware 2.40-CEL answered all 24 WiFly queries in the expanded run.
- Both motor controllers returned version 5.24 and position/backlash/approach values.
- Azimuth cordwrap reported disabled, position zero.
- PEC completion (both axes), azimuth index, and altitude level completion returned
  raw `01`. The cited reference specifies `00`/`FF`; these are retained as unknown
  encodings, not interpreted as affirmative status.
- Optional GPS/RTC and other cataloged AUX addresses did not return matching replies.
  This does not prove absence or permanently unsupported commands.

## Clock and site provenance

The WiFly clock summary reports set/unset status, reported clock text, uptime,
RTC and raw counters, restart/wake counts, time-server enable/address and raw zone
setting. This device reported **Time NOT SET**, **TimeEna=0**, and **Zone=7**.
With the clock unset, uptime/RTC/RAW values are counters, not valid calendar dates.
WiFly manual section 3.11 explicitly maps Zone=7 to GMT-7 (UTC-07:00); this
does not identify a geographic site or establish a daylight-saving rule. When clock
text and an RTC value are reported without the unset flag, the summary can derive
a labeled UTC date from documented Unix seconds, without assuming clock accuracy. No geographic latitude or
longitude was found in the WiFly settings dump. GPS/RTC reads had no reply.

Host local time/UTC offset/timezone name are recorded separately as host metadata;
they are never substituted for telescope time. No observing-site cache is assumed.
The main-board version read had no reply; no other main-CPU date/site interface has
been established. Missing data means not reported through these interfaces, not
proof that no internal storage exists.

## References and scope

- [Microchip WiFly reference DS50002230B](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf), sections 4.4–4.7; newer than customized 2.40-CEL.
- [NexStar AUX observations](https://paquettefamily.ca/nexstar/NexStar_AUX_Commands_10.pdf), motor/GPS command tables.

Coverage is exhaustive only with respect to the explicitly listed, documented safe
query catalog. It cannot establish every private endpoint or every firmware variant.
Credential fields are redacted; private live captures are not committed.


## Follow-up read-only pass, 2026-11-16

The existing deep catalog completed without an operation error; WiFly identity
and both motor positions were verified. Optional GPS/compass and RTC queries
again had no matching replies. No newly verified endpoint was added. A missing
reply cannot establish physical absence or prove that private commands do not
exist. The wider documentation audit is not a claim of exhaustive firmware coverage.

Unlike the earlier unset-clock snapshot, this pass reported a calendar RTC value,
startup synchronization enabled, and a configured time server. A subsequent
read-only time-dialog backend check reported WiFly approximately 1.6 seconds ahead
of the computer using UTC Unix seconds, with no setting write, sync request or
motion command. This verifies reading/comparison, not the mechanism that set the
clock. The device's displayed zone and the PC's local zone differed; UTC comparison
avoids treating that display difference as a clock error.

SkySafari's [vendor setup guide](https://support.simulationcurriculum.com/hc/en-us/articles/115015943188-Scope-Setup-Help)
says time/location are always sent for Celestron Wi-Fi. Destination, packet format,
COSMOS behavior and whether this modifies the RN-171 clock remain to be observed.
Existing bridge logs capture checksummed AUX frames in both directions, not all
non-AUX bytes. Do not infer absence of a transfer from absent AUX records alone.
