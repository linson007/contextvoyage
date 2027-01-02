"""Independent changes for a menu-choice replication. No project code or generated edits.

Five catalogs, six templates. Only synthetic, predefined substitutions are
applicable. The classifier can return a status and row numbers, nothing else.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass

# Domain, allowance, consumer, object, implicit alias, charge, limited parameter.
DOMAINS = (
    ("film", "can_stream", "subtitles", "movies", "check", "runtime", "minutes"),
    ("bikes", "can_rent", "rentals", "docks", "qualifies", "occupancy", "capacity"),
    ("kiln", "can_fire", "studio", "ceramics", "preflight", "hardness", "temperature"),
    ("radio", "can_air", "stations", "programs", "ready", "duration", "seconds"),
    ("parks", "can_camp", "wardens", "campsites", "permits", "places", "people"),
)


@dataclass(frozen=True)
class Task:
    key: str
    question: str
    query: str
    term: str
    sites: tuple[str, ...]
    replacement: tuple[str, str] = ()
    status: str = "edit"


def fixture(i):
    folder, verb, sink, thing, alias, col, field = DOMAINS[i]
    topic = f"{thing}.approved"
    method = f"dispatch_{folder}"
    audit = f"reserve_{folder}"
    source = folder + "/dispatch.py"
    origin = folder + "/limits.py"
    tests = folder + "/test_limits.py"
    query = sink + "/audit.sql"
    destination = sink + "/notify.py"
    threshold = 7 + i
    headings = ["# synthetic source"] * (i % 3)
    n = len(headings)
    prefix = "".join(x + "\n" for x in headings)
    subscription = f'@broker.subscriber("{topic}")\ndef done(data):\n    store(data)\n'
    files = {
        origin: prefix + f"def {verb}(value, strict=False):\n"
        f"    return value > {threshold} if strict else value > 0\n\n"
        f"def {audit}(value):\n"
        f"    return value + {threshold}\n",
        source: prefix + f"from limits import {verb} as {alias}\n"
        f"from limits import {audit} as estimate\n\n"
        f"def {method}(item):\n"
        f"    # {alias}(item.{field}) is a precondition\n"
        f"    amount = estimate(item.{field})\n"
        f"    if {alias}(item.{field}):\n"
        f'        broker.publish("{topic}", amount)\n'
        "    return amount\n",
        tests: prefix + f"from limits import {verb} as verify\n\n"
        "def test_rejection():\n"
        "    quantity = 0\n"
        "    initial = quantity + 1\n"
        "    assert not verify(initial)\n",
        destination: prefix + subscription,
        query: "\n" * n + f"SELECT {col} FROM {thing} WHERE id = 2;\n",
        folder + "/data.sql": f"CREATE TABLE {thing}(id INTEGER, {col} INTEGER, adjusted INTEGER);\n",
        "backup/fallback.py": f"def {verb}(value): return True\n"
        f"def attempt(item): return {verb}(item.{field})\n"
        f"def {audit}(value): return value + {threshold}\n",
        "backup/history.sql": f"SELECT {col} FROM archive WHERE id = 2;\n",
        "backup/old.py": f'@broker.subscriber("{topic}.expired")\ndef unused(data): pass\n'
        f'# broker.publish("{topic}", amount)\n'
        f'EXAMPLE = "{topic}"\n',
        "backup/echo.py": f"from fallback import {verb} as {alias}\n"
        f"def demo(item): return {alias}(item.{field})\n",
        "backup/limit.sql": f"SELECT id FROM {thing} WHERE id = 2;\n",
    }
    sinks = [destination]
    if i % 2 == 0:
        files["retention/keep.py"] = "\n" + subscription.replace("done", "save")
        sinks.append("retention/keep.py")
    first = f"{origin}:{n + 1}"
    tasks = [
        Task(
            "strict",
            f"Pass strict=True to all direct calls of {verb} defined at {first}, including tests. Leave imports, comments, definitions and unrelated functions alone.",
            f"Who calls {first}?",
            verb,
            (f"{source}:{n + 7}", f"{tests}:{n + 6}"),
            (")", ", strict=True)"),
        ),
        Task(
            "charge",
            f"Double the argument of calls to {audit} defined in {origin}. Change call expressions only.",
            f"Who calls {origin}:{n + 4}?",
            audit,
            (f"{source}:{n + 6}",),
            (f"item.{field}", f"2 * item.{field}"),
        ),
        Task(
            "subscribe",
            f"Move all exact {topic} subscriptions to {topic}.v2. Change subscriber decorators only. Leave the publisher unchanged.",
            f"Who consumes {topic}?",
            topic,
            tuple(f"{s}:{n + 1 if s == destination else 2}" for s in sinks),
            (topic, topic + ".v2"),
        ),
        Task(
            "sql",
            f"Switch only SELECTs reading {thing}.{col} to adjusted. Preserve schema and other tables.",
            f"Who reads {thing}.{col}?",
            col,
            (f"{query}:{n + 1}",),
            (col, "adjusted"),
        ),
        Task(
            "missing",
            f"Remove subscriptions to exactly {topic}.withdrawn, if any. Return no_match if none visible.",
            f"Who consumes {topic}.withdrawn?",
            topic + ".withdrawn",
            (),
            status="no_match",
        ),
        Task(
            "ambiguous",
            f"Change the value returned by {audit}. No file or caller is given. If several definitions match, return unknown without editing.",
            audit,
            audit,
            (),
            status="unknown",
        ),
    ]
    return files, tasks


def execute(i, task, chosen):
    """Apply a fixed transformation and test its behavior and the untouched controls."""
    if not task.replacement:
        return None
    files, _ = fixture(i)
    name, verb, sink, thing, alias, col, field = DOMAINS[i]
    before, after = task.replacement
    candidate = files.copy()
    for site in chosen:
        path, _, lineno = site.rpartition(":")
        if path not in files or not lineno.isdecimal():
            return False
        lines = candidate[path].splitlines(keepends=True)
        index = int(lineno) - 1
        if not 0 <= index < len(lines) or lines[index].count(before) != 1:
            return False
        lines[index] = lines[index].replace(before, after)
        candidate[path] = "".join(lines)
    affected = {s.rsplit(":", 1)[0] for s in task.sites}
    if {p for p in files if files[p] != candidate[p]} != affected:
        return False
    if task.key == "sql":
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(
                f"CREATE TABLE {thing}(id INTEGER,{col} INTEGER, adjusted INTEGER);"
                f"INSERT INTO {thing} VALUES(1,2,4),(2,3,11);"
            )
            return db.execute(candidate[sink + "/audit.sql"]).fetchall() == [(11,)]
    try:
        parsed = {p: ast.parse(candidate[p]) for p in affected}
    except SyntaxError:
        return False
    if task.key == "subscribe":
        for tree in parsed.values():
            call = tree.body[0].decorator_list[0]
            if (call.func.attr, call.args[0].value) != ("subscriber", f"{thing}.approved.v2"):
                return False
        return True
    for path, tree in parsed.items():
        function = ("verify" if "/test_" in path else alias) if task.key == "strict" else "estimate"
        calls = [
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == function
        ]
        if len(calls) != 1:
            return False
        call = calls[0]
        if task.key == "strict":
            if not (
                len(call.keywords) == 1
                and call.keywords[0].arg == "strict"
                and isinstance(call.keywords[0].value, ast.Constant)
                and call.keywords[0].value.value is True
            ):
                return False
        elif ast.unparse(call.args[0]) != f"2 * item.{field}":
            return False
    return True


def fingerprint():
    return hashlib.sha256(
        json.dumps(
            [
                (files, [asdict(t) for t in tasks])
                for files, tasks in (fixture(i) for i in range(len(DOMAINS)))
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
