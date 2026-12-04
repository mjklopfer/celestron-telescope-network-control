# ESP32 sensor communications bench

This standalone sketch runs on the ESP32-WROOM-32 in place of the [mock telescope](../esp32-simulator/README.md). It uses USB serial for diagnostics. The sketch has no network listener or telescope outputs.

| Peripheral | ESP32 connection | What the bench measures |
| --- | --- | --- |
| M100-5883 GNSS | Module TX to GPIO16, module RX from GPIO17, common ground | Valid incoming NMEA or UBX packets. A valid UBX-MON-VER reply exercises the return path through both wires. |
| M100-5883 compass | SDA GPIO21, SCL GPIO22 | QMC5883L at 0x0D or QMC5883P at 0x2C, chip ID and three fresh raw axis values. |
| DS3231 clock | Same SDA and SCL, breakout VCC to 3V3, GND to GND | Calendar registers at 0x68 and oscillator-stop flag. Readings about a second apart should advance. Leave SQW and 32K unconnected. |

Power down before changing wiring. Use the M100 module's labeled supply input. Both I²C lines must idle at 3.3 V on the ESP32 side. Check existing breakout pull-ups before adding more. Check the RTC breakout's battery circuit before fitting a coin cell. A board that charges its backup cell needs a compatible rechargeable battery or a disabled charging circuit.

## Build and run

Use the simulator's [ESP32 Arduino core setup](../esp32-simulator/README.md#source-and-verification). From the repository root, with a backup of the current ESP32 flash:

```sh
arduino-cli lib install "Rtc by Makuna@2.5.0"
arduino-cli compile --fqbn esp32:esp32:esp32 hardware/esp32-sensor-bench/sensor_bench
arduino-cli upload --fqbn esp32:esp32:esp32 --port COM5 hardware/esp32-sensor-bench/sensor_bench
python -m pip install pyserial
python hardware/esp32-sensor-bench/probe.py --port COM5
```

The probe tries HGLRC's documented 115200 baud first and checks other GNSS speeds if it receives no valid frames. It accepts both checksum-valid NMEA sentences and UBX packets at each rate. The final 4800-baud check is a diagnostic for legacy NMEA equipment, outside HGLRC's published 9600–460800 range. Use `--baud 115200` or `--baud 4800` to check a single speed. It reports counters, firmware version and fix status without printing coordinates. GPS messages can be verified indoors without a position fix.

USB commands use 115200 baud and a newline. `STATUS` identifies this firmware, `MAG` requests one fresh sample, and `RTC` reads the clock. `GPS <baud>` sends one read-only version poll, captures up to 8192 bytes over 1.8 seconds, and returns a header, the exact binary payload, and CRLF. Use the Python probe for this command.

An RTC bus error indicates a failed register read. An oscillator-stop flag of 1 means time needs initialization from a known reference even if the displayed seconds advance. This bench preserves the stored calendar and alarm settings. Backup-cell retention needs a separate power-cycle test.

`BUS` counts transitions on the ESP32 GPS RX pin for 1.2 seconds, reads the digital idle levels and polls I²C addresses 0x08–0x77 for acknowledgments. A digital high does not identify the pull-up voltage.

## M100 GNSS protocol coverage and telescope integration

The GPS uses UART2. On December 3, 2026, a checksum-verified MON-VER response identified ROM SPG 5.10 (7b202e), hardware 000A0000 and protocol 34.10. Use the matching [u-blox M10 SPG 5.10 Interface Description](https://content.u-blox.com/sites/default/files/u-blox-M10-SPG-5.10_InterfaceDescription_UBX-21035062.pdf) for its message and configuration-key catalog.

| Function | Receiver interface | Coverage on this board |
| --- | --- | --- |
| Firmware identity | UBX-MON-VER (0x0A/0x04) | Polled and decoded. The host probe prints the software version; protocol version was checked separately. |
| Navigation and UTC | UBX-NAV-PVT (0x01/0x07) | Observed 17 valid frames in one capture. The probe extracts position-fix status. The integrated firmware decodes UTC validity, position and fix quality for setup capture. |
| NMEA output | RMC, VTG, GGA, GSA, GSV and GLL | Observed checksum-valid sentences of all six types. The probe reads fix quality from GGA. |
| Satellite details | NMEA GSV or UBX-NAV-SAT | GSV observed. Per-satellite decoding and a NAV-SAT test remain open. |
| Receiver settings | UBX-CFG-VALGET, VALSET and VALDEL | No bench commands. Begin with readback of UART baud, input/output protocols, navigation rate, enabled messages and GNSS signals. Test changes in RAM and verify readback before offering persistence. |

**Integrated RTC status.** The standalone probe reads the clock. The [integrated controller](../esp32-simulator/README.md) now sets and verifies the DS3231 from fresh GPS UTC and uses the EEPROM at 0x57. Battery-only retention remains open.

**Telescope interface.** The [Bridge architecture plan](../../docs/ARCHITECTURE-PLAN.md) identifies GPS accessory address `0xB0` and model-dependent RTC address `0xB2`. The former can serve valid time/site and the latter has documented CGE date/year/time commands. The Bridge can probe these addresses. The sensor firmware does not yet answer either on AUX. Check which requests the NexStar+ actually sends before enabling an accessory profile. [HBG3 virtual GPS](https://rtr.ca/hbg3/) is a working time/site design reference. [Celestron's protocol manual](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf) documents the CGE RTC.

## QMC5883P compass register coverage

The M100 on this bench answered at 7-bit I²C address `0x2C` with chip ID `0x80`. Consecutive `MAG` requests returned fresh, changing XYZ samples. The table covers the public register map and the extra setup register used in QST's examples. It applies to the P variant. [QST QMC5883P Rev. E, sections 7 and 9](https://www.qstcorp.com/upload/pdf/202512/2C939E5AA0704285BC3BE71132B8629B.pdf)

| Register | Function | Bench coverage |
| --- | --- | --- |
| `0x00` | Chip ID | Read and matched. |
| `0x01–0x06` | X, Y, Z in successive low/high byte pairs | All three signed 16-bit components read on hardware. |
| `0x09` | Bit 0 data ready, bit 1 overflow. Reading clears the flags. | Readiness checked. Overflow is discarded by the current driver. |
| `0x0A` | Bits 1:0 operating mode, 3:2 output rate, 5:4 oversampling, 7:6 downsampling | Each `MAG` writes `0x01` (normal mode, nominal 10 Hz, 8× oversampling, 1× downsampling). Other settings and measured output cadence remain untested. |
| `0x0B` | Bits 1:0 magnetic set/reset mode, 3:2 field range, 6 self-test, 7 software reset | No command or readback for these controls. |
| `0x29` | QST specifies the value `0x06` for axis signs in its setup examples | The bench leaves this register untouched. The examples supply a value without a general bit map. |

The bench reports raw field components. Calibration for mounting orientation and magnetic offsets, and comparison with a known heading, remain separate acceptance steps.

## DS3231 clock register coverage

The DS3231 uses the 7-bit I²C device address `0x68`. Its 19 register addresses run from `0x00` through `0x12`. USB command `RTC` reads the calendar and oscillator-stop flag. [DS3231 datasheet, Timekeeping Registers and Control and Status Registers](https://www.analog.com/media/en/technical-documentation/data-sheets/DS3231.pdf)

| Register | Contents | Bench coverage |
| --- | --- | --- |
| `0x00–0x06` | Seconds, minutes, hours (12/24-hour format), weekday, day of month, month/century, year | Read as a block. The bench prints date and time; the library skips the stored weekday. Successive seconds verified. |
| `0x07–0x0A` | Alarm 1 seconds, minutes, hours, weekday/date; match masks | Driver supports reading and setting Alarm 1. No bench command or hardware test. |
| `0x0B–0x0D` | Alarm 2 minutes, hours, weekday/date; match masks | Driver supports reading and setting Alarm 2. No bench command or hardware test. |
| `0x0E` | Battery oscillator control, battery-backed square wave, forced temperature conversion, square-wave frequency, interrupt/output selection, two alarm enables | Driver has configuration methods. No bench command or output-pin test. |
| `0x0F` | Oscillator-stop flag, 32 kHz enable, conversion busy, Alarm 2 and Alarm 1 flags | Only oscillator-stop is reported and has been observed. `calendar_valid` checks calendar fields separately. |
| `0x10` | Signed oscillator aging trim | Driver can read/write trim. No bench command or frequency calibration. |
| `0x11–0x12` | Signed die temperature, 0.25 °C increments | Driver can read temperature. No bench command or hardware test. |

On the bench the calendar advanced with the oscillator-stop flag set. Before relying on it as telescope time, set UTC from a trusted reference, read it back, and verify time retention across a main-power interruption with the backup cell installed.

## Restore the mock telescope

Keep the full flash backup private because it includes network provisioning. The bench backup directory contains the image, SHA-256 digest, verification log and restore command. After restoring, send `STATUS` at 115200 baud and check for `STATUS simulator=1`.

The sensor bench exercises the physical peripherals independently. Future AUX integration can consume these readings after validating the device, data freshness, GNSS fix and clock validity.

## Initial Windows bench check, December 3, 2026

The ESP32-D0WDQ6 accepted the sensor firmware over the CP210x on COM5 and identified itself on USB. The original 4 MiB flash image matched the device in a separate verification pass before upload. Seven GPS captures from 9600 through 460800 baud, including the factory 115200 setting, returned zero bytes. Three compass attempts found neither supported chip ID. Three RTC attempts returned I²C error 2 (address NACK); the RTC was planned for later installation. These observations leave module power, wiring and signal activity to be checked at the board. The GPIO edge counter and I²C address sweep were added for that follow-up.

After the pull-ups and RTC were installed, the updated bench on COM5 found acknowledgments at 0x57 and 0x68. The DS3231 at 0x68 advanced across successive reads. Its calendar showed January 1, 2000 with the oscillator-stop flag set. The address at 0x57 was not identified. Neither compass address acknowledged. The GPS RX line on GPIO16 stayed high with zero edges over 1.2 seconds, and all seven baud-rate captures returned zero bytes.

On the subsequent successful run GPIO16 counted 30,761 edges in 1.2 seconds. At 115200 baud the receiver delivered 204 checksum-valid NMEA sentences and 18 valid UBX frames in an 8192-byte capture, including a MON-VER reply of `ROM SPG 5.10 (7b202e)`. It reported no satellite fix. A 4800-baud comparison yielded zero valid messages. Switching the ESP32 back to 115200 reproduced the successful result. The compass and RTC also produced fresh samples during both tests. The cause of the earlier UART silence was not isolated.

Sources: [HGLRC M100-5883 manual](https://m.media-amazon.com/images/I/A12CcSOH9fL.pdf), [DS3231 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/DS3231.pdf).
