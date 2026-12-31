"""Offline paired localization replay. Never execute target project code or pass labels to tools."""

import argparse
import hashlib
import json
import random
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from benchmarks import benchmark_context as scoring
from contextvoyage import engine, graph, query_plan, semantic
from contextvoyage.json_util import unique

FIXTURE = Path(__file__).with_name("planner_cases.json")
DIGEST = "4bdde44fbd8a950c40374a217c4a285cd81002f4aed9066b9ea4f6b8133f9791"
ARMS = ("auto", "auto-functions", "context", "planned")


def cases(db, project, prompts):
    seen = set()
    for row in project["cases"]:
        key = row["id"]
        sites = row["gold_function_sites"]
        if not key or key in seen or not sites or len(set(sites)) != len(sites):
            raise ValueError("Missing or duplicate label")
        seen.add(key)
        files = set()
        for site in sites:
            path, decl = site.rsplit("::", 1)
            name, line = decl.rsplit("@", 1)
            if not db.execute(
                "SELECT 1 FROM regions WHERE path=? AND name=? AND start=? AND kind IN ('method','function')",
                (path, name, int(line)),
            ).fetchone():
                raise ValueError(f"Unavailable gold location for {key}")
            files.add(path)
        yield {
            "id": key,
            "query": row["query"] if prompts == "issue" else key.replace("_", " "),
            "task": "coding",
            "revisions": {"": project["revision"]},
            "gold_files": sorted(files),
            "gold_function_sites": sites,
        }


def replay(db, project, prompts, seed, ablate=False):
    rng = random.Random(seed)
    rows = []
    variants = {}
    for case in cases(db, project, prompts):
        arms = list(ARMS)
        rng.shuffle(arms)
        with db:
            rows.extend(scoring.retrieve(db, [case], arms))
        if ablate:
            for signal in query_plan.WEIGHTS:
                # Remove just this fusion vote while holding the shortlist fixed.
                with db, patch.dict(query_plan.WEIGHTS, {signal: 0}):
                    variants.setdefault(signal, []).extend(scoring.retrieve(db, [case], ["planned"]))
    return {
        "metrics": scoring.evaluate(rows),
        "cases": list(scoring.per_case(rows, 5)),
        "recall_without_vote": {
            name: scoring.evaluate(group)[0]["function_sites_recall@5"] for name, group in variants.items()
        },
    }


def compare(projects, prompts, seed):
    """Paired bootstrap within each project, holding the baseline fixed."""
    rng = random.Random(seed)
    scores = {}
    for name, report in projects.items():
        pairs = {}
        for row in report[prompts]["cases"]:
            counts = row["function_sites"]
            pairs.setdefault(row["id"], {})[row["strategy"]] = counts["found"] / counts["targets"]
        scores[name] = list(pairs.values())
    macro = {a: mean(mean(row[a] for row in rows) for rows in scores.values()) for a in ARMS}
    base = max(ARMS[:-1], key=macro.get)
    deltas = [[row["planned"] - row[base] for row in rows] for rows in scores.values()]
    samples = sorted(mean(mean(rng.choices(group, k=len(group))) for group in deltas) for _ in range(2000))
    return {
        "macro_recall": macro,
        "baseline": base,
        "delta": macro["planned"] - macro[base],
        "paired_interval_95": [samples[49], samples[1949]],
    }


def measure(root, vectors=False, seed=42, ablate=False):
    fixture = FIXTURE.read_bytes()
    if hashlib.sha256(fixture).hexdigest() != DIGEST:
        raise ValueError("Frozen question set changed")
    projects = {}
    for name, project in json.loads(fixture, object_pairs_hook=unique).items():
        with closing(sqlite3.connect(":memory:")) as db:
            status = engine.index(
                db,
                root / name,
                True,
                pins=[project["revision"]],
                code=True,
                region_chunks=True,
                embeddings=vectors,
                exclude=("tests", "docs", "examples"),
            )
            graph.restrict(db, ["src/" + name])
            projects[name] = {
                "revision": project["revision"],
                "grant": "src/" + name,
                "parse_errors": len(status["errors"])
                if isinstance(status["errors"], list)
                else status["errors"],
                "issue": replay(db, project, "issue", seed, ablate),
                "test_name": replay(db, project, "test_name", seed),
            }
    return {
        "fixture_sha256": DIGEST,
        "seed": seed,
        "region_chunks": True,
        "k": 5,
        "max_bytes": 8192,
        "model": semantic.REVISION if vectors else None,
        "checksums": semantic.FILES if vectors else {},
        "scope": "Author-mapped development prompts and upstream test identifiers. No independent human adjudication.",
        "comparisons": {kind: compare(projects, kind, seed) for kind in ("issue", "test_name")},
        "projects": projects,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--semantic", action="store_true")
    parser.add_argument("--ablate", action="store_true")
    args = parser.parse_args()
    print(json.dumps(measure(args.root, args.semantic, ablate=args.ablate), indent=2))
