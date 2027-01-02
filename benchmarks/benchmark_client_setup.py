"""Exercise the generated project entries in a disposable, explicitly trusted Commerce fixture.

With no options uses ContextVoyage only. --clients also launches installed client
CLIs with isolated homes. No account, vendor model or real project required.
--claude-loopback sends a fixed Commerce prompt to a local test responder.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter

from benchmarks.benchmark_explore import Session, session
from contextvoyage import graph

COMMAND = [sys.executable, str(Path(__file__).resolve().parents[1] / "engine.py")]
# These sessions only need the generated project server. A background plugin checkout
# can outlive the app server and race deletion of the per-task temporary directory.
CODEX = ["codex", "--disable", "plugins", "--disable", "apps"]
TOOL = "contextvoyage_explore"
QUERY = {"query": "Who calls cancel_order?"}
EXPECTED = "orders/tests/test_cancel.py:4"
PROFILES = {
    "Explore": (["--explore"], {TOOL}),
    "Compact": (["--compact"], set(graph.COMPACT)),
    "Review": (["--review-tools"], set(graph.REVIEW_TOOLS)),
    "Full": ([], set(graph.FUNCTIONS)),
}


def caller(reply, tool=TOOL):
    result = json.loads(reply["content"][0]["text"])
    if tool == TOOL:
        assert result["analysis"]["working_tree"] == "cited_files_checked"
        rows = result["evidence"]
    else:
        assert [g["service"] for g in result["impact"]["groups"]] == ["shipping"]
        rows = [s for s in result["impact"]["own_service_evidence"] if s["relation"] == "py_calls"]
    assert "warehouse" not in json.dumps(result)
    assert {f"{row['path']}:{row['line']}" for row in rows} == {EXPECTED}
    return EXPECTED


@contextmanager
def codex_tools(root, env, profile="Explore"):
    with subprocess.Popen(
        [*CODEX, "app-server"],
        cwd=root,
        env={**env, "GIT_ALLOW_PROTOCOL": "file", "GIT_TERMINAL_PROMPT": "0"},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            api = Session(process)
            api.send(
                1,
                "initialize",
                dict(
                    clientInfo=dict(name="ctxv-setup-check", version="1"),
                    capabilities={"experimentalApi": True},
                ),
            )
            api.send(None, "initialized", {})
            # Only allocate an isolated connection context. Never start a model turn.
            info = api.send(
                2,
                "thread/start",
                dict(ephemeral=True, cwd=str(root), approvalPolicy="never", sandbox="read-only"),
            )
            thread = info["thread"]["id"]
            scope = dict(threadId=thread, serverName="contextvoyage")
            listed = api.send(3, "mcpServerStatus/list", scope)
            assert [(s["name"], set(s["tools"])) for s in listed["data"]] == [
                ("contextvoyage", PROFILES[profile][1])
            ]
            sequence = 3

            def call(arguments, tool=TOOL):
                nonlocal sequence
                sequence += 1
                args = dict(threadId=thread, server="contextvoyage", tool=tool, arguments=arguments)
                return api.send(sequence, "mcpServer/tool/call", args)

            yield call
        finally:
            process.stdin.close()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(5)
                except subprocess.TimeoutExpired:
                    process.kill()


def check(base, clients, profile="Explore", *, claude_loopback=False):
    flags, tools = PROFILES[profile]
    tool, query = (TOOL, QUERY) if profile == "Explore" else ("review_change", {"paths": ["orders/api.py"]})
    home = base / "home"
    for folder in (home / ".codex", home / ".claude", home / ".config"):
        folder.mkdir(mode=0o700, parents=True)
    root = base / "shop"
    env = dict(
        HOME=str(home),
        PATH=os.environ["PATH"],
        LANG="en_US.UTF-8",
        TERM="dumb",
        CODEX_HOME=str(home / ".codex"),
        XDG_CONFIG_HOME=str(home / ".config"),
        CLAUDE_CONFIG_DIR=str(home / ".claude"),
        AGENT_CLI_CREDENTIAL_STORE="file",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_ALLOW_PROTOCOL="file",
        GIT_TERMINAL_PROMPT="0",
        DISABLE_AUTOUPDATER="1",
        DISABLE_TELEMETRY="1",
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
    )
    report = {"profile": profile, "tool": tool}

    def run(*args, cwd=root):
        return subprocess.check_output(
            args, cwd=cwd, env=env, text=True, timeout=60, stderr=subprocess.DEVNULL
        )

    start = perf_counter()
    run(*COMMAND, "sample", root, cwd=base)
    run(*COMMAND, "init", "--only", "orders", "--only", "shipping", "--yes", "--client", "none")
    assert EXPECTED in run(*COMMAND, "doctor", "--verify-caller", "cancel_order", EXPECTED)
    names = ["claude", "codex", "cursor"]
    if profile == "Full":
        run(*COMMAND, "connect", *names, "--skill")
        run(*COMMAND, "connect", *names)
    else:
        run(*COMMAND, "connect", *names, "--both", *([] if profile == "Explore" else flags))
    label = f"{profile} · {len(tools)} {'tool' if len(tools) == 1 else 'tools'} · local stdio verified"
    assert run(*COMMAND, "connect", *names, "--verify").count(label) == 3
    report["setup_ms"] = round((perf_counter() - start) * 1000)
    # Only run the launch command we just generated here. Never trust a project's existing settings.
    generated = json.loads(run(*COMMAND, "connect", "--print", *flags))["mcpServers"]["contextvoyage"]
    with session([generated["command"], *generated["args"]], root, env, root) as (client, _):
        assert {s["name"] for s in client.send(2, "tools/list", {})["tools"]} == tools
        report["local_caller"] = caller(client.send(3, "tools/call", dict(name=tool, arguments=query)), tool)
    if clients:
        report["versions"] = {
            app: run(app, "--version").strip() for app in ("codex", "claude", "cursor-agent")
        }
        (home / ".codex/config.toml").write_text(
            f'[projects.{json.dumps(str(root))}]\ntrust_level = "trusted"\n'
        )
        assert "contextvoyage" in run(*CODEX, "mcp", "list")
        with codex_tools(root, env, profile) as call:
            report["codex"] = {"tools": sorted(tools), "caller": caller(call(query, tool), tool)}
        (home / ".claude/.claude.json").write_text(
            json.dumps(
                {
                    "projects": {
                        str(root): {
                            "hasTrustDialogAccepted": True,
                            "enabledMcpjsonServers": ["contextvoyage"],
                        }
                    }
                }
            )
        )
        connected = run("claude", "mcp", "list")
        assert any("contextvoyage:" in s and "Connected" in s for s in connected.splitlines())
        report["claude"] = {"connected": True, "tools": None, "caller": None}
        if claude_loopback:
            from benchmarks.benchmark_claude_protocol import check_protocol

            report["claude"].update(check_protocol(root, env, tools, tool, query, caller))
        run("cursor-agent", "mcp", "enable", "contextvoyage")
        inventory = run("cursor-agent", "mcp", "list-tools", "contextvoyage")
        assert f"({len(tools)})" in inventory and all(re.search(rf"\b{name}\b", inventory) for name in tools)
        report["cursor"] = {"tools": sorted(tools), "caller": None}
        run("cursor-agent", "mcp", "disable", "contextvoyage")
    assert "Changed 0" in run(*COMMAND, "connect", *names, "--skill", "--upgrade")
    assert "Changed 6" in run(*COMMAND, "connect", *names, "--both", "--remove")
    assert "Configured" not in run(*COMMAND, "connect", "--status")
    assert "Installed" not in run(*COMMAND, "connect", "--skill", "--status")
    assert EXPECTED in run(*COMMAND, "doctor", "--verify-caller", "cancel_order", EXPECTED)
    if clients:
        assert "contextvoyage" not in run(*CODEX, "mcp", "list")
        assert "contextvoyage:" not in run("claude", "mcp", "list")
        assert "contextvoyage" not in run("cursor-agent", "mcp", "list")
    report.update(reload_after_removal=clients, index_survived=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--clients", action="store_true", help="Run installed Codex, Claude Code and Cursor CLIs"
    )
    parser.add_argument("--all-profiles", action="store_true", help="Use a fresh project per MCP profile")
    parser.add_argument(
        "--claude-loopback",
        action="store_true",
        help="Test Claude Code via a local scripted response with --clients",
    )
    args = parser.parse_args()
    if args.claude_loopback and not args.clients:
        parser.error("--claude-loopback requires --clients")
    results = []
    for profile in PROFILES if args.all_profiles else ["Explore"]:
        with tempfile.TemporaryDirectory() as folder:
            results.append(
                check(Path(folder).resolve(), args.clients, profile, claude_loopback=args.claude_loopback)
            )
    print(json.dumps(results if args.all_profiles else results[0], indent=2))
