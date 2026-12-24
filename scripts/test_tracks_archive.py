#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for how aryaos-tracks-query finds and reads track archives.

Every archive is built in a scratch directory from invented rows whose
identifiers start with Q. No recorded track is opened: the helper is loaded with
TRACKS_DIR pointing at a path that does not exist, and each test fails if the
helper opens an archive outside its own scratch directory.
"""

import contextlib
import gzip
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HELPER = Path(__file__).resolve().parents[1] / "shared_files/aryaos/aryaos-tracks-query"
NO_SUCH_DIR = "/nonexistent/synthetic-tracks"


def load_helper():
    loader = importlib.machinery.SourceFileLoader("aryaos_tracks_query", str(HELPER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ, {"TRACKS_DIR": NO_SUCH_DIR}), mock.patch.object(
        sys, "dont_write_bytecode", True
    ):
        loader.exec_module(module)
    return module


def row(uid, recorded_at=1000.0, cot_type="a-f-A", **extra):
    return dict({"uid": uid, "recorded_at": recorded_at, "cot_type": cot_type}, **extra)


def lines(*rows):
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


class TracksArchiveTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="tracks-archive-")
        self.addCleanup(scratch.cleanup)
        self.dir = os.path.realpath(scratch.name)
        self.helper = load_helper()
        self.assertEqual(self.helper.DEFAULT_DIR, NO_SUCH_DIR)

        self.opened = []
        self.handles = []
        real_open_archive = self.helper._open_archive

        def scratch_only(path):
            self.assertTrue(
                os.path.abspath(path).startswith(self.dir + os.sep),
                f"opened outside scratch: {path}",
            )
            self.opened.append(os.path.relpath(path, self.dir))
            handle = real_open_archive(path)
            self.handles.append(handle)
            return handle

        patcher = mock.patch.object(self.helper, "_open_archive", scratch_only)
        patcher.start()
        self.addCleanup(patcher.stop)

    def path(self, date, hour, name):
        folder = Path(self.dir, f"date={date}", f"hour={hour}")
        folder.mkdir(parents=True, exist_ok=True)
        return folder / name

    def archive(self, date, hour, name, payload):
        target = self.path(date, hour, name)
        target.write_bytes(gzip.compress(payload) if name.endswith(".gz") else payload)
        return target

    def uids(self, **kwargs):
        return [r["uid"] for r in self.helper.read_rows(self.dir, **kwargs)]

    def test_archives_are_read_oldest_first_whatever_order_they_were_written(self):
        self.archive("2031-02-01", "00", "events.jsonl", lines(row("QNEWEST")))
        self.archive("2031-01-31", "23", "events.gz", lines(row("QLATE")))
        self.archive("2031-01-31", "09", "events.jsonl", lines(row("QEARLY-1"), row("QEARLY-2")))
        # None of these is an archive: wrong name, wrong depth, wrong folder.
        self.archive("2031-01-31", "09", "notes.jsonl", lines(row("QNOTES")))
        Path(self.dir, "events.jsonl").write_bytes(lines(row("QTOP")))
        Path(self.dir, "date=2031-01-31", "events.jsonl").write_bytes(lines(row("QSHALLOW")))
        other = Path(self.dir, "other", "hour=01")
        other.mkdir(parents=True)
        (other / "events.jsonl").write_bytes(lines(row("QOTHER")))

        expected = [
            "date=2031-01-31/hour=09/events.jsonl",
            "date=2031-01-31/hour=23/events.gz",
            "date=2031-02-01/hour=00/events.jsonl",
        ]
        found = self.helper.archives(self.dir)
        self.assertEqual([os.path.relpath(p, self.dir) for p in found], expected)
        self.assertEqual(self.uids(), ["QEARLY-1", "QEARLY-2", "QLATE", "QNEWEST"])
        self.assertEqual(self.opened, expected)

        # The order must come from the helper, not from how the disk lists folders.
        listed_backwards = mock.Mock(return_value=found[::-1])
        with mock.patch.object(self.helper.glob, "glob", listed_backwards):
            self.assertEqual(self.helper.archives(self.dir), found)

    def test_an_empty_directory_has_no_archives_and_no_rows(self):
        self.assertEqual(self.helper.archives(self.dir), [])
        self.assertEqual(self.uids(), [])

    def test_rows_come_back_as_recorded_from_plain_and_gzip_archives(self):
        first = row("QPLAIN", 1000.5, callsign="QTEST1", lat=1.25, lon=-2.5)
        second = row("QGZIP", 1001.5, callsign=None, detail_json={"q": [1, 2]})
        self.archive("2031-01-01", "00", "events.jsonl", lines(first))
        self.archive("2031-01-01", "01", "events.gz", lines(second))
        self.assertEqual(list(self.helper.read_rows(self.dir)), [first, second])

    def test_since_keeps_the_boundary_and_drops_older_or_undated_rows(self):
        undated = {"uid": "QUNDATED", "cot_type": "a-f-A"}
        self.archive("2031-01-01", "00", "events.jsonl", lines(
            row("QBEFORE", 999.999), row("QAT", 1000.0), undated, row("QNULL", None)))
        self.archive("2031-01-01", "01", "events.gz", lines(
            row("QAFTER", 1000.001), row("QOLD", 1.0)))
        self.assertEqual(self.uids(since=1000.0), ["QAT", "QAFTER"])
        self.assertEqual(
            self.uids(), ["QBEFORE", "QAT", "QUNDATED", "QNULL", "QAFTER", "QOLD"]
        )

    def test_housekeeping_rows_are_left_out_unless_asked_for(self):
        untyped = {"uid": "QUNTYPED", "recorded_at": 1000.0}
        self.archive("2031-01-01", "00", "events.jsonl", lines(
            row("QPING", cot_type="t-x-d-d", lat=0, lon=0),
            row("QCONTACT"),
            row("QTASKING", cot_type="t-k"),
            row("QMIDDLE", cot_type="a-t-x-d"),
            untyped,
            row("QNULLTYPE", cot_type=None),
            row("QOLDPING", 1.0, cot_type="t-x-c-t"),
        ))
        contacts = ["QCONTACT", "QTASKING", "QMIDDLE", "QUNTYPED", "QNULLTYPE"]
        self.assertEqual(self.uids(), contacts)
        self.assertEqual(self.uids(include_control=True), ["QPING"] + contacts + ["QOLDPING"])
        # Asking for housekeeping rows does not switch the time window off.
        self.assertEqual(self.uids(include_control=True, since=1000.0), ["QPING"] + contacts)

    def test_a_torn_line_costs_only_itself(self):
        torn = lines(row("QTORN"))[:-9]
        with self.assertRaises(ValueError):
            json.loads(torn)
        payload = lines(row("QONE")) + torn + b"\n\n   \n" + lines(row("QTWO"))
        self.archive("2031-01-01", "00", "events.jsonl", payload + torn)
        self.archive("2031-01-01", "01", "events.gz", payload + torn)
        self.archive("2031-01-01", "02", "events.jsonl", lines(row("QNEXT")))
        self.assertEqual(self.uids(), ["QONE", "QTWO", "QONE", "QTWO", "QNEXT"])

    def test_invalid_utf8_is_replaced_and_the_row_is_kept(self):
        broken = lines(row("QBYTES", callsign="Q?Q")).replace(b"Q?Q", b"Q\xffQ")
        with self.assertRaises(UnicodeDecodeError):
            broken.decode("utf-8")
        payload = b"\xfe\xff not json\n" + broken + lines(row("QCLEAN", callsign="QOK"))
        self.archive("2031-01-01", "00", "events.jsonl", payload)
        self.archive("2031-01-01", "01", "events.gz", payload)
        got = [(r["uid"], r["callsign"]) for r in self.helper.read_rows(self.dir)]
        self.assertEqual(got, [("QBYTES", "Q\ufffdQ"), ("QCLEAN", "QOK")] * 2)

    def test_a_truncated_gzip_archive_is_skipped_and_the_next_one_is_read(self):
        self.archive("2031-01-01", "00", "events.gz", lines(row("QBEFORE")))
        whole = gzip.compress(lines(*(row(f"QCUT-{n}") for n in range(200))))
        cut = self.path("2031-01-01", "01", "events.gz")
        cut.write_bytes(whole[: len(whole) // 2])
        self.path("2031-01-01", "02", "events.gz").write_bytes(b"Q not a gzip stream")
        self.archive("2031-01-01", "03", "events.jsonl", lines(row("QAFTER")))

        # The fixture opens cleanly and fails only when it is read.
        with gzip.open(cut, "rb") as handle, self.assertRaises(EOFError):
            handle.read()

        self.assertEqual(self.uids(), ["QBEFORE", "QAFTER"])
        self.assertEqual(len(self.handles), 4)
        self.assertTrue(all(h.closed for h in self.handles), "an archive was left open")

    def test_an_archive_that_cannot_be_opened_stops_the_scan_today(self):
        # read_rows() opens each archive outside its recovery block, so an open
        # error reaches the caller. This pins what the helper does now. It does
        # not claim that stopping is the better behaviour.
        self.archive("2031-01-01", "00", "events.jsonl", lines(row("QBEFORE")))
        missing = self.path("2031-01-01", "01", "events.gz")
        missing.symlink_to(Path(self.dir, "deleted.gz"))
        self.archive("2031-01-01", "02", "events.jsonl", lines(row("QAFTER")))

        self.assertIn(str(missing), self.helper.archives(self.dir))
        rows = self.helper.read_rows(self.dir)
        self.assertEqual(next(rows)["uid"], "QBEFORE")
        with self.assertRaises(FileNotFoundError):
            next(rows)
        self.assertEqual(list(rows), [], "the scan carried on after the open error")
        self.assertEqual(
            self.opened, ["date=2031-01-01/hour=00/events.jsonl", "date=2031-01-01/hour=01/events.gz"]
        )

    def test_a_zst_archive_without_zstandard_warns_and_the_scan_goes_on(self):
        self.archive("2031-01-01", "00", "events.jsonl", lines(row("QBEFORE")))
        zst = self.archive("2031-01-01", "01", "events.zst", b"synthetic, never decoded")
        self.archive("2031-01-01", "02", "events.gz", lines(row("QAFTER")))

        errors, output = io.StringIO(), io.StringIO()
        # None in sys.modules makes the import fail even where zstandard is installed.
        with mock.patch.dict(sys.modules, {"zstandard": None}):
            self.assertIsNone(self.helper._open_archive(str(zst)))
            with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(output):
                self.assertEqual(self.uids(), ["QBEFORE", "QAFTER"])
        self.assertEqual(
            errors.getvalue(),
            "warning: cannot read events.zst (install python3-zstandard)\n",
        )
        self.assertEqual(output.getvalue(), "", "the warning must not reach exported data")


if __name__ == "__main__":
    unittest.main()
