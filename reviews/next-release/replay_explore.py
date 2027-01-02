"""Compare ordinary and specialized scoped lookups in fresh, disposable readers.

Run from this checkout with the optional language dependencies. This uses the
same grants in both arms. The reference removes only the extra temporary view
on a fresh connection, leaving the original restricted bindings view in place.
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import closing
from itertools import product
from pathlib import Path
from statistics import median
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from benchmarks.benchmark_team import subscriber
from contextvoyage import engine, graph, relations

TOOL = "contextvoyage_explore"
QUESTIONS = {
    "subscriber": dict(query="Who consumes order.cancelled?"),
    "action": dict(query="Where do we release the event?"),
    "caller": dict(query="Who calls net_fee?"),
    "sites": dict(query="order.cancelled", sites="consumers"),
}
TEAMS = 55


def build(root, database):
    for i in range(TEAMS):
        team = f"team{i}"
        for name in ("open", "open2"):
            files = root / team / name
            files.mkdir(parents=True)
            (files / "run.py").write_text(subscriber(team))
            (files / "CODEOWNERS").write_text(f"* @shop/{team}\n")
            (files / "fees.py").write_text("def net_fee(value):\n    return value - 1\n")
            (files / "use.py").write_text(
                f"from {name}.fees import net_fee as cost\ndef submit(amount):\n    return cost(amount)\n"
            )
            for j in range(10):
                (files / f"extra{j}.py").write_text(
                    f'def unrelated_{j}(x):\n    broker.publish("other.{j}",x)\n'
                )
    with closing(sqlite3.connect(database)) as db:
        result = engine.index(db, root, code=True, region_chunks=True)
        assert not result["errors"]
        return result["reindexed"]


def measure(database, folder, request, source, fast):
    tools = {TOOL}
    if source:
        tools.add("file_at")
    start = perf_counter_ns()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        engine.require_current_index(db)
        graph.restrict(db, [folder])
        # Both arms include the same connection and grant setup. Exclude the
        # control-only operation of disabling the extra view from both clocks.
        ready = perf_counter_ns() - start
        if not fast:
            db.execute("DROP VIEW temp.path_bindings")
        assert relations.path_bindings(db) == ("temp.path_bindings" if fast else "bindings")
        start = perf_counter_ns()
        answer = engine.dispatch(db, request, granted_tools=tools)
    elapsed = perf_counter_ns() - start
    assert "error" not in answer and not answer["result"].get("isError")
    packet = json.loads(answer["result"]["content"][0]["text"])
    assert packet["snapshot_info"].pop("analyzed_at")
    assert packet["source"] == ("indexed" if source else "omitted")
    assert source or not packet["snippets"]
    for field in ("snippets", "matches", "evidence", "ownership", "suggested_tests"):
        for row in packet.get(field, ()):
            assert row["path"].startswith(folder + "/")
            for site in row.get("citations", ()):
                assert site["path"].startswith(folder + "/")
    return packet, (ready + elapsed) / 1e6


def describe(values):
    return dict(
        n=len(values),
        p50_ms=round(median(values), 4),
        p95_ms=round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 4),
    )


def run(database):
    cases = {}
    statuses = Counter()
    for depth, name in product(("folder", "nested", "missing"), QUESTIONS):
        timers = {False: [], True: []}
        for index, source in product(range(TEAMS), (False, True)):
            folder = dict(folder=f"team{index}", nested=f"team{index}/open", missing=f"unknown{index}")[depth]
            request = dict(
                jsonrpc="2.0",
                id=index,
                method="tools/call",
                params=dict(name=TOOL, arguments=QUESTIONS[name]),
            )
            first = bool((index + int(source)) % 2)
            pair = []
            for fast in (first, not first):
                packet, elapsed = measure(database, folder, request, source, fast)
                pair.append(packet)
                timers[fast].append(elapsed)
            assert pair[0] == pair[1], (depth, name, index, source)
            data = pair[0]
            if depth == "missing":
                assert not data["matches"] and not data["evidence"] and not data.get("ownership")
            elif name == "sites":
                expected = [
                    (folder if depth == "nested" else folder + "/" + sub) + "/run.py:1"
                    for sub in (["open"] if depth == "nested" else ["open", "open2"])
                ]
                assert [row["at"] for row in data["sites"]] == expected
            elif name == "caller" and depth == "nested":
                assert (folder + "/use.py", 3) in [(e["path"], e["line"]) for e in data["evidence"]]
            elif name in ("subscriber", "action"):
                assert data["matches"]
            if depth != "missing" and name != "sites":
                assert {owner for row in data["ownership"] for owner in row["owners"]} == {
                    f"team:shop/team{index}"
                }
            statuses[data["status"]] += 1
        cases[depth + "_" + name] = dict(general=describe(timers[False]), specialized=describe(timers[True]))
    return dict(cases=cases, statuses=statuses, pairs=sum(statuses.values()))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to verify results.")
    with tempfile.TemporaryDirectory() as name:
        base = Path(name).resolve()
        path = base / "index.sqlite"
        files = build(base / "workspaces", path)
        print(json.dumps(dict(files=files, teams=TEAMS, **run(path)), indent=2))
