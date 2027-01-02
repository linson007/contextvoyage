import argparse
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import benchmark_call_comparison as benchmark
from contextvoyage import engine, graph, ticket


class Ticket(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        for name in ("orders", "shipping"):
            (self.root / name).mkdir()
        self.file = self.root / "orders/api.py"
        self.file.write_text(
            '@app.post("/cancel")\nasync def cancel(order):\n'
            '    if order.status == "SENT":\n        raise TooLate()\n'
            "    if order.amount > 500:\n        require_approval(order)\n"
            '    await broker.publish(order, topic="old")\n'
        )
        (self.root / "shipping/listener.py").write_text(
            '@broker.subscriber("old")\ndef receive(event): pass\n'
            '@broker.subscriber("new")\ndef replacement(event): pass\n'
        )
        (self.root / "orders/map.contextvoyage.jsonl").write_text(
            '{"source":"alias:SHOP-7","relation":"alias","target":"capability:order cancellation"}\n'
            '{"source":"capability:order cancellation","relation":"implements","target":"route:POST /cancel"}\n'
            '{"source":"field:Order.units","relation":"requires","target":"type:integer"}\n'
        )
        self.assertFalse(engine.index(self.db, self.root, code=True)["errors"])
        self.parser = argparse.ArgumentParser()
        ticket.register(self.parser.add_subparsers(), lambda *a, **kw: None)

    def run_ticket(self, *args):
        return ticket.command(self.db, self.parser.parse_args(["ticket", *args]))

    def test_ticket(self):
        with patch("sys.stdin", io.StringIO("SHOP-7\nDo not enable order cancellation")):
            draft = json.loads(self.run_ticket("-", "--format", "json"))
        self.assertEqual(draft["aliases"][0]["capability"], "capability:order cancellation")
        self.assertNotIn("review", draft)
        self.assertEqual(draft["plan"]["intent"]["status"], "negated")
        report = json.loads(self.run_ticket("SHOP-7", "--rules", "--format", "json"))
        self.assertEqual(report["review"]["paths"], ["orders/api.py"])
        self.assertEqual(
            [(r["line"], r["target"]) for r in report["rules"]], [(3, "TooLate"), (5, "require_approval")]
        )
        self.assertIn("shipping", self.run_ticket("SHOP-7"))
        self.assertNotIn("<script>", self.run_ticket("<script>alert()</script>", "--format", "html"))

    def test_rename_and_permissions(self):
        args = ("change event", "--rename-topic", "topic:old", "topic:new", "--format", "json")
        count = self.db.total_changes
        data = json.loads(self.run_ticket(*args))["rename"]
        self.assertEqual(self.db.total_changes, count)
        self.assertEqual(data["before"][0]["line"], 1)
        self.assertEqual(data["after"][0]["line"], 3)
        graph.restrict(self.db, ["orders"])
        restricted = json.loads(self.run_ticket(*args))["rename"]
        self.assertEqual(restricted["before"] + restricted["after"], [])
        self.assertEqual(ticket.candidates(self.db, ["shipping/listener.py"])[0], [])

    def test_unknown_and_conflict(self):
        self.assertIn(
            "Compatibility unknown", self.run_ticket("amount", "--field", "field:x", "--new-type", "int")
        )
        self.assertIn(
            "type:integer", self.run_ticket("amount", "--field", "field:Order.units", "--new-type", "string")
        )
        with self.assertRaises(ValueError):
            self.run_ticket("amount", "--new-type", "number")
        with self.assertRaises(ValueError):
            self.run_ticket("rename", "--rename-topic", "topic:old", "topic:old")

    def test_refresh(self):
        self.file.write_text(
            "if check() > 3: raise Ignore()\nif x == dynamic: pass\nif x > 4: return_value = 1\n"
        )
        engine.index(self.db, self.root, code=True)
        self.assertEqual(ticket.candidates(self.db, ["orders/api.py"]), ([], []))
        self.assertRaises(ValueError, ticket.rename, self.db, "topic:old", "topic:new")
        with sqlite3.connect(":memory:") as fresh:
            self.addCleanup(fresh.close)
            engine.index(fresh, self.root, code=True)
            for db in (self.db, fresh):
                self.assertEqual(
                    db.execute("SELECT count(*) FROM edges WHERE rel='publishes'").fetchone(), (0,)
                )

    def test_dashboard_snapshot_and_validation(self):
        request = {"text": "SHOP-7", "rename_topic": ["topic:old", "topic:new"], "rules": True}
        bundle = ticket.dashboard(self.db, request)
        result = bundle["result"]
        self.assertEqual(result["rename"]["before"][0]["path"], "shipping/listener.py")
        self.assertEqual(result["rules"][0]["digest"], result["rename"]["publishers"][0]["digest"])
        self.assertIn("TooLate", bundle["markdown"])
        self.assertIn("topic:new", bundle["html"])
        for bad in (
            {"text": None},
            {"path": "private"},
            {"rules": 1},
            {"rename_topic": ["topic:x"]},
            {"remove": "topic:old"},
            {"conditions": [4]},
            {"output": "anything"},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ticket.dashboard(self.db, {**request, **bad})

    def test_limits_and_source_retention(self):
        long = self.run_ticket("SHOP-7 " + "details " * 90, "--format", "json")
        self.assertTrue(json.loads(long)["excerpt"])
        self.assertNotIn("review", json.loads(long))
        with self.assertRaises(ValueError):
            self.run_ticket("x" * 16385)
        engine.index(self.db, self.root, code=False)
        self.assertIn("source_unavailable", self.run_ticket("SHOP-7", "--rules"))
        self.assertIn("No implementation selected", self.run_ticket("AB-2"))

    def test_graphify_repeated_lines(self):
        spec = {
            "revision": "abc",
            "files": {"a.py": [[2, "py_calls", "python:b.py.f"], [7, "py_calls", "python:b.py.f"]]},
        }
        graph_data = {
            "built_at_commit": "abc",
            "nodes": [{"id": "f", "label": "f()", "source_file": "b.py"}],
            "links": [
                {
                    "relation": "calls",
                    "source_file": "a.py",
                    "source_location": "L2",
                    "target": "f",
                    "also_seen": [{"source_file": "a.py", "source_location": "L7"}],
                }
            ],
        }
        rows = benchmark.graphify(graph_data, spec)
        self.assertEqual(benchmark.metrics(spec["files"], rows)["exact_sites"], 2)
        graph_data["built_at_commit"] = "other"
        with self.assertRaises(ValueError):
            benchmark.graphify(graph_data, spec)

    def test_comparator(self):
        self.db.executescript("""
            CREATE TABLE repositories(head_commit);
            INSERT INTO repositories VALUES ('abc');
            CREATE TABLE graph_edges(source_node_id,target_node_id,call_lines_json,edge_type);
            INSERT INTO graph_edges VALUES ('a.py::f','b.py::Cls::f','[4,6]','calls');
        """)
        files = {"a.py": [[4, "py_calls", "python:b.py.Cls.f"], [6, "py_calls", None]]}
        rows = benchmark.repowise(self.db, {"files": files, "revision": "abc"})
        self.assertEqual(benchmark.metrics(files, rows)["precision"], 0.5)
        with self.assertRaises(ValueError):
            benchmark.repowise(self.db, {"files": files, "revision": "xyz"})
