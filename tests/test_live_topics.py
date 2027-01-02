"""Online comparison on real signed Git publications, disposable grants and a mocked TLS connection."""

import hashlib
import importlib.util
import json
import shutil
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from contextvoyage import (
    change_evidence,
    change_review,
    governance,
    hub,
    live_topics,
    topic_projection,
    web,
    worktrees,
)
from tests import test_enterprise_transfer as transfer
from tests.test_governance import ORIGIN, READ, application, request
from tests.test_hub import commit

PATH = "orders/api.py"
SUB = "shipping/listener.py"
SCOPE = READ + " " + topic_projection.SCOPE
IDENTITY = importlib.util.find_spec("jwt") and importlib.util.find_spec("cryptography")


class ProjectionLimits(unittest.TestCase):
    def test_no_extension_past_the_original_deadline(self):
        now = datetime.now(timezone.utc)
        record = dict(
            format=topic_projection.FORMAT,
            version=1,
            environment="",
            generation=change_evidence.HUB_ANALYSIS + "d" * 64,
            synced=(now - timedelta(seconds=30)).isoformat(),
            valid_until=now.isoformat(),
            repositories={"orders": dict(revision="c" * 40, publication="a" * 64)},
            sites=[],
        )
        newer = dict(
            record,
            synced=(now - timedelta(seconds=5)).isoformat(),
            valid_until=(now + timedelta(seconds=25)).isoformat(),
        )
        self.assertTrue(live_topics.same_snapshot(record, newer, now - timedelta(seconds=1)))
        self.assertFalse(
            live_topics.same_snapshot(
                record,
                dict(newer, generation=change_evidence.HUB_ANALYSIS + "e" * 64),
                now - timedelta(seconds=1),
            )
        )
        with self.assertRaises(ValueError):
            live_topics.same_snapshot(record, newer, now)

    def test_fanout_is_complete_or_withheld(self):
        now = datetime.now(timezone.utc)
        generation = change_evidence.HUB_ANALYSIS + "f" * 64
        topic = "topic:fixed"
        tag = topic_projection.tag(generation, topic)
        limit = topic_projection.MAX_SITES
        digest = "b" * 64
        head = dict(path=PATH, line=1, relation="publishes", tag=tag, digest=digest)
        sites = [head] + [dict(head, path=SUB, line=i, relation="consumes") for i in range(1, limit)]
        record = dict(
            format=topic_projection.FORMAT,
            version=1,
            environment="",
            generation=generation,
            synced=now.isoformat(),
            valid_until=(now + timedelta(seconds=30)).isoformat(),
            repositories={
                repo: dict(revision="c" * 40, publication="d" * 64) for repo in ("orders", "shipping")
            },
            sites=sites,
        )
        self.assertLess(len(json.dumps(record)), topic_projection.MAX_BYTES)
        topic_projection.validate(record, now)
        previous = [(PATH, 1, "publishes", topic, digest)]
        removal = live_topics.coordinates(record, {PATH}, previous, [])
        self.assertEqual(removal["previous"]["linked_subscribers"], limit - 1)
        self.assertEqual(removal["proposed"]["linked_subscribers"], 0)
        self.assertEqual(len(removal["proposed"]["sites"]), limit - 1)
        with self.assertRaisesRegex(live_topics.Unavailable, "limit"):
            live_topics.coordinates(
                record, {PATH}, previous, [*previous, (PATH, 2, "publishes", "topic:more", digest)]
            )
        for invalid in (
            sites + [dict(sites[-1], line=limit)],
            sites[:-1] + [head],
            sites[:-1] + [dict(sites[-1], digest="0" * 64)],
        ):
            with self.assertRaises(ValueError):
                topic_projection.validate(dict(record, sites=invalid), now)


@unittest.skipUnless(IDENTITY, "install identity")
class Topics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        case = cls.case = transfer.Hybrid()
        cls.addClassCleanup(case.doCleanups)
        case.setUp()
        case.send(case.names)
        cls.replica = case.home / "replica.sqlite"
        with closing(hub.Store(case.server)) as store:
            hub.sync(store, cls.replica)
        gate = case.home / "gate"
        gate.mkdir()
        cls.app, sign, _ = application(gate)
        cls.sign = staticmethod(sign)
        cls.app.paths = (cls.replica, None, gate / "audit")
        governance.register(case.policy, case.plan)
        cls.app.review_state = case.policy
        cls.app.review_topics = True
        issuer = json.loads(cls.app.federation.read_text())
        issuer["subjects"]["lead"] = case.names
        issuer["subjects"]["small"] = case.names[:2]
        cls.app.federation.write_text(json.dumps(issuer))

    def setUp(self):
        self.home = self.case.home / self._testMethodName
        self.home.mkdir()
        self.root = self.home / "development"
        self.config = self.home / "access.json"
        self.token = self.home / "token"
        self.args = SimpleNamespace(
            staged=False,
            file=None,
            repo=None,
            base=None,
            mode="compare",
            conditions=[],
            requirement=None,
            remove=None,
        )

    def setup_review(self, n=1, subject="lead"):
        for name in self.case.names[:n]:
            shutil.copytree(self.case.source.root / name, self.root / name)
        ws = web.Workspace(self.home / "local", demo=False)
        key = ws.run("add", value=str(self.root))["key"]
        self.saved = ws.home / (key + ".sqlite")
        self.token.write_text(self.sign(subject, SCOPE))
        self.token.chmod(0o600)
        self.settings = dict(
            origin=ORIGIN,
            token_file=str(self.token),
            environment="",
            version=1,
            repositories=self.case.names[:2] if subject == "small" else self.case.names,
            checkouts={k: worktrees.describe(self.root / k)[1]["branch"] for k in self.case.names[:n]},
        )
        self.config.write_text(json.dumps(self.settings))
        self.config.chmod(0o600)
        self.file = self.root / PATH
        self.original = self.file.read_text()
        self.edited = self.original.replace("order.cancelled", "local.private-name")
        self.file.write_text(self.edited)

    def review(self, *, change=None, redirect=False, sync_between=False):
        obj = live_topics.Comparison(self.config, self.root, self.args)
        before = hashlib.sha256(self.saved.read_bytes()).hexdigest()
        reads = []
        with patch.object(live_topics, "HTTPSConnection") as https:
            connection = https.return_value

            def response():
                call = connection.request.call_args
                self.assertEqual(call.args[:2], ("POST", "/review/api"))
                self.assertEqual(
                    json.loads(call.args[2]), dict(jsonrpc="2.0", method="topic_snapshot", params={})
                )
                headers = call.kwargs["headers"]
                self.assertEqual(set(headers), {"Authorization", "Origin", "Content-Type"})
                self.assertEqual(headers["Origin"], ORIGIN)
                reads.append(call.args[2])
                if sync_between and len(reads) == 2:
                    with closing(hub.Store(self.case.server)) as store:
                        hub.sync(store, self.replica)
                status, data = request(self.app, headers["Authorization"][7:], "topic_snapshot")
                if sync_between:
                    snapshots.append(data)
                self.assertNotIn("private-name", repr(data))
                self.assertNotIn("order.cancelled", repr(data))
                if change and len(reads) == 2:
                    change(data)
                if redirect:
                    status = 302
                return SimpleNamespace(
                    status=status,
                    getheader=lambda *a: "application/json",
                    read=lambda size: json.dumps(data).encode()[:size],
                )

            snapshots = []
            connection.getresponse.side_effect = response
            with closing(sqlite3.connect(self.saved.as_uri() + "?mode=ro", uri=True)) as db:
                result = change_review.local(db, self.root, self.args, live=obj)
            self.assertEqual(before, hashlib.sha256(self.saved.read_bytes()).hexdigest())
            self.assertEqual(self.case.push.call_count, 3)
        self.reads = reads
        self.snapshots = snapshots
        if result["live_topics"]["status"] == "local_only":
            self.assertEqual(set(result["live_topics"]), {"status", "reason"})
            self.assertIn("live_topics_unavailable", result["summary"]["gaps"])
            self.assertIn("live_topics_unavailable", result["snapshot_info"]["limitations"])
            self.assertNotIn("warehouse", repr(result["live_topics"]))
        return result

    def test_typed_access_is_separate_and_audited(self):
        token = self.sign("lead", SCOPE)
        for other in (
            self.sign("lead"),
            self.sign("limited", SCOPE),
            self.sign("partial", SCOPE),
            self.sign("shipping", SCOPE),
        ):
            self.assertEqual(request(self.app, other, "topic_snapshot")[0], 403)
        with patch.object(self.app, "review_topics", False):
            self.assertEqual(request(self.app, token, "topic_snapshot")[0], 403)
        self.assertEqual(request(self.app, token, "published_evidence")[0], 403)
        self.assertEqual(request(self.app, token, "topic_snapshot", {"query": "forbidden"})[0], 400)
        with patch("contextvoyage.gateway.audit", side_effect=OSError):
            status, data = request(self.app, token, "topic_snapshot")
            self.assertEqual(status, 503)
            self.assertNotIn("sites", data)
        status, data = request(self.app, token, "topic_snapshot")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["sites"]), 3)
        last = json.loads(self.app.paths[2].read_text().splitlines()[-1])
        self.assertEqual(last["action"], "topic_snapshot")
        self.assertNotIn(token, repr(last))
        with patch.object(topic_projection, "MAX_SITES", 2):
            self.assertEqual(request(self.app, token, "topic_snapshot")[0], 400)

    def test_current_and_previous_are_separate(self):
        self.setup_review()
        result = self.review()
        live = result["live_topics"]
        self.assertEqual(len(self.reads), 2)
        self.assertEqual(live["status"], "compared", live)
        self.assertEqual(live["previous"]["linked_subscribers"], 2)
        self.assertEqual(live["proposed"]["linked_subscribers"], 0)
        self.assertEqual(result["consumer_comparison"]["current_count"], 0)
        self.assertIn("warehouse/release.py:1", change_review.render(result, False))
        self.assertIn("private-name", repr(live["proposed"]))
        self.file.unlink()
        self.assertEqual(self.review()["live_topics"]["deleted"], [PATH])
        self.file.write_text(self.original + "\n# working\n")
        self.assertEqual(self.review()["live_topics"]["proposed"]["linked_subscribers"], 2)

    def test_committed_branch_requires_pinned_release_ancestor(self):
        self.setup_review()
        self.args.base = self.case.revisions["orders"]
        checkout = self.root / "orders"
        change_review.git_bytes(checkout, "checkout", "-qb", "feature")
        head = commit(checkout, 1700001001)
        self.settings["checkouts"]["orders"] = "feature"
        self.config.write_text(json.dumps(self.settings))
        ws = web.Workspace(self.home / "branch", demo=False)
        key = ws.run("add", value=str(self.root))["key"]
        self.saved = ws.home / (key + ".sqlite")
        live = self.review()["live_topics"]
        self.assertEqual(live["local_heads"]["orders"], head)
        self.assertEqual(live["repositories"]["orders"]["revision"], self.args.base)
        self.assertEqual(live["proposed"]["linked_subscribers"], 0)
        change_review.git_bytes(checkout, "checkout", "--orphan", "diverged")
        commit(checkout, 1700001002)
        change_review.git_bytes(checkout, "branch", "-M", "feature")
        ws = web.Workspace(self.home / "other", demo=False)
        key = ws.run("add", value=str(self.root))["key"]
        self.saved = ws.home / (key + ".sqlite")
        self.assertEqual(self.review()["live_topics"]["reason"], "diverged_checkout")

    def test_two_committed_branches_with_independent_release_bases(self):
        self.setup_review(2)
        sub = self.root / SUB
        prior = sub.read_text()
        sub.write_text(prior.replace("order.cancelled", "local.private-name"))
        bases, heads = {}, {}
        for name, branch in (("orders", "order-change"), ("shipping", "ship-change")):
            checkout = self.root / name
            change_review.git_bytes(checkout, "checkout", "-qb", branch)
            bases[name] = self.case.revisions[name]
            heads[name] = commit(checkout, 1700001250)
            self.settings["checkouts"][name] = branch
        self.settings["bases"] = bases
        self.config.write_text(json.dumps(self.settings))

        def save(folder):
            ws = web.Workspace(self.home / folder, demo=False)
            key = ws.run("add", value=str(self.root))["key"]
            self.saved = ws.home / (key + ".sqlite")

        save("two-branches")
        result = self.review()
        self.assertEqual(result["base_revisions"], bases)
        live = result["live_topics"]
        self.assertEqual(live["status"], "compared")
        self.assertEqual(live["local_heads"], heads)
        self.assertEqual(live["previous"]["linked_subscribers"], 2)
        self.assertEqual(live["proposed"]["linked_subscribers"], 1)
        self.assertEqual({s["path"] for s in live["proposed"]["sites"] if s.get("linked")}, {SUB})
        # The staging area still contains the two committed changes.
        sub.write_text(prior)
        self.assertEqual(self.review()["live_topics"]["proposed"]["linked_subscribers"], 0)
        self.args.staged = True
        self.assertEqual(self.review()["live_topics"]["proposed"]["linked_subscribers"], 1)
        # A locally valid but unpublished second base cannot partially merge the first repository.
        self.config.write_text(json.dumps(dict(self.settings, bases=dict(bases, shipping=heads["shipping"]))))
        self.assertEqual(self.review()["live_topics"]["reason"], "different_base")
        self.assertEqual(len(self.reads), 1)
        self.config.write_text(json.dumps(self.settings))
        change_review.git_bytes(sub.parent, "checkout", "--orphan", "other")
        commit(sub.parent, 1700001251)
        change_review.git_bytes(sub.parent, "branch", "-M", "ship-change")
        save("diverged-pair")
        self.assertEqual(self.review()["live_topics"]["reason"], "diverged_checkout")
        self.assertEqual(self.reads, [])

    def test_multi_checkout_pin_configuration_is_all_or_nothing(self):
        self.setup_review(2)
        bases = {name: self.case.revisions[name] for name in ("orders", "shipping")}
        for invalid in (
            None,
            [],
            {},
            {"orders": bases["orders"]},
            self.case.revisions,
            dict(bases, orders="main"),
            dict(bases, shipping="3" * 12),
            dict(bases, shipping=7),
        ):
            self.config.write_text(json.dumps(dict(self.settings, bases=invalid)))
            with self.assertRaisesRegex(ValueError, "settings"):
                self.review()
        self.config.write_text(json.dumps(dict(self.settings, bases=bases)))
        self.args.base = bases["orders"]
        with self.assertRaisesRegex(ValueError, "either --base"):
            self.review()
        self.args.base = None
        self.settings["checkouts"].pop("shipping")
        self.config.write_text(json.dumps(dict(self.settings, bases=dict(orders=bases["orders"]))))
        with self.assertRaisesRegex(ValueError, "every active checkout"):
            self.review()

    def test_staged_and_untracked_replacements(self):
        self.setup_review(2, "small")
        original = self.root / SUB
        other = original.with_name("private.py")
        other.write_text(original.read_text().replace("order.cancelled", "local.private-name"))
        original.unlink()
        working = self.review()["live_topics"]
        self.assertEqual(working["previous"]["linked_subscribers"], 1)
        self.assertEqual(working["proposed"]["linked_subscribers"], 1)
        self.assertNotIn("warehouse", repr(working))
        self.assertEqual(working["deleted"], [SUB])
        self.assertIn("shipping/private.py", repr(working["proposed"]))
        change_review.git_bytes(self.root / "orders", "add", "--", "api.py")
        self.file.write_text(self.original)
        self.args.staged = True
        staged = self.review()["live_topics"]
        self.assertEqual(staged["proposed"]["linked_subscribers"], 0)
        self.assertNotIn("shipping/private.py", repr(staged))
        self.assertEqual(staged["deleted"], [])

    def test_unchanged_publication_can_sync_between_reads(self):
        self.setup_review()
        data = self.review(sync_between=True)["live_topics"]
        first, second = self.snapshots
        self.assertEqual({k for k in first if first[k] != second[k]}, {"synced", "valid_until"})
        self.assertEqual(data["status"], "compared", data.get("reason"))
        self.assertEqual(data["previous"]["linked_subscribers"], 2)
        for key in ("synced", "valid_until"):
            self.assertEqual(data[key], first[key])

    def test_stale_replica_or_changed_freshness_policy_cannot_replace_snapshot(self):
        self.setup_review()

        def shift(row, keys):
            for k in keys:
                row[k] = (datetime.fromisoformat(row[k]) - timedelta(microseconds=1)).isoformat()

        for fields in (("synced",), ("valid_until",), ("synced", "valid_until")):
            with self.subTest(fields=fields):
                data = self.review(change=lambda row: shift(row, fields))["live_topics"]
                self.assertEqual(data, {"status": "local_only", "reason": "snapshot_changed"})

    def test_changes_and_auth_expiry_discard_the_first_reply(self):
        self.setup_review()
        for change in (
            lambda d: d["repositories"]["shipping"].update(publication="0" * 64),
            lambda d: d["repositories"].pop("warehouse"),
            lambda d: d.update(valid_until=d["synced"]),
            lambda d: d.update(version=2),
            lambda d: d["sites"].pop(),
            lambda d: d["sites"][0].update(path="../hidden"),
            lambda d: self.file.write_text("def still_changed(): pass\n"),
        ):
            self.file.write_text(self.edited)
            self.assertEqual(self.review(change=change)["live_topics"]["status"], "local_only")
            self.assertEqual(len(self.reads), 2)
        self.assertEqual(self.review(redirect=True)["live_topics"]["status"], "local_only")
        self.assertEqual(len(self.reads), 1)
        with patch.object(self.app, "review_topics", False):
            self.assertEqual(self.review()["live_topics"]["status"], "local_only")

    def test_incomplete_git_delta_or_changed_token_withholds_shared_sites(self):
        self.setup_review()
        excluded = self.file.parent / "build" / "pending.py"
        excluded.parent.mkdir()
        excluded.write_text(self.edited)
        result = self.review()
        self.assertEqual(result["live_topics"]["reason"], "unsupported_selection")
        self.assertNotIn("pending.py", repr(result))
        self.assertFalse(self.reads)
        excluded.unlink()
        for mutate, reason in (
            (lambda _: excluded.write_text(self.edited), "selection_changed"),
            (lambda _: self.token.write_text(self.sign("small", SCOPE)), "access_changed"),
        ):
            if excluded.exists():
                excluded.unlink()
            result = self.review(change=mutate)
            self.assertEqual(result["live_topics"]["reason"], reason)
            self.assertEqual(len(self.reads), 2)

    def test_dynamic_and_unresolved_sites_cannot_replace_published_sites(self):
        self.setup_review()
        for name in ("get_private_name()", "os.getenv('CHANGE_TOPIC')"):
            self.file.write_text("def publish(value):\n    broker.publish(" + name + ", value)\n")
            result = self.review()
            self.assertEqual(result["live_topics"]["reason"], "unresolved_topic")
            self.assertEqual(len(self.reads), 1)

    def test_config_outside_workspace_and_parse_controls(self):
        self.setup_review()
        other = self.root / "settings"
        other.write_bytes(self.config.read_bytes())
        other.chmod(0o600)
        link = self.home / "settings"
        link.symlink_to(self.config)
        self.config.chmod(0o644)
        for path in (other, link, self.config, Path("not-absolute")):
            with self.assertRaisesRegex(ValueError, "owner-only"):
                live_topics.read_settings(path, self.root)
        self.config.chmod(0o600)
        self.file.write_text("def broken(")
        self.assertEqual(self.review()["live_topics"]["reason"], "parse_error")
        self.file.write_text(self.edited)
        (self.file.parent / "other.py").write_text(self.edited)
        self.assertEqual(self.review()["live_topics"]["reason"], "ambiguous_publisher")
        change_review.git_bytes(self.root / "orders", "checkout", "-qb", "other")
        self.assertEqual(self.review()["live_topics"]["reason"], "checkout_moved")
