"""Exercise the mounted-image reset predicates on inert shipped-script fixtures.

Only the verifier's function definitions and reset assertions run: no image mount
and no invocation of the destructive factory-reset helper.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "scripts/verify-image.sh"
RESET = ROOT / "shared_files/aryaos/aryaos-factory-reset"


def reset_assertions():
    source = VERIFIER.read_text()
    require_path = source.split("require_path() {\n", 1)[1].split("forbid_path() {", 1)[0]
    require_grep = source.split("require_grep() {\n", 1)[1].split("forbid_grep() {", 1)[0]
    forbid_grep = source.split("forbid_grep() {\n", 1)[1].split("require_unit() {", 1)[0]
    checks = source.split("require_path /usr/local/sbin/aryaos-factory-reset\n", 1)[1].split(
        "require_path /usr/local/sbin/aryaos-zeroize", 1
    )[0]
    return ("set -euo pipefail\nPASS=0\nFAIL=0\n"
            "ok() { PASS=$((PASS+1)); }\n"
            "fail() { FAIL=$((FAIL+1)); printf 'FAIL: %s\\n' \"$*\"; }\n"
            "require_path() {\n" + require_path +
            "require_grep() {\n" + require_grep +
            "forbid_grep() {\n" + forbid_grep +
            "require_path /usr/local/sbin/aryaos-factory-reset\n" + checks +
            "printf 'PASS=%s FAIL=%s\\n' \"$PASS\" \"$FAIL\"\n"
            "[[ $FAIL -eq 0 ]]\n")


class MountedResetVerifierTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="aryaos-inert-verifier-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.helper = self.root / "usr/local/sbin/aryaos-factory-reset"
        self.helper.parent.mkdir(parents=True)
        self.helper.write_bytes(RESET.read_bytes())

    def verify(self):
        return subprocess.run(["bash", "-c", reset_assertions()],
                              env=os.environ | {"MNT": str(self.root)},
                              text=True, capture_output=True, timeout=10)

    def test_shipped_helper_passes_real_mounted_reset_predicates(self):
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FAIL=0", result.stdout)

    def test_missing_recovery_command_fails_mounted_predicate(self):
        self.helper.write_text(self.helper.read_text().replace("dpkg --configure -a", "true"))
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("recovers interrupted gateway configuration", result.stdout)

    def test_missing_bundled_byte_check_fails_mounted_predicate(self):
        self.helper.write_text(self.helper.read_text().replace("cmp -s", "true"))
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("bundled gateway defaults", result.stdout)

    def test_online_fallback_predicates_reject_missing_guards(self):
        original = self.helper.read_text()
        for old, label in (
            ("Dpkg::Options::=--force-confmiss", "restores missing gateway conffiles"),
            ("gateway_reinstall[@]", "pins installed gateway versions"),
            ("actual_md5=", "byte-checks reinstalled gateway defaults"),
        ):
            with self.subTest(old=old):
                self.helper.write_text(original.replace(old, "REMOVED"))
                result = self.verify()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(label, result.stdout)

    def test_force_confnew_in_online_fallback_is_rejected(self):
        self.helper.write_text(self.helper.read_text() +
                               "\nDpkg::Options::=--force-confnew\n")
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not overwrite unrelated conffiles", result.stdout)


if __name__ == "__main__":
    unittest.main()
