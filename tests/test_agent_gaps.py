"""Regression cases for the code-context workflows, using disposable repositories."""

import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import benchmark_followup, benchmark_outcomes, benchmark_praxis, benchmark_shadow
from contextvoyage import engine, grading, graph, spring_links
from tests.support import BASE, TRACE, WMS
from tests.test_service_links import installed


class AgentGaps(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_symbolic_topic_segments(self):
        self.assertEqual(spring_links.stream_topic("${stage}.books"), "*.books")
        self.assertEqual(spring_links.stream_topic("receipt.${region}"), "receipt.*")
        self.assertIsNone(spring_links.stream_topic("${topic}-suffix"))
        self.assertIsNone(spring_links.stream_topic("prefix${topic}"))

    @unittest.skipUnless(installed("yaml", "tree_sitter", "tree_sitter_java"), "YAML and Java")
    def test_profile_topic_discovery_and_scope(self):
        shop = self.root / "shop"
        source = shop / "src/main/java"
        resources = shop / "src/main/resources"
        source.mkdir(parents=True)
        resources.mkdir()
        (source / "Mail.java").write_text("""class Mail {
  @KafkaListener(topics="${orders.topic}")
  void receive() {}
  void emit() { kafkaTemplate.send("payment.declined", payload); }
}
""")
        config = resources / "application.yml"
        config.write_text("""orders.topic: fallback
---
spring.config.activate.on-profile: [qa, test]
orders.topic: payment.declined
---
spring.config.activate.on-profile: prod | staging
orders.topic: private.declined
""")

        def search(query):
            return graph.run(self.db, "locate_code", query=query, kind="context")["matches"]

        for profile, topic in ((None, "fallback"), ("prod", "private.declined"), ("qa", "payment.declined")):
            self.assertFalse(engine.index(self.db, self.root, profile=profile, code=True)["errors"])
            result = search("Mail#receive")[0]["evidence"][0]
            self.assertEqual(result["resolved_target"], "topic:" + topic)
        found = search("Who consumes payment.declined?")
        self.assertEqual([hit["symbol"] for hit in found], ["receive"])
        self.assertEqual(found[0]["evidence"][0]["configuration"][0]["line"], 4)
        self.assertEqual([hit["symbol"] for hit in search("Who publishes payment.declined?")], ["emit"])
        self.assertFalse(search("Who consumes absent.topic?"))
        graph.restrict(self.db, ["shop/src/main/java"])
        self.assertFalse(search("Who consumes payment.declined?"))
        self.assertNotIn("resolved_target", search("Mail#receive")[0]["evidence"][0])

    def test_decision_before_accessors_for_validation(self):
        (self.root / "orders.py").write_text("""def get_order_limit(order):
    return order.limit
def submit(order, limit):
    if order.total > limit:
        raise ValueError()
    return order
""")
        engine.index(self.db, self.root, code=True, region_chunks=True)

        def find(query):
            return graph.run(self.db, "locate_code", kind="context", query=query)["matches"][0]

        hit = find("Where do we reject an order over the limit?")
        self.assertEqual((hit["symbol"], hit["decision_line"]), ("submit", 4))
        self.assertEqual(find("symbol:get_order_limit")["symbol"], "get_order_limit")

    def test_multiple_supported_failures(self):
        path = self.root / "sample.incident.jsonl"
        rows = [
            BASE,
            dict(WMS, http_status=504),
            dict(WMS, span="3" * 16, service="shipping", failure="dns_failure"),
        ]

        def index():
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            self.assertFalse(engine.index(self.db, self.root)["errors"])

        index()
        report = graph.run(self.db, "explain_root_cause", trace=TRACE, environment="prod")
        self.assertIsNone(report["primary"])
        self.assertEqual([f["mechanism"] for f in report["supported_failures"]], ["dns_failure", "timeout"])
        labels = {"pair": {"a": "Service", "b": "Service"}}
        captures = {
            "cases": [{"id": "pair", "trace": TRACE, "environment": "prod"}],
            "services": {"warehouse": "a", "shipping": "b"},
        }
        result = benchmark_praxis.replay(self.db, labels, captures)
        self.assertEqual((result["exact"], result["service_set_exact"]), (0, 1))
        del captures["services"]["shipping"]
        self.assertEqual(benchmark_praxis.replay(self.db, labels, captures)["service_set_exact"], 0)
        del rows[-1]["failure"]
        index()
        self.assertFalse(
            graph.run(self.db, "explain_root_cause", trace=TRACE, environment="prod")["supported_failures"]
        )

    def test_shadow_context_does_not_send_labels(self):
        (self.root / "shop.py").write_text('def retry_payment():\n    requests.post("https://billing/pay")')
        engine.index(self.db, self.root, code=True, region_chunks=True)
        case = {
            "id": "hidden-label",
            "query": "Where do we retry payment?",
            "gold_files": ["shop.py"],
            "task": "coding",
        }
        with patch.object(
            grading, "complete", return_value=({"action": "answer", "files": [1]}, {"total_tokens": 32})
        ) as model:
            result = benchmark_shadow.replay(self.db, [case], ["context"], "local", "test", 2, 0, True)
        payload = model.call_args.args[3]
        self.assertNotIn("hidden-label", str(payload))
        self.assertNotIn("gold_files", str(payload))
        self.assertIn("retry_payment", str(payload))
        self.assertIn("calls_post", str(payload))
        self.assertTrue(result["runs"][0]["success"])

    def test_language_specific_feedback(self):
        item = {
            "path": "a.java",
            "category": "removed_route",
            "line": 2,
            "source": "api",
            "relation": "handles",
            "target": "route:GET /",
        }
        rules = {"removed_route": {"minimum": 0.5}, "removed_route:.java": {"minimum": 0.8}}
        config = {"rules": rules, "endpoint": "local", "draft_model": "draft", "grader_model": "grade"}
        with (
            patch.object(grading, "evidence", return_value={}),
            patch.object(
                grading,
                "complete",
                side_effect=[({"comment": "review"}, {}), ({"verdict": "verified", "score": 0.9}, {})],
            ),
        ):
            graded = grading.score(None, None, [item], config)
        run = {
            "base_revisions": {"": "a" * 40},
            "head_revisions": {"": "b" * 40},
            "grader_digest": "x",
            "parse_errors": [],
            "shadow": graded,
            "suggestions": graded["grades"],
        }
        followup = benchmark_followup.score(run, [dict(run, verified=[])] * 5)
        feedback = benchmark_followup.outcome_events(
            followup, [{"id": followup["comments"][0]["id"], "useful": False}]
        )
        effective = grading.feedback_rules(rules, feedback, min_votes=1)
        self.assertTrue(effective["removed_route:.java"]["suppress"])
        self.assertFalse(effective["removed_route"]["suppress"])
        revised = grading.feedback_rules(rules, feedback + [dict(feedback[0], useful=True)], min_votes=1)
        self.assertFalse(revised["removed_route:.java"]["suppress"])

    def test_paired_outcomes(self):
        pins = {"": "a" * 40}
        cases = [
            {"id": task, "task": task, "independent": True, "revisions": pins, "expected": []}
            for task in ("coding", "review", "incident")
        ]
        rows = [
            {
                "id": case["id"],
                "arm": arm,
                "model": "demo",
                "token_budget": 500,
                "revisions": pins,
                "adjudicated": True,
                "completed": arm != "grep",
                "tokens": 50,
                "tool_calls": 1,
                "latency_ms": 25,
                "cost": 0.1,
                "accepted": True,
                "tests_passed": True,
                "found": [],
            }
            for case in cases
            for arm in benchmark_outcomes.ARMS
        ]
        panel = [
            dict(row, arm=arm)
            for row in rows
            if row["arm"] == "grep+context"
            for arm in benchmark_outcomes.FIVE_ARMS[1:]
        ]
        panel.extend(row for row in rows if row["arm"] == "grep")
        full = benchmark_outcomes.compare(cases, panel, five_arms=True)
        self.assertEqual(full["coding"]["versus_grep"]["planned"]["wins"], 1)
        self.assertEqual(full["incident"]["graph"]["correct_abstentions"], 1)
        for invalid in (panel[1:], panel + panel[:1], [dict(panel[0], model="other")] + panel[1:]):
            with self.assertRaises(ValueError):
                benchmark_outcomes.compare(cases, invalid, five_arms=True)
        result = benchmark_outcomes.compare(cases, rows)
        self.assertEqual(result["coding"]["success_delta_pp"], 100)
        self.assertEqual(result["review"]["grep"]["correct_abstentions"], 0)
        self.assertEqual(result["incident"]["grep+context"]["correct_abstentions"], 1)
        self.assertIsNone(result["coding"]["grep"]["cost_per_success"])
        for change in (
            {"revisions": {"": "b" * 40}},
            {"model": "other"},
            {"token_budget": 99},
            {"cost": float("nan")},
        ):
            trial = copy.deepcopy(rows)
            trial[0].update(change)
            with self.assertRaises(ValueError):
                benchmark_outcomes.compare(cases, trial)
        with self.assertRaises(ValueError):
            benchmark_outcomes.compare(cases, rows[:-1])
