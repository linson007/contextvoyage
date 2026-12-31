"""Paired Java retrieval with comment matching and overload diversity, including unchanged baselines."""

import argparse
import json
from collections import defaultdict
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from unittest.mock import patch

from benchmarks import benchmark_context, benchmark_git_context
from benchmarks.benchmark_transfer import OWNER_TRIAL
from contextvoyage import context, query_plan
from contextvoyage.query_plan import identity, terms

NEW = {
    "commons-collections": "6222b1249370c1d808dd2729cd6c50732d6f0b5c",
    "jackson-core": "55f7daf20c7be409079d014f5daa34e0ce9811a6",
    "javapoet": "b9017a9503b76e11b4ad4c1a9f050e2d29112cb0",
}


def documented(db, query, signals):
    """Associate high-ranked chunks ending in Javadoc with the next method in the same file."""
    from contextvoyage.retrieval import neighbors

    words = terms(query)
    ranks = {}
    for paths in signals.values():
        for path, positions in paths.items():
            if path.endswith(".java"):
                for line, rank in positions:
                    ranks[path, line] = min(rank, ranks.get((path, line), 1000))
    hits = {}
    limited = len(ranks) > 20
    for path, line in sorted(ranks, key=lambda key: ranks[key])[:20]:
        row = db.execute(
            """SELECT start,end,name,digest FROM regions JOIN files USING(path)
            WHERE path=? AND kind='method' AND start>? AND start<=? ORDER BY start,end LIMIT 1""",
            (path, line, line + 24),
        ).fetchone()
        if not row:
            continue
        start, end, name, digest = row
        text = "\n".join(
            part
            for n, body in db.execute(
                """SELECT start,substr(body,1,4096) FROM chunks
            JOIN code_search ON id=code_search.rowid WHERE path=? AND start>=? AND start<? ORDER BY start""",
                (path, max(1, line - 15), start),
            )
            for i, part in enumerate(body.split("\n"), n)
            if i < start
        )
        comment = text.rsplit("/**", 1)
        if len(comment) != 2 or not comment[1].rstrip().endswith("*/") or comment[1].count("*/") != 1:
            continue
        overlap = words & terms(comment[1])
        if len(overlap) < 2:
            continue
        hit = {
            "path": path,
            "line": start,
            "end": end,
            "kind": "method",
            "symbol": name,
            "digest": digest,
            "commit": context.revision(db, path),
            "matched_terms": sorted(overlap),
        }
        limited |= neighbors(db, hit, words)
        hits[identity(hit)] = hit
    return list(hits.values()), limited


def diversify(ranked, query):
    """Keep the first two overloads ahead of redundant signatures for broad Java questions."""
    if any(mark in query for mark in ("(", "#", ".")):
        return ranked
    counts = defaultdict(int)
    primary = []
    later = []
    for h in ranked:
        key = h["path"], h["symbol"]
        counts[key] += 1
        (later if h["path"].endswith(".java") and counts[key] > 2 else primary).append(h)
    return primary + later


def measure(repo, sha, camel):
    retrieve = benchmark_context.retrieve

    def paired(db, cases, strategies):
        arms = (
            (("baseline", False, False), ("camel", False, False))
            if camel
            else (
                ("baseline", False, False),
                ("javadoc", True, False),
                ("diverse", False, True),
                ("both", True, True),
            )
        )
        for name, docs, diverse in arms:
            with ExitStack() as stack:
                if name != "camel":
                    stack.enter_context(patch.object(query_plan, "bare_camel", return_value=[]))
                stack.enter_context(
                    patch.object(
                        query_plan,
                        "fuse",
                        partial(
                            query_plan.fuse,
                            documented=documented if docs else None,
                            diversify=diversify if diverse else None,
                        ),
                    )
                )
                for row in retrieve(db, cases, ["planned"]):
                    yield {**row, "system": name}
            db.commit()

    with patch.object(benchmark_context, "retrieve", paired):
        return benchmark_git_context.measure(repo, sha, 10, method_context=True, details=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--camel", action="store_true")
    args = p.parse_args()
    root = args.root
    print(
        json.dumps(
            {n: measure(root / n, sha, args.camel) for n, sha in {**OWNER_TRIAL, **NEW}.items()}, indent=2
        )
    )
