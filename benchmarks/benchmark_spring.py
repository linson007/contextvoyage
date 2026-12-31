"""Score pinned Spring injection sites and follow a provider citation in each private dashboard."""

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
from contextvoyage import __version__, graph, web

LABELS = "300cd14661baf9d1440f50cfe2b7cf8dbca0926d6e68dd49c31ec382d346beb5"


def labels():
    data = Path(__file__).with_name("spring_sites.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != LABELS:
        raise ValueError("Spring study labels changed")
    return json.loads(data)


def checked(spec):
    root = spec["root"]
    caller = root + spec["caller"]
    files = {caller: [[line, "java_calls", name] for line, name, _ in spec["sites"]]}
    for path, n, site, _ in spec["beans"].values():
        files.setdefault(root + path, []).append([n, "provider", None])
        files[caller].append([site, "injection", None])
    return dict(spec, files=files)


def observe(db, repo, spec):
    root = spec["root"]
    caller = root + spec["caller"]
    lines = (repo / caller).read_text().splitlines()
    expected_impl = "dynamic" if spec.get("dynamic_factory") else "concrete"
    rows = []
    browser = None
    for line, method, expected in spec["sites"]:
        if "." + method + "(" not in lines[line - 1]:
            raise ValueError("Call site changed")
        facts = []
        for row in db.execute(
            """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
            WHERE rel='java_calls' AND path=? AND line=?""",
            (caller, line),
        ):
            if row[2].split(".java.", 1)[-1].partition("(")[0].rsplit(".", 1)[-1] == method:
                facts.append(graph.fact(db, row, {}))
        fact = facts[0] if len(facts) == 1 else {}
        bean = fact.get("spring_injection", {})
        provider, n, site, reason = spec["beans"][expected]

        def citation(path, number):
            return dict(path=path, line=number, digest=hashlib.sha256((repo / path).read_bytes()).hexdigest())

        match = bean == dict(
            kind=spec["kind"],
            status="matched",
            bean=expected,
            reason=reason,
            origin="factory" if spec.get("dynamic_factory") else "component",
            implementation=expected_impl,
            provider=citation(root + provider, n),
            injection=citation(caller, site),
        )
        if spec.get("dynamic_factory") and fact.get("receiver_candidates"):
            match = False
        if match and browser is None:
            browser = dict(
                start=fact["source"],
                end=fact["target"],
                bean=expected,
                dynamic=bool(spec.get("dynamic_factory")),
                **bean["provider"],
            )
        rows.append(
            dict(
                line=line,
                method=method,
                matched=match,
                actual=bean.get("bean"),
                status=bean.get("status"),
                implementation=bean.get("implementation"),
            )
        )
    return rows, browser


def measure(repo, home, spec, dashboard):
    project = checked(spec)
    enterprise.verify(repo, project)
    work = web.Workspace(home, demo=False)
    only = spec["root"].partition("/")[0]
    key = work.add(repo, {"only": [only]}, java_modules=True)["key"]
    refresh = work.index(key, repo)
    if refresh["reindexed"] or refresh["removed"]:
        raise ValueError("Unchanged workspace refreshed files")
    with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
        rows, browser = observe(db, repo, spec)
        status = graph.index_status(db)
    report = dict(
        revision=spec["revision"],
        only=only,
        files=status["files"],
        errors=status["parse_errors"],
        unresolved_calls=status["java_unresolved_calls"]["count"],
        sites=len(rows),
        matched=sum(r["matched"] for r in rows),
        results=rows,
    )
    if dashboard:
        report["spring_citation"] = browser is not None
        try:
            report["dashboard_widths"] = enterprise.dashboard(repo, home, key, project, dict(spring=browser))
        except subprocess.CalledProcessError:
            report["dashboard_widths"] = []
    enterprise.verify(repo, project)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--dashboard", action="store_true")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    before = fingerprint()
    if args.fetch:
        root.mkdir(parents=True, exist_ok=True)
    projects = {}
    for name, spec in labels().items():
        print(name, file=sys.stderr, flush=True)
        repo = enterprise.fetch(root, name, spec) if args.fetch else root / name
        with TemporaryDirectory() as stage:
            projects[name] = measure(repo, Path(stage).resolve() / "state", spec, args.dashboard)
    if before != fingerprint():
        raise ValueError("Analyzer changed during run")
    print(
        json.dumps(
            dict(version=__version__, analyzer_sha256=before, labels_sha256=LABELS, projects=projects),
            indent=2,
        )
    )
    if args.strict and any(
        r["matched"] != r["sites"]
        or r["errors"]
        or args.dashboard
        and (r["dashboard_widths"] != [1350, 390] or not r["spring_citation"])
        for r in projects.values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
