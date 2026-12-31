"""Visible-only replay and planner invariants."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import benchmark_context, benchmark_planner, benchmark_shadow
from contextvoyage import context, engine, graph, query_plan, semantic


class Planner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        root = Path(tmp.name)
        for name, body in {
            "shop/api.py": "def cancel_order():\n    release_inventory()\ndef release_inventory():\n    pass\n",
            "ledger/money.py": "def retry_payment():\n    charge()\ndef charge():\n    pass\n",
            "shop/cost.py": "# Total Cost Ownership (TCO)\ndef compute_cost():\n    return 1\n",
        }.items():
            p = root / name
            p.parent.mkdir(exist_ok=True)
            p.write_text(body)
        engine.index(self.db, root, code=True, region_chunks=True)

    def locate(self, q, **opts):
        return graph.run(self.db, "locate_code", kind="planned", query=q, **opts)

    def test_compound_identifier(self):
        self.assertIn(("power", "set"), query_plan.compounds("power set"))
        self.assertNotIn(("power", "set"), query_plan.compounds("power and set"))
        self.assertNotIn(("power", "set"), query_plan.compounds("power, set"))

    def test_clause_coverage_and_bound(self):
        q = "Cancel order and retry payment"
        result = self.locate(q)
        self.assertFalse(result["plan"]["retried"])
        self.assertEqual([h["symbol"] for h in result["matches"][:2]], ["cancel_order", "retry_payment"])
        self.assertEqual(self.locate(q, limit=1)["plan"]["omitted"], [2])
        self.assertEqual(result["next_tool"], "file_at")
        keys = [query_plan.identity(h) for h in result["matches"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("lexical", result["matches"][0]["signals"])
        self.assertTrue(all(h["digest"] for h in result["matches"]))
        self.assertLessEqual(len(query_plan.clauses("apple and orange then pear, peach; melon")), 3)

    def test_private_fts_is_reused_then_closed(self):
        graph.restrict(self.db, ["shop"])
        seen = []
        original = context.SearchSession.visible_index

        def track(session):
            index = original(session)
            seen.append(index)
            return index

        with patch.object(context.SearchSession, "visible_index", track):
            self.locate("stock and billing")
            self.locate("stock and billing")
        self.assertEqual(len(seen), 4)
        self.assertIs(seen[0], seen[1])
        self.assertIsNot(seen[1], seen[2])
        for db in seen:
            with self.assertRaises(sqlite3.ProgrammingError):
                db.execute("SELECT 1")

    def test_scoped_retry_and_misses(self):
        graph.restrict(self.db, ["shop"])
        with patch.object(query_plan, "retry", wraps=query_plan.retry) as retry:
            response = self.locate("stock and billing")
        self.assertEqual(retry.call_count, 1)
        self.assertIn(2, response["plan"]["unmatched"])
        self.assertNotIn("ledger", json.dumps(response))
        self.assertIn("release_inventory", [h["symbol"] for h in response["matches"]])
        negative = self.locate("unicornbadger zebraquartz")
        self.assertEqual(negative["next_tool"], "search_code")
        self.assertEqual(negative["plan"]["unmatched"], [1])

    def test_no_retry_for_structured_inputs(self):
        with patch.object(query_plan, "retry", side_effect=AssertionError):
            for q in (
                "symbol:stock",
                "topic:stock",
                "GET /stock",
                "Unknown#stock",
                "shop/api.py:1",
                "symbol:cancel_order",
            ):
                self.assertEqual(
                    self.locate(q)["matches"],
                    graph.run(self.db, "locate_code", kind="context", query=q)["matches"],
                )
        with self.assertRaises(ValueError):
            self.locate("stock", mode="combined")

    def test_history_and_fallback(self):
        with self.db:
            self.db.execute("UPDATE chunks SET vector=x'00000000'")
            self.db.execute("INSERT INTO history VALUES('shop/api.py','abc',1,'cancel order confidential')")
        with patch.object(semantic, "encode", side_effect=semantic.Unavailable("offline")):
            response = self.locate("cancel order")
        self.assertEqual(response["fallback"], "semantic_unavailable")
        self.assertIn("history", response["matches"][0]["signals"])
        self.assertNotIn("confidential", json.dumps(response))
        with (
            patch.object(semantic, "encode", side_effect=ValueError("checksum")),
            self.assertRaisesRegex(ValueError, "checksum"),
        ):
            self.locate("cancel order")

    def test_acronym_scope(self):
        hints = [{"path": "shop/cost.py", "line": 2}]
        self.assertIn("tco", query_plan.expand(self.db, {"total", "ownership"}, hints))
        graph.restrict(self.db, ["ledger"])
        self.assertNotIn("tco", query_plan.expand(self.db, {"total", "ownership"}, hints))

    def test_compact_and_full(self):
        for compact in (True, False):
            req = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "locate_code",
                    "arguments": {
                        "kind": "planned",
                        "max_bytes": 2048,
                        "query": "retry payment and cancel order",
                    },
                },
            }
            reply = engine.dispatch(self.db, req, compact=compact)["result"]
            text = reply["content"][0]["text"]
            self.assertLessEqual(len(text.encode()), 2048)
            self.assertEqual(json.loads(text)["strategy"], "planned")
        rows = benchmark_shadow.locate(self.db, {"action": "planned", "query": "cancel order"}, "planned", [])
        self.assertEqual(rows[0]["method"], "cancel_order")

    def test_frozen_cases_honor_grants_and_controls(self):
        revision = "1" * 40
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO revisions VALUES('',?)", (revision,))
        graph.restrict(self.db, ["shop"])
        denied = "ledger/money.py::retry_payment@1"
        first = "shop/api.py::cancel_order@1"
        second = "shop/api.py::release_inventory@3"
        raw = json.dumps(
            [
                {
                    "query": "cancel order",
                    "task": "coding",
                    "id": str(i),
                    "revisions": {"": revision},
                    "gold_function_sites": sites,
                }
                for i, sites in enumerate(([[second, first]], [denied], []))
            ]
        ).encode()
        with self.assertRaisesRegex(ValueError, "checksum"):
            benchmark_context.frozen_cases(self.db, raw, "bad")
        cases, unavailable = benchmark_context.frozen_cases(self.db, raw, hashlib.sha256(raw).hexdigest())
        self.assertEqual(unavailable, ["1"])
        with self.db:
            rows = list(benchmark_context.retrieve(self.db, cases, ["planned"]))
        record = list(benchmark_context.per_case(rows, 5))
        self.assertEqual(record[0]["function_sites"]["found"], 1)
        self.assertEqual(record[1]["function_sites"]["targets"], 0)
        self.assertNotIn("shop/", str(record))

    def test_evaluation(self):
        rows = [
            {
                "system": "planned",
                "task": "coding",
                "ranked_files": ["a", "b"],
                "gold_files": gold,
                "latency_ms": i,
            }
            for i, gold in enumerate((["b"], ["a", "b", "c"], []))
        ]
        row = benchmark_context.evaluate(rows, 2)[0]
        self.assertEqual(row["files_feasible@2"], {"hits": 1, "total": 1})
        self.assertEqual(row["files_mrr@2"], 0.75)
        self.assertEqual(row["files_abstentions"]["hits"], 0)
        self.assertEqual(row["p95_ms"], 2)
        data = benchmark_planner.FIXTURE.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), benchmark_planner.DIGEST)
        self.assertEqual([len(p["cases"]) for p in json.loads(data).values()], [20] * 3)
        with self.assertRaisesRegex(ValueError, "Unavailable"):
            list(benchmark_planner.cases(self.db, next(iter(json.loads(data).values())), "issue"))
