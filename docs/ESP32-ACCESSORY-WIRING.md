# ESP32 Wi-Fi controller with AUX GPS and RTC

The [ESP32 bench firmware](../hardware/esp32-simulator/README.md#connect-the-bridge-to-the-bench) combines Wi-Fi, simulated mount motion, M100 site data and DS3231 UTC. The next hardware stage connects the ESP32-WROOM-32 to the mount and answers accessory polls on the physical AUX bus. The circuit and UART1 assignment below await electrical and hand-controller validation.

![Accessory-side AUX signals, buffer and ESP32 GPIO assignments](esp32-aux-interface.svg)

## Six-pin cable

Use a six-contact 6P6C plug and a numbered breakout. Pin numbers follow Mark Lord’s plug photograph: gold contacts up and facing the viewer, 1 through 6 from left to right in that view. A socket or solder-side drawing can be mirrored. With power off, continuity-check the cable from the plug to each named board net. The wire colors vary. [Author’s connector photograph and pin assignments](https://www.cloudynights.com/forums/topic/743750-homebrew-wifibluetooth-accessory-for-aux-bus/page/14/)

| Plug contact | Accessory-side function | USB bench connection |
|---|---|---|
| 1 | Unused by this interface | Open |
| 2 | Accessory RX from AUX | U1 pin 9 |
| 3 | Mount supply, nominal +12 V | Leave isolated. A future mount-powered assembly can feed a protected 12 V to 5 V buck here. Use power-path isolation before combining USB and external supply. |
| 4 | Accessory TX onto AUX | 470 Ω in series from U1 pin 3 |
| 5 | Ground | Common with ESP32, U1 and sensors |
| 6 | Active-low BUSY | U1 pin 12 senses it. U1 pin 6 pulls it low through its own 470 Ω resistor. |

## Buffer wiring for the WROOM bench unit

Adapted from [Mark Lord’s HBG3 schematic](https://rtr.ca/hbg3/HBG3-Schematic.png). Use U1 = SN74HCT125N, DIP-14, powered from a regulated 5 V rail. Connect pin 14 to +5 V and pin 7 to ground. Fit 100 nF ceramic between pins 14 and 7 near the IC. Keep the interface powered while connected to an active mount; power down for cable changes. [TI SN74HCT125 pinout and electrical limits](https://www.ti.com/product/SN74HCT125)

| Path | Connections |
|---|---|
| UART transmit | ESP GPIO25 (UART1 TX) → U1 pin 2. U1 pin 3 → 470 Ω → AUX 4. |
| Arbitration and TX enable | ESP GPIO32 → U1 pins 1, 4 **and** 5. Add 10 kΩ from this net to **3V3** for a defined released state at reset. High disables both output gates. Low enables TX and makes gate 2 drive BUSY low. |
| BUSY drive | U1 pin 6 → 470 Ω → AUX 6. Released BUSY is high impedance on the drive path. |
| UART receive | AUX 2 → U1 pin 9 with 1 MΩ to +5 V. U1 pin 10 → ground. U1 pin 8 → 5.1 kΩ → GPIO26 (UART1 RX), with 10 kΩ from GPIO26 to ground. |
| BUSY sense | AUX 6 → U1 pin 12 with 100 kΩ to +5 V. U1 pin 13 → ground. U1 pin 11 → 5.1 kΩ → GPIO35, with 10 kΩ from GPIO35 to ground. |

HBG3 shows 5 kΩ over 10 kΩ on each receive divider; 5.1 kΩ over 10 kΩ gives about 3.31 V at a 5.0 V buffer output. The GPIO assignments and GPIO32 reset pull-up are adaptations for this board. Use USB UART0 for the console, UART2 GPIO16/17 for GNSS, and SDA GPIO21/SCL GPIO22 for the QMC5883P and DS3231. The [sensor bench](../hardware/esp32-sensor-bench/README.md) records the hardware checks.

## Wi-Fi and AUX behavior

| Destination of a request | Proposed response |
|---|---|
| Real mount controller | Forward the Wi-Fi client's AUX request through UART1. Relay the matching real reply. Disable the mock motor responders in this mode. |
| GPS accessory 0xB0 | Answer polls for site coordinates and UTC from a timestamped GNSS/clock snapshot. Report position fix, time validity and satellite status independently. |
| RTC accessory 0xB2 | Answer model-supported UTC time, month/day and year polls from the DS3231 once initialized. The Bridge recognizes reads 0x33, 0x03 and 0x04 respectively. Verify the actual NexStar+ query sequence. |

Use one outbound AUX queue for all three roles. Check BUSY, claim it, transmit at 19200 baud with the validated mount framing, wait for the UART’s last stop bit and release. Check the bus echo and back off on contention. Route Wi-Fi polls for an emulated accessory locally, and physical AUX polls back to the requesting device. Suppress transmit echoes and duplicate replies. Check for other GPS/RTC responders before enabling an emulated address. The Bridge’s modern direct-TCP profile is a candidate Wi-Fi client; legacy WiFly management compatibility is a separate profile.

Cache coherent date/time and position samples before servicing polls. Discipline the RTC only from valid UTC, retain synchronization age, and keep old coordinates marked stale after fix loss. Test UTC midnight rollover across the separate date/year/time polls. [Celestron GPS and CGE RTC protocol](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf)

## First power-up

With the mount disconnected, check reset leaves U1 pins 1 and 4 high. Supply the interface from bench USB, confirm the receive-divider high levels at the ESP32, and scope TX/BUSY assertion and release on a test load. For the first mount connection, verify polarity from AUX 3 to AUX 5 and capture traffic receive-only with the output gates disabled. Then enable one emulated address at a time and verify actual time/site reads on the hand controller before enabling Wi-Fi motor forwarding.
