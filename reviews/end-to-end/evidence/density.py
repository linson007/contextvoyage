"""Same code and contracts with varying comments, repeated per configuration."""

import json
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from contextvoyage import engine

mode, padding = sys.argv[1], int(sys.argv[2])
assert mode in ("graph", "code", "semantic")
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "shop"
    root.mkdir()
    size = 0
    for i in range(500):
        s = (
            f'@app.post("/v1/items/{i}")\ndef handle_{i}(order):\n'
            f'    broker.publish("shop.item.{i}", order)\n    return order\n'
        )
        s += "".join(
            f"# Item {i} field {k} is known to the distributor and carries a unique product identifier.\n"
            for k in range(padding)
        )
        (root / f"item{i}.py").write_text(s)
        size += len(s)
    p = Path(tmp) / "state.sqlite"
    db = sqlite3.connect(p)
    start = time.perf_counter()
    r = engine.index(
        db, root, code=mode != "graph", embeddings=mode == "semantic", region_chunks=mode != "graph"
    )
    assert not r["errors"] and r["reindexed"] == 500
    data = dict(
        files=500,
        source=size,
        mode=mode,
        lines_added=padding,
        ms=round((time.perf_counter() - start) * 1000),
        database=p.stat().st_size,
        edges=db.execute("select count(*) from edges").fetchone()[0],
        vector_bytes=sum(
            db.execute("select coalesce(sum(length(vector)),0) from " + t).fetchone()[0]
            for t in ("concepts", "chunks")
        ),
        top=dict(db.execute("select name,sum(pgsize) b from dbstat group by name order by b desc limit 6")),
    )
    print(json.dumps(data))
    db.close()
