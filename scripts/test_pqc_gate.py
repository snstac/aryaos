"""Offline release-gate fixtures: no network connections or live SSH."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
GATE = ROOT / 'tools/pqc-gate.sh'


class PqcGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.pin = self.dir / 'known_hosts'
        self.pin.write_text('fixture ssh-ed25519 AAAA\n')
        self.digest = 'a' * 64
        self.build_id = 'v2026.12.14-test-dev'
        self.key = self.dir / 'key'
        self.key.write_text('fixture\n')
        self.bin = self.dir / 'bin'
        self.bin.mkdir()
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
case " $* " in
  *' /usr/sbin/sshd -T '*) echo 'kexalgorithms mlkem768x25519-sha256,curve25519-sha256'; exit 0;;
esac
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
exit 0
''')
        self.stub('openssl', '''#!/bin/sh
case "$1" in
s_client)
  case " $* " in
    *' -tls1_2 '*|*' -tls1_1 '*|*' -tls1 '*) echo 'alert protocol version' >&2; exit 1;;
  esac
  echo 'Protocol version: TLSv1.3' >&2
  echo 'Peer Temp Key: X25519MLKEM768' >&2
  printf '%s\\n' '-----BEGIN CERTIFICATE-----' 'fixture' '-----END CERTIFICATE-----'
  ;;
x509) echo 'Public-Key: (2048 bit)'; echo 'Public Key Algorithm: rsaEncryption';;
*) exit 2;;
esac
''')

    def stub(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o755)

    def run_gate(self, *args):
        env = {**os.environ, 'PATH': str(self.bin) + ':' + os.environ['PATH'],
               'PQC_TEST_PIN': str(self.pin)}
        return subprocess.run(['bash', str(GATE), '--host', 'fixture', '--user', 'pi',
                               '--known-hosts', str(self.pin), '--identity', str(self.key),
                               '--image-commit', 'abcdef0123456789abcdef0123456789abcdef01', '--image-ref', 'main',
                               '--artifact-sha256', self.digest, '--build-id', self.build_id,
                               '--probe-mode', 'exact-image', *args], env=env, text=True, capture_output=True, timeout=15)

    def test_pin_path_is_literal_and_only_explicit_key_used(self):
        self.pin.rename(self.dir / 'pin with spaces')
        self.pin = self.dir / 'pin with spaces'
        self.stub('ssh', '''#!/bin/sh
case " $* " in
  *' -o UserKnownHostsFile='*) ;;
  *) exit 61;;
esac
for arg do
  case "$arg" in
    UserKnownHostsFile=*) file=${arg#*=}; test "$file" != "$PQC_TEST_PIN" || exit 62; test -f "$file" || exit 63; cmp -s "$file" "$PQC_TEST_PIN" || exit 64;;
  esac
done
for option in PreferredAuthentications=publickey PasswordAuthentication=no KbdInteractiveAuthentication=no IdentityFile= CertificateFile=none; do
  case " $* " in *" $option"*) ;; *) echo "missing $option" >&2; exit 65;; esac
done
case " $* " in *' /usr/sbin/sshd -T '*) echo 'kexalgorithms mlkem768x25519-sha256,curve25519-sha256'; exit 0;; esac
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_first_kex_not_later_rekey(self):
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: curve25519-sha256' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        result = self.run_gate()
        self.assertIn('FAIL ssh', result.stdout)
        self.assertNotIn('tls-hybrid', result.stdout)

    def test_effective_daemon_preference_rejected(self):
        self.stub('ssh', '''#!/bin/sh
case " $* " in *' /usr/sbin/sshd -T '*) echo 'kexalgorithms curve25519-sha256,mlkem768x25519-sha256'; exit 0;; esac
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        result = self.run_gate()
        self.assertIn('FAIL ssh-daemon', result.stdout)
        self.assertNotIn('tls-hybrid', result.stdout)

    def test_extra_stamp_line_rejected(self):
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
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
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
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
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: curve25519-sha256' >&2
printf '%s\\n' 'abcdef0123456789abcdef0123456789abcdef01 main'
''')
        self.assertIn('FAIL ssh', self.run_gate().stdout)

    def test_image_stamp_must_match_commit_and_ref(self):
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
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

    def test_healthy_negotiation_with_warn_only_cert(self):
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('WARN cert', result.stdout)

    def test_strict_cert_rejects_rsa(self):
        result = self.run_gate('--strict-cert')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('FAIL cert', result.stdout)

    def test_ssh_downgrade_is_failure(self):
        self.stub('ssh', '#!/bin/sh\necho "debug1: kex: algorithm: curve25519-sha256" >&2\n')
        self.assertIn('FAIL ssh', self.run_gate().stdout)

    def test_tls_classical_only_is_failure(self):
        self.stub('openssl', '#!/bin/sh\ncase "$1" in s_client) echo "Peer Temp Key: X25519" >&2;; x509) echo "Public Key Algorithm: id-ecPublicKey"; echo "Public-Key: (384 bit)";; esac\n')
        self.assertIn('FAIL tls-hybrid', self.run_gate().stdout)

    def test_tls12_acceptance_is_failure(self):
        self.stub('openssl', '#!/bin/sh\ncase "$1" in s_client) echo "Protocol version: TLSv1.2" >&2; echo "Peer Temp Key: X25519MLKEM768" >&2;; x509) echo "Public Key Algorithm: id-ecPublicKey"; echo "Public-Key: (384 bit)";; esac\n')
        self.assertIn('FAIL tls-floor', self.run_gate().stdout)

    def test_classical_only_peer_still_reports_warn_cert(self):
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
        self.assertIn('WARN cert: RSA', result.stdout)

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
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
printf '%s\\n' '0000000000000000000000000000000000000000 main'
''')
        result = self.run_gate()
        self.assertIn('FAIL image', result.stdout)
        self.assertNotIn('tls-hybrid', result.stdout)

if __name__ == '__main__':
    unittest.main()
