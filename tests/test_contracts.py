import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path

from contextvoyage import dashboard_views, engine, graph, insights, review_service
from contextvoyage.extractors import extract
from tests.support import INSTALLED

SPEC = """openapi: 3.0.3
servers:
  - url: https://warehouse.example/api/
paths:
  /items/{id}:
    get:
      operationId: getItem
    delete:
      operationId: deleteItem
"""


@unittest.skipUnless(importlib.util.find_spec("yaml"), "Install PyYAML")
class Contracts(unittest.TestCase):
    def test_methods_and_source_locations(self):
        edges = extract("server/openapi.yml", SPEC)
        self.assertEqual(
            edges,
            [
                (
                    "http:GET https://warehouse.example/api/items/{}",
                    "defines_operation",
                    "operation:server/getItem",
                    7,
                ),
                (
                    "http:DELETE https://warehouse.example/api/items/{}",
                    "defines_operation",
                    "operation:server/deleteItem",
                    9,
                ),
            ],
        )
        self.assertEqual(
            extract("server/openapi.yml", SPEC.replace("warehouse.example", "user@warehouse.example")), []
        )
        with self.assertRaises(ValueError):
            extract("server/openapi.yml", "openapi: [")

    @unittest.skipUnless(
        INSTALLED and importlib.util.find_spec("tree_sitter_java"), "Install language pack and compiler"
    )
    def test_contract_change_and_visibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("web", "server", "different"):
                (root / folder).mkdir()
            spec = root / "server/openapi.yml"
            spec.write_text(SPEC)
            (root / "web/items.ts").write_text("""
class Inventory {
  base = 'https://warehouse.example/api/items/';
  read(id: number) { return this.http.get(this.base + id); }
  change(id: number) { return this.http.put(this.base + id); }
}
""")
            for folder in ("server", "different"):
                (root / folder / "Handler.java").write_text("""
class Handler implements InventoryApi {
    @Override public Item getItem() { return null; }
    @Override public void deleteItem() {}
}
""")
            db = sqlite3.connect(":memory:")
            self.addCleanup(db.close)

            def lookup(method="read"):
                result = graph.run(
                    db,
                    "expand_node",
                    node="typescript:web/items.ts.Inventory." + method,
                    direction="forward",
                    depth=3,
                )
                return [f["target"] for f in result["evidence"] if f["relation"] == "implemented_by"]

            engine.index(db, root)
            self.assertIn("compiler off", graph.run(db, "dependency_map")["counts"]["api_evidence"])
            self.assertFalse(engine.index(db, root, typescript=True)["errors"])
            self.assertEqual(lookup(), ["java:server/Handler.java.Handler.getItem"])
            self.assertEqual(lookup("change"), [])

            def links(level="repository"):
                return graph.run(db, "dependency_map", level=level, kind="api")

            def assert_caller(quality="Compiler-resolved"):
                for level in ("repository", "service"):
                    rows = links(level)
                    self.assertEqual(rows["total"], 1)
                    row = rows["items"][0]
                    self.assertEqual((row["source"], row["target"]), ("web", "server"))
                    self.assertEqual(row["contract"], "http:GET https://warehouse.example/api/items/{}")
                    self.assertEqual(row["provider_candidates"], 1)
                    self.assertEqual(
                        [(site["path"], site["line"], site["quality"]) for site in row["evidence"]],
                        [
                            ("web/items.ts", 4, quality),
                            ("server/openapi.yml", 7, "Declared"),
                            ("server/Handler.java", 3, "Inferred"),
                        ],
                    )
                    self.assertTrue(all(site["digest"] for site in row["evidence"]))
                connected = dashboard_views.connections(db, ["web/"], view="explore")
                self.assertEqual(connected["links"][0]["evidence"], row["evidence"])
                architecture = insights.architecture(db, "architecture", "web/", 0, 10, expanded=True)
                self.assertEqual(
                    architecture["items"][0]["dependencies"][0]["links"][0]["evidence"], row["evidence"]
                )
                impact = graph.run(db, "impact_summary", path="server/openapi.yml")
                self.assertEqual([g["root"] for g in impact["groups"]], ["web/"])
                (consumer,) = review_service.consumer_comparison(db, impact)["rows"]
                self.assertEqual(consumer["contract"], row["contract"])

            assert_caller()
            db.execute("SAVEPOINT repeated")
            db.execute("INSERT INTO edges SELECT * FROM edges WHERE rel IN ('ts_http', 'defines_operation')")
            assert_caller()
            db.execute("ROLLBACK TO repeated")
            db.execute("RELEASE repeated")
            self.assertEqual(engine.index(db, root, typescript=True)["reindexed"], 0)
            assert_caller()
            handler = root / "server/Handler.java"
            original = handler.read_text()
            handler.unlink()
            engine.index(db, root, typescript=True)
            self.assertEqual(
                [s["relation"] for s in links()["items"][0]["evidence"]], ["ts_http", "defines_operation"]
            )
            handler.write_text(original)
            other = root / "different/openapi.yml"
            other.write_text(SPEC)
            engine.index(db, root, typescript=True)
            self.assertEqual([r["provider_candidates"] for r in links()["items"]], [2, 2])
            architecture = insights.architecture(db, "architecture", "web/", 0, 10, expanded=True)
            self.assertEqual(
                [
                    link["provider_candidates"]
                    for other_service in architecture["items"][0]["dependencies"]
                    for link in other_service["links"]
                ],
                [2, 2],
            )
            copy = sqlite3.connect(":memory:")
            self.addCleanup(copy.close)
            db.backup(copy)
            graph.restrict(copy, ["web", "server"])
            scoped_link = graph.run(copy, "dependency_map", kind="api")["items"][0]
            self.assertEqual(scoped_link["provider_candidates"], 1)
            scoped = insights.architecture(copy, "architecture", "web/", 0, 10, expanded=True)
            self.assertEqual(scoped["items"][0]["dependencies"][0]["links"][0]["provider_candidates"], 1)
            self.assertNotIn("different", str(scoped))
            other.unlink()
            spec.write_text(SPEC.replace("warehouse.example", "inventory.example"))
            self.assertEqual(engine.index(db, root, typescript=True)["reindexed"], 1)
            self.assertEqual(lookup(), [])
            self.assertFalse(links()["items"])
            spec.write_text(SPEC)
            engine.index(db, root, typescript=True)
            assert_caller()
            client = root / "web/items.ts"
            client.write_text(
                client.read_text().replace("this.base + id", "'https://warehouse.example/api/items/42'")
            )
            engine.index(db, root, typescript=True)
            assert_caller("Inferred")
            self.assertEqual(lookup(), ["java:server/Handler.java.Handler.getItem"])
            graph.restrict(db, ["web"])
            self.assertEqual(lookup(), [])
            self.assertFalse(links()["items"])
            self.assertNotIn("server", str(links()))
            self.assertNotIn("server", str(graph.run(db, "dependency_map", section="unresolved")))

    def test_literal_http_call_matches_visible_template_only(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "server").mkdir()
            (root / "web").mkdir()
            spec = root / "server/openapi.yml"
            spec.write_text(SPEC)
            (root / "web/items.ts").write_text("class Inventory {}")
            engine.index(db, root)
            prefix = "http:GET https://warehouse.example/api/items/"
            calls = [
                prefix + "42",
                prefix + "abc",
                prefix + "42/details",
                prefix,
                prefix.replace("GET", "PUT") + "42",
                prefix.replace("example", "example:8443") + "42",
                prefix.replace("https", "http") + "42",
                prefix.replace("warehouse", "elsewhere") + "42",
            ]
            for n, call in enumerate(calls, 1):
                db.execute(
                    "INSERT INTO edges VALUES(?,?,?,?,?)",
                    ("web/items.ts", f"typescript:web/items.ts.client{n}", "ts_http", call, n),
                )
            db.commit()

            def links():
                return graph.run(db, "dependency_map", kind="api")["items"]

            (row,) = links()
            self.assertEqual(row["contract"], prefix + "{}")
            self.assertEqual(row["evidence"][0]["quality"], "Inferred")
            (group,) = graph.run(db, "impact_summary", path="server/openapi.yml")["groups"]
            self.assertEqual({site["line"] for site in group["evidence"]}, {1, 2})
            self.assertTrue(all(site["quality"] == "Inferred" for site in group["evidence"]))
            walk = graph.run(
                db, "expand_node", node="typescript:web/items.ts.client1", depth=2, direction="forward"
            )
            self.assertIn("defines_operation", {site["relation"] for site in walk["evidence"]})
            spec.write_text(SPEC + "  /items/42:\n    get:\n      operationId: specific\n")
            engine.index(db, root)
            self.assertEqual(
                {r["contract"]: r["evidence"][0]["line"] for r in links()},
                {prefix + "{}": 2, prefix + "42": 1},
            )
            spec.write_text(SPEC + "  /{category}/42:\n    get:\n      operationId: alternative\n")
            engine.index(db, root)
            self.assertEqual(links()[0]["evidence"][0]["line"], 2)
            self.assertEqual(len(links()), 1)
            graph.restrict(db, ["web"])
            self.assertEqual(links(), [])
            walk = graph.run(db, "expand_node", node="typescript:web/items.ts.client1", depth=2)
            self.assertNotIn("defines_operation", str(walk))
            self.assertNotIn("ts_http_template", str(walk))

    def test_impact_uses_request_bodies_only(self):
        source = """openapi: 3.0.1
paths:
  /items:
    post:
      operationId: createItem
      requestBody:
        content:
          application/json:
            schema: {$ref: '#/components/schemas/Item'}
    get:
      operationId: readItems
      responses:
        '200':
          content:
            application/json:
              schema: {$ref: '#/components/schemas/Item'}
components:
  schemas:
    Item:
      allOf:
        - $ref: '#/components/schemas/Base'
    Base:
      properties:
        count: {type: integer}
      required: [count]
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "server").mkdir()
            contract = root / "server/openapi.yaml"
            contract.write_text(source)
            db = sqlite3.connect(":memory:")
            self.addCleanup(db.close)
            engine.index(db, root)
            field = "field:server/openapi.yaml#Base.count"
            result = graph.run(db, "field_impact", node=field)
            self.assertEqual(result["operations"], ["operation:server/createItem"])
            self.assertTrue(result["listed_required"])
            self.assertTrue(
                graph.run(db, "simulate_change", node=field, new_type="string")["potential_conflicts"]
            )
            contract.write_text(source.replace("required: [count]", "required: []"))
            engine.index(db, root)
            self.assertFalse(graph.run(db, "field_impact", node=field)["listed_required"])
            graph.restrict(db, ["clients"])
            self.assertFalse(graph.run(db, "field_impact", node=field)["operations"])
