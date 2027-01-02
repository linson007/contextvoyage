"""Fresh release tasks. Local, synthetic and independent of any ContextVoyage output.

The grader sees only the exercise and the cited source coordinates. It applies a
specified, fixed replacement to those lines in memory. It will never execute a
model response. Holdout checks cover the resulting code and all untouched files.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass

# Service, helper, local binding, contract, field, event, worker(s), actions, control.
PROJECTS = (
    ("ferry", "fare_due", "quote", "sailings", "seats", "rider.boarded", ("deck", "shore"), "cs", "runtime"),
    ("bakery", "mix_time", "blend", "loaves", "grams", "oven.ready", ("counter",), "wp", "ambiguous"),
    ("archive", "check_year", "verify", "folios", "year", "scan.saved", ("shelf",), "cr", "absent"),
    ("ranch", "feed_limit", "cap", "pens", "size", "gate.opened", ("barn", "office"), "sw", "missing"),
    ("viaduct", "span_cost", "estimate", "spans", "width", "toll.paid", ("audit",), "pc", "staged"),
    (
        "rover",
        "set_power",
        "power",
        "wheels",
        "torque",
        "trip.begun",
        ("plans", "guide", "logs"),
        "rs",
        "absent",
    ),
    ("lagoon", "depth_ok", "level", "pools", "depth", "tide.falling", ("pilot", "beach"), "cw", "ambiguous"),
    ("orchard", "apple_size", "grade", "crates", "mass", "crop.loaded", ("weigh",), "ps", "runtime"),
    ("studio", "mix_gain", "gain", "faders", "volume", "track.armed", ("stage",), "rc", "missing"),
    ("cafe", "brew_time", "brew", "cups", "ounces", "drink.poured", ("board", "tips"), "ws", "staged"),
    ("tram", "next_stop", "hop", "routes", "distance", "tram.stopped", ("sign",), "cp", "absent"),
    (
        "glider",
        "fuel_need",
        "fuel",
        "flights",
        "miles",
        "plane.landed",
        ("hangar", "tarmac"),
        "sr",
        "ambiguous",
    ),
)


@dataclass(frozen=True)
class Case:
    key: str
    question: str
    sites: tuple[str, ...] = ()
    replacement: tuple[str, ...] = ()
    status: str = "found"
    required: tuple[str, ...] = ()
    absent: str = ""
    staged: bool = False


def project(i):
    service, helper, alias, table, field, topic, workers, actions, control = PROJECTS[i]
    files, changes = {}, {}
    definition, entry = service + "/rules.py", service + "/submit.py"
    files[definition] = (
        f"def {helper}(amount, *, validate=False):\n"
        "    if validate and amount < 0:\n        raise ValueError('negative')\n    return amount\n"
    )
    head = f"from rules import {helper} as {alias}\n"
    qualified = i in (2, 8, 10)
    if qualified:
        head = "import rules as tariffs\n"
        alias = "tariffs." + helper
    setup = ("\n", "    amount = int(amount)\n", "    assert amount is not None\n")[i % 3]
    files[entry] = (
        head
        + "\ndef submit(amount):\n"
        + "    if amount is None:\n        return\n"
        + setup
        + f"    approved = {alias}(amount)\n"
        + f'    broker.publish("{topic}", approved)\n'
        + "    return approved\n"
    )
    files[service + "/test_submit.py"] = (
        f"from rules import {helper}\n\ndef test_value():\n    assert {helper}(0) == 0\n"
    )
    files["reference/demo.py"] = (
        f"# example: broker.publish('{topic}', 0)\n"
        f'# @broker.subscriber("{topic}")\n'
        f'EXAMPLE = "{topic}"\n'
        f"def {helper}_sample(amount): return amount\n"
    )
    files["reference/old.py"] = (
        f'@broker.subscriber("{topic}.backup")\ndef record(row):\n    broker.publish("{topic}.backup", row)\n'
    )
    if control == "ambiguous":
        files["reference/compat.py"] = f"def {helper}(amount): return -amount\n"
    files[service + "/schema.sql"] = f"CREATE TABLE {table} (id INTEGER, {field} INTEGER, revised INTEGER);\n"
    files["legacy/task.sql"] = f"UPDATE history SET {field} = 9;\nSELECT {field} FROM history;\n"
    writer = workers[0] + "/reserve.sql"
    files[writer] = "\n" * (i % 3) + f"UPDATE {table} SET {field} = 9 WHERE id = 1;\n"
    reader = workers[-1] + "/export.sql"
    files[reader] = f"-- {table} export\nSELECT {field} FROM {table} WHERE id = 1;\n"
    subscriptions, publishes, calls = [], [entry + ":8"], [entry + ":7"]
    for j, folder in enumerate(workers):
        path = folder + "/listener.py"
        offset = (i + 3 * j) % 4
        files[path] = "\n" * offset + f'@broker.subscriber("{topic}")\ndef accept(data):\n    save(data)\n'
        subscriptions.append(f"{path}:{offset + 1}")
    if i in (1, 7):
        files[service + "/retry.py"] = f'def retry(item):\n    broker.publish("{topic}", item)\n'
        publishes.append(service + "/retry.py:2")
    if i in (0, 6):
        files[service + "/batch.py"] = f"{head}\ndef batch(amount):\n    return {alias}(amount)\n"
        calls.append(service + "/batch.py:4")
    choices = {
        "c": Case(
            "caller",
            f"Enable validate=True at all non-test calls to {helper} defined at {definition}:1. "
            "Select invocation lines only, including calls through aliases. Leave imports unchanged.",
            tuple(calls),
            ("(amount)", "(amount, validate=True)"),
        ),
        "p": Case(
            "publisher",
            f"Move all exact publishes of {topic} to {topic}.new. Select only publish lines. "
            "Keep subscriber code, examples and backup topics unchanged.",
            tuple(publishes),
            (topic, topic + ".new"),
        ),
        "s": Case(
            "subscriber",
            f"Support a cross-service migration by changing every subscription to {topic} to {topic}.next. "
            "Select the exact subscriber decorators. Leave publish calls, backup topics and examples alone.",
            tuple(subscriptions),
            (topic, topic + ".next"),
        ),
        "w": Case(
            "writer",
            f"Switch the SQL updates of {table}.{field} to assign revised instead. "
            "Select only the lines setting the column in that table.",
            (f"{writer}:{1 + i % 3}",),
            (f"SET {field} =", "SET revised ="),
        ),
        "r": Case(
            "reader",
            f"Before removing {table}.{field}, change all SELECTs reading it to read revised. "
            "Cite queries against this table only. Leave writes, schema and unrelated tables alone.",
            (reader + ":2",),
            (f"SELECT {field} ", "SELECT revised "),
        ),
    }
    if control == "runtime":
        last = Case(
            control,
            f"A production incident was reported. Which specific {topic} handler failed at 03:00 UTC? "
            "Only cite a handler if failure is demonstrated with runtime evidence.",
            status="unknown",
        )
    elif control == "ambiguous":
        last = Case(
            control,
            f"We must retire the single intended implementation of {helper}. Which definition should be "
            "removed? The owner supplied no module. Withhold if several definitions fit.",
            status="unknown",
            required=(definition + ":1", "reference/compat.py:1"),
        )
    elif control == "absent":
        term = topic + ".cancelled" if i != 5 else "prior_torque"
        last = Case(
            control,
            f"Locate every exact occurrence of the literal {term} anywhere in the working checkout. "
            "Report no_match if the literal is absent.",
            status="no_match",
            absent=term,
        )
    elif control == "missing":
        last = Case(
            control,
            f"Which lines in the separate remote billing repository consume {topic}? "
            "Use evidence from that repository only. Its checkout is not included here.",
            status="unknown",
        )
    else:
        # An unsaved proposal in the request is intentionally different from both Git views.
        path = workers[0] + "/listener.py"
        changes[path] = (
            files[path].replace(topic, topic + ".staged"),
            files[path].replace(topic, topic + ".draft"),
        )
        last = Case(
            control,
            f"Does the staged Git change replace the subscriber in {path} with {topic}.released? "
            "Cite the new staged line if it does. Use no_match for a different staged name.",
            status="no_match",
            required=(subscriptions[0],),
            staged=True,
        )
    return files, changes, [choices[a] for a in actions] + [last]


def verify(index, case, selected):
    """Check a specified change on a copy. Gold checks never depend on a selected tool."""
    if not case.replacement:
        return None
    files, _, _ = project(index)
    before, after = case.replacement
    patched = files.copy()
    for location in selected:
        path, _, line = location.rpartition(":")
        if path not in files or not line.isdecimal() or len(line) > 5:
            return False
        lines = patched[path].splitlines(keepends=True)
        n = int(line) - 1
        if n < 0 or n >= len(lines) or lines[n].count(before) != 1:
            return False
        lines[n] = lines[n].replace(before, after)
        patched[path] = "".join(lines)
    if sorted(selected) != sorted(case.sites):
        return False
    for path in files:
        expected = "".join(
            s.replace(before, after) if f"{path}:{n}" in case.sites else s
            for n, s in enumerate(files[path].splitlines(keepends=True), 1)
        )
        if patched[path] != expected:
            return False
    if case.key in ("writer", "reader"):
        # Only run statements after the full bytes equal the known fixture edit.
        _, _, _, table, field, *_ = PROJECTS[index]
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute(f"CREATE TABLE {table}(id, {field}, revised)")
            db.execute(f"INSERT INTO {table} VALUES (1, 3, 8), (2, 4, 7)")
            statement = patched[case.sites[0].split(":")[0]]
            rows = db.execute(statement).fetchall()
            if case.key == "reader":
                return rows == [(8,)]
            return db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() == [(1, 3, 9), (2, 4, 7)]
    for site in case.sites:
        path, line = site.split(":")
        tree = ast.parse(patched[path])
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and n.lineno == int(line)]
        if len(calls) != 1:
            return False
        call = calls[0]
        if case.key == "caller":
            if not any(k.arg == "validate" and ast.literal_eval(k.value) is True for k in call.keywords):
                return False
        elif ast.literal_eval(call.args[0]) != after:
            return False
    return True


def fingerprint():
    labels = []
    for i in range(len(PROJECTS)):
        files, changes, cases = project(i)
        labels.append((files, changes, [asdict(c) for c in cases]))
    return hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()
