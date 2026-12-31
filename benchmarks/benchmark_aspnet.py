"""Compare eShopOnWeb route declarations with independently observed ASP.NET endpoints."""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_enterprise as enterprise
from benchmarks import container_runtime as runtime
from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import graph, web


def compare(observed, declarations):
    if not observed or any(
        len(row) != 3 or row[0] != "DV" or not row[1].isalpha() or not row[2].startswith("/")
        for row in observed
    ):
        raise ValueError("Missing or malformed ASP.NET route table")
    actual = Counter(verb + " " + path for _, verb, path in observed)
    predicted = Counter(row["route"] for row in declarations)
    return {
        "observed": sorted(actual.elements()),
        "declarations": declarations,
        "matched": sum((actual & predicted).values()),
        "missing": sorted((actual - predicted).elements()),
        "extra": sorted((predicted - actual).elements()),
    }


def measure(root, home, app, observed, dashboard):
    workspace = web.Workspace(home, demo=False)
    key = workspace.add(root, {"only": [app]})["key"]
    refresh = workspace.index(key, root)
    if refresh["reindexed"] or refresh["removed"]:
        raise ValueError("Unexpected changes on warm refresh")
    with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
        count = db.execute("SELECT count(*) FROM files WHERE path GLOB ?", (app + "/*.cs",)).fetchone()[0]
        if graph.index_status(db)["parse_errors"] or count != len(list((root / app).rglob("*.cs"))):
            raise ValueError("Incomplete C# index")
        declarations = []
        for dst, path, line, digest in db.execute(
            "SELECT dst,path,line,digest FROM edges JOIN files USING(path) WHERE rel='handles' ORDER BY dst,path,line"
        ):
            data = (root / path).read_bytes()
            if dst.startswith("scoped-route:"):
                verb, _, scoped = dst.removeprefix("scoped-route:").partition(" ")
                dst = "route:" + verb + " " + scoped.removeprefix(path + " ")
            verb = dst.removeprefix("route:").partition(" ")[0].title()
            source = data.decode("utf-8-sig").splitlines()
            if (
                not dst.startswith("route:")
                or not path.startswith(app + "/")
                or not 1 <= line <= len(source)
                or not any(
                    label in source[line - 1] for label in ("Map" + verb, "Http" + verb, "MapFallbackToFile")
                )
                or hashlib.sha256(data).hexdigest() != digest
            ):
                raise ValueError("Invalid route citation")
            declarations.append(
                {"route": dst.removeprefix("route:"), "path": path, "line": line, "digest": digest}
            )
    report = compare(observed, declarations)
    report.update(csharp_files=count, dashboard_widths=[])
    if dashboard:
        if not declarations:
            raise ValueError("No indexed routes to check in the dashboard")
        first = declarations[0]
        report["dashboard_widths"] = enterprise.dashboard(
            root, home, key, {"files": {first["path"]: [[first["line"]]]}}, {"routes": declarations}
        )
        if report["dashboard_widths"] != [1350, 390]:
            raise ValueError("Incomplete dashboard check")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Directory of pinned checkouts")
    parser.add_argument("--fetch", action="store_true", help="Download missing source")
    parser.add_argument(
        "--run", action="store_true", required=True, help="Build and run Web and PublicApi with Docker"
    )
    parser.add_argument("--dashboard", action="store_true")
    parser.add_argument("--strict", action="store_true", help="Fail for any missing or extra route")
    args = parser.parse_args()
    spec = dict(
        runtime.manifest()["eShopOnWeb"], recipe="ApiProbe", helpers=["ApiProbe.csproj", "ApiProbe.cs"]
    )
    cache = args.root.resolve()
    if args.fetch:
        cache.mkdir(parents=True, exist_ok=True)
    before = fingerprint()
    projects = {}
    for name in ("Web", "PublicApi"):
        with TemporaryDirectory() as temp:
            work = Path(temp).resolve()
            _, image = runtime.prepare(cache, "eShopOnWeb", dict(spec, app=name), work, args.fetch)
            projects[name] = measure(
                work / "build" / "source" / "src", work / "home", name, runtime.observe(image), args.dashboard
            )
    if before != fingerprint():
        raise ValueError("Analyzer changed during run")
    report = {
        "repo": spec["repo"],
        "revision": spec["revision"],
        "analyzer_sha256": before,
        "projects": projects,
    }
    print(json.dumps(report, indent=2))
    if args.strict and any(p["missing"] or p["extra"] for p in projects.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
