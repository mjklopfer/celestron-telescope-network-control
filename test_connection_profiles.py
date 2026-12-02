import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from connection_profiles import Profiles, apply_profile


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
