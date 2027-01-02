"""Review selected Git content and read-only snapshots independently."""

import base64
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from contextvoyage import engine, graph, web
from tests.test_hub import commit
from tests.test_team_workflow import request


class ChangeReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "shop"
        self.root.mkdir()
        self.home = self.root.parent / "home"
        web.sample(self.root)
        self.refs = {p.name: commit(p, 1700000000) for p in self.root.iterdir()}
        self.api = self.root / "orders/api.py"
        key = web.Workspace(self.home, demo=False).add(self.root, {})["key"]
        self.db = self.home / (key + ".sqlite")

    def cli(self, *args, ok=True):
        p = subprocess.run(
            [sys.executable, "-m", "contextvoyage", *args, "--home", str(self.home), "--workspace", "shop"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        return p.stdout

    def test_staged_deleted(self):
        original = self.api.read_bytes()
        self.api.unlink()
        subprocess.run(["git", "-C", self.api.parent, "add", "-u"], check=True)
        self.api.write_bytes(original)
        saved = self.db.read_bytes()
        result = json.loads(self.cli("review", "--staged", "--json"))
        self.assertEqual(result["deleted_paths"], ["orders/api.py"])
        self.assertEqual(result["before"]["totals"]["services"], 2)
        self.assertEqual(result["base_revisions"], self.refs)
        self.assertIn("order.cancelled", str(result["changes"]))
        self.assertEqual(self.db.read_bytes(), saved)
        self.assertEqual(json.loads(self.cli("review", "--json"))["changes"], [])
        self.assertIn("warehouse", self.cli("review", "--staged", "--explain"))

    def test_scoped_download_and_staged_comparison_in_private_dashboard(self):
        original = self.api.read_bytes()
        now = datetime.now(timezone.utc)
        stamp = now.isoformat()
        exp = (now + timedelta(minutes=5)).isoformat()
        document = dict(
            format="contextvoyage-published-v1",
            issuer="https://registry.example",
            environment="test",
            version=3,
            generation="fresh",
            synced=stamp,
            captured=stamp,
            expires=exp,
            repositories={
                "orders": dict(revision=self.refs["orders"], publication="c" * 64),
                "remote": dict(revision="2" * 40, publication="d" * 64),
            },
            paths={"orders/api.py": hashlib.sha256(original).hexdigest()},
            groups=[
                dict(
                    service="outside-local-index",
                    owners=["on-duty"],
                    citations=[dict(path="remote/alert.py", line=9, digest="b" * 64, relation="consumes")],
                )
            ],
            gaps=[],
        )

        def packet(data):
            raw = json.dumps(data).encode()
            return dict(body=base64.b64encode(raw).decode(), sha256=hashlib.sha256(raw).hexdigest())

        def run(**options):
            return workspace.run("change_review", self.db.stem, args=dict(paths=["orders/api.py"], **options))

        workspace = web.Workspace(self.home, demo=False)
        self.api.write_bytes(original.replace(b"order.cancelled", b"order.private"))
        subprocess.run(["git", "-C", self.api.parent, "add", "api.py"], check=True)
        self.api.write_bytes(original)
        saved = self.db.read_bytes()
        value = packet(document)
        for staged, current in [(True, 0), (False, 2)]:
            answer = run(analysis_mode="compare", staged=staged, published=value)
            snapshot = answer.pop("published_comparison")
            self.assertEqual(snapshot["status"], "matched_base")
            self.assertEqual(snapshot["local_proposal"]["mode"], "staged" if staged else "working")
            self.assertEqual(snapshot["local_proposal"]["current_consumers"], current)
            self.assertEqual(snapshot["published"]["groups"][0]["service"], "outside-local-index")
            self.assertNotIn("outside-local-index", str(answer))
            self.assertNotIn("remote/alert", str(answer))
            self.assertNotIn("on-duty", str(answer))
            self.assertIn("offline_published_snapshot", answer["report"]["snapshot_info"]["limitations"])
        self.assertEqual(self.db.read_bytes(), saved)
        wrong = packet(dict(document, paths={"orders/api.py": "7" * 64}))
        result = run(analysis_mode="compare", published=wrong)
        self.assertEqual(result["published_comparison"]["status"], "different_files")
        self.assertEqual(result["report"]["summary"]["state"], "UNKNOWN")
        expired = packet(
            dict(
                document,
                synced="2020-01-01T00:00:01Z",
                captured="2020-01-01T00:00:01Z",
                expires="2020-01-01T00:01:00Z",
            )
        )
        result = run(analysis_mode="compare", published=expired)
        self.assertIsNone(result["published_comparison"]["published"])
        self.assertIn("published_evidence_expired", result["report"]["gaps"])
        for options in [
            dict(published=value),
            dict(analysis_mode="before", published=value),
            dict(analysis_mode="proposed", staged=True),
            dict(analysis_mode="compare", staged="yes"),
            dict(analysis_mode="compare", published=None),
            dict(analysis_mode="compare", published=dict(value, sha256="0" * 64)),
            dict(analysis_mode="compare", published=dict(value, body="!")),
            dict(analysis_mode="compare", published=dict(value, path=str(self.api))),
            dict(analysis_mode="compare", published=packet(dict(document, environment="a" * 33000))),
        ]:
            with self.assertRaises(ValueError):
                run(**options)

    def test_move_matches_staged_local_and_compact(self):
        destination = self.api.with_name("routes.py")
        self.api.rename(destination)
        subprocess.run(["git", "-C", self.api.parent, "add", "-A"], check=True)
        expected = [
            dict(
                route="route:POST /v1/orders/cancel", before="orders/api.py", after="orders/routes.py", line=1
            )
        ]
        for flags in ([], ["--staged"]):
            result = json.loads(self.cli("review", *flags, "--json"))
            self.assertEqual(result["route_moves"], expected)
            self.assertFalse([c for c in result["changes"] if c["relation"] == "handles"])
        self.assertIn("Moved", self.cli("review", "--explain"))
        workspace = web.Workspace(self.home, demo=False)
        workspace.run("refresh", self.db.stem)
        workspace.run("refresh", self.db.stem)
        with closing(sqlite3.connect(self.db)) as db:
            args = dict(paths=["orders/api.py", "orders/routes.py"], analysis_mode="compare")
            response = engine.dispatch(db, request(1, "review_change", **args), compact=True)
            indexed = json.loads(response["result"]["content"][0]["text"])
            self.assertEqual(indexed["route_moves"], expected)
            self.assertFalse([c for c in indexed["changes"] if c["relation"] == "handles"])
            self.assertFalse([c for c in indexed["removed_contracts"] if c["relation"] == "handles"])
            graph.restrict(db, ["orders"])
            hidden = graph.run(db, "review_change", **args)
            self.assertFalse(hidden["route_moves"])
            self.assertIn("baseline_unavailable", hidden["gaps"])

    def test_moved_route_negative_controls(self):
        for replacement in ("other service", "duplicate", "different method"):
            with self.subTest(replacement=replacement):
                path = self.root / "shipping" if replacement == "other service" else self.api.parent
                source = self.api.read_text()
                body = source.replace("app.post", "app.get") if replacement == "different method" else source
                self.api.unlink()
                (path / "new.py").write_text(body)
                if replacement == "duplicate":
                    (path / "duplicate.py").write_text(body)
                try:
                    result = json.loads(self.cli("review", "--json"))
                    self.assertEqual(result["route_moves"], [])
                    self.assertIn("removed_route", {c["category"] for c in result["changes"]})
                finally:
                    self.api.write_text(source)
                    (path / "new.py").unlink()
                    (path / "duplicate.py").unlink(missing_ok=True)

    def test_working_file(self):
        self.api.write_text("pass\n")
        (self.api.parent / "new.py").write_text("def read(): pass\n")
        result = json.loads(self.cli("review", "--repo", "orders", "--base", "main", "--json"))
        self.assertEqual(result["added_paths"], ["orders/new.py"])
        self.assertTrue(result["changes"])
        self.assertEqual(result["impact"]["totals"]["services"], 0)
        self.assertIn("shipping", self.cli("review", "--file", "orders/api.py", "--explain"))

    def test_mcp(self):
        with closing(sqlite3.connect(self.db)) as db:
            args = dict(
                paths=["orders/api.py"],
                requirement="Allow partial order cancellation",
                conditions=["paid", "before_dispatch"],
            )
            response = engine.dispatch(db, request(1, "review_change", **args), compact=True)
            report = json.loads(response["result"]["content"][0]["text"])
            self.assertEqual(report["policy"]["assessment"], "blocked")
            self.assertTrue(report["policy"]["checks"])
            self.assertEqual(report["impact"]["totals"]["services"], 2)
            graph.restrict(db, ["orders"])
            report = graph.run(db, "review_change", **args)
            self.assertEqual(report["impact"]["totals"]["services"], 0)
            self.assertNotIn("warehouse/", str(report))
            self.assertNotIn("carrier.example", str(report))
            for invalid in (
                dict(paths=[]),
                dict(paths=["orders/api.py"], conditions=["paid"]),
                dict(paths=["x"], base="main"),
            ):
                with self.assertRaises(ValueError):
                    graph.run(db, "review_change", **invalid)

    def test_paths_and_policy(self):
        report = json.loads(self.cli("review_change", "orders/api.py", "shipping/listener.py"))
        self.assertEqual(len(report["paths"]), 2)
        text = self.cli(
            "review",
            "--file",
            "orders/api.py",
            "--requirement",
            "Allow partial order cancellation",
            "--conditions",
            "paid",
            "--conditions",
            "before_dispatch",
            "--explain",
        )
        self.assertIn("blocked", text)
        self.assertIn("partners/", text)
        self.assertIn("No tests were executed", text)
        self.api.unlink()
        self.api.symlink_to(self.root / "shipping/listener.py")
        for path in ("../file.py", "orders/api.py", "orders/missing.py", "orders/.git/test.py"):
            self.cli("review", "--file", path, ok=False)

    def test_removal_preview(self):
        text = self.cli(
            "review",
            "--file",
            "orders/api.py",
            "--requirement",
            "Allow partial order cancellation",
            "--remove",
            "topic:order.cancelled",
        )
        self.assertIn("Proposed removal", text)
        self.assertIn("Review with `warehouse`", text)
        self.cli("review", "--remove", "topic:order.cancelled", ok=False)

    def test_templates(self):
        for client in ("codex", "cursor", "claude", "copilot"):
            text = self.cli("connect", "--instructions", client)
            self.assertIn("review_change", text)
            self.assertIn("file_at", text)
            focused = self.cli("connect", "--review-tools", "--instructions", client)
            self.assertIn("get_evidence", focused)
            self.assertIn("search_code", focused)
            for tool in graph.FUNCTIONS.keys() - graph.REVIEW_TOOLS:
                self.assertNotIn(tool, focused.split())
        self.assertFalse((self.root / "AGENTS.md").exists())
