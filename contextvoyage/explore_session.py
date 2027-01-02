"""Opt-in prompt reduction for an in-memory Explore client. No authorization or response cache."""

from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class ReadContext:
    """Opaque, non-secret versions from the host. Use None instead if any version is unknown."""

    workspace: str
    grants: str
    retention: str
    edits: str


@dataclass(frozen=True)
class Turn:
    """A freshly authorized answer for the UI and the message to append to the current model context."""

    answer: dict[str, Any]
    message: dict[str, Any]


def _digest(value):
    data = json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).digest()


def brief(answer: dict[str, Any]) -> dict[str, Any]:
    """Render a single authorized Explore answer with path:line sites and shared digests.

    Every reference still has its exact line, role, file digest and source policy.
    Do not index arbitrary text, resolve paths or perform another lookup here.
    """
    references: dict[str, list[dict[str, Any]]] = {}

    def render(value):
        if isinstance(value, list):
            return [render(item) for item in value]
        if not isinstance(value, dict):
            return value
        row = {k: render(v) for k, v in value.items()}
        path = row.get("path")
        if (
            isinstance(path, str)
            and type(row.get("line")) is int
            and "at" not in row
            and isinstance(row.get("digest"), str)
        ):
            at = f"{row.pop('path')}:{row.pop('line')}"
            row = {"at": at, **row}
            references.setdefault(path, []).append(row)
        return row

    result = answer.copy()
    for key in ("matches", "evidence", "suggested_tests", "snippets", "ownership"):
        if key in answer:
            result[key] = render(answer[key])
    digests = {}
    for path, sites in references.items():
        digest = sites[0]["digest"]
        shared = [site for site in sites if site["digest"] == digest]
        # A long dictionary key can cost more than repeating the digest.
        # Include the space saved by folding the original path and line into "at".
        inline = len(json.dumps({"digest": digest}, separators=(",", ":"))) - 1
        saved = len('"path":"","line":0') - len('"at":":0"')
        lookup = len(json.dumps({path: digest}, separators=(",", ":"))) - 1
        if lookup > len(shared) * (inline + saved):
            continue
        digests[path] = digest
        for site in shared:
            del site["digest"]
    return dict(result, file_digests=digests)


def citation_view(answer: dict[str, Any]) -> dict[str, Any]:
    """Index evidence by line for a host that keeps the original Explore answer.

    Use as a navigation aid only. Hosts must resolve citations against the same
    authorized answer before displaying details or proposing a change. Keep
    definitions and suggested tests out of the list of observed relationships.
    """
    info = answer.get("snapshot_info") or {}
    data = {
        key: answer[key]
        for key in (
            "intent",
            "status",
            "gaps",
            "truncated",
            "budget_limited",
            "source",
            "scope",
            "next_step",
            "analysis",
            "snapshot_info",
        )
        if key in answer
    }
    data["view"] = "Indexed relations only. Verify each site in the original response. No runtime proof."
    data["sites"] = []
    if (
        answer.get("status") != "matched"
        or answer.get("intent") in (None, "flow")
        or answer.get("truncated") is not False
        or not info.get("generation")
        or "coverage" not in info
        or not info.get("working_tree")
        or info.get("working_tree") == "changed_or_unavailable"
        or set(answer.get("gaps", ())).intersection(
            {"working_tree_changed", "stale_repositories", "uncertain_repositories", "budget_limited"}
        )
    ):
        data["view"] = (
            "Inspect the full answer for status, path, truncation and freshness before choosing sites."
        )
        return data
    lines = {}
    if answer.get("source") == "indexed":
        for snippet in answer.get("snippets", ()):
            for line, text in enumerate(snippet["untrusted_lines"], snippet["line"]):
                lines[snippet["path"], line, snippet["digest"]] = text
    by_site: dict[tuple, dict[str, Any]] = {}
    for index, edge in enumerate(answer.get("evidence", ())):
        key = edge["path"], edge["line"], edge["digest"]
        if key not in by_site:
            row = {"at": f"{key[0]}:{key[1]}", "links": []}
            if key in lines:
                row["untrusted_line"] = lines[key]
            by_site[key] = row
        link = {
            k: edge[k]
            for k in ("relation", "target", "resolved_target", "quality", "conditional")
            if k in edge
        }
        by_site[key]["links"].append(dict(evidence_index=index, **link))
    data["sites"] = list(by_site.values())
    if not data["sites"]:
        data["view"] = "No relationship lines returned. Inspect matches in the full answer."
    return data


class ExploreSession:
    """Own one instance per conversation. Reset when earlier messages leave the active context.

    The reader must do a live Explore request *every time* and return a pair of
    (answer, ReadContext or None) bound to that same read. Never use credentials
    for version labels. Exceptions purge all references and propagate.
    """

    def __init__(self, read: Callable, *, capacity: int = 32):
        if not 1 <= capacity <= 256:
            raise ValueError("Use a capacity between 1 and 256.")
        self.read = read
        self.capacity = capacity
        self._next = 0
        self._seen: OrderedDict[bytes, tuple[bytes, int]] = OrderedDict()
        self._boundary: bytes | None = None

    def reset(self) -> None:
        self._seen.clear()
        self._boundary = None

    def ask(self, **arguments) -> Turn:
        try:
            answer, context = self.read(**arguments)
            return self._present(arguments, answer, context)
        except Exception:
            self.reset()
            raise

    def _present(self, arguments, answer, context):
        info = answer.get("snapshot_info") or {}
        fields = ("generation", "analyzed_at", "working_tree")
        versions = (
            (context.workspace, context.grants, context.retention, context.edits)
            if isinstance(context, ReadContext)
            else ()
        )
        if (
            not versions
            or not all(isinstance(value, str) and value for value in versions)
            or not all(info.get(key) for key in fields)
            or not answer.get("status")
            or "coverage" not in info
            or info["working_tree"] == "changed_or_unavailable"
            or set(answer.get("gaps", ())).intersection(
                {"working_tree_changed", "stale_repositories", "uncertain_repositories", "budget_limited"}
            )
        ):
            self.reset()
            return Turn(answer, {"answer": answer})
        boundary = _digest([versions, info["generation"]])
        if boundary != self._boundary:
            self.reset()
            self._boundary = boundary
        key = _digest(arguments)
        # Only the evaluation time varies between otherwise identical snapshots.
        stable = {k: v for k, v in info.items() if k != "analyzed_at"}
        digest = _digest(dict(answer, snapshot_info=stable))
        previous = self._seen.pop(key, None)
        if previous and digest == previous[0]:
            self._seen[key] = previous
            return Turn(
                answer,
                {
                    "same_as": previous[1],
                    "status": answer["status"],
                    "gaps": answer.get("gaps", []),
                    "snapshot_info": {k: info[k] for k in (*fields, "coverage", "limitations") if k in info},
                },
            )
        self._next += 1
        self._seen[key] = (digest, self._next)
        if len(self._seen) > self.capacity:
            self._seen.popitem(last=False)
        return Turn(answer, {"id": self._next, "answer": answer})
