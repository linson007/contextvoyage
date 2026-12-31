"""Local synthetic controls for the enterprise replay and structured change evidence."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from benchmarks import benchmark_enterprise as bench
from contextvoyage import ci_report, engine, event_contracts, graph, pr_report, review, web
from contextvoyage.extractors import extract
from tests.test_service_links import installed


class Workspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "src"
        self.root.mkdir()

    def write(self, path, source):
        target = self.root / path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(source)
        return target

    def index(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.assertEqual(engine.index(db, self.root, code=True)["errors"], [])
        return db


class Enterprise(Workspace):
    def test_overview_joins_common_python_uses_only_to_eligible_definitions(self):
        db = self.index()
        uses = [("a/use.py", "shared", "py_calls", "caller", i) for i in range(1, 1001)]
        uses.append(("a/use.py", "shared", "py_receiver", "instance", 1))
        definitions = [
            ("a/source.py", "shared", "definition", "direct", 1),
            ("a/other.py", "shared", "alias_definition", "alias", 1),
            ("a/same.py", "shared", "package_definition", "same", 1),
            ("b/source.py", "shared", "package_definition", "other", 1),
        ]
        db.executemany("INSERT INTO bindings VALUES(?,?,?,?,?)", uses + definitions)
        # Bound the amount of SQLite work independently of machine speed.
        db.set_progress_handler(lambda: 1, 1_000_000)
        try:
            counts = dict(db.execute(f"SELECT dst,count(*) FROM ({web.LINKS}) GROUP BY dst"))
        finally:
            db.set_progress_handler(None, 0)
        self.assertEqual(counts, {"direct": 1001, "alias": 1001, "other": 1001})

    def test_label_does_not_reward_missing_dynamic_or_wrong_topic(self):
        self.write("api.py", 'broker.publish({},topic="x")\nprint("y")\nbroker.publish({},topic=runtime())\n')
        labels = {
            "api.py": [
                [1, "publishes", "topic:y"],
                [1, "publishes", "topic:x"],
                [2, "publishes", "unresolved"],
                [3, "publishes", "unresolved"],
                [1, "consumes", None],
                [1, "publishes", "topic:z"],
            ]
        }
        report = bench.score(self.index(), self.root, labels)
        self.assertEqual((report["matched"], report["expected"]), (1, 3))
        self.assertEqual((report["flagged"], report["dynamic"]), (1, 2))
        self.assertEqual((report["citations"], report["checked_lines"]), (3, 3))
        self.assertEqual(report["gaps"][0]["missing"], ["topic:y", "topic:z"])
        self.assertEqual(
            bench.score(self.index(), self.root, {"api.py": [[1, "publishes", None]]})["false_links"], 1
        )

    @unittest.skipUnless(installed("tree_sitter_java"), "Java grammar")
    def test_spring_aliases_survive_collisions_and_incremental_refresh(self):
        self.write(
            "one/A.java",
            """class A {
@GetMapping({"/items", "/products"}) void list() {}
/* @GetMapping("/closed") void unused() {} */
}""",
        )
        db = self.index()
        other = self.write("two/B.java", 'class B { @GetMapping("/products") void all() {} }')
        for multiple in (True, False):
            engine.index(db, self.root)
            expected = {"route:GET /items", "route:GET /products"}
            self.assertEqual(bench.targets(db, "one/A.java", 2, "handles"), expected)
            self.assertFalse(bench.targets(db, "one/A.java", 3, "handles"))
            sql = "select path,line,dst from edges where rel='handles' order by path,dst"
            rows = list(db.execute(sql))
            self.assertEqual(rows, list(self.index().execute(sql)))
            self.assertEqual(sum(t.startswith("scoped-route:") for _, _, t in rows), 2 if multiple else 0)
            if multiple:
                other.unlink()

    @unittest.skipUnless(installed("tree_sitter_go"), "Go grammar")
    def test_go_typed_router_with_group_and_unrelated_mount(self):
        code = """package app
import "gitea.dev/modules/web"
func Server() *web.Router {
    outer := web.NewRouter()
    inner := web.NewRouter()
    register(inner)
    outer.Mount("", inner)
    return outer
}
func register(r *web.Router) {
    r.Get("/home", Home)
    r.Group("/store", func() {
        r.Post("/basket", access, Add)
        client.Get("/unrelated")
    })
    r.Group(prefix, func() { r.Get("/hidden", Get) })
    f := func() { r.Post("/unused", Call) }
    _ = f
}
"""

        def routes(text):
            return {t for _, r, t, _ in extract("r.go", text) if r == "handles"}

        self.assertEqual(routes(code), {"route:GET /home", "route:POST /store/basket"})
        self.assertFalse(routes(code.replace("gitea.dev", "example.org")))
        self.assertFalse(routes(code.replace('Mount("",', "Mount(prefix,")))
        self.assertFalse(routes(code.replace("r *web.Router", "r *Other")))

    @unittest.skipUnless(installed("tree_sitter_typescript"), "TypeScript grammar")
    def test_literal_graphql_documents_and_unresolved_angular_request(self):
        code = """import { graphql } from "./graphql.js"
import { HttpClient } from "@angular/common/http"
const list = graphql(`
  query List {
    items { id }
  }`, [fragment])
const expr = graphql(`query { ${key} }`)
const fake = other(`query { users }`)
class Store { find(id:string){return this.http.get(buildPath(id))} }
"""
        edges = list(extract("client.ts", code))
        self.assertEqual(
            [(t, n) for _, r, t, n in edges if r == "uses_operation"], [("graphql:Query.items", 5)]
        )
        self.assertTrue(any(r == "calls_get" and t.startswith("unresolved:") for _, r, t, _ in edges))
        self.assertFalse(
            any(
                r in ("calls_get", "uses_operation")
                for _, r, t, _ in extract("client.ts", code[code.index("const list") :])
            )
        )


class Contracts(Workspace):
    def test_managed_nested_fields_type_only_and_private_evidence(self):
        path = self.write(
            "orders/event.py", 'broker.publish({"order":{"id":"private_value","qty":2}},topic="created")'
        )
        self.write(
            "billing/receive.py",
            """@broker.subscriber("created")
def consume(e):
    use(e["order"]["id"])
    use(e.get("order").get("qty"))
    use(e["order.id"])
""",
        )
        work = web.Workspace(self.home / "state", demo=False)
        key = work.add(self.root, {})["key"]
        path.write_text('broker.publish({"order":{"ref":"v","qty":"2"}},topic="created")')
        work.run("refresh", key)
        with closing(sqlite3.connect(work.home / (key + ".sqlite"))) as db:
            [change] = graph.run(db, "review_change", paths=["orders/event.py"])["changes"]
            self.assertEqual(change["removed_keys"], [])
            self.assertEqual(change["added_keys"], [])
            self.assertEqual(change["removed_paths"], ["order.id"])
            self.assertEqual(change["added_paths"], ["order.ref"])
            self.assertEqual(
                change["changed_types"], [dict(path="order.qty", before="number", after="string")]
            )
            self.assertEqual(
                [(h["key"], h["line"]) for h in change["consumer_reads"]], [("order.id", 3), ("order.qty", 4)]
            )
            self.assertNotIn("private_value", str(list(db.execute("SELECT body FROM review_baseline"))))
            self.assertEqual(
                review.facts(db, "orders/event.py"), review.facts(self.index(), "orders/event.py")
            )
            graph.restrict(db, ["orders"])
            self.assertFalse(event_contracts.readers(db, "topic:created", {"order.id"})[0])

    @unittest.skipUnless(installed("tree_sitter_java", "tree_sitter_typescript"), "Java and TS grammars")
    def test_nested_cross_language_reads_and_type_change(self):
        self.write(
            "store/listener.ts",
            """class Store {
@EventPattern("orders")
order(e: Payload) { use(e.item["id"]); use(e.item.count) }
}""",
        )
        self.write(
            "invoice/On.java",
            """class On {
@KafkaListener(topics="orders")
void on(Map<String,Map<String,String>> e) { use(e.get("item").get("id")); }
}""",
        )
        for path, source in [
            ("emit.py", 'broker.publish({"item":{"id": 3,"count": 2}}, topic="orders")'),
            (
                "Emit.java",
                'class Emit { void send(){kafkaTemplate.send("orders",Map.of("item", Map.of("id", 3, "count", 2)));} }',
            ),
            (
                "emit.ts",
                'producer.send({topic:"orders",messages:[{value:JSON.stringify({item:{"id": 3,"count": 2}})}]})',
            ),
        ]:
            with self.subTest(path=path):
                publisher = self.write("pub/" + path, source)
                base = self.index()
                publisher.write_text(source.replace('"id"', '"ref"').replace(" 2", ' "two"'))
                report = pr_report.build(base, self.index(), base)
                [change] = report["candidates"]
                self.assertEqual(change["removed_paths"], ["item.id"])
                self.assertEqual(
                    change["changed_types"], [dict(path="item.count", before="number", after="string")]
                )
                self.assertEqual(
                    {x["path"] for x in change["consumer_reads"]}, {"store/listener.ts", "invoice/On.java"}
                )
                self.assertIn("item.count", pr_report.markdown(report))
                self.assertNotIn("item.id", ci_report.summary(report))
                publisher.unlink()

    def test_dynamic_children_do_not_look_removed_or_expose_values(self):
        def data(expr):
            self.write("send.py", 'broker.publish({"body":' + expr + '},topic="a")')
            return review.facts(self.index(), "send.py")

        prior = data('{"id":"sensitive"}')
        self.assertNotIn("sensitive", str(prior))
        for value in (
            '{"id":"different"}',
            "payload",
            "{**other}",
            '{"id":runtime()}',
            '{"id":1,"id":2}',
            '{"id.with.dot":1}',
        ):
            self.assertFalse(
                list(review.payload_changes(self.index(), "send.py", prior, data(value), "digest")), value
            )
        changed = data('{"id": 1}')
        [change] = list(review.payload_changes(self.index(), "send.py", prior, changed, "digest"))
        self.assertEqual(change["changed_types"][0]["path"], "body.id")
        self.assertFalse(change["removed_paths"])
        self.assertNotIn("hidden", str(data('{"a":{"b":{"c":{"hidden":4}}}}')))
        oversized = data(json.dumps({"k" + str(i): i for i in range(65)}))
        self.assertEqual([json.loads(v) for _, r, v in oversized if r == "event_schema"], [{"body": None}])

    def test_inline_avro_default_directions_and_exact_field_line(self):
        def record(fields):
            nested = dict(type="record", name="Line", fields=fields)
            schema = dict(
                name="Basket",
                type="record",
                fields=[
                    dict(name="id", type="long"),
                    dict(name="lines", type=["null", dict(type="array", items=nested)], default=None),
                ],
            )
            text = json.dumps(schema, indent=2)
            self.write("store.avsc", text)
            return self.index(), text

        base, _ = record(
            [
                dict(name="id", type="int"),
                dict(name="price", type="double"),
                dict(name="label", type="string", default="hidden value"),
            ]
        )
        head, text = record(
            [
                dict(name="id", type="string"),
                dict(name="label", type="string"),
                dict(name="tax", type="long", default=0),
            ]
        )
        result = review.compare(base, head)
        changes = {c["category"]: c for c in result["candidates"]}
        self.assertNotIn("hidden value", str(result))
        self.assertEqual(changes["removed_field"]["reader_default"], "absent")
        self.assertIn("Older readers", changes["removed_field"]["schema_note"])
        self.assertEqual(changes["added_field"]["reader_default"], "present")
        self.assertIn("New readers", changes["added_field"]["schema_note"])
        self.assertTrue(changes["removed_avro_default"]["field"].endswith("lines[].label"))
        change = changes["changed_type"]
        self.assertTrue(change["field"].endswith("lines[].id"))
        self.assertEqual(
            change["line"], max(n for n, row in enumerate(text.splitlines(), 1) if '"name": "id"' in row)
        )
        self.assertEqual((change["before_type"], change["after_type"]), ("int", "string"))
        self.assertEqual(result["missing_compatibility_checks"], ["store.avsc"])

    @unittest.skipUnless(installed("yaml"), "YAML")
    def test_nested_openapi_required_property_type_and_dotted_name(self):
        schema = """openapi: 3.0.0
components:
  schemas:
    Item:
      properties:
        buyer.id: {type: string}
        buyer:
          type: object
          required: []
          properties:
            id: {type: integer}
        lines:
          type: array
          items:
            properties:
              sku: {type: string}
"""
        path = self.write("openapi.yaml", schema)
        before = self.index()
        path.write_text(
            schema.replace("required: []", "required: [id]")
            .replace("integer", "string")
            .replace("sku: {type: string}", "sku: {type: number}")
        )
        result = review.compare(before, self.index())
        self.assertCountEqual(
            [(item["category"], item["field"].split("#")[-1]) for item in result["candidates"]],
            [
                ("required_field", "Item.buyer.id"),
                ("changed_type", "Item.buyer.id"),
                ("changed_type", "Item.lines[].sku"),
            ],
        )
        self.assertEqual(result["missing_compatibility_checks"], ["openapi.yaml"])
