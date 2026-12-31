"""Recover full Spring HATEOAS indexes, switch private test views and exercise scoped readers."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmarks.benchmark_git_context import history
from contextvoyage import context, engine, graph, snapshot_delta, views
from contextvoyage.publish_index import reader

PIN = "1da55a60741c97c4391c10c0b68088c1561a24a4"


def drill(folder, base, head, parent, sha):
    delta = folder / "layer"
    output = folder / "recovered"
    live = folder / "active"
    report = snapshot_delta.create(base, head, delta)
    expected = report["head_sha256"]
    start = perf_counter()
    snapshot_delta.restore(base, delta, output, expected)
    report["restore_ms"] = round((perf_counter() - start) * 1000, 2)
    report["parent"] = parent
    report["revision"] = sha

    def point(target):
        candidate = folder / "next"
        candidate.symlink_to(target)
        os.replace(candidate, live)

    def query(args):
        path, revision, scope = args
        with closing(reader(path)) as db:
            views.verify(db, {"": revision})
            graph.restrict(db, [scope])
            hits = context.search_code(db, "RepresentationModel", "literal", 5)["matches"]
            if not hits or any(not hit["path"].startswith(scope + "/") for hit in hits):
                raise ValueError("Invalid scoped result")
            return [(h["path"], h["line"], h["digest"]) for h in hits]

    scopes = ["src/main", "src/test"]
    controls = [query((head, sha, s)) for s in scopes]
    point(base)
    with closing(reader(live)) as old:
        views.verify(old, {"": parent})
        point(output)
        with ThreadPoolExecutor(max_workers=16) as pool:
            rows = list(pool.map(query, [(live, sha, s) for s in scopes] * 32))
        if rows != controls * 32:
            raise ValueError("Changed ranking")
        views.verify(old, {"": parent})
        with closing(reader(live)) as new:
            views.verify(new, {"": sha})
            report["edges"] = new.execute("SELECT count(*) FROM edges").fetchone()[0]
            point(base)
            views.verify(new, {"": sha})
            with closing(reader(live)) as rollback:
                views.verify(rollback, {"": parent})
    return {**report, "workers": 16, "scoped_queries": len(rows), "rollback": True}


def replay(repo):
    rows = []
    for sha, parent, _, _ in history(repo, PIN, 3, 0):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, head = root / "base", root / "head"
            for path, seed, pin in [(base, None, parent), (head, base, sha)]:
                with engine.index_target(path, seed) as db:
                    result = engine.index(db, repo, True, code=True, region_chunks=True, pins=[pin])
                    if result["errors"]:
                        raise ValueError("Incomplete index")
            rows.append(drill(root, base, head, parent, sha))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    print(json.dumps(replay(parser.parse_args().repo), indent=2))
