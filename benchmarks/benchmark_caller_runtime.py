"""Check direct-call predictions against executed, instrumented copies of the fixed grid.

--run executes only the pinned generated examples. The graph is built on original
unmodified inputs. There is no argument for another source tree or command.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from benchmarks import benchmark_caller_matrix as grid
from benchmarks.benchmark_csharp_static import IMAGE
from contextvoyage import engine, graph

PIN = "04738c9b2c2e849ef16fd0a2416bbb4fcb3a36d5cba18b8e52116444e4c6eab9"
TSC = Path(__file__).resolve().parents[1] / "contextvoyage/compiler/node_modules/typescript/bin/tsc"


def fingerprint():
    data = [
        grid.fixture(ext, second, edited)[0]
        for ext in grid.LANGUAGES
        for second in (False, True)
        for edited in (False, True)
    ]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def write(root, files):
    for path, body in files.items():
        full = root / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(body, encoding="utf8")


def prepare(ext, original):
    """Instrument function entry on a second copy. Keep all original line numbers."""
    files = original.copy()
    target, caller = list(files)[:2]
    begin = {
        "py": 'print("{}"); ',
        "java": 'System.out.println("{}"); ',
        "cs": 'System.Console.WriteLine("{}"); ',
        "go": 'println("{}"); ',
        "kt": 'println("{}"); ',
        "ts": 'console.log("{}"); ',
        "js": 'console.log("{}"); ',
        "rs": 'println!("{}"); ',
    }[ext]
    names, starts = [], {}
    for path in (target, caller):
        lines = files[path].splitlines()
        for n, line in enumerate(lines[:-1]):
            match = re.match(
                r"^\s*(?:def|(?:export )?function|func|fun|pub fn|public static int) (\w+)\(", line
            )
            if not match:
                continue
            name = match[1]
            indent = len(lines[n + 1]) - len(lines[n + 1].lstrip())
            if path == target:
                names.append(name)
                tag = "CALLEE " + name
            else:
                starts[name] = (caller, n + 2)
                tag = "ENTER " + name
            lines[n + 1] = " " * indent + begin.format(tag) + lines[n + 1].lstrip()
        files[path] = "\n".join(lines) + "\n"
    container = caller.split(".")[0] + "." if ext in ("java", "cs") else ""
    script = "".join(f"{container}{name}(3);\n" for name in starts)
    if ext in ("js", "ts", "py"):
        files[caller] += "\n" + script
        if ext == "js":
            files["package.json"] = '{"type":"module"}'
    elif ext == "rs":
        files[caller] += "\nfn main() {\n" + script + "}\n"
    else:
        prelude = {
            "go": 'package billing\nimport "testing"\nfunc TestCalls(t *testing.T) {\n',
            "java": "class Probe { public static void main(String[] args) {\n",
            "cs": "class Probe { public static void Main() {\n",
            "kt": "fun main() {\n",
        }[ext]
        files["probe_test.go" if ext == "go" else "Probe." + ext] = (
            prelude + script + ("}}\n" if ext in ("java", "cs") else "}\n")
        )
    return files, caller, starts, names


def observe_runtime(root, ext, caller):
    env = {
        k: v
        for k, v in os.environ.items()
        if k in ("PATH", "JAVA_HOME", "GOCACHE", "GOROOT", "LANG", "SYSTEMROOT")
    }
    env.update(HOME=str(root), GOENV="off", GOWORK="off", GOPROXY="off", GOTOOLCHAIN="local", CGO_ENABLED="0")

    def run(*args):
        return subprocess.check_output(
            args,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
        )

    if ext == "py":
        return run(sys.executable, "-E", "-S", caller)
    if ext == "java":
        run("javac", "-proc:none", *sorted(root.glob("*.java")))
        return run("java", "-cp", ".", "Probe")
    if ext == "kt":
        run("kotlinc", *sorted(root.glob("*.kt")), "-include-runtime", "-d", "runner.jar")
        return run("java", "-jar", "runner.jar")
    if ext == "go":
        return run("go", "test", "-count=1", "-v", ".")
    if ext == "rs":
        run("rustc", "--edition=2021", caller, "-o", "runner")
        return run("./runner")
    if ext == "ts":
        run("node", TSC, "--target", "es2022", "--module", "commonjs", caller)
        return run("node", str(Path(caller).with_suffix(".js")))
    if ext == "js":
        return run("node", caller)
    if ext != "cs":
        raise ValueError(ext)
    root.chmod(0o755)
    for f in root.glob("*.cs"):
        f.chmod(0o644)
    # Only this newly generated fixture is mounted, read only, without credentials.
    return subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network=none",
            "--read-only",
            "--user=65534:65534",
            "--cap-drop=ALL",
            "--tmpfs=/tmp:exec,size=256m,mode=1777",
            "--env=HOME=/tmp/cli",
            "--env=DOTNET_CLI_TELEMETRY_OPTOUT=1",
            "--env=DOTNET_NOLOGO=1",
            "--mount",
            f"type=bind,source={root},target=/fixture,readonly",
            IMAGE,
            "sh",
            "-ec",
            """cd /tmp
            bin=$(echo /usr/share/dotnet/sdk/8.*/Roslyn/bincore)
            for ref in /usr/share/dotnet/packs/Microsoft.NETCore.App.Ref/8.*/ref/net8.0/*.dll
            do echo "-r:$ref"; done > refs.rsp
            dotnet "$bin/csc.dll" -nologo -noconfig -out:Probe.dll @refs.rsp /fixture/*.cs
            dotnet exec --runtimeconfig "$bin/csc.runtimeconfig.json" Probe.dll""",
        ],
        stdin=subprocess.DEVNULL,
        text=True,
        timeout=120,
    )


def trace(output, starts, names):
    current = None
    history, observed = [], defaultdict(list)
    for line in output.splitlines():
        if line.startswith("ENTER "):
            current = line[6:]
            history.append(current)
        if line.startswith("CALLEE "):
            label = line[7:]
            if label not in names or current not in starts:
                raise ValueError("Bad runtime event")
            observed[label].append(starts[current])
    if history != list(starts):
        raise ValueError("Not all callers ran exactly once")
    return observed


def assess(ext, second, edited):
    if fingerprint() != PIN:
        raise ValueError("The source grid changed")
    original, _ = grid.fixture(ext, second, edited)
    instrumented, caller, starts, names = prepare(ext, original)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        write(root, instrumented)
        output = observe_runtime(root, ext, caller)
        observed = trace(output, starts, names)
    if sum(map(len, observed.values())) != len(starts) // (2 if edited else 1):
        raise ValueError("Unexpected runtime call count")
    errors = []
    with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
        root = Path(tmp).resolve()
        write(root, original)
        option = {"kt": "kotlin", **grid.COMPILERS}.get(ext)
        result = engine.index(db, root, code=True, **({option: True} if option else {}))
        if result["errors"]:
            raise ValueError(result["errors"])
        for name in names:
            answer = graph.run(db, "contextvoyage_explore", query=name, sites="callers")
            actual = [(edge["path"], edge["line"]) for edge in answer["evidence"]]
            expected = sorted(observed.get(name, []))
            good = (
                sorted(actual) == expected
                and sorted(row["at"] for row in answer["sites"]) == sorted(f"{p}:{n}" for p, n in expected)
                and all(
                    edge["relation"] == grid.RELATIONS[ext]
                    and edge["digest"] == hashlib.sha256(original[edge["path"]].encode()).hexdigest()
                    for edge in answer["evidence"]
                )
            )
            if not good:
                errors.append(
                    {"name": name, "expected": expected, "observed": actual, "status": answer["status"]}
                )
    return {
        "language": ext,
        "holdout": second,
        "edited": edited,
        "callers_run": len(starts),
        "declarations": len(names),
        "called": len(observed),
        "silent": len(names) - len(observed),
        "trace_sha256": hashlib.sha256(json.dumps(observed, sort_keys=True).encode()).hexdigest(),
        "errors": errors,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Execute the fixed synthetic grid locally")
    parser.add_argument("--languages", nargs="+", choices=grid.LANGUAGES, default=grid.LANGUAGES)
    args = parser.parse_args()
    if fingerprint() != PIN:
        parser.error("unexpected fixture content")
    if not args.run:
        print("Inputs verified. Use --run with the local compilers and the cached .NET 8 SDK image.")
    else:
        failed = False
        for language in args.languages:
            for holdout in (False, True):
                for changed in (False, True):
                    try:
                        row = assess(language, holdout, changed)
                    except subprocess.CalledProcessError as exc:
                        if exc.output:
                            print(exc.output[-1500:], file=sys.stderr)
                        raise
                    print(json.dumps(row), flush=True)
                    failed |= bool(row["errors"])
        if failed:
            raise SystemExit("Runtime and graph differed.")
