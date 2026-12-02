"""Persistent service wrapper for the Celestron Control Bridge.

The AUX relay intentionally exits when its exclusive upstream telescope stream
cannot be established or is lost.  A system service must not make its diagnostic
API disappear with that stream.  This supervisor therefore owns TCP 3000 for the
life of the process, repeatedly starts the existing :class:`bridge_mode.Bridge`,
and reports the exact upstream state to dashboard clients.
"""
import argparse
import datetime as dt
import json
import os
import signal
import socket
import threading
import time

from bridge_mode import Bridge, IDENTITY, background_read_settings
from connection_profiles import polling_path


class PersistentBridgeService:
    """Keep management available while an existing Bridge reconnects upstream."""

    def __init__(self, host, port=2000, *, bind_host, listen_port=2000,
                 management_port=3000, retry_interval=2.0,
                 heartbeat_enabled=True, heartbeat_interval=5.0,
                 transport='legacy-wifly', polling_file=None, bridge_factory=Bridge, callback=lambda event: print(event, flush=True)):
        if transport not in ('legacy-wifly', 'direct-aux'):
            raise ValueError('Unknown telescope transport')
        self.transport = transport
        self.host = host
        self.port = int(port)
        self.bind_host = bind_host
        self.listen_port = int(listen_port)
        self.management_port = int(management_port)
        self.retry_interval = max(.2, float(retry_interval))
        self.heartbeat_enabled = bool(heartbeat_enabled)
        self.heartbeat_interval = float(heartbeat_interval)
        self.polling_defaults = background_read_settings(self.heartbeat_enabled, self.heartbeat_interval)
        self.polling = dict(self.polling_defaults)
        self.polling_file = polling_file
        self.polling_stamp = None
        self.polling_error = None
        self.bridge_factory = bridge_factory
        self.callback = callback
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.bridge = None
        self.manager = None
        self.management_thread = None
        self.retry_count = 0
        self.upstream_state = 'starting'
        self.last_error = None
        self.last_stop_error = None
        self.last_transition_utc = self._utc()
        self.next_retry_monotonic = None

    @staticmethod
    def _utc():
        return dt.datetime.now(dt.timezone.utc).isoformat()

    def _set_state(self, state, error=None):
        with self.lock:
            self.upstream_state = state
            self.last_error = error
            self.last_transition_utc = self._utc()

    def _bridge_event(self, event):
        kind = event.get('event')
        if kind == 'bridge_starting':
            # Preserve the preceding failure while the next connection is in
            # flight so operators can still see why recovery began.
            self._set_state('connecting', self.last_error)
        elif kind == 'bridge_ready':
            self._set_state('connected')
        elif kind == 'bridge_error' and event.get('phase') == 'stop_delivery':
            with self.lock:
                self.last_stop_error = event['message']
        elif kind == 'bridge_error' and event.get('phase', 'upstream') == 'upstream':
            self._set_state('unreachable', event.get('message') or 'Unknown upstream error')
        self.callback(event)

    def refresh_polling(self, bridge=None):
        if self.polling_file is None or self.transport != 'legacy-wifly':
            return
        try:
            try:
                stat = self.polling_file.stat()
                stamp = (stat.st_ino, stat.st_mtime_ns)
            except FileNotFoundError:
                stamp = None
            if self.polling_stamp == stamp and not self.polling_error:
                return
            settings = (background_read_settings(**json.loads(self.polling_file.read_text()))
                        if stamp is not None else dict(self.polling_defaults))
            if bridge is not None:
                bridge.configure_background_reads(**settings)
            self.polling, self.polling_stamp, self.polling_error = settings, stamp, None
        except (OSError, ValueError, TypeError) as error:
            self.polling_error = str(error)

    def identity(self):
        with self.lock:
            bridge = self.bridge
            ready = bool(self.upstream_state == 'connected' and bridge and bridge.ready.is_set() and
                         bridge.thread and bridge.thread.is_alive())
            retry_seconds = (max(0.0, self.next_retry_monotonic - time.monotonic())
                             if self.next_retry_monotonic is not None else None)
            return {
                'schema': 2,
                'product': 'cosmos90gt-control',
                'role': 'software_proxy',
                'physical_module': False,
                'bridge_process': 'live',
                'transport': self.transport,
                'profile_id': os.getenv('CELESTRON_PROFILE_ID', 'installed'),
                'version': IDENTITY,
                'data_port': self.listen_port,
                'management_port': self.management_port,
                'ready': ready,
                'background_reads': dict(self.polling),
                'background_read_defaults': dict(self.polling_defaults),
                'background_read_error': self.polling_error,
                'upstream_state': 'connected' if ready else self.upstream_state,
                'upstream_endpoint': f'{self.host}:{self.port}',
                'upstream_host': self.host,
                'upstream_port': self.port,
                'last_upstream_error': self.last_error,
                'last_unconfirmed_stop_error': self.last_stop_error,
                'retry_count': self.retry_count,
                'next_retry_seconds': retry_seconds,
                'last_transition_utc': self.last_transition_utc,
            }

    def telemetry(self):
        with self.lock:
            bridge = self.bridge
            positions = dict(bridge.latest_positions) if bridge else {}
        now = time.monotonic()
        return {
            'read_only': True,
            'source': 'cached received AUX replies; no new motor query',
            'positions': {
                str(axis): dict(value, age_seconds=max(
                    0, now - value['observed_monotonic']))
                for axis, value in positions.items()
            },
            'upstream': self.identity(),
        }

    def management_reply(self, command):
        if command == 'version':
            return IDENTITY
        if command == 'get cosmos.proxy':
            return json.dumps(self.identity())
        if command == 'get cosmos.telemetry':
            return json.dumps(self.telemetry())
        return 'ERR Unsupported proxy command; management is read-only'

    def _serve_management(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.bind_host, self.management_port))
        server.listen(4)
        server.settimeout(.25)
        self.management_port = server.getsockname()[1]
        self.manager = server
        try:
            while not self.stop_event.is_set():
                try:
                    connection, _peer = server.accept()
                except socket.timeout:
                    continue
                # Management clients are independent observers. A slow or
                # abandoned client must never block dashboard status, CLI
                # diagnostics or recovery supervision for another client.
                threading.Thread(
                    target=self._handle_management_connection,
                    args=(connection,), daemon=True).start()
        finally:
            server.close()

    def _handle_management_connection(self, connection):
        with connection:
            connection.settimeout(.5)
            buffer = bytearray()
            while not self.stop_event.is_set():
                try:
                    chunk = connection.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                buffer.extend(chunk)
                if len(buffer) > 4096:
                    break
                while b'\n' in buffer:
                    line, _, buffer = buffer.partition(b'\n')
                    command = line.decode('ascii', 'replace').strip()
                    reply = self.management_reply(command)
                    try:
                        connection.sendall((reply + '\r\n> ').encode())
                    except OSError:
                        return

    def stop(self):
        self.stop_event.set()
        with self.lock:
            bridge = self.bridge
        if bridge:
            bridge.stop()

    def run(self):
        self.management_thread = threading.Thread(
            target=self._serve_management, daemon=True)
        self.management_thread.start()
        while self.manager is None and self.management_thread.is_alive():
            time.sleep(.01)
        if not self.management_thread.is_alive():
            raise RuntimeError('Persistent Bridge management endpoint failed to start')

        try:
            while not self.stop_event.is_set():
                self.retry_count += 1
                self._set_state('connecting', self.last_error)
                self.refresh_polling()
                bridge = self.bridge_factory(
                    self.host, self.port, callback=self._bridge_event,
                    bind_host=self.bind_host, listen_port=self.listen_port,
                    # The supervisor owns the stable external management port.
                    management_port=0, recover_silent_upstream=True, native_aux=self.transport == 'direct-aux',
                    **self.polling)
                with self.lock:
                    self.bridge = bridge
                bridge.start()
                while bridge.thread.is_alive() and not self.stop_event.is_set():
                    bridge.thread.join(.2)
                    self.refresh_polling(bridge)
                if self.stop_event.is_set():
                    bridge.stop()
                    bridge.thread.join(3)
                    break
                if self.last_error is None:
                    self._set_state('disconnected', 'Bridge relay exited unexpectedly')
                self.next_retry_monotonic = time.monotonic() + self.retry_interval
                while (not self.stop_event.is_set() and
                       time.monotonic() < self.next_retry_monotonic):
                    time.sleep(.05)
                self.next_retry_monotonic = None
        finally:
            self.stop()
            if self.management_thread:
                self.management_thread.join(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--transport', choices=('legacy-wifly', 'direct-aux'), default='legacy-wifly')
    parser.add_argument('--host', required=True)
    parser.add_argument('--port', type=int, default=2000)
    parser.add_argument('--bind', required=True)
    parser.add_argument('--retry-interval', type=float, default=2.0)
    parser.add_argument('--heartbeat', action='store_true')
    parser.add_argument('--heartbeat-interval', type=float, default=5.0)
    args = parser.parse_args()
    service = PersistentBridgeService(
        args.host, args.port, bind_host=args.bind, transport=args.transport,
        polling_file=polling_path(os.getenv('CELESTRON_PROFILE_ID', 'installed')),
        retry_interval=args.retry_interval,
        heartbeat_enabled=args.heartbeat,
        heartbeat_interval=args.heartbeat_interval)
    signal.signal(signal.SIGTERM, lambda *_: service.stop())
    signal.signal(signal.SIGINT, lambda *_: service.stop())
    service.run()


if __name__ == '__main__':
    main()
