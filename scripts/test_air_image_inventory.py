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
            for pkg in ('gutcheck', 'docker-ce', 'docker-ce-cli', 'containerd.io',
                        'docker-buildx-plugin', 'docker-compose-plugin')))
        self.units = self.root / 'usr/lib/systemd/system'
        self.units.mkdir(parents=True)
        for unit in ('docker.service', 'docker.socket', 'containerd.service'):
            target = 'sockets.target' if unit.endswith('.socket') else 'multi-user.target'
            (self.units / unit).write_text(f'[Install]\nWantedBy={target}\n')
        self.cockpit = self.root / 'usr/share/cockpit/aryaos'
        self.cockpit.mkdir(parents=True)
        (self.cockpit / 'aryaos.js').write_text('const CORE_SERVICES = ["cotbridge", "gutcheck", "gpsd"];\n')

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

    def test_lincot_package_is_rejected_but_gutcheck_is_accepted(self):
        with self.status.open('a') as stream:
            stream.write('\nPackage: lincot\nStatus: install ok installed\n')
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
