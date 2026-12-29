#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for operator_strings(), which picks operator copy by file type.

Each input is an invented file in a scratch directory. The real flow export and
notices are never opened, and neither Node-RED nor a browser runs.
"""

import json
import tempfile
import unittest
from pathlib import Path

import test_docs_style as docs_style


class OperatorStringsTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="docs-operator-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def collect(self, name, text):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return docs_style.operator_strings(path)

    def collect_json(self, *nodes):
        return self.collect("flows.json", json.dumps(nodes))

    def test_json_keeps_each_operator_field(self):
        for key in ("label", "info", "tooltip", "format"):
            with self.subTest(key=key):
                self.assertEqual(["Restart the unit"], self.collect_json({"id": "a1", key: "Restart the unit"}))

    def test_json_values_follow_the_node_order_then_the_field_order(self):
        self.assertEqual(
            ["Label one", "Info one", "Tooltip one", "Format one", "Label two", "Tooltip two"],
            self.collect_json(
                {"format": "Format one", "tooltip": "Tooltip one", "info": "Info one", "label": "Label one"},
                {"id": "no-copy"},
                {"tooltip": "Tooltip two", "label": "Label two"},
            ),
        )

    def test_json_ignores_other_fields_and_values_without_text(self):
        self.assertEqual(
            [],
            self.collect_json(
                {"name": "Unrelated words", "topic": "More words", "func": "return 'Hidden words';"},
                {"label": "", "info": " \n ", "tooltip": None, "format": 12},
                {"label": True, "info": ["Listed words"], "tooltip": {"label": "Nested words"}},
            ),
        )

    def test_json_reads_the_visible_text_of_embedded_html(self):
        markup = (
            '<div title="Unit state"><style>.a { color: red; }</style>'
            "<b>Power</b> is &lt; 5 volts<script>hidden();</script></div>"
        )
        self.assertEqual(
            ["Before", "Unit state", "Power", "is < 5 volts", "After"],
            self.collect_json({"label": "Before", "format": markup}, {"label": "After"}),
        )

    def test_a_notice_keeps_every_line_with_text(self):
        for name in ("motd", "issue", "issue.net", "README-aryaos.txt"):
            with self.subTest(name=name):
                self.assertEqual(
                    ["Welcome", 'Use "synthetic tool" here', "Last line"],
                    self.collect(name, '\n  Welcome  \n\n \t \n\tUse "synthetic tool" here\nLast line\n\n'),
                )

    def test_quoted_literals_with_two_words_are_kept_in_order(self):
        source = "\n".join((
            "const plainWords = other words;",
            'show("Restart the unit");',
            "show('Wait here');",
            """show("Select 'Save now' first");""",
            """show('Select "Load now" first');""",
        ))
        expected = ["Restart the unit", "Wait here", "Select 'Save now' first", 'Select "Load now" first']
        for name in ("portal.js", "synthetic-tool"):
            with self.subTest(name=name):
                self.assertEqual(expected, self.collect(name, source))

    def test_literals_that_look_like_identifiers_are_ignored(self):
        self.assertEqual(
            [],
            self.collect("portal.js", """get("status"); get('unit-state'); get("unitState"); get("x y"); get("");"""),
        )

    def test_an_escaped_newline_in_a_literal_becomes_a_space(self):
        self.assertEqual(
            ["Restart now then wait here"],
            self.collect("portal.js", r'show("Restart now\nthen wait here");'),
        )


if __name__ == "__main__":
    unittest.main()
