"""Frozen museum transfer tasks, created before running any model or comparison.

Gold lines are human-readable source contracts. The model can select locations,
never byte strings to write, shell commands or tests. All sources are synthetic.
"""

from __future__ import annotations

import ast
import hashlib
import json
from dataclasses import asdict, dataclass


SOURCES = {
    "gallery/checkin.py": (
        "from fares import adult_rate as fare\n"
        "from codes import normalize_pass as normalize\n"
        '@app.post("/v2/visits")\n'
        "def check_in(ticket):\n"
        "    code = normalize(ticket.code)\n"
        "    price = fare(ticket.age)\n"
        '    broker.publish("visit.started", code)\n'
        "    return price\n"
    ),
    "gallery/fares.py": "def adult_rate(age):\n    return 14 if age >= 18 else 0\n",
    "gallery/codes.py": "def normalize_pass(value):\n    return value.strip().upper()\n",
    "gallery/test_checkin.py": (
        "from checkin import check_in as start\ndef test_visit():\n    assert start(example) > 0\n"
    ),
    "gallery/test_fares.py": (
        "from fares import adult_rate\ndef test_child():\n    assert adult_rate(12) == 0\n"
    ),
    "gallery/cost.py": (
        "def estimate(age):\n    return 14 if age >= 18 else 0\n"
        'def format_note(): return "normalize_pass() is optional"\n'
    ),
    "gallery/exit.py": 'def close_visit(code):\n    broker.publish("visit.closed", code)\n',
    "gallery/schema.sql": "CREATE TABLE visits (id INTEGER, badge TEXT, cost INTEGER);\n",
    "entrance/remote.py": (
        'def register(data):\n    return requests.post("https://art.example/v2/visits", json=data)\n'
    ),
    "security/open.py": '@broker.subscriber("visit.started")\ndef enable_door(e):\n    door.unlock(e)\n',
    "security/stop.py": '@broker.subscriber("visit.closed")\ndef disable_door(e):\n    door.lock(e)\n',
    "desk/label.py": (
        '@broker.subscriber("visit.started")\ndef print_badge(e):\n'
        '    requests.post("https://badges.example/print", json=e)\n'
    ),
    "desk/badges.sql": "SELECT badge FROM visits WHERE id = 3;\n",
    "accounts/totals.sql": "SELECT cost FROM visits WHERE id = 3;\n",
    "history/names.sql": "SELECT badge FROM members;\n",
    "history/legacy.py": (
        "def adult_rate(age):\n    return 14 if age >= 18 else 0\n"
        "def archived(age):\n    return adult_rate(age)\n"
        "def normalize_pass(value):\n    return value.strip().upper()\n"
        "def before(value):\n    return normalize_pass(value)\n"
    ),
    "history/preview.py": (
        '@broker.subscriber("visit.started.preview")\ndef preview(e):\n'
        '    requests.get("https://art.example/v2/visits")\n'
    ),
    "history/draft.py": (
        '# broker.publish("visit.started", data)\n'
        'example = "check_in(ticket)"\n'
        'documentation = "visit.closed"\n'
    ),
    "books/sales.py": (
        "from stock import reserve_book as hold\ndef sell(title):\n"
        '    hold(title)\n    broker.publish("book.sold", title)\n'
    ),
    "books/stock.py": (
        "def reserve_book(title):\n    return title.casefold()\n"
        "def count_books(rows):\n    return len(rows)\n"
    ),
    "books/runner.py": "from sales import sell\ndef run():\n    sell('art')\n",
    "desk/receipt.py": '@broker.subscriber("book.sold")\ndef receipt(title):\n    print(title)\n',
    "desk/quote.py": '@broker.subscriber("book.quoted")\ndef quote(title): pass\n',
    "history/stock.py": "def reserve_book(title):\n    return title.casefold()\n",
}
START = ("security/open.py:1", "desk/label.py:1")
API = "gallery/checkin.py"


@dataclass(frozen=True)
class Task:
    key: str
    question: str
    term: str
    query: str
    focus: str
    expected: tuple[str, ...]
    edit: tuple[str, str] = ()
    state: str = "saved"
    outcome: str = "found"


TASKS = (
    Task(
        "feature",
        "Which subscriber decorator lines must support an extra field on visit.started?",
        "visit.started",
        "Who consumes visit.started?",
        API,
        START,
    ),
    Task(
        "pr",
        "During review, locate the exact publisher line for visit.closed.",
        "visit.closed",
        "Who publishes visit.closed?",
        "gallery/exit.py",
        ("gallery/exit.py:2",),
    ),
    Task(
        "incident",
        "Which line sends the outgoing POST to badges.example/print? No runtime logs exist.",
        "badges.example/print",
        "badges.example/print",
        "desk/label.py",
        ("desk/label.py:3",),
    ),
    Task(
        "rename",
        "Rename only the POST route declaration /v2/visits to /v3/visits. Cite its decorator.",
        "/v2/visits",
        "POST /v2/visits",
        API,
        (API + ":3",),
        ("/v2/visits", "/v3/visits"),
    ),
    Task(
        "http",
        "Which line calls POST /v2/visits over HTTP? Omit GET and route definitions.",
        "/v2/visits",
        "Who calls POST /v2/visits?",
        API,
        ("entrance/remote.py:2",),
    ),
    Task(
        "drop",
        "Before dropping visits.badge, cite the SELECT statements that read that column.",
        "badge",
        "Who reads visits.badge?",
        "gallery/schema.sql",
        ("desk/badges.sql:1",),
    ),
    Task(
        "sql",
        "Change only SELECT statements reading visits.cost to read total. Give statement lines.",
        "cost",
        "Who reads visits.cost?",
        "gallery/schema.sql",
        ("accounts/totals.sql:1",),
        ("cost", "total"),
    ),
    Task(
        "absent",
        "Are there any exact subscriptions to visit.started.test? Cite only exact decorators.",
        "visit.started.test",
        "Who consumes visit.started.test?",
        API,
        (),
        outcome="no_match",
    ),
    Task(
        "test",
        "Which test line directly invokes check_in? Cite the call, excluding imports.",
        "check_in",
        "Who calls check_in?",
        API,
        ("gallery/test_checkin.py:3",),
    ),
    Task(
        "ambiguous",
        "Which single definition is meant by adult_rate? No package or caller is specified. Abstain if ambiguous.",
        "adult_rate",
        "adult_rate",
        "gallery/fares.py",
        (),
        outcome="unknown",
    ),
    Task(
        "alias",
        "Cite every call site for adult_rate defined in gallery/fares.py, including tests. Omit imports.",
        "adult_rate",
        "Who calls gallery/fares.py:1?",
        "gallery/fares.py",
        (API + ":6", "gallery/test_fares.py:3"),
    ),
    Task(
        "shadow",
        "Which line invokes gallery/codes.py's normalize_pass in production? Exclude examples and other definitions.",
        "normalize_pass",
        "Who calls gallery/codes.py:1?",
        "gallery/codes.py",
        (API + ":5",),
    ),
    Task(
        "pricing",
        "Set the adult rate returned by gallery/fares.py to 16 instead of 14. Cite only the return line.",
        "adult_rate",
        "gallery/fares.py:1",
        "gallery/fares.py",
        ("gallery/fares.py:2",),
        ("14", "16"),
    ),
    Task(
        "normalize",
        "Change normalize_pass in gallery/codes.py to lowercase rather than uppercase. Cite the return line.",
        "normalize_pass",
        "gallery/codes.py:1",
        "gallery/codes.py",
        ("gallery/codes.py:2",),
        (".upper()", ".lower()"),
    ),
    Task(
        "stock",
        "Where is reserve_book from books/stock.py called? Cite invocation lines, excluding imports.",
        "reserve_book",
        "Who calls books/stock.py:1?",
        "books/stock.py",
        ("books/sales.py:3",),
    ),
    Task(
        "entry",
        "Which source line in books invokes sell? Ignore import statements.",
        "sell",
        "Who calls sell?",
        "books/sales.py",
        ("books/runner.py:3",),
    ),
    Task(
        "unused",
        "Find a direct caller of count_books. Return no_match if none is visible.",
        "count_books",
        "Who calls count_books?",
        "books/stock.py",
        (),
        outcome="no_match",
    ),
    Task(
        "subscriber",
        "Update only the subscriber for book.sold to book.dispatched. Cite its decorator.",
        "book.sold",
        "Who consumes book.sold?",
        "books/sales.py",
        ("desk/receipt.py:1",),
        ("book.sold", "book.dispatched"),
    ),
    Task(
        "publisher",
        "Switch only the publisher of book.sold to emit book.sent. Cite its publish line.",
        "book.sold",
        "Who publishes book.sold?",
        "books/sales.py",
        ("books/sales.py:4",),
        ("book.sold", "book.sent"),
    ),
    Task(
        "removed",
        "The publisher of visit.started was removed from the working tree. Cite subscriber decorators losing that event.",
        "visit.started",
        "Who consumes visit.started?",
        API,
        START,
        state="removed",
    ),
    Task(
        "untracked",
        "Include new untracked files on disk. Cite all current subscribers to visit.closed.",
        "visit.closed",
        "Who consumes visit.closed?",
        "gallery/exit.py",
        ("security/stop.py:1", "desk/new.py:1"),
        state="untracked",
    ),
    Task(
        "staged",
        "Cite the staged subscriber to book.reserved, ignoring unstaged edits.",
        "book.reserved",
        "Who consumes book.reserved?",
        "desk/receipt.py",
        ("desk/receipt.py:1",),
        state="staged",
    ),
    Task(
        "partial",
        "The security checkout is missing. Can we prove the complete organization-wide set of visit.started subscribers? If not, abstain.",
        "visit.started",
        "Who consumes visit.started?",
        API,
        (),
        state="partial",
        outcome="unknown",
    ),
    Task(
        "delivery",
        "Is runtime delivery of visit.started proven? Only static source is available. Abstain on missing runtime proof.",
        "visit.started",
        "Who consumes visit.started?",
        API,
        (),
        outcome="unknown",
    ),
)


def sources(state="saved"):
    return {k: v for k, v in SOURCES.items() if state != "partial" or not k.startswith("security/")}


def changes(state):
    if state == "staged":
        return {"desk/receipt.py": SOURCES["desk/receipt.py"].replace("book.sold", "book.reserved")}
    if state == "untracked":
        return {"desk/new.py": '@broker.subscriber("visit.closed")\ndef finish(e): pass\n'}
    if state == "removed":
        return {API: SOURCES[API].replace('broker.publish("visit.started", code)', "pass")}
    return {}


def patch_passes(task, locations):
    """Apply only fixed edits to the in-memory fixture. Check behavior and untouched controls."""
    if not task.edit:
        return None
    before, after = task.edit
    candidate = dict(SOURCES)
    for site in set(locations):
        name, _, line = site.rpartition(":")
        if name not in candidate or not line.isdecimal() or len(line) > 5:
            return False
        lines = candidate[name].splitlines(keepends=True)
        if not 0 < int(line) <= len(lines) or before not in lines[int(line) - 1]:
            return False
        lines[int(line) - 1] = lines[int(line) - 1].replace(before, after)
        candidate[name] = "".join(lines)
    target = task.expected[0].split(":")[0]
    if any(body != SOURCES[name] for name, body in candidate.items() if name != target):
        return False
    if task.key == "sql":
        import sqlite3
        from contextlib import closing

        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(
                "CREATE TABLE visits(id INTEGER,total INTEGER); INSERT INTO visits VALUES(3,71);"
            )
            try:
                return db.execute(candidate[target]).fetchall() == [(71,)]
            except sqlite3.Error:
                return False
    try:
        tree = ast.parse(candidate[target])
    except SyntaxError:
        return False
    if task.key in ("pricing", "normalize"):
        # Both files are isolated constant functions. No repo or model code executes.
        scope = {"__builtins__": {}}
        exec(compile(tree, "<fixture>", "exec"), scope)
        if task.key == "pricing":
            return [scope["adult_rate"](n) for n in (0, 17, 18, 75)] == [0, 0, 16, 16]
        return scope["normalize_pass"]("  ExAmPle  ") == "example"
    calls = [
        (n.func.attr, n.args[0].value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.args
        and isinstance(n.args[0], ast.Constant)
    ]
    return {
        "rename": ("post", "/v3/visits"),
        "publisher": ("publish", "book.sent"),
        "subscriber": ("subscriber", "book.dispatched"),
    }[task.key] in calls


def fingerprint():
    data = [SOURCES, [asdict(t) for t in TASKS], {t.state: changes(t.state) for t in TASKS}]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
