"""Regression replay for Java test literals in Apache Commons, without executing source."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from benchmarks.benchmark_transfer import OWNER_TRIAL, PINS
from contextvoyage import engine


def replay(root):
    output = {}
    for name, sha in (("commons-lang", OWNER_TRIAL["commons-lang"]), ("commons-text", PINS["commons-text"])):
        with closing(sqlite3.connect(":memory:")) as db:
            result = engine.index(db, root / name, True, pins=[sha], code=True, region_chunks=True)
            count = db.execute(
                "SELECT count(*) FROM regions WHERE path LIKE '%OssFuzzTest.java' AND kind='method'"
            ).fetchone()[0]
            if not count or result["errors"]:
                raise ValueError("Incomplete Java index")
            output[name] = {
                "revision": sha,
                "files": db.execute("SELECT count(*) FROM files").fetchone()[0],
                "errors": 0,
                "recovered_methods": count,
            }
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(replay(parser.parse_args().root), indent=2))
