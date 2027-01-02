"""Compare every Full-profile response from an installed CLI and the independent Python MCP SDK.

Only the disposable Commerce project, its synthetic incident, and a generated
provider link are used. No output text, prompts, tokens or local paths are recorded.
Agreement does not imply that an analysis inferred the right answer.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path

from contextvoyage import providers
from tests.test_providers import CALLER, graphify


def questions(provider_key, digest):
    source = "orders/api.py"
    symbol = "cancel_order"
    function = "python:orders/api.py.cancel_order"
    topic = "topic:order.cancelled"
    field = "field:Order.quantity"
    incident = dict(trace="a" * 32, environment="staging")
    span = dict(**incident, span="2" * 16)
    intent = "Allow partial order cancellation"
    return dict(
        contextvoyage_explore=dict(query="Who calls cancel_order?"),
        review_change=dict(paths=[source]),
        explain_dependency=dict(node=function, end=topic),
        suggest_tests=dict(paths=[source]),
        check_policy=dict(requirement=intent, conditions=["paid", "before_dispatch"]),
        simulate_proposal=dict(operation="rename_event", node=topic, replacement="topic:order.voided"),
        workspace_report={},
        list_symbols=dict(query=symbol),
        locate_code=dict(query=symbol),
        symbol_occurrences=dict(symbol=function),
        search_code=dict(query=symbol),
        file_at=dict(path=source, revision_id=digest),
        find_symbol=dict(symbol=symbol),
        references=dict(node=topic),
        database_schema=dict(query="orders"),
        reconcile=dict(node="service:shipping"),
        inspect_flow=dict(path=source, line=3),
        diagnose_incident=incident,
        start_investigation=incident,
        next_investigation_step=incident,
        trace_failure_cause=span,
        evaluate_hypothesis=dict(**span, mechanism="timeout"),
        explain_root_cause=incident,
        investigate_change=dict(requirement=intent),
        analyze_impact=dict(intent=intent),
        dependency_map={},
        impact_summary=dict(paths=[source]),
        list_files={},
        list_services={},
        list_batches={},
        package_usage=dict(package="pypi:requests"),
        file_history=dict(path=source),
        plan_business_change=dict(requirement=intent),
        explore_dependencies=dict(query="cancel order"),
        provider_status={},
        provider_evidence=dict(key=provider_key),
        index_status={},
        expand_node=dict(node=topic),
        find_path=dict(node=function, end=topic),
        python_impact=dict(path=source, symbol=symbol),
        field_impact=dict(node=field),
        simulate_change=dict(node=field, new_type="string"),
        code_slice=dict(node=function, direction="forward"),
        discover=dict(intent=intent),
        get_evidence=dict(path=source, line=3, digest=digest),
    )


def argv(name, schema, arguments):
    args = [{"contextvoyage_explore": "explore", "analyze_impact": "query"}.get(name, name)]
    for key in schema["properties"]:
        if key not in arguments:
            continue
        required = key in schema["required"] or (name, key) == ("review_change", "paths")
        value = arguments[key]
        for item in value if isinstance(value, list) else [value]:
            if not required:
                args.append("--" + key)
            args.append(str(item))
    return args


def comparable(value, name=""):
    if isinstance(value, list):
        return [comparable(v) for v in value]
    if isinstance(value, dict):
        return {
            k: comparable(v, k) for k, v in value.items() if (name, k) != ("snapshot_info", "analyzed_at")
        }
    return value


def different_fields(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return [k for k in a.keys() | b.keys() if k not in a or k not in b or a[k] != b[k]]
    return ["result"]


def augment(root):
    (root / "orders/app.py").write_text('def submit():\n    requests.post("https://queue.example/orders")\n')
    (root / "warehouse/app.py").write_text(
        'def release():\n    requests.post("https://wms.example/release")\n'
    )
    (root / "orders/fields.contextvoyage.jsonl").write_text(
        json.dumps(dict(source="field:Order.quantity", relation="requires", target="type:integer")) + "\n"
    )
    (root / "orders/schema.sql").write_text("CREATE TABLE orders(id INT, quantity INT);\n")
    (root / "orders/requirements.txt").write_text("requests==2.30.0\n")


def semantic_cache():
    """Check the same pinned artifacts the isolated CLI and MCP reader will use."""
    from contextvoyage import semantic

    try:
        for _ in semantic.artifacts():
            pass
    except FileNotFoundError:
        raise SystemExit(
            "Missing semantic model. Set CONTEXTVOYAGE_CACHE to a dedicated cache and run "
            "python3 -m contextvoyage.semantic fetch with that setting before retrying."
        ) from None
    except (OSError, ValueError):
        raise SystemExit(
            "Cannot verify semantic model. Check read access or fetch into a new CONTEXTVOYAGE_CACHE."
        ) from None
    return str(semantic.DIRECTORY.parent.resolve())


async def run(executable, base, semantic=False):
    from jsonschema.validators import validator_for
    from mcp import ClientSession, StdioServerParameters, stdio_client

    cache = semantic_cache() if semantic else None
    home = base / "home"
    home.mkdir()
    root = base / "commerce"
    env = dict(
        PATH=os.environ["PATH"],
        HOME=str(home),
        LANG="en_US.UTF-8",
        PYTHONNOUSERSITE="1",
        PYTHONHASHSEED="0",
        XDG_CONFIG_HOME=str(home / "config"),
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
    )

    def cli(*args, cwd=root):
        return subprocess.check_output(
            [str(executable), *args], cwd=cwd, env=env, timeout=60, stderr=subprocess.PIPE, text=True
        )

    cli("sample", str(root), cwd=base)
    augment(root)
    cli("init", "--client", "none", "--yes")
    config = json.loads(cli("connect", "--print"))["mcpServers"]["contextvoyage"]
    dbfile = Path(config["args"][config["args"].index("--db") + 1])
    assert home in dbfile.resolve().parents
    if cache:
        env["CONTEXTVOYAGE_CACHE"] = cache
        # Use a separate opt-in index. Never enable retention or vectors on a signed-in project.
        dbfile = base / "semantic.sqlite"
        cli("--db", str(dbfile), "index", str(root), "--code", "--semantic")
        config["args"][config["args"].index("--db") + 1] = str(dbfile)
    export = base / "export.json"
    export.write_text(json.dumps(graphify()))
    with closing(sqlite3.connect(dbfile)) as db:
        providers.ingest(db, "graphify", export, attest=True)
        ref = next(providers.neighbors(db, CALLER, ["graphify"]))["key"]
        db.commit()
    inputs = questions(ref, hashlib.sha256((root / "orders/api.py").read_bytes()).hexdigest())
    launch = StdioServerParameters(**config, cwd=root, env=env)
    records = {}
    mismatches = {}
    async with stdio_client(launch) as streams:
        async with ClientSession(*streams, read_timeout_seconds=timedelta(seconds=30)) as api:
            hello = await api.initialize()
            listing = (await api.list_tools()).tools
            assert len(inputs) == len(listing) and set(inputs) == {t.name for t in listing}
            for item in listing:
                name = item.name
                schema = item.inputSchema
                params = inputs[name]
                validator_for(schema)(schema).validate(params)
                response = await api.call_tool(name, params)
                try:
                    command = json.loads(cli("--db", str(dbfile), *argv(name, schema, params)))
                except subprocess.CalledProcessError as err:
                    unavailable = "No visible semantic vectors"
                    if (
                        name == "discover"
                        and not semantic
                        and response.isError
                        and err.returncode == 2
                        and unavailable in err.stderr
                        and unavailable in response.content[0].text
                    ):
                        records[name] = dict(
                            valid_input=True, equal=True, cli=name, expected_error="vectors unavailable"
                        )
                        continue
                    mismatches[name] = dict(cli_exit=err.returncode, mcp_rejected=response.isError)
                    continue
                if name == "discover" and not semantic:
                    raise AssertionError("Core comparison unexpectedly had semantic vectors")
                if response.isError:
                    mismatches[name] = dict(cli_exit=0, mcp_rejected=True)
                    continue
                wire = json.loads(response.content[0].text)
                a, b = comparable(command), comparable(wire)
                if a != b:
                    mismatches[name] = dict(fields=sorted(different_fields(a, b)))
                    continue
                if name == "provider_evidence":
                    assert command["peer"] == "warehouse/app.py"
                if name == "contextvoyage_explore":
                    assert {(r["path"], r["line"]) for r in command["evidence"]} == {
                        ("orders/tests/test_cancel.py", 4)
                    }
                if name == "get_evidence":
                    assert "order.cancelled" in command["untrusted_excerpt"]
                if name == "simulate_change":
                    assert command["type_requirements_found"] and command["potential_conflicts"]
                if name == "diagnose_incident":
                    assert "timeout" in str(command)
                if name == "package_usage":
                    assert "2.30.0" in str(command)
                records[name] = dict(valid_input=True, equal=True, cli=argv(name, schema, params)[0])
            await api.send_ping()
    return dict(
        client="mcp",
        sdk=version("mcp"),
        protocol=hello.protocolVersion,
        semantic=semantic,
        tools=len(inputs),
        matched=len(records),
        excluded_fields=["snapshot_info.analyzed_at"],
        mismatches=mismatches,
        results=records,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="Trusted installed ContextVoyage CLI")
    parser.add_argument(
        "--semantic",
        action="store_true",
        help="Run all tools with a separate vector index and the cached model",
    )
    args = parser.parse_args()
    if not __debug__ or not args.executable.is_file():
        parser.error("Enable assertions and provide the CLI executable")
    with tempfile.TemporaryDirectory() as temp:
        result = asyncio.run(run(args.executable.resolve(), Path(temp).resolve(), args.semantic))
    print(json.dumps(result, indent=2))
    if result["mismatches"]:
        raise SystemExit("Review the CLI and SDK response differences")
