"""Test changes to a packed projection on disposable SQLite databases only.

Mirror the live writer's INSERT and DELETE effects, including cascade cleanup.
Check retained dictionary keys across commits and ranking against the ordinary
index. This is a measurement harness. It is not a compatible storage format.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import multiprocessing
import os
import random
import sqlite3
import subprocess
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from benchmarks import benchmark_caller_matrix as grid
from benchmarks import benchmark_word_storage as study
from contextvoyage import engine, graph

# Local keys are stable while a row lives but deliberately have no lexical meaning.
# References are counts of distinct triples. Only the disposable writer has triggers.
DUAL = """
CREATE TABLE paths(p INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, refs INTEGER NOT NULL CHECK(refs>=0));
CREATE TABLE nodes(n INTEGER PRIMARY KEY, node TEXT UNIQUE NOT NULL, refs INTEGER NOT NULL CHECK(refs>=0));
CREATE TABLE packed(term TEXT, n INTEGER REFERENCES nodes(n), p INTEGER REFERENCES paths(p),
    PRIMARY KEY(term,n,p)) WITHOUT ROWID;
CREATE INDEX packed_path ON packed(p);
INSERT INTO paths(path,refs) SELECT path,count(*) FROM words GROUP BY path;
INSERT INTO nodes(node,refs) SELECT node,count(*) FROM words GROUP BY node;
INSERT INTO packed SELECT term,n,p FROM words JOIN nodes USING(node) JOIN paths USING(path);
CREATE VIEW decoded AS SELECT path,term,node FROM packed JOIN nodes USING(n) JOIN paths USING(p);
CREATE TRIGGER mirror_add AFTER INSERT ON words BEGIN
    INSERT OR IGNORE INTO paths(path,refs) VALUES(new.path,0);
    INSERT OR IGNORE INTO nodes(node,refs) VALUES(new.node,0);
    INSERT INTO packed VALUES(new.term,(SELECT n FROM nodes WHERE node=new.node),
        (SELECT p FROM paths WHERE path=new.path));
    UPDATE paths SET refs=refs+1 WHERE path=new.path;
    UPDATE nodes SET refs=refs+1 WHERE node=new.node;
END;
CREATE TRIGGER mirror_remove AFTER DELETE ON words BEGIN
    DELETE FROM packed WHERE term=old.term AND n=(SELECT n FROM nodes WHERE node=old.node)
        AND p=(SELECT p FROM paths WHERE path=old.path);
    UPDATE paths SET refs=refs-1 WHERE path=old.path;
    UPDATE nodes SET refs=refs-1 WHERE node=old.node;
    DELETE FROM paths WHERE path=old.path AND refs=0;
    DELETE FROM nodes WHERE node=old.node AND refs=0;
END;
CREATE TRIGGER unsupported BEFORE UPDATE ON words BEGIN
    SELECT RAISE(ABORT,'unexpected update');
END;
"""
# This copy is unreadable by the current product. Only the experiment queries the view.
PROJECT = """
DROP TABLE words;
CREATE VIEW words AS SELECT path,term,node,p FROM packed JOIN nodes USING(n) JOIN paths USING(p);
UPDATE metadata SET value='shadow:lab' WHERE key='extractors';
VACUUM;
"""
SCOPES = {
    "reader": [],
    "orders": ["app0", "app1"],
    "nested": ["app0/src"],
    "overlap": ["app0", "app0/src"],
    "multilingual": ["app0", "rates_cs", "rates_kt", "rates_rs", "rates_ts"],
    "absent": ["not_selected"],
}


def sql_one(db, query):
    return db.execute(query).fetchone()[0]


def same(db):
    assert sql_one(db, "PRAGMA integrity_check") == "ok"
    assert not db.execute("PRAGMA foreign_key_check").fetchone()
    for left, right in [("words", "decoded"), ("decoded", "words")]:
        assert not db.execute(f"SELECT * FROM {left} EXCEPT SELECT * FROM {right} LIMIT 1").fetchone()
    for col, table in [("p", "paths"), ("n", "nodes")]:
        assert not db.execute(
            f"""SELECT 1 FROM {table} LEFT JOIN (SELECT {col}, count(*) c FROM packed GROUP BY {col})
            USING({col}) WHERE c IS NULL OR refs!=c LIMIT 1"""
        ).fetchone()
    return {t: sql_one(db, f"SELECT count(*) FROM {t}") for t in ("words", "paths", "nodes")}


def identity(db):
    sha = hashlib.sha256()
    for sql in (
        "SELECT * FROM words ORDER BY path,term,node",
        "SELECT * FROM paths ORDER BY p",
        "SELECT * FROM nodes ORDER BY n",
        "SELECT * FROM packed ORDER BY term,n,p",
    ):
        for row in db.execute(sql):
            sha.update(json.dumps(row, separators=(",", ":")).encode() + b"\n")
    return sha.hexdigest()


def premature_exit(path):
    # Simulate a stopped writer after enough uncommitted rows to spill to the WAL.
    with closing(sqlite3.connect(path)) as db:
        assert sql_one(db, "PRAGMA journal_mode") == "wal"
        db.execute("PRAGMA cache_size=16")
        db.execute("BEGIN IMMEDIATE")
        before = sql_one(db, "SELECT count(*) FROM words")
        db.execute("DELETE FROM words")
        assert before > 100 and sql_one(db, "SELECT count(*) FROM packed") == 0
        assert Path(str(path) + "-wal").stat().st_size > 32768
        os._exit(73)


def crash_test(lab):
    with closing(sqlite3.connect(lab)) as db:
        assert db.execute("PRAGMA main.wal_checkpoint(TRUNCATE)").fetchone() == (0, 0, 0)
        control = identity(db)
    proc = multiprocessing.get_context("spawn").Process(target=premature_exit, args=(lab,))
    proc.start()
    proc.join(180)
    if proc.is_alive():
        proc.terminate()
        proc.join()
    assert proc.exitcode == 73, proc.exitcode
    wal = Path(str(lab) + "-wal").stat().st_size
    with closing(sqlite3.connect(lab)) as db:
        assert identity(db) == control
        same(db)
    return {"exit": proc.exitcode, "uncommitted_wal_bytes": wal, "recovered": True}


def paired(a, b):
    for table in ("words", "files", "edges"):
        q = "SELECT path,digest FROM " if table == "files" else "SELECT * FROM "
        assert Counter(a.execute(q + table)) == Counter(b.execute(q + table))


def copy_db(db, path):
    with closing(sqlite3.connect(path)) as copy:
        db.backup(copy)
        copy.execute("PRAGMA journal_mode=DELETE")


def materialize(a, b, root, round_id):
    original, compressed = (root / f"{round_id}-{suffix}.sqlite" for suffix in ["reference", "packed"])
    copy_db(a, original)
    copy_db(b, compressed)
    with closing(sqlite3.connect(original)) as normal, closing(sqlite3.connect(compressed)) as alt:
        normal.execute("VACUUM")
        alt.executescript(PROJECT)
        engine.require_current_index(normal)
        try:
            engine.require_current_index(alt)
        except ValueError as e:
            assert "outdated" in str(e)
        else:
            raise AssertionError("Current reader accepted research copy")
        assert sql_one(alt, "PRAGMA integrity_check") == "ok"
        assert not alt.execute(
            "SELECT 1 FROM sqlite_master WHERE type='trigger' AND name LIKE 'mirror_%'"
        ).fetchone()
    return original, compressed


def editors(root, batch_source_files=0):
    f0 = root / "app0/src/unit0.py"
    f1 = root / "app1/src/unit1.py"
    yield "before"
    extra = f0.with_name("00_leading.py")
    extra.write_text("def aaa_inventory_fee(x): return x+100\n")
    yield "leading"
    backup = f0.read_text()
    f0.write_text("def fee_zero(x): return x+10\ndef buy_zero(x): return fee_zero(x)\n")
    yield "edit"
    hidden = root / "app3/src/relocated.py"
    f1.rename(hidden)
    yield "different_grant"
    f0.unlink()
    yield "delete"
    f0.write_text(backup)
    extra.unlink()
    hidden.rename(f1)
    yield "restore"
    for lang in grid.LANGUAGES:
        files, _ = grid.fixture(lang, holdout=True)
        for path, body in files.items():
            file = root / ("rates_" + lang) / path
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_text(body)
    yield "polyglot"
    for lang in grid.LANGUAGES:
        files, _ = grid.fixture(lang, holdout=True, edited=True)
        for path, body in files.items():
            (root / ("rates_" + lang) / path).write_text(body)
    yield "remove_calls"
    f0.write_text("def invalid(:\n")
    yield "parse_error"
    f0.write_text(backup)
    yield "repair"
    if batch_source_files:
        # Move a tenth of the original fixture within its folders. Leave the
        # rollback sentinel in place. Path-based names now have many new IDs.
        original = sorted(root.glob("app*/src/*"))
        assert len(original) == batch_source_files
        moved = [p for p in original if p != f0][: len(original) // 10]
        for file in moved:
            file.rename(file.with_name("aaa_" + file.name))
        assert f0.is_file() and len(original) == len(list(root.glob("app*/src/*")))
        yield "rename_batch"


PAIRS = (
    ("fee", "buy"),
    ("inventory", "ready"),
    ("100", "120"),
    ("100", "100"),
    ("reserve", "handle"),
    ("unit0", "unit1"),
    ("aaa", "fee"),
    ("week", "start"),
    ("invalid", "client"),
    ("absent", "unavailable"),
)


def ordered_lookup(db, restricted, *, counted=False):
    """Scope the current read transaction using the actual authorized view.

    Every visible record decodes one packed triple. Selecting all visible path
    IDs can add rows but cannot drop a visible row. If it adds even one, the
    path set is insufficient and we have to use the fully restricted view.
    These IDs are never reused after this connection closes.
    """
    db.execute("BEGIN")
    where = ""
    if restricted:
        if counted:
            # The authorized view is exactly the same. Collect path membership
            # and the count for the subset proof during a single pass over it.
            db.execute("CREATE TEMP TABLE selected(p INTEGER PRIMARY KEY, visible INTEGER NOT NULL)")
            db.execute("INSERT INTO selected SELECT p,count(*) FROM temp.words GROUP BY p")
        else:
            db.execute("CREATE TEMP TABLE selected(p INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO selected SELECT DISTINCT p FROM temp.words")
        where = "AND p IN (SELECT p FROM selected)"
        candidate = sql_one(db, "SELECT count(*) FROM packed WHERE 1 " + where)
        total = (
            "SELECT coalesce(sum(visible),0) FROM selected" if counted else "SELECT count(*) FROM temp.words"
        )
        if candidate != sql_one(db, total):
            return study.LEGACY

    # Decode ties using the existing text ordering. Ranking by append-order IDs
    # would change which six results are returned, even if the scores agree.
    return f"""WITH postings AS (
        SELECT DISTINCT n FROM packed WHERE term=?1 {where}
        UNION ALL
        SELECT DISTINCT n FROM packed WHERE term=?2 AND ?1!=?2 {where}
    ), scored AS (SELECT n,count(*) AS hits FROM postings GROUP BY n)
    SELECT node FROM scored JOIN nodes USING(n) ORDER BY hits DESC,node LIMIT 6"""


def prove_fallback(compare_order=False):
    with closing(sqlite3.connect(":memory:")) as db:
        engine.initialize_schema(db)
        allowed = "typescript:ui/mobile/visible.ts.pay"
        db.executemany(
            "INSERT INTO words VALUES(?,?,?)",
            [
                ("ui/mobile/code.ts", "pay", allowed),
                ("ui/mobile/code.ts", "pay", "typescript:ui/private.ts.pay"),
                ("ui/mobile/code.ts", "pay", "route:GET /configured-elsewhere"),
                ("ui/other.ts", "pay", "other"),
            ],
        )
        db.executescript(DUAL + PROJECT)
        graph.restrict(db, ["ui/mobile"])
        query = ordered_lookup(db, True)
        assert query == study.LEGACY
        if compare_order:
            from replay_word_order import prepare

            db.rollback()
            query = ordered_lookup(db, True, counted=True)
            assert query == study.LEGACY
            assert prepare(db, True, query == study.LEGACY) == (None, {"mode": "authorized_view"})
        assert db.execute(query, ("pay", "pay")).fetchall() == [(allowed,)]
        return True


def paired_prepare(lab, path, allowed, control_first):
    """Alternate which of two independent read connections pays any cold-start cost."""
    with closing(sqlite3.connect(path)) as reference:
        graph.restrict(reference, allowed)
        times = {}
        queries = {}
        steps = [(reference, "control"), (lab, "counted")]
        if not control_first:
            steps.reverse()
        for db, method in steps:
            start = perf_counter()
            queries[method] = ordered_lookup(db, True, counted=method == "counted")
            times[method] = round((perf_counter() - start) * 1000, 4)
        visible = "SELECT p FROM selected ORDER BY p"
        assert reference.execute(visible).fetchall() == lab.execute(visible).fetchall()
        assert queries["counted"] == queries["control"]
        return queries["counted"], {
            "extra_ms": times["counted"],
            "control_ms": times["control"],
            "control_first": control_first,
            "fallback": queries["counted"] == study.LEGACY,
        }


def readings(paths, repeats, compare_order=False, control_first=True):
    differing = []
    calls = 0
    useful = 0
    timings = {}
    preparation = {}
    for scope, allowed in SCOPES.items():
        with closing(sqlite3.connect(paths[0])) as source, closing(sqlite3.connect(paths[1])) as lab:
            for db in (source, lab):
                graph.restrict(db, allowed)
            if compare_order and allowed:
                query, preparation[scope] = paired_prepare(lab, paths[1], allowed, control_first)
            else:
                start = perf_counter()
                query = ordered_lookup(lab, bool(allowed))
                preparation[scope] = {
                    "extra_ms": round((perf_counter() - start) * 1000, 4),
                    "fallback": query == study.LEGACY,
                }
            methods = (study.LEGACY, study.LEGACY, query)
            if compare_order:
                from replay_word_order import prepare

                start = perf_counter()
                ordered, note = prepare(lab, bool(allowed), query == study.LEGACY)
                note["build_ms"] = round((perf_counter() - start) * 1000, 4)
                preparation[scope]["order"] = note
                methods = (study.LEGACY, query, ordered or query)
            original = Counter(source.execute("SELECT path,term,node FROM words"))
            assert original == Counter(lab.execute("SELECT path,term,node FROM words"))
            if scope == "absent":
                assert not original
            pair_times = []
            for pair in PAIRS:
                expected = source.execute(study.LEGACY, pair).fetchall()
                assert lab.execute(study.LEGACY, pair).fetchall() == expected
                assert lab.execute(query, pair).fetchall() == expected
                if compare_order:
                    assert lab.execute(methods[2], pair).fetchall() == expected
                calls += 1
                useful += bool(expected)
                if (
                    scope == "reader"
                    and lab.execute(study.RANK.format(scope=""), pair).fetchall() != expected
                ):
                    differing.append(list(pair))
                if repeats and scope in ("reader", "nested") and pair in PAIRS[:3] and expected:
                    results = [[], [], []]
                    rng = random.Random(21)
                    for i in range(repeats + 3):
                        order = [0, 1, 2]
                        rng.shuffle(order)
                        for ix in order:
                            db = (source, lab, lab)[ix]
                            sql = methods[ix]
                            start = perf_counter()
                            values = db.execute(sql, pair).fetchall()
                            took = (perf_counter() - start) * 1000
                            assert values == expected
                            if i >= 3:
                                results[ix].append(took)
                    p95 = [round(sorted(ns)[math.ceil(repeats * 0.95) - 1], 5) for ns in results]
                    pair_times.append(
                        {"terms": pair, "median_ms": [round(median(ns), 5) for ns in results], "p95_ms": p95}
                    )
            if pair_times:
                timings[scope] = pair_times
    return {
        "checks": calls,
        "nonempty": useful,
        "unsafe_integer_order": differing,
        "reads": timings,
        "preparation": preparation,
    }


def former_client(cli, paths, home):
    env = {
        "HOME": str(home),
        "PATH": os.environ["PATH"],
        "LANG": "en_US.UTF-8",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    for i, path in enumerate(paths):
        reply = subprocess.run(
            [cli, "--db", path, "index_status"],
            text=True,
            cwd=home,
            env=env,
            capture_output=True,
            timeout=60,
            check=False,
        )
        if i == 0:
            assert not reply.returncode, reply.stderr[-120:]
            assert json.loads(reply.stdout)
        else:
            assert reply.returncode and "outdated" in reply.stderr, reply.stderr[-120:]


def single(kind, total, old, repeats, compare_order=False):
    with TemporaryDirectory() as work:
        area = Path(work).resolve()
        source, lab, root = area / "original.db", area / "lab.db", area / "sources"
        study.populate(root, kind, total)
        rows = []
        rng = random.Random(29705)
        with closing(sqlite3.connect(source)) as ref, closing(sqlite3.connect(lab)) as db:
            options = {"code": kind != "graph", "region_chunks": kind == "regions"}
            assert not engine.index(ref, root, **options)["errors"]
            ref.backup(db)
            for handle in [ref, db]:
                assert sql_one(handle, "PRAGMA journal_mode=WAL") == "wal"
                handle.execute("PRAGMA foreign_keys=ON")
            db.executescript(DUAL)
            db.commit()
            for round_id, label in enumerate(editors(root, total if compare_order else 0)):
                gen = "SELECT value FROM metadata WHERE key='generation'"
                with closing(sqlite3.connect(lab)) as reader, closing(sqlite3.connect(source)) as peer:
                    for handle in (ref, db):
                        # The indexer also has a temporary schema. Only the database uses WAL.
                        assert handle.execute("PRAGMA main.wal_checkpoint(TRUNCATE)").fetchone() == (0, 0, 0)
                    reader.execute("BEGIN")
                    peer.execute("BEGIN")
                    old_peer = sql_one(peer, gen)
                    old_generation = sql_one(reader, gen)
                    old_count = sql_one(reader, "SELECT count(*) FROM packed")
                    assert old_count == sql_one(peer, "SELECT count(*) FROM words")
                    order = [0, 1]
                    times = [0.0, 0.0]
                    issues = []
                    rng.shuffle(order)
                    if round_id:
                        for index in order:
                            handle = (ref, db)[index]
                            start = perf_counter()
                            changes = engine.index(handle, root, **options)
                            times[index] = round((perf_counter() - start) * 1000, 4)
                            issues.append(len(changes["errors"]))
                        assert issues == ([1, 1] if label == "parse_error" else [0, 0]), (label, issues)
                    assert sql_one(reader, gen) == old_generation
                    assert sql_one(reader, "SELECT count(*) FROM packed") == old_count
                    assert (
                        sql_one(peer, gen) == old_peer
                        and sql_one(peer, "SELECT count(*) FROM words") == old_count
                    )
                    reader.rollback()
                    peer.rollback()
                    assert sql_one(reader, gen) == sql_one(db, gen)
                    assert sql_one(peer, gen) == sql_one(ref, gen)
                    assert (sql_one(db, gen) == old_generation) == (round_id == 0)
                    assert (sql_one(ref, gen) == old_peer) == (round_id == 0)
                    wal = [Path(str(name) + "-wal").stat().st_size for name in (source, lab)]
                counts = same(db)
                paired(ref, db)
                with TemporaryDirectory(dir=area) as private:
                    pages = [
                        sql_one(h, "PRAGMA page_count") * sql_one(h, "PRAGMA page_size") for h in (ref, db)
                    ]
                    files = materialize(ref, db, Path(private), round_id)
                    sizes = [path.stat().st_size for path in files]
                    if old and label in ("before", "repair"):
                        former_client(old, files, area)
                    lookups = readings(
                        files,
                        repeats if label in ("repair", "rename_batch") else 0,
                        compare_order,
                        round_id % 2 == 0,
                    )
                rows.append(
                    dict(
                        step=label,
                        **counts,
                        checks=lookups,
                        update_ms=times,
                        first=order[0],
                        wal=wal,
                        logical_bytes=pages,
                        bytes=sizes,
                        saving_percent=round(100 * (1 - sizes[1] / sizes[0]), 2),
                    )
                )
            assert rows[0]["words"] == rows[5]["words"]
        crash = crash_test(lab)
        with closing(sqlite3.connect(source)) as ref, closing(sqlite3.connect(lab)) as db:
            paired(ref, db)
            # Drop only the duplicate representation. Use the original writer for one more change.
            db.executescript("""
              DROP TRIGGER mirror_add;
              DROP TRIGGER mirror_remove;
              DROP TRIGGER unsupported;
              DROP VIEW decoded;
              DROP TABLE packed;
              DROP TABLE paths;
              DROP TABLE nodes;
            """)
            engine.require_current_index(db)
            (root / "app0/src/unit0.py").write_text("def after_rollback(): return 1\n")
            for handle in (ref, db):
                assert not engine.index(handle, root, **options)["errors"]
            paired(ref, db)
            assert sql_one(db, "PRAGMA integrity_check") == "ok"
        return {
            "workload": kind,
            "partial_grant_falls_back": prove_fallback(compare_order),
            "base_files": total,
            "history": rows,
            "roll_back_equal": True,
            "crash": crash,
            "sqlite": sqlite3.sqlite_version,
            "python": sys.version.split()[0],
            "repeats": repeats,
            "older_reader_guard": bool(old),
        }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=1000)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument(
        "--compare-order",
        action="store_true",
        help="Also rename a tenth of the files. Time the reference, decoded ties and an integer order map.",
    )
    parser.add_argument("--previous-cli", type=Path, help="Trusted CLI installed from the original release")
    parser.add_argument(
        "--kinds",
        nargs="+",
        choices=("graph", "regions", "contracts"),
        default=("graph", "regions", "contracts"),
    )
    args = parser.parse_args()
    if args.files < 150 or args.repeats < 5:
        parser.error("Use at least 150 files and five repetitions")
    for name in args.kinds:
        print(
            json.dumps(
                single(
                    name,
                    args.files,
                    args.previous_cli.resolve(strict=True) if args.previous_cli else None,
                    args.repeats,
                    args.compare_order,
                )
            ),
            flush=True,
        )
