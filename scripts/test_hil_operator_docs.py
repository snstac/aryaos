"""The bundled Air operator pages must not promise an absent gateway."""
from pathlib import Path
import unittest

DOCS = Path(__file__).resolve().parents[1] / "docs"
PAGES = (
    "troubleshooting.md", "admin/aryaos-site.md", "admin/cotbridge-lanes.md",
    "admin/index.md", "config/site-config.md", "deploy/relay-routing.md",
    "get-started/hardware.md", "operations/backup-restore.md",
    "reference/cli-helpers.md", "specs.md",
)


class OperatorDocsTests(unittest.TestCase):
    def test_bundled_pages_do_not_promise_gpscot(self):
        for page in PAGES:
            with self.subTest(page=page):
                self.assertNotIn("gpscot", (DOCS / page).read_text().lower())


if __name__ == "__main__":
    unittest.main()
