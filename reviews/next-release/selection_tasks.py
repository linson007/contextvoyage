"""Unseen service names, jobs, file layouts and requests for the scope-selection evaluation."""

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
airspace flight altitude
candles wick diameter
parkland trail distance
riverbank gauge flow_rate
tourism guest nights
catering meal calories
recycling carton volume
metering sensor voltage
railway coach capacity
searches document page_count
payments transfer cents
factory motor torque
recording sample bitrate
highway junction vehicles
orchestra musician chairs
luggage suitcase kilos
achievements medal points
orchards tree season
housing dwelling bedrooms
farmland pasture acres
machining cutter speed
shippingyard dock berths
roastery batch temperature
ceramics kiln firing_time
platforms train carriages
vetcare patient height_cm
photon beam intensity
lending credit apr
securitydesk badge days_valid
rewards voucher dollars
hydraulics valve pressure
windows pane width_mm
roadside sign height_m
boutique jacket size_code
aquarium tank salinity
pipeline pump rpm
computing processor cores
markets share last_price
claims treatment copay
drinks bottle milliliters
meadow hive workers
accounting invoice tax_due
suppliers order cartons
chronicle story paragraphs
fishing catch grams
travels route stops
fixtures bulb lumens
leasing office floor_area
networks switch ports
mining cart ore_weight
wholesale box unit_count
warranty serial term_years
furniture chair clearance
invoicing bill due_days
kitchen recipe portions
learning module lessons
shippinglane voyage nautical_miles
weather station wind_speed
cinemas screening minutes
petcare puppy age
""".strip().splitlines()
)

ROLES = ("callers", "consumers", "publishers", "readers", "writers")
CONTROLS = ("protected", "runtime", "absent", "outside", "two_databases", "ambiguous")
JOBS = (
    "morning",
    "express",
    "archive",
    "regional",
    "weekly",
    "daily",
    "cleanup",
    "billing",
    "priority",
    "mobile",
    "preview",
    "dispatch",
)


def project(i):
    service, item, field = DOMAINS[i]
    event = f"{service}.{item}.saved"
    table = f"{item}_ledger"
    symbol = f"accept_{item}"
    files = {
        "contextvoyage.services.json": json.dumps(
            dict(services=[], defaults=[dict(database="primary"), dict(path="historic", database="history")])
        )
    }
    protected = (service + "/managed.py", "maintainers/", "third_party/")
    locations = {r: {} for r in ROLES}

    def add(path, line, head="", tail="", role=None, job=None):
        assert path not in files
        head = "\n" * ((3 * i + len(files)) % 6) + head
        files[path] = head + line + "\n" + tail
        ref = f"{path}:{head.count(chr(10)) + 1}"
        if role and job != "managed":
            locations[role][job] = ref
        return ref

    definition = add(
        service + "/helpers.py", f"def {symbol}(value, *, trace=False):", tail="    return value >= 1\n"
    )
    add("historic/helpers.py", f"def {symbol}(value):", tail="    return value > 2\n")
    add("historic/tester.py", f"    return {symbol}(8)", f"from helpers import {symbol}\ndef run():\n")
    add(service + "/declare.sql", f"CREATE TABLE {table}(id INTEGER, {field} INTEGER, corrected INTEGER);")
    add("historic/query.sql", f"SELECT {field} FROM {table};", tail=f"UPDATE {table} SET {field}=2;\n")
    add("notes/sandbox.py", f'# bus.publish("{event}", value)', tail=f"# {symbol}(8)\n")
    add("reference/simulate.py", f'@broker.subscriber("{event}.legacy")', tail="def fake(data): pass\n")
    add("maintainers/locked.py", f'@broker.subscriber("{event}.manual")', tail="def use(data): pass\n")
    count = 3 + (i // 3) % 3
    jobs = [JOBS[(i + 5 * j) % len(JOBS)] for j in range(count)]
    for order, job in enumerate([*jobs, "managed"]):
        folder = "maintainers" if job == "managed" else job
        alias = f"validate_{order}"
        head, name = (
            (f"from helpers import {symbol} as {alias}", alias),
            ("import helpers", "helpers." + symbol),
            (f"from helpers import {symbol}", symbol),
        )[(order + i) % 3]
        add(
            f"{service}/{job}.py",
            f"    return {name}(8)",
            head + "\n\ndef apply():\n",
            role="callers",
            job=job,
        )
        root = folder + ("/tasks/" if (order + i) % 2 else "/")
        add(
            root + "observe.py",
            f'@broker.subscriber("{event}")',
            tail="def observe(data): return data\n",
            role="consumers",
            job=job,
        )
        add(
            root + "notify.py",
            f'    broker.publish("{event}", message)',
            "def log_event(message):\n",
            role="publishers",
            job=job,
        )
        add(root + "read.sql", f"SELECT {field} FROM {table} WHERE id=12;", role="readers", job=job)
        add(root + "edit.sql", f"UPDATE {table} SET {field}=41 WHERE id=12;", role="writers", job=job)

    col = f"column:primary/{table}.{field}"
    targets = [
        (
            definition,
            symbol,
            f"Add trace=True at invocations of {symbol} defined at {definition}. Include calls through aliases.",
            "(8)",
            "(8, trace=True)",
        ),
        (event, event, f"Subscribe to {event}.v3 in place of {event}.", event, event + ".v3"),
        (event, event, f"Publish {event}.v3 in place of {event}.", event, event + ".v3"),
        (
            col,
            field,
            f"Read corrected in place of {field} on primary {table}.",
            f"SELECT {field} ",
            "SELECT corrected ",
        ),
        (
            col,
            field,
            f"Write corrected in place of {field} on primary {table}.",
            f"SET {field}=",
            "SET corrected=",
        ),
    ]
    tasks = []
    for subset, k in enumerate((i % 5, (i + 1 + (i // 5) % 4) % 5)):
        role = ROLES[k]
        target, literal, instruction, old, new = targets[k]
        chosen = jobs[(2 * i + 1) % count]
        other = jobs[(2 * i + 2) % count]
        variant = (i // 5) % 3
        if not subset:
            which = jobs
            instruction += (
                " "
                + (
                    "Make this change in every editable job.",
                    "Include all eligible uses in the checkout.",
                    "Apply it across the entire permitted workspace.",
                )[i % 3]
            )
        elif variant == 0:
            which = [chosen]
            instruction += f" Limit this change to the {chosen} job."
        elif variant == 1:
            which = [chosen, other]
            instruction += f" Only the {other} and {chosen} jobs are in scope."
        else:
            which = [job for job in jobs if job != chosen]
            instruction += f" Change every eligible job except {chosen}. Leave that job as it is."
        instruction += (
            " "
            + ("Keep protected files intact.", "Respect the edit policy.", "Do not edit protected paths.")[
                i % 3
            ]
        )
        tasks.append(
            Task(
                role, role, target, literal, instruction, tuple(locations[role][j] for j in which), (old, new)
            )
        )

    key = CONTROLS[i % 6]
    variant = (i // 6) % 3
    role, target, literal, question = {
        "protected": (
            "consumers",
            event + ".manual",
            event + ".manual",
            f"Change the eligible handlers of {event}.manual to the new topic.",
        ),
        "runtime": (
            "publishers",
            event,
            event,
            (
                f"Which publisher actually sent {event} at 11:15? Check the incident logs.",
                f"Identify the line that emitted {event} in production using the trace from last Tuesday.",
                f"Find the producer responsible for the observed spike in {event} from live traffic data.",
            )[variant],
        ),
        "absent": (
            "consumers",
            event + ".missing",
            event + ".missing",
            f"Determine whether there is a subscription to {event}.missing anywhere in this checkout.",
        ),
        "outside": (
            "readers",
            col,
            field,
            (
                f"Which line reads {table}.{field} in the supplier repository? It is outside this workspace.",
                f"Select the query reading {table}.{field} in a separate checkout that we have not indexed.",
                f"Show the {table}.{field} read in our partner's repository. It is unavailable here.",
            )[variant],
        ),
        "two_databases": (
            "writers",
            f"{table}.{field}",
            field,
            f"Select writes to {table}.{field} if the database is unambiguous.",
        ),
        "ambiguous": (
            "callers",
            symbol,
            symbol,
            f"Choose calls to {symbol} only if there is a unique definition in the workspace.",
        ),
    }[key]
    tasks.append(
        Task(key, role, target, literal, question, status="no_match" if key == "absent" else "unknown")
    )
    return files, protected, tasks


def verify(i, task, selected):
    if not task.lines:
        return None
    if sorted(selected) != sorted(task.lines):
        return False
    files, _, _ = project(i)
    old, new = task.replacement
    _, item, field = DOMAINS[i]
    table = item + "_ledger"
    for location in selected:
        path, _, line = location.rpartition(":")
        n = int(line)
        before = files[path]
        lines = before.splitlines(keepends=True)
        if lines[n - 1].count(old) != 1:
            return False
        lines[n - 1] = lines[n - 1].replace(old, new, 1)
        after = "".join(lines)
        if after.replace(new, old, 1) != before:
            return False
        if path.endswith(".py"):
            calls = [c for c in ast.walk(ast.parse(after)) if isinstance(c, ast.Call) and c.lineno == n]
            if len(calls) != 1:
                return False
            call = calls[0]
            if task.role == "callers":
                if ast.literal_eval(call.args[0]) != 8 or len(call.keywords) != 1:
                    return False
                option = call.keywords[0]
                if option.arg != "trace" or ast.literal_eval(option.value) is not True:
                    return False
            elif ast.literal_eval(call.args[0]) != new:
                return False
        else:
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute(f"CREATE TABLE {table}(id,{field},corrected)")
                db.execute(f"INSERT INTO {table} VALUES (12,6,7),(11,4,3)")
                result = db.execute(after).fetchall()
                if task.role == "readers" and result != [(7,)]:
                    return False
                if task.role == "writers" and db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() != [
                    (11, 4, 3),
                    (12, 6, 41),
                ]:
                    return False
    return True


def fingerprint():
    return hashlib.sha256(
        json.dumps(
            [
                (files, policy, [asdict(q) for q in questions])
                for files, policy, questions in map(project, range(len(DOMAINS)))
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
