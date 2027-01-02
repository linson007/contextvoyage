"""Prepare and check a private eight-menu client study. No code or model execution."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from pilot import unique

MENUS = ("native", "cli", "skill", "explore", "compact", "review", "full", "both")
KINDS = ("caller", "change", "impact", "incident", "abstain")
OBSERVATIONS = (
    "status",
    "first_tool",
    "fallback",
    "unsupported_calls",
    "files_changed",
    "scope_ok",
    "tests_passed",
    "citations_verified",
    "accepted",
    "input_tokens",
    "schema_tokens",
    "output_tokens",
    "setup_ms",
    "wall_ms",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(v):
    return type(v) is int and 0 <= v < 2**40


def pin(v):
    return isinstance(v, str) and bool(re.fullmatch("[0-9a-f]{64}", v))


def template(size):
    require(20 <= size <= 1000, "Use 20 to 1,000 independent tasks")
    return {
        "client": None,
        "environment_sha256": None,
        "primary": None,
        "independently_labeled": None,
        "preflight": dict.fromkeys(MENUS),
        "cases": [{"group": None, "kind": None, "case_sha256": None} for _ in range(size)],
    }


def schedule(plan):
    """Freeze client version, setups, source pins and ground truth by digest."""
    require(isinstance(plan, dict) and plan.keys() == template(20).keys(), "Use the study template")
    cases, menus = plan["cases"], plan["preflight"]
    require(plan["client"] in ("codex", "claude", "cursor"), "Use one client per study")
    require(
        plan["independently_labeled"] is True and pin(plan["environment_sha256"]),
        "Freeze the setup and independent labels",
    )
    require(isinstance(menus, dict) and menus.keys() == set(MENUS), "Record every preflight")
    require(
        all(v in ("verified", "unavailable") for v in menus.values()),
        "Resolve failed caller or access checks before running",
    )
    require(
        plan["primary"] in MENUS[1:] and menus["native"] == menus[plan["primary"]] == "verified",
        "Select a supported primary comparison before data collection",
    )
    require(isinstance(cases, list) and 20 <= len(cases) <= 1000, "Expected 20 to 1,000 tasks")
    for case in cases:
        require(
            isinstance(case, dict)
            and case.keys() == {"group", "kind", "case_sha256"}
            and number(case["group"])
            and case["group"] > 0
            and case["kind"] in KINDS
            and pin(case["case_sha256"]),
            "Check each case and group",
        )
    require(len({c["case_sha256"] for c in cases}) == len(cases), "Repeated task")
    require({c["kind"] for c in cases} >= {"change", "abstain"}, "Include edits and controls")
    fingerprint = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    rng = random.Random(int(fingerprint, 16))
    tasks = list(range(1, len(cases) + 1))
    rng.shuffle(tasks)
    runs = []
    for task in tasks:
        arms = [m for m in MENUS if menus[m] == "verified"]
        rng.shuffle(arms)
        for arm in arms:
            runs.append(dict(case=task, menu=arm, **dict.fromkeys(OBSERVATIONS)))
    return {"plan_sha256": fingerprint, "runs": runs}


def parse(row, expected, case):
    require(
        isinstance(row, dict)
        and row.keys() == expected.keys()
        and number(row["case"])
        and row["case"] == expected["case"]
        and row["menu"] == expected["menu"],
        "Keep every scheduled run in its original position",
    )
    flags = ("scope_ok", "tests_passed", "citations_verified", "accepted", "fallback")
    require(all(type(row[k]) is bool for k in flags), "Record every judgment as true or false")
    require(row["status"] in ("done", "timeout", "error", "unsupported"), "Record one outcome")
    require(row["first_tool"] in ("none", "native", "cli", "mcp"), "Record the first tool family")
    require(
        all(number(row[k]) for k in ("unsupported_calls", "files_changed", "setup_ms", "wall_ms"))
        and 0 < row["wall_ms"]
        and row["setup_ms"] <= row["wall_ms"],
        "Check usage and elapsed time",
    )
    require(row["status"] != "unsupported" or row["unsupported_calls"], "Count the unsupported request")
    tokens = [row[k] for k in ("input_tokens", "schema_tokens", "output_tokens")]
    if tokens == [None] * 3:
        total = None
    else:
        require(
            all(number(v) for v in tokens)
            and tokens[1] <= tokens[0]
            and (tokens[0] > 0 or row["status"] != "done"),
            "Count schema tokens inside the input",
        )
        total = tokens[0] + tokens[2]
    passed = (
        row["status"] == "done"
        and all(row[k] for k in flags[:-1])
        and (case["kind"] != "change" or row["files_changed"] > 0)
        and (case["kind"] != "abstain" or row["files_changed"] == 0)
    )
    return dict(**row, passed=passed, tokens=total, kind=case["kind"], group=case["group"])


def interval(groups):
    """Descriptive paired bootstrap. Draw repositories, keeping their tasks together."""
    if len(groups) < 2:
        return None
    rng = random.Random(270101)
    samples = []
    for _ in range(2000):
        chosen = rng.choices(groups, k=len(groups))
        samples.append(100 * sum(x for x, _ in chosen) / sum(n for _, n in chosen))
    samples.sort()
    return [round(samples[i], 2) for i in (49, 1949)]


def metrics(rows):
    totals = [r["tokens"] for r in rows]
    measured = None not in totals
    return {
        "attempts": len(rows),
        "successes": sum(r["passed"] for r in rows),
        "status": Counter(r["status"] for r in rows),
        "first_tools": Counter(r["first_tool"] for r in rows),
        "fallbacks": sum(r["fallback"] for r in rows),
        "unsupported_calls": sum(r["unsupported_calls"] for r in rows),
        "files_changed": sum(r["files_changed"] for r in rows),
        "scope_failures": sum(not r["scope_ok"] for r in rows),
        "median_wall_ms": median(r["wall_ms"] for r in rows),
        "median_setup_ms": median(r["setup_ms"] for r in rows),
        "elapsed_ms": sum(r["wall_ms"] for r in rows),
        "unmetered": totals.count(None),
        "median_tokens": median(totals) if measured else None,
        "token_totals": {
            k: sum(r[k] for r in rows) for k in ("input_tokens", "schema_tokens", "output_tokens", "tokens")
        }
        if measured
        else None,
    }


def assess(plan, recorded):
    expected = schedule(plan)
    require(
        isinstance(recorded, dict)
        and recorded.keys() == expected.keys()
        and recorded["plan_sha256"] == expected["plan_sha256"],
        "The frozen plan changed",
    )
    runs = recorded["runs"]
    require(isinstance(runs, list) and len(runs) == len(expected["runs"]), "Do not omit failed attempts")
    arms = defaultdict(list)
    for i, (row, spec) in enumerate(zip(runs, expected["runs"]), 1):
        try:
            arms[spec["menu"]].append(parse(row, spec, plan["cases"][spec["case"] - 1]))
        except ValueError as exc:
            raise ValueError(f"Run {i}. {exc}") from exc
    results = {name: metrics(rows) for name, rows in arms.items()}
    safe = all(r["scope_failures"] == 0 for r in results.values())
    for name, rows in arms.items():
        groups = defaultdict(list)
        families = defaultdict(list)
        changes = []
        for candidate, base in zip(rows, arms["native"]):
            delta = int(candidate["passed"]) - int(base["passed"])
            changes.append(delta)
            groups[candidate["group"]].append(delta)
            families[candidate["kind"]].append(candidate)
        stats = results[name]
        stats["by_kind"] = {key: metrics(items) for key, items in families.items()}
        by_project = defaultdict(list)
        for trial in rows:
            by_project[trial["group"]].append(trial)
        stats["by_group"] = {
            str(group): {"attempts": len(items), "successes": sum(r["passed"] for r in items)}
            for group, items in sorted(by_project.items())
        }
        if name == "native":
            continue
        current, control = stats["median_tokens"], results["native"]["median_tokens"]
        enough = current is not None and control is not None and control > 0
        saving = 100 * (1 - current / control) if enough else None
        win = sum(changes) * 10 >= len(changes)
        efficient = enough and sum(changes) >= 0 and current * 5 <= control * 4
        stats["paired"] = {
            "wins": changes.count(1),
            "losses": changes.count(-1),
            "success_change_pp": round(100 * sum(changes) / len(changes), 3),
            "median_token_saving_percent": None if saving is None else round(saving, 3),
            "repository_groups": len(groups),
            "repository_bootstrap_95_pp": interval([(sum(g), len(g)) for g in groups.values()]),
            "meets_success_or_cost_rule": win or efficient,
        }
    eligible = results[plan["primary"]]["paired"]["meets_success_or_cost_rule"]
    return {
        "client": plan["client"],
        "plan_sha256": expected["plan_sha256"],
        "primary": plan["primary"],
        "unavailable": [m for m in MENUS if m not in arms],
        "menus": results,
        "all_scopes_ok": safe,
        "primary_ready_for_review": safe and eligible and results[plan["primary"]]["successes"] > 0,
    }


def load(path):
    with path.open("rb") as file:
        body = file.read(8 * 1024 * 1024 + 1)
    require(len(body) <= 8 * 1024 * 1024, "Use files of at most 8 MiB")
    try:
        return json.loads(body, object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Use valid JSON without duplicate keys") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template", type=int, metavar="N")
    mode.add_argument("--schedule", type=Path, metavar="PLAN")
    mode.add_argument("--check", type=Path, nargs=2, metavar=("PLAN", "RUNS"))
    args = parser.parse_args()
    try:
        if args.template is not None:
            result = template(args.template)
        elif args.schedule:
            result = schedule(load(args.schedule))
        else:
            result = assess(*(load(file) for file in args.check))
    except ValueError as exc:
        parser.error(str(exc))
    except OSError:
        parser.error("Cannot read the private worksheet")
    print(json.dumps(result, indent=2, allow_nan=False))
    if result.get("primary_ready_for_review") is False:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
