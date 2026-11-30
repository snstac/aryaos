#!/usr/bin/env python3
"""Behavior tests for the legacy role presets exposed to Cockpit."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).parents[1]
ROLE = ROOT / "shared_files/aryaos/aryaos-role"


def _role_list(config_text):
    """Run `aryaos-role list` against a stubbed site config; return parsed JSON."""
    with tempfile.TemporaryDirectory() as root:
        config = Path(root) / "aryaos-config.txt"
        config.write_text(config_text, encoding="utf-8")
        env = os.environ.copy()
        env["ARYAOS_SITE_CONFIG"] = str(config)
        result = subprocess.run(
            [str(ROLE), "list"],
            env=env,
            text=True,
            capture_output=True,
            check=False,
            timeout=10,
        )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _role_caps(role):
    """Call role_caps() for ROLE in isolation (no root, no systemctl)."""
    role_src = ROLE.read_text(encoding="utf-8")
    start = role_src.index("role_caps() {")
    # role_caps() is a single top-level function; find its matching closing
    # brace (the next line that is exactly "}").
    end = role_src.index("\n}\n", start) + 2
    body = role_src[start:end]
    script = f'{body}\nrole_caps "{role}"\n'
    result = subprocess.run(
        ["bash", "-c", script], text=True, capture_output=True, timeout=10
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


class RolePresetTestCase(unittest.TestCase):
    def test_custom_capabilities_clear_stale_legacy_role(self):
        role = ROLE.read_text(encoding="utf-8")

        persist = role.split("persist_and_settle() {", 1)[1].split("\n}", 1)[0]
        self.assertIn('config_set ARYAOS_ROLE ""', persist)

    def test_air_cuas_and_multi_include_dronescout(self):
        payload = _role_list(
            'ARYAOS_ROLE="air"\n'
            'ARYAOS_CAPABILITIES="adsb rid"\n'
            'ARYAOS_ADSB_DECODER=readsb\n',
        )
        self.assertEqual(payload["current"], "air")
        self.assertEqual(payload["capabilities"], "adsb rid")
        for preset in ("air", "cuas", "multi"):
            self.assertIn(
                "dronecot-dronescout", payload["roles"][preset]["units"]
            )
        self.assertIn("dronecot-dji", payload["roles"]["air"]["units"])
        self.assertIn("dronecot-dji", payload["roles"]["cuas"]["units"])

    # -- manned / unmanned / air -----------------------------------------

    def test_manned_is_adsb_only(self):
        """Crewed aircraft: 1090/978. Not acars -- that needs a VHF antenna
        discovery never assumes is present, so it stays a deliberate add-on
        (`aryaos-role caps adsb acars`)."""
        self.assertEqual(_role_caps("manned"), "adsb")

    def test_unmanned_is_passive_drone_detection_only(self):
        """dji and rid both have an ExecCondition hardware guard (AntSDR /
        DroneScout) that skips the unit cleanly when absent -- the same
        property multi and cuas already rely on. wifi-rid/ble-rid need an
        external adapter with no such guard and are excluded; sik/sapient are
        telemetry/C-UAS fusion, not detection, and stay cuas-only."""
        self.assertEqual(_role_caps("unmanned"), "dji rid")
        self.assertNotIn("wifi-rid", _role_caps("unmanned").split())
        self.assertNotIn("ble-rid", _role_caps("unmanned").split())
        self.assertNotIn("sik", _role_caps("unmanned").split())
        self.assertNotIn("sapient", _role_caps("unmanned").split())

    def test_air_is_the_union_of_manned_and_unmanned(self):
        manned = set(_role_caps("manned").split())
        unmanned = set(_role_caps("unmanned").split())
        air = set(_role_caps("air").split())
        self.assertEqual(air, manned | unmanned)
        self.assertEqual(_role_caps("air"), "adsb dji rid")

    def test_air_grew_relative_to_the_pre_split_definition(self):
        """Documents the behaviour change: fielded boxes applying `air` again
        now also get dji, not just adsb+rid. Reapplying is deliberate (Cockpit
        'Apply role' or `aryaos-role set air`); routine boot/upgrade paths
        re-apply the stored ARYAOS_CAPABILITIES string verbatim and do not
        pick this up on their own (see persist_and_settle / postinst)."""
        air_units = set(_role_caps("air").split())
        self.assertIn("dji", air_units)
        self.assertTrue({"adsb", "rid"}.issubset(air_units))

    def test_all_legacy_roles_remain_valid_including_new_presets(self):
        for role in ("multi", "air", "manned", "unmanned", "maritime", "cuas", "relay"):
            # role_caps() must resolve every name in LEGACY_ROLES without error.
            _role_caps(role)  # raises/asserts on non-zero exit

    def test_legacy_roles_variable_lists_the_new_presets(self):
        role_src = ROLE.read_text(encoding="utf-8")
        m = role_src.split('LEGACY_ROLES="', 1)[1].split('"', 1)[0]
        legacy_roles = m.split()
        for role in ("multi", "air", "manned", "unmanned", "maritime", "cuas", "relay"):
            self.assertIn(role, legacy_roles)

    def test_cockpit_role_list_json_includes_new_presets(self):
        """`aryaos-role list` backs the Cockpit Device role card's <select>;
        its `roles` map must carry manned/unmanned alongside the existing
        presets so the card can offer them."""
        payload = _role_list('ARYAOS_ROLE=""\nARYAOS_CAPABILITIES=""\n')
        for role in ("multi", "air", "manned", "unmanned", "maritime", "cuas", "relay"):
            self.assertIn(role, payload["roles"])
        self.assertEqual(
            payload["roles"]["manned"]["units"], ["readsb", "dump978-fa", "adsbcot", "gdlcot"]
        )
        self.assertEqual(
            sorted(payload["roles"]["unmanned"]["units"]),
            sorted(["dronecot-dji", "dronecot-dronescout"]),
        )

    def _persist_and_settle(self, caps):
        """Call persist_and_settle() directly (no root/systemctl needed) and
        return the resulting ARYAOS_ROLE, the way Cockpit's `current` field
        would be derived after a real `aryaos-role caps ...`."""
        role_src = ROLE.read_text(encoding="utf-8")
        start = role_src.index("persist_and_settle() {")
        end = role_src.index("\n}\n", start) + 2
        body = role_src[start:end]
        legacy_roles_line = (
            'LEGACY_ROLES="' + role_src.split('LEGACY_ROLES="', 1)[1].split('"', 1)[0] + '"'
        )
        role_caps_start = role_src.index("role_caps() {")
        role_caps_end = role_src.index("\n}\n", role_caps_start) + 2
        role_caps_fn = role_src[role_caps_start:role_caps_end]
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "aryaos-config.txt"
            config.write_text('ARYAOS_ROLE=""\nARYAOS_CAPABILITIES=""\n', encoding="utf-8")
            script = (
                f'SITE_CONFIG="{config}"\n'
                "config_get() { local key=\"$1\"; [[ -f \"${SITE_CONFIG}\" ]] || return 0; "
                "sed -n \"s/^${key}=[\\\"']\\?\\([^\\\"']*\\)[\\\"']\\?$/\\1/p\" \"${SITE_CONFIG}\" | tail -1; }\n"
                "config_set() { local key=\"$1\" value=\"$2\"; "
                "if grep -qE \"^#?\\s*${key}=\" \"${SITE_CONFIG}\"; then "
                "sed -i \"s|^#\\?\\s*${key}=.*|${key}=\\\"${value}\\\"|\" \"${SITE_CONFIG}\"; "
                "else printf '%s=\"%s\"\\n' \"${key}\" \"${value}\" >> \"${SITE_CONFIG}\"; fi; }\n"
                f"{legacy_roles_line}\n"
                f"{role_caps_fn}\n"
                f"{body}\n"
                f'persist_and_settle "{caps}"\n'
                'config_get ARYAOS_ROLE\n'
            )
            result = subprocess.run(
                ["bash", "-c", script], text=True, capture_output=True, timeout=10
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_current_role_tracks_a_freshly_applied_manned_unmanned_or_air_preset(self):
        """When ARYAOS_CAPABILITIES exactly matches a preset's caps,
        persist_and_settle (what `aryaos-role caps ...` calls, and what
        Cockpit's `current` field reflects afterward) must name that preset,
        not fall back to empty/Custom."""
        for role in ("manned", "unmanned", "air", "multi", "cuas", "maritime", "relay"):
            caps = _role_caps(role)
            self.assertEqual(self._persist_and_settle(caps), role)

    def test_custom_capability_combo_still_clears_to_no_role(self):
        """A combo matching no preset (e.g. bare rid without dji) must not be
        mislabeled as one of the new presets."""
        self.assertEqual(self._persist_and_settle("rid"), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
