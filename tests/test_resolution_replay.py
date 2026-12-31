"""Controls for the parser, caller and route gaps from the frozen evaluation."""

import hashlib
import json
import sqlite3
import unittest

from benchmarks import benchmark_frozen as replay
from benchmarks.benchmark_enterprise import targets
from contextvoyage import engine, graph, py_links
from tests.test_enterprise_validation import Workspace
from tests.test_java import INSTALLED
from tests.test_service_links import installed


class ParserTests(Workspace):
    @unittest.skipUnless(installed("tree_sitter_typescript"), "TypeScript grammar")
    def test_wildcard_type_exports_keep_original_source(self):
        source = """// λ
export type * from './types';
export type * as Items from './more';
router.get('/orders', list);
"""
        for path in ("file.ts", "file.tsx"):
            with self.subTest(path=path):
                result = engine.parse_file(path, source.encode())
                self.assertIsNone(result.error)
                self.assertEqual(result.source, source)
                self.assertTrue(any(row[2:] == ("route:GET /orders", 4) for row in result.edges))
        for bad in ("export type * from ;", "export type * from './a'; const v = ;"):
            self.assertTrue(engine.parse_file("file.ts", bad.encode()).error)

    @unittest.skipUnless(installed("tree_sitter_java"), "Java grammar")
    def test_marker_before_varargs_keeps_type_and_body(self):
        source = "class A {\n void f(int x, String @pkg.Marker... names) { log(names); }\n}\n"
        result = engine.parse_file("A.java", source.encode())
        self.assertIsNone(result.error)
        self.assertEqual(result.source, source)
        for bad in ("...", "... names, int more", "... names) { broken("):
            self.assertTrue(engine.parse_file("A.java", source.replace("... names", bad).encode()).error)


@unittest.skipUnless(INSTALLED, "JDK 17 and Java grammar")
class Initializers(Workspace):
    def test_distinct_callers_and_refresh(self):
        source = """class App {
    static { Cost.read(); }
    { Cost.read(); }
    final int value = Cost.read();
    static class Detail { int amount = Cost.read(); }
    Object build() { return new Object() { int y = Cost.read(); }; }
    java.util.function.Supplier<Integer> later = () -> Cost.read();
    void read() {}
}
"""
        main = self.write("store/App.java", source)
        self.write("store/Cost.java", "class Cost { static int read() {return 5;} }")
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)

        def calls():
            self.assertFalse(engine.index(db, self.root, java_modules=True)["errors"])
            return dict(
                db.execute(
                    "SELECT line,src FROM edges WHERE rel='java_calls' AND dst='java:store/Cost.java.Cost.read'"
                )
            )

        prefix = "java:store/App.java."
        expected = {
            2: prefix + "App.<clinit>",
            3: prefix + "App.<instance-init>",
            4: prefix + "App.<field:value>",
            5: prefix + "App.Detail.<field:amount>",
            6: prefix + "<local:App$1>.<field:y>",
        }
        self.assertEqual(calls(), expected)
        main.write_text(source.replace("value = Cost.read()", "value = 1"))
        del expected[4]
        self.assertEqual(calls(), expected)


class PackageResolution(Workspace):
    def test_duplicate_root_and_shadowed_closures(self):
        self.write("shop/shop/prices.py", "def price(total): return total\n")
        self.write(
            "shop/task.py",
            """from shop.prices import price
def run():
    def nested(total): return price(total=total)
    def blocked(price): return price()
    return nested(5)
def outer(price):
    def inner(): return price()
class Job:
    def start(self):
        async def run(): return price(1)
""",
        )
        db = self.index()
        caller = "python:shop/task.py.run.nested"
        function = "python:shop/shop/prices.py.price"

        def calls(db):
            return sorted(
                (row[0], row[4]) for row in py_links.neighbors(db, function) if row[1] == "py_calls"
            )

        expected = sorted([(caller, 3), ("python:shop/task.py.Job.start.run", 10)])
        self.assertEqual(calls(db), expected)

        def impact():
            return graph.run(db, "python_impact", path="shop/shop/prices.py", symbol="price")[
                "referencing_files"
            ]

        self.assertEqual(impact(), ["shop/task.py"])
        value = "value:" + caller + ":total"
        self.assertTrue(any(r[1] == "py_argument" for r in py_links.neighbors(db, value)))
        other = self.write("shop/prices.py", "def price(other): return other\n")
        engine.index(db, self.root, code=True)
        self.assertFalse(calls(db))
        self.assertEqual(impact(), [])
        self.assertFalse(list(py_links.neighbors(db, caller)))
        self.assertFalse(list(py_links.neighbors(db, value)))
        self.assertEqual(calls(db), calls(self.index()))
        other.unlink()
        engine.index(db, self.root, code=True)
        self.assertEqual(calls(db), expected)

    def test_explicit_src_and_one_hop_reexport_are_local(self):
        self.write("shop/shop/__init__.py", "from shop.prices import price\n")
        self.write("shop/shop/prices.py", "def price(): return 1\n")
        self.write("other/shop/prices.py", "def price(): return 2\n")
        self.write("shop/src/tax.py", "def rate(): return 3\n")
        self.write(
            "shop/a.py",
            "from shop import price\nfrom shop.src.tax import rate\ndef run(): return price()+rate()\n",
        )
        self.assertEqual(
            targets(self.index(), "shop/a.py", 3, "py_calls"),
            {"python:shop/shop/prices.py.price", "python:shop/src/tax.py.rate"},
        )


@unittest.skipUnless(installed("tree_sitter_typescript"), "TypeScript grammar")
class Express(Workspace):
    def test_search_requires_express_and_unknown_routers_stay_unknown(self):
        self.write(
            "api/a.ts",
            """import express from 'express';
const api = express.Router();
api.search('/items', list);
api.use('/ignore', middleware);
app.search('/unrelated', handler);
api.get(`/items/` + key, show);
const child = express.Router();
app.use(runtime, child);
child.get('/debug', test);
""",
        )
        self.write(
            "api/b.js",
            """const express = require('express');
const store = express.Router();
store.search('/', list);
app.use('/v1', store);
app.use('/v2', store);
""",
        )
        self.write(
            "api/c.ts",
            """import { Router } from 'other';
const test = Router();
test.search('/fake', handler);
""",
        )
        db = self.index()
        for line, expected in [
            (3, {"route:SEARCH /items"}),
            (4, set()),
            (5, set()),
            (6, {"unresolved"}),
            (9, {"unresolved"}),
        ]:
            self.assertEqual(targets(db, "api/a.ts", line, "handles"), expected)
        self.assertEqual(targets(db, "api/b.js", 3, "handles"), {"unresolved"})
        self.assertFalse(targets(db, "api/c.ts", 3, "handles"))

    def test_mount_only_edits_remove_stale_handlers(self):
        source = "import router from './orders';\n"
        app = self.write("api/app.ts", source + "app.use('/v1',router);")
        self.write(
            "contextvoyage.services.json",
            json.dumps({"services": [dict(path="api", name="orders", hosts=["orders.example"])]}),
        )
        self.write("cart/use.py", 'def load(): return requests.get("https://orders.example/v1/new")')
        path = "api/orders/index.ts"
        self.write(path, "router.get('/', list);\nrouter.get('/new', show);\n")
        db = self.index()
        self.assertEqual(targets(db, path, 1, "handles"), {"route:GET /v1"})

        def linked(db):
            return db.execute("SELECT count(*) FROM edges WHERE rel='http_client'").fetchone()[0]

        self.assertEqual(linked(db), 1)
        for change, root, child in [
            ("app.use(runtime,router);", "unresolved", "unresolved"),
            ("app.use(router); app.use('/v2',router);", "unresolved", "unresolved"),
            ("app.use('/v2',router);", "route:GET /v2", "route:GET /v2/new"),
            ("app.use(router);", "route:GET /", "route:GET /new"),
            ("app.use('/v1',router);", "route:GET /v1", "route:GET /v1/new"),
        ]:
            app.write_text(source + change)
            self.assertEqual(engine.index(db, self.root, code=True)["reindexed"], 1)
            fresh = self.index()
            self.assertEqual(linked(db), int(root == "route:GET /v1"))
            self.assertEqual(linked(db), linked(fresh))
            for line, expected in enumerate([root, child], 1):
                self.assertEqual(targets(db, path, line, "handles"), {expected})
                self.assertEqual(targets(fresh, path, line, "handles"), {expected})


class Replay(Workspace):
    def test_report_preserves_original_score_and_controls(self):
        report = json.loads(replay.LABELS.with_name("resolution_results.json").read_bytes())
        self.assertEqual(report["labels_sha256"], replay.EXPECTED_LABELS)
        labels = json.loads(replay.LABELS.read_bytes())
        self.assertEqual(set(report["projects"]), set(labels))
        for key, spec in labels.items():
            row = report["projects"][key]
            self.assertEqual(row["revision"], spec["revision"])
            self.assertEqual(row["checked_lines"], sum(map(len, spec["files"].values())))
            self.assertEqual(row["original_exact_matches"], 0 if key == "directus" else row["expected"])
            self.assertEqual(row["exact_matches"], row["expected"])
            self.assertEqual(row["dynamic"], row["flagged"])
            self.assertEqual((row["gaps"], row["false_links"], row["errors"]), ([], 0, 0))
            self.assertEqual(row["dashboard_widths"], [1350, 390])

    def test_replay_uses_same_targets_as_the_original_mount_audit(self):
        labels = json.loads(replay.LABELS.read_bytes())
        audit = json.loads(replay.LABELS.with_name("mounted_results.json").read_bytes())
        report = json.loads(replay.LABELS.with_name("resolution_results.json").read_bytes())
        paths = {(s["path"], s["line"]): s["target"] for s in audit["sites"]}
        for path, sites in labels["directus"]["files"].items():
            for site in sites:
                if site[1] == "handles" and site[2] not in (None, "unresolved"):
                    site[2] = paths.pop((path, site[0]))
        self.assertFalse(paths)
        digest = hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()
        self.assertEqual(report["mounted_labels_sha256"], digest)

    def test_mounted_mode_changes_only_literal_targets(self):
        source = "import shop from './controllers/shop.js';\napp.use('/v1', shop);"
        path = "api/src/controllers/shop.ts"
        labels = {
            "directus": {
                "files": {
                    path: [
                        [1, "handles", "route:GET /"],
                        [2, "handles", "route:POST /ship"],
                        [3, "handles", "unresolved"],
                        [4, "handles", None],
                    ]
                }
            }
        }
        before = json.dumps(labels)
        actual = replay.mounted_labels(labels, source)
        self.assertEqual(json.dumps(labels), before)
        self.assertEqual(
            [r[2] for r in actual["directus"]["files"][path]],
            ["route:GET /v1", "route:POST /v1/ship", "unresolved", None],
        )
        for invalid in ("", source + "\napp.use('/other', shop);"):
            with self.assertRaises(ValueError):
                replay.mounted_labels(labels, invalid)
