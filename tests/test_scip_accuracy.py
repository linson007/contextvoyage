"""Separate native call predictions from compiler evidence at the same Git revision."""

import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from benchmarks import benchmark_scip_accuracy as accuracy
from contextvoyage import engine, graph, scip_manifest
from tests.support import INSTALLED
from tests.test_hub import commit
from tests.test_service_links import installed


class Accuracy(unittest.TestCase):
    def test_distinct_targets_per_line(self):
        expected = {("x", 1, "a"), ("x", 1, "b"), ("x", 2, "c")}
        result = accuracy.score(expected, {("x", 1, "a"), ("x", 2, "d"), ("x", 3, "c")})
        self.assertEqual((result["tp"], result["fp"], result["fn"]), (1, 1, 2))
        self.assertEqual(result["excluded_predictions"], 1)
        self.assertNotIn("false_positives", result)
        self.assertEqual(accuracy.score(expected, set(), True)["false_negatives"], sorted(expected))
        self.assertEqual(result["precision"], 0.5)
        self.assertEqual(result["recall"], 1 / 3)
        self.assertEqual(result["f1"], 0.4)
        self.assertIsNone(accuracy.score(expected, set())["precision"])
        with self.assertRaisesRegex(ValueError, "No comparable"):
            accuracy.score(set(), set())

    def fixture(self, name, source, definitions, references):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.root = home / "repo"
        self.root.mkdir()
        (self.root / name).write_text(source)
        self.head = commit(self.root, 1700000000)
        rows = []
        for role, sites in enumerate((references, definitions)):
            for line, token, symbol in sites:
                start = source.splitlines()[line].index(token)
                rows.append(
                    {"symbol": symbol, "range": [line, start, start + len(token)], "symbolRoles": role}
                )
        doc = {"relativePath": name, "occurrences": rows}
        (home / "export.json").write_text(json.dumps({"documents": [doc]}))
        self.manifest = home / "manifest.json"
        self.manifest.write_text(json.dumps(scip_manifest.bundle(home, [(".", self.head, "export.json")])))

    def check_call(self, line, language):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        result = engine.index(db, self.root, True, code=True, scip_manifest=self.manifest)
        self.assertFalse(result["errors"])
        self.assertEqual(db.execute("SELECT count(*) FROM scip_calls").fetchone()[0], 1)
        calls = graph.run(db, "references", node="scip:target", kind="callers")
        self.assertEqual([(r["source"], r["line"]) for r in calls["evidence"]], [("scip:caller", line)])
        expected, _ = accuracy.reference(db, language, self.head)
        return expected

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_typescript"), "Requires TS grammar")
    def test_typescript_and_tsx(self):
        source = """class Api { buy() {} }
export const run = (api: Api) => {
  api.buy();
  const reference = api.buy;
  [1].map(() => api.buy());
  api.buy();
};
"""
        for extension in ("ts", "tsx"):
            with self.subTest(extension=extension):
                self.fixture(
                    "shop." + extension,
                    source,
                    [(0, "buy", "target"), (1, "run", "caller")],
                    [(i, "buy", "target") for i in range(2, 6)] + [(5, "buy", "other")],
                )
                expected = self.check_call(3, "typescript")
                if extension == "ts":
                    self.assertEqual(expected, {("shop.ts", 3, "typescript:shop.ts.Api.buy")})

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_go"), "Requires Go grammar")
    def test_go_method_and_function_literal(self):
        source = """package shop
type Api struct{}
func (a *Api) Buy() {}
func Run(a *Api) {
    a.Buy()
    _ = a.Buy
    _ = func() { a.Buy() }
    _ = Count(1)
}
"""
        self.fixture(
            "shop.go",
            source,
            [(2, "Buy", "target"), (3, "Run", "caller")],
            [(i, "Buy", "target") for i in range(4, 7)] + [(7, "Count", "Count#")],
        )
        self.assertEqual(self.check_call(5, "go"), {("shop.go", 5, "go:shop.go.Api.Buy")})

    @unittest.skipUnless(INSTALLED, "Requires TypeScript compiler")
    def test_native_prediction_disagrees_with_export(self):
        source = """export function buy() {}
export function other() {}
export function run() { buy(); }
"""
        self.fixture(
            "shop.ts",
            source,
            [(0, "buy", "actual"), (1, "other", "target"), (2, "run", "caller")],
            [(2, "buy", "target")],
        )
        result = accuracy.benchmark(self.root, self.manifest, "typescript")
        self.assertEqual((result["tp"], result["fp"], result["fn"]), (0, 1, 1))
        commit(self.root, 1700000001)
        with self.assertRaisesRegex(ValueError, "revision"):
            accuracy.benchmark(self.root, self.manifest, "typescript")

    @unittest.skipUnless(
        shutil.which("javac") and installed("tree_sitter", "tree_sitter_java"), "Requires Java"
    )
    def test_java_invocation_start(self):
        source = """class Api {
  static void buy() {}
  void run() { Api
    .buy(); }
}
"""
        self.fixture("Api.java", source, [(1, "buy", "target"), (2, "run", "caller")], [(3, "buy", "target")])
        result = accuracy.benchmark(self.root, self.manifest, "java")
        self.assertEqual(result["tp"], 1)
        self.assertEqual(result["f1"], 1)
