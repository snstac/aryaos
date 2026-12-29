#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for the prose checker's sentence limits and diagnostics.

The passages are built here from neutral words, with paths under a scratch
directory that stands in for the checker's ROOT. No page is read.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_docs_style as docs_style

PAGE = "docs/sample.md"
LIMITS = {"procedural": 20, "descriptive": 25}


def sentence(words):
    """A plain sentence with exactly this many words."""
    return " ".join(["cable"] * words) + "."


class ProseDiagnosticTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="docs-prose-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        patcher = mock.patch.object(docs_style, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def violations(self, text, mode="descriptive", line=7):
        return docs_style.passage_violations(docs_style.Passage(self.root / PAGE, line, mode, text))

    def test_a_sentence_at_the_limit_passes_and_one_more_word_is_reported(self):
        for mode, limit in LIMITS.items():
            with self.subTest(mode=mode):
                self.assertEqual([], self.violations(sentence(limit), mode))
                self.assertEqual(
                    [
                        f"{PAGE}:42: {mode} sentence has {limit + 1} words "
                        f"(limit {limit}): {sentence(limit + 1)}"
                    ],
                    self.violations(sentence(limit + 1), mode, line=42),
                )

    def test_each_sentence_is_counted_on_its_own(self):
        for end in ".!?":
            with self.subTest(end=end):
                full = sentence(20)[:-1] + end
                self.assertEqual([], self.violations(f"{full} {full}", "procedural"))
        self.assertEqual(
            [
                f"{PAGE}:7: procedural sentence has 21 words (limit 20): {sentence(21)}",
                f"{PAGE}:7: procedural sentence has 22 words (limit 20): {sentence(22)}",
            ],
            self.violations(f"{sentence(21)} {sentence(3)} {sentence(22)}", "procedural"),
        )

    def test_an_ambiguous_modal_is_named_with_the_word_found(self):
        for word in ("should", "Would", "might", "could", "may"):
            with self.subTest(word=word):
                self.assertEqual(
                    [f"{PAGE}:7: ambiguous modal: {word}"],
                    self.violations(f"The unit {word} restart."),
                )

    def test_the_month_and_longer_words_are_not_modals(self):
        self.assertEqual([], self.violations("The mayor opens the shoulder panel in May."))

    def test_a_semicolon_is_named(self):
        self.assertEqual(
            [f"{PAGE}:7: semicolon"],
            self.violations("Open the cover; remove the card."),
        )

    def test_every_problem_in_a_passage_is_reported(self):
        text = f"The unit should restart; wait. {sentence(26)}"
        self.assertEqual(
            [
                f"{PAGE}:7: ambiguous modal: should",
                f"{PAGE}:7: semicolon",
                f"{PAGE}:7: descriptive sentence has 26 words (limit 25): {sentence(26)}",
            ],
            self.violations(text),
        )

    def test_a_group_counts_as_one_word(self):
        for text, words in (
            ("Open the cover.", 3),
            ("Open the cover (it has four small screws).", 4),
            ("Open (one two) the (three four) cover.", 5),
            ('Select "Save and close" now.', 3),
            ('Select "Save now" or "Cancel now" here.', 5),
            ("Free 12 MB first.", 3),
            ("Free 12MB first.", 3),
            ("Use 2.5 GHz here.", 3),
            ("Use 2.5GHz here.", 3),
            ("Use 12 cables here.", 4),
        ):
            with self.subTest(text=text):
                self.assertEqual(words, docs_style.sentence_words(text))

    def test_a_group_counts_as_one_word_toward_the_limit(self):
        for group in ("(one two three)", '"one two three"', "12 MB"):
            with self.subTest(group=group):
                self.assertEqual([], self.violations(f"{group} {sentence(19)}", "procedural"))
                self.assertEqual(1, len(self.violations(f"{group} {sentence(20)}", "procedural")))


if __name__ == "__main__":
    unittest.main()
