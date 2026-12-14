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
        self.key = self.dir / 'key'
        self.key.write_text('fixture\n')
        self.bin = self.dir / 'bin'
        self.bin.mkdir()
        self.stub('ssh', '''#!/bin/sh
printf '%s\\n' 'debug1: Host '\''fixture'\'' is known and matches the ED25519 host key.' 'debug1: kex: algorithm: mlkem768x25519-sha256' >&2
exit 0
''')
        self.stub('openssl', '''#!/bin/sh
case "$1" in
s_client)
  case " $* " in
    *' -tls1_2 '*) echo 'alert protocol version' >&2; exit 1;;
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
        env = {**os.environ, 'PATH': str(self.bin) + ':' + os.environ['PATH']}
        return subprocess.run(['bash', str(GATE), '--host', 'fixture', '--user', 'pi',
                               '--known-hosts', str(self.pin), '--identity', str(self.key),
                               *args], env=env, text=True, capture_output=True, timeout=15)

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
    *' -tls1_2 '*) echo 'alert protocol version' >&2; exit 1;;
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


if __name__ == '__main__':
    unittest.main()
