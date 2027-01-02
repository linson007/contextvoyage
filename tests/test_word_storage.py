"""Validate the read-only dictionary experiment against the real grant projections."""

import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_word_storage as layout
from contextvoyage import engine, graph


class ShadowWordTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.main = Path(folder.name) / "current"
        self.copy = Path(folder.name) / "shadow"
        with closing(sqlite3.connect(self.main)) as db:
            engine.initialize_schema(db)
            rows = [
                ("ui/button.ts", "pay", "typescript:api/private.ts.pay"),
                ("ui/button.ts", "pay", "typescript:ui/button.ts.pay"),
                ("web/ctx.py", "pay", "route:POST /pay"),
                ("ui/mobile/view.ts", "pay", "typescript:ui/other.ts.pay"),
                ("ui/mobile/view.ts", "pay", "typescript:ui/mobile/view.ts.pay"),
                ("ui/mobile/view.ts", "pay", "value:java:elsewhere/Order.pay"),
                ("ui/mobile/view.ts", "pay", "return:go:other/Go.Pay"),
                ("app%_/fees.py", "charge", "currency"),
                ("app%_/fees.py", "pay", "currency"),
                ("app%_/fees2.py", "charge", "currency"),
                ("app%_/fees.py", "pay", "order"),
                ("app1/fees.py", "pay", "different"),
                ("app%_1/fees.py", "pay", "sibling"),
                ("é/fees.py", "pay", "order"),
                ("é/fees.py", "charge", "method"),
            ]
            db.executemany("INSERT INTO words VALUES(?,?,?)", rows)
            db.commit()
        layout.shadow(self.main, self.copy)
        self.ranges = Path(folder.name) / "ranges"
        layout.shadow(self.main, self.ranges, "ranges")

    def compare(self, grants, fallback=False):
        for proof, path in [("sets", self.copy), ("ranges", self.ranges)]:
            for method in ("join", "scalar", "postings"):
                with closing(sqlite3.connect(self.main)) as active, closing(sqlite3.connect(path)) as alt:
                    graph.restrict(active, grants)
                    sql, args = layout.queries(alt, grants, method, proof=proof)
                    self.assertEqual(sql == layout.LEGACY, fallback, (grants, method, proof))
                    for terms in [("pay", "charge"), ("pay", "pay"), ("charge", "nope"), ("missing", "none")]:
                        expected = active.execute(layout.LEGACY, terms).fetchall()
                        self.assertEqual(alt.execute(sql, terms + args).fetchall(), expected)

    def test_scoped_rankings_duplicate_terms_and_ties(self):
        for grants in ([], ["absent"], ["app%_", "é"], ["app%_"], ["app%_", "app%_"]):
            self.compare(grants)

    def test_ranges_reject_shifted_intervals_even_with_equal_row_counts(self):
        with closing(sqlite3.connect(self.ranges)) as db:
            graph.restrict(db, ["app1"])
            original, sibling = [
                db.execute("SELECT p FROM paths WHERE path=?", (path,)).fetchone()[0]
                for path in ("app1/fees.py", "app%_1/fees.py")
            ]
            clause = "p BETWEEN ? AND ?"
            self.assertTrue(layout.ranges_equal(db, clause, (original, original)))
            self.assertFalse(layout.ranges_equal(db, clause, (sibling, sibling)))
            self.assertFalse(layout.ranges_equal(db, clause, (0, 0)))

    def test_retain_restricted_view_if_a_path_alone_would_expose_hidden_nodes(self):
        self.compare(["ui/mobile"], fallback=True)
        self.compare(["ui", "ui/mobile"], fallback=True)
        self.compare(["web"], fallback=True)
        for invalid in (["."], ["app%_/../ui"]):
            with closing(sqlite3.connect(self.copy)) as db, self.assertRaises(ValueError):
                layout.queries(db, invalid, "scalar")

    def test_posting_lists_keep_one_hit_per_node_and_distinct_term(self):
        for grants in ([], ["app%_", "é"], ["ui/mobile"], ["absent"]):
            for terms in [("pay",), ("pay", "pay", "charge"), ("charge", "missing", "pay") * 5]:
                with (
                    closing(sqlite3.connect(self.main)) as active,
                    closing(sqlite3.connect(self.copy)) as alt,
                ):
                    graph.restrict(active, grants)
                    sql, args = layout.queries(alt, grants, "postings", len(terms))
                    reference = layout.LEGACY.replace("?,?", ",".join(["?"] * len(terms)))
                    expected = active.execute(reference, terms).fetchall()
                    self.assertEqual(alt.execute(sql, terms + args).fetchall(), expected)
        for count in (0, 17):
            with self.assertRaises(ValueError):
                layout.postings("", count)
