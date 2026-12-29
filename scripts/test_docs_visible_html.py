#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for VisibleHTML, which collects the HTML text an operator sees.

The markup is invented and fed in directly. No asset is loaded and no browser runs.
"""

import unittest

import test_docs_style as docs_style


def collect(markup):
    parser = docs_style.VisibleHTML()
    parser.feed(markup)
    return parser.values


class VisibleHtmlTest(unittest.TestCase):
    def test_script_style_and_svg_bodies_are_hidden(self):
        for region in (
            '<script>const label = "Hidden words";</script>',
            '<script type="text/plain">if (1 < 2) { hidden(); }</script>',
            "<style>.hidden::before { color: red; }</style>",
            "<svg><text>Hidden words</text></svg>",
            "<SVG><TEXT>Hidden words</TEXT></SVG>",
        ):
            with self.subTest(region=region):
                self.assertEqual(
                    ["Text before", "Text after"],
                    collect(f"<p>Text before</p>{region}<p>Text after</p>"),
                )

    def test_text_between_hidden_regions_is_visible(self):
        self.assertEqual(
            ["One", "Two", "Three", "Four"],
            collect("One<style>a{}</style>Two<svg><text>x</text></svg>Three<script>y()</script>Four"),
        )

    def test_a_region_inside_another_does_not_end_it(self):
        self.assertEqual(
            ["Before", "After"],
            collect("Before<svg><style>.a{}</style><text>Hidden</text><svg></svg>Hidden</svg>After"),
        )

    def test_a_region_that_closes_itself_hides_nothing_after_it(self):
        self.assertEqual(["Before", "After"], collect("Before<svg/>After"))

    def test_a_stray_end_tag_hides_nothing(self):
        self.assertEqual(["Before", "After"], collect("</svg>Before<svg><text>x</text></svg>After"))

    def test_each_accessibility_label_is_kept(self):
        for name in ("aria-label", "placeholder", "title"):
            with self.subTest(attribute=name):
                self.assertEqual(["Unit name"], collect(f'<input {name}="Unit name">'))

    def test_other_attributes_and_empty_labels_are_ignored(self):
        self.assertEqual(
            [],
            collect(
                '<input id="unit" class="wide field" value="Unit value" alt="Other words" data-title="More words">'
                '<input aria-label="" placeholder="" title="">'
                "<input aria-label placeholder title>"
            ),
        )

    def test_whitespace_between_tags_is_ignored_and_text_is_trimmed(self):
        self.assertEqual(["One", "Two"], collect("<div>\n  <p> \t One \n</p>\n\n  <p>Two</p> </div>\n"))

    def test_entities_are_decoded_in_text_and_labels(self):
        self.assertEqual(
            ["Signal & noise", "Volts & amps < 5"],
            collect('<p title="Signal &amp; noise">Volts &amp; amps &lt; 5</p>'),
        )

    def test_values_are_collected_in_document_order(self):
        self.assertEqual(
            ["Heading", "Form label", "Unit hint", "Unit placeholder", "Save", "Save now", "End"],
            collect(
                "<h1>Heading</h1>"
                '<form aria-label="Form label"><input title="Unit hint" placeholder="Unit placeholder">'
                "<script>hidden()</script>"
                '<button title="Save">Save now</button></form>End'
            ),
        )


if __name__ == "__main__":
    unittest.main()
