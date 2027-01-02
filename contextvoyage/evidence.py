"""Cross-interface evidence metadata. Read only through the caller's visible tables."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timezone
from itertools import chain
from typing import Any, TypedDict

from contextvoyage import change_evidence
from contextvoyage.relations import PROVENANCE


class Snapshot(TypedDict):
    generation: str | None
    indexed_at: str | None
    analyzed_at: str
    revisions: dict[str, str]
    revisions_truncated: bool
    working_tree: str
    baseline: dict[str, Any] | None
    limitations: list[str]
    coverage: dict[str, Any]


def quality(relation: str, target: str, *, stale: bool = False) -> str:
    if stale:
        return "Stale"
    if target.startswith("unresolved:"):
        return "Unresolved"
    origin = PROVENANCE.get(relation)
    if origin == "compiler":
        return "Compiler-resolved"
    if origin == "observed":
        return "Observed"
    if origin in {"declared", "contract", "configuration", "documented"}:
        return "Declared"
    return "Inferred"


def confidence(row: dict[str, Any]) -> dict[str, Any]:
    """Ordinal strength of this link's evidence, never a likelihood of execution."""
    origin = row["provenance"]
    if row["target"].startswith("unresolved:"):
        score, reason = 0, "The target is unresolved."
    elif origin == "documented":
        score, reason = 1, "A document mentions the target."
    elif origin == "compiler":
        score, reason = 4, "The compiler resolved a static symbol. Runtime dispatch can differ."
    elif origin == "observed":
        score, reason = 4, "Telemetry records an occurrence in the cited environment and time window."
    elif origin in {"declared", "configuration", "contract"}:
        score, reason = 3, "An explicit declaration or setting names this link. Deployment can differ."
    elif origin == "static":
        score, reason = 2, "Source syntax provides this link without compiler attribution."
    else:
        score, reason = 2, "A matching rule inferred this link from indexed facts."
    if row.get("conditional") and score > 1:
        score -= 1
        reason += " A conditional branch limits this evidence."
    return {"score": score, "reason": reason}


def scored(result: dict[str, Any]) -> dict[str, Any]:
    for row in result["evidence"]:
        row["confidence"] = confidence(row)
        if row.get("dispatch_candidates"):
            row["dispatch_confidence"] = {
                "score": 2,
                "reason": "Possible implementations from the indexed class hierarchy.",
            }
    if result.get("path_found") and result["evidence"]:
        result["path_confidence"] = min(r["confidence"]["score"] for r in result["evidence"])
    return result


def token(db: sqlite3.Connection) -> str | None:
    row = db.execute("SELECT value FROM metadata WHERE key='generation'").fetchone()
    return change_evidence.visible_generation(db, row[0] if row else None)


def verify(db: sqlite3.Connection, expected: str) -> None:
    if not expected or expected != token(db):
        raise ValueError("Index snapshot changed or unavailable. Restart from the first page.")


def coverage(metadata: dict[str, str], restricted: bool) -> dict[str, Any]:
    """Label the query boundary without enumerating or counting excluded inputs."""
    scope: dict[str, Any] = dict(scope="visible_index", inventory="unknown", working_tree_scanned=False)
    if restricted:
        return dict(scope, scope="granted_index")
    if metadata.get("mode") == "hub":
        return dict(scope, scope="published_index")
    if metadata.get("mode") != "filesystem":
        return scope
    selection = json.loads(metadata.get("folder_selection", "{}"))
    if selection.get("only") or selection.get("exclude"):
        scope["scope"] = "saved_selection"
    if "team_hosts" in selection:
        from contextvoyage.workspace_coverage import checkouts

        expected = selection.get("team_expected", selection.get("only", []))
        missing = set(expected) - set(checkouts(metadata))
        scope["inventory"] = "configured_missing" if missing else "configured_present"
    if metadata.get("full_refresh") and metadata["full_refresh"] != metadata.get("refreshed_at"):
        scope["last_full_refresh"] = metadata["full_refresh"]
    return scope


def snapshot(
    db: sqlite3.Connection, result: dict[str, Any], *, cited_paths: Iterable[str] | None = None
) -> Snapshot:
    metadata = dict(
        db.execute(
            """SELECT key,value FROM metadata WHERE key IN
        ('refreshed_at','worktrees','mode','folder_selection','checkout_stats','full_refresh')"""
        )
    )
    revisions: dict[str, str] = {}
    restricted = change_evidence.restricted(db)
    paths = set(cited_paths) if cited_paths is not None else None
    # Managed filesystem checkouts carry a HEAD hint, never a proof of file contents.
    if not restricted:
        for tree in json.loads(metadata.get("worktrees", "{}")).values():
            active = tree.get("active")
            if active and (commit := tree["members"][active].get("commit")):
                prefix = "" if active == "." else active + "/"
                if paths is None or any(path.startswith(prefix) for path in paths):
                    revisions[prefix] = commit
    # A coding answer needs its cited repositories even if they sort past the
    # first 100. Use the same root and top-level keys as context.revision.
    rows: Iterable[tuple[str, str]]
    if paths is None:
        rows = db.execute("SELECT prefix,head FROM revisions ORDER BY prefix")
    else:
        prefixes = {p.partition("/")[0] + "/" for p in paths if "/" in p}
        if paths:
            prefixes.add("")
        rows = chain.from_iterable(
            db.execute("SELECT prefix,head FROM revisions WHERE prefix=?", (key,)) for key in sorted(prefixes)
        )
    for prefix, head in rows:
        if db.execute(
            "SELECT 1 FROM files WHERE path>=? AND path<? AND path NOT GLOB '@*' LIMIT 1",
            (prefix, prefix[:-1] + "0" if prefix else chr(0x10FFFF)),
        ).fetchone():
            revisions[prefix] = head
            if len(revisions) > 100:
                break
    analysis = (
        result.get("impact", result).get("analysis", {})
        if isinstance(result.get("impact", result), dict)
        else {}
    )
    gaps = list(result.get("gaps") or analysis.get("warnings", []))
    if result.get("truncated"):
        gaps.append("truncated")
    if result.get("unknown_nodes") and "unknown_start" not in gaps:
        gaps.append("unknown_start")
    if isinstance(result.get("parse_errors"), int) and result.get("parse_errors"):
        gaps.append("parse_errors")
    if result.get("search_incomplete"):
        gaps.extend(g for g in result["search_incomplete"] if g not in gaps)
    if not revisions:
        gaps.append("revisions_unavailable")
    generation = token(db)
    if not generation:
        gaps.append("refresh_for_generation")
    gaps.append("visible_index_only")
    return Snapshot(
        coverage=coverage(metadata, restricted),
        generation=generation,
        indexed_at=metadata.get("refreshed_at"),
        analyzed_at=datetime.now(timezone.utc).isoformat(),
        revisions=dict(sorted(revisions.items())[:100]),
        revisions_truncated=len(revisions) > 100,
        working_tree=analysis.get("working_tree", "unchecked"),
        baseline=result.get("comparison_baseline"),
        limitations=gaps,
    )


def annotate(
    db: sqlite3.Connection,
    result: dict[str, Any],
    budget: int | None = None,
    *,
    cited_paths: Iterable[str] | None = None,
) -> None:
    for key in ("evidence", "relationships", "potential_conflicts"):
        for row in result.get(key) or ():
            if isinstance(row, dict) and "relation" in row and isinstance(row.get("target"), str):
                row["quality"] = (
                    "Inferred"
                    if row.get("provenance") == "inferred"
                    else quality(row["relation"], row["target"])
                )
    info = snapshot(db, result, cited_paths=cited_paths)
    result["snapshot_info"] = info
    if budget is not None:
        # Keep the 1.x byte ceiling, retaining decision counts even in a tiny response.
        if len(json.dumps(result)) > budget and info["revisions"]:
            info["revisions"] = {}
            info["revisions_truncated"] = True
        while len(json.dumps(result)) > budget and result["items"]:
            result["items"].pop()
            result["omitted"] += 1
        if len(json.dumps(result)) > budget:
            result["snapshot_info"] = {k: info.get(k) for k in ("generation", "analyzed_at", "working_tree")}
            result["scope"] = "Limited. Check index_status."
