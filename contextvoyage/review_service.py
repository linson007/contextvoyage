"""Application services for indexed review, saved contract comparisons and agent tools."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from contextvoyage import analysis_health, change_evidence, evidence, route_changes
from contextvoyage.review_guidance import applicability, commands, guidance, mapping_suggestions
from contextvoyage.relations import ADDED, REMOVED


def prior_evidence(db, path, row, facts, remaining):
    """Store bounded pre-edit callers and test links, never source or a second index."""
    from contextvoyage import impact

    empty = dict(groups=[], tests=[], partial=False)
    if not row:
        return empty, 0
    if row[1] or not remaining:
        return None, 0
    # This cache compares published contracts. Avoid walking a workspace per
    # ordinary source edit, especially for a large dependency update.
    if not any(
        rel
        in (
            "handles",
            "publishes",
            "declares_job",
            "declares_step",
            "writes_resource",
            "writes_artifact",
            "resource_location",
            "declared_export",
            "artifact_field",
            "defines_operation",
            "declares_rpc",
            "declares_field",
            "defines_column",
        )
        for _, rel, _ in facts
    ):
        return (empty if route_changes.modules(db, [path]) else None), 0
    previous = impact.from_paths(db, [path], limit=min(200, remaining), suggest=True)
    tests = previous.get("tests", {}).get("candidates", [])
    cost = sum(1 + len(r["evidence"]) for r in previous["groups"]) + len(tests)
    if cost > remaining:
        return None, 0
    return dict(
        groups=previous["groups"],
        tests=tests,
        incomplete=any(previous["parse_errors"].values()),
        unresolved_events=previous.get("unresolved_events", False),
        unresolved_batch=previous.get("unresolved_batch", False),
        partial=previous["next_offset"] is not None or not previous["complete"],
    ), cost


def incomplete_consumers(view, known_absent=()):
    reasons = set(view.get("search_incomplete", ()))
    unknown = set(view.get("unknown_paths", ()))
    if unknown and unknown.issubset(known_absent):
        reasons.discard("unknown_start")
    return bool(
        reasons
        or view.get("incomplete")
        or view.get("partial")
        or view.get("next_offset") is not None
        or view.get("unresolved_events")
        or view.get("unresolved_batch")
        or any(view.get("parse_errors", {}).values())
        or analysis_health.coverage_gaps(view.get("repository_coverage", {}))
    )


def consumer_comparison(
    db, current, previous=None, *, routes=(), partial=False, excluded=(), coverage_gap=False, deleted=()
):
    """Group evidence by stable service root and contract, then count distinct services."""
    from contextvoyage.services import Catalog

    catalog = Catalog(db)
    previous_known = previous is not None
    incomplete = [
        side
        for side, key, view, absent in (
            ("previous", "base", previous, ()),
            ("current", "head", current, deleted),
        )
        if view is not None
        and (
            coverage_gap
            or incomplete_consumers(view, absent)
            or any(transition[key]["truncated"] for transition in routes)
        )
    ]
    partial |= bool(incomplete)
    by_contract = {}
    missing = set()
    tests = {}
    roots = {"previous": set(), "current": set()}
    included: dict[str, dict[str, Any]] = {"previous": {}, "current": {}}
    contacts = set()
    prior_sites = set()

    def include(side, group, site):
        root = group["root"]
        if root in included[side]:
            return
        fact = dict(site, side="base" if side == "previous" else "head")
        if side == "previous":
            file = db.execute("SELECT digest FROM files WHERE path=?", (site["path"],)).fetchone()
            fact["matches_current"] = bool(file and file[0] == site.get("digest"))
        included[side][root] = dict(root=root, service=group["service"], evidence=[fact])

    def add(side, group, site, contract):
        root = group["root"]
        if root in excluded:
            if site and contract:
                include(side, group, site)
            return
        service = group["service"]
        owners = set(site["owners"] if site and "owners" in site else group.get("owners", []))
        roots[side].add(root)
        contacts.update(owners)
        if not owners:
            missing.add(service)
        record = by_contract.setdefault(
            (root, contract), dict(root=root, service=service, contract=contract, previous=None, current=None)
        )
        if record[side] is None:
            record[side] = dict(owners=[], owner_source=group.get("owner_source"), evidence=[])
        data = record[side]
        data["owners"] = sorted(owners | set(data["owners"]))
        if not site:
            return
        identity = (site["path"], site["line"], site.get("digest"), site.get("relation"), site.get("target"))
        if side == "previous":
            prior_sites.add(identity)
            # A historical contact remains useful even after ownership is removed.
            file = db.execute("SELECT digest FROM files WHERE path=?", (site["path"],)).fetchone()
            site = dict(site, matches_current=bool(file and file[0] == site.get("digest")))
            if file:
                current_owners = catalog.owners(site["path"])[0]
                if not current_owners:
                    missing.add(service)
                contacts.update(current_owners)
                data["latest_owners"] = sorted(set(data.get("latest_owners", [])) | set(current_owners))
        if not any(
            (s["path"], s["line"], s.get("digest"), s.get("relation"), s.get("target")) == identity
            for s in data["evidence"]
        ):
            data["evidence"].append(dict(site, side="base" if side == "previous" else "head"))

    for side, view in (("previous", previous or {}), ("current", current)):
        for test in view.get("tests", {}).get("candidates", []):
            tests[test["path"]] = dict(test, side="base" if side == "previous" else "head")
        for participant in view.get("selected_consumers", []):
            include(side, participant, participant["evidence"][0])
        for group in view.get("groups", []):
            partial |= group.get("citations", {}).get("sampled", False)
            for site in group.get("evidence", []) or [None]:
                contract = (
                    change_evidence.contract_id(site.get("chain", []), site.get("target")) if site else None
                )
                add(side, group, site, contract)
    for transition in routes:
        for key, side in (("base", "previous"), ("head", "current")):
            entry = transition[key]
            for site in entry["callers"]:
                if site["root"] != catalog.root(entry["path"]):
                    add(side, site, site, site["target"])
    rows = sorted(by_contract.values(), key=lambda row: (row["service"], row["root"], row["contract"] or ""))
    for row in rows:
        if row["current"] and row["previous"]:
            status = "retained"
        elif not previous_known or partial:
            status = "current" if row["current"] else "previous"
        else:
            status = "new" if row["current"] else "prior_only"
        row["status"] = status

    def count(side):
        return None if not roots[side] and side in incomplete else len(roots[side])

    return dict(
        incomplete_sides=incomplete,
        rows=rows,
        previous_count=count("previous") if previous_known else None,
        current_count=count("current"),
        union_count=len(roots["previous"] | roots["current"]),
        selected_consumers={side: list(items.values()) for side, items in included.items()},
        contacts=sorted(contacts),
        unowned=sorted(missing),
        tests=list(tests.values()),
        prior_callers=len(prior_sites),
        partial=partial,
        previous_generation=(previous or {}).get("analysis", {}).get("generation"),
        current_generation=current.get("analysis", {}).get("generation"),
    )


def attach_comparison(db, result, previous=None, *, excluded=()):
    comparison = consumer_comparison(
        db,
        result["impact"],
        previous,
        routes=result.get("effective_routes", []),
        excluded=excluded,
        deleted=result.get("deleted_paths", ()),
        coverage_gap=bool(
            {
                "metadata_only_repositories",
                "empty_repositories",
                "missing_repositories",
                "unresolved_route_context",
                "unsupported_paths",
            }
            & set(result["gaps"])
        ),
        partial=any(
            gap in result["gaps"]
            for gap in (
                "changes_truncated",
                "baseline_unavailable",
            )
            if previous is not None
        ),
    )
    result["consumer_comparison"] = comparison
    if comparison["unowned"] and "missing_owners" not in result["gaps"]:
        result["gaps"].append("missing_owners")


def check_callers(db, root, result):
    """Check unselected evidence only for private, local drafts. Never expand the selection."""
    from contextvoyage.dashboard_views import review_snapshot

    if change_evidence.restricted(db):
        raise ValueError("Caller checks require a private managed workspace")
    comparison = result["consumer_comparison"]
    selected = set(result["paths"])
    rows = comparison["rows"]
    # Historical evidence for a different revision cannot be compared to today's disk.
    participants = comparison["selected_consumers"]
    evidence = [row[side] for row in rows for side in ("previous", "current") if row[side]]
    evidence.extend(item for items in participants.values() for item in items)
    evidence.extend(
        {"evidence": change["consumer_reads"]}
        for change in result.get("changes", [])
        if change.get("consumer_reads")
    )
    paths = sorted(
        {
            fact["path"]
            for entry in evidence
            for fact in entry["evidence"]
            if fact["path"] not in selected and fact.get("matches_current", True)
        }
    )
    if not paths:
        return
    checked = review_snapshot(db, root, paths[:200])["files"]
    fresh = {f["path"] for f in checked if f["state"] == "unchanged"}
    stale = set(paths) - fresh
    comparison["caller_check"] = dict(
        checked=len(checked),
        unchecked=len(paths) - len(checked),
        changed=[dict(path=f["path"], state=f["state"]) for f in checked if f["state"] != "unchanged"],
    )
    if not stale:
        return
    flags = []
    if comparison["caller_check"]["changed"]:
        flags.append("stale_callers")
    if len(paths) > len(checked):
        flags.append("caller_check_limit")
    result["gaps"].extend(flags)
    result["impact"]["analysis"]["warnings"].extend(flags)
    result["impact"]["analysis"]["evidence"] = "limited"
    comparison["partial"] = True
    for side in ("previous", "current"):
        for item in participants[side]:
            if item["evidence"][0]["path"] in stale:
                item["status"] = "stale"
        verified = set()
        affected = False
        for row in rows:
            sites = (row[side] or {}).get("evidence", [])
            if any(f["path"] in stale for f in sites):
                affected = True
                row["status"] = "stale"
            if any(f["path"] not in stale for f in sites):
                verified.add(row["root"])
        if affected:
            if side not in comparison["incomplete_sides"]:
                comparison["incomplete_sides"].append(side)
            comparison[side + "_count"] = len(verified) or None
    for row in rows:
        if row["status"] in ("prior_only", "new"):
            row["status"] = "previous" if row["previous"] else "current"


def count_label(comparison):
    def label(n, side):
        prefix = "at least " if side in comparison.get("incomplete_sides", []) else ""
        return (
            f"{side.title()} consumers unavailable"
            if n is None
            else f"{prefix}{n} {side} consumer" + ("s" if n != 1 else "")
        )

    result = (
        label(comparison["previous_count"], "previous")
        + " · "
        + label(comparison["current_count"], "current")
    )
    return result + (" · partial evidence" if comparison["partial"] else " · visible index only")


def payload_markdown(items, code):
    for item in items:
        if item.get("schema_note"):
            previous = item.get("before_type", item.get("before_value"))
            current = item.get("after_type", item.get("after_value"))
            types = f" · {code(previous)} → {code(current)}" if previous is not None else ""
            if item.get("migration_action"):
                types = " · " + code(item["migration_action"])
            yield f"- {code(item['field'])}{types} · {code(item['path'] + ':' + str(item['line']))} · {item['schema_note']}"
            sites = item.get("column_sites", {})
            for key, label in (("locations", "Named reference"), ("possible_locations", "Possible use")):
                for hit in sites.get(key, ()):
                    yield f"  - {label} · {code(hit['relation'])} · {code(hit['path'] + ':' + str(hit['line']))}"
            if sites.get("truncated"):
                yield "  - Additional column sites omitted. Check database_schema."
        if item["category"] != "changed_event_payload":
            continue
        yield f"Event payload changed · {code(item['target'])} · {code(item['path'] + ':' + str(item['line']))}"
        for key, label in (
            ("removed_keys", "Removed keys"),
            ("added_keys", "Added keys"),
            ("removed_paths", "Removed nested fields"),
            ("added_paths", "Added nested fields"),
        ):
            if item.get(key):
                yield f"- {label} · " + ", ".join(code(k) for k in item[key])
        for change in item.get("changed_types", []):
            yield f"- Literal type · {code(change['path'])} · {change['before']} → {change['after']}"
        for hit in item.get("consumer_reads", []):
            location = hit["path"] + ":" + str(hit["line"])
            yield f"- Possible read of {code(hit['key'])} · {code(location)}"
        if item.get("consumer_reads_truncated"):
            yield "Additional reads omitted. Check the remaining handlers."
        yield "Payload compatibility unverified. Check each subscriber contract."


def comparison_markdown(comparison, code, *, tests=False):
    """Render the two revision sides without exposing them in count-only CI output."""
    yield f"**{count_label(comparison)}**"
    if check := comparison.get("caller_check"):
        if check["changed"] or check["unchecked"]:
            yield "Indexed caller evidence is stale or unchecked. Refresh before relying on these links."
            for item in check["changed"]:
                yield f"- {code(item['path'])} · {item['state']}"
            if check["unchecked"]:
                yield f"- {check['unchecked']} additional cited files unchecked."
    for side, items in comparison.get("selected_consumers", {}).items():
        if items:
            yield f"{side.title()} consumers already in the change · {len(items)}"
            for entry in items:
                fact = entry["evidence"][0]
                yield f"- {code(entry['service'])} · {code(fact['path'] + ':' + str(fact['line']))}"
    if comparison["contacts"]:
        yield "Review with " + ", ".join(code(o) for o in comparison["contacts"])
    if comparison["unowned"]:
        yield "Verify missing ownership for " + ", ".join(code(s) for s in comparison["unowned"])
    for row in comparison["rows"][:200]:
        if not row["previous"]:
            continue
        owners = ", ".join(code(o) for o in row["previous"]["owners"]) or "owner unknown"
        yield f"- Base · {code(row['service'])} · {code(row['contract'] or 'linked evidence')} · {owners}"
        for fact in row["previous"]["evidence"]:
            yield f"  - {code(fact['path'] + ':' + str(fact['line']))} · {code(fact.get('relation', 'link'))}"
    if len(comparison["rows"]) > 200:
        yield "Additional consumers are in the JSON report."
    if tests and comparison["tests"]:
        yield "Suggested tests · " + ", ".join(code(t["path"]) for t in comparison["tests"])


def capture(db, stage, metadata, reset):
    """Keep one bounded pre-edit generation. Never mix two refreshes."""
    if stage is None:
        db.execute("DROP TABLE IF EXISTS review_baseline")
        return
    db.execute("CREATE TABLE IF NOT EXISTS review_baseline(path TEXT PRIMARY KEY,body TEXT)")
    if reset or stage.touched:
        db.execute("DELETE FROM review_baseline")
    if reset or not stage.touched:
        return
    from contextvoyage import review

    remaining = 2000
    routes = None
    for path in sorted(stage.touched)[:100]:
        stage.job.check()
        row = db.execute("SELECT digest,error FROM files WHERE path=?", (path,)).fetchone()
        facts = review.facts(db, path)
        if len(facts) > remaining:
            continue
        if routes is None and any(rel == "handles" for _, rel, _ in facts):
            routes = review.unique_routes(db, set(stage.touched))
        effective, cost = route_changes.snapshot(db, [path], remaining - len(facts))
        remaining -= cost
        consumers, cost = prior_evidence(db, path, row, facts, remaining - len(facts))
        remaining -= cost
        body = dict(
            consumers=consumers,
            effective=effective,
            generation=metadata.get("generation"),
            indexed_at=metadata.get("refreshed_at"),
            digest=row[0] if row else None,
            error=bool(row and row[1]),
            facts=[[*key, line] for key, line in facts.items()],
            routes=[
                [target, line, routes[path, target, line]]
                for (_, rel, target), line in facts.items()
                if rel == "handles" and routes and (path, target, line) in routes
            ],
        )
        db.execute("INSERT INTO review_baseline VALUES(?,?)", (path, json.dumps(body)))
        remaining -= len(facts)
    return routes


def differences(db, path, before, after, base_digest, head_digest):
    from contextvoyage import database, review

    yield from review.payload_changes(db, path, before, after, head_digest)
    for category, (src, rel, dst), side, line, details in review.detailed_candidates(before, after):
        if dst.startswith("column:") and details.get("schema_note"):
            details["column_sites"] = database.review_sites(db, dst)
        yield dict(
            category=category,
            path=path,
            line=line,
            side=side,
            digest=base_digest if side == "base" else head_digest,
            source=src,
            relation=rel,
            target=dst,
            quality=evidence.quality(rel, dst),
            **details,
        )
    # Include additions to removal-only contracts without changing the PR gate.
    for src, rel, dst in sorted(after.keys() - before.keys()):
        if review.uncertain_event(rel, dst, before):
            continue
        if rel in REMOVED and rel not in ADDED and not any(r == rel and t == dst for _, r, t in before):
            yield dict(
                category=REMOVED[rel].replace("removed_", "added_"),
                path=path,
                line=after[src, rel, dst],
                side="head",
                digest=head_digest,
                source=src,
                relation=rel,
                target=dst,
                quality=evidence.quality(rel, dst),
            )


def compare_saved(db, result, *, required=True):
    from contextvoyage import review

    available = (
        not change_evidence.restricted(db)
        and db.execute("SELECT 1 FROM sqlite_master WHERE name='review_baseline'").fetchone()
    )
    if not available and not required:
        return
    changes, missing = [], []
    previous = {}
    prior = dict(groups=[], tests={"candidates": []}, partial=False)
    known = True
    baseline = None
    mixed = False
    routes = {}
    for path in result["paths"]:
        row = available and db.execute("SELECT body FROM review_baseline WHERE path=?", (path,)).fetchone()
        current = db.execute("SELECT digest,error FROM files WHERE path=?", (path,)).fetchone()
        if not row:
            missing.append(path)
            continue
        old = json.loads(row[0])
        if baseline and old["generation"] != baseline["generation"]:
            mixed = True
        if old["error"]:
            prior["incomplete"] = True
            result["gaps"].append("base_parse_errors")
        if old["error"] or not old["generation"] or mixed:
            missing.append(path)
            continue
        baseline = {k: old[k] for k in ("generation", "indexed_at")}
        stored = old.get("consumers")
        if stored is None:
            known = False
        else:
            prior["groups"].extend(stored["groups"])
            prior["tests"]["candidates"].extend(stored["tests"])
            prior["partial"] |= stored["partial"]
            for flag in ("unresolved_events", "unresolved_batch"):
                if stored.get(flag):
                    prior[flag] = True
                    if "base_" + flag not in result["gaps"]:
                        result["gaps"].append("base_" + flag)
            if stored.get("incomplete"):
                prior["incomplete"] = True
        if current and current[1]:
            missing.append(path)
            continue
        previous.update(old.get("effective", {}))
        before = {(a, r, b): n for a, r, b, n in old["facts"]}
        routes.update({(path, dst, n): key for dst, n, key in old.get("routes", [])})
        changes.extend(
            differences(db, path, before, review.facts(db, path), old["digest"], current and current[0])
        )
    if mixed:
        # Corrupt or incompatible saved data cannot establish either side.
        previous, changes, routes = {}, [], {}
        baseline = None
        missing = list(result["paths"])
    if (
        not baseline
        and not required
        and not result.get("removed_contracts")
        and not mixed
        and not prior.get("incomplete")
    ):
        return
    moves = review.reconcile_routes(routes, db, changes)
    current_routes, _ = route_changes.snapshot(db, set(result["paths"]) - set(missing))
    effective, gaps = route_changes.compare(previous, current_routes, changes)
    result["gaps"].extend(gaps)
    result.update(
        effective_routes=effective,
        changes=changes[:200],
        route_moves=moves[:200],
        uncompared_paths=missing,
        comparison_baseline=baseline,
    )
    if missing or not baseline or not known:
        result["gaps"].append("baseline_unavailable")
    if len(changes) > 200 or len(moves) > 200:
        result["gaps"].append("changes_truncated")
    if baseline:
        prior["analysis"] = baseline
    if prior["partial"]:
        result["gaps"].append("prior_evidence_truncated")
    # A second file without history must not erase an independently verified
    # subscription. Keep positive witnesses but never infer zero from a gap.
    comparable = baseline and ((known and not missing and not gaps) or prior["groups"] or effective)
    if comparable and (missing or not known):
        prior["incomplete"] = True
    from contextvoyage.services import Catalog

    catalog = Catalog(db)
    excluded = {catalog.root(p) for p in result["paths"]}
    attach_comparison(db, result, prior if comparable else None, excluded=excluded)
    if prior.get("incomplete") and not comparable:
        result["consumer_comparison"]["partial"] = True
        result["consumer_comparison"]["incomplete_sides"].insert(0, "previous")


def decision(result: dict[str, Any]) -> dict[str, Any]:
    comparison = result["consumer_comparison"]
    checks = result.get("policy", {}).get("checks", [])
    blockers = [r["endpoint"] for r in checks if r["status"] in ("blocked", "conflict")]
    unknowns = [r["endpoint"] for r in checks if r["status"] in ("unknown", "expired")]
    tests = {test["path"] for test in comparison["tests"]}
    return dict(
        **({"workspace_coverage": result["workspace_coverage"]} if result.get("workspace_coverage") else {}),
        paths=len(result["paths"]),
        services=comparison["union_count"],
        previous_consumers=comparison["previous_count"],
        current_consumers=comparison["current_count"],
        selected_consumers={side: len(items) for side, items in comparison["selected_consumers"].items()},
        teams=len(comparison["contacts"]),
        contacts=comparison["contacts"],
        prior_callers=comparison["prior_callers"],
        related_policies=len(result.get("related_policies", [])),
        blockers=blockers,
        tests=sorted(tests),
        unknowns=unknowns,
        gaps=list(dict.fromkeys(result["gaps"])),
        policy_checked=bool(result.get("policy")),
        partial=comparison["partial"],
        state="BLOCKED"
        if blockers
        else "UNKNOWN"
        if unknowns or result["gaps"] or comparison["incomplete_sides"]
        else "REVIEW",
    )


def explain_dependency(db, node, end, depth=8):
    from contextvoyage.graph import find_path

    return find_path(db, node, end, depth)


def suggest_tests(db, paths):
    from contextvoyage import change_report

    result = change_report.build(db, paths)
    return dict(
        tests=result["impact"].get("tests", {}),
        gaps=result["gaps"],
        test_commands=list(commands(db, paths)),
        executed=False,
    )


def check_policy(db, requirement, conditions=(), capability=None):
    from contextvoyage.planning import plan_business_change

    return plan_business_change(db, requirement, conditions, mode="native", capability=capability)


def simulate_proposal(
    db: sqlite3.Connection, operation: str, node: str, replacement: str | None = None
) -> dict[str, Any]:
    from contextvoyage import graph, removal

    kinds = {
        "remove": tuple(removal.DECLARATIONS),
        "rename_event": ("topic",),
        "change_return": (
            "python",
            "java",
            "ts",
            "typescript",
            "javascript",
            "kotlin",
            "go",
            "symbol",
            "field",
        ),
        "upgrade_library": ("npm", "pypi", "maven", "gomod"),
        "remove_column": ("table",),
        "split_service": ("service",),
    }
    kind, _, name = node.partition(":")
    if kind not in kinds[operation] or not name or (operation != "remove" and not replacement):
        raise ValueError("Choose an exact node of the proposed kind and specify a replacement or column.")
    if operation == "remove":
        result = removal.preview(db, node, 8, [])
        result["gaps"].remove("outside_requirement_evidence")
        return result
    selected = node
    column_review = None
    if operation == "remove_column":
        column_review = graph.run(db, "database_schema", table=node, column=replacement)
        selected = column_review["node"]
    result = graph.run(
        db, "impact_summary", **({"service": name} if operation == "split_service" else {"node": selected})
    )
    missing = {
        "rename_event": "delivery_and_payload_compatibility",
        "upgrade_library": "version_and_binary_compatibility",
        "change_return": "caller_type_compatibility",
        "remove_column": "static_column_coverage",
        "split_service": "new_service_boundaries_and_traffic",
    }
    gaps = [*result["analysis"]["warnings"], missing[operation]]
    if result["next_offset"] is not None:
        gaps.append("more_consumers")
    details = {}
    if operation == "upgrade_library":
        declarations = graph.run(db, "package_usage", package=node)
        details["declarations"] = declarations
        details["version_comparison"] = [
            dict(
                path=row["path"],
                line=row["line"],
                declared=row["version"],
                comparison="unspecified"
                if not row["version"]
                else "same_text"
                if row["version"] == replacement
                else "different_text",
            )
            for row in declarations["usage"]
        ]
        if declarations["next_offset"] is not None:
            gaps.append("more_declarations")
    if operation == "change_return":
        details["type_checks"] = graph.run(db, "simulate_change", node=node, new_type=replacement)
    if column_review is not None:
        details["column_impact"] = column_review
        gaps.extend(column_review["gaps"])
        if column_review["next_offset"] is not None:
            gaps.append("more_column_evidence")
        details["table_references"] = graph.run(db, "references", node=node)
    if operation == "split_service":
        details["boundary_evidence"] = graph.run(db, "references", node=node)
    if operation == "rename_event":
        if (
            not replacement
            or not replacement.startswith("topic:")
            or len(replacement) <= 6
            or replacement == node
        ):
            raise ValueError("Choose a different topic: replacement.")
        # Match exact visible consumer identities. A second subscription does not prove delivery.
        listeners = db.execute(
            """
            SELECT DISTINCT e.path,e.line,f.digest,e.src,EXISTS(
                SELECT 1 FROM edges AS other WHERE other.rel='consumes'
                  AND other.src=e.src AND other.path=e.path AND other.dst=?
            ) FROM edges AS e JOIN files AS f ON e.path=f.path
            WHERE e.rel='consumes' AND e.dst=? ORDER BY e.path,e.line,e.src LIMIT 101""",
            (replacement, node),
        ).fetchall()
        details["subscriptions"] = [
            dict(
                path=path,
                line=line,
                digest=digest,
                consumer=src,
                status="both_topics" if matched else "replacement_not_seen",
            )
            for path, line, digest, src, matched in listeners[:100]
        ]
        if len(listeners) > 100:
            gaps.append("more_subscriptions")
        details["old_topic"] = graph.run(db, "references", node=node)
        details["new_topic"] = graph.run(db, "references", node=replacement)
        if db.execute("SELECT 1 FROM edges WHERE dst=?", (replacement,)).fetchone():
            gaps.append("replacement_already_in_use")
    return dict(
        operation=operation,
        details=details,
        node=node,
        replacement=replacement,
        impact=result,
        gaps=gaps,
        status="unknown"
        if result.get("unknown_nodes") or result.get("status") == "unknown_start"
        else "review_required",
        scope="Current dependency exposure only. The proposed system has not been executed or type checked.",
    )


def mapped_policies(db, paths, conditions=()):
    """Find explicit links from selected contracts to capabilities. No fuzzy policy enforcement."""
    if not paths:
        return []
    marks = ",".join("?" for _ in paths)
    return [
        dict(
            capability=capability,
            endpoint=endpoint,
            relation=relation,
            path=path,
            line=line,
            digest=digest,
            quality="Declared",
            **applicability(body, conditions),
        )
        for capability, endpoint, relation, path, line, digest, body in db.execute(
            f"""
        WITH RECURSIVE related(node) AS (
          SELECT dst FROM edges WHERE path IN ({marks}) AND rel IN ('handles','publishes','defines_operation')
          UNION SELECT src FROM edges WHERE path IN ({marks}) AND rel='implements'
          UNION SELECT dst FROM edges WHERE path IN ({marks}) AND rel IN ('blocks','supports','alias')
          UNION SELECT src FROM edges JOIN related ON dst=node WHERE rel IN ('implements','alias')
          LIMIT 501)
        SELECT DISTINCT dst,src,rel,path,line,digest,body FROM edges JOIN files USING(path) LEFT JOIN excerpts USING(path,line)
        WHERE rel IN ('blocks','supports') AND dst IN related ORDER BY path,line LIMIT 51""",
            [*paths, *paths, *paths],
        )
    ]


def enrich(db: sqlite3.Connection, report: dict[str, Any], conditions: tuple[str, ...] = ()) -> None:
    paths = report["paths"]
    mappings = mapped_policies(db, paths, conditions)
    report["related_policies"] = mappings[:50]
    if len(mappings) > 50:
        report["gaps"].append("policy_limit")
    suggestions = mapping_suggestions(db, paths)
    report["mapping_suggestions"] = suggestions[:20]
    report["mapping_suggestions_truncated"] = len(suggestions) > 20
    report["test_commands"] = list(commands(db, paths))
    report["warning_actions"] = guidance(report["gaps"])
