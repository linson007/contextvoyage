"""Rank visible method declarations and return a small, cited neighborhood."""

import json
import re
from itertools import chain

from depvoyage import context, locations, py_links, test_selection


def concepts(text):
    """Keep literal terms alongside common inflections, including retries -> retry."""
    words = dict.fromkeys(locations.keywords(text))
    for word in list(words):
        if len(word) > 4 and word.endswith(("ies", "ied")):
            words[word[:-3] + "y"] = None
        elif len(word) > 5 and word.endswith("ing"):
            words[word[:-3]] = None
    return list(words)[:24]


def region_header(lines, start, end, kind, name):
    """Include split identifiers and short declaration context on continuation chunks."""
    words = " ".join(concepts(name))
    if kind == "class":
        return 0, name[:64] + " " + words[:64]
    declaration = " ".join(
        line.strip()[:120] for line in lines[start - 1 : min(start + 3, end)] if line.strip()
    )
    # Keep nearby documentation with its method even when it starts a separate chunk.
    comments = []
    for line in reversed(lines[max(0, start - 4) : start - 1]):
        if not line.lstrip().startswith(("//", "/*", "*", "#")):
            break
        comments.append(line.strip()[:100])
    return 1, f"{name[:64]} {words[:80]} {declaration[:160]} {' '.join(reversed(comments))[:100]}"


def neighbors(db, hit, words):
    from depvoyage import graph

    path, start, end = hit["path"], hit["line"], hit["end"]
    nodes = context.symbol_nodes(db, path, start, end, hit["symbol"])
    if not nodes and path.endswith(".java"):
        # Leaf methods may only occur as javac targets. Require the complete
        # enclosing type chain and an exact visible compiler edge. A signature
        # suffix on an overloaded target deliberately prevents this match.
        owners = db.execute(
            """SELECT name FROM regions WHERE path=? AND kind='class' AND start<=? AND end>=?
               ORDER BY start,end DESC LIMIT 17""",
            (path, start, end),
        ).fetchall()
        if 0 < len(owners) <= 16:
            owner = ".".join(name for (name,) in owners)
            target = f"java:{path}.{owner}.{hit['symbol']}"
            if db.execute(
                "SELECT 1 FROM edges WHERE dst=? AND rel='java_calls' LIMIT 1", (target,)
            ).fetchone():
                nodes.append(target)
    if len(nodes) != 1:
        hit["graph_status"] = "ambiguous" if nodes else "unresolved"
        return False
    node = nodes[0]
    hit["node"] = node
    # Some parsers use the same node for several overloads. In that case,
    # calls into the node cannot be attributed to this specific declaration.
    shared = db.execute(
        """SELECT 1 FROM regions WHERE path=? AND name=? AND kind IN ('method','function')
                            AND (start!=? OR end!=?) LIMIT 1""",
        (path, hit["symbol"], start, end),
    ).fetchone()
    if shared:
        hit["graph_status"] = "overload_candidates"
    rows = db.execute(
        """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
                         WHERE src=? OR dst=? ORDER BY path,line,src,rel,dst LIMIT 33""",
        (node, node),
    )
    edges = {}
    revisions = {}
    limited = False
    for i, row in enumerate(chain(py_links.neighbors(db, node), rows)):
        if i == 32:
            limited = True
            break
        src, rel, dst, site, line = row[:5]
        if src == node and site == path and not start <= line <= end:
            continue
        if shared and dst == node:
            continue
        if rel in ("py_argument", "py_result", "returns_to", "call_returns_to"):
            continue
        fact = graph.fact(db, row, revisions)
        fact.pop("untrusted_excerpt", None)
        peer = dst if src == node else src
        if (
            rel in ("consumes", "publishes")
            and dst.startswith("config:")
            and (setting := context.visible_topic(db, dst))
        ):
            fact["resolved_target"], fact["configuration"] = setting
            peer += " " + setting[0]
        matched = sorted(words.intersection(concepts(peer)))
        if matched:
            fact["matched_terms"] = matched
        edges.setdefault((src, rel, dst), fact)
    ranked = sorted(edges.values(), key=lambda e: -len(e.get("matched_terms", [])))
    hit["evidence"] = ranked[:4]
    return limited or len(ranked) > 4


def topic_query(query):
    """Only infer a topic when one messaging verb directly introduces a dotted name."""
    if ":" in query or "/" in query:
        return query
    match = re.fullmatch(
        r"(?:(?:who|what|which (?:methods?|services?|functions?))\s+)?"
        r"(consumes?|subscribes? to|publishes|publish|sends? to)\s+(?:the\s+)?(?:topic\s+)?"
        r"`?([\w-]+(?:\.[\w-]+)+)`?[?.!]?",
        query.strip(),
        re.IGNORECASE,
    )
    if not match:
        return query
    role = "consumes" if match[1].lower().startswith(("consume", "subscribe")) else "publishes"
    return role + " topic:" + match[2]


CHECKS = frozenset(
    {
        "reject",
        "rejects",
        "prevent",
        "validate",
        "validation",
        "invalid",
        "guard",
        "cannot",
        "deny",
        "denied",
        "disallow",
    }
)


def behavior_score(db, hit, words):
    """For validation questions favor methods with a visible decision and matching domain words."""
    if not words.intersection(CHECKS) or not hit.get("matched_terms"):
        return 0
    if not set(hit["matched_terms"]).difference(CHECKS):
        return 0
    path, line, end = hit["path"], hit["line"], hit["end"]
    guard = db.execute(
        """SELECT start FROM regions WHERE path=? AND start BETWEEN ? AND ?
                          AND end<=? AND kind='if' ORDER BY start LIMIT 1""",
        (path, line, end, end),
    ).fetchone()
    if guard:
        hit["decision_line"] = guard[0]
        return 0.05
    if end - line <= 2 and re.match(r"^(?:get|set|is)(?:[A-Z]|_)", hit["symbol"]):
        return -0.04
    return 0


OPERATIONS = {
    "POST": {
        "create",
        "created",
        "creating",
        "creation",
        "register",
        "registered",
        "submit",
        "submitted",
        "insert",
    },
    "PUT": {"update", "updated", "updating", "edit", "edited", "editing", "replace", "modify", "modified"},
    "PATCH": {"update", "updated", "updating", "edit", "edited", "editing", "patch", "modify", "modified"},
    "DELETE": {"delete", "deleted", "deleting", "remove", "removed", "removing", "deletion"},
}


def operation_routes(db, anchors, words):
    """Include handler lines even when the search chunk starts outside the method."""
    verbs = {verb for verb, actions in OPERATIONS.items() if words.intersection(actions)}
    if verbs:
        reason = "operation"
    elif words.intersection(CHECKS) and words.isdisjoint({"get", "read", "fetch", "list", "find"}):
        verbs = {"POST", "PUT", "PATCH"}
        reason = "validation"
    else:
        return {}
    resources = (words | locations.method_terms(" ".join(sorted(words)))).difference(
        CHECKS, *OPERATIONS.values(), {"api", "route"}
    )
    routes = {}
    for hit in anchors["matches"]:
        if "start" not in hit:
            continue
        path = hit["path"]
        rows = db.execute(
            """SELECT line,dst FROM edges WHERE path=? AND rel='handles'
               ORDER BY line,dst LIMIT 65""",
            (path,),
        ).fetchall()
        anchors["truncated"] |= len(rows) > 64
        for line, target in rows[:64]:
            verb, _, endpoint = target.removeprefix("route:").partition(" ")
            if verb not in verbs:
                continue
            literals = [p for p in endpoint.split("/") if re.fullmatch(r"[\w-]+", p)]
            if literals and resources.intersection(locations.method_terms(literals[-1])):
                hit.setdefault("lines", {hit["line"]}).add(line)
                routes[path, line, target] = reason
    return routes


def helper_mentions(db, handler):
    """Lexical hints only. Look within the handler and skip qualified calls."""
    first, last = handler["line"], handler["end"]
    chunks = db.execute(
        """SELECT start,substr(body,1,4096) FROM chunks JOIN code_search ON code_search.rowid=id
           WHERE path=? AND start BETWEEN
           (SELECT max(start) FROM chunks WHERE path=? AND start<=?) AND ? ORDER BY start LIMIT 8""",
        (handler["path"], handler["path"], first, last),
    )
    for start, body in chunks:
        for line, text in enumerate(body.split("\n"), start):
            if first <= line <= last and not text.lstrip().startswith(("//", "#", "*", "/*")):
                for name in re.findall(r"(?<![.\w$])([A-Za-z_]\w*)\s*\(", text):
                    if name != handler["symbol"]:
                        yield (handler["path"], name), line


def retrieve(db, query, mode, limit, task, *, session=None):
    if mode != "native":
        raise ValueError("Method context requires native mode")
    if task in ("coding", "auto", "discovery"):
        query = topic_query(query)
    anchors = context.locate_files(
        db,
        query,
        mode,
        25,
        "all",
        "auto" if task in ("auto", "coding", "discovery") else task,
        keep_lines=True,
        intent=session or True,
    )
    words = set(concepts(query))
    routes = operation_routes(db, anchors, words)
    result = locations.functions(db, query, anchors, 25)
    result.update(
        strategy="context",
        scope="Visible method candidates and up to four native links each. Verify overloads and revisions with file_at.",
    )
    prose = any("start" in hit for hit in anchors["matches"])
    history = {}
    mentions = {}
    candidates = {(h["path"], h["symbol"]) for h in result["matches"]}
    ranked = []
    for rank, hit in enumerate(result["matches"]):
        result["truncated"] |= neighbors(db, hit, words)
        score = 1 / (12 + rank)
        if prose:
            # File history can break close ties. Never return commit subjects.
            path = hit["path"]
            if path not in history:
                history[path] = max(
                    (
                        len(words.intersection(concepts(s)))
                        for (s,) in db.execute(
                            """SELECT substr(subject,1,512) FROM history WHERE path=? AND subject IS NOT NULL
                       ORDER BY at DESC,commit_id LIMIT 8""",
                            (path,),
                        )
                    ),
                    default=0,
                )
            if history[path] >= 2:
                hit["history_match"] = True
                score += 0.004
            name_terms = words.intersection(concepts(hit["symbol"]))
            if name_terms:
                hit["matched_terms"] = sorted(name_terms.union(hit.get("matched_terms", [])))
            score += 0.02 * len(name_terms)
            score += behavior_score(db, hit, words)
            for edge in hit.get("evidence", ()):
                reason = routes.get((path, edge["line"], edge["target"]))
                if not reason or edge["relation"] != "handles" or edge["source"] != hit.get("node"):
                    continue
                hit["route_hint"] = reason
                score += 0.14 if reason == "operation" else 0.09
                for key, line in helper_mentions(db, hit):
                    if key in candidates:
                        mentions.setdefault(key, {}).setdefault(hit["line"], line)
                break
            if not words.intersection(
                {"test", "spec", "fixture", "testing"}
            ) and test_selection.exclude_from_package(path):
                score *= 0.5
            score += 0.006 * max(
                (len(e.get("matched_terms", [])) for e in hit.get("evidence", [])), default=0
            )
        ranked.append((score, hit))
    for index, (score, hit) in enumerate(ranked):
        sites = mentions.get((hit["path"], hit["symbol"]))
        if (
            sites
            and hit.get("matched_terms")
            and not hit.get("route_hint")
            and (
                db.execute(
                    "SELECT count(*) FROM regions WHERE path=? AND name=? AND kind IN ('method','function')",
                    (hit["path"], hit["symbol"]),
                ).fetchone()[0]
                == 1
            )
        ):
            hit["mention_line"] = next(iter(sites.values()))
            ranked[index] = (score + (0.085 if len(sites) > 1 else 0.035), hit)
    ranked.sort(key=lambda pair: -pair[0])
    if session is not None and session.prose:
        from depvoyage.query_plan import fuse

        result["matches"] = [hit for _, hit in ranked]
        return fuse(db, query, result, session, limit)
    result["matches"] = [hit for _, hit in ranked[:limit]]
    result["truncated"] |= len(ranked) > limit
    return result


def fit(result, budget):
    """Cap the serialized tool result after the snapshot and coverage metadata are attached."""

    def fits():
        if "plan" in result:
            plan = result["plan"]
            shown = {i for h in result["matches"] for i in h.get("clause_ids", ())}
            plan["omitted"] = sorted(set(range(1, plan["clauses"] + 1)) - shown - set(plan["unmatched"]))
            result["next_tool"] = "file_at" if result["matches"] else "search_code"
        return len(json.dumps(result)) <= budget

    if fits():
        return
    result.update(truncated=True, budget_limited=True)
    info = result["snapshot_info"]
    info["limitations"].append("budget_limited")
    if info["revisions"]:
        info.update(revisions={}, revisions_truncated=True)
    # Preserve the top method and its evidence before lower-ranked candidates.
    while len(result["matches"]) > 1 and not fits():
        result["matches"].pop()
    if result["matches"]:
        hit = result["matches"][0]
        while hit.get("evidence") and not fits():
            hit["evidence"].pop()
        if not fits():
            for key in ("node", "matched_terms", "matched_class"):
                hit.pop(key, None)
        if not fits():
            result["matches"].clear()
    if not fits():
        result.pop("skipped", None)
        result["scope"] = "Budget exceeded. Check index_status and increase max_bytes."
