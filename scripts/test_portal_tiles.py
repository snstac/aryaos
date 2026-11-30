#!/usr/bin/env python3
"""Regression checks for the portal v2 dashboard tiles.

No JS runtime is wired into CI (no package.json/node test harness exists in
this repo), so these are content-pattern checks in the same spirit as the
bash-script assertions in test_service_defaults.py: they read the shipped
JS/CSS and assert the specific lines that encode the fix are present, so a
later edit cannot silently regress either bug.
"""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).parents[1]
PORTAL_JS = ROOT / "shared_files/aryaos/html/js/portal-v2.js"
STYLES_V2_CSS = ROOT / "shared_files/aryaos/html/css/styles-v2.css"


class PortalTileTestCase(unittest.TestCase):
    def setUp(self):
        self.js = PORTAL_JS.read_text()
        self.css = STYLES_V2_CSS.read_text()

    def test_uas_tile_shows_disabled_not_grey_head_count(self):
        """fillUas() used to render a disabled dronecot as a grey "0/1 UP"
        instead of DISABLED, because it only distinguished up/degraded/down
        and treated every other state as part of the head-count. It must now
        use takStateLabel/takToTileState like fillMaritime does whenever the
        single dronecot feeder is not in an up/degraded/down state."""
        fill_uas = re.search(r"function fillUas\(tg\) \{.*?\n  \}\n", self.js, re.S)
        self.assertIsNotNone(fill_uas, "fillUas() not found in portal-v2.js")
        body = fill_uas.group(0)
        self.assertIn("takToTileState(only.state)", body)
        self.assertIn("takStateLabel(only.state)", body)
        self.assertIn('only.state !== "up"', body)
        self.assertIn('only.state !== "degraded"', body)
        self.assertIn('only.state !== "down"', body)

    def test_disabled_feeder_is_not_mapped_to_bad(self):
        """takToTileState('disabled') used to return 'bad' — the same
        orange/red as an actual DOWN feeder — so a feeder turned off by role
        choice looked like a fault. It must map to a neutral state instead."""
        tak_to_tile = re.search(
            r"function takToTileState\(takState\) \{.*?\n  \}\n", self.js, re.S
        )
        self.assertIsNotNone(tak_to_tile, "takToTileState() not found in portal-v2.js")
        body = tak_to_tile.group(0)
        self.assertNotIn('takState === "down" || takState === "disabled"', body)
        self.assertIn('if (takState === "disabled") return "off";', body)
        # DOWN must still be a fault colour.
        self.assertIn('if (takState === "down") return "bad";', body)

    def test_off_tile_state_is_styled_neutral_not_fault(self):
        """The new 'off' tile state must exist in the state-class list the JS
        toggles, and have CSS distinct from --bad (never color: aos-bad)."""
        self.assertIn('"aos-tile--off"', self.js)
        self.assertIn(".aos-tile--off", self.css)
        off_rules = "\n".join(
            line for line in self.css.splitlines() if ".aos-tile--off" in line
        )
        self.assertIn("var(--aos-muted)", off_rules)
        self.assertNotIn("var(--aos-bad)", off_rules)

    def test_uas_headcount_path_excludes_absent_and_unavailable_members(self):
        """PR #302 bench HIL finding: with `air` now including `dji`, a box
        without an AntSDR reports dronecot-dji "unavailable" (hardware
        absent, ExecCondition cleanly skipped). The head-count path in
        fillUas (the up/degraded/down counting, reached when more than one
        dronecot-id entry is relevant) must drop absent/unavailable members
        before computing both the numerator and the denominator, so an "up"
        member alongside an "unavailable" one reads ACTIVE, not a
        fractional "N/M UP"."""
        fill_uas = re.search(r"function fillUas\(tg\) \{.*?\n  \}\n", self.js, re.S)
        self.assertIsNotNone(fill_uas, "fillUas() not found in portal-v2.js")
        body = fill_uas.group(0)
        self.assertIn(
            'return i.state !== "absent" && i.state !== "unavailable";', body
        )
        self.assertIn("counted.filter", body)
        self.assertIn('up === counted.length ? "ACTIVE"', body)
        # The old unfiltered denominator must be gone, not just shadowed.
        self.assertNotIn("relevant.length ? \"ACTIVE\"", body)
        self.assertNotIn('up + "/" + relevant.length', body)


if __name__ == "__main__":
    unittest.main()
