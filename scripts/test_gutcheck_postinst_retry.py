"""Rootless replay of the shipped postinst handoff under interruption/failure."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

POSTINST = Path(__file__).resolve().parents[1] / "packaging/aryaos-overlay/postinst"


class CutoverReplay(unittest.TestCase):
    def replay(self, failure, inventory=True, prior_enabled="enabled"):
        src = POSTINST.read_text()
        start = src.index("      if [ -x /usr/local/sbin/aryaos-gutcheck-migrate ]")
        end = src.index("\n    fi", start)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "snapshot"
            snapshot.mkdir()
            migrate = root / "migrate"
            migrate.write_text("#!/bin/sh\nprintf 'migrated\\n' >> \"$FIXTURE/log\"\nsed -i 's/^POSITION_ENABLED=.*/POSITION_ENABLED=1/' \"$FIXTURE/candidate\"\n")
            migrate.chmod(0o700)
            site = root / "site"
            site.write_text((inventory if isinstance(inventory, str) else 'AOS_SERVICES="cotbridge lincot"\n') if inventory else 'OTHER=keep\n')
            legacy = root / "legacy"
            legacy.write_text("ENABLED=1\n")
            candidate = root / "candidate"
            candidate.write_text("POSITION_ENABLED=1\n")
            (root / "enabled").write_text(prior_enabled + "\n")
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
sleep() { :; }
systemctl() {
  printf '%s\\n' "$*" >> "$FIXTURE/log"
  case "$*" in
    'is-enabled lincot.service') printf '%s\\n' "$PRIOR_ENABLED";;
    'is-active lincot.service') printf 'active\\n';;
    'daemon-reload') if [ "$FAILURE" = interrupt ] && [ ! -e "$FIXTURE/interrupted" ]; then touch "$FIXTURE/interrupted"; exit 97; fi ;;
    'start gutcheck.service') if [ "$FAILURE" = activation ]; then printf 'inactive\\n' > "$FIXTURE/publisher"; return 1; fi; printf 'gutcheck\\n' > "$FIXTURE/publisher"; if [ "$FAILURE" != no_position ]; then printf '{"wall_t":%s,"health":{"state":"ok"},"counters":{"local_queued":1}}\\n' "$(date +%s.%N)" > "$FIXTURE/status.json"; fi ;;
    'stop gutcheck.service') printf 'inactive\\n' > "$FIXTURE/publisher" ;;
    'enable gutcheck.service') printf 'gutcheck\\n' > "$FIXTURE/enabled" ;;
    'disable gutcheck.service') printf 'none\\n' > "$FIXTURE/enabled" ;;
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
            env = dict(os.environ, FIXTURE=tmp, FAILURE=failure, PRIOR_ENABLED=prior_enabled)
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
            elif failure in ("activation", "no_position"):
                self.assertNotEqual(first.returncode, 0)
                self.assertEqual((root / "publisher").read_text().strip(), "lincot")
                self.assertEqual((root / "enabled").read_text().strip(), prior_enabled)
                self.assertFalse((snapshot / "complete").exists())
                self.assertEqual(site.read_text(), 'AOS_SERVICES="cotbridge lincot"\n')
            elif failure == "interrupt":
                self.assertEqual(first.returncode, 97, first.stderr)
                self.assertNotIn("start gutcheck.service", (root / "log").read_text())
                second = invoke()
                self.assertEqual(second.returncode, 0, second.stderr)
                log = (root / "log").read_text()
                self.assertIn("start gutcheck.service", log)
                self.assertIn("mask lincot.service", log)
                self.assertEqual(log.count("migrated"), 1)
                self.assertIn("gutcheck", site.read_text())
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
    'start lincot.service') printf 'lincot\\n' > "$FIXTURE/publisher" ;;
  esac
}
'''
            result = subprocess.run(["sh", "-c", manager + script],
                                    env=dict(os.environ, FIXTURE=tmp), text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / "enabled").read_text().strip(), "enabled-runtime")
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

    def test_missing_inventory_stays_unchanged_on_failed_mask_then_recovers(self):
        self.replay("mask", inventory=False)

    def test_failed_lincot_stop_refuses_inventory_change_then_retries(self):
        self.replay("stop")

    def test_failed_lincot_mask_refuses_inventory_change_then_retries(self):
        self.replay("mask")


if __name__ == "__main__":
    unittest.main()
