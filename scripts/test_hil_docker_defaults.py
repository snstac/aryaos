"""Exercise just the fresh-image service assertions, without a live manager."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HIL = Path(__file__).with_name('aryaos-test')


class HILDockerDefaults(unittest.TestCase):
    def check(self, *, unit='', enabled='disabled', active='inactive'):
        with tempfile.TemporaryDirectory() as temp:
            fake_systemctl = Path(temp) / 'systemctl'
            fake_systemctl.write_text('''#!/bin/sh
case "$1" in
    is-enabled) [ "$2" = "$TEST_UNIT" ] && echo "$TEST_ENABLED" || echo disabled ;;
    is-active)  [ "$2" = "$TEST_UNIT" ] && echo "$TEST_ACTIVE" || echo inactive ;;
    *) exit 99 ;;
esac
''')
            fake_systemctl.chmod(0o755)
            # Run the fresh-image assertions only. Do not run subsequent
            # device-specific checks or the NetworkManager dispatcher.
            script = (HIL / 'tests/01-services.sh').read_text().split('\nFAILED_UNITS=', 1)[0]
            proc = subprocess.run(
                ['bash', '-c', script + '\nprint_summary\n', str(HIL / 'tests/01-services.sh')],
                env={**os.environ, 'PATH': f'{temp}:{os.environ["PATH"]}',
                     'ARYAOS_TEST_PROFILE': 'air', 'ARYAOS_EXPECT_NODERED_DISABLED': '0',
                     'TEST_UNIT': unit, 'TEST_ENABLED': enabled, 'TEST_ACTIVE': active},
                capture_output=True, text=True)
            return proc

    def test_fresh_docker_units_are_installed_disabled_and_inactive(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        for unit in ('docker.service', 'docker.socket', 'containerd.service'):
            self.assertIn(f'{unit} installed, disabled, and inactive', result.stdout)

    def test_running_enabled_or_missing_unit_fails(self):
        for state in (('disabled', 'active'), ('enabled', 'inactive'), ('not-found', 'inactive')):
            with self.subTest(state=state):
                result = self.check(unit='docker.socket', enabled=state[0], active=state[1])
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('docker.socket must be installed, disabled, and inactive', result.stderr)
