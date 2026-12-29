"""Offline release-gate fixtures with synthetic peers and loopback SSH."""
import getpass
import hashlib
import json
import os
import shlex
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
GATE = ROOT / 'tools/pqc-gate.sh'
WORKFLOW = ROOT / '.github/workflows/pi-gen.yml'


class PqcGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.pin = self.dir / 'known_hosts'
        self.pin.write_text('fixture ssh-ed25519 AAAA\n')
        self.artifact = self.dir / 'synthetic.img.xz'
        self.artifact.write_bytes(b'synthetic archive fixture')
        self.digest = hashlib.sha256(self.artifact.read_bytes()).hexdigest()
        self.build_id = 'v2026.12.14-abcdef01-test-dev'
        self.info = self.dir / 'image-info.json'
        self.info.write_text(json.dumps({'schema': 1, 'tag': self.build_id,
            'image_name': self.artifact.name, 'xz_sha256': self.digest,
            'xz_size': self.artifact.stat().st_size,
            'image_commit': 'abcdef0123456789abcdef0123456789abcdef01',
            'image_ref': 'main'}))
        self.flash = self.dir / 'flash-record.json'
        self.flash.write_text(json.dumps({'artifact_sha256': self.digest,
            'build_id': self.build_id, 'image_commit': 'abcdef0123456789abcdef0123456789abcdef01',
            'image_ref': 'main'}))
        self.key = self.dir / 'key'
        self.key.write_text('fixture\n')
        self.bin = self.dir / 'bin'
        self.bin.mkdir()
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
case " $* " in
  *' /usr/sbin/sshd -T '*) echo 'kexalgorithms mlkem768x25519-sha256,curve25519-sha256'; exit 0;;
esac
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
exit 0
''')
        self.make_leaf('ec', '-pkeyopt', 'ec_paramgen_curve:secp384r1')
        self.stub('openssl', '''#!/bin/sh
case "$1" in
s_client)
  if [ -n "$PQC_ACCEPT_OLD" ]; then
    case " $* " in
      *" -tls$PQC_ACCEPT_OLD "*)
        echo "Protocol: TLSv$(echo "$PQC_ACCEPT_OLD" | tr _ .)"
        echo 'Cipher : AES128-SHA'
        exit 0;;
    esac
  fi
  case " $* " in
    *' -tls1_2 '*|*' -tls1_1 '*|*' -tls1 '*) echo 'alert protocol version' >&2; exit 1;;
    *' -groups X25519MLKEM768 '*) echo 'Peer Temp Key: X25519MLKEM768' >&2;;
    *) echo "Negotiated TLS1.3 group: $PQC_DEFAULT_GROUP" >&2;;
  esac
  echo 'Protocol version: TLSv1.3' >&2
  cat "$PQC_TEST_CERT"
  ;;
x509) exec "$PQC_TEST_OPENSSL" "$@";;
*) exit 2;;
esac
''')

    def make_leaf(self, *key_args):
        subprocess.run(['openssl', 'req', '-new', '-x509', '-newkey', *key_args,
                        '-nodes', '-subj', '/CN=fixture', '-keyout', str(self.dir / 'tls.key'),
                        '-out', str(self.dir / 'tls.crt')], check=True, capture_output=True)

    def stub(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o755)

    def run_gate(self, *args, stdin=None, default_group='X25519MLKEM768', accept_old=''):
        env = {**os.environ, 'PATH': str(self.bin) + ':' + os.environ['PATH'],
               'PQC_DEFAULT_GROUP': default_group, 'PQC_ACCEPT_OLD': accept_old,
               'PQC_TEST_CERT': str(self.dir / 'tls.crt'), 'PQC_TEST_OPENSSL': shutil.which('openssl'),
               'PQC_TEST_PIN': str(self.pin), 'PQC_TEST_KEY': str(self.key)}
        return subprocess.run([str(GATE), '--host', 'fixture', '--user', 'pi',
                               '--known-hosts', str(self.pin), '--identity', str(self.key),
                               '--image-commit', 'abcdef0123456789abcdef0123456789abcdef01', '--image-ref', 'main',
                               '--artifact-sha256', self.digest, '--build-id', self.build_id,
                               '--artifact-file', str(self.artifact), '--image-info', str(self.info),
                               '--flash-record', str(self.flash),
                               '--probe-mode', 'exact-image', *args], env=env, text=True, input=stdin, check=False, capture_output=True, timeout=15)

    def test_pin_path_is_literal_and_only_explicit_key_used(self):
        self.pin.rename(self.dir / 'pin with spaces')
        self.pin = self.dir / 'pin with spaces'
        self.key.rename(self.dir / 'key with spaces')
        self.key = self.dir / 'key with spaces'
        self.stub('ssh', '''#!/bin/sh
case " $* " in
  *' -o UserKnownHostsFile='*) ;;
  *) exit 61;;
esac
for arg do
  case "$arg" in
    UserKnownHostsFile=*) file=${arg#*=}; test "$file" != "$PQC_TEST_PIN" || exit 62; test -f "$file" || exit 63; cmp -s "$file" "$PQC_TEST_PIN" || exit 64;;
    IdentityFile=*) file=${arg#*=}; test "$file" != "$PQC_TEST_KEY" || exit 66; test -f "$file" || exit 67
      /usr/bin/ssh -F /dev/null -o "$arg" -G fixture >/dev/null || exit 68;;
  esac
done
for option in PreferredAuthentications=publickey PasswordAuthentication=no KbdInteractiveAuthentication=no IdentityFile= CertificateFile=none; do
  case " $* " in *" $option"*) ;; *) echo "missing $option" >&2; exit 65;; esac
done
case " $* " in *' /usr/sbin/sshd -T '*) echo 'kexalgorithms mlkem768x25519-sha256,curve25519-sha256'; exit 0;; esac
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_sudo_input_survives_stamp_connection(self):
        self.stub('ssh', '''#!/bin/sh
case " $* " in
  *' /usr/sbin/sshd -T '*)
    IFS= read -r password || exit 70
    test "$password" = 'synthetic-sudo-line' || exit 71
    echo 'kexalgorithms mlkem768x25519-sha256,curve25519-sha256'; exit 0;;
esac
cat >/dev/null
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        result = self.run_gate(stdin='synthetic-sudo-line\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_running_server_proposal_rejects_stale_disk_policy(self):
        self.stub('ssh', '''#!/bin/sh
case " $* " in
  *' /usr/sbin/sshd -T '*) echo 'kexalgorithms mlkem768x25519-sha256,curve25519-sha256'; exit 0;;
esac
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: curve25519-sha256,mlkem768x25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        result = self.run_gate()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('RECEIPT PASS exact-image', result.stdout)

    def test_first_kex_not_later_rekey(self):
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: curve25519-sha256' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        result = self.run_gate()
        self.assertIn('FAIL ssh', result.stdout)
        self.assertNotIn('tls-hybrid', result.stdout)

    def test_effective_daemon_preference_rejected(self):
        self.stub('ssh', '''#!/bin/sh
case " $* " in *' /usr/sbin/sshd -T '*) echo 'kexalgorithms curve25519-sha256,mlkem768x25519-sha256'; exit 0;; esac
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        result = self.run_gate()
        self.assertIn('FAIL ssh-daemon', result.stdout)
        self.assertNotIn('tls-hybrid', result.stdout)

    def test_extra_stamp_line_rejected(self):
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main' 'extra field on line two'
''')
        self.assertIn('FAIL image', self.run_gate().stdout)

    def test_receipt_binds_candidate_and_temporary_probe_never_qualifies(self):
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('RECEIPT PASS exact-image', result.stdout)
        self.assertIn(self.digest, result.stdout)
        self.assertIn(self.build_id, result.stdout)
        temporary = self.run_gate('--probe-mode', 'temporary-config')
        self.assertEqual(temporary.returncode, 0, temporary.stdout + temporary.stderr)
        self.assertIn('NON-QUALIFYING', temporary.stdout)
        self.assertNotIn('RECEIPT PASS exact-image', temporary.stdout)

    def test_unrelated_candidate_metadata_cannot_pass(self):
        for args in (('--artifact-sha256', 'b' * 64),
                     ('--build-id', 'unrelated-build'),
                     ('--artifact-file', str(self.key)),
                     ('--image-info', str(self.key)),
                     ('--flash-record', str(self.key))):
            with self.subTest(args=args):
                result = self.run_gate(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('RECEIPT PASS exact-image', result.stdout)
        self.flash.write_text(json.dumps({'artifact_sha256': 'b' * 64,
            'build_id': self.build_id, 'image_commit': 'abcdef0123456789abcdef0123456789abcdef01',
            'image_ref': 'main'}))
        result = self.run_gate()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('RECEIPT PASS exact-image', result.stdout)
        self.flash.write_text(json.dumps({'artifact_sha256': self.digest,
            'build_id': self.build_id, 'image_commit': 'abcdef0123456789abcdef0123456789abcdef01',
            'image_ref': 'main'}))
        self.artifact.write_bytes(b'changed after metadata was produced')
        result = self.run_gate()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('RECEIPT PASS exact-image', result.stdout)

    def test_release_metadata_requires_commit_and_ref(self):
        info = json.loads(self.info.read_text())
        for field in ('image_commit', 'image_ref'):
            with self.subTest(field=field):
                incomplete = {key: value for key, value in info.items() if key != field}
                self.info.write_text(json.dumps(incomplete))
                result = self.run_gate()
                self.assertIn('FAIL artifact', result.stdout)
                self.assertNotIn('RECEIPT PASS exact-image', result.stdout)
        self.info.write_text(json.dumps({**info, 'image_ref': 'other-ref'}))
        result = self.run_gate()
        self.assertIn('FAIL artifact', result.stdout)
        self.assertNotIn('RECEIPT PASS exact-image', result.stdout)

    def test_workflow_manifest_producer_binds_checkout_and_live_stamp(self):
        # Execute the release producer from pi-gen.yml, not a hand-built JSON fixture.
        checkout = self.dir / 'checkout'
        checkout.mkdir()
        subprocess.run(['git', 'init', '-q', str(checkout)], check=True)
        (checkout / 'source').write_text('first build\n')
        def commit_source():
            subprocess.run(['git', 'add', 'source'], cwd=checkout, check=True)
            subprocess.run(['git', '-c', 'user.name=Fixture',
                            '-c', 'user.email=fixture@example.invalid',
                            'commit', '-qm', 'fixture'], cwd=checkout, check=True)
            return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=checkout, text=True).strip()

        first_commit = commit_source()
        archive = checkout / self.artifact.name
        with archive.open('wb') as output:
            subprocess.run(['xz', '-c'], input=b'synthetic image', stdout=output, check=True)
        self.artifact = archive
        self.digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        workflow = WORKFLOW.read_text()
        step = workflow.split('      - name: Generate image-info.json (hashes + sizes)\n', 1)[1]
        step = step.split('      - name: Build overlay deb for release asset\n', 1)[0]
        shell = step.split('        run: |\n', 1)[1]
        shell = '\n'.join(line[10:] for line in shell.splitlines() if line.startswith('          '))
        shell = shell.replace('${{ steps.build_aryaos.outputs.image-path }}', str(archive))
        shell = shell.replace('${{ steps.reltag.outputs.tag }}', self.build_id)
        def produce(commit):
            env = {**os.environ, 'ARYAOS_LAB_ACCESS': '0',
                   'ARYAOS_BUILD_SHA': commit, 'ARYAOS_BUILD_REF': 'main'}
            subprocess.run(['bash', '-e', '-c', shell], cwd=checkout, env=env,
                           check=True, capture_output=True, text=True)
            self.info = checkout / 'deploy/imager/image-info.json'
            return json.loads(self.info.read_text())

        info = produce(first_commit)
        self.assertEqual(info['schema'], 1)
        self.assertEqual(info['image_commit'], first_commit)
        self.assertEqual(info['image_ref'], 'main')
        wrong_checkout = {**os.environ, 'ARYAOS_LAB_ACCESS': '0',
                          'ARYAOS_BUILD_SHA': '0' * 40, 'ARYAOS_BUILD_REF': 'main'}
        refused = subprocess.run(['bash', '-e', '-c', shell], cwd=checkout,
                                 env=wrong_checkout, check=False, capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.flash.write_text(json.dumps({'artifact_sha256': self.digest,
            'build_id': self.build_id, 'image_commit': first_commit, 'image_ref': 'main'}))
        ssh = (self.bin / 'ssh')
        ssh.write_text(ssh.read_text().replace(
            'abcdef0123456789abcdef0123456789abcdef01', first_commit))
        result = self.run_gate('--image-commit', first_commit)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('RECEIPT PASS exact-image', result.stdout)

        (checkout / 'source').write_text('second build\n')
        second_commit = commit_source()
        self.assertNotEqual(first_commit, second_commit)
        info = produce(second_commit)
        self.assertEqual(info['image_commit'], second_commit)
        self.flash.write_text(json.dumps({'artifact_sha256': self.digest,
            'build_id': self.build_id, 'image_commit': second_commit, 'image_ref': 'main'}))
        result = self.run_gate('--image-commit', second_commit)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('FAIL image', result.stdout)
        self.assertNotIn('RECEIPT PASS exact-image', result.stdout)

    def test_dispatch_ref_and_semver_build_override_reach_gate(self):
        checkout = self.dir / 'checkout'
        checkout.mkdir()
        subprocess.run(['git', 'init', '-q', str(checkout)], check=True)
        (checkout / 'source').write_text('synthetic checkout\n')
        subprocess.run(['git', 'add', 'source'], cwd=checkout, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture',
                        '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'fixture'], cwd=checkout, check=True)
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=checkout, text=True).strip()
        ref = 'rc/a+b'
        self.assertEqual(subprocess.run(['git', 'check-ref-format', f'refs/heads/{ref}'], check=False).returncode, 0)
        with (checkout / self.artifact.name).open('wb') as output:
            subprocess.run(['xz', '-c'], input=b'synthetic image', stdout=output, check=True)
        self.artifact = checkout / self.artifact.name
        self.digest = hashlib.sha256(self.artifact.read_bytes()).hexdigest()
        self.build_id = 'v2.1.19-rc.367+fixture'
        workflow = WORKFLOW.read_text()
        step = workflow.split('      - name: Generate image-info.json (hashes + sizes)\n', 1)[1]
        step = step.split('      - name: Build overlay deb for release asset\n', 1)[0]
        shell = '\n'.join(line[10:] for line in step.split('        run: |\n', 1)[1].splitlines()
                          if line.startswith('          '))
        shell = shell.replace('${{ steps.build_aryaos.outputs.image-path }}', str(self.artifact))
        shell = shell.replace('${{ steps.reltag.outputs.tag }}', self.build_id)
        env = {**os.environ, 'ARYAOS_LAB_ACCESS': '0', 'ARYAOS_BUILD_SHA': commit,
               'ARYAOS_BUILD_REF': ref}
        produced = subprocess.run(['bash', '-e', '-c', shell], cwd=checkout, env=env,
                                  text=True, check=False, capture_output=True)
        self.assertEqual(produced.returncode, 0, produced.stdout + produced.stderr)
        self.info = checkout / 'deploy/imager/image-info.json'
        info = json.loads(self.info.read_text())
        self.assertEqual((info['image_commit'], info['image_ref'], info['tag']),
                         (commit, ref, self.build_id))
        self.flash.write_text(json.dumps({'artifact_sha256': self.digest,
            'build_id': self.build_id, 'image_commit': commit, 'image_ref': ref}))
        ssh = self.bin / 'ssh'
        ssh.write_text(ssh.read_text().replace(
            'abcdef0123456789abcdef0123456789abcdef01 main', f'{commit} {ref}'))
        result = self.run_gate('--image-commit', commit, '--image-ref', ref)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('RECEIPT PASS exact-image', result.stdout)

    def test_manifest_checks_precede_tag_publication(self):
        workflow = WORKFLOW.read_text()
        self.assertLess(workflow.index('      - name: Generate image-info.json'),
                        workflow.index('      - name: Create and push release tag'))
        self.assertLess(workflow.index('      - name: Set filesystem-safe image name'),
                        workflow.index('      - name: Build RPi AryaOS image'))

    def test_preflight_rejects_unsupported_ref_and_checkout_mismatch(self):
        workflow = WORKFLOW.read_text()
        step = workflow.split('      - name: Set filesystem-safe image name\n', 1)[1]
        step = step.split('      - name: Build offline documentation into the portal\n', 1)[0]
        shell = '\n'.join(line[10:] for line in step.split('        run: |\n', 1)[1].splitlines()
                          if line.startswith('          '))
        checkout = self.dir / 'checkout'
        checkout.mkdir()
        subprocess.run(['git', 'init', '-q', str(checkout)], check=True)
        (checkout / 'source').write_text('synthetic checkout\n')
        subprocess.run(['git', 'add', 'source'], cwd=checkout, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture',
                        '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'fixture'], cwd=checkout, check=True)
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=checkout, text=True).strip()
        output = self.dir / 'github-env'
        for ref, sha, accepted in [('rc/a+b', commit, True),
                                   ('rc/a+b', '0' * 40, False),
                                   ('rc/a:b', commit, False)]:
            with self.subTest(ref=ref, sha=sha):
                output.write_text('')
                env = {**os.environ, 'ARYAOS_REF_NAME': ref,
                       'ARYAOS_CHECKOUT_SHA': sha, 'ARYAOS_LAB_ACCESS': '0',
                       'IMG_NAME': 'fixture', 'GITHUB_ENV': str(output)}
                result = subprocess.run(['bash', '-e', '-c', shell], cwd=checkout,
                                        env=env, text=True, check=False, capture_output=True)
                self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
                self.assertEqual(bool(output.read_text()), accepted)

    def test_missing_candidate_digest_refused(self):
        result = self.run_gate('--artifact-sha256', '')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('RECEIPT PASS', result.stdout)

    def test_pin_is_exclusive_and_precedes_tls(self):
        self.stub('ssh', '''#!/bin/sh
case " $* " in *' -o GlobalKnownHostsFile=/dev/null '*) ;; *) exit 1;; esac
case " $* " in *' -o IdentitiesOnly=yes '*) ;; *) exit 1;; esac
case " $* " in *' -o IdentityAgent=none '*) ;; *) exit 1;; esac
case " $* " in *' /usr/sbin/sshd -T '*) echo 'kexalgorithms mlkem768x25519-sha256,curve25519-sha256'; exit 0;; esac
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        self.assertEqual(self.run_gate().returncode, 0)
        self.stub('ssh', '#!/bin/sh\necho "Host key verification failed" >&2; exit 255\n')
        result = self.run_gate()
        self.assertIn('FAIL ssh', result.stdout)
        self.assertNotIn('tls-hybrid', result.stdout)

    def test_default_kex_preference_not_forced(self):
        self.stub('ssh', '''#!/bin/sh
case " $* " in *' -o KexAlgorithms='*) exit 1;; esac
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: curve25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        self.assertIn('FAIL ssh', self.run_gate().stdout)

    def test_image_stamp_must_match_commit_and_ref(self):
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 wrong-ref'
''')
        result = self.run_gate()
        self.assertIn('FAIL image', result.stdout)
        self.assertNotIn('tls-hybrid', result.stdout)

    def test_legacy_acceptance_and_no_listener_fail_closed(self):
        self.stub('openssl', '''#!/bin/sh
case " $* " in
 *' -tls1_1 '*) echo 'Protocol version: TLSv1.1'; echo 'Cipher: AES128-SHA'; exit 0;;
 *' -tls1 '*) echo 'connect:errno=111' >&2; exit 1;;
 *' -tls1_2 '*) echo 'tlsv1 alert protocol version' >&2; exit 1;;
 *) echo 'Protocol version: TLSv1.3'; echo 'Peer Temp Key: X25519MLKEM768'; echo '-----BEGIN CERTIFICATE-----';;
esac
''')
        result = self.run_gate()
        self.assertIn('FAIL tls-floor: TLS 1_1 accepted', result.stdout)
        self.assertIn('FAIL tls-floor: TLS 1 inconclusive', result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_gate_is_executable_and_matches_lighttpd_policy(self):
        self.assertTrue(os.access(GATE, os.X_OK))
        config = (ROOT / 'shared_files/aryaos/95-aryaos-cockpit-https.conf').read_text()
        https = config.split('$SERVER["socket"] == ":443" {', 1)[1].split('\n}', 1)[0]
        self.assertIn('ssl.openssl.ssl-conf-cmd = ("MinProtocol" => "TLSv1.3", '
                      '"Groups" => "X25519MLKEM768:X25519:P-384:P-256")', https)

    def test_strong_ec_leaf_passes_without_flag(self):
        for curve in ('secp384r1', 'secp521r1'):
            with self.subTest(curve=curve):
                self.make_leaf('ec', '-pkeyopt', 'ec_paramgen_curve:' + curve)
                result = self.run_gate()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('PASS cert: EC ' + curve, result.stdout)
                self.assertIn('RECEIPT PASS exact-image', result.stdout)

    def test_weak_leaf_never_qualifies(self):
        for args in [('rsa:2048',), ('ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1')]:
            self.make_leaf(*args)
            for flags in [(), ('--strict-cert',)]:
                with self.subTest(key=args, flags=flags):
                    result = self.run_gate(*flags)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('FAIL cert', result.stdout)
                    self.assertNotIn('RECEIPT PASS', result.stdout)

    def test_forced_hybrid_cannot_mask_classical_default(self):
        result = self.run_gate(default_group='X25519')
        self.assertIn('PASS tls-hybrid', result.stdout)
        self.assertIn('FAIL tls-default', result.stdout)
        self.assertIn('PASS cert', result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_ssh_downgrade_is_failure(self):
        self.stub('ssh', '#!/bin/sh\necho "debug1: kex: algorithm: curve25519-sha256" >&2\n')
        self.assertIn('FAIL ssh', self.run_gate().stdout)

    def test_tls_classical_only_is_failure(self):
        self.stub('openssl', '#!/bin/sh\ncase "$1" in s_client) echo "Peer Temp Key: X25519" >&2;; x509) echo "Public Key Algorithm: id-ecPublicKey"; echo "Public-Key: (384 bit)";; esac\n')
        self.assertIn('FAIL tls-hybrid', self.run_gate().stdout)

    def test_each_legacy_protocol_alone_blocks_release(self):
        for version in ('1', '1_1', '1_2'):
            with self.subTest(version=version):
                result = self.run_gate(accept_old=version)
                self.assertIn(f'FAIL tls-floor: TLS {version} accepted', result.stdout)
                self.assertIn('PASS tls-hybrid', result.stdout)
                self.assertIn('PASS cert', result.stdout)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('RECEIPT PASS', result.stdout)

    def test_classical_only_peer_still_reports_failed_cert(self):
        self.stub('openssl', '''#!/bin/sh
case "$1" in
s_client)
  case " $* " in
    *' -tls1_2 '*|*' -tls1_1 '*|*' -tls1 '*) echo 'alert protocol version' >&2; exit 1;;
    *' -groups X25519MLKEM768 '*) echo 'alert handshake failure' >&2; exit 1;;
  esac
  echo 'Protocol: TLSv1.3' >&2
  echo 'Server Temp Key: X25519, 253 bits' >&2
  echo '-----BEGIN CERTIFICATE-----'
  ;;
x509) echo 'Public-Key: (2048 bit)'; echo 'Public Key Algorithm: rsaEncryption';;
esac
''')
        result = self.run_gate()
        self.assertIn('FAIL tls-hybrid', result.stdout)
        self.assertIn('FAIL cert: RSA', result.stdout)

    def test_missing_cert_is_failure_even_without_strict(self):
        self.stub('openssl', '#!/bin/sh\ncase "$1" in s_client) echo "Protocol version: TLSv1.3" >&2; echo "Peer Temp Key: X25519MLKEM768" >&2;; x509) exit 1;; esac\n')
        self.assertIn('FAIL cert', self.run_gate().stdout)


    def test_non_nist_384_curve_not_accepted(self):
        self.stub('openssl', '''#!/bin/sh
case "$1" in
 s_client) case " $* " in *' -tls1_2 '*|*' -tls1_1 '*|*' -tls1 '*) echo 'alert protocol version' >&2; exit 1;; esac
 echo 'Protocol version: TLSv1.3'; echo 'Peer Temp Key: X25519MLKEM768'; echo '-----BEGIN CERTIFICATE-----';;
 x509) echo 'Public Key Algorithm: id-ecPublicKey'; echo 'Public-Key: (384 bit)'; echo 'ASN1 OID: brainpoolP384r1';;
esac
''')
        result = self.run_gate('--strict-cert')
        self.assertIn('FAIL cert: EC brainpoolP384r1', result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_wrong_image_commit_stops_tls(self):
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug2: peer server KEXINIT proposal' 'debug2: KEX algorithms: mlkem768x25519-sha256,curve25519-sha256' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' '0000000000000000000000000000000000000000 main'
''')
        result = self.run_gate()
        self.assertIn('FAIL image', result.stdout)
        self.assertNotIn('tls-hybrid', result.stdout)



class PqcGateLoopbackTest(unittest.TestCase):
    """Real unprivileged sshd/OpenSSH on loopback; TLS remains synthetic."""

    def setUp(self):
        if not shutil.which('sshd') or not shutil.which('ssh-keygen'):
            self.skipTest('OpenSSH daemon/keygen unavailable')
        self.fixture = PqcGateTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        d = self.fixture.dir
        self.fixture.key = d / 'identity with spaces'
        host_key = d / 'host-key'
        for path in (self.fixture.key, host_key):
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(path)],
                           check=True, capture_output=True)
        self.fixture.pin = d / 'pin with spaces'
        self.fixture.pin.write_text('fixture ' + ' '.join(host_key.with_suffix('.pub').read_text().split()[:2]) + '\n')
        authorized = d / 'authorized'
        authorized.write_text(self.fixture.key.with_suffix('.pub').read_text())
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        self.config = d / 'sshd.conf'
        dispatcher = d / 'dispatch'
        dispatcher.write_text('#!/bin/sh\n'
            'case "$SSH_ORIGINAL_COMMAND" in\n'
            '  *"/usr/sbin/sshd -T"*)\n'
            '    IFS= read -r password || exit 71\n'
            '    test "$password" = synthetic-sudo-line || exit 72\n'
            f'    exec /usr/sbin/sshd -T -f {shlex.quote(str(self.config))};;\n'
            '  *) printf "%s\\n" "abcdef0123456789abcdef0123456789abcdef01 main";;\n'
            'esac\n')
        dispatcher.chmod(0o755)
        self.config.write_text(f'''Port {port}
ListenAddress 127.0.0.1
HostKey {host_key}
AuthorizedKeysFile {authorized}
StrictModes no
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
ForceCommand {dispatcher}
PidFile {d / 'pid'}
KexAlgorithms curve25519-sha256,mlkem768x25519-sha256
''')
        wrapper = d / 'bin' / 'ssh'
        wrapper.write_text(f'''#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
idx = args.index('-p')
del args[idx:idx + 2]
args[args.index('{getpass.getuser()}@fixture')] = '{getpass.getuser()}@127.0.0.1'
os.execv('/usr/bin/ssh', ['/usr/bin/ssh', '-p', '{port}', *args])
''')
        wrapper.chmod(0o755)
        self.daemon = subprocess.Popen(['/usr/sbin/sshd', '-D', '-e', '-f', str(self.config)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(self.stop_daemon)
        for _ in range(50):
            with socket.socket() as sock:
                if sock.connect_ex(('127.0.0.1', port)) == 0:
                    break
            if self.daemon.poll() is not None:
                self.fail('loopback sshd exited early')
            time.sleep(0.02)
        else:
            self.fail('loopback sshd did not listen')

    def stop_daemon(self):
        self.daemon.terminate()
        try:
            self.daemon.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            self.daemon.kill()
            self.daemon.communicate()

    def run_loopback(self, stdin='synthetic-sudo-line\n'):
        return self.fixture.run_gate('--user', getpass.getuser(), stdin=stdin)

    def test_running_reverse_order_refused_even_when_disk_changes(self):
        # sshd retains the reverse-order listener; disk now reports hybrid-first.
        text = self.config.read_text().replace(
            'curve25519-sha256,mlkem768x25519-sha256',
            'mlkem768x25519-sha256,curve25519-sha256')
        self.config.write_text(text)
        result = self.run_loopback()
        self.assertIn('FAIL ssh-server', result.stdout, result.stdout + result.stderr)
        self.assertNotIn('RECEIPT PASS', result.stdout)

    def start_hybrid_daemon(self):
        self.stop_daemon()
        self.config.write_text(self.config.read_text().replace(
            'curve25519-sha256,mlkem768x25519-sha256',
            'mlkem768x25519-sha256,curve25519-sha256'))
        self.daemon = subprocess.Popen(['/usr/sbin/sshd', '-D', '-e', '-f', str(self.config)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        time.sleep(0.15)

    def test_real_ssh_keeps_sudo_input_and_space_paths(self):
        self.start_hybrid_daemon()
        result = self.run_loopback()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('RECEIPT PASS exact-image', result.stdout)

    def test_real_loopback_rejects_coherent_archive_from_other_commit(self):
        self.start_hybrid_daemon()
        other_commit = '2222222222222222222222222222222222222222'
        self.fixture.build_id = 'v2026.12.14.235959-222222222222-dev'
        self.fixture.artifact.write_bytes(b'archive from another commit')
        self.fixture.digest = hashlib.sha256(self.fixture.artifact.read_bytes()).hexdigest()
        self.fixture.info.write_text(json.dumps({
            'schema': 1, 'tag': self.fixture.build_id,
            'image_name': self.fixture.artifact.name,
            'xz_sha256': self.fixture.digest,
            'xz_size': self.fixture.artifact.stat().st_size,
            'image_commit': other_commit, 'image_ref': 'main'}))
        self.fixture.flash.write_text(json.dumps({
            'artifact_sha256': self.fixture.digest, 'build_id': self.fixture.build_id,
            'image_commit': 'abcdef0123456789abcdef0123456789abcdef01',
            'image_ref': 'main'}))
        result = self.run_loopback()
        self.assertIn('FAIL artifact', result.stdout, result.stdout + result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('RECEIPT PASS exact-image', result.stdout)

    def test_real_loopback_rejects_unrelated_artifact_metadata(self):
        self.start_hybrid_daemon()
        self.fixture.info.write_text(json.dumps({'schema': 1, 'tag': 'unrelated-build',
            'image_name': self.fixture.artifact.name, 'xz_sha256': self.fixture.digest,
            'xz_size': self.fixture.artifact.stat().st_size}))
        result = self.run_loopback()
        self.assertIn('FAIL artifact', result.stdout)
        self.assertNotIn('RECEIPT PASS exact-image', result.stdout)

if __name__ == '__main__':
    unittest.main()
