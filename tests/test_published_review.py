"""Exercise scoped evidence using a large release registry and real graph pagination."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from contextvoyage import engine, governance, published_review
from tests.test_governance import ORIGIN, caller


class ReleaseEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.db = home / "replica.sqlite"
        self.plans = home / "registry.sqlite"
        self.download = home / "evidence.json"
        root = home / "shop"
        owners = {}
        manifest = {}
        for i in range(204):
            name = f"team{i:03}" if i else "desk"
            folder = root / name
            folder.mkdir(parents=True)
            revision = f"{i + 1:040x}"
            owners[name] = dict(revision=revision, owner=name, domain="shop", reviewers=[caller(name)])
            manifest[name] = [i + 1, revision, hashlib.sha256(name.encode()).hexdigest()]
            if not i:
                (folder / "api.py").write_text('def emit(x): broker.publish("cart.closed", x)\n')
            else:
                for j in range(8 if i == 1 else 1):
                    (folder / f"handler{j}.py").write_text(
                        '@broker.subscriber("cart.closed")\ndef save(x): pass\n'
                    )
        (root / "team003" / "unparsed.py").write_text("def wrong(")
        with closing(sqlite3.connect(self.db)) as db, db:
            engine.index(db, root)
            db.executemany(
                "INSERT INTO revisions VALUES(?,?)", [(k + "/", v[1]) for k, v in manifest.items()]
            )
            db.executemany(
                "INSERT OR REPLACE INTO metadata VALUES(?,?)",
                dict(
                    hub_manifest=json.dumps(manifest),
                    hub_environment="demo",
                    mode="hub",
                    hub_synced_at=governance.stamp(),
                    hub_sequence="204",
                ).items(),
            )
        self.names = list(owners)
        self.plan = dict(
            version=1,
            change="desk",
            base="a" * 40,
            head=owners["desk"]["revision"],
            environment="demo",
            max_sync_age_seconds=600,
            paths=["desk/api.py"],
            repositories=owners,
        )
        governance.register(self.plans, self.plan)

    def call(self, allowed, action="registry", params=None, tools=("impact_summary",)):
        with governance.store(self.plans) as registry, closing(sqlite3.connect(self.db)) as db:
            return governance.review(
                registry,
                db,
                allowed,
                tools,
                caller("reader"),
                False,
                action,
                params or {},
                evidence_origin=ORIGIN,
            )

    def pin(self, names):
        row = self.call(names)
        return dict(version=row["version"], generation=row["evidence_generation"])

    def download_for(self, names):
        result = self.call(names, "published_evidence", self.pin(names))
        self.download.write_text(result["document"])
        return published_review.read(self.download, result["sha256"])

    def test_pagination_sampling_errors_and_scope(self):
        broad = self.download_for(self.names)
        self.assertEqual(len(broad["groups"]), 200)
        self.assertTrue(
            {"more_services", "sampled_citations", "parse_errors"} <= set(broad["gaps"]), broad["gaps"]
        )
        self.assertNotIn("cart.closed", str(broad))
        pair = self.download_for(["desk", "team001"])
        self.assertEqual(len(pair["groups"]), 1)
        self.assertIn("sampled_citations", pair["gaps"])
        self.assertNotIn("team002", str(pair))
        self.assertFalse({"more_services", "parse_errors", "other_parse_errors"} & set(pair["gaps"]))
        single = self.download_for(["desk", "team002"])
        self.assertEqual(single["groups"][0]["citations"][0]["path"], "team002/handler0.py")
        self.assertNotIn("sampled_citations", single["gaps"])
        self.assertLessEqual(
            datetime.fromisoformat(single["expires"]) - datetime.fromisoformat(single["synced"]),
            timedelta(seconds=600),
        )
        own = self.download_for(["desk"])
        self.assertEqual(own["groups"], [])
        self.assertEqual(list(own["repositories"]), ["desk"])

    def test_policy_generation_and_tool_changes_between_registry_and_download(self):
        pin = self.pin(["desk", "team001"])
        with self.assertRaises(PermissionError):
            self.call(["desk", "team001"], "published_evidence", pin, tools=["list_files"])
        with self.assertRaises(ValueError):
            self.call(["desk", "team002"], "published_evidence", pin)
        governance.register(self.plans, dict(self.plan, version=2))
        with self.assertRaises(ValueError):
            self.call(["desk", "team001"], "published_evidence", pin)
        refreshed = self.download_for(["desk", "team001"])
        self.assertEqual(refreshed["version"], 2)
        current = datetime.now(timezone.utc)
        self.assertTrue(published_review.validate(refreshed, current))
        self.assertFalse(published_review.validate(refreshed, datetime.fromisoformat(refreshed["expires"])))

    def test_offline_reconciliation_keeps_path_scope_distinct_from_git_base(self):
        snapshot = self.download_for(["desk", "team001"])
        checksum = hashlib.sha256(self.download.read_bytes()).hexdigest()
        revision = snapshot["repositories"]["desk"]["revision"]
        digest = snapshot["paths"]["desk/api.py"]
        with closing(sqlite3.connect(":memory:")) as local:
            local.execute("CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT)")
            local.execute(
                "INSERT INTO metadata VALUES('worktrees', ?)", (json.dumps({"desk": {"active": "desk"}}),)
            )

            def run(paths, *, head=revision, original=digest):
                result = dict(
                    paths=paths,
                    mode="working",
                    base_revisions={"desk": head},
                    deleted_paths=[],
                    added_paths=paths[1:],
                    gaps=[],
                    snapshot_info={"limitations": []},
                    impact={"snapshot_info": {"limitations": []}},
                    consumer_comparison={"current_count": 0, "incomplete_sides": []},
                )
                published_review.attach(
                    result, local, {"desk/api.py": (original, None)}, self.download, checksum
                )
                return result["published_comparison"], result["gaps"]

            narrow, gaps = run(["desk/api.py"])
            self.assertEqual(narrow["status"], "matched_base")
            self.assertEqual(gaps, ["published_evidence_partial"])
            broader, gaps = run(["desk/api.py", "desk/replacement.py"])
            self.assertEqual(broader["status"], "matched_base")
            self.assertIn("published_scope_differs", gaps)
            self.assertEqual(broader["local_proposal"]["additional_paths"], ["desk/replacement.py"])
            self.assertNotIn("replacement.py", str(broader["published"]))
            report = "\n".join(published_review.markdown(broader))
            self.assertIn("desk/replacement.py", report)
            self.assertIn("desk/api.py", report)
            self.assertIn("sampled_citations", report)
            for paths, options, expected in [
                (["desk/other.py"], {}, "unmapped"),
                (["desk/api.py"], {"head": "a" * 40}, "different_base"),
                (["desk/api.py"], {"original": "b" * 64}, "different_files"),
            ]:
                result, gaps = run(paths, **options)
                self.assertEqual(result["status"], expected)
                self.assertIn("published_" + expected, gaps)
                self.assertIn("cannot be matched", "\n".join(published_review.markdown(result)))
            local.execute("DELETE FROM metadata")
            self.assertEqual(run(["desk/api.py"])[0]["status"], "unmapped")

    def test_document_must_be_bounded_and_have_unique_keys(self):
        data = self.download_for(["desk"])
        link = self.download.with_name("copy")
        link.symlink_to(self.download)
        with self.assertRaisesRegex(ValueError, "regular"):
            published_review.read(link, hashlib.sha256(self.download.read_bytes()).hexdigest())
        for body in (
            b" " * (published_review.MAX_BYTES + 1),
            b'{"format": "old", ' + json.dumps(data).encode()[1:],
            b"{}",
            b"\xff",
        ):
            self.download.write_bytes(body)
            with self.assertRaises(ValueError):
                published_review.read(self.download, hashlib.sha256(body).hexdigest())
