from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from connection_profiles import Profiles, apply_profile, polling_path, save_polling
from bridge_service import PersistentBridgeService
from bridge_mode import Bridge


class ProfileTests(unittest.TestCase):
    def test_selection_persists_and_failed_switch_restores_previous_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scopes.sqlite'
            profiles = Profiles(path)
            profile = profiles.save('Garage', '192.168.1.52', 2000, 'direct-aux')[-1]
            profiles.select(profile['id'])
            profiles.db.close()
            profiles = Profiles(path)
            try:
                self.assertEqual(profiles.active()['name'], 'Garage')
                with patch('connection_profiles.subprocess.run',
                           side_effect=[None, None, OSError('start failed'), None]):
                    with self.assertRaises(OSError):
                        apply_profile(profiles, 'installed')
                self.assertEqual(profiles.active()['id'], profile['id'])
                self.assertEqual(len(profiles.save('Renamed', '192.168.1.52', 2000, 'direct-aux')), 2)
                with self.assertRaises(ValueError):
                    profiles.select('missing')
            finally:
                profiles.db.close()


    def test_edit_active_endpoint_is_staged_and_retry_preserves_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            profiles = Profiles(Path(directory) / 'profiles.sqlite')
            with closing(profiles.db):
                old = profiles.active()
                profiles.save('Second endpoint', '192.168.1.54', 2001, 'direct-aux', key=old['id'])
                self.assertEqual(profiles.active(), old)
                self.assertEqual(profiles.list()[0]['pending']['port'], 2001)
                with patch('connection_profiles.subprocess.run', side_effect=[None, None, OSError(), None]):
                    with self.assertRaises(OSError):
                        apply_profile(profiles, old['id'])
                self.assertEqual(profiles.active(), old)
                with patch('connection_profiles.subprocess.run'):
                    apply_profile(profiles, old['id'])
                self.assertEqual(profiles.active()['host'], '192.168.1.54')
                self.assertEqual(profiles.active()['id'], old['id'])
                self.assertNotIn('pending', profiles.list()[0])


class BridgePollingTests(unittest.TestCase):
    def test_live_apply_persistence_and_restore_use_bridge_defaults(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {
                'CELESTRON_PROFILE_DB': str(Path(directory) / 'profiles.sqlite')}):
            path = polling_path('installed')
            service = PersistentBridgeService('127.0.0.1', bind_host='127.0.0.1', polling_file=path)
            bridge = Bridge('192.0.2.231', bind_host='127.0.0.1', **service.polling)
            settings = dict(heartbeat_enabled=True, heartbeat_interval=2.,
                            monitor_enabled=True, monitor_interval=1.)
            save_polling('installed', settings)
            service.refresh_polling(bridge)
            self.assertEqual(service.identity()['background_reads'], settings)
            self.assertEqual(bridge.heartbeat_interval, 2.)
            self.assertTrue(bridge.monitor_enabled)
            cold = PersistentBridgeService('127.0.0.1', bind_host='127.0.0.1', polling_file=path)
            cold.refresh_polling()
            self.assertEqual(cold.polling, settings)
            with self.assertRaises(ValueError):
                save_polling('installed', dict(settings, heartbeat_interval=0))
            save_polling('installed', None)
            service.refresh_polling(bridge)
            self.assertEqual(service.polling, service.polling_defaults)
            self.assertEqual(bridge.heartbeat_interval, 5.)
            self.assertFalse(bridge.monitor_enabled)
