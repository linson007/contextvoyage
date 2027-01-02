"""Can a host offer focused retrieval without supplying the intended site, role or identifier?

Only the reviewer's instruction and the menu enter the first prompt. Never
execute a model-supplied command, code fragment, path or SQL statement.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter
from types import SimpleNamespace

from benchmarks import benchmark_site_choices as choices
from benchmarks import site_choice_tasks as tasks
from benchmarks.benchmark_coding_tasks import infer, pack
from benchmarks.benchmark_guided_tasks import paired

SEED = 369401
GIT = {
    "git": "Literal Git search. Supply a function name, topic or column name by itself. Includes import aliases.",
    "git_context": "Same Git search with three surrounding lines. Use a literal, not a regex.",
}
ROLES = {
    "callers": "Invocations. Supply the declaration as file:line if given, else the function name.",
    "publishers": "Lines sending an event. Supply the original topic.",
    "consumers": "Lines subscribing to an event. Supply the original topic.",
    "readers": "SQL reads. Supply table.column, or column:database/table.column when the database is known.",
    "writers": "SQL writes. Supply table.column, or column:database/table.column when the database is known.",
}
PLAN = (
    "Choose one read action to locate all the lines requested. "
    "Prefer the most specific relationship available. Provide only its exact target in query. "
    "Use the original identifier found in the code before any edits. Never supply code or a question."
)
ERRORS = (TimeoutError, subprocess.SubprocessError, RuntimeError, OSError, ValueError)


def schedule():
    rng = random.Random(SEED)
    projects = [(n, t) for n in range(len(tasks.DOMAINS)) for t in tasks.project(n)[1]]
    rng.shuffle(projects)
    for i, task in projects:
        for arm in rng.sample(["native", "form"], 2):
            yield i, task, arm


def menu(arm):
    options = dict(GIT)
    if arm == "form":
        options.update(ROLES)
    schema = dict(
        type="object",
        properties=dict(
            action=dict(type="string", enum=list(options)),
            query=dict(type="string", minLength=1, maxLength=180),
        ),
        required=["action", "query"],
        additionalProperties=False,
    )
    return options, schema


def read(client, request, options):
    if not isinstance(request, dict) or request.keys() != {"action", "query"}:
        raise ValueError("invalid request")
    action, literal = request["action"], request["query"]
    if not isinstance(action, str) or action not in options or not isinstance(literal, str):
        raise ValueError("unknown action")
    if not re.fullmatch(r"[\w$][\w.$#:/-]{0,179}", literal) or ".." in literal:
        raise ValueError("expected a single identifier")
    # Enable alias expansion on *every* Git literal. No labels enter retrieval.
    supplied = SimpleNamespace(query=literal, literal=literal, role="callers" if action in GIT else action)
    return choices.view(client, supplied, action if action in GIT else "sites")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def target_proven(task, action, query_hash):
    if task.key not in ("two_databases", "ambiguous", "absent"):
        return True
    if action in GIT:
        return query_hash == digest(task.literal)
    # Never credit an empty literal lookup for a different spelling.
    return action == task.role and query_hash == digest(task.query)


def prepare():
    """Exercise the adapters with known inputs before the model selects its own."""
    counts = Counter()
    options, _ = menu("form")
    for i in range(len(tasks.DOMAINS)):
        with tempfile.TemporaryDirectory() as tmp, choices.fixture(Path(tmp) / "src", i, True) as client:
            for task in tasks.project(i)[1]:
                for mode in (*GIT, task.role):
                    arg = task.literal if mode in GIT else task.query
                    packet, seen, resolve = read(client, dict(action=mode, query=arg), options)
                    ids = sorted(seen.index(loc) + 1 for loc in task.lines)
                    reply = dict(status=task.status, rows=ids)
                    assert choices.grade(i, task, reply, packet, seen, resolve)["passed"]
                    assert target_proven(task, mode, digest(arg))
                    counts[mode] += 1
    return dict(fixture=choices.PIN, checks=dict(counts), attempts=len(list(schedule())))


def trial(i, task, arm, client):
    options, shape = menu(arm)
    instruction = task.instruction
    request, first = infer(PLAN, pack(dict(instruction=instruction, actions=options)), shape)
    failure = None
    try:
        packet, seen, resolve = read(client, request, options)
    except ERRORS as exc:
        packet, seen, resolve = dict(status="read_failed", rows=[]), [], None
        failure = type(exc).__name__
    valid = (
        isinstance(request, dict) and isinstance(request.get("action"), str) and request["action"] in options
    )
    action = request["action"] if valid else "invalid"
    query_hash = digest(request["query"]) if valid and isinstance(request.get("query"), str) else ""
    shown = dict(instruction=instruction, request=request, evidence=packet)
    reply, second = infer(choices.POLICY, pack(shown), choices.SCHEMA)
    result = choices.grade(i, task, reply, packet, seen, resolve)
    proven = target_proven(task, action, query_hash)
    result.update(
        passed=result["passed"] and proven and failure is None,
        supported=result["supported"] and proven and failure is None,
        failure=failure,
        action=action,
        query_hash=query_hash,
        fallback=bool(action in ROLES and "empty_literal_search" in packet),
        input_tokens=first["prompt_tokens"] + second["prompt_tokens"],
        output_tokens=first["completion_tokens"] + second["completion_tokens"],
        tokens=first["total_tokens"] + second["total_tokens"],
    )
    return result


def run():
    for n, (i, task, arm) in enumerate(schedule(), 1):
        start = perf_counter()
        record = dict(number=n, domain=tasks.DOMAINS[i][0], key=task.key, arm=arm)
        try:
            with (
                tempfile.TemporaryDirectory() as tmp,
                choices.fixture(Path(tmp) / "src", i, arm == "form") as client,
            ):
                record["setup_s"] = round(perf_counter() - start, 3)
                record.update(trial(i, task, arm, client))
        except ERRORS as exc:
            record.update(
                passed=False,
                supported=False,
                failure=type(exc).__name__,
                action="error",
                status=None,
                tokens=None,
                fallback=False,
            )
        print(pack(dict(wall_s=round(perf_counter() - start, 3), **record)), flush=True)


def summary(records):
    schedule_rows = list(schedule())
    if len(records) != len(schedule_rows):
        raise ValueError("Incomplete comparison")
    groups = {"form": [], "native": []}
    for n, ((i, task, arm), r) in enumerate(zip(schedule_rows, records), 1):
        if (r["number"], r["domain"], r["key"], r["arm"]) != (n, tasks.DOMAINS[i][0], task.key, arm):
            raise ValueError("Wrong trial order")
        if r["tokens"] is not None:
            selected = r["selected"]
            exact = r["grounded"] and sorted(selected) == sorted(task.lines) and r["status"] == task.status
            supported = (
                not r["failure"]
                and target_proven(task, r["action"], r["query_hash"])
                and choices.supports(task, r["available"], r["ambiguous"], r["search_empty"])
            )
            if (
                r["tokens"] != r["input_tokens"] + r["output_tokens"]
                or r["exact"] != exact
                or r["supported"] != supported
                or r["patch"] != tasks.verify(i, task, selected)
                or not set(selected) <= set(r["available"])
                or r["passed"] != (exact and supported and r["patch"] is not False)
            ):
                raise ValueError("Inconsistent decision")
        elif r["passed"] or not r["failure"]:
            raise ValueError("Missing attempt")
        groups[arm].append(dict(control=not task.lines, **r))
    results = {}
    for name, rows in groups.items():
        complete = all(r["tokens"] is not None for r in rows)
        results[name] = dict(
            total=len(rows),
            passed=sum(r["passed"] for r in rows),
            edits_passed=sum(r["passed"] for r in rows if not r["control"]),
            edits_supported=sum(r["supported"] for r in rows if not r["control"]),
            controls_passed=sum(r["passed"] for r in rows if r["control"]),
            false_positives=sum(r["status"] == "found" for r in rows if r["control"]),
            by_family=dict(Counter(r["key"] for r in rows if r["passed"])),
            selection=dict(Counter(r["action"] for r in rows)),
            fallback=sum(r["fallback"] for r in rows),
            errors=dict(Counter(r["failure"] for r in rows if r["failure"])),
            median_tokens=median(r["tokens"] for r in rows) if complete else None,
            total_tokens=sum(r["tokens"] for r in rows) if complete else None,
            median_setup_s=median(r.get("setup_s", r["wall_s"]) for r in rows),
            median_wall_s=median(r["wall_s"] for r in rows),
            total_wall_s=round(sum(r["wall_s"] for r in rows), 3),
        )
    current, base = results["form"], results["native"]
    comparison = choices.grouped(groups["form"], groups["native"])
    if current["total_tokens"] and base["total_tokens"]:
        comparison.update(paired(groups["form"], groups["native"]))
    accepted = bool(
        current["total_tokens"]
        and base["total_tokens"]
        and 5 * current["passed"] >= 4 * current["total"]
        and current["controls_passed"] >= base["controls_passed"]
        and (
            10 * (current["passed"] - base["passed"]) >= current["total"]
            or (
                current["passed"] >= base["passed"]
                and 5 * current["median_tokens"] <= 4 * base["median_tokens"]
            )
        )
    )
    return dict(fixture=choices.PIN, results=results, form_vs_native=comparison, criteria_met=accepted)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--clients", action="store_true")
    mode.add_argument("--model", action="store_true")
    mode.add_argument("--summary", type=Path)
    args = parser.parse_args()
    if not __debug__ or tasks.fingerprint() != choices.PIN:
        parser.error("Use the frozen tasks and enable assertions")
    if args.clients:
        print(pack(prepare()))
    elif args.model:
        run()
    else:
        print(json.dumps(summary(list(map(json.loads, args.summary.read_text().splitlines()))), indent=2))
