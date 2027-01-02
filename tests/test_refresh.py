"""Scope and identity controls for the filesystem refresh shortcut."""

import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from contextvoyage import engine, graph


class RefreshTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "shop"
        self.root.mkdir()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.lib = self.root / "fees.py"
        self.source = "def fee(x): return x * 2\ndef buy(x): return fee(x)\n"
        self.lib.write_text(self.source)
        self.query = "Who calls fee?"

    def check(self, **settings):
        result = engine.index(self.db, self.root, code=True, timings=True, **settings)
        with closing(sqlite3.connect(":memory:")) as fresh:
            engine.index(fresh, self.root, code=True, **settings)
            for table in ("edges", "bindings", "regions", "excerpts", "files", "words"):
                query = f"SELECT * FROM {table}"
                self.assertCountEqual(
                    self.db.execute(query).fetchall(), fresh.execute(query).fetchall(), table
                )

            def read(db):
                answer = graph.run(db, "contextvoyage_explore", query=self.query)
                return {k: answer[k] for k in ("status", "evidence", "matches", "snippets", "gaps")}

            self.assertEqual(read(self.db), read(fresh))
        return result["timings_ms"]

    def test_graph_facts_decide_whether_joins_are_needed(self):
        first = self.check()
        self.assertTrue(
            {"scan", "read", "hash", "extract_store", "join_python", "publish", "total"} <= first.keys()
        )
        self.assertNotIn("timings_ms", engine.index(self.db, self.root, code=True))
        for edit in [self.source + "# unrelated\n", self.source.replace("* 2", "* 3")]:
            self.lib.write_text(edit)
            self.assertNotIn("join_python", self.check())
        for edit in [
            "\n" + self.source,
            self.source.replace("fee", "price"),
            "def invalid(",
            self.source + '\ndef send(): broker.publish("fees", {})\n',
        ]:
            self.lib.write_text(edit)
            self.assertIn("join_python", self.check())
        listener = self.root / "listener.py"
        listener.write_text('@broker.subscriber("fees")\ndef listen(e): pass\n')
        self.assertIn("join_topics", self.check())
        self.lib.write_text(self.source)
        self.assertIn("join_topics", self.check())
        listener.unlink()
        self.assertIn("join_topics", self.check())
        self.lib.rename(self.root / "renamed.py")
        self.assertIn("join_python", self.check())

    def test_same_size_edit_with_restored_mtime_updates_callers(self):
        self.check()
        before = self.lib.stat()
        digest = self.db.execute("SELECT digest FROM files WHERE path='fees.py'").fetchone()
        self.lib.write_text(self.source.replace("return fee(x)", "return tax(x)"))
        os.utime(self.lib, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(self.lib.stat().st_size, before.st_size)
        self.assertEqual(self.lib.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertIn("join_python", self.check())
        self.assertNotEqual(
            self.db.execute("SELECT digest FROM files WHERE path='fees.py'").fetchone(), digest
        )

    def test_new_lookup_is_committed_together_with_a_whole_extractor_rebuild(self):
        def lookup():
            return self.db.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name='lookup'"
            ).fetchone()

        def rows():
            return {
                k: self.db.execute(f"SELECT * FROM {k}").fetchall()
                for k in ("files", "metadata", "words", "edges", "chunks")
            }

        with patch.object(engine, "clear", wraps=engine.clear) as clear:
            initial = engine.index(self.db, self.root, code=True, timings=True)
        self.assertIn("build_lookup", initial["timings_ms"])
        clear.assert_not_called()
        self.assertIsNotNone(lookup())
        self.assertNotIn("build_lookup", self.check())
        self.assertTrue(graph.search(self.db, "buy"))
        self.lib.write_text(self.source.replace("buy", "shipping"))
        (self.root / "catalog.py").write_text("def products(): return []\n")
        # Simulate the previous extractor at the same physical index version.
        self.db.execute(
            "UPDATE metadata SET value=replace(value,':columns3:',':columns2:') WHERE key IN ('extractors','filesystem_base')"
        )
        self.db.commit()
        before = rows()
        store = engine.store_file

        def stop_before_commit(db, path, *args, **kwargs):
            self.assertIsNone(lookup())
            store(db, path, *args, **kwargs)
            raise ValueError("interrupted")

        with patch.object(engine, "store_file", side_effect=stop_before_commit):
            with self.assertRaisesRegex(ValueError, "interrupted"):
                engine.index(self.db, self.root, code=True)
        self.assertEqual(before, rows())
        self.assertIsNotNone(lookup())
        self.assertTrue(graph.search(self.db, "buy"))
        self.assertFalse(graph.search(self.db, "shipping"))
        self.assertIn("build_lookup", self.check())
        self.assertFalse(graph.search(self.db, "buy"))
        self.assertTrue(graph.search(self.db, "shipping"))
        self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_incremental_replacements_keep_the_lookup_and_clear_old_terms(self):
        self.check()
        self.lib.write_text(self.source.replace("buy", "shipping"))
        with patch.object(engine, "clear", wraps=engine.clear) as clear:
            result = engine.index(self.db, self.root, code=True, timings=True)
        clear.assert_called_once_with(self.db, "fees.py")
        self.assertNotIn("build_lookup", result["timings_ms"])
        self.assertFalse(graph.search(self.db, "buy"))
        self.assertTrue(graph.search(self.db, "shipping"))

    def test_import_change_error_and_repair(self):
        self.check()
        caller = self.root / "caller.py"
        caller.write_text("from fees import fee\ndef buy_again(x): return fee(x)\n")
        self.assertIn("join_python", self.check())
        self.lib.write_text(self.source.replace("* 2", "* 8"))
        self.check()
        caller.write_text("from fees import other\ndef buy_again(x): return other(x)\n")
        self.assertIn("join_python", self.check())
        self.lib.unlink()
        self.check()
        self.lib.write_text(self.source)
        self.check()

    def test_whole_file_read_and_descriptor_lifetime(self):
        folder = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, folder)
        for data in (b"", b"\x00", bytes(range(256)) * 4097):
            self.lib.write_bytes(data)
            self.assertEqual(engine.refresh.read_source(folder, self.lib.name), data)
        fifo = self.root / "replaced.py"
        os.mkfifo(fifo)
        with patch.object(engine.refresh.os, "close", wraps=os.close) as closed:
            with self.assertRaisesRegex(ValueError, "Source type changed"):
                engine.refresh.read_source(folder, fifo.name)
            closed.assert_called_once()
            fd = closed.call_args.args[0]
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_link_targets_and_replacements_are_never_followed(self):
        elsewhere = self.root.parent / "outside"
        elsewhere.mkdir()
        secret = elsewhere / "hidden.py"
        secret.write_text("def hidden(): pass\n")
        (self.root / "linked.py").symlink_to(secret)
        (self.root / "subdir").symlink_to(elsewhere, target_is_directory=True)
        self.check()
        self.assertEqual(self.db.execute("SELECT path FROM files").fetchall(), [("fees.py",)])
        read = engine.refresh.read_source

        def replace(directory, name):
            self.lib.unlink()
            self.lib.symlink_to(secret)
            return read(directory, name)

        with patch.object(engine.refresh, "read_source", side_effect=replace):
            self.assertTrue(engine.index(self.db, self.root, code=True)["errors"])
        self.assertFalse(self.db.execute("SELECT * FROM edges").fetchall())

    def test_registry_special_cases(self):
        from contextvoyage import extractors

        for suffix, fn in extractors.REGISTRY.items():
            name = "example" + suffix if suffix.startswith(".") else suffix
            self.assertIs(extractors.handler("prefix/" + name), fn, name)
        self.assertFalse(extractors.supported("notes.jsonl"))
        self.assertFalse(extractors.supported("name.py.bak"))
