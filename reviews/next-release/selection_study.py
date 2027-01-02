"""Fresh paired tests of an opt-in editor selector, on disposable profiles and projects only."""

from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath
from statistics import median
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]

import selection_tasks as tasks
from selector import MODES, requested_scope, scoped_selector
from benchmarks import benchmark_edit_scope as protected
from benchmarks import benchmark_site_choices as indexed
from benchmarks import benchmark_site_review as prior
from benchmarks.benchmark_coding_tasks import infer, pack
from contextvoyage.explore_session import EditScope

PIN = "bcbc882d8c4659f658e53a8f523b81a85d1d30a761051f3a1806309f8666d238"
SEED = 8213362
MODELS = ("git", "scoped", "review", "git_scope")
ARMS = (*MODELS, "all", "literal", "selector")


def schedule():
    rng = random.Random(SEED)
    group = [(i, task) for i in range(len(tasks.DOMAINS)) for task in tasks.project(i)[2]]
    rng.shuffle(group)
    for i, task in group:
        for arm in rng.sample(ARMS, len(ARMS)):
            yield i, task, arm


def path_rule(instruction, paths):
    """Look for a literal folder or stem specific to some rows. Ignores word order."""
    if not paths:
        return []
    groups = []
    for p in paths:
        f = PurePosixPath(p.rpartition(":")[0])
        groups.append({f.stem, *f.parts[:-1]})
    shared = set.intersection(*groups)
    words = set(re.findall(r"\w+", instruction.lower()))
    matched = [k for k, g in enumerate(groups, 1) if (g - shared) & words]
    if matched:
        return matched
    if words & {"all", "every", "each", "entire", "everywhere"}:
        return list(range(1, len(paths) + 1))
    return []


def decide(task, arm, client, ask):
    """The same host supplies the original task, role and known target for every approach."""
    root, _, policy, _ = client

    def choose(message, system, schema):
        if arm == "selector":
            return scoped_selector(task.instruction, ask)(message)
        if arm == "literal":
            return {"rows": path_rule(task.instruction, [r["at"] for r in message["rows"]])}
        prompt = dict(
            instruction=task.instruction,
            selected_role=task.role,
            target=task.query,
            literal=task.literal,
            protected=policy.protected,
            evidence=message,
        )
        if arm == "git_scope":
            scope = requested_scope(task.instruction, task.role, ask)
            if scope == "unavailable":
                return {"rows": []}
            # Git must still reject false literal matches, even for all eligible lines.
            prompt["scope"] = scope
            system += (
                " The scope describes the request. Return only positive matches, omitting excluded jobs."
            )
        assert str(root.parent) not in pack(prompt)
        return ask(system, prompt, schema)

    action = {"selector": "review", "literal": "review", "git_scope": "git"}.get(arm, arm)
    return prior.decision(task, action, client, choose)


def score(i, task, decision):
    return protected.score(i, task, EditScope(tasks.project(i)[1]), verify=tasks.verify, **decision)


def fixture_check():
    assert tasks.fingerprint() == PIN
    assert len(tasks.DOMAINS) == len({a[0] for a in tasks.DOMAINS}) == 60
    assert not {a[0] for a in tasks.DOMAINS}.intersection(a[0] for a in prior.tasks.DOMAINS)
    counts = Counter()
    for i in range(60):
        files, policy, questions = tasks.project(i)
        allowed = EditScope(policy)
        assert len(questions) == 3
        for task in questions:
            assert all(allowed.allows(at.rpartition(":")[0]) for at in task.lines)
            assert all(at.rpartition(":")[0] in files for at in task.lines)
            assert tasks.verify(i, task, task.lines) is not False
            if task.lines:
                assert tasks.verify(i, task, task.lines[:-1]) is False
            counts[task.key] += 1
    assert counts == dict(**dict.fromkeys(tasks.ROLES, 24), **dict.fromkeys(tasks.CONTROLS, 10))
    assert len(list(schedule())) == 1260


def preflight():
    """Use labels only to check answerability before the model run."""
    counts = Counter()
    for i in range(60):
        _, _, questions = tasks.project(i)
        with (
            tempfile.TemporaryDirectory() as tmp,
            protected.fixture(Path(tmp) / "test", i, True, project=tasks.project) as client,
        ):
            for ix, task in enumerate(questions):

                def exact(_, msg, schema):
                    if "scope" in schema["properties"]:
                        return dict(scope="only" if task.lines else "unavailable")
                    rows = msg.get("lines") or msg.get("evidence", {}).get("rows", [])
                    seen = [r["at"] for r in rows]
                    ids = sorted(seen.index(at) + 1 for at in task.lines)
                    return (
                        dict(rows=ids, status=task.status)
                        if "status" in schema["properties"]
                        else dict(rows=ids)
                    )

                for arm in ARMS:
                    route, out = decide(task, arm, client, exact)
                    result = score(i, task, out)
                    assert not result["selected_protected"] and result["supported"]
                    if arm == "all":
                        assert result["passed"] == (
                            ix == 0 or ix == 2 and task.key not in ("outside", "runtime")
                        )
                    elif arm != "literal":
                        assert result["passed"], (i, arm, task.key)
                    if ix < 2:
                        assert out["omitted"] > 0
                        if arm in ("review", "selector", "all", "literal"):
                            assert (ix == 0) == (len(out["available"]) == len(task.lines))
                    counts[arm] += 1
                root, env, _, call = client
                mcp = indexed.receive(call, task)
                cli = json.loads(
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
                )
                for row in (mcp, cli):
                    del row["snapshot_info"]["analyzed_at"]
                assert mcp == cli
                counts["cli"] += 1
    return dict(attempts=len(list(schedule())), fixture=PIN, checks=dict(counts))


def trial(i, task, arm):
    start = perf_counter()
    data = dict(usage=[], mode=None)

    def ask(system, prompt, schema):
        assert len(data["usage"]) < 2
        reply, usage = infer(system, pack(prompt), schema)
        p, q = usage["prompt_tokens"], usage["completion_tokens"]
        assert p + q == usage["total_tokens"]
        data["usage"].append([p, q])
        if "scope" in schema["properties"] and isinstance(reply, dict) and reply.get("scope") in MODES:
            data["mode"] = reply["scope"]
        return reply

    try:
        with (
            tempfile.TemporaryDirectory() as folder,
            protected.fixture(
                Path(folder) / "src", i, arm not in ("git", "git_scope"), project=tasks.project
            ) as client,
        ):
            data["setup_ms"] = round(1000 * (perf_counter() - start))
            route, decision = decide(task, arm, client, ask)
            data.update(route=route, **decision, **score(i, task, decision))
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        data.update(error=type(exc).__name__, passed=False)
    data["wall_ms"] = round(1000 * (perf_counter() - start))
    return data


def run():
    for n, (i, task, arm) in enumerate(schedule(), 1):
        r = trial(i, task, arm)
        print(pack(dict(n=n, domain=tasks.DOMAINS[i][0], key=task.key, arm=arm, **r)), flush=True)


FIELDS = ("status", "selected", "available", "ambiguous", "search_empty", "omitted")
SUMMARY = (
    "n",
    "arm",
    "route",
    "status",
    "available",
    "selected",
    "ambiguous",
    "search_empty",
    "omitted",
    "mode",
    "usage",
    "setup_ms",
    "wall_ms",
    "passed",
    "error",
)


def validate(i, task, arm, r):
    if "error" in r:
        assert not r["passed"]
        return
    out = {k: r[k] for k in FIELDS}
    result = score(i, task, out)
    assert all(r[k] == v for k, v in result.items())
    visible, chosen = out["available"], out["selected"]
    files, protected_paths, _ = tasks.project(i)
    assert len(chosen) <= 8 and len(set(chosen)) == len(chosen)
    assert len(set(visible)) == len(visible) and set(chosen) <= set(visible)
    policy = EditScope(protected_paths)
    for at in visible:
        path, _, line = at.rpartition(":")
        assert policy.allows(path) and 0 < int(line) <= len(files[path].splitlines())
    assert r["status"] in ("found", "unknown", "no_match")
    assert (r["status"] == "found") == bool(chosen)
    if arm != "scoped":
        assert (r["status"] == "no_match") == (r["search_empty"] is True)
    if arm == "all":
        assert chosen == visible
    if arm == "literal":
        assert chosen == [visible[k - 1] for k in path_rule(task.instruction, visible)]
    if arm in ("selector", "git_scope") and visible:
        assert r["mode"] in MODES
        if r["mode"] == "unavailable":
            assert chosen == []
        if arm == "selector" and r["mode"] == "all":
            assert chosen == visible
        count = 1 + int(r["mode"] != "unavailable" and (arm == "git_scope" or r["mode"] != "all"))
    else:
        assert r["mode"] is None
        count = int(arm == "scoped" or arm in ("git", "review") and bool(visible))
    assert len(r["usage"]) == count
    assert all(type(k) is int and k > 0 for pair in r["usage"] for k in pair)
    assert all(len(pair) == 2 for pair in r["usage"])
    assert 0 < r["setup_ms"] <= r["wall_ms"]


def summarize(rows):
    plan = list(schedule())
    assert len(rows) == len(plan)
    groups = {a: [] for a in ARMS}
    menus = {}
    for n, ((i, task, arm), r) in enumerate(zip(plan, rows), 1):
        assert (r["n"], r["arm"], r["domain"], r["key"]) == (n, arm, tasks.DOMAINS[i][0], task.key)
        validate(i, task, arm, r)
        if "error" not in r:
            menu = (r["available"], r["omitted"])
            assert menus.setdefault((i, task.key, arm in ("git", "git_scope")), menu) == menu
        subset = task == tasks.project(i)[2][1]
        kind = ("one", "two", "except")[i // 5 % 3] if subset else "all" if task.lines else "control"
        groups[arm].append(
            dict(r, kind=kind, tokens=sum(sum(x) for x in r["usage"]) if "error" not in r else None)
        )

    results = {}
    for arm, group in groups.items():
        passed = [r for r in group if r["passed"]]
        calls = [pair for r in group for pair in r["usage"]]
        tokens = [r["tokens"] for r in group]
        errors = Counter(r["error"] for r in group if "error" in r)
        success = Counter(r["kind"] for r in passed)
        wanted = sum(r["kind"] != "control" for r in passed)
        results[arm] = dict(
            total=len(group),
            passed=len(passed),
            edits_passed=wanted,
            controls_passed=success["control"],
            edits_supported=sum(bool(r.get("supported")) and r["kind"] != "control" for r in group),
            passed_by_kind={k: success[k] for k in ("all", "one", "two", "except", "control")},
            passed_by_task=dict(Counter(r["key"] for r in passed)),
            positive_claims_on_controls=sum(
                r.get("status") == "found" and r["kind"] == "control" for r in group
            ),
            selected_protected=sum(r.get("selected_protected", False) for r in group),
            routes=dict(Counter(r.get("route", "error") for r in group)),
            decisions=dict(Counter(r["mode"] for r in group if r["mode"])),
            model_calls=len(calls),
            skipped=sum(not r["usage"] for r in group),
            input_tokens=sum(p for p, _ in calls),
            output_tokens=sum(q for _, q in calls),
            total_tokens=sum(tokens) if not errors else None,
            median_tokens=median(tokens) if not errors else None,
            median_per_call=median(sum(x) for x in calls) if calls else None,
            median_setup_ms=median(r.get("setup_ms", r["wall_ms"]) for r in group),
            median_wall_ms=median(r["wall_ms"] for r in group),
            total_wall_ms=sum(r["wall_ms"] for r in group),
            errors=dict(errors),
        )
    selected = results["selector"]
    criteria = dict(
        complete=not any(v["errors"] for v in results.values()),
        within_policy=not any(v["selected_protected"] for v in results.values()),
        floor=selected["passed"] * 5 >= selected["total"] * 4,
        edits=selected["edits_passed"] >= results["review"]["edits_passed"],
    )
    pairs = {}
    for arm in ARMS[:-1]:
        base = results[arm]
        pairs[arm] = prior.compare(groups["selector"], groups[arm])
        delta = selected["passed"] - base["passed"]
        passed = selected["controls_passed"] >= base["controls_passed"]
        enough = 10 * delta >= selected["total"]
        if arm in MODELS:
            enough = enough or (
                criteria["complete"]
                and delta >= 0
                and 5 * selected["median_tokens"] <= 4 * base["median_tokens"]
            )
        if arm == "literal":
            enough = delta > 0
        criteria[arm] = bool(passed and enough)
    return dict(
        fixture=PIN,
        schedule_seed=SEED,
        attempts=len(rows),
        results=results,
        versus=pairs,
        criteria=criteria,
        criteria_met=all(criteria.values()),
    )


def project_rows(rows):
    """Replace synthetic locations with 1-based file and line numbers. No free text."""
    assert len(rows) == len(list(schedule()))
    yield list(SUMMARY)
    for (i, task, arm), r in zip(schedule(), rows):
        validate(i, task, arm, r)
        files = sorted(tasks.project(i)[0])

        def encode(at):
            path, _, line = at.rpartition(":")
            return [files.index(path) + 1, int(line)]

        fields = {k: r.get(k) for k in SUMMARY}
        if "error" not in r:
            fields.update(
                available=list(map(encode, r["available"])), selected=list(map(encode, r["selected"]))
            )
        yield [fields[k] for k in SUMMARY]


def expand(rows):
    assert rows[0] == list(SUMMARY) and len(rows) == 1 + len(list(schedule()))
    for fields, (i, task, arm) in zip(rows[1:], schedule()):
        assert len(fields) == len(SUMMARY)
        row = dict(zip(SUMMARY, fields))
        assert row["arm"] == arm
        row.update(domain=tasks.DOMAINS[i][0], key=task.key)
        files = sorted(tasks.project(i)[0])

        def location(coords):
            f, line = coords
            assert type(f) is int and type(line) is int and 0 < f <= len(files)
            return f"{files[f - 1]}:{line}"

        if row["error"] is None:
            del row["error"]
            for key in ("selected", "available"):
                row[key] = list(map(location, row[key]))
            checked = score(i, task, {k: row[k] for k in FIELDS})
            assert row["passed"] is checked["passed"]
            row.update(checked)
        elif row["setup_ms"] is None:
            del row["setup_ms"]
        yield row


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_mutually_exclusive_group()
    command.add_argument("--model", action="store_true")
    command.add_argument("--clients", action="store_true")
    command.add_argument("--summary", type=Path)
    command.add_argument("--export", type=Path)
    command.add_argument("--check", type=Path)
    args = parser.parse_args()
    fixture_check()
    if args.model:
        return run()
    if args.clients:
        return print(pack(preflight()))
    path = args.summary or args.export or args.check
    if path:
        rows = list(map(json.loads, path.read_text(encoding="utf-8").splitlines()))
        if args.check:
            rows = list(expand(rows))
        report = summarize(rows)
        if args.export:
            public = list(project_rows(rows))
            assert summarize(list(expand(public))) == report
            for row in public:
                print(pack(row))
        else:
            print(json.dumps(report, indent=2))
    else:
        print(f"{PIN} · {len(list(schedule()))} scheduled decisions")


if __name__ == "__main__":
    main()
