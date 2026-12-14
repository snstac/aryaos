from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / 'scripts/verify-public-image.sh'


class PublicImageTests(unittest.TestCase):
    def run_check(self, files, *, add_status=True, symlink=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            if add_status:
                files = {'var/lib/dpkg/status': 'Package: base-files\n\n', **files}
            for name, content in files.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content)
            if symlink:
                target = root / symlink
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to('/not-in-fixture')
            if not CHECKER.exists():
                self.fail('public image verifier is not implemented')
            return subprocess.run(['bash', CHECKER, root], capture_output=True, text=True)

    def test_stock_root_passes(self):
        self.assertEqual(self.run_check({'var/www/html/index.html': 'ADS-B'}).returncode, 0)

    def test_missing_package_inventory_fails(self):
        self.assertNotEqual(self.run_check({}, add_status=False).returncode, 0)

    def test_rejects_packages_units_pages_bindings_and_shipped_text(self):
        cases = [
            {'var/lib/dpkg/status': 'Package: cockpit-sapientcot\nStatus: install ok installed\n'},
            {'usr/lib/systemd/system/acarsdec.service': ''},
            {'usr/share/cockpit/aryaos/acarscot.html': ''},
            {'usr/local/lib/python3.13/dist-packages/sapient_msg/__init__.py': ''},
            {'usr/local/sbin/aryaos-role': '# SAPIENT'},
            {'var/www/html/index.html': 'ACARS'},
            {'etc/aryaos/aryaos-config.txt': 'sapient'},
        ]
        for files in cases:
            with self.subTest(path=next(iter(files))):
                self.assertEqual(self.run_check(files).returncode, 1)

    def test_full_image_stage_does_not_install_scanner_payload(self):
        # The package-only overlay fixture misses files installed by stage-base.
        # Model a vendor filename outside the overlay's extracted payload.
        result = self.run_check({'usr/share/vendor/scripts/acars-helper.nse': ''})
        self.assertEqual(result.returncode, 1)
        packages = ROOT / 'stages/stage-base/00-install/00-packages'
        self.assertNotIn('nmap', packages.read_text().splitlines())

    def test_rejects_dangling_unit_links(self):
        self.assertEqual(self.run_check({}, symlink='etc/systemd/system/test.target.wants/acarsdec.service').returncode, 1)

    def test_rejects_gpscot_packages_and_unit_links(self):
        for package in ('gpscot', 'cockpit-gpscot'):
            with self.subTest(package=package):
                result = self.run_check({'var/lib/dpkg/status': f'Package: {package}\n'})
                self.assertEqual(result.returncode, 1, result.stderr)
        result = self.run_check({}, symlink='etc/systemd/system/multi-user.target.wants/gpscot.service')
        self.assertEqual(result.returncode, 1, result.stderr)
