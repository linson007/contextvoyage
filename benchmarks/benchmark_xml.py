"""Verify Git XML decoding, retained lines, and raw Git blob digests in Spring WS."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from benchmarks.benchmark_layers import PINS
from contextvoyage import context, engine
from contextvoyage.git_sources import git


def replay(repo):
    sha = PINS["spring-ws"]
    with closing(sqlite3.connect(":memory:")) as db:
        result = engine.index(db, repo, True, code=True, region_chunks=True, pins=[sha])
        rows = db.execute(
            "SELECT path,digest FROM files WHERE path GLOB '*/soap11-utf16-??-bom.xml' ORDER BY path"
        ).fetchall()
        if len(rows) != 2:
            raise ValueError("Missing SOAP fixtures")
        for path, digest in rows:
            data = git(repo, "show", sha + ":" + path)
            page = context.file_at(db, path, digest, line=1, count=2)
            if (
                hashlib.sha256(data).hexdigest() != digest
                or page["untrusted_lines"] != data.decode("utf-16").splitlines()[:2]
            ):
                raise ValueError("Invalid text or digest")
        return {
            "revision": sha,
            "files": db.execute("SELECT count(*) FROM files").fetchone()[0],
            "errors": len(result["errors"]),
            "verified_utf16": len(rows),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    print(json.dumps(replay(parser.parse_args().repo), indent=2))
