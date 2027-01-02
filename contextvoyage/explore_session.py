"""Opt-in prompt reduction for an in-memory Explore client. No authorization or response cache."""

from __future__ import annotations

import hashlib
import json
import re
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


def _stable(answer):
    info = {k: v for k, v in answer["snapshot_info"].items() if k != "analyzed_at"}
    return _digest(dict(answer, snapshot_info=info))


_SITE_ACTIONS = {
    "callers": "Invocations. Supply the declaration as file:line if given, else the function name.",
    "publishers": "Lines sending an event. Supply the original topic.",
    "consumers": "Lines subscribing to an event. Supply the original topic.",
    "readers": "SQL reads. Supply table.column, or column:database/table.column when the database is known.",
    "writers": "SQL writes. Supply table.column, or column:database/table.column when the database is known.",
}


class SiteForm:
    """Offer only known relationships advertised by this session's Explore tool.

    The model may supply an identifier and a role. The host retains control of
    the actual tool, permissions, budget and snippet policy. No I/O occurs here.
    """

    def __init__(self, tool: dict[str, Any]):
        fields = {"query", "source", "sites", "max_bytes", "limit"}
        try:
            schema = tool["inputSchema"]
            props = schema["properties"]
            advertised = props["sites"]["enum"]
            sources = props["source"]["enum"]
            supported = (
                tool["name"] == "contextvoyage_explore"
                and schema["type"] == "object"
                and isinstance(advertised, list)
                and isinstance(sources, list)
                and "none" in sources
                and isinstance(schema["required"], list)
                and set(schema["required"]) <= fields
                and all(props[k]["type"] == "string" for k in ("query", "source", "sites"))
                and props["query"].get("maxLength", 180) >= 180
                and all(
                    props[k]["type"] == "integer"
                    and props[k].get("minimum", n) <= n <= props[k].get("maximum", n)
                    for k, n in (("limit", 8), ("max_bytes", 16384))
                )
            )
        except (KeyError, TypeError, AttributeError):
            supported = False
        if not supported:
            raise ValueError("This Explore tool does not support exact relationship requests.")
        self._roles = tuple(role for role in _SITE_ACTIONS if role in advertised)
        self._sources = tuple(value for value in ("none", "auto") if value in sources)
        if not self._roles:
            raise ValueError("No supported relationships were advertised.")

    @property
    def actions(self) -> dict[str, str]:
        return {role: _SITE_ACTIONS[role] for role in self._roles}

    @property
    def schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": list(self._roles)},
                "query": {"type": "string", "minLength": 1, "maxLength": 180},
            },
            "required": ["action", "query"],
            "additionalProperties": False,
        }

    def arguments(self, request: dict[str, Any], *, source: str = "none") -> dict[str, Any]:
        from contextvoyage.agent_sites import check_target

        if not isinstance(request, dict) or request.keys() != {"action", "query"}:
            raise ValueError("Expected one action and one query.")
        role, literal = request["action"], request["query"]
        if role not in self._roles or source not in self._sources:
            raise ValueError("Check the advertised relationship and source policy.")
        if (
            not isinstance(literal, str)
            or not re.fullmatch(r"[\w$][\w.$#:/-]{0,179}", literal)
            or ".." in literal
        ):
            raise ValueError("Use a single identifier.")
        check_target(literal, role)
        return dict(query=literal, sites=role, source=source, limit=8, max_bytes=16384)


@dataclass(frozen=True)
class EditScope:
    """Local review preference, applied only *after* the server has authorized a read."""

    protected: tuple[str, ...]

    def __post_init__(self):
        if not isinstance(self.protected, (tuple, list)) or not self.protected:
            raise ValueError("Supply a nonempty list of indexed files or folders.")
        paths = set()
        for raw in self.protected:
            if not isinstance(raw, str) or any(c in raw for c in "*?[]"):
                raise ValueError("Use literal files or folders, without patterns.")
            path = raw.removesuffix("/")
            self._validate(path)
            paths.add(path)
        object.__setattr__(self, "protected", tuple(sorted(paths)))

    @staticmethod
    def _validate(path):
        if (
            not isinstance(path, str)
            or not path.isprintable()
            or "\\" in path
            or re.match(r"^(?:[a-zA-Z]:|~)", path)
            or any(part in ("", ".", "..") for part in path.split("/"))
        ):
            raise ValueError("Use an exact, relative indexed path.")

    def allows(self, path: str) -> bool:
        self._validate(path)
        return not any(path == p or path.startswith(p + "/") for p in self.protected)


@dataclass(frozen=True)
class SiteChoices:
    """Keep the authorized answer on the host. Give a model only numbered relationship lines."""

    message: dict[str, Any]
    _signature: bytes
    _positions: tuple[int, ...]
    _scope: EditScope | None

    @classmethod
    def from_answer(cls, answer: dict[str, Any], *, scope: EditScope | None = None) -> SiteChoices:
        if scope is not None and not isinstance(scope, EditScope):
            raise ValueError("Use a host-provided EditScope.")
        try:
            return cls._parse(answer, scope)
        except (KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError("Invalid relationship answer.") from exc

    @classmethod
    def _parse(cls, answer, scope):
        info = answer["snapshot_info"]
        if (
            answer["intent"] not in _SITE_ACTIONS
            or not isinstance(answer["sites"], list)
            or not isinstance(answer["evidence"], list)
            or not isinstance(answer["gaps"], list)
            or "generation" not in info
            or not isinstance(info["coverage"], dict)
        ):
            raise ValueError("Request Explore with an exact sites role and snapshot information.")
        message = {
            k: answer[k]
            for k in ("intent", "status", "scope", "truncated", "gaps", "source", "next_step")
            if k in answer
        }
        message["coverage"] = info["coverage"]
        message["working_tree"] = info["working_tree"]
        message["limitations"] = info.get("limitations", [])
        message["rows"] = []
        if (
            answer["status"] != "matched"
            or answer["truncated"] is not False
            or answer.get("budget_limited")
            or not info["generation"]
            or not isinstance(info["generation"], str)
            or info["working_tree"] not in ("cited_files_checked", "unchecked")
            or answer["source"] not in ("indexed", "omitted", "not_retained")
            or set(answer["gaps"]).intersection(
                {"working_tree_changed", "stale_repositories", "uncertain_repositories", "budget_limited"}
            )
        ):
            return cls(message, b"", (), scope)
        if not 1 <= len(answer["sites"]) <= 8:
            raise ValueError("Invalid site count.")
        positions = []
        seen = set()
        used = set()
        lines = {}
        if answer["source"] == "indexed":
            for snippet in answer["snippets"]:
                for line, text in enumerate(snippet["untrusted_lines"], snippet["line"]):
                    lines[snippet["path"], line, snippet["digest"]] = text
        for index, site in enumerate(answer["sites"], 1):
            refs = site["evidence"]
            if (
                type(site["id"]) is not int
                or site["id"] != index
                or type(site["test_hint"]) is not bool
                or not isinstance(refs, list)
                or not refs
                or any(type(i) is not int or not 0 <= i < len(answer["evidence"]) for i in refs)
                or len(set(refs)) != len(refs)
                or used.intersection(refs)
            ):
                raise ValueError("Invalid site reference.")
            used.update(refs)
            edges = [answer["evidence"][i] for i in refs]
            citations = {(e["path"], e["line"], e["digest"]) for e in edges}
            if len(citations) != 1 or any(type(e["line"]) is not int or e["line"] < 1 for e in edges):
                raise ValueError("Inconsistent site evidence.")
            key = citations.pop()
            EditScope._validate(key[0])
            if (
                site["at"] != f"{key[0]}:{key[1]}"
                or site["at"] in seen
                or not re.fullmatch("[a-f0-9]{64}", key[2])
            ):
                raise ValueError("Inconsistent site reference.")
            seen.add(site["at"])
            if scope is not None and not scope.allows(key[0]):
                continue
            positions.append(index - 1)
            row = dict(id=len(positions), at=site["at"], test_hint=site["test_hint"])
            row["relations"] = sorted({e["relation"] for e in edges})
            row["quality"] = sorted({e["quality"] for e in edges})
            if any(e.get("conditional") for e in edges):
                row["conditional"] = True
            if key in lines:
                row["untrusted_line"] = lines[key]
            message["rows"].append(row)
        if len(used) != len(answer["evidence"]):
            raise ValueError("Incomplete site references.")
        if scope is not None:
            message["protected_omitted"] = len(answer["sites"]) - len(positions)
            if not positions and message["protected_omitted"]:
                message.update(
                    status="protected_only",
                    next_step="No eligible lines. Ask the developer to review the protected paths.",
                )
        return cls(message, _stable(answer), tuple(positions), scope)

    def resolve(
        self,
        selected: list[int],
        read: Callable[[], dict[str, Any]],
        *,
        scope: EditScope | None = None,
    ) -> list[dict[str, Any]]:
        """Reauthorize on every selection. Return fresh evidence only, never a write action."""
        if self._scope != scope:
            raise ValueError("Edit scope changed. Request fresh choices.")
        if not self._signature or not isinstance(selected, list) or not 1 <= len(selected) <= 8:
            raise ValueError("Choose one or more visible sites.")
        if any(type(i) is not int for i in selected) or len(set(selected)) != len(selected):
            raise ValueError("Choose unique integer row IDs.")
        fresh = read()
        if (
            not isinstance(fresh, dict)
            or not isinstance(fresh.get("snapshot_info"), dict)
            or _stable(fresh) != self._signature
        ):
            raise ValueError("Evidence changed. Request fresh choices.")
        if any(not 1 <= i <= len(self._positions) for i in selected):
            raise ValueError("Unknown row ID.")
        return [
            fresh["evidence"][ref]
            for i in selected
            for ref in fresh["sites"][self._positions[i - 1]]["evidence"]
        ]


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
        digest = _stable(answer)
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
