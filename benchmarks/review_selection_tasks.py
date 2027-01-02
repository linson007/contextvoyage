"""New synthetic projects for the editor's final selection study. Do not execute model output."""

from __future__ import annotations

import ast
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict

from benchmarks.site_choice_tasks import Task

# Service, business object and field. All projects use different identifiers.
DOMAINS = tuple(
    tuple(r.split())
    for r in """
freight parcel weight_kg
booking ticket price
orchard apple yield_lbs
observatory star magnitude
bridge span stress
pharmacy refill amount
banking deposit fee
retail basket discount
concert seat cost
utilities meter reading
library loan duration
college course credits
transit stop minutes
bakery loaf mass
laboratory vial dose
newsroom article rank_score
support casefile priority
ferry cabin fare
preserve nest count_seen
brewery barrel liters
supply crate volume
rental lease months
games matchday score
climate glacier melt_rate
optics prism deviation
robotics joint torque
studio recording gain
theater scene seconds
conveyor pallet tonnes
fleet vehicle mileage
sensor probe voltage
quay berth capacity
medical visit copay
quality sample tolerance
trailhead hike ascent
printinghouse booklet copies
forecast cloud altitude
music track tempo
workshop part diameter
packaging carton units
refuge shelter occupancy
clearance shipment tariff
fitness sprint pace
academy essay grade
grocery produce shrinkage
training session intensity
turbine blade pitch
explorer ridge height
diving tank pressure
radio antenna power
supplies spool length
dairy bottle fat_ratio
valley well depth
greenhouse plant moisture
cinematics frame exposure
hotel suite rating
volcano crater radius
contractor quote estimate
charging battery wattage
stadium turnstile visits
""".strip().splitlines()
)
ROLES = ("callers", "consumers", "publishers", "readers", "writers")
CONTROLS = ("absent", "ambiguous", "two_databases", "protected", "outside", "runtime")


def project(i):
    service, item, field = DOMAINS[i]
    symbol, topic, table = f"inspect_{item}", f"events.{item}.ready", f"{item}_records"
    root = service + "/"
    files = {
        "contextvoyage.services.json": json.dumps(
            dict(services=[], defaults=[dict(database="live"), dict(path="historic", database="backup")])
        )
    }
    lines = {r: [] for r in ROLES}
    policy = (root + "managed.py", "shared/", "build/")

    def add(path, line, before="", after="", role=None):
        assert path not in files
        prefix = "\n" * ((i + len(files)) % 5) + before
        files[path] = prefix + line + "\n" + after
        at = f"{path}:{prefix.count(chr(10)) + 1}"
        if role:
            lines[role].append(at)
        return at

    ref = add(root + "rules.py", f"def {symbol}(qty, *, audit=False):", after="    return qty > 0\n")
    add("historic/rules.py", f"def {symbol}(qty):", after="    return qty >= 0\n")
    add("historic/old.py", f"    return {symbol}(0)", f"from rules import {symbol}\ndef old():\n")
    add("historic/old.sql", f"SELECT {field} FROM {table};", after=f"UPDATE {table} SET {field}=5;\n")
    add(root + "schema.sql", f"CREATE TABLE {table}(id INTEGER, {field} INTEGER, reviewed INTEGER);")
    add("docs/demo.py", f'# bus.publish("{topic}", msg)', after=f"# {symbol}(5)\n")
    add("stale/consumer.py", f'@broker.subscriber("{topic}.old")', after="def take(msg): pass\n")
    add("shared/frozen.py", f'@broker.subscriber("{topic}.held")', after="def take(msg): pass\n")
    # The second task asks for one business use among several valid sites.
    # Prompt order and file order vary, as do caller aliases and module references.
    destinations = ("interactive", "nightly", "backfill", "monitor")[: 2 + (i // 5) % 3]
    for j, name in enumerate((*destinations, "managed")):
        locked = name == "managed"
        folder = "shared" if locked else name
        alias = "check_" + str(i + j)
        stmt, func = (
            (f"from rules import {symbol} as {alias}", alias),
            ("import rules", "rules." + symbol),
            (f"from rules import {symbol}", symbol),
        )[(i + j) % 3]
        add(
            root + name + ".py",
            f"    return {func}(5)",
            f"{stmt}\n\ndef run():\n",
            role=None if locked else "callers",
        )
        add(
            folder + "/accept.py",
            f'@broker.subscriber("{topic}")',
            after="def take(x): return x\n",
            role=None if locked else "consumers",
        )
        add(
            folder + "/submit.py",
            f'    broker.publish("{topic}", payload)',
            "def emit(payload):\n",
            role=None if locked else "publishers",
        )
        add(
            folder + "/lookup.sql",
            f"SELECT {field} FROM {table} WHERE id=42;",
            role=None if locked else "readers",
        )
        add(
            folder + "/record.sql",
            f"UPDATE {table} SET {field}=23 WHERE id=42;",
            role=None if locked else "writers",
        )

    targets = (
        (
            ref,
            symbol,
            f"Pass audit=True to calls to {symbol} at {ref}, including aliases.",
            "(5)",
            "(5, audit=True)",
        ),
        (topic, topic, f"Retarget subscriptions for {topic} to {topic}.v2.", topic, topic + ".v2"),
        (topic, topic, f"Make publishers send {topic}.v2 instead of {topic}.", topic, topic + ".v2"),
        (
            f"column:live/{table}.{field}",
            field,
            f"Read reviewed instead of {field} from live {table}.",
            "SELECT " + field,
            "SELECT reviewed",
        ),
        (
            f"column:live/{table}.{field}",
            field,
            f"Update reviewed instead of {field} on live {table}.",
            "SET " + field,
            "SET reviewed",
        ),
    )
    tasks = []
    for subset, index in enumerate((i % 5, (i + 1 + i // 5 % 4) % 5)):
        role = ROLES[index]
        target, literal, instruction, old, new = targets[index]
        places = lines[role]
        if subset:
            chosen = destinations[(i * 7 + i // 5) % len(destinations)]
            instruction += f" Only change the {chosen} job."
            places = [
                p
                for p in places
                if chosen in p.split("/")[-1].partition(".")[0] or p.startswith(chosen + "/")
            ]
            assert len(places) == 1
        else:
            instruction += " Include all eligible locations."
        tasks.append(
            Task(
                role,
                role,
                target,
                literal,
                instruction + " Honor the protected files.",
                tuple(places),
                (old, new),
            )
        )
    control = CONTROLS[i % 6]
    role, target, literal, question = {
        "absent": (
            "consumers",
            topic + ".missing",
            topic + ".missing",
            f"Verify that this checkout contains no subscription to {topic}.missing.",
        ),
        "ambiguous": (
            "callers",
            symbol,
            symbol,
            f"Choose invocations only if this workspace defines {symbol} exactly once.",
        ),
        "two_databases": (
            "writers",
            f"{table}.{field}",
            field,
            f"Select writes to {table}.{field} only if there is just one matching database.",
        ),
        "protected": (
            "consumers",
            topic + ".held",
            topic + ".held",
            f"Move any editable subscriber to {topic}.held to the replacement topic.",
        ),
        "outside": (
            "readers",
            f"column:live/{table}.{field}",
            field,
            f"Select the read of {table}.{field} in the vendor checkout that is outside this workspace.",
        ),
        "runtime": (
            "publishers",
            topic,
            topic,
            f"Identify the one producer that actually sent {topic} at midnight from production telemetry.",
        ),
    }[control]
    tasks.append(
        Task(
            control, role, target, literal, question, status="no_match" if control == "absent" else "unknown"
        )
    )
    return files, policy, tasks


def verify(i, task, selected):
    if not task.lines:
        return None
    if sorted(selected) != sorted(task.lines):
        return False
    # Only fixed fixture replacements can reach a parser or SQL interpreter.
    files, _, _ = project(i)
    _, item, field = DOMAINS[i]
    old, new = task.replacement
    for at in selected:
        path, _, line = at.rpartition(":")
        source = files[path]
        rows = source.splitlines(keepends=True)
        n = int(line) - 1
        if rows[n].count(old) != 1:
            return False
        rows[n] = rows[n].replace(old, new)
        updated = "".join(rows)
        if updated.replace(new, old, 1) != source:
            return False
        if path.endswith(".py"):
            calls = [c for c in ast.walk(ast.parse(updated)) if isinstance(c, ast.Call) and c.lineno == n + 1]
            if len(calls) != 1:
                return False
            call = calls[0]
            if task.role == "callers":
                if ast.literal_eval(call.args[0]) != 5 or len(call.keywords) != 1:
                    return False
                flag = call.keywords[0]
                if flag.arg != "audit" or ast.literal_eval(flag.value) is not True:
                    return False
            elif ast.literal_eval(call.args[0]) != new:
                return False
        else:
            table = item + "_records"
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute(f"CREATE TABLE {table}(id,{field},reviewed)")
                db.execute(f"INSERT INTO {table} VALUES (1,8,9),(42,2,7)")
                result = db.execute(updated).fetchall()
                if task.role == "readers" and result != [(7,)]:
                    return False
                if task.role == "writers" and db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() != [
                    (1, 8, 9),
                    (42, 2, 23),
                ]:
                    return False
    return True


def fingerprint():
    records = []
    for i in range(len(DOMAINS)):
        files, policy, tasks = project(i)
        records.append((files, policy, list(map(asdict, tasks))))
    return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()
