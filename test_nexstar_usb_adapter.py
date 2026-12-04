"""Exercise the production Bridge against a scripted USB handset."""
import contextlib
import socket
import threading
import unittest
from unittest.mock import patch

from bridge_mode import Bridge
from celestron_probe import FrameParser
from discover_modules import identify, recommended_profile
from nexstar_usb_adapter import Adapter, EXTENSION, NoDeviceReply, Session, aux_frame, exchange, query, relay
from test_bridge_mode import FakeRecorder


class Handset:
    def __init__(self):
        self.writes = []
        self.pending = b''
        self.replies = {b'V': b'\x05\x22#', b'J': b'\0#'}

    def write(self, data):
        self.writes.append(data)
        if data.startswith(b'P'):
            self.pending = {1: b'\x12\x23\x45#', 254: b'\x05\x18#'}.get(data[3], b'#')
        else:
            self.pending = self.replies[data]

    def read(self, size):
        result, self.pending = self.pending[:size], self.pending[size:]
        return result


def receive(sock, count):
    parser = FrameParser()
    frames = []
    while len(frames) < count:
        data = sock.recv(128)
        if not data:
            raise EOFError('Lost connection')
        frames.extend(parser.feed(data))
    return frames


class AdapterTests(unittest.TestCase):
    def test_both_bridge_transports(self):
        for mode in ('direct-aux', 'legacy-wifly'):
            with self.subTest(mode=mode), patch('bridge_mode.Recorder', FakeRecorder):
                serial = Handset()
                def opener(port=serial):
                    return contextlib.nullcontext((port, (5, 34, 21)))
                with Adapter(('127.0.0.1', 0), opener, mode) as server:
                    thread = threading.Thread(target=server.serve_forever)
                    thread.start()
                    bridge = Bridge('localhost', server.server_address[1], bind_host='127.0.0.1',
                                    listen_port=0, management_port=0, advertise=False,
                                    native_aux=mode == 'direct-aux')
                    try:
                        with patch('discover_modules.identify_proxy', return_value=None):
                            found = identify('127.0.0.1', server.server_address[1])
                        self.assertTrue(found['motors_verified'])
                        self.assertEqual(found['transport'], mode)
                        self.assertEqual(recommended_profile(found), 'SkyQLink' if mode == 'legacy-wifly' else 'Celestron module')
                        self.assertEqual(query(*server.server_address, '?'), b'HC1 RW')
                        bridge.start()
                        self.assertTrue(bridge.ready.wait(6), bridge.report)
                        with socket.create_connection(server.server_address, 2) as second:
                            self.assertEqual(second.recv(1), b'')
                        with socket.create_connection(('127.0.0.1', bridge.listen_port), 3) as client:
                            reads = [aux_frame(32, axis, 1, b'') for axis in (16, 17)]
                            reads.append(aux_frame(32, *EXTENSION, b'J'))
                            client.sendall(reads[0][:2])
                            client.sendall(reads[0][2:]+b''.join(reads[1:]))
                            replies = receive(client, 3)
                            self.assertEqual([r[5:-1] for r in replies],
                                             [b'\x12\x23\x45', b'\x12\x23\x45', b'\0\0'])
                    finally:
                        bridge.stop()
                        bridge.thread.join(6)
                        server.stopping.set()
                        server.shutdown()
                        thread.join()

    def test_read_only_and_malformed_extensions(self):
        serial = Handset()
        session = Session(serial, True)
        self.assertIsNone(session.forward(aux_frame(32, 16, 2, bytes(3))))
        self.assertEqual(session.extension(b'T\1'), b'\2')
        session.readonly = False
        self.assertEqual(session.extension(b'rBAD'), b'\1')
        self.assertEqual(session.extension(b'T\x04'), b'\1')
        self.assertEqual(session.extension(b'P'), b'\1')
        self.assertFalse(serial.writes)

    def test_legacy_escape_and_return_to_aux(self):
        serial = Handset()
        sender, receiver = socket.socketpair()
        with sender, receiver:
            sender.settimeout(2)
            expected = (aux_frame(0xe7, 0x20, 0x70, b'HC1 legacy-wifly') + b'*HELLO*\r\n'
                        + b'CMD\r\n<USB> NexStar USB adapter v1\r\n<USB> EXIT\r\n'
                        + aux_frame(16, 32, 1, b'\x12\x23\x45'))
            sender.sendall(b'$$$ver\rexit\r' + aux_frame(32, 16, 1, b''))
            sender.shutdown(socket.SHUT_WR)
            relay(receiver, Session(serial, True), 'legacy-wifly', threading.Event())
            receiver.shutdown(socket.SHUT_WR)
            with sender.makefile('rb') as result:
                self.assertEqual(result.read(), expected)
        self.assertEqual(len(serial.writes), 1)

    def test_lost_client_stops_only_axes_it_commanded(self):
        serial = Handset()
        session = Session(serial, False)
        frame = aux_frame(32, 17, 0x25, b'\x03')
        self.assertEqual(session.forward(frame), aux_frame(17, 32, 0x25, b''))
        self.assertTrue(session.stop_owned_motion())
        self.assertEqual(serial.writes, [bytes((80,2,17,37,3,0,0,0)), bytes((80,2,17,36,0,0,0,0))])

    def test_extra_byte_error_is_consumed(self):
        serial = Handset()
        serial.replies[b'x'] = b'\x05\x02\x00#'
        with self.assertRaises(NoDeviceReply):
            exchange(serial, b'x', 2)
        self.assertEqual(serial.pending, b'')
