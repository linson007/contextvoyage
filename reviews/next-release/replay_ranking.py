"""Check ordinary and compact lexical lookups against an independent in-memory ranking.

This tests postings, prefix grants and ordering directly. No parser or file I/O
is involved in building the data. The publication trials exercise full indexes.
"""

from __future__ import annotations

import hashlib
import json
import random
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from contextvoyage import engine, graph, publish_index, word_index

ROOTS = ["billing", "billing0", "billing2", "billing-", "billing.", "Ω", "alpha", "é", "e\u0301"]
PARTS = ["current", "current0", "current.v2", "old", "team fee", "财务"]
WORDS = [f"rate{i:02}" for i in range(20)]
LABELS = ["é", "e\u0301", "Ω", "Z", "rate", "💠", "α", "Alpha"] + [f"item_{i}" for i in range(40)]


def examples(version):
    rng = random.Random(270102 + version)
    roots = ROOTS if version == 1 else ["!added", *ROOTS[1:], "new"]
    folders = [f"{root}/{part}" for root in roots for part in PARTS]
    rows = set()
    for prefix in folders:
        path = prefix + "/compute.py"
        for _ in range(18):
            rows.add((path, rng.choice(WORDS), rng.choice(LABELS)))
        # Each duplicate term/node pair may contribute only once across all paths.
        rows.add((path, WORDS[0], "shared"))
        rows.add((path, "rare", prefix))
    grants = [[], ["absent"], ["billing"], ["billing/current"], ["billing", "billing/current", "billing"]]
    grants += [[name] for name in ("é", "e\u0301", "Ω/财务", "!added", "new", "billing0/current0")]
    grants += [rng.sample(folders, n) for n in range(1, 19)]
    grants += [folders]
    queries = [["rare"], ["unknown"], ["rare", "rate00"], ["rate00"] * 4]
    queries += [rng.sample(WORDS, n) for n in range(1, len(WORDS) + 1)]
    return sorted(rows), grants, queries


def rank(rows, terms):
    by_node = defaultdict(set)
    for _, word, node in rows:
        if word in terms:
            by_node[node].add(word)
    return sorted(by_node, key=lambda n: (-len(by_node[n]), n.encode("utf-8")))[:6]


def build(db, version, rows, compact):
    engine.initialize_schema(db)
    with db:
        db.executemany(
            "INSERT OR REPLACE INTO metadata VALUES(?,?)",
            [("replica", publish_index.MARKER), ("generation", str(version))],
        )
        db.executemany("INSERT INTO words VALUES(?,?,?)", rows)
        if compact:
            word_index.build(db)


def run():
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    results = []
    for version in (1, 2):
        rows, grants, queries = examples(version)
        arms = []
        for compact in (False, True):
            digest = hashlib.sha256()
            checks = empty = 0
            with closing(sqlite3.connect(":memory:")) as master:
                build(master, version, rows, compact)
                for grant in grants:
                    expected = [r for r in rows if not grant or any(r[0].startswith(p + "/") for p in grant)]
                    with closing(sqlite3.connect(":memory:")) as db:
                        master.backup(db)
                        graph.restrict(db, grant)
                        assert sorted(db.execute("SELECT path,term,node FROM words")) == expected
                        for words in queries:
                            query = " ".join(words)
                            assert graph.terms(query) == set(words)
                            answer = graph.search(db, query)
                            assert answer == rank(expected, set(words)), (version, compact, grant, query)
                            digest.update(json.dumps([grant, query, answer]).encode() + b"\n")
                            checks += 1
                            empty += int(not answer)
            arms.append(dict(reads=checks, empty=empty, answers_sha256=digest.hexdigest()))
        assert arms[0] == arms[1]
        results.append(
            dict(
                generation=version,
                grants=len(grants),
                queries=len(queries),
                postings=len(rows),
                ordinary=arms[0],
                compact=arms[1],
            )
        )
    return results


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
