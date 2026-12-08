# How CFM programs a NexStar+ through SkyQLink

On December 7, 2026, CFM 3.0.6295 on Windows connected directly to a Cosmos 90GT through its physical SkyQLink RN-171 (WiFly 2.40-CEL). The Pi Bridge and dashboard were stopped. A Windows IPv4 packet capture and CFM's input/output logs covered the handset update. The observations below apply to that hardware and route.

## What crossed the network

| Phase | Observed traffic | Interpretation |
| --- | --- | --- |
| Discovery | Manual Wi-Fi discovery at the adapter's current LAN address on TCP 2000. The adapter returned `*HELLO*`, answered `ver`, and echoed `hasEcho`. | CFM identified SkyQLink, NexStar+ at AUX address `0x0D`, and Cosmos AZM and ALT at `0x10` and `0x11`. |
| Bootloader check during Seek Devices | CFM logged `testing Plus_Boot_Loader`. It sent AUX opcode `0x51` from `0x21` to `0x00` with the baud rate as four big-endian bytes. The capture showed request echoes. CFM logged a missing PTE acknowledgement and continued. | An echo alone provides no evidence that device `0x00` applied the setting. |
| Adapter speed selection | On the existing data connection CFM sent `$$$`, received `CMD`, sent `set u i 115200\r\n`, received `AOK`, then sent `exit\r\n` and received `EXIT`. Discovery subsequently repeated the sequence with `19200`. | The RN-171 accepted an immediate UART-rate change. A running handset application can answer normally after restoration even when the discovery probe gets no bootloader version. |
| Update initiation | At 16:59:24 Pacific CFM sent AUX opcode `0x8A` to handset `0x0D`. The return contained the request echo and a separate `0x0D → 0x21` reply with opcode `0x8A`. CFM selected 115,200 again and subsequently read bootloader version 3.4.2090. | This addressed reply and the later version read establish handset participation in the update. |
| Programming | In application-package traffic a typical outbound block was 135 bytes. More than 2,200 observed returns contained an exact block echo followed by a distinct eight-byte response. Echo and response also arrived in separate TCP segments. CFM logged repeat requests, package verification and installation. | CFM and the bootloader pace the transfer using numbered blocks and requests. A TCP acknowledgement or echoed block is insufficient evidence of a successful write. |

CFM installed and verified bootloader 4.1.3160, reconnected to it, then installed and verified the handset application package 5.36.6210. The mount's two motor controllers reported 5.24.0 before the update. CFM skipped them because it found no matching application files. SkyQLink carried the update and acknowledged UART settings. The packages were addressed to the handset.

All 11 handset packages passed verification and installed. CFM retried packages 7 and 8 on the same TCP connection, restored 19,200 at 17:12:19 Pacific, and closed its connection. Fresh discovery at 17:13:13 read NexStar+ **5.36.6210**, followed by AZM and ALT **5.24.0**. The full update capture contained 36,705 IPv4 packets matching the laptop and telescope addresses.

The two restarts occurred inside the programming protocol. During package 7, CFM exhausted retries waiting for the expected data request for block 448. The capture contains nine occurrences of the same seven-byte response in that interval. Package 8 showed a similar pattern at block 580, with eight occurrences. The laptop used the same TCP connection throughout both retry intervals. The trace does not locate the cause of the initial bad block.

## RN-171 command-mode coverage

The physical adapter reported WiFly **2.40-CEL**. Microchip groups its family commands into Set, Get, Status, Action and File I/O. Chapter 4 gives the syntax, parameter values and bitmasks. It covers several firmware versions and modules. A command in the family reference needs separate confirmation before treating it as supported by this Celestron build. [WiFly Command Reference Manual DS50002230B, chapter 4](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=77)

| Operation | Evidence for this project |
| --- | --- |
| Enter remote command mode | CFM sent three dollar signs on the existing TCP 2000 connection, without a line terminator. The adapter returned `CMD`. Microchip specifies a 250 ms quiet interval before and after the escape. The project’s provisioning client waits for the prompt before issuing commands. |
| Identify and inspect the adapter | CFM used `ver` and received the physical WiFly version. The application's settings reader also requests `get wlan`, `get ip`, `get uart` and `get option`. Those reads belong to provisioning and diagnostics. |
| Switch the UART for CFM | The physical device accepted `set u i 115200` for programming and `set u i 19200` when returning to normal operation. The short parameter `i` means `instant`. This changes the current UART speed without saving a startup setting. The parameter `f` selects UART **flow control**. |
| Return to telescope data | CFM sent `exit` and received `EXIT`. AUX messages and bootloader blocks travelled in data mode. The general manual describes automatic command-mode exit for the instant-rate command. The observed 2.40-CEL exchange included `AOK`, the adapter prompt and the explicit exit exchange. The Pi passes these bytes through unchanged. |
| Save network settings | The provisioning code sets WLAN and DHCP parameters, checks readback and saves the configuration. It reads and restores the adapter’s configured space-replacement character. A dollar sign is the usual placeholder for embedded spaces. CFM’s temporary UART changes required no save. |

Commands are case-sensitive. Use the full command keyword and the documented parameter abbreviations. Microchip distinguishes configured UART baud (`set u b`), immediate baud (`set u i`) and flow control (`set u f`). For factory reset the manual describes writing the default configuration and then rebooting. Factory reset and radio firmware replacement were outside this handset test. [Syntax and configuration lifecycle](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=77) · [UART commands](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=120) · [Factory reset](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf#page=21)

The [desktop diagnostic command list](../DIAGNOSTIC-COVERAGE.md#wifly-output-commands-available-in-the-desktop-app) identifies all 14 normal and 10 additional deep reads. The CFM exchanges above were demonstrated end to end. Coverage of additional status queries, GPIO options, file operations and radio-update commands varies with firmware. The pass-through lets the real adapter interpret incoming bytes, so adding a new supported physical command does not require an emulated reply in the Pi.

## Likely behavior on the AUX wiring

Microchip documents **Data mode** as the bidirectional TCP-payload-to-UART path and **Command mode** as the RN-171's own ASCII settings interface. The captured `EXIT` response marks the transition back to Data mode. Bootloader blocks followed that transition on the network. [RN-171 evaluation guide, sections 2.3.1 and 2.3.2](https://ww1.microchip.com/downloads/en/DeviceDoc/50002183B.pdf#page=23)

The simplest explanation is that the RN-171 carries a serial byte stream to the mount. Normal AUX addressing selects the handset and requests bootloader entry. The adapter then changes its local serial speed and carries the bootloader's own framing. Other devices share the wiring, but this run provides no evidence that either motor changed its baud rate or entered programming mode.

A buffered RS-232-to-AUX interface is a useful comparison. The interface adapts electrical signaling, while the program and target exchange protocol bytes. A serial adapter intended to reproduce this transaction would also need to support the rate transition and carry the bootloader bytes intact. The handset USB command interface and a mount's buffered PC Port provide different host interfaces. The capture does not establish that a generic RS-232 cable can be connected to an AUX jack. [NexStar Resource Site on internal communications](https://www.nexstarsite.com/OddsNEnds/InternalComms.htm)

The laptop measured TCP traffic. Pin-level baud rate, shared-bus turnaround, BUSY timing, which circuit generates the echo and whether every byte is reproduced on the wire remain unmeasured. A passive, voltage-compatible logic-analyzer capture of AUX data and BUSY, timestamped alongside the TCP trace during a discovery probe, would test this model.

## Implications for the Pi Bridge

Standard Bridge mode presents an AMW007 identity, so CFM takes a different management path. In the earlier bridged attempt it reported a baud-change failure and timed out reading application information. In `bridge_mode.py`, `forward_client()` forwards parsed AUX frames. The handset bootloader also uses data outside standard AUX framing.

The selectable firmware pass-through opens a physical RN-171 connection for each accepted CFM connection. It relays bytes in both directions, including greetings, errors, partial messages and multiple replies delivered together. The Pi leaves the physical module's command interpreter in control. Local polling, motor commands, discovery announcements and the synthetic port 3000 service are absent from this path.

**Pi pass-through discovery, 17:16–17:17 Pacific.** CFM connected to the Pi on `192.168.1.184:2000`. The Pi simultaneously held the upstream connection to `192.168.1.231:2000`. CFM read the RN-171 version, confirmed echo, successfully changed the WiFly speed to 115,200 and back to 19,200, then identified NexStar+ 5.36.6210 and both Cosmos motor controllers at 5.24.0. The handset had already been updated through the direct connection in the preceding test. A discovery pass alone establishes no bridged firmware writes.

### Distinguishing an echo from a device reply

| Bridged observation (Pacific) | What the bytes establish |
| --- | --- |
| 17:16:51, discovery | CFM logged a Kinetis/PTE acknowledgement. The corresponding inbound TCP payload contained two copies of the original `0x21 → 0x00`, opcode `0x51` request. No separately addressed acknowledgement was visible in that exchange. Treat the PTE acknowledgement as unconfirmed. |
| 17:19:04, Update | CFM sent `3B 03 21 0D 8A 45`. The return contained those same six bytes followed by `3B 03 0D 21 8A 45`. The source and destination reversed on the second frame, providing evidence of a handset reply. |
| 17:19:05 and 17:19:07 | The physical RN-171 returned its command-mode acknowledgement for `set u i 115200` through the Pi. The Pi opened no management port and generated no reply. |
| 17:19:20–17:19:25 | CFM recorded package 1 CRC verification, a bootloader restart, and a fresh boot-version reply of 4.1.3160 through `.184:2000`. Both motor programmers again skipped their axes for lack of matching files. |

Loopback tests exercise successive client connections, physical greetings, baud commands, arbitrary binary replies and loss of the upstream adapter. A separate offline replay sent the observed application-session payloads in 509-byte chunks through the relay. All 1,598,696 outbound bytes and 1,694,264 inbound bytes replayed identically. Reassembly found one sequence gap outbound and two inbound in the source laptop capture. The byte comparison covers recorded payloads only.

### First bridged firmware trial

CFM repeated the handset update through the Pi on the same day. Even with 5.36.6210 already installed, it erased and programmed package regions. It verified packages 1–3, including the application. That application package took 99.7 seconds through the Pi and 103.8 seconds directly. The first database took 46.5 and 46.1 seconds respectively. These timings describe two runs.

Package 4 (German database) stopped progressing. The last application payload returned by the Pi was at 17:22:29.487 Pacific. CFM reported a missing expected response at block 594. Four package retries failed to read block information. At 17:23:12 CFM reported an update failure. It attempted to restore 19,200 baud, received no confirmation, and closed the connection at 17:23:30.

The Pi listener remained active and the laptop could still reach it. Linux showed the Pi-to-WiFly TCP connection in FIN-WAIT-1, with retransmissions and 1,542 bytes queued. This localizes loss of progress to the upstream TCP path. The capture does not distinguish wireless loss, an adapter fault or the condition of its AUX interface. The bridged run did not complete. The handset application's pre-trial readback and the first three verified packages do not establish that all handset databases remain intact after this failed rewrite.

### Wi-Fi recovery after the interrupted database write

At 17:26 Pacific CFM rediscovered the physical SkyQLink through the Pi at `192.168.1.184:2000`. The handset identified itself as **NexStar+ Hand Controller, Boot Version 4.1.3160**. Both motor controllers still reported application 5.24.0. The handset was reachable for programming. This scan did not read a running handset application version.

The laptop recorded CFM traffic on TCP ports 2000 and 3000. Starting at 17:28:27 the Pi also sampled the send and receive queues, byte counters and retransmission statistics for both TCP connections once per second. These measurements do not capture the electrical AUX bus. The secondary seek ended with a missing WiFly command-mode exit reply. During the first programming attempt the handset verified the bootloader package, but CFM encountered a one-byte response while reading a longer field after the restart and exhausted its retries. A subsequent programming session beginning at 17:29:39 installed package 1 and advanced to the application package.

### Completed bridged update

The recovery run lasted 12 minutes 13 seconds, from the first package load at 17:29:39.997 Pacific to the clean network close at 17:41:52.949. CFM logged 11 package CRC verifications and 11 installations. Its application package was `APP_AAM_5.36.6210.cfm` and its bootloader package was `BOOT_4.1.3160.cfm`. Both filenames also appear in the vendor’s [NexStar+ package index](https://software.celestron.com/updates/CFM/Plus/).

| Event | Pacific time | Result |
| --- | --- | --- |
| Handset application, package 2 | 17:30:37 to 17:32:17 | CFM retried when the response to packet 488 was unexpected. The retry passed CRC verification and installed. |
| German database, package 4 | 17:33:53 | Passed verification at the stage where the earlier bridged attempt stopped. |
| Final database, package 11 | 17:41:51 | Verified and installed. CFM then issued a handset reset. |
| WiFly UART restoration | 17:41:52 | The physical adapter returned `AOK` to `set u i 19200` and `EXIT` to `exit`. CFM closed the connection. |

The operator confirmed completion. CFM exited at 17:42:39. The running handset application was read back after the earlier direct update. At 17:58 Pacific, after CFM exited, the Pi configuration dump received a fresh handset GET_VER reply (`05 24 18 42`, application 5.36.6210) and both motor version replies (`05 18`, 5.24). CFM had no applicable Cosmos motor-controller packages. This run establishes handset programming through the physical SkyQLink with the Pi in pass-through mode.

The local retry capture contains 28,622 IPv4 packets between the Windows client and the Pi, plus 23 between the client and the physical adapter during subsequent CPWI startup. Separate one-second TCP samples from the Pi cover its client and adapter connections. The earlier failed run and its queue statistics are retained separately.
