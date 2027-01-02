"""Compare literal Git retrieval with Explore in eight languages. No tasks execute.

Take one response for each symbol using persistent stdio sessions. Credit a
visible line only when file, line number and text match the frozen source.
Keep explicit pointers separate. Negative tasks are ungraded. Returning
source on a negative task is not a claim that a real caller exists.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import random
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmarks import benchmark_blind_search as blind
from benchmarks import benchmark_caller_matrix as grid
from benchmarks import benchmark_explore as mcp

PIN = "f9764eac8055fd3ce6bcde00e0dff918876a88517e96304a2c6d2793705a53e6"
SEED = 4508
ARMS = ("literal", "codegraph", "contextvoyage", "compiler")


def fixtures():
    data = [(lang, aux, *grid.fixture(lang, holdout=aux)) for lang in grid.LANGUAGES for aux in (False, True)]
    if hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest() != PIN:
        raise ValueError("Language fixture changed. Review before repeating.")
    return data


def catalog():
    result = {}
    for lang, aux, files, labels in fixtures():
        for name, case in labels.items():
            key = (lang, aux, name)
            result[key] = {f"{p}:{n}": files[p].splitlines()[n - 1].strip() for p, n in case["sites"]}
    return result


def prepare(stack, base, arm, lang, files, cli, cg, encoder):
    root, env = blind.guided.checkout(base, files)
    env.update(
        DO_NOT_TRACK="1",
        CODEGRAPH_TELEMETRY="0",
        CODEGRAPH_NO_DAEMON="1",
        XDG_CACHE_HOME=str(base / "cache"),
        GOCACHE=os.environ.get("GOCACHE", str(base / "gocache")),
        GOPROXY="off",
        GOWORK="off",
        GOTOOLCHAIN="local",
    )
    if os.environ.get("JAVA_HOME"):
        env["JAVA_HOME"] = os.environ["JAVA_HOME"]
    if arm == "literal":

        def grep(_, symbol):
            return subprocess.check_output(
                ["git", "grep", "-n", "--no-color", "-F", "-e", symbol, "--", "."],
                text=True,
                cwd=root,
                env=env,
                timeout=30,
            ).rstrip("\n")

        version = subprocess.check_output(["git", "--version"], env=env, text=True).strip()
        return grep, dict(build_ms=0, session_ms=0, schema_tokens=0, version=version)
    if arm == "codegraph":
        build = [cg, "init", "--local-only"]
        server = [cg, "serve", "--mcp", "--no-watch", "--no-telemetry", "--path", root]
        tool = "codegraph_explore"
    else:
        launch = [cli, "--db", str(base / "data.sqlite")]
        build = [*launch, "index", root, "--code", "--region-chunks"]
        if arm == "compiler":
            build.append("--" + grid.COMPILERS[lang])
        server = [*launch, "serve", "--explore"]
        tool = "contextvoyage_explore"
    start = perf_counter()
    raw = subprocess.check_output(build, cwd=root, env=env, stderr=subprocess.PIPE, text=True, timeout=120)
    elapsed = (perf_counter() - start) * 1000
    if arm != "codegraph":
        assert not json.loads(raw)["errors"]
    start = perf_counter()
    api, version = stack.enter_context(mcp.session(server, root, env, root))
    tools = api.send(2, "tools/list", {})["tools"]
    assert [t["name"] for t in tools] == [tool]
    if arm == "codegraph" and version != mcp.CODEGRAPH:
        raise ValueError("Wrong CodeGraph version")
    ready = (perf_counter() - start) * 1000
    setup = dict(
        build_ms=round(elapsed, 2),
        session_ms=round(ready, 2),
        schema_tokens=len(encoder.encode_ordinary(blind.pack(tools))),
        version=version,
    )

    def ask(i, symbol):
        answer = api.send(i, "tools/call", dict(name=tool, arguments={"query": f"Who calls {symbol}?"}))
        if answer.get("isError"):
            raise RuntimeError("Tool error")
        return "\n".join(item["text"] for item in answer["content"])

    return ask, setup


def normalize(arm, body):
    if arm == "literal":
        return blind.normalize(body, "git")
    if arm == "codegraph":
        # Every source extension in the grid is eligible, including mixed-case paths.
        refs = {
            f"{path}:{n}"
            for path, n in re.findall(
                r"([\w./-]+\.(?:go|cs|kt|rs|ts|js|java|py)):(?: \w+:)?(\d+)(?!\d)", body
            )
        }
        return mcp.source_lines(body, codegraph=True), refs
    return blind.normalize(body, "contextvoyage")


def summary(rows):
    gold = catalog()
    counters = Counter((r["language"], r["holdout"], r["symbol"], r["arm"]) for r in rows)
    assert counters == Counter(
        (*key, arm) for key in gold for arm in ARMS if arm != "compiler" or key[0] in grid.COMPILERS
    )
    for r in rows:
        expected = gold[r["language"], r["holdout"], r["symbol"]]
        assert r["required"] == len(expected)
        assert set(r["missing"]) <= expected.keys() and r["cited_or_shown"] == len(expected) - len(
            r["missing"]
        )
        assert 0 <= r["shown"] <= r["cited_or_shown"]
        assert r["complete"] == ((not r["missing"]) if expected else None)
        assert r["text_complete"] == ((r["shown"] == len(expected)) if expected else None)
    result = {}
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        positive = [r for r in group if r["required"]]
        successful = [r for r in group if "error" not in r]
        result[arm] = dict(
            tasks=len(group),
            positive=len(positive),
            ungraded=len(group) - len(positive),
            errors=len(group) - len(successful),
            reached=sum(r["complete"] for r in positive),
            shown=sum(r["text_complete"] for r in positive),
            shown_by_language={
                k: sum(r["text_complete"] for r in positive if r["language"] == k)
                for k in sorted({r["language"] for r in positive})
            },
            median_tokens=median(r["tokens"] for r in successful) if successful else None,
            total_tokens=sum(r["tokens"] for r in successful),
            median_ms=median(r["ms"] for r in successful) if successful else None,
            median_lines=median(r["lines"] for r in successful) if successful else None,
        )
    return result


def compare(cli, cg):
    import tiktoken

    encoder = tiktoken.get_encoding("o200k_base")
    gold = catalog()
    rng = random.Random(SEED)
    identities = {}
    observations = []
    setup = []
    for lang, aux, files, tasks in fixtures():
        print(f"Checking {lang} holdout={aux}", file=sys.stderr, flush=True)
        arms = list(ARMS if lang in grid.COMPILERS else ARMS[:-1])
        rng.shuffle(arms)
        reads = {}
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            for arm in arms:
                try:
                    base = Path(tmp).resolve() / arm
                    reads[arm], data = prepare(stack, base, arm, lang, files, cli, cg, encoder)
                except (subprocess.SubprocessError, RuntimeError, TimeoutError, EOFError) as error:
                    data = dict(error=type(error).__name__)
                setup.append(dict(language=lang, holdout=aux, arm=arm, **data))
            names = list(tasks)
            rng.shuffle(names)
            for i, name in enumerate(names, 3):
                rng.shuffle(arms)
                for arm in arms:
                    key = rng.getrandbits(128)
                    try:
                        start = perf_counter()
                        if arm not in reads:
                            raise RuntimeError("Setup failed")
                        body = reads[arm](i, name)
                        ms = round(1000 * (perf_counter() - start), 3)
                        lines, pointers = normalize(arm, body)
                        cost = dict(ms=ms, tokens=len(encoder.encode_ordinary(body)), lines=len(lines))
                    except (subprocess.SubprocessError, RuntimeError, TimeoutError, EOFError) as error:
                        lines, pointers = {}, set()
                        cost = dict(error=type(error).__name__)
                    observations.append((key, lines, pointers, gold[lang, aux, name]))
                    identities[key] = dict(language=lang, holdout=aux, symbol=name, arm=arm, **cost)
    rng.shuffle(observations)
    results = {key: blind.grade(lines, pointers, expected) for key, lines, pointers, expected in observations}
    rows = [dict(**info, **results[key]) for key, info in identities.items()]
    return dict(
        manifest=PIN, tokenizer="o200k_base", seed=SEED, summary=summary(rows), setup=setup, trials=rows
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("cg", type=Path)
    args = parser.parse_args()
    report = compare(args.cli.resolve(strict=True), args.cg.resolve(strict=True))
    print(json.dumps(report, separators=(",", ":")))
    if any(r["errors"] for r in report["summary"].values()):
        raise SystemExit("Some requests failed")
