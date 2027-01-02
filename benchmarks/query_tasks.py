"""Local edit-selection exercises. No model-generated code is executed.

The tasks provide a change instruction. Only the source coordinates are
chosen by the test model. The host applies a known change in memory and
checks the resulting Python structure or SQLite rows.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass

# Team folder, helper, local binding, table, field, event and downstream folders.
PROJECTS = (
    ("depot", "count_boxes", "pack", "consignments", "bins", "stock.sent", ("labels", "intake")),
    ("stadium", "cap_tickets", "seats", "stands", "capacity", "seat.booked", ("gate",)),
    ("studio", "crop_frame", "trim", "clips", "height", "frame.ready", ("mix", "vault", "queue")),
    ("weather", "scale_rain", "gauge", "stations", "volume", "rain.measured", ("river", "forecast")),
    ("auction", "check_bid", "screen", "lots", "reserve", "lot.closed", ("display",)),
    ("clinic", "book_slot", "arrange", "slots", "duration", "visit.scheduled", ("lobby", "calendar")),
    ("farm", "count_bales", "tally", "fields", "yield_kg", "field.picked", ("mill", "barn", "co_op")),
    ("supply", "index_items", "register", "parts", "units", "order.queued", ("dispatch",)),
)


@dataclass(frozen=True)
class Exercise:
    kind: str
    prompt: str
    sites: tuple[str, ...]
    edit: tuple[str, str] = ()
    status: str = "found"


def project(i):
    team, name, alias, table, field, event, consumers = PROJECTS[i]
    pad = "\n" * (i % 3)
    target = team + "/policy.py"
    handler = team + "/worker.py"
    test = team + "/test_worker.py"
    writer = consumers[0] + "/apply.sql"
    variable = ("value", "quantity", "total", "x")[i % 4]
    files = {
        target: pad + f"def {name}(value, *, strict=False):\n    return max(value, 0) if strict else value\n",
        handler: f"from policy import {name} as {alias}\n\n"
        f"def accept({variable}):\n"
        "    if paused():\n        return\n" + pad + f"    updated = {alias}({variable})\n"
        f'    broker.publish("{event}", updated)\n'
        "    return updated\n",
        test: f"from policy import {name}\n\ndef test_zero():\n    assert {name}(0) == 0\n",
        team + "/schema.sql": f"CREATE TABLE {table} (id INTEGER, {field} INTEGER, checked_value INTEGER);\n",
        writer: pad + f"UPDATE {table} SET {field} = 6 WHERE id = 2;\n",
        consumers[-1] + "/report.sql": f"SELECT {field} FROM {table} ORDER BY id;\n",
        "archive/apply.sql": f"UPDATE legacy SET {field} = 6 WHERE id = 2;\n",
        "archive/worker.py": f"def {name}(value): return value\n"
        f"def audit({variable}): return {name}({variable})\n"
        f'@broker.subscriber("{event}.copy")\ndef archived(value): pass\n',
        "examples/demo.py": f'# broker.subscriber("{event}")\n'
        f"# Run {name} in the current worker.\n"
        f'EXAMPLE = "{event}"\n',
    }
    subscribers = []
    for j, folder in enumerate(consumers):
        path = folder + "/events.py"
        leading = (2 * i + j) % 4
        files[path] = "\n" * leading + f'@broker.subscriber("{event}")\ndef store(value):\n    save(value)\n'
        subscribers.append(f"{path}:{leading + 1}")
    a = i % 3
    control = [
        Exercise(
            "runtime",
            f"Identify exactly which services delivered {event} to users yesterday. Use unknown without runtime evidence.",
            (),
            status="unknown",
        ),
        Exercise(
            "ambiguous",
            f"Update the definition of {name}, but the requester did not specify a module. Use unknown if there is more than one definition.",
            (),
            status="unknown",
        ),
        Exercise(
            "missing_event",
            f"Find every exact subscription decorator for {event}.retry in this checkout. Ignore similar names. Use no_match if absent.",
            (),
            status="no_match",
        ),
        Exercise(
            "missing_column",
            f"Find the SQL lines writing {table}.archived_value in this checkout. Use no_match if absent.",
            (),
            status="no_match",
        ),
    ][i % 4]
    cases = (
        Exercise(
            "caller",
            f"Pass strict=True at every production call of {name} defined in {target}. Cite the invocation lines to edit, excluding imports, tests and other definitions.",
            (f"{handler}:{6 + a}",),
            (f"({variable})", f"({variable}, strict=True)"),
        ),
        Exercise(
            "subscriber",
            f"Rename all exact subscriptions to {event} to {event}.v2. Which decorator lines need editing? Leave publishes, comments and other topics unchanged.",
            tuple(subscribers),
            (event, event + ".v2"),
        ),
        Exercise(
            "write",
            f"Set {table}.checked_value instead of {table}.{field} in all SQL updates. Select only the assignment lines. Leave reads and other tables alone.",
            (f"{writer}:{1 + a}",),
            (f"SET {field} =", "SET checked_value ="),
        ),
        control,
    )
    return files, cases


def verify(i, case, sites):
    """Check a fixed edit, including all unaffected files. No generated code or SQL."""
    if not case.edit:
        return None
    if not sites or len(sites) != len(set(sites)):
        return False
    files, _ = project(i)
    changed = files.copy()
    before, after = case.edit
    for site in sites:
        path, _, line = site.rpartition(":")
        if path not in files or not line.isdecimal() or len(line) > 5:
            return False
        body = changed[path].splitlines(keepends=True)
        at = int(line) - 1
        if not (0 <= at < len(body)) or body[at].count(before) != 1:
            return False
        body[at] = body[at].replace(before, after)
        changed[path] = "".join(body)
    actual = {p for p, body in changed.items() if files[p] != body}
    team, _, alias, table, field, event, folders = PROJECTS[i]
    if case.kind == "write":
        writer = folders[0] + "/apply.sql"
        if actual != {writer}:
            return False
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute(files[team + "/schema.sql"])
            db.executemany(f"INSERT INTO {table} VALUES(?,?,?)", [(1, 8, 4), (2, 2, 9)])
            db.execute(changed[writer])
            data = db.execute(f"SELECT {field},checked_value FROM {table} ORDER BY id")
            return data.fetchall() == [(8, 4), (2, 6)]
    if case.kind == "caller":
        if actual != {team + "/worker.py"}:
            return False
        try:
            tree = ast.parse(changed[team + "/worker.py"])
        except SyntaxError:
            return False
        calls = [
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == alias
        ]
        return len(calls) == 1 and [ast.unparse(k) for k in calls[0].keywords] == ["strict=True"]
    if actual != {folder + "/events.py" for folder in folders}:
        return False
    for path in actual:
        decorators = ast.parse(changed[path]).body[0].decorator_list
        if len(decorators) != 1 or [arg.value for arg in decorators[0].args] != [event + ".v2"]:
            return False
    return True


def fingerprint():
    doc = [(files, [asdict(t) for t in cases]) for files, cases in map(project, range(len(PROJECTS)))]
    return hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
