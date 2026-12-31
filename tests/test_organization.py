"""Organization onboarding, read scopes and dependency projections over synthetic repositories."""

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from contextvoyage import engine, graph, web
from contextvoyage import organization as org


def directory(state):
    with org.store(state, create=True, write=True) as db:
        org.mutate(db, "configure", dict(name="Commerce", administrators=["a" * 64]))
        org.mutate(
            db,
            "teams",
            {
                "teams": [
                    dict(id="shop", name="Commerce", members=["c" * 64], owners=["b" * 64]),
                    dict(id="delivery", name="Delivery"),
                    dict(id="platform", name="Platform"),
                ]
            },
        )
        org.mutate(
            db,
            "repositories",
            {
                "repositories": [
                    dict(name="orders", primary="shop", access=["shop"]),
                    dict(name="shipping", primary="delivery", paths={"listener.py": "platform"}),
                    dict(name="warehouse", primary="delivery", contributors=["platform"]),
                    dict(name="unused"),
                ]
            },
        )


class Registry(unittest.TestCase):
    def test_atomic_init_and_no_replacement(self):
        path = self.home / "new.sqlite"
        with self.assertRaises(ValueError), org.store(path, create=True, write=True) as db:
            org.mutate(db, "configure", dict(name=" ", interval=1))
        self.assertFalse(path.exists())
        directory(path)
        with org.store(path) as db:
            before = org.installation(db)
        with self.assertRaises(FileExistsError):
            directory(path)
        with org.store(path) as db:
            self.assertEqual(org.installation(db), before)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.state = self.home / "org.sqlite"
        directory(self.state)

    def edit(self, action, **args):
        with org.store(self.state, write=True) as db:
            return org.mutate(db, action, args)

    def test_transaction_version_settings_and_audit(self):
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        with org.store(self.state) as db:
            data = org.inventory(db)
            self.assertEqual(4, data["counts"]["registered"])
            self.assertEqual(1, data["counts"]["unassigned"])
            self.assertEqual(0, data["counts"]["indexed"])
            self.assertEqual(3, data["version"])
            last = org.audit(db, limit=1)[0]
            self.assertEqual(last["action"], "repositories")
            self.assertEqual(len(org.audit(db, before=last["serial"])), 7)
        self.edit("teams", teams=[dict(id="shop", name="Retail")])
        with self.assertRaisesRegex(ValueError, "Reload"), org.store(self.state, write=True) as db:
            org.mutate(db, "configure", {"name": "Stale"}, expected=3)
        with self.assertRaisesRegex(ValueError, "first"):
            self.edit("repositories", repositories=[dict(name="new"), dict(name="bad", primary="unknown")])
        with org.store(self.state) as db:
            self.assertNotIn("new", org.repositories(db))
            self.assertEqual(["b" * 64], org.teams(db)["shop"]["owners"])
            self.assertEqual(org.settings(db)[1]["name"], "Commerce")
        with self.assertRaisesRegex(ValueError, "first"):
            self.edit("remove_team", id="shop")
        self.edit("assign", names=["unused", "orders"], primary="delivery")
        with org.store(self.state) as db:
            self.assertEqual("delivery", org.repositories(db)["unused"]["primary"])
            self.assertEqual(["shop"], org.repositories(db)["orders"]["access"])

    def test_q1_bootstrap_requires_gateway_caller_id(self):
        path = self.home / "bootstrap.sqlite"
        with self.assertRaisesRegex(ValueError, "caller_id.*64 lowercase"):
            with org.store(path, write=True, create=True) as db:
                org.mutate(db, "configure", dict(name="Commerce", administrators=["username"]))
        self.assertFalse(path.exists())
        with org.store(path, write=True, create=True) as db:
            org.mutate(db, "configure", dict(name="Commerce", administrators=["f" * 64]))
        with org.store(path) as db:
            self.assertEqual(org.settings(db)[1]["administrators"], ["f" * 64])

    def test_invalid_directory_edits(self):
        for item in (
            dict(name="../hidden"),
            dict(name="orders", primary="NULL"),
            dict(name="orders", paths={"../bad": "shop"}),
            dict(name="orders", paths={"bad/": "shop"}),
            dict(name="orders", contributors=["shop"]),
            dict(name="one", provider="bad.url"),
            dict(name="orders", enabled="yes"),
            dict(name="orders", provider="other"),
            dict(name="orders", access=["unknown"]),
            dict(name="unknown", url="https://git.example/test.git"),
        ):
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.edit("repositories", repositories=[item])
        with self.assertRaises(ValueError):
            self.edit("teams", teams=[dict(id="bad", name="Name", members=["alice"])])
        self.state.chmod(0o644)
        with self.assertRaises(PermissionError), org.store(self.state):
            pass

    def test_registry_respects_folder_grants_and_repository_overrides(self):
        from contextvoyage.services import Catalog, FILE

        root = self.home / "workspace"
        (root / "orders/src").mkdir(parents=True)
        (root / "orders/src/api.py").write_text("def read(): pass")
        (root / FILE).write_text(json.dumps({"services": [dict(name="local", path="orders/src")]}))
        (self.home / FILE).write_text(
            json.dumps(
                {
                    "services": [
                        dict(name="fallback", path="orders/src"),
                        dict(name="private", path="orders/internal"),
                        dict(name="other", path="shipping"),
                    ]
                }
            )
        )
        with closing(sqlite3.connect(":memory:")) as db:
            engine.index(db, root)
            org.attach(db, self.state)
            self.assertEqual(Catalog(db).service("orders/src/api.py"), "local")
            graph.restrict(db, ["orders/src"])
            org.attach(db, self.state)
            self.assertEqual([row["name"] for row in Catalog(db).declared], ["fallback"])

    def test_ceiling_and_scoped_directory(self):
        self.edit("configure", name="Commerce", enforce_access=True)
        with org.store(self.state) as db:
            self.assertEqual(["orders/src"], org.ceiling(db, "c" * 64, ["orders/src", "shipping"]))
            self.assertEqual(["orders"], org.ceiling(db, "b" * 64, ["orders"]))
            for actor in ("a" * 64, "d" * 64, None):
                with self.assertRaises(PermissionError):
                    org.ceiling(db, actor, ["orders", "warehouse"])
            visible = org.inventory(db, visible={"orders"}, admin=False, managed={"shop"})
            self.assertTrue(visible["repositories"][0]["operate"])
            self.assertEqual(visible["teams"], [dict(id="shop", name="Commerce")])
            for word in ("members", "administrators", "warehouse", "access", "delivery", "b" * 64):
                self.assertNotIn(word, json.dumps(visible))

    def test_cli(self):
        state = self.home / "another.sqlite"

        def run(*args, good=True):
            p = subprocess.run(
                [sys.executable, "-m", "contextvoyage", "org", "--state", str(state), *args],
                capture_output=True,
                text=True,
            )
            if good:
                self.assertEqual(p.returncode, 0, p.stderr)
                return json.loads(p.stdout)
            self.assertEqual(p.returncode, 2)

        run("init", "Store", "--interval", "60")
        run("repo", "orders", good=False)
        run("team", "shop", "Shop", "--owner", "c" * 64)
        run("repo", "orders", "--primary", "shop")
        doc = self.home / "selection.json"
        doc.write_text(
            json.dumps(dict(teams=[dict(id="ops", name="Operations")], repositories=[dict(name="bad/name")]))
        )
        run("import", str(doc), good=False)
        self.assertEqual(len(run("show")["teams"]), 1)
        doc.write_text(
            json.dumps(
                dict(
                    teams=[dict(id="ops", name="Operations")],
                    repositories=[dict(name="new", provider="local")],
                )
            )
        )
        run("import", str(doc))
        run("assign", "ops", "new")
        self.assertEqual(run("cancel", "--all")["changed"], ["new"])
        self.assertEqual(run("queue", "--repo", "new")["changed"], ["new"])
        self.assertEqual(run("audit", "--limit", "1")[0]["action"], "queue")
        self.assertEqual(run("show")["counts"]["unassigned"], 0)


class DependencyMaps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "code"
        self.root.mkdir()
        self.state = self.home / "org.sqlite"
        directory(self.state)
        web.sample(self.root)
        for file in self.root.glob("*/CODEOWNERS"):
            file.unlink()
        self.path = self.home / "map.sqlite"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        engine.index(self.db, self.root, code=True)

    def test_directions_ownership_and_generation(self):
        db = self.db
        old = graph.run(db, "dependency_map")
        self.assertEqual(
            {(e["source"], e["target"]) for e in old["items"]},
            {("shipping", "orders"), ("warehouse", "orders")},
        )
        self.assertEqual(graph.run(db, "dependency_map", level="team")["total"], 0)
        org.attach(db, self.state)
        result = graph.run(
            db,
            "dependency_map",
            level="team",
            focus="team:shop",
            direction="dependents",
            kind="event",
            limit=1,
        )
        self.assertEqual(result["next_offset"], 1)
        self.assertEqual(result["total"], 3)
        self.assertEqual(result["items"][0]["target"], "team:shop")
        self.assertEqual(len(result["items"][0]["evidence"]), 2)
        self.assertEqual(
            graph.run(db, "dependency_map", focus="orders", direction="dependencies")["total"], 0
        )
        review = graph.run(db, "impact_summary", paths=["orders/api.py"], group_by="team")
        self.assertEqual(set(g["team"] for g in review["groups"]), {"team:platform", "team:delivery"})
        self.assertEqual(review["changed_owners"], ["team:shop"])
        generation = result["snapshot_info"]["generation"]
        self.assertEqual(generation, review["analysis"]["generation"])
        graph.run(db, "dependency_map", offset=1, expected_generation=generation)
        with org.store(self.state, write=True) as records:
            org.mutate(records, "assign", dict(names=["orders"], primary="delivery"))
        org.attach(db, self.state)
        with self.assertRaisesRegex(ValueError, "snapshot changed"):
            graph.run(db, "dependency_map", offset=1, expected_generation=generation)
        self.assertEqual(graph.run(db, "dependency_map", section="nodes")["total"], 4)
        with self.assertRaises(ValueError):
            graph.run(db, "dependency_map", depth=2)

    def test_m2_common_contributor_preserves_direction_before_paging(self):
        with org.store(self.state, write=True) as records:
            org.mutate(records, "teams", dict(teams=[dict(id="common", name="Common")]))
            org.mutate(
                records,
                "repositories",
                dict(
                    repositories=[
                        dict(name=n, primary=t, paths={}, contributors=["common"] if n != "warehouse" else [])
                        for n, t in [("orders", "shop"), ("shipping", "platform"), ("warehouse", "delivery")]
                    ]
                ),
            )
        org.attach(self.db, self.state)
        focus = "team:common"

        def pairs(direction):
            args = dict(level="team", focus=focus, kind="event", limit=1, direction=direction)
            page = graph.run(self.db, "dependency_map", **args)
            rows = []
            while True:
                rows.extend((r["source"], r["target"]) for r in page["items"])
                if page["next_offset"] is None:
                    self.assertEqual(len(rows), page["total"])
                    self.assertEqual(len(rows), len(set(rows)))
                    return set(rows)
                page = graph.run(
                    self.db,
                    "dependency_map",
                    **args,
                    offset=page["next_offset"],
                    expected_generation=page["snapshot_info"]["generation"],
                )

        outgoing = {(focus, "team:shop")}
        incoming = {("team:platform", focus), ("team:delivery", focus)}
        self.assertEqual(pairs("dependencies"), outgoing)
        self.assertEqual(pairs("dependents"), incoming)
        self.assertEqual(pairs("both"), outgoing | incoming)
        token = graph.run(self.db, "dependency_map", level="team")["snapshot_info"]["generation"]
        with org.store(self.state, write=True) as records:
            org.mutate(
                records,
                "repositories",
                dict(repositories=[dict(name="shipping", primary="platform", contributors=[])]),
            )
        org.attach(self.db, self.state)
        self.assertFalse(pairs("dependencies"))
        with self.assertRaisesRegex(ValueError, "snapshot changed"):
            graph.run(self.db, "dependency_map", expected_generation=token, offset=1)

    def test_connections_follow_assigned_teams_and_path_overrides(self):
        (self.root / "orders/CODEOWNERS").write_text("* @file-reviewers\n")
        engine.index(self.db, self.root)
        workspace = web.Workspace(self.home / "dashboard", demo=False, shared=self.path, directory=self.state)

        def explore(consumer):
            return workspace.run(
                "connections",
                "shared",
                args=dict(targets=["team:" + consumer, "team:shop"], view="explore", direction="calls"),
            )

        result = explore("platform")
        self.assertEqual(result["team_names"]["team:shop"], "Commerce")
        self.assertNotIn("team:file-reviewers", result["teams"])
        self.assertNotIn("c" * 64, json.dumps(result))
        self.assertEqual(
            {link["consumer"]["repository"] for link in result["links"]}, {"shipping", "warehouse"}
        )
        self.assertTrue(
            all(link["provider"]["owners"] == ("team:file-reviewers",) for link in result["links"])
        )
        # Shipping's subscription is assigned to Platform by an explicit path rule.
        self.assertEqual(
            [link["consumer"]["repository"] for link in explore("delivery")["links"]], ["warehouse"]
        )

    def test_connections_use_onboarded_teams_for_internal_links_and_empty_selections(self):
        (self.root / "orders/CODEOWNERS").write_text("* @file-reviewers\n")
        (self.root / "warehouse/CODEOWNERS").write_text("* @external-reviewers\n")
        engine.index(self.db, self.root)
        with org.store(self.state, write=True) as records:
            org.mutate(
                records,
                "repositories",
                dict(
                    repositories=[
                        dict(name="shipping", primary="shop", paths={}),
                        dict(name="warehouse", primary=None, contributors=[]),
                    ]
                ),
            )
        workspace = web.Workspace(self.home / "dashboard", demo=False, shared=self.path, directory=self.state)

        def explore(target, direction="both", kind="event"):
            return workspace.run(
                "connections",
                "shared",
                args=dict(targets=[target], view="explore", direction=direction, kind=kind),
            )

        result = explore("team:shop")
        self.assertEqual(result["teams"], ["team:delivery", "team:platform", "team:shop"])
        self.assertEqual(result["indexed_teams"], ["team:shop"])
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["kinds"], {"event": 2})
        internal = explore("team:shop", "calls")["links"]
        self.assertEqual(len(internal), 1)
        self.assertEqual(internal[0]["consumer"]["repository"], "shipping")
        self.assertEqual(internal[0]["provider"]["teams"], ("team:shop",))
        self.assertEqual(internal[0]["provider"]["owners"], ("team:file-reviewers",))
        incoming = explore("team:shop", "called_by")["links"]
        warehouse = next(
            link["consumer"] for link in incoming if link["consumer"]["repository"] == "warehouse"
        )
        self.assertEqual(warehouse["teams"], ())
        self.assertEqual(warehouse["owners"], ("team:external-reviewers",))
        self.assertEqual(explore("team:delivery")["links"], [])

        with org.store(self.state, write=True) as records:
            org.mutate(records, "assign", dict(names=["shipping"], primary="delivery"))
        result = explore("team:delivery", "calls")
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["links"][0]["consumer"]["teams"], ("team:delivery",))

    def test_empty_checkout_visibility_and_restricted_paths(self):
        for name in ("orders", "warehouse", "empty", "private"):
            subprocess.run(["git", "init", "-q", self.root / name], check=True)
        engine.index(self.db, self.root)
        graph.restrict(self.db, ["orders", "empty", "private/docs"])
        org.attach(self.db, self.state)
        result = graph.run(self.db, "dependency_map", section="nodes")
        self.assertEqual(result["nodes"], ["empty", "orders"])
        self.assertEqual(result["counts"]["repositories"], 2)
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("warehouse", json.dumps(result))

    def test_cli_and_restricted_mcp(self):
        base = [sys.executable, "-m", "contextvoyage", "--organization", str(self.state), "--db", str(self.path)]
        output = json.loads(subprocess.check_output(base + ["dependency_map", "--level", "team"]))
        self.assertEqual(output["total"], 3)
        call = dict(
            jsonrpc="2.0",
            id=1,
            method="tools/call",
            params=dict(name="dependency_map", arguments=dict(level="team")),
        )
        answer = json.loads(
            subprocess.check_output(
                base + ["--allow", "orders", "--allow", "shipping", "serve"],
                input=json.dumps(call) + "\n",
                text=True,
            )
        )
        result = json.loads(answer["result"]["content"][0]["text"])
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["source"], "team:platform")
        self.assertNotIn("warehouse", json.dumps(result))
        self.assertNotIn("delivery", json.dumps(result))
        self.assertNotIn("members", json.dumps(result))
        graph.restrict(self.db, ["orders"])
        org.attach(self.db, self.state)
        self.assertEqual(graph.run(self.db, "dependency_map")["total"], 0)
        with self.assertRaisesRegex(ValueError, "visible"):
            graph.run(self.db, "dependency_map", focus="warehouse")

    def test_libraries_depth_isolation_and_incremental(self):
        for path, pkg in {
            "shared": dict(name="shared"),
            "orders": dict(name="orders", dependencies={"shared": "1.0"}),
            "warehouse": dict(name="ware", dependencies={"orders": "1.0"}),
            "other": dict(name="other", dependencies={"external": "1.0"}),
        }.items():
            (self.root / path).mkdir(exist_ok=True)
            (self.root / path / "package.json").write_text(json.dumps(pkg))
        engine.index(self.db, self.root, code=True)
        trace = dict(focus="shared", direction="dependents", kind="package", depth=4)
        result = graph.run(self.db, "dependency_map", **trace)
        self.assertEqual(
            [(e["source"], e["hops"]) for e in result["items"]], [("orders", 1), ("warehouse", 2)]
        )
        self.assertNotIn("other", str(result["items"]))
        (self.root / "orders/package.json").write_text('{"name":"orders"}')
        engine.index(self.db, self.root, code=True)
        with closing(sqlite3.connect(":memory:")) as fresh:
            engine.index(fresh, self.root, code=True)
            self.assertEqual(
                graph.run(self.db, "dependency_map", **trace)["items"],
                graph.run(fresh, "dependency_map", **trace)["items"],
            )
        self.assertEqual(graph.run(self.db, "dependency_map", **trace)["total"], 0)

    def test_ambiguous_packages_are_visible_candidates_not_guaranteed_calls(self):
        for name in ("orders", "warehouse"):
            (self.root / name / "package.json").write_text('{"name":"common"}')
        (self.root / "shipping/package.json").write_text('{"name":"ship","dependencies":{"common":"1.0"}}')
        engine.index(self.db, self.root)
        result = graph.run(self.db, "dependency_map", kind="package")
        self.assertEqual([r["provider_candidates"] for r in result["items"]], [2, 2])
        graph.restrict(self.db, ["orders", "shipping"])
        visible = graph.run(self.db, "dependency_map", kind="package")
        self.assertEqual([r["provider_candidates"] for r in visible["items"]], [1])
        self.assertNotIn("warehouse", json.dumps(visible))

    def test_monorepo_boundaries_and_declared_contracts(self):
        def manifest(folder, name, *entries):
            path = self.root / folder / "contracts.contextvoyage.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "\n".join(
                    json.dumps(dict(source="service:" + name, relation="declared_" + role, target=contract))
                    for role, contract in entries
                )
            )

        services = [
            dict(path="billing", name="invoices", owner="team:declared"),
            dict(path="returns", name="returns"),
            dict(path="coupons", name="coupons"),
        ]
        (self.root / "orders/contextvoyage.services.json").write_text(json.dumps(dict(services=services)))
        (self.root / "orders/CODEOWNERS").write_text("* @ignored\n")
        table = "table:eu/invoices"
        manifest("orders/billing", "invoices", ("write", table))
        manifest("orders/returns", "returns", ("read", table), ("publish", "topic:eu/returned"))
        manifest("orders/coupons", "coupons", ("publish", "topic:eu/coupon"))
        manifest("warehouse", "warehouse", ("consume", "topic:eu/returned"))
        manifest("shipping", "shipping", ("consume", "topic:eu/coupon"))
        manifest("partners", "invoices", ("write", table))
        with org.store(self.state, write=True) as records:
            org.mutate(
                records,
                "repositories",
                {
                    "repositories": [
                        dict(
                            name="orders",
                            paths={
                                "billing": "delivery",
                                "billing/contracts.contextvoyage.jsonl": "shop",
                                "returns": "platform",
                                "coupons": "platform",
                            },
                        )
                    ]
                },
            )
        engine.index(self.db, self.root)
        org.attach(self.db, self.state)
        self.assertEqual(graph.run(self.db, "dependency_map", kind="database")["total"], 0)
        linked = graph.run(self.db, "dependency_map", level="team", kind="database")
        self.assertEqual(linked["total"], 1)
        link = linked["items"][0]
        self.assertEqual((link["source"], link["target"]), ("team:platform", "team:shop"))
        self.assertEqual([c["quality"] for c in link["evidence"]], ["Declared", "Declared"])
        traced = graph.run(
            self.db,
            "dependency_map",
            level="service",
            focus="orders/billing",
            direction="dependents",
            depth=3,
        )
        self.assertEqual(
            [(e["source"], e["hops"]) for e in traced["items"]], [("orders/returns", 1), ("warehouse", 2)]
        )
        self.assertNotIn("shipping", str(traced["items"]))
