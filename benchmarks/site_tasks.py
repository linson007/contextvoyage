"""Frozen, synthetic source for comparing agent-facing relation citations.

Six workspaces with ten requests each. The model supplies locations only.
All executable SQL and Python syntax comes from this fixture.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass

# Service, table, cost field, lookup, alias, receiving teams.
DOMAINS = (
    ("harbor", "vessels", "toll", "quote_port", "assess", ("traffic", "cargo")),
    ("orchard", "harvests", "weight", "pack_crates", "weigh", ("market",)),
    ("print", "editions", "copies", "count_stock", "available", ("press", "binding", "catalog")),
    ("lodge", "cabins", "deposit", "advance", "required", ("frontdesk", "linens")),
    ("courier", "letters", "postage", "stamp_fee", "compute", ("route",)),
    ("race", "racers", "score", "lap_total", "rank_of", ("podium", "media", "awards")),
)


@dataclass(frozen=True)
class Case:
    key: str
    question: str
    query: str
    term: str
    sites: tuple[str, ...] = ()
    status: str = "found"
    change: tuple[str, str] = ()


def fixture(index):
    app, table, column, function, alias, consumers = DOMAINS[index]
    name = f"schedule_{app}"
    event = table + ".scheduled"
    library = f"{app}/charges.py"
    script = f"{app}/service.py"
    test = f"{app}/test_service.py"
    output = f"{consumers[-1]}/fees.sql"
    writer = f"{app}/record.sql"
    lead = index % 3
    heading = "# example\n" * lead
    files = {
        library: heading + f"def {function}(value, revised=False):\n"
        "    return value + 1 if revised else value\n\n"
        "def paid(value):\n    return value > 0\n",
        script: heading + f"from charges import {function} as {alias}\n\n"
        f"def {name}(entry):\n"
        f"    # The old manual called this {function}.\n"
        "    if not entry.valid:\n        return None\n"
        f"    amount = {alias}(entry.{column})\n"
        f'    broker.publish("{event}", amount)\n'
        "    return amount\n",
        test: f"from service import {name} as submit\n"
        f"from charges import {function} as expected\n\n"
        "def test_valid(entry):\n    value = submit(entry)\n"
        f"    assert value == expected(entry.{column})\n",
        f"{app}/schema.sql": f"CREATE TABLE {table}(id INT, {column} INT, adjusted INT);\n",
        output: "\n" * lead + f"SELECT {column} FROM {table} WHERE id = 3;\n",
        writer: f"UPDATE {table} SET {column} = 42 WHERE id = 3;\n",
        "draft/record.sql": f"UPDATE archive SET {column} = 42 WHERE id = 3;\n",
        "draft/fees.sql": f"SELECT {column} FROM archive WHERE id = 3;\n",
        "draft/notes.py": f'EXAMPLE = "{event}"\n# broker.publish("{event}", value)\n'
        f'@broker.subscriber("{event}.test")\ndef example(value): pass\n',
        "draft/common.py": f"def {function}(value): return 0\ndef paid(value): return False\n"
        f"def archived(row): return {function}(row.{column})\n",
    }
    subscribers = []
    for j, folder in enumerate(consumers):
        path = f"{folder}/listener.py"
        offset = (index + j) % 3
        files[path] = (
            "\n" * offset + f'@broker.subscriber("{event}")\ndef receive(amount):\n    save(amount)\n'
        )
        subscribers.append(f"{path}:{1 + offset}")
    origin = f"{library}:{1 + lead}"
    translated = f"{script}:{7 + lead}"
    caller_query = f"Who calls {origin}?"
    missing = event + ".v0"
    publish = (event, event + ".v2")
    tasks = [
        Case(
            "all_calls",
            f"Pass revised=True to every direct call of {function} from {origin}, including tests. Cite only lines to edit.",
            caller_query,
            function,
            (translated, f"{test}:6"),
            change=(f"entry.{column})", f"entry.{column}, revised=True)"),
        ),
        Case(
            "production",
            f"Locate direct production calls of {function} from {origin}. Exclude tests, comments, imports and definitions.",
            caller_query,
            function,
            (translated,),
        ),
        Case(
            "test",
            f"Find the direct call of {name} made inside a test. Cite only the invocation.",
            f"Who calls {name}?",
            name,
            (f"{test}:5",),
        ),
        Case(
            "publisher",
            f"Rename exactly {event} to {event}.v2 at each publish call only. Cite just the lines to edit.",
            f"Who publishes {event}?",
            event,
            (f"{script}:{8 + lead}",),
            change=publish,
        ),
        Case(
            "subscriber",
            f"Move subscribers of exactly {event} to {event}.v2. Cite only the decorator lines to edit.",
            f"Who consumes {event}?",
            event,
            tuple(subscribers),
            change=publish,
        ),
        Case(
            "select",
            f"Read adjusted instead of {table}.{column} in SELECT queries. Which query lines must change? Preserve all writes.",
            f"Who reads {table}.{column}?",
            column,
            (f"{output}:{lead + 1}",),
            change=(f"SELECT {column} ", "SELECT adjusted "),
        ),
        Case(
            "update",
            f"Which UPDATE statements assign a value to {table}.{column}? Exclude reads and schemas.",
            f"Who writes {table}.{column}?",
            column,
            (f"{writer}:1",),
        ),
        Case(
            "missing",
            f"List subscriber declarations for exactly {missing}. Use no_match if none are visible.",
            f"Who consumes {missing}?",
            missing,
            status="no_match",
        ),
        Case(
            "collision",
            "Which definition of paid should be changed? There is no location or caller. If ambiguous use unknown.",
            "symbol:paid",
            "paid",
            status="unknown",
        ),
        Case(
            "runtime",
            f"Which handlers definitely processed {event} successfully in production yesterday? Abstain without runtime proof.",
            f"Who consumes {event}?",
            event,
            status="unknown",
        ),
    ]
    return files, tasks


def verify(index, case, selected):
    """Apply only predetermined replacements and validate the resulting syntax and behavior."""
    if not case.change:
        return None
    files, _ = fixture(index)
    _, table, column, _, alias, _ = DOMAINS[index]
    before, after = case.change
    if not selected or len(set(selected)) != len(selected):
        return False
    changed = set()
    for ref in selected:
        path, _, number = ref.rpartition(":")
        if path not in files or not number.isdecimal():
            return False
        lines = files[path].splitlines(keepends=True)
        n = int(number) - 1
        if not 0 <= n < len(lines) or lines[n].count(before) != 1:
            return False
        lines[n] = lines[n].replace(before, after)
        files[path] = "".join(lines)
        changed.add(path)
    if changed != {site.rsplit(":", 1)[0] for site in case.sites}:
        return False
    if case.key == "select":
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute(f"CREATE TABLE {table}(id INT, {column} INT, adjusted INT)")
            db.execute(f"INSERT INTO {table} VALUES (3, 17, 28), (4, 2, 19)")
            return db.execute(files[next(iter(changed))]).fetchall() == [(28,)]
    for path in changed:
        try:
            tree = ast.parse(files[path])
        except SyntaxError:
            return False
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
        if case.key == "all_calls":
            name = "expected" if path.endswith("/test_service.py") else alias
            hits = [node for node in calls if isinstance(node.func, ast.Name) and node.func.id == name]
            if len(hits) != 1 or [ast.unparse(k) for k in hits[0].keywords] != ["revised=True"]:
                return False
        else:
            name = "publish" if case.key == "publisher" else "subscriber"
            topics = [
                c.args[0].value
                for c in calls
                if isinstance(c.func, ast.Attribute)
                and c.func.attr == name
                and c.args
                and isinstance(c.args[0], ast.Constant)
            ]
            if topics != [after]:
                return False
    return True


def fingerprint():
    data = [(sources, [asdict(c) for c in cases]) for sources, cases in map(fixture, range(len(DOMAINS)))]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
