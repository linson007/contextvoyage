"""Check the v1.1.88 review, offline. No user repositories, network or model required."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import runpy
import subprocess
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ORIGINAL = HERE.parent / "end-to-end"
sys.path.insert(0, str(ROOT))

from benchmarks import benchmark_caller_matrix as matrix
from benchmarks import benchmark_caller_runtime as runtime
from benchmarks import benchmark_edit_scope as scope
from benchmarks import benchmark_relationships as discovery
from benchmarks import benchmark_site_choices as choice
from benchmarks import benchmark_site_forms as form
from benchmarks import benchmark_site_review as editor


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field " + key)
        result[key] = value
    return result


def read(name):
    return json.loads(
        (HERE / "evidence" / (name + ".json")).read_text(encoding="utf-8"), object_pairs_hook=unique
    )


def digest(value):
    return hashlib.sha256(value).hexdigest()


def callers():
    data = read("callers")
    assert data["fixture"] == runtime.fingerprint() == runtime.PIN
    compilers = {**matrix.COMPILERS, "kt": "kotlin"}
    for key, languages in (("matrix", matrix.LANGUAGES), ("syntax", compilers)):
        rows = data[key]
        assert [(r["language"], r["holdout"]) for r in rows] == [
            (lang, held) for lang in languages for held in (False, True)
        ]
        for r in rows:
            lang = r["language"]
            sources, labels = matrix.fixture(lang, r["holdout"])
            assert r["manifest"] == digest(json.dumps([sources, labels], sort_keys=True).encode())
            n = 1 if r["holdout"] else 20
            assert len(labels) == r["declarations"] == 2 * n
            assert r["positive"] == r["negative"] == r["correct_negative"] == n
            enabled = key == "matrix"
            assert r["compiler"] == ([compilers[lang]] if enabled and lang in compilers else [])
            assert r["correct_positive"] == r["excerpt_covers_caller"] == (n if enabled else 0)
            assert r["extra_sites"] == r["unexpected_relations"] == r["stale_sites"] == 0
            assert r["after_exact"] == 2 * n and r["fresh_equal"]
            if enabled:
                assert not r["failures"] and not r["warnings"]
            else:
                assert len(r["failures"]) == n
                assert {"call_path_unverified", "compiler_disabled"} <= set(r["warnings"])
    rows = data["runtime"]
    encoded = "".join(json.dumps(r) + "\n" for r in rows)
    assert data["runtime_digests"] == [digest(encoded.encode())] * 2
    assert [(r["language"], r["holdout"], r["edited"]) for r in rows] == [
        (lang, held, changed)
        for lang in matrix.LANGUAGES
        for held in (False, True)
        for changed in (False, True)
    ]
    for row in rows:
        sources, _ = matrix.fixture(row["language"], row["holdout"], row["edited"])
        _, _, starts, names = runtime.prepare(row["language"], sources)
        assert row["callers_run"] == len(starts)
        assert row["declarations"] == row["silent"] + row["called"] == len(names)
        assert row["called"] == len(starts) // (2 if row["edited"] else 1)
        assert not row["errors"] and re.fullmatch("[0-9a-f]{64}", row["trace_sha256"])
    assert [sum(r[k] for r in rows) for k in ("callers_run", "called", "silent")] == [672, 504, 504]
    assert [r["language"] for r in data["installed"]] == list(matrix.LANGUAGES)
    for language in data["installed"]:
        assert language["version"] == "1.1.86" and language["protocol"] == "2025-06-18"
        assert language["doctor_checks"] == 6 and language["expired_pin_rejected"]
        assert language["form"] == dict(without_source=True, reread=True, stale_rejected=True)
        states = language["checks"]
        assert list(states) == ["enabled", "stale", "removed", "restored"]
        assert [s["lines"] for s in states.values()] == [1, 0, 0, 1]
        # After the caller is removed, preserve the language-specific gap.
        removed = {
            "java": "unresolved",
            "ts": "unresolved",
            "js": "unresolved",
            "go": "unresolved",
            "cs": "incomplete",
        }.get(language["language"], "no_visible_callers")
        assert [s["status"] for s in states.values()] == ["matched", "incomplete", removed, "matched"]
        assert "call_path_unverified" in states["removed"]["gaps"]
        assert "working_tree_changed" in states["stale"]["gaps"]
        if language["language"] == "kt":
            assert language["rollback"] == dict(previous_rejected=True, unchanged=True, syntax_restored=True)
    return "168 required and 168 prohibited calls, 1,008 runtime comparisons, 32 installed pairs"


def paired(outcome, base, pair, by_project):
    n = outcome["total"]
    assert base["total"] == n
    diff = outcome["passed"] - base["passed"]
    assert diff == pair["gained"] - pair["lost"] == sum(by_project.values())
    assert 0 <= pair["gained"] <= min(outcome["passed"], n - base["passed"])
    assert 0 <= pair["lost"] <= min(base["passed"], n - outcome["passed"])
    assert pair["delta_points"] == round(100 * diff / n, 2)
    if base["median_tokens"]:
        saving = 100 * (1 - outcome["median_tokens"] / base["median_tokens"])
    else:
        assert base["model_calls"] == base["total_tokens"] == 0
        saving = None
    assert pair["median_token_reduction_percent"] == (round(saving, 2) if saving is not None else None)
    changes = pair["gained"] + pair["lost"]
    tail = sum(math.comb(changes, i) for i in range(min(pair["gained"], pair["lost"]) + 1))
    assert pair["sign_test_p"] == round(min(1.0, 2 * tail / 2**changes), 5)
    no_loss = outcome["controls_passed"] >= base["controls_passed"]
    return no_loss and (
        10 * diff >= n or (diff >= 0 and 5 * outcome["median_tokens"] <= 4 * base["median_tokens"])
    )


def project_test(result, reference, comparison, scores, control, *, autonomous=False):
    """Recompute the distribution of paired differences with all three project tasks together."""
    wins = {name: score - control[name] for name, score in scores.items()}
    group = result["by_project_sign_test"] if autonomous else comparison
    declared = group["net_wins" if autonomous else "project_net_wins"]
    assert list(declared.items()) == list(wins.items())
    counts = Counter({0: 1})
    for diff in wins.values():
        next_counts = Counter()
        for v, n in counts.items():
            next_counts[v + diff] += n
            next_counts[v - diff] += n
        counts = next_counts
    observed = abs(sum(wins.values()))
    two_sided = sum(n for v, n in counts.items() if abs(v) >= observed)
    assert group["paired_sign_flip_p"] == round(two_sided / 2 ** len(wins), 5 if autonomous else 6)
    draws, seed = (2000, discovery.SEED) if autonomous else (10000, choice.SEED)
    rng = random.Random(seed)
    samples = sorted(
        100 * sum(rng.choices(list(wins.values()), k=len(wins))) / result["total"] for _ in range(draws)
    )
    interval = [round(samples[draws // 40], 2), round(samples[-draws // 40 - 1], 2)]
    assert (result if autonomous else comparison)["paired_interval"] == interval
    return paired(result, reference, comparison, wins)


def study(name, ledger=None):
    module = {
        "discovery": discovery,
        "repeat": discovery,
        "forms": form,
        "choices": choice,
        "scope": scope,
        "editor": editor,
    }[name]
    autonomous = module is discovery
    projects = [r[0] for r in (module.tasks.PROJECTS if autonomous else module.tasks.DOMAINS)]
    schedule = list(module.schedule())
    arms = set(a for _, _, a in schedule)
    size = 3 * len(projects)
    data = read(name)
    if ledger is not None:
        checks, logs = ledger
        checks["validate"](name, logs[name], projects, schedule, data)
    proof, checks = data["run"], data["preflight"]
    cache_settings = ["--cache-ram", "512", "--ctx-checkpoints", "2"]
    if name == "repeat":
        info = data["continuation"]
        assert info["first"] == 136 and info["resumed"] == 137 and info["remaining"] == 188
        assert info["first"] + info["remaining"] == proof["attempts"] == 324
        assert info["aborted_requests"] == 1 and info["extra_parameters"] == cache_settings
        assert info["first_sha256"] == "2a1fd4222f554d639df61656e6b4db350c7010180cd2de8d650c812e36afb617"
        assert all(re.fullmatch("[0-9a-f]{64}", info[k]) for k in ("second_sha256", "manifest_sha256"))
    if name == "editor":
        assert data["extra_parameters"] == cache_settings
    assert set(data["results"]) == set(data["meter"]) == arms
    assert proof["model_sha256"] == "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8"
    assert proof["model"] == "Qwen3.5-9B-Q4_K_M.gguf" and "10964" in proof["engine"]
    assert proof["classifier_seed"] == 270101 and proof["schedule_seed"] == module.SEED
    assert proof["attempts"] == checks["attempts"] == len(schedule) == size * len(arms)
    assert all(re.fullmatch("[0-9a-f]{64}", proof[k]) for k in ("measured_sha256", "manifest_sha256"))
    assert data["manifest_sha256" if autonomous else "fixture"] == module.tasks.fingerprint()
    assert checks["sha256" if autonomous else "fixture"] == module.tasks.fingerprint()
    checks = checks["checks"]
    if autonomous:
        assert checks["paired_reads"] == 120 and checks["reloads"] == 9
    elif module is choice:
        assert checks == dict.fromkeys([*arms, "cli_match"], 60)
    elif module is form:
        actions = Counter(t.role for _, t, arm in schedule if arm == "form")
        assert checks == {**actions, "git": 60, "git_context": 60}
    else:
        assert checks == {**dict.fromkeys([*arms, "cli"], size), "subset": 60 if module is editor else 15}
    scores = {}
    for arm, result in data["results"].items():
        counts = data["meter"][arm]
        questions = [(projects[i], t) for i, t, a in schedule if a == arm]
        assert Counter(p for p, _ in questions) == dict.fromkeys(projects, 3)
        scores[arm] = counts["passes_per_project"]
        assert list(scores[arm]) == list(dict.fromkeys(p for p, _ in questions))
        assert all(type(n) is int and 0 <= n <= 3 for n in scores[arm].values())
        assert sum(counts["statuses"].values()) == result["total"] == size
        assert sum(counts["misses_by_status"].values()) == size - result["passed"]
        assert all(0 <= n <= counts["statuses"][k] for k, n in counts["misses_by_status"].items())
        assert not counts["unmetered"]
        assert counts["input_tokens"] + counts["output_tokens"] == result["total_tokens"]
        if module is editor and arm == "all":
            assert result["median_tokens"] == result["total_tokens"] == 0
            assert result["median_per_call"] is None
        else:
            assert 0 < result["median_tokens"] <= result["total_tokens"] / (size // 2)
        assert 0 < result["median_setup_s"] <= result["median_wall_s"] < result["total_wall_s"]
        families = Counter(t.key for _, t in questions)
        passed = result["by_family"]
        assert all(0 < n <= families[key] for key, n in passed.items())
        assert sum(passed.values()) == sum(scores[arm].values()) == result["passed"]
        edits = {t.key for _, t in questions if t.status == "found"}
        changes = result["verified_edits" if autonomous else "edits_passed"]
        assert sum(passed.get(k, 0) for k in edits) == changes
        assert result["passed"] == changes + result["controls_passed"]
        assert changes <= result["edits_supported"] <= 2 * len(projects)
        assert 0 <= result["controls_passed"] <= len(projects)
        if autonomous:
            assert result["by_project"] == {p: k for p, k in scores[arm].items() if k}
            assert counts["input_tokens"] == result["input_tokens"]
        elif module is form:
            assert sum(result["selection"].values()) == size
            assert sum(counts["failed_reads_by_family"].values()) == sum(result["errors"].values())
        elif module is editor:
            routes = result["routes"]
            assert sum(routes.values()) == size
            actual = sum(routes.get(k, 0) for k in ("decided", "selected", "abstained"))
            assert result["model_calls"] == (0 if arm == "all" else actual)
            if arm == "review":
                assert result["model_calls"] == 140 and routes["protected_only"] == 10
                assert routes["ambiguous"] == 20 and routes["no_visible_matches"] == 10
            if arm == "all":
                assert (changes, result["controls_passed"], result["subset_passed"]) == (60, 40, 0)
        else:
            assert result["grounded"] == size - counts["not_grounded"]
        if module in (scope, editor):
            assert 0 <= result["subset_passed"] <= checks["subset"]
            assert counts["exact_sets_passed"] <= result["exact_candidate_sets"] <= 2 * len(projects)
            assert counts["exact_sets_passed"] + counts["other_sets_passed"] == changes
            assert counts["other_sets_passed"] <= 2 * len(projects) - result["exact_candidate_sets"]
            if arm != "visible":
                assert not result["selected_protected"]

    def compare(arm, control, pair):
        return project_test(
            data["results"][arm],
            data["results"][control],
            pair,
            scores[arm],
            scores[control],
            autonomous=autonomous,
        )

    if autonomous:
        outcomes = {a: compare(a, "native", row["versus_native"]) for a, row in data["results"].items()}
        return outcomes["explore"]
    if module is form:
        arm = "form"
        passed = compare(arm, "native", data["form_vs_native"])
    else:
        arm = "review" if module is editor else "scoped" if module is scope else "sites"
        pairs = data[arm + "_vs"]
        assert set(pairs) == arms - {arm}
        outcomes = {a: compare(arm, a, row) for a, row in pairs.items()}
        passed = (
            all(outcomes.values())
            if module is editor
            else outcomes["git"] and (arm == "sites" or outcomes["visible"])
        )
    eligible = passed and data["results"][arm]["passed"] * 5 >= size * 4
    assert data["criteria_met"] == eligible
    return eligible


def guidance():
    record = read("guidance")
    source = HERE / "replay_guidance.py"
    original = (HERE / "evidence" / "guidance.jsonl").read_bytes()
    assert digest(original) == record["measurement_sha256"]
    assert digest(source.read_bytes()) == record["helper_sha256"]
    assert record["settings_as"] == "editor" and record["diagnostic_only"] is True
    script = runpy.run_path(str(source))
    script["validate"]()
    assert script["SEED"] == record["schedule_seed"] and record["fixture"] == discovery.PIN
    rows = [json.loads(line, object_pairs_hook=unique) for line in original.splitlines()]
    assert record["results"] == script["summary"](rows)
    return "108 separate diagnostic decisions, excluded from scoring"


def selection():
    """Replay the later scope decisions against the synthetic files and every original threshold."""
    exercise = read("selector-install")
    assert exercise["core_and_languages"] == dict(
        package="1.1.86",
        scripted_cases=7,
        reads=12,
        modes=["all", "only", "except", "unavailable"],
        protected_only=True,
        drift_rejected=True,
        snippets=0,
        stale_source="withheld_stale",
    )
    assert exercise["example"] == dict(calls=2, status="selected", path="shipping/listener.py", line=1)
    assert exercise["exercises"] == {
        name: digest((HERE / name).read_bytes()) for name in ("test_selector.py", "try_editor.py")
    }
    logged = read("selection")
    proof = logged.pop("verification")
    assert proof["settings_as"] == "editor"
    assert set(proof["sources"]) == {
        "reviews/next-release/" + name + ".py" for name in ("selector", "selection_study", "selection_tasks")
    }
    for path, sha in proof["sources"].items():
        assert digest((ROOT / path).read_bytes()) == sha
    assert all(re.fullmatch("[a-f0-9]{64}", proof[key]) for key in ("measurement_sha256", "manifest_sha256"))
    raw = (HERE / "evidence" / "selection.jsonl").read_bytes()
    assert digest(raw) == proof["ledger_sha256"]
    script = runpy.run_path(str(HERE / "selection_study.py"))
    script["fixture_check"]()
    assert proof["preflight"] == dict(
        attempts=1260, fixture=script["PIN"], checks=dict.fromkeys((*script["ARMS"], "cli"), 180)
    )
    observed = script["summarize"](list(script["expand"](list(map(json.loads, raw.splitlines())))))
    assert logged == observed
    result = logged["results"]
    selected = result["selector"]
    assert selected["total"] == 180
    for arm, comparison in logged["versus"].items():
        base = result[arm]
        assert comparison["gained"] - comparison["lost"] == selected["passed"] - base["passed"]
        assert sum(comparison["project_net_wins"].values()) == comparison["gained"] - comparison["lost"]
    for item in result.values():
        if not item["errors"]:
            assert item["input_tokens"] + item["output_tokens"] == item["total_tokens"]
            assert item["edits_passed"] <= item["edits_supported"] <= 120
    return logged["criteria_met"]


def paths():
    """Recreate explicit file selection and the separate replacement step for all ten conditions."""
    study = read("paths")
    proof = study.pop("verification")
    assert proof["settings_as"] == "editor"
    assert set(proof["sources"]) == {
        "reviews/next-release/" + name + ".py"
        for name in (
            "selector",
            "selection_study",
            "selection_tasks",
            "path_review",
            "path_study",
            "path_tasks",
            "test_path_review",
        )
    }
    for path, sha in proof["sources"].items():
        original = (ROOT / path).read_bytes()
        # Only the summary check for the expected call count changed after
        # inference. Verify both versions. No prompt, trial or criterion changed.
        if path.endswith("/path_study.py"):
            assert digest(original) == proof["report_reader_sha256"]
            guard = b'("git", "review") and bool(paths)))'
            assert original.count(guard) == 1
            original = original.replace(guard, b'("git", "review") and paths))')
        assert digest(original) == sha
    assert all(re.fullmatch("[a-f0-9]{64}", proof[key]) for key in ("measurement_sha256", "manifest_sha256"))
    demo = proof["quote_development"]
    assert demo["n"] == demo["exact"] == 32 and demo["tokens"] > 0 and demo["supplied_literals"] == 2
    assert proof["installed_examples"] == [
        dict(status="selected" if n else "abstained", choices=n) for n in (2, 1, 2, 1, 0, 0)
    ]
    raw = (HERE / "evidence" / "paths.jsonl").read_bytes()
    assert digest(raw) == proof["ledger_sha256"]
    script = runpy.run_path(str(HERE / "path_study.py"))
    script["fixture_check"]()
    assert proof["preflight"] == dict(
        attempts=1800, fixture=script["PIN"], checks=dict.fromkeys((*script["ARMS"], "cli"), 180)
    )
    rows = list(script["project"](list(map(json.loads, raw.splitlines())), export=False))
    assert script["summarize"](rows) == study
    chosen = study["results"]["paths"]
    assert chosen["model_calls"] == chosen["total_tokens"] == 0
    for arm, comparison in study["versus"].items():
        delta = chosen["passed"] - study["results"][arm]["passed"]
        assert (
            comparison["gained"] - comparison["lost"] == sum(comparison["project_net_wins"].values()) == delta
        )
    for item in [*study["results"].values(), study["handoff"]]:
        assert item["total"] == 180
        assert (
            item["passed"]
            == item["edits_passed"] + item["controls_passed"]
            == sum(item["passed_by_kind"].values())
        )
        if not item["errors"]:
            assert item["input_tokens"] + item["output_tokens"] == item["total_tokens"]
            assert item["edits_passed"] <= item["edits_supported"] <= 120
    return study["criteria_met"]


def audit_decisions(report):
    assert report["matched"] is True
    assert report["logged"] == sum(report["outcomes"].values()) == sum(report["methods"].values())
    assert report["logged"] + report["withheld_without_log"] == report["decisions"]
    return report["decisions"]


def live(data, store, attempts):
    assert data["store"] == store and data["passed"]
    assert data["checks"] == dict.fromkeys(["responses", "cli", "sync", "restore"], True)
    assert all(
        data[key]
        for key in (
            "interruption_rolled_back",
            "revoked_denied",
            "key_rollover",
            "stale_rejected",
            "converged",
        )
    )
    # Full rebuild of each permitted set is the comparison for a local developer.
    expected = {
        "retained": (3, 1, 2, 2, 0),
        "narrow": (2, 1, 1, 1, 0),
        "single": (1, 1, 0, 0, 0),
        "deletion": (3, 1, 2, 0, 1),
        "renamed": (3, 2, 2, 0, 0),
        "updated_listener": (3, 2, 2, 1, 0),
        "untracked": (3, 2, 2, 2, 1),
        "staged": (3, 2, 2, 1, 0),
        "committed": (3, 1, 2, 0, 0),
        "two_branches": (3, 2, 2, 1, 0),
        "two_branches_staged": (2, 2, 1, 2, 0),
    }
    dev = data["developers"]
    assert dev["concurrency"] == len(dev["trials"]) == len(expected)
    assert [r["case"] for r in dev["trials"]] == list(expected)
    for row in dev["trials"]:
        assert row["full_rebuild_equal"] and row["ms"] > 0
        assert row["unpublished_base_rejected"] == row["case"].startswith("two_branches")
        assert (
            tuple(row[k] for k in ("grant", "local", "previous", "linked", "removed"))
            == expected[row["case"]]
        )
    assert max(r["ms"] for r in dev["trials"]) == dev["p95_ms"] <= 10000
    load = data["load"]
    assert load["attempts"] == attempts >= 256
    assert load["clients"] == 8 and load["refreshes"] == 4
    assert load["reads_during_pending_change"] * 2 == attempts
    assert load["status"] == {"200": 5 * attempts // 8, "403": 3 * attempts // 8}
    assert 0 < load["p95_ms"] <= min(2000, load["max_ms"])
    assert load["timeouts"] == load["mixed_results"] == 0
    assert len(data["sync_ms"]) == 2 and all(0 < t <= 60000 for t in data["sync_ms"])
    restore = data["recovery"]
    assert 0 < restore["restore_ms"] <= 120000 and restore["data_loss_s"] == 0
    assert restore["audit"]["outcomes"] == {"ok": 1, "denied": 1}
    a, b = data["audit"]
    assert a["withheld_without_log"] == 1 and b["withheld_without_log"] == 0
    assert a["outcomes"] == {"ok": 5 * attempts // 16 + 18, "denied": 3 * attempts // 16 + 2, "error": 1}
    assert b["outcomes"] == {"ok": 5 * attempts // 16 + 16, "denied": 3 * attempts // 16, "error": 2}
    assert a["methods"] == {"topic_snapshot": a["logged"]}
    assert b["methods"] == {"topic_snapshot": b["logged"] - 1, "record": 1}
    all_decisions = sum(audit_decisions(log) for log in (a, b, restore["audit"]))
    assert all_decisions == attempts + 42
    return all_decisions


def interfaces():
    data = read("interfaces")
    profile_sizes = {"Explore": 1, "Review": 8, "Compact": 12, "Full": 45}
    compat = data["compat85"]
    assert compat["aliases"] == {"update": "upgrade", "explore": "contextvoyage_explore"}
    assert (compat["primary"], compat["nested"]) == (63, 22)
    assert compat["help_lines"] == [57, 57] and compat["existing_arguments_preserved"]
    assert data["additional_differences_from_84"]["help_lines"] == [166, 57]
    assert (
        Counter(compat["verified_exits"].values()) == {0: 11, 2: 5}
        and compat["default_output_comparisons"] == 11
    )
    assert set(compat["profiles_byte_identical"]) == {"Compact", "Review"}
    for name, count in profile_sizes.items():
        before, after = [compat[k][name] for k in ("profiles_before", "profiles_after")]
        assert before["count"] == after["count"] == count
        assert (before == after) == (name in ("Review", "Compact"))
        assert after["bytes"] - before["bytes"] == (0 if before == after else 110)
    for version, r in zip(("84", "85"), data["upgrades"]):
        assert r["previous_build"] == "v1.1." + version and r["index_format"] == "35"
        assert r["versions_tested"] == 2 and r["saved_index_readable_both_ways"]
        assert r["scoped_refresh_before_full_accepted_both_ways"] == (version == "85")
        assert r["scoped_refresh_before_full_rejected_both_ways"] == (version == "84")
        if version == "84":
            assert r["failed_attempts_preserved_index"]
        assert r["original_mcp_files_unchanged"] and r["project_skills_survive_package_rollback"]
        assert r["skill_upgrades"] == 3 and r["second_skill_upgrades"] == 0
        assert r["reads_zone_after_full_refresh"] == [version == "85", True, version == "85"]
        assert r["new_skill_sha256"] == digest(
            (ROOT / "contextvoyage/skills/contextvoyage/SKILL.md").read_bytes()
        )
    assert len(data["upgrades"]) == 2
    samples = data["python"]["results"]
    assert len(samples) == len(data["clients"]) == 4
    assert {r["profile"]: r["schemas_valid"] for r in samples} == profile_sizes
    assert {r["profile"] for r in data["clients"]} == set(profile_sizes)
    citation = "orders/tests/test_cancel.py:4"
    protocol = "2025-06-18"
    node = data["node"]
    assert node["offered"] == "2025-11-25" and node["maximum_pending"] == 6
    for sample in samples:
        name = sample["profile"]
        assert (
            sample["citation"] == citation and sample["invalid_call_recovered"] and sample["excluded_absent"]
        )
        assert sample["stale_source_withheld"] is (True if name == "Explore" else None)
        r = node["profiles"][name]
        assert sample["protocol"] == r["protocol"] == protocol
        assert r["schemas"] == len(set(r["equal"])) == r["extra_field_rejected"] == profile_sizes[name]
        assert r["unknown_tool_rejected"] and r["ping_after_errors"]
        cli = next(c for c in data["clients"] if c["profile"] == name)
        assert cli["reload_after_removal"] and cli["index_survived"]
        assert cli["codex"]["caller"] == cli["claude"]["caller"] == cli["local_caller"] == citation
        assert (
            cli["claude"]["connected"] and not cli["claude"]["model_turn"] and cli["cursor"]["caller"] is None
        )
        for client in ("claude", "cursor", "codex"):
            assert cli[client]["tools"] == sorted(r["equal"])
    for name, report in data["installed"].items():
        assert report["semantic"] == (name == "vector")
        assert report["protocol"] == protocol and report["sdk"] == data["python"]["version"]
        assert report["matched"] == report["tools"] == 45 and not report["mismatches"]
        assert report["excluded_fields"] == ["snapshot_info.analyzed_at"]
        assert report["expected_errors"] == ({"discover": "vectors unavailable"} if name == "parity" else {})
        assert set(report["cli_by_tool"]) == set(node["profiles"]["Full"]["equal"])
    assert data["installed"]["parity"]["cli_by_tool"] == data["installed"]["vector"]["cli_by_tool"]
    return "63 commands plus 2 aliases, 22 nested, 45 tools, 4 profiles, two reversible upgrades"


def checkout_inputs(restore=None):
    restore = restore or {}
    # The selector excludes assessment files (which contain this digest) and plans.
    # Hash only tracked files, never private settings or the contents of an untracked tree.
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--", ".", ":(exclude)plans", ":(exclude)reviews"], cwd=ROOT
    ).split(b"\0")
    accum = hashlib.sha256()
    folders = Counter()
    for encoded in sorted(n for n in names if n):
        filename = encoded.decode("utf-8")
        path = ROOT / filename
        assert path.is_file() and not path.is_symlink() and path.resolve() == path, filename
        assert filename.split("/", 1)[0] not in ("reviews", "plans")
        content = (
            bytes.fromhex(restore[filename])
            if filename in restore
            else hashlib.sha256(path.read_bytes()).digest()
        )
        accum.update(encoded + b"\0" + content)
        folders[filename.split("/", 1)[0] if "/" in filename else "(root)"] += 1
    return dict(files=sum(folders.values()), sha256=accum.hexdigest(), groups=dict(sorted(folders.items())))


def prior_sources():
    """Reconstruct the six scoped-query modules from before the optimization, in memory."""
    result = {}
    allowed = {"graph", "agent_context", "context", "relations", "py_links", "services"}
    for row in read("prior_readers"):
        path = row["file"]
        assert path in {f"contextvoyage/{name}.py" for name in allowed} and path not in result
        current = (ROOT / path).read_bytes()
        assert digest(current) == row["candidate"]
        lines = current.decode("utf-8").splitlines()
        end = len(lines)
        for change in reversed(row["prior_lines"]):
            start = change["start"]
            stop = start + change["count"]
            assert 0 <= start <= stop <= end
            lines[start:stop] = change["restore"]
            end = start
        result[path] = ("\n".join(lines) + "\n").encode("utf-8")
        assert digest(result[path]) == row["before"]
    assert len(result) == len(allowed)
    return result


def check_build(previous, current, paths, restore, check_tree):
    """Walk one build back, checking each recorded input before restoring its earlier digest."""
    candidate = current["candidate"]
    assert candidate["files"] == previous["candidate"]["files"]
    assert candidate["groups"] == previous["candidate"]["groups"]
    assert candidate["sha256"] != previous["candidate"]["sha256"]
    assert re.fullmatch("[a-f0-9]{64}", candidate["sha256"])
    changed = current["changed"]
    assert set(changed) == paths
    if check_tree:
        assert checkout_inputs(restore) == candidate, f"Unexpected inputs for {current['version']}"
    for path, hashes in changed.items():
        assert set(hashes) == {"before", "after"} and hashes["before"] != hashes["after"]
        assert all(re.fullmatch("[a-f0-9]{64}", sha) for sha in hashes.values())
        if check_tree or path in restore:
            actual = restore.get(path) or digest((ROOT / path).read_bytes())
            assert actual == hashes["after"], path
        restore[path] = hashes["before"]

    metadata = f"contextvoyage-{current['version']}.dist-info/"
    modules = {p for p in paths if p.startswith("contextvoyage/")}
    sources = paths - {".github/workflows/test.yml"}
    assert current["changed_entries"] == dict(
        wheel=sorted([*modules, metadata + "METADATA", metadata + "RECORD"]),
        source=sorted([*sources, "PKG-INFO", "contextvoyage.egg-info/PKG-INFO"]),
    )
    for kind in ("wheel", "source"):
        archive = current["local_build"][kind]
        old = previous["local_build"][kind]
        assert archive["name"] == old["name"].replace(previous["version"], current["version"])
        assert archive["entries"] == old["entries"] and archive["size"] > 0
        assert re.fullmatch("[a-f0-9]{64}", archive["sha256"]) and archive["sha256"] != old["sha256"]


def release_retest(stamp, check_tree):
    """Retain the original study identities across the compiler correction and CI change."""
    from contextvoyage import __version__

    release, publication = read("release"), read("publication")
    assert publication["version"] == __version__ == "1.1.88"
    assert publication["from_commit"] == "d8f5de794cc7d595a6563a602c673528c241d624"
    assert release["version"] == "1.1.87"
    assert release["from_commit"] == "a698bccfdf2128a6322b9833ef5ef9140908a4d6"
    common = {
        "contextvoyage/__init__.py",
        "deploy/helm/contextvoyage/Chart.yaml",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
    }
    kotlin = {
        "contextvoyage/kotlin_analysis.py",
        "contextvoyage/onboarding.py",
        "tests/test_kotlin_calls.py",
        "GUIDE.md",
        "SECURITY.md",
        "architecture/COMPILER.md",
        "setup.md",
    }
    restore = {}
    check_build(release, publication, common | {".github/workflows/test.yml"}, restore, check_tree)
    check_build(stamp, release, common | kotlin, restore, check_tree)
    if check_tree:
        assert checkout_inputs(restore) == stamp["candidate"], "Unexpected change since the first candidate"
    return publication["candidate"]["sha256"], restore


def replay_digests(version):
    """Describe the expected outputs for the unchanged workflows, without timing fields."""
    callers = read("callers")
    clients = read("interfaces")
    paths = read("paths")["verification"]
    reference = dict(
        matrix=callers["matrix"],
        syntax=callers["syntax"],
        runtime=callers["runtime"],
        languages=[dict(r, version=version) for r in callers["installed"]],
        upgrade=clients["upgrades"][-1],
        python=clients["python"],
        node=clients["node"],
        **clients["installed"],
        **read("inputs")["client_checks"],
        selection=read("selection")["verification"]["preflight"],
        paths=paths["preflight"],
        examples=paths["installed_examples"],
        joins=read("topic-joins"),
    )
    return {name: digest(json.dumps(result, sort_keys=True).encode()) for name, result in reference.items()}


def check_browser_retest(browser):
    for name, count in {
        "site": 102,
        "portal": 6,
        "dashboard": 11,
        "report_chrome": 4,
        "report_webkit": 4,
    }.items():
        batch = browser[name]
        assert batch["scans"] == count and batch["violations"] == 0
        assert set(batch["manual"]) <= {"color-contrast", "video-caption"}
        assert all(0 < v <= count for v in batch["manual"].values())
    assert browser["diagrams"]["labels"] == 530 and not browser["diagrams"]["missing"]
    assert browser["diagrams"]["minimum"] >= 4.5
    first = browser["first_use"]
    assert first["offline"] and first["scripted"] and first["verified_copy"] and first["no_agent_configured"]
    assert first["caller"] == "orders/tests/test_cancel.py:4"
    assert first["first_subscriber"] == "shipping/listener.py:1"
    assert first["added_subscriber"] == "warehouse/release.py:1"
    assert first["visible_consumers"] == [1, 2, 0, None] and first["previous_on_removal"] == 2


def retest():
    release = read("release")
    assert release["replays"] == replay_digests(release["version"])
    assert (
        release["homebrew_bottle_sha256"]
        == "33abb03f1d993d6a5584f2f0b83a7ccac7189adcb07707b7d5e499a2f083b329"
    )
    assert release["coverage"] == 90
    check_browser_retest(release["browser"])
    assert set(release["core"]) == {"3.9.6", "3.13.7"}
    for version, run in release["core"].items():
        assert run["total"] == run["passed"] + run["skipped"] == 1403
        assert run["passed"] == (929 if version == "3.9.6" else 930)
    assert release["focused"] == {"standalone_2.2.21": 79, "homebrew_2.5.0": 79}
    suites = release["expanded"]
    assert set(suites) == {"macos", "linux"}
    for os, row in suites.items():
        assert row["total"] == row["passed"] + sum(row["skips"].values()) == 1403
        assert row["passed"] == (1403 if os == "macos" else 1389)
        assert all(v > 0 for v in row["skips"].values())
    repeat = release["teams"]
    assert len(repeat) == 4
    cases = [(store, attempts) for attempts in (256, 1024) for store in ("sqlite", "postgresql")]
    assert sum(live(r, store, n) for r, (store, n) in zip(repeat, cases)) == 2728
    assert set(release["fixed"]) == {"mixed", "sites", "explore"}
    for key, row in release["fixed"].items():
        assert verify_waves(row, key, sustained=False)
    return (
        "v1.1.87 retest · 1,403 macOS passes, 1,389 Linux passes and 14 skips, "
        "two Kotlin layouts, 44 private comparisons and 4,950 audited requests"
    )


def outcome_digest(data):
    """Compare the complete decisions, including grants and audit counts, independently of timings."""

    def normalize(item):
        if isinstance(item, list):
            return [normalize(x) for x in item]
        if isinstance(item, dict):
            return {k: normalize(v) for k, v in item.items() if k != "ms" and not k.endswith("_ms")}
        return item

    return digest(json.dumps(normalize(data), sort_keys=True).encode())


def publication_checks():
    build, previous = read("publication"), read("release")
    runs = build["macos_runs_87"]
    assert [r["job"] for r in runs] == [165181091990, 165189511247]
    for row in runs:
        assert row["result"] == "cancelled" and row["tests"] == 1403
        assert row["core_skips"] == 477 and row["expanded_skips"] == 14
        assert 1100 < row["core_s"] + row["expanded_s"] < 1200
    assert [row["coverage"] for row in runs] == [None, 89]
    assert build["replays"] == replay_digests(build["version"])
    for key in ("core", "expanded"):
        assert build[key] == previous[key]
    assert build["python314"] == dict(total=1403, passed=929, skipped=474)
    assert build["coverage"] >= 80
    check_browser_retest(build["browser"])
    assert build["boundary"] == outcome_digest(previous["boundary"])
    assert len(build["teams"]) == len(previous["teams"]) == 4
    for trial, baseline in zip(build["teams"], previous["teams"]):
        assert trial["outcomes"] == outcome_digest(baseline)
        assert trial["store"] == baseline["store"] and trial["attempts"] == baseline["load"]["attempts"]
        assert 0 < trial["p95_ms"] <= 2000 and 0 < trial["developer_ms"] <= 10000
        assert 0 < trial["restore_ms"] <= 120000
    assert set(build["fixed"]) == {"mixed", "sites", "explore"}
    for key, row in build["fixed"].items():
        assert verify_waves(row, key, sustained=False)
    return "v1.1.88 · 18 matching replays, 44 private comparisons and 4,950 audited requests"


def tree(check_tree):
    stamp = read("inputs")
    assert stamp["version"] == "1.1.86" and stamp["previous"] == "0ed42cf4f17dae4b141e41f97bfb417eb569864f"
    assert stamp["candidate"]["files"] == sum(stamp["candidate"]["groups"].values()) == 774
    sizes = {k: v["count"] for k, v in read("interfaces")["compat85"]["profiles_after"].items()}
    assert stamp["rollout"] == dict(top_level_names=65, nested=22, profiles=sizes)
    for kind, entries in (("wheel", 187), ("source", 760)):
        archive = stamp["local_build"][kind]
        assert archive["entries"] == entries and archive["size"] > 0
        assert re.fullmatch("[0-9a-f]{64}", archive["sha256"])
    assert set(stamp["client_checks"]) == {"repeat", "editor", "choices", "forms", "scope"}
    for name, checks in stamp["client_checks"].items():
        assert checks == read(name)["preflight"]
    product, restore = release_retest(stamp, check_tree)
    if check_tree:
        # Study fingerprints still refer to the first candidate.
        for name, prior in (("repeat", prior_sources()), ("editor", {})):
            proof = read(name)["run"]["frozen_inputs"]
            for filename, target in proof.items():
                assert re.fullmatch(r"(?:contextvoyage|benchmarks)/[a-zA-Z0-9_/]+\.(?:py|md)", filename)
                actual = restore.get(filename) or digest(
                    prior.get(filename) or (ROOT / filename).read_bytes()
                )
                assert actual == target, filename
    return product


def teams():
    combinations = read("topic-joins")
    assert combinations == runpy.run_path(str(HERE / "replay_topics.py"))["run"]()
    assert combinations["1"]["counts"] == dict(no_topic_sites=1, compared=48)
    for grant in ("2", "3"):
        assert combinations[grant]["counts"] == dict(no_topic_sites=1, compared=1935, ambiguous_publisher=465)
    report = read("teams")
    first = report["development"]
    assert [v["clients"] for v in first] == [9, 9, 9, 11]
    assert [v["load"]["attempts"] for v in first] == [32, 256, 256, 256]
    assert [v["passed"] for v in first] == [False, True, True, True]
    assert first[0]["checks"] == dict(responses=False, cli=True, sync=True, restore=True)
    prior = report["earlier"]
    assert prior["compose_failure"] == "snapshot_changed"
    assert prior["after_fix"] == report["compose"]
    assert len(prior["installed"]) == 4
    assert (
        sum(
            live(row, store, attempts)
            for row, (attempts, store) in zip(
                prior["installed"], [(n, s) for n in (256, 1024) for s in ("sqlite", "postgresql")]
            )
        )
        == 2728
    )
    assert len(report["installed"]) == 4
    trials = iter(report["installed"])
    decisions = 0
    for attempts in (256, 1024):
        for store in ("sqlite", "postgresql"):
            decisions += live(next(trials), store, attempts)
    cap = report["boundary"]

    def without_times(boundary):
        data = dict(boundary)
        assert data.pop("first_ms") > 0
        data["checks"] = [{k: v for k, v in r.items() if k != "review_ms"} for r in data["checks"]]
        return data

    assert without_times(prior["boundary"]) == without_times(cap)
    assert without_times(read("release")["boundary"]) == without_times(cap)
    assert cap["sites"] == 2000 and 0 < cap["serialized_bytes"] <= 1048576
    assert set(cap["generated"]) == {"java", "js", "kt", "go", "py", "ts"}
    assert sum(cap["generated"].values()) == 1997 and min(cap["generated"].values()) == 332
    assert [(r["version"], r["grant"], r["previous_expected"], r["links_after"]) for r in cap["checks"]] == [
        (1, 3, 1999, 0),
        (1, 2, 1000, 0),
        (1, 1, 0, 0),
        (2, 3, 2000, None),
        (2, 2, 1000, 0),
    ]
    for r in cap["checks"]:
        outcome = "local_only" if r["links_after"] is None else "compared"
        assert (
            r["review_ms"] > 0 and r["outcome"] == outcome and r["saved_unchanged"] and r["checked_out"] == 1
        )
    assert cap["audit"]["outcomes"] == {"ok": 9, "error": 2} and audit_decisions(cap["audit"]) == 11
    pilot = report["compose"]
    assert pilot["gateway"] == "contextvoyage 1.1.86"
    assert pilot["disabled"] == pilot["rollback"] == dict(live_portal=True, download=False, topics=False)
    assert pilot["sdk"]["transport"] == "MCP over HTTPS"
    assert [(r["tools"], r["dependencies"]) for r in pilot["sdk"]["rows"]] == [(45, 2), (45, 0)]
    allowed = pilot["enabled"]
    assert allowed["cross_grant_pin_rejected"] and allowed["anonymous_rejected"]
    assert [(r["authorized"], r["published_citations"], r["local"]) for r in allowed["rows"]] == [
        (3, 2, 0),
        (1, 0, 0),
    ]
    topics = pilot["topics"]
    assert topics["transport"] == "HTTPS" and topics["missing_scope_rejected"]
    assert [(r["authorized"], r["previous"], r["proposed"]) for r in topics["rows"]] == [(3, 2, 0), (1, 0, 0)]
    assert pilot["audits"] == {
        "registry.ok": 4,
        "published_evidence.denied": 3,
        "topic_snapshot.denied": 3,
        "published_evidence.ok": 2,
        "published_evidence.error": 1,
        "topic_snapshot.ok": 4,
    }
    return f"{decisions:,} HTTPS decisions including four withheld, 4,851 topic combinations, six subscriber languages, Compose rollback"


def kubernetes():
    """Independently count the checks performed across the Helm revisions and the restart."""
    recorded = read("kubernetes")
    assert recorded["nodes"] == 1 and recorded["cluster"] == "v1.37.0"
    assert recorded["kind"] == "v0.33.0" and recorded["helm"] == "v4.2.3"
    assert recorded["kubectl"] == "v1.36.1" and recorded["postgres"].startswith("16.")
    for name in ("verify_full", "non_superuser", "persistent_volume", "query_pod_replaced", "cleanup"):
        assert recorded[name] is True
    old, new = "1.1.85", "1.1.86"
    steps = recorded["versions"]
    assert [(s["operation"], s["version"], s["mode"]) for s in steps] == [
        ("install", old, "init"),
        ("upgrade", old, "disabled"),
        ("upgrade", new, "disabled"),
        ("upgrade", new, "topics"),
        ("restart", new, "topics"),
        ("rollback", new, "disabled"),
        ("rollback", old, "disabled"),
        ("upgrade", new, "enabled"),
        ("upgrade", new, "disabled"),
    ]
    assert [s["version"] for s in steps if s["operation"] != "restart"] == recorded["revisions"]
    comparison = read("teams")["compose"]
    expected = Counter()
    for step in steps:
        assert step["restarts"] == 0 and step["directory"] and step["tools"] == 45
        assert step["dependencies"] == [2, 0]
        if step["operation"] != "restart":
            assert 0 < step["ready_seconds"]
        mode = step["mode"]
        if mode == "init":
            assert "review" not in step
            continue
        review = dict(comparison[mode])
        if mode == "disabled":
            expected.update(["registry.ok", "published_evidence.denied"])
            if step["version"] == old:
                del review["topics"]
            else:
                expected["topic_snapshot.denied"] += 1
        elif mode == "topics":
            expected["topic_snapshot.denied"] += 1
            expected["topic_snapshot.ok"] += 2 * len(review["rows"])
        else:
            expected.update(["published_evidence.denied", "published_evidence.error"])
            expected["registry.ok"] += len(review["rows"])
            expected["published_evidence.ok"] += len(review["rows"])
        assert step["review"] == review
    change = recorded["revocation"]
    assert change["prior"] == 200 and change["after"] == 403 and change["unrelated_grant_ok"]
    assert change["allowed_reads"] >= 1 and change["denied_reads"] == 2 and change["seconds"] >= 0
    expected["topic_snapshot.ok"] += change["allowed_reads"]
    expected["topic_snapshot.denied"] += change["denied_reads"]
    assert recorded["review_audits"] == dict(expected)
    outage = recorded["interruption"]
    assert outage["max_age"] == 50 and outage["restarts"] == 0
    assert 0 < outage["ingest_unready"] <= outage["query_unready"] and outage["ready_again"] > 0
    return f"One Kubernetes node, eight Helm revisions and {sum(expected.values())} review audit records"


def check_lookup(pair, n):
    assert pair["count"] == n
    a, b = pair["ordinary"], pair["compact"]
    for item in (a, b):
        assert 0 < item["p50_us"] <= item["p95_us"]
    delta = 100 * (b["p95_us"] / a["p95_us"] - 1)
    assert pair["delta_p95_percent"] == round(delta, 3)
    return b["p95_us"] <= a["p95_us"] * 1.1


def replica(report, size):
    assert report["files"] == size and report["older_verified"]
    work = report["workload"]
    plain, packed = [report["builds"][key] for key in ("ordinary", "compact")]
    assert 0 < packed["bytes"] < plain["bytes"]
    assert min(plain["publish_ms"], packed["publish_ms"]) > 0
    saving = 100 * (1 - packed["bytes"] / plain["bytes"])
    assert report["saving_percent"] == round(saving, 3)
    scopes = ("unscoped", "folder", "nested")
    parity = report["parity"]
    assert set(parity) == {*scopes, "missing"} == set(report["setup_ms"])
    for name, proof in parity.items():
        assert proof["tool_responses"] == 4 + int(work == "regions") - int(name == "missing")
        assert proof["rank_checks"] == 10
        assert min(report["setup_ms"][name].values()) >= 0
    assert (
        parity["unscoped"]["word_rows"]
        > parity["folder"]["word_rows"]
        > parity["nested"]["word_rows"]
        > parity["missing"]["word_rows"]
        == 0
    )
    cases = report["cases"]
    assert set(cases) == {s + "_" + kind for s in scopes for kind in ("common", "rare", "mixed")}
    failures = []
    for key, row in cases.items():
        passed = check_lookup(row, 1000 if key.endswith("_rare") else 150)
        assert row["passed"] is passed
        if not passed:
            failures.append(key)
    assert failures == report["failed_latency"]
    assert report["passed"] == (not failures and saving >= 20)
    assert set(report["first_search"]) == set(scopes)
    new_connections = sum(check_lookup(report["first_search"][scope], 30) for scope in scopes)
    return saving >= 20, len(cases) - len(failures), new_connections


def refresh(data, retained):
    assert data["files"] == 100000 and data["folders"] == 25 and data["repeats"] == 5
    assert data["retained"] is retained and not data.get("fresh_databases")
    steps = data["steps"]
    assert [r["count"] for r in steps] == [100000, 0] + [1, 10, 100] * 5
    for idx, row in enumerate(steps):
        count = row["count"]
        n = max(1, idx)
        code = (
            f'def fee_0(price):\n    """Calculate purchase fee for product 0."""\n'
            f"    return price * {n}\n\ndef buy_0(price):\n    return fee_0(price)\n"
        )
        expected = digest(code.encode())
        for key in ("baseline", "candidate"):
            arm = row[key]
            assert arm["reindexed"] == count
            assert min(arm["ms"], arm["cpu_ms"], arm["bytes"]) > 0 and arm["sampled_journal_bytes"] >= 0
            assert any(s[:3] == ["app0/unit0.py", 6, expected] for s in arm["sites"])
        assert row["baseline"]["sites"] == row["candidate"]["sites"]
    assert data["fresh"]["reindexed"] == 100000 and data["fresh"]["sites"] == steps[-1]["candidate"]["sites"]
    equal = data["equal_rows"]
    assert {"files", "bindings", "edges", "excerpts", "flows", "regions", "words", "concepts"} <= equal.keys()
    assert equal == dict(
        files=100000,
        bindings=800000,
        edges=500000,
        excerpts=400000,
        flows=200000,
        regions=200000,
        words=2399600,
        concepts=0,
        **({"source_chunks": 100000} if retained else {}),
    )
    assert (equal.get("source_chunks", 0) > 0) == retained
    for metric in ("ms", "cpu_ms"):
        for count in (1, 10, 100):
            rows = [r for r in steps[2:] if r["count"] == count]
            measured = data["median_" + metric][str(count)]
            for key in ("baseline", "candidate"):
                assert measured[key] == median(r[key][metric] for r in rows)
            delta = 100 * (1 - measured["candidate"] / measured["baseline"])
            assert measured["reduction_percent"] == round(delta, 2)
    p = data["median_ms"]["1"]
    return p["candidate"] * 2 <= p["baseline"]


def ranking():
    # Recompute the expected top six from the generator, without either SQL implementation.
    replay = runpy.run_path(str(HERE / "replay_ranking.py"))
    data = read("ranking")
    assert len(data) == 2
    for version, result in enumerate(data, 1):
        rows, grants, queries = replay["examples"](version)
        assert result["postings"] == len(rows) and result["generation"] == version
        assert result["grants"] == len(grants) == 30 and result["queries"] == len(queries) == 24
        expected = hashlib.sha256()
        empty = 0
        for grant in grants:
            visible = [row for row in rows if not grant or any(row[0].startswith(p + "/") for p in grant)]
            for terms in queries:
                ranked = replay["rank"](visible, set(terms))
                expected.update(json.dumps([grant, " ".join(terms), ranked]).encode() + b"\n")
                empty += int(not ranked)
        assert (
            result["ordinary"]
            == result["compact"]
            == dict(reads=720, empty=empty, answers_sha256=expected.hexdigest())
        )
    return "1,440 lexical rankings per layout checked against Python"


def storage():
    data = read("storage")
    trials = data["replicas"]
    assert [(t["files"], t["workload"]) for t in trials] == [
        (size, work) for size in (3000, 10000) for work in ("graph", "regions", "contracts")
    ]
    stats = [replica(r, r["files"]) for r in trials]
    passes, warm, new = zip(*stats)
    refreshed = [refresh(r, retained) for r, retained in zip(data["refresh"], [False, True])]
    assert len(data["refresh"]) == 2
    # At least two of the same three workloads must qualify at both sizes.
    eligible = (
        sum(a and b for a, b in zip(passes[:3], passes[3:])) >= 2 and sum(warm) == 54 and all(refreshed)
    )
    return (
        eligible,
        f"{sum(passes)}/6 size targets, {sum(warm)}/54 warm, {sum(new)}/18 new readers, {sum(refreshed)}/2 refresh targets",
    )


def previous_release():
    """Corroborate the comparisons against the immediate predecessor, without scoring them."""
    data = read("previous")
    assert data["previous"] == read("inputs")["previous"]
    assert data["original"] == "6e363ea9faefbf9de9ca36b3206d633dd726783b"
    scored = read("storage")["refresh"]
    assert len(data["refresh"]) == len(scored) == 2
    for trial, earlier in zip(data["refresh"], scored):
        refresh(trial, earlier["retained"])
        assert trial["equal_rows"] == earlier["equal_rows"]
    cli = data["managed"]
    assert cli["every_digest_checked"] and cli["selective_refresh_isolated"]
    assert (cli["files"], cli["checkouts"], cli["repeats"]) == (2000, 4, 5)
    steps = cli["steps"]
    actions = ["unchanged", "edit", "selected", "catchup"]
    assert [r["action"] for r in steps] == ["init"] + actions * 5
    for arm in [cli["fresh"]] + [s[k] for s in steps for k in ("baseline", "candidate")]:
        assert arm["files"] == 2000 and arm["caller"] == "app0/unit0.py:5"
        assert arm["ms"] > 0 and arm["bytes"] > 0
    assert cli["equal_rows"]["history"] == cli["equal_rows"]["files"] == 2000
    assert cli["equal_rows"]["source_chunks"] >= 2000
    assert set(cli["median_ms"]) == set(actions)
    for action in actions:
        stats = cli["median_ms"][action]
        for key in ("baseline", "candidate"):
            assert stats[key] == median(s[key]["ms"] for s in steps if s["action"] == action)
        assert stats["reduction_percent"] == round(100 * (1 - stats["candidate"] / stats["baseline"]), 2)
    return "Compared v1.1.85 separately on 30 paired standalone edits and 20 paired CLI refreshes"


def first_builds():
    trials = read("first-builds")
    prior = read("previous")["refresh"]
    assert len(trials) == len(prior) == 2
    for report, series in zip(trials, prior):
        assert report["retained"] == series["retained"]
        assert report["fresh_databases"] and report["instrumented"] is False
        assert report["files"] == 100000 and report["folders"] == 25 and report["repeats"] == 6
        steps = report["steps"]
        assert [r["first"] for r in steps] == ["baseline", "candidate"] * 3
        assert all(
            r[r["first"]]["ms"] < r["candidate" if r["first"] == "baseline" else "baseline"]["ms"]
            for r in steps
        )
        first = series["steps"][0]["candidate"]
        for which in ("baseline", "candidate"):
            for result in steps:
                arm = result[which]
                assert arm["sites"] == first["sites"] and arm["reindexed"] == 100000
                assert arm["edges"] == 500000 and arm["bytes"] > 0
                assert min(arm["ms"], arm["cpu_ms"]) > 0
            for metric in ("ms", "cpu_ms"):
                assert report["median_" + metric][which] == median(r[which][metric] for r in steps)
    return "12 fresh-database pairs against v1.1.85 checked separately"


def scoped_readers(data):
    for report in data:
        assert report["teams"] == 55 and report["files"] == 1540
        assert report["pairs"] == 1320 and report["statuses"] == dict(
            matched=770, ambiguous=110, no_visible_matches=330, incomplete=110
        )
        expected = {
            scope + "_" + task
            for scope in ("folder", "nested", "missing")
            for task in ("subscriber", "action", "caller", "sites")
        }
        assert set(report["cases"]) == expected
        for value in report["cases"].values():
            assert set(value) == {"general", "specialized"}
            for pair in value.values():
                assert pair["n"] == 110 and 0 < pair["p50_ms"] <= pair["p95_ms"]


def verify_waves(trial, mode, *, sustained, interrupted=False):
    assert trial["mode"] == mode and re.fullmatch("[0-9a-f]{64}", trial["record_sha256"])
    n = trial["waves"]
    series = trial["wave_p95_ms"]
    assert len(series) == n and min(series) > 0
    assert trial["worst_wave_p95_ms"] == max(series) <= trial["max_request_ms"]
    assert 0 < trial["median_wave_p50_ms"] <= median(series)
    assert max(series) <= trial["worst_wave_p99_ms"] <= trial["max_request_ms"]
    assert trial["median_wave_p95_ms"] == median(series)
    assert trial["over_limit"] == sum(t >= 2000 for t in series)
    assert trial["max_wave_s"] * 1000 + 1 >= trial["max_request_ms"]
    assert trial["denials_in_completed_waves"] == n * 55
    if interrupted:
        assert trial["failure"] == "socket_timeout" and n == 14 and trial["audit"] is None
        return False
    assert "failure" not in trial
    log = trial["audit"]
    assert log["audited_subjects"] == 550 and log["verified_requests"] == 550 * n
    assert log["denied"] == n * 55
    if sustained:
        assert trial["elapsed_s"] >= 14400 and log["renewals"] >= 4
        return n >= 200 and max(series) < 2000
    assert n == 3 and log["renewals"] == 0
    return max(series) < 2000


def gateway():
    data = read("gateway")
    assert data["settings"] == dict(
        users=550, clients=16, workers=16, teams=55, extra=10, rotate_grants=True, synchronize=True
    )
    background = data["background"]
    assert set(background) == {"early_sites", "wheel_sites", "before_explore", "optimized_explore"}
    comparison = {}
    for name, run in background.items():
        comparison[name] = verify_waves(
            run, name.split("_")[-1], sustained=True, interrupted=name == "before_explore"
        )
    assert comparison == dict(
        early_sites=False, wheel_sites=True, before_explore=False, optimized_explore=False
    )
    fixed = data["fixed"]
    assert set(fixed) == {"mixed", "sites", "explore"}
    for key, run in fixed.items():
        assert verify_waves(run, key, sustained=False)
    dedicated = data["dedicated"]
    assert set(dedicated) == {"sites", "explore"}
    assert abs(data["stagger_seconds"] - 30) < 1
    eligible = [verify_waves(run, key, sustained=True) for key, run in dedicated.items()]
    assert len(data["readers"]) == 2
    scoped_readers(data["readers"])
    count = sum(row["audit"]["verified_requests"] for row in dedicated.values())
    denials = sum(row["audit"]["denied"] for row in dedicated.values())
    return all(eligible), f"{count:,} local gateway requests on dedicated runs, {denials:,} expected denials"


def verification():
    data = read("verification")
    suites = data["suites"]
    expected = {
        "expanded": ("3.13.7", 1401, 0),
        "linux_sdist": ("3.13.18", 1401, 14),
        "minimum": ("3.9.6", 1401, 474),
        "core_sdist": ("3.13.7", 1401, 473),
        "postgres": ("3.13.7", 47, 0),
        "chart": ("3.13.7", 3, 0),
    }
    assert set(expected) == set(suites)
    for key, (python, n, skip) in expected.items():
        suite = suites[key]
        assert suite["python"] == python
        assert suite["run"] == n and suite["skipped"] == skip
        assert suite["passed"] == n - skip and suite["elapsed"] > 0
        assert suite["failures"] == suite["errors"] == 0
    checks = data["release_checks"]
    assert checks == dict(automation=9, mypy=15, editor_unit=8, helm_lint=True, linux_kotlin=True)
    coverage = data["coverage"]
    assert coverage["TOTAL"] == dict(statements=31027, missed=3131, percent=90)
    for row in coverage.values():
        assert 0 <= row["missed"] <= row["statements"]
        assert row["percent"] == round(100 * (1 - row["missed"] / row["statements"]))
    assert data["browsers"] == dict.fromkeys(
        ["Chrome", "WebKit", "Firefox Linux"], dict(pages=51, diagram_count=15, problems=0)
    )
    assert data["search_entries"] == 880 and data["commerce_images"] == 14
    assert data["compiled_widths"] == [320, 380, 390, 1350] and data["compiled_modes"] == ["syntax", "kotlin"]
    start = data["first_use"]
    assert all(start[k] for k in ("verified_copy", "no_agent_configured", "scripted", "offline"))
    assert (
        start["caller"] == "orders/tests/test_cancel.py:4"
        and start["first_subscriber"] == "shipping/listener.py:1"
    )
    assert start["added_subscriber"] == "warehouse/release.py:1"
    assert start["visible_consumers"] == [1, 2, 0, None] and start["previous_on_removal"] == 2
    commands = ["install", "sample", "select", "doctor", "subscriber"]
    assert start["first_ms"] == round(sum(start["times_ms"][key] for key in commands), 2)
    assert min(start["times_ms"].values()) > 0
    editor = data["vscode"]
    assert editor["extension"] == "0.2.0" and editor["version"] == "1.151.1"
    assert editor["subscriber"] == start["first_subscriber"]
    assert all(editor[k] for k in ("unsaved", "scope", "staged_multi_root", "missing_cli"))
    pilot = data["offline_review"]
    assert pilot["checkout_count"] == 1 and pilot["published_count"] == 3 and pilot["audit_count"] == 15
    assert all(
        pilot[k]
        for k in (
            "no_private_publications",
            "disabled_by_default",
            "old_scope_pin_rejected",
            "fresh_export_denied_after_revocation",
            "local_index_unchanged",
        )
    )
    rows = pilot["rows"]
    assert len(rows) == 9 and all(row["offline"] for row in rows)
    assert [r["exact_citations"] for r in rows] == [2, 1, 0, 1, 1, 1, 1, 1, 1]
    assert rows[4]["partial"] and rows[4]["summary"] == "UNKNOWN"
    assert rows[5]["removed"] and rows[6]["removed"] and rows[6]["mode"] == "staged"
    assert rows[7]["status"] == "different_base" and rows[7]["summary"] == "UNKNOWN"
    assert rows[8]["status"] == "matched_base"
    browser = pilot["browser"]
    assert browser == dict(
        visible=[2, 1, 0],
        private=0,
        portal_calls=["registry", "published_evidence"] * 3,
        local_requests_only=True,
    )
    accessibility(data)
    return "1,401/1,401 expanded, three browsers, 119 accessibility scans, one extension host"


def accessibility(data):
    private = read("private-contrast")
    assert [(r["surface"], r["width"], r["tag"]) for r in private] == [
        ("dashboard-partial-review", 390, "TEXTAREA"),
        ("dashboard-published-callers", 1350, "TEXTAREA"),
        ("dashboard-published-callers", 390, "TEXTAREA"),
        ("portal-citation", 1250, "PRE"),
    ]

    def luminance(rgb):
        def linear(channel):
            v = int(channel) / 255
            assert 0 <= v <= 1
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

        parts = re.fullmatch(r"rgb\((\d+), (\d+), (\d+)\)", rgb).groups()
        return sum(a * linear(b) for a, b in zip((0.2126, 0.7152, 0.0722), parts))

    for item in private:
        a, b = sorted(luminance(item[key]) for key in ("ink", "back"))
        assert item["contrast"] == math.floor(1000 * (b + 0.05) / (a + 0.05)) / 1000 >= 4.5
    reports = data["axe"]["reports"]
    assert data["axe"]["version"] == "4.10.3"
    assert set(reports) == {"site-accessibility", "dashboard", "portal"}
    check_nodes = Counter()
    manual = Counter()
    for key, n in zip(["site-accessibility", "dashboard", "portal"], [102, 11, 6]):
        trial = reports[key]
        assert trial["states"] == sum(trial["widths"].values()) == n
        assert trial["passes"] > n and trial["violations"] == 0
        assert trial["unique"] == n - int(key == "dashboard")
        check_nodes.update(trial["nodes"])
        manual.update(trial["manual"])
    assert reports["site-accessibility"]["widths"] == {"360": 51, "1366": 51}
    assert check_nodes == {"color-contrast": 633, "video-caption": 2}
    assert manual == {"color-contrast": 33, "video-caption": 2}
    assert data["walkthrough"] == [dict(codec_name="h264", codec_type="video", duration="48.000000")]
    diagrams = data["diagrams"]
    expected = {(d["file"], d["n"]) for d in diagrams}
    assert len(expected) == 16 and len(diagrams) == 32
    assert {(d["width"], d["file"], d["n"]) for d in diagrams} == {
        (width, file, i) for width in (1366, 360) for file, i in expected
    }
    assert all(0 < row["labels"] <= row["pixels"] and row["missing"] == 0 for row in diagrams)
    assert min(row["minimum"] for row in diagrams) == 4.506
    assert sum(row["labels"] for row in diagrams) == 530 and sum(row["pixels"] for row in diagrams) == 188709
    speech = data["simulator"]
    assert speech["simulator"] == "@guidepup/virtual-screen-reader" and speech["width"] == 360
    assert [(r["id"], r["citations"], r["result"]) for r in speech["rows"]] == [
        ("caller", 2, "calls"),
        ("event", 4, "0 current consumers"),
        ("event", 4, "unknown current consumers"),
        ("subscribers", 2, "2 visible subscribers"),
        ("subscribers", 1, "1 visible subscriber"),
    ]
    assert [r["first"] for r in speech["rows"]] == ["orders/tests/test_cancel.py:4"] + [
        "orders/api.py:3"
    ] * 2 + ["shipping/listener.py:1"] * 2


def scores_from_markdown(path, previous_column, grade_column, points_column):
    """Use the grades printed in the report, including both previous assessments."""
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| "):
            continue
        fields = [item.strip() for item in line.strip("|").split("|")]
        if len(fields) < 6 or not fields[1].isdigit():
            continue
        name = re.sub(r"^\[(.*?)\]\(.*\)$", r"\1", fields[0])
        weight = int(fields[1])
        grade = Decimal(fields[grade_column])
        previous = Decimal(fields[previous_column]) if previous_column else None
        points = Decimal(fields[points_column])
        assert 0 < weight <= 100 and name not in rows
        assert 0 <= grade <= 5 and grade * 2 == int(grade * 2)
        assert Decimal(weight) * grade / 5 == points, name
        rows[name] = (weight, previous, grade, points)
    assert len(rows) == 11 and sum(row[0] for row in rows.values()) == 100, path.name
    return rows


def check_references(html, rows):
    """Check targets in the offline review and each of the companion guides."""
    links = [("review.html", url) for url in re.findall(r'<a[^>]+href="([^"]+)"', html)]
    links.extend(("review.html", r["href"]) for r in rows)
    for file in ("README.md", "results.md", "agent-results.md", "roadmap.md", "plan.md", "editor.md"):
        document = (HERE / file).read_text(encoding="utf-8")
        for url in re.findall(r"\[[^]\n]+\]\(([^)\s]+)\)", document):
            if not url.startswith("https://"):
                links.append((file, url))
    for file, link in links:
        path, _, anchor = link.partition("#")
        target = (HERE / (path or file)).resolve()
        assert ROOT in target.parents and target.is_file(), (file, link)
        if not anchor:
            continue
        source = target.read_text(encoding="utf-8")
        if target.suffix == ".md":
            headings = re.findall(r"^#{1,6} (.+)$", source, re.M)
            slugs = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
            assert anchor in slugs, (file, link)
        else:
            assert f'id="{anchor}"' in source, (file, link)
    return len(links)


def decision_pairs():
    """Project each recorded comparison into the reader, including every failing menu."""
    for name, arm in (
        ("discovery", None),
        ("repeat", None),
        ("choices", "sites"),
        ("forms", "form"),
        ("scope", "scoped"),
        ("editor", "review"),
        ("selection", "selector"),
        ("paths", "paths"),
    ):
        data = read(name)
        results = data["results"]

        def observation(key):
            r = results[key]
            values = {
                k: r[k]
                for k in ("passed", "controls_passed", "edits_supported", "median_tokens", "total_tokens")
            }
            if "model_calls" in r:
                values["model_calls"] = r["model_calls"]
            return dict(key=key, **values)

        def match(a, b, stats):
            return dict(
                left=observation(a),
                right=observation(b),
                count=results[a]["total"],
                gained=stats["gained"],
                lost=stats["lost"],
                interval=(results[a] if not arm else stats)["paired_interval"],
            )

        if not arm:
            pairs = [
                match(a, "native", results[a]["versus_native"])
                for a in ("explore", "cli", "skill", "review", "compact", "full", "both", "legacy")
            ]
        elif arm == "form":
            pairs = [match(arm, "native", data["form_vs_native"])]
        elif arm in ("selector", "paths"):
            pairs = [match(arm, key, pair) for key, pair in data["versus"].items()]
        else:
            pairs = [match(arm, key, pair) for key, pair in data[arm + "_vs"].items()]
        assert {p[side]["key"] for p in pairs for side in ("left", "right")} == set(results)
        yield dict(study=name, pairs=pairs)


def assessment(*, editor_met, performance_met, team_met):
    original = scores_from_markdown(ORIGINAL / "15-scorecard.md", None, 2, 3)
    last = scores_from_markdown(ORIGINAL / "implementation/README.md", 2, 3, 4)
    latest = scores_from_markdown(HERE / "README.md", 2, 3, 4)
    html = (HERE / "review.html").read_text(encoding="utf-8")
    blob = re.findall(r'<script type="application/json" id="criteria-data">(.*?)</script>', html, re.S)
    assert len(blob) == 1
    rows = json.loads(blob[0], object_pairs_hook=unique, parse_float=Decimal)
    assert list(original) == list(last) == list(latest) == [row["name"] for row in rows]
    # Grades are reviewer judgments. Only four dimensions were eligible to rise.
    # These checks bound the published judgment without assigning points to a test.
    supported = {
        "Code intelligence": True,
        "Coding agents": editor_met,
        "Performance and storage": performance_met,
        "Team scalability": team_met,
    }
    half = Decimal("0.5")
    for row in rows:
        name = row["name"]
        weight, previous, grade, _ = latest[name]
        assert weight == original[name][0] == last[name][0] == row["weight"]
        assert original[name][2] == last[name][1]
        assert last[name][2] == row["previous"] == previous
        assert row["grade"] == grade and row["note"].strip()
        assert grade <= previous + (half if supported.get(name) else 0), name
    before, previous, total = [sum(row[3] for row in record.values()) for record in (original, last, latest)]
    assert before == Decimal("69.6") and previous == Decimal("90.1")
    cap = sum(weight * min(grade, Decimal("4.5")) / 5 for weight, _, grade, _ in latest.values())
    prior_agent = total - latest["Coding agents"][3] + last["Coding agents"][3]
    text = (HERE / "README.md").read_text(encoding="utf-8")
    for points in (before, previous, total, cap, prior_agent):
        assert f"{points:.1f}/100" in text, points
    decisions = re.findall(r'<script type="application/json" id="decisions-data">(.*?)</script>', html, re.S)
    assert len(decisions) == 1
    assert json.loads(decisions[0], object_pairs_hook=unique) == list(decision_pairs())
    gateway_rows = re.findall(r'<script type="application/json" id="gateway-data">(.*?)</script>', html, re.S)
    assert len(gateway_rows) == 1
    traces = json.loads(gateway_rows[0], object_pairs_hook=unique)
    data = read("gateway")
    assert set(traces) == set(data["background"]) | set(data["dedicated"])
    for key, report in {**data["background"], **data["dedicated"]}.items():
        assert traces[key] == dict(p95=report["wave_p95_ms"], audit=report["audit"])
    scenarios = re.findall(r'<script type="application/json" id="examples-data">(.*?)</script>', html, re.S)
    assert len(scenarios) == 1
    cases = json.loads(scenarios[0], object_pairs_hook=unique)
    assert len(cases) == 11 and all(c["note"] and c["title"] for c in cases)
    for proof in read("teams")["installed"]:
        for trial, case in zip(proof["developers"]["trials"], cases):
            assert trial["case"] == case["key"]
            assert all(trial[k] == case[k] for k in ("local", "grant", "previous", "linked"))
    records = re.findall(r'<script type="application/json" id="replicas-data">(.*?)</script>', html, re.S)
    assert len(records) == 1
    comparisons = json.loads(records[0], object_pairs_hook=unique)
    assert len(comparisons) == 6
    for load, shown in zip(read("storage")["replicas"], comparisons):

        def pair(both, key):
            return [both[k][key] for k in ("ordinary", "compact")]

        assert (shown["files"], shown["work"]) == (load["files"], load["workload"])
        assert shown["bytes"] == pair(load["builds"], "bytes")
        assert shown["ms"] == pair(load["builds"], "publish_ms")
        assert set(shown["scopes"]) == {"unscoped", "folder", "nested"}
        for grant, readings in shown["scopes"].items():
            assert set(readings) == {"first", "rare", "mixed", "common"}
            for label, values in readings.items():
                lookup = (
                    load["first_search"][grant] if label == "first" else load["cases"][grant + "_" + label]
                )
                assert values == pair(lookup, "p95_us")
    count = check_references(html, rows)
    return (
        total,
        f"{total:.1f}/100, prior agent grade {prior_agent:.1f}, capped {cap:.1f}, {count} local review links",
    )


def score_threshold(value):
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("Use a score between 0 and 100") from exc
    if not number.is_finite() or not 0 <= number <= 100:
        raise argparse.ArgumentTypeError("Use a score between 0 and 100")
    return number


def main():
    if not __debug__:
        raise SystemExit("Run the checker with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-tree", action="store_true", help="Also compare the reviewed files in a full Git checkout"
    )
    parser.add_argument(
        "--at-least",
        type=score_threshold,
        metavar="SCORE",
        help="Fail if the weighted assessment is below SCORE, from 0 to 100",
    )
    args = parser.parse_args()
    print("Product digest", tree(args.check_tree))
    print(publication_checks())
    print(retest())
    print(callers())
    print(interfaces())
    print("v1.1.86 candidate ·", verification())
    print(ranking())
    print(previous_release())
    print(first_builds())
    ledger = runpy.run_path(str(HERE / "ledger.py"))
    logs = ledger["read"](HERE / "evidence" / "trials.csv")
    outcomes = {}
    for name in ("discovery", "choices", "forms", "repeat", "scope", "editor"):
        outcomes[name] = study(name, (ledger, logs))
        data = read(name)
        print(
            name,
            data["run"]["attempts"],
            "attempts,",
            "threshold met" if outcomes[name] else "threshold missed",
        )
    print(guidance())
    follow_up = selection()
    print("Scope selection, 1,260 decisions,", "threshold met" if follow_up else "threshold missed")
    path_ok = paths()
    print(
        "Explicit paths, 1,800 decisions and quotation check,",
        "threshold met" if path_ok else "threshold missed",
    )
    print(teams())
    print(kubernetes())
    team_ok, details = gateway()
    print(details)
    performance_ok, details = storage()
    print(details)
    total, details = assessment(
        editor_met=outcomes["editor"] or follow_up or path_ok,
        performance_met=performance_ok,
        team_met=team_ok,
    )
    print(details)
    if args.at_least is not None and total < args.at_least:
        raise SystemExit(f"Assessment {total:.1f} falls below {args.at_least}")


if __name__ == "__main__":
    main()
