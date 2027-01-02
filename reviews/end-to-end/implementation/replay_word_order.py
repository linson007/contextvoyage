"""An optional order map for a single read transaction of the disposable word study.

The packed table keeps the same arbitrary node IDs after writes. Find a prefix
of IDs that is still ordered by name. Insert numeric gaps between those IDs,
then place every later ID in its own slot in the correct gap. Only later IDs
need a temporary mapping. Never share the map across transactions or grants.
"""

from __future__ import annotations

import itertools
import random
import sqlite3
from contextlib import closing


def prepare(db, restricted, fallback):
    if not db.in_transaction:
        raise ValueError("An active, scoped snapshot is required")
    if fallback:
        return None, {"mode": "authorized_view"}

    # Find a prefix in ID order. Holes from DELETE do not affect the proof.
    previous = None
    cut = 0
    for ident, name in db.execute("SELECT n,node FROM nodes ORDER BY n"):
        if ident < 1 or (previous is not None and previous >= name):
            break
        cut, previous = ident, name
    extra = db.execute("SELECT count(*) FROM nodes WHERE n>?", (cut,)).fetchone()[0]
    stride = extra + 1
    # SQLite promotes overflowing integer multiplication to an inexact REAL.
    if not cut or cut * stride + extra >= 2**63:
        return None, {"mode": "decoded"}

    before = db.execute("PRAGMA temp.page_count").fetchone()[0]
    key = "n"
    if extra:
        # With m extra IDs there can be no more than m names before, after
        # or between any two original names. Zero is a fictitious lower bound.
        db.execute("CREATE TEMP TABLE rank_edits(id INTEGER PRIMARY KEY, slot INTEGER NOT NULL)")

        def gaps():
            slot = 0
            for (ident,) in db.execute("SELECT n FROM nodes ORDER BY node COLLATE BINARY"):
                if ident <= cut:
                    if slot >= ident * stride:
                        raise ValueError("Dictionary order is inconsistent")
                    slot = ident * stride
                else:
                    slot += 1
                    yield ident, slot

        db.executemany("INSERT INTO rank_edits VALUES(?,?)", gaps())
        assert db.execute("SELECT count(*) FROM rank_edits").fetchone()[0] == extra
        key = f"""CASE WHEN n <= {cut} THEN n * {stride} ELSE
                 (SELECT slot FROM rank_edits WHERE id = hits.n) END"""
    pages = db.execute("PRAGMA temp.page_count").fetchone()[0] - before
    size = pages * db.execute("PRAGMA temp.page_size").fetchone()[0]
    scope = "AND p IN (SELECT p FROM selected)" if restricted else ""
    sql = f"""SELECT (SELECT node FROM nodes WHERE nodes.n=hits.n)
        FROM (SELECT DISTINCT n FROM packed WHERE term=?1 {scope}
          UNION ALL SELECT DISTINCT n FROM packed WHERE term=?2 AND ?2!=?1 {scope}) hits
        GROUP BY n ORDER BY count(*) DESC,{key} LIMIT 6"""
    return sql, {"mode": "ordered", "extra": extra, "temp_bytes": size}


def controls():
    """Compare independent Python order, actual SQL and known failure boundaries."""
    rng = random.Random(4879)
    names = ["Ω", "Z", "ß", "é", "e\u0301", "0", "z", "a", "z_", "_", "中", "a A", "🐍"]
    terms = ("many", "other", "rare", "x", "missing")
    compared = 0
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
        CREATE TABLE nodes(n INTEGER PRIMARY KEY, node TEXT UNIQUE NOT NULL);
        CREATE TABLE packed(term TEXT, n INTEGER, p INTEGER, PRIMARY KEY(term,n,p)) WITHOUT ROWID;
        CREATE TEMP TABLE selected(p INTEGER PRIMARY KEY);
        INSERT INTO selected VALUES(1),(3);
        """)
        try:
            prepare(db, False, False)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a read outside the transaction")
        db.execute("BEGIN")
        assert prepare(db, True, True) == (None, {"mode": "authorized_view"})
        assert prepare(db, False, False)[0] is None
        db.executemany("INSERT INTO nodes VALUES(?,?)", [(2**62, "b"), (2**62 + 1, "a")])
        assert prepare(db, False, False) == (None, {"mode": "decoded"})
        db.rollback()
        for run in range(40):
            order = sorted(names)
            if run == 1:
                order.reverse()
            elif run > 1:
                pivot = rng.randrange(len(order))
                sample = order[pivot:]
                rng.shuffle(sample)
                order[pivot:] = sample
            labels = dict(zip(sorted(rng.sample(range(1, 501), len(order))), order, strict=True))
            triples = {
                (term, n, p)
                for term in terms[:-1]
                for n in labels
                for p in (1, 2, 3)
                if term == "many" or rng.random() < 0.3
            }
            for restricted in (True, False):
                db.execute("BEGIN")
                db.executemany("INSERT INTO nodes VALUES(?,?)", labels.items())
                db.executemany("INSERT INTO packed VALUES(?,?,?)", sorted(triples))
                sql, note = prepare(db, restricted, False)
                assert sql and note["mode"] == "ordered"
                if run < 2:
                    assert note["extra"] == (len(labels) - 1 if run else 0)
                for pair in itertools.product(terms, repeat=2):
                    votes = {n: set() for n in labels}
                    for term, n, p in triples:
                        if term in pair and (not restricted or p in {1, 3}):
                            votes[n].add(term)
                    expected = sorted((-len(v), labels[n]) for n, v in votes.items() if v)
                    assert db.execute(sql, pair).fetchall() == [(v,) for _, v in expected[:6]]
                    compared += 1
                db.rollback()
    return compared


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    print(controls(), "pair comparisons passed")
