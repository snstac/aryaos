"""Rootless replay of the shipped postinst handoff under interruption/failure."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

POSTINST = Path(__file__).resolve().parents[1] / "packaging/aryaos-overlay/postinst"


class CutoverReplay(unittest.TestCase):
    def replay(self, failure, inventory=True, prior_enabled="enabled", prior_active="active"):
        src = POSTINST.read_text()
        start = src.index("      if [ -x /usr/local/sbin/aryaos-gutcheck-migrate ]")
        end = src.index("\n    fi", start)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "snapshot"
            snapshot.mkdir()
            if failure in ("invalid_snapshot", "unterminated_third"):
                (snapshot / "prior-systemd").write_bytes(
                    b"enabled-runtime\nactive\npartial" if failure == "unterminated_third" else b"")
            migrate = root / "migrate"
            migrate.write_text("#!/bin/sh\nprintf 'migrated\\n' >> \"$FIXTURE/log\"\nsed -i 's/^POSITION_ENABLED=.*/POSITION_ENABLED=1/' \"$FIXTURE/candidate\"\n")
            migrate.chmod(0o700)
            site = root / "site"
            site.write_text((inventory if isinstance(inventory, str) else 'AOS_SERVICES="cotbridge lincot"\n') if inventory else 'OTHER=keep\n')
            original_bytes = site.read_bytes()
            legacy = root / "legacy"
            legacy.write_text("ENABLED=1\n")
            candidate = root / "candidate"
            candidate.write_text("POSITION_ENABLED=1\n")
            (root / "enabled").write_text(prior_enabled + "\n")
            if failure == "enable_obstructed":
                unit_dir = root / "usr/lib/systemd/system"
                unit_dir.mkdir(parents=True)
                (unit_dir / "gutcheck.service").write_text(
                    "[Unit]\nDescription=Fixture\n[Service]\nExecStart=/bin/true\n"
                    "[Install]\nWantedBy=multi-user.target\n")
                wants = root / "etc/systemd/system/multi-user.target.wants"
                wants.mkdir(parents=True)
                (wants / "gutcheck.service").write_text("obstruction\n")
            branch = src[start:end]
            for old, new in (
                ("/var/lib/aryaos/gutcheck-migration", str(snapshot)),
                ("/usr/local/sbin/aryaos-gutcheck-migrate", str(migrate)),
                ("/usr/local/sbin/aryaos-gutcheck-rollback", str(root / "rollback")),
                ("/etc/default/lincot", str(legacy)),
                ("/etc/default/gutcheck", str(candidate)),
                ("/run/systemd/system", str(snapshot)),
                ("/run/gutcheck/status.json", str(root / "status.json")),
            ):
                branch = branch.replace(old, new)
            self.assertNotIn("/etc/default/", branch)
            self.assertNotIn("/usr/local/sbin/", branch)
            manager = '''
set -e
printf() {
  if [ "$FAILURE" = interrupt_snapshot_write ] && [ "$1" = '%s\\n%s\\n' ]; then
    kill -KILL "$$"
  fi
  command printf "$@"
}
sleep() { :; }
touch() {
  case "$FAILURE:$1" in
    marker_cleanup:"$FIXTURE/snapshot/complete") command touch "$1"; return 29 ;;
    marker:"$FIXTURE/snapshot/complete"|marker_restore:"$FIXTURE/snapshot/complete") return 29 ;;
  esac
  command touch "$@"
}
chmod() {
  command chmod "$@"
}
rm() {
  if [ "$FAILURE" = marker_cleanup ] && [ "$1" = -f ] && [ "$2" = "$FIXTURE/snapshot/complete" ]; then return 31; fi
  command rm "$@"
}
mv() {
  if [ "$FAILURE" = marker_restore ] && [ "$1" = -f ] && [ "$3" = "$FIXTURE/site" ]; then return 32; fi
  command mv "$@" || return
  if [ "$FAILURE" = interrupt_policy ] && [ "${3:-}" = "$FIXTURE/snapshot/prior-systemd" ] && [ ! -e "$FIXTURE/interrupted" ]; then
    command touch "$FIXTURE/interrupted"
    exit 97
  fi
}
grep() {
  if [ "$FAILURE" = interrupt_inventory ] && [ "$1" = '^AOS_SERVICES=' ]; then
    kill -KILL "$$"
  fi
  command grep "$@"
}
python3() {
  if [ "$FAILURE" = inventory_write ] && [ "${2:-}" = "$FIXTURE/site" ]; then return 27; fi
  command python3 "$@"
}
systemctl() {
  printf '%s\\n' "$*" >> "$FIXTURE/log"
  case "$*" in
    'is-enabled lincot.service') printf '%s\\n' "$PRIOR_ENABLED";;
    'is-active lincot.service') if [ "$FAILURE" = transient ]; then printf 'activating\\n'; else printf '%s\\n' "$PRIOR_ACTIVE"; fi;;
    'daemon-reload') if [ "$FAILURE" = interrupt ] && [ ! -e "$FIXTURE/interrupted" ]; then touch "$FIXTURE/interrupted"; exit 97; fi ;;
    'start gutcheck.service') if [ "$FAILURE" = activation ]; then printf 'inactive\\n' > "$FIXTURE/publisher"; return 1; fi; printf 'gutcheck\\n' > "$FIXTURE/publisher"; if [ "$FAILURE" != no_position ]; then printf '{"wall_t":%s,"health":{"state":"ok"},"counters":{"local_queued":1}}\\n' "$(date +%s.%N)" > "$FIXTURE/status.json"; fi ;;
    'stop gutcheck.service') printf 'inactive\\n' > "$FIXTURE/publisher" ;;
    'enable gutcheck.service') if [ "$FAILURE" = enable_no_link ]; then return 0; fi; if [ "$FAILURE" = enable_obstructed ] || [ "$FAILURE" = enable_recovered ]; then command systemctl --root="$FIXTURE" enable gutcheck.service; return; fi; printf 'gutcheck\\n' > "$FIXTURE/enabled" ;;
    'is-enabled gutcheck.service') if [ "$FAILURE" = enable_no_link ]; then printf 'disabled\\n'; return 1; fi; if [ "$FAILURE" = enable_obstructed ] || [ "$FAILURE" = enable_recovered ]; then command systemctl --root="$FIXTURE" is-enabled gutcheck.service; return; fi; printf 'enabled\\n' ;;
    'disable gutcheck.service') printf 'none\\n' > "$FIXTURE/enabled" ;;
    'disable --runtime gutcheck.service') rm -f "$FIXTURE/gutcheck-runtime" ;;
    'disable --now lincot.service') if [ "$FAILURE" = stop ]; then return 1; fi; printf 'gutcheck\\n' > "$FIXTURE/enabled" ;;
    'enable lincot.service') printf 'enabled\\n' > "$FIXTURE/enabled" ;;
    'enable --runtime lincot.service') printf 'enabled-runtime\\n' > "$FIXTURE/enabled" ;;
    'disable lincot.service') printf 'disabled\\n' > "$FIXTURE/enabled" ;;
    'mask lincot.service') if [ "$FAILURE" = mask ]; then return 1; fi; printf 'masked\\n' > "$FIXTURE/enabled" ;;
    'mask --runtime lincot.service') printf 'masked-runtime\\n' > "$FIXTURE/enabled" ;;
    'unmask lincot.service') : ;;
    'start lincot.service') printf 'lincot\\n' > "$FIXTURE/publisher" ;;
    'is-active gutcheck.service') if [ -e "$FIXTURE/publisher" ] && [ "$(cat "$FIXTURE/publisher")" = gutcheck ]; then printf 'active\\n'; else printf 'inactive\\n'; return 3; fi ;;
  esac
}
aryaos_config="$FIXTURE/site"
new_aos_services='AOS_SERVICES="cotbridge gutcheck"'
'''
            env = dict(os.environ, FIXTURE=tmp, FAILURE=failure, PRIOR_ENABLED=prior_enabled,
                       PRIOR_ACTIVE=prior_active)
            if failure in ("activation", "no_position", "inventory_write"):
                (root / "gutcheck-runtime").touch()
            def invoke():
                return subprocess.run(["sh", "-c", manager + branch], env=env,
                                      text=True, capture_output=True)
            if failure == "rollback":
                (snapshot / "prior-systemd").write_text("enabled\nactive\n")
                (snapshot / "complete").touch()
                candidate.write_text("POSITION_ENABLED=0\n")
                (root / "log").write_text("manual rollback\n")
                rollback = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
                checkpoint_clear = next(line for line in rollback.splitlines()
                                        if line.startswith('rm -f "$snapshot/complete"'))
                cleared = subprocess.run(["sh", "-c", 'snapshot="$FIXTURE/snapshot"\n' + checkpoint_clear],
                                         env=env, capture_output=True, text=True)
                self.assertEqual(cleared.returncode, 0, cleared.stderr)
                self.assertFalse((snapshot / "prior-systemd").exists())
            first = invoke()
            if failure in ("invalid_snapshot", "unterminated_third"):
                self.assertNotEqual(first.returncode, 0)
                self.assertIn("Invalid saved LINCOT", first.stderr)
                self.assertFalse((root / "log").exists(), "no migration or systemctl before validation")
                self.assertFalse((snapshot / "complete").exists())
                self.assertEqual(site.read_bytes(), original_bytes)
                self.assertIn("POSITION_ENABLED=1", candidate.read_text())
                return
            if failure == "transient":
                self.assertNotEqual(first.returncode, 0)
                self.assertFalse((snapshot / "prior-systemd").exists(), "transient state must not persist")
                env["FAILURE"] = "none"
                second = invoke()
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertEqual((snapshot / "prior-systemd").read_text(), "enabled-runtime\nactive\n")
                return
            if failure == "interrupt_inventory":
                self.assertEqual(first.returncode, -9)
                self.assertEqual((root / "site.gutcheck-pending").read_bytes(), original_bytes)
                env["FAILURE"] = "none"
                second = invoke()
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertEqual((snapshot / "prior-aos-services").read_bytes(), b'AOS_SERVICES="cotbridge lincot"\n')
                rollback = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
                for old, new in (("/var/lib/aryaos/gutcheck-migration", str(snapshot)),
                                 ("/etc/aryaos/aryaos-config.txt", str(site)),
                                 ("/etc/default/lincot", str(legacy)),
                                 ("/etc/default/gutcheck", str(candidate))):
                    rollback = rollback.replace(old, new)
                (snapshot / "prior-lincot").write_text("ENABLED=1\n")
                rollback_result = subprocess.run(
                    ["sh", "-c", manager + 'id() { printf "0\\n"; }\ninstall() { :; }\n' + rollback],
                    env=env, text=True, capture_output=True)
                self.assertEqual(rollback_result.returncode, 0, rollback_result.stderr)
                self.assertIn(b'AOS_SERVICES="cotbridge lincot"', site.read_bytes())
                return
            if failure == "interrupt_snapshot_write":
                self.assertEqual(first.returncode, -9, first.stderr)
                self.assertEqual(site.read_bytes(), original_bytes)
                self.assertFalse((snapshot / "complete").exists())
                checkpoint = snapshot / "prior-systemd"
                self.assertFalse(checkpoint.exists(), "a torn checkpoint must never be published")
                env["FAILURE"] = "none"
                retry = invoke()
                self.assertEqual(retry.returncode, 0, retry.stderr)
                self.assertEqual(checkpoint.read_text(), "enabled-runtime\nactive\n")
                self.assertEqual(checkpoint.stat().st_mode & 0o777, 0o600)
                self.assertIn("POSITION_ENABLED=1", candidate.read_text())
                self.assertTrue((snapshot / "complete").exists())
                self.assertIn("mask lincot.service", (root / "log").read_text())
                return
            if failure == "enable_obstructed":
                link = root / "etc/systemd/system/multi-user.target.wants/gutcheck.service"
                self.assertNotEqual(first.returncode, 0, "failed persistent enable must refuse cutover")
                self.assertFalse((snapshot / "complete").exists())
                self.assertNotIn("mask lincot.service", (root / "log").read_text().splitlines())
                self.assertEqual(site.read_bytes(), original_bytes)
                self.assertEqual((root / "publisher").read_text().strip(), "lincot")
                link.unlink()
                env["FAILURE"] = "enable_recovered"
                second = invoke()
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertTrue(link.is_symlink(), "retry must establish boot enablement")
                self.assertTrue((snapshot / "complete").exists())
                return
            if failure in ("marker_cleanup", "marker_restore"):
                self.assertNotEqual(first.returncode, 0)
                self.assertEqual((root / "publisher").read_text().strip(), "lincot")
                self.assertEqual((root / "enabled").read_text().strip(), prior_enabled)
                self.assertFalse((root / "gutcheck-runtime").exists())
                pending = root / "site.gutcheck-pending"
                if failure == "marker_restore":
                    self.assertTrue(pending.exists(), "original preimage must remain discoverable")
                    self.assertEqual(pending.read_bytes(), original_bytes)
                else:
                    self.assertEqual(site.read_bytes(), original_bytes)
                    self.assertTrue((snapshot / "complete").exists())
                    self.assertEqual(pending.read_bytes(), original_bytes)
                env["FAILURE"] = "marker"
                retry = invoke()
                self.assertNotEqual(retry.returncode, 0)
                self.assertEqual(site.read_bytes(), original_bytes)
                self.assertFalse(pending.exists())
                env["FAILURE"] = "none"
                self.assertEqual(invoke().returncode, 0)
                self.assertTrue((snapshot / "complete").exists())
                self.assertFalse(pending.exists())
                return
            self.assertEqual(list(root.glob('site.gutcheck-prior.*')), [], 'temporary inventory must be removed')
            if failure == "rollback":
                self.assertEqual(first.returncode, 0, first.stderr)
                self.assertIn("migrated", (root / "log").read_text())
                self.assertIn("POSITION_ENABLED=1", candidate.read_text())
                self.assertTrue((snapshot / "complete").exists())
            elif failure == "none":
                self.assertEqual(first.returncode, 0, first.stderr)
                self.assertEqual(site.read_text(), 'AOS_SERVICES="cotbridge gutcheck adsbcot"\n')
                self.assertEqual((snapshot / "prior-aos-services").read_text(), inventory)
                self.assertTrue((snapshot / "complete").exists())
            elif failure in ("activation", "no_position", "inventory_write", "marker"):
                self.assertNotEqual(first.returncode, 0)
                self.assertEqual((root / "publisher").read_text().strip(), "lincot")
                self.assertEqual((root / "enabled").read_text().strip(), prior_enabled)
                self.assertFalse((root / "gutcheck-runtime").exists(), "rollback must clear runtime GutCheck enablement")
                self.assertFalse((snapshot / "complete").exists())
                self.assertEqual(site.read_text(), inventory if isinstance(inventory, str) else
                                 ('OTHER=keep\n' if inventory is False else 'AOS_SERVICES="cotbridge lincot"\n'))
                if failure in ("inventory_write", "marker"):
                    env["FAILURE"] = "none"
                    second = invoke()
                    self.assertEqual(second.returncode, 0, second.stderr)
                    self.assertEqual(site.read_text(),
                                     'OTHER=keep\n\nAOS_SERVICES="cotbridge gutcheck"\n' if inventory is False
                                     else 'AOS_SERVICES="cotbridge gutcheck"\n')
                    self.assertTrue((snapshot / "complete").exists())
            elif failure in ("interrupt", "interrupt_policy"):
                self.assertEqual(first.returncode, 97, first.stderr)
                self.assertNotIn("start gutcheck.service", (root / "log").read_text())
                second = invoke()
                self.assertEqual(second.returncode, 0, second.stderr)
                log = (root / "log").read_text()
                self.assertIn("start gutcheck.service", log)
                self.assertIn("mask lincot.service", log)
                self.assertEqual(log.count("migrated"), 1)
                self.assertIn("gutcheck", site.read_text())
                if failure == "interrupt_policy":
                    self.assertIn("POSITION_ENABLED=0", candidate.read_text())
                third = invoke()
                self.assertEqual(third.returncode, 0, third.stderr)
                self.assertEqual(log, (root / "log").read_text())
            else:
                self.assertNotEqual(first.returncode, 0)
                self.assertIn("LINCOT", first.stderr)
                self.assertEqual(site.read_text(),
                                 'AOS_SERVICES="cotbridge lincot"\n' if inventory else 'OTHER=keep\n')
                self.assertIn("stop gutcheck.service", (root / "log").read_text())
                env["FAILURE"] = "none"
                second = invoke()
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertIn("gutcheck", site.read_text())

    def test_rollback_restores_inventory_presence_and_absence(self):
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        for original in (None, 'AOS_SERVICES="cotbridge lincot"',
                         'AOS_SERVICES="cotbridge gpscot lincot gutcheck adsbcot"'):
            rollback = source
            with self.subTest(original=original), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                snapshot = root / 'snapshot'
                snapshot.mkdir()
                (snapshot / 'prior-systemd').write_text('enabled\nactive\n')
                (snapshot / 'prior-lincot').write_text('test\n')
                (snapshot / 'complete').touch()
                saved = snapshot / 'prior-aos-services'
                saved.write_text((original + '\n') if original is not None else '')
                site = root / 'site'
                site.write_text('OTHER=keep\nAOS_SERVICES="cotbridge gutcheck"\n')
                for old, new in (
                    ('/var/lib/aryaos/gutcheck-migration', str(snapshot)),
                    ('/etc/aryaos/aryaos-config.txt', str(site)),
                    ('/etc/default/lincot', str(root / 'legacy')),
                    ('/etc/default/gutcheck', str(root / 'candidate')),
                ):
                    rollback = rollback.replace(old, new)
                manager = 'id() { printf "0\\n"; }\nsystemctl() { :; }\ninstall() { :; }\n'
                result = subprocess.run(['sh', '-c', manager + rollback],
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(site.read_text(), 'OTHER=keep\n' +
                                 (original + '\n' if original is not None else ''))
                self.assertFalse((snapshot / 'complete').exists())

    def test_manual_rollback_restores_assignment_after_unterminated_comment(self):
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "snapshot"
            snapshot.mkdir()
            (snapshot / "prior-systemd").write_text("enabled\nactive\n")
            (snapshot / "prior-lincot").write_text("test\n")
            (snapshot / "complete").touch()
            saved = b'AOS_SERVICES="cotbridge lincot"'
            (snapshot / "prior-aos-services").write_bytes(saved + b"\n")
            site = root / "site"
            site.write_bytes(b'OTHER=keep\nAOS_SERVICES="cotbridge gutcheck"\n# no final newline')
            for old, new in (("/var/lib/aryaos/gutcheck-migration", str(snapshot)),
                             ("/etc/aryaos/aryaos-config.txt", str(site)),
                             ("/etc/default/lincot", str(root / "legacy")),
                             ("/etc/default/gutcheck", str(root / "candidate"))):
                source = source.replace(old, new)
            manager = 'id() { printf "0\\n"; }\nsystemctl() { :; }\ninstall() { :; }\n'
            result = subprocess.run(['sh', '-c', manager + source], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([row for row in site.read_bytes().splitlines()
                              if row.startswith(b'AOS_SERVICES=')], [saved])
            self.assertFalse((snapshot / "complete").exists())

    def test_failed_rollback_preserves_candidate_boot_policy(self):
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        for enabled in (False, True):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                snapshot = root / "snapshot"
                snapshot.mkdir()
                (snapshot / "prior-systemd").write_text("disabled\nactive\n")
                (snapshot / "prior-lincot").write_text("test\n")
                (snapshot / "complete").touch()
                unit = root / "usr/lib/systemd/system/gutcheck.service"
                unit.parent.mkdir(parents=True)
                unit.write_text("[Unit]\nDescription=Fixture\n[Service]\nExecStart=/bin/true\n"
                                "[Install]\nWantedBy=multi-user.target\n")
                link = root / "etc/systemd/system/multi-user.target.wants/gutcheck.service"
                if enabled:
                    initial = subprocess.run(["systemctl", f"--root={tmp}", "enable", "gutcheck.service"],
                                             capture_output=True, text=True)
                    self.assertEqual(initial.returncode, 0, initial.stderr)
                (root / "publisher").write_text("gutcheck\n")
                script = source
                for old, new in (("/var/lib/aryaos/gutcheck-migration", str(snapshot)),
                                 ("/etc/aryaos/aryaos-config.txt", str(root / "site")),
                                 ("/etc/default/lincot", str(root / "legacy")),
                                 ("/etc/default/gutcheck", str(root / "candidate"))):
                    script = script.replace(old, new)
                manager = '''id() { printf '0\\n'; }
install() { :; }
systemctl() {
  case "$*" in
    'is-enabled gutcheck.service'|'is-enabled --quiet gutcheck.service')
      command systemctl --root="$FIXTURE" is-enabled gutcheck.service 2>/dev/null ;;
    'enable gutcheck.service'|'disable gutcheck.service'|'disable --runtime gutcheck.service')
      command systemctl --root="$FIXTURE" "$@" ;;
    'stop gutcheck.service') printf 'none\\n' > "$FIXTURE/publisher" ;;
    'start lincot.service') return 88 ;;
    'is-active --quiet lincot.service') return 1 ;;
    'start gutcheck.service') printf 'gutcheck\\n' > "$FIXTURE/publisher" ;;
    'is-active --quiet gutcheck.service') [ "$(cat "$FIXTURE/publisher")" = gutcheck ] ;;
  esac
}
'''
                result = subprocess.run(['sh', '-c', manager + script],
                                        env=dict(os.environ, FIXTURE=tmp), capture_output=True, text=True)
                self.assertEqual(result.returncode, 88, result.stderr)
                self.assertEqual((root / "publisher").read_text().strip(), "gutcheck")
                self.assertEqual(link.is_symlink(), enabled)
                self.assertTrue((snapshot / "complete").exists())

    def test_atomic_inventory_replace_failure_keeps_original_bytes(self):
        source = POSTINST.read_text()
        start = source.index("import os\nfrom pathlib import Path", source.index('if ! python3 - "$aryaos_config"'))
        end = source.index("\nPY", start)
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "site"
            original = b'OTHER=keep\nAOS_SERVICES="cotbridge lincot gutcheck"\n'
            site.write_bytes(original)
            with mock.patch("sys.argv", ["-", str(site), 'AOS_SERVICES="cotbridge gutcheck"']), \
                 mock.patch("os.replace", side_effect=OSError("injected rename failure")):
                with self.assertRaisesRegex(OSError, "injected rename failure"):
                    exec(source[start:end], {})
            self.assertEqual(site.read_bytes(), original)
            self.assertEqual(list(Path(tmp).iterdir()), [site])

    def test_manual_rollback_clears_real_runtime_gutcheck_link(self):
        # File operations use the actual manager against an isolated root.
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        snippet = source[source.index("systemctl stop gutcheck.service"):source.index('install -m 0644 -o root -g root "$snapshot/prior-lincot"')]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            unit_dir = root / "usr/lib/systemd/system"
            unit_dir.mkdir(parents=True)
            (unit_dir / "gutcheck.service").write_text("[Unit]\nDescription=Fixture\n[Service]\nExecStart=/bin/true\n[Install]\nWantedBy=multi-user.target\n")
            def manager(*args):
                return subprocess.run(["systemctl", "--root=" + tmp, *args], capture_output=True, text=True)
            enabled = manager("enable", "--runtime", "gutcheck.service")
            self.assertEqual(enabled.returncode, 0, enabled.stderr)
            self.assertTrue((root / "run/systemd/system/multi-user.target.wants/gutcheck.service").is_symlink())
            wrapper = 'systemctl() { if [ "$1" = stop ]; then return 0; fi; command systemctl --root="$FIXTURE" "$@"; }\n'
            result = subprocess.run(["sh", "-c", wrapper + snippet], env=dict(os.environ, FIXTURE=tmp), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((root / "run/systemd/system/multi-user.target.wants/gutcheck.service").exists())

    def test_inventory_write_failure_restores_lincot_and_can_retry(self):
        self.replay("inventory_write", inventory='AOS_SERVICES="cotbridge lincot gutcheck"\n', prior_enabled="enabled-runtime")

    def test_marker_failure_restores_original_inventory_and_retries(self):
        for inventory in ('AOS_SERVICES="cotbridge lincot gutcheck"\n', False):
            with self.subTest(inventory=inventory):
                self.replay("marker", inventory=inventory, prior_enabled="enabled-runtime")

    def test_marker_cleanup_failure_still_restores_publisher_and_inventory(self):
        for inventory in ('AOS_SERVICES="cotbridge lincot gutcheck"\n', False):
            with self.subTest(inventory=inventory):
                self.replay("marker_cleanup", inventory=inventory, prior_enabled="enabled-runtime")

    def test_failed_restore_rename_preserves_preimage_across_retry(self):
        for inventory in ('AOS_SERVICES="cotbridge lincot gutcheck"\n', False):
            with self.subTest(inventory=inventory):
                self.replay("marker_restore", inventory=inventory, prior_enabled="enabled-runtime")

    def test_failed_start_retires_runtime_gutcheck_enablement(self):
        self.replay("activation", prior_enabled="enabled-runtime")

    def test_mixed_inventory_cutover_has_one_effective_publisher_and_preserves_snapshot(self):
        self.replay("none", inventory='AOS_SERVICES="cotbridge lincot gutcheck adsbcot"\n')

    def test_runtime_only_enablement_survives_failed_start_and_stale_position(self):
        for failure in ("activation", "no_position"):
            for prior in ("enabled-runtime", "masked-runtime"):
                with self.subTest(failure=failure, prior=prior):
                    self.replay(failure, prior_enabled=prior)

    def test_runtime_only_enablement_survives_manual_rollback(self):
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "snapshot"
            snapshot.mkdir()
            (snapshot / "prior-systemd").write_text("enabled-runtime\nactive\n")
            (snapshot / "prior-lincot").write_text("ENABLED=1\n")
            (snapshot / "complete").touch()
            (root / "gutcheck-runtime").touch()
            site = root / "site"
            site.write_text('AOS_SERVICES="cotbridge gutcheck"\n')
            (snapshot / "prior-aos-services").write_text('AOS_SERVICES="cotbridge lincot"\n')
            script = source
            for old, new in (("/var/lib/aryaos/gutcheck-migration", str(snapshot)),
                             ("/etc/aryaos/aryaos-config.txt", str(site)),
                             ("/etc/default/lincot", str(root / "legacy")),
                             ("/etc/default/gutcheck", str(root / "candidate"))):
                script = script.replace(old, new)
            manager = '''id() { printf '0\\n'; }
install() { :; }
systemctl() {
  printf '%s\\n' "$*" >> "$FIXTURE/manager-log"
  case "$*" in
    'enable lincot.service') printf 'enabled\\n' > "$FIXTURE/enabled" ;;
    'enable --runtime lincot.service') printf 'enabled-runtime\\n' > "$FIXTURE/enabled" ;;
    'disable --runtime gutcheck.service') rm -f "$FIXTURE/gutcheck-runtime" ;;
    'start lincot.service') printf 'lincot\\n' > "$FIXTURE/publisher" ;;
  esac
}
'''
            result = subprocess.run(["sh", "-c", manager + script],
                                    env=dict(os.environ, FIXTURE=tmp), text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / "enabled").read_text().strip(), "enabled-runtime")
            self.assertFalse((root / "gutcheck-runtime").exists())
            self.assertEqual((root / "publisher").read_text().strip(), "lincot")
            self.assertEqual(site.read_text(), 'AOS_SERVICES="cotbridge lincot"\n')
            self.assertFalse((snapshot / "complete").exists())

    def test_activation_failure_restores_the_prior_publisher(self):
        self.replay("activation")

    def test_active_process_without_position_readiness_restores_lincot(self):
        self.replay("no_position")

    def test_configure_after_manual_rollback_remigrates_position(self):
        self.replay("rollback")

    def test_interrupted_configure_retries_without_re_migrating(self):
        self.replay("interrupt")

    def test_failed_persistent_enable_refuses_cutover_and_retry_repairs_link(self):
        self.replay("enable_obstructed")

    def test_enable_success_without_persistent_state_refuses_cutover(self):
        self.replay("enable_no_link")

    def test_interrupted_policy_preparation_keeps_stopped_publisher_off(self):
        self.replay("interrupt_policy", prior_enabled="enabled-runtime", prior_active="inactive")

    def test_missing_inventory_stays_unchanged_on_failed_mask_then_recovers(self):
        self.replay("mask", inventory=False)

    def test_failed_lincot_stop_refuses_inventory_change_then_retries(self):
        self.replay("stop")

    def test_interrupted_first_checkpoint_write_retries_with_original_active_policy(self):
        self.replay("interrupt_snapshot_write", prior_enabled="enabled-runtime")

    def test_invalid_checkpoint_refuses_manual_rollback_before_stopping_candidate(self):
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "snapshot"
            snapshot.mkdir()
            (snapshot / "prior-systemd").write_bytes(b"")
            (snapshot / "prior-lincot").write_text("ENABLED=1\n")
            script = source.replace("/var/lib/aryaos/gutcheck-migration", str(snapshot))
            manager = 'id() { printf "0\\n"; }\nsystemctl() { printf "%s\\n" "$*" >> "$FIXTURE/calls"; }\n'
            result = subprocess.run(["sh", "-c", manager + script],
                                    env=dict(os.environ, FIXTURE=tmp), capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "calls").exists(), "invalid state cannot stop GutCheck")
            self.assertIn("Invalid saved LINCOT", result.stderr)

    def test_invalid_checkpoint_refuses_configure_before_service_mutation(self):
        # Reuse the real cutover branch, without any migration or systemctl calls.
        self.replay("invalid_snapshot", prior_enabled="enabled-runtime")

    def test_unterminated_third_line_refuses_configure(self):
        self.replay("unterminated_third", prior_enabled="enabled-runtime")

    def test_transient_activity_retries_from_stable_sample(self):
        self.replay("transient", prior_enabled="enabled-runtime")

    def test_interrupted_inventory_capture_preserves_explicit_line(self):
        self.replay("interrupt_inventory", prior_enabled="enabled-runtime")

    def test_unterminated_third_line_refuses_manual_rollback(self):
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "snapshot"
            snapshot.mkdir()
            (snapshot / "prior-systemd").write_bytes(b"enabled-runtime\nactive\npartial")
            (snapshot / "prior-lincot").write_text("ENABLED=1\n")
            script = source.replace("/var/lib/aryaos/gutcheck-migration", str(snapshot))
            manager = 'id() { printf "0\\n"; }\nsystemctl() { printf "%s\\n" "$*" >> "$FIXTURE/calls"; }\n'
            result = subprocess.run(["sh", "-c", manager + script],
                                    env=dict(os.environ, FIXTURE=tmp), capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((Path(tmp) / "calls").exists())

    def test_failed_legacy_start_recovers_candidate_publisher(self):
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "snapshot"
            snapshot.mkdir()
            (snapshot / "prior-systemd").write_text("enabled-runtime\nactive\n")
            (snapshot / "prior-lincot").write_text("ENABLED=1\n")
            (snapshot / "complete").touch()
            (root / "candidate").write_text("POSITION_ENABLED=1\n")
            (root / "publisher").write_text("gutcheck\n")
            for old, new in (("/var/lib/aryaos/gutcheck-migration", str(snapshot)),
                             ("/etc/default/lincot", str(root / "legacy")),
                             ("/etc/default/gutcheck", str(root / "candidate")),
                             ("/etc/aryaos/aryaos-config.txt", str(root / "site"))):
                source = source.replace(old, new)
            manager = '''id() { printf '0\\n'; }
install() { :; }
systemctl() {
  printf '%s\\n' "$*" >> "$FIXTURE/calls"
  case "$*" in
    'stop gutcheck.service') printf 'none\\n' > "$FIXTURE/publisher";;
    'start lincot.service') return 1;;
    'start gutcheck.service') printf 'gutcheck\\n' > "$FIXTURE/publisher";;
    'is-active --quiet gutcheck.service') [ "$(cat "$FIXTURE/publisher")" = gutcheck ];;
    'is-active --quiet lincot.service') return 1;;
  esac
}
'''
            result = subprocess.run(["sh", "-c", manager + source],
                                    env=dict(os.environ, FIXTURE=tmp), capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((root / "publisher").read_text().strip(), "gutcheck")
            self.assertTrue((snapshot / "complete").exists())

    def test_inactive_saved_publisher_refuses_manual_rollback_before_stop(self):
        source = (POSTINST.parents[2] / "shared_files/aryaos/aryaos-gutcheck-rollback").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "snapshot"
            snapshot.mkdir()
            (snapshot / "prior-systemd").write_text("enabled-runtime\ninactive\n")
            (snapshot / "prior-lincot").write_text("ENABLED=1\n")
            script = source.replace("/var/lib/aryaos/gutcheck-migration", str(snapshot))
            manager = 'id() { printf "0\\n"; }\nsystemctl() { printf "%s\\n" "$*" >> "$FIXTURE/calls"; }\n'
            result = subprocess.run(["sh", "-c", manager + script],
                                    env=dict(os.environ, FIXTURE=tmp), capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "calls").exists())
            self.assertIn("GutCheck left running", result.stderr)

    def test_failed_lincot_mask_refuses_inventory_change_then_retries(self):
        self.replay("mask")


if __name__ == "__main__":
    unittest.main()
