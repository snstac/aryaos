"""Inert, unprivileged dpkg conffile regression in a disposable root.

Never calls the complete factory-reset helper, apt, services, or the host dpkg DB.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "shared_files/aryaos/aryaos-factory-reset"


class RealDpkgConffileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="aryaos-inert-dpkg-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "root"
        (self.root / "var/lib/dpkg/updates").mkdir(parents=True)
        (self.root / "var/lib/dpkg/status").touch()
        self.pkgroot = self.base / "package"
        (self.pkgroot / "DEBIAN").mkdir(parents=True)
        (self.pkgroot / "etc/default").mkdir(parents=True)
        (self.pkgroot / "DEBIAN/control").write_text(
            "Package: aryaos-inert-reset-fixture\nVersion: 1.0-1\n"
            "Architecture: all\nMaintainer: Fixture <fixture@example.invalid>\n"
            "Description: inert conffile test only\n")
        (self.pkgroot / "DEBIAN/conffiles").write_text(
            "/etc/default/cotbridge\n/etc/default/unrelated\n")
        self.clean = b"FACTORY_DEFAULT=1\n"
        self.modified = b"FACTORY_DEFAULT=operator\n"
        (self.pkgroot / "etc/default/cotbridge").write_bytes(self.clean)
        (self.pkgroot / "etc/default/unrelated").write_bytes(b"OPERATOR_SAFE=1\n")
        self.deb = self.base / "inert.deb"
        subprocess.run(["dpkg-deb", "--build", str(self.pkgroot), str(self.deb)],
                       check=True, capture_output=True)
        self.install()
        self.target = self.root / "etc/default/cotbridge"
        self.target.write_bytes(self.modified)
        self.unrelated = self.root / "etc/default/unrelated"
        self.unrelated.write_bytes(b"OPERATOR_SAFE=changed\n")

    def install(self):
        return subprocess.run(
            ["dpkg", "--root=" + str(self.root), "--force-not-root",
             "--force-script-chrootless", "--force-confmiss", "--force-confnew",
             "-i", str(self.deb)], capture_output=True, text=True, timeout=20)

    def test_same_version_reinstall_preserves_modified_conffile_even_with_force_confnew(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.target.read_bytes(), self.modified)
        self.assertEqual(self.unrelated.read_bytes(), b"OPERATOR_SAFE=changed\n")
        status = subprocess.run(["dpkg-query", "--admindir=" + str(self.root / "var/lib/dpkg"),
                                 "-W", "-f=${Status} ${Version}", "aryaos-inert-reset-fixture"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(status.stdout, "install ok installed 1.0-1")

    def test_missing_managed_conffile_restores_packaged_bytes_and_preserves_unrelated(self):
        self.target.unlink()
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.target.read_bytes(), self.clean)
        self.assertEqual(self.unrelated.read_bytes(), b"OPERATOR_SAFE=changed\n")

    def test_bundle_builder_uses_packaged_bytes_not_stage_modified_etc(self):
        package_dir = self.base / "debs"
        package_dir.mkdir()
        bundle_root = self.base / "bundle-root"
        (bundle_root / "var/lib/dpkg/updates").mkdir(parents=True)
        (bundle_root / "var/lib/dpkg/status").touch()
        # Construct four inert .debs with real conffile metadata and dpkg state.
        for name in ("adsbcot", "dronecot", "gutcheck", "cotbridge"):
            root = self.base / ("pkg-" + name)
            (root / "DEBIAN").mkdir(parents=True)
            (root / "etc/default").mkdir(parents=True)
            (root / "DEBIAN/control").write_text(
                f"Package: {name}\nVersion: 1.0-1\nArchitecture: all\n"
                "Maintainer: Fixture <fixture@example.invalid>\nDescription: inert only\n")
            (root / "DEBIAN/conffiles").write_text(f"/etc/default/{name}\n")
            (root / "etc/default" / name).write_bytes(("packaged-" + name + "\n").encode())
            deb = package_dir / (name + ".deb")
            subprocess.run(["dpkg-deb", "--build", str(root), str(deb)],
                           check=True, capture_output=True)
            result = subprocess.run(["dpkg", "--root=" + str(bundle_root),
                                     "--force-not-root", "--force-script-chrootless",
                                     "-i", str(deb)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            (bundle_root / "etc/default" / name).write_bytes(b"locally modified\n")
        bundle = self.base / "bundle-output"
        env = os.environ | {"DPKG_ADMINDIR": str(bundle_root / "var/lib/dpkg"),
                            "ARYAOS_GATEWAY_PACKAGE_DIR": str(package_dir),
                            "ARYAOS_GATEWAY_BUNDLE_DIR": str(bundle)}
        script = SOURCE.parents[2] / "scripts/bundle-gateway-defaults.sh"
        result = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(sorted(p.name for p in bundle.iterdir()),
                         ["adsbcot", "cotbridge", "dronecot", "gutcheck", "versions"])
        for name in ("adsbcot", "dronecot", "gutcheck", "cotbridge"):
            self.assertEqual((bundle / name).read_bytes(), ("packaged-" + name + "\n").encode())
            self.assertEqual((bundle_root / "etc/default" / name).read_bytes(), b"locally modified\n")
        self.assertFalse((bundle / "aiscot").exists())
        self.assertFalse((bundle / "gdlcot").exists())

    def run_fixture_reset_section(self, *, online=False, missing_bundle=False):
        # Execute ONLY the package-default section against this inert root.
        for name in ("adsbcot", "dronecot", "gutcheck"):
            (self.root / "etc/default" / name).write_bytes(b"changed\n")
        bundle = self.root / "usr/share/aryaos/defaults/gateway"
        bundle.mkdir(parents=True)
        for name in ("adsbcot", "dronecot", "gutcheck", "cotbridge"):
            (bundle / name).write_bytes(("packaged-" + name + "\n").encode())
        (bundle / "versions").write_text("".join(
            name + " 1.0-1\n" for name in ("adsbcot", "dronecot", "gutcheck", "cotbridge")))
        if missing_bundle:
            (bundle / "cotbridge").unlink()
        fixture_bin = self.base / "bin"
        fixture_bin.mkdir()
        for name, text in {
            "ping": "exit \"$FIXTURE_PING_RC\"",
            "dpkg-query": ("if [ \"$2\" = '-f=${Version}' ]; then echo 1.0-1; "
                           "elif [ \"$2\" = '-f=${Conffiles}' ]; then "
                           "printf '%s/%s %s\\n' \"$FIXTURE_DEFAULTS\" \"$3\" \"$(md5sum \"$FIXTURE_BUNDLE/$3\" | cut -d' ' -f1)\"; "
                           "else exit 1; fi"),
            "apt-get": "exit 99",
            "dpkg": "exit 0",  # Never touch the host database on recovery.
        }.items():
            path = fixture_bin / name
            path.write_text("#!/bin/sh\n" + text + "\n")
            path.chmod(0o755)
        source = SOURCE.read_text()
        section = source.split("# 2. Restore only the four managed gateway conffiles.", 1)[1].split("\n", 1)[1].split("# 3. Remove operator-uploaded", 1)[0]
        section = section.replace("/etc/default/", str(self.root / "etc/default") + "/")
        section = section.replace("${DEFAULTS}/gateway", str(bundle))
        section = section.replace("-o root -g root", "")  # fixture runs unprivileged
        env = os.environ | {"PATH": str(fixture_bin) + os.pathsep + os.environ["PATH"],
                            "FIXTURE_BUNDLE": str(bundle),
                            "FIXTURE_DEFAULTS": str(self.root / "etc/default"),
                            "FIXTURE_PING_RC": "0" if online else "1"}
        result = subprocess.run(["bash", "-euo", "pipefail", "-c", section],
                                env=env, capture_output=True, text=True, timeout=10)
        return result, bundle

    def test_offline_reset_section_restores_only_managed_defaults(self):
        result, bundle = self.run_fixture_reset_section()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for name in ("adsbcot", "dronecot", "gutcheck", "cotbridge"):
            self.assertEqual((self.root / "etc/default" / name).read_bytes(),
                             (bundle / name).read_bytes())
        self.assertEqual(self.unrelated.read_bytes(), b"OPERATOR_SAFE=changed\n")
        self.assertNotIn("reinstalled sensor package defaults", result.stdout)

    def test_missing_bundle_offline_fails_without_touching_operator_files(self):
        result, _ = self.run_fixture_reset_section(missing_bundle=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("warning: offline or missing gateway bundle", result.stderr)
        self.assertEqual(self.target.read_bytes(), self.modified)
        self.assertEqual(self.unrelated.read_bytes(), b"OPERATOR_SAFE=changed\n")
        self.assertNotIn("restored and verified", result.stdout)

    def test_failed_online_reinstall_restores_managed_originals_and_exits_nonzero(self):
        result, _ = self.run_fixture_reset_section(online=True, missing_bundle=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Sensor package reinstall failed", result.stderr)
        self.assertEqual(self.target.read_bytes(), self.modified)
        self.assertEqual(self.unrelated.read_bytes(), b"OPERATOR_SAFE=changed\n")
        self.assertNotIn("reinstalled and verified", result.stdout)


if __name__ == "__main__":
    unittest.main()
