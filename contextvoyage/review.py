"""Operator review of two trusted local snapshots. No comments are posted."""

import argparse
import hashlib
import http.client
import json
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from contextvoyage import behavior, compatibility, context, engine, evidence, git_sources, grading, http_links
from contextvoyage import batch, change_evidence, event_contracts, route_changes
from contextvoyage.publish_index import reader
from contextvoyage.relations import ADDED, REMOVED
from contextvoyage.services import Catalog


def snapshot(db):
    engine.require_current_index(db)
    db.execute("BEGIN")
    files = dict(db.execute("SELECT path,digest FROM files WHERE error IS NULL"))
    errors = dict(db.execute("SELECT path,digest FROM files WHERE error IS NOT NULL"))
    version = db.execute("SELECT value FROM metadata WHERE key='extractors'").fetchone()
    return files, errors, version


def facts(db, path):
    result = {
        (a, r, b): line
        for a, r, b, line in db.execute(
            "SELECT src,rel,dst,line FROM edges WHERE path=? ORDER BY line", (path,)
        )
        if r in REMOVED or r in ADDED or r in ("declares_type", "defines_column")
    }

    if path.endswith((".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx", ".java")) and any(
        rel == "publishes" for _, rel, _ in result
    ):
        # Match only one unambiguous publication per topic and call site.
        # Multiple shapes, unpacked keys and opaque payloads need a contract test.
        sites = defaultdict(list)
        for src, dst, line in db.execute(
            "SELECT src,dst,line FROM edges WHERE path=? AND rel='publishes'", (path,)
        ):
            sites[dst].append((src, line))
        uses = Counter(site for group in sites.values() for site in group)
        shapes = defaultdict(list)
        for src, symbol, line, role in db.execute(
            "SELECT node,symbol,line,role FROM bindings WHERE path=? AND role IN ('event_payload','event_schema')",
            (path,),
        ):
            shapes[src, line, role].append(symbol)
        for topic, locations in sites.items():
            if len(locations) == 1 and topic.startswith("topic:"):
                src, line = locations[0]
                variants = shapes[src, line, "event_payload"]
                if len(variants) == 1 and uses[src, line] == 1:
                    result[topic, "event_payload", variants[0]] = line
                    schemas = shapes[src, line, "event_schema"]
                    if len(schemas) == 1:
                        result[topic, "event_schema", schemas[0]] = line
    if path.endswith(".proto"):
        fields = defaultdict(list)
        for node, role, value, line in db.execute(
            "SELECT node,role,symbol,line FROM bindings WHERE path=? AND role IN ('proto_number','proto_signature')",
            (path,),
        ):
            fields[node, role].append((value, line))
        for (node, role), entries in fields.items():
            if len(entries) == 1:
                value, line = entries[0]
                result[node, role, value] = line
    if path.endswith(".avsc"):
        for node, value, line in db.execute(
            "SELECT node,symbol,line FROM bindings WHERE path=? AND role='avro_default'", (path,)
        ):
            result[node, "avro_default", value] = line
    return result


def payload_changes(head, path, before, after, digest):
    def shapes(facts):
        return {
            topic: (set(json.loads(keys)), line)
            for (topic, rel, keys), line in facts.items()
            if rel == "event_payload"
        }

    def schemas(facts):
        return {topic: json.loads(value) for topic, rel, value in facts if rel == "event_schema"}

    old, new = shapes(before), shapes(after)
    previous, proposed = schemas(before), schemas(after)
    for topic in sorted(old.keys() & new.keys()):
        prior, base_line = old[topic]
        current, line = new[topic]
        removed, added, types = event_contracts.changes(previous.get(topic, {}), proposed.get(topic, {}))
        if current != prior or removed or added or types:
            affected = (prior - current) | set(removed) | {c["path"] for c in types}
            reads, truncated = event_contracts.readers(head, topic, affected)
            yield dict(
                category="changed_event_payload",
                consumer_reads=reads,
                consumer_reads_truncated=truncated,
                path=path,
                side="head",
                digest=digest,
                line=line,
                base_line=base_line,
                source=topic,
                relation="event_payload",
                target=topic,
                removed_keys=sorted(prior - current),
                added_keys=sorted(current - prior),
                removed_paths=removed,
                added_paths=added,
                changed_types=types,
                compatibility="unverified",
                quality="Inferred",
            )


def uncertain_event(rel, target, other):
    return rel in ("publishes", "consumes") and (
        target.startswith("unresolved:") or any(r == rel and t.startswith("unresolved:") for _, r, t in other)
    )


PROTO_CHANGES = {
    "proto_number": (
        "changed_field_number",
        "Check stored messages and readers against both Protobuf field numbers.",
    ),
    "proto_signature": (
        "changed_rpc_signature",
        "Check generated clients and streaming behavior against both RPC signatures.",
    ),
}


def avro_numeric_directions(src, before, after):
    """Report primitive storage promotions only. Registry verdicts remain authoritative."""
    numeric = ("int", "long", "float", "double")
    if ".avsc#" not in src or before not in numeric or after not in numeric or before == after:
        return {}
    widening = numeric.index(before) < numeric.index(after)
    return dict(
        new_reader_old_writer="promotion" if widening else "unsupported",
        old_reader_new_writer="unsupported" if widening else "promotion",
    )


def detailed_candidates(before, after):
    """Share schema evidence between workspace drafts and two-index reports."""
    old_columns = {}
    for category, key, side, line in candidates(before, after):
        src, _, dst = key
        if category == "changed_column_type" and not old_columns:
            # A migration can change many types at once. Index the prior
            # definitions once for this file rather than scanning per field.
            old_columns = {t: s for s, r, t in before if r == "defines_column"}
        details = schema_details(before, after, category, src, dst, old_columns)
        yield category, key, side, line, details


def schema_details(before, after, category, src, dst, old_columns):
    """Describe evidence at this field only. Keep registry and oasdiff verdicts separate."""
    if category in (
        "removed_column",
        "changed_column_type",
        "drop_column_statement",
        "rename_column_statement",
        "alter_column_statement",
    ):
        note = "Check queries, mappings and foreign keys against the deployed migration order."
        details = dict(field=dst, compatibility="unverified", schema_note=note)
        if category in ("alter_column_statement", "rename_column_statement") and src.startswith("ddl:"):
            details["migration_action"] = src.rpartition("#")[2].partition(" ")[2]
        if category == "changed_column_type":
            details.update(
                before_type=old_columns[dst].rpartition("#")[2].partition(" ")[2],
                after_type=src.rpartition("#")[2].partition(" ")[2],
            )
        return details
    for role, (change, note) in PROTO_CHANGES.items():
        if category == change:
            prior = next(value for field, rel, value in before if field == src and rel == role)
            return dict(
                field=src, before_value=prior, after_value=dst, compatibility="unverified", schema_note=note
            )
    if category == "changed_type":
        prior = [value for field, rel, value in before if field == src and rel == "declares_type"]
        if len(prior) == 1:
            old, new = prior[0].removeprefix("type:"), dst.removeprefix("type:")
            directions = avro_numeric_directions(src, old, new)
            note = "Test the changed field type with readers of both revisions."
            if directions:
                supported, unsupported = (
                    ("New", "old") if directions["new_reader_old_writer"] == "promotion" else ("Old", "new")
                )
                note = (
                    f"{supported} readers allow primitive numeric promotion. The {unsupported} reader cannot reverse it. "
                    "Verify precision, logical types and registry policy."
                )
            return dict(
                field=src,
                before_type=old,
                after_type=new,
                compatibility="unverified",
                schema_note=note,
                **directions,
            )
    if category == "required_field":
        return dict(
            field=dst,
            compatibility="unverified",
            schema_note="Check senders that may omit this required property.",
        )
    if category in ("added_field", "removed_field") and src.startswith("avro:"):
        added = category == "added_field"
        reader = after if added else before
        direction = "New readers of older records" if added else "Older readers of new records"
        for default in ("present", "absent"):
            if (dst, "avro_default", default) in reader:
                note = (
                    "can use a declared default. Verify it against the schema."
                    if default == "present"
                    else "may fail when this field is missing. The reader declares no default."
                )
                return dict(
                    field=dst,
                    compatibility="unverified",
                    reader_default=default,
                    schema_note=direction + " " + note,
                )
    if category == "removed_avro_default":
        return dict(
            field=dst,
            compatibility="unverified",
            reader_default="absent",
            schema_note="Check older records that omit this field. New readers no longer have a default.",
        )
    return {}


def uncertain_batch(src, rel, target, others):
    if rel in ("declares_job", "declares_step"):
        return src.endswith("/?") or any(r == rel and s.endswith("/?") and t == target for s, r, t in others)
    if rel in (*batch.READS, *batch.WRITES, "scheduled_at", "batch_setting", "resource_location"):
        roles = batch.transfer_roles(rel)
        return target.startswith("unresolved:") or any(
            s == src and r in roles and t.startswith("unresolved:") for s, r, t in others
        )
    return False


def preserved_file(rel, target, others):
    if rel not in (*batch.READS, *batch.WRITES):
        return False
    roles = batch.transfer_roles(rel)
    return any(r in roles and t == target for _, r, t in others)


def candidates(before, after):
    # A type edit is a change to one column. Do not infer renames from two
    # unrelated fields or assume a migration was applied to a live schema.
    declarations = []
    for facts_here in (before, after):
        columns = defaultdict(list)
        for key in facts_here:
            if key[1] == "defines_column":
                columns[key[2]].append(key)
        declarations.append(columns)
    old_columns, new_columns = declarations
    for column in sorted(old_columns):
        old = old_columns[column]
        new = new_columns.get(column, [])
        if not new:
            yield "removed_column", old[0], "base", before[old[0]]
        elif len(old) == len(new) == 1 and old != new:
            yield "changed_column_type", new[0], "head", after[new[0]]
    additions = defaultdict(list)
    for change in sorted(after.keys() - before.keys()):
        additions[change[:2]].append(change)
    for key in sorted(before.keys() - after.keys()):
        _a, rel, b = key
        if uncertain_batch(_a, rel, b, after):
            continue
        if uncertain_event(rel, b, after):
            continue
        if rel in REMOVED:
            # A method rename on the same endpoint is not an endpoint removal.
            if preserved_file(rel, b, after):
                continue
            if rel in ("handles", "consumes", "publishes") and any(r == rel and t == b for _, r, t in after):
                continue
            yield REMOVED[rel], key, "base", before[key]
        elif rel == "avro_default" and b == "present" and (_a, rel, "absent") in after:
            yield "removed_avro_default", (_a, rel, _a), "head", after[_a, rel, "absent"]
        elif rel == "declares_type" or rel in PROTO_CHANGES:
            category = "changed_type" if rel == "declares_type" else PROTO_CHANGES[rel][0]
            for other in additions.get(key[:2], ()):
                yield category, other, "head", after[other]
    for key in sorted(after.keys() - before.keys()):
        if uncertain_batch(*key, before) or preserved_file(key[1], key[2], before):
            continue
        if key[1] in ADDED:
            yield ADDED[key[1]], key, "head", after[key]


def route_sites(db) -> dict:
    """Key handlers by service boundary and effective verb/path, including scoped duplicates."""
    from contextvoyage.spring_links import mounts

    catalog = Catalog(db)
    configured = mounts(db)
    sites = defaultdict(list)
    for path, dst, line in db.execute("SELECT path,dst,line FROM edges WHERE rel='handles'"):
        kind, _, raw = dst.partition(":")
        verb, _, route = raw.partition(" ")
        if kind == "scoped-route" and route.startswith(path + " "):
            route = route[len(path) + 1 :]
        elif kind != "route":
            continue
        module, sep, _ = path.rpartition("src/main/java/")
        if sep and module in configured:
            if configured[module] is None:
                continue
            route = configured[module].prefix + route
        normalized = http_links.segments(route)
        key = json.dumps((catalog.root(path), catalog.component_name(path), verb, normalized))
        sites[key].append((path, dst, line))
    return sites


def unique_routes(db, paths) -> dict:
    """Check uniqueness in the whole service before limiting the saved keys to edited paths."""
    return {
        sites[0]: key for key, sites in route_sites(db).items() if len(sites) == 1 and sites[0][0] in paths
    }


def reconcile_routes(before, head, findings) -> list:
    """Reconcile moves in pinned, working, staged and saved comparisons."""
    if not before or not any(row["category"] == "removed_route" for row in findings):
        return []
    after = route_sites(head)
    preserved = {site: after[key][0] for site, key in before.items() if len(after.get(key, ())) == 1}
    retained, moves = [], []
    matched = set()
    for row in findings:
        target = preserved.get((row["path"], row["target"], row["line"]))
        if row["category"] != "removed_route" or not target:
            retained.append(row)
            continue
        matched.add(target)
        if target[0] != row["path"]:
            moves.append(
                {"route": row["target"], "before": row["path"], "after": target[0], "line": target[2]}
            )
    findings[:] = [
        row
        for row in retained
        if row["category"] != "added_route" or (row["path"], row["target"], row["line"]) not in matched
    ]
    return moves


def compare(base, head, report=None, checks=(), *, live=None, guards=False):
    old, old_errors, v = snapshot(base)
    new, new_errors, w = snapshot(head)
    if v != w:
        raise ValueError("Use identical extractor settings for both snapshots")
    errors = sorted(old_errors.keys() | new_errors.keys())
    # Recovered files contribute new facts. Never treat a failed parse as a removal.
    changed = sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p) and p not in new_errors)
    if guards and not (context.active(base) and context.active(head)):
        raise ValueError("Guard review requires --code on both snapshots")
    findings = []
    base_catalog = None
    uncertain_artifacts: dict[str, set[str]] = {"added": set(), "removed": set()}
    uncertain_topics: dict[str, set[str]] = {"added": set(), "removed": set()}
    for path in changed:
        if guards:
            findings.extend(behavior.changes(base, head, path, old.get(path), new.get(path)))
        before, after = facts(base, path), facts(head, path)
        for side, facts_here, opposite in (("added", after, before), ("removed", before, after)):
            uncertain_artifacts[side].update(
                t
                for s, r, t in facts_here
                if r in (*batch.WRITES, "resource_location")
                and t.startswith("artifact:")
                and uncertain_batch(s, r, t, opposite)
            )
            if any(r == "publishes" and t.startswith("unresolved:") for _, r, t in opposite):
                uncertain_topics[side].update(
                    t for _, r, t in facts_here if r == "publishes" and t.startswith("topic:")
                )
        for item in payload_changes(head, path, before, after, new.get(path)):
            findings.append(dict(item, base_digest=old.get(path), head_digest=new.get(path)))
        for category, (src, rel, dst), side, line, details in detailed_candidates(before, after):
            digest = (old if side == "base" else new)[path]
            findings.append(
                {
                    "category": category,
                    "path": path,
                    "side": side,
                    "line": line,
                    "digest": digest,
                    "base_digest": old.get(path),
                    "head_digest": new.get(path),
                    "source": src,
                    "relation": rel,
                    "target": dst,
                    **details,
                }
            )
            if category == "removed_export":
                if base_catalog is None:
                    base_catalog = Catalog(base)
                readers, truncated = change_evidence.callers(base, base_catalog, path, src, rel, dst, line)
                findings[-1].update(consumers=readers, consumers_truncated=truncated)
    routes = (
        unique_routes(base, set(changed)) if any(r["category"] == "removed_route" for r in findings) else {}
    )
    moves = reconcile_routes(routes, head, findings)
    effective, comparison_gaps = route_changes.compare(
        route_changes.snapshot(base, changed)[0], route_changes.snapshot(head, changed)[0], findings
    )
    external = []
    if report is not None:
        for change in report["changes"]:
            path = change["provider_repo"] + "/" + change["provider_file"]
            if path not in changed:
                continue
            consumers = sorted(
                {
                    c["repo"] + "/" + c["file"]
                    for c in change.get("impacted_consumers", [])
                    if c["repo"] + "/" + c["file"] in new
                }
            )
            external.append(
                {
                    "tool": "repowise",
                    "path": path,
                    "category": change["kind"],
                    "contract": change["contract_id"],
                    "exposed_consumers": consumers,
                }
            )
    checks = list(checks)
    failures = []
    if live:
        checks.extend(compatibility.run(base, head, old, new, changed, failures=failures, **live))
    checked = set()
    for check in checks:
        if check["tool"] not in ("oasdiff", "schema_registry") or type(check["compatible"]) is not bool:
            raise ValueError("Expected normalized oasdiff or schema_registry result")
        path = check["path"]
        if (
            path not in changed
            or path in checked
            or check["tool"] != compatibility.tool_for(path)
            or check.get("base_digest") != old.get(path)
            or check.get("head_digest") != new.get(path)
        ):
            raise ValueError("Compatibility check does not match this change")
        checked.add(path)
        external.append(check)
    before_info = evidence.snapshot(base, {"parse_errors": len(old_errors)})
    head_info = evidence.snapshot(
        head, {"parse_errors": len(new_errors), "comparison_baseline": dict(before_info)}
    )
    return {
        "snapshot_info": head_info,
        "base_revisions": dict(base.execute("SELECT prefix,head FROM revisions")),
        "head_revisions": dict(head.execute("SELECT prefix,head FROM revisions")),
        "head_context": [
            {"candidate_index": i, **related}
            for i, item in enumerate(findings)
            if (related := context.review_neighbors(head, item)) is not None
        ],
        "changed": changed,
        "path_coverage": git_sources.path_coverage(base, head, changed),
        "route_moves": moves,
        "effective_routes": effective,
        "comparison_gaps": comparison_gaps,
        "uncertain_artifacts": {side: sorted(values) for side, values in uncertain_artifacts.items()},
        "uncertain_topics": {side: sorted(topics) for side, topics in uncertain_topics.items()},
        "parse_errors": errors,
        "resolved_parse_errors": sorted(old_errors.keys() & new.keys()),
        "check_errors": failures,
        "changed_parse_errors": sorted(p for p, digest in new_errors.items() if old_errors.get(p) != digest),
        "candidates": findings,
        "external_checks": external,
        "missing_compatibility_checks": [
            p for p in changed if compatibility.tool_for(p) and p not in checked
        ],
        "incompatible": [e["path"] for e in external if e.get("compatible") is False],
        "scope": "Review candidates only. Verify moves and missing context. External checks require explicit configuration.",
    }


def grade(rows, policy):
    """Reviewers supply independent grades keyed by the exact candidate including its digest."""
    approved = []
    for item in rows:
        rule = grading.rule_for(policy["rules"], item)
        if not rule or rule.get("suppress"):
            continue
        threshold = rule["minimum"]
        if type(threshold) not in (int, float) or not 0 <= threshold <= 1:
            raise ValueError("Invalid review threshold")
        for grade in policy["grades"]:
            if (
                grade["candidate"] == item
                and grade["verdict"] == "verified"
                and type(grade["score"]) in (int, float)
                and threshold <= grade["score"] <= 1
            ):
                approved.append(item)
                break
    return approved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("head", type=Path)
    parser.add_argument(
        "--guards", action="store_true", help="Flag simple comparison changes in retained code"
    )
    parser.add_argument("--pr", type=Path, help="Share PR and expanded ticket text with the approved grader")
    parser.add_argument("--repowise", type=Path)
    parser.add_argument("--checks", type=Path)
    grading_options = parser.add_mutually_exclusive_group()
    grading_options.add_argument("--policy", type=Path)
    grading_options.add_argument("--grader", type=Path, help="Operator-approved shadow model configuration")
    parser.add_argument("--feedback", type=Path, help="Independent feedback labels for category suppression")
    parser.add_argument("--checkouts", type=Path, help="Git root used by both snapshots")
    parser.add_argument(
        "--changed-lines-only",
        action="store_true",
        help="Limit grading to changed Git lines on the cited side. Preserve advisory candidates.",
    )
    parser.add_argument("--oasdiff", type=Path, help="Trusted oasdiff executable")
    parser.add_argument("--registry", help="Operator-approved Schema Registry URL")
    parser.add_argument(
        "--subjects", type=Path, help="JSON mapping of allowed repository paths to registry subjects"
    )
    parser.add_argument(
        "--gate",
        action="store_true",
        help="Exit 1 for incompatibility, 2 for missing checks or new/changed parse errors",
    )
    args = parser.parse_args()
    if args.pr and not args.grader:
        parser.error("--pr requires --grader")
    if bool(args.registry) != bool(args.subjects) or bool(args.checkouts) != bool(
        args.oasdiff or args.registry or args.changed_lines_only
    ):
        parser.error(
            "Pair --registry and --subjects. Supply --checkouts for live checks or --changed-lines-only."
        )
    live = None
    if args.oasdiff or args.registry:
        subjects = json.loads(args.subjects.read_bytes()) if args.subjects else {}
        if not isinstance(subjects, dict):
            parser.error("Expected a subject mapping")
        live = {
            "root": args.checkouts,
            "oasdiff": args.oasdiff,
            "registry": args.registry,
            "subjects": subjects,
        }
    with closing(reader(args.base)) as base, closing(reader(args.head)) as head:
        result = compare(
            base,
            head,
            json.loads(args.repowise.read_bytes()) if args.repowise else None,
            json.loads(args.checks.read_bytes()) if args.checks else [],
            live=live,
            guards=args.guards,
        )
        if args.feedback and not (args.policy or args.grader):
            parser.error("Feedback requires a policy or grader")
        eligible = result["candidates"]
        if args.changed_lines_only:
            result["line_scope"] = behavior.line_scope(base, head, args.checkouts, eligible)
            eligible = [eligible[i] for i in result["line_scope"]["eligible"]]
        if args.policy or args.grader:
            policy = json.loads((args.policy or args.grader).read_bytes())
            if args.pr:
                policy["intent"] = behavior.intent(args.pr)
            if args.feedback:
                policy["rules"] = grading.feedback_rules(
                    policy["rules"],
                    json.loads(args.feedback.read_bytes()),
                    policy.get("min_votes", 10),
                    policy.get("min_useful", 0.5),
                )
            if args.grader:
                configuration = (
                    {"changed_lines_only": True, "policy": policy} if args.changed_lines_only else policy
                )
                result["grader_digest"] = hashlib.sha256(
                    json.dumps(configuration, sort_keys=True).encode()
                ).hexdigest()
                shadow = grading.score(base, head, eligible, policy)
                result["shadow"] = shadow
                policy["grades"] = shadow["grades"]
            result["verified"] = grade(eligible, policy)
            if args.grader:
                result["suggestions"] = grading.select(
                    policy["grades"], result["verified"], policy.get("similarity")
                )
        print(json.dumps(result, indent=2))
        if args.gate:
            if result["incompatible"]:
                raise SystemExit(1)
            if (
                result["check_errors"]
                or result["changed_parse_errors"]
                or result["missing_compatibility_checks"]
            ):
                raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except (
        RecursionError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        sqlite3.Error,
        subprocess.SubprocessError,
        http.client.HTTPException,
    ) as exc:
        print(
            f"Review unavailable ({type(exc).__name__}). Check snapshots, policy and configured services.",
            file=sys.stderr,
        )
        raise SystemExit(2) from None
