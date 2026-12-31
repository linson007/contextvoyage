"""Compare source-only and pinned-library graphs to an independent bytecode sample."""

import argparse
import json
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from benchmarks import benchmark_enterprise as enterprise
from benchmarks import benchmark_frozen as frozen
from benchmarks import bytecode_reference as ref
from benchmarks.reference_sites import compare
from contextvoyage import __version__, graph, web

PROJECTS_HASH = "50fdd13a308952b889a802a47601b52912c47a811066d02b9ffd3d7f432c5eed"
LABELS_HASH = "8bade317a17c26e085083a04a579c0aca5ae20a81413f9ad859369451a43961c"
ANALYZER = "ac28af2d3b8e319aaafd3ea4b8f972a0c73730729c461c084b686ac354bbba46"


def locked():
    if ref.digest(ref.PROJECTS) != PROJECTS_HASH or ref.digest(ref.SITES) != LABELS_HASH:
        raise ValueError("The project pins or the independent sample have changed")
    return json.loads(ref.PROJECTS.read_bytes()), json.loads(ref.SITES.read_bytes())


def fetch(root, projects):
    jars = root / "jars"
    jars.mkdir()
    for name, spec in projects.items():
        enterprise.fetch(root, name, spec)
        for coordinate, sha in spec["sha256"].items():
            group, artifact, version = coordinate.split(":")
            filename = ref.filename(coordinate)
            url = f"https://repo.maven.apache.org/maven2/{group.replace('.', '/')}/{artifact}/{version}/{filename}"
            target = jars / filename
            with urlopen(url, timeout=60) as response:
                target.write_bytes(response.read(128 * 1024 * 1024 + 1))
            if ref.digest(target) != sha:
                raise ValueError(f"Digest mismatch for {coordinate}")


def score(database, repo, spec):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        obs = frozen.observations(db, spec["files"])
        exact = compare(spec["files"], obs)
        scored = enterprise.score(db, repo, spec["files"])
        if scored["gaps"] != exact["misses"] or scored["false_links"] != exact["false_links"]:
            raise ValueError("Scorers disagree")
        diagnostics = graph.unresolved_calls(db, ".java")
        files, errors = db.execute("SELECT count(*),count(error) FROM files").fetchone()
        return dict(
            files=files,
            errors=errors,
            unresolved=diagnostics["count"],
            attribution_failures=diagnostics.get("attribution_failed", {}).get("calls", 0),
            library_edges=diagnostics.get("library_edges", 0),
            expected=scored["expected"],
            exact=exact["correct"],
            controls=scored["negatives"],
            false_links=exact["false_links"],
            unexpected_targets=exact["unexpected_targets"],
            citations=scored["citations"],
            checked_lines=scored["checked_lines"],
            gaps=exact["misses"],
        )


def measure(root, name, project, spec, home, dashboard):
    repo = root / name
    ref.verify(root, name, project)
    work = web.Workspace(home, demo=False)
    key = work.add(repo, {}, java_modules=True)["key"]
    db = home / (key + ".sqlite")
    baseline = score(db, repo, spec)
    # All expected external targets are missing without any libraries.
    if baseline["library_edges"] or baseline["unexpected_targets"] or baseline["exact"]:
        raise ValueError("Unexpected library target without a classpath")
    baseline.pop("gaps")
    directory = home / (key + ".classpath")
    directory.mkdir()
    entries = {}
    for dep in project["libraries"]:
        filename = ref.filename(dep)
        entries[filename] = project["sha256"][dep]
        shutil.copyfile(root / "jars" / filename, directory / filename)
    (directory / "manifest.json").write_text(json.dumps({project["source"]: entries}))
    work.change("refresh", key, "", {})
    result = score(db, repo, spec)
    warm = work.index(key, repo)
    if warm["reindexed"] or warm["removed"] or result != score(db, repo, spec):
        raise ValueError("Unchanged refresh altered the graph")
    widths = enterprise.dashboard(repo, home, key, spec) if dashboard else []
    if dashboard and widths != [1350, 390]:
        raise ValueError("Dashboard check incomplete")
    ref.verify(root, name, project)
    return dict(
        revision=project["revision"], source_only=baseline, with_libraries=result, dashboard_widths=widths
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--fetch", action="store_true")
    source.add_argument("--root", type=Path)
    cli.add_argument("--dashboard", action="store_true")
    cli.add_argument("--frozen", action="store_true", help="Require the original analyzer")
    cli.add_argument(
        "--strict",
        action="store_true",
        help="Fail on any mismatch, file error, attribution failure or missing citation",
    )
    args = cli.parse_args()
    projects, labels = locked()
    before = frozen.fingerprint()
    if args.frozen and before != ANALYZER:
        raise ValueError("Use the original analyzer checkout")
    results = {}
    with TemporaryDirectory() as tmp:
        root = args.root.resolve() if args.root else Path(tmp).resolve()
        if args.fetch:
            fetch(root, projects)
        if ref.generate(root) != labels:
            raise ValueError("The bytecode sample differs from its frozen manifest")
        for key, project in projects.items():
            print("Checking", key, file=sys.stderr, flush=True)
            with TemporaryDirectory() as home:
                results[key] = measure(root, key, project, labels[key], Path(home).resolve(), args.dashboard)
    if before != frozen.fingerprint() or locked() != (projects, labels):
        raise ValueError("The analyzer or labels changed during measurement")
    print(
        json.dumps(
            dict(
                version=__version__,
                analyzer_sha256=before,
                projects_sha256=PROJECTS_HASH,
                labels_sha256=LABELS_HASH,
                projects=results,
            ),
            indent=2,
        )
    )
    if args.strict and any(
        row.get("gaps")
        or row["errors"]
        or row["attribution_failures"]
        or row["checked_lines"] != row["citations"]
        for result in results.values()
        for row in [result["source_only"], result["with_libraries"]]
    ):
        raise SystemExit("Review the recorded discrepancies")


if __name__ == "__main__":
    main()
