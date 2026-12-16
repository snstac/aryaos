#!/usr/bin/env python3
"""Behavioural tests for postinst's legacy-role migration and reapply.

Review finding B1 (PR #302, "manned/unmanned presets; air = union"): this
migration used to call `aryaos-role set <role>`, which re-derives a role's
capability set via `role_caps()` at *upgrade* time, not at the time the
migration was written. When a preset's definition changes later (exactly
what #302 did to `air`), a box frozen since before that migration was
written silently jumps to the new definition on a routine, non-deliberate
package upgrade -- contradicting the project's own invariant that only a
deliberate `aryaos-role set <role>` / Cockpit "Apply role" picks up a new
preset. `scripts/test_service_defaults.py` only pinned the literal
case-pattern TEXT of this block; these tests actually RUN the extracted
shell logic and assert the resulting capability set, so a future edit that
reintroduces re-derivation (or silently changes the frozen literal) fails
here even if the text patterns still look superficially right.
"""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).parents[1]
POSTINST = ROOT / "packaging/aryaos-overlay/postinst"
ROLE = ROOT / "shared_files/aryaos/aryaos-role"


def _extract_migration_snippet():
    """Pull just the configured_role/configured_caps -> aryaos_caps_migration
    block out of the real shipped postinst (not a hand-copied duplicate)."""
    text = POSTINST.read_text(encoding="utf-8")
    start = text.index('configured_role="$(sed -n')
    end = text.index("      # Older discovery releases", start)
    return text[start:end]


def _migration_caps(configured_role, configured_caps):
    """Run the real migration snippet against a stubbed aryaos-config.txt
    and return the resulting $aryaos_caps_migration (empty string if the
    migration did not match, exactly like the real postinst)."""
    snippet = _extract_migration_snippet()
    with tempfile.TemporaryDirectory() as root:
        config = Path(root) / "aryaos-config.txt"
        config.write_text(
            f'ARYAOS_ROLE="{configured_role}"\n'
            f'ARYAOS_CAPABILITIES="{configured_caps}"\n',
            encoding="utf-8",
        )
        script = (
            f'aryaos_config="{config}"\n'
            'aryaos_caps_migration=""\n'
            f"{snippet}\n"
            'printf \'%s\' "$aryaos_caps_migration"\n'
        )
        result = subprocess.run(
            ["sh", "-c", script], text=True, capture_output=True, timeout=10
        )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _live_role_caps(role):
    """Call the shipped aryaos-role's role_caps() for ROLE directly, the way
    `aryaos-role set <role>` (what postinst must NOT call here) would."""
    role_src = ROLE.read_text(encoding="utf-8")
    start = role_src.index("role_caps() {")
    end = role_src.index("\n}\n", start) + 2
    body = role_src[start:end]
    script = f'{body}\nrole_caps "{role}"\n'
    result = subprocess.run(
        ["bash", "-c", script], text=True, capture_output=True, timeout=10
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


class ConfigureCapabilitiesTestCase(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = root = Path(temp)
        self.config = root / "etc/aryaos/aryaos-config.txt"
        self.config.parent.mkdir(parents=True)
        self.tasks = self.config.with_name("sdr-tasks")
        self.nm_marker = root / "etc/NetworkManager/conf.d/99-aryaos-wifi-rid-unmanaged.conf"
        self.log = root / "systemctl.log"
        fake_bin = root / "usr/local/sbin"
        fake_bin.mkdir(parents=True)
        self.role = fake_bin / "aryaos-role"
        # Run the real role logic, with all system paths under the fixture.
        role_src = ROLE.read_text(encoding="utf-8")
        self.role.write_text(role_src.replace("/etc/", f"{root}/etc/").replace(
            "/usr/local/sbin/", f"{fake_bin}/"
        ), encoding="utf-8")
        (fake_bin / "id").write_text("#!/bin/sh\nprintf '0\\n'\n", encoding="utf-8")
        (fake_bin / "systemctl").write_text(
            '#!/bin/sh\nprintf "%s\\n" "$*" >> "$SYSTEMCTL_LOG"\n'
            'if [ "$1" = list-unit-files ]; then printf "%s disabled\\n" "$3"; fi\n',
            encoding="utf-8",
        )
        for helper in fake_bin.iterdir():
            helper.chmod(0o755)
        self.env = dict(os.environ, PATH=f"{fake_bin}:{os.defpath}",
                        ARYAOS_SITE_CONFIG=str(self.config), SYSTEMCTL_LOG=str(self.log))

        # Run the real stored-config read, migration decision and reapply arm.
        # Skip unrelated package work (users, initramfs, other services).
        postinst = POSTINST.read_text(encoding="utf-8")
        start = postinst.index("      if [ -x /usr/local/sbin/aryaos-role ]; then")
        end = postinst.index("      systemctl start NetworkManager-wait-online.service", start)
        reapply = postinst[start:end].replace("/etc/", f"{root}/etc/").replace(
            "/usr/local/sbin/", f"{fake_bin}/"
        )
        self.script = (
            f"aryaos_config={shlex.quote(str(self.config))}\n"
            'aryaos_caps_migration=""\nconfigured_sdr_tasks=""\n'
            f'if [ -s {shlex.quote(str(self.tasks))} ]; then '
            f'configured_sdr_tasks="$(cat {shlex.quote(str(self.tasks))})"; fi\n'
            f"{_extract_migration_snippet()}\n{reapply}"
        )

    def run_configure(self):
        result = subprocess.run(["sh", "-ec", self.script], env=self.env, cwd=self.root,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stderr, self.log.read_text(encoding="utf-8") if self.log.exists() else ""

    def test_configure_reapplies_supported_units_and_warns_for_removed_capability(self):
        self.config.write_text('ARYAOS_ROLE="cuas"\nARYAOS_CAPABILITIES="dji sik sapient"\n'
                               'SENSOR_BEACON=0\n', encoding="utf-8")
        self.tasks.write_text("fixture-task\n", encoding="utf-8")
        self.nm_marker.parent.mkdir(parents=True)
        self.nm_marker.touch()

        stderr, units = self.run_configure()

        self.assertIn('ARYAOS_CAPABILITIES="dji sik"', self.config.read_text())
        self.assertIn('SENSOR_BEACON=0', self.config.read_text())
        self.assertIn("sapient", stderr)
        self.assertIn("enable --now dronecot-dji\n", units)
        self.assertIn("enable --now sikw00fcot\n", units)
        self.assertIn("disable --now dronecot-dronescout\n", units)
        self.assertFalse(self.nm_marker.exists())
        self.assertEqual(self.tasks.read_text(), "fixture-task\n")
        self.assertIn("enable --now aryaos-sdr-tasks.service\n", units)
        self.assertNotIn("sapient", self.run_configure()[0])

    def test_configure_with_only_unsupported_caps_applies_empty_set(self):
        self.config.write_text('ARYAOS_CAPABILITIES="acars"\n', encoding="utf-8")
        stderr, units = self.run_configure()
        self.assertIn('ARYAOS_CAPABILITIES=""', self.config.read_text())
        self.assertIn("acars", stderr)
        self.assertIn("disable --now dronecot-dji\n", units)
        self.assertNotIn("enable --now", units)

    def test_manual_caps_still_rejects_unknown_tokens(self):
        original = 'ARYAOS_CAPABILITIES="dji"\n'
        self.config.write_text(original, encoding="utf-8")
        result = subprocess.run([str(self.role), "caps", "dji", "acars"], env=self.env,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.config.read_text(), original)
        self.assertFalse(self.log.exists())

    def test_configure_keeps_legacy_alias_and_does_not_expand_globs(self):
        (self.root / "adsb").touch()
        self.config.write_text('ARYAOS_CAPABILITIES="ds101,*"\n', encoding="utf-8")
        stderr, units = self.run_configure()
        self.assertIn('ARYAOS_CAPABILITIES="rid"', self.config.read_text())
        self.assertIn("*", stderr)
        self.assertIn("enable --now dronecot-dronescout\n", units)
        self.assertIn("disable --now readsb\n", units)

    def test_configure_preserves_frozen_air_migration(self):
        self.config.write_text('ARYAOS_ROLE="air"\nARYAOS_CAPABILITIES="adsb"\n',
                               encoding="utf-8")
        stderr, units = self.run_configure()
        self.assertEqual(stderr, "")
        self.assertIn('ARYAOS_CAPABILITIES="adsb rid"', self.config.read_text())
        self.assertIn("enable --now dronecot-dronescout\n", units)
        self.assertIn("disable --now dronecot-dji\n", units)


    def test_legacy_1090_decoder_switches_to_readsb_before_reapply(self):
        for old in ('dump1090_fa', '"dump1090_fa"', "'dump1090_fa'"):
            with self.subTest(old=old):
                self.log.unlink(missing_ok=True)
                self.config.write_text('ARYAOS_CAPABILITIES="adsb rid"\n'
                                       f'ARYAOS_ADSB_DECODER={old}\nSENSOR_BEACON=0\n')
                _, units = self.run_configure()
                self.assertIn('ARYAOS_ADSB_DECODER=readsb\n', self.config.read_text())
                self.assertIn('ARYAOS_CAPABILITIES="adsb rid"\n', self.config.read_text())
                self.assertIn('SENSOR_BEACON=0\n', self.config.read_text())
                self.assertLess(units.index('disable --now dump1090-fa.service\n'),
                                units.index('enable --now readsb\n'))
                self.log.unlink()
                self.assertNotIn('dump1090-fa', self.run_configure()[1])


class LegacyMigrationCapsTestCase(unittest.TestCase):
    def test_air_migration_applies_the_frozen_pre_dronescout_literal(self):
        """The only box this arm is meant to match: ARYAOS_ROLE=air,
        ARYAOS_CAPABILITIES=adsb (pre-DroneScout). It must land on the
        literal "adsb rid" (what `air` meant when this migration was
        written), never whatever role_caps("air") returns today."""
        self.assertEqual(_migration_caps("air", "adsb"), "adsb rid")

    def test_cuas_custom_set_is_not_migrated(self):
        self.assertEqual(_migration_caps("cuas", "dji sik"), "")

    def test_multi_custom_set_is_not_migrated(self):
        self.assertEqual(_migration_caps("multi", "adsb ais dji sik"), "")

    def test_frozen_air_literal_is_not_todays_role_caps_air(self):
        """Regression guard for the exact B1 bug: PR #302 changed
        role_caps("air") to include "dji". The frozen migration literal
        must differ from it -- if a future edit makes them equal again by
        deriving one from the other, this must fail."""
        self.assertEqual(_live_role_caps("air"), "adsb dji rid")
        self.assertEqual(_migration_caps("air", "adsb"), "adsb rid")
        self.assertNotEqual(_migration_caps("air", "adsb"), _live_role_caps("air"))

    def test_already_migrated_air_box_does_not_rematch(self):
        """The universal post-DroneScout fielded state (adsb rid) must not
        re-trigger this one-time migration on every subsequent upgrade."""
        self.assertEqual(_migration_caps("air", "adsb rid"), "")

    def test_unrelated_role_and_caps_do_not_trigger_any_migration(self):
        self.assertEqual(_migration_caps("manned", "adsb"), "")
        self.assertEqual(_migration_caps("", ""), "")
        self.assertEqual(_migration_caps("air", "adsb dji rid"), "")

    def test_postinst_never_calls_aryaos_role_set_for_this_migration(self):
        """Pin the fix itself: this path must call `aryaos-role caps` with
        the frozen literal, never `aryaos-role set <role>` (which is the
        call that re-derives via role_caps())."""
        postinst = POSTINST.read_text(encoding="utf-8")
        self.assertIn(
            '/usr/local/sbin/aryaos-role caps "$aryaos_caps_migration"', postinst
        )
        self.assertNotRegex(
            postinst, r"aryaos-role\s+set\s+\"\$aryaos_(role|caps)_migration\""
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
