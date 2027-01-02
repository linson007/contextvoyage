"""Compare one evidence-only view with its original MCP answer and two native reads.

The primary paired comparison is citation_view vs codex_explore on every task.
Use the roadmap threshold (10 points in verified outcomes, or 20% lower median
total tokens with no correctness loss). Report both native comparisons and
repeat-template uncertainty. This tests supplied evidence, never tool selection.
No models, accounts or user workspaces are used in the installed Codex client.
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import subprocess
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter

from benchmarks import benchmark_guided_tasks as guided
from benchmarks import site_tasks as tasks
from benchmarks.benchmark_coding_tasks import infer, pack
from contextvoyage.explore_session import citation_view

PIN = "00865f5bd3fffc0f4deef4277a7d91a273cfb40c9d8505051644c11f49d76f14"
POLICY = guided.POLICY
ARMS = ("git_context", "read_all", "codex_explore", "citation_view")
SEED = 287112


def schedule():
    rng = random.Random(SEED)
    questions = [(i, task) for i in range(len(tasks.DOMAINS)) for task in tasks.fixture(i)[1]]
    rng.shuffle(questions)
    for i, task in questions:
        arms = list(ARMS)
        rng.shuffle(arms)
        for arm in arms:
            yield i, task, arm


def prepare():
    rng = random.Random(SEED)
    records = []
    for i, (domain, *_) in enumerate(tasks.DOMAINS):
        files, cases = tasks.fixture(i)
        for task in cases:
            assert tasks.verify(i, task, task.sites) is not False
            if task.change:
                assert tasks.verify(i, task, ()) is False
        arms = list(ARMS[:-1])
        rng.shuffle(arms)
        with tempfile.TemporaryDirectory() as tmp:
            for arm in arms:
                root, env = guided.checkout(Path(tmp).resolve() / arm, files)
                group = []
                guided.measure(domain, group, arm, root, env, cases)
                records.extend(group)
                if arm != "codex_explore":
                    continue
                for row in group:
                    # Project the exact same authorized read as the full answer.
                    start = perf_counter()
                    answer = row["packet"]
                    view = citation_view(answer)
                    ms = (perf_counter() - start) * 1000
                    for site in view["sites"]:
                        for link in site["links"]:
                            edge = answer["evidence"][link["evidence_index"]]
                            path, line = edge["path"], edge["line"]
                            assert site["at"] == f"{path}:{line}"
                            assert link["relation"] == edge["relation"]
                            if "untrusted_line" in site:
                                assert site["untrusted_line"] == files[path].splitlines()[line - 1]
                    records.append(
                        dict(row, packet=view, arm="citation_view", read_ms=round(ms + row["read_ms"], 3))
                    )
    return dict(
        manifest_sha256=PIN,
        codex=subprocess.check_output(["codex", "--version"], text=True).strip(),
        git=subprocess.check_output(["git", "--version"], text=True).strip(),
        records=records,
    )


def grade(i, case, arm, packet, response):
    response = response if isinstance(response, dict) else {}
    refs = {s["at"] for s in packet["sites"]} if arm == "citation_view" else guided.locations(arm, packet)
    selected = response.get("sites")
    valid = (
        response.keys() == {"status", "sites"}
        and isinstance(selected, list)
        and len(selected) <= 8
        and all(isinstance(s, str) and s in refs for s in selected)
        and len(set(selected)) == len(selected)
    )
    sites = selected if valid else []
    patch = tasks.verify(i, case, sites)
    return dict(
        has_sites=bool(packet["sites"]) if arm == "citation_view" else None,
        passed=valid
        and sorted(sites) == sorted(case.sites)
        and response.get("status") == case.status
        and patch is not False,
        grounded=valid,
        shown=set(case.sites) <= refs if case.sites else None,
        sites=sites,
        patch=patch,
        status=response.get("status"),
    )


def classify(data, start):
    if data["manifest_sha256"] != PIN:
        raise ValueError("Mismatched corpus")
    records = {(r["domain"], r["key"], r["arm"]): r for r in data["records"]}
    if len(records) != len(data["records"]) or len(records) != len(list(schedule())):
        raise ValueError("Missing or duplicate packets")
    for n, (i, case, arm) in enumerate(schedule(), 1):
        if n < start:
            continue
        domain = tasks.DOMAINS[i][0]
        row = records[domain, case.key, arm]
        prompt = case.question + "\nEvidence:\n" + pack(row["packet"])
        begin = perf_counter()
        answer, usage = infer(POLICY, prompt, guided.SCHEMA)
        seconds = perf_counter() - begin
        outcome = grade(i, case, arm, row["packet"], answer)
        print(
            pack(
                dict(
                    number=n,
                    domain=domain,
                    key=case.key,
                    arm=arm,
                    **outcome,
                    read_ms=row["read_ms"],
                    setup_ms=row["setup_ms"],
                    inference_s=round(seconds, 3),
                    tokens=usage["total_tokens"],
                    prompt_tokens=usage["prompt_tokens"],
                    output_tokens=usage["completion_tokens"],
                )
            ),
            flush=True,
        )


def grouped(rows, base, key):
    differences = {}
    for a, b in zip(rows, base):
        assert (a["key"], a["domain"]) == (b["key"], b["domain"])
        name = a[key]
        differences[name] = differences.get(name, 0) + int(a["passed"]) - int(b["passed"])
    # All questions within one group move together. Enumerate both signs.
    observed = abs(sum(differences.values()))
    signs = itertools.product((-1, 1), repeat=len(differences))
    large = sum(abs(sum(sign * d for sign, d in zip(row, differences.values()))) >= observed for row in signs)
    return dict(net_wins=differences, paired_sign_flip_p=round(large / (2 ** len(differences)), 5))


def summary(rows):
    expected = [(tasks.DOMAINS[i][0], case.key, arm) for i, case, arm in schedule()]
    if [(r["domain"], r["key"], r["arm"]) for r in rows] != expected:
        raise ValueError("Expect one row per question and arm in scheduled order")
    by_arm = {a: [r for r in rows if r["arm"] == a] for a in ARMS}
    results = {}
    for arm, group in by_arm.items():
        results[arm] = dict(
            total=len(group),
            passed=sum(r["passed"] for r in group),
            shown=sum(r["shown"] is True for r in group),
            with_sites=sum(r["shown"] is not None for r in group),
            ungrounded=sum(not r["grounded"] for r in group),
            verified_edits=sum(r["patch"] is True and r["passed"] for r in group),
            edits=sum(r["patch"] is not None for r in group),
            abstentions_correct=sum(r["shown"] is None and r["passed"] for r in group),
            median_read_ms=median(r["read_ms"] for r in group),
            median_tokens=median(r["tokens"] for r in group),
            total_tokens=sum(r["tokens"] for r in group),
            median_inference_s=median(r["inference_s"] for r in group),
            by_template={
                c.key: sum(r["passed"] for r in group if r["key"] == c.key) for c in tasks.fixture(0)[1]
            },
        )
    view = by_arm["citation_view"]
    contrasts = {
        a: dict(
            **guided.paired(view, by_arm[a]),
            by_domain=grouped(view, by_arm[a], "domain"),
            by_template=grouped(view, by_arm[a], "key"),
        )
        for a in ARMS[:-1]
    }
    # Preflight showed the shorter view can suppress *all* sites when an
    # answer is truncated. Simulate the documented full-response fallback
    # using only the presence of sites, never the answer or the score.
    # This is a secondary analysis of the original paired trials.
    full = by_arm["codex_explore"]
    selected = [v if v["has_sites"] else f for v, f in zip(view, full)]
    fallback = dict(
        uses_existing_trials=True,
        full_responses=sum(not v["has_sites"] for v in view),
        passed=sum(r["passed"] for r in selected),
        shown=sum(r["shown"] is True for r in selected),
        verified_edits=sum(r["passed"] and r["patch"] is True for r in selected),
        abstentions_correct=sum(r["passed"] and r["shown"] is None for r in selected),
        median_tokens=median(r["tokens"] for r in selected),
        total_tokens=sum(r["tokens"] for r in selected),
        versus_full=dict(
            **guided.paired(selected, full),
            by_domain=grouped(selected, full, "domain"),
            by_template=grouped(selected, full, "key"),
        ),
    )
    return dict(
        manifest_sha256=PIN, results=results, citation_view_vs=contrasts, fallback_simulation=fallback
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--prepare", action="store_true")
    modes.add_argument("--model", type=Path, help="Prepared packets. Uses the loopback classifier only.")
    modes.add_argument("--summary", type=Path)
    parser.add_argument("--start", type=int, default=1)
    args = parser.parse_args()
    if tasks.fingerprint() != PIN:
        parser.error("Task labels changed")
    if args.prepare:
        print(pack(prepare()))
    elif args.model:
        classify(json.loads(args.model.read_text()), args.start)
    else:
        print(json.dumps(summary([json.loads(s) for s in args.summary.read_text().splitlines()]), indent=2))
