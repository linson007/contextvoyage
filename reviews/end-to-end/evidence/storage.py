"""Run one size and retention mode per process. Synthetic source only."""

import json
import resource
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from contextvoyage import engine, graph

n, groups, mode = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
assert n >= 100 and 0 < groups <= n and mode in ("graph", "source", "regions", "semantic")


def timed(fn):
    start = time.perf_counter()
    result = fn()
    return result, round((time.perf_counter() - start) * 1000, 3)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "src"
    path = Path(tmp) / "index.sqlite"
    for group in range(groups):
        (root / f"app{group}").mkdir(parents=True)

    def write(i, version):
        src = (
            f'def fee_{i}(price):\n    """Calculate purchase fee for product {i}."""\n'
            f"    return price * {version}\n\ndef buy_{i}(price):\n    return fee_{i}(price)\n"
        )
        (root / f"app{i % groups}" / f"unit{i}.py").write_text(src)
        return len(src)

    result = dict(files=n, folders=groups, mode=mode, source_bytes=sum(write(i, 1) for i in range(n)))
    db = sqlite3.connect(path)

    def index(label):
        data, ms = timed(
            lambda: engine.index(
                db,
                root,
                code=mode != "graph",
                region_chunks=mode in ("regions", "semantic"),
                embeddings=mode == "semantic",
            )
        )
        assert not data["errors"], data["errors"][:1]
        result[label] = dict(ms=ms, reindexed=data["reindexed"], bytes=path.stat().st_size)
        print(label, result[label], file=sys.stderr, flush=True)

    index("cold")
    result["top_bytes"] = dict(
        db.execute("SELECT name,sum(pgsize) AS b FROM dbstat GROUP BY name ORDER BY b DESC LIMIT 10")
    )
    result["edge_count"] = db.execute("select count(*) from edges").fetchone()[0]
    db.close()
    db = sqlite3.connect(path)

    def query(i):
        data = graph.run(db, "contextvoyage_explore", query=f"Who calls fee_{i}?")
        assert any(e["line"] == 6 and e["path"] == f"app{i % groups}/unit{i}.py" for e in data["evidence"]), (
            data["status"]
        )

    result["reopen_query_ms"] = timed(lambda: query(0))[1]
    times = sorted(timed(lambda: query((i * 137) % n))[1] for i in range(100))
    result["read_ms"] = {f"p{p}": times[p - 1] for p in (50, 95, 99)}
    index("noop")
    for version, k in enumerate((1, 10, 100), 2):
        for i in range(k):
            write(i, version)
        index(f"edit{k}")
        assert result[f"edit{k}"]["reindexed"] == k
    if n <= 1000:
        for v in range(5, 25):
            write(v, v)
            data = engine.index(
                db,
                root,
                code=mode != "graph",
                region_chunks=mode in ("regions", "semantic"),
                embeddings=mode == "semantic",
            )
            assert data["reindexed"] == 1
        result["after20_bytes"] = path.stat().st_size
    result["free_pages"] = db.execute("pragma freelist_count").fetchone()[0]
    result["peak_mib"] = round(
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1048576 if sys.platform == "darwin" else 1024),
        1,
    )
    db.close()
    print(json.dumps(result, indent=2))
