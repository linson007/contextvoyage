"""Check portable deployment manifests and the private bootstrap without using any live services."""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy import compose_runtime
from scripts import compose_setup

ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "deploy/helm/contextvoyage"
IDENTITY = all(importlib.util.find_spec(name) for name in ("jwt", "cryptography"))


class Deployment(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.root = self.home / "settings"

    def test_configuration_stays_out_of_git_and_does_not_replace_files(self):
        self.root.mkdir()
        args = argparse.Namespace(directory=self.root, command="pilot")
        with self.assertRaisesRegex(ValueError, "new configuration"):
            compose_setup.setup(args)
        (self.home / ".git").mkdir()
        args.directory = self.home / "new"
        with self.assertRaisesRegex(ValueError, "source control"):
            compose_setup.setup(args)
        self.assertFalse(args.directory.exists())

    def test_existing_only_cannot_bootstrap_on_a_replacement_volume(self):
        with (
            patch.object(compose_runtime, "STATE", self.home),
            patch.object(compose_runtime, "document", return_value={"audience": "https://host.example/mcp"}),
            patch.dict(os.environ, EXISTING_ONLY="true"),
            self.assertRaises(FileNotFoundError),
        ):
            compose_runtime.gateway()
        self.assertEqual(list(self.home.iterdir()), [])

    def test_evidence_requires_explicit_opt_in_and_registered_plan(self):
        with (
            patch.dict(os.environ, EXISTING_ONLY="true", REVIEW_PORTAL="false", REVIEW_EVIDENCE="true"),
            patch.object(compose_runtime, "STATE", self.home),
            patch.object(compose_runtime, "SETTINGS", self.root),
            patch.object(
                compose_runtime,
                "document",
                return_value={"audience": "https://host.example/mcp", "issuer": "https://id.example"},
            ),
            patch.object(compose_runtime.organization, "store"),
            patch.object(compose_runtime.organization, "settings", return_value=(None, True)),
            patch.object(compose_runtime.governance, "store") as plans,
            patch.object(compose_runtime.governance, "current") as current,
            patch.object(compose_runtime, "launch") as launch,
        ):
            with self.assertRaisesRegex(ValueError, "REVIEW_PORTAL"):
                compose_runtime.gateway()
            os.environ.update(REVIEW_EVIDENCE="false", REVIEW_TOPICS="true")
            with self.assertRaisesRegex(ValueError, "REVIEW_PORTAL"):
                compose_runtime.gateway()
            os.environ.update(REVIEW_PORTAL="true", REVIEW_TOPICS="false")
            compose_runtime.gateway()
            self.assertIn("--review-state", launch.call_args.args)
            self.assertNotIn("--review-evidence", launch.call_args.args)
            self.assertNotIn("--review-topics", launch.call_args.args)
            os.environ.update(REVIEW_TOPICS="true")
            compose_runtime.gateway()
            self.assertIn("--review-topics", launch.call_args.args)
            self.assertNotIn("--review-evidence", launch.call_args.args)
            os.environ.update(REVIEW_EVIDENCE="true")
            compose_runtime.gateway()
            plans.assert_called_with(self.home / "reviews.sqlite")
            self.assertIn("--review-evidence", launch.call_args.args)
            launch.reset_mock()
            current.side_effect = ValueError("No registered plan")
            with self.assertRaisesRegex(ValueError, "No registered plan"):
                compose_runtime.gateway()
            launch.assert_not_called()

    @unittest.skipUnless(IDENTITY, "Install the identity extra")
    def test_pilot_and_server_use_separate_private_keys_and_public_grants(self):
        with patch.dict(os.environ, CONTEXTVOYAGE_QUERY_PORT="39997"):
            compose_setup.setup(argparse.Namespace(directory=self.root, command="pilot"))
            server = self.root / "server"
            self.assertEqual(server.stat().st_mode & 0o777, 0o700)
            self.assertFalse(any(p.stat().st_mode & 0o077 for p in self.root.rglob("*")))
            self.assertFalse((server / "token").exists() or (server / "pilot.pem").exists())
            self.assertNotEqual((server / "admin").read_bytes(), (server / "app").read_bytes())
            previous = (self.root / "token").read_bytes()
            compose_setup.renew(self.root)
            self.assertNotEqual(previous, (self.root / "token").read_bytes())
            issuer = json.loads((server / "issuer.json").read_text())
            self.assertEqual(issuer["audience"], "https://127.0.0.1:39997/mcp")
            import jwt

            key = jwt.PyJWK.from_dict(issuer["jwks"]["keys"][0])

            def scopes(token):
                claims = jwt.decode(
                    token, key, algorithms=["RS256"], audience=issuer["audience"], issuer=issuer["issuer"]
                )
                return set(claims["scope"].split())

            self.assertNotIn("contextvoyage:topics", scopes(previous))
            self.assertEqual(
                scopes(compose_setup.token(self.root, "limited", topics=True)),
                {"contextvoyage:read", "contextvoyage:topics"},
            )
        config = argparse.Namespace(
            command="configure",
            directory=self.home / "real",
            name="Example",
            administrator="a" * 64,
            policy=server / "policy.json",
            issuer_policy=server / "issuer.json",
        )
        with self.assertRaisesRegex(ValueError, "real identity"):
            compose_setup.setup(config)
        self.assertFalse(config.directory.exists())
        issuer.update(issuer="https://issuer.example", audience="https://context.example/mcp")
        config.issuer_policy = self.home / "issuer.json"
        compose_setup.put(config.issuer_policy, issuer)
        compose_setup.setup(config)
        self.assertEqual(
            {p.name for p in (config.directory / "server").iterdir()},
            {"app", "admin", "policy.json", "issuer.json", "organization.json"},
        )

    @unittest.skipUnless(shutil.which("docker"), "Docker CLI unavailable")
    def test_compose_isolation_without_a_running_daemon(self):
        version = subprocess.run(["docker", "compose", "version", "--short"], capture_output=True, text=True)
        if version.returncode:
            self.skipTest("Docker Compose unavailable")
        command = ["docker", "compose", "-f", str(ROOT / "deploy/compose.yaml"), "config", "--format", "json"]
        env = dict(os.environ, CONTEXTVOYAGE_CONFIG=str(self.root), COMPOSE_DISABLE_ENV_FILE="1")
        env.pop("CONTEXTVOYAGE_REVIEW_EVIDENCE", None)
        env.pop("CONTEXTVOYAGE_REVIEW_TOPICS", None)
        config = json.loads(subprocess.check_output(command, cwd=self.home, env=env))
        services = config["services"]
        self.assertEqual(services["gateway"]["environment"]["REVIEW_EVIDENCE"], "false")
        self.assertEqual(services["gateway"]["environment"]["REVIEW_TOPICS"], "false")
        env.update(
            CONTEXTVOYAGE_REVIEWS="true",
            CONTEXTVOYAGE_REVIEW_EVIDENCE="true",
            CONTEXTVOYAGE_REVIEW_TOPICS="true",
        )
        pilot = json.loads(subprocess.check_output(command, cwd=self.home, env=env))["services"]
        self.assertEqual(pilot["gateway"]["environment"]["REVIEW_EVIDENCE"], "true")
        self.assertEqual(pilot["gateway"]["environment"]["REVIEW_TOPICS"], "true")
        self.assertEqual(pilot["gateway"]["environment"]["REVIEW_PORTAL"], "true")
        self.assertTrue(config["networks"]["database"]["internal"])
        self.assertNotIn("ports", services["postgres"])
        self.assertEqual(set(services["postgres"]["networks"]), {"database"})
        self.assertEqual(services["settings"]["network_mode"], "none")
        for name in ("ingest", "gateway", "sync"):
            service = services[name]
            self.assertEqual(service["image"], services["settings"]["image"])
            self.assertEqual(service["user"], "10001:10001")
            self.assertTrue(service["read_only"])
            self.assertEqual(service["cap_drop"], ["ALL"])
            self.assertTrue(all(v["type"] == "volume" for v in service["volumes"]))
            self.assertTrue(all(p["host_ip"] == "127.0.0.1" for p in service.get("ports", [])))
        self.assertNotIn("store", {v["source"] for v in services["gateway"]["volumes"]})
        self.assertNotIn("CONTEXTVOYAGE_STORE_FILE", services["gateway"]["environment"])
        self.assertIn("/readyz", str(services["ingest"]["healthcheck"]["test"]))
        self.assertIn("--port", services["gateway"]["healthcheck"]["test"])


@unittest.skipUnless(shutil.which("helm"), "Helm unavailable")
class Chart(unittest.TestCase):
    def render(self, *settings, error=None):
        command = ["helm", "template", "commerce", str(CHART)]
        options = (
            "image.repository=registry.example/context",
            "image.tag=trial",
            "query.origin=https://context.example",
            "query.issuer=https://id.example",
        )
        for item in options + settings:
            command.extend(["--set", item])
        result = subprocess.run(command, capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

    def test_portal_restore_is_separate_from_gateway_bootstrap(self):
        scoped = (
            "query.replicas=1",
            "query.organization.enabled=true",
            "query.organization.existingOnly=true",
        )
        normal = self.render(
            *scoped, "query.reviews=true", "query.maxSyncAgeSeconds=60", "query.environments[0]=prod"
        )
        for fragment in (
            "--review-state=",
            "--organization=",
            "--max-age=60",
            "--port=8177",
            "--graph=/state/private/graph-prod.sqlite",
            "path: /readyz",
            "path: /healthz",
        ):
            self.assertIn(fragment, normal)
        self.assertNotIn('init "$ORGANIZATION_NAME"', normal)
        migration = self.render(*scoped, "query.maintenance=true")
        self.assertIn("name: maintenance", migration)
        self.assertNotIn("name: gateway", migration)
        self.assertNotIn("name: sync", migration)
        self.assertNotIn("organization.sqlite", migration)
        default = self.render()
        self.assertNotIn("--organization=", default)
        self.assertNotIn("--review-state=", default)
        self.assertNotIn("--review-evidence", normal)
        self.assertNotIn("--review-evidence", default)
        self.assertNotIn("--review-topics", default)
        live = self.render(*scoped, "query.reviews=true", "query.reviewTopics=true")
        self.assertEqual(live.count("--review-topics"), 1)
        self.assertNotIn("--review-evidence", live)
        self.render(*scoped, "query.reviewTopics=true", error="Enable query.reviews")
        self.render(*scoped, "query.reviews=true", "query.reviewTopics=unexpected", error="boolean")
        pilot = self.render(*scoped, "query.reviews=true", "query.reviewEvidence=true")
        self.assertEqual(pilot.count("--review-evidence"), 1)
        self.render(*scoped, "query.reviewEvidence=true", error="Enable query.reviews")
        self.render(*scoped, "query.reviews=true", "query.reviewEvidence=unexpected", error="boolean")

    def test_refuse_multiple_mutable_directories_and_unsafe_graph_names(self):
        for setting in ("query.reviews=true", "query.organization.enabled=true", "query.maintenance=true"):
            self.render(setting, error="query.replicas=1")
        self.render("query.organization.existingOnly=true", error="Enable query.organization")
        self.render("query.maxSyncAgeSeconds=-1", error="nonnegative")
        self.render("query.environments[0]=../bad", error="environment names")

    def test_optional_database_ca_is_scoped_to_store_clients(self):
        self.assertNotIn("PGSSLROOTCERT", self.render())
        normal = self.render("store.caKey=issuer.crt", "query.environments[0]=prod")
        self.assertIn('key: "issuer.crt", path: root.crt', normal)
        self.assertEqual(normal.count("name: PGSSLROOTCERT"), 4)  # ingest, graph, sync and sync-prod
        self.assertEqual(normal.count("value: verify-full"), 4)
        gateway = normal.split("- name: gateway\n", 1)[1].split("- name: sync\n", 1)[0]
        self.assertNotIn("database-ca", gateway)
        self.assertNotIn("CONTEXTVOYAGE_STORE", gateway)
        offline = self.render("store.caKey=issuer.crt", "query.replicas=1", "query.maintenance=true")
        self.assertEqual(offline.count("name: PGSSLROOTCERT"), 2)
