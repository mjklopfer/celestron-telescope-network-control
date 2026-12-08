# Bridge setup

See [README: bridge modes and addresses](README.md#bridge-two-addresses-with-different-purposes)
for setup, networking requirements, firewall permissions and limitations.

For Celestron Firmware Manager, choose **CFM pass-through to physical SkyQLink** and use manual Wi-Fi discovery at the Bridge computer's IP, TCP 2000. The physical WiFly supplies its identity and baud-change responses. The standard AMW007-compatible mode remains available for control applications. [CFM setup and verification](docs/USER-GUIDE.md#use-celestron-firmware-manager-through-the-physical-skyqlink)

For a mount connected by **NexStar+ hand-controller USB**, run the optional USB helper on the computer with the cable. Enter that computer's Wi-Fi address and helper port as the Bridge's **telescope destination**. If the Bridge runs on the same computer, use the helper's loopback address. Keep the Bridge's downstream client listener on its own port. [USB helper setup](docs/NEXSTAR-USB-ADAPTER.md)

The bridge has two endpoints: a telescope destination and a computer listening
address reachable by the control app. In two-interface mode the listening IP is
required. For another control device, use this computer’s adapter on the shared
control-device LAN, not the telescope-facing network. For a control application
on this same computer, use the displayed bound address; localhost works only
when the bridge is explicitly bound to 127.0.0.1.

Verified configurations include one infrastructure LAN and Ethernet plus direct
SkyQLink Wi-Fi. SkySafari is a tested control application, not the exclusive client.
Successful sessions do not establish long-duration reliability. Control Bridge has
no inactivity cutoff. Optional keep-alive and position polling share one scheduler
and default OFF; configure them on Control Bridge. Missing optional replies are
logged as gaps, not a three-miss shutdown. Local-jog feedback safety remains active
when local jogging is enabled. Client disconnect attempts Stop and waits for a new
client; a transport failure can still close the bridge. See the
[user guide](docs/USER-GUIDE.md#record-motor-positions-and-optional-idle-heartbeat)
for intervals, controls, recording/export and limitations.

The Pi launcher enables the shared idle heartbeat at a two-second interval.
The persistent supervisor keeps management on port 3000 available while it
reopens a failed upstream connection. Repeated unanswered position requests on
both axes for 30 seconds trigger that retry even when TCP acknowledges writes.
During recovery, `get cosmos.proxy` reports the upstream error and retains the
most recent unconfirmed Stop delivery separately. A fresh connection must
return both encoder positions before the motor-data listener opens.

The proxy emulates selected later-generation Celestron module discovery and
limited management behavior, then forwards native AUX traffic to the original
Version 1 adapter. It is not a complete newer-module firmware replacement.

If the control application already connects to the telescope directly through
the router network, leave Bridge OFF. This software can be used solely to upload
infrastructure Wi-Fi settings, then disconnected/closed before the control app
connects to the telescope's own assigned IP. See the README's provisioning-only
workflow; compatibility depends on the application version and configuration.

### Optical tracking command diagnosis

The optical dashboard chooses the finite motor endpoint and GoTo command. The
Bridge relays fast GoTo (0x02) and slow GoTo (0x17) in the order received,
including a change of command for the same endpoint. In the packet log, compare
the outbound request, the mount reply, and subsequent position replies for
each axis. A GoTo acknowledgement confirms receipt. Encoder counts show mount
movement, and the dashboard centroid shows whether that movement centered the
selected feature. A live link can coexist with a stationary axis.

The dashboard sends the changed azimuth and elevation targets for one control
update together in a single TCP write. When both complete GoTo frames arrive
together and local jog control is inactive, the Bridge forwards them together.
If TCP splits the pair, the Bridge forwards the first complete frame immediately.
Each axis still has its own AUX address, checksum and reply. Measure mechanical
start time from encoder changes and optical displacement.

## When to use the bridge

Compatible phone and PC control applications can connect to the original adapter's
router-assigned IP after infrastructure provisioning; supported SkySafari
configurations and CPWI are examples. They do not inherently require this proxy.

The older direct/ad hoc SkyQLink connection can cause application compatibility
or connectivity issues. The bridge provides a later-module-style app-facing
interface while the computer handles the original adapter link. The verified
two-interface setup uses telescope-facing Wi-Fi plus house-network Ethernet;
the phone stays on house Wi-Fi. A functioning computer-to-adapter radio link is
still required. Use Celestron Wi-Fi as the scope type for the tested bridge path;
do not assume a serial NexStar/Advanced GT profile is interchangeable with it.
