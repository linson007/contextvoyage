"""Compare the first live alert under two cutoffs without passing labels into detection."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from statistics import median

from contextvoyage.latency import scan, stronger


def score(alerts, injected, gold):
    if not alerts:
        return {"outcome": "silent"}
    first = alerts[0]
    delay = first.get("available_ms", first["at_ms"] + 300000) - injected
    rank = next((i for i, h in enumerate(first["ranking"], 1) if h["service"] == gold), None)
    return {
        "outcome": "early" if delay <= 0 else "correct" if rank == 1 else "wrong",
        "delay_ms": delay,
        "rank": rank,
    }


def replay(root, dataset, repetition, timing=False):
    import duckdb

    with duckdb.connect(config={"threads": 2}) as db:
        cases = db.execute(
            """SELECT "case",inject_time,root_cause_service,n_traces FROM read_parquet(?)
                           WHERE dataset=? AND repetition=? ORDER BY 1""",
            [str(root / "cases.parquet"), dataset, repetition],
        ).fetchall()
        if len({c[0] for c in cases}) != 30 or len(cases) != 30:
            raise ValueError("Incomplete cohort")
        rows = []
        for name, t, gold, count in cases:
            if not re.fullmatch(r"re2(?:ob|tt)_[\w-]+", name):
                raise ValueError("Unexpected case")
            path = root / (name + ".parquet")
            if db.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0] != count:
                raise ValueError("Capture mismatch")
            alerts = scan(db, path)
            rows.append(
                {
                    "case": name,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "first": score(alerts, t * 1000, gold),
                    "strong": score(stronger(alerts), t * 1000, gold),
                }
            )
            if timing:
                quick = scan(db, path, 75000)
                rows[-1]["quick"] = score(quick, t * 1000, gold)
                rows[-1]["quick_strong"] = score(stronger(quick), t * 1000, gold)
                # First strong short-bin alert or a normal long-bin result, whichever arrives first.
                merged = sorted([*alerts, *stronger(quick)], key=lambda a: a["available_ms"])
                rows[-1]["combined"] = score(merged, t * 1000, gold)
        summary = {}
        for arm in (
            ("first", "strong", "quick", "quick_strong", "combined") if timing else ("first", "strong")
        ):
            summary[arm] = {
                key: sum(row[arm]["outcome"] == key for row in rows)
                for key in ("correct", "early", "wrong", "silent")
            }
            delays = [r[arm]["delay_ms"] for r in rows if r[arm]["outcome"] == "correct"]
            summary[arm]["median_correct_delay_ms"] = median(delays) if delays else None
        return {"summary": summary, "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--timing", action="store_true")
    args = parser.parse_args()
    root = args.root
    groups = (
        (("RE2-TT", 1), ("RE2-OB", 2), ("RE2-TT", 2))
        if args.timing
        else (("RE2-TT", 1), ("RE2-OB", 1), ("RE2-OB", 2))
    )
    print(
        json.dumps(
            {f"{dataset}-{rep}": replay(root, dataset, rep, args.timing) for dataset, rep in groups},
            indent=2,
        )
    )
