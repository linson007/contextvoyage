"""Replay the pinned Java receiver and transitive visibility study without running upstream builds."""

import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_enterprise as enterprise
from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import __version__, graph, java_build, web

LABELS = "719a5ebc613bc30ba9cbc82c91017d84564b78d3a35bc1812877b02ee70733c5"


def labels():
    data = Path(__file__).with_name("receiver_sites.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != LABELS:
        raise ValueError("Changed receiver study labels")
    return json.loads(data)


def verify(repo, spec):
    if "citation" in spec:
        path, line = spec["citation"]
        files = {path: [(line, "source", None)]}
    else:
        files = {}
        for path, sites in spec["calls"].items():
            lines = (repo / path).read_text().splitlines()
            for start, line, _, method in sites:
                if (
                    "new " not in lines[start - 1]
                    or "." + method.partition("(")[0] + "(" not in lines[line - 1]
                ):
                    raise ValueError(f"Changed receiver or call at {path}:{line}")
                files.setdefault(path, []).append((line, "java_calls", None))
    checked = dict(spec, files=files)
    enterprise.verify(repo, checked)
    return checked


def predictions(db, path, line, method):
    hierarchy, selected = set(), set()
    suggested = False
    for row in db.execute(
        """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
           WHERE rel='java_calls' AND path=? AND line=?""",
        (path, line),
    ):
        if row[2].split(".java.", 1)[-1].partition("(")[0].rsplit(".", 1)[-1] != method.partition("(")[0]:
            continue
        fact = graph.fact(db, row, {})
        bodies = fact.get("dispatch_candidates", [row[2]])
        hierarchy.update(bodies)
        selected.update(fact.get("receiver_candidates") or bodies)
        suggested |= bool(fact.get("receiver_candidates"))
    return hierarchy, selected, suggested


def dispatch(db, calls):
    rows = []
    for path, sites in calls.items():
        for _, line, owner, method in sites:
            expected = f"java:src/main/java/{owner.replace('.', '/')}.java.{owner.rsplit('.', 1)[1]}.{method}"
            baseline, predicted, hint = predictions(db, path, line, method)
            row = dict(
                path=path,
                line=line,
                candidates=len(baseline),
                hierarchy_exact=baseline == {expected},
                suggested=hint,
                exact=predicted == {expected},
            )
            if not row["exact"]:
                row.update(expected=expected, predicted=sorted(predicted))
            rows.append(row)
    return dict(
        sites=len(rows),
        hierarchy_exact=sum(r["hierarchy_exact"] for r in rows),
        exact=sum(r["exact"] for r in rows),
        suggested=sum(r["suggested"] for r in rows),
        results=rows,
    )


def visibility(repo, modules):
    config, report = java_build.plan(repo.parent, repo.name, {}, transitive=True)
    direct = {tuple(pair) for pair in report["dependencies"]}
    inherited = {(r["source"], r["target"]): r["via"] for r in report["transitive"]}

    def unit(name):
        return name if ":" in name else f"{repo.name}/{name}/src/main/java"

    scores = {}
    failures = []
    for module, checks in modules.items():
        source = unit(module)
        if not (repo.parent / source).is_dir() or not any(s == source for s, _ in direct):
            raise ValueError("Missing consumer " + module)
        for kind, names in checks.items():
            for name in names:
                target = unit(name)
                if ":" not in name and not (repo.parent / target).is_dir():
                    raise ValueError("Missing target " + name)
                pair = source, target
                via = inherited.get(pair)
                present = target in config["sources"].get(source, [])
                valid = {
                    "direct": pair in direct and via is None,
                    "inherited": pair not in direct and bool(via),
                    "hidden": pair not in direct and via is None,
                }[kind]
                if ":" not in name:
                    valid &= present == (kind != "hidden")
                score = scores.setdefault(kind, dict(checks=0, matched=0))
                score["checks"] += 1
                score["matched"] += int(valid)
                if not valid:
                    failures.append(
                        dict(
                            module=module,
                            kind=kind,
                            target=name,
                            direct=pair in direct,
                            via=via,
                            source_visible=present,
                        )
                    )
    return dict(
        modules=len(modules), scores=scores, failures=failures, unresolved_entries=len(report["unresolved"])
    )


def measure(repo, spec, home, browser):
    checked = verify(repo, spec)
    result = dict(revision=spec["revision"])
    work = web.Workspace(home, demo=False)
    options = {}
    if "calls" in spec:
        options.update(java_modules=True, java_groups=["src/main/java,src/test/java"])
    else:
        result["visibility"] = visibility(repo, spec["visibility"])
    key = work.add(repo, {}, **options)["key"]
    refresh = work.index(key, repo)
    if refresh["reindexed"] or refresh["removed"]:
        raise ValueError("Unchanged workspace refreshed files")
    with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
        result.update(
            files=db.execute("SELECT COUNT(*) FROM files").fetchone()[0],
            errors=db.execute("SELECT COUNT(*) FROM files WHERE error IS NOT NULL").fetchone()[0],
        )
        if "calls" in spec:
            result["dispatch"] = dispatch(db, spec["calls"])
            result["unresolved_calls"] = graph.unresolved_calls(db, ".java")["count"]
    if browser:
        try:
            result["dashboard_widths"] = enterprise.dashboard(repo, home, key, checked)
        except subprocess.CalledProcessError:
            result["dashboard_widths"] = []
    verify(repo, spec)
    return result


def passed(result):
    calls = result.get("dispatch", {})
    return (
        not result["errors"]
        and not result.get("visibility", {}).get("failures")
        and calls.get("exact") == calls.get("sites")
        and result.get("dashboard_widths", [1350, 390]) == [1350, 390]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Parent of pinned checkout folders")
    parser.add_argument("--fetch", action="store_true", help="Fetch revisions into new folders")
    parser.add_argument("--dashboard", action="store_true")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.fetch:
        root.mkdir(parents=True, exist_ok=True)
    before = fingerprint()
    results = {}
    for name, spec in labels().items():
        print(name, file=sys.stderr, flush=True)
        repo = enterprise.fetch(root, name, spec) if args.fetch else root / name
        with TemporaryDirectory() as stage:
            results[name] = measure(repo, spec, Path(stage).resolve() / "state", args.dashboard)
    if before != fingerprint():
        raise ValueError("Analyzer changed during study")
    print(
        json.dumps(
            dict(version=__version__, analyzer_sha256=before, labels_sha256=LABELS, projects=results),
            indent=2,
        )
    )
    if args.strict and not all(map(passed, results.values())):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
