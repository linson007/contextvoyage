"""Transfer only synthetic directory and release records. No shared server or external repository."""

import hashlib
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from contextvoyage import enterprise, governance, graph, hub, org_providers, org_worker, transfer
from contextvoyage import organization as org
from scripts import organization_demo
from tests.test_governance import caller
from tests.test_hub import commit


class EnterpriseFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        organization_demo.create(self.home)
        self.source = org_providers.CheckoutRoot(self.home / "shop")
        self.state = self.home / "org.sqlite"
        self.file = self.home / "transfer.json"
        self.output = self.home / "restored"
        self.policy = self.home / "reviews.sqlite"
        self.names = ["orders", "shipping", "warehouse"]
        with org.store(self.state, create=True, write=True) as db:
            org.mutate(
                db, "configure", dict(name="Shop", administrators=[caller("lead")], enforce_access=True)
            )
            org.mutate(
                db, "teams", dict(teams=[dict(id=n, name=n.title(), members=[caller(n)]) for n in self.names])
            )
            org.mutate(
                db,
                "repositories",
                dict(
                    repositories=[
                        dict(name=n, primary=n, access=[n], provider="local", project=n) for n in self.names
                    ]
                    + [dict(name="old", provider="local", project="retired")]
                ),
            )
            org.mutate(
                db,
                "repositories",
                dict(
                    repositories=[
                        dict(name="orders", paths={"api.py": "shipping"}, contributors=["warehouse"])
                    ]
                ),
            )
            org.mutate(db, "remove_repository", {"name": "old"})
        indexed = org_worker.cycle(self.state, self.source)
        self.revisions = {r["name"]: r["revision"] for r in indexed}
        self.assertEqual(len(self.revisions), 3)
        self.plan = dict(
            version=1,
            change="orders",
            paths=["orders/api.py"],
            base="a" * 40,
            head=self.revisions["orders"],
            environment="",
            max_sync_age_seconds=600,
            repositories={
                n: dict(revision=rev, domain="shop", owner="team:" + n, reviewers=[caller(n)])
                for n, rev in self.revisions.items()
            },
        )

    def cli(self, *args, success=True):
        p = subprocess.run(
            [sys.executable, "-m", "contextvoyage", "enterprise", *args], capture_output=True, text=True
        )
        if success:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)
        self.assertEqual(p.returncode, 2)
        return p.stderr

    def load(self, **options):
        digest = transfer.export(self.state, self.file, **options)["sha256"]
        return transfer.read(self.file, digest)


class Transfer(EnterpriseFixture):
    def test_local_cli_preserves_restrictions_and_rebuilds(self):
        result = self.cli("export", "--organization", self.state, "--output", self.file)
        self.assertEqual(result["repositories"], 3)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        for marker in (
            str(self.home),
            "file://",
            "cancel_order",
            "token_file",
            "PRIVATE KEY",
            "hub_manifest",
        ):
            self.assertNotIn(marker, self.file.read_text())
        args = [self.file, "--sha256", result["sha256"], "--target", "local"]
        self.assertFalse(self.cli("restore", *args, "--output", self.output)["verified"])
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
        state = self.output / org.DEFAULT_FILENAME
        self.assertFalse(org.graph_path(state).exists())
        with org.store(state) as records:
            self.assertEqual(org.ceiling(records, caller("orders"), self.names), ["orders"])
            self.assertEqual(records.execute("SELECT DISTINCT phase FROM queue").fetchall(), [("queued",)])
            self.assertEqual(org.repositories(records)["orders"]["paths"], {"api.py": "shipping"})
        with (
            self.assertRaisesRegex(ValueError, "original repository name"),
            org.store(state, write=True) as records,
        ):
            org.mutate(
                records,
                "repositories",
                dict(repositories=[dict(name="renamed", provider="local", project="retired")]),
            )
        self.assertEqual(len(org_worker.cycle(state, self.source)), 3)
        self.assertTrue(self.cli("verify", *args, "--directory", self.output)["verified"])
        with org.store(state, write=True) as db:
            org.mutate(db, "assign", dict(primary=None, names=["orders"]))
        self.assertIn("differs", self.cli("verify", *args, "--directory", self.output, success=False))

    def test_refuse_tampering_and_overwrites(self):
        data = self.load()
        with self.assertRaises(FileExistsError):
            self.load()
        before = self.file.read_bytes()
        self.file.chmod(0o644)
        with self.assertRaises(PermissionError):
            transfer.read(self.file, hashlib.sha256(before).hexdigest())
        self.file.chmod(0o600)
        self.file.write_bytes(before + b" ")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            transfer.read(self.file, hashlib.sha256(before).hexdigest())
        self.output.mkdir()
        with self.assertRaises(FileExistsError):
            transfer.restore(data, self.output, "local")
        self.assertEqual(list(self.output.iterdir()), [])
        data["directory"]["repositories"][0]["access"] = ["unknown"]
        with self.assertRaises(ValueError):
            transfer.restore(data, self.home / "invalid", "hub")
        self.assertFalse((self.home / "invalid").exists())

    def test_detect_worker_or_revision_change(self):
        with org.store(self.state, write=True) as db:
            db.execute("UPDATE queue SET phase='running'")
        with self.assertRaisesRegex(ValueError, "indexing"):
            self.load()
        with org.store(self.state, write=True) as db:
            db.execute("UPDATE queue SET phase='indexed'")
        data = self.load()
        transfer.restore(data, self.output, "local")
        repo = self.source.root / "orders"
        (repo / "new.py").write_text("x=4")
        commit(repo, 1700000500)
        org_worker.cycle(self.output / org.DEFAULT_FILENAME, self.source)
        with self.assertRaisesRegex(ValueError, "revisions differ"):
            transfer.verify(data, self.output, "local")

    def test_sync_fails_closed(self):
        data = self.load()
        with patch.dict(
            os.environ, CONTEXTVOYAGE_STORE=str(self.home / "empty.sqlite"), CONTEXTVOYAGE_STORE_FILE=""
        ):
            with self.assertRaisesRegex(ValueError, "missing"):
                transfer.restore(data, self.output, "hub", sync=True)
        self.assertFalse(self.output.exists())
        with self.assertRaisesRegex(ValueError, "synchronized hub"):
            enterprise.ready([org.graph_path(self.state)], 100)

    def test_unfinished_refresh_and_paused_rebuild_do_not_appear_successful(self):
        with org.store(self.state, write=True) as db:
            org.mutate(db, "queue", dict(names=["orders"]))
        with self.assertRaisesRegex(ValueError, "unfinished"):
            self.load()
        self.assertFalse(self.file.exists())
        with org.store(self.state, write=True) as db:
            org.mutate(db, "repositories", dict(repositories=[dict(name="orders", enabled=False)]))
        data = self.load()
        with self.assertRaisesRegex(ValueError, "enabled, managed"):
            transfer.restore(data, self.output, "local")
        self.assertFalse(self.output.exists())
        self.assertFalse(transfer.restore(data, self.output, "hub")["verified"])
        with org.store(self.output / org.DEFAULT_FILENAME, write=True) as db:
            with self.assertRaisesRegex(ValueError, "external publisher"):
                org.mutate(db, "repositories", dict(repositories=[dict(name="orders", enabled=True)]))
            self.assertFalse(org.repositories(db)["orders"]["enabled"])
            self.assertFalse(db.execute("SELECT 1 FROM queue").fetchone())

    def test_reject_mismatched_directory(self):
        governance.register(self.policy, self.plan, organization=self.state)
        with governance.store(self.policy, write=True) as db:
            db.execute("UPDATE directory_requirements SET installation=?", ("0" * 32,))
        with self.assertRaisesRegex(ValueError, "another directory"):
            self.load(reviews=self.policy)
        self.assertFalse(self.file.exists())

    def test_configuration_file_permissions(self):
        secret = self.home / "url"
        secret.write_text("postgresql://localhost/synthetic\n")
        secret.chmod(0o600)
        with patch.dict(os.environ, CONTEXTVOYAGE_STORE="", CONTEXTVOYAGE_STORE_FILE=str(secret)):
            self.assertEqual(hub.configured_store(), "postgresql://localhost/synthetic")
            secret.write_text("store.sqlite")
            with self.assertRaisesRegex(ValueError, "PostgreSQL"):
                hub.configured_store()
            secret.chmod(0o644)
            with self.assertRaises(PermissionError):
                hub.configured_store()
            with patch.dict(os.environ, CONTEXTVOYAGE_STORE="store.sqlite"), self.assertRaises(ValueError):
                hub.configured_store()


@unittest.skipUnless(importlib.util.find_spec("cryptography"), "Install the identity extra")
class Hybrid(EnterpriseFixture):
    def test_private_proposal_against_scoped_publication(self):
        from contextvoyage import published_review

        local = self.home / "dev"
        for name in ("orders", "shipping"):
            shutil.copytree(self.source.root / name, local / name)
        private = self.home / "private"

        def cli(*args, ok=True):
            p = subprocess.run(
                [sys.executable, "-m", "contextvoyage", *args, "--home", private],
                capture_output=True,
                text=True,
                timeout=40,
            )
            self.assertEqual(p.returncode, 0 if ok else 2, p.stderr)
            return p.stdout if ok else p.stderr

        cli("init", local, "--yes", "--client", "none")
        publisher = local / "orders/api.py"
        publisher.write_text(publisher.read_text().replace("order.cancelled", "private.new_topic"))
        self.send(self.names)
        replica = self.home / "replica.sqlite"
        with closing(hub.Store(self.server)) as store:
            hub.sync(store, replica)
        governance.register(self.policy, self.plan)

        def download(names):
            def read(action, args):
                with governance.store(self.policy) as state, closing(sqlite3.connect(replica)) as db:
                    return governance.review(
                        state,
                        db,
                        names,
                        {"impact_summary"},
                        caller("reader"),
                        False,
                        action,
                        args,
                        evidence_origin="https://graph.example",
                    )

            registry = read("registry", {})
            return read(
                "published_evidence",
                dict(version=registry["version"], generation=registry["evidence_generation"]),
            )

        broad, narrow = download(self.names), download(self.names[:2])
        self.assertNotIn("private.new_topic", str(broad))
        self.assertNotIn("warehouse", str(narrow))
        evidence = self.home / "published.json"
        args = [
            "review",
            "--workspace",
            "dev",
            "--file",
            "orders/api.py",
            "--published-evidence",
            evidence,
            "--evidence-sha256",
        ]

        def review(export, *options):
            evidence.write_text(export["document"])
            return json.loads(cli(*args, export["sha256"], "--json", *options))

        result = review(broad)
        compare = result["published_comparison"]
        self.assertEqual(compare["status"], "matched_base")
        for snapshot in (result["snapshot_info"], result["impact"]["snapshot_info"]):
            self.assertEqual(snapshot["limitations"].count("offline_published_snapshot"), 1)
        self.assertEqual(compare["local_proposal"]["current_consumers"], 0)
        self.assertEqual([r["service"] for r in compare["published"]["groups"]], ["shipping", "warehouse"])
        self.assertIn("Offline snapshot", cli(*args, broad["sha256"]))
        extra = local / "orders/replacement.py"
        extra.write_text("def start(): pass\n")
        extended = review(broad, "--file", "orders/replacement.py")
        self.assertEqual(extended["published_comparison"]["status"], "matched_base")
        self.assertEqual(extended["summary"]["state"], "UNKNOWN")
        self.assertIn("published_scope_differs", extended["summary"]["gaps"])
        self.assertIn("published_scope_differs", extended["snapshot_info"]["limitations"])
        self.assertNotIn("replacement.py", str(extended["published_comparison"]["published"]))
        extra.unlink()
        limited = review(narrow)
        self.assertNotIn("warehouse", json.dumps(limited["published_comparison"]))
        self.assertEqual(len(limited["published_comparison"]["published"]["groups"]), 1)
        self.assertIn("checksum mismatch", cli(*args, "a" * 64, ok=False))
        self.assertIn("together", cli(*args[:-1], ok=False))
        self.assertIn("together", cli(*args, narrow["sha256"], "--mode", "before", ok=False))
        publisher.unlink()
        deletion = review(broad)["published_comparison"]
        self.assertEqual(deletion["local_proposal"]["deleted"], ["orders/api.py"])
        self.assertEqual(len(deletion["published"]["groups"]), 2)
        self.assertEqual(
            review(broad, "--staged")["published_comparison"]["local_proposal"]["current_consumers"], 1
        )
        publisher.write_text("def replacement(): pass\n")
        commit(local / "orders", 1700000600)
        drift = review(broad)
        self.assertIn("published_different_base", drift["summary"]["gaps"])
        self.assertEqual(drift["summary"]["state"], "UNKNOWN")
        bad = json.loads(broad["document"])

        def repack():
            body = json.dumps(bad)
            return dict(document=body, sha256=hashlib.sha256(body.encode()).hexdigest())

        for extra in (
            {"text": "unexpected"},
            {"version": True},
            {"captured": "2099-01-01T00:00:00Z"},
            {"expires": "2099-01-01T00:00:00Z"},
            {"paths": {"orders/..\\api.py": "e" * 64}},
            {"paths": {"ungranted/api.py": "e" * 64}},
        ):
            with self.subTest(field=next(iter(extra))):
                bad = dict(json.loads(broad["document"]), **extra)
                malformed = repack()
                evidence.write_text(malformed["document"])
                with self.assertRaises(ValueError):
                    published_review.read(evidence, malformed["sha256"])
        bad = json.loads(broad["document"])
        bad.update(
            synced="2020-01-01T00:00:00Z", captured="2020-01-01T00:01:00Z", expires="2020-01-01T00:02:00Z"
        )
        expired = review(repack())
        self.assertIsNone(expired["published_comparison"]["published"])
        self.assertIn("published_evidence_expired", expired["summary"]["gaps"])
        bad["groups"][0]["citations"][0]["path"] = "../other.py"
        invalid = repack()
        evidence.write_text(invalid["document"])
        with self.assertRaises(ValueError):
            published_review.read(evidence, invalid["sha256"])
        self.assertEqual(self.push.call_count, 3)

    def setUp(self):
        super().setUp()
        self.server = self.home / "store.sqlite"
        self.keys = {}
        entries = {}
        for n in self.names:
            path = self.home / (n + ".pem")
            self.keys[n] = dict(public_key=hub.keygen(path), repositories=[n])
            entries[n] = dict(id=n, file=str(path), provider="local", project=n)
        self.config = self.home / "publish.json"
        self.config.write_text(
            json.dumps(dict(providers={}, publish=dict(url="https://hub.example/v1/bundles", keys=entries)))
        )
        self.config.chmod(0o600)
        publisher = patch.object(hub, "push", side_effect=self.accept)
        self.push = publisher.start()
        self.addCleanup(publisher.stop)

    def accept(self, url, body):
        self.assertEqual(url, "https://hub.example/v1/bundles")
        header, contents, raw = hub.unseal({"keys": self.keys}, body)
        self.assertFalse(contents["source"])
        with closing(hub.Store(self.server)) as store:
            return dict(
                status=store.put(header, raw), repository=header["repository"], revision=header["revision"]
            )

    def send(self, names):
        return enterprise.publish(self.state, self.source.root, self.config, names)

    def test_require_approved_parent_and_indexed_head_before_sending(self):
        from contextvoyage import web

        web.save_checkout_source(self.state, self.source)
        other = self.home / "other"
        other.mkdir()
        with self.assertRaisesRegex(PermissionError, "approved checkout parent"):
            enterprise.publish(self.state, other, self.config, self.names)
        checkout = self.source.root / "warehouse"
        (checkout / "new.py").write_text("private_change=True")
        commit(checkout, 1700000500)
        with self.assertRaisesRegex(ValueError, "Index and check"):
            self.send(self.names)
        self.push.assert_not_called()

    def test_explicit_publication_and_hub_restore(self):
        data = self.load()
        with self.assertRaises(ValueError):
            self.send(["orders", "z-unregistered"])
        self.push.assert_not_called()
        (self.source.root / "orders/api.py").write_text("never_publish_this_edit")
        self.assertEqual(self.send(["orders"])["published"], {"orders": self.revisions["orders"]})
        self.assertEqual(self.push.call_count, 1)
        self.send(["shipping", "warehouse"])
        with patch.dict(os.environ, CONTEXTVOYAGE_STORE=str(self.server), CONTEXTVOYAGE_STORE_FILE=""):
            result = transfer.restore(data, self.output, "hub", sync=True)
        self.assertTrue(result["verified"])
        dbpath = self.output / transfer.GRAPH
        self.assertEqual(enterprise.ready([dbpath], 60), {"ready": True})
        with org.store(self.output / org.DEFAULT_FILENAME) as db, closing(sqlite3.connect(dbpath)) as replica:
            self.assertFalse(db.execute("SELECT 1 FROM queue").fetchone())
            self.assertFalse(any(row["managed"] for row in org.inventory(db, replica)["repositories"]))
            self.assertEqual(graph.run(replica, "dependency_map")["total"], 2)
            self.assertFalse(
                replica.execute("SELECT 1 FROM metadata WHERE key='organization_worker'").fetchone()
            )
            with replica:
                replica.execute(
                    "UPDATE metadata SET value='2000-01-01T00:00:00+00:00' WHERE key='hub_synced_at'"
                )
        with self.assertRaisesRegex(ValueError, "age"):
            enterprise.ready([dbpath], 60)
        self.assertEqual(enterprise.ready([dbpath], 0), {"ready": True})

    def test_signed_history_round_trip(self):
        self.send(self.names)
        replica = self.home / "signed.sqlite"
        with closing(hub.Store(self.server)) as store:
            hub.sync(store, replica)
            digests = store.manifest()
        for version in (1, 2):
            governance.register(self.policy, dict(self.plan, version=version), organization=self.state)
            with governance.store(self.policy, write=True) as records:
                for serial in (0, 1):
                    with closing(sqlite3.connect(replica)) as db:
                        governance.review(
                            records,
                            db,
                            self.names,
                            ["impact_summary"],
                            caller("orders"),
                            True,
                            "record",
                            dict(
                                repo="orders",
                                version=version,
                                serial=serial,
                                stage="verified",
                                evidence="CI evidence",
                                bundle=digests["orders"][2],
                            ),
                        )
        data = self.load(graph=replica, reviews=self.policy)
        with self.assertRaisesRegex(ValueError, "target hub"):
            transfer.restore(data, self.output, "local")
        with patch.dict(os.environ, CONTEXTVOYAGE_STORE=str(self.server), CONTEXTVOYAGE_STORE_FILE=""):
            result = transfer.restore(data, self.output, "hub", sync=True)
        self.assertEqual((result["plans"], result["decisions"], result["release"]), (2, 4, "hold"))
        with governance.store(self.output / transfer.REVIEWS) as db:
            self.assertEqual(len(governance.history(db, 1, "orders")), 2)
        data["graph"]["bundles"]["orders"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "identities changed"):
            transfer.verify(data, self.output, "hub")
        data["reviews"]["decisions"][0][2] = 99
        with self.assertRaisesRegex(ValueError, "Invalid review"):
            transfer.validate_reviews(data["reviews"], data["directory"]["installation"])
