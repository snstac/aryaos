#!/usr/bin/env python3
"""Regression tests for local feed evidence, not destination delivery."""

import importlib.machinery
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


TOOL = Path(__file__).parents[1] / "shared_files/aryaos/aryaos-health"
LOADER = importlib.machinery.SourceFileLoader("aryaos_health_feed_evidence", str(TOOL))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
HEALTH = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(HEALTH)


class FeedEvidenceTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.app = "synthetic-feed"
        self.status = self.root / self.app / "status.json"
        self.state = {
            "LoadState": "loaded",
            "UnitFileState": "enabled",
            "ActiveState": "active",
        }
        self.local_health = {"state": "ok", "detail": "local feed running"}

    def load(self):
        result = HEALTH.load(self.app, 100, root=self.root, state=self.state)
        self.assertEqual(result["app"], self.app)
        self.assertEqual(result["service"], self.state)
        return result

    def write_status(self, emitted):
        self.status.parent.mkdir()
        self.status.write_text(json.dumps({
            "wall_t": 95,
            "health": self.local_health,
            "counters": {"emitted": emitted},
        }), encoding="utf-8")

    def assert_unknown_without_counters(self, result):
        self.assertEqual(result["health"]["state"], "unknown")
        self.assertNotIn("counters", result)

    def test_active_with_missing_status_has_no_counter_evidence(self):
        self.assert_unknown_without_counters(self.load())

    def test_active_with_unreadable_status_has_no_counter_evidence(self):
        self.write_status(0)
        with patch.object(
            Path, "read_text", autospec=True,
            side_effect=PermissionError("synthetic status read denied"),
        ) as read_text:
            result = self.load()
        read_text.assert_called_once_with(self.status)
        self.assert_unknown_without_counters(result)

    def assert_fresh_local_counter(self, emitted):
        self.write_status(emitted)
        result = self.load()
        self.assertEqual(result["age_s"], 5)
        self.assertEqual(result["health"], self.local_health)
        value = result["counters"]["emitted"]
        self.assertIs(type(value), int)
        self.assertEqual(value, emitted)

    def test_active_with_fresh_status_preserves_numeric_zero(self):
        self.assert_fresh_local_counter(0)

    def test_active_with_fresh_status_preserves_positive_counter(self):
        self.assert_fresh_local_counter(7)
