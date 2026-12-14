"""Display labels must not change the configured or displayed URL bytes."""

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.test_site_output import load_helper


class CoTTargetDisplayTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.helper = load_helper()
        for name, basename in (("CONFIG", "aryaos-config.txt"), ("BRIDGE", "cotbridge.ini")):
            patcher = patch.object(self.helper, name, Path(directory.name) / basename)
            patcher.start()
            self.addCleanup(patcher.stop)

    def output(self, url, *args):
        config = f'ARYAOS_COT_OUTPUT_URL="{url}"\n'
        self.helper.CONFIG.write_text(config)
        stdout = io.StringIO()
        with patch.object(sys, "argv", ["aryaos-site-output", *args]), contextlib.redirect_stdout(stdout):
            self.helper.main()
        self.assertEqual(self.helper.CONFIG.read_text(), config)
        self.assertFalse(self.helper.BRIDGE.exists())
        return stdout.getvalue()

    def test_site_output_status_keeps_raw_url_and_adds_label(self):
        url = "UDP+WO://239.2.3.1:6969/"
        self.assertEqual(json.loads(self.output(url)), {
            "ok": True, "url": url, "url_label": "ATAK Mesh SA (1-way)",
        })
        self.assertEqual(self.output(url, "--display"), f"TAK target: ATAK Mesh SA (1-way) — {url}\n")
        self.assertEqual(self.output("", "--display"), "TAK target: not set\n")

    def test_bundle_summary_keeps_mesh_url_but_withholds_private_urls(self):
        mesh = "udp+wo://239.2.3.1:6969"
        self.assertEqual(self.output(mesh, "--support-summary"), f"TAK target: ATAK Mesh SA (1-way) — {mesh}\n")
        private = "tls://not-a-real-pass@tak.example:8089"
        self.assertEqual(self.output(private, "--support-summary"), "TAK target: URL withheld\n")

    def test_target_label_table(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared_files/aryaos"))
        self.addCleanup(sys.path.pop, 0)
        from aryaos_cot_target import target_label

        cases = (
            ("udp+wo://239.2.3.1:6969", "ATAK Mesh SA (1-way)"),
            ("udp+ro://239.2.3.1:6969", "ATAK Mesh SA (receive-only)"),
            ("udp://239.2.3.1:6969", "ATAK Mesh SA (2-way)"),
            ("UDP+WO://239.2.3.1:6969/", "ATAK Mesh SA (1-way)"),
            ("udp+wo://239.2.3.2:6969", ""),
            ("udp+wo://239.2.3.1:6968", ""),
            ("udp+wo://239.2.3.1:6969/other", ""),
            ("udp+wo://239.2.3.1:6969?x=y", ""),
            ("tls://tak.example:8089", "TAK Server (tak.example)"),
            ("TCP://tak.example:8087/", "TAK Server (tak.example)"),
            ("tls://[2001:db8::1]:8089", "TAK Server (2001:db8::1)"),
            ("tls://[bad", ""),
            ("ssl://tak.example:8089", ""),
            ("not set", ""),
            ("", ""),
        )
        for url, expected in cases:
            with self.subTest(url=url):
                self.assertEqual(target_label(url), expected)
