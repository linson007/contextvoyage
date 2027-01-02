"""Rank visible method declarations and return a small, cited neighborhood."""

import json
import re
from itertools import chain

from contextvoyage import context, locations, py_links, test_selection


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


def attach_symbol(db, hit):
    """Resolve a declaration without paying for its neighborhood."""
    path, start, end = hit["path"], hit["line"], hit["end"]
    nodes = context.symbol_nodes(db, path, start, end, hit["symbol"])
    if len(nodes) != 1:
        hit["graph_status"] = "ambiguous" if nodes else "unresolved"
        return
    node = nodes[0]
    hit["node"] = node
    if (
        node.startswith(f"csharp:{path}.")
        and db.execute(
            """SELECT 1 FROM bindings WHERE path=? AND node=? AND role='cs_definition' LIMIT 1 OFFSET 1""",
            (path, node),
        ).fetchone()
    ):
        hit["graph_status"] = "overload_candidates"
        return
    # Some parsers use the same node for several overloads. In that case,
    # calls into the node cannot be attributed to this specific declaration.
    shared = db.execute(
        """SELECT 1 FROM regions WHERE path=? AND name=? AND kind IN ('method','function')
                            AND (start!=? OR end!=?) LIMIT 1""",
        (path, hit["symbol"], start, end),
    ).fetchone()
    # A file can contain several classes or Rust modules with identically
    # named members. Require one definition of this full node at this line.
    if shared and (
        node.startswith(f"rust:{path}.")
        or node.startswith(f"csharp:{path}.")
        or node.startswith(f"go:{path}.")
        or node.startswith(f"kotlin:{path}.")
        or (node.startswith(f"python:{path}.") and "." in node.partition(path + ".")[2])
    ):
        lines = db.execute(
            """SELECT DISTINCT line FROM bindings WHERE path=? AND node=?
               AND role IN ('definition','rust_definition','cs_definition','compiler_member','kotlin_definition') LIMIT 2""",
            (path, node),
        ).fetchall()
        if lines == [(start,)]:
            return
    if shared:
        hit["graph_status"] = "overload_candidates"


def neighbors(db, hit, words):
    from contextvoyage import graph

    path, start, end = hit["path"], hit["line"], hit["end"]
    attach_symbol(db, hit)
    if not (node := hit.get("node")):
        return False
    shared = hit.get("graph_status") == "overload_candidates"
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
        r"(?:(?:who|what|which (?:methods?|services?|functions?|teams?))\s+)?"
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


BEHAVIOR = re.compile(r"(?:where|when|how|why|what)\b", re.I)
GUARD = re.compile(r"^[ \t]*(?:}[ \t]*else[ \t]+)?(?:if|elif|except|case|match)\b[^\n]{0,320}", re.M)


def guard_sites(rows, query):
    """Recover guards hidden by repeated configuration declarations in lexical results."""
    if not BEHAVIOR.match(query.strip()):
        return []
    terms = set(concepts(query))
    selected = []
    # Reuse the first visible, bounded search. Retain coordinates only. A
    # camelCase condition often ranks below every getter for the same option.
    for rank, (path, start, _, body) in enumerate(rows):
        for guard in GUARD.finditer(body[:4096]):
            overlap = terms.intersection(locations.keywords(guard[0]))
            if len(overlap) >= 2:
                line = start + body.count("\n", 0, guard.start())
                selected.append((-len(overlap), rank, path, line))
    return [(path, line) for _, _, path, line in sorted(selected)[:8]]


def enclosing_candidates(db, hits, ranks, guards=()):
    """Keep strong text hits and consumers discarded by file-level ranking in play."""
    # Read at most eight lexical anchors, eight guards and eight graph citations already
    # authorized by the original lookup. Never use global FTS ranks on a grant.
    anchors = sorted(
        (rank, path, line)
        for path, items in ranks.get("lexical", {}).items()
        for line, rank in items
        if rank < 8
    )
    sites = [(path, line) for _, path, line in anchors]
    sites.extend(guards)
    incoming = dict.fromkeys(
        (e["path"], e["line"]) for h in hits for e in h.get("evidence", ()) if e["target"] == h.get("node")
    )
    sites.extend(list(incoming)[:8])
    seen = {(h["path"], h["line"], h["end"]) for h in hits}
    for path, line in dict.fromkeys(sites):
        row = db.execute(
            """SELECT start,end,name,kind,digest FROM regions JOIN files USING(path)
               WHERE path=? AND kind IN ('function','method') AND name!=''
               AND ? BETWEEN start AND end ORDER BY end-start,start,name LIMIT 1""",
            (path, line),
        ).fetchone()
        if row:
            start, end, name, kind, digest = row
            key = path, start, end
            if key not in seen:
                seen.add(key)
                yield dict(
                    path=path, line=start, end=end, symbol=name, kind=kind, digest=digest, matched_line=line
                )


def focus_windows(db, query, hits, ranks, guard_anchors=()):
    """Find a short, relevant excerpt of each candidate method.

    Favor co-occurring query terms and literal identifiers over scattered
    matches. Keep tied checks from the same method in a bounded excerpt.
    """
    names = re.findall(r"\b[\w$]+(?:-[\w$]+)*\b", query)
    literals = {
        w.lower()
        for w in names
        if len(w) >= 2
        and (w.isupper() or w.isnumeric() or "_" in w or "-" in w or re.search("[a-z][A-Z]", w))
    }
    behavior = BEHAVIOR.match(query.strip())
    if not (literals or behavior) or not context.active(db):
        return
    terms = literals | (
        set(concepts(query)) - {"will", "could", "would", "should", "without", "even", "instead", "does"}
    )
    ranked = []
    additional = list(enclosing_candidates(db, hits, ranks, guard_anchors))
    for hit in chain(hits, additional):
        start, end = hit["line"], hit["end"]
        name_terms = terms.intersection(concepts(hit["symbol"]))
        file_terms = terms.intersection(concepts(hit["path"].rsplit("/", 1)[-1].rsplit(".", 1)[0]))
        chunks = db.execute(
            """SELECT start,substr(body,1,4096) FROM chunks JOIN code_search ON id=code_search.rowid
               WHERE path=? AND start BETWEEN ? AND ? ORDER BY start LIMIT 16""",
            (hit["path"], start - context.SIZE + 1, end),
        )
        lines = {}
        branches = set()
        guards = set()
        operations = set()
        for first, body in chunks:
            for line, text in enumerate(body.split("\n"), first):
                if not start <= line <= end:
                    continue
                if re.match(
                    r"\s*(?:return\s+)?(?:if|elif|except|throw|case|raise|else|match)\b|^\s*}\s*else\b", text
                ):
                    branches.add(line)
                    if re.match(r"\s*(?:if|elif|except|case|match)\b", text):
                        guards.add(line)
                if re.match(r"\s*(?:return|throw|raise)\b", text) or "=>" in text:
                    operations.add(line)
                keys = set(re.findall(r"[\w$]+(?:-[\w$]+)*", text.lower())) | set(locations.keywords(text))
                if relevant := terms & keys:
                    lines[line] = (relevant, text.strip())
        choices = []
        for line, (words, source) in lines.items():
            nearby = set().union(*(lines[n][0] for n in range(line - 3, line + 4) if n in lines))
            exact = nearby & literals
            if source.startswith(("#", "//", "/*", "* ", '"""', "'''")):
                # A descriptive comment next to an action can locate the
                # relevant branch. Do not promote a comment on its own.
                following = next((n for n in range(line + 1, line + 5) if n in operations), None)
                if behavior and following and len(nearby) >= 4:
                    choices.append((len(nearby) + len(exact), following, True))
                continue
            # A method named in the question is useful context even when
            # only one other word occurs at a distant check or exit.
            named_action = bool(
                name_terms and words - name_terms and (line in branches or line in operations)
            )
            if not exact and (not behavior or (len(nearby) < 2 and not named_action) or line == start):
                continue
            decision = bool(re.match(r"(?:if|elif|return|except|throw|case|raise|else|match)\b", source))
            if not exact and not decision and (len(words) < 2 or not re.search(r"[=;()[\]]", source)):
                continue
            # A guard next to the operation is more useful than an error
            # description containing the same words.
            guarded = any(n in branches for n in range(line - 4, line + 1))
            operation = bool(re.search(r"\w\(|(?<![=!<>])=(?!=|>)", source))
            score = (
                len(nearby | name_terms)
                + 3 * len(exact)
                + 0.25 * len(words)
                + 0.5 * decision
                + guarded
                + 0.25 * operation
            )
            specific_guard = bool(behavior) and line in guards and len(words) >= 2
            if specific_guard:
                # Count new context once. A generic check must not outrank
                # an operation that matches the requested identifiers.
                score += len(file_terms - nearby - name_terms)
            choices.append((score, line, bool(exact) or len(nearby) >= 3 or named_action or specific_guard))
        if choices:
            best, center, promote = max(choices, key=lambda choice: choice[0])
            hit["focus_line"] = center
            if promote:
                ranked.append((best, hit))
            # When several branches answer the question, show the alternatives
            # together. Include the guard even when only the action names a term.
            related = [n for score, n, _ in choices if score >= best - 1 and abs(center - n) <= 18]
            if behavior and center in operations and center in lines:
                # The same named exit can occur under more than one condition.
                related.extend(
                    n
                    for n in operations
                    if abs(center - n) <= 18 and n in lines and lines[n][1] == lines[center][1]
                )
            # Keep earlier guards in preference to a later fallback, always
            # including the strongest site even in a long method.
            first = min(related)
            last = max(n for n in related if n - first <= 18)
            if behavior and (center in operations or center in guards):
                # A nearby branch can set the state tested at a later exit.
                # Show its context without implying a proven data dependency.
                first = min([first] + [n for n in guards if max(center - 10, last - 18) <= n < first])
            if behavior and last in guards:
                # Include what happens when the test succeeds, even if the exit
                # does not repeat any of the query terms.
                last = min((n for n in operations if last < n <= min(last + 6, first + 23)), default=last)
            if behavior and end - first <= 25:
                # Keep the final action of a short method in the window when it fits.
                last = max([last] + [n for n in operations if end - 2 <= n <= first + 23])
            hit["focus_range"] = (first, last)
    # Preserve the original order for ties. Keep clause-specific selections
    # behind the best literal so a single dense file cannot take all slots.
    limited = False
    if ranked:
        ranked.sort(key=lambda pair: -pair[0])
        # Keep both candidates if two branches score almost equally.
        for score, first in reversed(ranked[:2]):
            if score < ranked[0][0] - 0.75:
                continue
            if first in additional:
                limited |= neighbors(db, first, terms)
            else:
                hits.remove(first)
            hits.insert(0, first)
    return limited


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
        from contextvoyage.query_plan import fuse

        result["matches"] = [hit for _, hit in ranked]
        ranks = session.ranks
        result = fuse(db, query, result, session, limit)
        if session.excerpts and result["matches"]:
            result["truncated"] |= bool(
                focus_windows(db, query, result["matches"], ranks, session.guard_sites or ())
            )
        return result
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
