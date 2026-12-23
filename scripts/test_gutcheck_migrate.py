"""Offline migration fixture; no systemd, network, or host writes."""
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest

HELPER = Path(__file__).resolve().parents[1] / "shared_files/aryaos/aryaos-gutcheck-migrate"


def load():
    loader = importlib.machinery.SourceFileLoader("migrate", str(HELPER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class MigrationTests(unittest.TestCase):
    def test_effective_settings_preserve_uid_static_intent_and_literal_remarks(self):
        module = load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "etc/default").mkdir(parents=True)
            (root / "etc/aryaos").mkdir()
            (root / "etc/default/lincot").write_text('COT_UID="my-box"\nSTATIC_LAT=0\nSTATIC_LON=0\nGPS_INFO_CMD=/usr/local/bin/get_position.sh\nREMARKS_EXTRA="Check this box"\nPOLL_INTERVAL=61\nENABLED=1\nREMARKS_EXTRA_CMD=$(touch /tmp/never-run)\n')
            (root / "etc/aryaos/aryaos-config.txt").write_text('COT_URL=udp+wo://127.0.0.1:28087\n')
            target = root / "etc/default/gutcheck"
            target.write_text('COT_URL=udp+ro://239.2.3.1:6969\nPOSITION_ENABLED=0\n')
            result = module.prepare(root)
            self.assertTrue(result)
            updated = target.read_text()
            for line in ('COT_UID=my-box', 'STATIC_LAT=0', 'STATIC_LON=0', 'POSITION_FIXED=1', 'REMARKS_EXTRA="Check this box"', 'POSITION_COT_URL=udp+wo://127.0.0.1:28087'):
                self.assertIn(line, updated)
            self.assertNotIn('REMARKS_EXTRA_CMD=', updated)
            self.assertIn('POSITION_ENABLED=1', updated)
            snapshot = root / "var/lib/aryaos/gutcheck-migration"
            self.assertIn('COT_UID="my-box"', (snapshot / "prior-lincot").read_text())
            self.assertEqual((snapshot / "prior-gutcheck").read_text(),
                             'COT_URL=udp+ro://239.2.3.1:6969\nPOSITION_ENABLED=0\n')

    def test_malformed_legacy_position_fails_before_update(self):
        module = load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "etc/default").mkdir(parents=True)
            (root / "etc/default/lincot").write_text('STATIC_LAT=bad\nSTATIC_LON=2\n')
            target = root / "etc/default/gutcheck"
            target.write_text('POSITION_ENABLED=0\n')
            self.assertFalse(module.prepare(root))
            self.assertEqual(target.read_text(), 'POSITION_ENABLED=0\n')

    def test_no_lincot_uses_machine_identity_and_default(self):
        module = load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "etc/default").mkdir(parents=True)
            (root / "etc/machine-id").write_text('a' * 32)
            target = root / "etc/default/gutcheck"
            target.write_text('POSITION_ENABLED=0\n')
            self.assertTrue(module.prepare(root))
            self.assertIn('COT_UID=' + 'a' * 32, target.read_text())
            self.assertIn('POSITION_ENABLED=1', target.read_text())


if __name__ == '__main__':
    unittest.main()
