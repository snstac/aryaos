"""Check operator copy without starting services or invoking radio controls."""
import re
import subprocess
import sys
import unittest
from pathlib import Path

from scripts.test_cockpit_patch import patcher

ROOT = Path(__file__).resolve().parents[1]
STRIKE = re.compile(r'\b(?:emcon|manets?|lpi|lpd|ipv4ll|tactical|opsec|adversar\w*|contested)\b', re.I)
# Allow exact interfaces, and only in surfaces that document or consume them.
DOC_INTERFACES = re.compile(r'(?<![\w-])(?:/etc/aryaos/emcon|aryaos-ipv4ll(?:-apply\.service)?|(?:\.\./networking/|networking/)?(?:manet-ipv4ll|emcon)\.md|`emcon`)(?![\w-])')


class OperatorWordsTest(unittest.TestCase):
    def test_operator_documents_and_portal(self):
        docs = [*ROOT.joinpath('docs').rglob('*.md'), ROOT / 'CHANGELOG.md', ROOT / 'mkdocs.yml']
        portal = ROOT / 'shared_files/aryaos/html'
        files = docs + list(portal.glob('*.html')) + list(portal.joinpath('js').glob('*.js'))
        for path in sorted(files):
            relative = path.relative_to(ROOT).as_posix()
            if relative == 'docs/agent-handoff.md':  # engineering history, not operator guidance
                continue
            text = path.read_text()
            if path in docs:
                text = DOC_INTERFACES.sub('', text)
            hits = [f'{n}: {m[0]}' for n, line in enumerate(text.splitlines(), 1)
                    for m in STRIKE.finditer(line)]
            with self.subTest(path=relative):
                self.assertEqual(hits, [])

    def test_legacy_cockpit_labels(self):
        html = ('<h2>MANET fallback (IPv4LL)</h2>\n<h2>Radio control &amp; EMCON</h2>\n'
                '<button id="btn-emcon-toggle">Enable EMCON (radio silence)</button>')
        js = ('const on = /emcon:\\s*ON/i.test(out);\n'
              'btn.textContent = on ? "Disable EMCON (restore radios)" : "Enable EMCON (radio silence)";')
        for kind, old, labels in (
            ('html', html, ('Ethernet without DHCP', 'Radio control', 'Turn on radio silence')),
            ('js', js, ('Turn off radio silence', 'Turn on radio silence')),
        ):
            with self.subTest(kind=kind):
                new = patcher.apply_operator_copy(kind, old)
                for label in labels:
                    self.assertIn(label, new)
                self.assertEqual(patcher.apply_operator_copy(kind, new), new)
        self.assertIn('/emcon:\\s*ON/i', patcher.apply_operator_copy('js', js))
        self.assertIsNone(STRIKE.search(patcher.LAUNCHER_HTML))

    def test_radio_confirmation_keeps_the_warning(self):
        old = ('"Enable EMCON? This rfkill-blocks Wi-Fi and Bluetooth (the box goes radio-silent). " +\n'
               '        "Ethernet stays up. It persists across reboot until you disable it."')
        new = patcher.apply_operator_copy('js', old)
        for statement in ('Turn on radio silence?', 'turns off Wi-Fi and Bluetooth',
                          'disconnects their clients', 'Ethernet stays on.',
                          'Receivers keep running.', 'Radio silence stays on after a restart.'):
            self.assertIn(statement, new)
        self.assertIsNone(STRIKE.search(new))

    def test_cli_and_config_copy(self):
        directory = ROOT / 'shared_files/aryaos'
        radio = (directory / 'aryaos-radio').read_text()
        for line in radio.splitlines():
            if re.search(r'\b(?:echo|printf)\b', line):
                # This exact status prefix is parsed by older Cockpit packages.
                visible = re.sub(r'\bemcon: (?:ON|off) \(Radio silence\)', '', line)
                self.assertIsNone(STRIKE.search(visible), line)
        ipv4ll = (directory / 'aryaos-ipv4ll').read_text()
        for line in ipv4ll.splitlines():
            if 'print(' in line or line.lstrip().startswith('f"'):
                self.assertIsNone(STRIKE.search(line), line)
        self.assertIsNone(STRIKE.search((directory / 'aryaos-config.txt').read_text().replace('aryaos-ipv4ll', '')))

    def test_ethernet_help(self):
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'shared_files/aryaos/aryaos-ipv4ll'), '--help'],
                                check=True, text=True, capture_output=True)
        self.assertIn('Ethernet without DHCP', result.stdout)
        self.assertIsNone(STRIKE.search(result.stdout.replace('aryaos-ipv4ll', '')))
