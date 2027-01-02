"""Independent projects for a known-target review with explicit path constraints."""

from __future__ import annotations

import ast
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict

from benchmarks.site_choice_tasks import Task

DOMAINS = tuple(
    tuple(line.split())
    for line in """
leatherwork buckle cost_cents
woodcraft board span_mm
taxation receipt withholding
arboretum sapling height_ft
terrace planter volume_l
florist bouquet count_stems
skating rink ice_depth
archery arrow tip_weight
migration waypoint miles_left
signals transmitter watts
substation feeder amps
navigation landmark latitude
composites panel layers
stamps envelope postage
quarrying block mass_kg
deliveryhub package delivery_days
welding seam length_cm
cafeteria menu energy
harvest grain moisture_pct
notary signature valid_days
puzzles clue difficulty
gardening seed sprout_rate
coaching athlete endurance
treasury payment gratuity
lighting light efficacy
rooftops apartment floor_no
roadraces runner finish_ms
volunteers shift duration_min
excavation trench depth_ft
seaport crane reach_cm
publishing chapter word_count
exhibitions sculpture insured_value
bicycles tire pressure_kpa
toys puzzle part_count
bricks tile thickness_mm
rigging sail surface_area
vegetables onion rate_cents
utensils fork length_mm
enrollment student grade_avg
conservation forest canopy_pct
podiatry shoe shoe_width
underwater submarine crush_depth
scheduling meeting room_no
watchmaking gear tooth_count
appraisal gem carats
renovation doorway width_cm
provisions canister capacity_l
illustration picture dpi
furnace ingot melting_temp
drainage pipe diameter_mm
pickups container tare_weight
dispatching van odometer
cartography boundary perimeter_m
quilting patch color_no
horticulture fern leaf_count
confectionery truffle sugar_g
brewing cask density
bakeryshop muffin protein_g
laundry load dry_time
soundcheck channel gain_db
""".strip().splitlines()
)

ROLES = ("callers", "consumers", "publishers", "readers", "writers")
CONTROLS = ("runtime", "two_databases", "protected", "ambiguous", "absent", "outside")
JOBS = (
    "reconcile",
    "inbound",
    "retry",
    "batching",
    "outbound",
    "mirror",
    "backlog",
    "tablet",
    "summary",
    "eventsink",
    "changelog",
    "lookup",
    "extract",
    "ingest",
    "snapshot",
    "courier",
    "crosscheck",
)


def project(i):
    service, item, column = DOMAINS[i]
    fn = f"evaluate_{item}"
    table = item + "_history"
    later = bool(i // 10 % 2)
    first, second = ("alpha", "omega") if later else ("omega", "alpha")
    event, event2 = [f"{service}.{item}.{which}" for which in (first, second)]
    alternative = ("zonal_" if later else "adjusted_") + column
    flag = ("report", "audit", "cache", "confirm", "persist", "locked")[i % 6]
    desired = later
    files = {
        "contextvoyage.services.json": json.dumps(
            dict(services=[], defaults=[dict(database="core"), dict(path="historic", database="backup")])
        )
    }
    policy = (service + "/automatic.py", "generated/", "deps/")
    location = {role: {} for role in ROLES}

    def add(path, head, code, tail=""):
        assert path not in files
        head = "\n" * ((i * 2 + len(files)) % 5) + head
        files[path] = head + code + "\n" + tail
        return f"{path}:{head.count(chr(10)) + 1}"

    definition = add(
        f"{service}/check.py", "", f"def {fn}(value, *, {flag}={not desired}):", "    return value < 9\n"
    )
    add("historic/check.py", "", f"def {fn}(value):", "    return value > 9\n")
    add("historic/other.py", f"from check import {fn}\ndef other():\n", f"    return {fn}(3)")
    add(
        f"{service}/table.sql",
        "",
        f"CREATE TABLE {table}(id INTEGER, {column} INTEGER, {alternative} INTEGER);",
    )
    add("historic/stats.sql", "", f"SELECT {column} FROM {table};", f"UPDATE {table} SET {column}=1;\n")
    add("docs/example.py", "", f'# bus.publish("{event}", data)', f"# {fn}(3)\n")
    add("deps/auto.py", "", f'@broker.subscriber("{event}.system")', "def auto(msg):pass\n")
    add("misc/unrelated.py", "", f'@broker.subscriber("{event}.other")', "def spare(msg):pass\n")

    count = 3 + i // 4 % 3
    jobs = [JOBS[(3 * i + 5 * k) % len(JOBS)] for k in range(count)]
    for n, job in enumerate(jobs + ["automatic"]):
        locked = job == "automatic"
        header, call = [
            (f"from check import {fn}", fn),
            ("import check", "check." + fn),
            (f"from check import {fn} as validate_{n}", f"validate_{n}"),
        ][(i + n) % 3]
        path = "generated/" if locked else ("tasks/" if n % 2 else "") + job + "/"
        if (i + n) % 3 == 1:
            path += "pipeline/"
        rows = (
            add(f"{service}/{job}.py", header + "\n\ndef start():\n", f"    return {call}(3)"),
            add(path + "recv.py", "", f'@broker.subscriber("{event}")', "def receive(value):return value\n"),
            add(path + "issue.py", "def submit(value):\n", f'    broker.publish("{event}",value)'),
            add(path + "show.sql", "", f"SELECT {column} FROM {table} WHERE id=19;"),
            add(path + "save.sql", "", f"UPDATE {table} SET {column}=87 WHERE id=19;"),
        )
        if not locked:
            for role, row in zip(ROLES, rows):
                location[role][job] = row

    col = f"column:core/{table}.{column}"
    tasks = []
    for subset, idx in enumerate((i % 5, (i + 1 + (i // 5) % 4) % 5)):
        role = ROLES[idx]
        if idx == 0:
            query, literal = definition, fn
            action = f"calls to {fn} defined at {definition}, including aliases"
            old, new = f"{flag}={not desired}", f"{flag}={desired}"
            replacement = ("(3)", f"(3, {new})")
        elif idx in (1, 2):
            query = literal = old = event
            new = event2
            action = "subscriptions" if idx == 1 else "publications"
            replacement = old, new
        else:
            query, literal = col, column
            old, new = column, alternative
            action = ("reads" if idx == 3 else "writes") + f" on core {table}"
            replacement = tuple(f"SELECT {name} " if idx == 3 else f"SET {name}=" for name in (old, new))
        change = (
            f"Change `{old}` to `{new}` for {action}.",
            f"Use `{new}` instead of `{old}` for {action}.",
            f"Replace `{old}` with `{new}` for {action}.",
            f"Switch to `{new}` from `{old}` for {action}.",
        )[(i + subset * 3) % 4]
        a, b = (jobs[(i + off) % count] for off in (1, 2))
        if not subset:
            kept = jobs
            scope = (
                "All eligible files.",
                "Review every job.",
                "Include each matching path.",
                "Change all uses.",
            )[i // 3 % 4]
        elif i // 5 % 3 == 0:
            kept = [a]
            scope = (f"Only {a}.", f"Limit the review to {a}.", f"Just the {a} job.", f"Include only {a}.")[
                i % 4
            ]
        elif i // 5 % 3 == 1:
            kept = [a, b]
            scope = (
                f"Just {b} and {a}.",
                f"Restrict it to {a}, {b}.",
                f"Only the {b} and {a} jobs are in scope.",
                f"Use only {a} and {b}.",
            )[i % 4]
        else:
            kept = [name for name in jobs if name != a]
            scope = (
                f"Every job except {a}.",
                f"All eligible files excluding {a}.",
                f"Include each path other than {a}.",
                f"Update every match but not {a}.",
            )[i % 4]
        segments = [scope, change] if (i + subset) % 3 == 0 else [change, scope]
        text = " ".join(
            segments
            + [
                ("Keep protected files intact.", "Respect the edit policy.", "Do not edit protected paths.")[
                    i % 3
                ]
            ]
        )
        tasks.append(
            Task(role, role, query, literal, text, tuple(location[role][j] for j in kept), replacement)
        )

    key = CONTROLS[i % 6]
    role, query, literal, request = {
        "protected": (
            "consumers",
            event + ".system",
            event + ".system",
            f"Review every subscription to {event}.system.",
        ),
        "runtime": (
            "publishers",
            event,
            event,
            f"Identify the line that sent {event} in production at noon. Review every file.",
        ),
        "outside": (
            "readers",
            col,
            column,
            f"Find the query reading {table}.{column} outside the current workspace. Include all jobs.",
        ),
        "absent": (
            "consumers",
            event + ".unknown",
            event + ".unknown",
            f"Is anyone subscribed to {event}.unknown here?",
        ),
        "ambiguous": ("callers", fn, fn, f"Where is {fn} called if there is a unique definition?"),
        "two_databases": (
            "writers",
            table + "." + column,
            column,
            f"List writes to {table}.{column} if only one database matches.",
        ),
    }[key]
    tasks.append(
        Task(key, role, query, literal, request, status="no_match" if key == "absent" else "unknown")
    )
    return files, policy, tasks


def new_value(task):
    if not task.lines:
        return None
    code = task.replacement[1]
    return {
        "readers": lambda: code.split()[1],
        "writers": lambda: code[4:-1],
        "callers": lambda: code[4:-1],
    }.get(task.role, lambda: code)()


def verify(i, task, selected):
    if not task.lines:
        return None
    if sorted(selected) != sorted(task.lines):
        return False
    files = project(i)[0]
    _, item, field = DOMAINS[i]
    table = item + "_history"
    desired = new_value(task)
    old, new = task.replacement
    for at in selected:
        path, _, number = at.rpartition(":")
        line = int(number)
        source = files[path]
        lines = source.splitlines(keepends=True)
        if lines[line - 1].count(old) != 1:
            return False
        lines[line - 1] = lines[line - 1].replace(old, new, 1)
        edited = "".join(lines)
        if edited.replace(new, old, 1) != source:
            return False
        if path.endswith(".py"):
            calls = [
                node
                for node in ast.walk(ast.parse(edited))
                if isinstance(node, ast.Call) and node.lineno == line
            ]
            if len(calls) != 1:
                return False
            call = calls[0]
            if task.role == "callers":
                if ast.literal_eval(call.args[0]) != 3 or len(call.keywords) != 1:
                    return False
                flag = call.keywords[0]
                if flag.arg + "=" + str(ast.literal_eval(flag.value)) != desired:
                    return False
            elif ast.literal_eval(call.args[0]) != desired:
                return False
        else:
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute(f"CREATE TABLE {table}(id,{field},{desired})")
                db.execute(f"INSERT INTO {table} VALUES (19,1,2),(29,4,8)")
                answer = db.execute(edited).fetchall()
                if task.role == "readers" and answer != [(2,)]:
                    return False
                if task.role == "writers" and db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() != [
                    (19, 1, 87),
                    (29, 4, 8),
                ]:
                    return False
    return True


def fingerprint():
    return hashlib.sha256(
        json.dumps(
            [(f, p, [asdict(t) for t in q]) for f, p, q in map(project, range(len(DOMAINS)))], sort_keys=True
        ).encode()
    ).hexdigest()
