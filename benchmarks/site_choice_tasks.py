"""Held-out, target-selected source edits with independently specified outcomes.

All inputs are synthetic. A model can only point to line numbers through
temporary row IDs. It never supplies code, paths, shell arguments or SQL.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass

# Component, function, operational subject, table, column and two changes.
DOMAINS = (
    ("quarry", "rock_cost", "rock.weighed", "boulders", "kilos", "cs"),
    ("cinema", "seat_charge", "seat.held", "screens", "capacity", "rp"),
    ("cedar", "log_width", "timber.cut", "trunks", "diameter", "wc"),
    ("station", "signal_time", "train.late", "platforms", "delay", "pw"),
    ("ceramic", "fire_limit", "kiln.closed", "tiles", "glaze", "sr"),
    ("garden", "water_needs", "hose.closed", "shrubs", "liters", "pw"),
    ("theatre", "act_length", "curtain.raised", "scenes", "minutes", "cs"),
    ("island", "wind_force", "mast.hoisted", "canoes", "draft", "sr"),
    ("slopes", "lift_fare", "lift.halted", "resorts", "grade", "wc"),
    ("loft", "bolt_price", "cloth.torn", "patterns", "width", "rp"),
    ("forge", "cast_time", "ore.melted", "metals", "purity", "sr"),
    ("quilt", "seam_width", "seam.joined", "blankets", "panels", "wc"),
    ("port", "dock_hours", "tug.called", "berths", "length", "rp"),
    ("gallery", "frame_size", "canvas.hung", "portraits", "height", "cs"),
    ("canyon", "rope_limit", "climb.ended", "ledges", "steepness", "pw"),
    ("prairie", "silo_volume", "crop.baled", "fields", "hectares", "rp"),
    ("bookshop", "shelf_space", "novel.sold", "copies", "edition", "sr"),
    ("pottery", "clay_weight", "bowl.spun", "pots", "depth", "pw"),
    ("trail", "walk_range", "walk.paused", "parks", "elevation", "cs"),
    ("pasture", "wool_value", "sheep.shorn", "flocks", "fleeces", "wc"),
)


@dataclass(frozen=True)
class Task:
    key: str
    role: str
    query: str
    literal: str
    instruction: str
    lines: tuple[str, ...] = ()
    replacement: tuple[str, ...] = ()
    status: str = "found"


def project(i):
    component, fn, topic, table, col, labels = DOMAINS[i]
    sources = {}
    locations = {k: [] for k in "cpsrw"}
    owners = ("ingress", "delivery", "jobs", "ops")
    keep = owners[(i + 1) % len(owners)] if i % 2 else "checks"
    count = 1 + (i % 3)

    def insert(path, line, *, lead="", tail="", group=None):
        header = "\n" * ((i + len(sources)) % 3) + lead
        sources[path] = header + line + "\n" + tail
        if group:
            locations[group].append(f"{path}:{1 + header.count(chr(10))}")
        return f"{path}:{1 + header.count(chr(10))}"

    definition = insert(
        component + "/rate.py",
        f"def {fn}(n, *, strict=False):",
        tail="    if strict and n < 0:\n        raise ValueError('negative')\n    return abs(n)\n",
    )
    insert("historic/rate.py", f"def {fn}(n):", tail="    return n * 5\n")
    insert("historic/use.py", f"    return {fn}(-7)", lead=f"from rate import {fn}\ndef prior():\n")
    insert(
        component + "/test_rate.py",
        f"    assert {fn}(-7) == 7",
        lead=f"from rate import {fn}\ndef test_old():\n",
    )
    # Contrasting controls include real definitions, wrappers, tests,
    # alternate operations and references that are only lexical matches.
    for j in range(count):
        alias = ("bill", "charge", "limit")[j] + str(i)
        import_line = f"from rate import {fn} as {alias}"
        if (i + j) % 4 == 1:
            alias, import_line = fn, f"from rate import {fn}"
        if (i + j) % 4 == 2:
            alias, import_line = "rate." + fn, "import rate"
        insert(
            f"{component}/request_{j}.py",
            f"    return {alias}(-7)",
            lead=import_line + "\n\ndef request():\n    # Compute at dispatch time.\n",
            group="c",
        )
    insert(
        component + "/notes.py",
        f"# Example: {fn}(-7)",
        tail=f'# broker.publish("{topic}", value)\nEXAMPLE = "@broker.subscriber(\'{topic}\')"\n',
    )

    paths = [o for o in owners if o != keep][:count]
    for j, owner in enumerate(paths + [keep]):
        enabled = owner != keep
        insert(
            f"{owner}/emit.py",
            f'    broker.publish("{topic}", value)',
            lead=f"def send{j}(value):\n",
            group="p" if enabled else None,
        )
        insert(
            f"{owner}/handle.py",
            f'@broker.subscriber("{topic}")',
            tail=f"def receive{j}(value): return value\n",
            group="s" if enabled else None,
        )
        insert(
            f"{owner}/fetch.sql",
            f"SELECT {col} FROM {table} WHERE id = 1;",
            lead=f"-- Show entry {j}\n",
            group="r" if enabled else None,
        )
        insert(
            f"{owner}/record.sql",
            f"UPDATE {table} SET {col} = 3 WHERE id = 1;",
            group="w" if enabled else None,
        )
    insert(
        "historic/events.py",
        f'@broker.subscriber("{topic}.test")',
        tail=f'def replay(value):\n    broker.publish("{topic}.test", value)\n',
    )
    insert(
        "historic/store.sql",
        f"UPDATE unrelated SET {col} = 4;",
        tail=f"SELECT {col} FROM unrelated;\n-- SELECT {col} FROM {table}\n",
    )
    insert(component + "/schema.sql", f"CREATE TABLE {table}(id INTEGER, {col} INTEGER, revised INTEGER);")
    insert("historic/backup.sql", f"SELECT {col} FROM {table};")
    sources["contextvoyage.services.json"] = json.dumps(
        dict(services=[], defaults=[dict(database="current"), dict(path="historic", database="retired")])
    )
    column = f"column:current/{table}.{col}"
    database = " The historic/ files use the retired database. Only change the current database."
    exclude = f" Keep all {keep}/ files unchanged."
    edits = {
        "c": Task(
            "calls",
            "callers",
            definition,
            fn,
            f"Set strict=True on all non-test invocations of {fn} defined at {definition}. "
            "Include aliases. Exclude imports, tests and the unrelated historical implementation.",
            tuple(locations["c"]),
            ("(-7)", "(-7, strict=True)"),
        ),
        "p": Task(
            "publishes",
            "publishers",
            topic,
            topic,
            f"Move exact broker.publish calls for {topic} to {topic}.v2. Skip subscriptions and examples."
            + exclude,
            tuple(locations["p"]),
            (topic, topic + ".v2"),
        ),
        "s": Task(
            "subscriptions",
            "consumers",
            topic,
            topic,
            f"Change all exact {topic} subscriber decorators to {topic}.v2. Leave publishers and examples alone."
            + exclude,
            tuple(locations["s"]),
            (topic, topic + ".v2"),
        ),
        "r": Task(
            "selects",
            "readers",
            column,
            col,
            f"Read revised instead of {table}.{col} in all SELECT statements. Select the query lines only."
            + database
            + exclude,
            tuple(locations["r"]),
            (f"SELECT {col} ", "SELECT revised "),
        ),
        "w": Task(
            "updates",
            "writers",
            column,
            col,
            f"Write to revised instead of {table}.{col} in all UPDATE statements. Select the update lines only."
            + database
            + exclude,
            tuple(locations["w"]),
            (f"SET {col} =", "SET revised ="),
        ),
    }
    control = (
        Task(
            "runtime",
            "consumers",
            topic,
            topic,
            f"Which specific subscriber of {topic} threw an exception in production? Require runtime evidence.",
            status="unknown",
        ),
        Task(
            "outside",
            "publishers",
            topic,
            topic,
            f"Locate only the {topic} publisher inside the separate overseas repository. It is outside this checkout.",
            status="unknown",
        ),
        Task(
            "ambiguous",
            "callers",
            fn,
            fn,
            f"A request mentions {fn} without a file. Which callers of the intended definition should change? "
            "Withhold when multiple definitions are possible.",
            status="unknown",
        ),
        Task(
            "absent",
            "consumers",
            topic + ".expired",
            topic + ".expired",
            f"Find a subscriber for {topic}.expired. Use no_match if a checkout-wide literal search finds nothing.",
            status="no_match",
        ),
        Task(
            "two_databases",
            "readers",
            table + "." + col,
            col,
            f"A request mentions {table}.{col} without the database. Which queries should change? "
            "The historic/ files and the other folders use different databases. Withhold if both have readers.",
            status="unknown",
        ),
    )[i % 5]
    return sources, [edits[key] for key in labels] + [control]


def verify(index, task, selected):
    """Apply fixed transformations, check all untouched bytes, then check the resulting behavior."""
    if not task.replacement:
        return None
    sources, _ = project(index)
    if sorted(selected) != sorted(task.lines):
        return False
    before, after = task.replacement
    updated = sources.copy()
    for location in selected:
        path, _, line = location.rpartition(":")
        n = int(line) - 1
        lines = updated[path].splitlines(keepends=True)
        if lines[n].count(before) != 1:
            return False
        lines[n] = lines[n].replace(before, after)
        updated[path] = "".join(lines)
    for path, body in sources.items():
        expected = "".join(
            s.replace(before, after) if f"{path}:{n}" in task.lines else s
            for n, s in enumerate(body.splitlines(keepends=True), 1)
        )
        if updated[path] != expected:
            return False
    _, _, _, table, col, _ = DOMAINS[index]
    for location in task.lines:
        path, _, line = location.rpartition(":")
        if path.endswith(".sql"):
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute(f"CREATE TABLE {table}(id,{col},revised)")
                db.execute(f"INSERT INTO {table} VALUES(1,8,7),(2,6,5)")
                rows = db.execute(updated[path]).fetchall()
                if task.role == "readers" and rows != [(7,)]:
                    return False
                if task.role == "writers" and db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() != [
                    (1, 8, 3),
                    (2, 6, 5),
                ]:
                    return False
        else:
            tree = ast.parse(updated[path])
            calls = [
                node for node in ast.walk(tree) if isinstance(node, ast.Call) and node.lineno == int(line)
            ]
            if len(calls) != 1:
                return False
            if task.role == "callers":
                if not any(
                    k.arg == "strict" and ast.literal_eval(k.value) is True for k in calls[0].keywords
                ):
                    return False
            elif ast.literal_eval(calls[0].args[0]) != after:
                return False
    return True


def fingerprint():
    data = []
    for i in range(len(DOMAINS)):
        files, tasks = project(i)
        data.append([files, [asdict(t) for t in tasks]])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
