"""Compare first-alert accuracy, speed and early alarms on two withheld RCAEval repetitions."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from statistics import median
from time import perf_counter

from benchmarks.benchmark_alerts import score
from contextvoyage.latency import batched_scan, corroborated, scan, stronger


def replay(root, dataset):
    import duckdb

    rows = []
    elapsed = {"loop": [], "batched": []}
    with duckdb.connect(config={"threads": 2}) as db:
        cohort = db.execute(
            """SELECT "case",inject_time,root_cause_service,n_traces FROM read_parquet(?)
                WHERE dataset=? AND repetition=3 ORDER BY 1""",
            [str(root / "cases.parquet"), dataset],
        ).fetchall()
        if len(cohort) != 30 or len({r[0] for r in cohort}) != 30:
            raise ValueError("Incomplete cohort")
        for j, (name, t, label, size) in enumerate(cohort):
            if not re.fullmatch(r"re2(?:tt|ob)_[\w-]+_3", name):
                raise ValueError("Invalid case")
            path = root / (name + ".parquet")
            if db.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0] != size:
                raise ValueError("Capture mismatch")
            answers = {}
            for arm in ("loop", "batched") if j % 2 else ("batched", "loop"):
                start = perf_counter()
                answers[arm] = (scan if arm == "loop" else batched_scan)(db, path)
                elapsed[arm].append(1000 * (perf_counter() - start))
            if answers["loop"] != answers["batched"]:
                raise ValueError("Window parity failed")
            alerts = answers["batched"]
            quick = batched_scan(db, path, 75000)
            if quick != scan(db, path, 75000):
                raise ValueError("Short window parity failed")
            arms = {
                "normal": alerts,
                "strong": stronger(alerts),
                "corroborated": corroborated(alerts),
                "quick_strong": stronger(quick),
            }
            rows.append(
                {
                    "case": name,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    **{k: score(v, t * 1000, label) for k, v in arms.items()},
                }
            )
        summary = {}
        for k in arms:
            summary[k] = {
                status: sum(r[k]["outcome"] == status for r in rows)
                for status in ("correct", "early", "wrong", "silent")
            }
            summary[k]["top3"] = sum(
                r[k].get("rank") in (1, 2, 3) and r[k]["outcome"] != "early" for r in rows
            )
            delays = [r[k]["delay_ms"] for r in rows if r[k]["outcome"] == "correct"]
            summary[k]["median_correct_ms"] = median(delays) if delays else None
        return {
            "median_ms": {k: round(median(v), 2) for k, v in elapsed.items()},
            "summary": summary,
            "cases": rows,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    root = p.parse_args().root
    print(json.dumps({n: replay(root, n) for n in ("RE2-OB", "RE2-TT")}, indent=2))
