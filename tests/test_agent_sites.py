"""Exact relationship selection across CLI, MCP and constrained readers."""

import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from contextvoyage import engine, graph
from contextvoyage.explore_session import EditScope, SiteChoices, SiteForm
from contextvoyage.site_review import SELECTION_GUIDE, review_sites, selection_schema


class FormTests(unittest.TestCase):
    def test_protected_paths_are_literal_workspace_components(self):
        paths = ["packages/held/", "tests/rate.py", "packages/held"]
        scope = EditScope(paths)
        paths.clear()
        self.assertEqual(scope.protected, ("packages/held", "tests/rate.py"))
        self.assertFalse(scope.allows("packages/held/main.py"))
        self.assertFalse(scope.allows("tests/rate.py"))
        for path in ("packages/held2/main.py", "tests/rate.py2", "packages/tests/rate.py"):
            self.assertTrue(scope.allows(path))
        for value in (None, "tests", [], [""], ["."], [".."], ["a//b"], ["**/*.py"], ["a//"], [0]):
            with self.assertRaises(ValueError):
                EditScope(value)
        for path in ("a/../b", "/abs", "a/./b", "a\\b", "D:/outside", "x\x00y", "~home", "bad\nfile"):
            with self.assertRaises(ValueError):
                EditScope([path])
            with self.assertRaises(ValueError):
                scope.allows(path)

    def setUp(self):
        self.tool = next(t for t in graph.TOOLS if t["name"] == "contextvoyage_explore")

    def test_requests_are_bounded_and_host_controls_source(self):
        form = SiteForm(self.tool)
        request = dict(action="callers", query="cart/policy.py:1")
        self.assertEqual(
            form.arguments(request),
            dict(query=request["query"], sites="callers", source="none", limit=8, max_bytes=16384),
        )
        self.assertEqual(form.arguments(request, source="auto")["source"], "auto")
        self.assertFalse(form.schema["additionalProperties"])
        self.assertEqual(set(form.schema["properties"]["action"]["enum"]), set(form.actions))
        for bad in ["../team", "a..b", "foo\nbar", "/file", "-f", "question?", "a" * 181, 1, []]:
            with self.assertRaises(ValueError):
                form.arguments(dict(request, query=bad))
        for bad in [
            {},
            [],
            dict(request, source="auto"),
            dict(request, action="read"),
            dict(request, limit=1),
        ]:
            with self.assertRaises(ValueError):
                form.arguments(bad)
        with self.assertRaises(ValueError):
            form.arguments(request, source="include")
        for role, bad, message in (
            ("callers", "two-symbols", "symbol"),
            ("readers", "total", "table.column"),
            ("writers", "table:", "table.column"),
            ("consumers", "region/team/topic", "literal topic"),
            ("publishers", "topic:", "literal topic"),
        ):
            with self.assertRaisesRegex(ValueError, message):
                form.arguments(dict(action=role, query=bad))

    def test_capabilities_from_one_connection_only(self):
        tool = json.loads(json.dumps(self.tool))
        schema = tool["inputSchema"]
        fields = schema["properties"]
        fields["sites"]["enum"] = ["new_role", "writers"]
        fields["source"]["enum"] = ["none"]
        form = SiteForm(tool)
        fields["sites"]["enum"].append("callers")
        form.actions["callers"] = "changed"
        form.schema["properties"]["action"]["enum"].append("callers")
        self.assertEqual(list(form.actions), ["writers"])
        request = dict(action="writers", query="column:current/orders.fee")
        self.assertEqual(form.arguments(request)["sites"], "writers")
        with self.assertRaises(ValueError):
            form.arguments(dict(request, action="callers"))
        with self.assertRaises(ValueError):
            form.arguments(request, source="auto")
        for bad in [{}, dict(tool, name="other"), dict(tool, inputSchema=None)]:
            with self.assertRaises(ValueError):
                SiteForm(bad)
        fields["limit"]["maximum"] = 4
        with self.assertRaises(ValueError):
            SiteForm(tool)
        fields["limit"]["maximum"] = 8
        fields["sites"]["enum"] = ["unknown"]
        with self.assertRaises(ValueError):
            SiteForm(tool)
        del fields["sites"]
        with self.assertRaises(ValueError):
            SiteForm(tool)


class SiteQueries(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.root = Path(base.name).resolve() / "many"
        self.db_path = self.root.parent / "study.sqlite"
        self.db = sqlite3.connect(self.db_path)
        self.addCleanup(self.db.close)
        self.write("cart/policy.py", "def clamp(n): return max(1,n)\n")
        self.worker = self.write(
            "cart/task.py",
            "from policy import clamp as sanitize\n"
            "def apply(n):\n"
            "    value = sanitize(n)\n"
            "    broker.publish('stock.held',value)\n",
        )
        self.write("cart/test_task.py", "from policy import clamp\ndef test_case(): assert clamp(1) == 1\n")
        self.receive = self.write("pack/save.py", "@broker.subscriber('stock.held')\ndef pack(x): pass\n")
        self.write("other/demo.py", "def clamp(n): return 0\n# @broker.subscriber('stock.held')\n")
        self.write("other/v2.py", "@broker.subscriber('stock.held.v2')\ndef store(x): pass\n")
        self.write("cart/write.sql", "UPDATE parts SET total = 4 WHERE id = 2;\n")
        self.write("cart/read.sql", "SELECT total FROM parts;\n")
        self.refresh()

    def write(self, name, text):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def refresh(self, code=True):
        return engine.index(self.db, self.root, code=code)

    def select(self, query, sites="callers", **kw):
        return graph.run_tool(
            self.db, "contextvoyage_explore", dict(query=query, sites=sites, **kw), root=self.root
        )

    def test_alias_definition_test_and_ambiguity(self):
        result = self.select("clamp", limit=1)
        self.assertEqual((result["status"], result["sites"]), ("ambiguous", []))
        self.assertIn("file:line", result["next_step"])
        result = self.select("cart/policy.py:1")
        self.assertEqual(result["status"], "matched")
        self.assertEqual(
            [(s["at"], s["test_hint"]) for s in result["sites"]],
            [("cart/task.py:3", False), ("cart/test_task.py:2", True)],
        )
        self.assertEqual(result["matches"][0]["path"], "cart/policy.py")
        for s in result["sites"]:
            (ref,) = s["evidence"]
            row = result["evidence"][ref]
            self.assertEqual(s["at"], f"{row['path']}:{row['line']}")
            self.assertEqual(
                hashlib.sha256((self.root / row["path"]).read_bytes()).hexdigest(), row["digest"]
            )
            self.assertEqual(row["relation"], "py_calls")
        self.assertEqual(result["snippets"][0]["untrusted_lines"], ["    value = sanitize(n)"])
        self.assertNotIn("from policy", json.dumps(result["snippets"]))
        self.assertEqual(self.select("apply")["status"], "no_visible_callers")

    def test_host_withholds_without_calling_the_model(self):
        def never(_):
            self.fail("No choices, no model call")

        protected = EditScope(["pack"])
        for query, role, scope, reason in [
            ("clamp", "callers", None, "ambiguous"),
            ("apply", "callers", None, "no_visible_callers"),
            ("no.topic", "consumers", None, "no_visible_matches"),
            ("stock.held", "consumers", lambda: protected, "protected_only"),
        ]:
            result = review_sites(lambda: self.select(query, role), never, scope=scope)
            self.assertEqual((result.status, result.evidence), (reason, ()))
        self.worker.write_text("# stale\n")
        result = review_sites(lambda: self.select("cart/policy.py:1"), never)
        self.assertEqual((result.status, result.evidence), ("incomplete", ()))

    def test_host_rechecks_edit_policy_and_rows_after_selection(self):
        results = []

        def read():
            results.append(self.select("cart/policy.py:1", source="none"))
            return results[-1]

        def choose(message):
            self.assertEqual(message["status"], "matched")
            self.assertEqual(message["protected_omitted"], 1)
            self.assertEqual([r["at"] for r in message["rows"]], ["cart/test_task.py:2"])
            self.assertNotIn("untrusted_line", message["rows"][0])
            return {"rows": [1]}

        current = EditScope(("cart/task.py",))
        result = review_sites(read, choose, scope=lambda: current)
        self.assertEqual(len(results), 2)
        self.assertEqual(result.status, "selected")
        self.assertEqual(result.evidence, (results[-1]["evidence"][1],))
        self.assertIs(result.evidence[0], results[-1]["evidence"][1])
        changed = iter([current, EditScope(("cart/test_task.py",))])
        with self.assertRaisesRegex(ValueError, "scope changed"):
            review_sites(read, choose, scope=lambda: next(changed))
        with self.assertRaisesRegex(ValueError, "current edit scope"):
            review_sites(read, choose, scope=lambda: None)

        def edit(message):
            message["rows"][0]["at"] = "elsewhere.py:1"
            self.worker.write_text("# changed during decision\n")
            return {"rows": [1]}

        with self.assertRaisesRegex(ValueError, "Evidence changed"):
            review_sites(read, edit)

    def test_host_rejects_unsafe_responses(self):
        def read():
            return self.select("cart/policy.py:1")

        self.assertIn("abstain", SELECTION_GUIDE)
        selection_schema()["properties"].clear()
        self.assertEqual(list(selection_schema()["properties"]), ["rows"])
        self.assertFalse(selection_schema()["additionalProperties"])
        for reply in (
            {"rows": [0]},
            {"rows": [True]},
            {"rows": [1, 1]},
            {"rows": [3]},
            {"rows": [1], "status": "found"},
            {"rows": [], "path": "test.py"},
            {"rows": None},
            {"rows": "(1, 2)"},
            [],
            None,
        ):
            with self.assertRaises(ValueError):
                review_sites(read, lambda _: reply)
        result = review_sites(read, lambda _: {"rows": []})
        self.assertEqual((result.status, result.evidence), ("abstained", ()))
        answers = iter([read(), None])
        with self.assertRaisesRegex(ValueError, "Evidence changed"):
            review_sites(lambda: next(answers), lambda _: {"rows": [1]})
        answers = iter([read(), None])

        def denied():
            row = next(answers)
            if row is None:
                raise PermissionError("revoked")
            return row

        with self.assertRaises(PermissionError):
            review_sites(denied, lambda _: {"rows": [1]})

    def test_filtering_and_literal_topic_names(self):
        for role, location in [("consumers", "pack/save.py:1"), ("publishers", "cart/task.py:4")]:
            for t in ["topic:stock.held", "stock.held"]:
                a = self.select(t, role)
                self.assertEqual(a["status"], "matched")
                self.assertEqual([s["at"] for s in a["sites"]], [location])
                self.assertEqual(len(a["evidence"]), 1)
                self.assertEqual(a["evidence"][0]["target"], "topic:stock.held")
        for value in ["STOCK.HELD", "stock", "stock.held.x"]:
            a = self.select(value, "consumers")
            self.assertEqual((a["status"], a["sites"]), ("no_visible_matches", []))

    def test_matching_whole_question_is_safe_and_conflicts_are_rejected(self):
        for role, question, target in [
            ("readers", "Who reads parts.total?", "parts.total"),
            ("writers", "Which services write parts.total?", "parts.total"),
            ("callers", "Who calls cart/policy.py:1?", "cart/policy.py:1"),
            ("consumers", "Who subscribes to stock.held?", "stock.held"),
            ("publishers", "Which services publish stock.held?", "stock.held"),
        ]:
            result = self.select(question, role)
            self.assertTrue(result["sites"])
            self.assertEqual(result["sites"], self.select(target, role)["sites"])
        for q in ("Who reads parts.total?", "How does clamp reach apply?", "parts.total or parts.full"):
            with self.assertRaises(ValueError):
                self.select(q, "writers")

    def test_numbered_rows_require_the_same_fresh_evidence(self):
        def read():
            return self.select("cart/policy.py:1")

        result = read()
        choices = SiteChoices.from_answer(result)
        rows = choices.message["rows"]
        self.assertEqual([r["id"] for r in rows], [1, 2])
        self.assertFalse(rows[0]["test_hint"])
        self.assertEqual(rows[0]["untrusted_line"], "    value = sanitize(n)")
        self.assertTrue(rows[1]["test_hint"])
        self.assertLess(len(json.dumps(choices.message)), len(json.dumps(result)) * 0.8)
        self.assertEqual(choices.resolve([2], read), result["evidence"][1:])
        for ids in ([True], [-1], [0], [1, 1], [3], [], ["1"], None):
            with self.assertRaises(ValueError):
                choices.resolve(ids, read)
        with self.assertRaisesRegex(ValueError, "changed"):
            choices.resolve([1], lambda: self.select("stock.held", "consumers"))
        self.worker.write_text("# changed\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            choices.resolve([1], read)
        failed = SiteChoices.from_answer(read())
        self.assertFalse(failed.message["rows"])
        with self.assertRaises(ValueError):
            failed.resolve([1], read)

    def test_malformed_and_incomplete_site_evidence_is_rejected(self):
        def answer():
            return self.select("cart/policy.py:1", source="none")

        for mutation in (
            lambda r: r.pop("snapshot_info"),
            lambda r: r["sites"].pop(),
            lambda r: r["sites"].clear(),
            lambda r: r["sites"][0]["evidence"].append(0),
            lambda r: r["sites"][0].update(id=True),
            lambda r: r["sites"][0].update(test_hint="true"),
            lambda r: r["evidence"][0].update(digest="x" * 64),
            lambda r: r["evidence"][0].update(line=True),
            lambda r: r["evidence"][1].update(**r["evidence"][0]),
        ):
            data = answer()
            mutation(data)
            with self.assertRaises(ValueError):
                SiteChoices.from_answer(data)
        data = answer()
        for path, line in [("../outside.py", 1), ("test.py", 0), ("/test.py", 1)]:
            data["sites"][0].update(at=f"{path}:{line}")
            data["evidence"][0].update(path=path, line=line)
            with self.assertRaises(ValueError):
                SiteChoices.from_answer(data)
        for gap in ("stale_repositories", "uncertain_repositories", "budget_limited"):
            data = dict(answer(), gaps=[gap])
            self.assertFalse(SiteChoices.from_answer(data).message["rows"])
        choices = SiteChoices.from_answer(answer())
        with self.assertRaisesRegex(ValueError, "changed"):
            choices.resolve([1], lambda: {"isError": True})

    def test_protected_scope_renumbers_and_verifies_the_entire_snapshot(self):
        def read():
            return self.select("cart/policy.py:1")

        result = read()
        scope = EditScope(["cart/task.py"])
        choices = SiteChoices.from_answer(result, scope=scope)
        self.assertEqual(choices.message["protected_omitted"], 1)
        (only,) = choices.message["rows"]
        self.assertEqual((only["id"], only["at"]), (1, "cart/test_task.py:2"))
        self.assertNotIn("cart/task.py", json.dumps(choices.message))
        self.assertNotIn("value = sanitize(n)", json.dumps(choices.message))
        self.assertEqual(choices.resolve([1], read, scope=scope), result["evidence"][1:])
        # Even a mutated copy of the menu cannot select the protected line.
        only["at"] = "cart/task.py:3"
        self.assertEqual(choices.resolve([1], read, scope=scope), result["evidence"][1:])
        with self.assertRaisesRegex(ValueError, "Unknown row"):
            choices.resolve([2], read, scope=scope)
        for changed in (None, EditScope(["cart/test_task.py"])):
            with self.assertRaisesRegex(ValueError, "scope changed"):
                choices.resolve([1], read, scope=changed)
        self.worker.write_text("# protected line edited after lookup\n")
        with self.assertRaisesRegex(ValueError, "Evidence changed"):
            choices.resolve([1], read, scope=scope)

    def test_protected_only_is_distinct_from_absence_and_ambiguity(self):
        def read():
            return self.select("cart/policy.py:1", source="none")

        scope = EditScope(["cart/"])
        choices = SiteChoices.from_answer(read(), scope=scope)
        self.assertEqual(choices.message["status"], "protected_only")
        self.assertEqual(choices.message["protected_omitted"], 2)
        self.assertFalse(choices.message["rows"])
        with self.assertRaises(ValueError):
            choices.resolve([1], read, scope=scope)
        with self.assertRaises(ValueError):
            SiteChoices.from_answer(read(), scope=["cart"])
        for query, expected in [("clamp", "ambiguous"), ("not_here", "no_visible_matches")]:
            choice = SiteChoices.from_answer(self.select(query), scope=scope)
            self.assertEqual(choice.message["status"], expected)
            self.assertFalse(choice.message["rows"])

    def test_site_choices_respect_source_and_visibility(self):
        def read():
            return self.select("stock.held", "consumers", source="none")

        choices = SiteChoices.from_answer(read())
        self.assertNotIn("untrusted_line", json.dumps(choices.message))
        self.assertEqual(choices.message["source"], "omitted")
        self.assertFalse(SiteChoices.from_answer(self.select("clamp")).message["rows"])
        graph.restrict(self.db, ["cart"])
        with self.assertRaisesRegex(ValueError, "changed"):
            choices.resolve([1], read)
        self.assertFalse(SiteChoices.from_answer(read()).message["rows"])

    def test_column_ambiguity_and_qualified_lookup(self):
        a = self.select("parts.total", "writers")
        self.assertEqual([s["at"] for s in a["sites"]], ["cart/write.sql:1"])
        self.assertEqual(
            [s["at"] for s in self.select("parts.total", "readers")["sites"]], ["cart/read.sql:1"]
        )
        target = a["evidence"][0]["target"]
        self.write("other/task.sql", "UPDATE parts SET total=7;\n")
        self.refresh()
        a = self.select("parts.total", "writers")
        self.assertEqual((a["status"], a["sites"]), ("ambiguous", []))
        self.assertEqual([s["at"] for s in self.select(target, "writers")["sites"]], ["cart/write.sql:1"])

    def test_changed_site_and_missing_parser_withhold_positions(self):
        first = self.select("stock.held", "consumers")
        self.receive.write_text("# new content\n")
        stale = self.select("stock.held", "consumers")
        self.assertEqual(
            (stale["status"], stale["source"], stale["sites"], stale["snippets"]),
            ("incomplete", "withheld_stale", [], []),
        )
        self.write("cart/broken.py", "def broken(:\n")
        self.refresh()
        bad = self.select("stock.held", "publishers")
        self.assertIn("parse_errors", bad["gaps"])
        self.assertEqual((bad["status"], bad["sites"]), ("incomplete", []))
        with self.assertRaisesRegex(ValueError, "snapshot"):
            self.select("stock.held", "consumers", expected_generation=first["snapshot_info"]["generation"])

    def test_size_and_count_truncation_never_produces_a_shortlist(self):
        for i in range(7):
            self.write(f"ship/unit{i}.py", f"@broker.subscriber('stock.held')\ndef track{i}(n): pass\n")
        self.refresh()
        for opts in (dict(limit=7), dict(limit=8, max_bytes=2048)):
            a = self.select("stock.held", "consumers", **opts)
            self.assertTrue(a["truncated"])
            self.assertEqual(a["status"], "incomplete")
            self.assertEqual(a["sites"], [])
            self.assertLessEqual(len(json.dumps(a)), opts.get("max_bytes", 8192))
        result = self.select("stock.held", "consumers", limit=8, max_bytes=16384)
        self.assertEqual(len(result["sites"]), 8)

    def test_settings_require_visible_unique_proof(self):
        with self.db:
            self.db.execute(
                "INSERT INTO edges VALUES(?,?,?,?,?)",
                ("cart/policy.py", "config:queue", "resolves_to", "topic:voucher", 1),
            )
            self.db.execute(
                "INSERT INTO edges VALUES(?,?,?,?,?)",
                ("pack/save.py", "listener", "consumes", "config:queue", 1),
            )
        result = self.select("voucher", "consumers")
        self.assertEqual([s["at"] for s in result["sites"]], ["pack/save.py:1"])
        self.assertEqual(result["evidence"][0]["configuration"][0]["path"], "cart/policy.py")
        with self.db:
            self.db.execute(
                "INSERT INTO edges VALUES(?,?,?,?,?)",
                ("cart/task.py", "config:queue", "resolves_to", "topic:alternate", 1),
            )
        result = self.select("voucher", "consumers")
        self.assertEqual((result["status"], result["sites"]), ("ambiguous", []))
        graph.restrict(self.db, ["pack"])
        self.assertFalse(self.select("voucher", "consumers")["sites"])

    def test_separate_clusters_and_two_relations_on_one_line(self):
        with self.db:
            for folder in ("pack", "other"):
                for fn in ("receiver", "watcher"):
                    self.db.execute(
                        "INSERT INTO edges VALUES(?,?,?,?,?)",
                        (
                            folder + ("/save.py" if folder == "pack" else "/v2.py"),
                            fn,
                            "consumes",
                            "topic:" + folder + "/reserved",
                            1,
                        ),
                    )
        both = self.select("reserved", "consumers")
        self.assertEqual((both["status"], both["sites"]), ("ambiguous", []))
        one = self.select("pack/reserved", "consumers")
        self.assertEqual(len(one["sites"]), 1)
        self.assertEqual(one["sites"][0]["evidence"], [0, 1])
        graph.restrict(self.db, ["pack"])
        limited = self.select("reserved", "consumers")
        self.assertEqual(one["sites"], limited["sites"])
        self.assertNotIn("other/", json.dumps(limited))

    def test_grant_and_source_policy(self):
        graph.restrict(self.db, ["cart"])
        self.assertEqual(len(self.select("clamp")["sites"]), 2)
        denied = self.select("stock.held", "consumers")
        self.assertNotIn("pack/", json.dumps(denied))
        self.assertEqual(denied["sites"], [])
        result = graph.run_tool(
            self.db, "contextvoyage_explore", dict(query="stock.held", sites="publishers"), allow_source=False
        )
        self.assertEqual(len(result["sites"]), 1)
        self.assertEqual((result["source"], result["snippets"]), ("omitted", []))
        self.assertNotIn("broker.publish", json.dumps(result))
        self.assertEqual(result["analysis"]["working_tree"], "unchecked")

    def test_unrelated_compiler_gaps_do_not_mask_verified_calls(self):
        from contextvoyage.agent_sites import _caller_gaps

        with self.db:
            for path in ("pack/task.tsx", "cart/util.java"):
                self.db.execute("INSERT INTO files VALUES(?, 'hash', NULL)", (path,))
                self.db.execute("INSERT INTO call_gaps VALUES(?,1,'[]')", (path,))
        self.assertEqual(_caller_gaps(self.db, "cart/file.kt"), 1)
        self.assertEqual(_caller_gaps(self.db, "pack/old.js"), 1)
        result = self.select("cart/policy.py:1")
        self.assertIn("unresolved_calls", result["gaps"])
        self.assertEqual(result["analysis"]["unresolved_calls"], 2)
        self.assertEqual(result["analysis"]["unresolved_calls_in_language_family"], 0)
        self.assertEqual(len(result["sites"]), 2)
        with self.db:
            self.db.execute("INSERT INTO call_gaps VALUES('cart/task.py', 1,'[]')")
        self.assertFalse(self.select("cart/policy.py:1")["sites"])
        graph.restrict(self.db, ["pack"])
        self.assertEqual(_caller_gaps(self.db, "pack/file.kt"), 0)

    def test_validation_cli_and_mcp(self):
        for query, role in (
            ("???", "callers"),
            ("stock .*", "consumers"),
            ("name", "writers"),
            ("stock", "different"),
        ):
            with self.assertRaises(ValueError):
                self.select(query, role)
        with self.assertRaisesRegex(ValueError, "Choose"):
            self.select("clamp", to="apply")
        request = dict(query="stock.held", sites="consumers", source="none")
        wire = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": dict(name="contextvoyage_explore", arguments=request),
        }
        mcp = json.loads(engine.dispatch(self.db, wire, explore=True)["result"]["content"][0]["text"])
        output = subprocess.check_output(
            [
                sys.executable,
                "-m",
                "contextvoyage",
                "--db",
                str(self.db_path),
                "explore",
                "stock.held",
                "--sites",
                "consumers",
                "--source",
                "none",
            ]
        )
        cli = json.loads(output)
        for answer in (mcp, cli):
            answer["snapshot_info"].pop("analyzed_at")
            self.assertEqual(answer["snippets"], [])
        self.assertEqual(mcp, cli)
        self.assertNotIn("sites", graph.run(self.db, "contextvoyage_explore", query="stock.held"))
        self.refresh(False)
        no_source = self.select("stock.held", "consumers")
        self.assertEqual((no_source["source"], len(no_source["sites"])), ("not_retained", 1))
