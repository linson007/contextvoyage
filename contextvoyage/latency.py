"""Rank service hypotheses from authorized, time-bounded span summaries. No causal verdicts."""

import math
import re
from collections import defaultdict


def rank_windows(samples, links):
    """Three equal windows per operation. Require sustained deterioration after the boundary."""
    groups = defaultdict(dict)
    for service, operation, period, count, p95, errors in samples:
        if (
            period not in (-1, 0, 1)
            or not service
            or not operation
            or count < 10
            or not math.isfinite(p95)
            or p95 <= 0
        ):
            continue
        groups[service, operation][period] = (count, p95, errors)
    best = {}
    for (service, operation), windows in groups.items():
        if len(windows) != 3:
            continue
        n, baseline, errors = windows[-1]
        later = [windows[0], windows[1]]
        # Microseconds. A millisecond floor damps timer noise in very short operations.
        ratio = min((p95 + 1000) / (baseline + 1000) for _, p95, _ in later)
        increase = min(e / k for k, _, e in later) - errors / n
        if ratio < 2 and increase < 0.05:
            continue
        severity = math.log2(max(1, ratio)) + 10 * max(0, increase)
        if service not in best or severity > best[service]["severity"]:
            best[service] = {
                "service": service,
                "operation": operation,
                "severity": severity,
                "p95_us": [windows[i][1] for i in (-1, 0, 1)],
                "error_rate_delta": increase,
                "samples": [windows[i][0] for i in (-1, 0, 1)],
            }
    downstream = defaultdict(set)
    for caller, callee, count in links:
        if caller != callee and count >= 10 and caller in best and callee in best:
            downstream[caller].add(callee)
    for service, item in best.items():
        peers = downstream[service]
        rpc = re.fullmatch(r"/?(?:[A-Za-z_]\w*\.)*([A-Z]\w*Service)/[A-Za-z_]\w*", item["operation"])
        if rpc:
            # A client span can expose the remote interface even when the server span is missing.
            item["rpc_interface"] = rpc[1]
        item["affected_dependencies"] = sorted(peers)
        item["score"] = item["severity"] * (0.5 if peers else 1)
    return sorted(best.values(), key=lambda item: (-item["score"], item["service"]))


def investigate(db, path, boundary, step=150000):
    """RCAEval Parquet input. Boundary in Unix milliseconds. Restrict to one authorized capture."""
    db.execute(
        """CREATE TEMP TABLE capture AS
        SELECT serviceName AS service, operationName AS operation, duration,
            statusCode BETWEEN 1 AND 16 AS failed, traceID,spanID,parentSpanID,
            floor((startTimeMillis-?)/?)::INTEGER AS period
        FROM read_parquet(?) WHERE startTimeMillis>=? AND startTimeMillis<? AND duration>0""",
        [boundary, step, str(path), boundary - step, boundary + 2 * step],
    )
    try:
        samples = db.execute("""SELECT service,operation,period,count(*),quantile_disc(duration,0.95),
                count(*) FILTER(WHERE failed) FROM capture GROUP BY 1,2,3 ORDER BY 1,2,3""").fetchall()
        links = db.execute("""SELECT p.service,c.service,count(DISTINCT c.traceID) FROM capture c
            JOIN capture p ON p.traceID=c.traceID AND p.spanID=c.parentSpanID
            WHERE p.service<>c.service AND c.period>=0 AND p.period>=0 GROUP BY 1,2""").fetchall()
        return rank_windows(samples, links)
    finally:
        db.execute("DROP TABLE capture")


def stronger(alerts):
    """Exclude weak changes, keeping the original rank order of surviving candidates."""
    result = []
    for alert in alerts:
        hits = [h for h in alert["ranking"] if h["severity"] >= 2]
        if hits:
            result.append({**alert, "ranking": hits})
    return result


def batched_scan(db, path, step=150000):
    """Read overlapping latency windows once. Count distinct traces per post-window pair."""
    if step not in (75000, 150000):
        raise ValueError("Expected 75 or 150 second bins")
    lo, hi = db.execute(
        "SELECT min(startTimeMillis),max(startTimeMillis) FROM read_parquet(?)", [str(path)]
    ).fetchone()
    if lo is None:
        return []
    if hi - lo > 3600000:
        raise ValueError("Select at most one hour of traces")
    first = math.ceil(lo / step) + 1
    last = math.floor(hi / step) - 2
    if last < first:
        return []
    db.execute(
        """CREATE TEMP TABLE bins AS SELECT serviceName AS service,operationName AS operation,
        duration,statusCode BETWEEN 1 AND 16 AS failed,traceID,spanID,parentSpanID,
        floor(startTimeMillis/?)::BIGINT AS period FROM read_parquet(?) WHERE duration>0""",
        [step, str(path)],
    )
    try:
        samples = db.execute("""SELECT service,operation,period,count(*),quantile_disc(duration,0.95),
            count(*) FILTER(WHERE failed) FROM bins GROUP BY 1,2,3 ORDER BY 1,2,3""").fetchall()
        periods = defaultdict(list)
        for svc, op, period, n, p95, errors in samples:
            periods[period].append((svc, op, n, p95, errors))
        links = defaultdict(list)
        for period, caller, callee, count in db.execute("""
            SELECT c.period-d.shift AS window_start,p.service,c.service,count(DISTINCT c.traceID)
            FROM bins c JOIN bins p ON p.traceID=c.traceID AND p.spanID=c.parentSpanID
            CROSS JOIN (VALUES(0),(1)) d(shift)
            WHERE p.service<>c.service AND p.period BETWEEN c.period-d.shift AND c.period-d.shift+1
            GROUP BY 1,2,3""").fetchall():
            links[period].append((caller, callee, count))
        alerts = []
        for i in range(first, last + 1):
            rows = (
                (svc, op, period - i, n, p95, errors)
                for period in range(i - 1, i + 2)
                for svc, op, n, p95, errors in periods[period]
            )
            ranking = rank_windows(rows, links[i])
            if ranking:
                alerts.append({"at_ms": i * step, "available_ms": (i + 2) * step, "ranking": ranking})
        return alerts
    finally:
        db.execute("DROP TABLE bins")


def corroborated(alerts):
    """Retain strong shifts or increases corroborated by absolute latency or error changes."""
    output = []
    for alert in alerts:
        hits = []
        for hit in alert["ranking"]:
            baseline, a, b = hit["p95_us"]
            if hit["severity"] >= 2 or (
                min(hit["samples"]) >= 50
                and (min(a, b) - baseline >= 50000 or hit["error_rate_delta"] >= 0.10)
            ):
                hits.append(hit)
        if hits:
            output.append({**alert, "ranking": hits})
    return output


def scan(db, path, step=150000):
    """Scan complete wall-clock bins without consulting injection times or labels."""
    lo, hi = db.execute(
        "SELECT min(startTimeMillis),max(startTimeMillis) FROM read_parquet(?)", [str(path)]
    ).fetchone()
    if lo is None:
        return []
    if step not in (75000, 150000):
        raise ValueError("Expected 75 or 150 second bins")
    first = (math.ceil(lo / step) + 1) * step
    if hi - lo > 3600000:
        raise ValueError("Select at most one hour of traces")
    alerts = []
    for boundary in range(first, int(hi) - 2 * step + 1, step):
        hits = investigate(db, path, boundary, step)
        if hits:
            alerts.append({"at_ms": boundary, "available_ms": boundary + 2 * step, "ranking": hits})
    return alerts


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    import duckdb

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--at-ms", type=int)
    mode.add_argument("--scan", action="store_true")
    parser.add_argument("--batched", action="store_true", help="Aggregate overlapping scan windows together")
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument(
        "--corroborated",
        action="store_true",
        help="Include sustained high-volume shifts alongside strong alerts",
    )
    filters.add_argument(
        "--strong", action="store_true", help="Require severity of at least two in scan mode"
    )
    parser.add_argument("--bin-seconds", type=int, choices=(75, 150), default=150)
    args = parser.parse_args()
    if (args.strong or args.batched or args.corroborated) and not args.scan:
        parser.error("Scan options require --scan")
    with duckdb.connect(config={"threads": 2}) as db:
        path = args.capture.resolve(strict=True)
        rows = (
            (batched_scan if args.batched else scan)(db, path, args.bin_seconds * 1000)
            if args.scan
            else investigate(db, path, args.at_ms, args.bin_seconds * 1000)
        )
        if args.corroborated:
            rows = corroborated(rows)
        print(json.dumps(stronger(rows) if args.strong else rows, indent=2))
