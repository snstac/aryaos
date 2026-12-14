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
