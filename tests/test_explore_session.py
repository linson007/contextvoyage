import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from contextvoyage import engine, graph
from contextvoyage.explore_session import ExploreSession, ReadContext, brief, citation_view


class PromptSession(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.file = self.root / "cost.py"
        self.code = "def rate(n): return n*2\ndef buy(n): return rate(n)\n"
        self.file.write_text(self.code)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        engine.index(self.db, self.root, code=True)
        self.context = ReadContext("shop", "version1", "searchable", "1")
        self.query = "Who calls rate?"
        self.count = 0
        self.reader = ExploreSession(self.request, capacity=2)

    def request(self, **args):
        self.count += 1
        if self.context is False:
            raise PermissionError
        return graph.run_tool(self.db, "contextvoyage_explore", args, root=self.root), self.context

    def ask(self):
        return self.reader.ask(query=self.query)

    def test_brief_is_a_projection_only(self):
        result = self.ask().answer
        original = json.dumps(result)
        small = brief(result)
        self.assertEqual(original, json.dumps(result))
        self.assertEqual(small["snapshot_info"], result["snapshot_info"])
        self.assertEqual(small["analysis"], result["analysis"])
        self.assertEqual(small["scope"], result["scope"])
        self.assertEqual(small["evidence"][0]["at"], "cost.py:2")
        self.assertEqual(small["evidence"][0]["relation"], result["evidence"][0]["relation"])
        self.assertLess(len(json.dumps(small)), len(original))
        self.assertEqual(small["file_digests"], {"cost.py": result["evidence"][0]["digest"]})
        distinct = [dict(path="foo:bar", line=2, digest="old"), dict(path="foo:bar", line=5, digest="new")]
        response = brief({"matches": distinct})
        self.assertEqual(response["file_digests"], {"foo:bar": "old"})
        self.assertEqual(response["matches"], [{"at": "foo:bar:2"}, {"at": "foo:bar:5", "digest": "new"}])

    def test_long_paths_stay_within_the_original_payload(self):
        from benchmarks.benchmark_explore_session import restore

        for prefix in ("folder/" * 27, "métier/" * 20):
            with self.subTest(prefix=prefix[:6]):
                rows = [dict(path=f"{prefix}x:{i}.py", line=34, digest="a" * 64) for i in range(5)]
                full = dict(evidence=rows)
                small = brief(full)
                self.assertFalse(small["file_digests"])
                self.assertEqual(restore(small), full)
                self.assertLess(len(json.dumps(small, separators=(",", ":"))), len(json.dumps(full)))
                # A frequently cited file pays for its entry even with a long escaped path.
                full["snippets"] = rows * 6
                small = brief(full)
                self.assertEqual(len(small["file_digests"]), 5)
                self.assertEqual(restore(small), full)

    def test_relation_view_keeps_only_visible_edges_and_matching_line_text(self):
        answer = self.ask().answer
        original = json.dumps(answer)
        view = citation_view(answer)
        self.assertEqual(json.dumps(answer), original)
        for key in ("status", "analysis", "gaps", "truncated", "source", "scope", "snapshot_info"):
            self.assertEqual(view[key], answer[key])
        self.assertEqual([row["at"] for row in view["sites"]], ["cost.py:2"])
        row = view["sites"][0]
        self.assertEqual(row["untrusted_line"], self.code.splitlines()[1])
        self.assertNotIn(self.code.splitlines()[0], str(view))
        link = row["links"][0]
        self.assertEqual(link["relation"], "calls")
        self.assertEqual(answer["evidence"][link["evidence_index"]]["target"], link["target"])
        also = dict(answer["evidence"][0], relation="other", conditional=True)
        second = citation_view(dict(answer, evidence=answer["evidence"] + [also]))
        self.assertEqual(len(second["sites"]), 1)
        self.assertTrue(second["sites"][0]["links"][1]["conditional"])
        self.assertEqual(second["sites"][0]["links"][1]["evidence_index"], 1)
        for change in (
            {"source": "omitted"},
            {"snippets": [dict(r, digest="old") for r in answer["snippets"]]},
        ):
            other = citation_view(dict(answer, **change))
            self.assertNotIn("untrusted_line", other["sites"][0])
        self.assertNotIn(
            "untrusted_line", str(citation_view(self.request(query=self.query, source="none")[0]))
        )

    def test_relation_view_withholds_on_ambiguous_stale_partial_or_unresolved_answers(self):
        answer = self.ask().answer
        for change in (
            {"status": "ambiguous"},
            {"status": "unresolved"},
            {"status": "no_visible_callers"},
            {"intent": "flow"},
            {"truncated": True},
            {"snapshot_info": {}},
            {"gaps": ["stale_repositories"]},
            {"gaps": ["uncertain_repositories"]},
            {"evidence": []},
        ):
            self.assertEqual(citation_view(dict(answer, **change))["sites"], [], change)
        self.file.write_text(self.code + "# changed\n")
        late = citation_view(self.ask().answer)
        self.assertEqual(late["sites"], [])
        self.assertIn("working_tree_changed", late["gaps"])
        self.assertIn("Refresh", late["next_step"])
        graph.restrict(self.db, ["excluded"])
        hidden = citation_view(self.request(query=self.query)[0])
        self.assertEqual(hidden["sites"], [])
        self.assertNotIn("cost.py", json.dumps(hidden))

    def test_every_call_revalidated_and_evidence_preserved(self):
        first = self.ask()
        again = self.ask()
        self.assertEqual(first.message["id"], again.message["same_as"])
        self.assertEqual(self.count, 2)
        self.assertEqual(again.answer["evidence"], first.answer["evidence"])
        self.assertEqual(again.message["gaps"], first.answer["gaps"])
        self.assertEqual(
            again.message["snapshot_info"]["analyzed_at"], again.answer["snapshot_info"]["analyzed_at"]
        )
        self.assertNotIn("cost.py", json.dumps(again.message))
        self.assertNotIn("rate", str(self.reader._seen))
        old = self.context
        self.context = False
        with self.assertRaises(PermissionError):
            self.ask()
        self.context = old
        self.assertIn("answer", self.ask().message)
        self.assertEqual(self.count, 4)

    def test_working_files_and_generation(self):
        self.ask()
        self.file.write_text(self.code + "# new\n")
        for _ in range(2):
            current = self.ask()
            self.assertIn("working_tree_changed", current.message["answer"]["gaps"])
            self.assertFalse(current.answer["snippets"])
        engine.index(self.db, self.root, code=True)
        self.assertIn("answer", self.ask().message)
        self.assertIn("same_as", self.ask().message)
        self.db.execute("UPDATE metadata SET value='changed' WHERE key='generation'")
        self.assertIn("answer", self.ask().message)
        self.db.execute("DELETE FROM metadata WHERE key='generation'")
        for _ in range(2):
            self.assertIn("answer", self.ask().message)

    def test_each_boundary_change_unknown_and_eviction(self):
        self.ask()
        for key in ("workspace", "grants", "retention", "edits"):
            self.context = replace(self.context, **{key: "next"})
            self.assertIn("answer", self.ask().message, key)
            self.assertIn("same_as", self.ask().message, key)
        self.reader.ask(query=self.query, source="none")
        self.reader.ask(query="buy")
        self.assertIn("answer", self.ask().message)
        self.reader.reset()
        self.assertIn("answer", self.ask().message)
        self.context = None
        for _ in range(2):
            self.assertNotIn("id", self.ask().message)

    def test_source_policy_and_scope_even_if_context_provider_missed_change(self):
        with closing(sqlite3.connect(":memory:")) as db:
            folder = self.root / "other"
            folder.mkdir()
            (folder / "code.py").write_text(self.code)
            engine.index(db, self.root, code=True)
            graph.restrict(db, ["other"])
            allow = True

            def read(**args):
                return graph.run_tool(db, "contextvoyage_explore", args, allow_source=allow), self.context

            session = ExploreSession(read)
            before = session.ask(query=self.query)
            self.assertTrue(before.answer["snippets"])
            self.assertIn("same_as", session.ask(query=self.query).message)
            allow = False
            after = session.ask(query=self.query)
            self.assertFalse(after.message["answer"]["snippets"])
            self.assertNotIn("cost.py", json.dumps(after.answer))
