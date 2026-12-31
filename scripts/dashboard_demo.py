"""Build the public dashboard from a fresh, isolated Commerce workspace."""

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage import (
    analysis_health,
    dashboard_browse,
    dashboard_catalog,
    batch_catalog,
    dashboard_search,
    dashboard_views,
    database,
    graph,
    insights,
    onboarding,
    organization,
)
from contextvoyage.change_report import markdown
from contextvoyage.web import LINKS, Workspace


def release_sample(data):
    """Fictional publication and owner decisions around the Commerce staging trace."""
    snapshot = dict(environment="staging", sequence=42, synced="2026-09-21T14:15:00Z")
    registry, publications, repositories = [], [], []
    scenarios = [
        ("orders", "Checkout", "verified", "Contract tests passed in build 118"),
        ("shipping", "Fulfillment", "in progress", "Checking split shipments in build 119"),
        ("warehouse", "Fulfillment", "blocked", "Partial reservations need a new handler"),
        ("partners", "Integrations", "verified", "Carrier policy reviewed in ticket 52"),
    ]
    for i, (name, domain, stage, evidence) in enumerate(scenarios, 1):
        expected = str(i) * 40
        waiting = name == "warehouse"
        actual = "a" * 40 if waiting else expected
        state = "pending" if waiting else "indexed"
        history = [
            dict(stage=stage, evidence=evidence, at="2026-09-21T14:12:00Z", actor=name, current=True),
            dict(
                stage="pending",
                evidence="Review requested",
                at="2026-09-21T13:30:00Z",
                actor=name,
                current=True,
            ),
        ]
        observations = [
            dict(
                artifact=f"{name}-v{i}",
                reference=f"Staging rollout {40 + i}",
                start="2026-09-21T14:00:00Z",
                end="2026-09-21T15:00:00Z",
            )
        ]
        registry.append(
            dict(
                name=name,
                domain=domain,
                owner="team:shop/" + name,
                stage=stage,
                at=history[0]["at"],
                status=state,
                actual=actual,
                revision=expected,
                history=history,
                observations=observations,
            )
        )
        publications.append(
            dict(
                repository=name,
                status=state if waiting else "matched",
                publication_status=state,
                expected=expected,
                actual=actual,
                parse_errors=0,
                files=sum(f["path"].startswith(name + "/") for f in data["files"]),
            )
        )
        repositories.append(
            dict(
                name=name,
                status=state,
                revision=actual,
                target=expected if waiting else None,
                published="2026-09-21T13:20:00Z",
            )
        )
    for repo, row, status in zip(registry, publications, repositories):
        health = dict(
            status="ok",
            files=row["files"],
            parse_errors=0,
            examples=[],
            revision=repo["actual"],
            origin="graph",
        )
        repo["analysis"] = row["analysis"] = status["analysis"] = health
    coverage = analysis_health.summarize(repositories)
    publication = dict(
        **snapshot, sync_status="current", max_sync_age_seconds=3600, repositories=publications
    )
    for change in data["changes"]:
        change["draft"].pop("choices", None)  # Draft editing is private.
        report = change["draft"]["report"]
        shared = dict(
            report,
            product="Enterprise",
            publication=publication,
            repository_coverage=coverage,
            gaps=report["gaps"] + ["check_publications"],
        )
        change["enterprise"] = dict(report=shared, markdown=markdown(shared))
    active = next(c["enterprise"]["report"] for c in data["changes"] if c["paths"] == ["orders/api.py"])
    return dict(
        freshness=dict(**snapshot, mode="hub", refreshed=snapshot["synced"], repositories=repositories),
        policy=dict(
            version=3,
            base="b" * 40,
            head="1" * 40,
            report=active,
            registry=registry,
            decision="hold",
            pending=[r["name"] for r in registry if r["stage"] != "verified"],
            gaps=active["gaps"] + ["consumer_review"],
        ),
    )


def review_scenarios(home, directory):
    """Independent synthetic snapshots. Share only scoped, digest-checked evidence."""
    root = onboarding.create_sample(home / "checkouts")
    publisher = root / "orders/api.py"
    listener = root / "shipping/listener.py"
    before = publisher.read_text()
    listener_source = listener.read_text()
    teams = {row["id"]: row["name"] for row in directory["teams"]}
    accountable = {row["name"]: teams[row["primary"]] for row in directory["repositories"]}
    result = {}
    for scenario, size, expected in (
        ("orders", 1, 0),
        ("shipping", 2, 1),
        ("both", 3, 2),
        ("removed", 3, 0),
        ("payload", 3, 2),
        ("unreadable", 3, None),
        ("degraded", 3, 1),
    ):
        publisher.write_text(before)
        listener.write_text(listener_source)
        if scenario == "payload":
            publisher.write_text(
                before.replace(
                    '{"order_id": order_id}',
                    '{"order_id": order_id, "parcel": {"zone": "west", "weight": 1}}',
                )
            )
            listener.write_text(listener_source.replace("json=event", 'json={"id": event["order_id"]}'))
        if scenario == "degraded":
            listener.write_text('@broker.subscriber("order.cancelled")\ndef cancel_shipment(\n')
        workspace = Workspace(home / scenario, demo=False)
        names = ["orders", "shipping", "warehouse"][:size]
        key = workspace.add(root, {"only": names})["key"]
        args = dict(paths=["orders/api.py"])
        if scenario == "unreadable":
            publisher.write_text("def broken(:\n")
            args["analysis_mode"] = "compare"
        if scenario == "payload":
            publisher.write_text(
                before.replace(
                    '{"order_id": order_id}', '{"id": order_id, "parcel": {"region": "west", "weight": "1"}}'
                )
            )
            workspace.run("refresh", key)
        if scenario == "removed":
            publisher.write_text(before.split("    await broker.publish")[0] + "    pass\n")
            args["analysis_mode"] = "compare"
        report = workspace.run("change_review", key, args=args)["report"]
        scoped = report["workspace_coverage"]
        comparison = report["consumer_comparison"]
        if (
            scoped["repositories"] != names
            or comparison["current_count"] != expected
            or comparison["partial"] != (scenario in ("degraded", "unreadable"))
            or scoped["failed"] != int(scenario == "degraded")
        ):
            raise ValueError("Commerce scenario evidence changed: " + scenario)
        if scenario in ("removed", "unreadable") and (
            comparison["previous_count"] != 2 or len(comparison["tests"]) != 1
        ):
            raise ValueError("Missing previous consumers or test in the Commerce review")
        sources = {}

        def check(site):
            path = site["path"]
            if path not in ("shipping/listener.py", "warehouse/release.py", "orders/tests/test_cancel.py"):
                raise ValueError("Unexpected Commerce evidence")
            body = (root / path).read_bytes()
            if hashlib.sha256(body).hexdigest() != site["digest"]:
                raise ValueError("Mismatched Commerce citation")
            sources[path] = body.decode().splitlines()

        for row in comparison["rows"]:
            row["accountable"] = accountable[row["root"].rstrip("/")]
            for side in ("previous", "current"):
                for site in (row[side] or {}).get("evidence", []):
                    check(site)
        for test in comparison["tests"]:
            check(test)
        if scenario == "degraded":
            sources["shipping/listener.py"] = listener.read_text().splitlines()
        changes = []
        if scenario == "payload":
            [change] = [c for c in report["changes"] if c["category"] == "changed_event_payload"]
            if change["removed_keys"] != ["order_id"] or change["added_keys"] != ["id"]:
                raise ValueError("Unexpected Commerce payload")
            if (
                change["removed_paths"] != ["parcel.zone"]
                or change["added_paths"] != ["parcel.region"]
                or change["changed_types"] != [dict(path="parcel.weight", before="number", after="string")]
            ):
                raise ValueError("Unexpected nested Commerce fields")
            [read] = change["consumer_reads"]
            check(read)
            changes.append(
                dict(
                    {
                        k: change[k]
                        for k in (
                            "category",
                            "path",
                            "line",
                            "target",
                            "removed_keys",
                            "added_keys",
                            "removed_paths",
                            "added_paths",
                            "changed_types",
                        )
                    },
                    consumer_reads=[{k: read[k] for k in ("path", "line", "key")}],
                )
            )
        if scenario in ("unreadable", "payload"):
            sources["orders/api.py"] = publisher.read_text().splitlines()
        result[scenario] = dict(
            changes=changes,
            repositories=scoped["repositories"],
            comparison={
                k: comparison[k]
                for k in ("previous_count", "current_count", "rows", "tests", "partial", "incomplete_sides")
            },
            sources=sources,
            parse_errors=scoped["failed"],
        )
    return result


def proposals(read):
    """Store complete sample decisions, sharing unchanged evidence across removal previews."""
    plans = []
    for requirement in (
        "Allow partial order cancellation",
        "Can a paid order be partially cancelled?",
        "Do not allow partial order cancellation",
        "Audit cancellation endpoint",
    ):
        for capability in ("", "capability:partial order cancellation"):
            for conditions in (["paid", "before_dispatch"], ["paid"], []):
                args = dict(requirement=requirement, conditions=conditions)
                if capability:
                    args["capability"] = capability
                plan = read("plan_business_change", **args)
                variants = {}
                for node in ("topic:order.cancelled", "route:POST /v1/orders/cancel"):
                    removal = read("plan_business_change", **args, remove=node)
                    if plan.keys() - removal.keys():
                        raise ValueError("Unexpected change in sample evidence")
                    variants[node] = {key: value for key, value in removal.items() if value != plan.get(key)}
                plans.append(dict(capability=capability, plan=plan, removals=variants))
    return plans


def database_pages(db, team=""):
    pages = []

    def read(**args):
        result = database.database_schema(db, team=team, **args)
        if result["next_offset"] is not None:
            raise ValueError("Commerce schema exceeds one page")
        pages.append(result)
        return result["items"]

    for table in read():
        for column in read(table=table["table"]):
            read(table=table["table"], column=column["column"])
    return pages


def snapshot(home):
    workspace = Workspace(home)
    with closing(sqlite3.connect(home / "demo.sqlite")) as db, db:
        db.execute("UPDATE metadata SET value='commerce-sample' WHERE key='generation'")
        db.execute(
            "UPDATE metadata SET value='2026-09-21T14:15:00Z' WHERE key IN ('refreshed_at','full_refresh')"
        )

    def read(action, **args):
        result = workspace.run(action, args=args)
        if isinstance(result, dict) and result.get("next_offset") is not None:
            raise ValueError(f"Demo exceeds one page for {action}")
        return result

    summary = read("summary", search=True, impact=True, traces=True)
    summary["search"]["regex"] = False
    del summary["mcp"]
    summary.pop("explore_mcp", None)
    files = read("list_files", limit=25)["files"]
    reviews = {}
    for file in files:
        path = file["path"]
        review = read("file_review", path=path)
        del review["cli"]
        reviews[path] = review

    with closing(sqlite3.connect((home / "demo.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        catalog = dashboard_catalog.demo_snapshot(db)
        schema = database_pages(db)
        batches = batch_catalog.demo_snapshot(db)
        # Only the bundled fictional declarations and telemetry are public.
        manifest_excerpts = {
            path: dict(db.execute("SELECT line,body FROM excerpts WHERE path=? ORDER BY line", (path,)))
            for path in (
                "partners/rules.contextvoyage.jsonl",
                "partners/stock.contextvoyage.jsonl",
                "warehouse/stock.contextvoyage.jsonl",
            )
        }
        sources = {
            path: dashboard_search.retained_source(db, path)
            for path, _ in dashboard_search.retained_paths(db)
        }

    browse = {view: read("browse", view=view) for view in ("files", "symbols", "links")}
    for section in ("health", "changes", "debt"):
        browse[section] = read("browse", view="health", section=section)
    links = browse["links"]["items"]
    nodes = {row[field] for row in links for field in ("source", "target")}
    symbols = browse["symbols"]["items"]
    nodes.update(node for item in symbols for node in item["candidates"])
    services = read("services")["items"]
    sections = ("services", "files", "architecture", "folders", "guide")
    data = {
        "dependencies": {
            level: {
                section: read("dependency_map", level=level, section=section)
                for section in ("nodes", "links")
            }
            for level in ("team", "repository", "service")
        },
        "unresolved": read("dependency_map", section="unresolved"),
        "summary": summary,
        "runtime": read(
            "reconcile",
            node="python:warehouse/release.py.release",
            environment="staging",
            max_age_seconds=3600,
            as_of="2026-09-21T14:15:00Z",
        ),
        "browse": browse,
        "api": catalog,
        "database": schema,
        "batches": batches,
        "manifest_excerpts": manifest_excerpts,
        "files": files,
        "reviews": reviews,
        "sources": sources,
        "impacts": {node: read("impact_summary", node=node, limit=10) for node in sorted(nodes)},
        "nodes": {node: read("expand_node", node=node) for node in sorted(nodes)},
        "services": services,
        "maps": {s["root"]: read("service_map", root=s["root"]) for s in services},
        "connections": read("connections", view="snapshot"),
        "reports": {s: read("components", section=s) for s in sections},
        "incidents": [
            read("diagnose_incident", trace=t["trace"], environment=t["environment"])
            for t in summary["traces"]
        ],
        "plans": proposals(read),
        "tickets": {
            scenario: read(
                "ticket",
                text="Allow partial order cancellation",
                conditions=["paid", "before_dispatch"],
                rules=True,
                **options,
            )
            for scenario, options in (
                ("rename", {"rename_topic": ["topic:order.cancelled", "topic:order.revoked"]}),
                ("remove", {"remove": "topic:order.cancelled"}),
                ("none", {}),
            )
        },
        "changes": [
            {
                "paths": paths,
                "result": read("impact_summary", paths=paths, limit=10),
                "draft": read("change_review", paths=paths),
            }
            for paths in [[p] for p in reviews] + [["orders/api.py", "shipping/listener.py"]]
        ],
    }
    data["release"] = release_sample(data)
    # Mirror the synthetic staging publication metadata without exporting any admin identities.
    published = data["release"]["freshness"]
    with organization.store(home / "commerce-directory.sqlite", create=True, write=True) as records:
        names = [r["name"] for r in published["repositories"]]
        organization.mutate(records, "configure", dict(name="Commerce"))
        organization.mutate(
            records, "teams", {"teams": [dict(id="shop/" + n, name=n.title()) for n in names]}
        )
        organization.mutate(
            records, "repositories", {"repositories": [dict(name=n, primary="shop/" + n) for n in names]}
        )
        directory = organization.inventory(records, admin=False)
        for row in directory["repositories"]:
            publication = next(r for r in published["repositories"] if r["name"] == row["name"])
            row.update(
                status=publication["status"],
                analysis=publication["analysis"],
                revision=publication["revision"],
                target=publication["target"],
                checked=int(
                    datetime.fromisoformat(publication["published"].replace("Z", "+00:00")).timestamp()
                ),
            )
        directory["counts"].update(indexed=len(names), stale=1, missing=0)
        data["directory"] = directory
        data["scenarios"] = review_scenarios(home, directory)
        # Apply the same assignments as the private organization dashboard.
        # The partner rules and file import have an assigned team in Enterprise.
        with closing(sqlite3.connect((home / "demo.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
            organization.bind(db, records)
            data["organization_catalog"] = dashboard_catalog.demo_snapshot(db)
            data["organization_batches"] = batch_catalog.demo_snapshot(db)
            data["team_views"] = {}
            for row in directory["teams"]:
                team = "team:" + row["id"]
                views = {
                    view: dashboard_browse.browse(db, LINKS, view, team=team)
                    for view in ("files", "symbols", "links")
                }
                for section in ("health", "debt"):
                    views[section] = dashboard_browse.browse(db, LINKS, "health", section=section, team=team)
                data["team_views"][team] = dict(
                    browse=views,
                    database=database_pages(db, team),
                    services=dashboard_views.services(db, team=team)["items"],
                    reports={
                        section: insights.architecture(db, section, "", 0, 20, expanded=True, team=team)
                        for section in sections
                    },
                )
            data["organization_connections"] = dashboard_views.connections(
                db,
                view="snapshot",
                team_names={"team:" + t["id"]: t["name"] for t in directory["teams"]},
            )
            data["organization_dependencies"] = {
                level: {
                    section: graph.run(db, "dependency_map", level=level, section=section)
                    for section in ("nodes", "links")
                }
                for level in ("team", "repository", "service")
            }
        coverage = analysis_health.summarize(published["repositories"])
        data["organization_connections"]["counts"]["coverage"] = coverage
        for sections in data["organization_dependencies"].values():
            for result in sections.values():
                result["counts"]["coverage"] = coverage
    return data


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        data = json.dumps(snapshot(Path(directory)), separators=(",", ":"))
        if directory in data or str(Path.home()) + "/" in data:
            raise ValueError("Unexpected local path in public demo")
        print(data)
