"""Test installed language detection, freshness and exact citations in a managed workspace."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters, stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from benchmarks import benchmark_caller_matrix as probes


def write(root, files, prefix):
    for name, content in files.items():
        path = root / (prefix + name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf8")


async def exercise(cli, temp, language):
    home = temp / "home"
    root = temp / "small checkout"
    for path in (home, root):
        path.mkdir()
    env = {
        "HOME": str(home),
        "PATH": os.environ["PATH"],
        "LANG": "en_US.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "PYTHONNOUSERSITE": "1",
        "GOCACHE": os.environ.get("GOCACHE", str(home / "go-cache")),
        "GOPATH": str(home / "go-path"),
        "GOPROXY": "off",
        "GOWORK": "off",
        "GOTOOLCHAIN": "local",
        "XDG_CONFIG_HOME": str(home / "config"),
    }
    if os.environ.get("JAVA_HOME"):
        env["JAVA_HOME"] = os.environ["JAVA_HOME"]
    flag = {"java": "--java-modules", "ts": "--typescript", "js": "--typescript", "go": "--go"}.get(language)
    prefix = "src/main/java/" if language == "java" else ""
    initial, expected = probes.fixture(language, holdout=True)
    edited, _ = probes.fixture(language, holdout=True, edited=True)
    write(root, initial, prefix)
    path, line = expected["weekStart"]["sites"][0]
    site = f"{prefix}{path}:{line}"
    query = "Who calls weekStart?"
    await asyncio.to_thread(subprocess.run, ["git", "init", "-q"], cwd=root, env=env, check=True, timeout=15)

    async def run(*args, ok=True):
        result = await asyncio.to_thread(
            subprocess.run,
            [cli, *args],
            capture_output=True,
            cwd=root,
            env=env,
            text=True,
            timeout=120,
            check=False,
        )
        if ok:
            if result.returncode:
                raise ValueError(f"{language} {args[0]} {result.returncode}: {result.stderr[-300:]}")
        else:
            assert result.returncode == 2 and "Caller not verified" in result.stderr, (
                language,
                args,
                result.returncode,
            )
        return result.stdout

    async def check_site(ok, symbol="weekStart"):
        message = await run("doctor", "--verify-caller", symbol, site, ok=ok)
        assert (f"Verified indexed caller · {site}" in message) is ok
        return ok

    def check_answer(response, linked, stale=False):
        locs = [f"{e['path']}:{e['line']}" for e in response["evidence"]]
        assert locs == ([site] if linked else []), (language, site, locs, response["gaps"])
        if linked and not stale:
            edge = response["evidence"][0]
            assert edge["relation"] == probes.RELATIONS[language]
            assert any(
                s["path"] == prefix + path
                and s["line"] <= line < s["line"] + len(s["untrusted_lines"])
                and s["untrusted_lines"][line - s["line"]] == initial[path].splitlines()[line - 1]
                for s in response["snippets"]
            )
        if stale:
            assert response["source"] == "withheld_stale" and not response["snippets"]
            assert "working_tree_changed" in response["gaps"]
        if language == "kt":
            assert "kotlin_typed_calls_unavailable" in response["gaps"]
        return {
            "status": response["status"],
            "cited": locs,
            "source": response["source"],
            "warnings": response["gaps"],
            "working_tree": response["analysis"]["working_tree"],
        }

    await run("init", "--client", "none", "--yes")
    syntax = language not in ("kt", *probes.COMPILERS)
    phases = {
        "initial": check_answer(json.loads(await run("explore", query, "--workspace", str(root))), syntax)
    }
    await check_site(syntax)
    if flag:
        await run("refresh", flag)
    active = language != "kt"
    await check_site(active)
    await check_site(False, "workDay")
    cfg = json.loads(await run("connect", "--print", "--explore"))["mcpServers"]["contextvoyage"]
    assert Path(cfg["command"]).samefile(cli.parent / "python")
    params = StdioServerParameters(**cfg, cwd=root, env=env)
    async with (
        stdio_client(params) as streams,
        ClientSession(*streams, read_timeout_seconds=timedelta(seconds=45)) as api,
    ):
        hello = await api.initialize()
        assert hello.serverInfo.name == "contextvoyage"

        async def pair(phase, linked, stale=False):
            local = json.loads(await run("explore", query, "--workspace", str(root)))
            remote = await api.call_tool("contextvoyage_explore", {"query": query})
            assert not remote.isError
            mcp = json.loads(remote.content[0].text)
            for answer in (local, mcp):
                del answer["snapshot_info"]["analyzed_at"]
            assert local == mcp, (language, phase, "CLI and MCP differ")
            phases[phase] = check_answer(local, linked, stale)
            return local["snapshot_info"]["generation"]

        before = await pair("enabled", active)
        write(root, edited, prefix)
        await check_site(False)
        assert before == await pair("edited", active, active)
        await run("refresh")
        await check_site(False)
        removed = await pair("removed", False)
        assert before != removed
        write(root, initial, prefix)
        await run("refresh")
        await check_site(active)
        restored = await pair("restored", active)
        assert restored != removed
        await api.send_ping()
    return {
        "language": language,
        "flag": flag,
        "site": site,
        "doctor_checks": 6,
        "matched_transports": 4,
        "refreshed_same_connection": True,
        "phases": phases,
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("languages", nargs="*")
    opts = parser.parse_args()
    for lang in opts.languages or probes.LANGUAGES:
        assert lang in probes.LANGUAGES
        print(f"Checking {lang}", file=sys.stderr, flush=True)
        with TemporaryDirectory() as directory:
            result = await exercise(opts.cli.resolve(strict=True), Path(directory).resolve(), lang)
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    asyncio.run(main())
