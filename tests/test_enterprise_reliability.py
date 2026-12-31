"""Controls for same-package route resolution, parser retries and historical schema comparisons."""

import json
import sqlite3
import subprocess
import unittest
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks import benchmark_schema_history as history
from contextvoyage import change_review, engine, graph, java_analysis, languages, pr_report, review, web
from contextvoyage.syntax_retry import retry
from tests.test_enterprise_validation import Workspace
from tests.test_service_links import installed

RESOURCE = """package store;
import jakarta.ws.rs.*;
@Path(Names.ROOT)
class Orders extends Base {
    @GET @Path("/" + LIST) void all() {}
    @POST void create() {}
}
"""
NAMES = """package store;
interface Names {
    String VERSION = "/v1";
    String ROOT = VERSION + "/orders";
    String LIST = "pages";
    String UNRELATED = "hidden_value";
}
"""
BASE = "package store; abstract class Base implements Names {}"
PATH = "app/Names.java"


@unittest.skipUnless(installed("tree_sitter_java"), "Java parser")
class Routes(Workspace):
    def setup_java(self):
        self.write("app/Orders.java", RESOURCE)
        self.write("app/Base.java", BASE)
        return self.write(PATH, NAMES)

    def routes(self, db):
        return sorted(r[0] for r in db.execute("SELECT dst FROM edges WHERE rel='handles'"))

    def git(self, *args):
        subprocess.run(
            [
                "git",
                "-C",
                str(self.root),
                "-c",
                "user.name=Example",
                "-c",
                "user.email=demo@example.org",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            check=True,
        )

    def commit(self):
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "Add routes")

    def test_native_constant_update_delete_restore_and_ambiguity(self):
        source = self.setup_java()
        db = self.index()
        original = ["route:GET /v1/orders/pages", "route:POST /v1/orders"]
        self.assertEqual(self.routes(db), original)
        self.assertNotIn("hidden_value", str(list(db.execute("SELECT symbol,node FROM bindings"))))
        for alt in [
            NAMES.replace("v1", "v2"),
            None,
            NAMES.replace("store", "other"),
            NAMES.replace('"/v1"', "runtime()"),
            NAMES.replace('"/v1"', "ROOT"),
            NAMES,
        ]:
            if alt is None:
                source.unlink()
            else:
                source.write_text(alt)
            result = engine.index(db, self.root, code=True)
            self.assertEqual(result["reindexed"] + result["removed"], 1)
            clean = self.index()
            for table in ["edges", "bindings", "words"]:
                query = "SELECT * FROM " + table
                self.assertCountEqual(list(db.execute(query)), list(clean.execute(query)), table)
            if alt is None or alt not in (NAMES, NAMES.replace("v1", "v2")):
                self.assertTrue(all(r.startswith("unresolved:") for r in self.routes(db)))
        self.assertEqual(self.routes(db), original)
        self.write("app/Other.java", NAMES)
        engine.index(db, self.root, code=True)
        self.assertTrue(all(r.startswith("unresolved:") for r in self.routes(db)))

    def test_other_directories_imports_and_shadowed_fields_do_not_resolve(self):
        self.setup_java()
        self.write("private/Names.java", NAMES.replace("v1", "private"))
        self.write("other/Orders.java", RESOURCE)
        self.write("app/Base.java", BASE.replace("{}", '{ static String LIST = "unrelated"; }'))
        rows = self.routes(self.index())
        self.assertEqual([r for r in rows if r.startswith("route:")], ["route:POST /v1/orders"])
        self.assertEqual(len(rows), 4)
        self.write(
            "app/Orders.java", RESOURCE.replace("package store;", "package store; import other.Names;")
        )
        self.assertTrue(all(r.startswith("unresolved:") for r in self.routes(self.index())))

    def test_git_blob_and_review_of_unchanged_handlers(self):
        source = self.setup_java()
        self.commit()
        source.write_text(NAMES.replace("v1", "v2"))
        with closing(sqlite3.connect(":memory:")) as first, closing(sqlite3.connect(":memory:")) as second:
            engine.index(first, self.root, git_mode=True)
            self.assertIn("route:POST /v1/orders", self.routes(first))
            self.git("commit", "-qam", "Move endpoints")
            engine.index(second, self.root, git_mode=True)
            result = review.compare(first, second)
            self.assertEqual(result["changed"], [PATH])
            self.assertEqual(len(result["effective_routes"]), 2)
            self.assertEqual({r["reason"] for r in result["candidates"]}, {"JAX-RS path constant"})
            self.assertEqual(len(result["candidates"]), 4)
            self.assertEqual(result["effective_routes"][0]["head"]["configuration"][0]["path"], PATH)
            first.rollback()
            engine.index(first, self.root, git_mode=True)
            self.assertEqual(self.routes(first), self.routes(second))

    def test_workspace_review_staged_working_and_saved(self):
        source = self.setup_java()
        self.commit()
        work = web.Workspace(self.home / "work", demo=False)
        key = work.add(self.root, {})["key"]
        source.write_text(NAMES.replace("v1", "v2"))
        self.git("add", PATH)
        source.write_text(NAMES.replace("v1", "v3"))
        with closing(sqlite3.connect(work.home / (key + ".sqlite"))) as db:
            for staged, version in [(True, "v2"), (False, "v3")]:
                args = SimpleNamespace(
                    file=[PATH],
                    base=None,
                    repo=None,
                    staged=staged,
                    mode="compare",
                    conditions=[],
                    requirement=None,
                    remove=None,
                )
                report = change_review.local(db, self.root, args)
                self.assertEqual(len(report["effective_routes"]), 2)
                self.assertIn(version, report["effective_routes"][0]["head"]["target"])
            self.assertIn("route:POST /v1/orders", self.routes(db))
        work.run("refresh", key)
        with closing(sqlite3.connect(work.home / (key + ".sqlite"))) as db:
            self.assertIn("route:GET /v3/orders/pages", self.routes(db))
            saved = graph.run(db, "review_change", paths=[PATH])
            self.assertEqual(len(saved["effective_routes"]), 2)
            graph.restrict(db, ["app"])
            self.assertFalse(graph.run(db, "review_change", paths=[PATH]).get("effective_routes"))

    def test_attribution_failure_has_explicit_gaps_and_no_partial_edges(self):
        files = {"app/Caller.java": 'class Caller { void f(){ String a="🌎"; send(); } }'.encode()}
        diagnostics = {}
        with patch.object(
            java_analysis.subprocess, "run", return_value=SimpleNamespace(stdout=b"attribution_failed\n")
        ):
            self.assertEqual(java_analysis.compile_files(files, diagnostics=diagnostics), {})
            with self.assertRaisesRegex(ValueError, "attribution failed"):
                java_analysis.compile_files(files)
        row = diagnostics["app/Caller.java"]
        self.assertEqual(row["count"], 1)
        self.assertEqual(row["samples"][0]["reason"], "attribution_failed")
        self.assertEqual(row["samples"][0]["name"], "send")
        self.assertEqual(row["samples"][0]["column"], files["app/Caller.java"].index(b"send") - 1)
        with patch.object(
            java_analysis.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "java")
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                java_analysis.compile_files(files, diagnostics={})


class AttributionStatus(Workspace):
    def test_failure_counts_follow_grants_even_when_samples_truncated(self):
        db = self.index()
        for i in range(28):
            path = f"visible/{i:02d}.java" if i < 27 else "other/File.java"
            reason = "no_declaration" if i < 26 else "attribution_failed"
            db.execute("INSERT INTO files VALUES(?,?,NULL)", (path, "a" * 64))
            db.execute(
                "INSERT INTO call_gaps VALUES(?,?,?)", (path, 1, json.dumps([dict(reason=reason, line=1)]))
            )
        db.execute("INSERT OR REPLACE INTO metadata VALUES('java_diagnostics','enabled')")
        full = graph.run(db, "index_status")["java_unresolved_calls"]
        self.assertEqual(full["attribution_failed"], {"files": 2, "calls": 2})
        graph.restrict(db, ["visible"])
        scoped = graph.run(db, "index_status")["java_unresolved_calls"]
        self.assertEqual(scoped["attribution_failed"], {"files": 1, "calls": 1})
        self.assertTrue(scoped["truncated"])
        self.assertNotIn("attribution_failed", str(scoped["samples"]))


class Grammar(Workspace):
    @unittest.skipUnless(installed("tree_sitter_java"), "Java parser")
    def test_unicode_escape_in_java_character_literal(self):
        source = r"""class Filter { void run(char c) {
            if (c == '\u005c'')
                accept();
        }}"""
        self.check_retry("java", "Filter.java", source, "accept")
        self.assertIsNotNone(
            engine.parse_file("Filter.java", source.replace("accept();", "accept(;").encode()).error
        )

    @unittest.skipUnless(installed("tree_sitter_c_sharp"), "C# parser")
    def test_linq_range_variable_in_query_with_lambda(self):
        source = """class Filter { void Run(){
            var value = from _ in Start()
                        from other in Call(() => Arg!)
                        select new Row(other);
        }}"""
        self.check_retry("csharp", "Filter.cs", source, "other")
        self.assertIsNotNone(
            engine.parse_file("Filter.cs", source.replace("Row(other)", "Row(other").encode()).error
        )

    def test_explicit_xml_encoding(self):
        source = """<?xml version="1.0" encoding='ISO-8859-1'?>
<mapper namespace="catalog"><select id="café">SELECT * FROM items</select></mapper>"""
        data = source.encode("latin-1")
        parsed = engine.parse_file("catalog.xml", data)
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.source, source)
        self.assertTrue(any(e[-1] == 2 for e in parsed.edges))
        for invalid in [data.split(b"\n")[1], data.replace(b"ISO-8859-1", b"UTF-8")]:
            self.assertIn("UnicodeDecodeError", engine.parse_file("catalog.xml", invalid).error)
        self.assertIn("UnicodeDecodeError", engine.parse_file("catalog.txt", data).error)

    @unittest.skipUnless(installed("tree_sitter_kotlin"), "Kotlin parser")
    def test_kotlin_suspend_receiver_type(self):
        source = """@GetMapping("/cart")
fun list(work: suspend (Cart.(suspend () -> Unit) -> Unit)) {
    run { work() }
}
"""
        result = self.check_retry("kotlin", "Cart.kt", source, "work")
        self.assertTrue(any(e[1] == "handles" and e[-1] == 1 for e in result.edges))
        self.assertTrue(engine.parse_file("Cart.kt", source.replace("work()", "work(").encode()).error)

    def check_retry(self, lang, path, source, original):
        parser = languages.parser(lang)
        data = source.encode()
        tree = retry(parser, parser.parse(data), lang, path, data)
        self.assertFalse(tree.root_node.has_error)
        self.assertEqual(tree.root_node.text, data)
        start = data.index(original.encode())
        self.assertEqual(
            tree.root_node.descendant_for_byte_range(start, start + len(original)).text, original.encode()
        )
        result = engine.parse_file(path, data)
        self.assertIsNone(result.error)
        self.assertEqual(result.source, source)
        return result

    @unittest.skipUnless(installed("tree_sitter_go"), "Go parser")
    def test_go_value_allocation_and_generic_method_preserve_lines(self):
        source = """package service
import "net/http"
func (s *Store) Save[T string | []byte](data T) {
    label := new("λ")
    n := new(int64(42))
    p := new([]byte)
    http.Get("https://shop.example/orders")
}
"""
        result = self.check_retry("go", "client.go", source, "new")
        self.assertTrue(any(edge[-1] == 7 and "shop.example" in edge[2] for edge in result.edges))
        for bad in ["new(1, 2)", "new(1 + )", 'new("x"']:
            self.assertTrue(engine.parse_file("client.go", source.replace('new("λ")', bad).encode()).error)

    @unittest.skipUnless(installed("tree_sitter_typescript"), "TypeScript parser")
    def test_typescript_import_jsx_and_javascript_lines(self):
        for lang, path, decl, token in [
            ("typescript", "m.ts", "const x=mock<typeof import('store')>();", "mock"),
            ("tsx", "m.tsx", '<a title="a&b=x&q=3">Pack & Ship</a>', "title"),
            ("typescript", "m.js", "let as = src[i];", "as"),
            ("typescript", "n.js", "const fraction=value?.333:0;", "value"),
        ]:
            with self.subTest(path=path):
                source = decl + '\nfetch("https://shop.example/cart");\n'
                result = self.check_retry(lang, path, source, token)
                self.assertTrue(any(e[-1] == 2 and "shop.example" in e[2] for e in result.edges))
                self.assertTrue(engine.parse_file(path, (source + "const broken = ;").encode()).error)


class Protobuf(Workspace):
    def test_number_rpc_and_stream_changes_are_unverified(self):
        source = """package billing;
message Cart { string id = 1; }
service Checkout { rpc Get(Cart) returns (Reply); }
"""
        path = self.write("cart.proto", source)
        base = self.index()
        path.write_text(
            source.replace("id = 1", "id = 7")
            .replace("Get(Cart)", "Get(stream Cart)")
            .replace("Reply", "NewReply")
        )
        head = self.index()
        result = pr_report.build(base, head, base)
        changes = {item["category"]: item for item in result["candidates"]}
        self.assertEqual(set(changes), {"changed_field_number", "changed_rpc_signature"})
        self.assertEqual(changes["changed_field_number"]["line"], 2)
        self.assertEqual(changes["changed_field_number"]["before_value"], "1")
        rpc = changes["changed_rpc_signature"]
        self.assertEqual(rpc["after_value"], "stream Cart -> NewReply")
        self.assertEqual(rpc["line"], 3)
        self.assertIn("NewReply", pr_report.markdown(result))
        base.rollback()
        head.rollback()
        self.assertEqual(review.compare(base, head)["missing_compatibility_checks"], ["cart.proto"])
        self.assertEqual(rpc["compatibility"], "unverified")

    def test_formatting_comments_and_ambiguous_fields_are_not_changes(self):
        src = b"message Cart { string id=1; }\nservice Shop { rpc Read(stream Cart) returns (Reply); }"
        new = b"// rpc Changed(Req) returns (Res);\n" + src.replace(b"stream ", b"stream    ")
        self.assertFalse(history.compare("cart.proto", src, new))
        self.assertFalse(history.compare("cart.proto", src, src.replace(b"id=1;", b"id=2; string id=3;")))
        self.assertGreater(len(json.loads(history.LABELS.read_bytes())), 5)
