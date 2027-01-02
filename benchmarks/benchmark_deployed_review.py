"""Replay an approved, disposable Compose pilot over HTTPS with its own certificate.

Use only the synthetic directory from scripts.compose_setup pilot. This script
does not enable exports, create a live policy, publish, or change Docker state.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import http.client
import json
import os
import shutil
import ssl
import subprocess
import tempfile
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

from contextvoyage import governance, onboarding
from scripts import compose_setup as pilot


def release():
    """The sample commits are deterministic. This output is for Commerce only."""
    with tempfile.TemporaryDirectory() as tmp:
        sample = onboarding.create_sample(Path(tmp) / "fixture", pilot.NAMES)
        heads = {
            name: subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=sample / name,
                text=True,
                timeout=15,
                env=dict(PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull),
            ).strip()
            for name in pilot.NAMES
        }
    actor = hashlib.sha256(json.dumps([pilot.PILOT_ISSUER, pilot.SUBJECT]).encode()).hexdigest()
    return governance.validate(
        dict(
            version=1,
            change="orders",
            paths=["orders/api.py"],
            head=heads["orders"],
            base="a" * 40,
            environment="",
            max_sync_age_seconds=600,
            repositories={
                name: dict(
                    revision=heads[name], domain="Commerce", owner="team:shop/" + name, reviewers=[actor]
                )
                for name in pilot.NAMES
            },
        )
    )


def rpc(root, subject, action, params=None, status=200, *, topics=False):
    tls = ssl.create_default_context(cafile=str(root / "server" / "tls.crt"))
    headers = {"Origin": pilot.origin(), "Content-Type": "application/json"}
    if subject:
        headers["Authorization"] = "Bearer " + pilot.token(root, subject, topics=topics)
    body = json.dumps(dict(jsonrpc="2.0", method=action, params=params or {}))
    with closing(
        http.client.HTTPSConnection("127.0.0.1", pilot.port("QUERY"), context=tls, timeout=30)
    ) as conn:
        conn.request("POST", "/review/api", body, headers)
        response = conn.getresponse()
        assert response.status == status, (action, response.status, status)
        return json.loads(response.read())


def topic_check(root, temp, sample, cli):
    """Use a separate, read-only Commerce token. The usual operator token lacks this scope."""
    rpc(root, pilot.SUBJECT, "topic_snapshot", status=403)
    rows = []
    for subject, expected in [(pilot.SUBJECT, ["shipping", "warehouse"]), ("limited", [])]:
        token = temp / (subject + ".token")
        config = temp / (subject + ".json")
        pilot.put(token, pilot.token(root, subject, topics=True).encode())
        pilot.put(
            config,
            dict(
                origin=pilot.origin(),
                version=1,
                environment="",
                token_file=str(token),
                ca_file=str(root / "server" / "tls.crt"),
                repositories=["orders", *expected],
                checkouts={"orders": "main"},
            ),
        )
        result = json.loads(cli("review", "--live-topics", str(config), "--json"))
        shared = result["live_topics"]
        assert shared["status"] == "compared", shared.get("reason")
        assert shared["previous"]["linked_subscribers"] == len(expected)
        assert shared["proposed"]["linked_subscribers"] == 0
        if not expected:
            assert all(name not in str(shared) for name in pilot.NAMES[1:])
        assert "pilot.proposal" not in str(shared["previous"])
        assert "pilot.proposal" in str(shared["proposed"])
        for stage in ("previous", "proposed"):
            subscribers = [r for r in shared[stage]["sites"] if r["relation"] == "consumes"]
            assert sorted(s["path"].split("/")[0] for s in subscribers) == expected
            for item in subscribers:
                raw = (sample / item["path"]).read_bytes()
                assert item["origin"] == "published" and item["linked"] == (stage == "previous")
                assert hashlib.sha256(raw).hexdigest() == item["digest"]
                assert "order.cancelled" in raw.decode().splitlines()[item["line"] - 1]
        rows.append(dict(authorized=len(expected) + 1, previous=len(expected), proposed=0))
    return dict(transport="HTTPS", missing_scope_rejected=True, rows=rows)


def check(root, executable, *, topics=False):
    # Neither the private tree nor any part of the proposal is an input to rpc.
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder).resolve()
        sample = onboarding.create_sample(temp / "public", pilot.NAMES)
        local = temp / "local"
        shutil.copytree(sample / "orders", local / "orders")
        home = temp / "home"
        home.mkdir()
        env = dict(
            PATH=os.environ["PATH"],
            HOME=str(home),
            XDG_CONFIG_HOME=str(home / "config"),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
        )

        def cli(*options):
            return subprocess.check_output(
                [str(executable), *options], env=env, text=True, cwd=local, timeout=90
            )

        cli("init", "--yes", "--client", "none")
        api = local / "orders/api.py"
        api.write_text(api.read_text().replace("order.cancelled", "pilot.proposal"))
        assert "pilot.proposal" in api.read_text()
        if topics:
            return topic_check(root.resolve(), temp, sample, cli)
        pin = None
        for subject, expected in [(pilot.SUBJECT, ["shipping", "warehouse"]), ("limited", [])]:
            view = rpc(root, subject, "registry")
            if pin is not None:
                rpc(root, subject, "published_evidence", pin, 400)
            pin = dict(version=view["version"], generation=view["evidence_generation"])
            result = rpc(root, subject, "published_evidence", pin)
            document = result["document"]
            assert hashlib.sha256(document.encode()).hexdigest() == result["sha256"]
            assert "pilot.proposal" not in document
            if not expected:
                assert all(name not in document for name in pilot.NAMES[1:])
            copy = temp / "evidence.json"
            copy.write_text(document)
            result = json.loads(
                cli(
                    "review",
                    "--file",
                    "orders/api.py",
                    "--published-evidence",
                    str(copy),
                    "--evidence-sha256",
                    result["sha256"],
                    "--json",
                )
            )
            lookup = result["published_comparison"]
            assert lookup["offline"] and lookup["status"] == "matched_base"
            assert lookup["local_proposal"]["current_consumers"] == 0
            published = lookup["published"]
            assert sorted(published["repositories"]) == ["orders", *expected]
            assert sorted(g["service"] for g in published["groups"]) == expected
            citations = [c for g in published["groups"] for c in g["citations"]]
            assert len(citations) == len(expected)
            for c in citations:
                raw = (sample / c["path"]).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == c["digest"]
                assert "order.cancelled" in raw.decode().splitlines()[c["line"] - 1]
            rows.append(
                dict(
                    authorized=len(expected) + 1,
                    published_citations=len(citations),
                    local=0,
                    base=lookup["status"],
                )
            )
    rpc(root, None, "published_evidence", {}, 403)
    return dict(transport="HTTPS", cross_grant_pin_rejected=True, anonymous_rejected=True, rows=rows)


async def sdk(root):
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    rows = []
    tls = ssl.create_default_context(cafile=str(root / "server" / "tls.crt"))
    for subject, expected in [(pilot.SUBJECT, 2), ("limited", 0)]:
        headers = {"Authorization": "Bearer " + pilot.token(root, subject)}
        async with httpx.AsyncClient(
            headers=headers, verify=tls, trust_env=False, timeout=30, follow_redirects=False
        ) as net:
            async with streamable_http_client(pilot.origin() + "/mcp", http_client=net) as streams:
                async with ClientSession(*streams[:2]) as connection:
                    hello = await connection.initialize()
                    names = {t.name for t in (await connection.list_tools()).tools}
                    assert "dependency_map" in names
                    answer = await connection.call_tool("dependency_map", {"level": "team"})
                    assert not answer.isError
                    data = json.loads(answer.content[0].text)
                    assert data["total"] == expected
                    if not expected:
                        assert all(name not in str(data) for name in pilot.NAMES[1:])
                    rows.append(dict(protocol=hello.protocolVersion, tools=len(names), dependencies=expected))
    return dict(transport="MCP over HTTPS", client=version("mcp"), rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", action="store_true", help="Print the disposable Commerce plan to register")
    group.add_argument("--disabled", type=Path, help="Check the portal with both sharing switches disabled")
    group.add_argument("--topics", type=Path, help="Check the online topic comparison with the installed CLI")
    group.add_argument("--enabled", type=Path, help="Check the enabled portal with the installed CLI")
    group.add_argument("--sdk", type=Path, help="Use the optional MCP SDK on the pilot")
    parser.add_argument("--cli", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    if args.plan:
        output = release()
    elif args.disabled:
        assert "evidence_generation" not in rpc(args.disabled, pilot.SUBJECT, "registry")
        rpc(args.disabled, pilot.SUBJECT, "published_evidence", status=403)
        rpc(args.disabled, pilot.SUBJECT, "topic_snapshot", status=403, topics=True)
        output = dict(live_portal=True, download=False, topics=False)
    elif args.sdk:
        output = asyncio.run(sdk(args.sdk))
    else:
        if not args.cli or not args.cli.is_file():
            parser.error("Choose the trusted installed CLI using --cli")
        output = check(args.topics or args.enabled, args.cli.resolve(), topics=bool(args.topics))
    print(json.dumps(output, indent=2))
