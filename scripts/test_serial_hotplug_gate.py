#!/usr/bin/env python3
"""Behavioural tests for aryaos-serial-hotplug's boot-unit gate.

Review finding R1 (PR #299, round-2 review): the gate used to be
`systemctl is-active --quiet aryaos-serial-assign.service`, which is true
only in state "active". aryaos-serial-assign.service is Type=oneshot with
RemainAfterExit=yes and (before this fix) no Restart=, so once its boot run
exits non-zero (its own flock timing out against a concurrent manual run or
postinst restart), systemd leaves it "failed" forever and the old gate
silently dropped every later hotplug event until a reboot.

Review finding R1-residual (PR #300 review): ActiveState also reads
"inactive" after an operator `systemctl stop aryaos-serial-assign.service`
(an explicitly-documented field-debug workflow), which used to fall into
the gate's old default "still pending" branch and reproduce the exact same
silent-drop-forever failure mode. But "inactive" is also what the unit
reports before it has ever run, early at boot -- so the gate now
disambiguates the two using `systemctl is-system-running`.

Review finding R2 (PR #300 review): a genuinely unknown/nonexistent unit's
`systemctl show -p ActiveState --value` actually returns "inactive" on real
systemd, not an empty string; the stub below matches that.

Review finding F1 (PR #301 review): the R1-residual disambiguation above
used to fall through to "proceed" for every `is-system-running` state other
than initializing/starting, including "stopping" (systemd itself mid-
shutdown). Unlike degraded/maintenance/running/unknown, "stopping" means
something IS actively pending -- aryaos-serial-assign.service has no
DefaultDependencies=no, so it is torn down on every ordinary shutdown -- so
the gate must defer there instead of racing the teardown.

These tests run the actual aryaos-serial-hotplug script (not just grep its
source) against a stub `systemctl` on PATH that reports a chosen
ActiveState and is-system-running state, to exercise the gate's real
behaviour rather than its text.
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
    def _run(self, state: str, sys_state: str = "running"):
        """Run aryaos-serial-hotplug with systemctl stubbed to report `state`
        for aryaos-serial-assign.service's ActiveState and `sys_state` for
        `systemctl is-system-running` (default "running", i.e. a normal
        post-boot system — the gate only consults is-system-running at all
        when ActiveState is "inactive"/unknown; see R1-residual), and an
        ASSIGN stub that records whether it was invoked. Returns
        (CompletedProcess, assign_ran: bool).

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
  "is-system-running")
    echo "{sys_state}"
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

    def test_skips_while_boot_unit_is_deactivating(self):
        """deactivating/reloading are the same "still in flight" class as
        activating and must gate the same way, even though this particular
        unit (no ExecStop=/ExecReload=) is not expected to reach them in
        practice."""
        result, assign_ran = self._run("deactivating")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertFalse(assign_ran, output)
        self.assertIn("has not completed yet", output)
        self.assertIn("state=deactivating", output)

    def test_r1_residual_proceeds_when_boot_unit_is_inactive_after_boot(self):
        """R1-residual: an operator `systemctl stop
        aryaos-serial-assign.service` (a workflow this repo's own comments
        explicitly advertise for field debugging) leaves ActiveState
        'inactive'. Once boot has long finished (`is-system-running` ==
        'running'), that must proceed just like 'failed' does -- not fall
        into the old default "still pending" branch and silently drop every
        later hotplug event forever."""
        result, assign_ran = self._run("inactive", sys_state="running")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertTrue(
            assign_ran,
            "aryaos-serial-assign was never re-run after an operator-stopped "
            f"('inactive') boot unit post-boot -- R1-residual reproduced. "
            f"Output:\n{output}",
        )
        self.assertIn("'inactive'", output)
        self.assertIn("review finding R1-residual", output)

    def test_r1_residual_skips_when_boot_unit_is_inactive_during_boot(self):
        """The other side of R1-residual: a Type=oneshot,
        RemainAfterExit=yes unit also reports ActiveState 'inactive' before
        it has ever run -- which is exactly the state it's in during early
        boot while still queued behind this wrapper's own
        After=aryaos-serial-assign.service ordering. While
        `is-system-running` still says 'starting' (or 'initializing'), that
        must still defer to the queued boot run rather than racing it."""
        result, assign_ran = self._run("inactive", sys_state="starting")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertFalse(
            assign_ran,
            "aryaos-serial-assign was re-run for an 'inactive' boot unit "
            f"while the system is still booting -- raced the queued boot "
            f"run. Output:\n{output}",
        )
        self.assertIn("'inactive'", output)
        self.assertIn("review finding R1-residual", output)
        self.assertIn("starting", output)

    def test_f1_skips_when_system_is_stopping_during_shutdown(self):
        """PR #301 review finding F1: an 'inactive' boot unit while
        `is-system-running` reports 'stopping' (systemd mid-shutdown) must
        NOT fall into the generic post-boot 'proceed' default. Unlike
        degraded/maintenance/running/unknown, 'stopping' means something IS
        actively pending -- aryaos-serial-assign.service has no
        DefaultDependencies=no, so it is torn down (active -> inactive) as
        part of every ordinary shutdown -- so a hotplug probe racing that
        teardown must defer instead of running."""
        result, assign_ran = self._run("inactive", sys_state="stopping")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertFalse(
            assign_ran,
            "aryaos-serial-assign was re-run while the system is "
            f"'stopping' (shutdown in progress) -- F1 regression "
            f"reproduced. Output:\n{output}",
        )
        self.assertIn("'inactive'", output)
        self.assertIn("'stopping'", output)
        self.assertIn("review finding F1", output)

    def test_r2_unknown_unit_reports_inactive_not_empty_and_proceeds_after_boot(self):
        """Review finding R2: a genuinely nonexistent unit's `systemctl show
        -p ActiveState --value` actually returns 'inactive' on real systemd
        (verified against systemd 257), not an empty string -- systemd
        synthesizes a transient 'inactive' unit object for the query. So
        this case now falls into the same 'inactive' handling as R1-residual
        above: post-boot, it proceeds (fail-open is correct here too, since
        there is nothing left for any boot run -- real or nonexistent -- to
        race against)."""
        result, assign_ran = self._run("inactive", sys_state="running")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertTrue(assign_ran, output)
        self.assertIn("'inactive'", output)


if __name__ == "__main__":
    unittest.main()
