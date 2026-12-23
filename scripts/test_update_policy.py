#!/usr/bin/env python3
"""Check that docs/operations/updates.md matches the shipped update policy.

Reads the shipped APT and systemd files as text and parses them here. Nothing
invokes APT or systemd, and nothing touches a host. The checks cover the
shipped defaults only, not what an installed site may have changed.

Run with: python3 -B -m unittest discover -s scripts -p test_update_policy.py
"""

import configparser
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
AUTO_UPGRADES = ROOT / "shared_files/aryaos/apt/20auto-upgrades"
UNATTENDED = ROOT / "shared_files/aryaos/apt/52unattended-upgrades-aryaos"
UPDATE_SERVICE = ROOT / "shared_files/aryaos/systemd/aryaos-update.service"
UPDATES_DOC = ROOT / "docs/operations/updates.md"

# The only origins the shipped policy lets unattended-upgrades apply, as written
# in 52unattended-upgrades-aryaos. docs/operations/updates.md says daily updates
# come only from these, so any other active entry is a policy change.
EXPECTED_ORIGINS = (
    "origin=Debian,codename=${distro_codename}-security,label=Debian-Security",
    "origin=Raspbian,codename=${distro_codename},label=Raspbian",
    "origin=Raspberry Pi Foundation,codename=${distro_codename},label=Raspberry Pi Foundation",
)


def strip_apt_comments(text):
    """Drop // line comments and /* */ block comments, keeping quoted strings intact."""
    out, i, quoted = [], 0, False
    while i < len(text):
        ch = text[i]
        if quoted:
            out.append(ch)
            if ch == '"':
                quoted = False
            i += 1
        elif ch == '"':
            quoted = True
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = len(text) if end == -1 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = len(text) if end == -1 else end + 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def apt_values(text, key):
    """Every value assigned to KEY, in file order (APT keeps the last one)."""
    return re.findall(re.escape(key) + r'\s+"([^"]*)"\s*;', strip_apt_comments(text))


def origins_pattern(text):
    blocks = re.findall(
        r"Unattended-Upgrade::Origins-Pattern\s*\{(.*?)\}\s*;", strip_apt_comments(text), re.S
    )
    return [entry for block in blocks for entry in re.findall(r'"([^"]*)"', block)]


def allowed_origins(text):
    """Entries in Unattended-Upgrade::Allowed-Origins, the older way to add an origin."""
    blocks = re.findall(
        r"Unattended-Upgrade::Allowed-Origins\s*\{(.*?)\}\s*;", strip_apt_comments(text), re.S
    )
    return [entry for block in blocks for entry in re.findall(r'"([^"]*)"', block)]


def origin_fields(entry):
    return dict(part.split("=", 1) for part in entry.split(",") if "=" in part)


def normalized(text):
    return re.sub(r"\s+", " ", text).lower()


class ShippedPolicyTestCase(unittest.TestCase):
    def setUp(self):
        self.auto = AUTO_UPGRADES.read_text()
        self.unattended = UNATTENDED.read_text()

    def test_lists_and_unattended_upgrades_run_daily(self):
        self.assertEqual(apt_values(self.auto, "APT::Periodic::Update-Package-Lists")[-1:], ["1"])
        self.assertEqual(apt_values(self.auto, "APT::Periodic::Unattended-Upgrade")[-1:], ["1"])

    def assertOnlyVendorOrigins(self, text):
        self.assertEqual(sorted(origins_pattern(text)), sorted(EXPECTED_ORIGINS))
        self.assertEqual(allowed_origins(text), [])

    def test_vendor_origins_are_exactly_the_shipped_set(self):
        self.assertOnlyVendorOrigins(self.unattended)
        labels = {origin_fields(e).get("label") for e in origins_pattern(self.unattended)}
        self.assertEqual(labels, {"Debian-Security", "Raspbian", "Raspberry Pi Foundation"})

    def test_an_extra_active_origin_is_rejected(self):
        extra = '        "origin=Other,codename=${distro_codename},label=Other";\n};'
        fixture = self.unattended.replace("\n};", "\n" + extra, 1)
        self.assertIn("origin=Other,codename=${distro_codename},label=Other", origins_pattern(fixture))
        with self.assertRaises(AssertionError):
            self.assertOnlyVendorOrigins(fixture)

    def test_an_extra_allowed_origins_entry_is_rejected(self):
        fixture = self.unattended + '\nUnattended-Upgrade::Allowed-Origins {\n        "Other:stable";\n};\n'
        with self.assertRaises(AssertionError):
            self.assertOnlyVendorOrigins(fixture)

    def test_no_active_snstac_origin(self):
        if "snstac" in strip_apt_comments(self.unattended).lower():
            self.fail(f"{UNATTENDED.name} has an active snstac origin after comment stripping")
        self.assertIn('"origin=snstac"', self.unattended, "the commented opt-in line is gone")

    def test_automatic_reboot_is_off(self):
        values = apt_values(self.unattended, "Unattended-Upgrade::Automatic-Reboot")
        self.assertTrue(values, "Automatic-Reboot is not set")
        self.assertEqual(values[-1], "false")

    def test_apply_unit_is_oneshot_with_no_enablement(self):
        unit = configparser.ConfigParser(strict=False, interpolation=None)
        unit.optionxform = str
        unit.read_string(UPDATE_SERVICE.read_text())
        self.assertEqual(unit.get("Service", "Type"), "oneshot")
        self.assertEqual(unit.get("Service", "ExecStart"), "/usr/local/sbin/aryaos-update apply")
        self.assertNotIn("Install", unit.sections())
        for section in unit.sections():
            for key in ("WantedBy", "RequiredBy", "UpheldBy", "Alias", "Also"):
                self.assertFalse(unit.has_option(section, key), f"{section}.{key} enables the unit")


class UpdatesDocTestCase(unittest.TestCase):
    VENDOR_LABELS = ("debian security", "raspbian", "raspberry pi foundation")

    def setUp(self):
        self.doc = normalized(UPDATES_DOC.read_text())

    def assertMentions(self, phrase):
        if phrase not in self.doc:
            self.fail(f"{UPDATES_DOC.name} does not mention {phrase!r}")

    def test_no_everything_from_snstac_claim(self):
        if "everything installs from" in self.doc:
            self.fail(f"{UPDATES_DOC.name} still says everything installs from one repository")

    def test_daily_schedule_and_each_vendor_origin(self):
        self.assertMentions("20auto-upgrades")
        self.assertMentions("daily")
        for label in self.VENDOR_LABELS:
            self.assertMentions(label)

    def test_sensor_stack_is_manual_unless_the_site_opts_in(self):
        self.assertMentions("install all updates")
        self.assertMentions("sudo aryaos-update apply")
        self.assertMentions("52unattended-upgrades-aryaos")
        self.assertMentions('"origin=snstac";')
        self.assertMentions("opts in")

    def test_no_automatic_reboot(self):
        self.assertMentions('unattended-upgrade::automatic-reboot "false"')

    def test_apply_unit_described_as_shipped_default_only(self):
        self.assertMentions("type=oneshot")
        self.assertMentions("no `[install]` section")
        self.assertMentions("does not rule out")
        for overclaim in ("only ever runs", "cannot be triggered", "can never run", "no other trigger"):
            if overclaim in self.doc:
                self.fail(f"{UPDATES_DOC.name} claims {overclaim!r} about the apply unit")


if __name__ == "__main__":
    unittest.main()
