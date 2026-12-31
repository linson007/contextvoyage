import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from benchmarks.benchmark_layers import delta
from contextvoyage import context, engine, graph, latency, query_plan, vector_cache


class Followup(unittest.TestCase):
    def test_sustained_and_propagated(self):
        rows = [
            (svc, "/shop.CartService/Get", i, 10, 1000 if i == -1 else 5000, 0)
            for svc in ("frontend", "cart")
            for i in (-1, 0, 1)
        ]
        rows.extend([("rare", "op", i, 9, 1000, 9) for i in (-1, 0, 1)])
        rows.extend([("spike", "op", i, 30, 1000, 20 if i == 0 else 0) for i in (-1, 0, 1)])
        hits = latency.rank_windows(rows, [("frontend", "cart", 10)])
        self.assertEqual([h["service"] for h in hits], ["cart", "frontend"])
        self.assertEqual(hits[0]["rpc_interface"], "CartService")
        self.assertEqual(hits[1]["score"], hits[0]["score"] / 2)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = self.root / "base.db"
        for name in ("peer", "shop"):
            (self.root / name).mkdir()
            (self.root / name / "Cart.py").write_text("class Cart:\n    def total(self):\n        return 1\n")
        with closing(sqlite3.connect(self.base)) as db, db:
            engine.index(db, self.root, code=True, region_chunks=True)
            db.execute("UPDATE chunks SET vector=x'0000803F'")

    def test_xml_byte_order(self):
        text = '<?xml version="1.0" encoding="UTF-16"?>\n<project>é</project>'
        for encoding in ("utf-16-le", "utf-16-be"):
            raw = ("\ufeff" + text).encode(encoding)
            self.assertEqual(engine.source_text("pom.xml", raw), text)
            with self.assertRaises(UnicodeDecodeError):
                engine.source_text("pom.xml", raw[:-1])
            with self.assertRaises(UnicodeDecodeError):
                engine.source_text("demo.java", raw)
        with self.assertRaises(ValueError):
            engine.source_text("pom.xml", b"\xff\xfe\x00\x00")
        self.assertTrue(
            engine.source_text("pom.xml", b'<?xml version="1.0" encoding="ISO-8859-1"?>\xe9').endswith("é")
        )

    def test_owner_vote(self):
        hits = [
            {"path": name} for name in ("shop/Cart.java", "CartTests.java", "shop/Cart.go", "shop/Other.java")
        ]
        self.assertEqual(query_plan.owner_hints("fix Cart totals", hits), hits[:1])
        self.assertEqual(query_plan.owner_hints("fix cart totals", hits), [])

    def test_stronger(self):
        from benchmarks.benchmark_alerts import score

        weak = {"service": "peer", "severity": 1.5}
        strong = {"service": "shop", "severity": 2.0}
        rows = [{"at_ms": 0, "ranking": [weak]}, {"at_ms": 150000, "ranking": [weak, strong]}]
        self.assertEqual(score(rows, 300000, "shop")["outcome"], "early")
        self.assertEqual(score(latency.stronger(rows), 300000, "shop")["outcome"], "correct")
        self.assertEqual(score(latency.stronger(rows[:1]), 300000, "shop")["outcome"], "silent")
        self.assertEqual(len(rows[1]["ranking"]), 2)

    def test_members(self):
        with closing(sqlite3.connect(self.base)) as db:
            graph.restrict(db, ["shop"])
            hits, _ = query_plan.qualified(db, "please inspect Cart.total()")
            self.assertEqual([h["path"] for h in hits], ["shop/Cart.py"])

    def test_identifiers(self):
        (self.root / "peer/extra.py").write_text("def abc():\n    return 1  # alpha beta charlie\n")
        with closing(sqlite3.connect(self.base)) as db:
            engine.index(db, self.root, code=True, region_chunks=True)
            self.assertEqual(query_plan.identifiers(db, "alpha beta charlie")[0][0]["symbol"], "abc")
            self.assertEqual(query_plan.identifiers(db, "alpha beta cheese")[0], [])
            graph.restrict(db, ["shop"])
            self.assertEqual(query_plan.identifiers(db, "alpha beta charlie")[0], [])
            self.assertEqual(
                [h["path"] for h in query_plan.identifiers(db, "inspect total() here")[0]], ["shop/Cart.py"]
            )
            self.assertEqual(query_plan.identifiers(db, "inspect Hidden.total() here")[0], [])

    def test_vector_batch_boundaries(self):
        from array import array

        batches = []

        def encode(texts):
            batches.append(texts)
            return [array("f", [len(texts)]) for _ in texts]

        with (
            closing(sqlite3.connect(self.base)) as db,
            patch("contextvoyage.semantic.encode", side_effect=encode),
        ):
            db.execute("UPDATE chunks SET vector=NULL")
            context.embed(db)
            self.assertEqual(len(batches), 2)
            for batch in batches:
                self.assertEqual(len({text.split(" ")[0] for text in batch}), 1)
            self.assertEqual(db.execute("SELECT count(*) FROM chunks WHERE vector IS NULL").fetchone()[0], 0)

    def test_blind_scan(self):
        db = unittest.mock.Mock()
        db.execute.return_value.fetchone.return_value = (1000, 900001)
        with patch.object(latency, "investigate", return_value=[{"service": "cart"}]):
            self.assertEqual([r["at_ms"] for r in latency.scan(db, "sample")], [300000, 450000, 600000])
        db.execute.return_value.fetchone.return_value = (0, 450000)
        with patch.object(latency, "investigate", return_value=[{"service": "cart"}]):
            self.assertEqual(latency.scan(db, "sample")[0]["at_ms"], 150000)
        db.execute.return_value.fetchone.return_value = (1000, 4000000)
        with self.assertRaises(ValueError):
            latency.scan(db, "sample")

    def test_filtered_selector(self):
        from benchmarks.benchmark_mutations import select

        def choose(questions, tools):
            names = {tool["name"] for tool in tools}
            if questions[0].startswith("Read"):
                self.assertIn("file_at", names)
                return ["file_at"]
            self.assertEqual(names, {"search_code", "list_symbols", "locate_code"})
            return ["locate_code"]

        with (
            closing(sqlite3.connect(self.base)) as db,
            patch("benchmarks.benchmark_tool_choice.choose", side_effect=choose),
        ):
            graph.restrict(db, ["shop"])
            snippets, calls = select(db, "Cart.total()", filtered=True)
            self.assertEqual(calls, ["locate_code", "file_at"])
            self.assertEqual(list(snippets), ["shop/Cart.py"])
            self.assertIn("return 1", snippets["shop/Cart.py"])

    def test_layer_vectors(self):
        head = self.root / "head.db"
        (self.root / "peer/Cart.py").unlink()
        with closing(sqlite3.connect(head)) as db, db:
            engine.index(db, self.root, code=True, region_chunks=True)
            db.execute("UPDATE chunks SET vector=x'00000000'")
        result = delta(self.base, head, self.root / "layer.db", True)
        compact = delta(self.base, head, self.root / "compact.db", True, compact=True)
        self.assertEqual(result, compact)
        with closing(sqlite3.connect(self.root / "compact.db")) as db:
            self.assertEqual(
                [row[1] for row in db.execute("PRAGMA table_info(removed_chunks)")], ["path", "start"]
            )
        self.assertEqual(result["removed_files"], 1)
        self.assertGreater(result["removed_chunks"], result["added_chunks"])
        self.assertGreater(result["added_chunks"], 0)

    def test_grant_and_generation(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("requires optional numpy")
        cache = vector_cache.Cache(10240)

        def lookup(grant):
            with (
                closing(sqlite3.connect(self.base)) as db,
                cache.use(db),
                patch("contextvoyage.semantic.model", return_value=(np, None, None)),
            ):
                graph.restrict(db, grant)
                q = np.ones(1, dtype="f")
                self.assertIsNone(vector_cache.top(db, q, 10))
                db.execute("BEGIN")
                return vector_cache.top(db, q, 10)

        self.assertTrue(lookup(["shop"])[0][1][0].startswith("shop/"))
        self.assertTrue(lookup(["peer"])[0][1][0].startswith("peer/"))
        self.assertEqual(lookup([])[0][1][0], "shop/Cart.py")
        with closing(sqlite3.connect(self.base)) as db, db:
            db.execute("UPDATE metadata SET value='changed' WHERE key='generation'")
            db.execute("UPDATE chunks SET vector=x'00000000'")
        self.assertEqual(lookup(["shop"])[0][0], 0)
        cache = vector_cache.Cache(1)
        self.assertIsNone(lookup(["shop"]))
        self.assertEqual(len(cache.oversized), 1)
        with patch.object(cache, "build_lock") as lock:
            self.assertIsNone(lookup(["shop"]))
            lock.__enter__.assert_not_called()
        self.assertIsNone(lookup(["peer"]))
        self.assertEqual(len(cache.oversized), 2)
        with closing(sqlite3.connect(self.base)) as db, db:
            db.execute("UPDATE metadata SET value='another' WHERE key='generation'")
        self.assertIsNone(lookup(["shop"]))
        self.assertEqual(len(cache.oversized), 3)
