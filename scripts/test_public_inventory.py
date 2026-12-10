import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / 'shared_files/aryaos/aryaos-role'
PUBLIC = {'adsb', 'uat', 'ais', 'dji', 'wifi-rid', 'ble-rid', 'rid', 'sik'}


class PublicInventoryTests(unittest.TestCase):
    def test_role_list_advertises_only_supported_capabilities(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / 'site.conf'
            config.write_text('ARYAOS_CAPABILITIES="adsb unsupported rid"\n')
            env = {**os.environ, 'ARYAOS_SITE_CONFIG': str(config)}
            result = subprocess.check_output(['bash', ROLE, 'list'], env=env, text=True)
        data = json.loads(result)
        self.assertEqual(set(data['caps']), PUBLIC)
        self.assertEqual(data['capabilities'], 'adsb rid')
        public_units = {u for cap in data['caps'].values() for u in cap['units']}
        self.assertTrue(all(set(r['units']) <= public_units for r in data['roles'].values()))

    def test_role_usage_advertises_only_supported_capabilities(self):
        result = subprocess.run(['bash', ROLE], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        caps_line = next(line for line in result.stderr.splitlines() if line.strip().startswith('caps:'))
        self.assertEqual(set(caps_line.split('(', 1)[0].split(':', 1)[1].split()), PUBLIC)
