"""Test the intersection of gateway, team and release permissions."""

import importlib.util
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from contextvoyage import gateway, governance
from contextvoyage import organization as org
from tests.test_governance import READ, application, caller, fixture, request


def directory(state, plan):
    with org.store(state, create=True, write=True) as db:
        org.mutate(db, "configure", dict(name="Shop", administrators=[caller("lead")]))
        org.mutate(
            db, "teams", {"teams": [dict(id=n, name=n, owners=[caller(n)]) for n in plan["repositories"]]}
        )
        org.mutate(
            db,
            "repositories",
            {"repositories": [dict(name=n, primary=n, access=[n]) for n in plan["repositories"]]},
        )


class Release(unittest.TestCase):
    def test_local_unsigned_graph_is_never_eligible(self):
        with tempfile.TemporaryDirectory() as tmp:
            graph, state, _ = fixture(Path(tmp))
            with closing(sqlite3.connect(graph)) as db, db:
                db.execute("INSERT INTO metadata VALUES('organization_worker','pilot')")
            result = governance.status(state, graph)
            self.assertIn("unsigned_worker", result["gaps"])
            self.assertEqual(result["decision"], "hold")

    def test_registered_directory_is_required_on_subsequent_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            graph, state, plan = fixture(home)
            original, replacement = home / "org.sqlite", home / "other.sqlite"
            directory(original, plan)
            directory(replacement, plan)
            governance.register(state, dict(plan, version=2), organization=original)
            self.assertIn("directory_required", governance.status(state, graph)["gaps"])
            result = governance.status(state, graph, organization=replacement)
            self.assertIn("directory_mismatch", result["gaps"])
            result = governance.status(state, graph, organization=original)
            self.assertFalse({"directory_required", "directory_mismatch"} & set(result["gaps"]))

    def test_plan_coverage_and_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            graph, state, plan = fixture(home)
            registry = home / "org.sqlite"
            directory(registry, plan)
            with org.store(registry, write=True) as records:
                self.assertFalse(governance.directory_gaps(records, plan))
                org.mutate(records, "assign", dict(names=["shipping"], primary="orders"))
                org.mutate(
                    records,
                    "repositories",
                    {"repositories": [dict(name="new", provider="shop", primary="orders")]},
                )
            with self.assertRaisesRegex(ValueError, "directory_inventory"):
                governance.register(state, dict(plan, version=2), organization=registry)
            result = governance.status(state, graph, organization=registry)
            self.assertEqual(result["decision"], "hold")
            self.assertTrue(
                {"directory_inventory", "directory_ownership", "directory_freshness"} <= set(result["gaps"])
            )
            self.assertNotIn("directory_inventory", governance.status(state, graph)["gaps"])


@unittest.skipUnless(
    importlib.util.find_spec("jwt") and importlib.util.find_spec("cryptography"), "identity extra"
)
class DirectoryAccess(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.app, self.sign, self.plan = application(self.home)
        self.app.organization = self.home / "org.sqlite"
        directory(self.app.organization, self.plan)
        self.admin = READ + " contextvoyage:admin"

    def query(self, who="orders", action="directory", args=None, scope=READ):
        return request(self.app, self.sign(who, scope), action, args, path="/organization/api")

    def mcp(self, name):
        return gateway.authorized(
            *self.app.paths,
            os.geteuid(),
            dict(method="tools/call", id=1, jsonrpc="2.0", params=dict(name="dependency_map", arguments={})),
            self.app.federation,
            self.sign(name),
            resource=self.app.resource,
            issuer=self.app.issuer,
            organization=self.app.organization,
        )

    def test_h1_only_visible_revisions_and_files(self):
        with closing(sqlite3.connect(self.app.paths[0])) as db, db:
            db.execute(
                "UPDATE files SET error='SyntaxError at line 1: private diagnostic' WHERE path='shipping/listener.py'"
            )
        for action in ("directory", "dependency_map"):
            code, body = self.query("lead", action)
            self.assertEqual(code, 200)
            counts = body["counts"] if action == "directory" else body["counts"]["coverage"]
            self.assertEqual(counts["degraded"], 1)
            self.assertIn("shipping/listener.py", json.dumps(body))
            self.assertNotIn("private diagnostic", json.dumps(body))
            code, scoped = self.query("orders", action)
            self.assertEqual(code, 200)
            counts = scoped["counts"] if action == "directory" else scoped["counts"]["coverage"]
            self.assertEqual(counts["degraded"], 0)
            self.assertNotIn("shipping", json.dumps(scoped))
        for name in ("orders", "lead"):
            status, body = request(self.app, self.sign(name), "registry", {})
            self.assertEqual(status, 200)
            self.assertEqual(body["coverage"]["degraded"], int(name == "lead"))
            self.assertEqual("shipping/listener.py" in str(body), name == "lead")

    def test_scopes_and_controls(self):
        self.app.review_state = None
        status, row = self.query()
        self.assertEqual(status, 200)
        self.assertEqual(row["counts"]["registered"], 1)
        self.assertFalse(row["admin"])
        for word in ("shipping", "warehouse", "members", "administrators", "access", caller("orders")):
            self.assertNotIn(word, json.dumps(row))
        self.assertEqual(self.query("partial")[0], 403)
        self.assertEqual(self.query("limited")[0], 403)
        self.assertEqual(self.query("orders", "audit", scope=self.admin)[0], 403)
        self.assertEqual(self.query("lead", "audit")[0], 403)
        self.assertEqual(self.query("lead", "audit", scope=self.admin)[0], 200)
        self.assertEqual(self.query("orders", "dependency_map")[1]["total"], 0)
        self.assertEqual(self.query("lead", "dependency_map")[1]["total"], 2)
        self.assertEqual(self.query("orders", "discover", scope=self.admin)[0], 403)
        self.assertEqual(self.query("lead", "configure", dict(version=3, name="New"), self.admin)[0], 200)
        self.assertEqual(self.query("lead", "configure", dict(version=3, name="Lost"), self.admin)[0], 400)
        self.assertEqual(
            self.query(
                "lead", "repositories", dict(version=4, repositories=[dict(name="other")]), self.admin
            )[0],
            403,
        )
        self.assertEqual(self.query("lead", "directory", scope=self.admin)[1]["settings"]["name"], "New")

    def test_audit_failure_rolls_back_and_team_access_revokes(self):
        with patch.object(gateway, "audit", side_effect=OSError):
            self.assertEqual(
                self.query("lead", "configure", dict(version=3, name="Lost"), self.admin)[0], 503
            )
        self.assertEqual(self.query("lead", "directory", scope=self.admin)[1]["settings"]["name"], "Shop")
        self.assertIn("result", self.mcp("lead"))
        with org.store(self.app.organization, write=True) as db:
            org.mutate(db, "configure", dict(name="Shop", enforce_access=True))
        self.assertEqual(self.query("lead", scope=self.admin)[0], 403)
        self.assertEqual(self.query()[0], 200)
        self.assertIn("error", self.mcp("lead"))
        self.assertIn("result", self.mcp("orders"))
        self.assertEqual(request(self.app, self.sign("orders"))[0], 200)
        with org.store(self.app.organization, write=True) as db:
            org.mutate(db, "repositories", dict(repositories=[dict(name="orders", access=[])]))
        self.assertEqual(self.query()[0], 403)
        self.assertIn("error", self.mcp("orders"))
        self.assertEqual(request(self.app, self.sign("orders"))[0], 403)

    def test_delegation_needs_scope_and_primary_team(self):
        state = self.home / "managed.sqlite"
        self.app.organization = state
        with org.store(state, create=True, write=True) as db:
            org.mutate(db, "configure", dict(name="Managed"))
            org.mutate(
                db,
                "teams",
                dict(
                    teams=[dict(id="shop", name="Shop", owners=[caller("lead")]), dict(id="ops", name="Ops")]
                ),
            )
            org.mutate(
                db,
                "repositories",
                dict(
                    repositories=[
                        dict(name="orders", provider="shop", primary="shop"),
                        dict(name="shipping", provider="shop", primary="ops"),
                    ]
                ),
            )
        manage = READ + " contextvoyage:manage"
        self.assertEqual(self.query("lead", "cancel", dict(names=["orders"]))[0], 403)
        self.assertEqual(self.query("lead", "cancel", dict(names=["shipping"]), manage)[0], 403)
        self.assertEqual(self.query("lead", "cancel", dict(names=["orders"]), manage)[0], 200)
        self.assertEqual(self.query("lead", "queue", dict(names=["orders"]), manage)[0], 200)
        self.assertEqual(self.query("lead", "assign", dict(primary="shop", names=["orders"]), manage)[0], 403)
