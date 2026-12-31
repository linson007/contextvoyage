"""R3 · One account of visible consumers for local, saved, MCP and CI review."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from contextvoyage import change_report, ci_report, engine, graph, pr_report, web
from tests.test_hub import commit
from tests.test_team_workflow import request

PATH = "orders/api.py"
OWNERS = ["team:shop/shipping", "team:shop/warehouse"]
TEST = "orders/tests/test_cancel.py"


class ConsumerReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "shop"
        self.root.mkdir()
        web.sample(self.root)
        for folder in self.root.iterdir():
            commit(folder, 1700000000)
        self.workspace = web.Workspace(self.home / "private", demo=False)
        self.key = self.workspace.add(self.root, {})["key"]
        self.file = self.root / PATH

    def change(self):
        self.file.write_text(self.file.read_text().split("await")[0] + "pass\n")

    def saved(self):
        return self.workspace.run("change_review", self.key, args={"paths": [PATH]})

    def managed(self):
        self.workspace.run("refresh", self.key)
        return self.saved()

    def db(self):
        return closing(sqlite3.connect(self.workspace.home / (self.key + ".sqlite")))

    def assert_removal(self, report, markdown=None):
        comparison = report["consumer_comparison"]
        self.assertEqual(comparison["previous_count"], 2)
        self.assertEqual(comparison["current_count"], 0)
        self.assertEqual(comparison["union_count"], 2)
        self.assertEqual(comparison["contacts"], OWNERS)
        self.assertEqual([t["path"] for t in comparison["tests"]], [TEST])
        self.assertEqual({c["status"] for c in comparison["rows"]}, {"prior_only"})
        self.assertEqual({c["contract"] for c in comparison["rows"]}, {"topic:order.cancelled"})
        if "summary" in report:
            summary = report["summary"]
            self.assertEqual(summary["services"], 2)
            self.assertEqual(summary["teams"], 2)
            self.assertEqual(summary["previous_consumers"], 2)
            self.assertEqual(summary["current_consumers"], 0)
            self.assertEqual(summary["prior_callers"], 2)
            self.assertEqual(summary["tests"], [TEST])
        if markdown:
            self.assertIn("2 previous consumers · 0 current consumers", markdown)
            self.assertIn("Policy not checked", markdown)
            self.assertNotIn("No other visible service found", markdown)
            for fragment in [*OWNERS, "shipping/listener.py:1", "warehouse/release.py:1", TEST]:
                self.assertIn(fragment, markdown)

    def compare(self, *others):
        args = dict(paths=[PATH, *others], analysis_mode="compare")
        return self.workspace.run("change_review", self.key, args=args)

    def test_kafka_topics_and_receiver_identity(self):
        listener = self.root / "shipping/listener.py"
        for source, count in [
            ('KafkaConsumer("order.changed", "order.cancelled")', 2),
            ('import kafka as k\nk.KafkaConsumer("order.cancelled", "order.changed")', 2),
            (
                'from aiokafka import AIOKafkaConsumer as Reader\nTOPIC="order.cancelled"\nReader(\n"other", TOPIC, TOPIC\n)',
                2,
            ),
            (
                'class Newsletter:\n def subscribe(self, title): return title\nNewsletter().subscribe("order.cancelled")',
                1,
            ),
            ('consumer=Newsletter()\nconsumer.subscribe("order.cancelled")', 1),
            ('class KafkaConsumer: pass\nKafkaConsumer("order.cancelled")', 1),
            ('from unrelated import KafkaConsumer\nKafkaConsumer("order.cancelled")', 1),
            (
                'reader = KafkaConsumer("other","order.cancelled")\nNewsletter().subscribe("order.cancelled")',
                2,
            ),
            ('stream = KafkaConsumer()\nstream.subscribe("order.cancelled")', 2),
        ]:
            with self.subTest(source=source):
                listener.write_text(source + "\n")
                comparison = self.managed()["report"]["consumer_comparison"]
                self.assertEqual(comparison["current_count"], count)
                self.assertFalse(comparison["partial"])

    def test_kafka_multiline_refresh_matches_fresh_index(self):
        path = "shipping/listener.py"
        listener = self.root / path
        query = "SELECT dst,line FROM edges WHERE path=? AND rel='consumes' ORDER BY dst,line"
        for topics in (
            '"order.changed",\n"order.cancelled"',
            '"order.changed",\nget_topic()',
            '"order.cancelled"',
        ):
            listener.write_text(f"KafkaConsumer({topics})\n")
            self.managed()
            with self.db() as db, closing(sqlite3.connect(":memory:")) as fresh:
                engine.index(fresh, self.root)
                facts = db.execute(query, (path,)).fetchall()
                self.assertEqual(facts, fresh.execute(query, (path,)).fetchall())
                if topics.endswith('changed",\n"order.cancelled"'):
                    self.assertEqual(facts, [("topic:order.cancelled", 2), ("topic:order.changed", 1)])

    def test_dynamic_subscription_keeps_known_siblings(self):
        listener = self.root / "shipping/listener.py"
        listener.write_text('KafkaConsumer(get_topic(), "order.cancelled")\n')
        draft = self.managed()
        self.assertIn("unresolved_events", draft["report"]["gaps"])
        self.assertIn("at least 2 current consumers", draft["markdown"])
        listener.write_text("KafkaConsumer(get_topic())\n")
        self.assertIn("at least 1 current consumer", self.managed()["markdown"])
        with self.db() as db:
            graph.restrict(db, ["orders", "warehouse"])
            report = graph.run(db, "review_change", paths=[PATH])
            self.assertNotIn("unresolved_events", report["gaps"])
            self.assertNotIn("shipping", str(report))

    def test_independent_removal_survives_unresolved_subscriber(self):
        (self.root / "shipping/dynamic.py").write_text("KafkaConsumer(get_topic())\n")
        with closing(sqlite3.connect(":memory:")) as base, closing(sqlite3.connect(":memory:")) as head:
            engine.index(base, self.root)
            self.change()
            engine.index(head, self.root)
            pr = pr_report.build(base, head, base)
            self.assertIn("topic:order.cancelled", pr["changed_contracts"]["removed"])
            self.assertTrue(pr["consumer_comparison"]["partial"])
            self.assertIn("Unresolved event names", pr_report.markdown(pr))
            self.assertIn("unresolved_events", pr["incomplete"])
            self.assertTrue(ci_report.held(pr))

    def test_paged_consumer_count_is_a_lower_bound(self):
        for i in range(201):
            repo = self.root / f"service-{i}"
            repo.mkdir()
            (repo / "listener.py").write_text('KafkaConsumer("order.cancelled")\n')
        with closing(sqlite3.connect(":memory:")) as db:
            engine.index(db, self.root)
            report = graph.run(db, "review_change", paths=[PATH])
            comparison = report["consumer_comparison"]
            self.assertEqual(comparison["current_count"], 200)
            self.assertEqual(comparison["incomplete_sides"], ["current"])
            self.assertIn("at least 200 current consumers", change_report.markdown(report))

    def test_pr_shared_consumers_have_unverified_revision_sides(self):
        common = self.root / "extra-service"
        common.mkdir()
        listener = common / "listener.py"
        with (
            closing(sqlite3.connect(":memory:")) as base,
            closing(sqlite3.connect(":memory:")) as head,
            closing(sqlite3.connect(":memory:")) as shared,
        ):
            engine.index(base, self.root)
            listener.write_text('KafkaConsumer("order.cancelled")\n')
            engine.index(shared, self.root)
            listener.unlink()
            original = self.file.read_text()
            self.change()
            engine.index(head, self.root)

            def report_for_visible_graph():
                result = pr_report.build(
                    base, head, lambda **args: graph.run(shared, "impact_summary", **args)
                )
                base.rollback()
                head.rollback()
                return result

            report = report_for_visible_graph()
            comparison = report["consumer_comparison"]
            self.assertEqual(comparison["shared_only_count"], 1)
            self.assertEqual(comparison["previous_count"], 2)
            self.assertIsNone(comparison["current_count"])
            self.assertEqual({row["status"] for row in comparison["rows"]}, {"previous"})
            self.assertIn("at least 2 previous consumers", pr_report.markdown(report))

            shared.rollback()
            self.file.write_text(original)
            listener.write_text("KafkaConsumer(get_topic())\n")
            engine.index(shared, self.root)
            report = report_for_visible_graph()
            self.assertIn("unresolved_events", report["incomplete"])
            self.assertTrue(ci_report.held(report))
            self.assertNotIn("extra-service", ci_report.summary(report))
            shared.rollback()
            graph.restrict(shared, ["orders", "shipping", "warehouse"])
            report = report_for_visible_graph()
            self.assertFalse(report["unresolved_events"])

    def test_pr_covers_visible_repositories_outside_the_traversal(self):
        archive = self.root / "archive"
        archive.mkdir()
        (archive / "record.py").write_text("record = 1\n")
        commit(archive, 1700000000)
        with (
            closing(sqlite3.connect(":memory:")) as base,
            closing(sqlite3.connect(":memory:")) as head,
            closing(sqlite3.connect(":memory:")) as shared,
        ):
            engine.index(base, self.root, git_mode=True)
            engine.index(shared, self.root, git_mode=True)
            self.change()
            commit(self.root / "orders", 1700000100)
            engine.index(head, self.root, git_mode=True)
            shared.execute("CREATE TEMP TABLE org_registered(name PRIMARY KEY)")
            shared.execute("INSERT INTO org_registered VALUES ('future')")
            shared.execute(
                "INSERT INTO metadata VALUES ('hub_pending', ?)", (json.dumps({"archive": "a" * 40}),)
            )
            shared.commit()
            shared.execute("BEGIN")
            report = pr_report.build(base, head, shared)
            self.assertTrue(ci_report.held(report))
            self.assertEqual(report["graph_snapshot"]["repository_coverage"]["stale"], 1)
            self.assertIn("stale_repositories", report["incomplete"])
            self.assertIn("missing_repositories", report["incomplete"])
            self.assertNotIn("stale_repository", report["incomplete"])
            self.assertIsNone(report["consumer_comparison"]["current_count"])
            public = ci_report.summary(report) + ci_report.junit(report)
            self.assertIn("Incomplete evidence", public)
            self.assertNotIn("archive", public)
            self.assertNotIn("future", public)
            base.rollback()
            head.rollback()
            shared.rollback()
            graph.restrict(shared, ["orders", "shipping", "warehouse", "carrier"])
            scoped = pr_report.build(base, head, lambda **args: graph.run(shared, "impact_summary", **args))
            for hidden in ("archive", "future"):
                self.assertNotIn(hidden, str(scoped["graph_snapshot"]))
            self.assertNotIn("stale_repositories", scoped["incomplete"])
            self.assertNotIn("missing_repositories", scoped["incomplete"])

    def test_unrelated_dynamic_http_call_does_not_weaken_event_witnesses(self):
        (self.root / "shipping/dynamic.py").write_text("import requests\nrequests.get(get_url())\n")
        report = self.managed()["report"]
        self.assertIn("unresolved_calls", report["gaps"])
        self.assertNotIn("unresolved_events", report["gaps"])
        self.assertFalse(report["consumer_comparison"]["partial"])

    def test_dynamic_topic_is_not_publisher_removal(self):
        original = self.file.read_text()
        with closing(sqlite3.connect(":memory:")) as base, closing(sqlite3.connect(":memory:")) as head:
            engine.index(base, self.root)
            self.file.write_text(
                original.replace('topic="order.cancelled"', "topic=get_topic()")
                + '\ndef get_topic(): return "order.cancelled"\n'
            )
            engine.index(head, self.root)
            pr = pr_report.build(base, head, base)
            self.assertFalse(any(pr["changed_contracts"].values()))
            for report in (pr, self.compare()["report"], self.managed()["report"]):
                comparison = report["consumer_comparison"]
                self.assertIsNone(comparison["current_count"])
                self.assertEqual(comparison["previous_count"], 2)
                self.assertTrue(comparison["partial"])
                self.assertEqual({row["status"] for row in comparison["rows"]}, {"previous"})
                for item in report.get("changes", report.get("candidates", [])):
                    self.assertNotIn(item["category"], ("removed_publisher", "added_publisher"))
        self.file.write_text(original)
        restored = self.managed()["report"]
        self.assertIsNone(restored["consumer_comparison"]["previous_count"])
        self.assertNotIn("added_publisher", str(restored.get("changes")))

    def test_unselected_citations_checked_only_on_private_drafts(self):
        self.file.write_text(self.file.read_text() + "\n")
        listener = self.root / "shipping/listener.py"
        listener.write_text(listener.read_text().replace("order.cancelled", "order.changed"))
        for draft in (self.compare(), self.saved()):
            report = draft["report"]
            self.assertIn("stale_callers", report["gaps"])
            comparison = report["consumer_comparison"]
            self.assertEqual(
                comparison["caller_check"]["changed"], [dict(path="shipping/listener.py", state="modified")]
            )
            self.assertTrue(comparison["partial"])
            self.assertIn("at least 1 current consumer", draft["markdown"])
            self.assertEqual(comparison["rows"][0]["status"], "stale")
        (self.root / "warehouse/release.py").unlink()
        self.assertIsNone(self.compare()["report"]["consumer_comparison"]["current_count"])
        with self.db() as db:
            report = graph.run(db, "review_change", paths=[PATH])
            self.assertNotIn("caller_check", report["consumer_comparison"])
            self.assertEqual(report["consumer_comparison"]["current_count"], 2)

    def test_selected_subscribers_are_separate_from_external_services(self):
        other = ["shipping/listener.py", "warehouse/release.py"]
        for path in [PATH, *other]:
            file = self.root / path
            file.write_text(file.read_text().replace("order.cancelled", "order.done"))
        draft = self.compare(*other)
        self.managed()
        with self.db() as db:
            saved = graph.run(db, "review_change", paths=[PATH, *other], analysis_mode="compare")
        for report in (draft["report"], saved):
            comparison = report["consumer_comparison"]
            self.assertEqual(comparison["union_count"], 0)
            self.assertEqual(report["summary"]["selected_consumers"], dict(previous=2, current=2))
            for entries in comparison["selected_consumers"].values():
                self.assertEqual({item["evidence"][0]["path"] for item in entries}, set(other))
        self.assertIn("Current consumers already in the change · 2", draft["markdown"])

    def test_inline_payload_keys_only(self):
        original = self.file.read_text()
        with closing(sqlite3.connect(":memory:")) as base, closing(sqlite3.connect(":memory:")) as head:
            engine.index(base, self.root)
            self.file.write_text(original.replace('"order_id":', '"id":'))
            engine.index(head, self.root)
            pr = pr_report.build(base, head, base)
            self.assertIn("Removed keys", pr_report.markdown(pr))
            self.assertIn("Event payload changes · 1", ci_report.summary(pr))
            self.assertNotIn("order_id", ci_report.summary(pr))
            for items in (
                pr["candidates"],
                self.compare()["report"]["changes"],
                self.managed()["report"]["changes"],
            ):
                [change] = [item for item in items if item["category"] == "changed_event_payload"]
                self.assertEqual(change["removed_keys"], ["order_id"])
                self.assertEqual(change["added_keys"], ["id"])
                self.assertEqual(change["compatibility"], "unverified")
        for text in (
            original + "\n# docs\n",
            original.replace('"order_id":', '**extra,"id":'),
            original.replace('"order_id": order_id', '"order_id": "private_value"'),
        ):
            self.file.write_text(text)
            draft = self.compare()
            self.assertNotIn("changed_event_payload", str(draft))
            self.assertNotIn("private_value", str(draft))

    def test_r3_git_and_managed_removal(self):
        first = self.saved()["report"]["consumer_comparison"]
        self.assertIsNone(first["previous_count"])
        self.assertEqual(first["current_count"], 2)
        self.change()
        args = dict(paths=[PATH], analysis_mode="compare")
        draft = self.workspace.run("change_review", self.key, args=args)
        self.assert_removal(draft["report"], draft["markdown"])
        self.managed()
        draft = self.managed()
        self.assert_removal(draft["report"], draft["markdown"])
        with self.db() as db:
            for opts in ({}, {"compact": True}, {"review_tools": True}):
                response = engine.dispatch(db, request(1, "review_change", **args), **opts)
                result = json.loads(response["result"]["content"][0]["text"])
                self.assert_removal(result)
            graph.restrict(db, ["orders"])
            restricted = graph.run(db, "review_change", **args)
            self.assertIsNone(restricted["consumer_comparison"]["previous_count"])
            self.assertNotIn("shipping", str(restricted))
            self.assertNotIn("warehouse", str(restricted))

    def test_unreadable_side_is_not_a_removal_or_addition(self):
        original = self.file.read_text()
        self.file.write_text("def broken(:\n")
        args = dict(paths=[PATH], analysis_mode="compare")

        def check(draft, bad, good):
            report = draft["report"]
            comparison = report["consumer_comparison"]
            self.assertIsNone(comparison[bad + "_count"])
            self.assertEqual(comparison[good + "_count"], 2)
            self.assertTrue(comparison["partial"])
            self.assertEqual({row["status"] for row in comparison["rows"]}, {good})
            self.assertEqual(comparison["contacts"], OWNERS)
            self.assertIn(bad.title() + " consumers unavailable", draft["markdown"])
            self.assertNotIn("0 blockers", draft["markdown"])
            self.assertIn("Policy not checked", draft["markdown"])

        check(self.workspace.run("change_review", self.key, args=args), "current", "previous")
        check(self.managed(), "current", "previous")
        commit(self.root / "orders", 1700000100)
        self.file.write_text(original)
        check(self.workspace.run("change_review", self.key, args=args), "previous", "current")
        check(self.managed(), "previous", "current")

    def test_unreadable_subscriber_leaves_a_lower_bound(self):
        (self.root / "shipping/listener.py").write_text("def broken(:\n")
        self.file.write_text(self.file.read_text() + "\n")
        draft = self.managed()
        comparison = draft["report"]["consumer_comparison"]
        self.assertTrue(comparison["partial"])
        self.assertEqual(comparison["current_count"], 1)
        self.assertIn("at least 1 current consumer", draft["markdown"])
        self.assertNotIn("prior_only", {row["status"] for row in comparison["rows"]})

    def test_r3_surviving_service_and_distinct_contracts(self):
        old = self.file.read_text()
        second = '    await broker.publish({}, topic="order.second")\n'
        self.file.write_text(old + second)
        subscriber = self.root / "warehouse/second.py"
        subscriber.write_text('@broker.subscriber("order.second")\ndef listen(message): pass\n')
        self.managed()
        self.file.write_text(old.split("    await")[0] + second)
        report = self.managed()["report"]
        result = report["consumer_comparison"]
        self.assertEqual(
            (result["previous_count"], result["current_count"], result["union_count"]), (2, 1, 2)
        )
        self.assertEqual(
            {(c["service"], c["contract"], c["status"]) for c in result["rows"]},
            {
                ("shipping", "topic:order.cancelled", "prior_only"),
                ("warehouse", "topic:order.cancelled", "prior_only"),
                ("warehouse", "topic:order.second", "retained"),
            },
        )
        self.file.write_text(old + second)
        again = self.managed()["report"]["consumer_comparison"]
        self.assertEqual((again["previous_count"], again["current_count"], again["union_count"]), (1, 2, 2))
        self.assertIn("new", {c["status"] for c in again["rows"]})

    def test_r3_multiple_paths_preserve_available_consumers(self):
        self.change()
        test = self.root / TEST
        test.write_text(test.read_text() + "\n# update expectations\n")
        self.managed()
        for paths in ([PATH, TEST], [PATH, "orders/CODEOWNERS"]):
            with self.subTest(paths=paths), self.db() as db:
                report = graph.run(db, "review_change", paths=paths, analysis_mode="compare")
                rows = report["consumer_comparison"]
                self.assertEqual(rows["previous_count"], 2)
                self.assertEqual(rows["current_count"], 0)
                self.assertEqual(rows["contacts"], OWNERS)
                self.assertTrue(rows["partial"])
                self.assertIn("baseline_unavailable", report["gaps"])
                self.assertEqual({r["status"] for r in rows["rows"]}, {"previous"})
        with self.db() as db:
            db.execute(
                "UPDATE review_baseline SET body=json_set(body,'$.generation','another') WHERE path=?",
                (PATH,),
            )
            mixed = graph.run(db, "review_change", paths=[PATH, TEST], analysis_mode="compare")
            self.assertIn("baseline_unavailable", mixed["gaps"])
            self.assertIsNone(mixed["consumer_comparison"]["previous_count"])

    def test_r3_more_than_three_distinct_contracts_in_one_service(self):
        self.file.write_text(
            self.file.read_text()
            + "".join(f'    await broker.publish({{}}, topic="order.event{n}")\n' for n in range(6))
        )
        for n in range(6):
            (self.root / f"shipping/event{n}.py").write_text(
                f'@broker.subscriber("order.event{n}")\ndef listen(event): pass\n'
            )
        (self.root / "shipping/CODEOWNERS").write_text("listener.py @shop/shipping\nevent0.py @shop/zero\n")
        self.managed()
        self.change()
        report = self.managed()["report"]
        comparison = report["consumer_comparison"]
        self.assertEqual(comparison["previous_count"], 2)
        by_key = {r["contract"]: r["previous"] for r in comparison["rows"] if r["service"] == "shipping"}
        self.assertEqual(len(by_key), 7)
        self.assertEqual(by_key["topic:order.event0"]["owners"], ["team:shop/zero"])
        self.assertEqual(by_key["topic:order.event1"]["owners"], [])
        self.assertIn("missing_owners", report["gaps"])
        self.assertEqual(by_key["topic:order.cancelled"]["owners"], ["team:shop/shipping"])

    def test_r3_former_owner_and_generation(self):
        self.change()
        (self.root / "shipping/CODEOWNERS").unlink()
        report = self.managed()["report"]
        self.assertIn("missing_owners", report["gaps"])
        self.assertIn("team:shop/shipping", report["consumer_comparison"]["contacts"])
        self.assertIn("shipping", report["consumer_comparison"]["unowned"])
        (self.root / "warehouse/release.py").write_text("pass\n")
        latest = self.managed()["report"]
        self.assertIsNone(latest["consumer_comparison"]["previous_count"])
        self.assertIn("baseline_unavailable", latest["gaps"])

    def test_pr_unreadable_revision_preserves_known_consumers(self):
        with closing(sqlite3.connect(":memory:")) as good, closing(sqlite3.connect(":memory:")) as bad:
            engine.index(good, self.root)
            self.file.write_text("def broken(:\n")
            engine.index(bad, self.root)
            broken = pr_report.build(good, bad, good)
            self.assertTrue(ci_report.held(broken))
            bad.rollback()
            good.rollback()
            repaired = pr_report.build(bad, good, good)
            for report, side in ((broken, "current"), (repaired, "previous")):
                comparison = report["consumer_comparison"]
                self.assertTrue(comparison["partial"])
                self.assertIsNone(comparison[side + "_count"])
                self.assertEqual(comparison["union_count"], 2)
                self.assertEqual(comparison["contacts"], OWNERS)
                self.assertNotIn("order.cancelled", ci_report.summary(report))
                self.assertFalse(any(report["changed_contracts"].values()))

    def test_r3_pr_check_is_independent(self):
        with closing(sqlite3.connect(":memory:")) as base, closing(sqlite3.connect(":memory:")) as head:
            engine.index(base, self.root)
            self.change()
            engine.index(head, self.root)
            report = pr_report.build(base, head, base)
            report["gate_checks"] = ["owners"]
            self.assertFalse(ci_report.held(report))
            self.assert_removal(report, pr_report.markdown(report))
            for text in (ci_report.summary(report), pr_report.markdown(report)):
                self.assertIn("Selected evidence checks passed", text)
                self.assertIn("Contract review required", text)
            public = ci_report.summary(report)
            self.assertIn("Policy not checked", public)
            for value in ("order.cancelled", "warehouse", "shipping", PATH):
                self.assertNotIn(value, public)

    def test_r3_no_history_is_not_measured_zero(self):
        with self.db() as db:
            result = graph.run(db, "review_change", paths=[PATH], analysis_mode="compare")
            self.assertIn("baseline_unavailable", result["gaps"])
            self.assertIsNone(result["consumer_comparison"]["previous_count"])
            self.assertIn("Previous consumers unavailable", change_report.markdown(result))
