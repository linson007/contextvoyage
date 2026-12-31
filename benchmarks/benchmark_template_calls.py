"""Score a pinned FastAPI checkout and a separate Repowise index against frozen sites."""

import argparse
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_call_comparison as compare
from benchmarks import benchmark_enterprise as enterprise
from benchmarks import benchmark_frozen as frozen
from benchmarks import reference_sites
from contextvoyage import __version__, web

LABELS = Path(__file__).with_name("template_sites.json")
EXPECTED = "1b5a341beba6241aceaac26f8f44201a750026e2f6baa34d024e4efaf393331f"


def score(spec, observed):
    return dict(
        compare.metrics(spec["files"], observed),
        differences=reference_sites.compare(spec["files"], observed)["misses"],
    )


def measure(checkout, wiki_db, dashboard=False):
    data = LABELS.read_bytes()
    if hashlib.sha256(data).hexdigest() != EXPECTED:
        raise ValueError("Unexpected FastAPI site labels.")
    spec = json.loads(data)
    enterprise.verify(checkout, spec)
    with closing(sqlite3.connect(wiki_db.resolve().as_uri() + "?mode=ro", uri=True)) as rw:
        rw.execute("BEGIN")
        other = compare.repowise(rw, spec)
    with TemporaryDirectory() as temp:
        home = Path(temp)
        work = web.Workspace(home, demo=False)
        key = work.add(checkout, {})["key"]
        with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
            observed = frozen.observations(db, spec["files"])
            evidence = enterprise.score(db, checkout, spec["files"])
            errors = db.execute("SELECT COUNT(*) FROM files WHERE error IS NOT NULL").fetchone()[0]
        widths = enterprise.dashboard(checkout, home, key, spec) if dashboard else []
    enterprise.verify(checkout, spec)
    return dict(
        revision=spec["revision"],
        version=__version__,
        python=".".join(map(str, sys.version_info[:3])),
        analyzer_sha256=frozen.fingerprint(),
        labels_sha256=EXPECTED,
        sites=len(observed),
        controls=evidence["negatives"],
        citations=evidence["citations"],
        errors=errors,
        dashboard_widths=widths,
        contextvoyage=score(spec, observed),
        repowise=score(spec, other),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("wiki_db", type=Path)
    parser.add_argument("--dashboard", action="store_true")
    args = parser.parse_args()
    print(json.dumps(measure(args.checkout.resolve(), args.wiki_db, args.dashboard), indent=2))


if __name__ == "__main__":
    main()
