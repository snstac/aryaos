#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for what aryaos-tracks-query prints and exports.

The query functions get invented in-memory rows. cmd_query() and cmd_export()
get the same rows through a fake read_rows(), so no archive is opened. The clock
is frozen and times are printed in UTC, so the output does not depend on when or
where the tests run.
"""

import contextlib
import csv
import importlib.machinery
import importlib.util
import io
import json
import math
import os
import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

HELPER = Path(__file__).resolve().parents[1] / "shared_files/aryaos/aryaos-tracks-query"
NO_SUCH_DIR = "/nonexistent/synthetic-tracks"
BASE = 1_924_992_000.0  # 2031-01-01 00:00 UTC
MINUTE, HOUR = 60, 3600
EARTH_KM = 6371.0088
CSV_HEADER = "recorded_at,uid,callsign,cot_type,how,lat,lon,hae,ce,le,time,stale,detail_json"


def load_helper():
    loader = importlib.machinery.SourceFileLoader("aryaos_tracks_query", str(HELPER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ, {"TRACKS_DIR": NO_SUCH_DIR}), mock.patch.object(
        sys, "dont_write_bytecode", True
    ):
        loader.exec_module(module)
    return module


def row(uid="QTEST", minute=0, **extra):
    return dict({"uid": uid, "recorded_at": BASE + minute * MINUTE, "cot_type": "a-f-A"}, **extra)


def options(**values):
    defaults = dict(limit=20, lat=None, lon=None, gap_minutes=15.0, dir=NO_SUCH_DIR,
                    since=None, include_control=False, sql=None)
    return types.SimpleNamespace(**dict(defaults, **values))


class HelperTest(unittest.TestCase):
    def setUp(self):
        self.helper = load_helper()
        clock = types.SimpleNamespace(
            time=lambda: BASE, localtime=time.gmtime, strftime=time.strftime
        )
        self.replace("time", clock)
        self.replace("_open_archive", mock.Mock(side_effect=AssertionError("opened an archive")))

    def replace(self, name, value):
        patcher = mock.patch.object(self.helper, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_helper(self, function, *args):
        """Return what the function wrote to stdout and to stderr."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            function(*args)
        return out.getvalue(), err.getvalue()

    def query(self, function, rows, **values):
        out, err = self.run_helper(function, iter(rows), options(**values))
        self.assertEqual(err, "")
        return out.splitlines()


class TopContactsTest(HelperTest):
    def test_no_identified_contact_prints_only_the_notice(self):
        for rows in ([], [{"recorded_at": BASE}, row(uid=""), row(uid=None)]):
            with self.subTest(rows=len(rows)):
                self.assertEqual(
                    self.query(self.helper.q_top_contacts, rows),
                    ["No contacts recorded in that window."],
                )

    def test_contacts_are_ranked_by_count_with_first_and_last_times(self):
        rows = [
            row("QONCE", 5),
            row("QTHRICE", 30, callsign="QOLD"),
            row("QTWICE", 2, callsign="QTWO", cot_type="a-n-S"),
            row("QTHRICE", 10, callsign="QNEW", cot_type="a-h-G"),  # out of time order
            row("QTHRICE", 20, callsign=None),
            row("QTWICE", 1),
        ]
        lines = self.query(self.helper.q_top_contacts, rows)
        self.assertEqual(lines[0].split(), "UID CALLSIGN TYPE N FIRST SEEN LAST SEEN".split())
        self.assertEqual([line.split() for line in lines[1:]], [
            ["QTHRICE", "QNEW", "a-f-A", "3", "2031-01-01", "00:10", "2031-01-01", "00:30"],
            ["QTWICE", "QTWO", "a-n-S", "2", "2031-01-01", "00:01", "2031-01-01", "00:02"],
            ["QONCE", "-", "a-f-A", "1", "2031-01-01", "00:05", "2031-01-01", "00:05"],
        ])

    def test_limit_keeps_only_the_busiest_contacts(self):
        rows = [row(f"Q{n}") for n in range(1, 6) for _ in range(n)]
        lines = self.query(self.helper.q_top_contacts, rows, limit=2)
        self.assertEqual([line.split()[0] for line in lines[1:]], ["Q5", "Q4"])

    def test_long_and_missing_values_keep_the_columns_aligned(self):
        rows = [
            row("Q" * 40, callsign="C" * 15, cot_type="T" * 20),
            {"uid": "QBARE"},
        ]
        lines = self.query(self.helper.q_top_contacts, rows)
        self.assertEqual(
            lines[1], f"{'Q' * 28} {'C' * 10} {'T' * 12} {1:>6}  2031-01-01 00:00 2031-01-01 00:00"
        )
        self.assertEqual(lines[2], f"{'QBARE':<28} {'-':<10} {'-':<12} {1:>6}  {'-':<16} -")


class SummaryTest(HelperTest):
    def test_no_rows_prints_only_the_notice(self):
        self.assertEqual(
            self.query(self.helper.q_summary, []), ["No recorded events in that window."]
        )

    def test_counts_contacts_positions_period_and_types(self):
        rows = [
            row("QA", 90, lat=1.0, lon=2.0),
            row("QA", 0, lat=0, lon=0),  # a zero position is still a position here
            row("QB", 45, lat=1.0),
            row("QB", 50, lon=1.0, cot_type="a-n-S"),
            {"uid": "QC", "lat": None, "lon": None},
        ]
        lines = self.query(self.helper.q_summary, rows)
        self.assertEqual(lines[:4], [
            "Events        : 5",
            "Distinct UIDs : 3",
            "Positioned    : 2 (40%)",
            "Period        : 2031-01-01 00:00 -> 2031-01-01 01:30",
        ])
        self.assertEqual(lines[4:6], ["", "By CoT type:"])
        self.assertEqual(
            [line.split() for line in lines[6:]], [["a-f-A", "3"], ["a-n-S", "1"], ["-", "1"]]
        )

    def test_only_the_twelve_commonest_types_are_listed(self):
        rows = [row(cot_type=f"q-{n:02d}") for n in range(1, 15) for _ in range(n)]
        lines = self.query(self.helper.q_summary, rows)
        listed = [line.split()[0] for line in lines[lines.index("By CoT type:") + 1:]]
        self.assertEqual(listed, [f"q-{n:02d}" for n in range(14, 2, -1)])


class DropoutsTest(HelperTest):
    def test_fewer_than_two_dated_rows_cannot_show_a_gap(self):
        for rows in ([], [row()], [row(), {"uid": "QUNDATED"}, {"uid": "Q", "recorded_at": None}]):
            with self.subTest(rows=len(rows)):
                self.assertEqual(
                    self.query(self.helper.q_dropouts, rows),
                    ["Not enough recorded activity to find gaps."],
                )

    def test_a_gap_counts_from_exactly_the_threshold(self):
        # Gaps of 15 min, 14 min 59 s and 60 min, given out of order.
        times = [0, 15 * MINUTE, 30 * MINUTE - 1, 90 * MINUTE - 1]
        rows = [{"recorded_at": BASE + t} for t in (times[2], times[0], times[3], times[1])]
        self.assertEqual(self.query(self.helper.q_dropouts, rows), [
            "Window   : 2031-01-01 00:00 -> 2031-01-01 01:29 (1.5h)",
            "Events   : 4",
            "Gaps >15.0m: 2, totalling 1.2h (83% of the window)",
            "",
            "Longest gaps:",
            "  2031-01-01 00:29 -> 2031-01-01 01:29      60.0 min",
            "  2031-01-01 00:00 -> 2031-01-01 00:15      15.0 min",
        ])

    def test_a_steady_recording_reports_no_gaps(self):
        lines = self.query(self.helper.q_dropouts, [row(minute=m) for m in range(0, 61, 10)])
        self.assertEqual(lines[1:], [
            "Events   : 7",
            "Gaps >15.0m: 0, totalling 0.0h (0% of the window)",
        ])

    def test_limit_shortens_the_list_but_not_the_totals(self):
        rows = [row(minute=m) for m in (0, 20, 50, 90)]  # gaps of 20, 30 and 40 min
        lines = self.query(self.helper.q_dropouts, rows, limit=1, gap_minutes=20.0)
        self.assertEqual(lines[2], "Gaps >20.0m: 3, totalling 1.5h (100% of the window)")
        self.assertEqual(lines[5:], ["  2031-01-01 00:50 -> 2031-01-01 01:30      40.0 min"])


class CoverageTest(HelperTest):
    LAT, LON = 1.0, 1.0

    def north(self, km):
        return row(lat=self.LAT + math.degrees(km / EARTH_KM), lon=self.LON)

    def coverage(self, rows):
        return self.query(self.helper.q_coverage, rows, lat=self.LAT, lon=self.LON)

    def test_an_origin_is_required(self):
        for origin in ({}, {"lat": 1.0}, {"lon": 1.0}):
            with self.subTest(origin=origin), self.assertRaises(SystemExit) as stopped:
                self.query(self.helper.q_coverage, [self.north(10)], **origin)
            self.assertIn("--lat/--lon", str(stopped.exception))

    def test_zero_is_a_valid_origin(self):
        lines = self.query(self.helper.q_coverage, [row(lat=0.1, lon=0.0)], lat=0.0, lon=0.0)
        self.assertEqual(lines[0], "Positioned contacts: 1")

    def test_rows_without_a_usable_position_are_left_out(self):
        unusable = [row(), row(lat=1.0), row(lon=1.0), row(lat=None, lon=1.0), row(lat=0, lon=0),
                    row(lat=0.0, lon=0.0)]
        self.assertEqual(self.coverage(unusable), ["No positioned contacts in that window."])
        # Only the exact pair is the "no position" marker. One zero is a real place.
        on_the_axes = [row(lat=0.0, lon=1.0), row(lat=1.0, lon=0.0)]
        self.assertEqual(self.coverage(unusable + on_the_axes)[0], "Positioned contacts: 2")

    def test_the_cutoff_is_2000_km_from_the_origin(self):
        self.assertEqual(
            self.coverage([self.north(2000.1)]), ["No positioned contacts in that window."]
        )
        inside = self.coverage([self.north(1999.9), self.north(2000.1)])
        self.assertEqual(inside[0], "Positioned contacts: 1")
        self.assertIn("    0-45    1999.9 km", inside)
        # The limit itself is kept.
        self.replace("_haversine_km", mock.Mock(side_effect=[2000.0, math.nextafter(2000.0, 3000)]))
        self.assertEqual(self.coverage([row(lat=2, lon=2)] * 2)[0], "Positioned contacts: 1")

    def test_ranges_are_banded_and_bearings_keep_the_furthest_contact(self):
        rows = [self.north(km) for km in (5, 26, 10, 15, 24)]  # furthest is not last
        rows += [row(lat=self.LAT, lon=self.LON + 0.5), row(lat=self.LAT, lon=self.LON - 1.0)]
        lines = self.coverage(rows)
        self.assertEqual(lines[:7], [
            "Positioned contacts: 7",
            "",
            "Range distribution:",
            "     0-25   km        4  " + "#" * 40,
            "    25-50   km        1  " + "#" * 10,
            "    50-75   km        1  " + "#" * 10,
            "   100-125  km        1  " + "#" * 10,
        ])
        self.assertEqual(lines[7:], [
            "",
            "Furthest contact by bearing:",
            "    0-45      26.0 km",
            "   45-90       0.0 km   (nothing heard)",
            "   90-135     55.6 km",
            "  135-180      0.0 km   (nothing heard)",
            "  180-225      0.0 km   (nothing heard)",
            "  225-270      0.0 km   (nothing heard)",
            "  270-315    111.2 km",
            "  315-360      0.0 km   (nothing heard)",
        ])


class CommandTest(HelperTest):
    def feed(self, rows):
        reader = mock.Mock(side_effect=lambda *args: iter(rows))
        self.replace("read_rows", reader)
        return reader

    def export(self, rows, **values):
        self.feed(rows)
        return self.run_helper(self.helper.cmd_export, options(**values))

    def test_json_export_is_one_object_per_line_without_a_header(self):
        rows = [row("QA", lat=1.5, note="kept"), row("QB", callsign="Q,\"\n\u00e9")]
        out, err = self.export(rows, format="json")
        self.assertEqual(err, "")
        self.assertTrue(out.endswith("\n"))
        self.assertEqual([json.loads(line) for line in out.splitlines()], rows)

    def test_json_export_of_nothing_prints_nothing(self):
        self.assertEqual(self.export([], format="json"), ("", ""))

    def test_csv_export_has_one_header_and_the_fixed_columns(self):
        rows = [
            row("QA", callsign="Q,\"1\"", how="m-g", lat=1.5, lon=-2.5, hae=10, ce=1, le=2,
                time="T1", stale="T2", detail_json="{}", note="not a column"),
            {"uid": "QB"},
        ]
        out, err = self.export(rows, format="csv")
        self.assertEqual(err, "")
        self.assertEqual(out.splitlines()[0], CSV_HEADER)
        self.assertEqual(list(csv.reader(io.StringIO(out)))[1:], [
            [str(BASE), "QA", "Q,\"1\"", "a-f-A", "m-g", "1.5", "-2.5", "10", "1", "2",
             "T1", "T2", "{}"],
            ["", "QB"] + [""] * 11,
        ])

    def test_csv_export_of_nothing_leaves_stdout_empty(self):
        self.assertEqual(
            self.export([], format="csv"), ("", "No recorded events in that window.\n")
        )

    def test_commands_read_the_requested_directory_and_window(self):
        reader = self.feed([row()])
        values = dict(dir="/synthetic", since="24h", include_control=True)
        self.run_helper(self.helper.cmd_export, options(format="json", **values))
        out, _ = self.run_helper(self.helper.cmd_query, options(name="summary", **values))
        self.assertIn("Events        : 1", out)
        wanted = mock.call("/synthetic", BASE - 24 * HOUR, True)
        self.assertEqual(reader.call_args_list, [wanted, wanted])

    def test_an_unknown_query_names_the_ones_that_exist(self):
        reader = self.feed([row()])
        with self.assertRaises(SystemExit) as stopped:
            self.run_helper(self.helper.cmd_query, options(name="q-unknown"))
        self.assertEqual(
            str(stopped.exception),
            "unknown query 'q-unknown'. Available: coverage, dropouts, summary, top-contacts",
        )
        reader.assert_not_called()


if __name__ == "__main__":
    unittest.main()
