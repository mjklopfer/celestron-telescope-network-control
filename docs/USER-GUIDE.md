# User guide: Celestron Telescope Network Control

If your telescope is connected to a Raspberry Pi by USB through a NexStar+ hand controller, use the [USB-over-Wi-Fi helper guide](NEXSTAR-USB-ADAPTER.md). It shows which address to enter in the Bridge, how to select its transport, and how to verify a handset reply before enabling motion.

## Use the ESP32 as a bench telescope

Select the bench device's current address as the upstream and choose the matching Direct AUX or legacy transport. The motor encoders are simulated. The GNSS receiver, magnetometer, RTC and EEPROM are physical.

- Poll the GPS through the Bridge with `python hardware/esp32-simulator/bridge_gps.py BRIDGE_IP`. Add `--sync-rtc` to set and verify the DS3231 from valid GPS UTC.
- Save settings with `python hardware/esp32-simulator/setup_snapshot.py SIMULATOR_IP save`. Use `read` for the fix, age and mount settings, or `pointing` for the separate encoder and compass comparison.
- Set Pacific standard time with `zone --zone-byte 0xF8 --dst 0`. Choose DST 1 for daylight time. GPS and the RTC keep UTC.

The [firmware guide](../hardware/esp32-simulator/README.md) lists the network ports, commands and repeatable checks.

## Wi-Fi module setup

For modern adapter Wi-Fi setup, see [commercial SkyPortal provisioning versus
emulated-module captive setup pages](INTERFACE-MODES.md#commercial-versus-emulated-wi-fi-provisioning).
Use the applicable module or firmware procedure; legacy WiFly provisioning is
not interchangeable.

See [interface modes, capability limits and log export](INTERFACE-MODES.md) for the expanded interface selector and current review build.

The legacy interface configures and controls the original **Celestron Wi-Fi Control
Version 1 - SkyQLink RN-171** adapter. It also provides a bridge for compatible
astronomy software. It is not a planetarium or a complete celestial alignment
system. The four tabs are **Motor control**, **Control Bridge**, **Diagnostics**,
and **Wi-Fi provisioning**.

## Current interface

![Current Control Bridge interface with confirmed telescope connection](screenshots/network-control-1.1.png)

Control Bridge is ON in the SkyQLink profile. The green indicator beside the
profile dropdown confirms fresh telescope replies. Addresses are examples from
this session; select addresses appropriate to your network.

## Install, start and resize

Follow [README installation](../README.md#install-and-run). Source installations
require Python 3.10 or newer, Tkinter and the project dependencies. In your active
virtual environment, run:

```console
python -m pip install -e .
python -m skyqlink_setup --zoom-controls
```

The optional View menu provides zoom, reset to 100%, and Fit width. Scrollbars
allow access to controls on small displays. The default size remains available
without the switch. Raspberry Pi installation, Python/SSL problems on Buster,
and a desktop shortcut are covered in the [Pi desktop guide](RASPBERRY-PI-DESKTOP.md).
Earlier platform checks covered Windows 11, macOS and Raspberry Pi OS; the latest
GUI changes have not been rechecked on every platform. See [validation](VALIDATION.md).

## macOS display and resizing

The Mac layout activates automatically through Tk's Aqua window system. Use
the same installation and launch commands as on Windows or Linux. On macOS:

- The tab bar uses native system styling and is centered within the form.
- **Discover SkyQLink / Celestron Modules** appears on a separate row below the
  direct/infrastructure choices. The shorter **Infrastructure / shared router
  Wi-Fi** label still means the telescope and computer share a router network.
- The Diagnostics toolbar spans two rows. This keeps the form within a normal
  laptop window and prevents the port, password controls and tab bar from being
  displaced off the visible right edge by the hidden Diagnostics page.
- Explanatory labels use the native text color for readability in the tested
  dark appearance. The bridge's light status panel uses dark text explicitly.
- When zoom controls are enabled, diagnostic table rows reserve enough height
  for their text. Use **View → Fit width** if your window is narrower; scrollbars
  remain available at large zoom or small window sizes.

No OS-specific setup is needed, and these display changes do not change the
connection, physical-switch instructions, motor commands or provisioning steps.
Windows and Linux keep their existing tab colors and toolbar arrangement.
Restart an already-open application after updating its source to load the new
layout. The user confirmed improved Mac rendering after the November 16, 2026
relaunch; this appearance review does not repeat telescope hardware tests.
See [Mac appearance notes](MACOS-APPEARANCE.md) and [validation](VALIDATION.md).

## Complete runtime-switch reference

See [every launch option, default, usage case and limitation](RUNTIME-OPTIONS.md) for the GUI, bridge, calibration, MCP environment and shipped diagnostic/verification commands. It also distinguishes on-screen switches from command-line flags and lists the Pi desktop launch actions.

## Connect to the telescope

Only one connection may own the telescope interface at a time. Control Bridge can mediate local jogging with one external control application, as described below. **Disconnect** means clicking the Disconnect button on the Motor control tab to release this application’s connection; it does not mean unplugging motor cables or turning off telescope power. For the bridge, switch Control Bridge OFF. Wait for an active operation to finish before starting another. Disconnect phone
apps, other desktop controllers and this application's bridge before manual
motor control, diagnostics or settings work.

**Telescope Wi-Fi interface IP address** identifies the telescope, not this computer. The normal
port is 2000. The following physical switch directions are for the verified
COSMOS 90GT V1 SkyQLink, not all modern modules. Choose the connection mode matching the telescope and computer:

| Mode | Telescope switch / computer connection | Telescope address |
| --- | --- | --- |
| Direct / ad hoc | Switch LEFT; computer joins SkyQLink-xx | Normally 1.2.3.4 |
| Infrastructure | Switch RIGHT; telescope and computer reach a common access point/network | Address assigned by that network |

The mode selector changes application settings. It does not move the physical
switch or connect the computer to a Wi-Fi network. Power off before changing the
telescope switch. Use **Discover SkyQLink / Celestron Modules** to find responding modules on
the selected connection, then select a result. An infrastructure address may
change after a restart. Discovery checks protocol replies; it does not move the
telescope or change its settings.

### Select a module and connect

**View Local Network Interfaces** shows this computer's adapters, IPv4 addresses,
subnets and status. These are not telescope addresses. Discovery searches attached
active private IPv4 /24 or narrower networks automatically; Direct mode checks
1.2.3.4 on the attached 1.2.3.x network. For unsupported subnets, find the telescope
address in the router's device list and enter that address manually.

Choose a discovery result, review its communications profile and click
**Apply Module & Profile**. The green **Module & Profile Selected** button means
selection is applied, not that the link is live. Click **Connect Motors** on
Motor control or turn **Control Bridge ON** for SkyQLink. The top row has a status
indicator, not a connection switch.

| Indicator | Meaning |
| --- | --- |
| Green — **Connected -- Link Confirmed** | Fresh motor feedback, directly or through the bridge |
| Orange — **Connected -- Link Unconfirmed** | Feedback pending/aged, or motor session released with target retained |
| Red — **Disconnected** | No established session, bridge switched off, or terminal motor/bridge failure |

Motor Disconnect or idle release ends the motor socket but leaves the indicator
orange; no live link is held. Reconnect using Connect Motors or start the bridge.
For SkyQLink, starting the bridge while directly connected automatically stops
both axes and releases the motor socket. Both Stop acknowledgments are required
before bridge startup. If handoff fails, inspect the log and resolve the reported
failure before trying again. Modern modules do not use this bridge.

Control Bridge uses the same top indicator: fresh telescope replies are green,
aged replies orange, and the bridge's existing failed-retry/timeout decision red.
An external astronomy app disconnecting does not alone mean the telescope-side
bridge connection failed. No extra polling loop is created for this indicator.

Keep-alive/heartbeat may prevent unwanted idle disconnects on some devices.
The on-screen note points to **Control Bridge** for SkyQLink and **Diagnostics**
for modern Celestron profiles. Direct SkyQLink motor sessions separately use their
Motor control polling setting. These reads do not override Idle release. See the
polling sections below for intervals and traffic considerations.

The controller-proxy profile remains diagnostics-only. A future three-position
reset switch is on the roadmap; reset a direct session with Disconnect then Connect Motors, or use Restart Bridge Connection for the bridge.

## Motor control

1. Check that the telescope and cables have clearance. Click **Connect Motors**.
2. Wait for verified position replies from both motors. A network connection
   alone does not enable movement.
3. Select a speed (1–9). Use **Hold to move** or **Timed jog**. In hold mode,
   release the arrow to stop. A timed jog runs for its selected duration.
4. Click **STOP**, or press the **Esc key** while the main program window is active, to stop both motors. **Disconnect** stops and releases the connection.

Azimuth means horizontal rotation; elevation means up/down. Encoder counts are
the motor's raw position counter. Encoder angles convert that counter to degrees;
they do not show the telescope's aligned sky-pointing azimuth/elevation or the
coordinates of a celestial object. Position age indicates how recently feedback arrived. Jog readouts
show before/after counts, measured angular change and the stop check.

**Idle release**, under **Direct motor connection settings**, offers Never,
10/20/30 seconds or 1/2/5 minutes. The default
is 30 seconds without movement activity. This automatic connection release
prevents an unused direct session from occupying the adapter indefinitely so another
application can connect. Keep-alive traffic does not reset it. Reconnect to move again. This is application policy,
not a proven timer inside the telescope. Missing feedback is a different fault:
movement is disabled during recovery, Stop is attempted, and persistent failure
closes the connection. Do not treat delayed position data as current.

### Keyboard control

Keyboard shortcuts are loaded from the `keymap` object in the active JSON profile.
With a valid keymap loaded, set **Keyboard control** to ON beneath Idle release.
It starts OFF on launch. A missing, empty or invalid keymap clears the shortcut
list and disables the switch; the nearby status message explains why.
Enabling it places keyboard focus in the motor panel. The application must be
the active window with the Motor control tab selected.

Letters are displayed in uppercase to match keyboard labels. You do not need to hold Shift or turn on Caps Lock.

The example keymap uses the following letters; the on-screen list reflects your
actual profile rather than fixed program shortcuts.

| Key | Action |
| --- | --- |
| I / M | Elevation up / down |
| J / L | Azimuth left / right |
| K | Stop |
| O | Connect to the motors |
| P | Stop and disconnect from the motors |
| Esc key | Stop both motors while the main program window is active, even when Keyboard control is OFF |

Letters typed into an entry field, dropdown or log do not operate the motors.
After editing, click the motor panel to restore focus. Release a held direction
key to stop; switching keyboard control OFF stops held motion. Changing tabs or
leaving the application also stops held keyboard movement. Direction keys cannot
move anything until valid motor feedback enables the controls. The selected
Hold/Timed jog mode applies to keyboard directions as well.

### Position reference and controller settings

Open **Controller Angle / Backlash Settings…**. This contains both former
reference controls and the hardware settings; choose the intended mode:

- **Local reference (this app only):** use **Connect Motors** inside this section, point at a known object,
  and enter that object's current azimuth/elevation. Current readings and the
  proposed coordinate offset are displayed before setting the reference. This
  changes this application's displayed coordinates only; it clears on disconnect.
- **Telescope controller:** disconnect manual motor control and the bridge,
  both Azimuth and Elevation are visible together. Each axis has its own **Current values from telescope** panel and **Read current values** button. The timestamp identifies the completed read; editable fields below are the proposed new settings, not live telemetry. An encoder-angle write changes that
  motor's coordinate origin, not its physical direction. Backlash entries are
  positive/negative compensation values, integers 0–99. Writes require stationary
  checks, explicit confirmation, acknowledgement and matching readback.

Other applications can observe hardware encoder/backlash changes, but those
changes do not create shared celestial alignment. They can invalidate existing
alignment assumptions. Local reference is also not a full multi-star sky model. Local offsets clear on disconnect or lost feedback; inactive applied-offset history is retained until the app closes. **Read Azimuth/Elevation position now** requests a fresh sample on the existing motor connection, even when periodic polling is off. The current encoder angle, sample age and operation status appear inside this window. Reads do not reset the idle-release timer. **Clear local references** resets only local offsets. Explicit reapply requires fresh feedback and confirmation that the telescope has not been power-cycled, moved manually or realigned. A connection loss cannot reliably identify a power cycle.
Actual encoder/backlash writes remain unverified on this telescope; readback has
been exercised. If a write reports uncertain verification, read again before
retrying—it may already have changed the setting.

Angle entries accept azimuth **0–360 degrees** (360 equals 0), and elevation
**-90 to +90 degrees**. Examples: `100.52`, `060.84`, `-60.31` (elevation only).
Leading zeros and surrounding spaces normalize. Up to five decimal places are
accepted. Units, commas, scientific notation, excessive precision, nonfinite or
out-of-range values produce an error before sending a setting. Writes round to
the nearest encoder count. These are coordinate ranges, not mechanical limits;
the suspected approximately -10-degree lower stop is not verified.

### Reading local-reference values without leaving the dialog

Open **Motor control → Controller Angle / Backlash Settings… → Local reference
(this app only)**. The dialog has **Connect Motors** and **Disconnect** buttons
for the same direct motor connection. Click **Connect Motors** there, wait for verified feedback, then **Read Azimuth position now** or
**Read Elevation position now**. Current encoder angles, sample ages and operation
status appear in the same window. A Read requests a fresh sample even with periodic
polling off; it does not move the telescope or reset the idle-release timer.
Wait for one axis read to finish before reading the other.

This works with both SkyQLink and Celestron module profiles over a direct motor
connection. It is unavailable during active bridging or in proxy diagnostics mode.
**Set local reference** affects only this app's displayed coordinates. It does not
write celestial alignment into the mount or another control application.

The controller-settings menu has one entry point on Motor control. Diagnostics
does not duplicate it. In **Telescope controller** mode, read one axis at a time,
watch **Settings operation status**, and wait for completion before the next read.
**New values to send (Apply to send)** identifies proposed edits, not readback.

### Backlash editing and retained changes

Each controller axis has absolute positive-direction and negative-direction
backlash fields. Both accept **0–99 whole-number controller units, not degrees**.
The direction labels do not permit negative absolute values. Spaces, leading
zeros and integral decimals normalize (`002.0` becomes `2`); fractions such as
`0.2`, negative absolute values, and out-of-range entries are rejected.

To adjust by a delta, read that axis within 60 seconds, enter signed whole-number
deltas, and select **Preview / apply backlash delta…**. The confirmation shows
current + delta = proposed value for each direction. For example, 10 - 2 = 8.
A result outside 0–99 is rejected. Before writing, the backend reads the source
values again and aborts if they changed. Reads and edits are separate actions.

**Last applied change** retains the confirmed request and verification status;
subsequent reads do not overwrite it. A partial/uncertain write is labeled as such.
The local reference panel separately retains the encoder reading, known position,
applied offset and timestamp, rather than changing its history as the scope moves.
No hardware-default reset is provided: zeros are not assumed to be factory defaults.

Celestron documents 0–99 backlash settings in its
[mount manual](https://celestron-site-support-files.s3.us-east-1.amazonaws.com/support_files/11068-11069_6SE-8SE_Manual_5lang_2023-Web.pdf).
This supports the UI range; actual COSMOS writes and persistence still require
hardware validation. Angle entries over five decimals currently reject with an
explanation. A user-confirmed rounding offer remains future work.

### Speed table and estimated degree jog

The table displays measured pulse-average degrees/second separately for each
axis, speed and direction, when a matching calibration configuration is present.
Use **Reload calibration** after generating a new file. **Estimate degree jog…**
converts the requested relative angle into a timed jog using the matching sample.
It sets direction-related duration guidance and the timed-jog duration; it does
not move the telescope. Press the appropriate direction to execute the jog.

The calibration-based estimate retains its conservative 0.1–2 second range; manually selected timed jogs allow up to 5 seconds. Ramps,
backlash and network delays affect accuracy. It is not an exact relative-angle
GOTO or a continuous tracking-rate calibration. Inspect actual encoder movement
afterward. A missing or different-endpoint profile cannot supply a reliable estimate.

## Control Bridge

This feature allows your local computer to create a proxy link between the
SkyQLink telescope and control software that uses modern Celestron Wi-Fi
connectivity/protocol. It relays commands and replies for one control application at a
time. The control application remains responsible for alignment and tracking.

There are two different addresses:

| GUI term | What it identifies |
| --- | --- |
| Telescope Wi-Fi interface IP address, at the top | The SkyQLink module that this computer connects to |
| This computer’s IP on the control-device network | The local adapter address on the network used by your astronomy app; not a MAC address or the telescope’s IP |

The first on-screen connection step follows the selected mode:

- **Direct / ad hoc:** join the telescope's SkyQLink network with this computer's
  telescope-facing Wi-Fi adapter; use `1.2.3.4:2000`. Follow Two Interface Mode for
  a control device on a separate shared LAN.
- **Infrastructure:** join the access point/LAN shared with the telescope. If your
  control application runs on another computer, tablet or phone, put that device
  on the same shared LAN. No separate control device is needed when the control
  application runs here. Enter/discover the telescope's assigned IP at the top.

Then choose where
your control application runs (e.g., SkySafari, CPWI, KStars/INDI, etc.):

- **On this computer:** no other computer is needed. Use the bridge address shown
  after startup. For local-only access, type `127.0.0.1` into the bridge IP box
  before starting, then configure the control app with `127.0.0.1` and port 2000.
  A bridge bound only to its LAN address does not also listen on localhost.
- **On another computer, tablet or phone:** join that device and this computer to
  the same shared LAN segment. In Local System Network Interfaces select this
  computer's adapter on that LAN, or enter its IPv4 address in the bridge IP box.
  Do not enter the other device's IP. The network must permit communication
  between devices. With two interfaces, this is the control-device LAN; the
  telescope-facing link is separate. This program relays telescope traffic,
  not general network bridging or Internet sharing.

Before starting, click **Disconnect** on Motor control if connected. Check that
all requested diagnostics, discovery, recovery and settings operations have finished.

Switch **Control Bridge ON in this program on this computer**. Wait for Bridge ON
and its address/port readback. No bridge needs to run on the other device. Configure
your control application's compatible Celestron Wi-Fi/AUX network connection with
that displayed bridge address and TCP port (normally 2000), not the telescope's IP.
In the tested SkySafari configuration, select Celestron WiFi and Access Point mode;
other applications have their own driver/settings menus. `localhost` always refers
to the device running the control application, so never use it from another device
to reach this computer. **Refresh Adapter IPs** only refreshes the adapter list.

The bridge also provides discovery on UDP 55555 and limited management on TCP
3000. Allow local-network firewall access; opening a local port does not prove
that another device can reach it.

On the managed Raspberry Pi deployment, a persistent supervisor owns TCP 3000
and keeps management/status available while the telescope is powered off,
rebooting or temporarily absent from Wi-Fi. The status explicitly distinguishes
the Bridge process from its upstream telescope state: `connected`, `connecting`
or `unreachable`, including the attempted endpoint, last error, retry count and
next retry delay. It exposes TCP 2000 only after the telescope stream and both
motor encoders have replied. Do not repeatedly restart a healthy supervisor
merely because the telescope is reconnecting; correct telescope power/network
availability and let the reported retry continue.

The raw `python -m bridge_mode` command remains a single relay process. The Pi
service wrapper uses `bridge_service.py`, which supervises and restarts that
relay internally without giving up the management endpoint.

### Connect CPWI through the Pi Bridge

CPWI needs the Bridge’s single motor-control client slot. The optical tracking dashboard holds that slot even after you click **Stop Tracking**. The Bridge resumes Wi-Fi discovery broadcasts when the slot is free.

1. Stop optical tracking and any active jog, slew or calibration. Disconnect any connected SkySafari or KStars/INDI mount client. Leave local jogging off. If the desktop **Motor control** tab has a direct telescope connection, click **Disconnect** there.
2. On a Pi running the optical tracking dashboard, run the following commands as the account that runs its user services. This temporarily takes the dashboard offline and releases its motor connection. Keep the Bridge running so it retains the upstream WiFly connection.

   ```sh
   systemctl --user stop telescope-vision-dashboard.service
   systemctl --user is-active celestron-bridge.service
   ```

   The second command should print `active`. To check for a remaining client, run `ss -Hnt state established '( sport = :2000 )'` on the Pi. With the default port, an empty result means the Bridge has no connected motor client.

3. Put the Windows computer on the Pi’s LAN. In CPWI, select **Connect → WiFi**. Open the dated log under **Documents → Celestron → CPWI → Logs** and check the address on the `Found WiFi module` line. It should match the **Pi’s Bridge listener**. Look for the mount firmware versions and `Mount Found` immediately afterwards. Discovery alone can also find the physical WiFly or an ESP32 simulator on the same LAN.
4. To return control, **disconnect in CPWI first**, then run `systemctl --user start telescope-vision-dashboard.service` on the Pi. Wait for fresh azimuth and elevation encoder feedback in the dashboard before resuming tracking.

**Verified December 7, 2026.** CPWI 2.5.9 on Windows discovered the Pi 5 Bridge as `AMW007` at `192.168.1.184:2000`. The Bridge held its upstream connection to the real WiFly at `192.168.1.231:2000`. CPWI read firmware `5.24` from both motor controllers and logged `Mount Found`. An earlier attempt selected the real WiFly directly while the Bridge held it and logged `Mount NOT Found`. Use the addresses shown by your installation. This run verified discovery and two-way mount communication. CPWI slewing and alignment remain untested on this route.

#### Use Celestron Firmware Manager through the physical SkyQLink

The **CFM pass-through to physical SkyQLink** option lets Celestron Firmware Manager (CFM) connect to the Bridge computer while the real WiFly handles identification, UART settings and handset firmware traffic. Standard Control Bridge mode provides an AMW007-compatible identity and management interface for telescope-control applications.

1. Finish telescope motion, disconnect CPWI or other control clients and release the telescope from the tracking dashboard. Stop any standard Bridge that owns the listener or telescope connection. On the tested Pi, the dashboard and standard Bridge run as user services: `systemctl --user stop telescope-vision-dashboard.service celestron-bridge.service`.
2. In the Bridge desktop application select the legacy WiFly endpoint, enter the **physical adapter's current IP** as the telescope destination, select **CFM pass-through to physical SkyQLink**, and turn the Bridge on. On a headless Pi, run `python bridge_mode.py --firmware-passthrough --bind <Pi-LAN-IP> --host <SkyQLink-IP>` from the Bridge installation using its Python environment. The desktop and command line start the same relay. Choose one.
3. In CFM select **Wi-Fi** and **Manual** discovery. Enter the **Pi's LAN IP**, TCP **2000**, then click **Seek Devices**. In the verified setup this was `192.168.1.184:2000` and the physical adapter was `192.168.1.231:2000`. Addresses can change after a restart. Pass-through uses manual discovery and leaves TCP 3000 closed. A CFM probe of 3000 followed by a return to 2000 is expected.
4. Check the first result. **SkyQLink at the Pi's IP** means the connection passed through the Pi to the real RN-171. **SkyQLink at the adapter's IP** means CFM connected directly. **AMW007 at the Pi's IP** identifies the standard compatibility Bridge. During the verified pass-through scan, CFM read WiFly `2.40-CEL`, NexStar+ `5.36.6210`, and Cosmos AZM and ALT `5.24.0`. CFM reports the three downstream devices on its `PTE_WIFI` link.
5. For an intended update, wait for discovery to finish, confirm the listed devices and keep the mount powered through programming and verification. After CFM finishes, use **Seek Devices** again to read the running versions. Both direct Wi-Fi and Pi pass-through tests installed 11 handset packages. CFM skipped both motor controllers because it found no matching Cosmos motor firmware.
6. Disconnect CFM and stop pass-through (turn the desktop Bridge off or press Ctrl+C in the foreground Pi process). Restart the normal Bridge and dashboard when telescope control should resume. Pass-through opens a fresh upstream connection for each CFM data connection. It sends no background encoder queries, heartbeat, local jog or shutdown Stop bytes into that stream.

See the [engineering record](engineering/CFM-WIFLY-AUX-PROGRAMMING.md) for the direct firmware result, the separate Pi pass-through results and the TCP-to-AUX sequence.

**Where the handset packages come from.** Celestron publishes the NexStar+ application, bootloader, databases and fonts in its Plus directory. Use CFM to select the packages for your handset. The directory is useful for checking filenames and versions against the update log. [Celestron NexStar+ firmware packages](https://software.celestron.com/updates/?CFM/Plus)

**Verified on the Cosmos 90GT.** CFM installed and CRC-verified all 11 NexStar+ packages through the Pi and physical SkyQLink. The handset application package was **5.36.6210**, and the bootloader was **4.1.3160**. Both motors reported **5.24.0** and CFM skipped them. The WiFly acknowledged restoration to 19,200 baud after programming.

**If CFM reports an incomplete update**, keep the mount powered and let CFM finish its retries. After the programming session closes, run **Seek Devices** in manual Wi-Fi mode. A handset listed with **Boot Version** is reachable in its loader. On this mount, a fresh Update from that state recovered an earlier interruption at package 4. If CFM is already programming or retrying a package, let it finish before starting another attempt. A complete run ends with all packages verified and installed.

#### If Celestron Firmware Manager cannot find a device in standard Bridge mode

Disconnect CPWI and keep the dashboard stopped to free the motor client slot. In Celestron Firmware Manager (CFM), check the connection type before selecting **Seek Devices**. Select Wi-Fi for the Pi Bridge. If using a manual IP, enter the Bridge’s displayed LAN address and motor port (normally TCP 2000). On Windows, CFM 3 keeps its connection settings in `%LOCALAPPDATA%\Celestron\CFM\Stable\linkConfig.ini` and its discovery logs in the adjacent `Logs` folder. A log reporting a search of COM ports means CFM used serial discovery. CPWI discovery and configuration were verified in standard mode. For handset programming, select the physical SkyQLink pass-through described above.

On December 7, CFM’s automatic Wi-Fi search received the Pi Bridge advertisement and logged `Foreign broadcast packet`. It then selected the physical WiFly at `192.168.1.231:2000`, where the socket reset while the Bridge held the telescope connection. Entering the Pi address in the default-IP field left automatic discovery active. For a direct discovery test, select manual Wi-Fi discovery, then check that the log’s `Connecting to Telescope at` line names the Pi before interpreting the result.

**Verified with CFM 3.0.6295 on December 7, 2026:** select Wi-Fi, **Manual** discovery, the Pi's LAN address (here `192.168.1.184`), TCP port `2000`, then **Seek Devices**. At 4:29 p.m. Pacific CFM identified the NexStar+ hand controller (5.34.2065), Cosmos_AZM (azimuth motor controller, 5.24.0) and Cosmos_ALT (altitude motor controller, 5.24.0), alongside the Bridge. These results cover discovery with the standard AMW007 identity.

The Bridge answers the data-port `hasEcho` probe when it observed the physical link echo a startup query. CFM then logs `linkHasEcho = true` and can recognize the real replies following the echoes. Earlier builds left that probe unanswered, and CFM rejected echoed motor requests as short replies. Discovery can still be partial: one scan missed the azimuth controller after a packet parsing error. If an axis is missing, let the scan finish, confirm the Bridge is connected, and repeat **Seek Devices**.

**Earlier firmware test in standard AMW007 mode.** At 4:30 p.m. Pacific, CFM requested handset bootloader entry, timed out reading application information at address 32768, and aborted before recording a handset erase or firmware write. After a restart the handset again answered its version query.

**Firmware directly through the physical SkyQLink.** Disconnect CPWI and release the adapter by stopping both the dashboard and the Pi Bridge. In CFM choose manual Wi-Fi discovery and enter the physical adapter's current LAN address on TCP 2000. The adapter answered at different addresses across resets in this test. Recheck its advertisement if discovery fails. At `192.168.1.231:2000`, CFM identified the NexStar+ and both Cosmos motor controllers. During Update it verified and installed the handset bootloader and application packages. It skipped both motors because there were no matching firmware files. Keep power and the CFM connection in place through the final result. [Captured sequence and AUX interpretation](engineering/CFM-WIFLY-AUX-PROGRAMMING.md)

CFM listed **WiFi Accessory (AMW007)** with **App version = 0.1.0.0** at the Pi address. That entry is the Bridge’s emulated Wi-Fi identity (`COSMOSBridge-AMW007-0.1.0.0, Python proxy`). CPWI separately detected the physical WiFly at `192.168.1.231:2000` advertising `WiFly Ver 2.40-CEL`. CFM’s AUX Wi-Fi probes at `0xB5` produced request echoes only on this installation.

#### Check the mount configuration in CPWI

In the verified session, **Mount Configuration** displayed Sidereal tracking, RA/Dec backlash compensation of 13/17, and autoguider rates of 85/85. The second panel showed cordwrap off, Custom Rate 9 on at 2.3°/s, and altitude slew limits off with displayed bounds of 0° and 90°. These screenshots capture the settings before later edits. Opening the panel is sufficient to inspect the values.

![CPWI Mount Configuration showing tracking rate, backlash, GoTo approach and autoguider rates](screenshots/cpwi-mount-configuration.png)

![CPWI Mount Configuration showing cordwrap, custom slew rate and altitude limits](screenshots/cpwi-mount-limits.png)

In the same session, CPWI sent several settings together. The Bridge recorded maximum-rate enable and value writes (`0x22`, `0x20`) to both motors, both directional backlash writes (`0x10`, `0x11`), and GoTo approach (`0xFD`). CPWI disabled azimuth cordwrap (`0x39`), then enabled it (`0x38`) and sent a 180° boundary (`0x3A`, payload `80 00 00`). The motors returned `01` to those writes. Altitude-limit programming and persistence after power cycling remain unverified. See the [earlier SkySafari packet capture](engineering/2026-11-17-skysafari-aux-observations.md) for the command comparisons.

### Local jogging while Control Bridge is ON

The Motor control tab remains available with an amber marker and a warning panel.
Local jogging starts **OFF**. With clear travel and the external app no longer
slewing, turn **Enable local jogging through bridge** ON and confirm the warning.
This attempts Stop, then waits for fresh position replies from both axes.
Use the arrow buttons or the configured keyboard controls; keyboard control must
also be ON. Hold-to-move stops on release and is capped at **2 seconds per press**;
timed jogs accept **0.1–5 seconds** (choices: 0.1, 0.25, 0.5, 1, 2, 3, 4, 5). O/P do not open or close a second motor connection
while the bridge is active. Controller angle/backlash settings remain unavailable.

**External commands have priority.** A conflicting external command first cancels
the local jog and attempts Stop, then passes through to the telescope. Position
reads continue normally. Unknown commands also interrupt local jogging rather
than being assumed harmless. If tracking updates repeatedly interrupt your jog,
pause tracking in your control application before trying again. Stop here does not
block future movement requested by the external app. The bridge never replays an
old local jog or pretends an external command succeeded.

Turn the local-jog switch OFF when finished; this attempts Stop and leaves the
external application connected. Switch Control Bridge OFF to close the telescope
connection. Missing feedback during a jog attempts Stop and temporarily locks the
jog buttons. The bridge can remain connected and forward external commands.

**Local jog feedback timeout (seconds)** is in the yellow bridge-jogging panel.
Default **2 seconds**, allowed **1–10**; click **Apply timeout** to apply immediately.
Longer values delay Stop after missing feedback. This changes only the bridge-local
jog watchdog, not direct Motor control, polling intervals, or the two-second limit
on a single jog. The applied value lasts for this GUI session. If local jogging
is OFF, clicking Apply timeout displays an OK acknowledgment explaining that the
value takes effect the next time local jogging through bridge is enabled; applying
a timeout does not enable jogging or start movement.

When both axes provide fresh readings consistently across a recovery window,
local jog buttons unlock automatically. The window is at least one second, or
the local-jog polling interval if longer. Both axes must provide new samples during
that window. Fresh means younger than the polling interval plus 0.6 seconds,
capped by the local-jog feedback timeout. **Previous motion is cancelled, never resumed.**
Press a direction again to move. Receipt freshness cannot establish the age of a
position measurement inside the adapter if it buffers replies.

**Restart local jogging** is red and enabled while bridge local jogging is ON;
it is grey while OFF or the bridge is not ready. Click it to switch local jogging
OFF for one second, then ON automatically. This attempts Stop and clears cached
feedback; fresh readings from both axes are required before moving. It does not
restart the bridge or reconnect the external application. Switching local jogging
OFF manually cancels a pending restart. Network failure can prevent Stop from
reaching the mount; verify physical rest if communication fails. Automatic recovery
and restart are covered by automated tests; live SkySafari coexistence remains
pending validation.

### Direct/ad hoc: why Control Bridge is disabled

When **Direct / ad hoc** is selected, Control Bridge cannot start until **Two
Interface Mode** is checked. A notice beside the disabled switch explains this
and tells you what to do. Checking the box does not create network connections:
configure both adapters in the operating system first, then select the correct
IPv4 address in the program.

1. Connect one compatible Wi-Fi adapter on this computer to the telescope's
   SkyQLink network. Use the telescope address `1.2.3.4`, TCP port `2000`.
2. Connect a second adapter to the network used by your astronomy app. Choose
   one arrangement from the table below.
3. Check **Two Interface Mode**. In **Local System Network Interfaces**, select
   this computer's adapter on the astronomy app's network. Its IPv4 address fills
   **This computer’s IP on the control-device network**. An address is required;
   do not select the adapter connected to SkyQLink.
4. Switch **Control Bridge ON**. In the astronomy app select Celestron WiFi /
   Access Point mode. If asked, enter this computer's displayed IPv4 address and
   TCP port. The app connects to this computer, which forwards commands to SkyQLink.

| Second adapter on this computer | How the control device connects |
| --- | --- |
| Ethernet to a router/access point | Phone/tablet uses that router's Wi-Fi; another computer can use Ethernet or Wi-Fi |
| Ethernet directly to a control device | Both ends need compatible IP/subnet settings configured outside this program |
| Second Wi-Fi adapter joining a router/hotspot | Phone/tablet joins the same network; local device-to-device communication must be permitted |
| Second Wi-Fi adapter providing a hotspot | Control device joins that hotspot; adapter/OS must support hosting it and be configured outside this program |

A phone or tablet does **not** require two Wi-Fi adapters in this computer when
Ethernet connects the computer to the phone's access-point network. Two Wi-Fi
adapters are an alternative when no suitable Ethernet path is available. The
SkyQLink-facing adapter must support its legacy ad hoc network; do not assume any
modern Wi-Fi adapter supports it.

Router/hotspot guest or client isolation must not block the astronomy app from
reaching this computer. Configure local firewall access for TCP 2000/3000 and
UDP discovery as described above. Networks should use non-overlapping subnets.

Internet access is not required for telescope control. This application proxies
commands; it does not join/merge network segments, enable OS network bridging,
create hotspots, configure DHCP, or provide routing/NAT. If you also want Internet
sharing from a third interface, configure that separately in your operating system
or router. Such setup is outside this application and is not required for the
basic telescope bridge. A third interface is an optional design, not a requirement.

Ethernet plus SkyQLink Wi-Fi has earlier hardware evidence; two-Wi-Fi, hosted-hotspot
and direct-Ethernet arrangements are described options, not newly tested setups.


ON reserves the telescope connection and disables Diagnostics and Wi-Fi provisioning.
Motor control remains available for optional mediated local jogging; its controller
settings are unavailable while the bridge owns the connection. OFF attempts Stop
on both motors and closes the bridge; consult acknowledgements in the log.
Reported positions use incoming replies. Optional polling and keep-alive controls
on Control Bridge can request missing samples, and local jogging requires safety
feedback through the same scheduler. See [recording and polling controls](#record-motor-positions-and-optional-idle-heartbeat).

SkySafari use has been tested in documented configurations. This is selected
discovery/management emulation, not a full modern-module replacement. Compatibility
with other applications and long-duration reliability remain unverified. If your
application already connects directly to the telescope, the bridge is unnecessary.
See [bridge details](../BRIDGE-MODE.md).

## Diagnostics and time settings

Disconnect motors/bridge and other controllers, then select **Run read-only
diagnostics**. Select a result row to inspect raw hex and the known interpretation.
Unknown replies remain unknown. A queried address does not prove that a focuser,
light, GPS or RTC is physically present. Missing optional devices can time out.
Available WiFly clock state, uptime/counters, timezone, time-server settings,
and responding AUX readings are reported; unset time is not a valid calendar date.

**Deep Diagnostics Read** starts unchecked and requires a warning confirmation. It
adds allowlisted reads that can be more intrusive to the shared connection; it
does not brute-force every command number. **Abort diagnostics** stops new
queries and retains completed results. The active bounded query and connection
cleanup can take time to finish. Coverage is described in [Diagnostic coverage](DIAGNOSTIC-COVERAGE.md).

**Time / Time Server Settings…** can test a common or custom server from this computer
and request that the WiFly module use its IPv4 address. Choose disabled, once at
startup, or every 2–1440 minutes; Sync WiFly from time server now requests an immediate synchronization.
A recent successful computer test is required before pushing a new server.
The telescope itself also needs a route to that server over UDP 123; a successful
computer test does not prove this. Saving to flash is optional and saves ALL
current WiFly RAM settings. Timezone is read-only because a supported setter on
2.40-CEL has not been established. Module time synchronization and writes remain
unverified on the telescope. These settings do not give the motor controller a
celestial alignment or enable autonomous sky tracking. No verified general CPU
site-location/time write endpoint is claimed.

## Logs and connection troubleshooting

Session events are saved under `~/.cosmos90gt/logs` by default, with a summary
when an operation finishes. `COSMOS90GT_DATA_DIR` can select another data directory.
**Open Saved Logs** opens the current recorded session. **Clear displayed log…**
asks for confirmation and clears only on-screen text, not saved files.
Review logs before sharing: redaction is not a reason to publish private network data.

Below the log, **Allow one Wi-Fi module restart if Connect Motors fails** permits
a single recovery attempt after initial motor verification fails. This is enabled
by default. Use it if you click **Connect Motors** but the program receives no valid response
from one or both motors. Leave telescope power on and disconnect other controlling
apps before retrying. It identifies the legacy
RN-171/2.40-CEL module, reboots it, checks both motor positions and retries the
connection if those checks succeed. It retains saved Wi-Fi settings; unsaved RAM
settings can be lost. It is not a factory reset or motion command. DHCP may assign
a new address; rediscover if the previous address stops responding. Uncheck it
to prevent automatic restart. A manual restart/recheck is also in Diagnostics.

| Symptom | Action |
| --- | --- |
| Intentional idle release | Reconnect; select a different idle period before the next connection |
| Missing motor feedback | Stop using movement controls; check power, other controllers and network; read the log |
| Keys do nothing | Set Keyboard control to ON, select Motor control, click the motor panel, verify connection before direction keys |
| Module not discovered | Match switch/mode/network; check DHCP address and firewall/client isolation |
| Bridge ON but app cannot connect | Use the computer's control app connection address, not the telescope IP; check firewall/profile |
| Settings write has uncertain readback | Read current values before retrying |

The feedback-delay root cause is unresolved. Retrying idle feedback improved
tolerance in a recorded stationary run; this does not prove a built-in 30-second
hardware timeout or reliable unattended control.

### Bridge works only after connecting Motor control first

Connecting Motor control first is **not a required setup step**. Control Bridge
performs its own motor startup checks. Direct Motor control and the bridge cannot
own the telescope connection simultaneously: switch Control Bridge OFF before
connecting Motor control, then click Disconnect on Motor control before restarting
the bridge. Also disconnect any other application connected directly to the adapter.

If that sequence appears to restore operation, it may reflect temporary recovery
from missing motor replies or closing/reopening the connection; coincidence has
not been ruled out. It does not prove Motor control initialized a missing alignment
or required telescope setting. Do not treat it as a guaranteed workaround.

If it recurs, stop jogging and check the telescope is stationary. Preserve the
bridge and direct-motor logs, and note the times and order of actions so startup
replies, timeouts and disconnects can be compared. Verify the telescope address,
power and network access before reconnecting. A successful startup check does not
guarantee uninterrupted feedback afterward.

## Generate the telescope configuration

`calibrate_telescope.py` is a standalone utility, not a GUI wizard. Its module
docstring and `--help` describe the operation. Run it with the same Python
environment as the application. Replace the example IP with your telescope's
current address and disconnect other controllers first.

Read current settings without requesting movement:

```console
python calibrate_telescope.py --host 192.168.1.231 --snapshot
```

This saves available settings such as backlash, positions and time-server
configuration, with raw replies and interpretations. `--deep` adds the diagnostic
allowlist. A current snapshot is **not factory defaults**. Only if you have
manually reset the device and intend to record that state, add
`--device-reset-confirmed`; it labels the snapshot as user-declared reset state,
does not reset anything and does not independently verify factory defaults.

To measure speeds, supervise the mount with at least 5 degrees of clear travel
in both directions on both axes, including cables, and run:

```console
python calibrate_telescope.py --host 192.168.1.231 --move --clearance-deg 5
```

**This command physically moves the telescope.** It uses positive/negative pulses
at rates 1–9, one axis at a time, at most one second each. It checks encoder
movement and Stop, aborts on uncertainty, and saves partial evidence. No automatic
return-to-origin follows a failure. Ctrl+C requests cleanup/Stop, whose delivery
can fail if the connection is lost. Maintain physical clearance and supervision.

Default output: `~/.cosmos90gt/telescope-calibration.json`. `--config PATH`
chooses a different file. Writes are atomic, retain a `.previous` backup, and keep
baseline history. A snapshot preserves rate samples. A movement run or
`--import-report FILE.json` replaces the current calibration with the new report's
valid samples and preserves the previous calibration/history. Profiles identify the WiFly adapter by its full MAC address, not its changing IP.
After DHCP changes the address, run Diagnostics or `--snapshot` at the new
address to verify the same MAC and update the saved address. A different MAC
is rejected. Older profiles migrate an identity only from a recorded successful
`get mac` reply; an SSID suffix is never used as a unique key. The MAC identifies
the adapter, not a mount serial number: recalibrate if the adapter moves to another
mount. Do not apply one telescope's measurements to another.

The GUI reads the default configuration for its speed table and estimated jogs;
if you used a custom path, place the reviewed profile at the configured data
directory's default filename to use it in the GUI. The configuration records
observed values; it is not an automatic restoration script. No snapshot is pushed
back to the telescope automatically.

## Optional automation

The [MCP interface](MCP-CONTROL.md) exposes backend operations without screen
automation. The [tracking plan](TRACKING-DESIGN.md) separates implemented simulation
and experimental native control from future Orbitron/TLE/launch producers.
Native streaming is unverified on this device and disabled by default. Do not
interpret this interface as a completed ISS or rocket tracker.

Each copy button names its source: **Copy status message**, **Copy motor table**,
**Copy diagnostics table**, **Copy selected reply**, **Copy network adapter table**,
and **Copy Network Transfer Log**, for example. Table copies contain headings and quoted
tab-separated cells for direct Excel paste. Free-form messages/logs remain plain
text. Copying neither clears the display nor includes hidden password fields.

**Clock semantics:** Test from this computer queries the selected server; it does
not set either clock. Sync WiFly from time server now asks WiFly to synchronize with its configured
SNTP server, not the PC clock. The server timestamp includes date and time; the
RTC is UTC-based Unix seconds. The application does not add a timezone offset.
WiFly documents Zone=7 as UTC-7 for its displayed clock, not an automatic daylight-
saving rule. Calendar UTC is derived from RTC; raw Time text is kept separate.
Custom 2.40-CEL display/synchronization behavior still requires live verification.
See [WiFly manual, section 3.11](https://ww1.microchip.com/downloads/en/DeviceDoc/50002230B.pdf).

Button naming: a trailing ellipsis (**…**) means another dialog or confirmation
opens before the action is completed. Immediate actions such as Read current
values, Disconnect, STOP and Copy to Clipboard have no ellipsis.


### Read current WiFly settings and compare clocks

In **Diagnostics > Time / Time Server Settings…**, click **Read current board
settings and clock**. Disconnect Motor control and turn Control Bridge off first;
leave telescope power on. This reads settings without writing or requesting sync.
The scrollable snapshot shows the board's server, mode, zone, reported time,
uptime, restart/wake counts and RTC/RAW counters, followed by PC local/UTC time,
WiFly UTC and the same timestamp in the PC's local timezone. **Copy clock/settings table**
includes this readback. Refresh explicitly; this is not a continuously ticking clock.

The difference is WiFly minus PC time, calculated from RTC Unix seconds in UTC.
No zone correction is applied twice. An unset clock, missing date or invalid RTC
gets an explanatory message instead of an invented date. Differences exceeding
24 hours are flagged. This is an approximate comparison, including network delay
and one-second clock resolution; it does not establish that the PC clock is correct.

**Sync WiFly from time server now…** asks the module to fetch its configured
server. **Set WiFly clock from this computer…** is visibly disabled pending
verification of the custom firmware's clock-write command. PC clock copying is
not implemented; neither existing action changes the computer clock.

Uptime observations from diagnostics and this dialog are compared within the
current app session for the same adapter MAC. A falling uptime or changed restart
count clears active local references and warns in Motor control and the log;
time-dialog readbacks also show the result. History remains inactive. This is
possible adapter-reset evidence, not proof of motor-controller power loss.
Rollover cannot yet be distinguished reliably on this firmware. No additional
WiFly polling interrupts motor traffic; no warning can occur without a new sample.

### Planned SkySafari time/location investigation

The vendor says time/location are always sent with Celestron Wi-Fi connections,
but this does not identify a WiFly clock-write command. Capture a controlled
connect through Control Bridge and compare fresh WiFly reads before and after.
Bridge logs already retain valid AUX frames in both directions, with source,
destination and command bytes available in the raw packet. Non-AUX traffic is
not retained as a complete byte capture; absence from these logs is not proof
that nothing was sent. Distinguish requests, matching replies and persistent
readback. Keep other controllers disconnected and do not align or slew during
this observation. Full sanitized transport capture remains an investigation task.


Motor control shows the loaded profile name and its configuration filename,
`telescope-calibration.json`. **Profile file details…** shows the full
resolved path, format and schema version, with **Copy profile file details**. The Motor
control table copy also includes the profile and configuration path. The file
contains structured JSON, not a proprietary format; it holds device identity and
calibration evidence. Loading it does not push settings to the telescope. After
updating the file, click **Reload calibration**. If no usable profile is loaded,
the GUI identifies the expected filename rather than claiming calibration is active.


### Editing the JSON keyboard map

Merge this object into the existing profile without replacing its other fields:

```json
"keymap": {
  "elevation_up": "i",
  "elevation_down": "m",
  "azimuth_left": "j",
  "azimuth_right": "l",
  "stop": "k",
  "connect": "o",
  "disconnect": "p"
}
```

All seven actions must be present. Each uses a distinct single letter A–Z; case is
normalized. Missing actions, duplicate letters or unsupported keys disable the
optional keyboard controls. No hardcoded letter-key fallback is applied. The
[example JSON fragment](../examples/keymap.example.json) is not a complete telescope
profile. **Reload calibration** reloads both calibration and keymap, stops active
keyboard control and returns the rocker to OFF. Calibration updates preserve an
existing keymap. The **Esc key** remains a fixed Stop control while the main window
is active, independent of the profile. Removing the keymap does not remove Esc.

### Measured slew rates and clearer status displays

The main Motor control page no longer embeds the nine-row rate table. Click
**Measured slew rates…** to inspect it. The button is disabled without usable
profile measurements; partial datasets show blank cells for missing measurements.
The dialog identifies the source profile and shows speed plus four separate
columns: azimuth positive/negative and elevation positive/negative, in degrees
per second. These are measured pulse averages, not guaranteed tracking speeds.
**Copy CSV to Clipboard** uses commas and CSV quoting. **Copy table for Excel**
uses tabs for direct spreadsheet paste. Neither operation commands motion.
Reloading calibration closes an old rate dialog so it cannot appear current.

The shaded **Connection status:** box beside Connect Motors/Disconnect contains
feedback, not a button. **Current operation status** above the transfer log is a
separate labeled message area; **Copy status message** copies that message only.
Tab height follows the selected page to avoid the blank block caused by reserving
space for a larger inactive page. Tabs and section headings use larger bold type.
For mouse movement, select **Hold to move**, put the pointer over an on-screen
direction button, and hold the left mouse button. Release the mouse button to stop.

### Selecting the bridge network address

On a shared infrastructure network, the telescope, bridge computer and control device use the same local network. The address field may be left blank: the program uses this computer’s adapter used to reach the telescope. Select an adapter in the table or enter its IPv4 address to choose explicitly.

In Two Interface Mode, the address field must not be blank. Select or enter this computer’s IPv4 address on the network used by the phone, tablet or other control computer. The bridge needs this address to accept connections from that network and forward commands to the telescope. Do not select the adapter connected directly to SkyQLink. Configure the adapter’s network connection in the operating system first; selecting it in the app does not connect it to a network.

Wi-Fi provisioning uses **Infrastructure / Router Wi-Fi Settings** for new values.
**Connect & Read Settings** reads the stored SSID and network configuration without changing them; the **Settings read from telescope** panel shows the SSID in bold, separately from instructions and editable fields. Full replies appear in the Network Transfer Log. Password fields are redacted before display and saving; provisioning logs do not provide password recovery. **Show password** reveals only entered text. Password recovery through other tools is unverified for RN-171 / 2.40-CEL.

For the original SkyQLink RN-171, use the physical slider **LEFT** for Direct/ad hoc: connect this computer to SkyQLink-xx and read at `1.2.3.4:2000`. Use **RIGHT** for Infrastructure: connect this computer to the telescope’s current network and discover its assigned IP. Power OFF before moving the slider, then power ON. The app’s mode selector does not move the switch or join Wi-Fi. Readback describes stored settings, not a sensed physical switch position.

Adapter-generation terminology: **Celestron Version 1 Wi-Fi — SkyQLink RN-171** uses `SkyQLink-xx`; **Version 2 and later Celestron Wi-Fi** use `Celestron-xxxx`. The current provisioning workflow and LEFT/RIGHT switch instructions apply only to the Version 1 RN-171 / 2.40-CEL. Use model-specific connection and provisioning instructions; a network name alone does not verify device capabilities. Modern provisioning is now a separate experimental TCP 3000 form; see the modern-module configuration section below.

### Wi-Fi address and port reference

Version 1 — SkyQLink RN-171: Direct / ad hoc normally uses 1.2.3.4, TCP port 2000 for telescope commands. WiFly settings are read through command mode on that same TCP connection. For one read-only report of WiFly settings, AUX firmware and mount configuration, use **Diagnostics → Dump configuration & versions**. [Dump contents](DIAGNOSTIC-COVERAGE.md#dump-configuration-and-versions)

The [desktop diagnostic command list](DIAGNOSTIC-COVERAGE.md#wifly-output-commands-available-in-the-desktop-app) identifies all 14 normal and 10 additional deep reads. See the [RN-171 command-mode reference for this adapter](engineering/CFM-WIFLY-AUX-PROGRAMMING.md#rn-171-command-mode-coverage) for the observed commands, expected replies, and how CFM changes UART speed. Do not assume newer-adapter management or discovery ports are available on Version 1.

Version 2 and later — Celestron Wi-Fi / SkyPortal: the established direct-connect convention is also 1.2.3.4, TCP port 2000 for telescope commands. TCP 3000 is used for configuration/management; UDP 55555 (five 5s, not 5555 or 5000) is used for discovery advertisements. Availability depends on the adapter and firmware; these are reference defaults, not a guarantee for every future model.

Infrastructure: use the adapter’s actual address assigned by your router, for example 192.168.1.x or 10.0.0.x; the subnet and address depend on your network and may change. Do not use 1.2.3.4 unless that is the address actually configured.

Control Bridge: control software connects to THIS COMPUTER’s selected local-network IP, normally TCP 2000. The bridge also provides TCP 3000 management and UDP 55555 discovery; it forwards telescope commands to SkyQLink on TCP 2000. UDP 123 is for optional WiFly time-server requests, not telescope control or discovery.

Protocol references: [ESP SkyPortal implementation](https://github.com/alex-vg/esp-skyportal-module), [HomeBrew Wi-Fi implementation](https://github.com/g7ltt/Celestron-GPS-WiFi-BT-Interface/blob/main/esp32_wifi-V3.8.ino). These community implementations document the established newer-adapter conventions; they do not certify every Celestron hardware revision. Bridge defaults are implemented in `bridge_mode.py`.

For KStars/INDI address selection and connection ownership, see the optional [KStars application note](KSTARS-BRIDGE-NOTE.md).

In Control Bridge, click an adapter row in **Local System Network Interfaces** to fill the IP box automatically, or type this computer’s IP on the control device’s network. Do not enter the telescope IP in that box. **Bridge status** is a shaded readout. The second-interface options are grouped separately: they apply to Direct/ad hoc or deliberately separate networks, not an ordinary shared infrastructure connection. The **Applies to all options** note explains that telescope control needs no Internet; hotspot/Internet sharing setup belongs to the operating system.

The bridge IP is this computer’s address on the same network as the system (computer, tablet or phone) running your control software (e.g., SkySafari, CPWI, KStars/INDI, etc.). These are examples; check the validation record for each tested configuration. Use this computer’s address on the network where that software is running. For example, SkySafari on home Wi-Fi connects to this computer’s home-network address, not its SkyQLink-network address. Type that address in the bridge IP box, or click the matching adapter row to fill it automatically.

Use this system’s IP on the network shared with the device running your control software. If that software runs on this same system, use localhost (`127.0.0.1`) when the bridge is explicitly bound there, or use the specific IP shown by the bridge. A LAN-only listener does not also accept localhost connections.

For an ordinary shared infrastructure network, leave the **Two Interface Mode** checkbox **unchecked**. For a direct SkyQLink connection bridged to a separate control-software network, **check** that checkbox and supply the bridge computer’s IP on the control-software network.

### Pi desktop and optional control clients

See the [desktop installer and zoom actions](RASPBERRY-PI-DESKTOP.md#portable-desktop-installer-and-zoom-actions), [start/stop guide](TELESCOPE-CONTROL-START-HERE.md), and optional [KStars application note](KSTARS-BRIDGE-NOTE.md). Celestron AUX is a device tab in KStars' INDI Control Panel. Manual alignment uses eyepiece centering and Sync; no camera workflow is included.


## Technical appendix: interpreting external application traffic

The bridge log retains raw AUX hexadecimal bytes and adds a parenthesized
interpretation for known commands: firmware and position reads, GoTo, tracking
rates, movement/Stop, backlash, and cord-wrap commands. Unknown commands or payload
meanings are explicitly left unknown. An echoed request is not a device reply;
a reply is not proof of physical movement, permanent settings, or sky alignment.

The [SkySafari AUX observation record](engineering/2026-11-17-skysafari-aux-observations.md)
lists observed addresses, command IDs, payloads and decoded values, including
commands without GUI controls and unknown commands reserved for later research.
It also records the absence of recognized encoder-reset/time/location writes in
the reviewed capture, without claiming those features cannot exist.


**Control Bridge has no inactivity cutoff**, for either the control connection or
management connection. Quiet clients remain connected. The idle-release preference
applies only to the direct Motor control connection. Explicit disconnects, socket
failures, and bounded local-jog/feedback safeguards remain in effect. The former
15-second control and 10-second management cutoffs were removed on November 18. Startup accessory probes
can also delay connection: the observed SkySafari sequence spent about 36 seconds
retrying nonresponding accessories. See the observation record for startup order,
shutdown handling and evidence limits.


A later screenshot/reference comparison identifies the GoTo-approach write command
and records candidate maximum-slew-rate commands. Their uncertain scaling and
readback field order remain qualified in the engineering note; no GUI controls
were added for those candidate commands. Menu visibility alone does not establish
onboard enforcement of slew limits or storage of alignment/hibernation settings.


### Bridge forwarding and timestamped motion records

The bridge forwards complete AUX client frames and telescope reply bytes before
packet logging/interpretation and screen updates. A separate event worker writes
logs and supplies UI events. TCP_NODELAY disables small-packet batching on local
bridge TCP sockets. This reduces avoidable overhead; it is not a measured guarantee
of end-to-end latency or tracking accuracy. AUX framing and local-jog arbitration
still precede client-command dispatch.

Events retain UTC and monotonic timestamps captured when queued after forwarding,
not when the disk writer later flushes. They identify bridge observations, not the
exact instant a motor executed a command. Encoder replies can reconstruct sampled
raw-axis motion, while commands describe intended motion. Do not treat either as
aligned celestial coordinates without a valid alignment model.

If the worker backlog reaches 8192 queued events, high-volume packet/readback
telemetry may be omitted to keep relay traffic moving. An explicit warning and
final dropped-event count identify incomplete recordings; lifecycle/safety events
are retained. CSV/JSON recording export is available; plotting and trajectory replay are not implemented. Keep
original logs and distinguish gaps, clock changes, resets and reconnections.


### Record motor positions and optional idle heartbeat

Open **Control Bridge → Connection keep-alive and motor-position polling**.
These two options share one scheduler and one telescope connection:

- **Poll and record motor positions**: OFF by default. Check it, enter the number
  of seconds between motor-position reads, then click **Apply intervals**. The
  default is 1 second; 5 means one sample about every five seconds, and 0.2 means
  up to five per second. The accepted range is 0.2–300 seconds. Smaller intervals
  add traffic; start with 1–10 seconds. Incoming position replies are reused;
  requests are added only for axes whose samples are missing. This records motion
  caused by external AUX controllers even when their commands do not cross Wi-Fi.
- **Keep connection alive (heartbeat)**: OFF by default. Check it and set the
  quiet interval (1–300 seconds, default 5), then click **Apply intervals**.
  Communication in either direction or a scheduled position read resets the quiet
  timer. This does not send duplicate requests alongside position recording.

The defaults above apply to the standalone desktop Bridge. The Pi service
starts with the same heartbeat enabled at two seconds and supports per-profile
settings. Its supervised recovery is described in [Bridge mode](../BRIDGE-MODE.md).

Both controls apply with or without a connected control application. There is no
separate automatic one-second polling loop or three-missed-polls bridge shutdown.
Both unchecked means no optional position queries; received replies are still
logged. Startup still verifies both motor controllers before declaring the bridge
ready. Discovery broadcasts are separate from motor polling. If no control app is
requesting positions and all polling/jogging options are OFF, the last readback
will age and show STALE. That is expected: it means no recent measurement, not
proof of a disconnected transport. Enable position polling for current readbacks.

**Local jogging safety exception:** enabling local jogging in Motor control requires
fresh encoder feedback at a 0.4-second interval, even between jogs so the buttons
are ready. This uses the same scheduler, reuses external replies, and waits for
pending position queries instead of injecting duplicates. It can override a slower
recording interval. Turn local jogging OFF when using only SkySafari or another
control app to avoid these extra safety reads. Active jogging still attempts Stop
if feedback becomes stale; heartbeat settings cannot disable movement safeguards.

Checkbox changes also apply the displayed intervals. A validation message indicates
when a change was rejected. Settings last for this app session, not in hardware.
Configure them before starting the bridge or adjust them while it runs. Polling
intervals cannot change the external application's own query rate.

Intervals are best-effort sample spacing, not exact hardware execution timestamps.
Subsecond sampling is experimental on RN-171; use 1–10 seconds initially. Only one
bridge-generated read per axis is outstanding at a time; pending external position
requests also suppress injected reads. External commands are always forwarded. A missing reply is reported
as a gap after two seconds rather than a fabricated position or a flood of retries.
Replies are logged with actual observation timestamps, encoder counts and raw motor
angles. Software cannot recover motion between samples without making assumptions.
No successful heartbeat or position read proves physical stop, celestial alignment,
or immunity to connection failures. Replies to injected reads are forwarded to the
control app; compatibility with each app requires testing.


### Export packets, measured positions or both

On **Control Bridge**, click **Export bridge recording…** below the bridge log.
Choose an `events.jsonl` file (the latest operation is prefilled), or choose the
logs folder to include multiple sessions. Click **Refresh available range** to
display the earliest/latest times and prefill the start/end date-time fields.
Edit these to the desired range; values outside the displayed bounds are rejected.
The end includes the entire selected second. There is no whole-day minimum. Then choose **Wi-Fi packets and commands**, **Measured
motor positions**, or **Both in one timestamped file**. Select CSV or JSON and **Local time with UTC offset** or **Unix time**, then click
**Export…** to choose the destination. This copies data; it does not move the mount
or change/delete the source log. Exporting an active recording is a snapshot of
already-written data; stop the recording normally first for a finalized capture.

CSV uses one header row and conventional quoted fields, with UTF-8 BOM for Excel.
The first data row has `record_type=export_metadata`; subsequent records have type
`packet`, `position` or `status`. JSON has `metadata` and `records` fields and schema
version 1. Both include session identifiers, original source line numbers, UTC and monotonic seconds,
encoder counts/raw angle degrees for position records, and source/destination,
command, payload, full hex and interpretation for packet records. `details_json`
preserves the original event, including fields not represented in dedicated columns.
Status/gap/reconnect notices remain in all three selections. Metadata includes a
SHA-256 for each source snapshot and any partial-final-line warning.

Use `record_type=position` to construct measured motion and `record_type=packet`
to examine observed commands/replies. Positions do not identify which external
controller caused a movement. Do not treat requested GoTo targets as measured
positions, or raw encoders as aligned sky coordinates. The exporter does not
interpolate gaps, unwrap angles, combine different clock sessions, create plots,
or replay a trajectory; those remain separate analysis tasks.

Offline command examples (no telescope connection required):

```console
python -m export_recording events.jsonl motor-positions.csv --select positions --format csv
python -m export_recording events.jsonl wifi-packets.json --select packets --format json
python -m export_recording events.jsonl combined.json --select both --format json
```


Time is explicitly labeled: local output uses `timestamp_local_iso8601` with the
per-event UTC offset; Unix output uses `timestamp_unix_seconds_utc` (seconds since
1970-01-01T00:00:00Z). Metadata names the selected convention. Date/time bounds in
the GUI are shown with this computer's local offset, independent of export choice.
Across sessions, records are ordered by UTC and retain their source session;
monotonic times from different boot sessions are not assumed comparable.

### SkySafari disconnects when switching away from the phone app

In the 2026-11-18 test, the user observed that switching away from SkySafari
closed its connection. The bridge log recorded `control app closed its TCP stream
(EOF)` while the bridge remained running. This is consistent with app/background
lifecycle behavior; it does not identify whether SkySafari or iOS initiates it.
Keep SkySafari in the foreground for a controlled idle comparison. A bridge
heartbeat cannot keep a socket open after the phone closes it. The bridge currently
attempts Stop on client disconnect and waits for a new connection; reconnecting
does not replay old motion commands or establish alignment. Long-duration tracking
through app switches has not been verified.


### Direct motor connection: keep-alive and idle release

Before clicking **Connect Motors**, use **Direct motor connection settings**:

- **Keep connection alive** defaults ON, reading both encoders every 1 second
  while idle. Enter 1–300 seconds; larger values reduce idle traffic. This uses
  the existing motor polling loop, not a second heartbeat. Uncheck it to stop
  idle reads; startup and movement feedback checks still run. Idle readings will
  age, and connection faults may only be detected on the next operation.
- **Idle release** defaults to **30 seconds** without movement activity. Choose
  10/20/30 seconds, 1/2/5 minutes, or **Never**. Keep-alive does not extend this timer.
  Never keeps the connection until you click Disconnect or a fault releases it.
  Beyond 30 seconds or Never with keep-alive can keep the adapter occupied and
  lock out other control apps. Disconnect before switching to another app.

These settings apply on the next direct connection. They are greyed out while
connected and whenever Control Bridge is active, even with local bridge jogging
ON. Their saved selections return when the connection is released. Configure bridge
polling on Control Bridge instead. No setting guarantees a persistent Wi-Fi link
or bypasses movement feedback safety checks.

Before a direct jog, the worker reads **both encoders** even if keep-alive is OFF
or the idle readback is stale. If either reply is missing, no movement command is
sent. Idle polling interval changes therefore do not bypass this safety check.

The entire Direct motor connection settings section dims together while unavailable,
including its heading, labels and explanation. When editable, all fields remain
available: the interval can be prepared even with keep-alive unchecked, but is used
only when that checkbox is checked. Click Connect Motors to apply the displayed
settings; Enter is not required. To change an active direct connection, Disconnect,
edit, then Connect Motors again. Bridge controls remain separate.

The section subtitle is **Applied on next connection**: the settings take effect
when Connect Motors opens a new direct connection, not immediately while editing.


The Control Bridge tab always carries a status marker: **green** after startup
checks succeed, **red** when OFF, starting, stopping or faulted. It remains visible
while another tab is selected. The Motor control tab retains its **yellow** marker
while operating through the bridge. Green indicates bridge readiness, not proof
of alignment, tracking accuracy or uninterrupted motor feedback.


Discovery distinguishes this program's **software proxy** from physical WiFly
hardware. A recognized proxy is labeled **COSMOS software proxy — not a physical
module** and identified on its management port without opening its motor-control
connection. Selecting it leaves the hardware target unchanged; use the proxy
address in your control application. Unidentified AUX endpoints remain labeled
hardware-or-proxy unknown. See the [proxy identity protocol](PROXY-DISCOVERY.md)
for fields, compatibility limits and future ESP32 integration considerations.


### Seeing which bridge polling settings are active

Control Bridge shows **Current polling source** beside its heartbeat/position
controls. One scheduler reuses incoming readings and suppresses duplicate queries.
Local jogging requires feedback at the configured local-jog interval (default 0.4 seconds) even when both optional boxes
are unchecked. Heartbeat waits while other traffic supplies activity, then supplies
quiet-period requests as configured. Turning local jogging OFF preserves the
selected heartbeat and position-polling settings; with both unchecked there are
no periodic bridge-generated position queries. Actual replies may arrive later
than the target interval because of communication delays or pending requests.

While bridge jogging is ON, a shaded summary beside **Direct motor connection
settings** on Motor control shows applied heartbeat ON/OFF and quiet interval,
position polling ON/OFF and interval, and the local-jog feedback target. Change
these settings in **Control Bridge**. Direct connection controls remain disabled;
the summary is readable. Unapplied interval edits do not change the readout.

The encoder-age display marks readings **STALE** after the longer of **10 seconds**
or **the active polling interval plus 3 seconds**. It uses the shortest configured
active request interval (local feedback, position polling or heartbeat), or the
active direct connection's heartbeat interval; without polling, it uses 10 seconds.
Examples: 1-second polling means 10 seconds; 15-second polling means 18 seconds.
This is a display freshness threshold, not the local-jog motion safety timeout.
External app traffic can keep a connection active without requesting positions;
an old encoder value can therefore correctly become STALE on a live connection.


### Adjusting local-jog feedback traffic

In **Control Bridge → Connection keep-alive and motor-position polling**, set
**Local-jog feedback polling interval** and click **Apply local-jog interval**.
Default **0.4 seconds**; allowed **0.2–5 seconds**. This applies immediately to the
shared scheduler while bridge-local jogging is ON, or is saved for its next enable.
It does not start movement. The setting lasts for this GUI session and is repeated
in the Motor control polling summary.

Start at 0.4s. To reduce position-query traffic, try a longer interval such as 0.8s
or 1s. Faster polling increases traffic and can worsen adapter delays. The interval
must be shorter than the **Local jog feedback timeout** in Motor control. To use
an interval of 2s or more with the default 2s timeout, increase that timeout first;
increasing the timeout delays the protective Stop after missing feedback. The app
rejects conflicting settings rather than silently changing the other value.

Optional position polling, heartbeat requests and external control applications
can still supply faster traffic. Shared reads are reused; this setting does not
throttle the external application. Lower traffic is a tuning option, not proof
that the adapter's latency or disconnect problem has been fixed. Automatic lock
recovery accounts for slower polling and never resumes an interrupted jog.

After a direct idle release or other disconnection, retained encoder readings show
**NOT LIVE — disconnected**. Keep-alive does not defeat idle release; select Never
before connecting if you intentionally need persistent direct ownership. STALE
on a connected session describes missing recent readings, not necessarily a lost
network connection.


In direct Motor control (Control Bridge OFF), **Poll motor positions (keep
connection alive)** is the encoder-polling control; no second polling loop is
needed. Its interval and idle-release setting are applied on Connect Motors.
The shaded status reports the current session's applied values, or explicitly
says polling is stopped when disconnected. A checked box after idle release is
a saved preference, not an active connection. Select Never idle release before
connecting if you need persistent direct polling. Controls are disabled during
bridge ownership; use the Control Bridge settings in that mode.


The Network Transfer Log shows this program's outgoing AUX queries/commands as raw hex
followed by a known-command interpretation in parentheses, including encoder
polling, plus operation status. Received motor replies update the readouts and are
saved rather than displayed as outgoing actions. The Control Bridge log includes
both this program's actions and forwarded external-app traffic, plus telescope
replies. External packets and replies are not duplicated into the Network Transfer Log. Unknown commands/payloads remain explicitly unknown or
unverified. A decoded Stop request describes what was sent, not proof the mount
stopped; use encoder feedback for that. Full received byte streams, including
unmatched traffic, remain in the saved session log.


The Network Transfer Log also labels lifecycle events such as **Idle Timeout**, missing
feedback, restored feedback and connection settings. Locally generated bridge
queries, moves and Stop commands appear there; forwarded external packets do not.
The Control Bridge log includes both, with source/destination IPs and labels for
**This control app**, **External control app**, and **Telescope**. A telescope packet is
marked forwarded only after a successful client socket write; otherwise it is
shown as received by this program and not forwarded. These are network routes,
not proof of which request caused a reply: AUX has no transaction IDs, and echoes
can resemble requests. Origin/route fields are included in new CSV/JSON exports;
older recordings without those fields retain blank values. IP metadata stays in
local logs unless the user exports or shares it.

Controller settings now include [cord wrap, per-axis GoTo approach and travel-limit availability](INTERFACE-MODES.md#cord-wrap-goto-approach-and-travel-limits). Readback determines which controls are enabled; these writes have offline verification, not new physical-mount validation.


### HomeBrew and alternative interfaces — research checkpoint

See [alternative interface findings and ESP32 implementation plan](HOMEBREW-INTERFACES.md).
Our ESP32 remains a Celestron-compatible module project with optional extensions.
HomeBrew location support is an unverified, opt-in developer prototype; GUI/MCP
integration and physical device validation remain pending.


## Modern-module Wi-Fi configuration (experimental, 2026-11-18)

The Celestron module profile now has SSID, masked password, network security,
Read module Wi-Fi settings, and Apply & Save Router Wi-Fi Settings controls.
Disconnect Motor control/Control Bridge and finish other operations first.
Read obtains the SSID, not the password. Enter a password before Apply; an
explicit Open selection requires an empty password. Personal encryption is
negotiated automatically using a method supported by both device and router.
This is not a claim of WPA3-only, WEP or Enterprise support. Quotes, backslashes
and control characters are currently rejected rather than guessing escaping rules.

ESP32 firmware 0.2.3 introduced staged Wi-Fi configuration using the captive portal's saved record. Version 0.2.2 uses the portal. The current 0.3.4 bench firmware has been compiled, uploaded and tested with both Bridge profiles.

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

The original provisioning checks covered eight mocked backend tests and two GUI tests. Credential changes, network recovery after provisioning and commercial-module interoperability still need separate hardware acceptance. See [bench validation](../hardware/esp32-simulator/README.md#hardware-acceptance-on-december-3-2026).

The captive portal remains an optional alternative on supported emulated modules.


## Module selection and bridge restart

Choose a discovered module and review the recommended communications profile.
The Apply Module & Profile button turns red while changes are pending; operation
tabs remain disabled until Apply or Cancel. Green means the current profile is
applied, not that a telescope connection has been verified.

Restart Bridge Connection disconnects the astronomy app, requests Stop on both
axes and waits for bridge shutdown. With complete Stop acknowledgments it waits
one second and starts a new bridge; local jogging remains OFF. Incomplete Stop
replies cancel automatic restart and show recovery instructions. This operation
does not power-cycle the telescope or replay movement. It applies only to SkyQLink.

GoTo approach controls appear under Controller Angle / Backlash Settings >
Telescope controller > Cord wrap / GoTo approach / limits. Both physical profiles
use the same AUX controller commands. Azimuth (RA/E–W) and Elevation (Dec/N–S)
have Default/Reversed choices. These are provisional labels for positive (0) and
negative (1), not verified SkySafari defaults or a factory reset. Raw meanings
remain in readback and confirmation. They do not reverse manual jog buttons.

### Modern-profile position readout and keep-alive

For the **Celestron module** profile, Diagnostics contains **Motor polling /
keep-alive and recording** and **Latest motor-position replies from the telescope**.
The readout shares the Motor control values, including sample age; it does not
create extra requests. Control Bridge is disabled in this profile. Enable polling
and choose 1–300 seconds while disconnected, then Connect Motors to apply. The
same requests record positions and keep the connection active. Idle release on
Motor control still applies and is not reset by polling. Proxy diagnostics mode
does not enable direct motor polling or movement.

Bridge link confirmation uses incoming valid telescope AUX traffic, including
encoder replies, independently of the per-axis jogging safety checks. With
heartbeat enabled, the confirmation window is its applied interval plus three
seconds for the reply; without heartbeat it is 60 seconds. Silence makes the
indicator orange; a terminal bridge failure makes it red. Outgoing commands and
echoes of this app's requests do not confirm the link.

### Moving calibration profiles between computers

The `source_log` field records the original calibration session location. It is
informational only: the app does not open or create that path when loading a
profile. A missing folder is safely ignored; measurements come from the embedded
`samples`. New logs use `<user home>/.cosmos90gt/logs`, or the `logs` subfolder
of `COSMOS90GT_DATA_DIR` when explicitly configured. An unavailable original log
folder does not disable calibration or redirect logging to the old computer's path.
