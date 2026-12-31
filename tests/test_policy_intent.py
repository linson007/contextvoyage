"""POL1. A requirement is a lead until its intended capability is clear."""

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from contextvoyage import engine, graph, onboarding, web
from tests.test_team_workflow import request

CAPABILITY = "capability:partial order cancellation"
CANONICAL = "Allow partial order cancellation"
PARAPHRASE = "Can a paid order be partially cancelled?"
CONDITIONS = ["paid", "before_dispatch"]
WMS = "url:https://wms.example/release"
CARRIER = "url:https://carrier.example/cancel"


class PolicyIntent(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = onboarding.create_sample(base / "shop")
        self.home = base / "private"
        self.workspace = web.Workspace(self.home, demo=False)
        self.key = self.workspace.add(self.root, {})["key"]
        self.path = self.home / (self.key + ".sqlite")
        self.rules = self.root / "partners/rules.contextvoyage.jsonl"

    def plan(self, requirement=CANONICAL, conditions=CONDITIONS, **kw):
        with closing(sqlite3.connect(self.path)) as db:
            return graph.run(db, "plan_business_change", requirement=requirement, conditions=conditions, **kw)

    def test_pol1_canonical_and_explicit_focus(self):
        canonical = self.plan()
        self.assertEqual(canonical["assessment"], "blocked")
        self.assertEqual(canonical["intent"]["capability"], CAPABILITY)
        self.assertEqual(self.plan(PARAPHRASE)["assessment"], "needs_confirmation")
        args = dict(requirement=PARAPHRASE, conditions=CONDITIONS, capability=CAPABILITY)
        with closing(sqlite3.connect(self.path)) as db:
            for name in ("check_policy", "review_change"):
                result = engine.dispatch(db, request(1, name, **args), review_tools=True)
                self.assertNotIn("error", result)
                data = json.loads(result["result"]["content"][0]["text"])
                policy = data["policy"] if name == "review_change" else data
                self.assertEqual(policy["intent"]["status"], "explicit")
                self.assertEqual(policy["assessment"], "blocked")
                decisions = {
                    d["endpoint"]: d for d in policy.get("checks", policy.get("external_systems", []))
                }
                self.assertEqual(decisions[CARRIER]["reason"], "missing_rule")
                self.assertEqual(decisions[WMS]["owners"], ["team:Warehouse integrations"])
                proof = decisions[WMS]["rules"][0]
                self.assertEqual(proof["conditions"], CONDITIONS)
                self.assertIn("policy 42", proof["reference"])
                self.assertEqual((proof["path"], proof["line"]), ("partners/rules.contextvoyage.jsonl", 2))
                self.assertIn("expires", proof)
                self.assertEqual(proof["applicability"], "conditions_met")
                self.assertEqual(proof["relation"], "blocks")
            graph.restrict(db, ["orders", "shipping"])
            for tool in ("check_policy", "review_change"):
                with self.assertRaisesRegex(ValueError, "accessible capability"):
                    graph.run(db, tool, **args)
                result = graph.run(db, tool, requirement=CANONICAL, conditions=CONDITIONS)
                self.assertNotIn("policy 42", str(result))
                self.assertNotIn("wms.example", str(result))
                self.assertNotIn("partners/", str(result))

    def test_pol1_interpretation_is_conservative(self):
        for text in (
            "Do not allow partial order cancellation",
            "Never allow partial order cancellation",
            "Don't allow partial order cancellation",
            "Disallow partial order cancellation",
        ):
            for kw in ({}, dict(capability=CAPABILITY)):
                plan = self.plan(text, **kw)
                self.assertEqual(plan["intent"]["status"], "negated")
                self.assertFalse(plan["blockers"])
                self.assertEqual(plan["assessment"], "needs_confirmation")
                self.assertTrue(all(d["status"] == "unknown" for d in plan["external_systems"]))
        self.rules.write_text(
            self.rules.read_text()
            + '{"source":"capability:partial payment cancellation","relation":"implements","target":"route:POST /v1/orders/cancel"}'
            + "\n"
        )
        self.workspace.run("refresh", self.key)
        question = "Allow partial order cancellation or partial payment cancellation"
        plan = self.plan(question)
        self.assertEqual(plan["intent"]["status"], "ambiguous")
        self.assertIn(CAPABILITY, plan["intent"]["candidates"])
        self.assertIn("capability:partial payment cancellation", plan["intent"]["candidates"])
        self.assertFalse(plan["blockers"])
        self.assertEqual(plan["assessment"], "needs_confirmation")
        self.assertEqual(self.plan(question, capability=CAPABILITY)["assessment"], "blocked")

    def test_pol1_unknown_condition_missing_rule_expiry_and_conflict(self):
        plan = self.plan(conditions=["paid"])
        systems = {row["endpoint"]: row for row in plan["external_systems"]}
        self.assertEqual(systems[WMS]["reason"], "missing_conditions")
        self.assertEqual(systems[WMS]["rules"][0]["missing_conditions"], ["before_dispatch"])
        self.assertEqual(systems[CARRIER]["reason"], "missing_rule")
        rules = self.rules.read_text()
        record = json.loads(rules.splitlines()[1])
        self.rules.write_text(
            rules.replace('"relation":"blocks"', '"relation":"blocks","expires":"2000-01-01"')
        )
        self.workspace.run("refresh", self.key)
        plan = self.plan()
        self.assertEqual(plan["expired"], [WMS])
        self.assertEqual(plan["assessment"], "needs_confirmation")
        self.assertEqual([r["expires"] for d in plan["external_systems"] for r in d["rules"]], ["2000-01-01"])
        self.rules.write_text(rules + json.dumps(dict(record, relation="supports")) + "\n")
        self.workspace.run("refresh", self.key)
        self.assertEqual(self.plan()["blockers"][0]["status"], "conflict")
        self.rules.unlink()
        self.workspace.run("refresh", self.key)
        plan = self.plan()
        self.assertEqual(plan["intent"]["status"], "unmapped")
        self.assertEqual(plan["assessment"], "needs_confirmation")
        self.assertFalse(plan["blockers"])

    def test_pol1_git_cli_and_dashboard(self):
        base = [
            sys.executable,
            "-m",
            "contextvoyage",
            "review",
            "--workspace",
            self.key,
            "--home",
            str(self.home),
            "--file",
            "orders/api.py",
            "--capability",
            CAPABILITY,
        ]
        self.assertNotEqual(subprocess.run(base, capture_output=True).returncode, 0)
        args = [*base, "--requirement", PARAPHRASE, "--conditions", "paid", "--conditions", "before_dispatch"]
        proc = subprocess.run(args, text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        cli = json.loads(subprocess.check_output([*args, "--json"], text=True))
        self.assertEqual(cli["summary"]["blockers"], [WMS])
        self.assertEqual(cli["summary"]["unknowns"], [CARRIER])
        for mode in ("", "before", "compare", "proposed"):
            request_body = dict(
                paths=["orders/api.py"],
                requirement=PARAPHRASE,
                capability=CAPABILITY,
                conditions=CONDITIONS,
                analysis_mode=mode,
            )
            result = self.workspace.run("change_review", self.key, args=request_body)
            self.assertEqual(result["report"]["policy"], cli["policy"])
            for text in (result["markdown"], proc.stdout):
                for expected in (
                    "Warehouse integrations",
                    CAPABILITY,
                    "before_dispatch",
                    "carrier.example",
                    "Fictional warehouse policy 42",
                    "partners/rules.contextvoyage.jsonl:2",
                ):
                    self.assertIn(expected, text)
            with self.assertRaises(ValueError):
                self.workspace.run("change_review", self.key, args=dict(request_body, conditions="paid"))
            with self.assertRaises(ValueError):
                self.workspace.run("change_review", self.key, args=dict(request_body, requirement=""))
