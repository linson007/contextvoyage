"""Score private, paired historical change trials. Never emit paths, labels or model text."""

import argparse
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

from contextvoyage.json_util import unique

SCENARIOS = ("api", "event", "library", "removal", "ambiguous", "control")
WORKFLOWS = ("editor", "agent", "compact", "full", "dashboard")


def names(items):
    if (
        not isinstance(items, list)
        or not all(isinstance(x, str) and x.strip() for x in items)
        or len(items) != len(set(items))
    ):
        raise ValueError("Use distinct nonempty component identifiers.")
    return set(items)


def label_set(labels, paired=False):
    truth = {}
    scenarios = Counter()
    for raw in labels:
        case = json.loads(raw, object_pairs_hook=unique)
        key = case["case"]
        expected = names(case["affected"])
        kind = case["scenario"]
        if (
            not isinstance(key, str)
            or not key.strip()
            or key in truth
            or kind not in SCENARIOS
            or case["independent"] is not True
            or (kind == "control" and expected)
            or type(case["unsafe"]) is not bool
        ):
            raise ValueError("Check case identifiers, categories, controls and independent labels.")
        scenarios[kind] += 1
        critical = set()
        team = None
        if paired:
            team = case["team"]
            critical = names(case["critical"])
            if (
                not isinstance(team, str)
                or not team.strip()
                or team != team.strip()
                or case["historical"] is not True
                or not critical <= expected
            ):
                raise ValueError("Check historical changes, critical consumers and team identifiers.")
        truth[key] = (expected, case["unsafe"], team, critical)
    if any(scenarios[k] < 5 for k in SCENARIOS):
        raise ValueError("Label at least five distinct changes in each category.")
    if paired:
        teams = Counter(x[2] for x in truth.values())
        if len(teams) != 3 or set(teams.values()) != {10}:
            raise ValueError("Use three teams with ten historical changes each.")
    return truth, scenarios


def freeze(labels):
    """Validate the three-team design and fingerprint the exact private file bytes."""
    label_set(labels.splitlines(), paired=True)
    return hashlib.sha256(labels).hexdigest()


def score(labels, trials):
    return summarize(*label_set(labels), trials)


def summarize(truth, scenarios, trials, paired=False):
    observed = {}
    for raw in trials:
        row = json.loads(raw, object_pairs_hook=unique)
        key, workflow = row["case"], row["workflow"]
        if key not in truth or workflow not in WORKFLOWS or (key, workflow) in observed:
            raise ValueError("Unexpected or duplicate trial.")
        if paired and row["adjudicated"] is not True:
            raise ValueError("Use independently adjudicated observations.")
        row["found"] = names(row["found"])
        first = row["first_verified_seconds"]
        duration = row["seconds"]
        if (
            type(duration) not in (int, float)
            or not math.isfinite(duration)
            or duration < 0
            or first is not None
            and (type(first) not in (int, float) or not 0 <= first <= duration)
            or any(type(row[k]) is not int or row[k] < 0 for k in ("tools", "tokens"))
            or type(row["assured_safe"]) is not bool
        ):
            raise ValueError("Invalid trial measurements.")
        observed[key, workflow] = row
    if len(observed) != len(truth) * len(WORKFLOWS):
        raise ValueError("Run all five workflows on every case.")
    summary = {}
    for workflow in WORKFLOWS:
        counts = Counter(
            dict(
                matched=0,
                missed=0,
                incorrect=0,
                false_assurances=0,
                tools=0,
                tokens=0,
                changes_with_additional_verified_components=0,
            )
        )
        first, elapsed = [], []
        for key, (expected, unsafe, _, critical) in truth.items():
            trial = observed[key, workflow]
            found = trial["found"]
            baseline = observed[key, "editor" if workflow == "dashboard" else "agent"]["found"]
            counts.update(
                matched=len(found & expected),
                missed=len(expected - found),
                incorrect=len(found - expected),
                false_assurances=int(unsafe and trial["assured_safe"]),
                tools=trial["tools"],
                tokens=trial["tokens"],
            )
            if paired:
                counts["critical_misses"] += len(critical - found)
            if workflow in ("dashboard", "compact", "full"):
                counts["changes_with_additional_verified_components"] += bool((found & expected) - baseline)
            elapsed.append(trial["seconds"])
            if trial["first_verified_seconds"] is not None:
                first.append(trial["first_verified_seconds"])
        summary[workflow] = dict(
            counts,
            median_seconds=statistics.median(elapsed),
            no_verified_caller=len(elapsed) - len(first),
            median_first_verified_seconds=statistics.median(first) if first else None,
        )
    return dict(cases=len(truth), scenarios=dict(scenarios), workflows=summary)


def paired_study(labels, trials, adoption, frozen_digest):
    """One frozen set, five adjudicated workflows and one observation per team."""
    if hashlib.sha256(labels).hexdigest() != frozen_digest:
        raise ValueError("The label file changed after the freeze.")
    truth, scenarios = label_set(labels.splitlines(), paired=True)
    result = summarize(truth, scenarios, trials, paired=True)
    remaining = {case[2] for case in truth.values()}
    setup, maintenance = [], []
    interest = Counter({"yes": 0, "no": 0, "undecided": 0})
    changed = Counter(reviewer_changed_cases=0, rollout_changed_cases=0, unaided_repeat_teams=0)
    for raw in adoption:
        row = json.loads(raw, object_pairs_hook=unique)
        team = row["team"]
        if (
            team not in remaining
            or row["paid_interest"] not in interest
            or type(row["unaided_repeat"]) is not bool
        ):
            raise ValueError("Check team observations and continuation responses.")
        remaining.remove(team)
        cases = {key for key, case in truth.items() if case[2] == team}
        for field in ("reviewer_changed_cases", "rollout_changed_cases"):
            changes = names(row[field])
            if not changes <= cases:
                raise ValueError("Use only the team's own cases.")
            changed[field] += len(changes)
        for values, field in ((setup, "setup_minutes"), (maintenance, "maintenance_minutes")):
            value = row[field]
            if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
                raise ValueError("Use finite nonnegative times.")
            values.append(value)
        changed["unaided_repeat_teams"] += row["unaided_repeat"]
        interest[row["paid_interest"]] += 1
    if remaining:
        raise ValueError("Record adoption separately for each team.")
    result.update(
        teams=len(setup),
        trials=len(truth) * len(WORKFLOWS),
        expected_components_per_workflow=sum(len(case[0]) for case in truth.values()),
        critical_components_per_workflow=sum(len(case[3]) for case in truth.values()),
        unsafe_cases_per_workflow=sum(case[1] for case in truth.values()),
        adoption=dict(
            changed,
            paid_interest=dict(interest),
            median_setup_minutes=statistics.median(setup),
            median_maintenance_minutes=statistics.median(maintenance),
        ),
        investigation_required=any(
            row["critical_misses"] or row["false_assurances"] for row in result["workflows"].values()
        ),
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("trials", type=Path, nargs="?")
    parser.add_argument("--freeze", action="store_true", help="Validate and fingerprint private study labels")
    parser.add_argument("--frozen-digest", help="Recorded digest from the independent label freeze")
    parser.add_argument("--adoption", type=Path, help="Three private team follow-up observations")
    args = parser.parse_args()
    try:
        if args.freeze:
            if args.trials or args.adoption or args.frozen_digest is not None:
                parser.error("Freeze the labels separately, before collecting observations.")
            print(freeze(args.labels.read_bytes()))
        elif args.trials is None or (args.adoption is None) != (args.frozen_digest is None):
            parser.error("Supply trials and use --adoption and --frozen-digest together.")
        elif args.adoption:
            with args.trials.open() as trials, args.adoption.open() as adoption:
                summary = paired_study(args.labels.read_bytes(), trials, adoption, args.frozen_digest)
                print(json.dumps(summary, indent=2))
        else:
            with args.labels.open() as labels, args.trials.open() as trials:
                print(json.dumps(score(labels, trials), indent=2))
    except (ValueError, TypeError, KeyError, OSError, OverflowError):
        parser.error("Check the private inputs against the study guide.")
