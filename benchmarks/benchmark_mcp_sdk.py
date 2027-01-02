"""Check an installed wheel using the independent Python MCP client and schema validator.

Requires mcp in the test runner only. Never launch an entry from a supplied project.
"""

import argparse
import asyncio
import json
import os
import subprocess
import tempfile
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path

from benchmarks.benchmark_client_setup import EXPECTED, PROFILES, QUERY, TOOL, caller


async def profile(executable, label, base):
    from jsonschema.validators import validator_for
    from mcp import ClientSession, McpError, StdioServerParameters, stdio_client

    home = base / "home"
    home.mkdir()
    root = base / "my sample"
    env = dict(
        HOME=str(home),
        PATH=os.environ["PATH"],
        XDG_CONFIG_HOME=str(home / "config"),
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        PYTHONNOUSERSITE="1",
    )
    flags, tools = PROFILES[label]

    def run(*args, cwd=root):
        return subprocess.check_output([str(executable), *args], text=True, cwd=cwd, env=env, timeout=60)

    run("sample", str(root), cwd=base)
    run("init", "--yes", "--only", "orders", "--only", "shipping", "--client", "none")
    config = json.loads(run("connect", "--print", *flags))["mcpServers"]["contextvoyage"]
    launch = StdioServerParameters(**config, cwd=root, env=env)
    tool, params = (TOOL, QUERY) if label == "Explore" else ("review_change", {"paths": ["orders/api.py"]})
    async with stdio_client(launch) as streams:
        async with ClientSession(*streams, read_timeout_seconds=timedelta(seconds=30)) as api:
            hello = await api.initialize()
            assert hello.serverInfo.name == "contextvoyage"
            assert hello.capabilities.tools is not None
            await api.send_ping()
            listed = (await api.list_tools()).tools
            assert {t.name for t in listed} == tools and len(listed) == len(tools)
            for item in listed:
                validator = validator_for(item.inputSchema)
                validator.check_schema(item.inputSchema)
                if item.name == tool:
                    validator(item.inputSchema).validate(params)
            try:
                await api.call_tool("contextvoyage_missing", {})
            except McpError as err:
                assert err.error.code == -32602
            else:
                raise AssertionError("Unknown tool should report an invalid argument")
            invalid = await api.call_tool(tool, {"unexpected": True})
            assert invalid.isError
            valid = await api.call_tool(tool, params)
            assert not valid.isError
            assert caller(valid.model_dump(), tool) == EXPECTED
            if label == "Explore":
                cited = root / EXPECTED.split(":")[0]
                cited.write_text("# local edit\n" + cited.read_text())
                stale = await api.call_tool(TOOL, QUERY)
                response = json.loads(stale.content[0].text)
                assert "working_tree_changed" in response["gaps"]
                assert not response["snippets"] and response["source"] == "withheld_stale"
                assert "warehouse" not in str(response)
            await api.send_ping()
    return dict(
        profile=label,
        protocol=hello.protocolVersion,
        schemas_valid=len(listed),
        invalid_call_recovered=True,
        citation=EXPECTED,
        excluded_absent=True,
        stale_source_withheld=True if label == "Explore" else None,
    )


async def run_all(executable):
    rows = []
    for label in PROFILES:
        with tempfile.TemporaryDirectory() as directory:
            rows.append(await profile(executable, label, Path(directory).resolve()))
    return dict(client="mcp", version=version("mcp"), results=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="Trusted installed contextvoyage executable")
    args = parser.parse_args()
    if not __debug__ or not args.executable.is_file():
        parser.error("Use a trusted installation with Python assertions enabled.")
    print(json.dumps(asyncio.run(run_all(args.executable.resolve())), indent=2))
