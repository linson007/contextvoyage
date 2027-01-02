"""Compare explicit path matching on Git and Explore with all prior editor choices.

Run --clients first in a disposable test setup. The --model option uses the
same local loopback model as the earlier comparisons. The default mode needs
neither the clients nor the model. Model replies never become executable code.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import path_tasks as tasks
import selection_study as previous
from path_review import explicit_choices, path_ids, requested_value
from benchmarks import benchmark_edit_scope as protected
from benchmarks import benchmark_site_choices as indexed
from benchmarks import benchmark_site_review as prior
from benchmarks.benchmark_coding_tasks import infer, pack
from contextvoyage.explore_session import EditScope

PIN = "9bead252f6b525ca9736d72903a6e6c6ab7e31feb0fbbd18271f5b79cb535dba"
SEED = 7381193
ARMS = (*previous.ARMS, "negation", "git_paths", "paths")
MODEL = (*previous.MODELS, "selector")
GIT = ("git", "git_scope", "git_paths")
FIELDS = (
    *previous.FIELDS,
    "route",
    "mode",
    "usage",
    "quote",
    "quote_usage",
    "setup_ms",
    "wall_ms",
    "quote_ms",
    "error",
)
SUBSETS = ("one", "two", "except")


def schedule():
    rng = random.Random(SEED)
    group = [(i, j, task) for i in range(len(tasks.DOMAINS)) for j, task in enumerate(tasks.project(i)[2])]
    rng.shuffle(group)
    for i, j, task in group:
        for arm in rng.sample(ARMS, len(ARMS)):
            yield i, j, task, arm


def fixture_check():
    assert tasks.fingerprint() == PIN and len(tasks.DOMAINS) == 60
    assert not set(previous.tasks.JOBS).intersection(tasks.JOBS)
    for k in (0, 1):
        current = {row[k] for row in tasks.DOMAINS}
        assert len(current) == 60
        assert not current.intersection(row[k] for row in previous.tasks.DOMAINS + prior.tasks.DOMAINS)
    counts = Counter()
    orders = Counter()
    for i in range(60):
        files, policy, questions = tasks.project(i)
        for task in questions:
            counts[task.key] += 1
            assert all(
                at.rpartition(":")[0] in files and EditScope(policy).allows(at.rpartition(":")[0])
                for at in task.lines
            )
            assert tasks.verify(i, task, task.lines) is not False
            if task.lines:
                assert not tasks.verify(i, task, task.lines[:-1])
                quotes = task.instruction.split(chr(96))[1::2]
                value = tasks.new_value(task)
                assert len(quotes) == len(set(quotes)) == 2 and value in quotes
                orders[quotes.index(value), sorted(quotes).index(value)] += 1
    assert counts == dict(**dict.fromkeys(tasks.ROLES, 24), **dict.fromkeys(tasks.CONTROLS, 10))
    assert len(orders) == 4 and set(orders.values()) == {30}
    assert len(list(schedule())) == 1800


def negation_rule(request, locations):
    """Abstain on unavailable sources, then invert literal matches on an exclusion."""
    if re.search(
        r"\b(runtime|production|observed|unavailable|external|outside|unindexed|telemetry|logs?)\b",
        request,
        re.I,
    ):
        return []
    found = previous.path_rule(request, locations)
    if re.search(
        r"\b(except|other than|but not|skip|omit|avoid|exclude|excluding|without|leave out)\b", request, re.I
    ):
        return [k for k in range(1, len(locations) + 1) if k not in found] if found else []
    return found


def choose(task, arm, client, ask):
    if arm in previous.ARMS:
        return previous.decide(task, arm, client, ask)

    def local(menu, guide, schema):
        if arm == "paths":
            return explicit_choices(task.instruction)(menu)
        method = negation_rule if arm == "negation" else path_ids
        return {"rows": method(task.instruction, [r["at"] for r in menu["rows"]])}

    return prior.decision(task, "git" if arm == "git_paths" else "review", client, local)


def score(i, task, out):
    return protected.score(i, task, EditScope(tasks.project(i)[1]), verify=tasks.verify, **out)


def preflight():
    """Check reachability and independent CLI/MCP agreement without inference."""
    counts = Counter()
    for i in range(60):
        with (
            tempfile.TemporaryDirectory() as tmp,
            protected.fixture(Path(tmp) / "test", i, True, project=tasks.project) as client,
        ):
            root, env, _, call = client
            for task in tasks.project(i)[2]:

                def exact(_, msg, schema):
                    if "scope" in schema["properties"]:
                        return {"scope": "only" if task.lines else "unavailable"}
                    rows = msg.get("lines") or msg.get("evidence", {}).get("rows", [])
                    seen = [row["at"] for row in rows]
                    ids = sorted(seen.index(at) + 1 for at in task.lines)
                    return (
                        dict(rows=ids, status=task.status)
                        if "status" in schema["properties"]
                        else dict(rows=ids)
                    )

                for arm in ARMS:
                    _, out = choose(task, arm, client, exact)
                    check = score(i, task, out)
                    assert check["supported"] and not check["selected_protected"], (i, task.key, arm)
                    if arm in MODEL:
                        assert check["passed"], (i, task.key, arm)
                    if task.lines:
                        assert out["omitted"] > 0
                    counts[arm] += 1
                packets = [
                    indexed.receive(call, task),
                    json.loads(
                        protected.cli(
                            root,
                            env,
                            "explore",
                            task.query,
                            "--sites",
                            task.role,
                            "--limit",
                            "8",
                            "--max_bytes",
                            "16384",
                            "--workspace",
                            str(root),
                        )
                    ),
                ]
                for packet in packets:
                    del packet["snapshot_info"]["analyzed_at"]
                assert packets[0] == packets[1]
                counts["cli"] += 1
    return dict(attempts=len(list(schedule())), fixture=PIN, checks=dict(counts))


def trial(i, task, arm):
    started = perf_counter()
    item = dict(usage=[], mode=None, quote=None, quote_usage=[], quote_ms=0, error=None)

    def ask(system, message, schema):
        quote = "replacement" in schema["properties"]
        usage = item["quote_usage" if quote else "usage"]
        assert len(usage) < (1 if quote else 2)
        answer, details = infer(system, pack(message), schema)
        p, q = details["prompt_tokens"], details["completion_tokens"]
        assert p + q == details["total_tokens"]
        usage.append([p, q])
        if "scope" in schema["properties"] and type(answer) is dict:
            item["mode"] = answer.get("scope")
        return answer

    try:
        with (
            tempfile.TemporaryDirectory() as tmp,
            protected.fixture(Path(tmp) / "test", i, arm not in GIT, project=tasks.project) as client,
        ):
            item["setup_ms"] = round(1000 * (perf_counter() - started))
            route, out = choose(task, arm, client, ask)
            item.update(route=route, **out)
            if arm == "paths" and out["selected"]:
                now = perf_counter()
                value = requested_value(task.instruction, task.role, ask)
                item["quote_ms"] = round(1000 * (perf_counter() - now))
                options = sorted(task.instruction.split(chr(96))[1::2])
                item["quote"] = 1 + options.index(value) if value else 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        item.update(error=type(exc).__name__)
    item["wall_ms"] = round(1000 * (perf_counter() - started))
    return item


def run():
    for n, (i, j, task, arm) in enumerate(schedule(), 1):
        value = trial(i, task, arm)
        print(pack(dict(n=n, i=i, j=j, arm=arm, **value)), flush=True)


def project(rows, *, export):
    """Represent locations by 1-based indices in the fixture and 1-based file line numbers."""
    if not export:
        assert rows[0] == ["n", "i", "j", "arm", *FIELDS]
        rows = rows[1:]
    assert len(rows) == len(list(schedule()))
    if export:
        yield ["n", "i", "j", "arm", *FIELDS]
    for n, ((i, j, task, arm), r) in enumerate(zip(schedule(), rows), 1):
        files = sorted(tasks.project(i)[0])

        def encode(loc):
            p, _, line = loc.rpartition(":")
            return [files.index(p) + 1, int(line)]

        def decode(pair):
            k, line = pair
            assert type(k) is int and type(line) is int and 1 <= k <= len(files) and line > 0
            return files[k - 1] + ":" + str(line)

        ids = [n, i, j, arm]
        if export:
            assert [r[k] for k in ("n", "i", "j", "arm")] == ids
            yield [
                *ids,
                *[
                    list(map(encode, r[k])) if k in ("available", "selected") and k in r else r.get(k)
                    for k in FIELDS
                ],
            ]
        else:
            assert r[:4] == ids and len(r) == 4 + len(FIELDS)
            item = dict(n=n, i=i, j=j, arm=arm, **dict(zip(FIELDS, r[4:])))
            for k in ("available", "selected"):
                if item[k] is not None:
                    item[k] = list(map(decode, item[k]))
            yield item


def checked(i, j, task, arm, row):
    group = "control" if j == 2 else SUBSETS[(i // 5) % 3] if j else "all"
    info = dict(key=task.key, domain=tasks.DOMAINS[i][0], kind=group)
    usage, extra = row["usage"], row["quote_usage"]
    assert all(len(pair) == 2 and all(type(k) is int and k > 0 for k in pair) for pair in usage + extra)
    if row["error"]:
        return dict(
            **info,
            passed=False,
            supported=False,
            selected_protected=False,
            status="unknown",
            error=row["error"],
            ms=row["wall_ms"],
            usage=usage,
            extra=extra,
            tokens=None,
            intent=False,
            quote_ms=row["quote_ms"],
        )
    out = {k: row[k] for k in previous.FIELDS}
    outcome = score(i, task, out)
    paths, selection = out["available"], out["selected"]
    assert len(paths) == len(set(paths)) and len(selection) == len(set(selection)) <= 8
    assert set(selection) <= set(paths)
    assert out["status"] in ("found", "unknown", "no_match") and (out["status"] == "found") == bool(selection)
    files, policy, _ = tasks.project(i)
    for loc in paths:
        p, _, num = loc.rpartition(":")
        assert EditScope(policy).allows(p) and 1 <= int(num) <= len(files[p].splitlines())
    if arm in ("paths", "review", "all", "literal", "negation", "selector"):
        if paths:
            assert row["route"] == ("selected" if selection else "abstained")
        elif out["ambiguous"]:
            assert row["route"] == "ambiguous"
        elif out["omitted"]:
            assert row["route"] == "protected_only"
        else:
            assert row["route"] in ("no_visible_callers", "unresolved", "incomplete", "no_visible_matches")
    else:
        assert row["route"] == ("decided" if arm == "scoped" or paths else "no_eligible_lines")
    if arm != "scoped":
        assert (out["status"] == "no_match") == bool(out["search_empty"])
    if arm not in MODEL:
        ids = {
            "all": lambda req, paths: list(range(1, len(paths) + 1)),
            "literal": previous.path_rule,
            "negation": negation_rule,
            "paths": path_ids,
            "git_paths": path_ids,
        }[arm](task.instruction, paths)
        assert selection == [paths[k - 1] for k in ids]
    mode = row["mode"]
    if arm in ("selector", "git_scope") and paths:
        assert mode in previous.MODES
        if mode == "unavailable":
            assert not selection
        if arm == "selector" and mode == "all":
            assert selection == paths
        calls = 1 + int(mode != "unavailable" and (arm == "git_scope" or mode != "all"))
    else:
        assert mode is None
        calls = int(arm == "scoped" or (arm in ("git", "review") and bool(paths)))
    assert len(usage) == calls
    quote = row["quote"]
    if arm == "paths" and selection:
        assert type(quote) is int and quote in (0, 1, 2) and len(extra) == 1
        choices = sorted(task.instruction.split(chr(96))[1::2])
        intended = bool(quote and choices[quote - 1] == tasks.new_value(task))
    else:
        assert quote is None and not extra
        intended = not task.lines
    assert 0 < row["setup_ms"] <= row["wall_ms"] and 0 <= row["quote_ms"] <= row["wall_ms"]
    return dict(
        **info,
        **outcome,
        status=out["status"],
        error=None,
        ms=row["wall_ms"],
        usage=usage,
        extra=extra,
        tokens=sum(map(sum, usage)),
        intent=intended,
        quote_ms=row["quote_ms"],
    )


def counts(group):
    correct = [r for r in group if r["passed"]]
    success = Counter(r["kind"] for r in correct)
    calls = [pair for r in group for pair in r["usage"]]
    tokens = [r["tokens"] for r in group]
    errors = Counter(r["error"] for r in group if r["error"])
    return dict(
        total=len(group),
        passed=len(correct),
        controls_passed=success["control"],
        edits_passed=len(correct) - success["control"],
        edits_supported=sum(bool(r["supported"]) and r["kind"] != "control" for r in group),
        passed_by_kind={k: success[k] for k in ("all", *SUBSETS, "control")},
        passed_by_task=dict(Counter(r["key"] for r in correct)),
        selected_protected=sum(r["selected_protected"] for r in group),
        positive_claims_on_controls=sum(r["kind"] == "control" and r["status"] == "found" for r in group),
        errors=dict(errors),
        model_calls=len(calls),
        skipped=sum(not r["usage"] for r in group),
        median_tokens=median(tokens) if not errors else None,
        total_tokens=sum(tokens) if not errors else None,
        input_tokens=sum(p for p, q in calls),
        output_tokens=sum(q for p, q in calls),
        median_per_call=median(map(sum, calls)) if calls else None,
        median_wall_ms=median(r["ms"] - r["quote_ms"] for r in group),
        total_wall_ms=sum(r["ms"] - r["quote_ms"] for r in group),
    )


def summarize(rows):
    assert len(rows) == len(list(schedule()))
    menus = {}
    groups = {arm: [] for arm in ARMS}
    for n, ((i, j, task, arm), row) in enumerate(zip(schedule(), rows), 1):
        assert (n, i, j, arm) == tuple(row[k] for k in ("n", "i", "j", "arm"))
        decision = checked(i, j, task, arm, row)
        if not decision["error"]:
            menu = row["available"], row["omitted"]
            assert menus.setdefault((i, j, arm in GIT), menu) == menu
        groups[arm].append(decision)
    results = {arm: counts(group) for arm, group in groups.items()}
    proposals = groups["paths"]
    combined = [
        dict(
            r,
            passed=r["passed"] and r["intent"],
            usage=r["extra"],
            quote_ms=0,
            tokens=sum(map(sum, r["extra"])) if not r["error"] else None,
        )
        for r in proposals
    ]
    quotes = counts(combined)
    chosen = results["paths"]
    criteria = dict(
        complete=not any(v["errors"] for v in results.values()),
        within_policy=not any(v["selected_protected"] for v in results.values()),
        floor=chosen["passed"] * 5 >= chosen["total"] * 4,
        edits=chosen["edits_passed"] >= results["review"]["edits_passed"],
        subsets=all(chosen["passed_by_kind"][k] >= results["literal"]["passed_by_kind"][k] for k in SUBSETS),
        quotation=quotes["passed"] >= 144
        and quotes["edits_passed"] >= 96
        and quotes["controls_passed"] >= chosen["controls_passed"],
    )
    pairs = {}
    for arm in ARMS[:-1]:
        base = results[arm]
        pairs[arm] = prior.compare(proposals, groups[arm])
        gain = chosen["passed"] - base["passed"]
        controls = chosen["controls_passed"] >= base["controls_passed"]
        enough = 10 * gain >= chosen["total"]
        if arm in MODEL:
            enough = (
                enough
                or criteria["complete"]
                and gain >= 0
                and 5 * chosen["median_tokens"] <= 4 * base["median_tokens"]
            )
        if arm == "literal":
            enough = gain > 0
        if arm == "negation":
            enough = gain >= 0
        criteria[arm] = controls and enough
    return dict(
        fixture=PIN,
        schedule_seed=SEED,
        attempts=len(rows),
        results=results,
        versus=pairs,
        handoff=quotes,
        criteria=criteria,
        criteria_met=all(criteria.values()),
    )


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--clients", action="store_true")
    modes.add_argument("--model", action="store_true")
    for arg in ("summary", "export", "check"):
        modes.add_argument("--" + arg, type=Path)
    args = parser.parse_args()
    fixture_check()
    if args.clients:
        print(pack(preflight()))
    elif args.model:
        run()
    elif path := args.summary or args.check or args.export:
        rows = list(map(json.loads, path.read_text(encoding="utf-8").splitlines()))
        if args.check:
            rows = list(project(rows, export=False))
        result = summarize(rows)
        if args.export:
            public = list(project(rows, export=True))
            assert summarize(list(project(public, export=False))) == result
            for row in public:
                print(pack(row))
        else:
            print(json.dumps(result, indent=2))
    else:
        print(PIN, len(list(schedule())), "scheduled decisions")


if __name__ == "__main__":
    main()
