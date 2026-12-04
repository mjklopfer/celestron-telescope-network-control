"""Bounded identification of Celestron AUX and original RN-171 Wi-Fi endpoints.

Scans attached supported networks; vendor prefixes are hints, not identity checks.
Discovery sends no motor movement or configuration-write commands."""
import concurrent.futures
import ipaddress
import json
import re
import socket
import threading
import time
from celestron_probe import FrameParser, Recorder
from network_info import connected_lans, neighbor_entries
from motor_control import motor_packet, version
from wifly_configure import Session
from endpoint_lock import EndpointLease, EndpointBusy

RN171_VENDOR_PREFIXES = {'00:06:66'}  # Candidate hint from the observed RN-171, never proof of identity.


def vendor_prefix(mac):
    """Normalize the MAC vendor prefix used only to prioritize discovery."""
    parts = mac.lower().split(':')
    return ':'.join(part.zfill(2) for part in parts[:3]) if len(parts) == 6 else ''


class SafeRecorder:
    def __init__(self, recorder):
        """Initialize SafeRecorder state; external work starts only in the corresponding operation."""
        self.recorder = recorder
        self.lock = threading.Lock()
    def record(self, kind, **fields):
        """Append a timestamped event to the operation log."""
        with self.lock:
            self.recorder.record(kind, **fields)


def identify_proxy(host, port=2000, socket_factory=socket.create_connection, management_port=3000):
    """Identify our proxy or known ESP32 simulator on management only; never claim its motor connection.

    Send standard read-only version first. The private get command is sent only
    after our exact version-family prefix is received. Missing identity is NOT
    proof of physical hardware. Legacy COSMOSBridge versions still classify as
    proxies even if they do not support the structured endpoint.
    """
    sock = None
    try:
        sock = socket_factory((host, management_port), .35)
        sock.settimeout(.35)
        def read(command):
            sock.sendall(command.encode('ascii') + b'\n')
            data = bytearray()
            deadline = time.monotonic() + .7
            while len(data) < 8192 and time.monotonic() < deadline:
                chunk = sock.recv(min(4096, 8192 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if b'\n> ' in data:
                    break
            return data.decode('utf-8', 'replace').strip().rstrip('>').strip()
        text = read('version')
        if text.startswith('COSMOS-SIM-AMW007-'):
            if port != 2000:
                return None
            return {'ip': host, 'port': port, 'verified': True, 'endpoint_kind': 'modern_simulator',
                    'simulator_verified': True, 'adapter_verified': False, 'motors_verified': False,
                    'module_type': 'Celestron Wi-Fi Module V2 or later — ' + text,
                    'module_version': text, 'management_port': management_port, 'motor_versions': {},
                    'verification_note': 'Advertised ESP32 simulator identity verified via management version; no motor connection opened. Legacy WiFly provisioning is not supported.'}
        if not text.startswith('COSMOSBridge-AMW007-'):
            return None
        result = {'ip': host, 'port': port, 'verified': True,
                  'proxy_verified': True, 'endpoint_kind': 'software_proxy',
                  'adapter_verified': False, 'motors_verified': False,
                  'module_type': 'COSMOS software proxy — not a physical module',
                  'module_version': text, 'management_port': management_port,
                  'motor_versions': {}, 'verification_note':
                  'Software proxy identity verified on management port only; motor port was not opened.'}
        try:
            identity = json.loads(read('get cosmos.proxy'))
            if (identity.get('schema') == 1 and identity.get('product') == 'cosmos90gt-control'
                    and identity.get('role') == 'software_proxy' and identity.get('physical_module') is False
                    and type(identity.get('data_port')) is int and 1 <= identity['data_port'] <= 65535):
                result['proxy_identity'] = identity
                if port != identity['data_port']:
                    return None  # A USB adapter can share this host on a different port.
                result['port'] = identity['data_port']
        except (OSError, ValueError, AttributeError):
            pass  # The version already establishes a legacy software proxy.
        if port != 2000 and 'proxy_identity' not in result:
            return None
        return result
    except OSError:
        return None
    finally:
        if sock is not None:
            sock.close()


def identify(host, port=2000, recorder=None, socket_factory=socket.create_connection, rn171_hint=False, connect_timeout=.35):
    """Read both motor versions, optionally the Wi-Fi node and WiFly firmware. No settings/motion."""
    class NullRecorder:
        def record(self, *args, **kwargs):
            pass
    recorder = recorder or NullRecorder()
    proxy = identify_proxy(host, port, socket_factory=socket_factory)
    if proxy:
        recorder.record('verified_management_endpoint', **proxy)
        return proxy
    lease = EndpointLease(host, port)
    try:
        lease.acquire()
        sock = socket_factory((host, port), connect_timeout)
    except (OSError, EndpointBusy) as error:
        recorder.record('candidate_unavailable', host=host, port=port, error=str(error))
        lease.release()
        return None
    parser = FrameParser()
    hello = False
    def query(axis, timeout=.6):
        """Send a read-only AUX query and await the matching controller reply."""
        nonlocal hello
        sock.sendall(motor_packet(axis, 0xfe) if axis in (0x10, 0x11) else bytes.fromhex('3b0320b5fe2a'))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                raw = sock.recv(4096)
            except socket.timeout:
                continue
            if not raw:
                raise ConnectionError('Peer closed connection')
            hello = hello or b'*HELLO*' in raw
            for frame in parser.feed(raw):
                if frame[2] == axis and frame[3] == 0x20 and frame[4] == 0xfe and len(frame[5:-1]) in (2, 4):
                    return frame[5:-1]
        return None
    try:
        sock.settimeout(.05)
        # The legacy module announces itself before any AUX traffic. Identify it
        # first rather than requiring downstream motor replies for discovery.
        greeting = bytearray()
        end = time.monotonic() + .25
        while time.monotonic() < end:
            try:
                raw = sock.recv(4096)
            except socket.timeout:
                continue
            if not raw:
                raise ConnectionError('Peer closed connection')
            greeting.extend(raw)
            if b'*HELLO*' in greeting:
                hello = True
                break
        result = {'ip': host, 'port': port, 'verified': False,
                  'motors_verified': False, 'adapter_verified': False,
                  'module_type': 'Unclassified Celestron AUX endpoint (hardware or proxy)', 'endpoint_kind': 'unclassified_aux', 'motor_versions': {}}
        for frame in FrameParser().feed(greeting):
            if frame[2:5] == bytes((0xe7, 0x20, 0x70)) and frame[5:-1] in (b'HC1 direct-aux', b'HC1 legacy-wifly'):
                transport = frame[5:-1].decode('ascii').split()[1]
                result.update(endpoint_kind='usb_hand_controller', verified=True, adapter_verified=True,
                              transport=transport, module_type='NexStar USB hand-controller adapter')
        identity_attempted = False

        def identify_wifly():
            nonlocal identity_attempted
            identity_attempted = True
            session = Session(sock, recorder)
            try:
                session.enter()
                text = session.command('ver')
                match = re.search(r'WiFly Ver ([^,\r\n]+),\s*([^\r\n]+) on (RN-\d+)', text)
                if match:
                    result.update(module_type=('Celestron SkyQLink / ' if 'CEL' in match.group(1) else '') +
                                  'WiFly ' + match.group(3), module_version=match.group(1),
                                  module_build_date=match.group(2), identity_reply=text)
                    if match.group(3) == 'RN-171':
                        result.update(adapter_verified=True, verified=True, endpoint_kind='physical_wifly')
            except Exception as error:
                result['module_version_note'] = str(error)
            finally:
                if session.entered:
                    try:
                        result['command_mode_exit_confirmed'] = session.exit()
                    except Exception as error:
                        result['exit_error'] = str(error)
        if (hello or rn171_hint) and result['endpoint_kind'] != 'usb_hand_controller':
            identify_wifly()
        if result.get('exit_error') or result.get('command_mode_exit_confirmed') is False:
            motors = {axis: None for axis in (0x10, 0x11)}
        else:
            motors = {axis: query(axis) for axis in (0x10, 0x11)}
        motors_verified = all(data is not None for data in motors.values())
        result.update(verified=result['verified'] or motors_verified, motors_verified=motors_verified,
                      motor_versions={name: version(motors[axis]) if motors[axis] is not None else 'No reply'
                                      for axis, name in ((0x10, 'azimuth'), (0x11, 'altitude'))})
        wifi = query(0xb5, .3) if motors_verified and result['endpoint_kind'] != 'usb_hand_controller' else None
        if wifi is not None:
            result['wifi_aux_version'] = version(wifi)
        if hello and not identity_attempted and result['endpoint_kind'] != 'usb_hand_controller':
            identify_wifly()
        if not result['verified']:
            recorder.record('unverified_open_port', host=host, port=port)
            return None
        result['verification_note'] = ('Both motor firmware replies verified' if motors_verified else
                                       'Adapter identified; motors not responding')
        recorder.record('verified_module', **result)
        return result
    except (OSError, ConnectionError) as e:
        recorder.record('probe_failed', host=host, port=port, error=str(e))
        return None
    finally:
        sock.close()
        lease.release()


def recommended_profile(module):
    if module.get('endpoint_kind') == 'usb_hand_controller':
        return 'SkyQLink' if module['transport'] == 'legacy-wifly' else 'Celestron module'
    return {'software_proxy': 'Controller proxy (diagnostic)', 'modern_simulator': 'Celestron module',
            'modern_module': 'Celestron module', 'physical_wifly': 'SkyQLink'}.get(module.get('endpoint_kind'))


def scan_modules(port=2000, callback=lambda event: None, timeout=60, mode=None, all_modules=False):
    """Search supported attached LANs within a period and identify replies without changing settings."""
    started = time.monotonic()
    deadline = started + timeout
    recorder = Recorder('discover-modules')
    safe = SafeRecorder(recorder)
    report = {'port': port, 'matches': [], 'networks_checked': [],
              'method': 'Management-port proxy identity, RN-171 vendor-prefix hints and TCP firmware identification; no exact MAC or SSID requirement',
              'settings_changed': False, 'motor_commands_sent': False, 'mode': mode or 'all'}
    try:
        lans = connected_lans()
        if not lans and mode != 'direct':
            raise ValueError('Connect to the telescope router LAN. Automatic scan supports attached private IPv4 /24 or smaller networks; otherwise enter its IP manually.')
        direct_network = ipaddress.ip_network('1.2.3.0/24')
        if mode == 'direct':
            lans = [row for row in lans if row[2] == direct_network]
            if not lans:
                raise ValueError('Direct / ad hoc discovery requires this computer to be joined to the telescope SkyQLink Wi-Fi with a 1.2.3.x address. The telescope-facing interface currently has no usable direct-network address. Wait for Wi-Fi to connect, then retry.')
        elif mode == 'infrastructure':
            lans = [row for row in lans if row[2] != direct_network]
            if not lans:
                raise ValueError('No supported infrastructure LAN is connected. Join the router network, then retry.')
        neighbors = neighbor_entries()
        hosts = {}
        for interface, local, network in lans:
            report['networks_checked'].append(str(network))
            if network == ipaddress.ip_network('1.2.3.0/24'):
                hosts['1.2.3.4'] = interface  # Only the directly attached known endpoint, never this public subnet.
                continue
            for address in network.hosts():
                if str(address) != local or port != 2000:
                    hosts[str(address)] = interface
        # Try all known neighbors first, regardless of their manufacturer/MAC.
        cached = list(dict.fromkeys(n['ip'] for n in neighbors if n['ip'] in hosts))
        preferred = list(dict.fromkeys(n['ip'] for n in neighbors if n['ip'] in hosts
                                      and vendor_prefix(n['mac']) in RN171_VENDOR_PREFIXES))
        # The direct endpoint is known independently of the ARP cache. Give it
        # the same connect allowance as provisioning and retry transient failures.
        if '1.2.3.4' in hosts and '1.2.3.4' not in preferred:
            preferred.insert(0, '1.2.3.4')
        report['vendor_hint_candidates'] = [h for h in preferred if any(
            n['ip'] == h and vendor_prefix(n['mac']) in RN171_VENDOR_PREFIXES for n in neighbors)]
        report['priority_candidates'] = preferred
        failures = {}

        def probe(address):
            if time.monotonic() >= deadline:
                report['timed_out'] = True
                return None
            class CandidateRecorder:
                def record(self, kind, **fields):
                    safe.record(kind, **fields)
                    if fields.get('error'):
                        failures[address] = str(fields['error'])
            result = identify(address, port, CandidateRecorder(), rn171_hint=address in preferred,
                              connect_timeout=min(3., max(.05, deadline - time.monotonic()))
                              if address in preferred else .35)
            if result:
                result['interface'] = hosts[address]
                result['observed_mac'] = next((n['mac'] for n in neighbors if n['ip'] == address), None)
            return result
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as executor:
            callback({'event': 'scan_progress', 'message': f'Checking {len(preferred)} RN-171 vendor-prefix candidate(s) on TCP {port}…'})
            found = [item for item in executor.map(probe, preferred) if item]
            if preferred and not found and time.monotonic() < deadline:
                callback({'event': 'scan_progress', 'message': 'Retrying RN-171 candidates after a short connection pause…'})
                time.sleep(.5)
                found = [item for item in executor.map(probe, preferred) if item]
            if not found or all_modules:
                callback({'event': 'scan_progress', 'message': f'Checking other cached LAN neighbors on TCP {port}…'})
                found.extend(item for item in executor.map(probe, [h for h in cached if h not in preferred]) if item)
            if not found or all_modules:
                callback({'event': 'scan_progress', 'message': f'Checking the remaining LAN addresses on TCP {port}…'})
                found.extend(item for item in executor.map(probe, [h for h in hosts if h not in cached and h not in preferred]) if item)
        # Existing discovery prioritizes physical adapters and may finish early.
        # Also check remaining infrastructure hosts for software proxies using
        # management only, so a physical match cannot hide a running proxy.
        if found and not all_modules and mode != 'direct':
            seen = {m['ip'] for m in found}
            def proxy_only(address):
                if time.monotonic() >= deadline:
                    report['timed_out'] = True
                    return None
                match = identify_proxy(address, port)
                if match:
                    match['interface'] = hosts[address]
                    safe.record('verified_management_endpoint', **match)
                return match
            with concurrent.futures.ThreadPoolExecutor(max_workers=16) as executor:
                found.extend(m for m in executor.map(proxy_only, [h for h in hosts if h not in seen and h != '1.2.3.4']) if m)
        report['matches'] = found
        report['candidate_errors'] = failures
        if not found and mode == 'direct':
            reason = failures.get('1.2.3.4', 'No valid RN-171 identity or motor firmware reply received')
            report['no_match_reason'] = ('Direct adapter 1.2.3.4: ' + reason +
                '. Close other connected control apps; wait for the telescope Wi-Fi to finish connecting and retry. Connect & Read Settings can also test this address.')
        report['scan_scope'] = 'Cached LAN neighbors first; full attached subnet scan if none verify.'
        report['limitations'] = 'Busy single-client modules, client isolation, and blocked ports may prevent identification. Close other telescope apps before a protocol scan.'
    except Exception as e:
        report['error'] = str(e)
    report['elapsed_seconds'] = round(time.monotonic() - started, 2)
    report['timeout_seconds'] = timeout
    safe.record('discovery_result', **report)
    report['log_directory'] = str(recorder.directory)
    recorder.finish(report)
    return report


if __name__ == '__main__':
    scan_modules()
