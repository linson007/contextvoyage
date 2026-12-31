"""Offline RCAEval RE3 trace replay and latency localization. Labels never enter the ranking function."""

import argparse
import hashlib
import json
import re
from pathlib import Path


def rank(connection, path, boundary):
    # Compare equal seven-minute windows. Require 20 spans on both sides.
    rows = connection.execute(
        """
        WITH samples AS (
            SELECT serviceName, duration, startTimeMillis >= ? AS later
            FROM read_parquet(?) WHERE startTimeMillis >= ? AND startTimeMillis < ? AND duration > 0
        ), stats AS (
            SELECT serviceName, later, quantile_disc(duration, 0.95) AS p95
            FROM samples GROUP BY 1,2 HAVING count(*) >= 20
        )
        SELECT a.serviceName, b.p95/a.p95 AS ratio FROM stats a JOIN stats b USING(serviceName)
        WHERE NOT a.later AND b.later AND b.p95 >= 2*a.p95 ORDER BY ratio DESC, a.serviceName
        """,
        [boundary, str(path), boundary - 420000, boundary + 420000],
    ).fetchall()
    return [service for service, _ in rows]


def diagnose(db, path, boundary):
    """Use the first error-bearing trace in a window. Never infer a target from the RPC name."""
    import sqlite3
    from contextlib import closing
    from tempfile import TemporaryDirectory

    from contextvoyage import engine, graph

    spans = db.execute(
        """
        WITH picked AS (SELECT traceID FROM read_parquet(?)
            WHERE startTimeMillis >= ? AND startTimeMillis < ? AND statusCode BETWEEN 1 AND 16
            GROUP BY traceID ORDER BY min(startTimeMillis),traceID LIMIT 1)
        SELECT traceID,spanID,parentSpanID,serviceName,startTimeMillis,statusCode FROM read_parquet(?)
        JOIN picked USING(traceID) ORDER BY startTimeMillis,spanID
        """,
        [str(path), boundary, boundary + 420000, str(path)],
    ).fetchall()
    if not spans:
        return "no_error_trace", None
    if any(not boundary <= t < boundary + 420000 for *_, t, _ in spans):
        return "cross_window", None
    if len({r[1] for r in spans}) != len(spans):
        return "duplicate_span", None
    records = []
    for trace, span, parent, service, stamp, code in spans:
        row = {
            "kind": "span",
            "environment": "replay",
            "at": stamp * 1000000,
            "trace": trace,
            "span": span,
            "service": service,
            "error": code is not None and 1 <= code <= 16,
        }
        if parent:
            row["parent"] = parent
        if code == 4:
            row["failure"] = "timeout"
        records.append(json.dumps(row))
    with TemporaryDirectory() as temp, closing(sqlite3.connect(":memory:")) as index:
        (Path(temp) / "sample.incident.jsonl").write_text("\n".join(records))
        if engine.index(index, Path(temp))["errors"]:
            raise ValueError("Malformed capture")
        result = graph.run(index, "explain_root_cause", trace=spans[0][0], environment="replay")
        return result["status"], result["primary"]["service"] if result["primary"] else None


def online(db, root, index):
    labels = db.execute(
        """SELECT "case",inject_time,root_cause_service,n_traces FROM read_parquet(?)
                          WHERE dataset='RE3-OB' ORDER BY 1""",
        [str(index)],
    ).fetchall()
    if len(labels) != 30 or len({row[0] for row in labels}) != 30:
        raise ValueError("Expected 30 distinct Online Boutique cases")
    rows = []
    for name, stamp, gold, expected in labels:
        if not re.fullmatch(r"re3ob_[\w-]+", name):
            raise ValueError("Invalid case identifier")
        path = root / (name + ".parquet")
        if db.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0] != expected:
            raise ValueError("Trace count mismatch")
        status, prediction = diagnose(db, path, stamp * 1000)
        before, control = diagnose(db, path, (stamp - 420) * 1000)
        rows.append(
            {
                "id": name,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "status": status,
                "correct": prediction == gold,
                "primary": prediction,
                "pre_status": before,
                "pre_primary": control,
            }
        )
    return {
        "exact": sum(r["correct"] for r in rows),
        "predictions": sum(bool(r["primary"]) for r in rows),
        "pre_predictions": sum(bool(r["pre_primary"]) for r in rows),
        "cases": rows,
    }


def replay(root):
    import duckdb

    index = root / "cases.parquet"
    with duckdb.connect(config={"threads": 2}) as db:
        boutique = online(db, root, index)
        labels = db.execute(
            """SELECT "case", inject_time, root_cause_service,n_traces FROM read_parquet(?)
                              WHERE dataset='RE3-TT' ORDER BY 1""",
            [str(index)],
        ).fetchall()
        if len(labels) != 30 or len({row[0] for row in labels}) != 30:
            raise ValueError("Expected 30 distinct Train Ticket cases")
        rows = []
        for name, stamp, gold, expected in labels:
            if not re.fullmatch(r"re3tt_[\w-]+", name):
                raise ValueError("Invalid case identifier")
            path = root / (name + ".parquet")
            count, marked = db.execute(
                "SELECT count(*),count(statusCode) FROM read_parquet(?)", [str(path)]
            ).fetchone()
            if count != expected:
                raise ValueError(f"Trace count mismatch for {name}")
            ranked = rank(db, path, stamp * 1000)
            quiet = rank(db, path, (stamp - 420) * 1000)
            rows.append(
                {
                    "id": name,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "spans": count,
                    "non_null_status": marked,
                    "rank": ranked.index(gold) + 1 if gold in ranked else None,
                    "abstained": not ranked,
                    "pre_injection_alert": bool(quiet),
                }
            )
    return {
        "online_boutique": boutique,
        "index_sha256": hashlib.sha256(index.read_bytes()).hexdigest(),
        "top1": sum(r["rank"] == 1 for r in rows),
        "top3": sum(r["rank"] in (1, 2, 3) for r in rows),
        "pre_injection_alerts": sum(r["pre_injection_alert"] for r in rows),
        "abstentions": sum(r["abstained"] for r in rows),
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(replay(parser.parse_args().root), indent=2))
