"""Bounded prose planning. All inputs come from this request and its visible index."""

import re
from collections import defaultdict

from contextvoyage import context, locations

# Candidate expansions, never evidence. Only indexed matches can supply a citation.
VOCABULARY = (
    ("billing", "payment", "charge"),
    ("retry", "retries", "backoff"),
    ("stock", "inventory", "quantity"),
    ("cancel", "cancelled", "void"),
    ("shipping", "delivery", "dispatch"),
    ("authenticate", "authentication", "login"),
    ("refund", "reimburse", "reversal"),
    ("store", "save", "persist"),
    ("remove", "delete"),
    ("fetch", "load", "read"),
)
WEIGHTS = {
    "qualified": 8,
    "identifier": 4,
    "owner": 2,
    "javadoc": 1.5,
    "compound": 4,
    "methods": 3,
    "history": 0.4,
    "graph": 0.8,
    "retry": 1.2,
    "lexical": 1,
    "semantic": 1,
}
FILLER = {
    "code",
    "method",
    "function",
    "handle",
    "handles",
    "show",
    "find",
    "check",
    "please",
    "need",
    "should",
    "then",
    "after",
    "before",
}


def terms(text):
    from contextvoyage.retrieval import concepts

    return set(concepts(text)) - FILLER


def clauses(query):
    parts = re.split(
        r"\s+(?:and then|and|then|before|after)\s+|[;,]\s*", query, maxsplit=2, flags=re.IGNORECASE
    )
    return [words for part in parts if (words := terms(part))] or [set()]


def identity(hit):
    return hit["path"], hit["digest"], hit["line"], hit["end"], hit["symbol"]


def expand(db, missing, hits):
    """Collect alternatives and acronyms from visible declarations and nearby documentation."""
    words = set()
    for group in VOCABULARY:
        if missing.intersection(group):
            words.update(group)
    for hit in hits[:5]:
        row = db.execute(
            """SELECT substr(header,1,512) FROM chunks JOIN code_search ON code_search.rowid=id
                           WHERE path=? AND start<=? ORDER BY start DESC LIMIT 1""",
            (hit["path"], hit["line"]),
        ).fetchone()
        if not row:
            continue
        # A declaration or comment may spell out a project-specific acronym.
        for phrase, short in re.findall(r"\b([A-Za-z]+(?: [A-Za-z]+){1,4}) +\(([A-Z]{2,5})\)", row[0] or ""):
            tokens = phrase.split()[-len(short) :]
            if "".join(t[0] for t in tokens).upper() != short:
                continue
            if short.lower() in missing or len(missing.intersection(terms(phrase))) >= 2:
                words.update(terms(phrase))
                words.add(short.lower())
    return sorted(words - missing)[:8]


def retry(db, missing, aliases, session):
    from contextvoyage.retrieval import neighbors

    terms_used = aliases + sorted(missing)[:16]
    text = " ".join(terms_used)
    anchors = context.search_code(db, text, "bm25", 50, keywords=terms_used, session=session)
    paths = {}
    for hit in anchors["matches"]:
        paths.setdefault(hit["path"], hit).setdefault("lines", set()).add(hit["line"])
    anchors.update(
        mode="native", matches=list(paths.values())[:10], truncated=anchors["truncated"] or len(paths) > 10
    )
    result = locations.functions(db, text, anchors, 10)
    for hit in result["matches"]:
        result["truncated"] |= neighbors(db, hit, set(terms_used))
    return result


def compounds(query):
    """Try adjacent prose words as a single identifier, without crossing clause boundaries."""
    words = re.findall(r"\w+|[^\w\s]+", query.lower())[:32]
    allowed = terms(query) - {"and", "then"}
    return {
        (a, b)
        for a, b in zip(words, words[1:])
        if a in allowed and b in allowed and a.isalpha() and b.isalpha()
    }


def qualified(db, query):
    """Find explicitly named members even when surrounding prose displaces their files."""
    from contextvoyage.retrieval import neighbors

    names = list(dict.fromkeys(re.findall(r"\b([A-Z][\w$]*)(?:[.#]|::)([a-z_$][\w$]*)\b", query)))
    hits = []
    limited = len(names) > 3
    for owner, method in names[:3]:
        result = context.find_symbol(db, owner + "." + method, 4)
        limited |= result["truncated"]
        for hit in result["matches"]:
            hit.pop("candidates")
            hit.pop("global_definitions")
            hit.update(symbol=method, matched_class=owner, matched_terms=sorted(terms(owner + " " + method)))
            limited |= neighbors(db, hit, terms(query))
            hits.append(hit)
    return hits, limited


def bare_camel(query):
    return re.findall(r"(?<!::)(?<![\w.#$])([a-z][a-z0-9]+[A-Z][\w$]*)\b(?!\()", query)


def identifiers(db, query):
    """Bounded bare call hints and locally corroborated short initialisms."""
    from contextvoyage.retrieval import neighbors

    names = dict.fromkeys(re.findall(r"(?<!::)(?<![\w.#$])([a-z_][\w$]{2,})\(", query))
    names.update(dict.fromkeys(re.findall(r"(?<!`)`([a-z_][\w$]{2,})`(?!`)", query)))
    names.update(dict.fromkeys(bare_camel(query)))
    phrase = query.strip().lower()
    if re.fullmatch(r"[a-z]+(?: [a-z]+){2,4}", phrase):
        names.setdefault("".join(word[0] for word in phrase.split()), phrase)
    limited = len(names) > 3
    hits = []
    for name, hint in list(names.items())[:3]:
        result = context.find_symbol(db, name, 4)
        limited |= result["truncated"]
        for hit in result["matches"]:
            if hit["kind"] not in ("method", "function"):
                continue
            if (
                hint
                and not db.execute(
                    """
                SELECT 1 FROM (SELECT body FROM chunks JOIN code_search ON id=code_search.rowid
                JOIN files USING(path) WHERE path=? ORDER BY start LIMIT 8)
                WHERE instr(lower(substr(body,1,4096)),?) LIMIT 1""",
                    (hit["path"], hint),
                ).fetchone()
            ):
                continue
            hit.pop("candidates")
            hit.pop("global_definitions")
            hit.update(symbol=name, matched_terms=sorted(terms(hint or name)))
            limited |= neighbors(db, hit, terms(query))
            hits.append(hit)
    return hits, limited


def owner_hints(query, hits):
    """Favor Java source files named explicitly in prose, preserving rank within the file."""
    names = set(re.findall(r"\b[A-Z][\w$]{2,}\b", query))
    return [
        hit for hit in hits if hit["path"].endswith(".java") and hit["path"].rsplit("/", 1)[-1][:-5] in names
    ]


def fuse(db, query, result, session, limit, *, documented=None, diversify=None):
    """Fuse the method shortlist with independent chunk ranks and visible structural signals."""
    parts = clauses(query)
    hits = result["matches"]

    def support(hit):
        return set(hit.get("matched_terms", ())) | terms(hit["symbol"])

    def strength(hit, part):
        return len(support(hit) & part)

    def covered(part):
        return any(strength(h, part) >= min(2, len(part)) for h in hits[:5])

    missing = set().union(*(part for part in parts if not covered(part)))
    weak = bool(missing) or not hits
    pools = {"methods": hits}
    alternatives = [set(expand(db, part, hits)) if part & missing else set() for part in parts]
    pairs = compounds(query)
    joined = {a + b for a, b in pairs}
    if missing and joined:
        for part, aliases in zip(parts, alternatives):
            if part & missing:
                aliases.update(a + b for a, b in pairs if a in part and b in part)
    signals = session.ranks
    session.ranks = {}
    if missing:
        extra = retry(db, missing, sorted(set().union(*alternatives))[:8], session)
        result["truncated"] |= extra["truncated"]
        pools["retry"] = extra["matches"]
    named, limited = qualified(db, query)
    if named:
        pools["qualified"] = named
    result["truncated"] |= limited
    hints, limited = identifiers(db, query)
    if hints:
        pools["identifier"] = hints
    result["truncated"] |= limited
    if documented:
        docs, limited = documented(db, query, signals)
        if docs:
            pools["javadoc"] = docs
        result["truncated"] |= limited
    unique = {}
    for pool in pools.values():
        for h in pool:
            unique.setdefault(identity(h), h)
    all_hits = list(unique.values())
    pools["owner"] = owner_hints(query, all_hits)
    for name, ranks in signals.items():

        def rank(hit, ranks=ranks):
            return min(
                (r for line, r in ranks.get(hit["path"], ()) if hit["line"] <= line <= hit["end"]),
                default=1000,
            )

        pools[name] = sorted((h for h in all_hits if rank(h) < 1000), key=rank)
    # Exact compound matches outrank individual generic words in short natural questions.
    if joined:
        pools["compound"] = [h for h in all_hits if h["symbol"].lower() in joined]
    pools["history"] = [h for h in hits if h.get("history_match")]
    pools["graph"] = [
        h
        for h in all_hits
        if h.get("route_hint") or any(e.get("matched_terms") for e in h.get("evidence", ()))
    ]
    scores = defaultdict(float)
    sources = defaultdict(list)
    for name, pool in pools.items():
        weight = WEIGHTS[name]
        for i, h in enumerate(pool):
            key = identity(h)
            scores[key] += weight / (12 + i)
            sources[key].append(name)
    # Reserve a strong candidate for each distinct clause before filling spare slots.
    ranked = sorted(all_hits, key=lambda h: -scores[identity(h)])
    if diversify:
        ranked = diversify(ranked, query)
    selected = []
    gaps = []
    for index, (part, aliases) in enumerate(zip(parts, alternatives), 1):
        choices = [h for h in ranked if strength(h, part) or support(h) & aliases]
        if not choices:
            gaps.append(index)
            continue
        best = max(choices, key=lambda h: (min(2, strength(h, part)), scores[identity(h)]))
        best.setdefault("clause_ids", []).append(index)
        if (len(parts) > 1 or not strength(ranked[0], part)) and best not in selected:
            selected.append(best)
    ranked = selected + [h for h in ranked if h not in selected]
    for hit in ranked:
        hit["signals"] = sources[identity(hit)]
    result.update(
        strategy="planned",
        matches=ranked[:limit],
        truncated=result["truncated"] or len(ranked) > limit,
        plan={"clauses": len(parts), "retried": bool(missing), "weak_first_pass": weak, "unmatched": gaps},
        next_tool="file_at" if ranked else "search_code",
        scope="Ranked visible methods. Signals are hints. Verify cited lines and revisions.",
    )
    return result
