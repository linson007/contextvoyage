"""Exercise the proposed editor callback through a real local Explore transaction."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from selector import scoped_selector
from contextvoyage import engine, graph
from contextvoyage.explore_session import EditScope
from contextvoyage.site_review import review_sites


class Selector(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        for name in ("alpha", "beta", "frozen", "gamma"):
            folder = self.root / name
            folder.mkdir()
            (folder / "work.py").write_text(
                '@broker.subscriber("job.dequeued") # Never pass this text to the model\ndef apply(item):pass\n'
            )
        engine.index(self.db, self.root, code=True)
        self.policy = EditScope(("frozen/",))
        self.reads = 0
        self.query = "job.dequeued"
        self.tool_inputs = []

    def read(self):
        self.reads += 1
        return graph.run_tool(
            self.db, "contextvoyage_explore", dict(query=self.query, sites="consumers"), root=self.root
        )

    def review(self, *answers, change=None):
        replies = iter(answers)

        def ask(policy, message, schema):
            text = json.dumps(message)
            self.assertNotIn("Never pass", text)
            self.assertNotIn("frozen/work.py", text)
            self.assertNotIn("job.dequeued", text)
            if not self.tool_inputs:
                self.assertEqual(set(message), {"relationship", "request"})
            else:
                self.assertEqual(set(message), {"relationship", "request", "lines"})
                self.assertTrue(all(set(r) == {"id", "at", "test_hint"} for r in message["lines"]))
            self.assertFalse(schema["additionalProperties"])
            self.tool_inputs.append(message)
            if change:
                change()
            return next(replies)

        select = scoped_selector("Review the queued jobs.", ask)
        return review_sites(self.read, select, scope=lambda: self.policy)

    def test_public_lines_only(self):
        selected = self.review({"scope": "only"}, {"rows": [3, 1]})
        self.assertEqual([x["path"] for x in selected.evidence], ["gamma/work.py", "alpha/work.py"])
        self.assertEqual((self.reads, len(self.tool_inputs)), (2, 2))

    def test_exclusion_uses_the_current_list(self):
        selected = self.review({"scope": "except"}, {"rows": [2]})
        self.assertEqual([x["path"] for x in selected.evidence], ["alpha/work.py", "gamma/work.py"])
        self.assertEqual(self.reads, 2)

    def test_empty_exclusion_abstains(self):
        self.assertEqual(self.review({"scope": "except"}, {"rows": []}).status, "abstained")
        self.assertEqual(self.reads, 1)

    def test_all_is_only_an_evidence_request(self):
        self.assertEqual(len(self.review({"scope": "all"}).evidence), 3)
        self.assertEqual((self.reads, len(self.tool_inputs)), (2, 1))

    def test_missing_static_evidence(self):
        self.assertEqual(self.review({"scope": "unavailable"}).status, "abstained")
        self.assertEqual((self.reads, len(self.tool_inputs)), (1, 1))
        self.query = "absent"
        self.assertEqual(self.review().status, "no_visible_matches")
        self.assertEqual((self.reads, len(self.tool_inputs)), (2, 1))

    def test_no_model_for_empty_policy_result(self):
        self.policy = EditScope(("alpha", "beta", "gamma", "frozen"))
        self.assertEqual(self.review().status, "protected_only")
        self.assertFalse(self.tool_inputs)

    def test_changed_edit_policy(self):
        with self.assertRaisesRegex(ValueError, "scope changed"):
            self.review({"scope": "all"}, change=lambda: setattr(self, "policy", EditScope(("beta",))))

    def test_changed_files(self):
        with self.assertRaisesRegex(ValueError, "Evidence changed"):
            self.review({"scope": "all"}, change=lambda: (self.root / "beta/work.py").write_text("pass\n"))

    def test_invalid_mode_ids_and_added_fields(self):
        for value in (None, True, {"scope": "other"}, {"scope": "all", "path": "bad"}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.tool_inputs = []
                self.review(value)
        for row in (
            {"rows": [True]},
            {"rows": [0]},
            {"rows": [1, 1]},
            {"rows": [4]},
            {"rows": "1"},
            {"rows": [], "write": True},
        ):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.tool_inputs = []
                self.review({"scope": "except"}, row)


if __name__ == "__main__":
    unittest.main()
