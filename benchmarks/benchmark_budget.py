"""Exercise cached and streaming paths together across alternating Spring repository grants."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from pathlib import Path
from time import perf_counter

from benchmarks.benchmark_layers import PINS
from contextvoyage import graph, vector_cache
from contextvoyage.publish_index import reader


def replay(path, mib):
    with closing(reader(path)) as db:
        if dict(db.execute("SELECT prefix,head FROM revisions")) != {n + "/": v for n, v in PINS.items()}:
            raise ValueError("Unexpected pins")
    grants = [["spring-hateoas"], ["spring-ws"], list(PINS), ["spring-hateoas/src/main"]]
    cache = vector_cache.Cache(mib * 1024 * 1024)

    def run(i, enabled):
        start = perf_counter()
        grant = grants[i % len(grants)]
        builds = []
        with closing(reader(path)) as db:
            graph.restrict(db, grant)
            db.set_trace_callback(
                lambda sql: builds.append(1) if "ORDER BY path DESC,start DESC,digest DESC" in sql else None
            )
            with cache.use(db) if enabled else nullcontext():
                sites = [
                    (h["path"], h["line"], h["digest"])
                    for h in graph.run(
                        db,
                        "search_code",
                        strategy="semantic",
                        query="generate links from a resource",
                        limit=10,
                    )["matches"]
                ]
            if not sites or any(not any(p.startswith(g + "/") for g in grant) for p, _, _ in sites):
                raise ValueError("Out of scope")
        return sites, len(builds), 1000 * (perf_counter() - start)

    expected = [run(i, False)[0] for i in range(len(grants))]
    for i, sites in enumerate(expected):
        if run(i, True)[0] != sites:
            raise ValueError("Cold mismatch")
    if not cache.oversized or not cache.entries:
        raise ValueError("Expected both cache and streaming paths")
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda i: run(i, True), range(24)))
    if any(r[0] != expected[i % len(grants)] for i, r in enumerate(rows)) or cache.size > cache.limit:
        raise ValueError("Warm mismatch")
    combined_builds = sum(row[1] for i, row in enumerate(rows) if i % len(grants) == 2)
    if combined_builds:
        raise ValueError("Oversized entry retried")
    return {
        "combined_builds": combined_builds,
        "requests": len(rows),
        "clients": 4,
        "grants": len(grants),
        "mib": mib,
        "estimated_bytes": cache.size,
        "entries": len(cache.entries),
        "oversized": len(cache.oversized),
        "warm_build_attempts": sum(r[1] for r in rows),
        "p95_ms": round(sorted(r[2] for r in rows)[22], 2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    path = parser.parse_args().path
    print(json.dumps([replay(path, mib) for mib in (22, 27, 32)], indent=2))
