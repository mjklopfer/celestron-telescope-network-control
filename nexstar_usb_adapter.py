"""Expose a NexStar USB handset as a single-client AUX-over-TCP telescope."""
import argparse
import contextlib
import logging
import os
from pathlib import Path
import re
import signal
import socket
import socketserver
import threading
import time

LOG = logging.getLogger('nexstar-usb')
EXTENSION = (0xe7, 0x70)  # Adapter-local destination/opcode, never sent to the AUX bus.
AXES = (0x10, 0x11)
READS = {0xfe: 2, 1: 3, 0x13: 1, 0x40: 1, 0x41: 1, 0x47: 1, 0xfc: 1}
HANDSET_READS = {'E': 9, 'e': 17, 'Z': 9, 'z': 17, 'J': 1, 'L': 1, 'V': 2,
                 'm': 1, 't': 1, 'w': 8, 'h': 8}


class NoDeviceReply(Exception):
    """The handset returned the documented extra error byte and terminator."""


def exchange(port, request, size):
    port.write(request)
    reply = port.read(size + 1)
    if len(reply) != size + 1:
        raise OSError('Handset reply timed out or was truncated')
    if reply[-1:] != b'#':
        if port.read(1) == b'#':
            raise NoDeviceReply('Handset reports no downstream reply')
        raise OSError('Handset stream lost framing')
    return reply[:-1]


@contextlib.contextmanager
def handset(path):
    import serial
    options = {'exclusive': True} if os.name == 'posix' else {}
    with serial.Serial(path, 9600, timeout=3.6, write_timeout=1, **options) as port:
        port.reset_input_buffer()
        if exchange(port, b'Kq', 1) != b'q':
            raise OSError('NexStar echo mismatch')
        version = exchange(port, b'V', 2)
        model = exchange(port, b'm', 1)[0]
        yield port, (version[0], version[1], model)


def candidates():
    from serial.tools import list_ports
    aliases = {os.path.realpath(p): str(p) for p in sorted(Path('/dev/serial/by-id').glob('*'))}
    return [(aliases.get(os.path.realpath(p.device), p.device), p.description, p.vid)
            for p in list_ports.comports()]


def identify(paths):
    matches = []
    for path in paths:
        try:
            with handset(path) as (_, identity):
                matches.append((path, identity))
                print('{}: NexStar {}.{}, model {}'.format(path, *identity), flush=True)
        except (OSError, NoDeviceReply) as error:
            print('{}: {}'.format(path, error), flush=True)
    return matches


def aux_frame(src, dst, opcode, data):
    body = bytes((3 + len(data), src, dst, opcode)) + data
    return b';' + body + bytes((-sum(body) & 255,))


def query(host, port, key):
    """Issue one read through an adapter or a Bridge with an available client slot."""
    deadline = time.monotonic() + 6
    with socket.create_connection((host, port), timeout=3) as client:
        client.sendall(aux_frame(0x20, *EXTENSION, key.encode('ascii')))
        with client.makefile('rb') as stream:
            while time.monotonic() < deadline:
                client.settimeout(max(.01, deadline - time.monotonic()))
                marker = stream.read(1)
                if not marker:
                    raise ConnectionError('Endpoint closed the connection')
                if marker != b';':
                    continue
                length = stream.read(1)
                if not length or not 3 <= length[0] <= 64:
                    raise ValueError('Invalid AUX reply length')
                body = stream.read(length[0] + 1)
                if len(body) != length[0] + 1 or (sum(length + body) & 255):
                    raise ValueError('Incomplete or corrupt AUX reply')
                if body[:3] != bytes((EXTENSION[0], 0x20, EXTENSION[1])) or body[3:6] == b'HC1':
                    continue
                if len(body) < 5 or body[3] != 0:
                    raise ValueError('Handset extension rejected query')
                return body[4:-1]
    raise TimeoutError('No handset extension reply')


def passthrough(port, dst, cmd, data, size):
    request = bytes((80, len(data) + 1, dst, cmd)) + data.ljust(3, b'\0') + bytes((size,))
    return exchange(port, request, size)


class Session:
    def __init__(self, port, readonly):
        self.port = port
        self.readonly = readonly
        self.active_axes = set()
        self.variable_rates = {}
        self.handset_goto = False

    def extension(self, data):
        if not data:
            return b'\x01'
        key, args = chr(data[0]), data[1:]
        if key == '?' and not args:
            return b'\0HC1 ' + (b'RO' if self.readonly else b'RW')
        if key in HANDSET_READS and not args:
            return b'\0' + exchange(self.port, data, HANDSET_READS[key])
        if key == 'K' and len(args) == 1:
            return b'\0' + exchange(self.port, data, 1)
        if key not in 'RrBbSsMT':
            return b'\x01'
        if self.readonly:
            return b'\x02'
        if key in 'RrBbSs':
            width = 4 if key.isupper() else 8
            pattern = ('[a-fA-F0-9]{%d},[a-fA-F0-9]{%d}' % (width, width)).encode()
            if not re.fullmatch(pattern, args):
                return b'\x01'
        elif (key == 'M' and args) or (key == 'T' and args not in (b'\0', b'\1', b'\2', b'\3')):
            return b'\x01'
        if key in 'RrBb':
            self.handset_goto = True
        exchange(self.port, data, 0)
        if key == 'M':
            self.handset_goto = False
        return b'\0'

    def forward(self, frame):
        src, dst, cmd = frame[2:5]
        data = frame[5:-1]
        try:
            if (dst, cmd) == EXTENSION:
                result = self.extension(data)
            elif dst in AXES and cmd in READS and not data:
                result = passthrough(self.port, dst, cmd, data, READS[cmd])
            elif dst == 0x0d and cmd == 0xfe and not data:
                result = exchange(self.port, b'V', 2)
            elif dst in AXES and not self.readonly and (
                (cmd in (0x24, 0x25) and len(data) == 1 and data[0] <= 9)
                or (cmd in (2, 0x17) and len(data) == 3)
                or (cmd in (6, 7) and len(data) == 2)
            ):
                self.active_axes.add(dst)  # A lost acknowledgement can follow an executed command.
                if cmd in (6, 7):
                    self.variable_rates[dst] = cmd
                result = passthrough(self.port, dst, cmd, data, 0)
                if cmd in (0x24, 0x25) and data == b'\0':
                    self.active_axes.discard(dst)
                if cmd in (6, 7) and data == b'\0\0':
                    self.variable_rates.pop(dst, None)
            else:
                LOG.debug('Unsupported AUX request dst=%02x cmd=%02x', dst, cmd)
                return None
        except NoDeviceReply as error:
            LOG.warning('%s (dst=%02x cmd=%02x)', error, dst, cmd)
            if (dst, cmd) != EXTENSION:
                return None
            result = b'\x03'
        return aux_frame(dst, src, cmd, result)

    def stop_owned_motion(self):
        actions = []
        if self.handset_goto:
            actions.append(b'M')
        for axis, command in sorted(self.variable_rates.items()):
            actions.append(bytes((80, 3, axis, command, 0, 0, 0, 0)))
        for axis in sorted(self.active_axes):
            actions.append(bytes((80, 2, axis, 0x24, 0, 0, 0, 0)))
        ok = True
        for action in actions:
            try:
                exchange(self.port, action, 0)
            except (OSError, NoDeviceReply) as error:
                LOG.error('USB Stop unconfirmed for %s: %s', action.hex(), error)
                ok = False
        return ok


def relay(client, session, mode, stopping):
    legacy = mode == 'legacy-wifly'
    identity = aux_frame(EXTENSION[0], 0x20, EXTENSION[1], b'HC1 ' + mode.encode('ascii'))
    client.sendall(identity + (b'*HELLO*\r\n' if legacy else b''))
    buffer = bytearray()
    command_mode = False
    while not stopping.is_set():
        try:
            part = client.recv(4096)
        except socket.timeout:
            continue
        if not part:
            return
        buffer.extend(part)
        while buffer and not stopping.is_set():
            if command_mode:
                end = buffer.find(b'\r')
                if end < 0:
                    if len(buffer) > 128:
                        raise ValueError('Oversized WiFly command')
                    break
                line = bytes(buffer[:end]).strip().lower()
                del buffer[:end + 1]
                if line == b'exit':
                    command_mode = False
                    client.sendall(b'EXIT\r\n')
                else:
                    msg = b'NexStar USB adapter v1' if line in (b'ver', b'version') else b'ERR unsupported'
                    client.sendall(msg + b'\r\n<USB> ')
            elif legacy and buffer[0] == 36:
                if len(buffer) < 3 and b'$$$'.startswith(buffer):
                    break
                if buffer.startswith(b'$$$'):
                    del buffer[:3]
                    command_mode = True
                    client.sendall(b'CMD\r\n<USB> ')
                else:
                    del buffer[0]
            elif buffer[0] == 59:
                if len(buffer) < 2:
                    break
                size = buffer[1] + 3
                if not 6 <= size <= 67:
                    del buffer[0]
                    continue
                if len(buffer) < size:
                    break
                packet = bytes(buffer[:size])
                del buffer[:size]
                if sum(packet[1:]) & 255:
                    raise ValueError('Invalid AUX checksum')
                reply = session.forward(packet)
                if reply:
                    client.sendall(reply)
            else:
                del buffer[0]


class Adapter(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = False

    def __init__(self, address, opener, mode, readonly=False):
        self.opener = opener
        self.mode = mode
        self.readonly = readonly
        self.owner = threading.Lock()
        self.stopping = threading.Event()
        self.stop_fault = threading.Event()
        super().__init__(address, Handler)


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        server = self.server
        if not server.owner.acquire(blocking=False):
            return
        try:
            if server.stop_fault.is_set():
                return
            with server.opener() as (port, identity):
                LOG.info('Client %s connected to model %d', self.client_address, identity[2])
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self.request.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                for name, value in [('TCP_KEEPIDLE', 3), ('TCP_KEEPINTVL', 2), ('TCP_KEEPCNT', 3)]:
                    if hasattr(socket, name):
                        self.request.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), value)
                self.request.settimeout(.4)
                session = Session(port, server.readonly)
                try:
                    relay(self.request, session, server.mode, server.stopping)
                finally:
                    if not session.stop_owned_motion():
                        server.stop_fault.set()
                        LOG.error('Check mount motion and USB link before restarting the adapter')
        except (OSError, ValueError, NoDeviceReply) as error:
            LOG.warning('Session ended: %s', error)
        finally:
            server.owner.release()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action', choices=['list', 'probe', 'serve', 'query'])
    ap.add_argument('--host', default='127.0.0.1', help='Adapter or downstream Bridge for query')
    ap.add_argument('--command', choices=['?', *HANDSET_READS], default='?', help='Read-only query verb')
    ap.add_argument('--device', help='Serial port or stable /dev/serial/by-id path')
    ap.add_argument('--mode', choices=['legacy-wifly', 'direct-aux'], default='direct-aux')
    ap.add_argument('--bind', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=2001)
    ap.add_argument('--read-only', action='store_true')
    opts = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    if opts.action == 'query':
        try:
            data = query(opts.host, opts.port, opts.command)
            print('{}: {}  {!r}'.format(opts.command, data.hex(), data))
        except (OSError, ValueError) as error:
            ap.exit(1, '{}\n'.format(error))
        return
    ports = candidates()
    if opts.action == 'list':
        for path, description, _ in ports:
            print(path, description)
        return
    paths = [opts.device] if opts.device else [p for p, _, vid in ports if vid == 0x067b]
    matches = identify(paths)
    if not matches:
        ap.exit(1, 'No confirmed handset. Use list and specify --device for other adapters.\n')
    if opts.action == 'probe':
        return
    if len(matches) != 1:
        ap.exit(1, 'Multiple handsets responded. Select one with --device.\n')
    path, expected = matches[0]

    @contextlib.contextmanager
    def selected():
        with handset(path) as (port, identity):
            if identity != expected:
                raise OSError('Handset identity changed; reselect the device')
            yield port, identity

    def stop(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    with Adapter((opts.bind, opts.port), selected, opts.mode, opts.read_only) as server:
        print('Listening on {}:{} ({}, {})'.format(*server.server_address, opts.mode,
              'read only' if opts.read_only else 'motion enabled'), flush=True)
        try:
            server.serve_forever(.2)
        except KeyboardInterrupt:
            pass
        finally:
            server.stopping.set()


if __name__ == '__main__':
    main()
