"""Compare paired, externally adjudicated agent runs without executing patches or contacting models."""

import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path

from contextvoyage.json_util import unique

ARMS = ("grep", "grep+context")
FIVE_ARMS = ("grep", "lexical", "graph", "hybrid", "planned")
METRICS = ("tokens", "tool_calls", "latency_ms", "cost")


def locations(items):
    if not isinstance(items, list) or not all(isinstance(x, str) and x.strip() for x in items):
        raise ValueError("Use a list of opaque finding or incident IDs")
    if len(items) != len(set(items)):
        raise ValueError("Duplicate outcome IDs")
    return set(items)


def outcome(case, run):
    """Count incomplete trials as failures, including on clean and quiet controls."""
    complete = run["completed"]
    if type(complete) is not bool:
        raise ValueError("Specify whether each run completed")
    if case["task"] == "coding":
        if any(type(run[key]) is not bool for key in ("tests_passed", "accepted")):
            raise ValueError("Supply test results and independent acceptance")
        return complete and run["tests_passed"] and run["accepted"]
    expected = locations(case["expected"])
    found = locations(run["found"])
    return complete and expected == found


def summarize(task, pairs, arm):
    rows = [(case, runs[arm]) for case, runs in pairs]
    successes = sum(outcome(case, run) for case, run in rows)
    totals = {key: sum(run[key] for _, run in rows) for key in METRICS}
    result = {
        "successes": successes,
        "success_rate": successes / len(rows),
        "incomplete": sum(not run["completed"] for _, run in rows),
        "mean": {key: value / len(rows) for key, value in totals.items()},
        "cost_per_success": totals["cost"] / successes if successes else None,
    }
    if task != "coding":
        controls = [run for case, run in rows if not case["expected"]]
        correct = sum(len(set(case["expected"]) & set(run["found"])) for case, run in rows)
        reported = sum(len(run["found"]) for _, run in rows)
        expected = sum(len(case["expected"]) for case, _ in rows)
        result.update(
            precision=correct / reported if reported else None,
            recall=correct / expected if expected else None,
            controls=len(controls),
            false_alarms=sum(bool(run["found"]) for run in controls),
            correct_abstentions=sum(run["completed"] and not run["found"] for run in controls),
        )
    return result


def compare(labels, trials, *, five_arms=False):
    arms = FIVE_ARMS if five_arms else ARMS
    cases = {}
    pairs = defaultdict(dict)
    for case in labels:
        key = case["id"]
        pins = case["revisions"]
        if (
            not isinstance(key, str)
            or not key.strip()
            or key in cases
            or case["task"] not in ("coding", "review", "incident")
            or case["independent"] is not True
            or not isinstance(pins, dict)
            or not pins
            or not all(
                isinstance(v, str) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", v)
                for v in pins.values()
            )
        ):
            raise ValueError("Require distinct, independently labeled cases with full commit pins")
        cases[key] = case
    for run in trials:
        key, arm = run["id"], run["arm"]
        if key not in cases or arm not in arms or arm in pairs[key]:
            raise ValueError("Unexpected or duplicate trial")
        if (
            run["revisions"] != cases[key]["revisions"]
            or run["adjudicated"] is not True
            or not isinstance(run["model"], str)
            or not run["model"].strip()
            or type(run["token_budget"]) is not int
            or run["token_budget"] <= 0
        ):
            raise ValueError("Check revisions, model, budget and adjudication")
        if any(
            type(run[k]) not in (int, float) or not math.isfinite(run[k]) or run[k] < 0 for k in METRICS
        ) or any(type(run[k]) is not int for k in ("tokens", "tool_calls")):
            raise ValueError("Invalid usage measurements")
        pairs[key][arm] = run
    if not cases or set(cases) != set(pairs):
        raise ValueError("Missing trials")
    tasks = defaultdict(list)
    for key, case in cases.items():
        runs = pairs[key]
        if set(runs) != set(arms) or len({(run["model"], run["token_budget"]) for run in runs.values()}) != 1:
            raise ValueError("Match all arms with the same model and budget")
        tasks[case["task"]].append((case, runs))
    report = {}
    for task, rows in tasks.items():
        summary = {arm: summarize(task, rows, arm) for arm in arms}
        comparisons = {}
        for arm in arms[1:]:
            decisions = [(outcome(case, runs[arms[0]]), outcome(case, runs[arm])) for case, runs in rows]
            wins, losses = decisions.count((False, True)), decisions.count((True, False))
            comparisons[arm] = {
                "wins": wins,
                "losses": losses,
                "success_delta_pp": 100 * (wins - losses) / len(rows),
            }
        if five_arms:
            report[task] = dict(cases=len(rows), versus_grep=comparisons, **summary)
        else:
            report[task] = dict(
                pairs=len(rows),
                context_wins=wins,
                context_losses=losses,
                success_delta_pp=comparisons[arms[1]]["success_delta_pp"],
                **summary,
            )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("trials", type=Path)
    parser.add_argument("--five-arms", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            compare(
                *(json.loads(p.read_bytes(), object_pairs_hook=unique) for p in (args.labels, args.trials)),
                five_arms=args.five_arms,
            ),
            indent=2,
        )
    )
