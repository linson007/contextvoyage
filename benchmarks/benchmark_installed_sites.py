"""Check a trusted installed wheel from a different Python environment with the official MCP SDK."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_caller_matrix as grid
from contextvoyage.explore_session import SiteChoices, SiteForm

OPTIONS = {
    "kt": "--kotlin",
    "java": "--java-modules",
    "go": "--go",
    "ts": "--typescript",
    "js": "--typescript",
}


async def exercise(executable, folder, language, older=None):
    from mcp import ClientSession, StdioServerParameters, stdio_client

    root, home = folder / "small project", folder / "home"
    home.mkdir()
    root.mkdir()
    env = {k: v for k, v in os.environ.items() if k in ("LANG", "PATH", "GOCACHE", "JAVA_HOME", "SYSTEMROOT")}
    env.update(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / "config"),
        PYTHONNOUSERSITE="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GOPATH=str(home / "go"),
        GOWORK="off",
        GOPROXY="off",
        GOTOOLCHAIN="local",
    )
    subprocess.run(["git", "init", "-q"], cwd=root, env=env, check=True, timeout=15)
    before, expected = grid.fixture(language, holdout=True)
    changed, _ = grid.fixture(language, holdout=True, edited=True)
    prefix = "src/main/java/" if language == "java" else ""
    path, line = expected["weekStart"]["sites"][0]
    at = f"{prefix}{path}:{line}"
    digest = hashlib.sha256(before[path].encode()).hexdigest()
    tool = "contextvoyage_explore"
    query = {"query": "Who calls weekStart?", "sites": "callers"}
    flag = OPTIONS.get(language)
    checks = {}

    def write(files):
        for name, body in files.items():
            p = root / (prefix + name)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body.encode())

    async def cli(*args, rejected=False):
        result = await asyncio.to_thread(
            subprocess.run,
            [executable, *args],
            cwd=root,
            env=env,
            text=True,
            timeout=180,
            capture_output=True,
        )
        if rejected:
            assert result.returncode == 2 and "Caller not verified" in result.stderr
        elif result.returncode:
            raise ValueError(f"{args[0]} exited with {result.returncode}. {result.stderr[-400:]}")
        return result.stdout

    async def doctor(valid, name="weekStart"):
        output = await cli("doctor", "--verify-caller", name, at, rejected=not valid)
        assert (f"Verified indexed caller · {at}" in output) == valid

    async def local():
        return json.loads(
            await cli("explore", query["query"], "--sites", "callers", "--workspace", str(root))
        )

    write(before)
    await cli("init", "--client", "none", "--yes")
    initial = await local()
    assert bool(initial["sites"]) == (not flag)
    await doctor(not flag)
    if flag:
        await cli("refresh", flag)
    await doctor(True)
    await doctor(False, "workDay")
    config = json.loads(await cli("connect", "--print", "--explore"))["mcpServers"]["contextvoyage"]
    assert Path(config["command"]).samefile(executable.parent / "python")
    params = StdioServerParameters(**config, cwd=root, env=env)
    async with (
        stdio_client(params) as streams,
        ClientSession(*streams, read_timeout_seconds=timedelta(seconds=45)) as client,
    ):
        hello = await client.initialize()
        assert hello.serverInfo.name == "contextvoyage"
        tools = (await client.list_tools()).tools
        assert len(tools) == 1 and tools[0].name == tool
        assert "callers" in tools[0].inputSchema["properties"]["sites"]["enum"]
        form = SiteForm(tools[0].model_dump())
        args = form.arguments({"action": "callers", "query": "weekStart"})

        async def choose():
            reply = await client.call_tool(tool, args)
            assert not reply.isError
            answer = json.loads(reply.content[0].text)
            assert answer["source"] in {"omitted", "withheld_stale"} and not answer["snippets"]
            return answer

        async def pair(phase, visible):
            result = await client.call_tool(tool, query)
            assert not result.isError
            remote = json.loads(result.content[0].text)
            direct = await local()
            for value in (remote, direct):
                del value["snapshot_info"]["analyzed_at"]
            assert direct == remote, (language, phase, "transport mismatch")
            assert [r["at"] for r in direct["sites"]] == ([at] if visible else [])
            if visible:
                assert direct["sites"][0]["id"] == 1 and direct["sites"][0]["evidence"] == [0]
                (edge,) = direct["evidence"]
                assert edge["relation"] == grid.RELATIONS[language] and edge["digest"] == digest
                (snippet,) = direct["snippets"]
                assert snippet["untrusted_lines"] == [before[path].splitlines()[line - 1]]
            if phase == "stale":
                assert "working_tree_changed" in direct["gaps"]
                assert direct["source"] == "withheld_stale" and not direct["snippets"]
            checks[phase] = dict(status=direct["status"], lines=len(direct["sites"]), gaps=direct["gaps"])
            return direct["snapshot_info"]["generation"]

        first = await pair("enabled", True)
        choices = SiteChoices.from_answer(await choose())
        (row,) = choices.message["rows"]
        assert row["at"] == at and "untrusted_line" not in row
        selected = [row["id"]]
        fresh = await choose()
        (chosen,) = choices.resolve(selected, lambda: fresh)
        assert chosen["digest"] == digest
        write(changed)
        await doctor(False)
        assert first == await pair("stale", False)
        stale = await choose()
        assert not SiteChoices.from_answer(stale).message["rows"]
        try:
            choices.resolve(selected, lambda: stale)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a stale selection")
        await cli("refresh")
        await doctor(False)
        removed = await pair("removed", False)
        assert removed != first
        expired = await client.call_tool(tool, dict(query, expected_generation=first))
        assert expired.isError
        write(before)
        await cli("refresh")
        await doctor(True)
        restored = await pair("restored", True)
        assert restored not in (first, removed)
        await client.send_ping()
    rollback = None
    if older and language == "kt":
        (database,) = (home / ".contextvoyage/dashboard").glob("*.sqlite")

        def legacy(*args):
            return subprocess.run(
                [older, "--db", database, *args],
                cwd=root,
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )

        original = hashlib.sha256(database.read_bytes()).digest()
        for args in (("index_status",), ("--allow", "unrelated/nested", "serve", "--explore")):
            rejected = legacy(*args)
            assert rejected.returncode == 2 and not rejected.stdout
            assert "Index format is outdated" in rejected.stderr
        assert hashlib.sha256(database.read_bytes()).digest() == original
        await cli("refresh", "--no-kotlin")
        rollback = json.loads(legacy("index_status").stdout)
        assert rollback["files"] == len(before)
        assert "kotlin_unresolved_calls" not in rollback
        fallback = await local()
        assert not fallback["sites"] and "kotlin_typed_calls_unavailable" in fallback["gaps"]
        rollback = dict(previous_rejected=True, unchanged=True, syntax_restored=True)
    return dict(
        language=language,
        flag=flag,
        site=at,
        checks=checks,
        doctor_checks=6,
        form=dict(without_source=True, reread=True, stale_rejected=True),
        expired_pin_rejected=True,
        rollback=rollback,
        version=hello.serverInfo.version,
        protocol=hello.protocolVersion,
    )


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--older", type=Path, help="Trusted installed v1.1.85 CLI for Kotlin rollback")
    parser.add_argument("--languages", nargs="+", choices=grid.LANGUAGES, default=grid.LANGUAGES)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use Python with assertions enabled")
    for language in args.languages:
        with TemporaryDirectory() as tmp:
            result = await exercise(
                args.cli.resolve(strict=True),
                Path(tmp).resolve(),
                language,
                args.older.resolve(strict=True) if args.older else None,
            )
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
