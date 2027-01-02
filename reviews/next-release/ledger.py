"""Reconcile individual scheduled trials with the reported decisions, timings and token costs.

Only fixed experiment identifiers, categorical outcomes and numbers belong here.
The trial evaluators perform the original syntax, line and behavior checks.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

HEAD = "study number project task arm status valid exact supported patch protected passed input_tokens output_tokens setup_s wall_s".split()
SETS = ("discovery", "choices", "forms", "repeat", "scope", "editor")


def normalize(name, record):
    """Export an existing evaluator result without any natural language or model-supplied paths."""
    assert name in SETS
    status = record.get("status") or "invalid"
    assert status in ("found", "no_match", "unknown", "invalid")
    keys = [record[k] for k in ("domain", "key", "arm")]
    assert all(re.fullmatch("[a-zA-Z][a-zA-Z_0-9.-]*", k) for k in keys)
    valid = record.get("grounded", status != "invalid")
    protected = record.get("selected_protected", False)
    exact = record.get("exact", False)
    evidence = record.get("supported", False)
    patch = record.get("patch")
    assert all(type(x) is bool for x in (valid, protected, exact, evidence, record["passed"]))
    assert patch is None or type(patch) is bool
    assert record["input_tokens"] + record["output_tokens"] == record["tokens"]
    assert all(type(record[k]) is int and record[k] >= 0 for k in ("number", "input_tokens", "output_tokens"))
    assert 0 < record["setup_s"] <= record["wall_s"]
    return [
        name,
        record["number"],
        *keys,
        status,
        int(valid),
        int(exact),
        int(evidence),
        "control" if patch is None else int(patch),
        int(protected),
        int(record["passed"]),
        record["input_tokens"],
        record["output_tokens"],
        record["setup_s"],
        record["wall_s"],
    ]


def export(stream, paths):
    """Take the six ordered JSONL logs produced by the evaluators and emit the public projection."""
    assert len(paths) == len(SETS)
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(HEAD)
    for name, path in zip(SETS, paths):
        with Path(path).open(encoding="utf-8") as source:
            for line in source:
                writer.writerow(normalize(name, json.loads(line)))


def read(path):
    groups = defaultdict(list)
    with path.open(encoding="utf-8", newline="") as stream:
        csv_rows = csv.DictReader(stream, strict=True)
        assert csv_rows.fieldnames == HEAD
        for row in csv_rows:
            assert set(row) == set(HEAD)
            groups[row["study"]].append(row)
    assert tuple(groups) == SETS
    return groups


def validate(name, rows, projects, schedule, proof):
    assert len(rows) == len(schedule) == proof["run"]["attempts"]
    by_arm = defaultdict(list)
    successes = defaultdict(set)
    attempts = defaultdict(set)
    for n, (row, (i, question, arm)) in enumerate(zip(rows, schedule), 1):
        assert row["study"] == name and row["number"] == str(n)
        assert (row["project"], row["task"], row["arm"]) == (projects[i], question.key, arm)
        key = (i, question.key)
        assert key not in attempts[arm]
        attempts[arm].add(key)
        assert row["status"] in ("found", "unknown", "no_match", "invalid")
        assert all(row[k] in ("0", "1") for k in ("passed", "supported", "protected", "exact", "valid"))
        assert row["patch"] in (("0", "1") if question.status == "found" else ("control",))
        if row["exact"] == "1":
            assert row["valid"] == "1" and row["status"] == question.status
        ok = row["exact"] == row["supported"] == "1" and row["patch"] != "0" and row["protected"] == "0"
        assert int(row["passed"]) == ok
        assert row["protected"] == "0" or (name == "scope" and arm == "visible")
        assert all(row[k].isascii() and row[k].isdecimal() for k in ("input_tokens", "output_tokens"))
        assert 0 < float(row["setup_s"]) <= float(row["wall_s"])
        if ok:
            successes[arm].add(key)
        by_arm[arm].append(row)

    for arm, group in by_arm.items():
        result = proof["results"][arm]
        counts = proof["meter"][arm]
        assert attempts[arm] == attempts[rows[0]["arm"]]
        assert len(successes[arm]) == result["passed"]
        passed = [r for r in group if int(r["passed"])]
        misses = [r for r in group if not int(r["passed"])]
        assert Counter(r["project"] for r in passed) == {
            k: v for k, v in counts["passes_per_project"].items() if v
        }
        assert Counter(r["task"] for r in passed) == result["by_family"]
        assert Counter(r["status"] for r in group) == counts["statuses"]
        assert Counter(r["status"] for r in misses) == counts["misses_by_status"]
        assert sum(r["valid"] == "0" for r in group) == counts["not_grounded"]
        assert sum(int(r["protected"]) for r in group) == result.get("selected_protected", 0)
        assert sum(r["patch"] == "control" for r in passed) == result["controls_passed"]
        claims = sum(r["patch"] == "control" and r["status"] == "found" for r in group)
        assert claims == result.get("positive_claims_on_controls", result.get("false_positives"))
        assert (
            sum(r["supported"] == "1" and r["patch"] != "control" for r in group) == result["edits_supported"]
        )
        tokens = [int(r["input_tokens"]) + int(r["output_tokens"]) for r in group]
        assert median(tokens) == result["median_tokens"] and sum(tokens) == result["total_tokens"]
        for kind in ("input_tokens", "output_tokens"):
            assert sum(int(r[kind]) for r in group) == counts[kind]
        if name == "editor":
            billed = [n for n in tokens if n]
            assert len(billed) == result["model_calls"]
            assert result["median_per_call"] == (median(billed) if billed else None)
        for kind in ("setup_s", "wall_s"):
            assert median(float(r[kind]) for r in group) == result["median_" + kind]
        assert round(sum(float(r["wall_s"]) for r in group), 3) == result["total_wall_s"]

    def pair(a, b, record):
        assert len(successes[a] - successes[b]) == record["gained"]
        assert len(successes[b] - successes[a]) == record["lost"]

    if name in ("discovery", "repeat"):
        for arm in by_arm:
            pair(arm, "native", proof["results"][arm]["versus_native"])
    elif name == "forms":
        pair("form", "native", proof["form_vs_native"])
    else:
        arm = {"choices": "sites", "scope": "scoped", "editor": "review"}[name]
        for control, record in proof[arm + "_vs"].items():
            pair(arm, control, record)


if __name__ == "__main__":
    import argparse
    import sys

    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs=6, help="JSONL logs in order of " + ", ".join(SETS))
    export(sys.stdout, parser.parse_args().paths)
