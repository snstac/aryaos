"""Packaged Cockpit #24 compatibility with restored AryaOS service inventories."""
import importlib.machinery
import importlib.util
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCHER = ROOT / "shared_files/aryaos/patch-cockpit-aryaos-dp"
FIXTURE = ROOT / "scripts/fixtures/cockpit-position-services.js"
loader = importlib.machinery.SourceFileLoader("cockpit_position_patcher", str(PATCHER))
spec = importlib.util.spec_from_loader(loader.name, loader)
patcher = importlib.util.module_from_spec(spec)
loader.exec_module(patcher)


class PositionInventoryCompatibility(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "requires node")
    def test_mixed_rollback_inventory_shows_active_lincot_and_restarts_only_it(self):
        original = FIXTURE.read_text(encoding="utf-8")
        upgrade = getattr(patcher, "upgrade_position_services_js", lambda text: text)
        patched = upgrade(original)
        self.assertEqual(upgrade(patched), patched)
        script = patched + r'''
const assert = require("node:assert/strict");
let active = "lincot";
let loaded = ["lincot", "gutcheck"];
const cockpit = {spawn: (argv) => {
    const unit = argv.at(-1).replace(/\.service$/, "");
    if (argv[1] === "show") return Promise.resolve(loaded.includes(unit) ? "loaded" : "not-found");
    if (argv[1] === "is-active") return unit === active ? Promise.resolve("active") : Promise.reject(Error("inactive"));
    throw Error("unexpected manager command " + argv);
}};
(async () => {
    const mixed = 'AOS_SERVICES="cotbridge gpscot lincot gutcheck adsbcot"\n';
    const stale = 'AOS_SERVICES="cotbridge gutcheck adsbcot"\n';
    for (const inventory of [mixed, stale]) {
        const shown = await resolvedServiceList(inventory);
        assert.deepEqual(shown.filter((u) => u === "lincot" || u === "gutcheck"), ["lincot"]);
        const restart = ["systemctl", "try-restart", "--"].concat(await resolvedServiceList(inventory));
        assert.equal(restart.includes("lincot"), true);
        assert.equal(restart.includes("gutcheck"), false);
    }
    const absent = await resolvedServiceList("OTHER=keep\n");
    assert.deepEqual(absent.filter((u) => ["lincot", "gutcheck"].includes(u)), ["lincot"]);
    active = "gutcheck";
    const cutover = await resolvedServiceList(mixed);
    assert.deepEqual(cutover.filter((u) => ["lincot", "gutcheck"].includes(u)), ["gutcheck"]);
    const noPublisher = await resolvedServiceList('AOS_SERVICES="cotbridge adsbcot"\n');
    assert.deepEqual(noPublisher, ["cotbridge", "adsbcot"]);
})().catch((e) => { console.error(e); process.exitCode = 1; });
'''
        result = subprocess.run(["node", "-"], input=script, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
