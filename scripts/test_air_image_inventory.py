"""Exercise the stock inventory gate without mounting or booting an image."""
import subprocess
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).with_name('verify-air-image.sh')


class AirImageInventory(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.status = self.root / 'var/lib/dpkg/status'
        self.status.parent.mkdir(parents=True)
        self.status.write_text('Package: lincot\nStatus: install ok installed\n')

    def check(self):
        return subprocess.run(['bash', str(GATE), str(self.root)],
                              capture_output=True, text=True)

    def test_air_fixture_is_accepted(self):
        self.assertEqual(self.check().returncode, 0)

    def test_absent_package_inventory_cannot_pass(self):
        self.status.unlink()
        self.assertEqual(self.check().returncode, 2)

    def test_retired_package_is_rejected(self):
        with self.status.open('a') as stream:
            stream.write('\nPackage: direwolf\nStatus: install ok installed\n')
        self.assertEqual(self.check().returncode, 1)

    def test_orphaned_unit_symlink_is_rejected(self):
        units = self.root / 'etc/systemd/system/multi-user.target.wants'
        units.mkdir(parents=True)
        (units / 'aryaos-bt-pan.service').symlink_to('/missing')
        self.assertEqual(self.check().returncode, 1)
