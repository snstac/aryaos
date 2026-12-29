#!/usr/bin/env python3
# Copyright Sensors & Signals LLC https://www.snstac.com/
# SPDX-License-Identifier: Apache-2.0
"""Offline tests for device_suffix() in aryaos-device-suffix.sh.

The function reads /etc/machine-id and /sys/class/net. Each test runs an
in-memory copy of the script in which those two paths point into a scratch
directory with invented identities. The copy is checked before Bash sees it: a
path outside the scratch directory fails the test, so the identity of the
machine that runs the tests is never read.
"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "shared_files/aryaos/aryaos-device-suffix.sh"
MACHINE_ID, NET = "/etc/machine-id", "/sys/class/net"
# An absolute path: a slash and a letter that do not continue a word, a
# variable, a URL or another path.
ABSOLUTE_PATH = re.compile(r"(?<![\w.:/}-])/[A-Za-z][\w./-]*")


class DeviceSuffixTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="device-suffix-")
        self.addCleanup(scratch.cleanup)
        self.root = os.path.realpath(scratch.name)
        self.net = Path(self.root + NET)
        self.net.mkdir(parents=True)
        Path(self.root, "etc").mkdir()

    def fixture_script(self):
        shebang, body = SCRIPT.read_text(encoding="utf-8").split("\n", 1)
        self.assertEqual(shebang, "#!/bin/bash")
        for real in (MACHINE_ID, NET):
            self.assertIn(real, body)
            body = body.replace(real, self.root + real)
        paths = ABSOLUTE_PATH.findall(body)
        self.assertTrue(paths)
        for path in paths:
            self.assertTrue(path.startswith(self.root + "/"), f"path outside scratch: {path}")
        return body

    def bash(self, script):
        done = subprocess.run(
            [shutil.which("bash"), "--noprofile", "--norc", "-c", script],
            env={"PATH": os.environ["PATH"], "LC_ALL": "C"},
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(done.stderr, "")
        return done.returncode, done.stdout

    def machine_id(self, text):
        Path(self.root + MACHINE_ID).write_text(text, encoding="utf-8")

    def interface(self, name, address=None):
        folder = self.net / name
        folder.mkdir()
        if address is not None:
            (folder / "address").write_text(address + "\n", encoding="utf-8")

    def assertSuffix(self, expected):
        self.assertEqual(self.bash(self.fixture_script() + "\ndevice_suffix\n"), (0, expected + "\n"))

    def assertNoSuffix(self):
        self.assertEqual(self.bash(self.fixture_script() + "\ndevice_suffix\n"), (1, ""))

    def test_the_path_check_sees_the_real_paths(self):
        body = SCRIPT.read_text(encoding="utf-8").split("\n", 1)[1]
        found = set(ABSOLUTE_PATH.findall(body))
        self.assertIn(MACHINE_ID, found)
        self.assertEqual({p for p in found if not p.startswith((MACHINE_ID, NET))}, set())

    def test_sourcing_the_script_only_defines_the_function(self):
        self.machine_id("0123456789abcdef\n")
        self.assertEqual(self.bash(self.fixture_script()), (0, ""))
        self.assertEqual(
            self.bash(self.fixture_script() + "\ndeclare -F\n"), (0, "declare -f device_suffix\n")
        )

    def test_machine_id_wins_over_every_interface_and_is_lowercased(self):
        self.machine_id("0123456789ABCDEF0123456789ABCDEF\n")
        self.interface("eth0", "02:00:00:00:11:11")
        self.interface("wlan0", "02:00:00:00:22:22")
        self.assertSuffix("cdef")

    def test_whitespace_in_the_machine_id_is_ignored(self):
        self.machine_id(" \t0123 4567\nA B\r\nC D \n\n")
        self.assertSuffix("abcd")

    def test_four_characters_are_enough_for_a_machine_id(self):
        self.machine_id("BEEF\n")
        self.interface("eth0", "02:00:00:00:11:11")
        self.assertSuffix("beef")

    def test_a_short_or_absent_machine_id_falls_back_to_a_mac(self):
        self.interface("eth0", "02:00:00:00:AB:CD")
        self.assertSuffix("abcd")
        for text in ("", "\n", "BEE\n", "B E\nE \n"):
            with self.subTest(machine_id=text):
                self.machine_id(text)
                self.assertSuffix("abcd")

    def test_preferred_interfaces_are_tried_in_order(self):
        # "aaa0" sorts first, but it is only used when no preferred one works.
        for name, address in (("aaa0", "02:00:00:00:00:0A"), ("end0", "02:00:00:00:00:0E"),
                              ("wlan0", "02:00:00:00:00:1A"), ("eth0", "02:00:00:00:00:2A")):
            self.interface(name, address)
        for name, expected in (("eth0", "002a"), ("wlan0", "001a"), ("end0", "000e"),
                               ("aaa0", "000a")):
            with self.subTest(interface=name):
                self.assertSuffix(expected)
            shutil.rmtree(self.net / name)
        self.assertNoSuffix()

    def test_a_preferred_interface_without_a_usable_address_is_passed_over(self):
        self.interface("eth0")
        self.interface("wlan0", "A:BC")
        self.interface("end0", "AB:CD")  # four characters are enough
        self.interface("can0", "02:00:00:00:00:C1")
        self.assertSuffix("abcd")

    def test_other_interfaces_are_used_in_name_order_but_never_loopback(self):
        self.interface("lo", "02:00:00:00:99:99")
        self.assertNoSuffix()
        self.interface("usb1", "02:00:00:00:00:B1")
        self.interface("usb0", "00:B0")
        self.interface("can0")
        self.interface("dummy0", "0:12")
        self.assertSuffix("00b0")
        # Only the exact name is loopback.
        self.interface("lowpan0", "02:00:00:00:00:C0")
        self.assertSuffix("00c0")

    def test_no_usable_identity_returns_nonzero_and_prints_nothing(self):
        self.assertNoSuffix()
        self.machine_id("ABC\n")
        self.interface("lo", "00:00:00:00:00:00")
        self.interface("eth0")
        self.interface("usb0", "")
        self.assertNoSuffix()
        shutil.rmtree(self.net)
        self.assertNoSuffix()


if __name__ == "__main__":
    unittest.main()
