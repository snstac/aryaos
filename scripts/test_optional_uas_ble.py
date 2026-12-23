#!/usr/bin/env python3
"""Offline acceptance of the actual optional UAS HIL module (Linux/bubblewrap)."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


HIL = Path(__file__).resolve().parent / "aryaos-test"
PROBE = """#!/bin/bash
cmd="${0##*/} $*"
printf '%s\\n' "$cmd" >> /fixture/calls
case "$cmd" in
    'systemctl is-active --quiet docker') exit 3 ;;
    'ss -ltn') exit 0 ;;
    'systemctl show dronecot.service -p LoadState --value') echo not-found ;;
    'systemctl is-active --quiet dronecot-ble') exit "$FEED_RC" ;;
    'bluetoothctl show')
        [[ "$SHOW_RC" == 0 ]] || exit "$SHOW_RC"
        printf '\\tPowered: %s\\n\\tDiscoverable: no\\n\\tPairable: no\\n' "$POWERED"
        ;;
    'rfkill list') printf '0: hci0: Bluetooth\\n\\tSoft blocked: no\\n\\tHard blocked: no\\n' ;;
    'hciconfig hci0') echo 'UP RUNNING' ;;
    *) printf 'UNEXPECTED: %s\\n' "$cmd" >> /fixture/calls; exit 99 ;;
esac
"""


class PassiveBleTest(unittest.TestCase):
    def run_module(self, caps, powered="yes", show_rc=0, feed_rc=0):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").write_text(f'ARYAOS_CAPABILITIES="{caps}"\n')
            probes = root / "bin"
            probes.mkdir()
            for command in ("systemctl", "bluetoothctl", "rfkill", "hciconfig", "docker",
                            "sudo", "journalctl", "ss", "mosquitto_sub"):
                file = probes / command
                file.write_text(PROBE)
                file.chmod(0o755)
            # Private network, empty /run (no host bus), fake hci0 marker, no host
            # hardware devices, source mounted read-only. No live HIL endpoints.
            run = subprocess.run([
                "bwrap", "--unshare-all", "--die-with-parent", "--clearenv",
                "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                "--symlink", os.path.realpath("/usr/bin/awk"), "/etc/alternatives/awk",
                "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                "--dir", "/run", "--proc", "/proc", "--dev", "/dev",
                "--dir", "/sys/class/bluetooth/hci0", "--ro-bind", os.fspath(HIL), "/hil",
                "--bind", directory, "/fixture", "--setenv", "PATH", "/fixture/bin:/usr/bin",
                "--setenv", "ARYAOS_CONFIG_FILE", "/fixture/config", "--setenv", "POWERED", powered,
                "--setenv", "SHOW_RC", str(show_rc), "--setenv", "FEED_RC", str(feed_rc),
                "/bin/bash", "/hil/tests/06-optional-uas.sh",
            ], text=True, capture_output=True, timeout=15)
            output = run.stdout + run.stderr
            self.assertIn("passed=", output, output)
            return run.returncode, output, (root / "calls").read_text().splitlines()

    def assert_case(self, caps, expected_rc, line, expected_probes, **kwargs):
        rc, output, calls = self.run_module(caps, **kwargs)
        self.assertEqual(rc, expected_rc, output)
        self.assertIn(line, output.splitlines())
        self.assertEqual(calls, ["systemctl is-active --quiet docker", "ss -ltn", *expected_probes,
                                 "systemctl show dronecot.service -p LoadState --value"])

    def test_enabled_ready_does_not_need_pairing_or_discoverability(self):
        self.assert_case("adsb ble-rid", 0, "OK   Passive BLE Remote ID receiver ready",
                         ["bluetoothctl show", "systemctl is-active --quiet dronecot-ble"])

    def test_disabled_performs_no_bluetooth_probes(self):
        self.assert_case("adsb", 0, "SKIP Passive BLE Remote ID capability not enabled", [])

    def test_enabled_controller_unavailable_fails(self):
        for powered, rc in (("yes", 1), ("no", 0)):
            with self.subTest(powered=powered, show_rc=rc):
                self.assert_case("ble-rid", 1, "FAIL Passive BLE Remote ID: no powered Bluetooth controller",
                                 ["bluetoothctl show"], powered=powered, show_rc=rc)

    def test_powered_controller_with_inactive_feeder_is_not_ready(self):
        self.assert_case("ble-rid", 1, "FAIL Passive BLE Remote ID: dronecot-ble inactive",
                         ["bluetoothctl show", "systemctl is-active --quiet dronecot-ble"], feed_rc=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
