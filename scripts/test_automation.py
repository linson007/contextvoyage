"""Use disposable repositories to check CI behavior without publishing."""

import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from contextvoyage import engine, web
from scripts import release, site_tour
from scripts.check_changes import check
from scripts.check_docs import check_tool_inputs
from scripts.check_dist import check_guide_links

ROOT = Path(__file__).resolve().parents[1]


class AutomationTests(unittest.TestCase):
    def test_distribution_checks_links_relative_to_the_packaged_guide(self):
        guide = "editors/vscode/README.md"
        text = (
            "[Guide](../../GUIDE.md#install) [Local](#section) [External](https://example.org/)\n"
            "`[inline](ignored.md)`\n```md\n[example](ignored.md)\n```\n"
            "[Details](../shared%20guide.md)"
        )
        check_guide_links(guide, text, {"GUIDE.md", "editors/shared guide.md"})
        with self.assertRaisesRegex(ValueError, "missing source archive entry: GUIDE.md"):
            check_guide_links(guide, text, {"editors/GUIDE.md", "editors/shared guide.md"})

    def test_two_repository_walkthrough_stays_in_sync(self):
        from benchmarks.benchmark_onboarding import FIRST, MORE, validate

        example = "```sh\n" + FIRST + "\n```"
        for name in ("README.md", "GUIDE.md", "setup.md"):
            with self.subTest(guide=name):
                self.assertIn(example, (ROOT / name).read_text())
        self.assertIn("```sh\n" + MORE + "\n```", (ROOT / "GUIDE.md").read_text())
        validate([FIRST, MORE])
        for changed in ([MORE, FIRST], [FIRST.replace("--only shipping", ""), MORE], [FIRST, MORE+"\nother"]):
            with self.assertRaises(ValueError):
                validate(changed)

    def test_historical_comparison_paths(self):
        if (
            not (ROOT / ".git").exists()
            or subprocess.check_output(
                ["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, text=True
            ).strip()
            == "true"
        ):
            self.skipTest("Historical replay requires a full checkout")
        guide = (ROOT / "architecture/CODEGRAPH.md").read_text()
        pins = re.findall(r'^git archive ([a-f0-9]{40}) (\w+) \| tar -x -C "\$work/([\w-]+)"', guide, re.M)
        self.assertEqual(len(pins), 2)
        for commit, package, target in pins:
            self.assertIn(f'(cd "$work/{target}/{package}/compiler" && npm ci ', guide)
            for path in ("__main__.py", "compiler/package-lock.json"):
                subprocess.run(["git", "cat-file", "-e", f"{commit}:{package}/{path}"], cwd=ROOT, check=True)

    def test_playground_checks_column_queries_and_mappings(self):
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
            root = Path(tmp)
            web.sample(root, dashboard=True)
            engine.index(db, root, code=True)
            lookup = site_tour.request(
                "database_schema", table="table:~orders/sales.orders", column="total_amount"
            )
            result = site_tour.dispatch(db, lookup)
            uses = site_tour.column_evidence(result)
            self.assertEqual(uses["queries"], [("orders/OrderMapper.xml", line) for line in (7, 12, 15)])
            self.assertEqual(uses["mappings"], [("orders/OrderMapper.xml", 4), ("orders/model.py", 4)])
            wildcard = next(row for row in result["items"] if row["relation"] == "reads_all_columns")
            wildcard["possible"] = False
            with self.assertRaisesRegex(ValueError, "column uses"):
                site_tour.column_evidence(result)
            wildcard["possible"] = True
            mapping = next(row for row in result["items"] if row["relation"] == "maps_column")
            mapping["detail"] = "OrderSummary.otherField"
            with self.assertRaisesRegex(ValueError, "column mappings"):
                site_tour.column_evidence(result)

    def test_tour_publishes_only_a_verified_caller(self):
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
            root = Path(tmp)
            web.sample(root)
            engine.index(db, root, exclude=("partners",), code=True)
            request = site_tour.request("contextvoyage_explore", query="Who calls cancel_order?")
            answer = site_tour.dispatch(db, request, explore=True, root=root)
            caller = site_tour.caller_example(answer)
            self.assertEqual(answer["gaps"], ["uncited_files_unchecked"])
            with self.assertRaisesRegex(ValueError, "verified caller"):
                site_tour.caller_example(dict(answer,gaps=["uncited_files_unchecked","parse_errors"]))
            self.assertEqual(
                caller,
                {"path": "orders/tests/test_cancel.py", "line": 4, "code": 'await cancel_order("123")'},
            )
            answer["suggested_tests"][0]["digest"] = "another version"
            with self.assertRaisesRegex(ValueError, "no longer suggested"):
                site_tour.caller_example(answer)
            (root / caller["path"]).write_text("# changed after indexing\n")
            stale = site_tour.dispatch(db, request, explore=True, root=root)
            with self.assertRaisesRegex(ValueError, "verified caller"):
                site_tour.caller_example(stale)

    def test_documented_tool_inputs(self):
        tools = [{"name": "lookup", "inputSchema": {"properties": {"path": {}, "offset": {}}}}]
        row = "| `lookup` | path, optional offset | Results |"
        self.assertEqual(list(check_tool_inputs(row, tools)), [])
        stale = "| `lookup` | paths, optional offset | Result path |"
        self.assertEqual(
            list(check_tool_inputs(stale, tools)), ["GUIDE.md inputs missing for lookup: ['path']"]
        )
        self.assertEqual(list(check_tool_inputs("", tools)), ["GUIDE.md tool differences: ['lookup']"])

    def test_new_series_starts_at_zero(self):
        self.assertEqual(release.version(1), release.SERIES + ".0")
        self.assertEqual(release.version(2), release.SERIES + ".1")

    def test_review(self):
        with self.assertRaises(SystemExit):
            check(["contextvoyage/web.js", "tests/test_graph.py"])
        check(["contextvoyage/engine.py", "architecture/SYSTEM.md"])
        check(["contextvoyage/engine.py"], "Refactor only, identical output")
        check(["tests/test_graph.py", "site/app.js"])
        for path in ("MANIFEST.in", "requirements/regex.txt", "requirements/ci.lock"):
            with self.subTest(path=path):
                with self.assertRaises(SystemExit):
                    check([path])
                check([path, "CONTRIBUTING.md"])

    def test_versions_and_review_in_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def run(*args, ok=True):
                result = subprocess.run(
                    args,
                    cwd=root,
                    check=False,
                    text=True,
                    capture_output=True,
                    env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                )
                self.assertEqual(result.returncode == 0, ok, result.stderr)
                return result.stdout.strip()

            def commit(message):
                run("git", "add", ".")
                run("git", "-c", "user.name=CI", "-c", "user.email=ci@example.org", "commit", "-m", message)
                return run("git", "rev-parse", "HEAD")

            run("git", "init", "-q")
            init = root / "contextvoyage/__init__.py"
            chart = root / "deploy/helm/contextvoyage/Chart.yaml"
            for path in (init, chart):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text((ROOT / path.relative_to(root)).read_text())
            anchor = commit("Start")
            script = root / "release.py"
            script.write_text((ROOT / "scripts/release.py").read_text().replace(release.ANCHOR, anchor))
            cli = (sys.executable, str(script))
            review = (sys.executable, str(ROOT / "scripts/check_changes.py"))
            self.assertEqual(run(*cli, "--next"), release.version(1))
            (root / "contextvoyage/web.js").write_text("change")
            first = commit("New behavior")
            run(*review, "--base", anchor, ok=False)
            self.assertEqual(run(*cli, "--next"), release.version(2))
            run("git", "add", ".")
            run(*review)
            self.assertIn(release.version(2), init.read_text())
            self.assertIn(release.version(2), chart.read_text())
            (root / "contextvoyage/web.js").write_text("refactor")
            second = commit("Internal change\n\nDocs-impact: No visible change")
            run(*review, "--base", first)
            run(*cli, "--tag", "v" + release.version(2), ok=False)
            run("git", "update-ref", "refs/remotes/origin/main", second)
            run(*cli, "--tag", "v" + release.version(1), ok=False)
            run(*cli, "--tag", "v" + release.version(2))
            commits = [first, second]
            self.assertEqual(
                [r["tag"] for r in release.plan(commits, release.ANCHOR)],
                ["v" + release.version(1), "v" + release.version(2)],
            )
            self.assertEqual([r["sha"] for r in release.plan(commits, first)], [second])
            with self.assertRaises(SystemExit):
                release.plan(commits, "other")
