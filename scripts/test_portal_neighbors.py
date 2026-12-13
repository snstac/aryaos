"""Missing neighbor data is a normal empty state, not a path for the UI."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).parents[1] / "shared_files/aryaos/cgi-bin/aryaos-neighbors"
LOADER = importlib.machinery.SourceFileLoader("aryaos_neighbors", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
assert SPEC is not None
NEIGHBORS = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(NEIGHBORS)


class NeighborCacheTests(unittest.TestCase):
    def test_missing_cache_does_not_expose_internal_path(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / "neighbors.json")
            output = io.StringIO()
            with mock.patch.object(NEIGHBORS, "CACHE_PATH", missing), contextlib.redirect_stdout(output):
                self.assertEqual(NEIGHBORS.main(), 0)
            payload = json.loads(output.getvalue().split("\n\n", 1)[1])
            self.assertEqual(payload["items"], [])
            self.assertNotIn(missing, json.dumps(payload))
            self.assertNotIn("Errno", json.dumps(payload))


if __name__ == "__main__":
    unittest.main()