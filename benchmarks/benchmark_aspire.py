"""Source-only replay for typed HttpClient calls in two services from dotnet/eShop."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_enterprise as enterprise
from benchmarks import container_runtime
from benchmarks.benchmark_frozen import fingerprint
from contextvoyage import graph, web

SPEC = {
    "repo": "dotnet/eShop",
    "revision": "f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd",
    "source_sha256": "e73de74c01ac9e34f7722ab02994aac48e1252eceb47a68c1f54d154141e8707",
    "sources": [
        "src/WebhookClient/Extensions/Extensions.cs",
        "src/WebhookClient/GlobalUsings.cs",
        "src/WebhookClient/Services/WebHooksClient.cs",
        "src/Webhooks.API/Apis/WebHooksApi.cs",
        "src/Webhooks.API/Program.cs",
        "src/WebApp/Services/OrderingService.cs",
        "src/WebApp/Extensions/Extensions.cs",
        "src/WebApp/GlobalUsings.cs",
        "src/Ordering.API/Apis/OrdersApi.cs",
        "src/Ordering.API/Program.cs",
        "src/eShop.AppHost/AppHost.cs",
    ],
    "files": {},
}

# Consumer path, registration, global namespace, Aspire resource, provider, expected method and line.
CASES = [
    (
        "WebhookClient",
        "Services/WebHooksClient.cs",
        19,
        5,
        55,
        "Webhooks.API/Apis/WebHooksApi.cs",
        [(7, "POST", 35), (12, "GET", 13)],
    ),
    (
        "WebApp",
        "Services/OrderingService.cs",
        38,
        2,
        41,
        "Ordering.API/Apis/OrdersApi.cs",
        [(9, "GET", 13), (17, "POST", 15)],
    ),
]
PREFIX = "eShop/src/"
DESTINATIONS = {"WebApp": "ordering-api/api/Orders", "WebhookClient": "webhooks-api/api/webhooks"}


def evaluate(db):
    actual = {}
    for caller, site, node, provider, line, src, dst, digest in db.execute("""
        SELECT c.path,c.line,c.dst,h.path,h.line,c.src,h.dst,f.digest
        FROM edges c JOIN edges h ON h.src=c.dst JOIN files f ON f.path=c.path
        WHERE c.rel='http_client' AND h.rel='http_handler'
    """):
        fact = graph.fact(db, (src, "http_client", node, caller, site, digest), {})
        actual.setdefault((caller, site), []).append((node, provider, line, fact.get("configuration", [])))
    scored = []
    for project, path, at, using, resource, handler, calls in CASES:
        root = PREFIX + project + "/"
        expected = {
            (root + "Extensions/Extensions.cs", at),
            (root + "GlobalUsings.cs", using),
            (PREFIX + "eShop.AppHost/AppHost.cs", resource),
        }
        for site, verb, line in calls:
            links = actual.pop((root + path, site), [])
            matched = False
            if len(links) == 1:
                node, provider, number, proof = links[0]
                matched = (
                    node == "service-http:" + verb + " " + DESTINATIONS[project]
                    and provider == PREFIX + handler
                    and line == number
                    and expected <= {(r["path"], r["line"]) for r in proof if r["digest"]}
                )
            scored.append(
                {
                    "path": root + path,
                    "line": site,
                    "verb": verb,
                    "provider": PREFIX + handler,
                    "provider_line": line,
                    "matched": matched,
                    "observed": sorted(links),
                }
            )
    return {"cases": scored, "other_pairs": sum(len(group) for group in actual.values())}


def measure(repo, work, dashboard):
    enterprise.verify(repo, SPEC)
    root = work / "src"
    container_runtime.copy_inputs(repo, SPEC, root / "eShop")
    home = work / "state"
    workspace = web.Workspace(home, demo=False)
    key = workspace.add(root, {})["key"]
    refresh = workspace.index(key, root)
    if refresh["removed"] or refresh["reindexed"]:
        raise ValueError("Unstable source index")
    with closing(sqlite3.connect(home / (key + ".sqlite"))) as db:
        if graph.index_status(db)["parse_errors"] or db.execute("SELECT COUNT(*) FROM files").fetchone()[
            0
        ] != len(SPEC["sources"]):
            raise ValueError("Incomplete source index")
        report = evaluate(db)
        routes = []
        outbound = []
        for rel, dst, path, line, digest in db.execute(
            """SELECT rel,dst,path,line,digest FROM edges JOIN files USING(path)
                WHERE rel IN ('handles','http_client') ORDER BY dst,path,line"""
        ):
            if hashlib.sha256((root / path).read_bytes()).hexdigest() != digest:
                raise ValueError("Stale route citation")
            rows = routes if rel == "handles" else outbound
            rows.append({"route": dst.partition(":")[2], "path": path, "line": line, "digest": digest})
    report["routes"] = routes
    report["dashboard_widths"] = []
    if dashboard:
        spec = {"files": {PREFIX + "WebhookClient/Services/WebHooksClient.cs": [[7]]}}
        report["dashboard_widths"] = enterprise.dashboard(
            root, home, key, spec, {"routes": routes, "outbound": outbound}
        )
        if report["dashboard_widths"] != [1350, 390]:
            raise ValueError("Incomplete dashboard checks")
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--dashboard", action="store_true")
    cli.add_argument("--strict", action="store_true")
    args = cli.parse_args()
    repo = args.root.resolve() / "eShop"
    if args.fetch and not repo.exists():
        repo.parent.mkdir(exist_ok=True, parents=True)
        enterprise.fetch(repo.parent, repo.name, SPEC)
    before = fingerprint()
    with TemporaryDirectory() as temp:
        report = measure(repo, Path(temp).resolve(), args.dashboard)
    if before != fingerprint():
        raise ValueError("Analyzer changed during run")
    print(json.dumps({"revision": SPEC["revision"], "analyzer_sha256": before, **report}, indent=2))
    if args.strict and (report["other_pairs"] or any(not r["matched"] for r in report["cases"])):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
