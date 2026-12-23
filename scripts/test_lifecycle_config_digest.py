"""Offline fixture for the lifecycle HIL scoped configuration digest.

Extract only config_digest; never source or run the destructive lifecycle runner.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HIL = ROOT / "scripts/aryaos-lifecycle-hil.sh"
COUNTER = ".capabilities-autodetect-tries"


class LifecycleDigestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for directory in ("etc/aryaos", "etc/default", "etc/cotbridge"):
            (self.root / directory).mkdir(parents=True)
        self.write("etc/aryaos/aryaos-config.txt", "ARYAOS_CAPABILITIES=\n")
        self.write("etc/aryaos/.capabilities-autodetected", "")
        self.write(f"etc/aryaos/{COUNTER}", "1\n")
        self.write("etc/cotbridge.ini", "target=local\n")
        self.write("etc/cotbridge/site.conf", "site=one\n")
        self.write("etc/default/adsbcot", "enabled=0\n")
        self.write("etc/default/dronecot", "enabled=0\n")
        self.write("etc/default/lincot", "enabled=0\n")
        self.write("etc/default/cotbridge", "enabled=0\n")

    def write(self, path, content):
        (self.root / path).write_text(content)

    def digest(self):
        source = HIL.read_text()
        match = re.search(r"(?ms)^config_digest\(\) \{\n.*?^\}\n", source)
        self.assertIsNotNone(match)
        assert match is not None
        # The mocked transport runs the real remote shell pipeline against
        # synthetic files. No network, sudo, backup, or reset is invoked.
        script = "set -o pipefail\n" + match.group() + r'''
remote() {
    shift
    local command="$1"
    command="${command#sudo -n sh -c }"
    command="${command#\'}"
    command="${command%\'}"
    command="$(printf '%s' "$command" | sed "s@/etc/@${FIXTURE_ROOT}/etc/@g")"
    sh -c "$command"
}
config_digest fixture
'''
        result = subprocess.run(
            ["bash", "-c", script], capture_output=True, text=True,
            env={**os.environ, "FIXTURE_ROOT": str(self.root)}, check=True,
        )
        return result.stdout.strip()

    def test_retry_increment_does_not_change_restore_digest(self):
        before = self.digest()
        self.write(f"etc/aryaos/{COUNTER}", "2\n")
        self.assertEqual(before, self.digest())
        (self.root / "etc/aryaos" / COUNTER).unlink()
        self.assertEqual(before, self.digest())

    def test_similarly_named_aryaos_file_remains_in_digest(self):
        before = self.digest()
        self.write(f"etc/aryaos/{COUNTER}.backup", "1\n")
        self.assertNotEqual(before, self.digest())

    def test_counter_change_does_not_mask_paired_aryaos_change(self):
        # The counter and a real setting change in the same comparison. The
        # setting must still show, and putting it back alone must be enough.
        counter = self.root / "etc/aryaos" / COUNTER
        setting = self.root / "etc/aryaos/aryaos-config.txt"
        added = self.root / "etc/aryaos/paired-setting"
        original = setting.read_text()
        baseline = self.digest()
        for counter_change in ("increment", "remove"):
            for other_change in ("changed bytes", "new file"):
                with self.subTest(counter=counter_change, other=other_change):
                    counter.write_text("1\n")
                    setting.write_text(original)
                    added.unlink(missing_ok=True)
                    self.assertEqual(baseline, self.digest())

                    if counter_change == "increment":
                        counter.write_text("2\n")
                    else:
                        counter.unlink()
                    if other_change == "changed bytes":
                        setting.write_text("ARYAOS_CAPABILITIES=ais\n")
                    else:
                        added.write_text("new\n")
                    self.assertNotEqual(baseline, self.digest())

                    if other_change == "changed bytes":
                        setting.write_text(original)
                    else:
                        added.unlink()
                    self.assertEqual(baseline, self.digest())
                    counter.write_text("3\n")
                    self.assertEqual(baseline, self.digest())

    def test_counter_name_outside_exact_path_remains_in_digest(self):
        # Only the exact top-level counter is runtime state. The same name in
        # a subdirectory or another hashed tree, or as a name suffix, is not.
        for path in (
            f"etc/aryaos/subdir/{COUNTER}",
            f"etc/aryaos/old{COUNTER}",
            f"etc/cotbridge/{COUNTER}",
        ):
            with self.subTest(path=path):
                self.assertTrue((self.root / "etc/aryaos" / COUNTER).is_file())
                control = self.root / path
                before = self.digest()
                control.parent.mkdir(parents=True, exist_ok=True)
                control.write_text("1\n")
                created = self.digest()
                self.assertNotEqual(before, created)
                control.write_text("2\n")
                self.assertNotEqual(created, self.digest())
                control.unlink()
                self.assertEqual(before, self.digest())

    def test_every_other_aryaos_file_remains_in_digest(self):
        before = self.digest()
        self.write("etc/aryaos/.capabilities-autodetected", "changed\n")
        self.assertNotEqual(before, self.digest())
        before = self.digest()
        self.write("etc/aryaos/new-setting", "new\n")
        self.assertNotEqual(before, self.digest())

    def test_each_gateway_default_remains_in_digest(self):
        for name in ("adsbcot", "dronecot", "lincot", "cotbridge"):
            with self.subTest(name=name):
                before = self.digest()
                self.write(f"etc/default/{name}", "changed\n")
                self.assertNotEqual(before, self.digest())
                self.write(f"etc/default/{name}", "enabled=0\n")

    def test_cotbridge_paths_remain_in_digest(self):
        before = self.digest()
        self.write("etc/cotbridge.ini", "changed\n")
        self.assertNotEqual(before, self.digest())
        before = self.digest()
        self.write("etc/cotbridge/site.conf", "changed\n")
        self.assertNotEqual(before, self.digest())


if __name__ == "__main__":
    unittest.main()
