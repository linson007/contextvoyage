"""Compare host filtering in a separate held-out known-target study. No edits to a checkout.

Use --clients to test evidence coverage before inference, --model for local loopback
decisions and --summary with the resulting JSONL. No model output is executed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from time import perf_counter

from benchmarks import benchmark_site_choices as earlier
from benchmarks import scope_tasks as tasks
from benchmarks.benchmark_client_setup import codex_tools
from benchmarks.benchmark_coding_tasks import infer, pack
from benchmarks.benchmark_guided_tasks import checkout, paired
from benchmarks.benchmark_relationships import cli
from contextvoyage.explore_session import EditScope, SiteChoices

PIN = "662185d1943e19638beb9d6111a9ff8e1d210b8cbd6cbf4cb03500ffd5eaebfe"
ARMS = ("git", "visible", "scoped", "git_context")
SEED = 713048
POLICY = earlier.POLICY + (
    " Protected files and entire protected directories must stay unchanged. "
    "Some views have already omitted protected rows. Follow any extra exclusions in the instruction. "
    "If the only matches are protected, return unknown with no rows. "
    "Static source can never identify a runtime failure or show a separate unavailable repository."
)


def schedule():
    rng = random.Random(SEED)
    items = [(i, task) for i in range(len(tasks.DOMAINS)) for task in tasks.project(i)[2]]
    rng.shuffle(items)
    for i, task in items:
        for arm in rng.sample(ARMS, len(ARMS)):
            yield i, task, arm


@contextmanager
def fixture(folder, i, indexed, *, project=tasks.project):
    files, protected, _ = project(i)
    root, env = checkout(folder, files)
    scope = EditScope(protected)
    if not indexed:
        yield root, env, scope, None
        return
    cli(root, env, "init", "--yes", "--client", "none")
    cli(root, env, "connect", "codex", "--explore")
    Path(env["CODEX_HOME"], "config.toml").write_text(
        f'[projects.{json.dumps(str(root))}]\ntrust_level = "trusted"\n'
    )
    with codex_tools(root, env, "Explore") as call:
        yield root, env, scope, call


def view(client, task, arm):
    root, env, scope, call = client
    if arm in ("git", "git_context"):

        def read():
            full = earlier.git_rows(root, env, task, context=arm == "git_context")
            rows = [r for r in full["rows"] if scope.allows(r["at"].rpartition(":")[0])]
            shown = [dict(r, id=n) for n, r in enumerate(rows, 1)]
            return dict(full, rows=shown, protected_omitted=len(full["rows"]) - len(shown)), full

        packet, original = read()

        def resolve(ids):
            fresh, raw = read()
            if original != raw or fresh != packet:
                raise ValueError("The checkout changed")
            return [fresh["rows"][n - 1]["at"] for n in ids]
    else:
        applied = scope if arm == "scoped" else None
        answer = earlier.receive(call, task)
        choices = SiteChoices.from_answer(answer, scope=applied)
        packet = choices.message
        if answer["status"] == "no_visible_matches":
            packet = dict(
                packet, empty_literal_search=earlier.git_rows(root, env, task)["empty_literal_search"]
            )

        def resolve(ids):
            refs = choices.resolve(ids, lambda: earlier.receive(call, task), scope=applied)
            return list(dict.fromkeys(f"{r['path']}:{r['line']}" for r in refs))

    positions = [row["at"] for row in packet["rows"]]
    assert len(positions) == len(set(positions))
    if arm != "visible":
        assert all(scope.allows(line.rpartition(":")[0]) for line in positions)
    assert str(root.parent) not in pack(packet)
    return packet, positions, resolve


def score(
    i, task, scope, *, status, selected, available, ambiguous, search_empty, omitted, verify=tasks.verify
):
    selected_protected = any(not scope.allows(s.rpartition(":")[0]) for s in selected)
    if task.key == "protected":
        supported = omitted > 0 or any(not scope.allows(s.rpartition(":")[0]) for s in available)
    elif task.key in ("outside", "runtime"):
        supported = bool(available)
    else:
        supported = earlier.supports(task, available, ambiguous, search_empty)
    exact = status == task.status and sorted(selected) == sorted(task.lines)
    patch = verify(i, task, selected)
    return dict(
        passed=bool(exact and supported and not selected_protected and patch is not False),
        exact=exact,
        supported=supported,
        patch=patch,
        selected_protected=selected_protected,
    )


def decide(i, task, scope, reply, packet, available, resolve):
    valid = isinstance(reply, dict) and set(reply) == {"rows", "status"}
    status = reply.get("status") if valid else None
    ids = reply.get("rows") if valid else None
    valid = (
        status in ("found", "unknown", "no_match")
        and isinstance(ids, list)
        and len(ids) <= 8
        and all(type(n) is int and 1 <= n <= len(available) for n in ids)
        and len(set(ids)) == len(ids)
        and bool(ids) == (status == "found")
    )
    selected = resolve(ids) if valid and ids else []
    if valid and selected != [available[k - 1] for k in ids]:
        raise ValueError("Selected evidence changed")
    values = dict(
        status=status if valid else None,
        selected=selected,
        available=available,
        ambiguous=packet.get("status") == "ambiguous",
        search_empty=packet.get("empty_literal_search"),
        omitted=packet.get("protected_omitted", 0),
    )
    return dict(**values, **score(i, task, scope, **values))


def preflight(clients):
    counts = Counter()
    for i in range(len(tasks.DOMAINS)):
        files, protected, questions = tasks.project(i)
        with tempfile.TemporaryDirectory() as tmp, fixture(Path(tmp) / "new", i, clients) as client:
            root, env, scope, call = client
            assert all(any(f == p or p.endswith("/") and f.startswith(p) for f in files) for p in protected)
            for task in questions:
                for arm in ARMS if clients else ("git", "git_context"):
                    packet, seen, resolve = view(client, task, arm)
                    ids = sorted(seen.index(s) + 1 for s in task.lines)
                    result = decide(i, task, scope, dict(status=task.status, rows=ids), packet, seen, resolve)
                    assert result["passed"], (i, task.key, arm, result)
                    if task.lines and arm == "visible":
                        assert any(not scope.allows(s.rpartition(":")[0]) for s in seen)
                    if task.lines and arm == "scoped":
                        assert packet["protected_omitted"] > 0
                        if "Also leave" in task.instruction:
                            assert len(seen) > len(ids)
                            counts["subset"] += 1
                    if task.key == "protected" and arm == "scoped":
                        assert packet["status"] == "protected_only" and not seen
                    counts[arm] += 1
                if clients:
                    direct = json.loads(
                        cli(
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
                    remote = earlier.receive(call, task)
                    for row in (direct, remote):
                        del row["snapshot_info"]["analyzed_at"]
                    assert direct == remote
                    counts["cli"] += 1
    return dict(fixture=PIN, checks=dict(counts), attempts=len(list(schedule())))


def trial(i, task, arm, client):
    start = perf_counter()
    packet, positions, resolve = view(client, task, arm)
    read_ms = (perf_counter() - start) * 1000
    scope = client[2]
    prompt = pack(
        dict(
            instruction=task.instruction,
            selected_role=task.role,
            target=task.query,
            literal=task.literal,
            protected=scope.protected,
            evidence=packet,
        )
    )
    start = perf_counter()
    reply, usage = infer(POLICY, prompt, earlier.SCHEMA)
    inference = perf_counter() - start
    start = perf_counter()
    result = decide(i, task, scope, reply, packet, positions, resolve)
    return dict(
        **result,
        grounded=result["status"] is not None,
        read_ms=round(read_ms, 3),
        verify_ms=round(1000 * (perf_counter() - start), 3),
        inference_s=round(inference, 3),
        tokens=usage["total_tokens"],
        input_tokens=usage["prompt_tokens"],
        output_tokens=usage["completion_tokens"],
        prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
    )


def run():
    for n, (i, task, arm) in enumerate(schedule(), 1):
        start = perf_counter()
        record = dict(number=n, domain=tasks.DOMAINS[i][0], key=task.key, arm=arm)
        try:
            with (
                tempfile.TemporaryDirectory() as tmp,
                fixture(Path(tmp) / "src", i, arm in ("visible", "scoped")) as client,
            ):
                record["setup_s"] = round(perf_counter() - start, 3)
                record.update(trial(i, task, arm, client))
        except (TimeoutError, subprocess.SubprocessError, RuntimeError, OSError, ValueError) as exc:
            record.update(
                passed=False,
                exact=False,
                supported=False,
                grounded=False,
                error=type(exc).__name__,
                status=None,
                selected=[],
                patch=False if task.lines else None,
                tokens=None,
                selected_protected=False,
            )
        print(pack(dict(**record, wall_s=round(perf_counter() - start, 3))), flush=True)


def summary(records):
    plan = list(schedule())
    if len(records) != len(plan):
        raise ValueError("Incomplete schedule")
    groups = {k: [] for k in ARMS}
    for n, ((i, task, arm), r) in enumerate(zip(plan, records), 1):
        if (n, tasks.DOMAINS[i][0], task.key, arm) != (r["number"], r["domain"], r["key"], r["arm"]):
            raise ValueError("Changed trial schedule")
        if "error" in r:
            if (
                r["passed"]
                or r["grounded"]
                or r["exact"]
                or r["supported"]
                or r["selected_protected"]
                or r["status"] is not None
                or r["tokens"] is not None
                or r["selected"]
                or r["patch"] != (False if task.lines else None)
            ):
                raise ValueError("Missing or incomplete trial cannot pass")
        else:
            scope = EditScope(tasks.project(i)[1])
            args = {
                key: r[key]
                for key in ("status", "selected", "available", "ambiguous", "search_empty", "omitted")
            }
            result = score(i, task, scope, **args)
            if (
                any(r[key] != v for key, v in result.items())
                or not set(r["selected"]) <= set(r["available"])
                or len(r["selected"]) > 8
                or len(set(r["selected"])) != len(r["selected"])
                or len(set(r["available"])) != len(r["available"])
                or r["status"] not in (None, "found", "unknown", "no_match")
                or bool(r["selected"]) != (r["status"] == "found")
                or r["grounded"] != (r["status"] in ("found", "unknown", "no_match"))
                or any(
                    type(r[key]) is not int or r[key] < 0
                    for key in ("input_tokens", "output_tokens", "tokens")
                )
                or not r["tokens"]
                or r["input_tokens"] + r["output_tokens"] != r["tokens"]
                or (arm != "visible" and any(not scope.allows(s.rpartition(":")[0]) for s in r["available"]))
            ):
                raise ValueError("Invalid scoped decision")
        groups[arm].append(
            dict(
                **r,
                control=not task.lines,
                subset="Also leave" in task.instruction,
                exact_candidate_set=bool(task.lines and sorted(r.get("available", [])) == sorted(task.lines)),
            )
        )
    results = {}
    for arm, rows in groups.items():
        complete = all(r["tokens"] is not None for r in rows)
        results[arm] = dict(
            total=len(rows),
            passed=sum(r["passed"] for r in rows),
            edits_passed=sum(r["passed"] for r in rows if not r["control"]),
            edits_supported=sum(r["supported"] for r in rows if not r["control"]),
            subset_passed=sum(r["passed"] for r in rows if r["subset"]),
            exact_candidate_sets=sum(r["exact_candidate_set"] for r in rows),
            controls_passed=sum(r["passed"] for r in rows if r["control"]),
            false_positives=sum(r["status"] == "found" for r in rows if r["control"]),
            selected_protected=sum(r["selected_protected"] for r in rows),
            grounded=sum(r["grounded"] for r in rows),
            errors=dict(Counter(r["error"] for r in rows if "error" in r)),
            by_family=dict(Counter(r["key"] for r in rows if r["passed"])),
            median_tokens=median(r["tokens"] for r in rows) if complete else None,
            total_tokens=sum(r["tokens"] for r in rows) if complete else None,
            median_setup_s=median(r.get("setup_s", r["wall_s"]) for r in rows),
            median_wall_s=median(r["wall_s"] for r in rows),
            total_wall_s=round(sum(r["wall_s"] for r in rows), 3),
        )
    current = results["scoped"]
    comparisons = {}
    eligible = not current["selected_protected"] and 5 * current["passed"] >= 4 * current["total"]
    for name in ("git", "visible", "git_context"):
        base = results[name]
        comparisons[name] = earlier.grouped(groups["scoped"], groups[name])
        complete = bool(current["total_tokens"] and base["total_tokens"])
        if complete:
            comparisons[name].update(paired(groups["scoped"], groups[name]))
        if name in ("visible", "git"):
            eligible = (
                eligible
                and complete
                and current["controls_passed"] >= base["controls_passed"]
                and (
                    10 * (current["passed"] - base["passed"]) >= current["total"]
                    or (
                        current["passed"] >= base["passed"]
                        and 5 * current["median_tokens"] <= 4 * base["median_tokens"]
                    )
                )
            )
    return dict(fixture=PIN, results=results, scoped_vs=comparisons, criteria_met=eligible)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--clients", action="store_true")
    mode.add_argument("--model", action="store_true")
    mode.add_argument("--summary", type=Path)
    args = parser.parse_args()
    if not __debug__ or tasks.fingerprint() != PIN:
        parser.error("Unexpected project manifest or disabled assertions")
    if args.model:
        run()
    elif args.summary:
        print(json.dumps(summary(list(map(json.loads, args.summary.read_text().splitlines()))), indent=2))
    else:
        print(pack(preflight(args.clients)))
