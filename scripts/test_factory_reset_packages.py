"""Offline package-reset branch tests; never execute the full destructive helper."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "shared_files/aryaos/aryaos-factory-reset"
EXPECTED = ["adsbcot", "dronecot", "lincot", "gpscot", "cotbridge"]


class PackageResetTests(unittest.TestCase):
    def run_section(self, *, online=True, apt_rc=0, dpkg_rc=0, capabilities="adsb dji rid"):
        source = SOURCE.read_text()
        # Extract ONLY the package branch. The rest deletes files and reboots.
        section = source.split("# 2. Best-effort reset", 1)[1].split("\n", 1)[1].split("# 3. Remove operator-uploaded", 1)[0]
        with tempfile.TemporaryDirectory(prefix="aryaos-reset-fixture-") as root:
            path = Path(root)
            for name, body in {
                "ping": 'exit "${FIXTURE_PING_RC}"',
                "timeout": 'printf "timeout %s\\n" "$*" >> "$FIXTURE_LOG"; shift 3; exec "$@"',
                "apt-get": 'printf "apt-get %s\\n" "$*" >> "$FIXTURE_LOG"; exit "${FIXTURE_APT_RC}"',
                "dpkg": 'printf "dpkg %s\\n" "$*" >> "$FIXTURE_LOG"; exit "${FIXTURE_DPKG_RC}"',
                "systemctl": 'printf "systemctl %s\\n" "$*" >> "$FIXTURE_LOG"; exit 99',
            }.items():
                stub = path / name
                stub.write_text("#!/bin/sh\n" + body + "\n")
                stub.chmod(0o755)
            log = path / "calls"
            env = os.environ | {
                "PATH": str(path) + os.pathsep + os.environ["PATH"],
                "FIXTURE_LOG": str(log),
                "FIXTURE_PING_RC": "0" if online else "1",
                "FIXTURE_APT_RC": str(apt_rc),
                "FIXTURE_DPKG_RC": str(dpkg_rc),
                "ARYAOS_CAPABILITIES": capabilities,
            }
            result = subprocess.run(["bash", "-euo", "pipefail", "-c", section],
                                    capture_output=True, text=True, env=env, timeout=10)
            calls = log.read_text().splitlines() if log.exists() else []
            return result, calls

    def test_online_stock_air_reinstalls_only_supported_defaults(self):
        result, calls = self.run_section()
        self.assertEqual(result.returncode, 0, result.stderr)
        apt = [call for call in calls if call.startswith("apt-get ")]
        self.assertEqual(len(apt), 1)
        self.assertEqual(apt[0].split(" install ", 1)[1].split(), EXPECTED)
        self.assertFalse(any(call.startswith("dpkg ") for call in calls))
        self.assertFalse(any(call.startswith("systemctl ") for call in calls))
        self.assertIn("reinstalled sensor package defaults", result.stdout)

    def test_legacy_role_uses_same_supported_package_defaults(self):
        result, calls = self.run_section(capabilities="ais adsb")
        self.assertEqual(result.returncode, 0, result.stderr)
        apt = [call for call in calls if call.startswith("apt-get ")]
        self.assertEqual(len(apt), 1)
        self.assertEqual(apt[0].split(" install ", 1)[1].split(), EXPECTED)

    def test_dpkg_failure_is_not_reached_when_reinstall_succeeds(self):
        result, calls = self.run_section(dpkg_rc=1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(call.startswith("dpkg ") for call in calls))
        self.assertNotIn("recovery failed", result.stdout)

    def test_reinstall_failure_recovers_pending_configuration_without_claiming_defaults(self):
        result, calls = self.run_section(apt_rc=100)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len([c for c in calls if c.startswith("dpkg ")]), 1)
        self.assertIn("Sensor package reinstall failed", result.stdout)
        self.assertIn("recovered pending package configuration", result.stdout)
        self.assertNotIn("reinstalled sensor package defaults", result.stdout)
        self.assertNotIn("recovery failed", result.stdout)

    def test_recovery_failure_warns_and_does_not_claim_recovery(self):
        result, calls = self.run_section(apt_rc=100, dpkg_rc=1)
        self.assertEqual(result.returncode, 0, result.stderr)  # best effort, not proof of defaults
        self.assertEqual(len([c for c in calls if c.startswith("dpkg ")]), 1)
        self.assertIn("Sensor package reinstall failed", result.stdout)
        self.assertIn("Pending package configuration recovery failed", result.stdout)
        self.assertNotIn("recovered pending package configuration", result.stdout)
        self.assertNotIn("reinstalled sensor package defaults", result.stdout)

    def test_offline_skips_package_branch_without_claiming_bundled_files_unchanged(self):
        result, calls = self.run_section(online=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(c.startswith(("apt-get ", "dpkg ", "systemctl ")) for c in calls))
        self.assertIn("offline: skipped best-effort sensor package reinstall", result.stdout)
        self.assertIn("Bundled default files are restored separately when present", result.stdout)
        self.assertNotIn("left as-is", result.stdout)
        self.assertNotIn("reinstalled sensor package defaults", result.stdout)

    def test_operator_guide_separates_bundled_restores_from_online_package_attempt(self):
        guide = (SOURCE.parents[2] / "docs/operations/factory-reset.md").read_text()
        self.assertIn("`/etc/default/gpsd` and `/etc/default/dronecot-dji`", guide)
        self.assertIn("when their bundled default files are present", guide)
        self.assertIn("Offline reset skips the package reinstall", guide)
        self.assertIn("An online reset attempts the package reinstall but does not guarantee restoration", guide)
        self.assertNotIn("`aiscot`", guide)
        self.assertNotIn("`gdlcot`", guide)


if __name__ == "__main__":
    unittest.main()
