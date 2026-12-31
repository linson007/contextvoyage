"""Local, disposable Git repositories and stubbed provider API responses only."""

import importlib.util
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from contextvoyage import context, graph, hub, org_providers, org_worker, web
from contextvoyage import organization as org
from tests.test_hub import commit


class Providers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "providers.json"

    def write(self, providers, **extra):
        self.config.write_text(json.dumps(dict(providers=providers, **extra)))
        self.config.chmod(0o600)

    def test_github_pages_teams_and_deduplication(self):
        token = self.root / "token"
        token.write_text("disposable")
        token.chmod(0o600)
        self.write({"shop": dict(kind="github", namespace="store", token_file=str(token))})
        batch = [{"full_name": "store/r" + str(i)} for i in range(100)]
        with patch.object(
            org_providers,
            "request",
            side_effect=[
                batch,
                [batch[0], dict(full_name="other/hidden"), dict(full_name="store/archive", archived=True)],
                [dict(slug="orders", name="Order management")],
            ],
        ) as requests:
            result = org_providers.discover(self.config, "shop", "repositories")
            self.assertEqual(len(result), 100)
            self.assertNotIn("disposable", json.dumps(result))
            self.assertEqual(requests.call_args[0][0], "api.github.com")
            self.assertEqual(requests.call_args[0][1], "/orgs/store/repos?per_page=100&page=2")
            self.assertEqual(
                org_providers.discover(self.config, "shop", "teams"),
                [dict(id="store/orders", name="Order management")],
            )
        url = org_providers.clone_url(org_providers.configuration(self.config), result[0])
        self.assertEqual(url, "https://github.com/store/r0.git")
        token.chmod(0o644)
        with self.assertRaises(PermissionError):
            org_providers.discover(self.config, "shop", "repositories")

    def test_gitlab_subgroups(self):
        self.write(dict(dev=dict(kind="gitlab", origin="https://git.example", namespace="org/shop")))
        with patch.object(
            org_providers,
            "request",
            side_effect=[
                [
                    dict(path_with_namespace="org/shop/ops/library"),
                    dict(path_with_namespace="org/shopping/vendor"),
                ],
                [dict(full_path="org/shop/ops", name="Operations")],
            ],
        ) as request:
            result = org_providers.discover(self.config, "dev", "repositories")
            self.assertIn("/groups/org%2Fshop/projects?", request.call_args[0][1])
            self.assertEqual(result, [dict(name="ops--library", project="ops/library", provider="dev")])
            self.assertEqual(org_providers.discover(self.config, "dev", "teams")[0]["id"], "org/shop/ops")
        self.assertEqual(
            org_providers.clone_url(org_providers.configuration(self.config), result[0]),
            "https://git.example/org/shop/ops/library.git",
        )

    def test_incomplete_provider_settings_and_discovery(self):
        for settings in (dict(token_file=None), dict(token_file=123)):
            self.write(dict(dev=dict(kind="github", namespace="org", **settings)))
            with self.assertRaises(ValueError):
                org_providers.configuration(self.config)
        self.write({}, publish=dict(url=None, keys={}))
        with self.assertRaises(ValueError):
            org_providers.configuration(self.config)
        for kind in ("github", "gitlab"):
            self.write(dict(dev=dict(kind=kind, namespace="org")))
            with patch.object(org_providers, "request", return_value=[{}]):
                for section in ("teams", "repositories"):
                    with self.assertRaises(ValueError):
                        org_providers.discover(self.config, "dev", section)

    def test_invalid_providers(self):
        for origin in ("http://localhost", "https://user@git.example", "https://example.com/some-path"):
            self.write(dict(dev=dict(kind="github", namespace="org", origin=origin)))
            with self.assertRaises(ValueError):
                org_providers.configuration(self.config)
        for url in ("file:///test", "git://test/a", "https://user:pass@test/a", "https://test/a?secret"):
            self.write(dict(dev=dict(kind="catalog", repositories=dict(one=url))))
            config = org_providers.configuration(self.config)
            with self.assertRaises(ValueError):
                org_providers.clone_url(config, dict(provider="dev", project="one"))
        self.config.chmod(0o644)
        with self.assertRaises(PermissionError):
            org_providers.configuration(self.config)


class Worker(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "providers.json"
        self.state = self.root / "registry.sqlite"
        self.graph = org.graph_path(self.state)
        web.sample(self.root)
        projects = {}
        for name in ("shipping", "orders", "warehouse"):
            commit(self.root / name, 1700000000)
            projects[name] = (self.root / name).as_uri()
        self.config.write_text(
            json.dumps(
                dict(
                    providers={
                        "store": dict(kind="catalog", repositories=projects, teams={"shop/ops": "Operations"})
                    }
                )
            )
        )
        self.config.chmod(0o600)
        with org.store(self.state, create=True, write=True) as db:
            org.mutate(db, "configure", dict(name="Shop", interval=60))
            for key in ("teams", "repositories"):
                org.mutate(db, key, {key: org_providers.discover(self.config, "store", key)})

    def cycle(self, **options):
        return org_worker.cycle(self.state, self.config, allow_local=True, **options)

    def queue(self, *names):
        with org.store(self.state, write=True) as db:
            org.mutate(db, "queue", dict(names=list(names)))

    def snapshot(self):
        with closing(sqlite3.connect(self.graph)) as db:
            return graph.run(db, "dependency_map")

    def test_registry_relinks_idle_worker_and_rejects_symlinks(self):
        self.cycle()
        registry = self.root / "contextvoyage.services.json"
        registry.write_text(json.dumps({"services": [], "defaults": {"kafka_cluster": "shop"}}))
        self.assertEqual(self.cycle(), [])
        self.assertIn("topic:shop/order.cancelled", {r["contract"] for r in self.snapshot()["items"]})
        registry.unlink()
        self.assertEqual(self.cycle(), [])
        self.assertIn("topic:order.cancelled", {r["contract"] for r in self.snapshot()["items"]})
        registry.symlink_to(self.config)
        with self.assertRaises(PermissionError):
            org.registry(self.state)

    def test_team_overlay_only_applies_to_selected_workspace(self):
        key = "a" * 24
        workspace = web.Workspace(self.root / "home", overlay=self.state, overlay_key=key)
        workspace.index(key, self.root / "orders")
        workspace.catalog.write_text(json.dumps({key: str(self.root / "orders")}))
        summary = workspace.run("summary", key=key)
        self.assertEqual(summary["organization_name"], "Shop")
        self.assertIn(("team:shop/ops", "Operations"), summary["team_options"])
        self.assertFalse(summary["directory"])
        self.assertNotIn("organization_name", workspace.run("summary"))

    def test_enable_code_search_reindexes_the_same_revisions(self):
        first = {job["name"]: job["revision"] for job in self.cycle()}
        workspace = web.Workspace(
            self.root / "dashboard", demo=False, shared=self.graph.resolve(), directory=self.state
        )
        summary = workspace.run("summary", key="shared", args={"search": True})
        self.assertFalse(summary["status"]["native"]["source_search"])
        self.assertEqual(workspace.run("enable_code_search", key="shared"), {"queued": 3})
        self.assertEqual(workspace.run("enable_code_search", key="shared"), {"queued": 0})
        self.assertEqual(self.snapshot()["total"], 2)
        pending = workspace.run("summary", key="shared", args={"search": True})
        self.assertFalse(pending["local_worker_search"]["has_source"])
        (self.root / "orders" / "api.py").write_text("# unpublished_checkout_edit\n")
        self.assertEqual({job["name"]: job["revision"] for job in self.cycle()}, first)
        self.assertEqual(org_worker.local_graph(self.state), self.graph)
        result = workspace.run("find_in_files", "shared", args={"query": "cancel_order"})
        self.assertEqual(
            [row["path"] for row in result["files"]], ["orders/api.py", "orders/tests/test_cancel.py"]
        )
        self.assertEqual(
            workspace.run("find_in_files", "shared", args={"query": "unpublished_checkout_edit"})["files"], []
        )
        with closing(sqlite3.connect(self.graph)) as db:
            self.assertTrue(context.active(db))
            self.assertEqual(
                graph.run(db, "index_status")["revisions"], {name + "/": rev for name, rev in first.items()}
            )
        replica = self.root / "replica.sqlite"
        hub.prepare(replica)
        workspace.shared = replica
        with self.assertRaisesRegex(ValueError, "private local worker graph"):
            workspace.run("enable_code_search", "shared")

    def test_checkout_with_only_ownership_metadata(self):
        self.cycle()
        repo = self.root / "shipping"
        (repo / "listener.py").rename(repo / "listener.swift")
        commit(repo, 1700000100)
        self.queue("shipping")
        (job,) = self.cycle()
        self.assertEqual(job["analysis"]["status"], "unknown")
        with org.store(self.state) as records, closing(sqlite3.connect(self.graph)) as db:
            info = org.inventory(records, db)
            self.assertEqual(info["counts"]["unknown"], 1)
            org.bind(db, records)
            result = graph.run(db, "review_change", paths=["orders/api.py"])
            self.assertIn("repository_health_unknown", result["gaps"])
            self.assertEqual(
                result["repository_coverage"]["issues"][0]["analysis"]["coverage"], "metadata_only"
            )
            self.assertTrue(result["consumer_comparison"]["partial"])
        (repo / "listener.swift").rename(repo / "listener.py")
        commit(repo, 1700000200)
        self.queue("shipping")
        self.cycle()
        self.assertEqual(self.snapshot()["total"], 2)

    def test_h1_revision_health_repair_and_missing_facts(self):
        self.cycle()
        listener = self.root / "shipping/listener.py"
        original = listener.read_text()
        listener.write_text("def broken(:\n")
        broken = commit(self.root / "shipping", 1700000100)
        self.queue("shipping")
        (job,) = self.cycle()
        self.assertEqual(job["phase"], "indexed")
        self.assertEqual(job["analysis"]["parse_errors"], 1)
        self.assertEqual(job["analysis"]["revision"], broken)
        with org.store(self.state) as records, closing(sqlite3.connect(self.graph)) as db:
            info = org.inventory(records, db)
            self.assertEqual(info["counts"]["indexed"], 3)
            self.assertEqual(info["counts"]["degraded"], 1)
            self.assertEqual(info["counts"]["unknown"], 0)
            self.assertEqual(info["counts"]["failed"], 0)
            shipping = next(r for r in info["repositories"] if r["name"] == "shipping")
            self.assertEqual(shipping["analysis"]["status"], "degraded")
            self.assertEqual(shipping["analysis"]["revision"], broken)
            self.assertEqual(shipping["analysis"]["examples"][0]["path"], "shipping/listener.py")
            org.bind(db, records)
            mapping = graph.run(db, "dependency_map")
            self.assertEqual(mapping["total"], 1)
            self.assertEqual(mapping["counts"]["coverage"]["degraded"], 1)
            self.assertEqual(mapping["counts"]["coverage"]["issues"][0]["name"], "shipping")
            report = graph.run(db, "review_change", paths=["orders/api.py"])
            self.assertEqual(report["repository_coverage"]["degraded"], 1)
            db.execute("DELETE FROM files WHERE path LIKE 'shipping/%'")
            next_info = org.inventory(records, db)
            row = next(r for r in next_info["repositories"] if r["name"] == "shipping")
            self.assertEqual(row["analysis"]["origin"], "worker")
            db.execute("UPDATE revisions SET head=? WHERE prefix='shipping/'", ("a" * 40,))
            next_info = org.inventory(records, db)
            row = next(r for r in next_info["repositories"] if r["name"] == "shipping")
            self.assertEqual(row["analysis"]["status"], "unknown")
            self.assertIsNone(row["analysis"]["parse_errors"])
            self.assertEqual(next_info["counts"]["unknown"], 1)
            self.assertEqual(next_info["counts"]["degraded"], 0)
            db.rollback()
        listener.write_text(original)
        repaired = commit(self.root / "shipping", 1700000200)
        self.queue("shipping")
        self.cycle()
        with org.store(self.state) as records, closing(sqlite3.connect(self.graph)) as db:
            info = org.inventory(records, db)
            self.assertEqual(info["counts"]["degraded"], 0)
            self.assertEqual(info["counts"]["indexed"], 3)
            row = next(r for r in info["repositories"] if r["name"] == "shipping")
            self.assertEqual(row["analysis"]["revision"], repaired)
            self.assertEqual(row["analysis"]["status"], "ok")
            self.assertEqual(self.snapshot()["total"], 2)

    def test_first_index_incremental_schedule_and_recovery(self):
        with patch.object(hub, "sync", wraps=hub.sync) as sync:
            jobs = self.cycle(parallel=2)
            self.assertEqual(sync.call_count, 1)
        self.assertEqual([j["phase"] for j in jobs], ["indexed"] * 3)
        self.assertEqual(self.snapshot()["total"], 2)
        self.assertEqual(self.cycle(), [])
        with org.store(self.state, write=True) as db:
            db.execute("UPDATE queue SET finished=0 WHERE name='shipping'")
        (self.root / "shipping/listener.py").write_text("def unused(): pass\n")
        commit(self.root / "shipping", 1700000100)
        jobs = self.cycle()
        self.assertEqual([j["name"] for j in jobs], ["shipping"])
        self.assertEqual(self.snapshot()["total"], 1)
        with org.store(self.state, write=True) as db:
            db.execute("UPDATE queue SET phase='running' WHERE name='warehouse'")
        self.assertEqual([j["name"] for j in self.cycle()], ["warehouse"])
        with org.store(self.state) as db, closing(sqlite3.connect(self.graph)) as graph_db:
            self.assertIn("recovered", [r["action"] for r in org.audit(db)])
            self.assertEqual(org.inventory(db, graph_db)["counts"]["indexed"], 3)

    def test_links_resolve_when_a_provider_arrives_in_a_later_batch(self):
        original_claim = org_worker.claim
        with org.store(self.state, write=True) as records:
            records.execute("UPDATE queue SET due = 1 WHERE name != 'orders'")

        def two_at_a_time(state, limit, now, cutoff):
            return original_claim(state, 2, now, cutoff)

        with patch.object(org_worker, "claim", side_effect=two_at_a_time) as claim:
            self.assertEqual([r["phase"] for r in self.cycle()], ["indexed"] * 3)
            self.assertEqual(claim.call_count, 3)
        self.assertEqual(self.snapshot()["total"], 2)
        self.assertEqual(self.cycle(), [])

    def test_checkout_root_only_indexes_an_explicit_selection(self):
        (self.root / "alias").symlink_to(self.root / "orders", target_is_directory=True)
        provider = org_providers.CheckoutRoot(self.root.resolve())
        projects = org_providers.discover(provider, "local", "repositories")
        self.assertEqual([proj["name"] for proj in projects], ["orders", "shipping", "warehouse"])
        self.assertFalse(org_providers.discover(provider, "local", "teams"))
        self.assertNotIn(str(self.root), json.dumps(projects))
        with self.assertRaisesRegex(ValueError, "parent"):
            org_providers.configuration(org_providers.CheckoutRoot(self.root / "orders"))
        second = self.root / "local.sqlite"
        with org.store(second, write=True, create=True) as db:
            org.mutate(db, "configure", dict(name="Pilot"))
            org.mutate(db, "teams", dict(teams=[dict(id="ops", name="Operations")]))
            org.mutate(db, "repositories", dict(repositories=[dict(p, primary="ops") for p in projects[:2]]))
        result = org_worker.cycle(second, provider)
        self.assertEqual([r["name"] for r in result], ["orders", "shipping"])
        self.assertEqual([r["phase"] for r in result], ["indexed", "indexed"])
        with closing(sqlite3.connect(org.graph_path(second))) as db:
            report = graph.run(db, "dependency_map")
            self.assertEqual(report["total"], 1)
            self.assertNotIn("warehouse", json.dumps(report))

    def test_previous_facts_survive_failures_retries_and_cancel(self):
        self.cycle()
        self.queue("warehouse", "orders")
        with org.store(self.state, write=True) as db:
            org.mutate(db, "cancel", dict(names=["orders"]))
        (self.root / "warehouse").rename(self.root / "gone")
        for expected in ("retry", "retry", "failed"):
            with org.store(self.state, write=True) as db:
                db.execute("UPDATE queue SET due=0 WHERE name='warehouse'")
            result = self.cycle()
            self.assertEqual([row["phase"] for row in result], [expected])
            self.assertNotIn(str(self.root), json.dumps(result))
            self.assertEqual(self.snapshot()["total"], 2)
        self.assertEqual(self.cycle(), [])
        (self.root / "gone").rename(self.root / "warehouse")
        self.queue("warehouse")
        self.assertEqual(self.cycle()[0]["phase"], "indexed")

    def test_worker_lock_and_read_only_graph(self):
        with (
            org_worker.exclusive(org_worker.cache(self.state) / "coordinator.lock"),
            self.assertRaisesRegex(ValueError, "coordinator"),
        ):
            self.cycle()
        hub.prepare(self.graph)
        with self.assertRaisesRegex(ValueError, "dedicated"):
            self.cycle()

    def test_recreated_directory_does_not_adopt_old_jobs_or_graph(self):
        self.cycle()
        previous = org_worker.cache(self.state)
        self.state.rename(self.root / "previous.sqlite")
        with org.store(self.state, create=True, write=True) as db:
            org.mutate(db, "configure", dict(name="New"))
        self.assertNotEqual(previous, org_worker.cache(self.state))
        with self.assertRaisesRegex(ValueError, "dedicated"):
            self.cycle()
        with closing(sqlite3.connect(self.graph)) as db, self.assertRaisesRegex(ValueError, "another"):
            org.attach(db, self.state)

    def test_wait_for_sync_before_reporting_current_publication(self):
        self.cycle()
        with org.store(self.state, write=True) as db, closing(sqlite3.connect(self.graph)) as graph_db:
            org.mutate(db, "configure", dict(name="Shop", interval=0))
            self.assertEqual(db.execute("SELECT count(due) FROM queue").fetchone()[0], 0)
            db.execute("UPDATE queue SET phase='published', revision=? WHERE name='orders'", ("a" * 40,))
            inventory = org.inventory(db, graph_db)
            row = next(r for r in inventory["repositories"] if r["name"] == "orders")
            self.assertEqual(row["status"], "pending")
            self.assertEqual(row["target"], "a" * 40)
            self.assertNotEqual(row["revision"], row["target"])
            self.assertEqual(1, inventory["counts"]["stale"])
            db.execute("UPDATE queue SET revision=? WHERE name='orders'", (row["revision"],))
            self.assertFalse(org.inventory(db, graph_db)["counts"]["stale"])
            db.execute("UPDATE queue SET success=1 WHERE name='orders'")
            self.assertEqual(1, org.inventory(db, graph_db)["counts"]["stale"])

    @unittest.skipUnless(importlib.util.find_spec("cryptography"), "Install the identity extra")
    def test_signed_delivery(self):
        key = self.root / "shop.pem"
        public = hub.keygen(key)
        data = json.loads(self.config.read_text())
        data["publish"] = dict(
            url="https://hub.example/v1/bundles",
            keys={
                name: dict(id="shop", file=str(key), provider="store", project=name)
                for name in ("orders", "shipping", "warehouse")
            },
        )
        self.config.write_text(json.dumps(data))
        target = self.root / "hub.sqlite"
        with org.store(self.state, write=True) as db:
            org.mutate(db, "teams", dict(teams=[dict(id="shop/orders", name="Orders")]))
            org.mutate(db, "assign", dict(primary="shop/orders", names=["orders"]))
            org.mutate(db, "assign", dict(primary="shop/ops", names=["shipping", "warehouse"]))

        def accept(url, body):
            self.assertEqual(url, "https://hub.example/v1/bundles")
            header, rows, payload = hub.unseal(
                dict(keys={"shop": dict(public_key=public, repositories=["*"])}), body
            )
            self.assertFalse(rows["source"])
            with closing(hub.Store(target)) as store:
                status = store.put(header, payload)
            return dict(status=status, repository=header["repository"], revision=header["revision"])

        with patch.object(hub, "push", side_effect=accept):
            self.assertEqual([r["phase"] for r in self.cycle()], ["published"] * 3)
        self.assertFalse(self.graph.exists())
        with org.store(self.state) as records:
            self.assertEqual({r["status"] for r in org.inventory(records)["repositories"]}, {"pending"})
            replica = self.root / "signed.sqlite"
            with closing(hub.Store(target)) as store:
                report = hub.sync(store, replica)
                self.assertEqual(set(report["applied"]), {"orders", "shipping", "warehouse"})
            with closing(sqlite3.connect(replica)) as db:
                org.bind(db, records)
                rows = org.inventory(records, db)["repositories"]
                self.assertEqual({r["status"] for r in rows}, {"indexed"})
                self.assertTrue(all(r["job"]["revision"] == r["revision"] for r in rows))
                self.assertEqual(graph.run(db, "dependency_map")["total"], 2)
                links = graph.run(db, "dependency_map", level="team", focus="team:shop/ops")
                self.assertEqual(links["total"], 2)
                self.assertEqual({r["source"] for r in links["items"]}, {"team:shop/ops"})
                self.assertEqual({r["target"] for r in links["items"]}, {"team:shop/orders"})
                self.assertEqual(
                    {owner for r in links["items"] for owner in r["consumer"]["owners"]},
                    {"team:shop/shipping", "team:shop/warehouse"},
                )
