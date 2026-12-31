"""Exercise both interactive deployments against disposable directories and Git repositories."""

import io
import os
import socket
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from contextvoyage import engine, folders, init_setup, org_api, org_providers, org_worker, web, web_setup
from contextvoyage import organization as org
from scripts import organization_demo


class InitSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "private"
        self.path = self.home / "organization.sqlite"

    def cli(self, *args, answers=(), tty=True, error=None):
        argv = ["contextvoyage", "init", "--home", str(self.home), *map(str, args)]
        with (
            patch.object(sys, "argv", argv),
            patch.object(sys.stdin, "isatty", return_value=tty),
            patch("builtins.input", side_effect=answers) as prompt,
            redirect_stdout(io.StringIO()) as out,
            redirect_stderr(io.StringIO()) as err,
        ):
            if error:
                with self.assertRaises(SystemExit) as exit:
                    engine.main()
                self.assertEqual(exit.exception.code, 2)
                self.assertIn(error, err.getvalue())
            else:
                engine.main()
            self.assertEqual(prompt.call_count, len(answers))
        return out.getvalue()

    def test_browser_can_queue_all_dashboard_assets_before_accept(self):
        # Model a cold load while the server is busy finishing the HTML response.
        html = (web.HERE / "web.html").read_text()
        assets = html.count("<script defer src=") + html.count('<link rel="stylesheet"')
        with web.DashboardServer(("127.0.0.1", 0), web.Handler) as server, ExitStack() as pending:
            for _ in range(assets):
                pending.enter_context(socket.create_connection(server.server_address, timeout=2))

    def test_browser_is_default_and_terminal_fallback_has_no_side_effects(self):
        argv = ["contextvoyage", "init", "--home", str(self.home)]
        with (
            patch.object(sys, "argv", argv),
            patch.object(sys.stdin, "isatty", return_value=True),
            redirect_stderr(io.StringIO()),
            redirect_stdout(io.StringIO()) as output,
            patch.object(output, "isatty", return_value=True),
            patch.dict(os.environ, {"SSH_CONNECTION": "", "SSH_TTY": ""}),
            patch.object(web, "DashboardServer") as server,
            patch.object(web.webbrowser, "open", return_value=True) as launch,
            patch.object(folders, "pick_one", return_value=None) as terminal,
        ):
            engine.main()
            terminal.assert_not_called()
            self.assertIn(":setup", launch.call_args.args[0])
            server.return_value.serve_forever.assert_called_once()
            launch.return_value = False
            engine.main()
            terminal.assert_called_once()
            with patch.object(web, "DashboardServer", side_effect=OSError("unavailable")):
                engine.main()
            with patch.dict(os.environ, {"SSH_CONNECTION": "remote"}):
                engine.main()
            argv.append("--terminal")
            engine.main()
            self.assertEqual(launch.call_count, 2)
            self.assertEqual(terminal.call_count, 4)
        self.assertFalse(self.home.exists())

    def test_browser_cannot_choose_a_different_git_root_or_directory(self):
        setup = web_setup.Setup(self.home, self.root, None)
        self.assertEqual(setup.run("setup")["directory"], str(self.path))
        with self.assertRaisesRegex(ValueError, "Choose Teams"):
            setup.run("summary")
        for key in ("root", "directory", "integrations"):
            with self.assertRaisesRegex(ValueError, "unknown fields"):
                setup.run("choose", args={"deployment": "enterprise", key: "unapproved"})
        self.assertFalse(self.home.exists())
        target = setup.run("choose", args={"deployment": "teams"})
        self.assertEqual(target["page"], "repos")
        self.assertEqual(target, setup.run("choose", args={"deployment": "enterprise"}))
        self.assertFalse(self.path.exists())

    def test_server_choices_only_show_operator_steps(self):
        setup = web_setup.Setup(self.home, self.root, None)
        for number, target, step in (("3", "compose", "docker compose up"), ("4", "helm", "helm template")):
            with self.subTest(target=target):
                option = setup.run("setup")["deployments"][target]
                self.assertEqual(option["command"], f"contextvoyage init --enterprise --deployment {target}")
                self.assertIn(step, self.cli("--terminal", answers=[number]))
                result = self.cli("--enterprise", "--deployment", target, tty=False)
                self.assertIn(step, result)
                self.assertIn(option["guide"], result)
                with self.assertRaisesRegex(ValueError, "valid deployment"):
                    setup.run("choose", args={"deployment": target})
        self.cli("--deployment", "compose", tty=False, error="Use --enterprise")
        self.cli(self.root, "--enterprise", "--deployment", "helm", error="native setup")
        self.assertFalse(self.home.exists())
        self.cli("--enterprise", "--deployment", "native", "--name", "Shop", "--yes", tty=False)
        self.assertTrue(self.path.exists())

    def test_browser_enterprise_without_local_git_does_not_launch_worker(self):
        setup = web_setup.Setup(self.home, self.root, None)
        with patch.object(web, "start_worker") as worker:
            with self.assertRaisesRegex(ValueError, "No eligible Git checkouts"):
                setup.run("choose", args={"deployment": "enterprise", "local": True})
            self.assertFalse(self.path.exists())
            target = setup.run("choose", args={"deployment": "enterprise"})
            self.assertEqual(target, {"key": "shared", "page": "directory"})
            self.assertTrue(self.path.is_file())
            self.assertIsNone(setup.workspace.integrations)
            worker.assert_not_called()

    def test_web_reopens_configured_enterprise_from_dashboard_home(self):
        project = self.root / "shop"
        project.mkdir()
        (project / "app.py").write_text("pass\n")
        self.cli(project, "--yes", "--client", "none")

        def launch(*flags, with_worker=False):
            argv = ["contextvoyage", "web", "--no-browser", "--home", str(self.home), *map(str, flags)]
            with (
                patch.object(sys, "argv", argv),
                patch.object(Path, "cwd", return_value=project),
                patch.object(web, "DashboardServer"),
                patch.object(web, "serve") as serve,
                patch.object(web, "start_worker") as worker,
            ):
                engine.main()
                server, key, _ = serve.call_args.args
                if with_worker:
                    worker.assert_called_once()
                    self.assertEqual(worker.call_args.args[0], server.workspace)
                else:
                    worker.assert_not_called()
                return server.workspace, key

        workspace, local_key = launch()
        self.assertIn(local_key, workspace.repos)
        self.assertFalse(self.path.exists())
        setup = web_setup.Setup(self.home, self.root, None)
        setup.run("choose", args={"deployment": "enterprise"})
        self.assertEqual(launch()[1], local_key)
        with org.store(self.path, write=True) as db:
            org.mutate(db, "configure", {"name": "Commerce"})
            org.mutate(
                db,
                "teams",
                {"teams": [{"id": "orders", "name": "Orders"}, {"id": "shipping", "name": "Shipping"}]},
            )
            org.mutate(
                db,
                "repositories",
                {
                    "repositories": [
                        {"name": "orders", "primary": "orders"},
                        {"name": "shipping", "primary": "shipping"},
                    ]
                },
            )

        workspace, key = launch()
        self.assertEqual(key, "shared")
        self.assertEqual(workspace.directory, self.path)
        self.assertIn(local_key, workspace.repos)
        summary = workspace.run("summary", key)
        self.assertEqual(summary["organization_name"], "Commerce")
        self.assertEqual(summary["team_options"], [("team:orders", "Orders"), ("team:shipping", "Shipping")])
        directory = workspace.run("organization", key, args={"method": "directory"})
        owners = {repo["name"]: repo["primary"] for repo in directory["repositories"]}
        self.assertEqual(owners, {"orders": "orders", "shipping": "shipping"})

        demo = self.root / "demo"
        demo.mkdir()
        organization_demo.create(demo)
        parent = demo / "shop"
        setup = web_setup.Setup(self.home, parent, None)
        with patch.object(web, "start_worker") as worker:
            setup.run("choose", args={"deployment": "enterprise", "local": True})
            worker.assert_called_once()
        approval = org_worker.cache(self.path) / web.CHECKOUT_SOURCE_FILE
        self.assertEqual(approval.stat().st_mode & 0o777, 0o600)
        workspace, key = launch(with_worker=True)
        self.assertEqual(workspace.integrations.root, parent)
        self.assertIsNone(launch("--organization", self.path)[0].integrations)

        moved = parent.rename(parent.with_name("moved"))
        parent.symlink_to(moved, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "trusted parent"):
            workspace.integrations.projects()
        directory = workspace.run("organization", key, args={"method": "directory"})
        self.assertEqual(directory["providers"], ["local"])
        self.assertNotIn(str(parent), str(directory))

        for flags, expected in [
            (("--workspace", "shop"), local_key),
            ((project,), local_key),
            (("--graph", setup.workspace.shared), "shared"),
        ]:
            with self.subTest(flags=flags):
                workspace, key = launch(*flags)
                self.assertEqual(key, expected)
                self.assertIsNone(workspace.directory)

    def test_picker_cancel_and_teams_defaults(self):
        output = self.cli(answers=["bad", "q"])
        self.assertIn("Teams", output)
        self.assertIn("Enterprise", output)
        self.cli(answers=["2", ""])
        self.cli(answers=[EOFError])
        self.assertFalse(self.home.exists())
        local = self.root / "workspace"
        local.mkdir()
        (local / "app.py").write_text("pass\n")
        for options, tty, answers in [
            ([], True, ["", "s"]),
            (["--teams"], True, ["s"]),
            (["--client", "none"], True, []),
            ([], False, []),
            (["--yes"], True, []),
        ]:
            with self.subTest(options=options, tty=tty):
                output = self.cli(local, *options, tty=tty, answers=answers)
                self.assertIn("Workspace summary", output)
                self.assertEqual("Choose a deployment" in output, bool(tty and not options))
        self.assertFalse(self.path.exists())

    def test_arrow_keys_and_skip_keep_the_original_selection(self):
        import curses

        screen = Mock()
        screen.getmaxyx.return_value = (12, 80)
        screen.getch.side_effect = [curses.KEY_DOWN, 10, 27, ord("n"), ord("s")]
        choices = {"a": "A", "b": "B"}
        self.assertEqual(folders.menu(screen, choices, None, "Title", False, ()), "b")
        self.assertIsNone(folders.menu(screen, choices, None, "Title", False, ()))
        self.assertEqual(folders.menu(screen, choices, {"a"}, "Title", True, ()), {"a"})

    def test_unattended_and_incompatible_flags(self):
        for args, message in [
            (["--teams", "--enterprise"], "not allowed"),
            (["--web", "--yes"], "without --yes"),
            (["--web", "--only", "api"], "Teams workspace"),
            (["--web", "--enterprise"], "not allowed"),
            (["--terminal"], "interactive terminal"),
            (["--enterprise", "--client", "none"], "require Teams"),
            (["--enterprise", "--workspace", "shop"], "require Teams"),
            (["--enterprise", "--only", "docs"], "require Teams"),
            (["--enterprise", "--no-java-modules"], "require Teams"),
            (["--enterprise", "--parsers", "ask"], "require Teams"),
            (["--organization", self.path], "Use --enterprise"),
            (["--enterprise"], "Use a terminal"),
            (["--enterprise", "--yes"], "--name"),
            (["--enterprise", "--yes", "--name", "Shop", self.root], "only creates"),
        ]:
            with self.subTest(args=args):
                self.cli(*args, tty=False, error=message)
        self.assertFalse(self.home.exists())
        self.cli("--enterprise", "--yes", "--name", "Commerce", tty=False)
        self.cli("--enterprise", "--yes", "--name", "Other", error="already exists")
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        with org.store(self.path) as db:
            self.assertEqual(org.settings(db)[1]["name"], "Commerce")
            self.assertFalse(org.teams(db))
        self.assertFalse((self.home / "repos.json").exists())

    def test_manage_and_reopen_teams_and_ci_repositories(self):
        output = self.cli(
            answers=[
                "2",
                "Commerce",
                "1",
                "orders",
                "Orders",
                "2",
                "Order management",  # edit display name
                "1",
                "2",
                "checkout",  # register CI
                "4",  # team is still referenced
                "q",
                "1",
                "orders",  # duplicate
                "1",
                "shipping",
                "Shipping",
                "1",
                "3",
                "1",  # link as contributor
                "q",
                "q",
            ]
        )
        self.assertIn("Clear ownership", output)
        self.assertIn("Team already exists", output)
        with org.store(self.path) as db:
            self.assertEqual(org.teams(db)["orders"]["name"], "Order management")
            repo = org.repositories(db)["checkout"]
            self.assertEqual(repo["primary"], "orders")
            self.assertEqual(repo["contributors"], ["shipping"])
        self.cli(
            "--enterprise",
            answers=[
                "2",
                "2",
                "1",
                "2",  # promote shipping and remove it from contributors
                "3",
                "wrong",
                "3",
                "orders",  # cancel, then delete old team
                "2",
                "2",
                "3",
                "y",  # remove shipping ownership
                "1",
                "3",
                "1",  # reassign the unassigned repository
                "2",
                "4",
                "wrong",
                "q",
                "q",
            ],
        )
        with org.store(self.path) as db:
            self.assertEqual(list(org.teams(db)), ["shipping"])
            repo = org.repositories(db)["checkout"]
            self.assertEqual(repo["primary"], "shipping")
            self.assertEqual(repo["contributors"], [])
        self.cli("--enterprise", answers=["2", "2", "4", "checkout", "3", "shipping", "q"])
        with org.store(self.path) as db:
            self.assertFalse(org.teams(db))
            self.assertFalse(org.repositories(db))
            self.assertEqual(
                [e["action"] for e in org.audit(db, limit=2)], ["remove_team", "remove_repository"]
            )

    def test_local_checkouts_queue_index_and_remove_safely(self):
        organization_demo.create(self.root)
        parent = self.root / "shop"
        output = self.cli(
            parent,
            answers=[
                "2",
                "Commerce",
                "1",
                "orders",
                "",
                "1",
                "1",
                "1,2",
                "2",
                "3",  # pause orders
                "q",
                "q",
            ],
        )
        self.assertIn("--checkout-root", output)
        self.assertFalse((self.home / "repos.json").exists())
        with org.store(self.path) as db:
            self.assertEqual(
                dict(db.execute("SELECT name,phase FROM queue")), {"orders": "paused", "shipping": "queued"}
            )
        results = org_worker.cycle(self.path, org_providers.CheckoutRoot(parent))
        self.assertEqual([(r["name"], r["phase"]) for r in results], [("shipping", "indexed")])
        self.cli("--enterprise", answers=["2", "3", "5", "shipping", "q", "q"])
        self.assertTrue((parent / "shipping" / "listener.py").is_file())
        with org.store(self.path) as db:
            self.assertEqual(list(org.repositories(db)), ["orders"])
            self.assertEqual(list(db.execute("SELECT name FROM queue")), [("orders",)])
            self.assertFalse(list(db.execute("SELECT * FROM worker_analysis")))
        for edit in ({"name": "shipping"}, {"name": "other", "provider": "local", "project": "shipping"}):
            with (
                self.assertRaisesRegex(ValueError, "original repository"),
                org.store(self.path, write=True) as db,
            ):
                org.mutate(db, "repositories", {"repositories": [edit]})
        self.cli("--enterprise", "--checkout-root", parent, answers=["2", "1", "1", "1", "q", "q"])
        with org.store(self.path) as db:
            self.assertEqual(org.repositories(db)["shipping"]["provider"], "local")

    def test_shared_repo_edits_preserve_path_and_access_rules(self):
        self.cli("--enterprise", "--yes", "--name", "Commerce")
        with org.store(self.path, write=True) as db:
            org.mutate(db, "teams", {"teams": [{"id": k, "name": k} for k in ("ops", "shop")]})
            org.mutate(
                db,
                "repositories",
                {
                    "repositories": [
                        {"name": "api", "primary": "shop", "access": ["ops"], "paths": {"docs": "ops"}}
                    ]
                },
            )
        # Add a contributor from the all-repositories list and skip a subsequent edit.
        self.cli("--enterprise", answers=["4", "1", "2", "1", "y", "4", "1", "2", "s", "q"])
        with org.store(self.path) as db:
            self.assertEqual(org.repositories(db)["api"]["contributors"], ["ops"])
        # Removing a contributor leaves explicit path and access rules in place.
        output = self.cli("--enterprise", answers=["2", "2", "3", "y", "3", "q", "q"])
        self.assertIn("Clear ownership, path or access references on api", output)
        with org.store(self.path) as db:
            row = org.repositories(db)["api"]
            self.assertEqual(row["primary"], "shop")
            self.assertFalse(row["contributors"])
            self.assertEqual(row["paths"], {"docs": "ops"})
            self.assertEqual(row["access"], ["ops"])

    def test_catalog_discovery_and_unconfigured_existing_directory(self):
        organization_demo.create(self.root)
        path = self.root / "directory.sqlite"
        with org.store(path, create=True, write=True):
            pass
        self.cli(
            "--enterprise",
            "--organization",
            path,
            "--integrations",
            self.root / "catalog.json",
            answers=["Commerce", "1", "shop/api", "API", "1", "1", "1", "1,3", "q", "q"],
        )
        self.assertFalse(self.home.exists())
        with org.store(path) as db:
            self.assertEqual(list(org.repositories(db)), ["orders", "warehouse"])
            self.assertEqual(org.repositories(db)["orders"]["provider"], "shop")

    def test_stale_actions_active_jobs_and_unconfirmed_deletion(self):
        self.cli("--enterprise", "--yes", "--name", "Commerce")
        editor = init_setup.Directory(self.path, None, None)
        editor.reload()
        with org.store(self.path, write=True) as db:
            org.mutate(db, "teams", {"teams": [{"id": "dev", "name": "Developers", "owners": ["a" * 64]}]})
            org.mutate(
                db, "repositories", {"repositories": [{"name": "api", "provider": "local", "primary": "dev"}]}
            )
            db.execute("UPDATE queue SET phase='running'")
        with self.assertRaisesRegex(ValueError, "Reload"):
            editor.save("remove_repository", name="api")
        editor.reload()
        with self.assertRaisesRegex(ValueError, "running job"):
            editor.save("remove_repository", name="api")
        self.assertNotIn("remove_repository", org_api.METHODS)
        with self.assertRaisesRegex(ValueError, "required"):
            org_api.local(
                self.path, None, None, "remove_repository", dict(version=editor.version, name="api")
            )
        with self.assertRaisesRegex(ValueError, "exact repository name"):
            org_api.local(
                self.path,
                None,
                None,
                "remove_repository",
                dict(version=editor.version, name="api", confirmation="other"),
            )
        self.cli("--enterprise", answers=["2", "3", "New name", KeyboardInterrupt])
        with org.store(self.path) as db:
            self.assertEqual(org.teams(db)["dev"]["owners"], ["a" * 64])
            self.assertEqual(org.teams(db)["dev"]["name"], "New name")
            self.assertIn("api", org.repositories(db))
