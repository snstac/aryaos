#!/usr/bin/env python3
"""Tests for the aryaos-overlay dpkg trigger on the cockpit-aryaos plugin.

A standalone cockpit-aryaos upgrade (apt upgrade, unattended-upgrades)
replaces /usr/share/cockpit/aryaos with the unpatched upstream files, so the
overlay-only panels (TAK connection, nearby nodes, system time) vanish until
patch-cockpit-aryaos-dp runs again. aryaos-overlay declares
`interest-noawait /usr/share/cockpit/aryaos`, and its postinst `triggered`
branch re-runs the patcher.

These tests check three things:
- the trigger declaration and that the deb builder ships it;
- the real postinst `triggered` branch, run with a stub patcher;
- that dpkg itself calls `postinst triggered` after a plugin upgrade, in an
  unprivileged dpkg sandbox (skipped when dpkg is not installed).
"""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).parents[1]
PKG_META = ROOT / "packaging/aryaos-overlay"
POSTINST = PKG_META / "postinst"
TRIGGERS = PKG_META / "triggers"
BUILDER = ROOT / "scripts/build-aryaos-overlay-deb.sh"
PLUGIN_DIR = "/usr/share/cockpit/aryaos"
PATCHER = "/usr/local/sbin/patch-cockpit-aryaos-dp"


def _trigger_directives():
    lines = []
    for raw in TRIGGERS.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            lines.append(line.split())
    return lines


def _extract_triggered_branch():
    """Return the body of the real postinst `triggered)` case arm."""
    text = POSTINST.read_text(encoding="utf-8")
    start = text.index("\n  triggered)\n") + len("\n  triggered)\n")
    end = text.index("\n    ;;\n", start)
    return text[start:end]


class TriggerDeclarationTestCase(unittest.TestCase):
    def test_declares_noawait_interest_in_the_plugin_directory(self):
        self.assertEqual(_trigger_directives(), [["interest-noawait", PLUGIN_DIR]])

    def test_builder_ships_the_triggers_file_in_debian_control_area(self):
        builder = BUILDER.read_text(encoding="utf-8")
        self.assertIn(
            'install -m 0644 "${PKG_META}/triggers" "${PKG_ROOT}/DEBIAN/triggers"',
            builder,
        )

    def test_postinst_has_a_triggered_branch_that_runs_the_patcher(self):
        branch = _extract_triggered_branch()
        self.assertIn(f"        {PLUGIN_DIR})", branch)
        self.assertIn(f"{PATCHER} >/dev/null 2>&1 || true", branch)


class TriggeredBranchTestCase(unittest.TestCase):
    """Run the shipped `triggered` arm with paths redirected to a temp root."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.plugin = self.root / "plugin"
        self.plugin.mkdir()
        (self.plugin / "index.html").write_text("<main></main>\n", encoding="utf-8")
        self.calls = self.root / "calls.log"
        self.cache = self.root / "cockpit" / "admin" / "cache"
        self.cache.mkdir(parents=True)
        # Stub patcher: idempotent like the real one (adds the marker once)
        # and logs every call.
        self.patcher = self.root / "patch-cockpit-aryaos-dp"
        self._write_patcher(rc=0)

    def tearDown(self):
        self.tmp.cleanup()

    def _write_patcher(self, rc):
        self.patcher.write_text(
            "#!/bin/sh\n"
            f'echo call >> "{self.calls}"\n'
            f'grep -q card-system-time "{self.plugin}/index.html" '
            f'|| echo \'<section id="card-system-time">\' >> "{self.plugin}/index.html"\n'
            f"exit {rc}\n",
            encoding="utf-8",
        )
        self.patcher.chmod(0o755)

    def _run(self, trigger_names):
        branch = _extract_triggered_branch()
        branch = branch.replace(PATCHER, str(self.patcher))
        branch = branch.replace(f"[ -d {PLUGIN_DIR} ]", f'[ -d "{self.plugin}" ]')
        branch = branch.replace("/var/lib/cockpit/*/cache", f"{self.root}/cockpit/*/cache")
        script = f"set -e\nset -- triggered '{trigger_names}'\n{branch}\n"
        return subprocess.run(
            ["sh", "-c", script], text=True, capture_output=True, timeout=10
        )

    def _call_count(self):
        if not self.calls.exists():
            return 0
        return len(self.calls.read_text(encoding="utf-8").splitlines())

    def test_plugin_trigger_runs_the_patcher_and_is_idempotent(self):
        first = self._run(PLUGIN_DIR)
        self.assertEqual(first.returncode, 0, first.stderr)
        after_first = (self.plugin / "index.html").read_text(encoding="utf-8")
        second = self._run(PLUGIN_DIR)
        self.assertEqual(second.returncode, 0, second.stderr)
        after_second = (self.plugin / "index.html").read_text(encoding="utf-8")

        self.assertEqual(self._call_count(), 2)
        self.assertEqual(after_first.count("card-system-time"), 1)
        self.assertEqual(after_second, after_first)
        self.assertFalse(self.cache.exists(), "cockpit cache should be cleared")

    def test_trigger_among_several_names_still_runs_the_patcher(self):
        result = self._run(f"/usr/share/something-else {PLUGIN_DIR}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._call_count(), 1)

    def test_unrelated_trigger_does_nothing(self):
        result = self._run("/usr/share/something-else")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._call_count(), 0)
        self.assertTrue(self.cache.exists())

    def test_missing_plugin_directory_skips_without_failing(self):
        shutil.rmtree(self.plugin)
        result = self._run(PLUGIN_DIR)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._call_count(), 0)

    def test_failing_patcher_never_fails_the_transaction(self):
        self._write_patcher(rc=1)
        result = self._run(PLUGIN_DIR)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._call_count(), 1)


@unittest.skipUnless(
    shutil.which("dpkg") and shutil.which("dpkg-deb"), "dpkg not installed"
)
class DpkgSandboxTestCase(unittest.TestCase):
    """Prove dpkg fires the declared trigger on a standalone plugin upgrade.

    Uses throwaway packages in an unprivileged dpkg root. The fake overlay
    carries the real triggers file and a postinst that only logs its
    arguments, so nothing on the host is touched.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = Path(self.tmp.name)
        self.root = self.work / "root"
        admin = self.root / "var/lib/dpkg"
        for sub in ("info", "updates", "triggers"):
            (admin / sub).mkdir(parents=True)
        (admin / "status").touch()
        (admin / "available").touch()

    def tearDown(self):
        self.tmp.cleanup()

    def _build(self, name, version, plugin_text=None, overlay=False):
        tree = self.work / f"{name}-{version}"
        (tree / "DEBIAN").mkdir(parents=True)
        (tree / "DEBIAN/control").write_text(
            f"Package: {name}\nVersion: {version}\nArchitecture: all\n"
            "Maintainer: Test <test@example.com>\nDescription: test\n",
            encoding="utf-8",
        )
        if plugin_text is not None:
            plugin = tree / PLUGIN_DIR.lstrip("/")
            plugin.mkdir(parents=True)
            (plugin / "index.html").write_text(plugin_text, encoding="utf-8")
        if overlay:
            shutil.copy(TRIGGERS, tree / "DEBIAN/triggers")
            postinst = tree / "DEBIAN/postinst"
            postinst.write_text(
                '#!/bin/sh\necho "$@" >> "$DPKG_ROOT/postinst.log"\n',
                encoding="utf-8",
            )
            postinst.chmod(0o755)
        deb = self.work / f"{name}_{version}_all.deb"
        subprocess.run(
            ["dpkg-deb", "--root-owner-group", "-b", str(tree), str(deb)],
            check=True, capture_output=True, timeout=60,
        )
        return deb

    def _dpkg(self, *args):
        cmd = [
            "dpkg", "--force-not-root", "--force-script-chrootless",
            f"--root={self.root}", "--log=/dev/null", *args,
        ]
        env = dict(os.environ, PATH=os.environ.get("PATH", "/usr/bin:/bin"))
        return subprocess.run(cmd, text=True, capture_output=True, timeout=120, env=env)

    def test_standalone_plugin_upgrade_calls_postinst_triggered(self):
        plugin_v1 = self._build("cockpit-aryaos", "1", plugin_text="v1\n")
        plugin_v2 = self._build("cockpit-aryaos", "2", plugin_text="v2\n")
        overlay = self._build("aryaos-overlay", "1", overlay=True)

        first = self._dpkg("-i", str(plugin_v1), str(overlay))
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        log = self.root / "postinst.log"
        before = log.read_text(encoding="utf-8").splitlines()

        upgrade = self._dpkg("-i", str(plugin_v2))
        self.assertEqual(upgrade.returncode, 0, upgrade.stdout + upgrade.stderr)
        after = log.read_text(encoding="utf-8").splitlines()

        self.assertEqual(after[len(before):], [f"triggered {PLUGIN_DIR}"])


if __name__ == "__main__":
    unittest.main()
