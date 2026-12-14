"""Check the Node-RED installer policy without a running service manager."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / 'stages/stage-node-red'
PALETTE = ROOT / 'shared_files/node-red'
UNIT = 'nodered.service'
SYSTEMCTL = shutil.which('systemctl')


class NodeRedDefaultsTest(unittest.TestCase):
    @unittest.skipUnless(SYSTEMCTL, 'requires offline systemctl')
    def test_image_stage_disables_an_enabled_unit_without_masking_it(self):
        assert SYSTEMCTL is not None
        stage = (STAGE / '00-install/01-run-chroot.sh').read_text()
        commands = re.findall(r'^systemctl (.+)$', stage, re.M)
        self.assertTrue(commands, 'image stage must set boot enablement')
        with tempfile.TemporaryDirectory() as tmp:
            unit_dir = Path(tmp) / 'usr/lib/systemd/system'
            unit_dir.mkdir(parents=True)
            (unit_dir / UNIT).write_text('[Install]\nWantedBy=multi-user.target\n')

            def ctl(*args):
                return subprocess.run([SYSTEMCTL, '--root', tmp, *args],
                                      capture_output=True, text=True, timeout=5)

            self.assertEqual(ctl('enable', UNIT).returncode, 0)
            for command in commands:
                args = command.split()
                self.assertIn(args[0], ('enable', 'disable'))
                self.assertEqual(len(args), 2)
                self.assertIn(args[1], ('nodered', UNIT))
                result = ctl(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(ctl('is-enabled', UNIT).stdout.strip(), 'disabled')
            self.assertEqual(ctl('enable', UNIT).returncode, 0)
            self.assertEqual(ctl('is-enabled', UNIT).stdout.strip(), 'enabled')

    def test_ansible_does_not_override_operator_service_state(self):
        role = (STAGE / 'tasks/main.yml').read_text()
        blocks = re.split(r'^- name: ', role, flags=re.M)
        for block in blocks:
            if 'nodered.service' in block:
                self.assertNotRegex(block, r'(?m)^\s+(?:enabled:|state:\s*(?:started|stopped|restarted|reloaded))')

    def test_palette_and_optional_flows_do_not_need_worldmap(self):
        lock = json.loads((PALETTE / 'package-lock.json').read_text())['packages']
        self.assertFalse(any('node-red-contrib-web-worldmap' in path for path in lock))
        self.assertEqual(lock['node_modules/engine.io']['version'], '6.6.13')
        self.assertEqual(lock['node_modules/ws']['version'], '8.23.1')
        flows = json.loads((PALETTE / 'aryaos_flows.json').read_text())
        for node in flows:
            self.assertNotIn('worldmap', node['type'])
            self.assertNotEqual(node.get('label'), 'Maps')
