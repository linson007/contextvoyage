"""Compare prompt evidence and rank fusion over fixed parent snapshots without exporting queries."""

import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_context as replay
from benchmarks.benchmark_git_context import history, methods
from contextvoyage import engine
from contextvoyage.git_sources import git

PROJECTS = {
    "commons-math": "2c9da320aff92a6b25b8d0a5e59dda29064edf08",
    "commons-net": "e1687ec4c928db3fd690b248110fbbf890758206",
    "junit4": "890f3c972647de378f25e7271d8fbbd9d3456b79",
    "guava": "2abeecdec218ede74d3e10d1d3931c08d3e37d03",
}


def prompts(subject, body):
    short = re.sub(r"^Merge pull request #\d+ from [^/]+/|\s*\(#\d+\)$", "", subject).strip() or subject
    lines = [
        l.strip()
        for l in body.splitlines()
        if l.strip()
        and not re.match(r"(?i)^(?:[\w-]+-by|change-id|git-svn-id|piperorigin-revid):|^https?://", l.strip())
    ]
    detail = " ".join([short, *lines])[:512]
    tokens = re.findall(r"\b(?:[A-Z]\w*[.#][a-z]\w*|[a-z]\w*[A-Z]\w*)\b", detail)
    return {
        "subject": subject,
        "clean": short,
        "detail": detail,
        "anchor": " ".join(dict.fromkeys(tokens))[:512] or detail,
    }


def fused(rows):
    result = {**rows[0], "system": "fusion"}
    for key in ("ranked_files", "ranked_functions", "ranked_function_sites"):
        scores = {}
        for row in rows:
            for i, entry in enumerate(row[key]):
                scores[entry] = scores.get(entry, 0) + 1 / (10 + i)
        result[key] = sorted(scores, key=lambda x: -scores[x])
    for key in ("latency_ms", "bytes"):
        result[key] = sum(row[key] for row in rows)
    for key in ("retried", "truncated"):
        result[key] = any(row[key] for row in rows)
    return result


def measure(repo, pin, root=None):
    cases = history(repo, pin, 10, 0, source_root=root)
    rows = []
    errors = 0
    changed = {k: 0 for k in ("clean", "detail", "anchor")}
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(Path(tmp) / "index")) as db:
        for sha, parent, subject, files in cases:
            report = engine.index(db, repo, True, code=True, region_chunks=True, pins=[parent])
            errors += bool(report["errors"])
            queries = prompts(subject, git(repo, "show", "-s", "--format=%b", sha).decode(errors="replace"))
            predicted = {}
            for key, q in queries.items():
                if key in changed:
                    changed[key] += q != subject
                with db:
                    case = {"task": "coding", "query": q, "revisions": {"": parent}, "id": sha}
                    for row in replay.retrieve(
                        db, [case], ["planned", "auto-functions"] if key == "detail" else ["planned"]
                    ):
                        label = key if row["system"] == "planned" else "functions"
                        predicted[label] = {**row, "system": label}
            predicted["fusion"] = fused([predicted[k] for k in ("detail", "functions", "anchor")])
            sites = methods(db, repo, parent, sha, files)
            for row in predicted.values():
                row["gold_files"] = files
                if sites:
                    row["gold_function_sites"] = sites
                rows.append(row)
    return {
        "revision": pin,
        "parse_error_parents": errors,
        "changed_inputs": changed,
        "metrics": replay.evaluate(rows, 5),
        "cases": list(replay.per_case(rows, 5)),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    root = p.parse_args().root
    print(
        json.dumps(
            {
                n: measure(root / n, pin, "guava/src/" if n == "guava" else None)
                for n, pin in PROJECTS.items()
            },
            indent=2,
        )
    )
