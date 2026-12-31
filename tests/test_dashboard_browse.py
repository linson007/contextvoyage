"""Private dashboard and offline Commerce snapshot regressions."""

import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import (
    dashboard_browse,
    dashboard_search,
    dashboard_views,
    engine,
    graph,
    impact,
    insights,
    organization,
    web,
)


class DashboardBrowse(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def index(self, files):
        for name, source in files.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(source)
        engine.index(self.db, self.root, code=True)

    def browse(self, view, offset=0, **filters):
        return dashboard_browse.browse(
            self.db, web.LINKS, view, filters, offset, "health" if view == "health" else ""
        )

    def test_coverage_and_compiler_gaps(self):
        self.index(
            {
                "sdk/api.py": "def run(): pass",
                "sdk/CODEOWNERS": "*.py @sdk/maintainers",
                "sdk/package.json": "{}",
                "web/client.ts": "export const client = 1;",
                "job/Main.java": "class Main {}",
                "job/main.go": "package main",
                "job/README.md": "Notes",
                "job/extra.swift": "func run() {}",
            }
        )
        coverage = dashboard_browse.coverage(self.db)
        self.assertEqual((coverage["code"], coverage["unowned"]), (4, 3))
        self.assertEqual(coverage["languages"]["Java"], 1)
        self.assertGreater(
            graph.index_status(self.db)["skipped"]["unsupported_files_by_extension"][".swift"], 0
        )
        self.db.execute("INSERT INTO call_gaps VALUES('web/client.ts',30,'[]')")
        for view in ("files", "health"):
            result = self.browse(view, status="unresolved", language="TypeScript")
            self.assertEqual(result["total"], 1)
            self.assertEqual(result["items"][0]["compiler_gaps"], 30)
            self.assertEqual(self.browse(view, status="unowned")["total"], 3)
        self.assertEqual(self.browse("files", role="Manifest")["total"], 1)
        owned = self.browse("files", owner="team:sdk/maintainers", service="sdk")
        self.assertEqual([f["path"] for f in owned["items"]], ["sdk/api.py"])
        self.assertEqual(
            dashboard_views.file_review(self.db, "sdk/api.py")["file"]["owner_sites"],
            [dict(path="sdk/CODEOWNERS", line=1)],
        )

    def test_symbols_and_thresholds(self):
        self.index(
            {
                "app/api.py": "def cancel_order():\n    pass\n\ndef cancel_order_later(): pass",
                "app/test_api.py": "from api import cancel_order\ndef test_cancel_order(): cancel_order()",
            }
        )
        for query in ("cancelOrder", "CO", "cancel_order"):
            result = self.browse("symbols", query=query, tests="exclude", kind="function")
            self.assertEqual(result["items"][0]["name"], "cancel_order")
            self.assertFalse(any(f["test"] for f in result["items"]))
        self.assertEqual(self.browse("health", status="maintenance")["total"], 0)
        self.assertEqual(self.browse("health", status="maintenance", lines="2")["total"], 1)
        with self.assertRaises(ValueError):
            self.browse("files", offset=-1)

    def test_graph_pages_and_scope(self):
        self.index({"app/lib.py": "pass", "other/lib.py": "pass"})
        self.db.executemany(
            "INSERT INTO edges VALUES(?,?,?,?,?)",
            [("app/lib.py", "file:app/lib.py", "calls", "unresolved:" + str(n), 1) for n in range(205)],
        )
        self.db.execute("INSERT INTO edges VALUES('other/lib.py','file:other','calls','unresolved:x',1)")
        filters = dict(service="app", relation="calls", type="unresolved", source="file")
        first = self.browse("links", **filters)
        second = self.browse("links", offset=first["next_offset"], **filters)
        self.assertEqual((first["total"], len(first["items"]), len(second["items"])), (205, 200, 5))
        self.assertEqual(len({i["target"] for i in first["items"] + second["items"]}), 205)
        self.assertEqual(self.browse("links", focus="unresolved:1")["total"], 1)
        graph.restrict(self.db, ["app"])
        self.assertNotIn("other/lib.py", json.dumps(self.browse("files")))

    def test_package_ranges_and_providers(self):
        self.index(
            {
                "lib/package.json": '{"name":"sdk"}',
                "app/package.json": '{"dependencies":{"sdk":"^1"}}',
                "worker/package.json": '{"dependencies":{"sdk":"2"}}',
                "worker/requirements.txt": "other",
            }
        )
        r = dashboard_views.inventory(self.db, service="app", ecosystem="npm", status="multiple", version="1")
        self.assertEqual(self.browse("health", status="drift")["total"], 2)
        self.assertEqual(r["packages"], ["npm:sdk"])
        self.assertEqual(r["items"][0]["providers"], ["lib/package.json"])
        self.assertEqual(r["items"][0]["service_count"], 2)
        self.assertEqual(dashboard_views.inventory(self.db, status="unknown")["packages"], ["pypi:other"])

    def test_dashboard_team_scope_keeps_assignments_and_reviewers_separate(self):
        self.index(
            {
                "lib/package.json": '{"name":"sdk"}',
                "app/package.json": '{"dependencies":{"sdk":"^1"}}',
                "app/CODEOWNERS": "* @reviewers",
                "app/worker/package.json": '{"dependencies":{"sdk":"2"}}',
                "app/main.py": "def ship(): pass",
                "app/worker/main.py": "def schedule(): pass",
            }
        )
        with organization.store(self.root / "directory.sqlite", create=True, write=True) as records:
            organization.mutate(records, "configure", {"name": "Commerce"})
            organization.mutate(
                records, "teams", {"teams": [{"id": t, "name": t.title()} for t in ("orders", "jobs")]}
            )
            organization.mutate(
                records,
                "repositories",
                {"repositories": [{"name": "app", "primary": "orders", "paths": {"worker": "jobs"}}]},
            )
            # Prime the unassigned inventory before binding the directory to the same graph.
            dashboard_browse.coverage(self.db)
            organization.bind(self.db, records)
        orders = "team:orders"
        result = dashboard_views.inventory(self.db, team=orders)
        self.assertEqual(result["versions"], {"npm:sdk": ["^1"]})
        self.assertEqual(result["items"][0]["owners"], ["team:reviewers"])
        self.assertEqual(result["items"][0]["providers"], ["lib/package.json"])
        self.assertEqual(result["manifests"], [{"path": "app/package.json", "error": None}])
        self.assertEqual(dashboard_views.inventory(self.db, team=orders, status="multiple")["total"], 0)
        self.assertEqual(dashboard_views.inventory(self.db, team="team:jobs")["versions"], {"npm:sdk": ["2"]})
        usage = impact.package_usage(self.db, "npm:sdk", team=orders)
        self.assertEqual([row["path"] for row in usage["usage"]], ["app/package.json"])
        self.assertEqual(usage["services_by_version"], {"^1": 1})
        report = dashboard_browse.browse(self.db, web.LINKS, "health", section="health", team=orders)
        self.assertEqual(report["readiness"]["code"], 1)
        self.assertEqual({item["path"] for item in report["items"]}, {"app/main.py", "app/package.json"})
        self.assertTrue(dashboard_search.eligible(self.db, {"team": orders})("app/main.py"))
        self.assertFalse(dashboard_search.eligible(self.db, {"team": orders})("app/worker/main.py"))

        self.assertEqual(dashboard_search.options(self.db, orders)["folders"], ["app"])
        self.assertEqual(dashboard_search.options(self.db, "team:jobs")["folders"], ["app/worker"])
        cache = {}
        for team, folder in [(orders, "app"), (orders, "app"), ("team:jobs", "app/worker"), (orders, "app")]:
            files = dashboard_browse.browse(self.db, web.LINKS, "files", cache=cache, team=team)
            self.assertEqual(files["folders"], [folder])
            self.assertEqual(files["total"], 3 if team == orders else 2)
            symbols = dashboard_browse.browse(self.db, web.LINKS, "symbols", cache=cache, team=team)
            self.assertEqual(symbols["languages"], ["Python"])
            self.assertEqual([r["path"] for r in symbols["items"]], [folder + "/main.py"])
        self.assertEqual(dashboard_browse.browse(self.db, web.LINKS, "files", cache=cache)["total"], 6)

    def test_dashboard_summary_only_includes_requested_data(self):
        workspace = web.Workspace(self.root)

        def request(**args):
            return workspace.run("summary", "demo", args={"overview": False, **args})

        for flag, name in [("files", "folders"), ("tools", "mcp"), ("traces", "traces")]:
            self.assertNotIn(name, request(dashboard=True))
            self.assertIn(name, request(dashboard=True, **{flag: True}))
            self.assertIn(name, request())

    def test_component_evidence_full_guide_and_conflicts(self):
        files = {f"lib{n}/code.py": "pass" for n in range(32)}
        files.update(
            {
                "producer/run.py": "pass",
                "sink/load.py": "pass",
                "one/contextvoyage.services.json": '{"services":[{"path":".","name":"same"}]}',
                "two/contextvoyage.services.json": '{"services":[{"path":".","name":"same"}]}',
            }
        )
        self.index(files)
        self.assertEqual(dashboard_browse.coverage(self.db)["conflicts"]["same"], ["one/", "two/"])
        for n in range(15):
            for path, rel in [("producer/run.py", "publishes"), ("sink/load.py", "consumes")]:
                self.db.execute(
                    "INSERT INTO edges VALUES(?,?,?,?,?)", (path, "file:" + path, rel, f"topic:t{n}", 1)
                )
        peers = dashboard_views.service_map(self.db, "sink/")["dependencies"]
        self.assertEqual(len(peers), 1)
        self.assertEqual(len(peers[0]["links"]), 15)
        self.assertEqual(len(peers[0]["links"][0]["evidence"]), 2)
        for n in range(32):
            self.db.execute(
                "INSERT INTO edges VALUES(?,?,?,?,?)",
                (f"lib{n}/code.py", "file:lib", "consumes", "topic:t0", 1),
            )
        self.db.execute("INSERT INTO edges VALUES('sink/load.py','file:sink','publishes','topic:back',1)")
        self.db.execute(
            "INSERT INTO edges VALUES('producer/run.py','file:producer','consumes','topic:back',1)"
        )
        units = insights.architecture(self.db, "services", "producer/", 0, 20, expanded=True)
        self.assertEqual(len(units["items"][0]["dependents"]), 33)
        self.assertEqual([u["root"] for u in units["cycle"]], ["sink/"])
        guide = insights.architecture(self.db, "guide", "", 0, 20, expanded=True)
        self.assertGreater(guide["total"], 20)
        self.assertEqual(guide["markdown"].count("## "), guide["total"])
        self.assertIn("topic:t14", guide["markdown"])
        self.assertEqual(len(guide["items"]), 20)
