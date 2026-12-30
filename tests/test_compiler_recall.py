"""Regression cases for compiler call coverage and access scopes."""

import importlib.util
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from depvoyage import engine, ts_analysis
from tests.support import INSTALLED


class CompilerRecall(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def write(self, path, body):
        file = self.root / path
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(body)
        return file

    def calls(self, language, relation):
        self.assertFalse(engine.index(self.db, self.root, **{language: True})["errors"])
        return set(self.db.execute("SELECT path,src,dst FROM edges WHERE rel=?", (relation,)))

    @unittest.skipUnless(shutil.which("go") and importlib.util.find_spec("tree_sitter_go"), "Go")
    def test_go_test_variants(self):
        self.write("shop/go.mod", "module example.org/shop\n")
        self.write("shop/old.go", "//go:build !go1.18\n\npackage shop\nfunc Run() {}")
        self.write("shop/api.go", "//go:build go1.18\n\npackage shop\nfunc Run() { Run(); helper() }")
        test = self.write("shop/api_test.go", "package shop\nfunc helper() { Run() }")
        self.write(
            "shop/ext_test.go", 'package shop_test\nimport "example.org/shop"\nfunc Check() { shop.Run() }'
        )
        calls = self.calls("go", "go_calls")
        self.assertEqual(len(calls), 3, calls)
        self.assertEqual(
            {path for path, _, _ in calls}, {"shop/api.go", "shop/api_test.go", "shop/ext_test.go"}
        )
        self.assertTrue(all(dst.endswith("api.go.Run") for _, _, dst in calls), calls)
        self.assertTrue(any(src == dst for _, src, dst in calls))
        test.unlink()
        self.assertEqual(self.calls("go", "go_calls"), {c for c in calls if c[0] != "shop/api_test.go"})

    @unittest.skipUnless(INSTALLED, "TypeScript")
    def test_scoped_imports_and_refresh(self):
        self.write("shop/lib/index.ts", "export {run} from './api';")
        self.write("shop/lib/api.ts", "export function run(): void { run(); }")
        manifest = self.write("shop/lib/package.json", '{"name":"@team/lib"}')
        consumer = """import {run} from '@team/lib';
import {run as deep} from '@team/lib/api';
export function a(){ run(); }
export function b(){ deep(); }"""
        self.write("shop/main.ts", consumer)
        self.write("other/main.ts", consumer)
        calls = self.calls("typescript", "ts_calls")
        self.assertEqual(len(calls), 3, calls)
        self.assertTrue(all(path.startswith("shop/") for path, _, _ in calls))
        self.assertEqual(len({dst for _, _, dst in calls}), 1)
        manifest.write_text('{"name":"@team/lib","exports":"./dist.js"}')
        self.assertEqual(self.calls("typescript", "ts_calls"), {c for c in calls if c[1] == c[2]})

    def test_duplicate_package_name(self):
        source = b'{"name":"@team/lib"}'
        files = {"a/package.json": source, "a/index.ts": b"", "b/package.json": source}
        self.assertEqual(ts_analysis.package_paths(files), {})

    @unittest.skipUnless(shutil.which("javac") and importlib.util.find_spec("tree_sitter_java"), "Java")
    def test_java_recursion(self):
        self.write("shop/App.java", "class App { void run() { run(); } }")
        ((path, src, dst),) = self.calls("java", "java_calls")
        self.assertEqual(src, dst)
        self.assertEqual(path, "shop/App.java")
