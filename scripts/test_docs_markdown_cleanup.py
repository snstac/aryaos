#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for clean_markdown(), which leaves only prose to check.

Every input is an invented line. No page of the repository is read.
"""

import unittest

import test_docs_style as docs_style


class MarkdownCleanupTest(unittest.TestCase):
    def check(self, cases):
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(expected, docs_style.clean_markdown(source))

    def test_inline_code_becomes_one_placeholder(self):
        self.check({
            "Run `synthetic-tool --fast` twice.": "Run TECHNICALNAME twice.",
            "Compare `one` with `two`.": "Compare TECHNICALNAME with TECHNICALNAME .",
            "Set `**bold** [a](b) <i>` first.": "Set TECHNICALNAME first.",
        })

    def test_markup_characters_inside_code_do_not_pair_up(self):
        self.check({
            "Copy `docs/**` and `scripts/**` here.": "Copy TECHNICALNAME and TECHNICALNAME here.",
            "Check `a < 1` and `b > 2` here.": "Check TECHNICALNAME and TECHNICALNAME here.",
        })

    def test_a_bold_label_becomes_one_placeholder(self):
        self.check({
            "Select **Save and close** now.": "Select LABEL now.",
            "Select **Save** or **Cancel** now.": "Select LABEL or LABEL now.",
        })

    def test_a_link_and_an_image_keep_only_their_caption(self):
        self.check({
            "Read [the sample guide](https://docs.example.invalid/guide?a=1#top) first.":
                "Read the sample guide first.",
            "![Sample panel](images/synthetic.png) shows the state.": "Sample panel shows the state.",
            "See [one](a.md) and [two](b.md).": "See one and two.",
        })

    def test_an_admonition_header_is_removed(self):
        self.check({
            '!!! warning "Synthetic title" Keep the cover closed.': "Keep the cover closed.",
            "  !!! note Keep the cover closed.": "Keep the cover closed.",
            '!!! danger "Synthetic title"': "",
        })

    def test_a_list_marker_is_removed(self):
        self.check({
            f"{marker} Open the cover.": "Open the cover."
            for marker in ("-", "*", "+", "  -", "3.", "12)")
        })

    def test_only_a_leading_list_marker_is_removed(self):
        self.check({"Use ports 1 - 4.": "Use ports 1 - 4.", "Use step 3. Then stop.": "Use step 3. Then stop."})

    def test_html_tags_are_removed_and_their_text_stays(self):
        self.check({
            'Press <kbd class="synthetic">Enter</kbd> now.': "Press Enter now.",
            "First line<br>second line": "First line second line",
            "<!-- synthetic comment --> Visible.": "Visible.",
        })

    def test_emphasis_marks_are_removed(self):
        self.check({"Use *one* or _two_ or ~~three~~.": "Use one or two or three."})

    def test_entities_are_decoded(self):
        self.check({
            "Volts &amp; amps &lt; 5 &#43; 1": "Volts & amps < 5 + 1",
            "Two&nbsp;words": "Two words",
            "Write &lt;name&gt; here.": "Write <name> here.",
        })

    def test_whitespace_is_trimmed_and_collapsed(self):
        self.check({
            " \t Two   words\t\tand \n a third  ": "Two words and a third",
            "  &nbsp; Edge &nbsp; ": "Edge",
            " \t ": "",
        })

    def test_all_markup_in_one_line(self):
        self.check({
            '-  Select **Start**,  then run `tool -x` &amp; read [the <em>log</em>](log.md) .':
                "Select LABEL , then run TECHNICALNAME & read the log .",
        })


if __name__ == "__main__":
    unittest.main()
