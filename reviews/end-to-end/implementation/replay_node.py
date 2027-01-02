"""Replay all advertised operations through the Node MCP client against a trusted core wheel."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from benchmarks import benchmark_tool_parity as parity
from benchmarks.benchmark_client_setup import PROFILES
from contextvoyage import graph, providers
from tests.test_providers import CALLER, graphify


def run(executable, base):
    home = base / "home"
    home.mkdir()
    root = base / "commerce"
    env = {
        "HOME": str(home),
        "PATH": os.environ["PATH"],
        "XDG_CONFIG_HOME": str(home / "config"),
        "PYTHONNOUSERSITE": "1",
        "PYTHONHASHSEED": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "LANG": "en_US.UTF-8",
    }

    def cli(*args, cwd=root):
        return subprocess.check_output(
            [str(executable), *args], cwd=cwd, env=env, stderr=subprocess.PIPE, text=True, timeout=90
        )

    cli("sample", str(root), cwd=base)
    parity.augment(root)
    cli("init", "--client", "none", "--yes")
    profiles = {
        label: {
            "tools": sorted(tools),
            "config": json.loads(cli("connect", "--print", *flags))["mcpServers"]["contextvoyage"],
        }
        for label, (flags, tools) in PROFILES.items()
    }
    argv = profiles["Full"]["config"]["args"]
    path = Path(argv[argv.index("--db") + 1])
    assert home in path.resolve().parents
    export = base / "synthetic.json"
    export.write_text(json.dumps(graphify()))
    with closing(sqlite3.connect(path)) as db, db:
        providers.ingest(db, "graphify", export, attest=True)
        ref = next(providers.neighbors(db, CALLER, ["graphify"]))["key"]
    params = parity.questions(ref, sha256((root / "orders/api.py").read_bytes()).hexdigest())
    schemas = {v["name"]: v["inputSchema"] for v in graph.TOOLS}
    assert set(params) == set(schemas)
    expected_python = executable.parent / "python"
    assert Path(profiles["Full"]["config"]["command"]).samefile(expected_python)
    command = profiles["Full"]["config"]["command"]
    worker = Path(__file__).resolve().with_name("replay_node.cjs")
    data = json.dumps({"profiles": profiles, "params": params, "schemas": schemas})
    checks = json.loads(
        subprocess.check_output(
            ["node", worker, command],
            cwd=root,
            env=dict(env, NODE_PATH=os.environ.get("NODE_PATH", "")),
            input=data,
            text=True,
            timeout=200,
        )
    )
    trials = checks.pop("replies")
    summary = {}
    for label, reply in trials.items():
        answers = reply["answers"]
        assert sorted(answers) == profiles[label]["tools"]
        assert reply["invalid_arguments"] == len(answers)
        for name, answer in answers.items():
            # Explore uses workspace-bound citation checks. Full uses a direct index.
            prefix = ["--db", str(path)] if label != "Explore" else []
            suffix = ["--workspace", str(root)] if label == "Explore" else []
            args = parity.argv(name, schemas[name], params[name])
            try:
                expected = json.loads(cli(*prefix, *args, *suffix))
            except subprocess.CalledProcessError as exc:
                assert (
                    name == "discover" and exc.returncode == 2 and "No visible semantic vectors" in exc.stderr
                )
                expected = {"diagnostic": "vectors unavailable"}
            assert parity.comparable(answer) == parity.comparable(expected), (
                label,
                name,
                parity.different_fields(answer, expected),
            )
            if name == "contextvoyage_explore":
                assert [(r["path"], r["line"]) for r in answer["evidence"]] == [
                    ("orders/tests/test_cancel.py", 4)
                ]
        summary[label] = {
            "protocol": reply["protocol"],
            "schemas": len(answers),
            "equal": sorted(answers),
            "extra_field_rejected": reply["invalid_arguments"],
            "unknown_tool_rejected": True,
            "ping_after_errors": True,
        }
    return dict(
        **checks,
        profiles=summary,
        maximum_pending=6,
        ignored=["snapshot_info.analyzed_at"],
        expected_core_diagnostic=["discover"],
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    opts = parser.parse_args()
    with TemporaryDirectory() as tmp:
        print(json.dumps(run(opts.cli.resolve(), Path(tmp).resolve()), indent=2))
