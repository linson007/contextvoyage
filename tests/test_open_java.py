"""Exercise the snapshot replay without external repositories or a Java installation."""

import tempfile
import unittest
from pathlib import Path

from benchmarks import benchmark_open_java
from tests.test_hub import commit


class SnapshotReplay(unittest.TestCase):
    def test_common_base_independent_heads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            revisions = []
            for i in range(3):
                (root / "app.py").write_text(f"def value():\n    return {i}\n")
                revisions.append(commit(root, 1700000000 + i))
            changes = list(zip(revisions[1:], revisions))
            result = benchmark_open_java.views(root, changes, 2)
            self.assertEqual(result["base"], revisions[0])
            self.assertEqual([row["head"] for row in result["heads"]], revisions[1:])
            for row in result["heads"]:
                self.assertEqual(row["reindexed"], 1)
                self.assertEqual(row["mismatches"], [])
            with self.assertRaises(ValueError):
                benchmark_open_java.views(root, changes, 0)
