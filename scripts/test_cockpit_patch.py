#!/usr/bin/env python3
"""Regression tests for the cockpit-aryaos overlay patcher."""

from __future__ import annotations

import importlib.machinery
import importlib.util
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).parents[1]
PATCHER = ROOT / "shared_files/aryaos/patch-cockpit-aryaos-dp"
LOADER = importlib.machinery.SourceFileLoader("patch_cockpit_aryaos", str(PATCHER))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
patcher = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(patcher)


class CockpitPatchTestCase(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "requires node")
    def test_target_row_renders_label_then_raw_url(self):
        original = patcher.DP_JS
        upgrade = getattr(patcher, "upgrade_target_js", lambda text: text)
        js = upgrade(original)
        self.assertEqual(upgrade(js), js)
        run = subprocess.run(["node", "-"], input=js + '''
const assert = require("node:assert/strict");
function element() {
    return {children: [], appendChild(child) { this.children.push(child); }};
}
const body = element();
const $ = () => ({querySelector: () => body});
const document = {createElement: element, createTextNode: (text) => text};
const url = "UDP+WO://239.2.3.1:6969/";
renderTakEnrollmentStatus({enrollment_status: {cot_url: url, cot_url_label: "ATAK Mesh SA (1-way)"}});
const cell = body.children[2].children[1];
assert.equal(cell.textContent, "ATAK Mesh SA (1-way)");
assert.equal(cell.children[0].textContent, ` (${url})`);
body.children.length = 0;
renderTakEnrollmentStatus({enrollment_status: {cot_url: "udp://example.com:1234"}});
assert.equal(body.children[2].children[1].textContent, "udp://example.com:1234");
''', text=True, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_workflow_launcher_upgrade_is_idempotent(self):
        old = '''<main class="aos-main">
    <section class="aos-safebanner" id="safe-mode-banner" hidden>
</main>
'''

        upgraded = patcher.add_launcher_html(old)

        self.assertIn('class="aos-launcher"', upgraded)
        self.assertEqual(upgraded.count('class="aos-launch-tile"'), 6)
        self.assertLess(upgraded.index('class="aos-launcher"'), upgraded.index('id="safe-mode-banner"'))
        self.assertEqual(patcher.add_launcher_html(upgraded), upgraded)
        self.assertIn(".aos-launch-tile::before", patcher.LAUNCHER_CSS)

    def test_time_status_upgrade_is_idempotent(self):
        old = f"""function refreshSystemTime() {{
    {patcher.OLD_TIME_STATUS_SPAWN}
        .then((out) => {{
{patcher.OLD_TIME_STATUS_RENDER}
        }});
}}"""

        upgraded = patcher.upgrade_time_js(old)

        self.assertIn(patcher.TIME_STATUS_SPAWN, upgraded)
        self.assertNotIn(patcher.OLD_TIME_STATUS_SPAWN, upgraded)
        self.assertIn(patcher.TIME_STATUS_RENDER, upgraded)
        self.assertEqual(patcher.upgrade_time_js(upgraded), upgraded)

    def test_fresh_time_panel_uses_privilege_only_for_clock_changes(self):
        self.assertIn(patcher.TIME_STATUS_SPAWN, patcher.TIME_JS)
        self.assertNotIn(patcher.OLD_TIME_STATUS_SPAWN, patcher.TIME_JS)
        self.assertIn(patcher.TIME_STATUS_RENDER, patcher.TIME_JS)
        self.assertIn(
            '{ superuser: "require", err: "message" }',
            patcher.TIME_JS,
        )


if __name__ == "__main__":
    unittest.main()
