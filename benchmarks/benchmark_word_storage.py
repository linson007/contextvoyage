"""Compare a disposable immutable search layout to a packed, unmodified ContextVoyage index.

Never accepts a user database. The shadow copy is not a compatible v1 index.
Dense, lexicographic IDs belong to one generation and must be rebuilt on edits.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter

from contextvoyage import engine, graph

SCHEMA = """
CREATE TABLE paths(p INTEGER PRIMARY KEY, path TEXT UNIQUE);
CREATE TABLE nodes(n INTEGER PRIMARY KEY, node TEXT UNIQUE);
INSERT INTO paths(path) SELECT DISTINCT path FROM words ORDER BY path;
INSERT INTO nodes(node) SELECT DISTINCT node FROM words ORDER BY node;
CREATE TABLE packed(term TEXT, n INTEGER, p INTEGER, PRIMARY KEY(term,n,p)) WITHOUT ROWID;
INSERT INTO packed SELECT term, n, p FROM words JOIN nodes USING(node) JOIN paths USING(path);
CREATE INDEX packed_path ON packed(p);
CREATE VIEW decoded AS SELECT path,term,node FROM packed JOIN nodes USING(n) JOIN paths USING(p);
"""
LEGACY = """SELECT node FROM words WHERE term IN (?,?)
    GROUP BY node ORDER BY count(DISTINCT term) DESC,node LIMIT 6"""
RANK = """SELECT node FROM (
    SELECT n,count(DISTINCT term) AS score FROM packed WHERE term IN (?,?) {scope}
    GROUP BY n ORDER BY score DESC,n LIMIT 6
    ) ranked JOIN nodes USING(n) ORDER BY score DESC, n"""
SCALAR = """SELECT (SELECT node FROM nodes WHERE nodes.n=packed.n)
    FROM packed WHERE term IN (?,?) {scope}
    GROUP BY n ORDER BY count(DISTINCT term) DESC,n LIMIT 6"""


def postings(scope, terms=2):
    """One sorted list per distinct search term. Apply the grant before counting hits.

    A node may occur in several paths for a term. The (term,n,p) key lets
    SQLite discard consecutive copies in each list without decoding text.
    Parameter numbers allow all branches to share the same grant bounds.
    """
    if not 1 <= terms <= 16:
        raise ValueError("Use 1–16 terms for the posting list experiment.")
    branches = []
    for i in range(1, terms + 1):
        unique = "" if i == 1 else f" AND ?{i} NOT IN (" + ",".join(f"?{k}" for k in range(1, i)) + ")"
        branches.append(f"SELECT DISTINCT n FROM packed WHERE term=?{i}{unique} {scope}")
    union = " UNION ALL ".join(branches)
    return f"""SELECT (SELECT node FROM nodes WHERE nodes.n=hits.n)
        FROM ({union}) hits GROUP BY n ORDER BY count(*) DESC,n LIMIT 6"""


def populate(root, workload, files):
    for i in range(files):
        directory = root / f"app{i % 10}" / "src"
        directory.mkdir(exist_ok=True, parents=True)
        if workload == "contracts":
            if i % 4 == 0:
                source = (
                    f'@app.post("/inventory/{i}")\ndef register_{i}(sku):\n'
                    f'    broker.publish("inventory.ready.{i}", sku)\n'
                )
            elif i % 4 == 1:
                source = (
                    f'@broker.subscriber("inventory.ready.{i - 1}")\ndef handle_{i}(sku):\n'
                    '    requests.post("https://log.example/warehouse", json=sku)\n'
                )
            elif i % 4 == 2:
                source = f'def reserve_{i}(sku):\n    return requests.post("https://store.example/inventory/{i - 2}",json=sku)\n'
            else:
                (directory / f"balance_{i}.sql").write_text(
                    f"SELECT sku, stock FROM products WHERE id={i};\n"
                )
                continue
        else:
            source = (
                f'def fee_{i}(price):\n    """Calculate purchase fee for product {i}."""\n'
                f"    return price * 2\n\ndef buy_{i}(price):\n    return fee_{i}(price)\n"
            )
        (directory / f"unit{i}.py").write_text(source)


def shadow(source, target, proof="sets"):
    if proof not in ("sets", "ranges"):
        raise ValueError("Unknown grant check")
    start = perf_counter()
    with closing(sqlite3.connect(source)) as live, closing(sqlite3.connect(target)) as db:
        live.backup(db)
        db.executescript(SCHEMA)
        packed = perf_counter()
        for a, b in (("words", "decoded"), ("decoded", "words")):
            if db.execute(f"SELECT * FROM {a} EXCEPT SELECT * FROM {b} LIMIT 1").fetchone():
                raise AssertionError(f"Decoded keys differ in {a}")
        # Only the disposable clone loses the original table.
        view = "SELECT * FROM decoded"
        if proof == "ranges":
            view = "SELECT path,term,node,p FROM packed JOIN nodes USING(n) JOIN paths USING(p)"
        db.executescript(f"DROP TABLE words; CREATE VIEW words AS {view}; VACUUM;")
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        return dict(
            build_ms=round((packed - start) * 1000, 2),
            verify_and_pack_ms=round((perf_counter() - packed) * 1000, 2),
        )


def ranges_equal(alt, clause, values):
    """Check one immutable snapshot. Never infer visibility from path membership alone.

    Verify the path projection on the small dictionary. The real restricted
    view is a WHERE filter over a one-to-one decode of the same packed rows.
    Within the verified ranges it can only remove rows. Thus equal counts
    prove none were removed, without two sorts of all decoded triples.
    """
    mismatch = alt.execute(
        f"""SELECT 1 FROM paths WHERE ({clause}) != EXISTS (
            SELECT 1 FROM temp.permitted WHERE substr(path,1,length(prefix))=prefix
        ) LIMIT 1""",
        values,
    ).fetchone()
    if mismatch:
        return False
    packed = alt.execute(f"SELECT count(*) FROM packed WHERE {clause}", values).fetchone()
    visible = alt.execute(f"SELECT count(*) FROM temp.words WHERE {clause}", values).fetchone()
    return packed == visible


def queries(alt, allowed, lookup="join", terms=2, proof="sets"):
    """Prepare one grant on one immutable connection. Always use the real visibility rules."""
    if proof not in ("sets", "ranges"):
        raise ValueError("Unknown grant check")
    if lookup != "postings" and terms != 2:
        raise ValueError("Only the posting list experiment accepts variable counts.")

    def rank(scope):
        if lookup == "postings":
            return postings(scope, terms)
        return {"join": RANK, "scalar": SCALAR}[lookup].format(scope=scope)

    if not allowed:
        return rank(""), ()
    graph.restrict(alt, allowed)
    # A packed snapshot sorts path IDs exactly as the SQLite BINARY collation.
    # Build each prefix range once per connection. Filter rows before ranking.
    values = []
    for grant in allowed:
        lo, hi = alt.execute(
            "SELECT min(p),max(p) FROM paths WHERE path>=? AND path<?", (grant + "/", grant + "0")
        ).fetchone()
        if lo is not None:
            values.extend([lo, hi])
    if not values:
        assert not alt.execute("SELECT 1 FROM words LIMIT 1").fetchone()
        return rank("AND 0"), ()
    clause = " OR ".join(["p BETWEEN ? AND ?"] * (len(values) // 2))
    # A nested grant can hide compiler targets even on a visible path. Route
    # visibility can depend on evidence in another folder. Prove that the ID
    # ranges represent the exact authorized rows before reusing them. Otherwise
    # query the normal restricted view over the decoded snapshot on every read.
    if proof == "ranges":
        equal = ranges_equal(alt, clause, values)
    else:
        ranged = f"SELECT path,term,node FROM packed JOIN paths USING(p) JOIN nodes USING(n) WHERE {clause}"
        scoped = "SELECT path,term,node FROM words"
        equal = all(
            not alt.execute(f"SELECT 1 FROM ({left} EXCEPT {right}) LIMIT 1", values).fetchone()
            for left, right in ((ranged, scoped), (scoped, ranged))
        )
    if not equal:
        return LEGACY.replace("?,?", ",".join(["?"] * terms)), ()
    if lookup == "postings":
        clause = " OR ".join(
            f"p BETWEEN ?{i + terms + 1} AND ?{i + terms + 2}" for i in range(0, len(values), 2)
        )
    return rank(f"AND ({clause})"), tuple(values)


def measure(source, target, workload, repeats, lookup, proof="sets"):
    result = {}
    setup = {}
    for label, allowed in (
        ("unscoped", []),
        ("folder", ["app0", "app1"]),
        ("nested", ["app0/src"]),
        ("missing", ["absent"]),
    ):
        with closing(sqlite3.connect(source)) as live, closing(sqlite3.connect(target)) as alt:
            start = perf_counter()
            graph.restrict(live, allowed)
            middle = perf_counter()
            sql, extra = queries(alt, allowed, lookup, proof=proof)
            end = perf_counter()
            setup[label] = dict(
                original_ms=round((middle - start) * 1000, 3),
                shadow_ms=round((end - middle) * 1000, 3),
                decoded_fallback=sql == LEGACY,
            )
            original = dict(live.execute("SELECT path,count(*) FROM words GROUP BY path"))
            reconstructed = dict(alt.execute("SELECT path,count(*) FROM words GROUP BY path"))
            assert original == reconstructed
            terms = {"rare": ("100", "120"), "common": ("fee", "buy"), "mixed": ("price", "140")}
            if workload == "contracts":
                terms.update(common=("inventory", "ready"), mixed=("sku", "140"))
            for kind, pair in terms.items():
                # Match the production top six and test negative and grant controls separately.
                for variants in [
                    pair,
                    ("nonexistent", "elsewhere"),
                    ("101", "109"),
                    ("100", "100"),
                    ("stock", "warehouse"),
                ]:
                    expected = live.execute(LEGACY, variants).fetchall()
                    assert expected == alt.execute(sql, variants + extra).fetchall(), (label, kind, variants)
                if label == "missing":
                    continue
                expected = live.execute(LEGACY, pair).fetchall()
                assert expected, (workload, kind, label)
                samples = {"original": [], "shadow": []}
                order = list(samples)
                rng = random.Random(52)
                for i in range(repeats + 5):
                    rng.shuffle(order)
                    for name in order:
                        db, statement, params = (
                            (live, LEGACY, pair) if name == "original" else (alt, sql, pair + extra)
                        )
                        start = perf_counter()
                        got = db.execute(statement, params).fetchall()
                        elapsed = perf_counter() - start
                        assert got == expected
                        if i >= 5:
                            samples[name].append(elapsed * 1000)

                def stat(values):
                    return dict(
                        p50_ms=round(median(values), 5),
                        p95_ms=round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 5),
                    )

                row = {k: stat(v) for k, v in samples.items()}
                row["delta_p95_percent"] = round(
                    100 * (row["shadow"]["p95_ms"] / row["original"]["p95_ms"] - 1), 2
                )
                result[label + "_" + kind] = row
    return result, setup


def benchmark(workload, files, repeats, lookup="join", proof="sets"):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        root = folder / "root"
        source, target = folder / "original.db", folder / "shadow.db"
        populate(root, workload, files)
        with closing(sqlite3.connect(source)) as live:
            stats = engine.index(live, root, code=workload != "graph", region_chunks=workload == "regions")
            assert not stats["errors"] and stats["reindexed"] == files
            live.execute("VACUUM")
            rows = live.execute("SELECT count(*) FROM words").fetchone()[0]
        build = shadow(source, target, proof)
        size = source.stat().st_size
        alternate = target.stat().st_size
        savings = round(100 * (1 - alternate / size), 2)
        cases, setup = measure(source, target, workload, repeats, lookup, proof)
        # Exercise the rebuild requirement on removal, a rename, and insertion before all old IDs.
        (root / "app0/src/unit0.py").unlink()
        (root / "app1/src/unit1.py").rename(root / "app1/src/renamed.py")
        (root / "aaa.py").write_text("def aardvark(): return 1\n")
        with closing(sqlite3.connect(source)) as live:
            stats = engine.index(live, root, code=workload != "graph", region_chunks=workload == "regions")
            assert not stats["errors"] and stats["removed"] == 2
        shadow(source, folder / "rebuilt.db", proof)
        failed = [name for name, row in cases.items() if row["delta_p95_percent"] > 10]
        return dict(
            workload=workload,
            lookup=lookup,
            grant_proof=proof,
            setup=setup,
            files=files,
            word_rows=rows,
            original_bytes=size,
            shadow_bytes=alternate,
            saving_percent=savings,
            **build,
            repeats=repeats,
            decoded_and_rankings_equal=True,
            rebuild_equal=True,
            cases=cases,
            failed_latency=failed,
            gates_passed=savings >= 20 and not failed,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=3000)
    parser.add_argument("--repeats", type=int, default=60)
    parser.add_argument(
        "--grant-proof",
        choices=("sets", "ranges"),
        default="sets",
        help="Compare complete triples, or prove path intervals and check the restricted row counts.",
    )
    parser.add_argument(
        "--lookup",
        choices=("join", "scalar", "postings"),
        default="join",
        help="Compare a final join, scalar decode, or one ordered posting list per term.",
    )
    args = parser.parse_args()
    if not __debug__ or args.files < 150 or args.repeats < 5:
        parser.error("Enable assertions and use at least 150 files and five samples.")
    for kind in ("graph", "regions", "contracts"):
        print(
            json.dumps(benchmark(kind, args.files, args.repeats, args.lookup, args.grant_proof)), flush=True
        )
