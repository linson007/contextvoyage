"""Rehearse a client's handling of rejected Explore inputs. Diagnostic only.

The adapter, its error message and the selection prompt are host choices.
The MCP registry, schema, server, repository and credit rules stay unchanged.
Use only the bundled synthetic projects and a local model on loopback.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from benchmarks import benchmark_relationships as baseline
from contextvoyage import agent_sites

CONDITIONS = ("baseline", "retry", "examples")
SEED = 711237
TYPED = {
    "consumers": "shipment.arrived",
    "publishers": "parcel.returned",
    "callers": "shipping/taxes.py:12",
    "readers": "labels.address",
    "writers": "parcels.weight",
}
TOOL = "mcp." + baseline.TOOL
HINT = (
    "Explore takes a single query. Never put the role, a vertical bar, JSON or an instruction in text. "
    "Put the relationship only in sites. A retry costs one read. "
)
DEMO = (
    HINT
    + "Examples of sites and text pairs: "
    + baseline.pack([dict(sites=role, text=example) for role, example in TYPED.items()])
)


def explain(role):
    """Only use the requested role and fixed examples. Never guess or supply a repair."""
    if role not in TYPED:
        return "Rejected. " + DEMO
    return "Rejected. " + HINT + "Example: " + baseline.pack(dict(tool=TOOL, sites=role, text=TYPED[role]))


def schedule():
    rng = random.Random(SEED)
    for i, task, arm in baseline.schedule():
        if arm == "explore":
            for condition in rng.sample(CONDITIONS, len(CONDITIONS)):
                yield i, task, condition


def classification(f, choice, result):
    if result != "tool_error":
        return "explore" if result == TOOL else result
    assert choice["tool"] == TOOL
    text = choice["text"]
    role = choice.get("sites", "plain")
    # Replay the adapter's pure validation with the arguments it received.
    try:
        baseline.arguments(baseline.TOOL, text, role, f.files)
    except ValueError:
        return "adapter_separator" if "|" in text else "adapter_value"
    if role in TYPED:
        try:
            agent_sites.check_target(agent_sites.target(text, role), role)
        except ValueError:
            return "rejected_target"
    return "other_rejection"


def decision(f, i, case, condition, predict):
    original = baseline.read
    events = []

    def observe(client, choice, inventory):
        status, answer, citations = original(client, choice, inventory)
        outcome = classification(client, choice, status)
        role = choice.get("sites") if isinstance(choice, dict) and choice.get("tool") == TOOL else None
        if role not in {"plain", *TYPED}:
            role = None
        events.append([outcome, role])
        if condition != "baseline" and len(events) == 1 and status == "tool_error":
            answer = explain(role)
        return status, answer, citations

    def ask(policy, prompt, shape):
        if condition == "examples" and "tool" in shape["properties"]:
            policy += DEMO
        return predict(policy, prompt, shape)

    with patch.object(baseline, "read", observe):
        r = baseline.trial(i, case, "explore", f, predict=ask)
    assert len(events) == len(r["actions"]) == 2
    assert r["tokens"] == r["input_tokens"] + r["output_tokens"]
    return dict(
        passed=r["passed"],
        supported=r["supported"],
        events=events,
        input_tokens=r["input_tokens"],
        output_tokens=r["output_tokens"],
    )


def run():
    for n, (i, case, condition) in enumerate(schedule(), 1):
        try:
            with (
                tempfile.TemporaryDirectory() as tmp,
                baseline.workspace(Path(tmp).resolve() / "fixture", i, "explore") as f,
            ):
                result = decision(f, i, case, condition, baseline.infer)
        except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as exc:
            result = dict(error=type(exc).__name__, passed=False)
        print(
            baseline.pack(
                dict(n=n, project=baseline.tasks.PROJECTS[i][0], task=case.key, condition=condition, **result)
            ),
            flush=True,
        )


ERRORS = {"adapter_separator", "adapter_value", "rejected_target", "other_rejection"}
ACTIONS = {"explore", "read", "grep", "staged", "finish", "invalid", "over_budget", *ERRORS}


def summary(rows):
    groups = {k: [] for k in CONDITIONS}
    tasks = list(schedule())
    assert len(rows) == len(tasks) == 108
    for n, (row, (i, case, condition)) in enumerate(zip(rows, tasks), 1):
        project = baseline.tasks.PROJECTS[i][0]
        assert (row["n"], row["project"], row["task"], row["condition"]) == (n, project, case.key, condition)
        if "error" in row:
            assert row["passed"] is False
        else:
            assert type(row["passed"]) is bool and type(row["supported"]) is bool
            assert not row["passed"] or row["supported"]
            assert len(row["events"]) == 2
            for event, role in row["events"]:
                assert event in ACTIONS and role in (None, "plain", *TYPED)
            assert all(type(row[k]) is int and row[k] > 0 for k in ("input_tokens", "output_tokens"))
        groups[condition].append(dict(row, edit=case.status == "found", domain=project, key=case.key))
    scores = {}
    for name, group in groups.items():
        events = [(a, b) for r in group for a, b in r.get("events", [])]
        recovery = [r["events"][1][0] for r in group if "events" in r and r["events"][0][0] in ERRORS]
        tokens = [r["input_tokens"] + r["output_tokens"] for r in group if "error" not in r]
        complete = len(tokens) == 36
        successes = sum(r["passed"] for r in group)
        edits = sum(r["passed"] for r in group if r["edit"])
        scores[name] = dict(
            passed=successes,
            edits=edits,
            controls=successes - edits,
            failures=36 - len(tokens),
            evidence=sum(r.get("supported", False) for r in group if r["edit"]),
            median_tokens=statistics.median(tokens) if complete else None,
            total_tokens=sum(tokens) if complete else None,
            outcomes=dict(Counter(a for a, _ in events)),
            rejected=sum(a in ERRORS for a, _ in events),
            rejected_roles=dict(Counter(b or "none" for a, b in events if a in ERRORS)),
            second_after_rejection=dict(Counter(recovery)),
        )
    base = scores["baseline"]
    for name in CONDITIONS[1:]:
        score = scores[name]
        changes = baseline.grouped(groups[name], groups["baseline"], "domain")
        delta = score["passed"] - base["passed"]
        assert sum(changes["net_wins"].values()) == delta
        score["vs_baseline"] = changes
        score["diagnostic_met"] = bool(
            not base["failures"]
            and not score["failures"]
            and 2 * score["rejected"] <= base["rejected"]
            and score["controls"] >= base["controls"]
            and (10 * delta >= 36 or delta >= 0 and 5 * score["median_tokens"] <= 4 * base["median_tokens"])
        )
    return scores


def validate():
    assert baseline.tasks.fingerprint() == baseline.PIN
    assert len(list(schedule())) == 108 and set(TYPED) == set(baseline.ROLES)
    for k, v in TYPED.items():
        agent_sites.check_target(v, k)
        assert explain(k).endswith(baseline.pack(dict(tool=TOOL, sites=k, text=v)))
    from types import SimpleNamespace

    def call(args, name):
        if "sites" in args:
            try:
                agent_sites.check_target(agent_sites.target(args["query"], args["sites"]), args["sites"])
            except ValueError:
                return {"isError": True}
        return {"content": [{"text": "{}"}]}

    choices = dict(tool=TOOL, sites="consumers", text="consumers|shipment.arrived")
    f = SimpleNamespace(files={}, staged={}, root=Path.cwd(), call=call)
    case = baseline.tasks.project(0)[2][0]
    for cond in CONDITIONS:
        for target, label in (("bad topic", "rejected_target"), ("a|b", "adapter_separator")):
            seen = []

            def fake(policy, prompt, schema):
                seen.append((policy, prompt))
                if len(seen) == 1:
                    answer = dict(choices, text=target)
                elif len(seen) == 2:
                    answer = dict(choices, text=TYPED["consumers"])
                else:
                    answer = dict(status="unknown", sites=[])
                return answer, dict(prompt_tokens=2, completion_tokens=1, total_tokens=3)

            result = decision(f, 0, case, cond, fake)
            assert result["events"] == [[label, "consumers"], ["explore", "consumers"]]
            assert len(seen) == 3 and result["input_tokens"] == 6 and result["output_tokens"] == 3
            assert (HINT in seen[0][0]) == (cond == "examples")
            assert (HINT in seen[1][1]) == (cond != "baseline")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--model", action="store_true")
    mode.add_argument("--summarize", type=Path)
    args = parser.parse_args()
    validate()
    if args.model:
        run()
    elif args.summarize:
        with args.summarize.open(encoding="utf-8") as source:
            print(json.dumps(summary(list(map(json.loads, source))), indent=2))
    else:
        print("108 scheduled tasks, five example identifiers and six error recoveries verified offline")
