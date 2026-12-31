"""Score exact event sites from pinned upstream files without running their code."""

import argparse
import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import engine


def fetch(root, repo, revision):
    folder = root / repo.split("/")[1]
    subprocess.run(["git", "init", "--bare", "-q", str(folder)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(folder),
            "fetch",
            "--depth=1",
            "--no-tags",
            "-q",
            f"https://github.com/{repo}.git",
            revision,
        ],
        check=True,
    )


def score(labels, edges):
    """Count a wrong topic as both a miss and an extra. Never reward silence on a dynamic call."""
    expected, dynamic, negative = set(), set(), set()
    for path, cases in labels.items():
        for line, role, *topic in cases:
            if role == "negative":
                negative.add((path, line))
            elif topic[0] is None:
                dynamic.add((path, line, role))
            else:
                expected.add((path, line, role, topic[0]))
    actual, unresolved = set(), set()
    for path, line, role, dst in edges:
        if dst.startswith("topic:"):
            actual.add((path, line, role, dst[6:]))
        elif dst.startswith("unresolved:"):
            unresolved.add((path, line, role))
    concrete = {row[:3] for row in actual}
    return dict(
        expected=len(expected),
        matched=len(expected & actual),
        missed=sorted(expected - actual),
        unexpected=sorted(actual - expected),
        negatives=len(negative),
        false_links=sorted(negative & {e[:2] for e in actual}),
        dynamic=len(dynamic),
        flagged=sorted((unresolved & dynamic) - concrete),
        silent=sorted(dynamic - unresolved - concrete),
        guessed=sorted(dynamic & concrete),
        unexpected_unresolved=sorted(unresolved - dynamic),
    )


def run(objects, validation=False):
    manifest = "event_validation.json" if validation else "event_sites.json"
    labels = json.loads(Path(__file__).with_name(manifest).read_text())
    with TemporaryDirectory() as temp, closing(sqlite3.connect(":memory:")) as db:
        root = Path(temp) / "sites"
        inputs = {}
        for repo, spec in labels.items():
            revision = spec["revision"]
            name = repo.split("/")[1]
            if objects is None:
                fetch(Path(temp), repo, revision)
            folder = (objects or Path(temp)) / name
            for path, cases in spec["files"].items():
                data = subprocess.check_output(
                    ["git", "-C", str(folder), "cat-file", "blob", revision + ":" + path]
                )
                if not all(1 <= case[0] <= len(data.splitlines()) for case in cases):
                    raise ValueError(f"Invalid line label in {path}")
                dest = root / name / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                inputs[name + "/" + path] = cases
        engine.index(db, root)
        indexed = dict(db.execute("SELECT path,error FROM files"))
        errors = sorted(p for p in inputs if p not in indexed or indexed[p])
        rows = list(db.execute("SELECT path,line,rel,dst FROM edges WHERE rel IN ('publishes','consumes')"))
        return dict(
            files=len(inputs),
            unreadable=errors,
            projects={repo: spec["revision"] for repo, spec in labels.items()},
            **score(inputs, rows),
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--validation", action="store_true", help="Use the separate NestJS cases")
    cli.add_argument("--check", action="store_true", help="Fail on extra, missing or unflagged event sites")
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--fetch", action="store_true", help="Fetch pinned Git objects into temporary bare repositories"
    )
    source.add_argument(
        "--objects", type=Path, help="Read an existing directory of trusted project Git repositories"
    )
    args = cli.parse_args()
    result = run(args.objects, args.validation)
    print(json.dumps(result, indent=2))
    if result["unreadable"]:
        raise SystemExit("Incomplete source coverage. Check language extras and input files.")
    if args.check and any(
        result[key] for key in ("missed", "unexpected", "silent", "guessed", "unexpected_unresolved")
    ):
        raise SystemExit("Expected event evidence changed. Inspect the cited sites.")
