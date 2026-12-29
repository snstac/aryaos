#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for strip_flows() in strip-node-red-config-flows.py.

The nodes are invented, and reserved ids come from the script's own constants.
Only the in-memory transform runs: main() is not called, and the packaged flow
file is neither read nor written.
"""

import copy
import runpy
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "strip-node-red-config-flows.py"


class StripFlowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The default run name is not "__main__", so this only loads definitions.
        cls.script = runpy.run_path(str(SCRIPT))
        cls.dashboard = cls.script["DASHBOARD_FLOW_TAB"]

    def strip(self, *nodes):
        """Return the kept nodes and the two banner nodes that follow them."""
        flows = list(nodes)
        before = copy.deepcopy(flows)
        result = self.script["strip_flows"](flows)
        self.assertEqual(before, flows, "the input is not modified")
        self.assertIsNot(flows, result)
        return result[:-2], result[-2:]

    def assertRemoved(self, node):
        first, last = {"id": "keep-1", "type": "inject"}, {"id": "keep-2", "type": "debug"}
        self.assertEqual([first, last], self.strip(first, node, last)[0], node)

    def assertKept(self, node):
        self.assertEqual([node], self.strip(node)[0], node)

    def test_a_reserved_flow_tab_goes_with_everything_on_it(self):
        for tab in sorted(self.script["REMOVE_FLOW_TABS"]):
            with self.subTest(tab=tab):
                self.assertRemoved({"id": tab, "type": "tab", "label": "Synthetic"})
                self.assertRemoved({"id": "child", "type": "function", "z": tab})

    def test_a_reserved_ui_tab_goes_with_the_groups_on_it(self):
        for tab in sorted(self.script["REMOVE_UI_TABS"]):
            with self.subTest(tab=tab):
                self.assertRemoved({"id": tab, "type": "ui_tab", "name": "Synthetic"})
                self.assertRemoved({"id": "group", "type": "ui_group", "tab": tab})

    def test_a_reserved_ui_group_goes_even_on_a_kept_tab(self):
        for group in sorted(self.script["REMOVE_UI_GROUP_IDS"]):
            with self.subTest(group=group):
                self.assertRemoved({"id": group, "type": "ui_group", "tab": "synthetic-ui-tab"})

    def test_a_reserved_watcher_goes(self):
        for watcher in sorted(self.script["REMOVE_IO_WATCH_IDS"]):
            with self.subTest(watcher=watcher):
                self.assertRemoved({"id": watcher, "type": "watch", "z": self.script["IO_FLOW_TAB"]})

    def test_other_tabs_groups_and_watchers_stay(self):
        self.assertKept({"id": "synthetic-tab", "type": "tab", "label": "Config"})
        self.assertKept({"id": "synthetic-ui-tab", "type": "ui_tab", "name": "Config"})
        self.assertKept({"id": "synthetic-group", "type": "ui_group", "tab": "synthetic-ui-tab"})
        self.assertKept({"id": "synthetic-watch", "type": "watch", "z": self.script["IO_FLOW_TAB"]})

    def test_legacy_nodes_go_from_the_dashboard_and_stay_elsewhere(self):
        group = sorted(self.script["REMOVE_UI_GROUP_IDS"])[0]
        legacy = {
            "widget in a reserved group": {"type": "ui_button", "group": group},
            "service command": {"type": "exec", "command": "systemctl restart synthetic"},
            "services node": {"type": "function", "name": "Services"},
            "TLS setting": {"type": "function", "func": "return env.PYTAK_TLS_SYNTHETIC;"},
            "temporary config": {"type": "change", "rules": [{"p": "tmpConf"}]},
        }
        for name in self.script["LEGACY_SERVICE_NAMES"]:
            legacy[name] = {"type": "ui_text", "label": f"State of {name}"}
        for name, node in legacy.items():
            with self.subTest(node=name):
                self.assertRemoved({"id": "node", "z": self.dashboard, **node})
                self.assertKept({"id": "node", "z": "synthetic-tab", **node})

    def test_ordinary_dashboard_nodes_stay(self):
        for node in (
            {"type": "ui_button", "group": "synthetic-group", "name": "Map"},
            {"type": "exec", "command": "synthetic-tool --status"},
            {"type": "exec"},
            {"type": "function", "name": "Services list", "func": "return msg;"},
            {"type": "function", "group": sorted(self.script["REMOVE_UI_GROUP_IDS"])[0]},
        ):
            with self.subTest(node=node):
                self.assertKept({"id": "node", "z": self.dashboard, **node})

    def test_kept_nodes_keep_their_order_and_content(self):
        kept = [
            {"id": "c", "type": "tab", "label": "Synthetic", "disabled": False, "info": ""},
            {"id": "a", "type": "function", "z": "c", "func": "return msg;", "x": 1, "y": 2, "wires": [["b"], []]},
            {"id": "b", "type": "debug", "z": "c", "nested": {"list": [1, None, "two"]}, "wires": []},
        ]
        removed = {"id": sorted(self.script["REMOVE_FLOW_TABS"])[0], "type": "tab"}
        self.assertEqual(kept, self.strip(kept[0], removed, kept[1], removed, kept[2])[0])

    def test_one_admin_banner_is_added_with_matching_references(self):
        node = {"id": "node", "type": "debug", "z": "synthetic-tab"}
        for flows in ([], [node]):
            with self.subTest(nodes=len(flows)):
                kept, (group, template) = self.strip(*flows)
                self.assertEqual(flows, kept)
                self.assertEqual(
                    ("ui_group", self.script["ADMIN_GROUP_ID"], self.script["DASHBOARD_UI_TAB"]),
                    (group["type"], group["id"], group["tab"]),
                )
                self.assertEqual(
                    ("ui_template", self.script["ADMIN_TEMPLATE_ID"], group["id"], self.dashboard),
                    (template["type"], template["id"], template["group"], template["z"]),
                )
                self.assertNotEqual(group["id"], template["id"])


if __name__ == "__main__":
    unittest.main()
