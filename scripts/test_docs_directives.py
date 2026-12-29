#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for the directives that markdown_passages() understands.

Each test writes a short invented page to a scratch directory and points the
prose checker's ROOT there. The repository's own pages are never read.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_docs_style as docs_style

PAGE = "docs/sample.md"


def directive(name):
    return f"<!-- simple-english: {name} -->"


class DocsDirectiveTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="docs-directives-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        patcher = mock.patch.object(docs_style, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def check(self, lines, passages, errors=()):
        """Parse the page, then compare (line, mode, text) and the diagnostics."""
        page = self.root / PAGE
        page.parent.mkdir(exist_ok=True)
        page.write_text("\n".join(lines) + "\n", encoding="utf-8")
        found, diagnostics = docs_style.markdown_passages(page)
        self.assertTrue(all(item.path == page for item in found))
        self.assertEqual(passages, [(item.line, item.mode, item.text) for item in found])
        self.assertEqual(list(errors), diagnostics)

    def test_off_and_on_hide_only_the_text_between_them(self):
        self.check(
            ["Before.", "", directive("off"), "", "Hidden.", "", directive("on"), "", "After."],
            [(1, "descriptive", "Before."), (9, "descriptive", "After.")],
        )

    def test_off_and_on_need_no_blank_lines_around_them(self):
        self.check(
            ["Before.", directive("off"), "Hidden.", directive("on"), "After."],
            [(1, "descriptive", "Before."), (5, "descriptive", "After.")],
        )

    def test_ignore_next_line_crosses_a_blank_line_and_skips_one_line(self):
        self.check(
            ["Before.", "", directive("ignore-next-line"), "", "Skipped.", "Kept.", "", "After."],
            [(1, "descriptive", "Before."), (6, "descriptive", "Kept."), (8, "descriptive", "After.")],
        )

    def test_a_nested_off_is_reported_and_one_on_ends_it(self):
        self.check(
            [directive("off"), "Hidden.", directive("off"), "Hidden too.", directive("on"), "After."],
            [(6, "descriptive", "After.")],
            [f"{PAGE}:3: nested off directive"],
        )

    def test_an_unmatched_on_is_reported_and_hides_nothing(self):
        self.check(
            ["Before.", "", directive("on"), "After."],
            [(1, "descriptive", "Before."), (4, "descriptive", "After.")],
            [f"{PAGE}:3: unmatched on directive"],
        )

    def test_an_off_that_never_ends_is_reported_for_the_page(self):
        self.check(
            ["Before.", "", directive("off"), "Hidden.", "", "Hidden too."],
            [(1, "descriptive", "Before.")],
            [f"{PAGE}: unmatched off directive"],
        )

    def test_a_trailing_ignore_is_reported_for_the_page(self):
        for ending in ([], ["", "  "]):
            with self.subTest(ending=ending):
                self.check(
                    ["Before.", "", directive("ignore-next-line"), *ending],
                    [(1, "descriptive", "Before.")],
                    [f"{PAGE}: unused ignore directive"],
                )

    def test_a_repeated_ignore_is_reported_and_skips_one_line(self):
        self.check(
            [directive("ignore-next-line"), "", directive("ignore-next-line"), "Skipped.", "Kept."],
            [(5, "descriptive", "Kept.")],
            [f"{PAGE}:3: unused ignore directive"],
        )

    def test_an_unclosed_fence_is_reported_for_the_page(self):
        self.check(
            ["Before.", "", "```text", "Code.", directive("on")],
            [(1, "descriptive", "Before.")],
            [f"{PAGE}: unclosed code fence"],
        )

    def test_several_open_items_are_each_reported(self):
        self.check(
            [directive("ignore-next-line"), directive("off"), "~~~"],
            [],
            [
                f"{PAGE}: unclosed code fence",
                f"{PAGE}: unmatched off directive",
                f"{PAGE}: unused ignore directive",
            ],
        )

    def test_directives_inside_a_closed_fence_do_nothing(self):
        for fence in ("```", "~~~"):
            for name in ("off", "on", "ignore-next-line", "procedural"):
                with self.subTest(fence=fence, directive=name):
                    self.check(
                        ["Before.", fence, directive(name), fence, "After.", "Same paragraph."],
                        [(1, "descriptive", "Before."), (5, "descriptive", "After. Same paragraph.")],
                    )

    def test_a_mode_switch_sets_the_mode_and_start_line_of_the_next_text(self):
        self.check(
            [
                "First.", "",
                directive("procedural"), "", "Second starts here", "and ends here.", "",
                "- Third.", "",
                directive("descriptive"), "Fourth.",
            ],
            [
                (1, "descriptive", "First."),
                (5, "procedural", "Second starts here and ends here."),
                (8, "procedural", "Third."),
                (11, "descriptive", "Fourth."),
            ],
        )

    def test_a_mode_switch_ends_the_paragraph_above_it(self):
        self.check(
            ["Above.", directive("procedural"), "Below."],
            [(1, "descriptive", "Above."), (3, "procedural", "Below.")],
        )

    def test_a_mode_switch_applies_to_a_bullet_right_after_it(self):
        self.check([directive("procedural"), "- Bullet."], [(2, "procedural", "Bullet.")])


if __name__ == "__main__":
    unittest.main()
