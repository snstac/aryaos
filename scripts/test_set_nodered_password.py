#!/usr/bin/env python3
"""Node-RED behind one login, and no worldmap in the palette.

Drives the real shipped `aryaos-set-nodered-password` (stubs for `id` and
`systemctl`, first on PATH; nothing runs as root) against a
copy of the real shipped settings.js, then loads the result with node the way
Node-RED does (`require(settings.js)`) and checks that adminAuth and
httpNodeAuth carry the same user and hash.

The default test bcrypt is a stub module (deterministic, `$2y$08$` prefix) so
the suite runs on any runner with node. When a real bcryptjs is available
(ARYAOS_TEST_BCRYPTJS_DIR = a node_modules dir holding bcryptjs, or Node-RED's
own copy under /usr/lib/node_modules/node-red/node_modules), one more test
hashes with it and verifies the password against BOTH entries.
"""

from pathlib import Path
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import tempfile
import time
import unittest
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "shared_files/aryaos/aryaos-set-nodered-password"
SETTINGS = ROOT / "shared_files/node-red/settings.js"
POSTINST = ROOT / "packaging/aryaos-overlay/postinst"
FIRSTBOOT = ROOT / "shared_files/aryaos/aryaos-firstboot.sh"
VERIFY = ROOT / "scripts/verify-image.sh"
NR = ROOT / "shared_files/node-red"
NODE = shutil.which("node") or ""

OPERATOR_HASH = "$2b$08$" + "Q" * 53
STALE_HASH = "$2a$08$" + "S" * 53
LEGACY_LINE = (
    '    //httpNodeAuth: {user:"user",pass:"$2a$08$zZWtXTja0fB1pzD4sHCMyOC'
    'MYz2Z6dNbM6tl8sJogENOMcxWV9DN."},'
)
# The Maps tab and its nodes (worldmap x2, ui_worldmap, tak2wm, links, ...).
REMOVED_MAPS_IDS = (
    "9c4ba3cbc4bd87fa", "134821138a2acfc2", "21fbad99be695a04",
    "2934adb02aeb8158", "37a3c25966f0b291", "3ffffc180cc204dd",
    "41bb4c5c359af191", "605314ea7983779d", "828d600baacf7776",
    "c63bb0b151b470de", "d15baed95c725e8c", "da9ab22b6c479887",
)
ACTIVE_RE = re.compile(r"^[ \t]*httpNodeAuth:.*$", re.M)
UI_BLOCK_RE = re.compile(r"^    // aryaos-ui-io-auth:.*?^    },$", re.M | re.S)
STOCK_UI_LINE = '    //ui: { path: "ui" },'

# Calls the shipped ui.ioMiddleware the way socket.io does: (socket, next).
IO_HARNESS = r"""
const s = require(process.argv[2]);
const cases = JSON.parse(process.argv[3]);
const out = cases.map((hdr) => {
  let res = "pending";
  const headers = hdr === null ? {} : { authorization: hdr };
  s.ui.ioMiddleware({ request: { headers } }, (err) => {
    res = err ? "deny" : "allow";
  });
  return res;
});
process.stdout.write(JSON.stringify(out));
"""


def basic(user, pw):
    import base64

    return "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()

FAKE_BCRYPT = r"""
const crypto = require("crypto");
module.exports = {
  hashSync(pw, rounds) {
    const h = crypto.createHash("sha256").update(pw).digest("base64")
      .replace(/[^A-Za-z0-9]/g, "").slice(0, 53).padEnd(53, "Q");
    return "$2y$0" + rounds + "$" + h;
  },
  compareSync(pw, hash) {
    return module.exports.hashSync(pw, 8) === hash;
  },
};
"""


def _real_bcrypt_dir():
    for cand in (
        os.environ.get("ARYAOS_TEST_BCRYPTJS_DIR"),
        "/usr/lib/node_modules/node-red/node_modules",
    ):
        if cand and (Path(cand) / "bcryptjs").is_dir():
            return cand
    return None


def legacy_settings(admin_hash=OPERATOR_HASH, node_line=LEGACY_LINE,
                    ui_line=STOCK_UI_LINE):
    """settings.js as an image before this change shipped it: httpNodeAuth
    commented out (node_line), the stock commented ui line (ui_line), and
    the operator's own adminAuth hash."""
    text = SETTINGS.read_text().split("\n// AryaOS stock startup gate:", 1)[0]
    text = re.sub(ACTIVE_RE.pattern + r"\n", lambda _: node_line + "\n" if node_line else "", text, count=1, flags=re.M)
    text = re.sub(UI_BLOCK_RE.pattern + r"\n", lambda _: ui_line + "\n" if ui_line else "", text, count=1, flags=re.M | re.S)
    return re.sub(
        r'(adminAuth:.*?password:\s*")[^"]*(")',
        lambda m: m.group(1) + admin_hash + m.group(2),
        text,
        count=1,
        flags=re.S,
    )


@unittest.skipUnless(NODE, "node not installed")
class SetNodeRedPasswordTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nr-pass-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.calls = self.tmp / "calls.log"
        self.uid = self.tmp / "uid"
        self.uid.write_text("0\n")
        self._stub("id", f'cat "{self.uid}"')
        self._stub("systemctl", f'echo "systemctl $*" >> "{self.calls}"')

        self.modules = self.tmp / "nm"
        (self.modules / "bcryptjs").mkdir(parents=True)
        (self.modules / "bcryptjs/index.js").write_text(FAKE_BCRYPT)
        self.settings = self.tmp / "settings.js"
        shutil.copy(SETTINGS, self.settings)

    def _stub(self, name, body):
        p = self.bin / name
        p.write_text(f"#!/bin/sh\n{body}\n")
        p.chmod(0o755)

    def run_script(self, *args, stdin="", modules=None):
        env = dict(os.environ)
        env["PATH"] = f"{self.bin}:{env['PATH']}"
        env["ARYAOS_NODERED_SETTINGS"] = str(self.settings)
        env["ARYAOS_NODE_RED_MODULES"] = str(modules or self.modules)
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            input=stdin,
            text=True,
            capture_output=True,
            env=env,
            timeout=60,
        )

    def calls_log(self):
        return self.calls.read_text() if self.calls.exists() else ""

    def load(self):
        """Load settings.js exactly as Node-RED does (require)."""
        out = subprocess.run(
            [
                NODE,
                "-e",
                "const s=require(process.argv[1]);"
                "process.stdout.write(JSON.stringify("
                "{a:s.adminAuth,n:s.httpNodeAuth,st:s.httpStaticAuth||null,"
                "ui:s.ui?{path:s.ui.path,io:typeof s.ui.ioMiddleware}:null}))",
                str(self.settings),
            ],
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def active_node_auth_lines(self):
        return ACTIVE_RE.findall(self.settings.read_text())

    def assert_startup_blocked(self):
        r = subprocess.run([NODE, "-e", "require(process.argv[1])", str(self.settings)],
                           text=True, capture_output=True, timeout=10)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Node-RED credentials are not provisioned", r.stderr)

    def test_stock_cannot_load_before_provisioning(self):
        self.assert_startup_blocked()

    @unittest.skipUnless(os.environ.get("ARYAOS_TEST_NODE_RED_CLI"), "Node-RED CLI fixture not available")
    def test_node_red_login_html_is_not_protected_editor_api(self):
        cli = os.environ["ARYAOS_TEST_NODE_RED_CLI"]
        modules = _real_bcrypt_dir()
        self.assertIsNotNone(modules, "Node-RED CLI fixture requires real bcryptjs")
        self.tmp.joinpath("flows.json").write_text("[]\n")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        cmd = [NODE, cli, "--safe", "--port", str(port), "--userDir", str(self.tmp),
               "--settings", str(self.settings)]
        closed = subprocess.run(cmd, text=True, capture_output=True, timeout=15)
        self.assertNotEqual(closed.returncode, 0)
        self.assertIn("Node-RED credentials are not provisioned", closed.stdout + closed.stderr)

        password = "fixture-only-editor-password"
        r = self.run_script(stdin=password + "\n", modules=modules)
        self.assertEqual(r.returncode, 0, r.stderr)

        def request(path, data=None, headers=None):
            url = f"http://127.0.0.1:{port}/nr/{path}"
            try:
                with urlopen(Request(url, data, headers or {}), timeout=2) as response:
                    return response.status, response.read()
            except HTTPError as exc:
                with exc:
                    return exc.code, exc.read()

        with tempfile.TemporaryFile() as log, subprocess.Popen(cmd, stdout=log, stderr=log) as proc:
            try:
                deadline = time.monotonic() + 15
                while True:
                    try:
                        code, body = request("")
                        break
                    except (URLError, TimeoutError):
                        if proc.poll() is not None or time.monotonic() >= deadline:
                            log.seek(0)
                            self.fail(log.read().decode())
                        time.sleep(0.1)
                self.assertEqual(code, 200)
                self.assertIn(b"<title>Node-RED</title>", body)
                self.assertEqual(request("flows")[0], 401)
                code, body = request("auth/token", urlencode({
                    "client_id": "node-red-editor", "grant_type": "password", "scope": "*",
                    "username": "admin", "password": password,
                }).encode())
                self.assertEqual(code, 200)
                token = json.loads(body)["access_token"]
                self.assertEqual(request("flows", headers={"Authorization": "Bearer " + token})[0], 200)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

    def test_failed_provisioning_keeps_stock_locked(self):
        before = self.settings.read_bytes()
        r = self.run_script("--provision", modules=self.tmp / "absent")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("bcryptjs not found", r.stderr)
        self.assertEqual(self.settings.read_bytes(), before)
        self.assert_startup_blocked()
        self.assertEqual(self.calls_log(), "")

    def test_sync_locks_legacy_blank_credential_without_bcrypt(self):
        self.settings.write_text(legacy_settings(admin_hash=""))
        r = self.run_script("--sync-node-auth", modules=self.tmp / "absent")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "locked")
        self.assert_startup_blocked()
        self.assertEqual(self.calls_log(), "systemctl stop nodered.service\n")

    def test_sync_retires_blank_custom_credential_without_rewriting_custom_behavior(self):
        custom = legacy_settings(
            admin_hash="",
            node_line=f'    httpNodeAuth: {{user:"separate", pass:"{STALE_HASH}"}},',
            ui_line='    ui: { path: "custom", ioMiddleware: (socket, next) => next() },',
        )
        self.settings.write_text(custom)
        r = self.run_script("--sync-node-auth", modules=self.tmp / "absent")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "locked-custom")
        self.assertIn("Socket.IO protection not verified", r.stderr)
        self.assertEqual(self.settings.read_text(), custom.replace('password: ""', 'password: "ARYAOS_UNPROVISIONED"', 1))
        self.assertEqual(self.calls_log(), "systemctl stop nodered.service\n")

    def test_manual_set_rejects_whitespace_password(self):
        before = self.settings.read_bytes()
        r = self.run_script(stdin="        \n")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.settings.read_bytes(), before)
        self.assert_startup_blocked()

    def test_provision_is_unique_and_does_not_replace_operator_password(self):
        before = self.settings.read_bytes()
        first = self.run_script("--provision")
        self.assertEqual(first.returncode, 0, first.stderr)
        hash1 = self.load()["n"]["pass"]
        self.assert_same_credential(hash1)
        self.assertNotIn("systemctl", self.calls_log())
        self.settings.write_bytes(before)
        second = self.run_script("--provision")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertNotEqual(hash1, self.load()["n"]["pass"])
        self.assertEqual(self.run_script(stdin="owned-credential\n").returncode, 0)
        owned = self.settings.read_bytes()
        self.assertEqual(self.run_script("--provision").returncode, 0)
        self.assertEqual(owned, self.settings.read_bytes())

    def test_sync_preserves_custom_ui_and_existing_http_auth(self):
        text = legacy_settings(
            node_line=f'    httpNodeAuth: {{user:"separate", pass:"{STALE_HASH}"}},',
            ui_line='    ["u" + "i"]: { path: "custom", ioMiddleware: custom },',
        )
        self.settings.write_text('const custom = (socket, next) => next();\n' + text)
        before = self.settings.read_bytes()
        r = self.run_script("--sync-node-auth")
        self.assertIn("Socket.IO protection not verified", r.stderr)
        self.assertEqual(r.stdout.strip(), "custom-settings")
        self.assertEqual(before, self.settings.read_bytes())
        self.assertEqual(self.calls_log(), "")

    def assert_same_credential(self, expected_hash):
        s = self.load()
        user = s["a"]["users"][0]
        self.assertEqual(user["password"], expected_hash)
        self.assertEqual(s["n"], {"user": user["username"], "pass": expected_hash})
        self.assertEqual(len(self.active_node_auth_lines()), 1)
        self.assertIsNone(s["st"])
        self.assertEqual(s["ui"], {"path": "ui", "io": "function"})
        self.assertEqual(self.settings.read_text().count("aryaos-ui-io-auth"), 1)

    def io_results(self, headers, modules=None):
        harness = self.tmp / "harness.js"
        harness.write_text(IO_HARNESS)
        r = subprocess.run(
            [NODE, str(harness), str(self.settings), json.dumps(headers)],
            text=True,
            capture_output=True,
            env={**os.environ, "NODE_PATH": str(modules or self.modules)},
            timeout=60,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    # --- set mode (Cockpit, first boot, zeroize) -------------------------

    def test_set_writes_one_hash_to_admin_and_node_auth(self):
        r = self.run_script(stdin="correct horse battery\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        s = self.load()
        new_hash = s["a"]["users"][0]["password"]
        self.assertRegex(new_hash, r"^\$2y\$08\$")
        self.assertNotEqual(new_hash, OPERATOR_HASH)
        self.assert_same_credential(new_hash)
        self.assertEqual(s["n"]["user"], "admin")
        self.assertIn("systemctl try-restart nodered.service", self.calls_log())
        self.assertEqual(stat.S_IMODE(self.settings.stat().st_mode), 0o640)

    def test_set_converts_legacy_commented_line(self):
        self.settings.write_text(legacy_settings())
        r = self.run_script(stdin="another-password\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        s = self.load()
        self.assertNotEqual(s["a"]["users"][0]["password"], OPERATOR_HASH)
        self.assert_same_credential(s["a"]["users"][0]["password"])
        self.assertNotIn("//httpNodeAuth", self.settings.read_text())

    def test_set_twice_keeps_single_node_auth_entry(self):
        self.assertEqual(self.run_script(stdin="first-password\n").returncode, 0)
        r = self.run_script(stdin="second-password\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        s = self.load()
        self.assert_same_credential(s["a"]["users"][0]["password"])

    def test_set_rejects_short_password_and_leaves_file(self):
        before = self.settings.read_bytes()
        r = self.run_script(stdin="short\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("at least 8", r.stderr)
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertEqual(self.calls_log(), "")

    def test_refuses_non_root(self):
        self.uid.write_text("1000\n")
        before = self.settings.read_bytes()
        for args, stdin in (((), "long-enough-pw\n"), (("--sync-node-auth",), "")):
            r = self.run_script(*args, stdin=stdin)
            self.assertEqual(r.returncode, 2)
            self.assertEqual(self.settings.read_bytes(), before)

    def test_rejects_unknown_argument(self):
        r = self.run_script("--bogus")
        self.assertEqual(r.returncode, 2)

    def test_dashboard_socket_middleware_checks_same_credential(self):
        pw = "Q-dashboard-pw"
        self.assertEqual(self.run_script(stdin=pw + "\n").returncode, 0)
        got = self.io_results([
            None,
            basic("admin", pw),
            basic("admin", pw + "x"),
            basic("other", pw),
            "Basic !!!",
            "Bearer " + pw,
            basic("", pw),
        ])
        self.assertEqual(
            got, ["deny", "allow", "deny", "deny", "deny", "deny", "deny"]
        )

    def test_dashboard_socket_middleware_denies_when_bcrypt_missing(self):
        pw = "Q-dashboard-pw"
        self.assertEqual(self.run_script(stdin=pw + "\n").returncode, 0)
        got = self.io_results([basic("admin", pw)], modules=self.tmp / "absent")
        self.assertEqual(got, ["deny"])

    @unittest.skipIf(_real_bcrypt_dir() is None, "real bcryptjs not available")
    def test_real_bcrypt_password_verifies_against_both_entries(self):
        mods = _real_bcrypt_dir()
        pw = "Q-test-passw0rd"
        r = self.run_script(stdin=pw + "\n", modules=mods)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = self.load()
        self.assert_same_credential(s["a"]["users"][0]["password"])
        check = subprocess.run(
            [
                NODE,
                "-e",
                "const b=require('bcryptjs');const s=require(process.argv[1]);"
                "const pw=process.argv[2];"
                "process.stdout.write(String(b.compareSync(pw,s.adminAuth.users[0].password)"
                "&&b.compareSync(pw,s.httpNodeAuth.pass)"
                "&&!b.compareSync(pw+'x',s.httpNodeAuth.pass)))",
                str(self.settings),
                pw,
            ],
            text=True,
            capture_output=True,
            env={**os.environ, "NODE_PATH": str(mods)},
            timeout=60,
        )
        self.assertEqual(check.stdout, "true", check.stderr)
        self.assertEqual(
            self.io_results([basic("admin", pw), basic("admin", "nope-nope")], mods),
            ["allow", "deny"],
        )

    # --- sync mode (overlay upgrade) -------------------------------------

    def test_sync_adds_node_auth_from_operator_hash(self):
        self.settings.write_text(legacy_settings())
        r = self.run_script("--sync-node-auth")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "changed")
        self.assert_same_credential(OPERATOR_HASH)
        self.assertEqual(
            self.calls_log().count("systemctl try-restart nodered.service"), 1
        )

    def test_sync_is_idempotent_and_does_not_restart(self):
        self.settings.write_text(legacy_settings())
        self.assertEqual(self.run_script("--sync-node-auth").returncode, 0)
        self.calls.unlink()
        before = self.settings.read_bytes()
        r = self.run_script("--sync-node-auth")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "unchanged")
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertEqual(self.calls_log(), "")

    def test_sync_inserts_when_no_node_auth_line_exists(self):
        self.settings.write_text(legacy_settings(node_line=""))
        self.assertNotIn("httpNodeAuth:", self.settings.read_text().replace(
            "//httpNodeAuth", ""))
        r = self.run_script("--sync-node-auth")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_same_credential(OPERATOR_HASH)

    def test_sync_preserves_independent_active_node_auth(self):
        stale = f'    httpNodeAuth: {{user:"old", pass:"{STALE_HASH}"}},'
        self.settings.write_text(legacy_settings(node_line=stale))
        r = self.run_script("--sync-node-auth")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "custom-settings")
        self.assertIn(stale, self.settings.read_text())
        self.assertIn("Socket.IO protection not verified", r.stderr)
        self.assertEqual(self.calls_log(), "")

    def test_sync_needs_no_stdin_or_bcrypt(self):
        self.settings.write_text(legacy_settings())
        r = self.run_script("--sync-node-auth", modules=self.tmp / "absent")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_same_credential(OPERATOR_HASH)

    def test_sync_adds_dashboard_socket_check_on_upgrade(self):
        self.settings.write_text(legacy_settings())
        self.assertIn(STOCK_UI_LINE, self.settings.read_text())
        r = self.run_script("--sync-node-auth")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(STOCK_UI_LINE, self.settings.read_text())
        self.assertEqual(
            UI_BLOCK_RE.search(self.settings.read_text()).group(0),  # type: ignore[union-attr]
            UI_BLOCK_RE.search(SETTINGS.read_text()).group(0),  # type: ignore[union-attr]
        )

    def test_sync_inserts_socket_check_when_no_ui_line(self):
        self.settings.write_text(legacy_settings(ui_line=""))
        r = self.run_script("--sync-node-auth")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_same_credential(OPERATOR_HASH)

    def test_sync_leaves_custom_ui_settings_and_warns(self):
        custom = '    ui: { path: "dash" },'
        self.settings.write_text(legacy_settings(ui_line=custom))
        r = self.run_script("--sync-node-auth")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Socket.IO protection not verified", r.stderr)
        text = self.settings.read_text()
        self.assertIn(custom, text)
        self.assertNotIn("aryaos-ui-io-auth", text)
        self.assertEqual(len(self.active_node_auth_lines()), 0)

    def test_sync_fails_without_admin_auth_and_leaves_file(self):
        self.settings.write_text("module.exports = {\n    uiPort: 1880,\n};\n")
        before = self.settings.read_bytes()
        r = self.run_script("--sync-node-auth")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertEqual(self.calls_log(), "")


class NodeRedShippedConfigTest(unittest.TestCase):
    def test_only_rtl_poll_nodes_and_group_references_are_removed(self):
        text = (NR / "aryaos_flows.json").read_text()
        for gone in ("24d11b12327e6147", "b36b3af7a720fa09"):
            self.assertNotIn(gone, text)
        nodes = {n["id"]: n for n in json.loads(text)}
        self.assertEqual(nodes["c694287e0ecfdb11"]["wires"], [["ab8919275dc5a1bb", "65b80260e6a12016"]])

    def test_image_only_disables_node_red_and_live_copy_keeps_settings(self):
        stage = ROOT / "stages/stage-node-red"
        image = (stage / "00-install/01-run-chroot.sh").read_text()
        live = (stage / "tasks/main.yml").read_text()
        self.assertRegex(image, r"(?m)^systemctl disable nodered\.service$")
        self.assertNotRegex(live, r"(?m)^    enabled:")
        self.assertIn('force: false', live.split('- name: Copy settings.js', 1)[1].split('\n\n', 1)[0])

    @unittest.skipUnless(shutil.which("systemctl"), "systemctl not installed")
    def test_image_command_disables_installable_unit_in_fake_root(self):
        image = ROOT / "stages/stage-node-red/00-install/01-run-chroot.sh"
        action = next(line.split()[1:] for line in image.read_text().splitlines() if line.startswith("systemctl "))
        with tempfile.TemporaryDirectory() as root:
            unit = Path(root) / "usr/lib/systemd/system/nodered.service"
            unit.parent.mkdir(parents=True)
            unit.write_text("[Service]\nExecStart=/bin/true\n[Install]\nWantedBy=multi-user.target\n")
            cmd = ["systemctl", "--root", root]
            subprocess.run(cmd + ["enable", unit.name], check=True, capture_output=True)
            subprocess.run(cmd + action, check=True, capture_output=True)
            result = subprocess.run(cmd + ["is-enabled", unit.name], text=True, capture_output=True)
            self.assertEqual(result.stdout.strip(), "disabled", result.stderr)

    def test_shipped_settings_node_auth_matches_admin_lock_sentinel(self):
        text = SETTINGS.read_text()
        admin = re.search(
            r'adminAuth:.*?username:\s*"([^"]*)".*?password:\s*"([^"]*)"', text, re.S
        )
        node = ACTIVE_RE.findall(text)
        self.assertEqual(len(node), 1, node)
        assert admin is not None
        self.assertEqual(admin.group(2), "ARYAOS_UNPROVISIONED")
        self.assertEqual(
            node[0].strip(),
            'httpNodeAuth: {user: "%s", pass: "%s"},' % admin.groups(),  # type: ignore[union-attr]
        )

    def test_script_ui_block_matches_shipped_settings(self):
        script = SCRIPT.read_text()
        quotes = "'" * 3
        block = script.split("UI_BLOCK = r" + quotes, 1)[1].split(quotes, 1)[0]
        shipped = UI_BLOCK_RE.search(SETTINGS.read_text())
        self.assertIsNotNone(shipped)
        self.assertEqual(block, shipped.group(0))  # type: ignore[union-attr]

    def test_postinst_syncs_node_auth_on_upgrade(self):
        text = POSTINST.read_text()
        self.assertIn("if ! /usr/local/sbin/aryaos-set-nodered-password --sync-node-auth; then", text)

    def test_firstboot_randomizes_through_the_same_script(self):
        text = FIRSTBOOT.read_text().split("# Stock settings refuse to load", 1)[-1].split("# Auto-configure", 1)[0]
        self.assertIn("/usr/local/sbin/aryaos-set-nodered-password --provision", text)
        self.assertNotIn("aryaos-lab", text)

    def test_verify_image_checks_node_auth_and_no_worldmap(self):
        text = VERIFY.read_text()
        self.assertIn("httpNodeAuth", text)
        self.assertIn(
            "forbid_path /home/node-red/.node-red/node_modules/"
            "node-red-contrib-web-worldmap",
            text,
        )

    def test_palette_has_no_worldmap(self):
        pkg = json.loads((NR / "package.json").read_text())
        self.assertNotIn("node-red-contrib-web-worldmap", pkg["dependencies"])
        lock = json.loads((NR / "package-lock.json").read_text())
        bad = [
            k
            for k in lock["packages"]
            if "worldmap" in k or k.endswith("/sockjs") or "websocket-driver" in k
        ]
        self.assertEqual(bad, [])

    def test_flows_drop_maps_tab_and_worldmap_nodes(self):
        flows = json.loads((NR / "aryaos_flows.json").read_text())
        types = {n["type"] for n in flows}
        self.assertFalse(types & {"worldmap", "ui_worldmap", "worldmap in",
                                  "worldmap out", "worldmap-tracks"})
        labels = {n.get("label") for n in flows if n["type"] == "tab"}
        self.assertEqual(
            labels, {"Dashboard", "I/O", "TFR", "TAK", "Recorder"}
        )
        # tak2wm (node-red-contrib-tak, no worldmap dependency) stays: it
        # feeds the TAK Users dashboard table.
        self.assertEqual(
            [n["z"] for n in flows if n["type"] == "tak2wm"], ["898f970d26b5049d"]
        )
        # No wire or link-node reference may point at a removed Maps-tab node.
        text = (NR / "aryaos_flows.json").read_text()
        for gone in REMOVED_MAPS_IDS:
            self.assertNotIn(gone, text)

if __name__ == "__main__":
    unittest.main(verbosity=2)
