"""Persistent Bridge service status and recovery tests."""
import json
import socket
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
