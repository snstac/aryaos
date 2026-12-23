#!/usr/bin/env python3
"""Offline tests for the LINCOT host-remarks formatter.

Every /proc and /sys value here is synthetic text. _read, disk_usage,
sleep, exists and subprocess.run are replaced on the loaded module, and
the module's open() is guarded, so no test reads the host, writes
anything or runs vcgencmd.
"""

from __future__ import annotations

import collections
import importlib.machinery
import importlib.util
import io
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).parents[1]
HELPER = ROOT / "shared_files/aryaos/aryaos-lincot-remarks"
LOADER = importlib.machinery.SourceFileLoader("aryaos_lincot_remarks", str(HELPER))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
remarks = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(remarks)

VCGENCMD = "/usr/bin/vcgencmd"
VCGENCMD_ARGV = [VCGENCMD, "get_throttled"]
DiskUsage = collections.namedtuple("DiskUsage", "total used free")
GIB = 1024 ** 3

STAT_BEFORE = "cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 25 0 25 175 25 0 0 0 0 0"
STAT_AFTER = "cpu  160 0 140 760 140 0 0 0 0 0\ncpu0 40 0 35 190 35 0 0 0 0 0"
MEMINFO = "\n".join(
    [
        "MemTotal:        3884480 kB",
        "MemFree:          912345 kB",
        "MemAvailable:    2862080 kB",
        "SwapTotal:        102396 kB",
        "SwapFree:          76796 kB",
        "HugePages_Total:       0",
        "Orphan",
    ]
)


class HostTestCase(unittest.TestCase):
    """Replaces every host touch point on the loaded module with a fake."""

    def setUp(self):
        self.files = {}
        self.read_log = []
        self.sleep = mock.Mock(name="time.sleep")
        self.exists = mock.Mock(name="os.path.exists", return_value=False)
        self.run = mock.Mock(name="subprocess.run", side_effect=AssertionError("no command may run"))
        self.disk_usage = mock.Mock(name="shutil.disk_usage", return_value=DiskUsage(32 * GIB, int(12.5 * GIB), 0))
        self.open_guard = mock.Mock(name="open", side_effect=AssertionError("no file may be opened"))
        patches = [
            mock.patch.object(remarks, "_read", self.fake_read),
            mock.patch.object(remarks, "time", types.SimpleNamespace(sleep=self.sleep)),
            mock.patch.object(remarks, "os", types.SimpleNamespace(path=types.SimpleNamespace(exists=self.exists))),
            mock.patch.object(remarks, "shutil", types.SimpleNamespace(disk_usage=self.disk_usage)),
            mock.patch.object(
                remarks,
                "subprocess",
                types.SimpleNamespace(run=self.run, TimeoutExpired=subprocess.TimeoutExpired),
            ),
            mock.patch.object(remarks, "open", self.open_guard, create=True),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.assert_no_open)

    def assert_no_open(self):
        self.open_guard.assert_not_called()

    def fake_read(self, path):
        self.read_log.append(path)
        if path not in self.files:
            raise AssertionError(f"unexpected read of {path}")
        values = self.files[path]
        if isinstance(values, list):
            return values.pop(0) if len(values) > 1 else values[0]
        return values

    def vcgencmd(self, stdout="", returncode=0):
        self.exists.return_value = True
        self.run.side_effect = None
        self.run.return_value = subprocess.CompletedProcess(VCGENCMD_ARGV, returncode, stdout, "")


class CpuPercentTests(HostTestCase):
    def cpu(self, before, after):
        self.files["/proc/stat"] = [before, after]
        return remarks.cpu_percent()

    def test_delta_between_two_samples(self):
        self.assertEqual(self.cpu(STAT_BEFORE, STAT_AFTER), "50%")
        self.sleep.assert_called_once_with(0.1)
        self.assertEqual(self.read_log, ["/proc/stat", "/proc/stat"])

    def test_iowait_counts_as_idle_and_four_field_lines_work(self):
        self.assertEqual(self.cpu("cpu 100 0 100 600 100", "cpu 100 0 100 600 200"), "0%")
        self.assertEqual(self.cpu("cpu 10 0 10 80", "cpu 30 0 30 140"), "40%")
        self.assertEqual(self.cpu("cpu 0 0 0 0 0", "cpu 2 0 0 1 0"), "67%")
        self.assertEqual(self.cpu("cpu 0 0 0 0 0", "cpu 5 0 5 0 0"), "100%")

    def test_zero_or_backwards_interval_gives_no_reading(self):
        self.assertEqual(self.cpu(STAT_BEFORE, STAT_BEFORE), "")
        self.assertEqual(self.cpu(STAT_AFTER, STAT_BEFORE), "")

    def test_missing_or_malformed_stat_gives_no_reading(self):
        for text in ("", "cpu", "cpu a b c d", "cpu 1 2 3"):
            with self.subTest(text=text):
                self.sleep.reset_mock()
                self.assertEqual(self.cpu(text, STAT_AFTER), "")
                self.sleep.assert_not_called()
        self.assertEqual(self.cpu(STAT_BEFORE, "cpu x"), "")


class MemoryLineTests(HostTestCase):
    def test_meminfo_parses_kib_values_and_skips_short_lines(self):
        self.files["/proc/meminfo"] = MEMINFO
        vals = remarks.meminfo()
        self.assertEqual(vals["MemTotal"], 3884480)
        self.assertEqual(vals["SwapFree"], 76796)
        self.assertEqual(vals["HugePages_Total"], 0)
        self.assertNotIn("Orphan", vals)
        self.assertEqual(self.read_log, ["/proc/meminfo"])

    def test_populated_totals(self):
        self.files["/proc/meminfo"] = MEMINFO
        vals = remarks.meminfo()
        self.assertEqual(remarks.mem_line(vals), "RAM: 998M/3793M used (26%)")
        self.assertEqual(remarks.swap_line(vals), "Swap: 25M/99M used (25%)")

    def test_zero_or_missing_totals_are_omitted(self):
        self.assertEqual(remarks.mem_line({}), "")
        self.assertEqual(remarks.mem_line({"MemTotal": 0, "MemAvailable": 100}), "")
        self.assertEqual(remarks.swap_line({}), "")
        self.assertEqual(remarks.swap_line({"SwapTotal": 0, "SwapFree": 0}), "")

    def test_missing_available_or_free_counts_as_fully_used(self):
        self.assertEqual(remarks.mem_line({"MemTotal": 2048}), "RAM: 2M/2M used (100%)")
        self.assertEqual(remarks.swap_line({"SwapTotal": 2048}), "Swap: 2M/2M used (100%)")
        self.assertEqual(remarks.swap_line({"SwapTotal": 4096, "SwapFree": 4096}), "Swap: 0M/4M used (0%)")


class DiskTempUptimeTests(HostTestCase):
    def test_disk_line_uses_root_filesystem(self):
        self.assertEqual(remarks.disk_line(), "Disk /: 12.5G/32.0G used (39%)")
        self.disk_usage.assert_called_once_with("/")

    def test_disk_error_is_omitted(self):
        self.disk_usage.side_effect = OSError("synthetic")
        self.assertEqual(remarks.disk_line(), "")

    def test_temperature(self):
        cases = {"48312": "Temp: 48.3C", "-5000": "Temp: -5.0C", "0": "Temp: 0.0C"}
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.files["/sys/class/thermal/thermal_zone0/temp"] = raw
                self.assertEqual(remarks.temp_line(), expected)

    def test_invalid_temperature_is_omitted(self):
        for raw in ("", "48.3", "hot", "48312 C"):
            with self.subTest(raw=raw):
                self.files["/sys/class/thermal/thermal_zone0/temp"] = raw
                self.assertEqual(remarks.temp_line(), "")

    def test_uptime_hours_and_days(self):
        cases = {
            "59.99 10.00": "Uptime: 0h 0m",
            "7384.90 100.00": "Uptime: 2h 3m",
            "86399.99 1.00": "Uptime: 23h 59m",
            "86400.00 1.00": "Uptime: 1d 0h",
            "93784.56 12345.67": "Uptime: 1d 2h",
            "1209600 0": "Uptime: 14d 0h",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.files["/proc/uptime"] = raw
                self.assertEqual(remarks.uptime_line(), expected)

    def test_invalid_uptime_is_omitted(self):
        for raw in ("", "soon 1.0"):
            with self.subTest(raw=raw):
                self.files["/proc/uptime"] = raw
                self.assertEqual(remarks.uptime_line(), "")


class ThrottleTests(HostTestCase):
    def throttle(self, stdout, returncode=0):
        self.vcgencmd(stdout, returncode)
        line = remarks.throttle_line()
        self.exists.assert_called_once_with(VCGENCMD)
        self.run.assert_called_once_with(VCGENCMD_ARGV, check=False, capture_output=True, text=True, timeout=1)
        self.exists.reset_mock()
        self.run.reset_mock()
        return line

    def test_absent_vcgencmd_runs_nothing(self):
        self.assertEqual(remarks.throttle_line(), "")
        self.exists.assert_called_once_with(VCGENCMD)
        self.run.assert_not_called()

    def test_clear_mask_is_ok(self):
        self.assertEqual(self.throttle("throttled=0x0\n"), "Throttle: ok (0x0)")

    def test_current_and_history_masks(self):
        cases = {
            "throttled=0x5": "Throttle: current: Under-voltage detected, Currently throttled (0x5)",
            "throttled=0x50000": "Throttle: history: Under-voltage has occurred, Throttling has occurred (0x50000)",
            "throttled=0x8000F": (
                "Throttle: current: Under-voltage detected, Arm frequency capped, Currently throttled, "
                "Soft temperature limit active; history: Soft temperature limit has occurred (0x8000F)"
            ),
            "throttled=0xa0002": (
                "Throttle: current: Arm frequency capped; "
                "history: Arm frequency capping has occurred, Soft temperature limit has occurred (0xa0002)"
            ),
        }
        for stdout, expected in cases.items():
            with self.subTest(stdout=stdout):
                self.assertEqual(self.throttle(stdout), expected)

    def test_bits_outside_both_masks_are_ignored(self):
        self.assertEqual(self.throttle("throttled=0xF0F0"), "Throttle: ok (0xF0F0)")
        self.assertEqual(self.throttle("throttled=0x100000"), "Throttle: ok (0x100000)")
        self.assertEqual(self.throttle("throttled=0xF00000"), "Throttle: ok (0xF00000)")

    def test_value_is_read_as_hex_even_without_prefix(self):
        self.assertEqual(
            self.throttle("throttled=50005"),
            "Throttle: current: Under-voltage detected, Currently throttled; "
            "history: Under-voltage has occurred, Throttling has occurred (50005)",
        )

    def test_unparsed_value_is_shown_raw(self):
        self.assertEqual(self.throttle("throttled=zz"), "Throttle: zz")

    def test_failed_or_unexpected_output_is_omitted(self):
        self.assertEqual(self.throttle("throttled=0x5", returncode=1), "")
        self.assertEqual(self.throttle("VCHI initialization failed"), "")
        self.assertEqual(self.throttle(""), "")
        self.assertEqual(self.throttle(None), "")

    def test_timeout_and_os_error_are_omitted(self):
        self.exists.return_value = True
        for error in (subprocess.TimeoutExpired(VCGENCMD_ARGV, 1), OSError("synthetic")):
            with self.subTest(error=type(error).__name__):
                self.run.reset_mock()
                self.run.side_effect = error
                self.assertEqual(remarks.throttle_line(), "")
                self.run.assert_called_once_with(
                    VCGENCMD_ARGV, check=False, capture_output=True, text=True, timeout=1
                )


class MainTests(HostTestCase):
    def run_main(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(remarks.main(), 0)
        return out.getvalue()

    def test_full_host_report(self):
        self.files.update(
            {
                "/proc/loadavg": "0.52 0.48 0.40 2/345 6789",
                "/proc/stat": [STAT_BEFORE, STAT_AFTER],
                "/proc/meminfo": MEMINFO,
                "/sys/class/thermal/thermal_zone0/temp": "48312",
                "/proc/uptime": "93784.56 12345.67",
            }
        )
        self.vcgencmd("throttled=0x0\n")
        self.assertEqual(
            self.run_main(),
            "\n".join(
                [
                    "Host environment:",
                    "CPU: 50% load 0.52 0.48 0.40",
                    "RAM: 998M/3793M used (26%)",
                    "Swap: 25M/99M used (25%)",
                    "Disk /: 12.5G/32.0G used (39%)",
                    "Temp: 48.3C",
                    "Uptime: 1d 2h",
                    "Throttle: ok (0x0)",
                ]
            )
            + "\n",
        )
        self.run.assert_called_once_with(VCGENCMD_ARGV, check=False, capture_output=True, text=True, timeout=1)

    def test_bare_host_report_has_only_the_header(self):
        self.files.update(
            {
                "/proc/loadavg": "",
                "/proc/stat": "",
                "/proc/meminfo": "",
                "/sys/class/thermal/thermal_zone0/temp": "",
                "/proc/uptime": "",
            }
        )
        self.disk_usage.side_effect = OSError("synthetic")
        self.assertEqual(self.run_main(), "Host environment:\n")
        self.run.assert_not_called()

    def test_load_without_cpu_reading_shows_na(self):
        self.files.update(
            {
                "/proc/loadavg": "0.10 0.20 0.30 1/100 42",
                "/proc/stat": "",
                "/proc/meminfo": "MemTotal: 1024 kB\nMemAvailable: 512 kB",
                "/sys/class/thermal/thermal_zone0/temp": "bad",
                "/proc/uptime": "60.0 1.0",
            }
        )
        self.disk_usage.side_effect = OSError("synthetic")
        self.assertEqual(
            self.run_main(),
            "Host environment:\nCPU: n/a load 0.10 0.20 0.30\nRAM: 0M/1M used (50%)\nUptime: 0h 1m\n",
        )
        self.run.assert_not_called()


class ReadHelperTests(unittest.TestCase):
    def test_read_strips_text_and_returns_empty_on_os_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample"
            sample.write_text("  48312\n", encoding="utf-8")
            self.assertEqual(remarks._read(str(sample)), "48312")
            self.assertEqual(remarks._read(str(Path(tmp) / "missing")), "")
            self.assertEqual(remarks._read(tmp), "")


class IsolatedImportTests(unittest.TestCase):
    def test_import_runs_no_command_and_prints_nothing(self):
        probe = "\n".join(
            [
                "import importlib.machinery, importlib.util, subprocess, sys",
                "def refuse(*args, **kwargs):",
                "    raise SystemExit('unexpected command: %r' % (args,))",
                "subprocess.Popen = refuse",
                "subprocess.run = refuse",
                "loader = importlib.machinery.SourceFileLoader('aryaos_lincot_remarks_probe', sys.argv[1])",
                "module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))",
                "loader.exec_module(module)",
                "print(module.throttle_labels(0x5, 0))",
            ]
        )
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-c", probe, str(HELPER)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "['Under-voltage detected', 'Currently throttled']\n")
        self.assertEqual(done.stderr, "")


if __name__ == "__main__":
    unittest.main()
