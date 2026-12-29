#!/usr/bin/env python3
"""Regression checks for the portal v2 dashboard tiles.

No JS runtime is wired into CI (no package.json/node test harness exists in
this repo), so these are content-pattern checks in the same spirit as the
bash-script assertions in test_service_defaults.py: they read the shipped
JS/CSS and assert the specific lines that encode the fix are present, so a
later edit cannot silently regress either bug.
"""

from html.parser import HTMLParser
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).parents[1]
PORTAL_JS = ROOT / "shared_files/aryaos/html/js/portal-v2.js"
STYLES_V2_CSS = ROOT / "shared_files/aryaos/html/css/styles-v2.css"
INDEX_V2_HTML = ROOT / "shared_files/aryaos/html/index-v2.html"


class ElementFinder(HTMLParser):
    """Record (ancestor stack, attributes) for every start tag whose id or
    class is in `wanted_ids` / `wanted_classes`, plus the order tags open in
    (for "is X before Y in document order" checks)."""

    def __init__(self, wanted_ids=(), wanted_classes=()):
        super().__init__()
        self.wanted_ids = set(wanted_ids)
        self.wanted_classes = set(wanted_classes)
        self.stack = []
        self.found = []  # [(tag, parents-tuple, attributes), ...] in document order

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = set(attributes.get("class", "").split())
        if attributes.get("id") in self.wanted_ids or (classes & self.wanted_classes):
            self.found.append((tag, tuple(self.stack), attributes))
        void_tags = {
            "area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr",
        }
        if tag not in void_tags:
            self.stack.append((tag, attributes.get("id", ""), attributes.get("class", "")))

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()


class PortalUseNoticeTopBannerTestCase(unittest.TestCase):
    """G, 14 Dec: move AUTHORIZED USE ONLY to the very top of the page,
    above everything else — not just above the tile grid."""

    def test_use_notice_is_the_first_child_of_body(self):
        parser = ElementFinder(wanted_classes={"aos-use-notice"})
        parser.feed(INDEX_V2_HTML.read_text())
        self.assertEqual(len(parser.found), 1, "expected exactly one .aos-use-notice element")
        tag, parents, attributes = parser.found[0]
        self.assertEqual(tag, "aside")
        # Its direct parent is <body> — nothing else wraps it (not <main>,
        # not <header>), so it's the first thing in the page, not nested
        # inside any later section.
        self.assertEqual(parents[-1][0], "body")
        self.assertNotIn("main", [p[0] for p in parents])
        self.assertNotIn("header", [p[0] for p in parents])
        self.assertIn("aos-use-notice--top", attributes.get("class", "").split())
        self.assertEqual(attributes.get("role"), "note")

    def test_use_notice_precedes_the_appbar_in_document_order(self):
        html = INDEX_V2_HTML.read_text()
        notice_pos = html.index('class="aos-use-notice aos-use-notice--top"')
        appbar_pos = html.index('class="aos-appbar-v2"')
        self.assertLess(
            notice_pos, appbar_pos,
            "AUTHORIZED USE ONLY must render before the app bar, i.e. above everything else",
        )

    def test_top_banner_css_has_no_bottom_margin_pushing_the_appbar_down_oddly(self):
        css = STYLES_V2_CSS.read_text()
        top = re.search(r"\.aos-use-notice--top\s*\{([^}]+)\}", css)
        assert top is not None, ".aos-use-notice--top rule not found"
        self.assertIn("margin: 0", top.group(1))


class PortalTakOutputChipTestCase(unittest.TestCase):
    """G, 14 Dec: replace the standalone "TAK target" box with a chip in
    the same style as AIRCRAFT / UAS / SENSORS: icon, label "TAK OUTPUT",
    target name + URL as status text, amber/degraded when unconfigured."""

    def setUp(self):
        self.html = INDEX_V2_HTML.read_text()
        self.js = PORTAL_JS.read_text()
        self.css = STYLES_V2_CSS.read_text()

    def test_old_standalone_tak_target_box_is_gone(self):
        self.assertNotIn("aos-cot-target", self.html)
        self.assertNotIn(".aos-v2-cot-target", self.css)
        self.assertNotIn("fillCotTarget", self.js)

    def test_tak_output_is_a_tile_in_the_sensors_and_gateways_grid(self):
        parser = ElementFinder(wanted_ids={"aos-v2-tile-tak"})
        parser.feed(self.html)
        self.assertEqual(len(parser.found), 1)
        tag, parents, attributes = parser.found[0]
        self.assertEqual(tag, "a")
        self.assertIn(("main", "", "aos-v2-deck"), parents)
        self.assertIn(("div", "", "aos-tile-grid"), parents)
        classes = attributes.get("class", "").split()
        self.assertIn("aos-tile", classes)
        # Unlike the old box, the chip is never hidden outright — a missing
        # target is a visible degraded state, not an absent element.
        self.assertNotIn("hidden", attributes)

    def test_tak_output_tile_has_icon_label_and_status_text_slots(self):
        tile = re.search(
            r'<a id="aos-v2-tile-tak".*?</a>', self.html, re.S
        )
        self.assertIsNotNone(tile, "aos-v2-tile-tak not found")
        body = tile.group(0)
        self.assertIn('class="aos-tile-glyph"', body)
        self.assertIn(">TAK OUTPUT<", body)
        self.assertIn('id="aos-v2-tak-label"', body)
        self.assertIn('id="aos-v2-tak-url"', body)

    def test_fill_tak_output_maps_configured_target_to_ok(self):
        fn = re.search(r"function fillTakOutput\(target, unknown, targetState\) \{.*?\n  \}\n", self.js, re.S)
        self.assertIsNotNone(fn, "fillTakOutput() not found in portal-v2.js")
        body = fn.group(0)
        self.assertIn('state = "ok"', body)
        self.assertIn("target.label", body)
        self.assertIn("target.url", body)

    def test_fill_tak_output_maps_unconfigured_target_to_amber_warn(self):
        fn = re.search(r"function fillTakOutput\(target, unknown, targetState\) \{.*?\n  \}\n", self.js, re.S)
        self.assertIsNotNone(fn)
        body = fn.group(0)
        self.assertIn('state = "warn"', body)
        self.assertIn('"NOT CONFIGURED"', body)

    def test_fill_tak_output_maps_unknown_fetch_failure_to_pending_not_amber(self):
        """A failed status fetch is a different condition from "no TAK
        target configured" and must not be shown as the same amber/warn
        degraded state — it's unknown, so pending, like every other tile
        on a fetch error."""
        fn = re.search(r"function fillTakOutput\(target, unknown, targetState\) \{.*?\n  \}\n", self.js, re.S)
        self.assertIsNotNone(fn)
        body = fn.group(0)
        self.assertIn("if (unknown)", body)
        self.assertIn('state = "pending"', body)

    def test_load_status_wires_cot_target_into_fill_tak_output(self):
        self.assertIn("fillTakOutput(d.cot_target, false, d.cot_target_state)", self.js)
        self.assertIn("fillTakOutput(null, true)", self.js)

    def test_tak_url_style_wraps_long_urls_without_overflow(self):
        url_rule = re.search(r"#aos-v2-tak-url\s*\{([^}]+)\}", self.css)
        assert url_rule is not None
        self.assertIn("overflow-wrap: anywhere", url_rule.group(1))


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
