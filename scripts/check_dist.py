"""Check release contents and smoke-test a wheel without importing the source checkout."""

import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

USER_GUIDES = (
    "README.md",
    "GUIDE.md",
    "setup.md",
    "GATEWAY.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "editors/vscode/README.md",
)


def check_guide_links(guide, text, files):
    """Check the same inline Markdown links as check_docs against the archive itself."""
    body = re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)
    body = re.sub(r"`[^`\n]+`", "", body)
    for url in re.findall(r"\]\(([^)]+)\)", body):
        link = urlsplit(url)
        if link.scheme or link.netloc or not link.path:
            continue
        path = posixpath.normpath(posixpath.join(posixpath.dirname(guide), unquote(link.path)))
        if path not in files:
            raise ValueError(f"{guide} links to missing source archive entry: {path}")


def check(directory):
    (wheel,) = directory.glob("*.whl")
    (source,) = directory.glob("*.tar.gz")
    with tarfile.open(source) as archive:
        entries = {member.name.partition("/")[2]: member for member in archive}
        files = set(entries)
        for name in (
            *USER_GUIDES,
            "editors/vscode/package.json",
            "editors/vscode/extension.js",
            "editors/vscode/extension.test.js",
            "editors/vscode/extension.host.cjs",
            "contextvoyage/skills/contextvoyage/SKILL.md",
            "scripts/organization_demo.py",
            "scripts/compose_setup.py",
            "architecture/DEPLOYMENTS.md",
            "deploy/Dockerfile",
            "deploy/Dockerfile.dockerignore",
            "deploy/compose.yaml",
            "deploy/compose_runtime.py",
            "architecture/ORGANIZATION.md",
            "architecture/AGENT_CONTEXT.md",
            "architecture/CODEGRAPH.md",
            "architecture/BATCHES.md",
            "architecture/batch-exports.png",
            "architecture/dependency-map.png",
            "architecture/DATABASE.md",
            "architecture/database.png",
            "architecture/consumer-review.png",
            "architecture/workspace-management.png",
            "architecture/browser-setup.png",
            "architecture/delete-team.png",
            "architecture/delete-registration.png",
            "tests/__init__.py",
            "tests/support.py",
            "tests/mcp-v1.json",
            "benchmarks/benchmark_review_labels.py",
            "benchmarks/benchmark_explore.py",
            "benchmarks/benchmark_agent_review.py",
            "benchmarks/benchmark_agent_watch.py",
            "benchmarks/benchmark_coding_tasks.py",
            "benchmarks/benchmark_client_queries.py",
            "benchmarks/query_tasks.py",
            "benchmarks/benchmark_onboarding.py",
            "benchmarks/benchmark_upgrade.py",
            "benchmarks/benchmark_tool_parity.py",
            "benchmarks/benchmark_mcp_sdk.py",
            "benchmarks/benchmark_evidence_sites.py",
            "benchmarks/benchmark_claude_protocol.py",
            "benchmarks/benchmark_published_review.py",
            "benchmarks/benchmark_refresh.py",
            "benchmarks/benchmark_caller_matrix.py",
            "benchmarks/benchmark_caller_runtime.py",
            "benchmarks/benchmark_installed_sites.py",
            "benchmarks/benchmark_compact_replica.py",
            "benchmarks/benchmark_relationships.py",
            "benchmarks/relationship_tasks.py",
            "benchmarks/benchmark_site_choices.py",
            "benchmarks/benchmark_site_forms.py",
            "benchmarks/benchmark_site_review.py",
            "benchmarks/review_selection_tasks.py",
            "benchmarks/site_choice_tasks.py",
            "benchmarks/benchmark_edit_scope.py",
            "benchmarks/scope_tasks.py",
            "benchmarks/benchmark_live_topics.py",
            "benchmarks/topic_gateway.py",
            "benchmarks/benchmark_managed_refresh.py",
            "benchmarks/benchmark_word_storage.py",
            "benchmarks/agent_tasks.py",
            "benchmarks/benchmark_private_overlay.py",
            "benchmarks/benchmark_csharp_static.py",
            "benchmarks/containers/Bindings.cs",
            "benchmarks/explore_results.json",
            "benchmarks/benchmark_database.py",
            "benchmarks/incidents.json",
            "example/partners/guide.md",
            "demo/warehouse/release.py",
            "examples/catalog/mapping.json",
            "requirements/identity.txt",
            "requirements/postgres.txt",
            "examples/ci/publish-facts.yml",
            "deploy/helm/contextvoyage/templates/query.yaml",
            "CONTRIBUTING.md",
        ):
            if name not in entries or not entries[name].isfile():
                raise ValueError(f"Missing from source archive: {name}")
        for guide in USER_GUIDES:
            with archive.extractfile(entries[guide]) as document:
                check_guide_links(guide, document.read().decode("utf8"), files)
    with zipfile.ZipFile(wheel) as archive:
        for name in archive.namelist():
            if not name.startswith("contextvoyage/") and ".dist-info/" not in name:
                raise ValueError(f"Unexpected wheel entry: {name}")
        files.update(archive.namelist())
    for name in files:
        if (
            set(Path(name).parts) & {".contextvoyage", ".agents", ".codex", "node_modules", "__pycache__"}
            or ".sqlite" in name
        ):
            raise ValueError(f"Unexpected local state: {name}")

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        # A copied macOS standalone executable can no longer resolve its
        # interpreter-relative libpython. Match the platform's venv CLI.
        venv.create(root / "env", with_pip=True, symlinks=sys.platform == "darwin")
        binary = root / "env/bin"
        env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "PYTHONHOME"}}

        def run(*argv, data=None):
            return subprocess.run(
                [str(binary / argv[0]), *argv[1:]],
                cwd=root,
                env=env,
                input=data,
                text=True,
                stdout=subprocess.PIPE,
                check=True,
                timeout=60,
            ).stdout

        run("python", "-I", "-m", "pip", "install", "--no-index", "--no-deps", str(wheel.resolve()))
        if "name: contextvoyage" not in run("ctxv", "connect", "--skill", "--print"):
            raise ValueError("Missing CLI skill in installed wheel")
        run(
            "python",
            "-I",
            "-c",
            """
from importlib.resources import files
from importlib.metadata import version
import contextvoyage
assert contextvoyage.__version__ == version('contextvoyage')
for asset in ('analysis_health.py', 'branch_heads.py', 'route_changes.py', 'workspace_coverage.py', 'web_setup.py', 'web.html', 'web.css', 'web.js', 'web.workspaces.js', 'web.connections.js', 'web.review.js', 'web.planner.js', 'web.organization.js', 'web.directory.html', 'web.directory.js', 'web.tasks.js', 'web.portal.js', 'web.portal.html', 'sample.jsonl', 'sample.incident.jsonl', 'dashboard.html', 'compiler/analyze.cjs', 'compiler/AnalyzeJava.java',
              'compiler/analyze_go.go', 'compiler/package-lock.json', 'compiler/package.json',
              'compiler/KotlinCalls.java', 'kotlin_analysis.py', 'agent_sites.py', 'site_review.py',
              'topic_projection.py', 'live_topics.py', 'word_index.py',
              'cli.py', 'client_lifecycle.py', 'published_review.py', 'refresh.py', 'explore_session.py'):
    assert files('contextvoyage').joinpath(asset).is_file(), asset
""",
        )
        commands = (
            "contextvoyage",
            "ctxv",
            "contextvoyage-web",
            "contextvoyage-sync",
            "contextvoyage-gateway",
            "contextvoyage-hub",
            "contextvoyage-pr",
            "contextvoyage-governance",
        )
        for cmd in commands:
            run(cmd, "--help")
        setup_help = run("contextvoyage", "init", "--help")
        assert "--web" in setup_help and "--terminal" in setup_help
        assert "--deployment" in setup_help
        assert "docker compose" in run("contextvoyage", "init", "--enterprise", "--deployment", "compose")
        assert "--sha256" in run("contextvoyage", "enterprise", "restore", "--help")
        run("python", "-I", "-m", "contextvoyage", "--version")
        run("python", "-I", "-m", "contextvoyage.providers", "--help")
        schema = root / "schema"
        schema.mkdir()
        (schema / "tables.sql").write_text("CREATE TABLE orders (amount decimal(12,2));")
        (schema / "Mapper.xml").write_text(
            '<mapper namespace="OrderMapper"><select id="load">SELECT amount FROM orders</select></mapper>'
        )
        db = ("contextvoyage", "--db", "schema.sqlite")
        measured = json.loads(run(*db, "index", "schema", "--timings"))
        assert measured["timings_ms"]["total"] >= measured["timings_ms"]["scan"]
        short = json.loads(run(*db, "explore", "Who reads orders.amount?", "--brief", "--source", "none"))
        assert short["evidence"][0]["at"] == "Mapper.xml:1"
        assert len(short["file_digests"]["Mapper.xml"]) == 64
        assert not short["snippets"] and not short["snapshot_info"]["coverage"]["working_tree_scanned"]
        table = json.loads(run(*db, "database_schema"))["items"][0]["table"]
        args = {"table": table, "column": "amount"}
        # The core wheel must handle Spring XML without language grammars.
        workflow = root / "workflow"
        workflow.mkdir()
        (workflow / "job.xml").write_text(
            '<job xmlns="http://www.springframework.org/schema/batch" id="nightly">'
            '<step id="deliver"><tasklet ref="send"/></step></job>'
        )
        run("contextvoyage", "--db", "batch.sqlite", "index", "workflow")
        jobs = json.loads(
            run("contextvoyage", "--db", "batch.sqlite", "list_batches", "--status", "unresolved")
        )
        if jobs["total"] != 1 or jobs["items"][0]["name"] != "nightly":
            raise ValueError("Installed CLI lost Spring XML job evidence")
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "database_schema", "arguments": args},
        }
        reply = json.loads(run(*db, "serve", data=json.dumps(request) + "\n"))
        sites = json.loads(reply["result"]["content"][0]["text"])
        assert sites["counts"] == {"defines_column": 1, "reads_column": 1}
        assert sites["items"][1]["detail"] == "OrderMapper.load"
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "list_batches", "arguments": {"status": "unresolved"}},
        }
        reply = json.loads(
            run("contextvoyage", "--db", "batch.sqlite", "serve", data=json.dumps(request) + "\n")
        )
        if json.loads(reply["result"]["content"][0]["text"])["items"] != jobs["items"]:
            raise ValueError("Installed CLI and Full MCP disagree on Spring XML jobs")
        run("contextvoyage", "sample", "commerce")
        run(
            "contextvoyage",
            "init",
            "commerce",
            "--home",
            "team",
            "--only",
            "orders",
            "--only",
            "shipping",
            "--yes",
            "--client",
            "none",
        )
        checked = run(
            "contextvoyage",
            "doctor",
            "commerce",
            "--home",
            "team",
            "--verify-caller",
            "cancel_order",
            "orders/tests/test_cancel.py:4",
        )
        if "Verified indexed caller · orders/tests/test_cancel.py:4" not in checked:
            raise ValueError("Installed doctor missed the documented Commerce caller")
        draft = json.loads(
            run(
                "contextvoyage",
                "team-review",
                "--workspace",
                "commerce",
                "--home",
                "team",
                "orders/api.py",
                "--json",
            )
        )
        assert draft["consumer_comparison"]["current_count"] == 1
        assert draft["workspace_coverage"]["repositories"] == ["orders", "shipping"]
        answer = json.loads(
            run(
                "contextvoyage",
                "explore",
                "Who consumes order.cancelled?",
                "--workspace",
                "commerce",
                "--home",
                "team",
            )
        )
        assert [hit["path"] for hit in answer["matches"]] == ["shipping/listener.py"]
        assert answer["ownership"][0]["owners"] == ["team:shop/shipping"]
        assert answer["analysis"]["working_tree"] == "cited_files_checked"
        assert answer["snippets"]
        listing = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        reply = json.loads(
            run(
                "contextvoyage",
                "serve",
                "--explore",
                "--workspace",
                "commerce",
                "--home",
                "team",
                data=json.dumps(listing) + "\n",
            )
        )
        assert [tool["name"] for tool in reply["result"]["tools"]] == ["contextvoyage_explore"]
        options = ["--workspace", "commerce", "--home", "team"]
        targets = json.loads(
            run("ctxv", "explore", "order.cancelled", "--sites", "consumers", "--source", "none", *options)
        )
        assert [row["at"] for row in targets["sites"]] == ["shipping/listener.py:1"]
        assert not targets["snippets"] and targets["sites"][0]["id"] == 1
        request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "contextvoyage_explore",
                "arguments": {"query": "order.cancelled", "sites": "consumers", "source": "none"},
            },
        }
        response = json.loads(
            run("contextvoyage", "serve", "--explore", *options, data=json.dumps(request) + "\n")
        )
        remote = json.loads(response["result"]["content"][0]["text"])
        run(
            "python",
            "-I",
            "-c",
            """
import json
import sys
from contextvoyage.explore_session import EditScope, SiteChoices, SiteForm
from contextvoyage.site_review import review_sites, selection_schema

tool, local, remote = json.load(sys.stdin)
args = SiteForm(tool).arguments({"action": "consumers", "query": "order.cancelled"})
assert args["source"] == "none" and args["sites"] == "consumers"
choices = SiteChoices.from_answer(local)
assert "untrusted_line" not in choices.message["rows"][0]
(evidence,) = choices.resolve([1], lambda: remote)
assert evidence["path"] == "shipping/listener.py" and evidence["line"] == 1
# The installed workspace includes Orders and Shipping only. A local
# preference cannot add the excluded Warehouse subscriber to the menu.
policy = EditScope(("orders/",))
editable = SiteChoices.from_answer(local, scope=policy)
assert editable.message["protected_omitted"] == 0
(second,) = editable.resolve([1], lambda: remote, scope=policy)
assert second == evidence
held = SiteChoices.from_answer(local, scope=EditScope(("shipping/",)))
assert held.message["protected_omitted"] == 1
assert held.message["status"] == "protected_only" and not held.message["rows"]
assert list(selection_schema()["properties"]) == ["rows"]
pair = iter((local, remote))
result = review_sites(lambda: next(pair), lambda rows: {"rows": [1]}, scope=lambda: policy)
assert result.status == "selected" and result.evidence == (evidence,)
closed = review_sites(lambda: remote, lambda _: None, scope=lambda: EditScope(("shipping",)))
assert closed.status == "protected_only" and not closed.evidence
""",
            data=json.dumps([reply["result"]["tools"][0], targets, remote]),
        )
        for packet in (targets, remote):
            del packet["snapshot_info"]["analyzed_at"]
        assert targets == remote
        org = ["contextvoyage", "org", "--state", "directory.sqlite"]
        run(*org, "init", "Commerce")
        run(*org, "team", "shop", "Shop")
        run(*org, "repo", "orders", "--primary", "shop")
        assert json.loads(run(*org, "show"))["counts"]["registered"] == 1
        fixture = root / "example"
        shutil.copytree(Path(__file__).resolve().parents[1] / "example", fixture)
        run("contextvoyage", "init", "example", "--home", "state", "--yes", "--client", "codex")
        run("contextvoyage", "refresh", "example", "--home", "state")
        run("contextvoyage", "doctor", "example", "--home", "state")
        config = json.loads(
            run("contextvoyage", "connect", "--root", "example", "--home", "state", "--print")
        )
        assert config["mcpServers"]["contextvoyage"]["args"][-1] == "serve"
        for expected in (4, 0):
            result = json.loads(run("contextvoyage", "--db", "check.sqlite", "index", "example"))
            if result["errors"] or result["reindexed"] != expected:
                raise ValueError(result)
        overview = json.loads(
            run(
                "contextvoyage",
                "--db",
                "check.sqlite",
                "--organization",
                "directory.sqlite",
                "dependency_map",
            )
        )
        assert overview["counts"]["repositories"] >= 2
        result = run(
            "contextvoyage-pr",
            "check.sqlite",
            "check.sqlite",
            "--graph",
            "check.sqlite",
            "--junit",
            "gate.xml",
        )
        if (
            "Selected evidence checks passed" not in result
            or "Policy not checked" not in result
            or 'failures="0"' not in (root / "gate.xml").read_text()
        ):
            raise ValueError("Installed PR checks differ from the unchanged fixture")
        shutil.rmtree(fixture)
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "analyze_impact", "arguments": {"intent": "partial order cancellation"}},
        }
        reply = json.loads(
            run("contextvoyage", "--db", "check.sqlite", "serve", data=json.dumps(request) + "\n")
        )
        impact = json.loads(reply["result"]["content"][0]["text"])
        if sum(f["relation"] == "consumes" for f in impact["evidence"]) != 2:
            raise ValueError("Missing consumers in installed wheel")
        request["params"] = {"name": "review_change", "arguments": {"paths": ["orders/api.py"]}}
        reply = json.loads(
            run(
                "contextvoyage", "--db", "check.sqlite", "serve", "--compact", data=json.dumps(request) + "\n"
            )
        )
        report = json.loads(reply["result"]["content"][0]["text"])
        cli = json.loads(run("contextvoyage", "--db", "check.sqlite", "review_change", "orders/api.py"))
        for result in (cli, report):
            for part in (result, result["impact"]):
                assert part["snapshot_info"].pop("analyzed_at")
        if report != cli or report["impact"]["totals"]["services"] != 2:
            raise ValueError("Installed CLI and compact MCP review disagree")
        if not all(row["evidence"][0]["digest"] for row in report["impact"]["groups"]):
            raise ValueError("Missing review citations in installed wheel")
        print(f"Verified {wheel.name} and {source.name}")


if __name__ == "__main__":
    check(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
