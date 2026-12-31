"""Score gold locations and review outcomes independently of the agent that produced them."""

import argparse
import hashlib
import json
import re
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from time import perf_counter

from contextvoyage import engine, graph
from contextvoyage.json_util import unique
from contextvoyage.publish_index import reader


def frozen_cases(db, data, digest):
    """Validate the full pinned view and separate unavailable labels from explicit controls."""
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Case file checksum mismatch")
    pins = dict(db.execute("SELECT prefix,head FROM revisions"))
    if not pins or not all(
        re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", head or "") for head in pins.values()
    ):
        raise ValueError("Frozen evaluation requires a Git snapshot")
    kept, unavailable, seen = [], [], set()
    for case in json.loads(data, object_pairs_hook=unique):
        key = case["id"]
        if not isinstance(key, str) or not key.strip() or key in seen or case["revisions"] != pins:
            raise ValueError("Use unique case IDs and all visible revision pins")
        seen.add(key)
        groups = case["gold_function_sites"]
        if not isinstance(groups, list):
            raise TypeError("Supply an array of method sites, or [] for a control")
        aliases = {}
        gold = []
        for group in groups:
            sites = [group] if isinstance(group, str) else group
            if not isinstance(sites, list) or not sites:
                raise ValueError("Empty alternate site group")
            visible = []
            for site in sites:
                path, decl = site.rsplit("::", 1)
                name, line = decl.rsplit("@", 1)
                if db.execute(
                    "SELECT 1 FROM regions WHERE path=? AND name=? AND start=? AND kind IN ('method','function')",
                    (path, name, int(line)),
                ).fetchone():
                    visible.append(site)
            if not visible:
                unavailable.append(key)
                break
            for site in visible:
                if site in aliases:
                    raise ValueError("Duplicate method site")
                aliases[site] = visible[0]
            gold.append(visible[0])
        else:
            kept.append(dict(case, gold_function_sites=gold, aliases=aliases))
    return kept, unavailable


def retrieve(db, cases, strategies):
    """Replay the same prompts, with no access to gold labels during ranking."""
    engine.require_current_index(db)
    db.execute("BEGIN")
    pins = dict(db.execute("SELECT prefix,head FROM revisions"))
    for case in cases:
        if any(pins.get(p) != head for p, head in case.get("revisions", {}).items()):
            raise ValueError("Case revisions do not match the replay index")
        for strategy in strategies:
            started_at = perf_counter()
            if strategy in ("guided", "auto", "auto-functions", "context", "planned"):
                task = (
                    case["task"]
                    if case["task"] in ("coding", "incident", "review", "discovery")
                    else "coding"
                )
                answer = graph.run(
                    db,
                    "locate_code",
                    query=case["query"],
                    task=task if strategy == "guided" else "auto",
                    kind={"auto-functions": "functions", "context": "context", "planned": "planned"}.get(
                        strategy, "all"
                    ),
                    limit=25,
                )
                pointers = answer["matches"]
            elif strategy in ("native", "combined", "native+repowise", "native+graphify"):
                answer = graph.run(db, "explore_dependencies", query=case["query"], mode=strategy, depth=1)
                pointers = answer["evidence"]
            else:
                answer = graph.run(db, "search_code", query=case["query"], strategy=strategy, limit=25)
                pointers = answer["matches"]
            elapsed = (perf_counter() - started_at) * 1000
            files = {}
            functions = {}
            sites = {}
            for hit in pointers:
                path, line = hit["path"], hit["line"]
                files[path] = None
                if strategy in ("auto-functions", "context", "planned"):
                    functions[path + "::" + hit["symbol"]] = None
                    sites[f"{path}::{hit['symbol']}@{line}"] = None
                    continue
                names = db.execute(
                    """SELECT name,start FROM regions WHERE path=? AND start<=? AND end>=?
                    AND kind IN ('function','method') AND name!='' ORDER BY start DESC,end,name""",
                    (path, line, line),
                )
                for name, start in names:
                    functions[path + "::" + name] = None
                    sites[f"{path}::{name}@{start}"] = None
            yield {
                "system": strategy,
                "task": case["task"],
                "ranked_files": list(files),
                "ranked_functions": list(functions),
                # Alternate sites still consume their original result slots.
                "ranked_function_sites": [case.get("aliases", {}).get(site, site) for site in sites],
                **{k: case[k] for k in ("gold_files", "gold_functions", "gold_function_sites") if k in case},
                "latency_ms": elapsed,
                "bytes": len(json.dumps(answer).encode()),
                "case_id": case.get("id"),
                "retried": answer.get("plan", {}).get("retried", False),
                "truncated": answer["truncated"],
            }


def per_case(rows, k):
    """Keep paired diagnostics free of raw questions, source and predicted paths."""
    for row in rows:
        record = {
            "id": row["case_id"],
            "strategy": row["system"],
            "bytes": row["bytes"],
            "ms": round(row["latency_ms"], 3),
            "truncated": row["truncated"],
            "retried": row["retried"],
        }
        for kind in ("files", "function_sites"):
            if "gold_" + kind not in row:
                continue
            gold = set(row["gold_" + kind])
            predictions = row["ranked_" + kind][:k]
            ranks = [i for i, x in enumerate(predictions, 1) if x in gold]
            record[kind] = {
                "targets": len(gold),
                "found": len(gold.intersection(predictions)),
                "first": min(ranks, default=None),
            }
        yield record


def evaluate(cases, k=5):
    groups = defaultdict(list)
    for case in cases:
        groups[case["system"], case["task"]].append(case)
    results = []
    for (system, task), rows in sorted(groups.items()):
        result = {"system": system, "task": task, "count": len(rows)}
        for kind in ("files", "functions", "function_sites"):
            positives = [r for r in rows if r.get("gold_" + kind)]
            if positives:
                hits = sum(
                    r.get("completed", True) and set(r["gold_" + kind]) <= set(r["ranked_" + kind][:k])
                    for r in positives
                )
                result[kind + "@" + str(k)] = {"hits": hits, "total": len(positives)}
                feasible = [r for r in positives if len(set(r["gold_" + kind])) <= k]
                result[kind + "_feasible@" + str(k)] = {"hits": hits, "total": len(feasible)}
                result[kind + "_mrr@" + str(k)] = sum(
                    next(
                        (1 / i for i, v in enumerate(r["ranked_" + kind][:k], 1) if v in r["gold_" + kind]), 0
                    )
                    if r.get("completed", True)
                    else 0
                    for r in positives
                ) / len(positives)
                result[kind + "_recall@" + str(k)] = sum(
                    len(set(r["gold_" + kind]) & set(r["ranked_" + kind][:k])) / len(set(r["gold_" + kind]))
                    if r.get("completed", True)
                    else 0.0
                    for r in positives
                ) / len(positives)
                result["any_" + kind + "@" + str(k)] = {
                    "hits": sum(
                        bool(
                            r.get("completed", True) and set(r["gold_" + kind]) & set(r["ranked_" + kind][:k])
                        )
                        for r in positives
                    ),
                    "total": len(positives),
                }
            labeled = [r for r in rows if "gold_" + kind in r and "ranked_" + kind in r]
            if labeled:
                exact = sum(
                    r.get("completed", True)
                    and (bool(r["gold_" + kind]) or not r.get("truncated"))
                    and set(r["gold_" + kind]) == set(r["ranked_" + kind][:k])
                    for r in labeled
                )
                result["exact_" + kind + "@" + str(k)] = {"hits": exact, "total": len(labeled)}
            controls = [r for r in labeled if not r["gold_" + kind]]
            if controls:
                abstained = sum(
                    r.get("completed", True) and not r["ranked_" + kind] and not r.get("truncated")
                    for r in controls
                )
                result[kind + "_abstentions"] = {"hits": abstained, "total": len(controls)}
        for key in ("success", "tokens", "latency_ms", "cost", "bytes"):
            values = [r[key] for r in rows if key in r]
            if values:
                result[key] = sum(values) / len(values)
        if all("latency_ms" in row for row in rows):
            result["p95_ms"] = sorted(row["latency_ms"] for row in rows)[(95 * len(rows) - 1) // 100]
        if any("retried" in row for row in rows):
            result["retries"] = sum(bool(row.get("retried")) for row in rows)
        if any("truncated" in row for row in rows):
            result["truncated_queries"] = sum(bool(row.get("truncated")) for row in rows)
        reviewed = [r for r in rows if "comments" in r]
        if reviewed:
            clean = [r for r in reviewed if r.get("clean")]
            result["false_alarms"] = {"hits": sum(bool(r["comments"]) for r in clean), "total": len(clean)}
            result["comments_per_review"] = sum(len(r["comments"]) for r in reviewed) / len(reviewed)
            categories = defaultdict(list)
            for r in reviewed:
                for c in r["comments"]:
                    categories[c["category"]].append(c)
            result["categories"] = {}
            for category, comments in categories.items():
                measures = {}
                for key in ("correct", "useful", "addressed", "outdated", "resolved"):
                    values = [c[key] for c in comments if type(c.get(key)) is bool]
                    if values:
                        measures[key] = {"hits": sum(values), "total": len(values)}
                result["categories"][category] = measures
        results.append(result)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--frozen-sha256", help="Verify private method cases and include paired diagnostics")
    parser.add_argument("--allow", action="append", help="Limit retrieval to a visible folder")
    parser.add_argument(
        "--strategy",
        action="append",
        choices=(
            "guided",
            "auto",
            "auto-functions",
            "context",
            "planned",
            "literal",
            "bm25",
            "semantic",
            "hybrid",
            "rerank",
            "native",
            "combined",
            "native+graphify",
            "native+repowise",
        ),
    )
    args = parser.parse_args()
    if args.k < 1:
        parser.error("k must be positive")
    if (args.frozen_sha256 or args.allow) and not args.db:
        parser.error("Frozen evaluation and grants require --db")
    data = args.cases.read_bytes()
    cases = json.loads(data, object_pairs_hook=unique) if not args.frozen_sha256 else []
    unavailable = []
    if args.db:
        with closing(reader(args.db)) as db:
            if args.allow:
                graph.restrict(db, args.allow)
            if args.frozen_sha256:
                cases, unavailable = frozen_cases(db, data, args.frozen_sha256)
            cases = list(retrieve(db, cases, args.strategy or ["literal", "bm25", "native"]))
    elif args.strategy:
        parser.error("--strategy requires --db")
    summary = evaluate(cases, args.k)
    if args.frozen_sha256:
        summary = {
            "sha256": args.frozen_sha256,
            "unavailable": unavailable,
            "metrics": summary,
            "cases": list(per_case(cases, args.k)),
        }
    print(json.dumps(summary, indent=2))
