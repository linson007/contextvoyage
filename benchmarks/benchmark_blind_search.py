"""Blind, rule-scored search comparison on frozen materialized source snapshots.

Adapters normalize first answers to file-qualified source and numeric pointers.
The grader gets neither product names, result order, prompt sizes nor latency.
This is not a blinded human trial. No model participates in the grading.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import subprocess
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter
from types import SimpleNamespace

from benchmarks import agent_tasks as corpus, benchmark_explore as replay
from benchmarks import benchmark_evidence_sites as sites, benchmark_guided_tasks as guided
from benchmarks.benchmark_coding_tasks import LAUNCH, PIN, Trial, pack, write


def normalize(text, vendor):
    lines = {}
    pointers = set()
    if vendor == "git_context":
        for row in text.splitlines():
            site, content = row.split(" ", 1)
            lines[site] = content.strip()
    elif vendor == "git":
        for row in text.splitlines():
            path, number, content = row.split(":", 2)
            lines[path + ":" + number] = content.strip()
    else:
        lines = replay.source_lines(text, codegraph=vendor == "codegraph")
        if vendor == "contextvoyage":
            pointers.update(f"{row['path']}:{row['line']}" for row in replay.pointers(json.loads(text)))
        else:
            # Parse pointers without consulting the expected answers.
            for path, number in re.findall(r"([\w./-]+\.(?:py|sql)):(?: \w+:)?([0-9]+)(?!\d)", text):
                pointers.add(path + ":" + number)
    return lines, pointers


def grade(lines, pointers, expected):
    shown = {site for site, content in expected.items() if lines.get(site) == content}
    reached = shown | (set(expected) & pointers)
    return dict(
        required=len(expected),
        shown=len(shown),
        cited_or_shown=len(reached),
        missing=sorted(set(expected) - reached),
        complete=reached == set(expected) if expected else None,
        text_complete=shown == set(expected) if expected else None,
    )


def prepare(base, vendor, state, cg, files=None):
    if files is None:
        base.mkdir()
        trial = Trial(base, "partial" if state == "partial" else "saved", indexed=False)
    else:
        root, env = guided.checkout(base, files)
        trial = SimpleNamespace(root=root, env=env)
    root = trial.root
    trial.env.update(
        DO_NOT_TRACK="1",
        CODEGRAPH_TELEMETRY="0",
        CODEGRAPH_NO_DAEMON="1",
        XDG_CACHE_HOME=str(base / "home/cache"),
    )
    command = [*LAUNCH, "--db", str(base / "graph.sqlite")]

    def build(edit):
        args = (
            ([cg, "sync"] if edit else [cg, "init", "--local-only"])
            if vendor == "codegraph"
            else [*command, "index", root, "--code", "--region-chunks"]
        )
        start = perf_counter()
        if vendor not in ("git", "git_context"):
            raw = subprocess.check_output(
                args, cwd=root, env=trial.env, stderr=subprocess.DEVNULL, timeout=90
            )
            if vendor == "contextvoyage":
                assert not json.loads(raw)["errors"]
        return round((perf_counter() - start) * 1000, 2)

    cold = build(False)
    changes = corpus.changes(state) if files is None else {}
    write(root, changes)
    update = build(True) if changes else None
    if vendor == "codegraph":
        command = [cg, "serve", "--mcp", "--no-watch", "--no-telemetry", "--path", root]
    else:
        command += ["serve", "--explore"]
    return trial, command, dict(index_ms=cold, update_ms=update)


def first(vendor, prepared, task, encoder):
    trial, command, _ = prepared
    start = perf_counter()
    discovery = 0
    if vendor in ("git", "git_context"):
        rows = (
            trial.native(task, "grep") if vendor == "git" else guided.git_context(trial.root, trial.env, task)
        )
        text = "\n".join(rows)
        version = subprocess.check_output(["git", "--version"], text=True).strip()
    else:
        with replay.session(command, trial.root, trial.env, trial.root) as (client, version):
            if vendor == "codegraph" and version != replay.CODEGRAPH:
                raise ValueError("Unexpected CodeGraph version")
            tools = client.send(2, "tools/list", {})["tools"]
            discovery = len(encoder.encode_ordinary(pack(tools)))
            tool = vendor + "_explore"
            assert tool in [t["name"] for t in tools]
            result = client.send(3, "tools/call", dict(name=tool, arguments=dict(query=task.query)))
            text = "\n".join(item["text"] for item in result["content"])
    elapsed = round((perf_counter() - start) * 1000, 2)
    normalized = normalize(text, vendor)
    return normalized, dict(
        version=version,
        answer_tokens=len(encoder.encode_ordinary(text)),
        schema_tokens=discovery,
        ms=elapsed,
        shown_lines=len(normalized[0]),
        pointers=len(normalized[1]),
    )


def cases(extended):
    if extended:
        if sites.tasks.fingerprint() != sites.PIN:
            raise ValueError("Site fixtures changed")
        for index, (domain, *_) in enumerate(sites.tasks.DOMAINS):
            files, tasks = sites.tasks.fixture(index)
            yield domain, files, files, [(domain + "." + task.key, task, task.sites) for task in tasks]
    else:
        if corpus.fingerprint() != PIN:
            raise ValueError("Task corpus changed")
        for state in dict.fromkeys(t.state for t in corpus.TASKS):
            materialized = corpus.sources(state)
            materialized.update(corpus.changes(state))
            tasks = [(t.key, t, t.expected) for t in corpus.TASKS if t.state == state]
            yield state, None, materialized, tasks


def run(cg, *, extended=False):
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    rng = random.Random(270101)
    vendors = ["codegraph", "contextvoyage", "git_context" if extended else "git"]
    blinded = []
    identities = {}
    results = []
    builds = {}
    versions = {}
    for state, files, materialized, tasks in cases(extended):
        with tempfile.TemporaryDirectory() as tmp:
            rng.shuffle(vendors)
            arms = {k: prepare(Path(tmp).resolve() / k, k, state, cg, files) for k in vendors}
            builds[state] = {k: row[-1] for k, row in arms.items()}
            for label, task, required in tasks:
                expected = {}
                for site in required:
                    name, line = site.rsplit(":", 1)
                    expected[site] = materialized[name].splitlines()[int(line) - 1].strip()
                rng.shuffle(vendors)
                for vendor in vendors:
                    key = rng.getrandbits(128)
                    try:
                        (lines, positions), cost = first(vendor, arms[vendor], task, enc)
                        versions[vendor] = cost.pop("version")
                    except (RuntimeError, TimeoutError, subprocess.SubprocessError, EOFError) as error:
                        lines, positions = {}, set()
                        cost = {"error": type(error).__name__}
                    blinded.append((key, lines, positions, expected))
                    identities[key] = (label, vendor, cost)
    rng.shuffle(blinded)
    scored = {key: grade(lines, pointers, expected) for key, lines, pointers, expected in blinded}
    for key, (task, vendor, cost) in identities.items():
        results.append(dict(task=task, arm=vendor, **cost, **scored[key]))
    totals = {}
    for vendor in vendors:
        rows = [row for row in results if row["arm"] == vendor]
        positive = [r for r in rows if r["required"]]
        totals[vendor] = dict(
            tasks=len(rows),
            positive=len(positive),
            ungraded_abstentions=len(rows) - len(positive),
            complete=sum(r["complete"] for r in positive),
            text_complete=sum(r["text_complete"] for r in positive),
            **{key: sum(r[key] for r in positive) for key in ("required", "shown", "cited_or_shown")},
            failures=[r["task"] for r in positive if not r["complete"]],
            tool_errors=sum("error" in r for r in rows),
            median_tokens=median(r["answer_tokens"] for r in rows if "answer_tokens" in r),
            median_schema_tokens=median(r["schema_tokens"] for r in rows if "schema_tokens" in r),
            median_ms=round(median(r["ms"] for r in rows if "ms" in r), 2),
        )
    tree = hashlib.sha256()
    for file in sorted((replay.ROOT / "contextvoyage").rglob("*.py")):
        if "node_modules" not in file.parts:
            tree.update(file.relative_to(replay.ROOT).as_posix().encode() + b"\0" + file.read_bytes() + b"\0")
    return dict(
        corpus_sha256=sites.PIN if extended else PIN,
        python_tree_sha256=tree.hexdigest(),
        versions=versions,
        summary=totals,
        tokenizer="o200k_base",
        builds=builds,
        trials=results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codegraph", type=Path, required=True)
    parser.add_argument(
        "--sites",
        action="store_true",
        help="Use the separate 60-task manifest and Git with three context lines.",
    )
    args = parser.parse_args()
    print(json.dumps(run(args.codegraph.resolve(strict=True), extended=args.sites), indent=2))
