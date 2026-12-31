"""Source and private dashboard regression cases. No upstream application code executes."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_enterprise as enterprise
from contextvoyage import __version__, graph, web

# Each case pins a consumer, its parameter, provider and optional registration.
PY = "dependencies/tutorial005.py"
CS = "Web/Services/CachedCatalogViewModelService.cs"
REG = "Web/Configuration/ConfigureWebServices.cs"
PROJECTS = {
    "fastapi": dict(
        repo="fastapi/fastapi",
        revision="3c09ba28f63082a0ff1ab44ad699596d7f4d3673",
        root="docs_src",
        scope="dependencies",
        framework="FastAPI",
        cases=[
            (PY, 23, "read_query", PY, 12, "query_or_cookie_extractor", "Depends", None, None),
            (PY, 13, "query_or_cookie_extractor", PY, 8, "query_extractor", "Depends", None, None),
        ],
    ),
    "nest": dict(
        repo="nestjs/nest",
        revision="cc01faea7adbe6a549707b5d77a9016e97b8fc64",
        root="sample/01-cats-app",
        scope="src",
        framework="NestJS",
        cases=[
            (
                "src/cats/cats.controller.ts",
                12,
                "CatsController",
                "src/cats/cats.service.ts",
                5,
                "CatsService",
                "class",
                "src/cats/cats.module.ts",
                7,
            )
        ],
    ),
    "eShopOnWeb": dict(
        repo="dotnet-architecture/eShopOnWeb",
        revision="4da8212117e87d808d4bbc7da6286fd2147ce606",
        root="src",
        scope="Web",
        framework=".NET",
        cases=[
            (
                "Web/Pages/Index.cshtml.cs",
                11,
                "IndexModel",
                CS,
                10,
                "CachedCatalogViewModelService",
                "AddScoped",
                REG,
                17,
            ),
            (
                CS,
                16,
                "CachedCatalogViewModelService",
                "Web/Services/CatalogViewModelService.cs",
                18,
                "CatalogViewModelService",
                "AddScoped",
                REG,
                14,
            ),
        ],
    ),
}


def check(repo, spec, dashboard):
    root = repo / spec["root"]
    files = {}
    for path, line, _, provider, n, _, _, registry, at in spec["cases"]:
        for file, number in [(path, line), (provider, n), (registry, at)]:
            if file:
                files.setdefault(spec["root"] + "/" + file, []).append([number, "injects", None])
    enterprise.verify(repo, dict(spec, files=files))

    def citation(path, line):
        return dict(path=path, line=line, digest=hashlib.sha256((root / path).read_bytes()).hexdigest())

    with TemporaryDirectory() as temp:
        home = Path(temp).resolve() / "home"
        work = web.Workspace(home, demo=False)
        key = work.add(root, {"only": [spec["scope"]]})["key"]
        refresh = work.index(key, root)
        if refresh["reindexed"] or refresh["removed"]:
            raise ValueError("Unchanged sources reindexed")
        results = []
        browser = None
        with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
            status = graph.index_status(db)
            for path, line, source, provider, n, target, kind, registry, at in spec["cases"]:
                rows = db.execute(
                    """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
                    WHERE rel='injects' AND path=? AND line=?""",
                    (path, line),
                ).fetchall()
                fact = graph.fact(db, rows[0], {}) if len(rows) == 1 else {}
                evidence = fact.get("injection", {})
                match = (
                    fact.get("source", "").endswith("." + source)
                    and fact.get("target", "").endswith("." + target)
                    and evidence.get("kind") == kind
                    and evidence.get("provider") == citation(provider, n)
                    and evidence.get("registration") == (citation(registry, at) if registry else None)
                )
                results.append(dict(source=source, line=line, target=target, matched=match))
                if match and not browser:
                    browser = (
                        {"files": {path: [[line]]}},
                        dict(
                            injection=dict(
                                start=fact["source"],
                                end=fact["target"],
                                framework=spec["framework"],
                                kind=kind,
                                registration=evidence.get("registration"),
                                **evidence["provider"],
                            )
                        ),
                    )
        widths = enterprise.dashboard(root, home, key, *browser) if dashboard and browser else []
        return dict(
            revision=spec["revision"],
            scope=spec["root"] + "/" + spec["scope"],
            files=status["files"],
            errors=status["parse_errors"],
            inferred=status.get("framework_injections", {}),
            cases=results,
            dashboard_widths=widths,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--dashboard", action="store_true")
    args = parser.parse_args()
    base = args.root.resolve()
    if args.fetch:
        base.mkdir(parents=True, exist_ok=True)
    projects = {}
    for name, spec in PROJECTS.items():
        repo = enterprise.fetch(base, name, spec) if args.fetch else base / name
        projects[name] = check(repo, spec, args.dashboard)
    print(json.dumps(dict(version=__version__, projects=projects), indent=2))
    if any(
        row["errors"]
        or not all(r["matched"] for r in row["cases"])
        or args.dashboard
        and row["dashboard_widths"] != [1350, 390]
        for row in projects.values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
