"""Compare a service-level latency threshold with operation changes and propagation."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from contextvoyage.latency import investigate, scan


def evaluate(db, path, boundary):
    # The same 150s before and 300s after are available to both algorithms.
    rows = db.execute(
        """WITH samples AS (
        SELECT serviceName, startTimeMillis>=? AS later, quantile_disc(duration,0.95) AS p
        FROM read_parquet(?) WHERE startTimeMillis>=? AND startTimeMillis<? AND duration>0
        GROUP BY 1,2 HAVING count(*)>=20)
        SELECT a.serviceName FROM samples a JOIN samples b USING(serviceName)
        WHERE NOT a.later AND b.later AND b.p>=2*a.p ORDER BY b.p/a.p DESC,a.serviceName""",
        [boundary, str(path), boundary - 150000, boundary + 300000],
    ).fetchall()
    result = investigate(db, path, boundary)
    # Online Boutique names services after their lowercased gRPC interfaces.
    targets = list(
        dict.fromkeys(r["rpc_interface"].lower() if "rpc_interface" in r else r["service"] for r in result)
    )
    return {
        "rpc_hypothesis": targets,
        "baseline": [r[0] for r in rows],
        "operations": [r["service"] for r in sorted(result, key=lambda x: (-x["severity"], x["service"]))],
        "propagation": [r["service"] for r in result],
    }


def replay(root, dataset, blind=False):
    import duckdb

    with duckdb.connect(config={"threads": 2}) as db:
        labels = db.execute(
            """SELECT "case",inject_time,root_cause_service,n_traces FROM read_parquet(?)
          WHERE dataset=? AND (suite='RE3' OR repetition=1) ORDER BY 1""",
            [str(root / "cases.parquet"), dataset],
        ).fetchall()
        if len(labels) != 30 or len({r[0] for r in labels}) != 30:
            raise ValueError("Incomplete cohort")
        results = []
        for name, t, gold, size in labels:
            if not re.fullmatch(r"re[23](?:tt|ob)_[\w-]+", name):
                raise ValueError("Unexpected identifier")
            path = root / (name + ".parquet")
            if db.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0] != size:
                raise ValueError("Unexpected capture size")
            post = evaluate(db, path, t * 1000)
            pre = evaluate(db, path, (t - 300) * 1000)
            row = {"case": name, "digest": hashlib.sha256(path.read_bytes()).hexdigest()}
            for key, ranking in post.items():
                row[key] = {
                    "rank": ranking.index(gold) + 1 if gold in ranking else None,
                    "candidates": len(ranking),
                    "prior_alert": bool(pre[key]),
                }
            if blind:
                alerts = scan(db, path)
                first = alerts[0] if alerts else None
                top = first["ranking"] if first else []
                row["scan"] = {
                    "rank": next((i for i, h in enumerate(top, 1) if h["service"] == gold), None),
                    "candidates": len(top),
                    "prior_alert": bool(first and first["at_ms"] + 300000 <= t * 1000),
                    "alerts": len(alerts),
                    "first_window_end_offset_ms": first["at_ms"] + 300000 - t * 1000 if first else None,
                }
            results.append(row)
        summary = {}
        for key in [*post, *(["scan"] if blind else [])]:
            summary[key] = {
                "first": sum(r[key]["rank"] == 1 for r in results),
                "top3": sum(r[key]["rank"] in (1, 2, 3) for r in results),
                "abstained": sum(not r[key]["candidates"] for r in results),
                "prior_alerts": sum(r[key]["prior_alert"] for r in results),
            }
        return {"summary": summary, "cases": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dataset", choices=["RE3-TT", "RE3-OB", "RE2-OB", "RE2-TT"])
    parser.add_argument("--blind", action="store_true")
    args = parser.parse_args()
    print(json.dumps(replay(args.root, args.dataset, args.blind), indent=2))
