"""A bounded coding answer assembled from one visible index snapshot."""

import json
import re
from itertools import chain

from contextvoyage import change_evidence, context, locations, retrieval, test_selection, ts_analysis
from contextvoyage.impact import stale_repositories, uncertain_repositories
from contextvoyage.relations import FILES_IN, FILES_OUT, TABLE_READS, TABLE_WRITES, path_bindings

# Do not turn an import, type reference or data-flow fact into a function call.
CALLS = frozenset(
    {
        "calls",
        "py_calls",
        "py_receiver",
        "ts_calls",
        "java_calls",
        "go_calls",
        "rust_calls",
        "cs_calls",
        "kotlin_calls",
    }
)
FLOW = CALLS | {
    "publishes",
    "consumes",
    "resolves_to",
    "http_client",
    "http_handler",
    "spring_handler",
    "feign_calls",
    "webclient_calls",
    "go_http_handler",
    "grpc_calls",
    "grpc_handler",
    "grpc_go_handler",
}
NAME = r"[\w$]+(?:[.#][\w$]+)?(?:\(\))?"
TERM = rf"((?:symbol:)?{NAME}|[\w.$/\\-]+\.\w+:\d+)"
CALLER = re.compile(
    rf"(?:(?:who|what) (?:calls|invokes)|which (?:functions|methods) (?:call|invoke)|"
    rf"(?:(?:show|find) )?callers (?:of|for))\s+{TERM}[?.!]?",
    re.I,
)
CALLED_FROM = re.compile(rf"where is\s+{TERM}\s+called(?: from)?[?.!]?", re.I)
TRACES = (
    re.compile(rf"how does\s+{TERM}\s+(?:reach|call|invoke)\s+{TERM}[?.!]?", re.I),
    re.compile(rf"(?:trace|path|flow)(?: from)?\s+{TERM}\s+to\s+{TERM}[?.!]?", re.I),
    re.compile(rf"{TERM}\s*(?:->|→)\s*{TERM}[?.!]?"),
)
STORAGE = re.compile(
    r"(?:who|what|which (?:jobs|services)) (reads?|writes?)(?: (?:from|to))? "
    r"((?:artifact:|table:|column:|(?:s3|gs|file)://)[^\s?]+|[\w$]+(?:\.[\w$]+){1,2})[?]?",
    re.I,
)
STORAGE_ROLES = {
    "readers": FILES_IN
    | TABLE_READS
    | {"reads_column", "filters_column", "joins_column", "schema_read", "schema_filter", "schema_join"},
    "writers": FILES_OUT | TABLE_WRITES | {"writes_column"},
}


def intent(query, to):
    """Treat only complete single-purpose questions as exact navigation requests."""
    text = query.strip().replace(chr(96), "")
    if to:
        return "flow", [text, to.strip()]
    for pattern in TRACES:
        if match := pattern.fullmatch(text):
            return "flow", list(match.groups())
    if match := CALLER.fullmatch(text) or CALLED_FROM.fullmatch(text):
        return "callers", [match[1]]
    if match := STORAGE.fullmatch(text):
        target = match[2]
        if "://" in target and not target.startswith("artifact:"):
            target = "artifact:" + target
        return ("readers" if match[1].lower().startswith("read") else "writers"), [target]
    if text.startswith(("artifact:", "column:", "table:")):
        return "storage", [text]
    return "lookup", [query.strip()]


def storage(db, term, kind, limit):
    """Use exact contract identities, never words from a URI or a similarly named table."""
    from contextvoyage import graph

    targets = [term]
    if ":" not in term:
        # Surface collisions across databases. Require an exact ID to disambiguate.
        suffix = "/" + term
        targets = [
            node
            for (node,) in db.execute(
                """SELECT DISTINCT dst FROM edges WHERE dst GLOB 'column:*' AND
               (dst=? OR substr(dst,-length(?))=?) ORDER BY dst LIMIT 6""",
                ("column:" + term, suffix, suffix),
            )
        ]
    rows = []
    roles = sorted(STORAGE_ROLES.get(kind, ()))
    predicate = " AND rel IN (" + ",".join("?" for _ in roles) + ")" if roles else ""
    revisions = {}
    for target in targets[:5]:
        for record in db.execute(
            f"""SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
                WHERE dst=? {predicate} ORDER BY path,line,src,rel LIMIT ?""",
            (target, *roles, limit + 1),
        ):
            src, rel, dst, path, line, digest = record
            rows.append(
                dict(
                    path=path,
                    line=line,
                    digest=digest,
                    kind=term.partition(":")[0] if ":" in term else "column",
                    symbol=target,
                    evidence=[graph.fact(db, record, revisions)],
                )
            )
    return dict(
        matches=rows[:limit], truncated=len(rows) > limit or len(targets) > 5, ambiguous=len(targets) > 1
    )


def endpoint(term):
    """Validate a caller target without opening an index."""
    if not locations.parse(term):
        name = term.removeprefix("symbol:")
        if not re.fullmatch(NAME, name):
            raise ValueError("Use a symbol, Class#method or indexed file:line for each endpoint.")
        term = "symbol:" + name
    return term


def exact(db, term, limit):
    term = endpoint(term)
    anchors = locations.direct(db, term, 25)
    rows = locations.functions(db, term, dict(anchors, mode="native"), limit)
    rows["ambiguous"] = (
        anchors.get("ambiguous")
        or len(anchors["matches"]) > 1
        or len(rows["matches"]) > 1
        or rows["truncated"]
        or any(h.get("kind") == "class" for h in anchors["matches"])
    )
    for row in rows["matches"]:
        retrieval.attach_symbol(db, row)
    return rows


def lookup(db, query, limit):
    # A clipped neighborhood is not evidence for a duplicate symbol. Ask for a
    # second candidate even when only one will be returned to the client.
    with context.SearchSession(db, excerpts=True) as session:
        result = retrieval.retrieve(db, query, "native", 12, "coding", session=session)
    if result["matches"]:
        return result
    # A file, contract, schema or source line need not belong to a method.
    anchors = context.locate_files(
        db, retrieval.topic_query(query), "native", limit, "all", "auto", intent=True
    )
    for hit in anchors["matches"]:
        for edge in hit.get("evidence", ()):
            edge.update(path=hit["path"], digest=hit["digest"])
    return anchors


def add_facts(result, facts):
    existing = {(f["source"], f["relation"], f["target"], f["path"], f["line"]) for f in result["evidence"]}
    for fact in facts:
        key = (fact["source"], fact["relation"], fact["target"], fact["path"], fact["line"])
        if key in existing:
            continue
        if len(existing) == 16:
            result["truncated"] = True
            break
        existing.add(key)
        result["evidence"].append(
            {
                k: fact[k]
                for k in (
                    "source",
                    "relation",
                    "target",
                    "path",
                    "line",
                    "digest",
                    "provenance",
                    "conditional",
                    "resolved_target",
                    "configuration",
                    "definition",
                    "commit",
                )
                if k in fact
            }
        )


def navigate(db, result, endpoints):
    from contextvoyage import graph

    if any(not rows for rows in endpoints):
        result["status"] = "no_visible_matches"
        return
    if result["status"] == "ambiguous" or any(
        len(rows) != 1 or rows[0].get("graph_status") in ("overload_candidates", "ambiguous")
        for rows in endpoints
    ):
        result["status"] = "ambiguous"
        return
    start, end = (rows[0].get("node") for rows in endpoints)
    if not start or not end:
        result["status"] = "unresolved"
        return
    trail = graph.walk(db, [start], 6, "forward", end, relations=FLOW)
    result["status"] = trail["status"]
    result["truncated"] |= trail["truncated"]
    result["gaps"].extend(trail["search_incomplete"])
    add_facts(result, trail["evidence"])


def neighborhood(db, result, hits):
    from contextvoyage import graph

    callers = result["intent"] == "callers"
    nodes = [h["node"] for h in hits if h.get("node") and not h.get("graph_status")]
    if not callers:
        add_facts(result, chain.from_iterable(h.get("evidence", ()) for h in hits))
    if not nodes:
        if callers and hits and result["status"] != "ambiguous":
            result["status"] = "unresolved"
        return
    # Two call hops also cover tests of a public wrapper around a private helper.
    trace = graph.walk(db, nodes, 2, "backward", relations=CALLS)
    direct = [e for e in trace["evidence"] if e["target"] in nodes]
    if callers and not direct and result["status"] != "ambiguous":
        result["status"] = "no_visible_callers"
    add_facts(result, direct)
    if trace["truncated"] and set(trace["search_incomplete"]) - {"depth_limit"}:
        result["truncated"] = True
        result["gaps"].append("caller_limit")
    for edge in trace["evidence"]:
        path = edge["path"]
        if test_selection.is_test(path) and not any(t["path"] == path for t in result["suggested_tests"]):
            if len(result["suggested_tests"]) == 4:
                result["truncated"] = True
                break
            result["suggested_tests"].append(
                {
                    "path": path,
                    "line": edge["line"],
                    "digest": edge["digest"],
                    "call_hops": 1 if edge["target"] in nodes else 2,
                }
            )


def citations(result):
    return chain(result["matches"], result["evidence"], result["suggested_tests"])


def cited_paths(result):
    for item in citations(result):
        yield item["path"]
        if item.get("definition"):
            yield item["definition"]["path"]
        for site in item.get("configuration", ()):
            yield site["path"]
    for owner in result.get("ownership", ()):
        for site in owner["citations"]:
            yield site["path"]


def ownership(db, result):
    """Use the same visible rules as impact review. An absent rule names no reviewer."""
    from contextvoyage.services import Catalog

    paths = list(dict.fromkeys(item["path"] for item in citations(result)))
    if not paths or not (
        db.execute(
            f"""SELECT 1 FROM {path_bindings(db)} WHERE role GLOB 'svc_*'
               AND role IN ('svc_declared','svc_defaults','svc_codeowner','svc_catalog') LIMIT 1"""
        ).fetchone()
        or db.execute("SELECT 1 FROM sqlite_temp_master WHERE name='org_owners'").fetchone()
    ):
        return
    catalog = Catalog(db)
    for path in paths:
        sites = []
        owners, origin = catalog.owners(path, sites)
        if not owners:
            continue
        if len(result.get("ownership", ())) == 8:
            result["truncated"] = True
            break
        sources = []
        if len(sites) > 4 or len(owners) > 4:
            result["truncated"] = True
        for source, line in sites[:4]:
            row = db.execute("SELECT digest FROM files WHERE path=?", (source,)).fetchone()
            if row:
                sources.append(dict(path=source, line=line, digest=row[0]))
        result.setdefault("ownership", []).append(
            dict(path=path, owners=owners[:4], origin=origin, citations=sources)
        )


def snippets(db, result):
    covered = set()
    for hit in citations(result):
        path = hit["path"]
        line = hit.get("focus_line") or hit.get("decision_line") or hit.get("matched_line") or hit["line"]
        if (path, line) in covered:
            continue
        if len(result["snippets"]) >= 8:
            result["truncated"] = True
            break
        start = max(hit["line"], line - 3) if "end" in hit else max(1, line - 1)
        count = min(12, hit["end"] - start + 1) if "end" in hit else 4
        if "focus_range" in hit:
            first, last = hit["focus_range"]
            # When the answer ends at the method's exit, use spare lines for
            # the setup that led to that decision. Never clip the selected exit.
            lead = last - 23 if hit["end"] - last <= 2 else first - 4
            start = max(hit["line"], lead, last - 23)
            count = min(24, max(12, last - start + 3), hit["end"] - start + 1)
        elif "end" in hit and hit["end"] - hit["line"] < 16:
            start = hit["line"]
            count = hit["end"] - start + 1
        try:
            page = context.file_at(db, path, hit["digest"], start, count)
        except ValueError:
            if "source_unavailable" not in result["gaps"]:
                result["gaps"].append("source_unavailable")
            continue
        if hit.get("end", 0) >= start + count or start > hit["line"]:
            page["clipped"] = True
        result["snippets"].append(page)
        covered.update((path, start + i) for i in range(len(page["untrusted_lines"])))


def coverage(db, result, root):
    from contextvoyage.graph import skipped_inputs

    metadata = dict(
        db.execute(
            """SELECT key,value FROM metadata WHERE key IN
           ('mode','compilers','hub_pending','hub_rejected','shards')"""
        )
    )
    files, errors = db.execute("SELECT count(*),count(error) FROM files").fetchone()
    checks = dict(files=files, parse_errors=errors, working_tree="unchecked")
    gaps = result["gaps"]
    if not files:
        gaps.append("no_visible_files")
    unresolved = db.execute("SELECT sum(total) FROM call_gaps JOIN files USING(path)").fetchone()[0]
    if unresolved:
        checks["unresolved_calls"] = unresolved
        gaps.append("unresolved_calls")
    if errors:
        gaps.append("parse_errors")
        missing = db.execute("SELECT count(*) FROM files WHERE error LIKE '%: missing parser %'").fetchone()[
            0
        ]
        if missing:
            checks["missing_parser_files"] = missing
            checks["parser_setup"] = "Install the languages extra in the indexer's environment and refresh."
            gaps.append("missing_parsers")
    restricted = change_evidence.restricted(db)
    if result["intent"] in ("callers", "flow"):
        paths = [hit["path"] for hit in result["matches"]]
        unlinked = result["status"] in ("unresolved", "no_visible_callers", "no_path")
        if any(p.endswith(".kt") for p in paths):
            if ".kt" in json.loads(metadata.get("compilers", "[]")):
                checks["kotlin"] = "jvm_direct_subset"
            else:
                checks["kotlin"] = "syntax_only"
                gaps.append("kotlin_typed_calls_unavailable")
        if any(p.endswith(".cs") for p in paths):
            checks["csharp"] = "inferred_subset"
            if unlinked:
                gaps.append("csharp_receiver_unverified")
        if unlinked:
            gaps.append("call_path_unverified")
    if metadata.get("mode") == "hub":
        checks["call_graph"] = "published_summary"
        gaps.append("published_call_summary")
    elif not restricted:
        checks["compilers"] = json.loads(metadata.get("compilers", "[]"))
        needed = set()
        for hit in result["matches"]:
            if hit.get("graph_status") != "unresolved":
                continue
            for suffixes, compiler, option in (
                (ts_analysis.SUFFIXES, ".ts", "--typescript"),
                (".go", ".go", "--go"),
                (".kt", ".kt", "--kotlin"),
                (".java", ".java", "--java-modules" if root is not None else "--java"),
            ):
                if hit["path"].endswith(suffixes) and compiler not in checks["compilers"]:
                    needed.add(option)
        if needed:
            checks["missing_compiler_options"] = sorted(needed)
            gaps.append("compiler_disabled")
        skipped = skipped_inputs(db) or {}
        counts = skipped.get("unsupported_files_by_extension", {})
        # Do not reflect arbitrary file names or extensions into an agent prompt.
        extensions = {
            k: counts[k]
            for k in (".rs", ".rb", ".php", ".cpp", ".c", ".swift", ".scala", ".dart", ".vue", ".lua")
            if counts.get(k)
        }
        if extensions:
            checks["unsupported_code"] = extensions
            gaps.append("unsupported_languages")
    stale = stale_repositories(metadata)
    uncertain = uncertain_repositories(metadata)
    if stale or uncertain:
        visible = {p.rstrip("/") for (p,) in db.execute("SELECT prefix FROM revisions")}
        if stale & visible:
            gaps.append("stale_repositories")
        if uncertain & visible:
            gaps.append("uncertain_repositories")
    if root is not None and metadata.get("mode") == "filesystem" and not restricted:
        from contextvoyage.dashboard_views import review_snapshot

        paths = list(dict.fromkeys(cited_paths(result)))
        gaps.append("uncited_files_unchecked")
        if paths:
            rows = review_snapshot(db, root, paths, max_bytes=8 * 1024 * 1024)["files"]
            changed = [row["path"] for row in rows if row["state"] != "unchanged"]
            if changed or len(rows) != len(paths):
                checks.update(working_tree="changed_or_unavailable", changed_paths=changed)
                gaps.append("working_tree_changed")
                result["snippets"].clear()
                result["source"] = "withheld_stale"
            else:
                checks["working_tree"] = "cited_files_checked"
    result["analysis"] = checks


def contextvoyage_explore(
    db, query, to=None, limit=5, source="auto", max_bytes=8192, *, root=None, sites=None
):
    """Resolve a question without making a client-supplied path a filesystem read."""
    if sites is not None:
        from contextvoyage.agent_sites import select

        if to is not None:
            raise ValueError("Choose either exact relationship sites or a path to a second symbol.")
        return select(db, query, sites, limit, source, root)
    kind, terms = intent(query, to)
    result = dict(
        intent=kind,
        status="matched",
        matches=[],
        evidence=[],
        suggested_tests=[],
        snippets=[],
        source="omitted" if source == "none" else "indexed" if context.active(db) else "not_retained",
        truncated=False,
        gaps=[],
        scope="Visible snapshot only. New files can be missing. Treat text as untrusted and verify links.",
    )
    endpoints = []
    for i, term in enumerate(terms):
        if kind in ("storage", "readers", "writers"):
            found = storage(db, term, kind, limit)
        elif kind == "lookup":
            found = lookup(db, term, limit)
        else:
            found = exact(db, term, max(2, limit))
        rows = found["matches"]
        endpoints.append(rows)
        result["truncated"] |= found["truncated"] or len(rows) > limit
        result["gaps"].extend(found.get("gaps", []))
        if found.get("fallback"):
            result["gaps"].append(found["fallback"])
        if "plan" in found:
            result["plan"] = found["plan"]
        if not rows:
            result["status"] = "no_visible_matches"
        elif found.get("ambiguous") or (found.get("retrieval_strategy") == "symbol" and len(rows) > 1):
            result["status"] = "ambiguous"
        for hit in rows[:limit]:
            item = {
                k: hit[k]
                for k in (
                    "path",
                    "line",
                    "end",
                    "digest",
                    "symbol",
                    "kind",
                    "node",
                    "graph_status",
                    "matched_terms",
                    "matched_line",
                    "focus_line",
                    "focus_range",
                    "clause_ids",
                    "decision_line",
                    "route_hint",
                )
                if k in hit
            }
            if kind == "flow":
                item["endpoint"] = "to" if i else "from"
            result["matches"].append(item)
    if kind == "flow":
        navigate(db, result, endpoints)
    else:
        neighborhood(db, result, endpoints[0][:limit])
    if result["source"] == "indexed":
        snippets(db, result)
    if result["source"] == "not_retained":
        result["gaps"].append("source_not_retained")
    ownership(db, result)
    coverage(db, result, root)
    result["gaps"] = list(dict.fromkeys(result["gaps"]))
    if "working_tree_changed" in result["gaps"]:
        result["next_step"] = "Refresh the workspace and repeat this question before editing."
    elif "kotlin_typed_calls_unavailable" in result["gaps"]:
        result["next_step"] = (
            "For trusted self-contained JVM sources enable --kotlin. Otherwise verify the receiver in the IDE."
        )
    elif "csharp_receiver_unverified" in result["gaps"]:
        result["next_step"] = "Check C# receiver types, overloads and project references in the IDE."
    elif result["status"] == "ambiguous" and kind in STORAGE_ROLES:
        result["next_step"] = "Repeat with an exact column:database/table.field identifier."
    elif result["status"] == "ambiguous":
        result["next_step"] = "Use an exact indexed path and line for each ambiguous symbol."
    elif result["status"] in (
        "unresolved",
        "no_visible_callers",
        "no_path",
        "no_visible_matches",
        "incomplete",
    ):
        result["next_step"] = (
            "Hub publications can omit internal calls. Check an authorized full index at the same revision."
            if "published_call_summary" in result["gaps"]
            else "Check visible paths, parser and compiler coverage. Missing links do not establish safety."
        )
    return result


def fit(result, budget):
    """Preserve the directed path as a unit. Never label a partial chain as found."""

    def fits():
        if "plan" in result:
            plan = result["plan"]
            shown = {i for h in result["matches"] for i in h.get("clause_ids", ())}
            plan["omitted"] = sorted(set(range(1, plan["clauses"] + 1)) - shown - set(plan["unmatched"]))
        return len(json.dumps(result)) <= budget

    if fits():
        return
    result.update(truncated=True, budget_limited=True)
    if "sites" in result:
        # References to evidence positions are valid only in a complete answer.
        result.update(sites=[], status="incomplete", next_step="Increase max_bytes and recheck the scope.")
    info = result["snapshot_info"]
    info["limitations"].append("budget_limited")
    if info["revisions"] and len(json.dumps(info["revisions"])) > budget // 4:
        info.update(revisions={}, revisions_truncated=True)
    # Large path lists must not crowd the answer out of the budget.
    if not fits():
        result["analysis"].pop("changed_paths", None)
    flow = result["intent"] == "flow"
    # Keep the first declaration, a real call site and a test ahead of the
    # long tail of weaker neighbors. Each snippet carries its own citation.
    for key, keep in (
        ("ownership", 2),
        ("snippets", 2),
        ("suggested_tests", 1),
        ("ownership", 0),
        ("evidence", 4),
        ("matches", 2),
        ("snippets", 1),
        ("evidence", 1),
        ("suggested_tests", 0),
        ("snippets", 0),
        ("evidence", 0),
        ("matches", 0),
    ):
        if flow and key == "evidence" and keep:
            continue
        while len(result.get(key, ())) > keep:
            if fits():
                return
            if flow and key == "evidence":
                result[key].clear()
                result["status"] = "incomplete"
            else:
                result[key].pop()
                if not result[key] and (
                    (key == "evidence" and result["intent"] == "callers" and result["status"] == "matched")
                    or (key == "matches" and result["status"] == "matched")
                ):
                    result["status"] = "incomplete"
    if not fits():
        result["analysis"].pop("unsupported_code", None)
        result.pop("plan", None)
        result.pop("next_step", None)
    if not fits():
        # Explicit fallback even for future metadata fields larger than the
        # minimum budget. Retain freshness and the generation for a retry.
        result.update(
            status="incomplete",
            gaps=["budget_limited"],
            analysis={"working_tree": info["working_tree"]},
            snapshot_info={k: info[k] for k in ("generation", "indexed_at", "working_tree", "coverage")},
        )
