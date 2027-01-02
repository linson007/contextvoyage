"""Immutable publication, compatibility, grant proofs and search ordering."""

import hashlib
import itertools
import random
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from contextvoyage import engine, graph, publish_index as publish, word_index
from tests.test_hub import commit


class CompactReplica(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.shards = []
        for i, name in enumerate(("ledger", "log")):
            root = self.base / str(i)
            service = root / name
            for part in ("open", "open2", "closed"):
                (service / part).mkdir(parents=True)
                (service / part / "task.py").write_text(
                    f"def run_{part}(x):\n    broker.publish('paid.{part}',x)\n"
                )
            commit(service, 1700000000 + i)
            self.shards.append(self.base / (name + ".sqlite"))
            with closing(sqlite3.connect(self.shards[-1])) as db:
                engine.index(db, root, git_mode=True, code=True)
        self.small = self.base / "packed.sqlite"
        self.plain = self.base / "plain.sqlite"

    def publish(self):
        publish.publish(self.plain, self.shards, strict=True)
        report = {}
        self.assertEqual(
            publish.publish(self.small, self.shards, strict=True, compact_words=True, report=report), 2
        )
        self.assertEqual(report["word_storage"], word_index.FORMAT)
        self.assertEqual(report["replica_bytes"], self.small.stat().st_size)

    def test_scoped_rank_and_decode(self):
        terms = ("reed", "blue", "red", "salt", "lake", "missing")
        rng = random.Random(91)
        nodes = ["Ω", "alpha", "β", "a_1", "ß", "Z", "a", "A", "🐦", "e\u0301", "é"]
        for shard in self.shards:
            with closing(sqlite3.connect(shard)) as db, db:
                paths = [p for (p,) in db.execute("SELECT path FROM files ORDER BY path")]
                db.executemany(
                    "INSERT OR IGNORE INTO words VALUES(?,?,?)",
                    [(rng.choice(paths), rng.choice(terms[:-1]), rng.choice(nodes)) for _ in range(120)],
                )
        self.publish()
        grants = [
            [],
            ["absent"],
            ["log"],
            ["ledger", "log"],
            ["ledger/open"],
            ["ledger/open2"],
            ["ledger", "ledger/open", "ledger"],
            ["ledger/open", "log/open"],
            ["log/open"] + [f"absent/{i}" for i in range(17)],
        ]
        for grant in grants:
            with closing(publish.reader(self.plain)) as live, closing(publish.reader(self.small)) as compact:
                for db in (live, compact):
                    engine.require_current_index(db)
                    graph.restrict(db, grant)
                self.assertFalse(word_index.enabled(live))
                self.assertTrue(word_index.enabled(compact))
                read = "SELECT * FROM words ORDER BY path,term,node"
                self.assertEqual(live.execute(read).fetchall(), compact.execute(read).fetchall(), grant)
                for size in (1, 2, 3, 4):
                    for parts in itertools.combinations(terms, size):
                        query = " ".join(parts)
                        self.assertEqual(
                            graph.search(live, query), graph.search(compact, query), (grant, query)
                        )
                for query in (
                    "reed reed",
                    "blue beta",
                    "paid open",
                    "reef " + " ".join(f"word{i}" for i in range(17)),
                ):
                    self.assertEqual(graph.search(live, query), graph.search(compact, query))
                self.assertEqual(
                    graph.list_files(live, query="task"),
                    graph.list_files(compact, query="task"),
                )

    def test_numeric_and_text_reads_share_the_same_grant_lifetime(self):
        self.publish()
        for size in (1, 16, 17):
            for event in (
                "INSERT INTO permitted VALUES('log/closed/')",
                "UPDATE permitted SET prefix='log/closed/' WHERE prefix='ledger/open/'",
                "DELETE FROM permitted",
                "UPDATE main.metadata SET value='changed' WHERE key='generation'",
                "UPDATE main.metadata SET value='repository' WHERE key='compiler_scope'",
            ):
                with self.subTest(size=size, change=event), closing(sqlite3.connect(self.small)) as db:
                    graph.restrict(db, ["ledger/open"] + [f"none/{i}" for i in range(size - 1)])
                    query = "SELECT DISTINCT path FROM words"
                    self.assertEqual(db.execute(query).fetchall(), [("ledger/open/task.py",)])
                    self.assertTrue(graph.search(db, "paid open"))
                    db.execute(event)
                    self.assertFalse(db.execute(query).fetchall())
                    self.assertFalse(db.execute("SELECT 1 FROM word_hits LIMIT 1").fetchone())
                    self.assertFalse(graph.search(db, "paid open"))
                    self.assertFalse(graph.search(db, "paid " + " ".join(f"extra{i}" for i in range(17))))
                    db.rollback()
                    self.assertEqual(db.execute(query).fetchall(), [("ledger/open/task.py",)])

    def test_routes_and_hidden_compiler_destinations(self):
        allowed = "ledger/src/main/java/Handler.java"
        setting = "ledger/src/main/resources/application.properties"
        hidden = "ledger/closed/task.py"
        with closing(sqlite3.connect(self.shards[0])) as db, db:
            db.executemany("INSERT INTO files VALUES(?, 'digest', NULL)", [(allowed,), (setting,)])
            for tag in ("java", "go", "typescript", "kotlin"):
                engine.store_edge(db, allowed, "current", "calls", f"value:{tag}:{hidden}.hiddenrate", 1)
            db.execute("INSERT INTO words VALUES(?,?,?)", (allowed, "hiddenroute", "route:GET /hiddenroute"))
            # The real resolver must mount the path from a different folder
            # during publication. Derived route_context rows are rebuilt.
            engine.store_edge(db, setting, "service", "context_path", "/privatefee", 1)
            for site in ("one", "two"):
                engine.store_edge(db, allowed, site, "handles", "route:GET /tax", 1)
                db.execute(
                    "INSERT INTO bindings VALUES(?,'route:GET /tax','http_route',?,1)", (allowed, site)
                )
            engine.store_edge(db, "ledger/open/task.py", "handler", "handles", "route:GET /sharedfee", 2)
        self.publish()
        narrow = ["ledger/src/main/java", "ledger/open"]
        wide = [*narrow, *(f"other/{i}" for i in range(17))]
        for grant in (narrow, wide, ["ledger"], [*narrow, "ledger/src/main/resources", "ledger/closed"]):
            with closing(publish.reader(self.plain)) as live, closing(publish.reader(self.small)) as compact:
                for db in (live, compact):
                    graph.restrict(db, grant)
                for term in ("hiddenrate", "privatefee", "hiddenroute", "sharedfee", "privatefee sharedfee"):
                    expected = graph.search(live, term)
                    self.assertEqual(graph.search(compact, term), expected, (grant, term))
                    if term == "sharedfee":
                        self.assertTrue(expected)
                    if term == "hiddenroute" or (
                        term in ("hiddenrate", "privatefee") and grant in (narrow, wide)
                    ):
                        self.assertFalse(expected)
                    if term in ("hiddenrate", "privatefee") and grant == ["ledger"]:
                        self.assertTrue(expected)
                        if term == "privatefee":
                            self.assertTrue(any(s.startswith("scoped-route:") for s in expected))
                compact.execute("DELETE FROM temp.permitted")
                self.assertFalse(graph.search(compact, "sharedfee"))

    def test_republish_and_atomic_rollback(self):
        self.publish()
        saved = self.small.read_bytes()
        with (
            patch.object(word_index, "build", side_effect=ValueError("decode failed")),
            self.assertRaisesRegex(ValueError, "decode failed"),
        ):
            publish.publish(self.small, self.shards[:1], compact_words=True)
        self.assertEqual(self.small.read_bytes(), saved)
        with closing(sqlite3.connect(self.small)) as db:
            with self.assertRaisesRegex(ValueError, "read-only"):
                engine.index(db, self.base / "0", git_mode=True)
        self.assertEqual(self.small.read_bytes(), saved)
        with closing(publish.reader(self.small)) as prior:
            prior.execute("BEGIN")
            self.assertTrue(word_index.enabled(prior))
            self.assertEqual(graph.index_status(prior)["files"], 6)
            publish.publish(self.small, self.shards[:1], strict=True)
            self.assertEqual(graph.index_status(prior)["files"], 6)
            self.assertTrue(graph.search(prior, "paid"))
            with closing(publish.reader(self.small)) as restored:
                self.assertFalse(word_index.enabled(restored))
                self.assertEqual(graph.index_status(restored)["files"], 3)
                self.assertTrue(graph.search(restored, "paid"))

    def test_same_checkout_cannot_swap_generation_before_copy(self):
        self.publish()
        prior = self.small.read_bytes()
        read = publish.reader
        for key, value in (
            ("generation", "replaced"),
            ("source_search", "0"),
            ("extractors", engine.KOTLIN_FORMAT + ":new"),
        ):
            reads = 0

            def reopen(path):
                nonlocal reads
                if path == self.shards[0]:
                    reads += 1
                    if reads == 2:
                        with closing(sqlite3.connect(path)) as writer, writer:
                            writer.execute("UPDATE metadata SET value=? WHERE key=?", (value, key))
                return read(path)

            with (
                self.subTest(key=key),
                patch.object(publish, "reader", side_effect=reopen),
                self.assertRaisesRegex(ValueError, "changed during publication"),
            ):
                publish.publish(self.small, self.shards[:1], compact_words=True)
            self.assertEqual(self.small.read_bytes(), prior)

    def test_rejected_shard_and_older_generation(self):
        self.publish()
        other = self.base / "rejected" / self.shards[1].name
        other.parent.mkdir()
        other.write_bytes(b"bad shard")
        before = hashlib.sha256(self.shards[0].read_bytes()).hexdigest()
        for compact in (True, False):
            report = {}
            self.assertEqual(
                publish.publish(self.small, [self.shards[0], other], report=report, compact_words=compact), 2
            )
            self.assertEqual(report["carried_forward"][0]["checkouts"], ["log/"])
            with closing(publish.reader(self.small)) as db:
                self.assertEqual(word_index.enabled(db), compact)
                graph.restrict(db, ["log/open"])
                self.assertTrue(graph.search(db, "paid"))
                self.assertFalse(graph.search(db, "closed"))
        self.assertEqual(hashlib.sha256(self.shards[0].read_bytes()).hexdigest(), before)
        with closing(sqlite3.connect(self.shards[0])) as db:
            with self.assertRaisesRegex(ValueError, "replica"):
                word_index.build(db)

    def test_changed_generation_and_scope_fail_closed(self):
        self.publish()
        for path in (self.plain, self.small):
            with closing(publish.reader(path)) as db:
                with self.assertRaisesRegex(ValueError, "exact folder"):
                    graph.restrict(db, ["ledger/open\x00suffix"])
        for key, value in (("generation", "new"), ("compiler_scope", "repository")):
            with closing(sqlite3.connect(self.small)) as db:
                graph.restrict(db, ["ledger/open"])
                self.assertTrue(graph.search(db, "paid"))
                db.execute("UPDATE main.metadata SET value=? WHERE key=?", (value, key))
                self.assertFalse(graph.search(db, "paid"))
                db.rollback()
