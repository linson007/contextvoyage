"""Exercise managed project commands with private, disposable indexes."""

import importlib.util
import io
import json
import shlex
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from contextvoyage import engine, onboarding, web
from tests.support import INSTALLED


class SetupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / "private"
        self.root = self.home.parent / "my shop"
        self.root.mkdir()
        self.source = self.root / "routes.py"
        self.source.write_text('@app.post("/buy")\ndef buy(): pass\n')

    def cli(self, action, *args):
        root = ["--root"] if action == "connect" else []
        argv = ["contextvoyage", action, *root, str(self.root), "--home", str(self.home), *args]
        with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as out:
            engine.main()
            return out.getvalue()

    def managed(self, *args):
        argv = ["contextvoyage", *args, "--home", str(self.home)]
        with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as out:
            engine.main()
            return out.getvalue()

    def test_cli_skill_without_mcp(self):
        preview = self.cli("connect", "--skill", "--print")
        self.assertTrue(preview.startswith("---\nname: contextvoyage\n"))
        self.cli("init", "--yes", "--client", "none")
        with patch.object(onboarding, "probe", side_effect=AssertionError):
            self.assertEqual(self.cli("connect", "--skill", "--status").count("Missing"), 3)
            self.cli("connect", "codex", "claude", "cursor", "--skill")
            for folder in (".agents", ".claude", ".cursor"):
                path = self.root / folder / "skills/contextvoyage/SKILL.md"
                self.assertEqual(path.read_text(), preview)
                self.assertNotIn(str(self.root), preview)
            self.assertFalse(any((self.root / name).exists() for name in onboarding.CLIENTS.values()))
            self.assertEqual(self.cli("connect", "--skill", "--status").count("Installed"), 3)
            self.cli("connect", "cursor", "--skill")
            path.write_text("custom")
            self.assertIn("Different", self.cli("connect", "--skill", "--status"))
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                self.cli("connect", "cursor", "--skill")
            self.assertEqual(path.read_text(), "custom")
        answer = json.loads(self.managed("explore", "buy", "--workspace", str(self.root), "--source", "none"))
        self.assertIn("generation", answer["snapshot_info"])

    def test_disconnect_respects_existing_clients_and_local_edits(self):
        self.cli("init", "--yes", "--client", "none")
        other = {"other": {"command": "never-run"}}
        claude = self.root / ".mcp.json"
        claude.write_text(json.dumps({"mcpServers": other, "meta": ["preserve"]}))
        clients = ("claude", "cursor", "codex")
        self.cli("connect", *clients, "--both")
        self.assertEqual(self.cli("connect", "--status").count("MCP profile · Explore"), 3)
        result = self.cli("connect", *clients, "--verify")
        self.assertEqual(result.count("Explore · 1 tool · local stdio verified"), 3)
        original = claude.read_bytes()
        skill = onboarding.skill_path(self.root, "codex")
        skill.write_text("modified")
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            self.cli("connect", *clients, "--both", "--remove")
        self.assertEqual(original, claude.read_bytes())
        self.assertEqual(skill.read_text(), "modified")
        skill.write_bytes(onboarding.SKILL.read_bytes())
        self.assertIn("Changed 6", self.cli("connect", *clients, "--both", "--remove"))
        self.assertEqual(json.loads(claude.read_text()), {"mcpServers": other, "meta": ["preserve"]})
        self.assertFalse(skill.exists())
        self.assertEqual((self.root / ".codex/config.toml").read_text(), "")
        self.assertIn("Changed 0", self.cli("connect", *clients, "--both", "--remove"))
        self.assertTrue(next(self.home.glob("*.sqlite")).is_file())
        for flags, count in [(("--compact",), 12), (("--review-tools",), 8), ((), 45)]:
            self.cli("connect", "cursor", *flags)
            self.assertIn(f"{count} tools", self.cli("connect", "cursor", "--verify"))
            self.cli("connect", "cursor", "--remove")

    def test_upgrade_only_known_skills_and_leave_mcp_untouched(self):
        import hashlib
        from contextvoyage import client_lifecycle

        self.cli("init", "--yes", "--client", "none")
        self.cli("connect", "claude", "--both", "--compact")
        config = self.root / ".mcp.json"
        original = config.read_bytes()
        skill = onboarding.skill_path(self.root, "claude")
        skill.write_text("private changes")
        for action in [
            ("--upgrade",),
            ("--remove",),
            ("--verify", "--skill", "claude"),
            ("claude", "--skill", "--upgrade"),
            ("claude", "--remove", "--compact"),
        ]:
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                self.cli("connect", *action)
        self.assertEqual(skill.read_text(), "private changes")
        with patch.object(client_lifecycle, "KNOWN_SKILLS", {hashlib.sha256(skill.read_bytes()).hexdigest()}):
            self.assertIn("Upgraded", self.cli("connect", "claude", "--skill", "--upgrade"))
        self.assertEqual(skill.read_bytes(), onboarding.SKILL.read_bytes())
        self.assertEqual(original, config.read_bytes())
        self.assertIn("Changed 0", self.cli("connect", "claude", "--skill", "--upgrade"))
        config.write_text('{"mcpServers":{"contextvoyage":{"command":"never-run"}}}')
        with patch.object(onboarding.subprocess, "check_output", side_effect=AssertionError):
            for action in ("--remove", "--verify"):
                with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                    self.cli("connect", "claude", action)
        self.assertIn("never-run", config.read_text())

    @unittest.skipUnless(sys.version_info >= (3, 11), "tomllib is required to merge existing settings")
    def test_disconnect_preserves_toml_comments_and_other_entries(self):
        self.cli("init", "--yes", "--client", "none")
        config = self.root / ".codex/config.toml"
        config.parent.mkdir()
        original = '# previous config\n[mcp_servers.parts]\ncommand="other"\n'
        config.write_text(original)
        self.cli("connect", "codex")
        self.cli("connect", "codex", "--remove")
        self.assertEqual(config.read_text(), original)
        self.cli("connect", "codex")
        modified = config.read_text().replace(
            "[mcp_servers.contextvoyage]", "[mcp_servers.contextvoyage] # mine"
        )
        config.write_text(modified)
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            self.cli("connect", "codex", "--remove")
        self.assertEqual(config.read_text(), modified)

    def test_both_preflight_and_profile_preservation(self):
        self.cli("init", "--yes", "--client", "none")
        link = self.root / ".agents"
        link.symlink_to(self.home, target_is_directory=True)
        for flags in (("claude", "codex", "--both"), ("claude", "--skill", "--compact"), ("--skill",)):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                self.cli("connect", *flags)
        self.assertFalse((self.home / "skills").exists())
        self.assertFalse((self.root / ".claude").exists())
        config = self.root / ".mcp.json"
        self.assertFalse(config.exists())
        self.cli("connect", "claude", "--both")
        self.assertTrue((self.root / ".claude/skills/contextvoyage/SKILL.md").is_file())
        original = config.read_text()
        self.assertEqual(json.loads(original)["mcpServers"]["contextvoyage"]["args"][-1], "--explore")
        self.cli("connect", "claude", "cursor", "--both", "--compact")
        self.assertEqual(original, config.read_text())
        self.assertIn("--compact", (self.root / ".cursor/mcp.json").read_text())

    @unittest.skipUnless(
        shutil.which("javac") and shutil.which("java") and importlib.util.find_spec("tree_sitter_java"),
        "Requires JDK 17+ and Java grammar",
    )
    def test_managed_java_groups_survive_refresh_and_disable_cleanly(self):
        api = self.root / "shop/api/src/main/java"
        lib = self.root / "shop/lib/src/main/java"
        for folder in (api, lib):
            folder.mkdir(parents=True)
        (api / "Reader.java").write_text("class Reader { void run() { Books.read(); } }")
        books = lib / "Books.java"
        source = """class Books {
            static void read() { String data = restTemplate.getForObject("https://books/all", String.class); }
            static RestTemplate restTemplate;
        }
        class RestTemplate { String getForObject(String url, Class type) { return ""; } }
        """
        books.write_text(source)
        group = "shop/api/src/main/java,shop/lib/src/main/java"
        self.cli("init", "--yes", "--java-group", group)
        workspace = web.Workspace(self.home, demo=False)
        (key,) = workspace.repos
        self.assertEqual(workspace.selection(key)["java_groups"], [group])
        with closing(sqlite3.connect(self.home / (key + ".sqlite"))) as db:

            def links():
                return set(db.execute("SELECT src,dst FROM edges WHERE rel='java_calls'"))

            caller = "java:shop/api/src/main/java/Reader.java.Reader.run"
            method = "java:shop/lib/src/main/java/Books.java.Books.read"
            original = links()
            self.assertIn((caller, method), original)
            self.assertIn((method, method + ".data"), original)
            with patch("contextvoyage.java_analysis.compile_files", side_effect=AssertionError):
                self.cli("refresh")
            books.unlink()
            self.cli("refresh")
            self.assertFalse(links())
            books.write_text(source)
            workspace.run("refresh", key)
            self.assertEqual(links(), original)
            self.cli("refresh", "--no-java-modules")
            self.assertFalse(links())
            self.assertNotIn("java_groups", workspace.selection(key))
            self.cli("refresh", "--java-modules")
            self.assertNotIn((caller, method), links())
            self.assertIn((method, method + ".data"), links())

    @unittest.skipUnless(INSTALLED, "TypeScript helper and grammar")
    def test_managed_typescript_reexports_refresh_and_disable(self):
        shop = self.root / "shop"
        shop.mkdir()
        (shop / "quota.ts").write_text("export function checkQuota(n: number) {return n < 50}")
        barrel = shop / "index.ts"
        barrel.write_text('export {checkQuota as allowed} from "./quota"')
        (shop / "submit.ts").write_text(
            'import {allowed} from "./index"\nexport function submit(n: number) {return allowed(n)}'
        )
        (self.root / "other").mkdir()
        (self.root / "other/api.ts").write_text(
            'import {checkQuota} from "../shop/quota"\nexport function outside() {return checkQuota(2)}'
        )
        self.cli("init", "--typescript", "--yes", "--client", "none")

        def lookup():
            return json.loads(self.managed("explore", "Who calls checkQuota?", "--workspace", str(self.root)))

        self.assertEqual([e["path"] for e in lookup()["evidence"]], ["shop/submit.ts"])
        with patch("contextvoyage.ts_analysis.compile_files", side_effect=AssertionError):
            self.cli("refresh")
        barrel.unlink()
        self.cli("refresh")
        self.assertFalse(lookup()["evidence"])
        barrel.write_text('export {checkQuota as allowed} from "./quota"')
        self.cli("refresh")
        self.assertEqual(lookup()["evidence"][0]["relation"], "ts_calls")
        self.cli("init", "--only", "shop", "--yes", "--client", "none")
        self.assertEqual(lookup()["analysis"]["compilers"], [".ts"])
        self.assertEqual([e["path"] for e in lookup()["evidence"]], ["shop/submit.ts"])
        self.cli("refresh", "--no-typescript")
        self.assertEqual(lookup()["analysis"]["compilers"], [])
        self.assertFalse(lookup()["evidence"])

    @unittest.skipUnless(shutil.which("go") and importlib.util.find_spec("tree_sitter_go"), "Go")
    def test_managed_go_refresh_and_disable(self):
        (self.root / "go.mod").write_text("module example.org/shop\n")
        (self.root / "fees.go").write_text("package shop\nfunc Fee() int { return 3 }\n")
        source = self.root / "orders.go"
        source.write_text("package shop\nfunc Checkout() int {return Fee()}\n")
        self.cli("init", "--yes", "--go", "--client", "none")

        def lookup():
            return json.loads(self.managed("explore", "Who calls Fee?", "--workspace", str(self.root)))

        self.assertEqual(lookup()["evidence"][0]["path"], "orders.go")
        source.unlink()
        self.cli("refresh")
        self.assertFalse(lookup()["evidence"])
        self.assertEqual(lookup()["analysis"]["compilers"], [".go"])
        self.cli("refresh", "--no-go")
        self.assertFalse(lookup()["analysis"]["compilers"])

    def test_java_groups_require_one_folder_and_enabled_compiler(self):
        for args in (
            ["--java-group", "a/src/main/java,b/src/main/java"],
            ["--no-java-modules", "--java-group", "a/src/main/java,a/src/test/java"],
        ):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.cli("init", "--yes", *args)

    def test_watch_during_init(self):
        with patch.object(onboarding, "sleep", side_effect=[None, KeyboardInterrupt]):
            output = self.cli("init", "--yes", "--watch", "--client", "none", "--watch-interval", "2")
            self.assertIn("Refreshed ", output)
        with patch.object(onboarding, "sleep", side_effect=KeyboardInterrupt):
            self.assertIn("every 60 seconds", self.cli("init", "--yes", "--watch", "--client", "none"))

    def test_early_watch_skips_idle_and_excluded_edits(self):
        hidden = self.root / "private"
        hidden.mkdir()
        self.cli("init", "--yes", "--exclude", "private", "--client", "none")

        def lookup():
            return json.loads(self.managed("explore", "symbol:pay", "--workspace", str(self.root)))

        def tick(delay):
            self.assertEqual(delay, 2)
            action = next(actions)
            if action == "hidden":
                (hidden / "secret.py").write_text("def pay(): pass")
            elif action == "replace":
                self.source.write_text("def pay(): pass\n")
            elif action == "delete":
                self.assertEqual(lookup()["matches"][0]["path"], "routes.py")
                self.source.unlink()
            elif action == "restore":
                self.assertFalse(lookup()["matches"])
                self.source.write_text("def pay(): return 17\n")
            elif action == "stop":
                raise KeyboardInterrupt

        actions = iter(["idle", "hidden", "replace", "delete", "restore", "stop"])
        with patch.object(onboarding, "sleep", side_effect=tick):
            output = self.cli("refresh", "--watch", "--watch-interval", "2")
        self.assertEqual(output.count("Refreshed "), 3)
        self.assertIn("return 17", str(lookup()["snippets"]))
        self.assertEqual(self.indexed_paths(), {"routes.py"})

    def test_watch_interval_requires_explicit_watch_and_valid_range(self):
        self.cli("init", "--yes", "--client", "none")
        for args in (
            ["--watch-interval", "2"],
            ["--watch", "--watch-interval", "0"],
            ["--watch", "--watch-interval", "61"],
        ):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.cli("refresh", *args)

    def test_workspace_selection_isolates_refresh_watch_and_reads(self):
        other = self.root.parent / "other"
        for root in (self.root, other):
            (root / "api/.git").mkdir(parents=True)
            (root / "api/main.py").touch()
            self.managed("init", str(root), "--yes", "--all-folders")
        catalog = web.Workspace(self.home, demo=False)
        key = next(k for k, path in catalog.repos.items() if path == str(other))
        self.assertIn(f"{key}  {other}", self.managed("workspaces", "list"))
        for root in (self.root, other):
            (root / "api/new.py").touch()
            (root / "loose.py").touch()
        with patch.object(onboarding, "sleep", side_effect=[None, KeyboardInterrupt]):
            output = self.managed("refresh", "--workspace", "other", "--repo", "api", "--watch")
        self.assertIn(f"Refreshing {other} (api)", output)

        def outside_scope(_):
            (other / "loose.py").write_text("def hidden(): pass\n")

        with patch.object(onboarding, "sleep", side_effect=[None, KeyboardInterrupt]):
            before = onboarding.watch_stamp(catalog, key, other, ["api"])
            outside_scope(None)
            self.assertEqual(onboarding.watch_stamp(catalog, key, other, ["api"]), before)
            output = self.managed(
                "refresh", "--workspace", "other", "--repo", "api", "--watch", "--watch-interval", "1"
            )
            self.assertNotIn("Refreshed ", output)
        self.assertEqual(json.loads(self.managed("index_status", "--workspace", key))["files"], 2)
        self.assertEqual(json.loads(self.managed("index_status", "--workspace", str(self.root)))["files"], 2)
        self.assertIn("Files 3", self.managed("refresh", "--workspace", key))
        self.assertEqual(json.loads(self.managed("index_status", "--workspace", self.root.name))["files"], 2)
        config = json.loads(self.managed("connect", "--print", "--workspace", "other"))
        self.assertIn(str(self.home / (key + ".sqlite")), config["mcpServers"]["contextvoyage"]["args"])
        with patch.object(web, "start") as start:
            self.managed("web", "--workspace", "other")
            self.assertEqual(start.call_args.args[1], key)
            start.reset_mock()
            self.managed("web", "--workspace", "other", "--organization", "org.sqlite")
            self.assertEqual(start.call_args.args[1], key)
            self.assertEqual(start.call_args.args[0].organization, Path("org.sqlite"))

    def test_workspace_ambiguity_and_conflicting_targets(self):
        self.cli("init", "--yes")
        other = self.root.parent / "nested" / self.root.name
        other.mkdir(parents=True)
        self.managed("init", str(other), "--yes")
        for args, expected in (
            (["refresh", "--workspace", self.root.name], "Ambiguous workspace"),
            (["init", "--workspace", "missing", "--yes"], "Unknown workspace"),
            (["refresh", str(other), "--workspace", str(self.root)], "either a project root"),
            (["--db", "other.sqlite", "serve", "--workspace", str(other)], "either --workspace"),
        ):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                self.managed(*args)
            self.assertIn(expected, err.getvalue())

    def test_exact_root_retry_and_cli_only_setup(self):
        intro = self.cli("init", "--yes", "--client", "none")
        self.assertIn("CLI only", intro)
        self.assertNotIn("Agent review · manual", intro)
        lookup = next(
            line.strip() for line in intro.splitlines() if "contextvoyage explore --workspace" in line
        )
        argv = shlex.split(lookup)
        self.assertEqual(argv[argv.index("--workspace") + 1], str(self.root))
        self.assertEqual(argv[argv.index("--home") + 1], str(self.home))
        with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as out:
            engine.main()
        self.assertIn("routes.py", out.getvalue())
        self.assertIn("expected with --client none", self.cli("doctor"))
        question = "Who calls 'buy' and $(other)?"
        with patch.object(Path, "cwd", return_value=self.root):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as caught:
                self.managed("explore", question)
            self.assertEqual(caught.exception.code, 2)
            argv = shlex.split(err.getvalue().split("Retry from this folder with ")[1])
            self.assertIn(question, argv)
            self.assertEqual(argv[argv.index("--workspace") + 1], str(self.root))
            with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as out:
                engine.main()
            self.assertIn("snapshot_info", json.loads(out.getvalue()))
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                self.managed("--db", "absent", "explore", question)
            self.assertNotIn("Retry from", err.getvalue())
        with patch.object(Path, "cwd", return_value=self.root.parent):
            self.assertFalse(onboarding.read_retry(self.home))

    def test_scope_guidance_keeps_installed_profiles_on_opt_out(self):
        for name in ("orders", "outside"):
            directory = self.root / name
            directory.mkdir()
            (directory / "buy.py").write_text("def buy(): pass\n")
        self.cli("init", "--only", "orders", "--client", "claude", "--explore", "--yes")
        repeated = self.cli("init", "--yes", "--client", "none")
        self.assertIn("Existing MCP entries are unchanged", repeated)
        self.assertIn("Agent review · Claude Code · explore", repeated)
        self.assertNotIn("CLI only", repeated)
        for text in (repeated, self.cli("doctor")):
            self.assertIn("Fixed folder selection", text)
            self.assertIn("init --teams --reconfigure", text)
            self.assertIn("entire selected index", text)
            self.assertNotIn("outside", text)

    def test_grouped_help_covers_every_spelling(self):
        import argparse
        import re
        from contextvoyage import cli

        parser = cli.build_parser()
        text = parser.format_help()
        self.assertIn("Get started", text)
        self.assertLess(len(text.splitlines()), 80)
        commands = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        self.assertEqual(len(commands.choices), 65)
        for spelling in commands.choices:
            self.assertRegex(text, rf"(?<![\w-]){re.escape(spelling)}(?![\w-])")
            self.assertNotIn("COMMAND [ARGS]", commands.choices[spelling].format_usage())
        self.assertIn("contextvoyage serve", commands.choices["serve"].format_usage())
        self.assertIn("defaults to Explore", " ".join(commands.choices["serve"].format_help().split()))

    def test_preflight_and_exact_known_caller(self):
        self.source.write_text("def buy(): pass\ndef checkout(): buy()\n")
        self.cli("init", "--yes", "--client", "none")
        args = ("--verify-caller", "buy", "routes.py:2")
        health = self.cli("doctor", *args)
        self.assertIn("searchable source", health)
        self.assertIn("Python · native parser", health)
        self.assertIn("Verified indexed caller · routes.py:2", health)
        for site in ["routes.py:1", "missing.py:2", "no-line"]:
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.cli("doctor", "--verify-caller", "buy", site)
        self.source.write_text("def buy(): pass\ndef checkout(): pass\n")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.cli("doctor", *args)

    def test_preflight_distinguishes_runtime_and_index(self):
        status = dict(
            source_search=False,
            compiler_scope="repository",
            enabled_compilers=[".go"],
            workspace_coverage={"languages": ["Java", "Kotlin", "Go", "TypeScript", "Rust", "C#"]},
        )
        with patch.object(onboarding, "missing", return_value=[]), patch("shutil.which", return_value=None):
            results = "\n".join(onboarding.analysis_preflight(status))
            self.assertIn("Go · compiler enabled · missing go", results)
            self.assertIn("Java · syntax only", results)
            self.assertIn("Kotlin · syntax only", results)
            self.assertIn("C# · inferred calls only", results)
        with patch.object(onboarding, "missing", return_value=["Go"]):
            self.assertIn("Go · parser missing", "\n".join(onboarding.analysis_preflight(status)))

    def test_saved_workspace_inside_git_checkout(self):
        (self.root.parent / ".git").mkdir()
        self.cli("init", "--yes", "--client", "claude")
        with patch.object(Path, "cwd", return_value=self.root):
            self.assertIn("Files 1", self.managed("doctor"))
            self.assertIn(f"Refreshing {self.root} (full workspace)", self.managed("refresh"))

    def test_upgrade_and_update_alias(self):
        prefix = self.root / "contextvoyage"
        prefix.mkdir()
        (prefix / "uv-receipt.toml").touch()
        for action in ("upgrade", "update"):
            with (
                patch.object(sys, "argv", ["contextvoyage", action]),
                patch.object(sys, "prefix", str(prefix)),
                patch.object(onboarding, "__file__", str(prefix / "lib/onboarding.py")),
                patch("shutil.which", return_value="/bin/uv"),
                patch("subprocess.check_output", return_value=str(self.root) + "\n") as directory,
                patch("subprocess.run") as run,
            ):
                engine.main()
                directory.assert_called_once_with(["/bin/uv", "--no-config", "tool", "dir"], text=True)
                run.assert_called_once_with(
                    ["/bin/uv", "--no-config", "tool", "upgrade", "contextvoyage"], check=True
                )
                run.reset_mock()
                directory.return_value = str(self.home)
                with self.assertRaisesRegex(ValueError, "UV_TOOL_DIR"):
                    onboarding.upgrade()
                run.assert_not_called()

    def test_upgrade_outside_uv_tool(self):
        with patch.object(sys, "prefix", str(self.root)), patch("subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "original installer"):
                onboarding.upgrade()
            run.assert_not_called()

    def test_setup_and_incremental_refresh(self):
        first = self.cli("init", "--yes", "--client", "claude")
        self.assertIn("POST /buy", first)
        self.assertIn("Files 1", self.cli("doctor"))
        config = json.loads(self.cli("connect", "--print"))
        self.assertEqual(config, json.loads((self.root / ".mcp.json").read_text()))
        self.cli("init", "--yes", "--client", "claude")
        self.assertEqual(len(list(self.home.glob("*.sqlite"))), 1)
        self.source.write_text('@app.post("/pay")\ndef pay(): pass\n')
        self.assertIn("POST /pay", self.cli("refresh"))
        self.source.rename(self.root / "new.py")
        self.source.write_text("pass\n")
        self.assertIn("Files 2", self.cli("refresh"))
        self.source.unlink()
        with patch("contextvoyage.onboarding.sleep", side_effect=[None, KeyboardInterrupt]):
            self.assertIn("Refreshed", self.cli("refresh", "--watch"))
        workspace = web.Workspace(self.home, demo=False)
        (key,) = workspace.repos
        summary = workspace.run("summary", key)
        self.assertEqual(summary["mcp"], config["mcpServers"]["contextvoyage"])
        self.assertEqual(summary["status"]["native"]["files"], 1)
        with closing(sqlite3.connect(":memory:")) as fresh:
            engine.index(fresh, self.root, code=True)
            self.assertEqual(summary["suggestions"], onboarding.suggestions(fresh))

    def test_dashboard_workspace_checkouts(self):
        for name in ("api", "batch", "consumer", "ignored"):
            (self.root / name / ".git").mkdir(parents=True)
            (self.root / name / "main.py").write_text("pass")
        (self.root / "docs").mkdir()
        (self.root / "docs/example.py").write_text("pass")
        self.cli("init", "--yes", "--exclude", "ignored")
        workspace = web.Workspace(self.home, demo=False)
        (key,) = workspace.repos

        def details():
            return workspace.run("summary", key, args={"workspaces": True})["workspaces"][key]

        self.assertTrue(details()["indexed"])
        self.assertEqual(
            details()["repositories"],
            {name: {"files": 1, "errors": 0} for name in ("api", "batch", "consumer")},
        )
        with closing(sqlite3.connect(self.home / (key + ".sqlite"))) as db:
            db.execute("DELETE FROM metadata WHERE key='checkout_stats'")
            db.commit()
        self.assertIsNone(details()["repositories"])
        (self.root / ".git").mkdir()
        (self.root / "api/lib").mkdir()
        (self.root / "api/lib/.git").write_text("gitdir: ../worktrees/lib")
        (self.root / "api/lib/broken.py").write_text("def invalid(")
        workspace.run("refresh", key)
        repos = details()["repositories"]
        self.assertEqual(repos["."], {"files": 2, "errors": 0})
        self.assertEqual(repos["api"], {"files": 1, "errors": 0})
        self.assertEqual(repos["api/lib"], {"files": 1, "errors": 1})
        self.assertNotIn("ignored", repos)

    def test_repository_progress(self):
        api = self.root / "api"
        ui = self.root / "apps" / "ui"
        (api / ".git").mkdir(parents=True)
        ui.mkdir(parents=True)
        (ui / ".git").write_text("gitdir: ../worktrees/ui")
        (self.root / "node_modules" / "ignored" / ".git").mkdir(parents=True)
        for repo in (api, ui):
            (repo / "main.py").write_text("pass")
        output = self.cli("init", "--yes")
        self.assertIn("Files 3", output)
        self.assertIn("Scanning repository apps/ui", output)
        for result in (output, self.cli("refresh")):
            self.assertEqual(
                [line for line in result.splitlines() if line.startswith("Indexing repository ")],
                ["Indexing repository api [1/2]", "Indexing repository apps/ui [2/2]"]
                if result == output
                else ["Indexing repository api", "Indexing repository apps/ui"],
            )

    def test_interactive_assistants_and_repeat_init(self):
        (self.root / ".git").mkdir()
        with (
            patch.object(sys.stdin, "isatty", return_value=True),
            patch.object(onboarding, "detected", side_effect=lambda name: name == "cursor"),
            patch("builtins.input", side_effect=["1", "1,2", "", "1"]) as prompt,
        ):
            output = self.cli("init")
            self.assertIn("1. [ ] Cursor", output)
            self.assertIn("entire indexed workspace", output)
            self.assertIn("Workspace summary", output)
            self.assertIn("Repositories 1", output)
            self.assertIn("ContextVoyage is ready", output)
            self.assertIn("contextvoyage connect", output)
            for client in ("claude", "cursor"):
                self.assertTrue((self.root / onboarding.CLIENTS[client]).is_file())
            self.assertFalse((self.root / ".codex/config.toml").exists())
            self.assertIn("Configured", self.cli("init"))
            self.assertEqual(prompt.call_count, 4)

    def test_interactive_skip_decline_and_manual(self):
        self.cli("init", "--yes")
        with patch.object(sys.stdin, "isatty", return_value=True):
            with patch("builtins.input", return_value="s"):
                self.cli("connect")
            with patch("builtins.input", side_effect=["1,2", "n"]):
                self.assertIn("Skipped assistant setup", self.cli("connect"))
            with patch("builtins.input", return_value="4"):
                self.assertIn('"mcpServers"', self.cli("connect"))
        self.assertFalse(any((self.root / path).exists() for path in onboarding.CLIENTS.values()))

    def test_multi_client_flags_and_status(self):
        self.cli("init", "--yes", "--client", "claude", "--client", "cursor")
        with patch.object(onboarding, "probe", side_effect=AssertionError):
            self.assertEqual(self.cli("connect", "--status").count("Configured  ("), 2)
        self.cli("connect", "codex", "cursor", "codex")
        self.assertEqual(self.cli("connect", "--status").count("Configured  ("), 3)

    def test_client_conflict_prevents_partial_setup(self):
        self.cli("init", "--yes")
        path = self.root / ".mcp.json"
        content = '{"mcpServers":{"contextvoyage":{"command":"existing"}}}'
        path.write_text(content)
        self.assertIn("Conflict", self.cli("connect", "--status"))
        for names in (("cursor", "claude"), ("cursor", "--status"), ("unknown",)):
            with self.assertRaises(SystemExit), patch("sys.stderr", io.StringIO()):
                self.cli("connect", *names)
        self.assertFalse((self.root / ".cursor").exists())
        self.assertEqual(path.read_text(), content)

    def test_nested_progress_and_exclusions(self):
        (self.root / ".git").mkdir()
        for name in ("nested", "excluded"):
            (self.root / name / ".git").mkdir(parents=True)
            (self.root / name / "a.py").write_text("pass")
        (self.root / "z").mkdir()
        (self.root / "z/b.py").write_text("pass")
        output = self.cli("init", "--exclude", "excluded", "--yes")
        self.assertIn("Processed repository nested [2/2] · 1 file", output)
        self.assertIn("Processed repository my shop [1/2] · 2 files", output)
        self.assertIn("100% of repositories complete", output)
        self.assertIn("Repositories 2 · Files 3", output)
        self.assertNotIn("repository excluded", output)
        self.assertNotIn("\033", output)

    def indexed_paths(self):
        with closing(sqlite3.connect(next(self.home.glob("*.sqlite")))) as db:
            return {path for (path,) in db.execute("SELECT path FROM files")}

    def test_interactive_selection_and_reconfigure(self):
        (self.root / "api" / ".git").mkdir(parents=True)
        (self.root / "api" / "main.py").write_text("pass")
        (self.root / "docs").mkdir()
        (self.root / "docs" / "notes.md").write_text("# Notes")
        with patch.object(sys.stdin, "isatty", return_value=True), patch("builtins.input", return_value=""):
            output = self.cli("init", "--client", "none")
            self.assertIn("Detected Python", output)
            self.assertNotIn("Markdown", output)
            self.assertEqual(self.indexed_paths(), {"api/main.py"})
        (self.root / "other").mkdir()
        (self.root / "other" / "other.py").write_text("pass")
        self.cli("init", "--yes")
        self.assertEqual(self.indexed_paths(), {"api/main.py"})
        with (
            patch.object(sys.stdin, "isatty", return_value=True),
            patch("builtins.input", return_value="2,4"),
        ):
            self.cli("init", "--reconfigure", "--client", "none")
        self.assertEqual(self.indexed_paths(), {"docs/notes.md", "routes.py"})
        with patch("contextvoyage.onboarding.sleep", side_effect=[None, KeyboardInterrupt]):
            self.cli("refresh", "--watch")
        self.assertEqual(self.indexed_paths(), {"docs/notes.md", "routes.py"})

    def test_s1_saved_exclusions_survive_edit_restart_and_selective_refresh(self):
        self.source.unlink()
        for name in ("orders", "cart", "docs"):
            repo = self.root / name
            (repo / ".git").mkdir(parents=True)
            (repo / "docs").mkdir()
            (repo / "docs/private.py").write_text("private = True")
            (repo / "api.py").write_text("def main(): pass")
        with redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit):
            self.cli("init", "--clear-exclusions", "--client", "none", "--yes")
        self.assertIn("saved workspace", error.getvalue())
        self.cli("init", "--yes", "--client", "none", "--exclude", "docs")
        for selected in (["orders", "cart"], ["orders"], ["cart", "orders"]):
            workspace = web.Workspace(self.home, demo=False)
            key = next(iter(workspace.repos))
            with self.assertRaisesRegex(ValueError, "already saved"):
                workspace.run("preview_scope", value=str(self.root), args={"repos_only": True})
            options = workspace.run("workspace_checkouts", key)
            args = dict(selection_id=options["selection_id"], only=selected)
            with self.assertRaisesRegex(ValueError, "recursively excluded"):
                workspace.run("preview_scope", value=str(self.root), args=dict(args, only=["docs"]))
            preview = workspace.run("preview_scope", value=str(self.root), args=args)
            self.assertEqual(preview["count"], len(selected))
            workspace.run("add", value=str(self.root), args=args)
            reopened = web.Workspace(self.home, demo=False)
            saved = reopened.selection(key)
            self.assertEqual(saved["exclude"], ["docs"])
            self.assertEqual(self.indexed_paths(), {name + "/api.py" for name in selected})
            for extra in ([], ["--repo", "orders"]):
                self.cli("refresh", *extra)
                with closing(sqlite3.connect(":memory:")) as fresh:
                    engine.index(fresh, self.root, code=True, folder_selection=saved)
                    self.assertEqual(
                        self.indexed_paths(), {r[0] for r in fresh.execute("SELECT path FROM files")}
                    )
        self.cli("init", "--only", "orders", "--yes", "--client", "none")
        self.assertEqual(self.indexed_paths(), {"orders/api.py"})
        self.cli("init", "--clear-exclusions", "--yes", "--client", "none")
        self.assertEqual(self.indexed_paths(), {"orders/api.py", "orders/docs/private.py"})
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.cli("init", "--only", "orders", "--exclude", "docs", "--yes")

    def test_explicit_folder_rules_and_dashboard_refresh(self):
        for name in ("api", "web"):
            (self.root / name / ".git").mkdir(parents=True)
            (self.root / name / "main.py").write_text("pass")
            (self.root / name / "docs").mkdir()
            (self.root / name / "docs" / "notes.md").write_text("# Notes")
        self.cli("init", "--yes", "--only", "api", "--only", ".")
        self.assertEqual(self.indexed_paths(), {"api/main.py", "api/docs/notes.md", "routes.py"})
        self.cli("init", "--yes", "--exclude", "docs", "--exclude", "web")
        workspace = web.Workspace(self.home, demo=False)
        workspace.run("refresh", next(iter(workspace.repos)))
        self.assertEqual(self.indexed_paths(), {"api/main.py", "routes.py"})
        self.cli("init", "--yes", "--repos-only")
        (self.root / "new" / ".git").mkdir(parents=True)
        (self.root / "new" / "new.py").write_text("pass")
        self.cli("refresh")
        self.assertIn("new/new.py", self.indexed_paths())
        self.assertNotIn("routes.py", self.indexed_paths())
        self.cli("init", "--yes", "--all-folders")
        self.assertEqual(len(self.indexed_paths()), 6)

    def test_single_repo_and_invalid_selection(self):
        (self.root / ".git").mkdir()
        (self.root / "docs").mkdir()
        (self.root / "docs" / "notes.md").write_text("# Notes")
        with patch.object(sys.stdin, "isatty", return_value=True), patch("builtins.input") as prompt:
            self.cli("init", "--client", "none")
            prompt.assert_not_called()
        with (
            self.assertRaises(SystemExit),
            redirect_stdout(io.StringIO()),
            patch("sys.stderr", io.StringIO()),
        ):
            self.cli("init", "--only", "../outside")
        self.assertEqual(self.indexed_paths(), {"routes.py", "docs/notes.md"})

    def test_empty_and_failed_parse(self):
        self.source.unlink()
        self.cli("init", "--yes")
        with self.assertRaises(SystemExit):
            self.cli("doctor")
        self.source.write_text("def broken(\n")
        self.assertIn("Parse errors 1", self.cli("refresh"))
        with self.assertRaises(SystemExit):
            self.cli("doctor")

    def test_config_protection(self):
        config = onboarding.server(self.home / "test.sqlite")
        for name in ("claude", "cursor"):
            path = self.root / onboarding.CLIENTS[name]
            path.parent.mkdir(exist_ok=True)
            path.write_text('{"mcpServers":{"other":{}},"keep":true}')
            onboarding.configure(self.root, name, config)
            saved = path.read_text()
            self.assertIn("other", json.loads(saved)["mcpServers"])
            self.assertTrue(json.loads(saved)["keep"])
            with self.assertRaises(ValueError):
                onboarding.configure(self.root, name, {"command": "other"})
            self.assertEqual(saved, path.read_text())
        path.unlink()
        path.symlink_to(self.source)
        with self.assertRaises(ValueError):
            onboarding.configure(self.root, "cursor", config)

    def test_codex(self):
        self.cli("init", "--yes")
        self.cli("connect", "codex")
        self.cli("connect", "codex")
        path = self.root / ".codex/config.toml"
        self.assertEqual(path.read_text().count("[mcp_servers.contextvoyage]"), 1)
        if sys.version_info >= (3, 11):
            path.write_text('# keep this\n[mcp_servers.other]\ncommand="other"\n')
            self.cli("connect", "codex")
            self.assertTrue(path.read_text().startswith("# keep this"))
            with self.assertRaises(ValueError):
                onboarding.configure(self.root, "codex", {"command": "other"})

    def test_root_and_languages(self):
        (self.root / ".git").mkdir()
        with patch.object(Path, "cwd", return_value=self.root / "nested"):
            self.assertEqual(onboarding.root_for(None), self.root)
        with patch("importlib.util.find_spec", return_value=None):
            self.assertEqual(
                list(onboarding.missing({"JavaScript", "Python", "Go", "YAML"})), ["Go", "JavaScript", "YAML"]
            )

    def test_doctor_does_not_run_or_replace_client_commands(self):
        self.cli("init", "--yes", "--client", "cursor")
        self.assertIn("cursor project entry matches", self.cli("doctor"))
        path = self.root / ".cursor/mcp.json"
        original = '{"mcpServers":{"contextvoyage":{"command":"unrelated"}}}'
        path.write_text(original)
        with self.assertRaises(SystemExit):
            self.cli("doctor")
        self.assertEqual(path.read_text(), original)
        self.assertFalse((self.root / ".codex").exists())

    def test_project_web(self):
        self.cli("init", "--yes")
        with patch.object(web, "start") as start:
            self.cli("web", "--no-browser")
            args, key = start.call_args.args
            self.assertTrue(args.no_browser)
            self.assertIn(key, json.loads((self.home / "repos.json").read_text()))
