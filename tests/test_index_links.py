"""Synthetic cross-file extraction, service boundaries and incremental refresh."""

import json
import sqlite3
import unittest
from contextlib import closing

from contextvoyage import dashboard_catalog, engine, graph, impact, java_bridge, services, web
from tests.test_enterprise import Workspace, client
from tests.test_service_links import installed


class IndexLinks(Workspace):
    def assert_fresh(self):
        with closing(sqlite3.connect(":memory:")) as fresh:
            self.assertFalse(engine.index(fresh, self.root)["errors"])
            for table in ("edges", "bindings"):
                sql = f"SELECT * FROM {table} ORDER BY 1,2,3,4,5"
                self.assertEqual(list(self.db.execute(sql)), list(fresh.execute(sql)))

    @unittest.skipUnless(installed("tree_sitter_java"), "Java grammar")
    def test_message_headers_and_sibling_topic_settings(self):
        self.index(
            {
                "shop/lib/src/main/java/Mail.java": """
class Mail { KafkaTemplate<String,String> events;
 void post() { events.send(MessageBuilder.withPayload(data).setHeader(KafkaHeaders.TOPIC,"receipt").build()); }
 void ambiguous() { events.send(MessageBuilder.withPayload(data).setHeader(KafkaHeaders.TOPIC,"a")
    .setHeader(KafkaHeaders.TOPIC,"b").build()); }
 @KafkaListener(topics="${mail.topic.name}") void read() {}
}""",
                "shop/app/src/main/resources/application.properties": "mail.topic.name=receipt.${region}",
                "shop/app/src/test/resources/application.properties": "mail.topic.name=test",
                "other/src/main/resources/application.properties": "mail.topic.name=outside",
            }
        )

        def topics(rel):
            return {dst for _, _, dst in self.edges(rel) if dst.startswith("topic:")}

        self.assertEqual(topics("publishes"), {"topic:receipt"})
        self.assertEqual(topics("consumes"), {"topic:receipt.*"})
        self.index({"shop/api/src/main/resources/application.properties": "mail.topic.name=other"})
        self.assertFalse(topics("consumes"))
        self.assert_fresh()

    @unittest.skipUnless(installed("tree_sitter_typescript"), "TypeScript grammar")
    def test_inline_platform_uses_unique_base(self):
        builder = """const BOOKS = (env) => {
            const baseUri = `${env.origin}/library/v2`
            return {baseUri, endpoints: {}}
        }"""
        self.index(
            {
                "ui/lib/config.ts": builder + "\nconst cfg = {platforms: {catalog: BOOKS(env)}}",
                "ui/lib/read.ts": 'client({uri: `${cfg.platforms.catalog.baseUri}/books/${id}`, verb: "get"})',
                "contextvoyage.services.json": {"services": [{"name": "catalog", "path": "store"}]},
                "store/api.py": '@app.get("/library/v2/books/{book}")\ndef read(book): pass',
            }
        )
        self.assertEqual(len(self.edges("http_client")), 1)
        self.index({"ui/lib/other.ts": builder.replace("v2", "v3")})
        self.assertFalse(self.edges("http_client"))
        self.assert_fresh()

    @unittest.skipUnless(installed("yaml"), "YAML parser")
    def test_context_and_url_placeholders(self):
        from contextvoyage import values

        self.index(
            {
                "store/application.yml": "prefix: shop\nserver.servlet.context-path: /${prefix}\nbooks: https://books/api",
                "cart/application.properties": "prefix=shop\nserver.servlet.context-path=/${prefix}\nbooks.url=https://books/${unknown}/${prefix}",
            }
        )
        self.assertEqual([dst for _, _, dst in self.edges("context_path")], ["/shop", "/shop"])
        self.assertEqual(
            {dst for _, _, dst in self.edges("resolves_to")},
            {"url:https://books/api", "url:https://books/{}/shop"},
        )
        self.assertEqual(values.settle("/${api.version:v2}/${region:us}")[0], "/v2/{}")

    def test_maven_output_and_agent_settings_are_excluded(self):
        self.write(
            {
                "api/pom.xml": "<project/>",
                "api/target/generated/Copy.xml": "<copy/>",
                "api/.opencode/local.py": "class Hidden: pass",
                "tools/target/keep.py": "class Visible: pass",
            }
        )
        skipped = engine.skipped_counts()
        files = {p.relative_to(self.root).as_posix() for p in engine.sources(self.root, skipped)}
        self.assertEqual(files, {"api/pom.xml", "tools/target/keep.py"})
        self.assertEqual(skipped["folders"], {"target": 1, ".opencode": 1})

    def test_mapper_statements_and_registry_defaults(self):
        self.index(
            {
                "contextvoyage.services.json": {
                    "defaults": [
                        {"owner": "team:library", "database": "library", "environment": "dev"},
                        {"path": "reader", "kafka_cluster": "west", "environment": "qa"},
                    ],
                    "services": [{"name": "writer", "path": "writer", "database": "archive"}],
                },
                "reader/Books.xml": """<mapper namespace="Books">
<!-- SELECT * FROM old_books -->
<select id="read"><![CDATA[SELECT * FROM books]]></select>
<update id="edit">UPDATE books SET title = #{title}</update>
</mapper>""",
                "writer/Books.xml": '<mapper namespace="Books"><insert>INSERT INTO books VALUES (1)</insert></mapper>',
                "writer/CODEOWNERS": "*.xml @editors",
                "reader/other.xml": '<!-- <mapper namespace="False"> --><sql>SELECT * FROM unrelated</sql>',
                "reader/events.py": 'broker.publish({}, topic="created")',
            }
        )
        self.assertEqual(
            set(self.db.execute("SELECT rel,dst,line FROM edges WHERE dst GLOB 'table:*'")),
            {
                ("reads_table", "table:library/books", 3),
                ("writes_table", "table:library/books", 4),
                ("writes_table", "table:archive/books", 1),
            },
        )
        catalog = services.Catalog(self.db)
        sites = []
        self.assertEqual(catalog.owners("reader/Books.xml", sites), (["team:library"], "registry"))
        self.assertEqual(sites, [("contextvoyage.services.json", 1)])
        self.assertEqual(catalog.owners("writer/Books.xml"), (["team:editors"], "codeowners"))
        listed = graph.run(self.db, "list_services")["services"]
        self.assertIn("Project root", [s["service"] for s in listed])
        reader = next(s for s in listed if s["service"] == "reader")
        self.assertEqual(
            (reader["kafka_cluster"], reader["environment"], reader["declared"]), ("west", "qa", False)
        )
        topics = dashboard_catalog.browse(self.db, "topics", query="qa library")["items"]
        self.assertEqual([t["name"] for t in topics], ["west/created"])
        self.index({"contextvoyage.services.json": {"services": [], "defaults": {"database": "public"}}})
        self.assert_fresh()
        self.assertEqual(
            {dst for _, _, dst in self.edges("reads_table", "writes_table")}, {"table:public/books"}
        )

    def test_invalid_defaults_reject_whole_registry(self):
        for defaults in (
            {"path": "../other", "owner": "team:api"},
            {"owner": "invalid"},
            {"hosts": []},
            {"database": "a/b"},
            {"environment": 1},
            None,
            [{"path": "books", "database": "a"}, {"path": "./books/", "database": "b"}],
        ):
            with self.subTest(defaults=defaults), self.assertRaises(ValueError):
                services.declarations(services.FILE, json.dumps({"services": [], "defaults": defaults}), [])

    def test_gateway_prefers_specific_prefix_and_rejects_ties(self):
        def route(name, prefix):
            return {"name": name, "path": name, "gateway": [{"host": "{}", "prefix": prefix, "strip": True}]}

        routes = [route("general", "/api/{}"), route("specific", "/api/v1")]
        self.index({services.FILE: {"services": routes}})
        gateway = services.Catalog(self.db).gateway
        self.assertEqual(gateway("{}", "/api/v1/list")[0]["name"], "specific")
        self.assertEqual(gateway("{}", "/api/version12/list")[1], "/list")
        self.assertIsNone(gateway("{}", "/api//list"))
        self.assertIsNone(gateway("books.example", "/api/v2/list"))
        routes.append(route("duplicate", "/api/{}"))
        self.index({services.FILE: {"services": routes}})
        self.assertIsNone(services.Catalog(self.db).gateway("{}", "/api/v2/list"))

    def test_impact_finishes_local_chains_at_the_depth_boundary(self):
        engine.initialize_schema(self.db)
        self.db.executemany(
            "INSERT INTO edges VALUES(?,?,'java_calls',?,1)",
            [
                ("one/a.java", "a", "seed"),
                ("one/b.java", "b", "a"),
                ("two/c.java", "c", "a"),
                ("one/d.java", "d", "b"),
                ("one/e.java", "e", "d"),
                ("one/a.java", "a", "e"),
            ],
        )
        catalog = services.Catalog(self.db)
        seen, rows, reasons = impact.traverse(self.db, ["seed"], 1, catalog)
        self.assertEqual(set(seen), {"seed", "a", "b", "d", "e"})
        self.assertEqual(set(rows.values()), {1})
        self.assertEqual(reasons, ["depth_limit"])
        seen, rows, reasons = impact.traverse(self.db, ["seed"], 2, catalog)
        self.assertEqual([level for edge, level in rows.items() if edge[2] == "c"], [2])
        self.assertEqual(reasons, [])

    @unittest.skipUnless(installed("tree_sitter_java"), "Java grammar")
    def test_main_resources_across_modules_require_a_unique_value(self):
        path = "shop/lib/src/main/java/A.java"
        source = client("url", '@Value("${books.read}") String url;')
        config = "shop/app/src/main/resources/job-application.properties"
        self.index(
            {
                path: source,
                config: "books.read=${base}/books/2\nbase=https://${host}\nhost=books\nloop.url=${loop.url}",
                "shop/app/src/test/resources/job-application.properties": "books.read=https://other/test",
                "other/app/src/main/resources/job-application.properties": "books.read=https://other/books/2",
                "books/api.py": '@app.get("/books/{id}")\ndef read(id): pass',
            }
        )
        caller = "java:" + path + ".A.call"
        self.assertTrue(self.linked(caller, "python:books/api.py.read"))
        self.assertNotIn("loop.url", str(self.edges("resolves_to")))
        self.index(
            {"shop/second/src/main/resources/job-application.properties": "books.read=https://other/second"}
        )
        self.assertFalse(self.edges("http_client"))
        self.assert_fresh()

    @unittest.skipUnless(installed("tree_sitter_typescript"), "TypeScript grammar")
    def test_endpoint_tables_require_unique_local_builder_and_visible_config(self):
        config = "ui/lib/config/routes.ts"
        mapping = "ui/lib/config/setup.ts"
        builder = """const BOOKS = (env) => {
            const base = `${env.origin}/library/v12`
            return { endpoints: { detail: `${base}/books/:id?view=short` } }
        }"""
        self.index(
            {
                "contextvoyage.services.json": {
                    "services": [
                        {
                            "path": "books",
                            "name": "books",
                            "gateway": [{"host": "{}", "prefix": "/library/{}", "strip": True}],
                        }
                    ]
                },
                config: builder,
                mapping: "const settings = {platforms: {catalog: BOOKS(env)}}",
                "ui/lib/client/read.ts": """
function direct(id) { client({verb:"get", uri: settings.platforms.catalog.endpoints.detail.replace(":id",id)}) }
function local() { const {endpoints} = settings.platforms.catalog; client({verb:"GET",uri:endpoints.detail}) }
function unknown() { client({verb:"GET",uri:settings.platforms.unknown.endpoints.detail}) }
function other() { client({verb:"POST",uri:settings.platforms.catalog.endpoints.detail}) }
function literal() { client({uri:"https://books/books/1",verb:"get"}) }
function incomplete() { client({uri:"https://books/books/2"}) }
""",
                "other/lib/config.ts": builder.replace("/books/", "/unrelated/"),
                "books/api.py": '@app.get("/books/{id}")\ndef read(id): pass',
            }
        )

        def callers():
            return {src.split(".")[-1] for src, _, _ in self.edges("http_client")}

        self.assertEqual(callers(), {"direct", "local", "literal"})
        self.assertNotIn("view=short", str(list(self.db.execute("SELECT symbol FROM bindings"))))
        with closing(sqlite3.connect(":memory:")) as scoped:
            self.db.backup(scoped)
            graph.restrict(scoped, ["ui/lib/client", "books"])
            self.assertEqual(
                [
                    s.split(".")[-1]
                    for (s,) in scoped.execute("SELECT src FROM edges WHERE rel='http_client'")
                ],
                ["literal"],
            )
        self.index({"ui/lib/config/duplicate.ts": builder.replace("/books/", "/different/")})
        self.assertEqual(callers(), {"literal"})
        self.assert_fresh()
        (self.root / "ui/lib/config/duplicate.ts").unlink()
        self.index({mapping: "const settings = {platforms: {catalog: OTHER(env)}}"})
        self.assertEqual(callers(), {"literal"})

    @unittest.skipUnless(installed("yaml", "tree_sitter_java"), "YAML and Java grammar")
    def test_managed_stream_binding_refresh_preserves_literal_topic(self):
        config = "shop/src/main/resources/application.yml"
        self.write(
            {
                "shop/src/main/java/Writer.java": """class Writer {
                void publish() { streamBridge.send("events", data); }
                void raw() { kafkaTemplate.send("events", data); }
            }""",
                "shop/contextvoyage.services.json": {"services": [], "defaults": {"kafka_cluster": "east"}},
                config: """spring.cloud.stream.bindings.events.destination: ${stage}.books
spring.cloud.stream.bindings.reader.destination: ${region}.books
spring.cloud.stream.function.bindings.read-in-0: reader
spring.cloud.stream.bindings.skip-in-0.destination: ${unknown}""",
            }
        )
        workspace = web.Workspace(self.home / "private", demo=False)
        key = workspace.add(self.root, {})["key"]
        with closing(sqlite3.connect(workspace.home / (key + ".sqlite"))) as db:

            def targets():
                return {
                    (src.split(".")[-1], dst)
                    for src, dst in db.execute("SELECT src,dst FROM edges WHERE rel='publishes'")
                }

            raw = ("raw", "topic:east/events")
            self.assertEqual(targets(), {raw, ("publish", "topic:east/*.books")})
            self.assertEqual(
                list(db.execute("SELECT dst FROM edges WHERE rel='consumes'")), [("topic:east/*.books",)]
            )
            self.write({config: "spring.cloud.stream.bindings.events.destination: changed"})
            workspace.run("refresh", key)
            self.assertEqual(targets(), {raw, ("publish", "topic:east/changed")})
            (self.root / config).unlink()
            workspace.run("refresh", key)
            self.assertEqual(targets(), {raw, ("publish", "topic:east/events")})
            self.index()
            self.assertEqual(
                sorted(self.db.execute("SELECT * FROM edges")), sorted(db.execute("SELECT * FROM edges"))
            )

    def test_incoming_java_call_can_identify_a_leaf_method(self):
        engine.initialize_schema(self.db)
        path = "shop/Books.java"
        method = "java:" + path + ".Books.read"
        caller = "java:shop/Api.java.Api.list"
        self.db.executemany(
            "INSERT INTO files VALUES(?, ?, NULL)", [(p, "a" * 64) for p in (path, "shop/Api.java")]
        )
        self.db.executemany(
            "INSERT INTO edges VALUES(?,?,?,?,?)",
            [
                ("shop/Api.java", caller, "java_calls", method, 2),
                (path, method + ".data", "calls_get", "url:https://books.example/list", 3),
            ],
        )
        java_bridge.resolve(self.db)
        self.assertTrue(self.linked(caller, "url:https://books.example/list"))
        self.db.execute("DELETE FROM edges WHERE path='shop/Api.java'")
        java_bridge.resolve(self.db)
        self.assertFalse(self.edges("java_calls"))

    def test_java_bridge_requires_overload_evidence_inside_the_method(self):
        engine.initialize_schema(self.db)
        for path in ("src/main/java/A.java", "src/test/java/A.java"):
            method = "java:" + path + ".A.send"
            self.db.executemany(
                "INSERT INTO regions VALUES(?,?,?,'method','send')", [(path, 2, 5), (path, 6, 9)]
            )
            self.db.executemany(
                "INSERT INTO edges VALUES(?,?,?,?,?)",
                [
                    (path, method + "(int)", "java_calls", "helper", 3),
                    (path, method + ".result", "publishes", "topic:books", 4),
                    (path, method + ".other", "publishes", "topic:other", 7),
                ],
            )
        for _ in range(2):
            self.assertEqual(java_bridge.resolve(self.db)["bridged"], 1)
        self.assertEqual(
            list(self.db.execute("SELECT path,line FROM bindings WHERE role='java_bridge'")),
            [("src/main/java/A.java", 4)],
        )
