# HBG3 v9.20 engineering review

Reviewed December 3, 2026 for an ESP32-WROOM Wi-Fi controller with a physical M100 GNSS receiver, QMC5883P compass and DS3231 RTC. The question is which HBG3 behaviors to learn from before attaching our accessory to a real AUX port.

## Evidence and scope

The author's main sketch identifies itself as v9.20, dated November 29, 2026. The local snapshot has 14,877 lines, 520,359 bytes and SHA-256 `1ca8af7cdf14314cf4f164c931f66873d20e118c49f5a74760304fcbd6f4e7f4`. Line numbers below refer to that snapshot; the upstream URL changes with releases. A local structural pass indexed declarations across every region of the file, followed by targeted checks of call sites, dispatch cases, register/device identifiers and the matching release history. This is a structural and design review; individual statements, alternate build configurations, dependencies, app source, and runtime behavior have not all been audited. The upstream header restricts source uploads to GitHub and AI engines. This report contains original findings, with no upstream source attached. [Author's project and sketch download](https://rtr.ca/hbg3/) · [Author's release history](https://rtr.ca/hbg3/history.html)

## Findings for our controller

| Finding | Evidence | What to do in our build |
|---|---|---|
| A named opcode can exist solely for decoding traces. | The reviewed GPS dispatcher (3503–3624) handles coordinates, time, date, year, validity, link, satellite info, receiver status and version queries. The named compass opcode occurs in the definitions and decoder list only. RTC address 0xB2 is named, but the review found no dedicated RTC dispatcher or DS3231 support. | Treat our compass and standalone RTC as separate implementations. Capture what the NexStar+ actually polls. Verify response payloads and no-fix behavior before claiming compatibility. |
| GPS address ownership depends on where the client sits. | A Wi-Fi request can be intercepted inside the adapter. A physical hand controller on a common bus can get replies from two GPS devices. HBG3's two-port relay provides an isolation option that a one-port board lacks. [Author's GPS conflict explanation](https://rtr.ca/hbg3/gps_conflict.html) | Provide an independent GPS responder enable. Leave physical GNSS acquisition available with the responder disabled. On a bus with an existing GPS, leave our responder disabled or explicitly isolate the branches. A quiet passive listen alone cannot establish absence. Apply the same ownership principle to a proposed RTC. |
| Wi-Fi inactivity, motor reply age and motion authority are different states. | Version 9.20 removed its Wi-Fi data-port idle timeout in favor of TCP disconnect detection. The management status path also includes a routing-table view (14053–14099). [Release history](https://rtr.ca/hbg3/history.html) | Keep the live socket warm through idle periods. Independently retain the configured upstream keep-alive, timestamp replies per motor, and expire motion authority. Test idle TCP with healthy encoders, live TCP with a silent mount, and a lost client during movement separately. |
| A request can be accepted locally without ever reaching the mount. | The emulated-reply dispatcher (11225–11263) routes responses across several transports. The receive path (11566–11606), bus claim (11762–11792), and TX dispatch (11818–11850) have distinct steps. Release 9.4 corrected traces for unsent packets; release 6.26 recorded stuck-low BUSY handling. | Tag requests by ingress and destination. Log enqueue, arbitration, actual send, echo, matched reply, drop reason and age. Back off on contention. On recovery, discard stale movement requests, preserve Stop priority, and never replay a stale slew to empty a queue. These are requirements for our controller, not guarantees supplied by HBG3. |
| Test the auxiliary connector electrically before debugging the telescope protocol. | A dedicated AUX self-test was added in 8.11 and corrected in 8.57. The sketch contains a periodic AUX test task (14570–14586). [Release history](https://rtr.ca/hbg3/history.html) | Build a mount-disconnected fixture for TX/RX and BUSY-out/BUSY-in. Verify reset release, stuck BUSY, buffer levels, last stop bit, and observed transmit echo. Then do a passive capture on our mount to select framing. |
| GNSS startup behavior affects compatibility. | Release 8.79 documents changing some 115200-baud receivers to 9600 at startup, with narrower hot-plug support. Release 5.33 calls out StarSense polling before GNSS detection finished. Release 8.23 preserves location over receiver sleep while still requiring a time/date fix. [Release history](https://rtr.ca/hbg3/history.html) | Preserve the verified M100 UART2 configuration at 115200. Start bus servicing independently of GNSS discovery. Expose clock source, time validity, fix validity and age individually. Test a hand controller that starts polling before GNSS has a fix and while the RTC is in holdover. |
| Temporary phone-supplied GPS is a separate mode. | Release 8.83 describes supplying time and location without saving it to NVRAM. HBG3 documents phone-supplied virtual GPS and notes CPWI uses location only for this feature. [HBG3 overview](https://rtr.ca/hbg3/) | Label live GNSS, RTC holdover, operator-provided data and simulation explicitly. Keep the physical HC and CPWI as separate acceptance cases. |
| A known-good reference can be useful without changing our working ESP32. | The GitHub Pages installer is a USB bootstrap followed by a Wi-Fi firmware download. Its manifest targets ESP32 and includes a bootloader, partitions and application. It has a minimal bench diagram. The author also lists a Windows BLE-to-TCP utility, in addition to the Android companion. [Installer](https://mraanderson.github.io/HBG3/) · [Manifest](https://mraanderson.github.io/HBG3/manifest.json) · [HBG3 overview](https://rtr.ca/hbg3/) | Use a spare, correctly wired board for a reference capture. Compare the same HC/client queries against our implementation. Our GPS is already wired to UART2, which the HBG3 reference schematic uses for AUX. A stock image on our pinout is not an equivalent test. |

## Whole-sketch coverage index

These ranges cover the snapshot continuously. A subsystem appearing here indicates that it was inventoried. The detailed findings above identify the narrower paths checked against behavior or public documentation.

| Lines | Areas inventoried |
|---|---|
| 1–2000 | Build switches, platform and board variants, pin roles, device/command tables, mount identification, routing and receive structures. |
| 2001–2760 | UART configuration, AUX transmission, packet tracing and checksums, queueing, mount USB and network time. |
| 2761–3700 | GNSS parsing, validity, time and position inputs, GNSS transport, local GPS responder. |
| 3701–5600 | Power/mount and StarSense emulation, focus and stepper control, guide rates, Nunchuck inputs. Focus backlash is a different mechanism from an AZ/EL drivetrain. |
| 5601–7600 | Environmental sensing, dew and power control, accessory faults, board-specific measurements, switches and Wi-Fi mode. |
| 7601–10000 | OLED pages, GPS editing and persistence, time/site display, power/focus UI, knobs, pairing and FRAM-related state. |
| 10001–11200 | AUX parser and routing decisions, hardware self-test, Bluetooth Classic/BLE services and management channel. |
| 11201–12000 | Reply transport selection, protocol workarounds, AUX ingress, arbitration, dispatch and transition into settings. |
| 12001–13200 | Settings persistence, Wi-Fi connection/channel handling, radio coordination, service management and firmware update. |
| 13201–14400 | Diagnostic and logging commands, shell/management processing, runtime configuration and connection reporting. |
| 14401–14877 | Network management service, subsystem scheduling, AUX test task and board setup. |

## First acceptance sequence

1. On a disconnected test load, capture GPIO32 BUSY claim/release, AUX TX and its echo. Induce a stuck BUSY condition and verify telemetry and queue recovery.
2. Capture the real HC at startup and during View Time-Site with our outputs disabled. Identify destinations and poll order. Repeat with Wi-Fi only.
3. Enable one accessory address at a time. Test a trusted clock with no position, a valid GNSS fix, GNSS loss with RTC holdover, and rollover at UTC midnight. Require exactly one reply at the requester.
4. Test simultaneous Wi-Fi forwarding and physical HC polling. Associate each response with its request, including after disconnect/reconnect. Exercise movement expiry and Stop first with the motor simulator.

No HBG3 installer was run and no HBG3 firmware, Android app or physical AUX accessory was exercised in this review.
