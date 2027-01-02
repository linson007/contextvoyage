"""Typed direct calls, diagnostics and nested grants on self-contained Kotlin sources."""

import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from contextvoyage import engine, graph, hub, kotlin_analysis, onboarding, publish_index
from tests.test_hub import commit

GRAMMAR = importlib.util.find_spec("tree_sitter_kotlin") and importlib.util.find_spec("tree_sitter")
COMPILER = GRAMMAR and shutil.which("kotlinc") and shutil.which("java")


class CompilerBoundary(unittest.TestCase):
    def test_homebrew_wrapper_and_standalone_select_one_complete_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            prefix = root / "Cellar/kotlin/2.5.0"
            launcher = prefix / "bin/kotlinc"
            launcher.parent.mkdir(parents=True)
            launcher.write_text("#!/bin/sh\nexit 1\n")
            launcher.chmod(0o755)
            path = root / "bin"
            path.mkdir()
            (path / "kotlinc").symlink_to(launcher)
            java = path / "java"
            java.touch(mode=0o755)
            normal = prefix / "lib"
            nested = prefix / "libexec/lib"
            normal.mkdir()
            nested.mkdir(parents=True)
            compiler, stdlib = "kotlin-compiler.jar", "kotlin-stdlib.jar"
            (normal / compiler).write_bytes(b"other compiler")
            (nested / stdlib).write_bytes(b"runtime")
            status = dict(
                source_search=False,
                compiler_scope="repository",
                enabled_compilers=[],
                workspace_coverage={"languages": ["Kotlin"]},
            )
            with (
                patch.dict(os.environ, PATH=str(path), JAVA_HOME=str(root)),
                patch.object(onboarding, "missing", return_value=[]),
                patch.object(kotlin_analysis, "run", return_value=b"jdk") as run,
            ):
                # Seeing both files in different installations cannot justify
                # using either one, even when the executable is on PATH.
                with self.assertRaisesRegex(ValueError, "kotlin-stdlib.jar"):
                    kotlin_analysis.toolchain()
                self.assertIn("missing kotlinc", " ".join(onboarding.analysis_preflight(status)))
                (nested / compiler).write_bytes(b"compiler")
                self.assertIn("prerequisites detected", " ".join(onboarding.analysis_preflight(status)))
                run.assert_not_called()
                tools, original = kotlin_analysis.toolchain()
                self.assertEqual(tools, (str(java), prefix / "libexec", nested / compiler))
                self.assertEqual(run.call_args.args[0], str(java))
                (nested / stdlib).write_bytes(b"updated")
                self.assertNotEqual(original, kotlin_analysis.toolchain()[1])
                (normal / stdlib).write_bytes(b"runtime")
                direct, marker = kotlin_analysis.toolchain()
                self.assertEqual(direct, (str(java), prefix, normal / compiler))
                self.assertNotEqual(original, marker)
                (normal / compiler).write_bytes(b"compiler")
                self.assertEqual(original, kotlin_analysis.toolchain()[1])

    def test_relative_or_broken_launcher_is_not_a_compiler_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            for launcher in ("bin/kotlinc", str(Path(tmp).resolve() / "missing" / "kotlinc")):
                with patch.object(shutil, "which", return_value=launcher):
                    self.assertIsNone(kotlin_analysis.compiler_home())

    def test_explicit_setup(self):
        with patch.object(shutil, "which", return_value=None), self.assertRaisesRegex(ValueError, "kotlinc"):
            kotlin_analysis.toolchain()
        with (
            patch.dict(os.environ, CLASSPATH="unsafe", JAVA_TOOL_OPTIONS="unsafe", KOTLIN_OPTS="unsafe"),
            patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"ok")) as run,
        ):
            self.assertEqual(kotlin_analysis.run("/java", "/temp", "-version", version=True), b"ok")
            options = run.call_args.kwargs
            self.assertEqual(options["cwd"], "/temp")
            self.assertFalse({"CLASSPATH", "JAVA_TOOL_OPTIONS", "KOTLIN_OPTS"} & set(options["env"]))
            self.assertEqual(options["stdin"], subprocess.DEVNULL)
        with (
            patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, b"private")),
            self.assertRaisesRegex(ValueError, "Kotlin compilation failed") as raised,
        ):
            kotlin_analysis.run("/java", "/temp", kotlin_analysis.COMPILER)
        self.assertNotIn("private", str(raised.exception))

    def test_refuse_scripts_and_malformed_reader(self):
        tools = ("/java", "/home", "/jar")
        with self.assertRaisesRegex(ValueError, "sources only"):
            kotlin_analysis.compile_files({"build.gradle.kts": b"bad"}, tools=tools)
        self.assertEqual(kotlin_analysis.compile_files({}, tools=tools), {})
        with self.assertRaises(ValueError):
            kotlin_analysis.correlate({}, {}, {}, set(), b"invalid", {})

    def test_nested_grant_hides_edge_search_and_expansion(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        engine.initialize_schema(db)
        parent, dest = "app/open/Job.kt", "app/internal/Secret.kt"
        target = f"kotlin:{dest}.price"
        caller = f"kotlin:{parent}.run"
        for path in (parent, dest):
            db.execute("INSERT INTO files VALUES(?,'hash',NULL)", (path,))
        engine.store_edge(db, parent, caller, "kotlin_calls", target, 2)
        self.assertIn(target, graph.search(db, "Secret"))
        graph.restrict(db, ["app/open"])
        self.assertNotIn("internal", str(graph.walk(db, [caller], 2, "both")))
        self.assertFalse(graph.search(db, "Secret"))
        self.assertEqual(db.execute("SELECT count(*) FROM edges").fetchone(), (0,))

    @unittest.skipUnless(GRAMMAR, "Kotlin grammar")
    def test_parser_collects_aliases_and_excludes_nested_functions(self):
        data = (
            b"import logic.bill as cost\nfun outer(x: Int): Int {\n"
            b"    fun nested(y: Int) = bill(y)\n    return cost(x)\n}\n"
        )
        decls, names, calls = kotlin_analysis.source_calls("jobs.kt", data)
        self.assertEqual(names, {"outer", "nested"})
        self.assertEqual([f.node for f in decls], ["kotlin:jobs.kt.outer"])
        self.assertEqual(calls, [(None, 3, "bill", None), (decls[0], 4, "cost", "bill")])


@unittest.skipUnless(COMPILER, "standalone Kotlin compiler, JDK and grammar")
class KotlinJvm(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.root, self.home = base / "shop", base / "private"
        for folder in ("ledger/lib", "ledger/src"):
            (self.root / folder).mkdir(parents=True)
        self.declaration = self.root / "ledger/lib/Fees.kt"
        self.declaration.write_text("package prices\nfun rate(n: Int) = n * 2\n")
        self.caller = self.root / "ledger/src/Worker.kt"
        self.caller.write_text(
            "package shop\nimport prices.rate as doubleIt\nfun invoice(n: Int) = doubleIt(n)\n"
        )
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_refresh_honors_opt_in_and_rolls_back_errors(self):
        def cli(*args):
            return subprocess.check_output(
                [sys.executable, "-m", "contextvoyage", *args, "--home", self.home],
                cwd=Path(__file__).resolve().parents[1],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=120,
            )

        def sites():
            return json.loads(cli("explore", "rate", "--sites", "callers", "--workspace", self.root))

        cli("init", self.root, "--yes", "--client", "none", "--kotlin")
        first = sites()
        self.assertEqual(first["analysis"]["kotlin"], "jvm_direct_subset")
        self.assertEqual([s["at"] for s in first["sites"]], ["ledger/src/Worker.kt:3"])
        self.assertEqual(first["evidence"][0]["provenance"], "compiler")
        self.assertIn("Kotlin · compiler enabled", cli("doctor", self.root))
        self.caller.write_text("package shop\nfun run() = missing()\n")
        with self.assertRaises(subprocess.CalledProcessError):
            cli("refresh", self.root)
        old = sites()
        self.assertEqual(old["snapshot_info"]["generation"], first["snapshot_info"]["generation"])
        self.assertIn("working_tree_changed", old["gaps"])
        self.assertFalse(old["sites"])
        self.caller.write_text("package shop\nfun run() = prices.rate(7)\n")
        cli("refresh", self.root)
        self.assertEqual(sites()["sites"][0]["at"], "ledger/src/Worker.kt:2")
        cli("refresh", self.root, "--no-kotlin")
        after = sites()
        self.assertFalse(after["sites"])
        self.assertEqual(after["analysis"]["kotlin"], "syntax_only")
        self.assertIn("kotlin_typed_calls_unavailable", after["gaps"])

    def test_bytecode_dispatch_and_negative_controls(self):
        self.declaration.write_text(
            "package prices\nclass Rule {\n    fun apply(n: Int) = n + 2\n}\n"
            "open class Discount {\n    open fun fee(n: Int) = n\n}\n"
            "fun calc(n: Int) = n\nfun calc(n: String) = n.length\n"
            "fun rate(n: Int) = n + 1\n"
        )
        self.caller.write_text(
            "package shop\nimport prices.*\n"
            "fun positive(r: Rule) = r.apply(2)\n"
            "fun virtual(d: Discount) = d.fee(7)\n"
            "fun overload() = calc(1)\n"
            "fun shadow(rate: (Int) -> Int) = rate(5)\n"
            'fun label() = "rate(1)"\n'
            "fun positiveTwo(n: Int) = rate(n)\n"
        )
        engine.index(self.db, self.root, kotlin=True)
        engine.require_current_index(self.db)
        stamp = dict(self.db.execute("SELECT key,value FROM metadata"))["extractors"]
        self.assertTrue(stamp.startswith(engine.KOTLIN_FORMAT + ":"))
        self.assertFalse(stamp.startswith(engine.INDEX_FORMAT + ":"))
        calls = list(self.db.execute("SELECT dst,line FROM edges WHERE rel='kotlin_calls' ORDER BY line"))
        self.assertEqual(
            calls, [("kotlin:ledger/lib/Fees.kt.Rule.apply", 3), ("kotlin:ledger/lib/Fees.kt.rate", 8)]
        )
        status = graph.index_status(self.db)
        self.assertEqual(status["kotlin_unresolved_calls"]["count"], 3)
        self.assertEqual([s["line"] for s in status["kotlin_unresolved_calls"]["samples"]], [4, 5, 6])
        self.assertEqual(engine.index(self.db, self.root, kotlin=True)["reindexed"], 0)
        engine.index(self.db, self.root)
        self.assertNotIn("kotlin_unresolved_calls", graph.index_status(self.db))
        self.assertFalse(self.db.execute("SELECT 1 FROM edges WHERE rel='kotlin_calls'").fetchone())
        self.assertFalse(self.db.execute("SELECT 1 FROM bindings WHERE role='kotlin_definition'").fetchone())

    @unittest.skipUnless(shutil.which("javap"), "JDK class disassembler")
    def test_same_line_and_publication_against_javap(self):
        self.declaration.write_text(
            "package prices\n"
            "class Fixed {\n    fun rate(n: Int) = n\n}\n"
            "class Other {\n    fun rate(n: Int) = n + 1\n}\n"
            "open class Variable {\n    open fun rate(n: Int) = n + 2\n}\n"
            "fun toll(n: Int) = n + 3\n"
        )
        self.caller.write_text(
            "package shop\nimport prices.*\nimport prices.toll as cost\n"
            "fun twice() = cost(3) + cost(5)\n"
            "fun pair(a: Fixed, b: Other) = a.rate(1) + b.rate(2)\n"
            "fun uncertain(a: Fixed, b: Variable) = a.rate(1) + b.rate(2)\n"
            "fun shadow(toll: (Int) -> Int) = toll(3)\n"
        )
        # A separate compiler invocation with the original filenames.
        classes = self.home / "classes"
        classes.mkdir(parents=True)
        subprocess.run(
            ["kotlinc", self.declaration, self.caller, "-d", classes],
            cwd=self.home,
            check=True,
            timeout=120,
        )
        disassembly = subprocess.check_output(
            ["javap", "-c", "-l", "-p", "-classpath", classes, "shop.WorkerKt"], text=True, timeout=15
        )
        self.assertEqual(disassembly.count("prices/FeesKt.toll:(I)I"), 2)
        self.assertEqual(disassembly.count("prices/Fixed.rate:(I)I"), 2)
        self.assertEqual(disassembly.count("prices/Other.rate:(I)I"), 1)
        self.assertEqual(disassembly.count("prices/Variable.rate:(I)I"), 1)
        self.assertIn("Function1.invoke", disassembly)
        for number in range(4, 8):
            self.assertIn(f"line {number}:", disassembly)

        commit(self.root / "ledger", 1700000000)
        shard, replica = self.home / "shard.sqlite", self.home / "replica.sqlite"
        with closing(sqlite3.connect(shard)) as db:
            engine.index(db, self.root, git_mode=True, kotlin=True, compiler_scope="restricted")
            self.assertEqual(graph.index_status(db)["kotlin_unresolved_calls"]["count"], 3)
            header, rows = hub.load(hub.export(db, self.root, "ledger"))
            self.assertEqual(header["index_format"], engine.INDEX_FORMAT)
            self.assertNotIn("kotlin_calls", str(rows))
            self.assertNotIn("kotlin_definition", str(rows))
        publish_index.publish(replica, [shard], strict=True, compact_words=True)
        with closing(publish_index.reader(replica)) as db:
            engine.require_current_index(db)
            marker = db.execute("SELECT value FROM metadata WHERE key='extractors'").fetchone()[0]
            self.assertTrue(marker.startswith(engine.KOTLIN_FORMAT + ":"))
            query = "SELECT line,dst FROM edges WHERE rel='kotlin_calls' ORDER BY line,dst"
            dest = "kotlin:ledger/lib/Fees.kt."
            self.assertEqual(
                db.execute(query).fetchall(),
                [(4, dest + "toll"), (5, dest + "Fixed.rate"), (5, dest + "Other.rate")],
            )
            graph.restrict(db, ["ledger/src"])
            self.assertFalse(db.execute(query).fetchall())
            self.assertFalse(graph.search(db, "Fees"))
