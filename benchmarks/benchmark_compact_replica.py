"""Compare two published replicas built from the same disposable Git workspaces.

The optional --older checkout runs trusted Python code in a separate process.
Only the synthetic read-only replicas are passed to it. Close each reader before
moving to the next grant. Exclude grant preparation from warm search latency
and report it separately. No input databases or output directories are accepted.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from itertools import zip_longest
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from benchmarks.benchmark_word_storage import populate
from contextvoyage import engine, graph, planning, publish_index as publisher

GRANTS = {
    "unscoped": [],
    "folder": ["app0", "app1"],
    "nested": ["app0/src"],
    "missing": ["absent"],
}
READ = "SELECT path,term,node FROM words ORDER BY path,term,node"
PREVIOUS = """
import json, sys
from pathlib import Path
from contextvoyage import engine, graph, publish_index
assert Path(engine.__file__).resolve().parent.parent == Path.cwd()
grants, queries = json.load(sys.stdin)
rows = []
for allowed in grants:
    db = publish_index.reader(Path(sys.argv[1]))
    engine.require_current_index(db)
    graph.restrict(db, allowed)
    db.execute("BEGIN")
    rows.append([graph.search(db, query) for query in queries])
    db.close()
print(json.dumps(rows))
"""


def fixture(root, files, work):
    populate(root, work, files)
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    for i, checkout in enumerate(sorted(root.iterdir())):
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{1700000000 + i} +0000"
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org"]
        for args in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-qm", "fixture"]):
            subprocess.run(git + args, cwd=checkout, check=True, env=env)


def build(folder, files, work):
    root = folder / "source"
    shard = folder / "input.sqlite"
    fixture(root, files, work)
    with closing(sqlite3.connect(shard)) as db:
        code = work == "regions"
        info = engine.index(db, root, git_mode=True, code=code, region_chunks=code)
        assert not info["errors"] and info["reindexed"] == files, info
    paths = [folder / "ordinary.sqlite", folder / "compact.sqlite"]
    builds = {}
    for path in paths:
        start = perf_counter_ns()
        compact = path == paths[1]
        assert publisher.publish(path, [shard], strict=True, compact_words=compact) == 10
        if not compact:
            # Neither side should benefit from measuring free pages on the other.
            with closing(sqlite3.connect(path)) as db:
                db.execute("VACUUM")
        builds[path.stem] = dict(
            bytes=path.stat().st_size, publish_ms=round((perf_counter_ns() - start) / 1e6, 2)
        )
    return paths, builds


def snapshot(db, work, missing):
    # Use actual tool dispatch. Preserve the revision, digest, scope and warnings.
    requests = [
        ("contextvoyage_explore", {"query": "100 120", "source": "none"}),
        ("explore_dependencies", {"query": "100 120"}),
        ("list_files", {"query": "unit100"}),
    ]
    if not missing:
        requests.append(("impact_summary", {"path": "app0/src/unit100.py"}))
    if work == "regions":
        requests.append(("search_code", {"query": "fee_100"}))
    results = []
    for tool, args in requests:
        result = graph.run(db, tool, **args)
        info = result["snapshot_info"]
        generation = info.pop("generation")
        assert generation and info.pop("analyzed_at")
        if tool == "impact_summary":
            assert result["analysis"].pop("generation") == generation
        results.append(result)
    return results


def parity(dbs, work, label, queries):
    # Check each triple, not just a row count or an example result.
    streams = [db.execute(READ) for db in dbs]
    rows = 0
    for left, right in zip_longest(*streams):
        assert left == right, (label, left, right)
        rows += 1
    assert bool(rows) == (label != "missing")
    expected, actual = (snapshot(db, work, label == "missing") for db in dbs)
    assert expected == actual, (label, [i for i, (a, b) in enumerate(zip(expected, actual)) if a != b])
    for query in queries:
        assert planning.ranked(dbs[0], query, "native") == planning.ranked(dbs[1], query, "native")
    original, compact = ([graph.search(db, q) for q in queries] for db in dbs)
    assert original == compact and (label != "missing" or not any(original))
    return original, dict(word_rows=rows, tool_responses=len(actual), rank_checks=len(queries))


def timed(lookup, count):
    expected = lookup(0)
    assert expected
    order = [0, 1]
    rng = random.Random(52)
    samples = [[], []]
    for i in range(5 + count):
        rng.shuffle(order)
        for idx in order:
            start = perf_counter_ns()
            result = lookup(idx)
            elapsed = perf_counter_ns() - start
            assert result == expected, (result, expected)
            if i >= 5:
                samples[idx].append(elapsed)

    def stats(values):
        p95 = sorted(values)[math.ceil(len(values) * 0.95) - 1]
        return dict(p50_us=median(values) / 1000, p95_us=p95 / 1000)

    a, b = map(stats, samples)
    delta = 100 * (b["p95_us"] / a["p95_us"] - 1)
    return dict(count=count, ordinary=a, compact=b, delta_p95_percent=round(delta, 3))


def first_search(paths, allowed, query):
    """New SQLite readers, with the OS file cache warm. Include authorization and close."""

    def lookup(idx):
        with closing(publisher.reader(paths[idx])) as db:
            engine.require_current_index(db)
            graph.restrict(db, allowed)
            db.execute("BEGIN")
            return graph.search(db, query)

    return timed(lookup, 30)


def measure(paths, work, repeats, older=None):
    terms = dict(rare="100 120", common="fee buy", mixed="price 140")
    if work == "contracts":
        terms.update(common="inventory ready", mixed="sku 140")
    queries = [
        *terms.values(),
        "101 109",
        "100 100",
        "100",
        "fee",
        "stock warehouse",
        "absent nowhere",
        " ".join(str(n) for n in range(100, 117)),
    ]
    setups = {}
    cases = {}
    connections = {}
    proofs = {}
    answers = []
    for label, allowed in GRANTS.items():
        with closing(publisher.reader(paths[0])) as ordinary, closing(publisher.reader(paths[1])) as compact:
            dbs = [ordinary, compact]
            setup = {}
            for db, path in zip(dbs, paths):
                engine.require_current_index(db)
                start = perf_counter_ns()
                graph.restrict(db, allowed)
                setup[path.stem] = round((perf_counter_ns() - start) / 1e6, 3)
                db.execute("BEGIN")
            setups[label] = setup
            answer, proofs[label] = parity(dbs, work, label, queries)
            answers.append(answer)
            if label != "missing":
                for kind, query in terms.items():
                    count = max(1000, repeats) if kind == "rare" else repeats
                    case = timed(lambda idx: graph.search(dbs[idx], query), count)
                    case["passed"] = case["compact"]["p95_us"] <= case["ordinary"]["p95_us"] * 1.1
                    cases[label + "_" + kind] = case
        if label != "missing":
            connections[label] = first_search(paths, allowed, terms["rare"])
    if older:
        for path in paths:
            output = subprocess.check_output(
                [sys.executable, "-E", "-c", PREVIOUS, str(path)],
                cwd=older,
                input=json.dumps([list(GRANTS.values()), queries]),
                text=True,
            )
            assert json.loads(output) == answers
    return dict(
        setup_ms=setups, cases=cases, first_search=connections, parity=proofs, older_verified=bool(older)
    )


def benchmark(work, files, repeats, older=None):
    with tempfile.TemporaryDirectory() as temp:
        paths, builds = build(Path(temp).resolve(), files, work)
        measurements = measure(paths, work, repeats, older)
    saving = 100 * (1 - builds["compact"]["bytes"] / builds["ordinary"]["bytes"])
    failed = [key for key, row in measurements["cases"].items() if not row["passed"]]
    return dict(
        workload=work,
        files=files,
        builds=builds,
        saving_percent=round(saving, 3),
        failed_latency=failed,
        passed=not failed and saving >= 20,
        **measurements,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=3000)
    parser.add_argument("--repeats", type=int, default=150)
    parser.add_argument("--older", type=Path, help="Trusted earlier checkout for cross-version reads")
    mixes = ("graph", "regions", "contracts")
    parser.add_argument("--workloads", choices=mixes, nargs="+", default=mixes)
    args = parser.parse_args()
    if args.files < 150 or args.repeats < 1 or not __debug__:
        parser.error("Use at least 150 files, positive repetitions and enabled assertions")
    for work in args.workloads:
        print(json.dumps(benchmark(work, args.files, args.repeats, args.older)), flush=True)
