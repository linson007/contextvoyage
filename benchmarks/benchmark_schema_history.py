"""Compare pinned parent/child schema blobs without checking out upstream code."""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import __version__, engine, review
from contextvoyage.git_sources import git

LABELS = Path(__file__).with_name("schema_history.json")


def prepare(root, cases):
    for repo in sorted({c["repo"] for c in cases}):
        path = root / repo.split("/")[1]
        path.mkdir()
        git(path, "init", "--bare", "-q")
        git(path, "remote", "add", "origin", f"https://github.com/{repo}.git")
        heads = sorted({c["head"] for c in cases if c["repo"] == repo})
        git(path, "fetch", "-q", "--depth=2", "--filter=blob:none", "--no-tags", "origin", *heads)


def compare(path, before, after):
    with (
        TemporaryDirectory() as temp,
        closing(sqlite3.connect(":memory:")) as base,
        closing(sqlite3.connect(":memory:")) as head,
    ):
        if Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError("Expected a repository-relative schema path")
        schema = Path(temp) / path
        schema.parent.mkdir(parents=True, exist_ok=True)
        for db, blob in ((base, before), (head, after)):
            schema.write_bytes(blob)
            if engine.index(db, Path(temp))["errors"]:
                raise ValueError("Schema parse failed")
        report = review.compare(base, head)
        if report["changed"] != [path] or report["missing_compatibility_checks"] != [path]:
            raise ValueError("Expected a changed schema pending compatibility verification")
        results = []
        for item in report["candidates"]:
            blob = before if item["side"] == "base" else after
            if (
                item["path"] != path
                or item["digest"] != hashlib.sha256(blob).hexdigest()
                or not 1 <= item["line"] <= len(blob.splitlines())
            ):
                raise ValueError("Invalid schema citation")
            identifier = item.get("field", item["target"]).removeprefix(f"field:{path}#")
            result = (item["category"], identifier)
            if "before_type" in item:
                result += (item["before_type"], item["after_type"])
            if "before_value" in item:
                result += (item["before_value"], item["after_value"])
            results.append(result)
        return Counter(results)


def measure(root, case):
    repo = root / case["repo"].split("/")[1]
    parent = git(repo, "rev-parse", case["head"] + "^1").decode().strip()
    if parent != case["base"]:
        raise ValueError("The pinned base is not the first parent")
    blobs = [git(repo, "cat-file", "blob", case[rev] + ":" + case["path"]) for rev in ("base", "head")]
    found = compare(case["path"], *blobs)
    expected = Counter(map(tuple, case["expected"]))
    return dict(
        head=case["head"],
        path=case["path"],
        expected=len(case["expected"]),
        matched=sum((expected & found).values()),
        missing=sorted((expected - found).elements()),
        extra=sorted((found - expected).elements()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--fetch", action="store_true", help="Download pinned history into temporary Git stores"
    )
    source.add_argument("--root", type=Path, help="Trusted directory of Git repositories named by project")
    parser.add_argument("--strict", action="store_true", help="Fail on any unmatched or extra change")
    args = parser.parse_args()
    cases = json.loads(LABELS.read_text())
    with TemporaryDirectory() as temp:
        root = args.root or Path(temp)
        if args.fetch:
            prepare(root, cases)
        rows = [measure(root, case) for case in cases]
    print(
        json.dumps(
            dict(
                version=__version__,
                labels_sha256=hashlib.sha256(LABELS.read_bytes()).hexdigest(),
                commits=len({r["head"] for r in rows}),
                expected=sum(r["expected"] for r in rows),
                matched=sum(r["matched"] for r in rows),
                unexpected=sum(len(r["extra"]) for r in rows),
                results=rows,
            ),
            indent=2,
        )
    )
    if args.strict and any(r["missing"] or r["extra"] for r in rows):
        raise SystemExit("Inspect the schema comparison differences.")


if __name__ == "__main__":
    main()
