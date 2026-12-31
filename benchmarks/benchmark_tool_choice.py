"""Offline first-tool selection with the pinned local sentence encoder and live MCP lists."""

import json
import sqlite3
from contextlib import closing

from contextvoyage import engine, semantic

# Labels are only consulted after selection.
QUESTIONS = (
    ("Which files are indexed under the source directory?", "list_files"),
    ("How current is my snapshot?", "index_status"),
    ("Give me the high level architecture of this workspace", "workspace_report"),
    ("Find the declaration for the sorting routine", "list_symbols"),
    ("Where do we count bits?", "locate_code"),
    ("Locate this stack frame mergesort.py:17", "locate_code"),
    ("Search for this literal text in the source", "search_code"),
    ("Read lines from the file at the given revision", "file_at"),
    ("What caused the failure on this trace?", "diagnose_incident"),
    ("What tests and callers could be affected?", "impact_summary"),
    ("Review the changes in these two files", "review_change"),
    ("Follow this graph node to its immediate dependencies", "expand_node"),
)


def choose(questions, tools):
    if not tools:
        return [None] * len(questions)
    descriptions = semantic.encode(
        [tool["name"].replace("_", " ") + " " + tool["description"] for tool in tools]
    )
    scores = semantic.encode(questions) @ descriptions.T
    return [tools[i]["name"] for i in scores.argmax(axis=1)]


def measure():
    results = {}
    with closing(sqlite3.connect(":memory:")) as db:
        for mode, allowed in (
            ("full", None),
            ("compact", None),
            ("restricted", {"list_files", "index_status", "locate_code"}),
        ):
            reply = engine.dispatch(
                db,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                compact=mode != "full",
                granted_tools=allowed,
            )
            tools = reply["result"]["tools"]
            selected = choose([q for q, _ in QUESTIONS], tools)
            if allowed and not set(selected) <= allowed:
                raise ValueError("Selected an unavailable tool")
            eligible = [
                choice == gold
                for choice, (_, gold) in zip(selected, QUESTIONS)
                if allowed is None or gold in allowed
            ]
            results[mode] = {
                "correct": sum(eligible),
                "eligible": len(eligible),
                "unavailable": len(QUESTIONS) - len(eligible),
                "choices": selected,
            }
    return results


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
