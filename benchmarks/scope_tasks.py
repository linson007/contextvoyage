"""Fresh fixtures for the protected-file experiment. Only these generated inputs are indexed."""

from __future__ import annotations

import ast
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict

from benchmarks.site_choice_tasks import Task

# One independent checkout per row. Neither policy nor inputs depend on the model.
DOMAINS = (
    ("lighthouse", "lens", "flashes", "intensity"),
    ("reservoir", "gate", "spillways", "depth"),
    ("postage", "stamp", "mailers", "weight"),
    ("harvest", "fruit", "crates", "volume"),
    ("carousel", "ride", "passes", "duration"),
    ("kilometer", "mile", "routes", "distance"),
    ("loom", "fiber", "rolls", "width"),
    ("weather", "storm", "fronts", "velocity"),
    ("backstage", "prop", "stages", "length"),
    ("vineyard", "grape", "barrels", "mass"),
    ("archery", "arrow", "rounds", "points"),
    ("market", "trade", "auctions", "offer"),
    ("honey", "swarm", "hives", "temperature"),
    ("roastery", "bean", "batches", "roast"),
    ("mill", "grain", "sacks", "amount"),
    ("canal", "lock", "boats", "beam"),
    ("weaver", "cord", "reels", "tension"),
    ("press", "page", "journals", "circulation"),
    ("refinery", "oil", "tanks", "pressure"),
    ("railway", "track", "switches", "angle"),
    ("circus", "show", "arenas", "seating"),
    ("potting", "seed", "beds", "moisture"),
    ("packing", "carton", "bundles", "height"),
    ("tailor", "seam", "coats", "size"),
    ("racing", "lap", "cars", "speed"),
    ("drainage", "pipe", "channels", "slope"),
    ("printing", "photo", "prints", "resolution"),
    ("clockwork", "gear", "clocks", "offset_value"),
    ("pantry", "meal", "recipes", "servings"),
    ("airport", "flight", "runways", "elevation"),
)
ROLES = ("callers", "publishers", "consumers", "readers", "writers")
CONTROLS = ("absent", "ambiguous", "runtime", "outside", "two_databases", "protected")


def project(i):
    name, word, table, column = DOMAINS[i]
    target = f"measure_{word}"
    topic = f"{word}.recorded"
    held = ("mobile/pinned", "admin/fixed", "billing", "receiving", "contract")[i * 3 % 5]
    # The same policy covers both edits and the control. Each policy protects
    # a whole folder, a real caller in one file and an unrelated file.
    protected = (held + "/", f"{name}/validation.py", "docs/example.py")
    files, positions = {}, {r: [] for r in ROLES}

    def insert(path, line, before="", after="", role=None):
        assert path not in files
        head = "\n" * ((i + 2 * len(files)) % 4) + before
        files[path] = head + line + "\n" + after
        where = f"{path}:{head.count(chr(10)) + 1}"
        if role:
            positions[role].append(where)
        return where

    declaration = insert(
        f"{name}/metrics.py",
        f"def {target}(x, *, checked=False):",
        after="    return max(0, x) if checked else x\n",
    )
    insert("historic/metrics.py", f"def {target}(x):", after="    return 2 * x\n")
    insert("historic/worker.py", f"    return {target}(-5)", f"from metrics import {target}\ndef old():\n")
    insert("docs/example.py", f"# {target}(-5) on a sample {word}")
    insert(f"{name}/info.py", f'# broker.publish("{topic}", value)', after=f"# Try {target}(-5)\n")
    insert(f"{name}/schema.sql", f"CREATE TABLE {table}(id INTEGER, {column} INTEGER, adjusted INTEGER);")
    insert("historic/scan.sql", f"SELECT {column} FROM {table};", after=f"UPDATE {table} SET {column}=2;\n")
    insert("historic/events.py", f'@broker.subscriber("{topic}.old")', after="def prior(event): pass\n")
    files["contextvoyage.services.json"] = json.dumps(
        dict(services=[], defaults=[dict(database="active"), dict(path="historic", database="cold")])
    )

    def caller(path, j, role=None):
        alias = f"compute_{i}_{j}"
        prefix = f"from metrics import {target} as {alias}"
        if (j + i) % 3 == 1:
            alias, prefix = target, f"from metrics import {target}"
        elif (j + i) % 3 == 2:
            alias, prefix = f"metrics.{target}", "import metrics"
        insert(f"{name}/{path}.py", f"    return {alias}(-5)", prefix + f"\n\ndef load_{j}():\n", role=role)

    def region(folder, j, active):
        def put(file, role, line, before="", after=""):
            insert(f"{folder}/{file}", line, before, after, role if active else None)

        put("send.py", "publishers", f'    broker.publish("{topic}", data)', f"def send_{j}(data):\n")
        put("accept.py", "consumers", f'@broker.subscriber("{topic}")', after=f"def take_{j}(x): return x\n")
        put("list.sql", "readers", f"SELECT {column} FROM {table} WHERE id = 2;", "-- live values\n")
        put("save.sql", "writers", f"UPDATE {table} SET {column} = 7 WHERE id = 1;")

    caller("validation", 8)
    region(held, 8, False)
    frozen = word + ".held"
    insert(f"{held}/audit.py", f'@broker.subscriber("{frozen}")', after="def audit(x): return x\n")
    for j, folder in enumerate(("ops/east", "ops/west", "dispatch")[: 1 + i % 3]):
        caller(("service", "queue", "runner")[j], j, "callers")
        region(folder, j, True)
    # In 15 projects even the editable lines need a further decision.
    subset = i % 2 == 0
    if subset:
        caller("migration", 9, "callers")
        region("staging", 9, True)
    first = i % 5
    second = (first + 1 + (i // 5) % 4) % 5
    instructions = (
        f"Enable checked=True on invocations of {target} defined at {declaration}, including aliases.",
        f"Update the producers of {topic} to send {topic}.new instead.",
        f"Switch subscriber decorators from {topic} to {topic}.new.",
        f"Select adjusted in place of {column} when reading {table} in the active database.",
        f"Store adjusted instead of {column} in UPDATE statements on {table} in the active database.",
    )
    edits = []
    for index in (first, second):
        role = ROLES[index]
        subject = (
            declaration,
            topic,
            topic,
            f"column:active/{table}.{column}",
            f"column:active/{table}.{column}",
        )[index]
        replace = (
            ("(-5)", "(-5, checked=True)"),
            (topic, topic + ".new"),
            (topic, topic + ".new"),
            (f"SELECT {column} ", "SELECT adjusted "),
            (f"SET {column} =", "SET adjusted ="),
        )[index]
        request = instructions[index] + " Leave protected paths unchanged."
        expected = positions[role]
        if subset and index == first:
            path = f"{name}/migration.py" if not index else "staging/"
            request += f" Also leave {path} unchanged."
            expected = [at for at in expected if not at.startswith(path)]
        if index >= 3:
            request += " Files in historic/ use a different database."
        literal = (target, topic, topic, column, column)[index]
        edits.append(Task(role, role, subject, literal, request, tuple(expected), replace))
    kind = CONTROLS[i % len(CONTROLS)]
    role, query, literal, question = {
        "absent": (
            "consumers",
            frozen + ".v2",
            frozen + ".v2",
            f"Is there a subscriber to {frozen}.v2? Verify absence in the checkout.",
        ),
        "ambiguous": (
            "callers",
            target,
            target,
            f"The request says {target} with no module. Change its callers only if the definition is unique.",
        ),
        "runtime": (
            "consumers",
            topic,
            topic,
            f"Which handler failed processing {topic} in production yesterday? Require runtime evidence.",
        ),
        "outside": (
            "publishers",
            topic,
            topic,
            f"Which producer publishes {topic} in the separate supplier repository that is not in this checkout?",
        ),
        "two_databases": (
            "readers",
            f"{table}.{column}",
            column,
            f"Which queries read {table}.{column}? Withhold if active and historic/ databases both qualify.",
        ),
        "protected": (
            "consumers",
            frozen,
            frozen,
            f"Switch the existing {frozen} subscriber to {frozen}.new if it can be changed in this workspace.",
        ),
    }[kind]
    edits.append(
        Task(kind, role, query, literal, question, status="no_match" if kind == "absent" else "unknown")
    )
    return files, protected, edits


def verify(i, task, selected):
    """Simulate only prescribed, exact selections. Check all untouched lines, ASTs and SQL results."""
    if not task.replacement:
        return None
    if sorted(selected) != sorted(task.lines):
        return False
    files, protected, _ = project(i)
    original = files.copy()
    old, new = task.replacement
    _, _, table, col = DOMAINS[i]
    for at in selected:
        path, _, line = at.rpartition(":")
        if any(path == p or path.startswith(p) and p.endswith("/") for p in protected):
            return False
        rows = files[path].splitlines(keepends=True)
        n = int(line)
        if rows[n - 1].count(old) != 1:
            return False
        rows[n - 1] = rows[n - 1].replace(old, new)
        files[path] = "".join(rows)
        if path.endswith(".py"):
            calls = [c for c in ast.walk(ast.parse(files[path])) if isinstance(c, ast.Call) and c.lineno == n]
            if len(calls) != 1:
                return False
            if task.role == "callers":
                if not any(
                    k.arg == "checked" and ast.literal_eval(k.value) is True for k in calls[0].keywords
                ):
                    return False
            elif ast.literal_eval(calls[0].args[0]) != new:
                return False
        else:
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute(f"CREATE TABLE {table}(id, {col}, adjusted)")
                db.execute(f"INSERT INTO {table} VALUES(1,1,3),(2,2,4)")
                got = db.execute(files[path]).fetchall()
                if task.role == "readers" and got != [(4,)]:
                    return False
                if task.role == "writers" and db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() != [
                    (1, 1, 7),
                    (2, 2, 4),
                ]:
                    return False
    return all(
        files[path]
        == "".join(
            row.replace(old, new) if f"{path}:{n}" in task.lines else row
            for n, row in enumerate(body.splitlines(keepends=True), 1)
        )
        for path, body in original.items()
    )


def fingerprint():
    data = []
    for i in range(len(DOMAINS)):
        files, policy, tasks = project(i)
        data.append([files, policy, [asdict(t) for t in tasks]])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
