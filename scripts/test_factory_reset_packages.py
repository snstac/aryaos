"""Non-destructive source contracts for the reset package-default branch.

Behavioral, isolated-root dpkg tests live in test_factory_reset_conffile_real_dpkg.py.
Never execute the entire destructive reset helper in a unit test.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "shared_files/aryaos/aryaos-factory-reset"


class PackageResetContracts(unittest.TestCase):
    def test_gateway_list_is_explicit_and_excludes_retired_packages(self):
        source = SOURCE.read_text()
        self.assertIn("GATEWAYS=(adsbcot dronecot gutcheck cotbridge)", source)
        self.assertNotIn("install aiscot", source)
        self.assertNotIn("install gdlcot", source)

    def test_reset_reinstall_has_confmiss_and_recovery_guard(self):
        source = SOURCE.read_text()
        self.assertIn("--force-confmiss", source)
        self.assertIn('install "${gateway_reinstall[@]}"', source)
        self.assertNotIn("--force-confnew", source)
        self.assertIn("dpkg --configure -a", source)
        self.assertIn("warning: Sensor package reinstall failed", source)
        self.assertIn("gateway default byte check failed", source)

    def test_build_and_image_verification_cover_package_bytes(self):
        builder = (ROOT / "scripts/bundle-gateway-defaults.sh").read_text()
        image = (ROOT / "scripts/verify-image.sh").read_text()
        stage = (ROOT / "stages/stage-bt-pan/01-sensors-off/00-run-chroot.sh").read_text()
        self.assertIn("dpkg-deb -x", builder)
        self.assertIn("${Conffiles}", builder)
        self.assertIn("/usr/src/bundle-gateway-defaults.sh", stage)
        self.assertIn("bundled default equals installed package conffile", image)

    def test_hil_and_15_lifecycle_check_post_reset_package_hashes(self):
        hil = (ROOT / "scripts/aryaos-lifecycle-hil.sh").read_text()
        check = (ROOT / "scripts/aryaos-test/tests/15-lifecycle.sh").read_text()
        self.assertIn("gateway-defaults-after-reset.txt", hil)
        self.assertIn("post-reset gateway defaults differ from packaged bytes; no restore", hil)
        self.assertIn("ARYAOS_EXPECT_RESET_DEFAULTS", check)
        self.assertIn("post-reset default equals packaged bytes", check)

        guide = (ROOT / "docs/operations/factory-reset.md").read_text()
        self.assertIn("This works offline", guide)
        self.assertIn("A failed reinstall restores the previous files", guide)
        self.assertIn("nonzero status", guide)


if __name__ == "__main__":
    unittest.main()
