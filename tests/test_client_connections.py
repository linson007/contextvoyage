"""Synthetic fixtures for client resolution, coverage and service connections."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from contextvoyage import engine, graph
from contextvoyage.web import Workspace
from tests.test_service_links import installed


class ClientConnections(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def write(self, path, source):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(source)
        return file

    def refresh(self, db=None, **options):
        result = engine.index(db or self.db, self.root, **options)
        self.assertFalse(result["errors"], result)

    def linked_calls(self, db=None):
        return (
            (db or self.db)
            .execute(
                """SELECT c.src,c.dst,h.path FROM edges c JOIN edges h ON c.dst=h.src
               WHERE c.rel='http_client' AND h.rel='http_handler' ORDER BY c.src,c.dst,h.path"""
            )
            .fetchall()
        )

    def test_r1_qualified_http_constraints_and_ambiguous_templates(self):
        def route(name, value, verb="get"):
            self.write(name, f'@app.{verb}("/books/{value}")\ndef read(): pass\n')

        def caller(ending):
            self.write(
                "cart/api.py", f'def fetch(): return requests.get("https://inventory.example/books/{ending}")'
            )

        self.write(
            "contextvoyage.services.json",
            json.dumps({"services": [dict(path="store", name="catalog", hosts=["inventory.example"])]}),
        )
        for name, value in {
            "json": "{id}.json",
            "xml": "{id}.xml",
            "tsv": "{id}.tsv",
            "prefix": "v{id}.json",
            "unknown": "{id:regex}.json",
        }.items():
            route("store/" + name + ".py", value)
        route("other/get.py", "{id}.json")
        route("store/post.py", "{id}.json", "post")
        caller("47.json")

        def check(*expected):
            self.refresh()
            actual = self.linked_calls()
            with closing(sqlite3.connect(":memory:")) as fresh:
                self.refresh(fresh)
                self.assertEqual(actual, self.linked_calls(fresh))
            self.assertEqual([row[2] for row in actual], ["store/" + name + ".py" for name in expected])
            if expected:
                row = graph.run(self.db, "dependency_map", kind="api")["items"][0]
                self.assertEqual(row["provider_candidates"], len(expected))

        check("json")
        self.assertFalse(graph.run(self.db, "impact_summary", path="store/xml.py")["groups"])
        route("store/json.py", "{renamed}.json")
        check("json")
        route("store/flask.py", "<int:pk>.json")
        route("store/fast.py", "{pk:int}.json")
        route("store/uuid.py", "{id:uuid}.json")
        check("fast", "flask")
        route("store/literal.py", "47.json")
        check("literal")
        caller("name.json")
        check("json")
        caller("v99.json")
        check("prefix")
        caller("47.xml")
        check("xml")
        caller("47")
        check()
        caller("47.tsv")
        check("tsv")

    def test_provider_route_and_pair_counts_across_pages(self):
        from contextvoyage import dashboard_views

        self.write(
            "cart/api.py",
            'def fetch():\n requests.get("https://store/books/1")\n requests.get("https://store/authors")',
        )
        self.write(
            "store/api.py",
            '@app.get("/books/{book}")\ndef read(): pass\n@app.get("/authors")\ndef authors(): pass',
        )
        self.refresh()
        links = dashboard_views.connections(self.db, view="explore")["links"]
        self.assertIn("GET /books/{book}", {site.get("route") for link in links for site in link["evidence"]})
        for offset in (0, 1):
            page = graph.run(self.db, "dependency_map", limit=1, offset=offset)
            self.assertEqual(len(page["items"]), 1)
            self.assertEqual(page["pairs_total"], 1)
            self.assertEqual(page["pairs"], [dict(source="cart", target="store", count=2)])
        self.assertEqual(graph.run(self.db, "dependency_map", kind="event")["pairs"], [])

    def test_folder_selection_keeps_root_registry(self):
        registry = self.write(
            "contextvoyage.services.json",
            json.dumps(
                {"services": [{"path": "shop", "name": "checkout"}, {"path": "unused", "name": "archive"}]}
            ),
        )
        self.write("shop/client.py", "def read(): pass\n")
        self.write("unused/client.py", "def read(): pass\n")
        self.write("scratch.py", "def read(): pass\n")
        options = {"folder_selection": {"only": ["shop"]}}
        self.refresh(**options)
        self.assertEqual(
            self.db.execute("SELECT path FROM files ORDER BY path").fetchall(),
            [("contextvoyage.services.json",), ("shop/client.py",)],
        )
        self.assertIn("checkout", {s["service"] for s in graph.run(self.db, "list_services")["services"]})
        registry.unlink()
        self.refresh(**options)
        self.assertNotIn("checkout", {s["service"] for s in graph.run(self.db, "list_services")["services"]})

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_go"), "Requires Go grammar")
    def test_go_declaration_without_newline(self):
        self.write(
            "catalog/server.go",
            'package catalog\nimport "net/http"\nfunc start() { http.HandleFunc("/books", list) }\ntype Book struct{}',
        )
        self.refresh()
        self.assertIn(
            ("catalog/server.go", 3),
            self.db.execute(
                "SELECT path,line FROM edges WHERE rel='handles' AND dst='route:ANY /books'"
            ).fetchall(),
        )

    @unittest.skipUnless(
        installed("tree_sitter", "tree_sitter_java", "yaml"), "Requires Java grammar and YAML"
    )
    def test_spring_builder_settings_and_runtime_variants(self):
        java = "shop/client/src/main/java/Books.java"
        self.write(
            java,
            """class Books {
    RestTemplate http;
    Environment env;
    @Value("${clients.catalog.detail.read:#{null}}") String detail;
    String key = "clients.catalog.detail";
    void direct() {
        http.getForObject(UriComponentsBuilder.fromUriString(detail)
            .queryParam("size", 1).build().toUri(), String.class);
    }
    void required() {
        http.getForObject(env.getRequiredProperty(key + ".read"), String.class);
    }
    void selected(String variant) {
        http.getForObject(UriComponentsBuilder.fromHttpUrl(env.getProperty(key + "." + variant))
            .build().toUriString(), String.class);
    }
    void unknown() {
        http.getForObject(resolver.resolveUri(key, Mode.READ), String.class);
    }
    void changedRoute() {
        http.getForObject(UriComponentsBuilder.fromUriString(detail).path("/other").build().toUri(), String.class);
    }
}""",
        )
        config = "shop/application/src/main/resources/application.yml"
        content = (
            "catalog-origin: https://catalog.example\n"
            "clients.catalog.detail.read: ${catalog-origin}/books/42\n"
            "clients.catalog.detail.browse: ${catalog-origin}/books/42\n"
        )
        settings = self.write(config, content)
        self.write(
            "shop/application/src/test/resources/application.yml",
            "clients.catalog.detail.read: https://unrelated.example/books/42\n",
        )
        self.write("catalog/api.py", 'app = FastAPI()\n@app.get("/books/{id}")\ndef read(id): pass\n')
        self.write(
            "contextvoyage.services.json",
            json.dumps({"services": [{"name": "catalog", "path": "catalog", "hosts": ["catalog.example"]}]}),
        )

        def methods(db=None):
            return {src.rpartition(".")[2] for src, _, _ in self.linked_calls(db)}

        self.refresh()
        self.assertEqual(methods(), {"direct", "required", "selected"})
        proof = self.db.execute(
            "SELECT symbol,line FROM bindings WHERE path=? AND role='spring_client_proof' ORDER BY line",
            (java,),
        ).fetchall()
        self.assertEqual(proof, [(config, 2), (config, 3)])
        with closing(sqlite3.connect(":memory:")) as restricted:
            self.db.backup(restricted)
            graph.restrict(restricted, ["shop/client", "catalog"])
            self.assertFalse(methods(restricted))
        for changed in (
            content.splitlines(keepends=True)[:2],
            [content, "clients.catalog.detail.extra: https://other.example/books/42\n"],
            [content, "clients.catalog.detail.extra: ${MISSING_URL}\n"],
        ):
            with self.subTest(changed=changed):
                settings.write_text("".join(changed))
                self.refresh()
                self.assertEqual(methods(), {"direct", "required"})
                with closing(sqlite3.connect(":memory:")) as fresh:
                    self.refresh(fresh)
                    self.assertEqual(self.linked_calls(), self.linked_calls(fresh))

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_typescript"), "Requires TypeScript grammar")
    def test_inline_routes_missing_targets_and_registry_evidence(self):
        caller = "shop/lib/books.ts"
        other = "staff/lib/books.ts"
        handler = "catalog/api.py"
        self.write(
            caller,
            """function read(id) {
  client({uri: `${env.platforms.catalog.baseUri}/books/${id}`, verb: "get"})
  client({uri: `${env.platforms.recommendations.baseUri}/books/${id}`, verb: "get"})
  client({uri: `${env.platforms.catalog.baseUri}/books/${id}`, verb: "delete"})
  client({uri: `${env.platforms.catalog.baseUri}/magazines/${id}`, verb: "get"})
}
""",
        )
        self.write(other, 'client({uri: cfg.platforms.inventory.endpoints.stock, verb: "get"})\n')
        self.write(
            "shop/lib/books.test.ts", 'client({uri: cfg.platforms.testing.endpoints.stock, verb: "get"})\n'
        )
        self.write("catalog/api.py", 'app = FastAPI()\n@app.get("/books/{id}")\ndef read(id): pass\n')
        self.write("alternatives/api.py", 'app = FastAPI()\n@app.get("/books/{id}")\ndef read(id): pass\n')
        registry = self.write(
            "contextvoyage.services.json",
            json.dumps({"services": [{"name": "catalog", "path": "catalog"}]}),
        )
        self.refresh()
        expected = [(f"typescript:{caller}.read", "service-http:GET catalog/books/{}", handler)]
        self.assertEqual(self.linked_calls(), expected)

        def missing(db):
            return graph.run(db, "impact_summary", path=caller)["unresolved_calls"]["not_indexed"]

        self.assertEqual(
            missing(self.db),
            [
                {"name": "inventory", "calls": 1, "callers": {"staff/": 1}},
                {"name": "recommendations", "calls": 1, "callers": {"shop/": 1}},
            ],
        )
        with closing(sqlite3.connect(":memory:")) as restricted:
            self.db.backup(restricted)
            graph.restrict(restricted, ["shop", "catalog"])
            self.assertFalse(self.linked_calls(restricted))
            self.assertEqual(
                missing(restricted), [{"name": "recommendations", "calls": 1, "callers": {"shop/": 1}}]
            )
        registry.unlink()
        self.refresh()
        self.assertFalse(self.linked_calls())
        with closing(sqlite3.connect(":memory:")) as fresh:
            self.refresh(fresh)
            self.assertEqual(missing(fresh), missing(self.db))

    def test_dashboard_compares_service_and_team_with_evidence(self):
        workspace = Workspace(self.root)
        empty = workspace.run("connections")
        self.assertFalse(empty["targets"])
        self.assertIn("team:shop/shipping", empty["teams"])
        targets = ["orders/", "team:shop/shipping"]
        result = workspace.run("connections", args={"targets": targets})
        inbound = result["between"]["second_calls_first"]
        self.assertEqual([(row["via"], row["root"]) for row in inbound], [("shipping/", "orders/")])
        event = next(link for link in inbound[0]["links"] if link["contract"] == "topic:order.cancelled")
        self.assertEqual(event["kind"], "event")
        self.assertEqual(
            {site["path"] for site in event["evidence"]}, {"orders/api.py", "shipping/listener.py"}
        )
        self.assertTrue(all(site["digest"] and site["line"] > 0 for site in event["evidence"]))
        incoming = workspace.run("connections", args={"targets": targets, "direction": "called_by"})
        self.assertNotIn("calls", incoming["targets"][0])
        self.assertEqual(incoming["between"]["second_calls_first"], inbound)
        self.assertNotIn("first_calls_second", incoming["between"])
        self.assertNotIn("between", workspace.run("connections", args={"targets": targets[:1] * 2}))
        for bad in ({"direction": "invalid"}, {"targets": ["missing/"]}, {"targets": "orders/"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                workspace.run("connections", args=bad)

    def test_dashboard_groups_both_directions_and_recognizes_declared_kafka(self):
        from contextvoyage import dashboard_views, web

        web.sample(self.root, dashboard=True)
        self.write("contextvoyage.services.json", '{"services":[],"defaults":{"kafka_cluster":"commerce"}}')
        self.write("shipping/tracking.py", '@app.get("/status")\ndef status(): pass')
        self.write("orders/tracking.py", 'def track(): return requests.get("http://shipping/status")')
        self.refresh()
        targets = ["team:shop/orders", "team:shop/shipping"]
        data = dashboard_views.connections(self.db, targets, view="explore")
        self.assertEqual(data["kinds"], {"api": 2, "kafka": 1})
        self.assertEqual(data["total"], 3)
        calls = dashboard_views.connections(self.db, targets, "calls", view="explore")
        self.assertEqual([r["consumer"]["service"] for r in calls["links"]], ["orders"])
        inbound = dashboard_views.connections(self.db, targets, "called_by", view="explore", kind="kafka")
        self.assertEqual(inbound["total"], 1)
        event = inbound["links"][0]
        self.assertEqual(
            (event["cluster"], event["contract"]), ("commerce", "topic:commerce/order.cancelled")
        )
        self.assertEqual([e["relation"] for e in event["evidence"]], ["consumes", "publishes"])
        self.assertTrue(all(e["line"] and e["digest"] and e["quality"] for e in event["evidence"]))
        self.assertEqual(dashboard_views.connections(self.db, targets, view="explore", offset=2)["total"], 3)
        graph.restrict(self.db, ["shipping", "orders"])
        restricted = dashboard_views.connections(self.db, view="snapshot")
        self.assertNotIn("warehouse", json.dumps(restricted))
        with self.assertRaisesRegex(ValueError, "Unknown"):
            dashboard_views.connections(self.db, ["team:shop/warehouse"], view="explore")
        for invalid in (dict(offset=True), dict(offset=-1), dict(kind="invalid"), dict(view="other")):
            with self.assertRaises(ValueError):
                dashboard_views.connections(self.db, **invalid)

    def test_paged_connections_fall_back_to_services(self):
        from contextvoyage import dashboard_views

        self.write(
            "store/main.py", "".join(f'@app.get("/route{i}")\ndef get{i}(): pass\n' for i in range(251))
        )
        self.write(
            "cart/main.py",
            "".join(f'def read{i}(): requests.get("http://store/route{i}")\n' for i in range(251)),
        )
        self.refresh()
        page = dashboard_views.connections(self.db, view="explore")
        self.assertEqual(page["default"], "cart/")
        self.assertEqual(page["teams"], [])
        self.assertEqual(page["total"], 251)
        self.assertEqual(page["next_offset"], 250)
        last = dashboard_views.connections(self.db, view="explore", offset=250)
        self.assertEqual(len(last["links"]), 1)
        self.assertIsNone(last["next_offset"])
        self.assertEqual(len({link["contract"] for link in page["links"] + last["links"]}), 251)
