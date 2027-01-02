"""Check source retrieval, retention and changing grants on a small generated index."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from contextvoyage import engine, gateway


def exercise(base):
    uid = os.geteuid()
    root, policy, log = base / "sample", base / "policy", base / "audit"
    database = base / "index"
    database.touch(mode=0o600)
    policy.touch(mode=0o600)
    sources = {
        "calendar": "fun weekStart(day: Int): Int = day + 1",
        "billing": "fun cost(d: Int): Int = weekStart(d) + 31",
        "returns": "fun refund(d: Int): Int = weekStart(d) + 47",
    }
    for folder, body in sources.items():
        package = root / folder
        package.mkdir(parents=True)
        (package / "Client.kt").write_text(body + "\n")
    all_tools = ["contextvoyage_explore", "search_code", "file_at"]
    observations = []

    def build(code):
        with closing(sqlite3.connect(database)) as db:
            result = engine.index(db, root, code=code, region_chunks=code)
            assert not result["errors"]

    def grant(folders, tools=all_tools):
        policy.write_text(json.dumps({"users": {str(uid): {"folders": folders, "tools": tools}}}))

    def call(what, tool, outcome="ok", **arguments):
        request = {
            "jsonrpc": "2.0",
            "id": len(observations) + 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        reply = gateway.authorized(database, policy, log, uid, request)
        event = json.loads(log.read_text().splitlines()[-1])
        assert event["outcome"] == outcome and event["tool"] == tool, (what, event["outcome"])
        raw = json.dumps(reply)
        assert not any(denied in raw for denied in ["returns/", "refund(", "+ 47"])
        observations.append({"check": what, "tool": tool, "outcome": outcome})
        if outcome == "ok":
            return json.loads(reply["result"]["content"][0]["text"])
        assert "untrusted_lines" not in raw and "+ 31" not in raw
        if outcome == "denied":
            assert reply["error"]["message"] == "Access denied"
        else:
            assert reply["result"]["isError"]
        return None

    scope = ["calendar", "billing"]
    query = {"query": "weekStart", "strategy": "literal", "limit": 4}
    grant(scope)
    build(False)
    call("source_off", "search_code", "error", **query)
    build(True)
    detail = call("unresolved", all_tools[0], query="Who calls weekStart?")
    assert {"call_path_unverified", "kotlin_typed_calls_unavailable"} <= set(detail["gaps"])
    results = call("two_folders", "search_code", **query)
    matches = {row["path"]: row for row in results["matches"]}
    assert set(matches) == {"calendar/Client.kt", "billing/Client.kt"}
    target = matches["billing/Client.kt"]
    args = {"path": target["path"], "revision_id": target["digest"], "line": target["line"], "count": 8}
    assert call("digest_read", "file_at", **args)["untrusted_lines"][0] == sources["billing"]
    call("wrong_digest", "file_at", "error", **dict(args, revision_id="0" * 64))
    grant(["calendar"])
    remaining = call("folder_removed", "search_code", **query)
    assert [x["path"] for x in remaining["matches"]] == ["calendar/Client.kt"]
    call("old_file_after_removal", "file_at", "error", **args)
    grant(scope, all_tools[:-1])
    detail = call("no_read_permission", all_tools[0], query="Who calls weekStart?")
    assert not detail.get("snippets")
    same = call("search_only", "search_code", **query)
    assert same["matches"] == results["matches"] and not same["truncated"]
    assert same["snapshot_info"]["generation"] == results["snapshot_info"]["generation"]
    assert same["snapshot_info"]["coverage"]["scope"] == "granted_index"
    call("read_revoked", "file_at", "denied", **args)
    grant(scope, all_tools[:1])
    call("explore_only", "search_code", "denied", **query)
    grant(scope)
    (root / "billing" / "Client.kt").write_text("fun cost(d: Int): Int = d\n")
    build(True)
    call("old_digest_after_refresh", "file_at", "error", **args)
    updated = call("folder_restored_after_edit", "search_code", **query)
    assert updated["matches"] == remaining["matches"] and not updated["truncated"]
    assert updated["snapshot_info"]["generation"] != same["snapshot_info"]["generation"]
    build(False)
    call("retention_removed", "search_code", "error", **query)
    call("previous_retained_file", "file_at", "error", **args)
    audits = log.read_text().splitlines()
    assert len(audits) == len(observations)
    assert not any("weekStart" in row or "Client.kt" in row for row in audits)
    return {"observations": observations, "reconciled": len(audits)}


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use an interpreter with assertions enabled")
    with TemporaryDirectory() as directory:
        print(json.dumps(exercise(Path(directory).resolve()), indent=2))
