import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from contextvoyage import engine, graph, sync
from tests.support import INSTALLED


@unittest.skipUnless(INSTALLED, "Install compiler and language dependencies")
class CompilerScopeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / "shop"
        self.git("init", "-q", str(self.repo))
        self.db = sqlite3.connect(self.root / "test.sqlite")
        self.addCleanup(self.db.close)
        for name in ("client", "lib"):
            (self.repo / name).mkdir()
        (self.repo / "client/send.ts").write_text(
            'import {scale} from "@units"; export function send() {return scale(2)}'
        )
        (self.repo / "tsconfig.json").write_text('{"compilerOptions":{"paths":{"@units":["lib/units"]}}}')
        (self.repo / "client/tsconfig.json").write_text("{}")
        self.units = self.repo / "lib/units.ts"
        self.units.write_text("export function scale(n: number) { return n*2 }")
        self.commit()

    def git(self, *args):
        subprocess.run(
            [
                "git",
                "-C",
                str(self.repo if self.repo.exists() else self.root),
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            check=True,
        )

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "snapshot")

    def calls(self):
        return self.db.execute("SELECT path,dst FROM edges WHERE rel='ts_calls'").fetchall()

    def test_auto_and_delete(self):
        result = engine.index(self.db, self.repo, True, typescript=True)
        self.assertNotIn("compiler_scope", result)
        self.assertEqual(graph.index_status(self.db)["compiler_scope"], "repository")
        self.assertEqual(self.calls(), [("client/send.ts", "typescript:lib/units.ts.scale")])
        with self.assertRaisesRegex(ValueError, "restricted"):
            graph.restrict(self.db, ["client"])
        self.units.unlink()
        self.commit()
        sync.refresh(self.db, self.repo, typescript=True)
        self.assertEqual(self.calls(), [])

    def test_disk_switch_and_reader(self):
        def refresh(scope="auto"):
            return engine.index(self.db, self.repo, typescript=True, compiler_scope=scope)

        refresh()
        self.assertTrue(self.calls())
        refresh("restricted")
        self.assertFalse(self.calls())
        refresh()
        self.assertEqual(graph.index_status(self.db)["compiler_scope"], "restricted")
        reader = sqlite3.connect(self.root / "test.sqlite")
        self.addCleanup(reader.close)
        graph.restrict(reader, ["client"])
        self.assertTrue(reader.execute("select 1 from files").fetchone())
        refresh("repository")
        self.assertTrue(self.calls())
        self.assertFalse(reader.execute("select 1 from edges").fetchone())
        self.assertFalse(reader.execute("select 1 from files").fetchone())
        self.git("init", "-q", "lib")
        with self.assertRaisesRegex(ValueError, "Nested checkout"):
            refresh()
        self.assertTrue(self.calls())

    def test_workspace(self):
        self.git("init", "-q", str(self.root / "second"))
        (self.root / "second/units.ts").write_text("export function scale() {return 0}")
        (self.repo / "other.ts").write_text(
            'import {scale} from "../second/units"; export function other(){return scale()}'
        )
        engine.index(self.db, self.root, typescript=True)
        self.assertEqual(graph.index_status(self.db)["compiler_scope"], "workspace")
        self.assertEqual(self.calls(), [("shop/client/send.ts", "typescript:shop/lib/units.ts.scale")])
        graph.restrict(self.db, ["shop"])
        self.assertTrue(self.calls())

    def test_legacy_and_selection(self):
        resolve = engine.resolve_compiler_scope
        self.assertEqual(resolve(self.repo, "auto", {"extractors": "old"}, False, True, set()), "restricted")
        self.assertEqual(resolve(self.repo, "auto", {}, True, False, set()), "restricted")
        with self.assertRaises(ValueError):
            resolve(self.repo, "repository", {}, True, False, set())
        with self.assertRaises(ValueError):
            resolve(self.root, "repository", {}, False, True, set())
        with self.assertRaises(ValueError):
            resolve(self.repo, "workspace", {}, False, True, set())
