#!/usr/bin/env python3
"""Behavioural tests for aryaos-serial-hotplug's boot-unit gate.

Review finding R1 (PR #299, round-2 review): the gate used to be
`systemctl is-active --quiet aryaos-serial-assign.service`, which is true
only in state "active". aryaos-serial-assign.service is Type=oneshot with
RemainAfterExit=yes and (before this fix) no Restart=, so once its boot run
exits non-zero (its own flock timing out against a concurrent manual run or
postinst restart), systemd leaves it "failed" forever and the old gate
silently dropped every later hotplug event until a reboot.

These tests run the actual aryaos-serial-hotplug script (not just grep its
source) against a stub `systemctl` on PATH that reports a chosen
ActiveState, to exercise the gate's real behaviour rather than its text.
"""

from __future__ import annotations

import os
import pathlib
import stat
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parent.parent
HOTPLUG = ROOT / "shared_files/aryaos/aryaos-serial-hotplug"


def _write_executable(path: pathlib.Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class SerialHotplugGateTestCase(unittest.TestCase):
    def _run(self, state: str):
        """Run aryaos-serial-hotplug with systemctl stubbed to report `state`
        for aryaos-serial-assign.service, and an ASSIGN stub that records
        whether it was invoked. Returns (CompletedProcess, assign_ran: bool).

        The marker file lives in the TemporaryDirectory, so its existence is
        resolved to a plain bool *inside* the `with` block below, before the
        directory (and the marker with it) is torn down on exit."""
        with tempfile.TemporaryDirectory() as tmp:
            temp = pathlib.Path(tmp)
            fake_bin = temp / "bin"
            fake_bin.mkdir()
            marker = temp / "assign-ran"
            lock = temp / "hotplug.lock"
            assign_stub = temp / "fake-serial-assign"

            _write_executable(
                fake_bin / "systemctl",
                f"""#!/bin/sh
case "$*" in
  *"show -p ActiveState --value aryaos-serial-assign.service"*)
    echo "{state}"
    exit 0
    ;;
esac
exit 0
""",
            )
            _write_executable(
                assign_stub,
                f"""#!/bin/sh
: >"{marker}"
exit 0
""",
            )

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:{env['PATH']}",
                    "ARYAOS_SERIAL_HOTPLUG_LOCK": str(lock),
                    "ARYAOS_SERIAL_HOTPLUG_SETTLE": "0",
                    "ARYAOS_SERIAL_ASSIGN_BIN": str(assign_stub),
                }
            )
            result = subprocess.run(
                ["bash", str(HOTPLUG)],
                cwd=ROOT,
                env=env,
                text=True,
                capture_output=True,
                timeout=15,
                check=False,
            )
            return result, marker.exists()

    def test_proceeds_when_boot_unit_is_active(self):
        result, assign_ran = self._run("active")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertTrue(assign_ran, output)
        self.assertNotIn("has not completed yet", output)

    def test_r1_proceeds_when_boot_unit_is_failed_instead_of_dropping_forever(self):
        """The core R1 regression test: a boot unit stuck in 'failed' (e.g.
        from a lock-timeout) must NOT permanently disable hotplug recovery.
        """
        result, assign_ran = self._run("failed")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertTrue(
            assign_ran,
            "aryaos-serial-assign was never re-run after a 'failed' boot "
            f"unit -- R1 regression reproduced. Output:\n{output}",
        )
        # A clear, specific journal line must explain why it proceeded.
        self.assertIn("'failed' state", output)
        self.assertIn("review finding R1", output)

    def test_skips_while_boot_unit_is_still_activating(self):
        """A genuinely pending boot run must still be left alone: it will
        enumerate this very device itself, so running concurrently would
        just race aryaos-serial-assign's own flock for no benefit."""
        result, assign_ran = self._run("activating")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertFalse(assign_ran, output)
        self.assertIn("has not completed yet", output)
        self.assertIn("state=activating", output)

    def test_skips_when_boot_unit_state_is_unknown(self):
        """Unit not found / systemctl unavailable must fail closed (skip),
        same as the pre-R1 behaviour, not open."""
        result, assign_ran = self._run("")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertFalse(assign_ran, output)
        self.assertIn("has not completed yet", output)


if __name__ == "__main__":
    unittest.main()
