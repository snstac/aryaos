"""AryaOS own-position publisher and build-path invariants."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


class GutCheckCutoverTests(unittest.TestCase):
    def test_manifest_and_overlay_install_gutcheck_not_lincot(self):
        manifest = text("manifests/aryaos-sensor-packages.yml")
        control = text("packaging/aryaos-overlay/control")
        self.assertIn("  - gutcheck", manifest)
        self.assertNotIn("  - lincot", manifest)
        self.assertNotIn("  - cockpit-lincot", manifest)
        self.assertIn("gutcheck (>= 0.5.0)", control)
        self.assertNotIn("lincot (>=", control)

    def test_both_stage_paths_have_one_publisher(self):
        for path in ("config", "config.docker", "site.yml"):
            self.assertNotIn("stage-lincot", text(path))
            self.assertIn("stage-gutcheck", text(path))
        for path in ("stages/stage-pytak/tasks/config.yml",
                     "stages/stage-cotbridge/tasks/cotbridge.yml"):
            self.assertNotIn("/lib/systemd/system/lincot.service", text(path))
        self.assertFalse((ROOT / "stages/stage-lincot").exists())
        role = text("stages/stage-gutcheck/tasks/main.yml")
        self.assertIn("gutcheck-migration/prior-systemd", role)
        self.assertNotIn("state: started", role)
        self.assertIn("POSITION_ENABLED=1", text("shared_files/gutcheck/gutcheck.default"))
        self.assertIn("Conflicts=lincot.service", text("shared_files/gutcheck/systemd/gutcheck.service.d/aryaos-position.conf"))

    def test_upgrade_migrates_before_stopping_old_publisher(self):
        post = text("packaging/aryaos-overlay/postinst")
        self.assertIn("aryaos-gutcheck-migrate", post)
        self.assertIn("systemctl mask lincot.service", post)
        self.assertLess(post.index("aryaos-gutcheck-migrate"), post.index("systemctl mask lincot.service"))
        self.assertIn('"$old_active" != active', post)
        self.assertIn('POSITION_ENABLED=0', post)
        self.assertIn('prior-systemd', post)
        self.assertIn('systemctl disable gutcheck.service', post)
        helper = text("shared_files/aryaos/aryaos-gutcheck-migrate")
        self.assertIn("COT_UID", helper)
        self.assertIn("REMARKS_EXTRA", helper)
        self.assertNotIn("source /etc/default/lincot", helper)

    def test_operator_inventory_has_gutcheck(self):
        self.assertIn('"gutcheck"', text("shared_files/aryaos/aryaos-health"))
        self.assertIn("gutcheck", text("shared_files/aryaos/cgi-bin/aryaos-portal-status"))
        self.assertIn("gutcheck", text("shared_files/aryaos/aryaos-support-bundle"))
        self.assertIn("gutcheck", text("scripts/verify-image.sh"))
        self.assertIn("12-gutcheck", text("docs/testing-dev-pi.md"))


if __name__ == "__main__":
    unittest.main()
