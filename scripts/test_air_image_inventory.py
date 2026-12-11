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


# The Air exclusions the stock image must keep. Each one is checked against
# the gate's behavior (exit code and refusal reason), never against the
# gate's source text, so dropping a name from the gate fails its case.
EXCLUDED_PACKAGES = (
    'aiscot', 'ais-catcher', 'aiscatcher', 'aprscot', 'direwolf',
    'sikw00fcot', 'gdlcot', 'gdl90', 'gutcheck', 'spyserver',
)
EXCLUDED_PATHS = EXCLUDED_PACKAGES + ('aryaos-ais-sdr', 'bt-pan')

PACKAGE_REASON = 'Unexpected package in stock Air image\n'
PATH_REASON = 'Unexpected path in stock Air image\n'

# A harmless Air package. Excluded names appear only outside its Package
# line, which the gate must not count as shipped software.
AIR_RECORD = (
    'Package: lincot\n'
    'Status: install ok installed\n'
    'Conflicts: direwolf\n'
    'Description: synthetic Air package\n'
    ' Mentions aiscot and spyserver only in this description.\n'
)


def record(package, state):
    return 'Package: %s\nStatus: %s\n' % (package, state)


class AirImageExclusionFixtures(unittest.TestCase):
    """Pin each declared Air exclusion with synthetic image roots."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='air-gate-')
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.roots = 0

    def new_root(self, *records):
        """Make a fresh synthetic image root under the scratch directory."""
        self.roots += 1
        root = self.scratch / ('root-%02d' % self.roots)
        status = root / 'var/lib/dpkg/status'
        status.parent.mkdir(parents=True)
        status.write_text('\n'.join((AIR_RECORD,) + records))
        return root

    def assertGate(self, root, returncode, stderr):
        result = subprocess.run(['bash', str(GATE), str(root)],
                                capture_output=True, text=True,
                                timeout=30, check=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (returncode, '', stderr))

    def test_harmless_air_package_and_paths_pass(self):
        root = self.new_root()
        (root / 'usr/bin').mkdir(parents=True)
        (root / 'usr/bin/lincot').write_text('synthetic\n')
        units = root / 'etc/systemd/system/multi-user.target.wants'
        units.mkdir(parents=True)
        (units / 'lincot.service').symlink_to('missing-unit-target')
        self.assertGate(root, 0, '')

    def test_each_installed_excluded_package_is_rejected(self):
        for name in EXCLUDED_PACKAGES:
            for package in (name, 'cockpit-' + name):
                with self.subTest(package=package):
                    root = self.new_root(record(package, 'install ok installed'))
                    self.assertGate(root, 1, PACKAGE_REASON)

    def test_excluded_package_is_rejected_when_not_installed(self):
        for name in EXCLUDED_PACKAGES:
            for state in ('install ok unpacked', 'deinstall ok config-files'):
                with self.subTest(package=name, state=state):
                    root = self.new_root(record(name, state))
                    self.assertGate(root, 1, PACKAGE_REASON)

    def test_orphan_excluded_path_is_rejected_without_a_package_record(self):
        for name in EXCLUDED_PATHS:
            with self.subTest(path=name):
                root = self.new_root()
                orphan = root / 'usr/local/bin' / name
                orphan.parent.mkdir(parents=True)
                orphan.write_text('synthetic\n')
                self.assertGate(root, 1, PATH_REASON)

    def test_dangling_excluded_symlink_is_rejected_without_a_package_record(self):
        for name in EXCLUDED_PATHS:
            with self.subTest(path=name):
                root = self.new_root()
                units = root / 'etc/systemd/system/multi-user.target.wants'
                units.mkdir(parents=True)
                link = units / (name + '.service')
                link.symlink_to('missing-unit-target')
                self.assertTrue(link.is_symlink())
                self.assertFalse(link.exists())
                self.assertGate(root, 1, PATH_REASON)
