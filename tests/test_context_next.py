import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_prompt_evidence as prompts
from benchmarks.benchmark_verified_repairs import remaining_cases
from contextvoyage import (
    engine,
    graph,
    java_compatibility,
    latency,
    query_plan,
    review_policy,
)
from contextvoyage import (
    snapshot_delta as delta,
)
from tests.test_service_links import installed


class Next(unittest.TestCase):
    def test_prompt(self):
        q = prompts.prompts("Update names (#34)", "Fix Cart.total and getSize\nSigned-off-by: Bob")
        self.assertEqual(q["anchor"], "Cart.total getSize")
        self.assertNotIn("Bob", q["detail"])
        self.assertEqual(prompts.prompts("just words", "")["anchor"], "just words")

    def test_hints(self):
        self.check_hints("Cart.py", "class Cart:\n    def total(self):\n        return 1\n")

    @unittest.skipUnless(installed("tree_sitter_java"), "Java grammar")
    def test_java_hints(self):
        self.check_hints("Cart.java", "class Cart {\n int total() { return 1; }\n}")

    def check_hints(self, filename, source):
        with TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
            root = Path(tmp)
            for folder in ("peer", "shop"):
                (root / folder).mkdir()
                (root / folder / filename).write_text(source)
            engine.index(db, root, code=True, region_chunks=True)
            graph.restrict(db, ["shop"])
            for method, q in [
                (query_plan.qualified, "Cart::total"),
                (query_plan.identifiers, "inspect `total`"),
            ]:
                self.assertEqual([h["path"] for h in method(db, q)[0]], ["shop/" + filename])
            self.assertEqual(query_plan.bare_camel("Cart::getTotal"), [])

    def test_empty_scope(self):
        from unittest.mock import patch

        from contextvoyage import context

        with TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
            root = Path(tmp)
            (root / "source.py").write_text("def total(): return 1")
            engine.index(db, root, code=True)
            graph.restrict(db, ["missing"])
            with patch("contextvoyage.semantic.encode", side_effect=AssertionError):
                for mode in ("semantic", "hybrid", "rerank"):
                    self.assertEqual(context.search_code(db, "total", mode)["matches"], [])

    def test_review(self):
        rules = {"a": {}}
        train = [{"id": str(i), "rule": "a", "useful": False} for i in range(20)]
        holdout = [dict(row, id="b" + row["id"]) for row in train]

        def assess(rows):
            frozen = review_policy.shadow(rules, train, rows)
            return review_policy.verify(frozen, rules, train, rows)

        self.assertEqual(assess(holdout)["status"], "review_required")
        self.assertEqual(assess([])["blockers"]["a"], ["insufficient_ratings"])
        holdout[1].pop("useful")
        holdout[2]["useful"] = True
        self.assertEqual(assess(holdout)["blockers"]["a"], ["missing_ratings", "useful_hidden"])
        frozen = review_policy.shadow(rules, train, holdout)
        with self.assertRaises(ValueError):
            review_policy.verify(frozen, rules, train, [{**holdout[0], "id": "replaced"}, *holdout[1:]])
        frozen["rollback"] = {"a": {"suppress": True}}
        with self.assertRaises(ValueError):
            review_policy.verify(frozen, rules, train, holdout)

    def test_release(self):
        with self.assertRaisesRegex(ValueError, "release"):
            java_compatibility.check([], None, None, release=True)

    def test_oracles(self):
        for (n, start, end), moves in remaining_cases()["hanoi"]:
            towers = {p: [] for p in range(1, 4)}
            towers[start] = list(range(n, 0, -1))
            for a, b in moves:
                disk = towers[a].pop()
                self.assertTrue(not towers[b] or disk < towers[b][-1])
                towers[b].append(disk)
            self.assertEqual(towers[end], list(range(n, 0, -1)))

    def test_cutoff(self):
        hit = {"severity": 1, "samples": [50] * 3, "p95_us": [10000, 60000, 60000], "error_rate_delta": 0}
        alerts = [{"ranking": [hit]}]
        self.assertEqual(latency.corroborated(alerts), alerts)
        hit["samples"][2] = 49
        self.assertEqual(latency.corroborated(alerts), [])
        with self.assertRaises(ValueError):
            latency.batched_scan(None, None, 0)

    @unittest.skipUnless(installed("duckdb"), "DuckDB")
    def test_parity(self):
        import duckdb

        with TemporaryDirectory() as tmp, duckdb.connect() as db:
            path = Path(tmp) / "test.parquet"
            db.execute(
                """COPY (SELECT i*10000 AS startTimeMillis, 'svc' AS serviceName, 'op' AS operationName,
                IF(i<15,1000,6000) AS duration,NULL::INTEGER AS statusCode,i AS traceID,
                i AS spanID,NULL::BIGINT AS parentSpanID FROM range(61) t(i)) TO ? (FORMAT PARQUET)""",
                [str(path)],
            )
            expected = latency.scan(db, path)
            self.assertTrue(expected)
            self.assertEqual(latency.batched_scan(db, path), expected)


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.base, self.head, self.layer, self.target = [
            root / name for name in ("base", "head", "delta", "target")
        ]
        for i, path in enumerate((self.base, self.head)):
            with closing(sqlite3.connect(path)) as db, db:
                engine.index(db, root)
                db.execute("INSERT INTO revisions VALUES('',?)", (str(i) * 40,))
                db.execute("CREATE TABLE payload(data BLOB)")
                db.execute("INSERT INTO payload VALUES(zeroblob(?))", (i * 12000,))
        self.expected = delta.create(self.base, self.head, self.layer)["head_sha256"]

    def test_roundtrip(self):
        for reverse in (False, True):
            base, head = (self.head, self.base) if reverse else (self.base, self.head)
            layer = self.layer.with_suffix(".reverse") if reverse else self.layer
            expected = delta.create(base, head, layer)["head_sha256"] if reverse else self.expected
            target = self.target.with_suffix(".reverse") if reverse else self.target
            delta.restore(base, layer, target, expected)
            self.assertEqual(target.read_bytes(), head.read_bytes())
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                delta.restore(base, layer, target, expected)

    def test_invalid(self):
        for base, expected in [(self.head, self.expected), (self.base, "0" * 64)]:
            with self.assertRaises(ValueError):
                delta.restore(base, self.layer, self.target, expected)
        original = self.layer.read_bytes()
        for invalid in (
            original[:20],
            original[:-2],
            original + b"!",
            original[:-1] + bytes([original[-1] ^ 1]),
        ):
            self.layer.write_bytes(invalid)
            with self.assertRaises(ValueError):
                delta.restore(self.base, self.layer, self.target, self.expected)
            self.assertFalse(self.target.exists())

    def test_sidecars(self):
        Path(str(self.target) + "-journal").touch()
        with self.assertRaises(ValueError):
            delta.restore(self.base, self.layer, self.target, self.expected)
        with closing(sqlite3.connect(self.base)) as db:
            db.execute("PRAGMA journal_mode=WAL")
        with self.assertRaises(ValueError):
            delta.validate(self.base)
