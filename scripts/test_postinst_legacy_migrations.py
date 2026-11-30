#!/usr/bin/env python3
"""Behavioural tests for postinst's one-time legacy-role migration.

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

from pathlib import Path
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
    end = text.index("\n      esac\n", start) + len("\n      esac\n")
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


class LegacyMigrationCapsTestCase(unittest.TestCase):
    def test_air_migration_applies_the_frozen_pre_dronescout_literal(self):
        """The only box this arm is meant to match: ARYAOS_ROLE=air,
        ARYAOS_CAPABILITIES=adsb (pre-DroneScout). It must land on the
        literal "adsb rid" (what `air` meant when this migration was
        written), never whatever role_caps("air") returns today."""
        self.assertEqual(_migration_caps("air", "adsb"), "adsb rid")

    def test_cuas_migration_applies_the_frozen_literal(self):
        self.assertEqual(
            _migration_caps("cuas", "dji sik sapient"), "dji rid sik sapient"
        )

    def test_multi_migration_applies_the_frozen_literal(self):
        self.assertEqual(
            _migration_caps("multi", "adsb ais dji sik sapient"),
            "adsb ais dji rid sik sapient",
        )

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
