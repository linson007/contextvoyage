"""Compare fresh restricted readers under identical queries with and without a warmed gateway cache."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from pathlib import Path
from time import perf_counter

from benchmarks.benchmark_layers import PINS
from contextvoyage import graph, vector_cache
from contextvoyage.publish_index import reader


def compare(path, clients=16, requests=96, stress=False, empty_scope=False):
    cache = vector_cache.Cache(128 * 1024 * 1024)
    grants = [[name] for name in PINS] + [list(PINS)]
    if stress:
        grants.extend(
            [
                ["spring-hateoas/src/main"],
                ["spring-ws/spring-ws-core"],
                ["spring-ws/spring-xml", "spring-hateoas/src/test"],
            ]
        )
    if empty_scope:
        grants.append(["missing-folder"])
    queries = ("generate links from a resource", "read a web service message", "resolve parameter names")
    with closing(reader(path)) as db:
        if dict(db.execute("SELECT prefix,head FROM revisions")) != {n + "/": v for n, v in PINS.items()}:
            raise ValueError("Unexpected revisions")

    def run(i, cached):
        start = perf_counter()
        allowed = grants[i // len(queries) % len(grants)]
        with closing(reader(path)) as db:
            graph.restrict(db, allowed)
            with cache.use(db) if cached else nullcontext():
                result = graph.run(
                    db, "search_code", strategy="semantic", query=queries[i % len(queries)], limit=10
                )
                sites = [(hit["path"], hit["line"], hit["digest"]) for hit in result["matches"]]
                if allowed == ["missing-folder"]:
                    if sites:
                        raise ValueError("Expected no visible files")
                elif not sites or not all(any(p.startswith(g + "/") for g in allowed) for p, _, _ in sites):
                    raise ValueError("Unexpected access scope")
        return sites, (perf_counter() - start) * 1000

    expected = [run(i, False)[0] for i in range(len(grants) * len(queries))]
    start = perf_counter()
    for i, sites in enumerate(expected):
        if run(i, True)[0] != sites:
            raise ValueError("Cold cache mismatch")
    result = {
        "clients": clients,
        "requests_per_arm": requests,
        "warmup_ms": round((perf_counter() - start) * 1000, 2),
        "cache_bytes_estimate": cache.size,
    }
    arms = [(True, "cached")] if stress else [(False, "stream"), (True, "cached")]
    result["grants"] = len(grants)
    result["serial_controls"] = len(expected)
    for enabled, label in arms:
        with ThreadPoolExecutor(max_workers=clients) as pool:
            rows = list(pool.map(lambda i, enabled=enabled: run(i, enabled), range(requests)))
        if any(sites != expected[i % len(expected)] for i, (sites, _) in enumerate(rows)):
            raise ValueError("Inconsistent results")
        result[label + "_p95_ms"] = round(sorted(t for _, t in rows)[(95 * len(rows) - 1) // 100], 2)
    if empty_scope:
        result["empty_responses"] = sum(not sites for sites, _ in rows)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--mixed", action="store_true")
    group.add_argument("--stress", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            compare(args.path, 48, 672, True, True)
            if args.mixed
            else compare(args.path, 32, 384, True)
            if args.stress
            else compare(args.path),
            indent=2,
        )
    )
