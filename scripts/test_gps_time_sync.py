#!/usr/bin/env python3
"""Offline tests for the one-shot GPS clock helper.

Nothing here starts gpspipe or changes the system clock. Popen, time and
subprocess.run are injected fakes, and every gpsd report is synthetic.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).parents[1]
HELPER = ROOT / "shared_files/aryaos/aryaos-gps-time-sync"
LOADER = importlib.machinery.SourceFileLoader("aryaos_gps_time_sync", str(HELPER))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
gps = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(gps)

FIX_TIME = "2025-06-01T12:00:00.250Z"
FIX = datetime(2025, 6, 1, 12, 0, 0, 250000, tzinfo=timezone.utc)
FIX_DATE_ARG = "@1748779200.250000"


def tpv(**fields):
    doc = {"class": "TPV", "mode": 3, "lat": 10.5, "lon": -20.25, "time": FIX_TIME}
    doc.update(fields)
    return json.dumps(doc)


class FakeProc:
    """Stands in for the gpspipe process: canned lines, then end of stream."""

    def __init__(self, lines, returncode=0, stderr="", terminate_error=None):
        self.stdout = io.StringIO("".join(line + "\n" for line in lines))
        self.stderr = io.StringIO(stderr)
        self.returncode = returncode
        self.terminate_calls = 0
        self.terminate_error = terminate_error

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminate_calls += 1
        if self.terminate_error is not None:
            raise self.terminate_error


class ParseGpsTimeTests(unittest.TestCase):
    def test_zulu_and_offset_times_become_utc(self):
        cases = {
            "2025-03-04T05:06:07Z": datetime(2025, 3, 4, 5, 6, 7, tzinfo=timezone.utc),
            "2025-03-04T05:06:07.250Z": datetime(2025, 3, 4, 5, 6, 7, 250000, tzinfo=timezone.utc),
            "2025-03-04T07:06:07+02:00": datetime(2025, 3, 4, 5, 6, 7, tzinfo=timezone.utc),
            "2025-03-03T23:06:07-06:00": datetime(2025, 3, 4, 5, 6, 7, tzinfo=timezone.utc),
            "2025-03-04T05:06:07": datetime(2025, 3, 4, 5, 6, 7, tzinfo=timezone.utc),
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                parsed = gps.parse_gps_time(value)
                self.assertEqual(parsed, expected)
                self.assertEqual(parsed.utcoffset().total_seconds(), 0)
                self.assertEqual(parsed.isoformat(), expected.isoformat())

    def test_missing_and_malformed_times_are_refused(self):
        for value in (None, "", "not-a-time", "2025-13-01T00:00:00Z", "2025-03-04T25:00:00Z", "2025/03/04 05:06:07"):
            with self.subTest(value=value):
                self.assertIsNone(gps.parse_gps_time(value))

    def test_times_before_2024_are_refused_after_utc_conversion(self):
        self.assertIsNone(gps.parse_gps_time("2023-12-31T23:59:59Z"))
        self.assertIsNone(gps.parse_gps_time("1980-01-06T00:00:00Z"))
        # 01:00 at +02:00 is still 2023 in UTC, so it is refused too.
        self.assertIsNone(gps.parse_gps_time("2024-01-01T01:00:00+02:00"))
        self.assertEqual(
            gps.parse_gps_time("2024-01-01T00:00:00Z"),
            datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        # 2023-12-31 at -01:00 is already 2024 in UTC, so it is accepted.
        self.assertEqual(
            gps.parse_gps_time("2023-12-31T23:30:00-01:00"),
            datetime(2024, 1, 1, 0, 30, tzinfo=timezone.utc),
        )


class SetSystemTimeTests(unittest.TestCase):
    def run_set(self, now, dry_run):
        run_spy = mock.Mock(name="subprocess.run")
        fake_subprocess = types.SimpleNamespace(run=run_spy, PIPE=subprocess.PIPE, Popen=mock.Mock())
        fake_time = types.SimpleNamespace(time=mock.Mock(return_value=now))
        out = io.StringIO()
        with mock.patch.object(gps, "subprocess", fake_subprocess), mock.patch.object(gps, "time", fake_time):
            with redirect_stdout(out):
                rc = gps.set_system_time(FIX, dry_run=dry_run)
        fake_subprocess.Popen.assert_not_called()
        return rc, run_spy, out.getvalue()

    def test_sub_second_delta_never_calls_date(self):
        target = FIX.timestamp()
        for offset in (0.0, 0.4, -0.4, 0.999, -0.999):
            for dry_run in (False, True):
                with self.subTest(offset=offset, dry_run=dry_run):
                    rc, run_spy, out = self.run_set(target - offset, dry_run)
                    self.assertEqual(rc, 0)
                    run_spy.assert_not_called()
                    self.assertEqual(out, f"system clock already within 1s of GPS time ({FIX.isoformat()})\n")

    def test_dry_run_never_calls_date(self):
        target = FIX.timestamp()
        for offset, shown in ((3600.0, "3600.000"), (-7200.0, "-7200.000"), (1.0, "1.000")):
            with self.subTest(offset=offset):
                rc, run_spy, out = self.run_set(target - offset, True)
                self.assertEqual(rc, 0)
                run_spy.assert_not_called()
                self.assertEqual(out, f"would set system clock to {FIX.isoformat()} (delta {shown}s)\n")

    def test_real_run_sets_utc_epoch_with_microseconds(self):
        target = FIX.timestamp()
        for offset in (3600.0, -1.0, 1.0):
            with self.subTest(offset=offset):
                rc, run_spy, out = self.run_set(target - offset, False)
                self.assertEqual(rc, 0)
                run_spy.assert_called_once_with([gps.DATE, "-u", "--set", FIX_DATE_ARG], check=True)
                self.assertEqual(gps.DATE, "/usr/bin/date")
                self.assertTrue(out.startswith(f"set system clock to GPS time {FIX.isoformat()} "))


class MainLoopTests(unittest.TestCase):
    def run_main(self, proc, argv=(), now=None, monotonic=None):
        run_spy = mock.Mock(name="subprocess.run")
        popen = mock.Mock(name="subprocess.Popen", return_value=proc)
        fake_subprocess = types.SimpleNamespace(run=run_spy, PIPE=subprocess.PIPE, Popen=popen)
        ticks = list(monotonic or [0.0])
        spare = {"ticks": 20, "sleeps": 20}

        def next_tick():
            if len(ticks) > 1:
                return ticks.pop(0)
            spare["ticks"] -= 1
            if spare["ticks"] < 0:
                raise AssertionError("helper kept polling the clock after the test's last tick")
            return ticks[0]

        def no_long_sleep(seconds):
            spare["sleeps"] -= 1
            if spare["sleeps"] < 0:
                raise AssertionError("helper kept waiting on an idle gpspipe")

        fake_time = types.SimpleNamespace(
            time=mock.Mock(return_value=FIX.timestamp() - 3600.0 if now is None else now),
            monotonic=mock.Mock(side_effect=next_tick),
            sleep=mock.Mock(side_effect=no_long_sleep),
        )
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(gps, "subprocess", fake_subprocess), mock.patch.object(gps, "time", fake_time), \
                mock.patch.object(gps.sys, "argv", ["aryaos-gps-time-sync", *argv]), \
                mock.patch.object(gps, "set_system_time", wraps=gps.set_system_time) as set_spy:
            with redirect_stdout(out), redirect_stderr(err):
                rc = gps.main()
        self.assertEqual(rc, 0)
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0], [gps.GPSPIPE, "-w"])
        self.assertEqual(proc.terminate_calls, 1)
        return types.SimpleNamespace(
            run=run_spy, set=set_spy, out=out.getvalue(), err=err.getvalue(), time=fake_time
        )

    def test_mode_one_and_incomplete_reports_are_skipped_until_a_valid_tpv(self):
        lines = [
            "not json",
            json.dumps({"class": "SKY", "time": "2025-01-01T00:00:00Z"}),
            json.dumps({"class": "ATT", "mode": 3, "lat": 1.0, "lon": 2.0, "time": "2025-01-06T00:00:00Z"}),
            tpv(mode=1, time="2025-01-01T00:00:00Z"),
            tpv(mode=0, time="2025-01-02T00:00:00Z"),
            tpv(mode=None, time="2025-01-03T00:00:00Z"),
            tpv(mode=2, lat=None, time="2025-01-04T00:00:00Z"),
            tpv(mode=3, lon=None, time="2025-01-05T00:00:00Z"),
            tpv(mode=2, time="2023-12-31T23:59:59Z"),
            tpv(mode=2, time="garbled"),
            tpv(mode=2),
            tpv(mode=3, time="2025-07-01T00:00:00Z"),
        ]
        proc = FakeProc(lines, returncode=None)
        result = self.run_main(proc, ["--dry-run"])
        result.set.assert_called_once_with(FIX, True)
        result.run.assert_not_called()
        self.assertEqual(result.out, f"would set system clock to {FIX.isoformat()} (delta 3600.000s)\n")
        self.assertEqual(result.err, "")
        # The later 2025-07-01 report was never read.
        self.assertIn("2025-07-01", proc.stdout.read())

    def test_unlisted_report_class_is_rejected_despite_valid_fix_fields(self):
        # GST carries all fix fields; the helper must still wait for a TPV report.
        unlisted = tpv(**{"class": "GST", "time": "2025-07-01T00:00:00Z"})
        proc = FakeProc([unlisted, tpv()], returncode=None)
        result = self.run_main(proc, ["--dry-run"])
        result.set.assert_called_once_with(FIX, True)
        result.run.assert_not_called()
        self.assertEqual(result.out, f"would set system clock to {FIX.isoformat()} (delta 3600.000s)\n")
        self.assertEqual(result.err, "")

    def test_malformed_mode_is_treated_as_no_fix(self):
        for mode in ("fix", "", [3], {"value": 3}, "2.5"):
            with self.subTest(mode=mode):
                proc = FakeProc([tpv(mode=mode)], returncode=0)
                result = self.run_main(proc, ["--dry-run"])
                result.set.assert_not_called()
                result.run.assert_not_called()
                self.assertEqual(result.out, "")
                self.assertEqual(result.err, "gpspipe exited before a GPS fix\n")

    def test_numeric_string_mode_counts_as_a_fix(self):
        proc = FakeProc([tpv(mode="2")], returncode=None)
        result = self.run_main(proc, ["--dry-run"])
        result.set.assert_called_once_with(FIX, True)
        result.run.assert_not_called()

    def test_gpspipe_exit_reports_its_stderr_without_setting_time(self):
        proc = FakeProc([tpv(mode=1)], returncode=1, stderr="  gpsd is not reachable\n")
        result = self.run_main(proc)
        result.set.assert_not_called()
        result.run.assert_not_called()
        self.assertEqual(result.err, "gpsd is not reachable\n")

    def test_timeout_stops_waiting_without_setting_time(self):
        # Idle stream: poll() says gpspipe is still running, so the loop sleeps.
        proc = FakeProc([], returncode=None)
        result = self.run_main(proc, ["--timeout", "5", "--dry-run"], monotonic=[100.0, 100.0, 104.9, 105.0])
        result.set.assert_not_called()
        result.run.assert_not_called()
        self.assertEqual(result.err, "timed out waiting for a GPS fix\n")
        self.assertEqual(result.time.sleep.call_count, 2)
        result.time.sleep.assert_called_with(0.1)

    def test_timeout_wins_over_a_fix_that_arrives_too_late(self):
        lines = [tpv(mode=1), tpv(mode=1), tpv(mode=3)]
        proc = FakeProc(lines, returncode=None)
        result = self.run_main(proc, ["--timeout", "5"], monotonic=[100.0, 101.0, 102.0, 106.0])
        result.set.assert_not_called()
        result.run.assert_not_called()
        self.assertEqual(result.err, "timed out waiting for a GPS fix\n")
        self.assertEqual(proc.stdout.read(), lines[2] + "\n")

    def test_zero_timeout_never_reads_the_monotonic_clock(self):
        proc = FakeProc([tpv(mode=1)], returncode=0)
        result = self.run_main(proc)
        result.time.monotonic.assert_not_called()
        result.set.assert_not_called()

    def test_valid_fix_without_dry_run_calls_date_once(self):
        proc = FakeProc([tpv(mode=2)], returncode=None)
        result = self.run_main(proc)
        result.set.assert_called_once_with(FIX, False)
        result.run.assert_called_once_with([gps.DATE, "-u", "--set", FIX_DATE_ARG], check=True)

    def test_terminate_race_is_ignored(self):
        proc = FakeProc([tpv(mode=3)], returncode=None, terminate_error=ProcessLookupError())
        result = self.run_main(proc, ["--dry-run"])
        result.set.assert_called_once_with(FIX, True)
        result.run.assert_not_called()


class IsolatedImportTests(unittest.TestCase):
    def test_import_in_isolated_interpreter_runs_no_command(self):
        # A host zone west of UTC shows that a time without an offset is read as UTC, not local time.
        probe = "\n".join(
            [
                "import importlib.machinery, importlib.util, subprocess, sys",
                "def refuse(*args, **kwargs):",
                "    raise SystemExit('unexpected command: %r' % (args,))",
                "subprocess.Popen = refuse",
                "subprocess.run = refuse",
                "loader = importlib.machinery.SourceFileLoader('aryaos_gps_time_sync_probe', sys.argv[1])",
                "module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))",
                "loader.exec_module(module)",
                "print(module.parse_gps_time('2025-03-04T07:06:07+02:00').isoformat())",
                "print(module.parse_gps_time('2023-12-31T23:59:59Z'))",
                "print(module.parse_gps_time('2025-03-04T05:06:07').isoformat())",
            ]
        )
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-c", probe, str(HELPER)],
            capture_output=True,
            text=True,
            env=dict(os.environ, TZ="TST+05"),
            timeout=60,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "2025-03-04T05:06:07+00:00\nNone\n2025-03-04T05:06:07+00:00\n")
        self.assertEqual(done.stderr, "")


if __name__ == "__main__":
    unittest.main()
