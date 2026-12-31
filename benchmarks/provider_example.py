"""Export aggregate counts from the fictional, curated five-repository benchmark for the site."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from benchmarks.benchmark_providers import QUESTION, WMS
from contextvoyage import graph


def example(lab, *, typescript=False):
    stats = json.loads((lab / "results.json").read_text())
    if stats["fixture"] != "curated" or stats["typescript"] != typescript:
        raise ValueError("Expected a curated lab with the requested compiler setting")
    result = {}
    with closing(sqlite3.connect((lab / "index.sqlite").resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for mode in ("native", "native+graphify", "native+repowise", "combined"):
            plan = graph.run(
                db,
                "plan_business_change",
                requirement=QUESTION,
                conditions=["paid", "before_dispatch"],
                mode=mode,
            )
            if plan["truncated"] or [r["endpoint"] for r in plan["blockers"]] != [WMS]:
                raise ValueError("Unexpected cancellation plan")
            counts = Counter(row["provider"] for row in plan["evidence"])
            result[mode] = {
                "relationships": len(plan["relationships"]),
                "citations": len(plan["evidence"]),
                "graphify": counts["graphify"],
                "repowise": counts["repowise"],
                "files": len(plan["affected_files"]),
                "unknowns": len(plan["unknowns"]),
                "carrier_check": "url:https://carrier.example/check" in plan["unknowns"],
            }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    parser.add_argument("--typed", type=Path, help="Include native results from the curated --typescript run")
    args = parser.parse_args()
    report = example(args.lab)
    if args.typed:
        report["compiler"] = example(args.typed, typescript=True)["native"]
    print(json.dumps(report, indent=2))
