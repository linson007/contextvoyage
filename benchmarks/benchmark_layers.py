"""Offline logical edge overlays and concurrent scoped vector checks. No production reader changes."""

import argparse
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmarks.benchmark_git_context import history
from benchmarks.benchmark_open_java import build
from contextvoyage import graph
from contextvoyage.publish_index import reader

PINS = {
    "spring-hateoas": "1da55a60741c97c4391c10c0b68088c1561a24a4",
    "spring-ws": "67bee6682ae57ebed7a3a3e3ce7fc0adcc4741a3",
}


def delta(base, head, layer, content=False, compact=False):
    # Include recomputed edges from unchanged files. Multiplicity matters.
    with closing(sqlite3.connect(layer, uri=True)) as db, db:
        for alias, path in (("base", base), ("head", head)):
            db.execute(f"ATTACH DATABASE ? AS {alias}", (path.resolve().as_uri() + "?mode=ro",))
            db.execute(
                f"CREATE TEMP VIEW {alias}_edges AS SELECT *,count(*) AS n FROM {alias}.edges GROUP BY path,src,rel,dst,line"
            )
        db.execute("CREATE TABLE removed AS SELECT * FROM base_edges EXCEPT SELECT * FROM head_edges")
        db.execute("CREATE TABLE added AS SELECT * FROM head_edges EXCEPT SELECT * FROM base_edges")
        db.execute(
            "CREATE TABLE pins AS SELECT 'base' AS side,* FROM base.revisions UNION ALL SELECT 'head',* FROM head.revisions"
        )
        db.execute(
            "CREATE TEMP VIEW merged AS SELECT * FROM base_edges EXCEPT SELECT * FROM removed UNION ALL SELECT * FROM added"
        )
        for a, b in (("merged", "head_edges"), ("head_edges", "merged")):
            if db.execute(f"SELECT * FROM {a} EXCEPT SELECT * FROM {b} LIMIT 1").fetchone():
                raise ValueError("Overlay mismatch")
        counts = {}
        if content:
            # Row ids are local to each build. Compare complete FTS inputs and vector bytes.
            for name, query in {
                "files": "SELECT * FROM {}.files",
                "regions": "SELECT *,count(*) AS n FROM {}.regions GROUP BY path,start,end,kind,name",
                "chunks": "SELECT path,start,header,body,vector FROM {0}.chunks JOIN {0}.code_search ON id=code_search.rowid",
            }.items():
                for side in ("base", "head"):
                    db.execute(f"CREATE TEMP VIEW {side}_{name} AS " + query.format(side))
                for action, a, b in (("removed", "base", "head"), ("added", "head", "base")):
                    table = f"{action}_{name}"
                    difference = f"SELECT * FROM {a}_{name} EXCEPT SELECT * FROM {b}_{name}"
                    if compact and name == "chunks" and action == "removed":
                        difference = f"SELECT path,start FROM ({difference})"
                    db.execute(f"CREATE TABLE {table} AS {difference}")
                    counts[table] = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                keep = f"SELECT * FROM base_{name} EXCEPT SELECT * FROM removed_{name}"
                if compact and name == "chunks":
                    db.execute("CREATE UNIQUE INDEX tombstone ON removed_chunks(path,start)")
                    keep = "SELECT * FROM base_chunks b WHERE NOT EXISTS (SELECT 1 FROM removed_chunks r WHERE b.path=r.path AND b.start=r.start)"
                db.execute(f"CREATE TEMP VIEW merged_{name} AS {keep} UNION ALL SELECT * FROM added_{name}")
                for a, b in (("merged", "head"), ("head", "merged")):
                    if db.execute(
                        f"SELECT * FROM {a}_{name} EXCEPT SELECT * FROM {b}_{name} LIMIT 1"
                    ).fetchone():
                        raise ValueError(f"Content mismatch in {name}")
        return {
            **counts,
            "removed": db.execute("SELECT count(*) FROM removed").fetchone()[0],
            "added": db.execute("SELECT count(*) FROM added").fetchone()[0],
        }


def overlays(repo, workers=10, content=False):
    changes = history(repo, PINS["spring-hateoas"], 10, 0)
    with TemporaryDirectory() as tmp:
        base = Path(tmp) / "base.sqlite"
        build(base, repo, changes[0][1])

        def check(change):
            sha = change[0]
            head = Path(tmp) / (sha + ".sqlite")
            layer = Path(tmp) / (sha + ".delta")
            build(head, repo, sha)
            counts = delta(base, head, layer, content)
            return {
                **counts,
                "head": sha,
                "layer_bytes": layer.stat().st_size,
                "head_bytes": head.stat().st_size,
            }

        with ThreadPoolExecutor(max_workers=workers) as pool:
            return {"base": changes[0][1], "workers": workers, "views": list(pool.map(check, changes))}


def vectors(path, names, clients=16, requests=96):
    queries = ("generate links from a resource", "read a web service message", "resolve parameter names")
    grants = [[name] for name in names] + [names]

    def run(i):
        allowed = grants[(i // len(queries)) % len(grants)]
        start = perf_counter()
        with closing(reader(path)) as db:
            graph.restrict(db, allowed)
            with db:
                db.execute("BEGIN")
                count = db.execute(
                    "SELECT count(*) FROM chunks JOIN files USING(path) WHERE vector IS NOT NULL"
                ).fetchone()[0]
                hits = graph.run(
                    db, "search_code", query=queries[i % len(queries)], strategy="semantic", limit=10
                )["matches"]
                if not hits or any(h["path"].split("/")[0] not in allowed for h in hits):
                    raise ValueError("Unavailable or out-of-scope result")
                return (count, [(h["path"], h["line"], h["digest"]) for h in hits]), (
                    perf_counter() - start
                ) * 1000

    with closing(reader(path)) as db:
        if dict(db.execute("SELECT prefix,head FROM revisions")) != {
            name + "/": PINS[name] for name in names
        }:
            raise ValueError("Check vector snapshot revisions")
        errors = db.execute("SELECT count(*) FROM files WHERE error IS NOT NULL").fetchone()[0]
    expected = [run(i)[0] for i in range(len(queries) * len(grants))]
    if sum(row[0] for row in expected[: -len(queries) : len(queries)]) != expected[-1][0]:
        raise ValueError("Unexpected visibility")
    with ThreadPoolExecutor(max_workers=clients) as pool:
        rows = list(pool.map(run, range(requests)))
    if any(result != expected[i % len(expected)] for i, (result, _) in enumerate(rows)):
        raise ValueError("Inconsistent concurrent results")
    # Keep each materialization inside its original restricted read transaction.
    # The fixture is immutable for the full run. Never share across grant changes.
    from contextlib import ExitStack

    from contextvoyage import semantic

    np, _, _ = semantic.model()
    matrices = []
    start = perf_counter()
    with ExitStack() as stack:
        for grant in grants:
            db = stack.enter_context(closing(reader(path)))
            graph.restrict(db, grant)
            db.execute("BEGIN")
            data = list(
                db.execute("""SELECT path,start,digest,vector FROM chunks JOIN files USING(path)
                                    WHERE vector IS NOT NULL ORDER BY path DESC,start DESC,digest DESC""")
            )
            if any(row[0].split("/")[0] not in grant for row in data):
                raise ValueError("Hidden vector")
            vectors = np.frombuffer(b"".join(row[3] for row in data), dtype="<f4").reshape(len(data), -1)
            matrices.append(([row[:3] for row in data], vectors))
        materialize_ms = (perf_counter() - start) * 1000

        def score(i):
            begin = perf_counter()
            keys, matrix = matrices[(i // len(queries)) % len(grants)]
            embedding = semantic.encode([queries[i % len(queries)]])[0]
            scores = np.einsum("ij,j->i", matrix, embedding)
            best = [keys[j] for j in np.argsort(-scores, kind="stable")[:10] if scores[j] >= 0.25]
            if (len(keys), best) != expected[i % len(expected)]:
                raise ValueError("Vector ranking mismatch")
            return (perf_counter() - begin) * 1000

        with ThreadPoolExecutor(max_workers=clients) as pool:
            timings = sorted(pool.map(score, range(requests)))
    return {
        "parse_errors": errors,
        "materialize_ms": round(materialize_ms, 2),
        "ranking_p95_ms": round(timings[(95 * requests - 1) // 100], 2),
        "vector_bytes": sum(v.nbytes for _, v in matrices),
        "clients": clients,
        "requests": requests,
        "p95_ms": round(sorted(t for _, t in rows)[(95 * requests - 1) // 100], 2),
        "visible_chunks": [r[0] for r in expected[:: len(queries)]],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--vectors", type=Path)
    parser.add_argument("--content", action="store_true")
    args = parser.parse_args()
    report = overlays(args.root / "spring-hateoas", content=args.content)
    if args.vectors:
        report["semantic"] = vectors(args.vectors, ["spring-hateoas", "spring-ws"])
    print(json.dumps(report, indent=2))
