"""Persistent Bridge service status and recovery tests."""
import json
import socket
import socketserver
from functools import partial
from unittest.mock import patch

from bridge_mode import Bridge
from celestron_probe import FrameParser
from test_motor_control import FakeRecorder
import threading
import time
import unittest

from bridge_service import PersistentBridgeService


class AlwaysUnavailableBridge:
    """Small Bridge-compatible worker that represents an unreachable telescope."""
    def __init__(self, *args, callback, **kwargs):
        self.callback = callback
        self.ready = threading.Event()
        self.thread = None
        self.latest_positions = {}

    def start(self):
        def run():
            self.callback({'event': 'bridge_starting'})
            self.callback({'event': 'bridge_error', 'message': 'timed out'})
        self.thread = threading.Thread(target=run)
        self.thread.start()

    def stop(self):
        pass


class PersistentBridgeServiceTests(unittest.TestCase):
    def test_management_stays_live_and_reports_upstream_failure(self):
        service = PersistentBridgeService(
            '192.0.2.231', bind_host='127.0.0.1', management_port=0,
            listen_port=23456, retry_interval=.2,
            bridge_factory=AlwaysUnavailableBridge, callback=lambda event: None)
        worker = threading.Thread(target=service.run)
        worker.start()
        deadline = time.monotonic() + 2
        while (service.manager is None or service.retry_count < 2) and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertTrue(worker.is_alive())
        with socket.create_connection(('127.0.0.1', service.management_port), 1) as client:
            client.sendall(b'get cosmos.proxy\n')
            reply = client.recv(4096).decode().split('\r\n>')[0]
        status = json.loads(reply)
        self.assertEqual(status['bridge_process'], 'live')
        self.assertEqual(status['upstream_state'], 'unreachable')
        self.assertEqual(status['upstream_endpoint'], '192.0.2.231:2000')
        self.assertEqual(status['last_upstream_error'], 'timed out')
        self.assertGreaterEqual(status['retry_count'], 2)
        service.stop()
        worker.join(2)
        self.assertFalse(worker.is_alive())

    def test_stop_and_report_errors_preserve_upstream_diagnosis(self):
        service = PersistentBridgeService('192.0.2.231', bind_host='127.0.0.1',
                                          callback=lambda event: None)
        service._bridge_event({'event': 'bridge_error', 'message': 'encoder reads timed out'})
        service._bridge_event({'event': 'bridge_error', 'phase': 'stop_delivery',
                               'message': 'Elevation Stop delivery unconfirmed'})
        service._bridge_event({'event': 'bridge_error', 'phase': 'report', 'message': 'disk full'})
        status = service.identity()
        self.assertEqual(status['last_upstream_error'], 'encoder reads timed out')
        self.assertEqual(status['last_unconfirmed_stop_error'], 'Elevation Stop delivery unconfirmed')

    def test_acknowledged_socket_with_silent_encoders_reconnects(self):
        # First session answers startup, then accepts every byte without answering
        # position reads. The replacement reports distinct counts on both axes.
        silent = threading.Event()
        failed = threading.Event()
        ready = threading.Event()
        commands = []
        sessions = []

        class Telescope(socketserver.BaseRequestHandler):
            def handle(self):
                sessions.append(self.client_address)
                session = len(sessions)
                parser = FrameParser()
                while True:
                    data = self.request.recv(4096)
                    if not data:
                        return
                    for frame in parser.feed(data):
                        axis, command = frame[3:5]
                        commands.append((command, frame[5:-1]))
                        if session == 1 and silent.is_set() and command == 1:
                            continue
                        payload = (session * 100 + axis).to_bytes(3, 'big') if command == 1 else b''
                        if command == 0xfe:
                            payload = bytes((5, 24))
                        body = bytes((3 + len(payload), axis, frame[2], command)) + payload
                        self.request.sendall(b';' + body + bytes((-sum(body) & 255,)))

        def event(message):
            if message['event'] == 'bridge_ready':
                ready.set()
            if 'No replies to repeated encoder reads' in message.get('message', ''):
                failed.set()

        with socketserver.TCPServer(('127.0.0.1', 0), Telescope) as scope, patch('bridge_mode.Recorder', FakeRecorder):
            server = threading.Thread(target=scope.serve_forever, daemon=True)
            server.start()
            factory = partial(Bridge, advertise=False, socket_factory=lambda address, timeout:
                              socket.create_connection(scope.server_address, timeout))
            service = PersistentBridgeService('192.0.2.232', bind_host='127.0.0.1',
                management_port=0, listen_port=0, heartbeat_interval=1., retry_interval=1.,
                bridge_factory=factory, callback=event)
            worker = threading.Thread(target=service.run)
            worker.start()
            try:
                self.assertTrue(ready.wait(6), service.identity())
                ready.clear()
                with socket.create_connection(('127.0.0.1', service.management_port), 2) as client:
                    def query(command):
                        client.sendall(command.encode() + b'\n')
                        response = bytearray()
                        while not response.endswith(b'\r\n> '):
                            chunk = client.recv(4096)
                            self.assertTrue(chunk)
                            response.extend(chunk)
                        return json.loads(response[:-4])

                    silent.set()
                    self.assertTrue(failed.wait(45), service.identity())
                    status = query('get cosmos.proxy')
                    self.assertEqual(status['bridge_process'], 'live')
                    self.assertFalse(status['ready'])
                    self.assertIn('reopening upstream', status['last_upstream_error'])
                    self.assertTrue(ready.wait(8), service.identity())
                    telemetry = query('get cosmos.telemetry')
                    self.assertEqual(telemetry['upstream']['retry_count'], 2)
                    self.assertTrue(telemetry['upstream']['ready'])
                    self.assertEqual({a: v['encoder'] for a, v in telemetry['positions'].items()},
                                     {'16': 216, '17': 217})
            finally:
                service.stop()
                worker.join(6)
                scope.shutdown()
                server.join(2)
            self.assertFalse(worker.is_alive())
            self.assertTrue(all(cmd in (1, 0xfe) or (cmd == 0x24 and arg == bytes(1))
                                for cmd, arg in commands))

    def test_abandoned_management_client_does_not_block_another(self):
        service = PersistentBridgeService(
            '192.0.2.231', bind_host='127.0.0.1', management_port=0,
            listen_port=23456, retry_interval=.2,
            bridge_factory=AlwaysUnavailableBridge, callback=lambda event: None)
        worker = threading.Thread(target=service.run)
        worker.start()
        deadline = time.monotonic() + 2
        while service.manager is None and time.monotonic() < deadline:
            time.sleep(.02)
        abandoned = socket.create_connection(
            ('127.0.0.1', service.management_port), 1)
        with socket.create_connection(
                ('127.0.0.1', service.management_port), 1) as client:
            client.settimeout(1)
            client.sendall(b'version\n')
            self.assertIn('COSMOSBridge', client.recv(4096).decode())
        abandoned.close()
        service.stop()
        worker.join(2)


if __name__ == '__main__':
    unittest.main()
