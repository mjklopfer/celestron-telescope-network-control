# COSMOS ESP32 sham telescope bench firmware

This firmware runs entirely on the ESP32. It does not connect to the original
telescope, drive GPIO motor outputs, or implement a physical AUX interface.
The virtual AZ/ALT motor controllers maintain in-memory encoder positions.
Version 0.3.0 combines those axes with the bench M100 GNSS receiver and a DS3231 UTC clock. A Bridge client can slew the simulated axes, read their encoders, poll time and site, set the clock and supply a temporary observing site over one AUX-over-TCP connection.

## Connect the Bridge to the bench

Read the current IP from USB `STATUS` at 115200 baud. Select **Direct AUX** and enter that IP and TCP port **2000** in a separate Bridge profile. A single client owns the ESP32 data socket. TCP **3000** independently accepts newline-terminated management commands. `version` returns the COSMOS-SIM identity and `sim status` reports the receiver sample count, fix, coordinate source and RTC validity. Use an isolated bench profile when a production telescope is on the same LAN.

| AUX destination | Operations |
| --- | --- |
| AZ 0x10 and EL 0x11 | Existing virtual encoder reads, manual rates, Stop, finite GoTo and slew-complete queries. |
| GPS 0xB0 | Get latitude (0x01), longitude (0x02), month/day (0x03), year (0x04), UTC (0x33), time-valid (0x36), linked (0x37) and simulator accessory version (0xFE). |
| RTC 0xB2 | Read month/day, year and UTC with 0x03, 0x04 and 0x33. Set them with 0x83 (month, day), 0x84 (big-endian year) and 0xB3 (hour, minute, second). Each field is binary. 0xFE reports the simulated accessory version. |
| Bench-only 0xEE | 0x01 takes signed 24-bit latitude then longitude, big-endian fractions of a turn, and selects a manual site. 0x02 with no data restores GNSS. Both acknowledge with an empty payload. Use these extensions only after identifying the simulated endpoint on port 3000. |

### Focuser and dew controller discovery

In build 0.3.6.0, Windows CFM 3.0.6295 listed the AMW007-style adapter, both Cosmos motor controllers and the Smart DewHeater Controller 2x (1.0.2). The virtual focuser at AUX address `0x12` responded to position and travel commands. CFM skipped it when its separate model query timed out.

Starting with 0.3.6.1, the focuser answers an empty `GET_MODEL` (`0x05`) with `1B A8` in wire order. Its independent `GET_VER` value is `01 00 00 01` (1.0.1). With **Focus Motor** enabled, CFM 3.0.6295 **Seek Devices** on the flashed ESP32 reported `Focuser on Link: NETWORK using portal: Motorized_Focuser version: 1.0.1`. [Physical focuser model response](https://www.cloudynights.com/forums/topic/744856-celestron-auxbus-scanner/page/10/)

Firmware 0.3.6.2 passed the LAN functionality test on the restored station profile.
The network test exercised the portal, management socket, both simulated motor
axes, focuser movement and both dew channels. Direct AUX and Legacy relay each
reached both requested encoder positions, confirmed Stop, read the GNSS site
and observed the DS3231 UTC advance. Physical AUX was disabled for these tests.

CPWI keeps a TCP 3000 management connection open while its Wireless Network Connection dialog is on screen. Build 0.3.6.0 closed this socket after ten idle seconds, which could leave CPWI reporting a disconnected socket when sending settings. Starting with 0.3.6.1, an idle management session stays available until the client exits, disconnects, or the network restarts. On the bench a connection left idle for 15 seconds accepted a staged hotspot-name change and returned it on readback. Exiting without saving preserved the original configuration. Reopen the configuration dialog after reloading the board.

### Find the emulated GPS and RTC

Poll AUX `GET_VER` (`0xFE`, empty payload) on TCP 2000. Starting with bench build 0.3.5, GPS at `0xB0` returns `01 01` (1.1) and RTC at `0xB2` returns `01 02` (1.2). Build 0.3.4 returned `01 00` for both. These are software versions of the simulated accessories. Both devices answer version requests even when the GPS lacks a fix or the clock is unset. To identify the simulator itself, read its management `version` on TCP 3000 or the private AUX signature `CSIMGPS1` at `0xEE/0xFE`.

Run `python hardware/esp32-simulator/bridge_gps.py SIMULATOR_IP` to read both versions through the Wi-Fi data socket. The same helper accepts a Bridge address if its upstream is the simulator. To check Celestron Firmware Manager separately, release the data socket and use **Seek Devices** with the ESP32's IP and port 2000. With bench build 0.3.5, CFM 3.0.6295 recognized the initial `hasEcho` handshake on the data socket and listed three distinct devices on the bench:

| CFM device | Source | CFM app version |
| --- | --- | --- |
| WiFi Accessory (AMW007) | ESP32 network adapter | 0.3.5.0 |
| Cosmos_AZM | Simulated azimuth motor controller | 5.24.0 |
| Cosmos_ALT | Simulated elevation motor controller | 5.24.0 |

CFM logged `linkHasEcho = true`, correctly matched both motor replies and found no Dec Switch. Build 0.3.4 echoed AUX frames but left the initial echo probe unanswered, allowing CFM to associate late motor replies with other destinations. The newer firmware announces its echo behavior once per connection and keeps the ordinary AUX echo.

CFM did not poll GPS (decimal 176) or RTC (178) in this scan. Direct Wi-Fi reads verified versions 1.1 and 1.2 respectively. Use the helper above for accessory inventory. These simulated devices do not implement CFM firmware updates. A wired AUX response requires the planned electrical interface and bus handler.

On an Intel MacBook Pro running macOS 14.8.4, a local client connected through the Network Control Bridge to this Wi-Fi simulator in both Direct AUX and Legacy relay modes. Each mode read AZ and EL 5.24, GPS 1.1 and RTC 1.2, logged zero relay errors and received both axis Stop replies at shutdown. The Mac Bridge suite passed 52 tests with one skip. This bench result covers the Mac relay and ESP32 network path. The CFM discovery result above was recorded on Windows.

### Tracing a bench session

Send `STATUS` with a newline over USB serial to read the ESP32's packet and unsupported-command counters. Serial also reports checksum failures and the destination, opcode and payload length of unsupported requests. For a normal Bridge session, open `events.jsonl` in the session directory printed at shutdown. Its `bridge_packet` records include direction and frame hex. The shutdown summary reports byte totals.

For a direct CFM connection or a capture that includes the ASCII handshake, start a packet capture on the **CFM or Bridge host** before connecting. Use the capture filter `host 192.168.1.146 and (tcp port 2000 or tcp port 3000)`, substituting the simulator's current address. Port 2000 carries the AUX data stream and port 3000 carries adapter management. Follow the reassembled TCP stream to distinguish a request, its echo and the addressed reply. Passive capture leaves the simulator's single data connection available to the client.

The receiver uses UART2 at 115200 baud on GPIO16/17. A checksum-valid UBX NAV-PVT sample younger than 2.5 seconds supplies coordinates when it has a valid position fix. Without a fix, automatic mode returns linked=false and withholds coordinates. For indoor tests, `sim site <latitude> <longitude>` on port 3000 selects the same temporary override as 0xEE. Linked then means the **emulated** GPS can supply coordinates. `sim status` still shows the actual receiver fix and identifies the manual source. `sim site clear` or a reboot removes the override.

The GPS time endpoint prefers fresh, fully resolved GNSS UTC and falls back to a valid DS3231. The RTC endpoint always reads the DS3231 at I²C 0x68 on GPIO21/22. To initialize an oscillator-stop clock, send year, month/day and UTC within ten seconds from one AUX source on one connection. The first parts are staged and the last is verified against the clock. Once initialized, individual setters update their respective fields. Supported years are 2000–2099. Setting a manual site leaves the clock alone.

From the repository root, run `python hardware/esp32-simulator/verify_controller.py SIMULATOR_IP` for an isolated loopback Bridge test. Add `--legacy` to exercise the legacy relay path, or `--set-utc` to set the bench RTC from the computer's UTC clock. The test requires the 0.3 simulator identity, exercises both virtual axes and restores automatic site selection. The compass has a separate [sensor bench](../esp32-sensor-bench/README.md). Calibrated compass heading and physical AUX arbitration are future hardware steps. GPS and RTC field encodings follow the [Celestron serial protocol, GPS and RTC sections](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf).

The first build was flashed on 2026-11-15 to an ESP32D0WDQ6 revision 1 with 4 MB
flash. Its prior flash image was backed up locally under
`backups/esp32-before-connectivity-test/`; that backup is private and unrelated
to the telescope module's firmware.

### Hardware acceptance on December 3, 2026

Firmware 0.3.0 was flashed and hash-verified on the ESP32-D0WDQ6 via COM5. It rejoined its saved Wi-Fi network. Both the Direct AUX and legacy Bridge relay tests moved the virtual encoders in the requested directions, held position after Stop, and reached both finite GoTo targets exactly. Both paths set and read back a temporary test site, restored automatic selection and received both Stop replies at shutdown. Direct AUX initialized the DS3231 from host UTC. The legacy relay subsequently read its advancing time. The M100 delivered fresh NAV-PVT samples indoors and reported zero satellites used. A satellite-derived site and RTC retention on battery power still need hardware checks. These tests used a Windows loopback Bridge with the ESP32 as its sole upstream.

## Save and recall a setup after a restart

Firmware 0.3.1 exposes three newline-terminated commands on the simulator's management port 3000 and USB console. The Python helper prints the same JSON. Coordinates are location data; the helper prints them when used interactively.

```sh
python hardware/esp32-simulator/setup_snapshot.py SIMULATOR_IP live
python hardware/esp32-simulator/setup_snapshot.py SIMULATOR_IP save
python hardware/esp32-simulator/setup_snapshot.py SIMULATOR_IP read --max-age 86400
```

- **`snapshot live`** reads the current DS3231 time and latest fresh M100 NAV-PVT observation. Times are UTC Unix seconds (Zulu). GPS time is null until the receiver resolves UTC. Position, fix type, satellites used, horizontal accuracy (mm), and pDOP (hundredths) come from the receiver. A missing sample or invalid coordinates appear as null.
- **`snapshot save`** stores the current observation, the most recent qualifying GPS fix and the current virtual mount configuration. It returns the committed record after readback. The four directional backlash values are native motor settings (0–99). The azimuth cordwrap boundary is in 24-bit motor counts. The record also contains cordwrap enable and each axis's GoTo approach direction. The mount source is explicitly `sham`. The mock exposes these configuration values via the standard AUX setting reads/writes. They describe emulator configuration, not measured mechanical slack.
- **`snapshot read [max_age_seconds]`** retrieves the record, reads the running RTC and computes `fix_age_s` from **the original GPS fix time**. The default maximum age is 24 hours. A consumer can reuse the site when `status=ok` and `site_state=recent`. Supply current `rtc_utc` to set time after a restart. A newer save with no fix preserves the previous good fix and its timestamp. Check that the telescope is still at the saved observing site and that the mount profile matches before applying settings. Recall itself performs no writes to a telescope.

The initial quality policy requires a fresh checksum-valid GPS observation, fully resolved UTC, a valid 3D fix, at least four satellites used, estimated horizontal accuracy at most 25 m, and pDOP at most 5.00. Zero accuracy or pDOP is treated as unknown. Manual test sites never qualify. The automatic check runs every 30 seconds and refreshes a good fix at most once per 15 minutes of GPS time. Changes to virtual mount settings are saved after five settled seconds. A GPS-only refresh preserves the previous saved mount settings across reboot. Explicit Save captures the current settings immediately.

Records occupy the last 256 bytes of the assumed 4 KiB AT24C32-compatible EEPROM on the RTC board (I²C 0x57, offsets 0x0F00–0x0FFF). The DS3231 at 0x68 supplies the clock. Firmware alternates two versioned slots, checks CRC-32, verifies the written payload, then writes a commit marker. A valid older slot can be recalled after an interrupted write. Unknown occupied storage, I²C failures, empty records, stale fixes, an untrusted RTC and a clock earlier than the fix have distinct status results. No EEPROM erase is part of setup. [EEPROM addressing and page writes](https://ww1.microchip.com/downloads/en/DeviceDoc/20006271A.pdf)

### Poll site and set the clock through Celestron Telescope Network Control

For firmware 0.3.2 or newer, use a Control Bridge profile pointing at the ESP32. Supply the **client-facing Bridge address** to `bridge_gps.py`. A direct connection to the ESP32 data port also works when that port is free.

```sh
python hardware/esp32-simulator/bridge_gps.py BRIDGE_IP --port 2000
python hardware/esp32-simulator/bridge_gps.py BRIDGE_IP --port 2000 --sync-rtc
```

The first invocation reads the current site from GPS accessory 0xB0 and returns a separate recent EEPROM site, if available. The second also instructs the ESP32 to set and verify the DS3231 using a fresh, fully resolved NAV-PVT UTC sample. GPS time can be valid independently of a position fix. The clock write is explicit. The program never substitutes PC time or a cached time for GPS UTC. A manual current site is identified in the output.

The helper first checks the private simulated address 0xEE with command 0xFE for signature `CSIMGPS1`. Command 0x05 identifies the active site source (0 unavailable, 1 GNSS, 2 manual). Command 0x03 sets the RTC from GPS and returns one byte (0 verified, 1 GPS UTC unavailable, 2 RTC write/readback failure, 3 another clock set is in progress). Command 0x04 reads the saved site. A success byte of zero precedes four bytes of fix age in seconds and two signed 24-bit coordinates, all big-endian. A single result byte indicates no usable fix (1), untrusted age (2), age over 24 hours (3) or a storage error (5). These private commands are for the ESP32 sham endpoint.

### Hand-controller local time

The stored **hand-controller time settings** use the two NexStar serial `h`/`H` bytes: standard offset from GMT in whole hours (negative encoded modulo 256), followed by 0 for standard time or 1 for daylight time. For example, Pacific uses zone byte 248 in both seasons. Select the DST flag separately. Firmware 0.3.4 stores both bytes in the setup EEPROM record and returns them under `hand_controller_time`. An unconfigured or older record returns null. GPS fixes and the DS3231 always use UTC. The flag is an operator setting and must be updated at seasonal or site changes. A sham unit with no physical hand controller cannot read its current settings.

```sh
python hardware/esp32-simulator/setup_snapshot.py SIMULATOR_IP zone --zone-byte 0xF8 --dst 0
python hardware/esp32-simulator/setup_snapshot.py SIMULATOR_IP read
```

The equivalent management/USB commands are `snapshot zone -8 0` and `snapshot read`. Use `snapshot zone clear` to mark the site time settings unknown. A zone change preserves the previously saved fix and mount settings. [Celestron NexStar communication protocol](https://s3.amazonaws.com/celestron-site-support-files/support_files/1154108406_nexstarcommprot.pdf)

### Last-known pointing

Starting with 0.3.3, explicit `snapshot save` also writes a companion record in its own pair of EEPROM slots at 0x0E00–0x0EFF. Check `pointing_status` and match `setup_generation` to the settings generation for that save. The two records commit independently. Automatic fix or settings refreshes keep the last explicitly captured pointing available.

```sh
python hardware/esp32-simulator/setup_snapshot.py SIMULATOR_IP pointing
```

This read compares the saved virtual AZ/EL encoder counts and fresh QMC5883P magnetic vector with current readings. It reports elapsed RTC seconds, magnetic vector change in degrees, whether the axes were moving, and signed encoder changes if their reference is continuous. A reboot or an encoder position write invalidates that reference even if the numeric counts happen to match. Unavailable compass samples are null. The raw magnetic vector is in the board's reference frame and is susceptible to mounting changes and magnetic disturbances.

For a fixed terrestrial object and an undisturbed setup, use the last-known pointing as a starting estimate, then verify the feature optically. For a celestial object, a sky estimate additionally needs the previous alignment, site and current UTC. This record does not establish a new sky alignment, write encoder positions or command a slew.

### EEPROM and clock acceptance on December 3, 2026

On the window bench, 0.3.4 read the earlier 0.3.3 setup record. Both Pacific HC byte pairs (248/1 and 248/0) round-tripped without changing its fix, observation or mount configuration. With standard time selected, EEPROM generation 8 survived a USB-commanded ESP32 reboot. The saved 3D fix was three seconds old at recall, with 11 satellites used, 1.827 m estimated horizontal accuracy and pDOP 2.02. The companion compass vector and simulated encoder counts matched their saved values after reboot. The comparison correctly identified the reset encoder reference. The Direct AUX and legacy relays returned live and saved coordinates. GPS-to-DS3231 sync on Direct AUX verified by hardware readback. The EEPROM at 0x57 performed the required two-byte-addressed reads and writes. A physical battery-only retention test and real-mount alignment recovery remain open.

To repeat the save/restart/readback test, run `python hardware/esp32-simulator/verify_setup_snapshot.py SIMULATOR_IP --reboot-port COM5` with pyserial installed, a good live GPS fix and no active control client. The test follows the USB-reported DHCP address after restart.

## Configure Wi-Fi

1. On first boot, join `Celestron-XXXXXX` (this board's name), password
   `cosmossetup`. Other boards use their own MAC suffix.
2. Open `http://192.168.4.1/` if the setup page does not appear automatically.
3. Choose **Join another Wi-Fi network**, then **Scan nearby Wi-Fi networks**.
   The scan lists SSIDs, signal levels and detected security. Select a supported
   network and enter its password; security is negotiated automatically. A hidden
   SSID can be entered manually. Save. The firmware writes a
   versioned configuration blob into ESP32 Preferences/NVS and reboots.
   This is flash-backed nonvolatile storage, not a physical EEPROM chip.
4. Rejoin the router network on the phone. The board automatically reconnects
   using saved settings. Its new address appears on USB serial and in the router
   client list under hostname `Celestron-XXXXXX`.
5. Open the new address in a browser to see simulated positions and status.

Alternatively, select **Keep a local hotspot for the phone**, then save. On
restart, join `Celestron-XXXXXX` with the same hotspot password and open
`http://1.2.3.4/`. The simulated telescope listens at `1.2.3.4:2000`; choose
Celestron Wi-Fi / Direct Connect in the app. This is a SoftAP hotspot, rather
than legacy IBSS ad hoc. Local hotspot mode does not require a router.

The mode is saved with the credentials. Initial setup and failed-router fallback
use `192.168.4.1`; explicitly saved local-hotspot mode uses `1.2.3.4`. The hotspot
sets its own IP, gateway and /24 subnet explicitly and starts its web server
after the AP interface is active. The original v0.1 build intermittently failed
to lease an address to the phone; its page later became reachable. These startup
changes in v0.2.2 require phone retesting before claiming that symptom resolved.

The original bench build used ESP32 Arduino core 1.0.1 and showed intermittent
network errors. Version 0.2.2 builds against core 2.0.17; the local validation
record identifies the flashed source and binary hashes. The portal negotiates supported
open/WPA/WPA2 Personal security automatically. Enterprise authentication is not
implemented.

If association fails for 30 seconds, the board stores a failure reason and
reboots once into the setup hotspot at 192.168.4.1. The portal explicitly shows
that the previous configuration could not connect and asks the user to try again.
It retains the SSID, stays in recovery across further resets, and does not retry
and reboot forever. Saving corrected settings clears recovery and tries again.
If the failure marker cannot be saved, the portal opens without another reboot.
Stored credentials remain intact until replaced by a new saved configuration. To reopen setup while running, hold BOOT for four
seconds and release (do not hold BOOT while powering up). USB commands at 115200:
`STATUS`, `SETUP`, `REBOOT`, `RESET_WIFI`. Reset clears only this application's
saved Wi-Fi configuration. Router passwords are not printed or placed in source.
The setup hotspot password is intentionally a documented bench credential.

For the bench ESP32 ending in `441CA4`, name the temporary Windows WLAN profile **Celestron-Recovery-441CA4**. Set its SSID to **Celestron-441CA4**. In station recovery the portal is at `192.168.4.1`. After the board rejoins the router, verify its station IP and remove the temporary Windows profile.

CPWI 2.5.9 can send the eight-asterisk placeholder back in both passphrase fields when saving a configuration. Build 0.3.6.1 stored those characters literally and fell back to the recovery hotspot. Starting with 0.3.6.2, the management interface treats the exact returned mask as an unchanged passphrase. An explicitly empty passphrase remains a distinct request.


## SkySafari / SkyPortal test

Turn OFF the computer's existing Bridge mode before the app test so its discovery
advertisements do not compete with this simulator. Keep the real telescope
disconnected from the app. The ESP32 itself has no upstream telescope connection.

For infrastructure mode, use Celestron Wi-Fi / Access Point mode while the phone is on the same router
network. Where the app exposes an address, enter the ESP32's infrastructure IP,
port 2000. UDP discovery is also advertised on port 55555; limited read-only
management runs on TCP 3000. DHCP supplies the infrastructure IP; the advertised
host name and hotspot SSID share the Celestron MAC-suffix naming. Discovery
packets advertise the module's MAC and AMW007-style simulator identity.
Router client isolation or separate guest networks
can prevent discovery/connection. A SkySafari phone session was verified; exact edition/version was not recorded.
Compatibility with every app/version is not established.

Virtual controllers answer the motor startup commands observed in our working
Python bridge capture: firmware/model, position, status, movement, Stop and GoTo.
They return synthetic version 5.24 and model bytes for compatibility with the
COSMOS startup sequence. This is not a genuine motor controller or an exact
timing/kinematics model. Unsupported accessory queries receive no invented reply.
StarSense, firmware updating, real sky alignment, and real motor operation
are not implemented. App alignment behavior has not yet been validated.

Manual rate commands advance simulated encoder values; Stop holds them. GoTo
targets advance at a simulated maximum of 3 degrees per second. Loss of the
client or 15 seconds without client data stops virtual motion. Encoder values
reset when the ESP32 restarts; Wi-Fi settings persist.

## Source and verification

- `simulator/main.cpp`: network provisioning, persistence, discovery, TCP and HTTP.
- `simulator/aux_simulator.h`: portable C++ virtual motor protocol and positions.
- `test_aux_simulator.cpp`: desktop checks for rates, GoTo, Stop and reply checksums.
- `test_nav_pvt.cpp` and `test_setup_snapshot.cpp` cover GNSS decoding and EEPROM records. Build and run each with the same compiler flags as the motor test below.
- `verify_controller.py` checks the network simulator. `bridge_gps.py` polls GPS and optionally sets the clock. `setup_snapshot.py` manages EEPROM records. `verify_setup_snapshot.py` exercises save, restart and readback.
- The [standalone sensor bench](../esp32-sensor-bench/README.md) exercises the physical peripherals independently.
- `monitor.py`: USB status monitor without deliberate reset-line toggles.
- `verify_portal.py`: live portal/scan checks and optional hotspot save/reboot.
- `verify_simulator.py`: HTTP/TCP smoke test with a strict simulator
  identity check before sending any virtual motion commands.

Run from the repository root:

```sh
c++ -std=c++11 -Wall -Wextra -Werror hardware/esp32-simulator/test_aux_simulator.cpp -o /tmp/test-aux-simulator
/tmp/test-aux-simulator
python hardware/esp32-simulator/verify_simulator.py ESP32_IP
python hardware/esp32-simulator/monitor.py --port YOUR_SERIAL_PORT
```

The monitor requires pyserial. Serial ports are platform-specific; on this bench
`/dev/cu.SLAB_USBtoUART` worked, while the alternate USB serial driver name reported
busy. Close the monitor before flashing. Build tools and binary evidence are local
and excluded from Git. The initial build used Arduino CLI 1.6.0 and 64-bit Arduino
ctags 5.8-arduino12; the older bundled tools could not run on the current host.

For another system, install Arduino CLI and the chosen ESP32 core and build:

```sh
arduino-cli core update-index --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core install esp32:esp32@2.0.17 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli lib install "Rtc by Makuna@2.5.0"
arduino-cli compile --fqbn esp32:esp32:esp32 hardware/esp32-simulator/simulator
arduino-cli upload --fqbn esp32:esp32:esp32 --port YOUR_SERIAL_PORT hardware/esp32-simulator/simulator
```

Later core versions may require API adjustments and revalidation. The simulator
logic is separate so an ESP8266 port can replace networking/storage drivers and
use bounded buffers with its smaller RAM. ESP32 Preferences is not an ESP8266 API.

## Next hardware direction

A single ESP32 (or a suitably engineered ESP8266 port) connected to the mount's
AUX bus can replace the two-radio Wi-Fi proxy arrangement. That requires an AUX
transport with proper electrical levels, shared-bus arbitration/BUSY handling,
boot-safe pins, and controlled transmit enables. It is not an RS-232 connection
and a generic voltage shifter alone is not a complete design. The current board
runs without a physical mount connection. The [proposed AUX interface](../../docs/ESP32-ACCESSORY-WIRING.md) awaits electrical validation.

The two-ESP arrangement remains an alternative when retaining the original
telescope Wi-Fi as the transport: unit A always faces the telescope, unit B either
hosts the phone hotspot or joins the router network, with a proposed wired link.

References:
- https://github.com/CalPlug/ESP8266_Load_Controller
- https://github.com/CalPlug/ESP32WiFiSetup
- https://arduino-esp8266.readthedocs.io/en/latest/reference.html#serial
- https://docs.espressif.com/projects/arduino-esp32/en/latest/api/preferences.html
- https://www.rtr.ca/hbg3/parts.html

No third-party HomeBrew firmware source was copied into this simulator.

## Observed SkySafari success — 2026-11-15

The user confirmed that firmware 0.2.2 connected to SkySafari and displayed
simulated telescope movement successfully over infrastructure Wi-Fi. USB logs
showed a connected client, 356 AUX packets, changing virtual AZ/ALT values, and
simulation stopping on disconnect. Exact app edition/version was not recorded.
This validates the tested simulator session, not physical AUX operation.


## Modern-module Wi-Fi configuration (experimental, 2026-11-18)

The Celestron module profile now has SSID, masked password, network security,
Read module Wi-Fi settings, and Apply & Save Router Wi-Fi Settings controls.
Disconnect Motor control/Control Bridge and finish other operations first.
Read obtains the SSID, not the password. Enter a password before Apply; an
explicit Open selection requires an empty password. Personal encryption is
negotiated automatically using a method supported by both device and router.
This is not a claim of WPA3-only, WEP or Enterprise support. Quotes, backslashes
and control characters are currently rejected rather than guessing escaping rules.

Our ESP32 source introduced the management configuration capability in v0.2.3 and
uses the same saved record as the captive portal. Some emulated modules offer
captive Wi-Fi setup pages as an alternative; the project includes our ESP32
portal code. Existing v0.2.2 firmware does not support desktop provisioning:
use its portal or install the current firmware.

Desktop writes stage SSID/passkey and enable DHCP, check staged SSID readback,
then save. On our ESP32, station mode is selected in software and saving schedules
a restart. Commercial AMW007/ZentriOS writes require the experimental opt-in;
module identity and expected acknowledgments must match. Its physical switch
may still need to be set to WLAN. A save acknowledgment does not verify a network
join. Reconnect the computer to the router network and rediscover the module.
Do not automatically retry after a timeout; saved state may be uncertain.

The official commercial procedure starts in Direct Connect, joins Celestron-###,
uses SkyPortal > Connect > Settings > Communication > Configure Access Point,
enters SSID/password, sends configuration and selects Use Access Point. Set the
module switch to WLAN, then join that router network on the controlling device.
The switch chooses network mode, not encryption.
Reference: https://celestron-site-support-files.s3.amazonaws.com/support_files/93973_Celestron%20SkyPortal%20WiFi%20Accessory_Manual_5LANG_Web.pdf

The initial provisioning validation covered eight mocked backend tests and two focused GUI tests. The ESP32 subsequently rejoined the infrastructure LAN after its saved profile was restored. Commercial module provisioning still needs hardware verification.
