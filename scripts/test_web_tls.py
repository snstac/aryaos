"""Exercise the real certificate generator in an isolated filesystem."""
import hashlib
import json
import os
import shlex
import ssl
import subprocess
import tempfile
import unittest
from pathlib import Path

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
                              check=False, capture_output=True, text=True)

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
        self.assert_factory_leaf()
        san = self.san()
        for value in ("DNS:aryaos-55ef", "DNS:aryaos-55ef.local",
                      "IP Address:192.0.2.7", "IP Address:2001:DB8:0:0:0:0:0:7",
                      "IP Address:169.254.2.3"):
            self.assertIn(value, san)
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.pem.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.marker.read_text(),
                         "managed-san-v1:" + hashlib.sha256(self.cert.read_bytes()).hexdigest() + "\n")

    def assert_factory_leaf(self):
        leaf = ssl._ssl._test_decode_cert(str(self.cert))
        self.assertEqual(leaf["subject"], ((("commonName", "aryaos-55ef"),),))
        self.assertEqual(leaf["subject"], leaf["issuer"])
        self.assertEqual(ssl.cert_time_to_seconds(leaf["notAfter"]) -
                         ssl.cert_time_to_seconds(leaf["notBefore"]), 3650 * 86400)
        text = subprocess.check_output(["openssl", "x509", "-in", str(self.pem),
                                        "-noout", "-text"], text=True)
        self.assertIn("ASN1 OID: secp384r1", text)
        self.assertIn("Signature Algorithm: ecdsa-with-SHA384", text)
        self.assertIn("CA:FALSE", text)
        self.assertEqual(self.pem.read_bytes(), self.cert.read_bytes() + self.key.read_bytes())

    def test_managed_rsa_migrates_once_even_with_unchanged_sans(self):
        self.run_helper()
        subprocess.run(["openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
                        "-x509", "-days", "3650", "-subj", "/CN=aryaos-55ef",
                        "-addext", "subjectAltName=DNS:aryaos-55ef,DNS:aryaos-55ef.local,IP:192.0.2.7",
                        "-keyout", str(self.key), "-out", str(self.cert)],
                       check=True, capture_output=True)
        rsa_key = self.key.read_bytes()
        self.pem.write_bytes(self.cert.read_bytes() + rsa_key)
        self.marker.write_text("managed-san-v1:" + hashlib.sha256(self.cert.read_bytes()).hexdigest() + "\n")
        original_sans = self.san_entries()
        self.run_helper()
        self.assert_factory_leaf()
        self.assertNotEqual(rsa_key, self.key.read_bytes())
        self.assertEqual(original_sans, self.san_entries())
        digest = hashlib.sha256(self.cert.read_bytes()).hexdigest()
        self.assertEqual((self.marker.parent / ".web-tls-pending").read_text().strip(), digest)
        current = self.pem.read_bytes()
        self.run_helper()
        self.assertEqual(current, self.pem.read_bytes())

    def test_tls_reconciliation_does_not_wait_on_ordered_lighttpd_restart(self):
        unit = (ROOT / "shared_files/aryaos/systemd/aryaos-web-tls-init.service").read_text()
        self.assertIn("Before=lighttpd.service", unit)
        fixture = HELPER
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        log = self.root / "systemctl.log"
        systemctl = bin_dir / "systemctl"
        systemctl.write_text("#!/bin/sh\n"
                             "printf '%s\\n' \"$*\" >> \"$SYSTEMCTL_LOG\"\n"
                             "case \"$*\" in\n"
                             "  'is-active --quiet lighttpd.service') exit 0;;\n"
                             "  '--no-block try-reload-or-restart lighttpd.service') exit 0;;\n"
                             "  *) exit 124;;\n"
                             "esac\n")
        systemctl.chmod(0o755)
        env = os.environ.copy()
        env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
        env["SYSTEMCTL_LOG"] = str(log)
        data = [{"ifname": "eth0", "addr_info": [{"family": "inet", "local": "192.0.2.7"}]}]
        result = subprocess.run(["python3", str(fixture), "--root", str(self.root),
                                 "--hostname", "aryaos-55ef", "--ip-json", json.dumps(data)],
                                env=env, check=False, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(log.exists(), "TLS init must not synchronously wait for the listener")
        self.assertIn("ExecStartPost=/usr/bin/systemctl --no-block start aryaos-web-tls-apply.service", unit)
        self.assertTrue(self.pem.is_file())

    def test_rejected_reload_retries_on_unchanged_dhcp_tick(self):
        """A queued reload can fail after TLS init exits; the next tick must apply it."""
        self.run_helper()
        old = self.pem.read_bytes()
        served = self.root / "served.pem"
        served.write_bytes(old)
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        reject = self.root / "reject"
        reject.touch()
        attempts = self.root / "attempts"
        systemctl = bin_dir / "systemctl"
        systemctl.write_text("#!/bin/sh\n"
                             "case \"$*\" in\n"
                             "  'is-active --quiet lighttpd.service') exit 0;;\n"
                             "  'try-reload-or-restart lighttpd.service')\n"
                             "    echo reload >> \"$ATTEMPTS\"\n"
                             "    test ! -e \"$REJECT\" || exit 37\n"
                             "    cp \"$PEM\" \"$SERVED\";;\n"
                             "  *) exit 99;;\n"
                             "esac\n")
        systemctl.chmod(0o755)
        env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
                   ATTEMPTS=str(attempts), REJECT=str(reject), PEM=str(self.pem),
                   SERVED=str(served))
        def invoke(*extra):
            return subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                                   "--hostname", "aryaos-55ef", "--ip-json",
                                   json.dumps([{"ifname": "eth0", "addr_info": [
                                       {"family": "inet", "local": "192.0.2.8"}]}]), *extra],
                                  env=env, check=False, capture_output=True, text=True)
        self.assertEqual(invoke().returncode, 0)
        self.assertNotEqual(old, self.pem.read_bytes())
        renewed = self.cert.read_bytes()
        pending = self.root / "etc/aryaos/.web-tls-pending"
        self.assertEqual(pending.read_text().strip(), hashlib.sha256(renewed).hexdigest())
        self.assertNotEqual(invoke("--apply").returncode, 0)
        self.assertEqual(served.read_bytes(), old)
        self.assertTrue(pending.is_file())
        reject.unlink()
        self.assertEqual(invoke().returncode, 0)
        self.assertEqual(self.cert.read_bytes(), renewed)
        self.assertEqual(invoke("--apply").returncode, 0)
        self.assertEqual(served.read_bytes(), self.pem.read_bytes())
        self.assertFalse(pending.exists())
        self.assertEqual(attempts.read_text(), "reload\nreload\n")
        self.assertEqual(invoke("--apply").returncode, 0)
        self.assertEqual(attempts.read_text(), "reload\nreload\n")
        unit = (ROOT / "shared_files/aryaos/systemd/aryaos-web-tls-apply.service").read_text()
        self.assertIn("After=aryaos-web-tls-init.service lighttpd.service", unit)
        init = (ROOT / "shared_files/aryaos/systemd/aryaos-web-tls-init.service").read_text()
        self.assertIn("Before=lighttpd.service", init)
        self.assertIn("--no-block start aryaos-web-tls-apply.service", init)

    def test_reset_without_pending_continues_set_e_caller(self):
        self.run_helper()
        pending = self.root / "etc/aryaos/.web-tls-pending"
        pending.unlink()
        command = ("set -e\npython3 " + shlex.quote(str(HELPER)) + " --root "
                   + shlex.quote(str(self.root)) + " --hostname aryaos-55ef --ip-json '[]' --reset\n"
                   + "printf 'continued\\n'")
        result = subprocess.run(["bash", "-c", command], check=False, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("continued", result.stdout)
        self.assertFalse(any(path.exists() for path in (self.pem, self.cert, self.key, self.marker)))

    def test_interrupted_pending_publication_recovers_unchanged_san(self):
        self.run_helper()
        old = self.cert.read_bytes()
        # Publish the first identity normally so a durable applied record exists.
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        served = self.root / "served"
        served.write_bytes(old)
        manager = bin_dir / "systemctl"
        manager.write_text("#!/bin/sh\ncase \"$*\" in\n"
                           " 'is-active --quiet lighttpd.service') exit 0;;\n"
                           " 'try-reload-or-restart lighttpd.service') cp \"$PEM\" \"$SERVED\";;\n"
                           " *) exit 99;;\nesac\n")
        manager.chmod(0o755)
        env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
                   PEM=str(self.pem), SERVED=str(served))
        pending = self.root / "etc/aryaos/.web-tls-pending"
        def invoke(*extra):
            data = [{"ifname": "eth0", "addr_info": [{"family": "inet", "local": "192.0.2.8"}]}]
            return subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                                   "--hostname", "aryaos-55ef", "--ip-json", json.dumps(data), *extra],
                                  env=env, check=False, capture_output=True, text=True)
        self.assertEqual(invoke("--apply").returncode, 0)
        for broken in (None, b"", b"partial"):
            self.assertEqual(invoke().returncode, 0)
            renewed = self.cert.read_bytes()
            self.assertNotEqual(self.pem.read_bytes(), served.read_bytes())
            if broken is None:
                pending.unlink()
            else:
                pending.write_bytes(broken)
            self.assertEqual(invoke().returncode, 0)
            self.assertEqual(self.cert.read_bytes(), renewed)
            self.assertEqual(pending.read_text().strip(), hashlib.sha256(renewed).hexdigest())
            applied = invoke("--apply")
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(served.read_bytes(), self.pem.read_bytes())
            self.assertFalse(pending.exists())
            # A fresh SAN change gives each interruption case a distinct leaf.
            data = [{"ifname": "eth0", "addr_info": [{"family": "inet", "local": "192.0.2.7"}]}]
            subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                            "--hostname", "aryaos-55ef", "--ip-json", json.dumps(data)],
                           check=True, capture_output=True)
            # Reconcile back to .8 in the next iteration.

    def test_each_publication_cut_recovers_without_new_san_and_respects_operator_override(self):
        """Kill before each rename, then demand a fresh served leaf on ordinary ticks."""
        for cut in ("intent", "cert", "pem", "marker", "pending", "intent-remove"):
            with self.subTest(cut=cut), tempfile.TemporaryDirectory() as dirname:
                root = Path(dirname)
                cert = root / "etc/ssl/certs/ssl-cert-snakeoil.pem"
                key = root / "etc/ssl/private/ssl-cert-snakeoil.key"
                pem = root / "etc/lighttpd/ssl/snakeoil-combined.pem"
                marker = root / "etc/aryaos/.web-tls-regenerated"
                pending = root / "etc/aryaos/.web-tls-pending"
                applied = root / "etc/aryaos/.web-tls-applied"
                intent = root / "etc/aryaos/.web-tls-publication"
                bin_dir = root / "bin"
                bin_dir.mkdir()
                served = root / "served"
                manager = bin_dir / "systemctl"
                manager.write_text("#!/bin/sh\ncase \"$*\" in\n"
                                   " 'is-active --quiet lighttpd.service') exit 0;;\n"
                                   " 'try-reload-or-restart lighttpd.service') cp \"$PEM\" \"$SERVED\";;\n"
                                   " *) exit 99;;\nesac\n")
                manager.chmod(0o755)
                env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
                           PEM=str(pem), SERVED=str(served))
                def invoke(ip, *extra, root=root, env=env):
                    data = [{"ifname": "eth0", "addr_info": [{"family": "inet", "local": ip}]}]
                    return subprocess.run(["python3", str(HELPER), "--root", str(root),
                                           "--hostname", "q-fixture", "--ip-json", json.dumps(data), *extra],
                                          env=env, check=False, capture_output=True, text=True)
                self.assertEqual(invoke("192.0.2.1").returncode, 0)
                self.assertEqual(invoke("192.0.2.1", "--apply").returncode, 0)
                served.write_bytes(pem.read_bytes())
                old = cert.read_bytes()
                original_key = key.read_bytes()
                hook = root / "cut.py"
                target = {"intent": intent, "cert": cert, "pem": pem, "marker": marker,
                          "pending": pending}.get(cut)
                hook.write_text("import os,runpy,signal,sys\n"
                                "script=sys.argv.pop(1)\n"
                                "def audit(event,args):\n"
                                f" if (event == 'os.rename' and args[1] == {str(target)!r}) or "
                                f"(event == 'os.remove' and args[0] == {str(intent)!r} and "
                                f"{cut!r} == 'intent-remove'): os.kill(os.getpid(),signal.SIGKILL)\n"
                                "sys.addaudithook(audit)\nrunpy.run_path(script,run_name='__main__')\n")
                data = [{"ifname": "eth0", "addr_info": [{"family": "inet", "local": "192.0.2.2"}]}]
                killed = subprocess.run(["python3", str(hook), str(HELPER), "--root", str(root),
                                         "--hostname", "q-fixture", "--ip-json", json.dumps(data)],
                                        env=env, check=False, capture_output=True)
                self.assertEqual(killed.returncode, -9, (cut, killed.stderr))
                for ip in ("192.0.2.2", "192.0.2.2", "192.0.2.3"):
                    tick = invoke(ip)
                    self.assertEqual(tick.returncode, 0, (cut, tick.stderr))
                    apply = invoke(ip, "--apply")
                    self.assertEqual(apply.returncode, 0, (cut, apply.stderr))
                self.assertNotEqual(cert.read_bytes(), old)
                self.assertEqual(key.read_bytes(), original_key)
                self.assertEqual(served.read_bytes(), pem.read_bytes())
                self.assertFalse(intent.exists())
                self.assertFalse(pending.exists())
                self.assertEqual(applied.read_text().strip(), hashlib.sha256(cert.read_bytes()).hexdigest())

    def test_first_mint_key_cut_recovers_and_reset_removes_transaction(self):
        data = json.dumps([{"ifname": "eth0", "addr_info": [{"family": "inet", "local": "192.0.2.7"}]}])
        hook = self.root / "cut.py"
        hook.write_text("import os,runpy,signal,sys\nscript=sys.argv.pop(1)\n"
                        "def audit(event,args):\n"
                        f" if event == 'os.rename' and args[1] == {str(self.key)!r}: "
                        "os.kill(os.getpid(),signal.SIGKILL)\n"
                        "sys.addaudithook(audit)\nrunpy.run_path(script,run_name='__main__')\n")
        killed = subprocess.run(["python3", str(hook), str(HELPER), "--root", str(self.root),
                                 "--hostname", "q-fixture", "--ip-json", data], check=False, capture_output=True)
        self.assertEqual(killed.returncode, -9, killed.stderr)
        self.assertFalse(self.key.exists())
        self.assertEqual(self.run_helper(hostname="q-fixture").returncode, 0)
        self.assertEqual(self.pem.read_bytes(), self.cert.read_bytes() + self.key.read_bytes())
        self.assertFalse((self.root / "etc/aryaos/.web-tls-publication").exists())
        reset = subprocess.run(["python3", str(HELPER), "--root", str(self.root), "--reset"],
                               check=False, capture_output=True)
        self.assertEqual(reset.returncode, 0, reset.stderr)
        self.assertFalse(any(path.exists() for path in (self.pem, self.cert, self.key, self.marker)))

    def test_operator_override_during_interrupted_publication_is_not_overwritten(self):
        self.run_helper()
        intent = self.root / "etc/aryaos/.web-tls-publication"
        hook = self.root / "cut.py"
        hook.write_text("import os,runpy,signal,sys\nscript=sys.argv.pop(1)\n"
                        "def audit(event,args):\n"
                        f" if event == 'os.rename' and args[1] == {str(self.pem)!r}: "
                        "os.kill(os.getpid(),signal.SIGKILL)\n"
                        "sys.addaudithook(audit)\nrunpy.run_path(script,run_name='__main__')\n")
        data = json.dumps([{"ifname": "eth0", "addr_info": [{"family": "inet", "local": "192.0.2.8"}]}])
        killed = subprocess.run(["python3", str(hook), str(HELPER), "--root", str(self.root),
                                 "--hostname", "aryaos-55ef", "--ip-json", data], check=False, capture_output=True)
        self.assertEqual(killed.returncode, -9, killed.stderr)
        self.assertTrue(intent.exists())
        self.pem.write_bytes(b"operator-owned-identity")
        result = subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                                 "--hostname", "aryaos-55ef", "--ip-json", data], check=False, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.pem.read_bytes(), b"operator-owned-identity")
        self.assertTrue(intent.exists())
        reset = subprocess.run(["python3", str(HELPER), "--root", str(self.root), "--reset"],
                               check=False, capture_output=True)
        self.assertNotEqual(reset.returncode, 0)
        self.assertEqual(self.pem.read_bytes(), b"operator-owned-identity")

    def test_apply_record_cuts_retry_then_clear_pending(self):
        self.run_helper()
        pending = self.root / "etc/aryaos/.web-tls-pending"
        applied = self.root / "etc/aryaos/.web-tls-applied"
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        served = self.root / "served"
        manager = bin_dir / "systemctl"
        manager.write_text("#!/bin/sh\ncase \"$*\" in\n"
                           " 'is-active --quiet lighttpd.service') exit 0;;\n"
                           " 'try-reload-or-restart lighttpd.service') cp \"$PEM\" \"$SERVED\";;\n"
                           " *) exit 99;;\nesac\n")
        manager.chmod(0o755)
        env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
                   PEM=str(self.pem), SERVED=str(served))
        data = json.dumps([{"ifname": "eth0", "addr_info": [{"family": "inet", "local": "192.0.2.7"}]}])
        for cut in ("applied", "pending-remove"):
            with self.subTest(cut=cut):
                pending.write_text(hashlib.sha256(self.cert.read_bytes()).hexdigest() + "\n")
                applied.unlink(missing_ok=True)
                hook = self.root / "cut.py"
                hook.write_text("import os,runpy,signal,sys\nscript=sys.argv.pop(1)\n"
                                "def audit(event,args):\n"
                                f" if (event == 'os.rename' and args[1] == {str(applied)!r} and {cut!r} == 'applied') or "
                                f"(event == 'os.remove' and args[0] == {str(pending)!r} and {cut!r} == 'pending-remove'): "
                                "os.kill(os.getpid(),signal.SIGKILL)\n"
                                "sys.addaudithook(audit)\nrunpy.run_path(script,run_name='__main__')\n")
                killed = subprocess.run(["python3", str(hook), str(HELPER), "--root", str(self.root),
                                         "--hostname", "aryaos-55ef", "--ip-json", data, "--apply"],
                                        env=env, check=False, capture_output=True)
                self.assertEqual(killed.returncode, -9, killed.stderr)
                self.assertTrue(pending.exists())
                self.assertEqual(self.run_helper().returncode, 0)
                retry = subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                                        "--hostname", "aryaos-55ef", "--ip-json", data, "--apply"],
                                       env=env, check=False, capture_output=True)
                self.assertEqual(retry.returncode, 0, retry.stderr)
                self.assertFalse(pending.exists())
                self.assertEqual(served.read_bytes(), self.pem.read_bytes())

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
        self.assert_factory_leaf()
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
        self.assertEqual(subprocess.run(command, check=False, capture_output=True).returncode, 0)
        self.pem.write_bytes(b"")
        self.assertNotEqual(subprocess.run(command, check=False, capture_output=True).returncode, 0)
        self.pem.write_bytes(b"invalid")
        self.assertNotEqual(subprocess.run(command, check=False, capture_output=True).returncode, 0)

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
                                check=False, capture_output=True, text=True)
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
        return subprocess.run(["bash", "-c", script], check=False, capture_output=True, text=True)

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
                                check=False, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.key.read_bytes(), before)
        self.assertFalse(self.pem.exists())


if __name__ == "__main__":
    unittest.main()
