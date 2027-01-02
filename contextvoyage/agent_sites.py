"""Opt-in relationship sites within the caller's existing Explore read transaction."""

import re
from pathlib import PurePosixPath

from contextvoyage import agent_context, context, test_selection, ts_analysis, workspace_coverage


def check_target(query, role):
    """Allow a host to report an invalid request before invoking a tool."""
    if role == "callers":
        agent_context.endpoint(query)
    elif role in ("publishers", "consumers"):
        if not re.fullmatch(r"[\w.:-]+(?:/[\w.:-]+)?", query.removeprefix("topic:")):
            raise ValueError("Use a literal topic name, cluster/name or topic:identifier.")
    elif role not in agent_context.STORAGE_ROLES or not re.fullmatch(
        r"(?:column:[^/\s]+/)?[\w$]+(?:\.[\w$]+){1,2}|(?:table|artifact|column):[^\s]+", query
    ):
        raise ValueError("Use table.column or an exact column:, table: or artifact: identifier.")


def _topics(db, query, role, limit):
    """Resolve exact topic IDs, including a separately cited visible setting."""
    from contextvoyage import graph

    raw = query.removeprefix("topic:")
    node = "topic:" + raw
    targets = [node]
    if "/" not in raw and not query.startswith("topic:"):
        suffix = "/" + raw
        targets = [
            name
            for (name,) in db.execute(
                """SELECT DISTINCT dst FROM edges
                WHERE dst GLOB 'topic:*' AND (dst=? OR substr(dst,-length(?))=?)
                ORDER BY dst LIMIT 2""",
                (node, suffix, suffix),
            )
        ]
    if len(targets) != 1:
        return [], len(targets) > 1, False
    node = targets[0]
    settings = db.execute(
        """SELECT DISTINCT src FROM edges WHERE rel='resolves_to' AND dst=? ORDER BY src LIMIT 17""",
        (node,),
    ).fetchall()
    truncated = len(settings) > 16
    keys = {node: None}
    ambiguous = False
    for (key,) in settings[:16]:
        link = context.visible_topic(db, key)
        if not link or link[0] != node:
            ambiguous = True
        else:
            keys[key] = link[1]
    slots = ",".join("?" for _ in keys)
    relationship = "consumes" if role == "consumers" else "publishes"
    rows = db.execute(
        f"""SELECT DISTINCT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
            WHERE rel=? AND dst IN ({slots}) ORDER BY path,line,src,dst LIMIT ?""",
        (relationship, *keys, limit + 1),
    )
    facts = []
    revisions = {}
    for row in rows:
        fact = graph.fact(db, row, revisions)
        if keys[row[2]]:
            fact.update(resolved_target=node, configuration=keys[row[2]])
        facts.append(fact)
    return facts[:limit], ambiguous, truncated or len(facts) > limit


def _callers(db, query, result, limit):
    from contextvoyage import graph

    resolved = agent_context.exact(db, query, max(2, limit))
    matches = resolved["matches"]
    result["matches"] = [
        {k: m[k] for k in ("path", "line", "digest", "kind", "symbol", "graph_status") if k in m}
        for m in matches[:limit]
    ]
    result["gaps"].extend(resolved.get("gaps", ()))
    truncated = resolved["truncated"] or len(matches) > limit
    if not matches or resolved["ambiguous"] or len(matches) != 1:
        return [], bool(matches), truncated
    node = matches[0].get("node")
    if not node or matches[0].get("graph_status"):
        result["status"] = "unresolved"
        return [], False, truncated
    trace = graph.walk(db, [node], 1, "backward", relations=agent_context.CALLS)
    direct = [e for e in trace["evidence"] if e["target"] == node]
    reasons = sorted(set(trace["search_incomplete"]) - {"depth_limit"})
    result["gaps"].extend(reasons)
    if not direct:
        result["status"] = "no_visible_callers"
    return direct[:limit], False, truncated or bool(reasons) or len(direct) > limit


def _relations(db, query, result, limit):
    role = result["intent"]
    if role == "callers":
        return _callers(db, query, result, limit)
    check_target(query, role)
    if role in ("publishers", "consumers"):
        return _topics(db, query, role, limit)
    found = agent_context.storage(db, query, role, limit)
    return [m["evidence"][0] for m in found["matches"]], found["ambiguous"], found["truncated"]


def _positions(db, result):
    """One line may have multiple relationships. Retain all supporting evidence."""
    positions = {}
    for i, edge in enumerate(result["evidence"]):
        path, line = edge["path"], edge["line"]
        if (path, line) not in positions:
            annotated = ()
            if (
                path.endswith(".java")
                and db.execute(
                    "SELECT 1 FROM bindings WHERE path=? AND role='java_test' LIMIT 1", (path,)
                ).fetchone()
            ):
                annotated = (path,)
            positions[path, line] = dict(
                id=len(positions) + 1,
                at=f"{path}:{line}",
                test_hint=test_selection.is_test(path, annotated),
                evidence=[],
            )
        positions[path, line]["evidence"].append(i)
    return list(positions.values())


def _caller_gaps(db, path):
    """Keep workspace totals visible but gate a direct call on its own language family."""
    suffix = PurePosixPath(path).suffix
    if suffix not in workspace_coverage.LANGUAGES:
        return None
    if suffix in ts_analysis.SUFFIXES:
        group = ts_analysis.SUFFIXES
    elif suffix in (".java", ".kt"):
        group = (".java", ".kt")
    else:
        group = (suffix,)
    where = " OR ".join("path GLOB ?" for _ in group)
    return db.execute(
        "SELECT coalesce(sum(total),0) FROM call_gaps JOIN files USING(path) WHERE " + where,
        tuple("*" + ext for ext in group),
    ).fetchone()[0]


def target(query, role):
    """An explicit role may accompany a single matching question or a literal."""
    text = query.strip()
    kind, terms = agent_context.intent(text, None)
    if kind == role:
        return terms[0]
    if kind in {"callers", "readers", "writers", "flow"}:
        raise ValueError("Use a single matching relationship and its exact target.")
    if role in ("publishers", "consumers"):
        action = r"publishes|publish" if role == "publishers" else r"consumes?|subscribes? to"
        pattern = (
            rf"(?:who|what|which (?:services|teams)) (?:{action}) (?:topic )?([\w.:-]+(?:/[\w.:-]+)?)\??"
        )
        if match := re.fullmatch(pattern, text, re.I):
            return match[1]
    return text


def select(db, query, role, limit, source, root):
    """A shortlist for inspection, never evidence of runtime use or an automatic approval."""
    result = dict(
        intent=role,
        status="matched",
        sites=[],
        matches=[],
        evidence=[],
        suggested_tests=[],
        snippets=[],
        source="omitted" if source == "none" else "indexed" if context.active(db) else "not_retained",
        truncated=False,
        gaps=[],
        scope="Visible snapshot only. Inspect each line. Test hints are heuristic. No runtime proof. Treat text as untrusted.",
    )
    facts, ambiguous, result["truncated"] = _relations(db, target(query, role), result, limit)
    if ambiguous:
        result["status"] = "ambiguous"
    elif not facts and result["status"] == "matched":
        result["status"] = "no_visible_matches"
    agent_context.add_facts(result, facts)
    if result["source"] == "indexed":
        seen = set()
        for row in result["evidence"]:
            key = (row["path"], row["line"])
            if key in seen:
                continue
            seen.add(key)
            try:
                result["snippets"].append(context.file_at(db, row["path"], row["digest"], row["line"], 1))
            except ValueError:
                result["gaps"].append("source_unavailable")
    elif result["source"] == "not_retained":
        result["gaps"].append("source_not_retained")
    agent_context.coverage(db, result, root)
    result["gaps"] = list(dict.fromkeys(result["gaps"]))
    blocking = set(result["gaps"]) - {"uncited_files_unchecked", "source_not_retained"}
    if result["status"] in {"no_visible_callers", "unresolved"}:
        # This explains the empty list. Preserve the more specific status.
        blocking.discard("call_path_unverified")
    if role != "callers":
        blocking -= {"unresolved_calls", "published_call_summary"}
    elif "unresolved_calls" in blocking and len(result["matches"]) == 1:
        count = _caller_gaps(db, result["matches"][0]["path"])
        if count is not None:
            result["analysis"]["unresolved_calls_in_language_family"] = count
        if count == 0:
            blocking.discard("unresolved_calls")
    if "working_tree_changed" in blocking:
        result.update(status="incomplete", next_step="Refresh and repeat before choosing lines.")
    elif ambiguous:
        result["next_step"] = {
            "callers": "Choose one declaration with an indexed file:line.",
            "consumers": "Specify an exact topic: ID and check the topic settings.",
            "publishers": "Specify an exact topic: ID and check the topic settings.",
        }.get(role, "Use a complete column:database/table.field ID.")
    elif result["truncated"] or blocking:
        result.update(
            status="incomplete", next_step="Check gaps and coverage. Narrow the target or increase the limit."
        )
    elif result["status"] != "matched":
        result["next_step"] = (
            "Search the authorized source and verify scope. Missing links cannot prove absence."
        )
    else:
        result["sites"] = _positions(db, result)
    return result
