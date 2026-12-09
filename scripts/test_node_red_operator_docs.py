"""Keep the retired credential and obsolete navigation out of the manuals."""
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
LEGACY = 'aryaos' + '415'


class NodeRedOperatorDocsTest(unittest.TestCase):
    def test_retired_password_absent_from_node_red_material(self):
        for path in (ROOT / 'docs').rglob('*.md'):
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertFalse(LEGACY in path.read_text(encoding='utf-8').lower(),
                                 'Retired password found in the manual')

    def test_navigation_points_to_dedicated_page(self):
        site = (ROOT / 'docs/admin/aryaos-site.md').read_text()
        self.assertNotIn('## Node-RED admin password', site, 'Obsolete Site password section')
        guide = (ROOT / 'docs/node-red.md').read_text()
        self.assertIn('Cockpit > Node-RED', guide)
        self.assertIn('Set password and turn on', guide)
        for path in (ROOT / 'docs').rglob('*.md'):
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertIsNone(re.search(r'AryaOS Site\s*>\s*\*?Node-RED admin password', path.read_text()))
