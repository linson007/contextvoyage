"""Check byte-for-byte logical vector updates after the five recorded QuixBugs repairs."""

import argparse
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter

from benchmarks.benchmark_layers import delta
from benchmarks.benchmark_repairs import EDITS, PIN
from contextvoyage import engine, graph, semantic
from contextvoyage.git_sources import git


def concurrent_layers(base, updated):
    """Exercise independent writers and read-only snapshots at a synchronized start."""

    def run(count):
        barrier = Barrier(count)

        def worker(i):
            path = base.with_name(f"layer-{count}-{i}")
            barrier.wait(timeout=60)
            start = perf_counter()
            rows = delta(base, updated, path, True, compact=True)
            elapsed = 1000 * (perf_counter() - start)
            return elapsed, rows, path.stat().st_size

        with ThreadPoolExecutor(max_workers=count) as pool:
            results = list(pool.map(worker, range(count)))
        if any(row != results[0][1] for _, row, _ in results):
            raise ValueError("Inconsistent layer reconstruction")
        return {
            "views": count,
            "total_layer_bytes": sum(size for _, _, size in results),
            "p95_ms": round(sorted(t for t, _, _ in results)[(95 * count - 1) // 100], 2),
        }

    return [run(count) for count in (1, 10, 100)]


def replay(repo, incremental=False, concurrency=False, recover=False):
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "src"
        root.mkdir()
        for name in git(repo, "ls-tree", "--name-only", PIN + ":python_programs").decode().splitlines():
            if name.endswith(".py") and Path(name).name == name:
                (root / name).write_bytes(git(repo, "show", PIN + ":python_programs/" + name))
        base, head, layer = [Path(tmp) / name for name in ("base", "head", "layer")]
        for path in (base, head):
            if path == head:
                for name, (_, old, new) in EDITS.items():
                    source = root / (name + ".py")
                    source.write_text(source.read_text().replace(old, new, 1))
            with closing(sqlite3.connect(path)) as db:
                engine.index(db, root, code=True, region_chunks=True, embeddings=True)
                total, embedded = db.execute("SELECT count(*),count(vector) FROM chunks").fetchone()
                if not total or total != embedded:
                    raise ValueError("Missing embeddings")
        result = delta(base, head, layer, True)
        if result["added_files"] != len(EDITS):
            raise ValueError("Unexpected changes")
        if incremental:
            updated = Path(tmp) / "updated"
            small = Path(tmp) / "compact"
            with closing(sqlite3.connect(base)) as old, closing(sqlite3.connect(updated)) as new:
                old.backup(new)
                engine.index(new, root, code=True, region_chunks=True, embeddings=True)

                def ranking(db, q):
                    return [
                        (h["path"], h["line"], h["digest"])
                        for h in graph.run(db, "search_code", strategy="semantic", query=q, limit=10)[
                            "matches"
                        ]
                    ]

                queries = [edit[0] for edit in EDITS.values()]
                with closing(sqlite3.connect(head)) as clean:
                    expected = [ranking(clean, q) for q in queries]
                    if not all(expected):
                        raise ValueError("Empty ranking")
                    matched = sum(target == ranking(new, q) for target, q in zip(expected, queries))
                    clean.execute("ATTACH DATABASE ? AS incremental", (str(updated),))
                    for left, right in (("main", "incremental"), ("incremental", "main")):
                        if clean.execute(f"""SELECT path,start,vector FROM {left}.chunks EXCEPT
                            SELECT path,start,vector FROM {right}.chunks LIMIT 1""").fetchone():
                            raise ValueError("Incremental embeddings differ")
                    if matched != len(queries):
                        raise ValueError("Incremental top-ten mismatch")
            changes = delta(base, updated, small, True, compact=True)
            if recover:
                from benchmarks.benchmark_recovery import verify

                result["recovery"] = verify(base, small, head, queries)
            if concurrency:
                result["concurrency"] = concurrent_layers(base, updated)
            result.update(
                incremental=changes,
                vectors_equal=True,
                matched_top_ten=matched,
                queries=len(queries),
                fresh_bytes=layer.stat().st_size,
                compact_bytes=small.stat().st_size,
            )
        return {"revision": PIN, "model": semantic.REVISION, "head_vectors": total, **result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--incremental", action="store_true")
    parser.add_argument("--concurrency", action="store_true")
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            replay(
                args.repo,
                args.incremental or args.concurrency or args.recover,
                args.concurrency,
                args.recover,
            ),
            indent=2,
        )
    )
