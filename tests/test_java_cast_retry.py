"""JDK side-cast recovery on an incomplete, source-only classpath."""

import base64
import sqlite3
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from contextvoyage import engine, graph, java_analysis as java
from tests.test_enterprise_validation import Workspace
from tests.test_java import INSTALLED
from tests.test_service_links import installed

PATH = "shop/src/main/java/Convert.java"
FAILURE = SimpleNamespace(stdout=b"attribution_failed\t" + base64.b64encode(PATH.encode()) + b"\n")
SOURCE = """interface HasId<E extends Missing> extends Missing { Long id(); }
class Row extends Absent { void put(Long id) {} }
class Other { void put(Long id) {} }
class Convert<T extends HasId<? extends Missing>> {
  void run(T x) { String tag = "🌎"; ((Row) x).put(x.id()); ((Row) x).put(null); Missing.send(); }
  @jakarta.ws.rs.Path("/convert") void route() {}
}
"""


@unittest.skipUnless(installed("tree_sitter_java"), "Java parser")
class RetryControls(Workspace):
    def test_only_simple_receivers_in_the_failed_source_are_retried_once(self):
        src = SOURCE.encode()
        other = "shop/src/main/java/Different.java"
        inputs = {PATH: src, other: src}
        info = {}
        with patch.object(java.subprocess, "run", return_value=FAILURE) as run:
            self.assertEqual(java.compile_files(inputs, diagnostics=info), {})
        self.assertEqual(run.call_count, 2)
        rows = dict(
            (base64.b64decode(k).decode(), base64.b64decode(v))
            for k, v in (line.split(b"\t") for line in run.call_args.kwargs["input"].splitlines())
        )
        self.assertEqual(rows[PATH], src.replace(b"(Row) x", b"(Row) (java.lang.Object)x"))
        self.assertEqual(rows[other], src)
        self.assertEqual(info[PATH]["count"], 4)
        self.assertEqual(info[other]["samples"][0]["reason"], "attribution_failed")
        self.assertNotIn("cast_retry", info[PATH])

    def test_unsupported_casts_abstain(self):
        for body in (
            "call((Row)x);",
            "((Row) load()).put();",
            "((Row) obj.value).put();",
            "((Row<String>) x).put();",
            "((Row) x).put();" * 17,
            r"((Row) x).put(); // \u0020",
            "((Row) x).put(;",
        ):
            with self.subTest(body=body):
                self.assertFalse(java.receiver_casts(("class A { void f() {" + body + "} }").encode()))
        with patch.object(java.subprocess, "run", return_value=FAILURE), self.assertRaises(ValueError):
            java.compile_files({"app/Other.java": SOURCE.encode()}, diagnostics={})

    def test_retry_records_are_scoped(self):
        db = self.index()
        for name in ("visible/One.java", "hidden/Two.java"):
            db.execute("INSERT INTO files VALUES(?,?,NULL)", (name, "a" * 64))
            db.execute("INSERT INTO bindings VALUES(?, '3', 'java_cast_retry', '', 2)", (name,))
        self.assertEqual(graph.unresolved_calls(db, ".java")["cast_retry"], {"files": 2, "casts": 2})
        graph.restrict(db, ["visible"])
        self.assertEqual(graph.unresolved_calls(db, ".java")["cast_retry"], {"files": 1, "casts": 1})


@unittest.skipUnless(INSTALLED, "JDK 17+ and Java grammar")
class JavacRecovery(Workspace):
    def test_actual_classpath_failure_or_native_success(self):
        result = {}
        facts = java.compile_files({PATH: SOURCE.encode()}, diagnostics=result)
        self.assertEqual(
            {dst.split(".java.")[-1] for _, rel, dst, _ in facts[PATH] if rel == "java_calls"},
            {"Row.put", "HasId.id"},
        )
        self.assertEqual(result[PATH]["count"], 1)
        self.assertEqual(result[PATH]["samples"][0]["name"], "send")

    def test_retry_restores_offsets_and_refresh_discards_old_evidence(self):
        real = subprocess.run

        # Also exercise the recovery path on JDKs that have fixed the crash.
        def force_first(*args, **kwargs):
            if "input" in kwargs and base64.b64encode(SOURCE.encode()) in kwargs["input"]:
                return FAILURE
            return real(*args, **kwargs)

        path = self.write(PATH, SOURCE.replace("\n", "\r\n"))
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch.object(java.subprocess, "run", side_effect=force_first):
            self.assertFalse(engine.index(db, self.root, java_modules=True)["errors"])
        report = graph.run(db, "index_status")["java_unresolved_calls"]
        self.assertEqual(report["cast_retry"], {"casts": 2, "files": 1})
        before = SOURCE.splitlines()[4].partition("Missing.send")[0]
        self.assertEqual(report["samples"][0]["column"], len(before.encode("utf-16-le")) // 2 + 1)
        self.assertEqual(report["samples"][0]["line"], 5)
        self.assertEqual(engine.index(db, self.root, java_modules=True)["reindexed"], 0)
        diagnostics = {}
        with patch.object(java.subprocess, "run", side_effect=force_first):
            facts = java.compile_files({PATH: SOURCE.encode()}, diagnostics=diagnostics)
        offsets = [int(src) for src, role, _, _ in facts[PATH] if role == "java_path_hint"]
        self.assertEqual(offsets, [len(SOURCE.partition("@jakarta")[0].encode("utf-16-le")) // 2])
        path.write_text("class Convert { void run() {} }")
        engine.index(db, self.root, java_modules=True)
        self.assertNotIn("cast_retry", graph.run(db, "index_status")["java_unresolved_calls"])
        self.assertFalse(db.execute("SELECT 1 FROM edges WHERE rel='java_calls'").fetchone())
        fresh = sqlite3.connect(":memory:")
        self.addCleanup(fresh.close)
        engine.index(fresh, self.root, java_modules=True)
        self.assertEqual(graph.unresolved_calls(db, ".java"), graph.unresolved_calls(fresh, ".java"))
