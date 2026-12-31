"""Rebuild disposable source-search tables from an exact offline base and compact layer."""

import hashlib
import sqlite3
from contextlib import closing
from time import perf_counter

from benchmarks.benchmark_repairs import EDITS
from contextvoyage import context, engine


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def restore(db, base, layer, pins):
    """Inputs must be closed, trusted, immutable SQLite files in the disposable workspace."""
    if pins != (fingerprint(base), fingerprint(layer)):
        raise ValueError("Snapshot mismatch")
    engine.initialize_schema(db)
    context.configure(db, True)
    for name, path in (("base", base), ("layer", layer)):
        db.execute(f"ATTACH DATABASE ? AS {name}", (path.resolve().as_uri() + "?mode=ro",))
    with db:
        db.execute("""INSERT INTO files SELECT * FROM base.files EXCEPT SELECT * FROM layer.removed_files
            UNION ALL SELECT * FROM layer.added_files""")
        db.execute("""INSERT INTO chunks(path,start,vector)
            SELECT path,start,vector FROM base.chunks b WHERE NOT EXISTS
            (SELECT 1 FROM layer.removed_chunks r WHERE r.path=b.path AND r.start=b.start)
            UNION ALL SELECT path,start,vector FROM layer.added_chunks ORDER BY path,start""")
        db.execute("""INSERT INTO code_search(rowid,header,body)
            SELECT c.id,s.header,s.body FROM main.chunks c JOIN base.chunks b USING(path,start)
            JOIN base.code_search s ON s.rowid=b.id WHERE NOT EXISTS
            (SELECT 1 FROM layer.removed_chunks r WHERE r.path=b.path AND r.start=b.start)
            UNION ALL SELECT c.id,a.header,a.body FROM main.chunks c JOIN layer.added_chunks a USING(path,start)""")
        if context.trigrams(db):
            db.execute(
                "INSERT INTO code_trigrams(rowid,header,body) SELECT rowid,header,body FROM code_search"
            )
        if db.execute("PRAGMA main.integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Invalid restored database")
        db.execute("INSERT INTO code_search(code_search) VALUES('integrity-check')")


def verify(base, layer, head, queries):
    pins = fingerprint(base), fingerprint(layer)
    with closing(sqlite3.connect(":memory:", uri=True)) as db, closing(sqlite3.connect(head)) as clean:
        try:
            restore(db, head, layer, pins)
        except ValueError as error:
            if str(error) != "Snapshot mismatch":
                raise
        else:
            raise ValueError("Wrong base accepted")
        start = perf_counter()
        restore(db, base, layer, pins)
        elapsed = round(1000 * (perf_counter() - start), 2)
        query = """SELECT path,start,digest,header,body,vector FROM chunks JOIN files USING(path)
                 JOIN code_search ON code_search.rowid=id ORDER BY path,start"""
        if db.execute(query).fetchall() != clean.execute(query).fetchall():
            raise ValueError("Source recovery mismatch")
        verified = {}
        for strategy in ("literal", "bm25", "semantic", "hybrid"):
            verified[strategy] = 0
            for symbol, q in zip(EDITS, queries):
                text = symbol if strategy == "literal" else q

                def ranking(conn, text=text, strategy=strategy):
                    return [
                        (h["path"], h["line"], h["digest"])
                        for h in context.search_code(conn, text, strategy, 10)["matches"]
                    ]

                expected = ranking(clean)
                if ranking(db) != expected:
                    raise ValueError("Search mismatch")
                verified[strategy] += int(bool(expected))
        return {
            "restore_ms": elapsed,
            "wrong_base_rejected": True,
            "queries_per_strategy": len(queries),
            "nonempty_matches": verified,
            "chunks": db.execute("SELECT count(*) FROM chunks").fetchone()[0],
        }
