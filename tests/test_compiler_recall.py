"""Regression cases for compiler call coverage and access scopes."""

import importlib.util
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from contextvoyage import engine, ts_analysis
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

    @unittest.skipUnless(INSTALLED, "TypeScript")
    def test_config_aliases_overloads_collections_and_tags(self):
        config = self.write(
            "shop/tsconfig.json",
            """{
          // Local mappings, including a wildcard and a trailing comma.
          "compilerOptions":{"baseUrl":"./src","paths":{
            "@items/*":["./domain/*"],"@tag":["./tag"],"@outside":["../../other/hidden"],
          }}
        }""",
        )
        self.write(
            "shop/src/domain/item.ts",
            """export class Item {
    read(key: string): number;
    read(key: number): number;
    read(key: string | number) { return 1; }
}""",
        )
        self.write("shop/src/tag.ts", "export function tag(s: TemplateStringsArray) { return s; }")
        self.write("other/hidden.ts", "export function secret() {}")
        self.write(
            "shop/main.ts",
            """import {Item} from '@items/item';
import {tag} from '@tag';
import {secret} from '@outside';
export function run(items: Map<string, Item>) {
  items.get('id')?.read(1);
  tag`hello`;
  secret();
}""",
        )
        calls = self.calls("typescript", "ts_calls")
        self.assertEqual(
            {dst for _, _, dst in calls},
            {"typescript:shop/src/domain/item.ts.Item.read", "typescript:shop/src/tag.ts.tag"},
        )
        config.write_text('{"compilerOptions":{"paths":{"@items/*":["../other/*"]}}}')
        self.assertFalse(self.calls("typescript", "ts_calls"))
        config.unlink()
        self.assertFalse(self.calls("typescript", "ts_calls"))

    @unittest.skipUnless(INSTALLED, "TypeScript")
    def test_decorator_factory_retry(self):
        source = """function mark() {}
class Example {
  @((
    (): MethodDecorator => (_target, _key, descriptor) => mark()
  )())
  execute() { mark(); }
}"""
        file = self.write("shop/service.ts", source)
        calls = self.calls("typescript", "ts_calls")
        self.assertTrue(
            any(src.endswith(".Example.execute") and dst.endswith(".mark") for _, src, dst in calls)
        )
        file.write_text(source.replace("=> mark()", "=> ;"))
        self.assertTrue(engine.index(self.db, self.root, typescript=True)["errors"])

    @unittest.skipUnless(shutil.which("go") and importlib.util.find_spec("tree_sitter_go"), "Go")
    def test_generic_import_assertion_and_nested_calls(self):
        self.write("shop/go.mod", "module example.org/shop\n")
        self.write(
            "shop/lib.go",
            """package shop
import (
    ext "example.org/outside"
    "sync/atomic"
)
type Box[T any] struct {}
func (b *Box[T]) Open() {}
func New[T any]() *Box[T] { return nil }
type Store struct { *Box[*ext.Item] }
type Local struct {}
func (l *Local) Run() {}
func run(s *Store, ref *atomic.Pointer[Local]) {
    s.Open()
    New[*ext.Item]()
    item := ext.Load().(*Local)
    item.Run()
    ref.Load().Run()
    ext.Save(item)
    ext.Run()
}
""",
        )
        calls = self.calls("go", "go_calls")
        self.assertEqual({dst.split(".go.")[-1] for _, _, dst in calls}, {"Box.Open", "New", "Local.Run"})
        self.assertEqual(
            [
                r[0]
                for r in self.db.execute(
                    "SELECT line FROM edges WHERE rel='go_calls' AND dst LIKE '%.Local.Run' ORDER BY line"
                )
            ],
            [16, 17],
        )

    @unittest.skipUnless(shutil.which("javac") and importlib.util.find_spec("tree_sitter_java"), "Java")
    def test_imported_test_signatures(self):
        self.write(
            "shop/Check.java",
            """import org.assertj.core.api.ThrowableAssert.ThrowingCallable;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.times;
interface Repo { void send(); }
class Check {
  void expect(ThrowingCallable fn) {}
  void test(Repo repo) {
    expect(() -> repo.send());
    verify(repo, times(2))
      .send();
  }
}""",
        )
        calls = self.calls("java", "java_calls")
        self.assertEqual(
            {dst for _, _, dst in calls},
            {"java:shop/Check.java.Repo.send", "java:shop/Check.java.Check.expect"},
        )
        self.assertEqual(
            list(
                self.db.execute(
                    "SELECT line FROM edges WHERE rel='java_calls' AND dst LIKE '%.send' ORDER BY line"
                )
            ),
            [(8,), (10,)],
        )

    @unittest.skipUnless(shutil.which("javac") and importlib.util.find_spec("tree_sitter_java"), "Java")
    def test_recover_only_unambiguous_fluent_calls(self):
        self.write(
            "shop/Builder.java",
            """interface Builder {
  Builder name(String value);
  Builder enabled(boolean value);
  Builder choice(String value);
  Builder choice(Integer value);
}
class Use {
  void build(Builder builder, Missing dependency) {
    builder.name(dependency.unknown()).enabled(true);
    builder.name(dependency.unknown()).choice(dependency.unknown());
    builder.name(dependency.unknown()).enabled("wrong type");
  }
}""",
        )
        self.calls("java", "java_calls")
        self.assertEqual(
            list(self.db.execute("SELECT line FROM edges WHERE rel='java_calls' AND dst LIKE '%.enabled'")),
            [(9,)],
        )
        self.assertFalse(
            self.db.execute("SELECT 1 FROM edges WHERE rel='java_calls' AND dst LIKE '%.choice%'").fetchone()
        )

    @unittest.skipUnless(INSTALLED, "TypeScript")
    def test_git_reads_only_committed_config_and_does_not_retain_plugin_options(self):
        from tests.test_hub import commit

        shop = self.root / "shop"
        config = self.write(
            "shop/tsconfig.json",
            """{
          "compilerOptions": {
            "paths":{"@app":["./lib"]},
            "plugins":[{"name":"sample-plugin","settings":"private-value"}]
          }
        }""",
        )
        self.write("shop/lib.ts", "export function run() {}")
        self.write("shop/api.ts", "import {run} from '@app'; export function call() { run(); }")
        commit(shop, 1700000000)
        config.write_text("{}")

        def snapshot(db):
            self.assertFalse(engine.index(db, self.root, True, code=True, typescript=True)["errors"])
            self.assertFalse(db.execute("SELECT 1 FROM chunks WHERE path='shop/tsconfig.json'").fetchone())
            return list(db.execute("SELECT src,dst FROM edges WHERE rel='ts_calls'"))

        self.assertEqual(snapshot(self.db), [("typescript:shop/api.ts.call", "typescript:shop/lib.ts.run")])
        commit(shop, 1700000100)
        self.assertEqual(snapshot(self.db), [])
        fresh = sqlite3.connect(":memory:")
        self.addCleanup(fresh.close)
        self.assertEqual(snapshot(self.db), snapshot(fresh))

    @unittest.skipUnless(shutil.which("javac") and importlib.util.find_spec("tree_sitter_java"), "Java")
    def test_local_mockito_source_takes_precedence(self):
        self.write(
            "shop/org/mockito/Mockito.java",
            """package org.mockito;
public class Mockito { public static String verify(Object x) { return ""; } }""",
        )
        self.write(
            "shop/App.java",
            """import static org.mockito.Mockito.verify;
class App {
    void run() { verify(this).send(); }
    void send() {}
}""",
        )
        calls = self.calls("java", "java_calls")
        self.assertTrue(any(dst.endswith(".Mockito.verify") for _, _, dst in calls))
        self.assertFalse(any(dst.endswith(".App.send") for _, _, dst in calls))
