"""Read-only cross-provider traversal and evidence-backed business decisions."""

import json
import re
from collections import deque

from contextvoyage import providers
from contextvoyage.review_guidance import applicability
from contextvoyage.relations import OBSERVATIONS

MODES = {
    "native": (),
    "graphify": ("graphify",),
    "repowise": ("repowise",),
    "native+graphify": ("graphify",),
    "native+repowise": ("repowise",),
    "combined": ("graphify", "repowise"),
}
POLICIES = {"blocks", "supports"}
ANNOTATIONS = POLICIES | {"owned_by", "constraint", "mentions"}


def provider_evidence(db, key):
    return providers.evidence(db, key)


def provider_status(db):
    from contextvoyage.graph import index_status

    return {
        "native": index_status(db),
        "exports": providers.health(db),
        "scope": "Visible relationships only. Stale links are excluded. Attested links rely on operator verification.",
    }


def ranked(db, query, mode):
    from contextvoyage.graph import search, terms

    tokens = terms(query)
    if not tokens:
        raise ValueError("Include searchable words")
    candidates = set(providers.search(db, sorted(tokens), MODES[mode]))
    if mode.startswith("native") or mode == "combined":
        candidates.update(search(db, query))
        # Capability names may lose lexical ranking to numerous implementation symbols.
        marks = ",".join("?" for _ in tokens)
        candidates.update(
            n
            for (n,) in db.execute(
                f"""SELECT node FROM words
            WHERE term IN ({marks}) AND (node LIKE 'capability:%' OR node LIKE 'alias:%')
            GROUP BY node ORDER BY count(DISTINCT term) DESC,node LIMIT 10""",
                sorted(tokens),
            )
        )

    def score(node):
        label = terms(node.partition(":")[2])
        hits = len(label & tokens)
        return (
            0 if node == query else 1,
            -hits,
            0 if node.startswith(("capability:", "alias:")) else 1,
            len(label - tokens),
            node,
        )

    return sorted(candidates, key=score)


def changes(db, node, mode):
    from contextvoyage import graph

    if mode.startswith("native") or mode == "combined":
        revisions = {}
        rows = db.execute(
            """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
            WHERE src=? OR dst=? ORDER BY path,line,src,rel,dst LIMIT 101""",
            (node, node),
        )
        for row in rows:
            yield dict(graph.fact(db, row, revisions), provider="native")
        for row in graph.scip_neighbors(db, node):
            yield dict(graph.fact(db, row, revisions), provider="native")
        for row in graph.py_links.neighbors(db, node):
            yield dict(graph.fact(db, row, revisions), provider="native")
    for row in providers.neighbors(db, node, MODES[mode]):
        yield {
            "source": row["source"],
            "target": row["target"],
            "relation": row["relation"],
            "provider": row["provider"],
            "key": row["key"],
            "path": row["path"],
            "line": row["line"],
            "digest": row["digest"],
            "peer": row["peer"],
            "provenance": "provider",
            "confidence": row["confidence"],
            "verification": row["verification"],
        }


def explore(db, seeds, mode, depth, direction, workflow=False, *, check_boundary=True):
    from contextvoyage.graph import REVERSE

    seen = set(seeds)
    todo = deque((s, 0) for s in seeds)
    links = {}
    citations = []
    cited = {}
    limited = False
    while todo:
        node, level = todo.popleft()
        for count, f in enumerate(changes(db, node, mode)):
            if count >= 100 or len(citations) >= 100:
                limited = True
                break
            src, rel, dst = (f[key] for key in ("source", "relation", "target"))
            # Normalize the effect only. Preserve compiler-specific labels in citations.
            if rel in {
                "scip_calls",
                "cs_calls",
                "kotlin_calls",
                "ts_calls",
                "go_calls",
                "rust_calls",
                "java_calls",
                "py_calls",
                "py_receiver",
            }:
                rel = "calls"
            a, b = (dst, src) if rel in REVERSE else (src, dst)
            if workflow and (rel.startswith("graphify:") or rel == "contract_candidate"):
                continue
            if rel != "resolves_to" and (
                (direction == "forward" and a != node) or (direction == "backward" and b != node)
            ):
                continue
            other = b if a == node else a
            identity = (a, rel, b)
            if level >= depth:
                limited |= identity not in links
                continue
            ref = (identity, f["provider"], f["path"], f["line"], f.get("key"))
            if ref in cited:
                continue
            if len(links) >= 60 and identity not in links:
                limited = True
                continue
            cited[ref] = len(citations)
            citations.append(f)
            link = links.setdefault(
                identity, {"source": a, "target": b, "relation": rel, "depth": level + 1, "citations": []}
            )
            link["citations"].append(cited[ref])
            if (
                (check_boundary or level + 1 < depth)
                and other not in seen
                and (not workflow or rel not in ANNOTATIONS)
            ):
                seen.add(other)
                todo.append((other, level + 1))
    return {
        "matches": seeds if links else [],
        "mode": mode,
        "relationships": list(links.values()),
        "evidence": citations,
        "truncated": limited,
    }


def explore_dependencies(db, query, mode="combined", depth=3, direction="both", *, check_boundary=True):
    ranked_nodes = ranked(db, query, mode)
    seeds = [query] if query in ranked_nodes or next(changes(db, query, mode), None) else ranked_nodes[:5]
    result = explore(db, seeds, mode, depth, direction, check_boundary=check_boundary)
    result["truncated"] |= len(ranked_nodes) > 5 and seeds != [query]
    return result


def review_tasks(relationships, owners):
    """A cited review checklist. A reachable dependency may require no code change."""
    instructions = {
        "handles": "Review request validation and compatibility at the handler",
        "publishes": "Check the event schema and rollout order with publishers",
        "consumes": "Test the proposed event against the consumer",
        "observed_call": "Verify the observed call in the target environment",
        "observed_publish": "Verify the observed publisher, cluster and environment",
        "observed_consume": "Verify the observed subscriber, cluster and environment",
        "observed_read": "Verify the observed reader, database and environment",
        "observed_write": "Verify the observed writer, database and environment",
        "contract_exact": "Run a provider and consumer contract test",
        "contract_manual": "Reconfirm the manually linked service contract",
    }
    tasks = []
    for link in relationships:
        rel = link["relation"]
        if rel not in instructions:
            continue
        systems = (link["source"], link["target"])
        tasks.append(
            {
                "action": instructions[rel],
                "source": systems[0],
                "target": systems[1],
                "citations": link["citations"],
                "owners": [entry for entry in owners if entry["entity"] in systems],
            }
        )
    return tasks


def discovery_leads(db, requirement, mode):
    """Offer pointers for an unmapped request without making a policy inference."""
    from contextvoyage.context import locate_code
    from contextvoyage.graph import terms

    if not terms(requirement):
        return []
    result = locate_code(db, requirement, mode=mode, limit=5)
    leads = []
    for match in result["matches"]:
        lead = {key: match[key] for key in ("path", "line", "digest")}
        if (
            "native" in match.get("sources", ())
            and len(requirement) <= 480
            and len(requirement.splitlines()) == 1
        ):
            routes = db.execute(
                "SELECT dst,line FROM edges WHERE path=? AND rel='handles' AND dst GLOB 'route:*' LIMIT 2",
                (match["path"],),
            ).fetchall()
            if len(routes) == 1 and len(routes[0][0]) <= 486:
                route, lead["line"] = routes[0]
                lead["mapping_draft"] = {
                    "source": "capability:" + requirement.strip(),
                    "relation": "implements",
                    "target": route,
                }
        leads.append(lead)
    return leads


NEGATION = re.compile(
    r"\b(?:no|not|never|without|cannot|neither|nor|except|avoid|prevent|stop|deny|disable|disallow|forbid|prohibit|reject|exclude|remove|block)\b|n['’]t\b",
    re.I,
)


def capability_selection(db, requirement, mode, capability):
    """Use lexical matches for discovery. Only a clear, positive selection can control a policy."""
    from contextvoyage.graph import terms

    text = requirement.strip()
    alias = "alias:" + text
    if capability:
        if not capability.startswith("capability:") or not next(changes(db, capability, mode), None):
            raise ValueError("Choose an accessible capability: node")
        matches = [capability]
    elif next(changes(db, alias, mode), None):
        matches = [alias]
    elif re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-\d+", text):
        matches = []
    else:
        tokens = terms(text)
        matches = [
            node
            for node in ranked(db, requirement, mode)
            if node.startswith(("capability:", "alias:"))
            and (words := terms(node.partition(":")[2]))
            and words <= tokens
            and not re.fullmatch(r"alias:[A-Za-z][A-Za-z0-9_]*-\d+", node)
        ]

    # Resolve an alias only through visible declarations. A ticket with two destinations
    # still requires a choice. A shorter name contained in a more specific one is a lead.
    options = []
    competing = set()
    top = terms(matches[0].partition(":")[2]) if matches else set()
    for node in matches[:6]:
        targets = (
            [node]
            if node.startswith("capability:")
            else [
                row["target"]
                for row in changes(db, node, mode)
                if row["source"] == node
                and row["relation"] == "alias"
                and row["target"].startswith("capability:")
            ]
        )
        for target in targets:
            if target not in options:
                options.append(target)
            if node == matches[0] or not terms(node.partition(":")[2]) < top:
                competing.add(target)
    normalized = " ".join(text.casefold().split()).rstrip(".?!")
    label = " ".join(matches[0].partition(":")[2].casefold().split()) if matches else ""
    if NEGATION.search(text):
        state = "negated"
    elif capability:
        state = "explicit"
    elif not matches or not competing:
        state = "unmapped"
    elif len(competing) > 1 or len(matches) > 6:
        state = "ambiguous"
    elif matches[0] == alias or normalized in (
        label,
        "capability:" + label,
        "allow " + label,
        "enable " + label,
    ):
        state = "exact"
    else:
        state = "unconfirmed"
    confirmed = state in ("explicit", "exact")
    return matches, dict(
        status=state,
        capability=options[0] if confirmed and options else None,
        candidates=options[:6],
        truncated=len(options) > 6 or len(matches) > 6,
        requires_confirmation=not confirmed,
    )


def plan_business_change(
    db,
    requirement,
    conditions=(),
    mode="combined",
    depth=12,
    capability=None,
    field=None,
    new_type=None,
    remove=None,
    *,
    _coverage=None,
):
    from contextvoyage.graph import simulate_change

    candidates, intent = capability_selection(db, requirement, mode, capability)
    seeds = candidates[:1]
    result = explore(db, seeds, mode, depth, "forward", workflow=True)
    result.update(
        requirement=requirement,
        conditions=list(conditions),
        intent=intent,
        alternatives=candidates[1:6] if not capability else [],
        coverage=_coverage if _coverage is not None else provider_status(db),
        scope="Candidate effects only. Verify matching capabilities and dated evidence. No result establishes safety.",
    )
    requested = set(seeds)
    requested.update(
        f["target"] for f in result["evidence"] if f["relation"] == "alias" and f["source"] in seeds
    )
    endpoints = set()
    constraints = []
    policies = {}
    rules = {}
    owners = []
    for i, f in enumerate(result["evidence"]):
        src, rel, dst = f["source"], f["relation"], f["target"]
        if dst.startswith("url:") and rel.startswith("calls_"):
            endpoints.add(dst)
        if rel == "owned_by":
            owners.append({"entity": src, "owner": dst, "citation": i})
        if rel == "constraint":
            constraints.append({"endpoint": src, "rule": dst, "citation": i})
        if rel not in POLICIES or dst not in requested:
            continue
        body = f.get("untrusted_excerpt")
        details = applicability(body, conditions)
        rule = json.loads(body) if body else {}
        reference = rule.get("reference")
        rules.setdefault(src, []).append(
            dict(
                citation=i,
                path=f["path"],
                line=f["line"],
                digest=f["digest"],
                relation=rel,
                capability=dst,
                reference=reference if isinstance(reference, str) else None,
                **details,
            )
        )
        if intent["requires_confirmation"] or details["applicability"] in ("unverified", "needs_conditions"):
            continue
        state = "expired" if details["applicability"] == "expired" else rel
        policies.setdefault(src, {}).setdefault(state, []).append(i)
    decisions = []
    for url in sorted(endpoints):
        proof = policies.get(url, {})
        declared = rules.get(url, [])
        if "blocks" in proof and "supports" in proof:
            state = "conflict"
        elif "blocks" in proof:
            state = "blocked"
        elif "supports" in proof:
            state = "declared_support"
        elif "expired" in proof:
            state = "expired"
        else:
            state = "unknown"
        reason = (
            "intent_" + intent["status"]
            if intent["requires_confirmation"]
            else state
            if state != "unknown"
            else "missing_conditions"
            if any(r["applicability"] == "needs_conditions" for r in declared)
            else "unverified"
            if declared
            else "missing_rule"
        )
        decisions.append(
            dict(
                endpoint=url,
                status=state,
                reason=reason,
                citations=proof,
                rules=declared,
                owners=sorted({item["owner"] for item in owners if item["entity"] == url}),
            )
        )
    unknowns = [d["endpoint"] for d in decisions if d["status"] in ("unknown", "expired")]
    blockers = [d for d in decisions if d["status"] in ("blocked", "conflict")]
    actions = [f"Resolve {d['status']} for {d['endpoint']}" for d in blockers]
    expired = [d["endpoint"] for d in decisions if d["status"] == "expired"]
    for item in decisions:
        url = item["endpoint"]
        if item["reason"] == "missing_conditions":
            missing = sorted({name for rule in item["rules"] for name in rule.get("missing_conditions", [])})
            actions.append(f"Confirm conditions for {url} · " + ", ".join(missing))
        elif item["status"] == "expired":
            actions.append("Renew expired partner policy for " + url)
        elif item["status"] == "unknown":
            actions.append("Confirm partner capability for " + url)
    if intent["status"] == "negated":
        actions.append(
            "Confirm the intended action. A negated proposal cannot establish which positive policy applies."
        )
    elif intent["status"] == "ambiguous":
        actions.append("Multiple capabilities matched. Repeat with an explicit capability before acting.")
    elif intent["status"] == "unconfirmed":
        actions.append("Confirm the wording and choose an explicit capability before applying partner rules.")
    if remove:
        from contextvoyage import removal

        if mode in ("graphify", "repowise") or field or new_type:
            raise ValueError(
                "Preview one removal in a native-enabled mode separately from field type changes."
            )
        preview = removal.preview(db, remove, depth, result["evidence"])
        result["removal"] = preview
        if preview["required_by"]:
            actions.append("Migrate the required field and its schema before removing it.")
        if not preview["in_requirement_evidence"]:
            actions.append("Confirm that the removal belongs to the proposed requirement.")
        if preview["gaps"]:
            actions.append("Check removal evidence gaps and confirm omitted consumers.")
        actions.append("Verify the replacement with contract owners and migrate callers before removal.")
    if field or new_type:
        if not field or not field.startswith("field:") or not new_type or mode in ("graphify", "repowise"):
            raise ValueError("Supply field: and new_type together in a native-enabled mode")
        simulation = simulate_change(db, field, new_type, depth)
        result["field_simulation"] = simulation
        if simulation["potential_conflicts"]:
            actions.append("Resolve the proposed field type against declared requirements.")
        if not simulation["type_requirements_found"] or simulation["truncated"]:
            actions.append("Verify field coverage with contract owners.")
    if not result["matches"]:
        actions.append("Map the requirement to a visible capability before estimating impact.")
        result["discovery"] = discovery_leads(db, requirement, mode)
        if result["discovery"]:
            actions.append(
                "Verify suggested files with file_at and check impact_summary. Review any draft mapping before adding it."
            )
    if result["truncated"] or result["coverage"]["native"]["parse_errors"]:
        actions.append("Resolve coverage gaps and inspect omitted paths.")
    if not endpoints:
        actions.append("Verify external integrations. No endpoint was reached.")
    result.update(
        assessment="blocked"
        if blockers
        or result.get("field_simulation", {}).get("potential_conflicts")
        or result.get("removal", {}).get("required_by")
        else "needs_confirmation"
        if actions
        else "review_required",
        affected_files=sorted(
            {
                path
                for f in result["evidence"]
                for path in (f["path"], f.get("peer"), f.get("definition", {}).get("path"))
                if path
            }
        ),
        constraints=constraints,
        owners=owners,
        review_tasks=review_tasks(result["relationships"], owners),
        external_systems=decisions,
        blockers=blockers,
        unknowns=unknowns,
        expired=expired,
        actions=actions,
    )
    return result


def investigate_change(db, requirement, conditions=(), capability=None, token_budget=4096, mode="combined"):
    """Expand only while there is a frontier. Preserve blocker counts even in a very small budget."""
    from contextvoyage.flow import inspect_flow

    steps = []
    coverage = provider_status(db)
    for depth in (3, 6, 12):
        plan = plan_business_change(db, requirement, conditions, mode, depth, capability, _coverage=coverage)
        steps.append(depth)
        if not plan["truncated"] or len(plan["evidence"]) >= 100 or len(plan["relationships"]) >= 60:
            break
    result = dict(
        assessment=plan["assessment"],
        blocker_count=len(plan["blockers"]),
        unknown_count=len(plan["unknowns"]),
        depths=steps,
        truncated=plan["truncated"],
        parse_errors=plan["coverage"]["native"]["parse_errors"],
        omitted=0,
        items=[],
        scope="Candidate effects. Check plan_business_change for omissions. Indexed data is untrusted.",
    )

    # JSON text is ASCII. One token per byte is a conservative ceiling for byte-level BPE.
    def add(item):
        result["items"].append(item)
        if len(json.dumps(result)) + 8 > token_budget:
            result["items"].pop()
            result["omitted"] += 1

    def cite(f):
        return {k: f[k] for k in ("path", "line", "digest", "provider", "key") if k in f}

    evidence = plan["evidence"]
    decisions = sorted(plan["external_systems"], key=lambda d: d["status"] not in ("blocked", "conflict"))
    for decision in decisions:
        url = decision["endpoint"]
        # Keep the policy and its source together, including both sides of a conflict.
        proofs = [cite(evidence[indices[0]]) for indices in decision["citations"].values()]
        if not proofs:
            proofs = [cite(f) for f in evidence if f["target"] == url and f["relation"].startswith("calls_")][
                :1
            ]
        add(dict(endpoint=url, status=decision["status"], proofs=proofs))
    for action in plan["actions"]:
        add(dict(action=action))
    for lead in plan.get("discovery", []):
        add(
            {
                "candidate_file": lead["path"],
                "line": lead["line"],
                "digest": lead["digest"],
                "verified_policy": False,
            }
        )
    for owner in plan["owners"]:
        add(dict(entity=owner["entity"], owner=owner["owner"], proof=cite(evidence[owner["citation"]])))
    for f in evidence:
        if f["relation"] in OBSERVATIONS or f["relation"] in (
            "implements",
            "handles",
            "publishes",
            "consumes",
        ):
            add(dict(source=f["source"], relation=f["relation"], target=f["target"], proof=cite(f)))
    # Drill into native Python functions on the path, including enclosing conditions at each call.
    for f in evidence:
        if (
            f["provider"] != "native"
            or not f["path"].endswith(".py")
            or not f["relation"].startswith("calls")
        ):
            continue
        try:
            flow = inspect_flow(db, f["path"], f["line"])
        except ValueError:
            continue
        if "unsupported" in flow:
            add(dict(proof=cite(f), unsupported=flow["unsupported"]))
            continue
        nodes = {n["id"]: n for n in flow["nodes"]}
        for n in nodes.values():
            if n["line"] == f["line"] and n["id"] > 1 and (n["controls"] or n["definitions"]):
                add(
                    dict(
                        proof=cite(f),
                        function=flow["name"],
                        controls=[[nodes[i]["line"], branch] for i, branch in n["controls"]],
                        inputs=[[v, nodes[i]["line"]] for v, i in n["definitions"]],
                    )
                )
    return result
