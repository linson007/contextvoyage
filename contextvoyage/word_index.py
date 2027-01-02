"""Compact word postings for one immutable published generation.

IDs are assigned in SQLite BINARY order exactly once. They are private to the
replica, never returned to a client and never reused across publications.
"""

from __future__ import annotations

from functools import lru_cache

COMPILER_TAGS = ("typescript:", "java:", "go:", "kotlin:")
ROUTES = ("route:*", "scoped-route:*")
FORMAT = "ordered-postings-v1"
DECODE = "SELECT path,term,node FROM word_hits JOIN word_nodes USING(n) JOIN word_paths USING(p)"


def enabled(db):
    return (
        db.execute("SELECT 1 FROM main.metadata WHERE key='word_storage' AND value=?", (FORMAT,)).fetchone()
        is not None
    )


def route_node(column):
    return "(" + " OR ".join(f"{column} GLOB '{pattern}'" for pattern in ROUTES) + ")"


def build(db):
    """Operate only on the publisher's unexposed, merged output. Never compact a live writer."""
    from contextvoyage.publish_index import MARKER

    if db.execute("SELECT value FROM metadata WHERE key='replica'").fetchone() != (MARKER,):
        raise ValueError("Word compaction requires an unpublished replica")
    if not db.in_transaction:
        raise ValueError("Word compaction requires the pending publication transaction")
    db.execute("CREATE TABLE word_paths(p INTEGER PRIMARY KEY,path TEXT UNIQUE NOT NULL)")
    db.execute("CREATE TABLE word_nodes(n INTEGER PRIMARY KEY,node TEXT UNIQUE NOT NULL)")
    db.execute("INSERT INTO word_paths(path) SELECT DISTINCT path FROM words ORDER BY path COLLATE BINARY")
    db.execute("INSERT INTO word_nodes(node) SELECT DISTINCT node FROM words ORDER BY node COLLATE BINARY")
    db.execute("""CREATE TABLE word_hits(
        term TEXT NOT NULL, n INTEGER NOT NULL, p INTEGER NOT NULL, guard INTEGER NOT NULL,
        PRIMARY KEY(term,n,p)) WITHOUT ROWID""")
    # Only route IDs and compiler destinations need proof beyond a path grant.
    compiler = " OR ".join(f"instr(':'||node,':{tag}')>0" for tag in COMPILER_TAGS)
    db.execute(f"""INSERT INTO word_hits
        SELECT term,n,p,CASE WHEN {route_node("node")} THEN 1 WHEN {compiler} THEN 2 ELSE 0 END
        FROM words JOIN word_nodes USING(node) JOIN word_paths USING(path)""")
    # A proof looks up the handler for one path and route. The general
    # relation index otherwise scans all handlers once per guarded pair.
    db.execute("CREATE INDEX word_routes ON edges(path,dst) WHERE rel='handles'")
    # Check both directions before replacing the original. Both relations are sets.
    original = "SELECT path,term,node FROM words"
    for a, b in ((DECODE, original), (original, DECODE)):
        if db.execute(f"{a} EXCEPT {b} LIMIT 1").fetchone():
            raise ValueError("Decoded search words differ from publication input")
    db.execute("DROP TABLE words")
    db.execute("CREATE VIEW words AS " + DECODE)
    db.execute("INSERT INTO metadata VALUES('word_storage',?)", (FORMAT,))


def granted_paths(db, visible):
    """Turn up to sixteen folder grants into disjoint or overlapping numeric ranges.

    A prefix ending in / runs up to (but excludes) the same prefix ending in
    0 in SQLite BINARY order. Always use the server's path predicate for larger lists.
    """
    grants = db.execute("SELECT prefix FROM temp.permitted ORDER BY prefix LIMIT 17").fetchall()
    if len(grants) > 16:
        return f"EXISTS (SELECT 1 FROM main.word_paths WHERE p=h.p AND {visible})"
    ranges = []
    for (prefix,) in grants:
        end = prefix[:-1] + "0"
        low = db.execute("SELECT p FROM word_paths WHERE path>=? ORDER BY path LIMIT 1", (prefix,)).fetchone()
        high = db.execute(
            "SELECT p FROM word_paths WHERE path<? ORDER BY path DESC LIMIT 1", (end,)
        ).fetchone()
        if low and high and low[0] <= high[0]:
            ranges.append(f"h.p BETWEEN {int(low[0])} AND {int(high[0])}")
    return " OR ".join(ranges) or "0"


def restrict(db, visible, safe_scope, nested, guard):
    """Both text and numeric reads go through the same restricted postings."""
    ranges = granted_paths(db, visible)
    # Never reuse the ordinals after a grant change or publication.
    db.execute("CREATE TEMP TABLE word_scope AS SELECT value FROM main.metadata WHERE key='generation'")
    for event in ("INSERT", "DELETE", "UPDATE"):
        db.execute(f"""CREATE TEMP TRIGGER invalidate_words_{event} AFTER {event} ON temp.permitted
                        BEGIN DELETE FROM word_scope; END""")
    # Route handlers and (for nested grants) compiler destinations need
    # the ordinary visibility proof. Check only hits for the requested terms.
    direct = "guard=0" if nested else "guard IN (0,2)"
    db.execute(f"""CREATE TEMP VIEW word_hits AS
        SELECT h.term,h.n,h.p FROM main.word_hits h WHERE ({ranges}) AND {safe_scope}
        AND (SELECT value FROM temp.word_scope)=(SELECT value FROM main.metadata WHERE key='generation')
        AND ({direct} OR EXISTS (
            SELECT 1 FROM main.word_nodes JOIN main.word_paths WHERE p=h.p AND n=h.n {guard}
        ))""")
    db.execute("CREATE TEMP VIEW words AS " + DECODE)


@lru_cache(maxsize=16)
def statement(size):
    # terms() has already removed duplicates. Multiple paths for one word
    # contribute a single vote per node, including under overlapping grants.
    if size == 1:
        return """SELECT node FROM (
            SELECT DISTINCT n FROM word_hits WHERE term=? ORDER BY n LIMIT 6
        ) ranked JOIN word_nodes USING(n) ORDER BY n"""
    terms = ",".join("?" for _ in range(size))
    # Decode only the six winners. Reassert order after the join.
    return f"""SELECT node FROM (
        SELECT n,count(*) AS score FROM (
            SELECT DISTINCT term,n FROM word_hits WHERE term IN ({terms})
        ) hits GROUP BY n ORDER BY score DESC,n LIMIT 6
        ) ranked JOIN word_nodes USING(n) ORDER BY score DESC,n"""
