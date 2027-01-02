"""Small diagnostic. Estimate refresh components. Never writes to the application index."""

import json
import sqlite3
import tempfile
import time
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from contextvoyage import engine

with tempfile.TemporaryDirectory() as tmp, ExitStack() as patches:
    root = Path(tmp) / "src"
    root.mkdir()
    for i in range(2000):
        (root / f"p{i}.py").write_text(
            f"def quote_{i}(x):return x * 2\ndef total_{i}(x):return quote_{i}(x)\n"
        )
    db = sqlite3.connect(Path(tmp) / "index.sqlite")
    elapsed = defaultdict(float)

    def wrap(name, fn):
        def measured(*args, **kwargs):
            start = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                elapsed[name] += time.perf_counter() - start

        return measured

    for fn in ("refresh_files", "resolve_changes", "store_file"):
        patches.enter_context(patch.object(engine, fn, wrap(fn, getattr(engine, fn))))
    patches.enter_context(
        patch.object(engine, "RESOLVERS", [(key, wrap("link_" + key, f)) for key, f in engine.RESOLVERS])
    )
    results = {}
    for step in ["cold", "noop", "edit", "enable_fast", "noop_fast", "edit_fast"]:
        if step.startswith("edit"):
            with (root / "p301.py").open("a") as out:
                out.write("# changed\n")
        elapsed.clear()
        data = wrap("total", engine.index)(db, root, fast=step.endswith("fast"))
        results[step] = dict(
            reindexed=data["reindexed"], ms={k: round(v * 1000, 2) for k, v in elapsed.items() if v >= 0.001}
        )
    db.close()
    print(json.dumps(results, indent=2))
