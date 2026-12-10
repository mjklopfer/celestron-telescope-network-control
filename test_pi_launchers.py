"""Check the launchers as they would be copied from this checkout to a Pi."""
import unittest
from pathlib import Path


class PiLauncherTests(unittest.TestCase):
    def test_linux_launchers_use_unix_line_endings(self):
        tools = Path(__file__).resolve().parent / 'tools'
        for name in ('run_pi_bridge.sh', 'install_pi_user_services.sh', 'run_pi_vision_dashboard.sh'):
            with self.subTest(name=name):
                script = (tools / name).read_bytes()
                self.assertTrue(script.startswith(b'#!'))
                self.assertNotIn(b'\r', script)
