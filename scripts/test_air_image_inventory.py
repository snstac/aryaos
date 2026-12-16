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
        self.status.write_text('\n'.join(
            f'Package: {pkg}\nStatus: install ok installed\nArchitecture: arm64\nVersion: 1\n'
            for pkg in ('lincot', 'docker-ce', 'docker-ce-cli', 'containerd.io',
                        'docker-buildx-plugin', 'docker-compose-plugin')))
        self.units = self.root / 'usr/lib/systemd/system'
        self.units.mkdir(parents=True)
        for unit in ('docker.service', 'docker.socket', 'containerd.service'):
            target = 'sockets.target' if unit.endswith('.socket') else 'multi-user.target'
            (self.units / unit).write_text(f'[Install]\nWantedBy={target}\n')
        self.cockpit = self.root / 'usr/share/cockpit/aryaos'
        self.cockpit.mkdir(parents=True)
        (self.cockpit / 'aryaos.js').write_text('const CORE_SERVICES = ["cotbridge", "lincot", "gpsd"];\n')

    def check(self):
        return subprocess.run(['bash', str(GATE), str(self.root)],
                              capture_output=True, text=True)

    def test_air_fixture_is_accepted(self):
        self.assertEqual(self.check().returncode, 0)

    def test_absent_package_inventory_cannot_pass(self):
        self.status.unlink()
        self.assertEqual(self.check().returncode, 2)

    def test_extra_sdr_package_families_are_independently_rejected(self):
        stock = self.status.read_text()
        suffixes = ('all', 'lms7', 'remote', 'bladerf', 'uhd', 'airspy',
                    'hackrf', 'audio', 'mirisdr', 'osmosdr', 'redpitaya', 'rfspace')
        packages = [f'{prefix}-module-{suffix}' for prefix in ('soapysdr', 'soapysdr0.8')
                    for suffix in suffixes]
        packages += ['dump1090-fa', 'liblimesuite22.09-1', 'liblimesuite23.11-1',
                     'limesuite', 'limesuite-udev', 'libbladerf2', 'bladerf',
                     'bladerf-fpga-hostedx40', 'libhackrf-dev', 'librtlsdr-dev',
                     'libsoapysdr-dev', 'libairspy0', 'libmirisdr4', 'libosmosdr0',
                     'libuhd4.8.0', 'soapyosmo-common0.8', 'python3-soapysdr']
        for package in packages:
            with self.subTest(package=package):
                self.status.write_text(stock + f'\nPackage: {package}\nStatus: install ok installed\n')
                result = self.check()
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(package, result.stderr)
        self.status.write_text(stock)
        self.assertEqual(self.check().returncode, 0)

    def test_bladerf_bitstream_is_rejected_without_a_package(self):
        blob = self.root / 'usr/share/decimate8-x40.rbf'
        blob.touch()
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('.rbf', result.stderr)

    def test_retired_package_is_rejected(self):
        with self.status.open('a') as stream:
            stream.write('\nPackage: direwolf\nStatus: install ok installed\n')
        self.assertEqual(self.check().returncode, 1)

    def test_orphaned_unit_symlink_is_rejected(self):
        units = self.root / 'etc/systemd/system/multi-user.target.wants'
        units.mkdir(parents=True)
        (units / 'aryaos-bt-pan.service').symlink_to('/missing')
        self.assertEqual(self.check().returncode, 1)

    def test_gpscot_packages_are_rejected(self):
        stock = self.status.read_text()
        for package in ('gpscot', 'cockpit-gpscot'):
            with self.subTest(package=package):
                self.status.write_text(stock + f'\nPackage: {package}\nStatus: install ok installed\n')
                result = self.check()
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('Unexpected package', result.stderr)

    def test_gpscot_unit_is_rejected_without_package(self):
        (self.units / 'gpscot.service').touch()
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('Unexpected path', result.stderr)

    def test_retired_name_in_installed_cockpit_asset_is_rejected(self):
        (self.cockpit / 'aryaos.js').write_text('const CORE_SERVICES = ["cotbridge", "gpscot"];\n')
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('Unexpected Cockpit Air asset content', result.stderr)

    def test_missing_cockpit_assets_cannot_pass(self):
        (self.cockpit / 'aryaos.js').unlink()
        self.cockpit.rmdir()
        result = self.check()
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_docker_package_must_be_installed(self):
        self.status.write_text(self.status.read_text().replace(
            'Package: docker-ce\nStatus: install ok installed',
            'Package: docker-ce\nStatus: deinstall ok config-files'))
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('docker-ce must be installed', result.stderr)

    def test_docker_unit_must_exist(self):
        (self.units / 'docker.socket').unlink()
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('docker.socket must be installed and disabled', result.stderr)

    def test_docker_unit_cannot_be_enabled(self):
        for unit in ('docker.service', 'docker.socket', 'containerd.service'):
            with self.subTest(unit=unit):
                target = 'sockets.target' if unit.endswith('.socket') else 'multi-user.target'
                wants = self.root / 'etc/systemd/system' / f'{target}.wants'
                wants.mkdir(parents=True, exist_ok=True)
                link = wants / unit
                link.symlink_to(f'/usr/lib/systemd/system/{unit}')
                try:
                    result = self.check()
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn(f'{unit} must be installed and disabled', result.stderr)
                finally:
                    link.unlink()


# The Air exclusions the stock image must keep. Each one is checked against
# the gate's behavior (exit code and refusal reason), never against the
# gate's source text, so dropping a name from the gate fails its case.
EXCLUDED_PACKAGES = (
    'aiscot', 'ais-catcher', 'aiscatcher', 'aprscot', 'direwolf',
    'sikw00fcot', 'gdlcot', 'gdl90', 'gutcheck', 'spyserver', 'gpscot',
)
EXCLUDED_PATHS = EXCLUDED_PACKAGES + (
    'aryaos-ais-sdr', 'bt-pan', 'dump1090-fa', 'aryaos-soapyremote',
)

PACKAGE_REASON = 'Unexpected package in stock Air image\n'
PATH_REASON = 'Unexpected path in stock Air image\n'

# A harmless Air package. Excluded names appear only outside its Package
# line, which the gate must not count as shipped software.
AIR_RECORD = (
    'Package: lincot\n'
    'Status: install ok installed\n'
    'Architecture: arm64\n'
    'Version: 1\n'
    'Conflicts: direwolf\n'
    'Description: synthetic Air package\n'
    ' Mentions aiscot and spyserver only in this description.\n'
)

# The rest of a stock root: Docker installed with its units disabled, and
# the Cockpit Air assets, so each case differs from the passing control
# only by its one excluded item.
DOCKER_PACKAGES = ('docker-ce', 'docker-ce-cli', 'containerd.io',
                   'docker-buildx-plugin', 'docker-compose-plugin')
DOCKER_UNITS = ('docker.service', 'docker.socket', 'containerd.service')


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
        """Make a fresh synthetic stock image root under the scratch directory."""
        self.roots += 1
        root = self.scratch / ('root-%02d' % self.roots)
        status = root / 'var/lib/dpkg/status'
        status.parent.mkdir(parents=True)
        stock = tuple('Package: %s\nStatus: install ok installed\n'
                      'Architecture: arm64\nVersion: 1\n' % package
                      for package in DOCKER_PACKAGES)
        status.write_text('\n'.join((AIR_RECORD,) + stock + records))
        units = root / 'usr/lib/systemd/system'
        units.mkdir(parents=True)
        for unit in DOCKER_UNITS:
            target = 'sockets.target' if unit.endswith('.socket') else 'multi-user.target'
            (units / unit).write_text('[Install]\nWantedBy=%s\n' % target)
        cockpit = root / 'usr/share/cockpit/aryaos'
        cockpit.mkdir(parents=True)
        (cockpit / 'aryaos.js').write_text('const CORE_SERVICES = ["cotbridge", "lincot"];\n')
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
