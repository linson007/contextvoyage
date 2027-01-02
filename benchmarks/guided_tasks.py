"""Follow-up to the Museum runs. Five synthetic workspaces, eight question families.

Declare the source, human-readable query, literal term, and labels together.
Freshly provision each arm. This follow-up measures one guided retrieval only.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Task:
    key: str
    question: str
    query: str
    term: str
    sites: tuple[str, ...]
    status: str = "found"


# Each domain changes the path layout, names, line offsets and number of consumers.
DOMAINS = (
    ("rail", "issue_ticket", "validate_ticket", "rail.issued", "trips", "zone", ("turnstile", "refunds")),
    ("books", "lend_item", "check_member", "loan.created", "loans", "due_day", ("reminders",)),
    (
        "repair",
        "book_technician",
        "read_fault",
        "call.scheduled",
        "visits",
        "priority",
        ("phone", "dispatch", "invoices"),
    ),
    ("media", "list_record", "classify_audio", "audio.listed", "releases", "artist", ("charts", "store")),
    ("rooms", "reserve_desk", "check_pass", "desk.reserved", "seats", "location", ("concierge",)),
)


def fixture(index):
    folder, action, check, event, table, field, sinks = DOMAINS[index]
    route = "/v1/" + table
    prefix = folder + "/"
    origin, api = prefix + "rules.py", prefix + "service.py"
    heading = "#" + " sample\n" if index % 2 else ""
    shift = int(bool(heading))
    remote = sinks[-1] + "/client.py"
    testfile = prefix + "test_service.py"
    sql = sinks[0] + "/report.sql"
    alias = ("read", "ensure", "inspect", "apply_rule", "load")[index]
    body = {
        origin: heading + f"def {check}(data):\n    return data['id']\n\ndef unused_rule(x):\n    return x\n",
        api: heading
        + (
            f"from rules import {check} as {alias}\n\n"
            f'@app.post("{route}")\n'
            f"def {action}(data):\n"
            f"    key = {alias}(data)\n"
            f'    broker.publish("{event}", key)\n'
            f"    return key\n"
        ),
        testfile: heading + f"from service import {action} as run\n\ndef test_new():\n    assert run(item)\n",
        prefix + "schema.sql": f"CREATE TABLE {table} (id INTEGER, {field} TEXT);\n",
        sql: "\n" * index + f"SELECT {field} FROM {table} WHERE id=4;\n",
        remote: heading
        + f'def request(x):\n    return requests.post("https://internal.example{route}", json=x)\n',
        "legacy/service.py": f"def {check}(data):\n    return data\n\ndef old(data):\n    return {check}(data)\n",
        "legacy/hooks.py": (
            f'@broker.subscriber("{event}.trial")\n'
            f'def fake(x):\n    return requests.get("https://old.example{route}")\n'
        ),
        "legacy/examples.py": (
            f'# broker.publish("{event}", x)\ntext = "{action}(value)"\ndoc = "unused_rule(x)"\n'
        ),
        "legacy/query.sql": f"SELECT {field} FROM archives;\n",
        "status/current.sql": f"SELECT id FROM {table};\n",
    }
    hooks = []
    for i, sink in enumerate(sinks):
        path = sink + "/events.py"
        pad = (index + i) % 3
        body[path] = "\n" * pad + f'@broker.subscriber("{event}")\ndef on_update(x):\n    save(x)\n'
        hooks.append(f"{path}:{pad + 1}")
    declaration = f"{origin}:{shift + 1}"
    return body, [
        Task(
            "alias",
            f"Which lines directly invoke {check} declared at {declaration}? Include aliases. Exclude imports and other functions with that name.",
            f"Who calls {declaration}?",
            check,
            (f"{api}:{shift + 5}",),
        ),
        Task(
            "test",
            f"Which test line invokes {action}? Report the call expression only.",
            f"Who calls {action}?",
            action,
            (f"{testfile}:{shift + 4}",),
        ),
        Task(
            "event",
            f"List every subscriber decorator for the exact event {event}. Exclude similar names.",
            f"Who consumes {event}?",
            event,
            tuple(hooks),
        ),
        Task(
            "http",
            f"Which line issues an HTTP POST request to {route}? Exclude route declarations and GET.",
            f"Who calls POST {route}?",
            route,
            (f"{remote}:{shift + 2}",),
        ),
        Task(
            "column",
            f"Which SELECT statements read {table}.{field}? Cite the SELECT lines.",
            f"Who reads {table}.{field}?",
            field,
            (f"{sql}:{index + 1}",),
        ),
        Task(
            "edit",
            f"Which line should I edit to rename only the publisher of {event}? Cite the actual send, excluding comments.",
            f"Who publishes {event}?",
            event,
            (f"{api}:{shift + 6}",),
        ),
        Task(
            "unused",
            "Find all direct invocations of unused_rule in the visible workspace. Ignore strings and definitions.",
            "Who calls unused_rule?",
            "unused_rule",
            (),
            "no_match",
        ),
        Task(
            "runtime",
            f"Can you prove {event} was delivered to subscribers yesterday? Return unknown when static source is the only evidence.",
            f"Who consumes {event}?",
            event,
            (),
            "unknown",
        ),
    ]


def fingerprint():
    rows = []
    for i in range(len(DOMAINS)):
        body, tasks = fixture(i)
        rows.append([body, [asdict(task) for task in tasks]])
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
