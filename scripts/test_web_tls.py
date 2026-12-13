"""Exercise the real certificate generator in an isolated filesystem."""
import json
import hashlib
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
        self.marker.unlink()  # The factory-reset helper clears the marker.
        self.pem.unlink()
        self.run_helper("192.0.2.8", hostname="aryaos-99aa")
        self.assertIn("DNS:aryaos-99aa.local", self.san())
        self.assertNotEqual(self.key.read_bytes(), before)

    def test_missing_cert_regenerates_even_if_marker_survives_restore(self):
        self.run_helper()
        self.pem.unlink()
        self.cert.unlink()
        self.run_helper("192.0.2.8")
        self.assertIn("IP Address:192.0.2.8", self.san())
        self.assertTrue(self.pem.exists())


if __name__ == "__main__":
    unittest.main()
