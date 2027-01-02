"""Isolate a storage alternative in a disposable SQLite database. No migrations."""

import json
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path

from contextvoyage import engine

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "shop"
    root.mkdir()
    for i in range(3000):
        folder = root / f"app{i % 10}"
        folder.mkdir(exist_ok=True)
        (folder / f"unit{i}.py").write_text(
            f"def fee_{i}(price):\n    return price * 2\ndef buy_{i}(price):\n    return fee_{i}(price)\n"
        )
    db = sqlite3.connect(Path(tmp) / "diag.sqlite")
    assert engine.index(db, root)["reindexed"] == 3000
    db.executescript("""
    CREATE TABLE path_dict(id INTEGER PRIMARY KEY, path TEXT UNIQUE);
    CREATE TABLE node_dict(id INTEGER PRIMARY KEY, node TEXT UNIQUE);
    CREATE TABLE compact_words(p INTEGER,term TEXT,n INTEGER,PRIMARY KEY(p,term,n)) WITHOUT ROWID;
    INSERT INTO path_dict(path) SELECT DISTINCT path FROM words ORDER BY path;
    INSERT INTO node_dict(node) SELECT DISTINCT node FROM words ORDER BY node;
    INSERT INTO compact_words SELECT p.id,term,n.id FROM words w JOIN path_dict p ON p.path=w.path
        JOIN node_dict n ON n.node=w.node;
    CREATE INDEX compact_lookup ON compact_words(term,n);
    CREATE VIEW decoded AS SELECT p.path AS path,w.term AS term,d.node AS node
        FROM compact_words w JOIN node_dict d ON d.id=w.n JOIN path_dict p ON p.id=w.p;
    """)
    for a, b in [("words", "decoded"), ("decoded", "words")]:
        assert not db.execute(f"select * from {a} except select * from {b} limit 1").fetchone()

    def bytes_by_table():
        return dict(db.execute("SELECT name,sum(pgsize) FROM dbstat GROUP BY name"))

    sizes = bytes_by_table()

    def measure():
        original = sizes["words"] + sizes["lookup"]
        alt = sum(b for k, b in sizes.items() if k in ("compact_words", "compact_lookup") or "_dict" in k)
        return dict(original=original, alternative=alt, original_index=sum(sizes.values()) - alt)

    result = dict(
        files=3000,
        rows=db.execute("select count(*) from words").fetchone()[0],
        before=measure(),
        all_rows_equal=True,
        cases={},
    )
    for label, params in [
        ("rare", ("1951", "2041")),
        ("common", ("fee", "buy")),
        ("mixed", ("price", "2345")),
    ]:
        samples = {"words": [], "decoded": [], "group_first": []}
        order = list(samples)
        for i in range(14):
            answers = []
            for name in order[i % 3 :] + order[: i % 3]:
                start = time.perf_counter()
                sql = (
                    """SELECT d.node FROM (
                    SELECT n,count(DISTINCT term) AS score FROM compact_words WHERE term IN (?,?) GROUP BY n
                    ) ranked JOIN node_dict d ON d.id=ranked.n ORDER BY score DESC,d.node LIMIT 6"""
                    if name == "group_first"
                    else f"SELECT node FROM {name} WHERE term IN (?,?) GROUP BY node ORDER BY count(DISTINCT term) DESC,node LIMIT 6"
                )
                answers.append(db.execute(sql, params).fetchall())
                if i >= 2:
                    samples[name].append((time.perf_counter() - start) * 1000)
            assert answers[0] == answers[1] == answers[2] and answers[0]
        result["cases"][label] = {name: round(statistics.median(s), 3) for name, s in samples.items()}
    db.execute("VACUUM")
    sizes = bytes_by_table()
    result["packed"] = measure()
    print(json.dumps(result, indent=2))
    db.close()
