"""Replay public Java history and verify isolated incremental views against fresh indexes."""

import argparse
import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmarks import benchmark_git_context
from contextvoyage import engine, snapshots

PROJECTS = {
    "spring-petclinic-rest": "04e7c08516b6ae357310b8ed541c749563563081",
    "spring-retry": "40f557cc27ab404b2f3775c4a022ebc4838e0e36",
    "resilience4j": "2671d78c7b9852f9947199a932b26e050c0c6d65",
}


def fingerprint(db):
    """Ignore storage order, generated chunk IDs and refresh timestamps."""
    queries = {
        "files": "SELECT * FROM files ORDER BY path",
        "edges": "SELECT * FROM edges ORDER BY path,src,rel,dst,line",
        "regions": "SELECT * FROM regions ORDER BY path,start,end,kind,name",
        "chunks": "SELECT path,start,header,body FROM chunks JOIN code_search ON id=code_search.rowid ORDER BY path,start",
    }
    result = {}
    for name, sql in queries.items():
        digest = hashlib.sha256()
        for row in db.execute(sql):
            digest.update(json.dumps(row, ensure_ascii=False).encode())
            digest.update(b"\n")
        result[name] = digest.digest()
    return result


def build(path, repo, sha):
    with closing(sqlite3.connect(path)) as db:
        start = perf_counter()
        result = engine.index(db, repo, True, code=True, region_chunks=True, pins=[sha])
        elapsed = round(1000 * (perf_counter() - start), 1)
        if result["errors"] or db.execute("SELECT prefix,head FROM revisions").fetchall() != [("", sha)]:
            raise ValueError(f"Invalid snapshot at {sha}")
        return fingerprint(db), elapsed, result["reindexed"]


def views(repo, changes, workers):
    if not 1 <= workers <= len(changes):
        raise ValueError("Use at least one worker and one change per worker")
    with TemporaryDirectory() as tmp:
        base = Path(tmp) / "base.sqlite"
        parent = changes[0][1]
        original, cold, files = build(base, repo, parent)
        if not files:
            raise ValueError("Empty base index")

        def refresh(change):
            sha = change[0]
            path = base.with_name(sha + ".sqlite")
            start = perf_counter()
            method = snapshots.seed(base, path)
            seeded = round(1000 * (perf_counter() - start), 1)
            actual, elapsed, indexed = build(path, repo, sha)
            return actual, {
                "head": sha,
                "method": method,
                "seed_ms": seeded,
                "refresh_ms": elapsed,
                "reindexed": indexed,
                "logical_bytes": path.stat().st_size,
            }

        with ThreadPoolExecutor(max_workers=workers) as pool:
            refreshed = list(pool.map(refresh, changes))
        with closing(sqlite3.connect(base)) as db:
            if fingerprint(db) != original or db.execute("SELECT prefix,head FROM revisions").fetchall() != [
                ("", parent)
            ]:
                raise ValueError("Base changed during refresh")
        heads = []
        for actual, row in refreshed:
            expected, row["clean_ms"], _ = build(":memory:", repo, row["head"])
            row["mismatches"] = [key for key in expected if expected[key] != actual[key]]
            heads.append(row)
        return {
            "base": parent,
            "workers": workers,
            "base_ms": cold,
            "files": files,
            "base_logical_bytes": base.stat().st_size,
            "heads": heads,
        }


def profiles(repo):
    """Audit the pinned PetClinic REST ClinicServiceImpl.findAllOwners call."""
    revision = PROJECTS["spring-petclinic-rest"]
    observed = {}
    with closing(sqlite3.connect(":memory:")) as db:
        for selected, expected in (
            ("h2,jdbc", "jdbcOwnerRepositoryImpl"),
            ("h2,jpa", "jpaOwnerRepositoryImpl"),
            ("h2,jpa,jdbc", "ambiguous"),
        ):
            result = engine.index(db, repo, True, java_modules=True, profile=selected, pins=[revision])
            rows = db.execute(
                """SELECT role,node FROM bindings WHERE path=? AND line=128 AND role GLOB 'java_spring_*'""",
                ("src/main/java/org/springframework/samples/petclinic/service/ClinicServiceImpl.java",),
            ).fetchall()
            if result["errors"] or len(rows) != 1:
                raise ValueError(f"Missing or ambiguous evidence for {selected}")
            role, evidence = rows[0]
            value = (
                json.loads(evidence)["bean"]
                if role == "java_spring_matched"
                else role.removeprefix("java_spring_")
            )
            if value != expected:
                raise ValueError(f"Unexpected profile result for {selected}: {value}")
            observed[selected] = value
    return observed


def evaluate(repo, revision, count, workers):
    report = benchmark_git_context.measure(repo, revision, count, method_context=True)
    if report["parents_with_parse_errors"] or report["heads_with_parse_errors"]:
        raise ValueError("Parse errors during replay")
    if not any("function_sites@5" in arm for arm in report["retrieval"]):
        raise ValueError("No method labels available. Check Java grammar and sample size.")
    changes = benchmark_git_context.history(repo, revision, count, 0)
    report["views"] = views(repo, changes, workers)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    results = {
        name: evaluate(args.root / name, sha, args.count, args.workers) for name, sha in PROJECTS.items()
    }
    results["spring-petclinic-rest"]["profiles"] = profiles(args.root / "spring-petclinic-rest")
    print(json.dumps(results, indent=2))
    if any(row["mismatches"] for project in results.values() for row in project["views"]["heads"]):
        raise SystemExit("Incremental view differs from clean index")
