"""Local setup and review should describe the actual, private selection."""

import io
import json
import re
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from contextvoyage import engine, graph, onboarding, web
from tests.test_hub import commit


class WorkspaceCoverage(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name).resolve() / "my shop"
        self.home = self.root.parent / "private"
        self.root.mkdir()
        self.workspace = web.Workspace(self.home, demo=False)

    def cli(self, *args, cwd=None, exit_code=None):
        argv = ["contextvoyage", *args, "--home", str(self.home)]
        with (
            patch.object(Path, "cwd", return_value=cwd or self.root),
            patch.object(sys, "argv", argv),
            redirect_stdout(io.StringIO()) as out,
            redirect_stderr(io.StringIO()) as err,
        ):
            try:
                engine.main()
            except SystemExit as exc:
                self.assertEqual(exc.code, exit_code, err.getvalue())
            else:
                self.assertIsNone(exit_code)
        return out.getvalue() + err.getvalue()

    def test_h2_readable_without_supported_code(self):
        (self.root / "README.md").write_text("# My Swift project\n")
        (self.root / "main.swift").write_text("func main() {}\n")
        text = self.cli("init", "--yes")
        self.assertNotIn("ContextVoyage is ready", text)
        text = self.cli("doctor", exit_code=1)
        self.assertIn("MCP index_status OK", text)
        self.assertIn("No supported source files", text)
        self.assertIn(".swift", text)
        self.assertIn("Last refresh", text)
        self.assertIn("Compilers", text)
        self.assertIn("contextvoyage init", text)
        (self.root / "api.py").write_text("def buy(): pass\n")
        self.cli("refresh")
        text = self.cli("doctor")
        self.assertIn("Python", text)
        self.assertIn("Wider coverage unknown", text)

    def test_h2_cli_sample_never_overwrites_or_inherits_git_settings(self):
        directory = self.root / "demo"
        with patch.dict("os.environ", GIT_DIR=str(self.home / "wrong")):
            onboarding.create_sample(directory)
        self.assertFalse((self.home / "wrong").exists())
        self.assertEqual(len(list(directory.glob("*/.git"))), 4)
        with self.assertRaises(FileExistsError):
            onboarding.create_sample(directory)
        self.cli("init", str(directory), "--yes", "--only", "orders", "--only", "shipping")
        text = self.cli("review", "--workspace", str(directory), "--file", "orders/api.py")
        self.assertIn("shipping/listener.py", text)
        self.assertNotIn("warehouse/release.py", text)

    def test_commerce_quick_start_counts_before_and_after_removal(self):
        directory = self.root / "commerce"
        onboarding.create_sample(directory)
        selection = ("init", str(directory), "--yes", "--client", "none", "--only", "orders", "--only", "shipping")
        self.cli(*selection)
        scope = ("--workspace", str(directory))
        draft = self.cli("team-review", *scope, "orders/api.py")
        self.assertIn("Previous consumers unavailable · 1 current consumer · visible index only", draft)
        self.assertIn("shipping/listener.py:1", draft)
        self.cli(*selection, "--only", "warehouse")
        before = self.cli("review", *scope, "--file", "orders/api.py", "--mode", "before")
        self.assertIn("Previous consumers unavailable · 2 current consumers · visible index only", before)
        self.assertIn("warehouse/release.py:1", before)
        publisher = directory / "orders/api.py"
        publisher.write_text(re.sub(r"await broker.publish.*", "pass", publisher.read_text()))
        after = self.cli("review", *scope, "--explain")
        self.assertIn("2 previous consumers · 0 current consumers · visible index only", after)

    def test_h2_report_scope_from_zero_to_two_linked_services(self):
        web.sample(self.root)
        for repo in self.root.iterdir():
            commit(repo, 1700000000)
        names = ["orders", "shipping", "warehouse", "partners"]
        for size, services in enumerate((0, 1, 2, 2), 1):
            chosen = names[:size]
            self.workspace.add(self.root, dict(only=chosen))
            args = ("review", "--file", "orders/api.py", "--mode", "before")
            result = json.loads(self.cli(*args, "--json"))
            self.assertEqual(result["summary"]["services"], services)
            scope = result["summary"]["workspace_coverage"]
            self.assertEqual(scope["repositories"], sorted(chosen))
            self.assertIsNone(scope["expected"])
            self.assertGreater(scope["code_files"], 0)
            text = self.cli(*args)
            self.assertIn("Wider coverage unknown", text)
            self.assertIn("Selected repositories", text)
            for name in chosen:
                self.assertIn(name, text)

    def test_metadata_only_checkout_in_a_mixed_workspace(self):
        web.sample(self.root)
        shipping = self.root / "shipping"
        (shipping / "listener.py").rename(shipping / "listener.swift")
        for repo in self.root.iterdir():
            commit(repo, 1700000000)
        self.cli("init", "--only", "orders", "--only", "shipping", "--only", "partners", "--yes")
        text = self.cli("doctor", exit_code=1)
        self.assertIn("Metadata only", text)
        result = json.loads(self.cli("review", "--file", "orders/api.py", "--json"))
        coverage = result["workspace_coverage"]
        self.assertEqual(coverage["metadata_only"], ["shipping"])
        self.assertEqual(coverage["source_repositories"], ["orders"])
        self.assertEqual(coverage["contract_only"], ["partners"])
        self.assertIn("metadata_only_repositories", result["gaps"])
        self.assertIsNone(result["summary"]["current_consumers"])
        (shipping / "listener.swift").rename(shipping / "listener.py")
        self.cli("refresh", "--repo", "shipping")
        self.assertNotIn("Metadata only", self.cli("doctor"))

    def test_h2_explicit_inventory_and_restricted_reads(self):
        web.sample(self.root)
        for repo in self.root.iterdir():
            commit(repo, 1700000000)
        folder = dict(only=["orders", "shipping"], team_hosts={})
        key = self.workspace.add(self.root, folder)["key"]
        with closing(sqlite3.connect(self.home / (key + ".sqlite"))) as db:
            status = graph.run(db, "index_status")
            self.assertEqual(status["workspace_coverage"]["expected"], folder["only"])
            self.assertEqual(status["workspace_coverage"]["missing"], [])
            db.execute("DELETE FROM metadata WHERE key='source_inventory'")
            self.assertEqual(
                graph.run(db, "index_status")["workspace_coverage"], status["workspace_coverage"]
            )
            graph.restrict(db, ["orders"])
            self.assertIsNone(graph.run(db, "index_status").get("workspace_coverage"))
            self.assertNotIn(
                "workspace_coverage", graph.run(db, "review_change", paths=["orders/api.py"])["summary"]
            )
        (self.root / "shipping").rename(self.root / "elsewhere")
        message = self.cli("doctor", exit_code=1)
        self.assertIn("shipping", message)
        self.assertIn("missing", message.lower())

    def test_h2_removing_a_team_checkout_keeps_the_expected_inventory(self):
        web.sample(self.root)
        for repo in self.root.iterdir():
            commit(repo, 1700000000)
        team = self.root.parent / "team.json"
        declared = ["orders", "shipping"]
        team.write_text(json.dumps(dict(repositories=declared, hosts={})))
        self.cli("init", "--team-config", str(team), "--yes", "--client", "none")
        key = next(iter(self.workspace.catalog_entries()))

        def select(names):
            choices = self.workspace.run("workspace_checkouts", key)
            args = dict(selection_id=choices["selection_id"], only=names)
            self.workspace.run("add", value=choices["root"], args=args)
            report = self.workspace.run("change_review", key, args={"paths": ["orders/api.py"]})
            return report["report"]["workspace_coverage"]

        result = select(["orders", "warehouse"])
        self.assertEqual(result["repositories"], ["orders", "warehouse"])
        self.assertEqual(result["expected"], declared)
        self.assertEqual(result["missing"], ["shipping"])
        self.assertIn("shipping", self.cli("doctor", exit_code=1))
        self.assertFalse(select(declared)["missing"])
        self.cli("doctor")
        self.cli("init", "--exclude", "shipping", "--yes", "--client", "none")
        self.assertIn("shipping", self.cli("doctor", exit_code=1))
        self.assertEqual(json.loads(team.read_text())["repositories"], declared)

    def test_h2_parent_hint_requires_active_in_scope_checkout(self):
        web.sample(self.root)
        for repo in self.root.iterdir():
            commit(repo, 1700000000)
        self.workspace.add(self.root, dict(only=["orders"]))
        for repo, allowed in (("orders", True), ("shipping", False)):
            for command in ("review", "doctor", "refresh"):
                text = self.cli(command, cwd=self.root / repo, exit_code=2)
                self.assertEqual(f"--workspace '{self.root}'" in text, allowed, text)
        text = self.cli("init", "--yes", cwd=self.root / "orders")
        self.assertIn(f"--workspace '{self.root}'", text)
        child = self.cli("doctor", cwd=self.root / "orders")
        self.assertNotIn("shipping", child)
        self.assertNotIn("warehouse", child)
        (self.root / "orders/.git").rename(self.root / "orders/old")
        self.assertNotIn(f"--workspace '{self.root}'", self.cli("doctor", cwd=self.root / "orders"))

    def test_h2_agent_instructions_follow_saved_profiles(self):
        (self.root / "orders.py").write_text("def buy(): pass\n")
        for client, option, profile, expected in (
            ("claude", ["--review-tools"], "focused", "get_evidence"),
            ("cursor", ["--compact"], "compact", "file_at"),
            ("codex", [], "full", "file_at"),
        ):
            self.cli("init", "--yes", "--client", client, *option)
            repeated = self.cli("init", "--yes")
            self.assertIn(profile, repeated)
            prompt = self.cli("connect", "--instructions", client)
            listed = engine.dispatch(
                None,
                {"jsonrpc": "2.0", "method": "tools/list", "id": 1},
                compact=profile == "compact",
                review_tools=profile == "focused",
            )
            tools = {t["name"] for t in listed["result"]["tools"]}
            self.assertIn(expected, prompt)
            rows = [line for line in repeated.splitlines() if "Agent review" in line and profile in line]
            self.assertEqual(len(rows), 1)
            for text in (prompt, rows[0]):
                self.assertIn(expected, text)
                self.assertFalse((set(re.findall(r"\w+_\w+", text)) & graph.FUNCTIONS.keys()) - tools)
            if client == "claude":
                self.assertNotIn("file_at", repeated)
