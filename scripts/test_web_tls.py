"""Exercise the real certificate generator in an isolated filesystem."""
import json
import hashlib
import shlex
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
HELPER = ROOT / "shared_files/aryaos/aryaos-web-tls-init"


class WebTlsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.marker = self.root / "etc/aryaos/.web-tls-regenerated"
        self.pem = self.root / "etc/lighttpd/ssl/snakeoil-combined.pem"
        self.key = self.root / "etc/ssl/private/ssl-cert-snakeoil.key"
        self.cert = self.root / "etc/ssl/certs/ssl-cert-snakeoil.pem"

    def run_helper(self, addresses="192.0.2.7", hostname="aryaos-55ef"):
        data = [{"ifname": "eth0", "addr_info": [
            {"family": "inet" if ":" not in address else "inet6", "local": address}
            for address in addresses.split()]}]
        return subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                               "--hostname", hostname, "--ip-json", json.dumps(data)],
                              capture_output=True, text=True, check=True)

    def san(self):
        return subprocess.check_output(["openssl", "x509", "-in", str(self.cert),
                                        "-noout", "-ext", "subjectAltName"], text=True)

    def san_entries(self):
        lines = self.san().splitlines()[1:]
        return {entry.strip() for line in lines for entry in line.split(",") if entry.strip()}

    def identity_check(self, kind, value):
        # OpenSSL's own host name or IP matching against the minted leaf, which is
        # its only trust anchor. Only the exit status and the error line are used.
        flag = {"dns": "-verify_hostname", "ip": "-verify_ip"}[kind]
        return subprocess.run(["openssl", "verify", "-no-CApath", "-no-CAstore",
                               "-CAfile", str(self.cert), flag, value, str(self.cert)],
                              capture_output=True, text=True)

    def assertIdentityMatches(self, kind, value):
        result = self.identity_check(kind, value)
        self.assertEqual(result.returncode, 0, f"{value} should match: {result.stderr}")

    def assertIdentityDoesNotMatch(self, kind, value):
        result = self.identity_check(kind, value)
        self.assertNotEqual(result.returncode, 0, f"{value} should not match")
        mismatch = {"dns": "hostname mismatch", "ip": "IP address mismatch"}[kind]
        self.assertIn(mismatch, result.stdout + result.stderr)

    def test_minted_leaf_matches_only_its_own_names_and_addresses(self):
        self.run_helper("192.0.2.7 2001:db8::7")
        for kind, value in (("dns", "aryaos-55ef"), ("dns", "aryaos-55ef.local"),
                            ("ip", "192.0.2.7"), ("ip", "2001:db8::7")):
            with self.subTest(match=value):
                self.assertIdentityMatches(kind, value)
        for kind, value in (("dns", "aryaos-99aa"), ("dns", "aryaos-99aa.local"),
                            ("ip", "192.0.2.8"), ("ip", "2001:db8::8")):
            with self.subTest(mismatch=value):
                self.assertIdentityDoesNotMatch(kind, value)
        self.assertEqual(self.san_entries(), {
            "DNS:aryaos-55ef", "DNS:aryaos-55ef.local",
            "IP Address:192.0.2.7", "IP Address:2001:DB8:0:0:0:0:0:7"})

    def test_loopback_and_unspecified_addresses_are_not_minted(self):
        data = [
            {"ifname": "lo", "addr_info": [
                {"family": "inet", "local": "127.0.0.1"},
                {"family": "inet6", "local": "::1"}]},
            {"ifname": "eth0", "addr_info": [
                {"family": "inet", "local": "0.0.0.0"},
                {"family": "inet6", "local": "::"},
                {"family": "inet", "local": "127.0.1.1"},
                {"family": "inet6", "local": "::1"},
                {"family": "inet", "local": "192.0.2.7"}]},
        ]
        subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                        "--hostname", "aryaos-55ef", "--ip-json", json.dumps(data)],
                       capture_output=True, text=True, check=True)
        for kind, value in (("dns", "aryaos-55ef"), ("dns", "aryaos-55ef.local"),
                            ("ip", "192.0.2.7")):
            with self.subTest(match=value):
                self.assertIdentityMatches(kind, value)
        for address in ("127.0.0.1", "::1", "127.0.1.1", "0.0.0.0", "::"):
            with self.subTest(omitted=address):
                self.assertIdentityDoesNotMatch("ip", address)
        self.assertEqual(self.san_entries(), {
            "DNS:aryaos-55ef", "DNS:aryaos-55ef.local", "IP Address:192.0.2.7"})

    def test_initial_identity_and_permissions(self):
        self.run_helper("192.0.2.7 2001:db8::7 169.254.2.3")
        san = self.san()
        for value in ("DNS:aryaos-55ef", "DNS:aryaos-55ef.local",
                      "IP Address:192.0.2.7", "IP Address:2001:DB8:0:0:0:0:0:7",
                      "IP Address:169.254.2.3"):
            self.assertIn(value, san)
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.pem.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.marker.read_text(),
                         "managed-san-v1:" + hashlib.sha256(self.cert.read_bytes()).hexdigest() + "\n")

    def test_unchanged_address_preserves_trusted_leaf(self):
        self.run_helper()
        before = self.cert.read_bytes()
        self.run_helper()
        self.assertEqual(before, self.cert.read_bytes())

    def test_dhcp_change_renews_using_local_key(self):
        self.run_helper()
        key = self.key.read_bytes()
        before = self.cert.read_bytes()
        self.run_helper("192.0.2.8")
        self.assertEqual(self.key.read_bytes(), key)
        self.assertNotEqual(self.cert.read_bytes(), before)
        self.assertIn("IP Address:192.0.2.8", self.san())
        self.assertNotIn("IP Address:192.0.2.7", self.san())

    def test_unmarked_operator_identity_is_never_overwritten(self):
        self.key.parent.mkdir(parents=True, exist_ok=True)
        self.cert.parent.mkdir(parents=True, exist_ok=True)
        self.pem.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
                        "-x509", "-days", "1", "-subj", "/CN=operator.example.test",
                        "-keyout", str(self.key), "-out", str(self.cert)],
                       check=True, capture_output=True)
        self.pem.write_bytes(self.cert.read_bytes() + self.key.read_bytes())
        original = tuple(path.read_bytes() for path in (self.cert, self.key, self.pem))
        self.run_helper()
        self.assertEqual(original, tuple(path.read_bytes() for path in (self.cert, self.key, self.pem)))
        self.assertFalse(self.marker.exists())

    def test_legacy_marker_with_empty_pem_does_not_claim_success(self):
        self.key.parent.mkdir(parents=True, exist_ok=True)
        self.cert.parent.mkdir(parents=True, exist_ok=True)
        self.pem.parent.mkdir(parents=True, exist_ok=True)
        self.marker.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
                        "-x509", "-days", "1", "-subj", "/CN=operator.example.test",
                        "-keyout", str(self.key), "-out", str(self.cert)],
                       check=True, capture_output=True)
        self.pem.touch()
        self.marker.touch()
        self.run_helper()
        self.assertGreater(self.pem.stat().st_size, 0)
        self.assertEqual(self.pem.read_bytes(), self.cert.read_bytes() + self.key.read_bytes())

    def test_factory_seed_marker_permits_replacement_only_for_matching_identity(self):
        self.key.parent.mkdir(parents=True, exist_ok=True)
        self.cert.parent.mkdir(parents=True, exist_ok=True)
        self.pem.parent.mkdir(parents=True, exist_ok=True)
        self.marker.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
                        "-x509", "-days", "1", "-subj", "/CN=factory.example.test",
                        "-keyout", str(self.key), "-out", str(self.cert)],
                       check=True, capture_output=True)
        self.pem.write_bytes(self.cert.read_bytes() + self.key.read_bytes())
        self.marker.write_text("factory-seed-v1:" + hashlib.sha256(self.pem.read_bytes()).hexdigest() + "\n")
        self.run_helper()
        self.assertIn("DNS:aryaos-55ef.local", self.san())
        self.assertTrue(self.marker.read_text().startswith("managed-san-v1:"))

    def test_factory_seed_marker_does_not_authorize_changed_key(self):
        self.run_helper()
        self.marker.write_text("factory-seed-v1:" + hashlib.sha256(self.pem.read_bytes()).hexdigest() + "\n")
        self.key.write_text("operator-key")
        before = tuple(path.read_bytes() for path in (self.cert, self.key, self.pem))
        self.run_helper("192.0.2.8")
        self.assertEqual(before, tuple(path.read_bytes() for path in (self.cert, self.key, self.pem)))

    def test_check_rejects_empty_or_mismatched_served_pem(self):
        self.run_helper()
        command = ["python3", str(HELPER), "--root", str(self.root), "--check"]
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.pem.write_bytes(b"")
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.pem.write_bytes(b"invalid")
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)

    def test_check_accepts_valid_operator_served_identity(self):
        self.run_helper()
        other = self.root / "operator"
        other.mkdir()
        other_cert, other_key = other / "cert.pem", other / "key.pem"
        subprocess.run(["openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
                        "-x509", "-days", "1", "-subj", "/CN=operator.example.test",
                        "-keyout", str(other_key), "-out", str(other_cert)],
                       check=True, capture_output=True)
        self.pem.write_bytes(other_cert.read_bytes() + other_key.read_bytes())
        before = self.pem.read_bytes()
        result = subprocess.run(["python3", str(HELPER), "--root", str(self.root), "--check"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.pem.read_bytes(), before)

    def restore_tls_branch(self):
        source = (ROOT / "shared_files/aryaos/aryaos-config-backup").read_text()
        branch = source.split("\tlocal web_pem=/etc/lighttpd/ssl/snakeoil-combined.pem", 1)[1]
        branch = branch.split("\n\t# Reconcile group access", 1)[0]
        command = "python3 " + shlex.quote(str(HELPER)) + " --root " + shlex.quote(str(self.root))
        branch = branch.replace("/usr/local/sbin/aryaos-web-tls-init", command)
        script = ("set -euo pipefail\nrestore_tls() {\n"
                  + "local web_pem=" + shlex.quote(str(self.pem)) + "\n" + branch
                  + "\n}\nrestore_tls\n")
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True)

    def test_restore_repairs_zero_byte_pem_before_success(self):
        self.run_helper()
        self.marker.write_text("")
        self.pem.write_bytes(b"")
        result = self.restore_tls_branch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.pem.read_bytes(), self.cert.read_bytes() + self.key.read_bytes())

    def test_restore_rejects_invalid_identity_without_success(self):
        self.run_helper()
        self.pem.write_bytes(b"")
        self.key.write_bytes(b"not-a-private-key")
        result = self.restore_tls_branch()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Restore complete", result.stdout)
        self.assertIn("restore is incomplete", result.stderr)

    def test_reset_preserves_unmarked_identity(self):
        self.run_helper()
        self.marker.unlink()
        before = tuple(path.read_bytes() for path in (self.cert, self.key, self.pem))
        subprocess.run(["python3", str(HELPER), "--root", str(self.root), "--reset"],
                       check=True, capture_output=True)
        self.assertEqual(before, tuple(path.read_bytes() for path in (self.cert, self.key, self.pem)))

    def test_legacy_identity_is_not_silently_replaced(self):
        self.run_helper()
        self.marker.write_text("")
        before = self.cert.read_bytes()
        self.run_helper("192.0.2.8")
        self.assertEqual(before, self.cert.read_bytes())

    def test_custom_leaf_is_not_rotated_by_timer(self):
        self.run_helper()
        self.cert.write_text("operator-certificate")
        self.run_helper("192.0.2.8")
        self.assertEqual(self.cert.read_text(), "operator-certificate")

    def test_factory_reset_reissues_for_new_hostname(self):
        self.run_helper()
        before = self.key.read_bytes()
        subprocess.run(["python3", str(HELPER), "--root", str(self.root), "--reset"],
                       check=True, capture_output=True)
        self.run_helper("192.0.2.8", hostname="aryaos-99aa")
        self.assertIn("DNS:aryaos-99aa.local", self.san())
        self.assertNotEqual(self.key.read_bytes(), before)

    def test_missing_cert_fails_closed_when_key_survives(self):
        self.run_helper()
        before = self.key.read_bytes()
        self.pem.unlink()
        self.cert.unlink()
        result = subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                                 "--hostname", "aryaos-55ef", "--ip-json", "[]"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.key.read_bytes(), before)
        self.assertFalse(self.pem.exists())


if __name__ == "__main__":
    unittest.main()
