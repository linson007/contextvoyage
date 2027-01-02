"""Check the local reassessment, without network access or customer inputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EVIDENCE = HERE / "evidence"
# Isolated Python omits the script directory, even for our sibling worksheets.
sys.path[:0] = [str(HERE), str(ROOT)]
import client_pilot
import pilot

from benchmarks import benchmark_blind_search as searches
from benchmarks import benchmark_client_queries as queries
from benchmarks import benchmark_coding_tasks as choices
from benchmarks import benchmark_evidence_sites as sites
from benchmarks import benchmark_guided_tasks as guided
from benchmarks import benchmark_patch_choices as edits


def read(name):
    return json.loads(
        (EVIDENCE / (name + ".json")).read_text(encoding="utf8"), object_pairs_hook=pilot.unique
    )


def source_digest():
    """Hash only the files in the isolated build, including the 49 new product inputs."""
    names = read("inputs")
    assert names == sorted(set(names)) and len(names) == 747
    digest = hashlib.sha256()
    for name in names:
        path = ROOT / name
        if path.resolve() != path or not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError(f"Missing or invalid project file in the candidate: {name}")
        digest.update(name.encode("utf8") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return {"files": len(names), "sha256": digest.hexdigest()}


def table(path):
    for line in path.read_text(encoding="utf8").splitlines():
        if line.startswith("| "):
            yield [value.strip() for value in line.strip("|").split("|")]


def scorecard():
    base = {}
    for row in table(HERE.parent / "15-scorecard.md"):
        if len(row) == 6 and row[1].isdigit() and row[0].startswith("["):
            name = row[0].split("]")[0][1:]
            base[name] = (int(row[1]), Decimal(row[2]))
    assert len(base) == 11 and sum(w for w, _ in base.values()) == 100
    old = sum(w * g for w, g in base.values()) / 5
    assert old == Decimal("69.6")
    scored = {}
    for row in table(HERE / "README.md"):
        if row[0] not in base:
            continue
        name, weight, previous, proposed, points, reason = row
        assert name not in scored and reason
        assert (int(weight), Decimal(previous)) == base[name]
        grade = Decimal(proposed)
        assert 0 <= grade <= 5 and (grade * 2) % 1 == 0
        result = int(weight) * grade / 5
        assert Decimal(points) == result, name
        scored[name] = result
    assert base.keys() == scored.keys()
    total = sum(scored.values())
    assert f"**{total:.1f}/100**" in (HERE / "README.md").read_text(encoding="utf8")
    return old, total


def backlog():
    original = [r[0] for r in table(HERE.parent / "16-prioritized-roadmap.md") if r[1] in ("P0", "P1", "P2")]
    current = [(r[0], r[1]) for r in table(HERE / "roadmap.md") if r[0] != "ID"]
    assert len(original) == len(set(original)) == 20 and original == [key for key, _ in current]
    states = Counter(v for _, v in current)
    assert set(states) == {"Lab", "Field", "Delivered"}
    for file in HERE.glob("*.md"):
        for ref in re.findall(r"\]\(([^)]+)\)", file.read_text(encoding="utf8")):
            if ref.startswith(("https://", "#")):
                continue
            assert (HERE / ref.split("#")[0]).is_file(), (file.name, ref)
    return states


def first_use():
    assert not any(v is not None for row in pilot.template().values() for v in row.values())
    try:
        pilot.assess(pilot.template())
    except ValueError:
        pass
    else:
        raise AssertionError("Blank worksheet was accepted")
    # In-memory boundary tests only. No observations are saved or counted.
    mock = {
        role: {
            "verified_citation": True,
            "understood_scope": True,
            "permission_surprise": False,
            "needed_help": False,
            "seconds": 300,
            "failed_commands": 0,
        }
        for role in pilot.ROLES
    }
    mock["platform"]["seconds"] = 301
    assert pilot.assess(mock)["onboarding_threshold_met"]
    mock["teammate"]["verified_citation"] = False
    assert not pilot.assess(mock)["onboarding_threshold_met"]
    mock["teammate"].update(verified_citation=True, understood_scope=False)
    assert not pilot.assess(mock)["onboarding_threshold_met"]
    report = read("journey")
    for key in ("two", "diverged", "unlisted", "edited", "refreshed"):
        entry = report[key]
        assert "baseline_differences" in entry["limitations"] and entry["summary_state"] == "UNKNOWN"
        assert "baseline_differences" in entry["summary_gaps"] and set(entry["gaps"]) == set(
            entry["summary_gaps"]
        )
    for key in ("matched", "three"):
        assert report[key]["summary_state"] == "REVIEW" and report[key]["summary_gaps"] == []
    assert "uncited_files_unchecked" in report["added_uncited"]["gaps"]
    assert "working_tree_changed" in report["changed_cited"]["gaps"]
    assert "warehouse/another.py" in report["after_refresh"]["subscriptions"]
    profile = read("compat")
    assert (profile["primary"], len(profile["aliases"]), profile["nested"]) == (63, 2, 22)
    assert Counter(profile["verified_exits"].values()) == {0: 11, 2: 5}
    sizes = {name: row["count"] for name, row in profile["profiles_byte_identical"].items()}
    assert sizes == {"Full": 45, "Compact": 12, "Review": 8, "Explore": 1}
    clients = read("clients")
    assert len(clients) == 4
    for item in clients:
        assert item["index_survived"] and item["reload_after_removal"] and item["claude"]["connected"]
        assert len(item["codex"]["tools"]) == sizes[item["profile"]]
        assert item["codex"]["tools"] == item["cursor"]["tools"]
        assert item["codex"]["tools"] == item["claude"]["tools"]
        assert item["cursor"]["caller"] is None and item["claude"]["model_turn"] is False
        assert item["codex"]["caller"] == item["claude"]["caller"] == item["local_caller"]
        assert item["local_caller"] == "orders/tests/test_cancel.py:4"
    upgrade = read("upgrade")
    assert upgrade["index_format"] == "35" and upgrade["previous_build"] == "6e363ea"
    assert upgrade["saved_index_readable_both_ways"] and upgrade["failed_attempts_preserved_index"]
    assert upgrade["reads_zone_after_full_refresh"] == [False, True, False]
    assert upgrade["scoped_refresh_before_full_rejected_both_ways"]
    assert upgrade["original_mcp_files_unchanged"] and upgrade["project_skills_survive_package_rollback"]
    assert upgrade["profile_counts"] == {"codex": 12, "claude": 1, "cursor": 8}
    assert upgrade["skill_upgrades"] == 3 and upgrade["second_skill_upgrades"] == 0
    assert upgrade["previous_skill_sha256"] != upgrade["new_skill_sha256"]
    all_tools = next(set(v["codex"]["tools"]) for v in clients if v["profile"] == "Full")
    for name in ("parity", "vector"):
        comparison = read(name)
        assert comparison["semantic"] == (name == "vector")
        assert comparison["excluded_fields"] == ["snapshot_info.analyzed_at"]
        assert not comparison["mismatches"] and comparison["tools"] == comparison["matched"] == 45
        assert comparison["results"].keys() == all_tools
        for tool, row in comparison["results"].items():
            assert row["equal"] and row["valid_input"] and row["cli"]
            expected = "vectors unavailable" if name == "parity" and tool == "discover" else None
            assert row.get("expected_error") == expected
    sdk = read("sdk")["results"]
    assert len(sdk) == 4
    for item in sdk:
        assert item["invalid_call_recovered"] and item["excluded_absent"]
        assert item["schemas_valid"] == sizes[item["profile"]]
    node = read("node")
    assert node["profiles"].keys() == sizes.keys() and node["maximum_pending"] == 6
    assert node["sdk"] == "1.26.0" and node["ajv"] == "8.17.1"
    assert node["offered"] == "2025-11-25" and node["ignored"] == ["snapshot_info.analyzed_at"]
    assert node["expected_core_diagnostic"] == ["discover"]
    for item in clients:
        profile_name = item["profile"]
        result = node["profiles"][profile_name]
        assert result["protocol"] == "2025-06-18"
        assert result["equal"] == sorted(item["codex"]["tools"])
        assert result["schemas"] == result["extra_field_rejected"] == sizes[profile_name]
        assert result["ping_after_errors"] and result["unknown_tool_rejected"]
    versions = read("versions")
    assert [v["python"].rsplit(".", 1)[0] for v in versions] == [f"3.{n}" for n in range(9, 15)]
    relocation = read("relocation")
    assert [r["python"] for r in relocation] == [v["python"] for v in versions]
    for n, row in enumerate(relocation):
        assert row["codex"] == ("preserved_then_generated_only" if n < 2 else "merged")
        assert row["toml_reader_required"] == (2 if n < 2 else 0)
        assert row["conflicts"] == 6 and row["initial_errors"] == 3
        assert row["caller_verified"] == row["disconnects"] == 2
        assert row["profiles"] == upgrade["profile_counts"]
        assert row["customized_skill_prevented_removal"] and row["preserved_settings"]
        assert row["index_unchanged"]
    for runtime in versions:
        assert runtime["sdk"] == read("sdk")
        sample = runtime["onboarding"]
        assert sample["python"] == runtime["python"] and sample["first_ms"] > 0
        assert sample["caller"] == "orders/tests/test_cancel.py:4" and sample["no_agent_configured"]
        assert sample["offline"] and sample["scripted"] and sample["visible_consumers"] == [1, 2, 0, None]
        assert runtime["summaries"] == {
            "matched": "REVIEW",
            "three": "REVIEW",
            "two": "UNKNOWN",
            "diverged": "UNKNOWN",
            "unlisted": "UNKNOWN",
            "edited": "UNKNOWN",
            "refreshed": "UNKNOWN",
        }
    checks = read("accessibility")
    assert len(checks["initial"]) == len(checks["candidate"]) == 102
    assert sum(sum(r["violations"].values()) for r in checks["initial"]) == 69
    assert all(not r["violations"] for r in checks["candidate"])
    assert len({(r["page"], r["width"]) for r in checks["candidate"]}) == 102
    assert len(checks["private_initial"]) == len(checks["private_candidate"]) == 15
    assert sum(r["violations"].get("select-name", 0) for r in checks["private_initial"]) == 5
    assert all(not r["violations"] for r in checks["private_candidate"])
    assert Counter((r["page"], r["width"]) for r in checks["private_initial"]) == Counter(
        (r["page"], r["width"]) for r in checks["private_candidate"]
    )
    assert sorted((r["page"], r["width"]) for r in checks["new_dashboard"]) == [
        ("dashboard-published-callers", 390),
        ("dashboard-published-callers", 1350),
    ]
    assert all(not r["violations"] for r in checks["new_dashboard"])
    keys = read("keyboard")
    for phase, moves in (("before", 9), ("after", 16)):
        sample = keys[phase]
        assert sample["received_with_focus"] == len(sample["offsets_px"]) == 16
        assert sample["moved"] == sum(x > 0 for x in sample["offsets_px"]) == moves
    assert {r["engine"] for r in keys["after_resize"]} == {"chrome", "webkit"}
    assert sum(r["runs"] for r in keys["after_resize"] if not r["errors"]) == 180
    verify_contrast()
    reader = read("reader")
    assert reader["axe"] == "4.10.3" and reader["order"] == [f"s{n:02}" for n in range(24)] + ["s20-grades"]
    for name in ("before", "chrome", "webkit"):
        review = reader["results"][name]
        widths = review["widths"]
        assert set(widths) == {"1366", "390", "320"}
        assert all(len(x["checks_passed"]) == 25 and min(x["checks_passed"]) > 0 for x in widths.values())
        if name == "before":
            counts = Counter(
                rule
                for w in widths.values()
                for rules in w["violations"].values()
                for rule, n in rules.items()
                for _ in range(n)
            )
            assert counts == {"color-contrast": 17, "scrollable-region-focusable": 44}
        else:
            assert all(not x["violations"] for x in widths.values())
            assert sum(w["manual_contrast"] for w in widths.values()) == 25
            assert min(review["navigation_minimum"].values()) >= 4.5
            assert review["task_views"] == 3 * 24 * 7 * 2
    assert len(read("speech")["rows"]) == 5
    uses = read("onboarding")
    assert set(uses) == {"core", "oldest", "chrome", "webkit", "firefox"}
    for key, item in uses.items():
        assert item["scripted"] and item["offline"] and item["no_agent_configured"]
        assert item["visible_consumers"] == [1, 2, 0, None] and item["previous_on_removal"] == 2
        assert item["caller"] == "orders/tests/test_cancel.py:4"
        assert item["first_subscriber"] == "shipping/listener.py:1"
        assert item["added_subscriber"] == "warehouse/release.py:1"
        assert item["first_ms_includes"] == ["wheel_install", "four_commands"]
        assert item["first_ms"] == round(
            sum(item["times_ms"][step] for step in ("install", "sample", "select", "doctor", "subscriber")), 2
        )
        browser = key in ("chrome", "webkit", "firefox")
        assert item["verified_copy"] is browser
        if browser:
            assert item["pages"] == 51 and item["diagrams"] == 15 and not item["problems"]
    assert uses["oldest"]["python"].startswith("3.9.")
    reported_rows(
        "Browser journey",
        [
            [
                name,
                uses[key]["python"],
                f"{uses[key]['times_ms']['install']:,.2f}",
                f"{uses[key]['first_ms']:,.2f}",
            ]
            for key, name in (
                ("chrome", "Chrome on macOS"),
                ("webkit", "WebKit on macOS"),
                ("firefox", "Firefox on Linux"),
            )
        ],
    )


def check_client_worksheet():
    """In-memory controls only. Nothing here enters observed outcomes."""

    def invalid(fn, *args):
        try:
            fn(*args)
        except ValueError:
            return
        raise AssertionError("Incomplete or changed client worksheet accepted")

    invalid(client_pilot.template, 19)
    plan = client_pilot.template(20)
    invalid(client_pilot.schedule, plan)
    plan.update(client="codex", primary="explore", environment_sha256="f" * 64, independently_labeled=True)
    for i, case in enumerate(plan["cases"]):
        case.update(group=i % 4 + 1, kind="abstain" if i % 5 == 0 else "change", case_sha256=f"{i:064x}")
    plan["preflight"] = dict.fromkeys(client_pilot.MENUS, "verified")
    assert len(client_pilot.schedule(plan)["runs"]) == 160
    plan["preflight"] = {
        m: "verified" if m in ("native", "explore") else "unavailable" for m in client_pilot.MENUS
    }
    recorded = client_pilot.schedule(plan)
    rows = recorded["runs"]
    assert len(rows) == 40 and recorded == client_pilot.schedule(plan)
    invalid(client_pilot.assess, plan, recorded)
    for row in rows:
        row.update(
            status="done",
            first_tool="native",
            fallback=False,
            unsupported_calls=0,
            files_changed=int(plan["cases"][row["case"] - 1]["kind"] == "change"),
            scope_ok=True,
            tests_passed=True,
            citations_verified=True,
            accepted=True,
            input_tokens=70 if row["menu"] == "explore" else 90,
            schema_tokens=15,
            output_tokens=10,
            setup_ms=1,
            wall_ms=8,
        )
    invalid(client_pilot.assess, dict(plan, client="cursor"), recorded)
    invalid(client_pilot.assess, plan, dict(recorded, runs=rows[:-1]))
    invalid(client_pilot.assess, plan, dict(recorded, runs=rows[::-1]))
    check = lambda: client_pilot.assess(plan, recorded)
    measured = check()
    stats = measured["menus"]["explore"]
    assert len(measured["unavailable"]) == 6 and stats["token_totals"]["tokens"] == 1600
    assert stats["paired"]["median_token_saving_percent"] == 20
    assert stats["paired"]["repository_bootstrap_95_pp"] == [0, 0]
    assert measured["primary_ready_for_review"]
    run = next(r for r in rows if r["menu"] == "explore" and r["case"] == 1)
    run["files_changed"] = 1
    assert not check()["primary_ready_for_review"]
    run.update(files_changed=0, scope_ok=False)
    assert not check()["all_scopes_ok"]
    run.update(scope_ok=True, schema_tokens=100)
    invalid(check)
    run.update(input_tokens=None, schema_tokens=None, output_tokens=None)
    assert not check()["primary_ready_for_review"]
    baseline = [row for row in rows if row["menu"] == "native"]
    baseline[0]["status"] = "timeout"
    assert not check()["primary_ready_for_review"]
    baseline[1].update(status="unsupported", unsupported_calls=1)
    assert check()["primary_ready_for_review"]
    paired = check()["menus"]["explore"]["paired"]
    assert paired["median_token_saving_percent"] is None and paired["success_change_pp"] == 10
    assert paired["wins"] == 2 and paired["losses"] == 0
    run["status"] = "error"
    assert not check()["primary_ready_for_review"]


def check_team_worksheet():
    """Use synthetic in-memory values only. Do not log them as field observations."""
    from team_pilot import DRILLS, LIMITS, MEASURES, OFFLINE, ONLINE, assess, prepare

    def reject(fn, *args):
        try:
            fn(*args)
        except ValueError:
            return
        raise AssertionError("Invalid or changed service plan accepted")

    plan = {
        "downloads": False,
        "immediate_withdrawal": True,
        "min_clients": 5,
        "min_requests": 100,
        "max_p95_ms": 200,
        "max_restore_s": 300,
        "max_data_loss_s": 0,
        "max_freshness_s": 10,
        "max_timeouts": 0,
    }
    reject(prepare, dict(plan, downloads=True))
    reject(prepare, dict(plan, min_clients=0))
    reject(prepare, dict(plan, max_p95_ms=True))
    for enabled, flags in [(False, ONLINE), (True, OFFLINE)]:
        plan.update(downloads=enabled, immediate_withdrawal=not enabled)
        sheet = prepare(plan)
        reject(assess, plan, sheet)
        sheet.update(
            clients=5,
            requests=100,
            p95_ms=200,
            restore_s=300,
            data_loss_s=0,
            freshness_s=10,
            timeouts=0,
            decisions=110,
            logged=109,
            withheld_without_log=1,
            unexplained=0,
            unauthorized=0,
            wrong_denials=0,
        )
        sheet.update(dict.fromkeys((*DRILLS, *flags), True))
        assert assess(plan, sheet)["checks_met"]
        reject(assess, dict(plan, max_restore_s=301), sheet)
        reject(assess, plan, dict(sheet, other=2))
        reject(assess, plan, dict(sheet, restore_s=1.5))
        reject(assess, plan, dict(sheet, clients=False))
        for field, limit in zip(MEASURES, LIMITS, strict=True):
            value = sheet[field] + (-1 if limit.startswith("min_") else 1)
            assert limit in assess(plan, dict(sheet, **{field: value}))["failed"]
        for key in (*DRILLS, *flags, "unexplained", "unauthorized", "wrong_denials"):
            bad = dict(sheet, **{key: False if sheet[key] else 1})
            assert key in assess(plan, bad)["failed"]
        assert "request_count" in assess(plan, dict(sheet, logged=108))["failed"]
        assert (
            "missing_audit_outage_control"
            in assess(plan, dict(sheet, logged=110, withheld_without_log=0))["failed"]
        )
        assert "missing_read_decisions" in assess(plan, dict(sheet, decisions=90, logged=89))["failed"]
        assert (
            "missing_audited_requests"
            in assess(plan, dict(sheet, logged=0, withheld_without_log=110))["failed"]
        )


def operations():
    report = read("runtime")
    assert {r["backend"] for r in report["restores"]} == {"sqlite", "postgresql"}
    for row in report["restores"]:
        assert row["verified_restore"] and row["within_target"] and row["published_repositories"] == 3
        assert row["missing_published_revisions"] == row["unauthorized_results"] == 0
        assert row["metrics_reconciled"] == len(row["reads"]) == 7
        assert row["audited_calls"] == 6 and row["withheld_during_audit_outage"] == 1
        assert row["failed_publication_unchanged"] and row["stale_replica_rejected_by_readiness"]
    deploy = report["deployment"]
    assert not deploy["before"]["download"] and not deploy["after"]["download"]
    assert deploy["active"]["cross_grant_pin_rejected"] and deploy["active"]["anonymous_rejected"]
    assert [r["published_citations"] for r in deploy["active"]["rows"]] == [2, 0]
    assert [r["dependencies"] for r in deploy["mcp"]["rows"]] == [2, 0]
    assert sum(deploy["audit"].values()) == 10
    teams = read("team")
    assert sum(len(r["rounds"]) for r in teams.values()) == 19
    assert sum(r["verified_requests"] for r in teams.values()) == 3590
    assert sum(r["denied"] for r in teams.values()) == 359
    for group in teams.values():
        assert sum(r["users"] for r in group["rounds"]) == group["verified_requests"]
        assert sum(r["denied"] for r in group["rounds"]) == group["denied"]
    export = read("published")
    assert (
        export["disabled_by_default"] and export["old_scope_pin_rejected"] and export["local_index_unchanged"]
    )
    assert export["no_private_publications"] and export["fresh_export_denied_after_revocation"]
    handoff = export["browser"]
    assert handoff["visible"] == [2, 1, 0] and handoff["private"] == 0
    assert handoff["local_requests_only"] and export["audit_count"] == 15
    assert handoff["portal_calls"] == ["registry", "published_evidence"] * 3
    assert [(r["local"], r["exact_citations"]) for r in export["rows"][:3]] == [(0, 2), (0, 1), (0, 0)]
    runs = {r["action"]: r for r in export["rows"]}
    assert len(runs) == len(export["rows"]) == 9
    assert all(r["offline"] for r in runs.values())
    for action, reason in (
        ("additional untracked proposal", "published_scope_differs"),
        ("failed parse", "parse_errors"),
        ("private HEAD moved", "published_different_base"),
    ):
        assert runs[action]["summary"] == "UNKNOWN" and runs[action]["relevant_gap"] == reason
    assert runs["failed parse"]["partial"] and runs["failed parse"]["local"] is None
    assert runs["staged deletion despite restored working copy"]["removed"]
    assert runs["staged deletion despite restored working copy"]["mode"] == "staged"
    assert runs["private HEAD moved"]["status"] == "different_base"
    assert runs["explicit release base"]["status"] == "matched_base"
    concurrent = read("developers")
    assert concurrent["replica_unchanged"] and concurrent["duplicate_workspace_name"]
    assert concurrent["shared_publications"] == 3 and len(concurrent["developers"]) == 2
    for person, service, grant, current in zip(
        concurrent["developers"],
        ("refunds", "receipts"),
        (["shipping", "warehouse"], []),
        (["refunds", "shipping"], ["shipping", "receipts"]),
    ):
        assert person["developer"] == service and person["reads"] == [5, "withheld_stale", 6]
        assert person["private_git_preserved"] and person["cross_workspace_results"] == 0
        assert person["before"] == person["after"] and len(person["before"]) == 2
        for review, mode, subscriber in zip(person["before"], ("working", "staged"), current):
            assert review["mode"] == mode and review["status"] == "matched_base"
            assert review["published"] == grant and review["private_previous"] == ["shipping"]
            assert review["private_current"] == [subscriber]
            assert review["summary"] == ("UNKNOWN" if service == subscriber else "REVIEW")
            assert review["gaps"] == (["missing_owners"] if service == subscriber else [])
    lab = read("overlay")
    assert not lab["production_overlay"] and lab["subsequent_publications"] == 0
    assert len(lab["matched"]) == 7 and all(r["full_rebuild_equal"] for r in lab["matched"])
    assert len(lab["separate_views"]) == 15
    rollout = read("replicas")
    assert rollout["replicas"] == 2 and rollout["publications"] == 7
    assert rollout["audited"] == sum(rollout["outcomes"].values()) == 264
    assert rollout["outcomes"] == {
        "registry_ok": 100,
        "published_evidence_ok": 110,
        "published_evidence_denied": 4,
        "published_evidence_error": 50,
    }
    assert rollout["checked_inflight"] == 36 and not rollout["mixed_answers"]
    expected_lines = {"shipping": 1, "warehouse": 1}
    assert len(rollout["rounds"]) == 4
    for version, (row, edit) in enumerate(
        zip(rollout["rounds"], [("warehouse", 2), ("warehouse", None), ("shipping", 3), ("warehouse", 3)]), 2
    ):
        assert row["version"] == version and row["prior_lines"] == expected_lines
        assert row["replicas_agree"] and row["overlapping"] == 9
        assert row["lagging_replica_prior_views"] == row["rolled_back_views"] == 3
        key, line = edit
        assert row["changed"] == key
        if line is None:
            del expected_lines[key]
        else:
            expected_lines[key] = line
        assert row["current_lines"] == expected_lines


def languages():
    data = read("languages")
    assert len(data["original_probes"]) == 13
    assert all(r["rebuild_equal"] for r in data["original_probes"])
    strong = data["strongest"]
    assert sum(r["correct_positive"] for r in strong) == 147
    assert sum(r["correct_negative"] for r in strong) == 168
    assert all("kotlin_typed_calls_unavailable" in r["warnings"] for r in strong if r["language"] == "kt")
    syntax = data["syntax"]
    assert {r["language"] for r in syntax} == {"java", "ts", "js", "go"}
    assert sum(r["correct_positive"] for r in syntax) == 0
    for group, expected in ((strong, 8), (syntax, 4)):
        assert sum(r["holdout"] for r in group) == expected
        assert all(r["fresh_equal"] and not r["stale_sites"] and not r["extra_sites"] for r in group)
    assert read("binder-first")["manifest_sha256"] == read("binder")["manifest_sha256"]
    assert len(read("binder-first")["mismatches"]) == 3
    assert read("binder")["cases"] == 43 and read("binder")["mismatches"] == []
    initial = read("pattern-before")
    final = read("pattern-after")
    assert initial["manifest_sha256"] == final["manifest_sha256"]
    assert initial["compiler"] == final["compiler"] and len(final["compiler"]) == 34
    assert (final["positives"], final["controls"]) == (8, 26)
    assert sum(len(lines) for lines in final["compiler"].values()) == 11
    distinct = {name: sorted(set(lines)) for name, lines in final["compiler"].items()}
    assert distinct == final["inferred"] and sum(map(len, distinct.values())) == 9
    assert [k for k in distinct if distinct[k] != final["compiler"][k]] == final["repeated_on_one_line"]
    assert len(final["repeated_on_one_line"]) == 2 and not final["mismatches"]
    false_links = [k for k in distinct if initial["inferred"][k] != distinct[k]]
    assert len(false_links) == 10 and not any(distinct[k] for k in false_links)
    assert set(initial["mismatches"]) == set(false_links + final["repeated_on_one_line"])
    from benchmarks import benchmark_caller_matrix as matrix

    rows = read("installed-languages")
    assert len(rows) == 8 and {r["language"] for r in rows} == set(matrix.LANGUAGES)
    for row in rows:
        ext = row["language"]
        _, labels = matrix.fixture(ext, holdout=True)
        path, line = labels["weekStart"]["sites"][0]
        expected = ("src/main/java/" if ext == "java" else "") + f"{path}:{line}"
        assert row["site"] == expected and row["refreshed_same_connection"]
        assert row["matched_transports"] == 4 and row["doctor_checks"] == 6
        phases = row["phases"]
        assert list(phases) == ["initial", "enabled", "edited", "removed", "restored"]
        assert phases["enabled"] == phases["restored"]
        assert not phases["removed"]["cited"]
        if ext in matrix.COMPILERS:
            assert not phases["initial"]["cited"] and row["flag"]
        else:
            assert row["flag"] is None and phases["initial"] == phases["enabled"]
        if ext == "kt":
            assert all(
                not r["cited"] and "kotlin_typed_calls_unavailable" in r["warnings"] for r in phases.values()
            )
        else:
            assert phases["enabled"]["cited"] == [expected] and phases["enabled"]["source"] == "indexed"
            assert phases["edited"]["source"] == "withheld_stale"
            assert "working_tree_changed" in phases["edited"]["warnings"]


def performance():
    from replay_refresh import MODES, OPERATIONS, SEEDS, TABLES

    histories = {}
    for filename, version in (("mixed", "3.13.7"), ("mixed39", "3.9.6")):
        evidence = read(filename)
        assert evidence["python"] == version and evidence["modes"] == MODES
        assert tuple(evidence["groups"]) == OPERATIONS and tuple(evidence["tables"]) == TABLES
        runs = evidence["runs"]
        assert [(r["seed"], r["mode"]) for r in runs] == [(s, m) for s in SEEDS for m in MODES]
        for trial in runs:
            assert trial["full_joins"] + trial["reused_joins"] == trial["states"] == 52
            assert trial["reused_joins"] == 6 and trial["removed"] == 9 and trial["invalid"] == 3
            assert trial["files_reparsed"] == 59
            key = trial["seed"]
            assert histories.setdefault(key, trial["content_sha256"]) == trial["content_sha256"]
        for seed in SEEDS:
            assert len({r["history_sha256"] for r in runs if r["seed"] == seed}) == 1
    assert len(set(histories.values())) == len(SEEDS)
    print("936 mixed snapshots matched fresh indexes on two Python versions.")
    reductions = {}
    for name in ("paired-refresh", "paired-source", "final-graph", "final-source", "quiet-source"):
        run = read(name)
        assert run["files"] == 100000 and run["repeats"] == 5
        assert run["equal_rows"]["files"] == 100000 and run["equal_rows"]["edges"] == 500000
        assert [r["count"] for r in run["steps"]] == [100000, 0] + [1, 10, 100] * 5
        assert run["retained"] == name.endswith("source")
        if run["retained"]:
            assert run["equal_rows"]["source_chunks"] == 100000
        instrumented = name.startswith(("final", "quiet"))
        if instrumented:
            assert run["equal_rows"]["words"] == 2399600
            assert "build_lookup" in run["steps"][0]["candidate"]["stages"]
            assert "build_lookup" not in run["steps"][1]["candidate"]["stages"]
        for count in [1, 10, 100]:
            rows = [r for r in run["steps"] if r["count"] == count]
            assert len(rows) == 5
            for metric in ("ms", "cpu_ms") if instrumented else ("ms",):
                summary = run["median_" + metric][str(count)]
                for arm in ("baseline", "candidate"):
                    assert median(r[arm][metric] for r in rows) == summary[arm]
                    assert all(r[arm]["reindexed"] == count for r in rows)
                assert summary["reduction_percent"] == round(
                    100 * (1 - summary["candidate"] / summary["baseline"]), 2
                )
            assert all(r["baseline"]["sites"] == r["candidate"]["sites"] for r in rows)
        reductions[name] = run["median_ms"]["1"]["reduction_percent"]
    print("Single-edit savings (%)", reductions)
    print("Cohorts missing 50% wall-time target", [k for k, v in reductions.items() if v < 50])
    for name in ("cold-reference", "cold-variant", "cold-direct"):
        run = read(name)
        assert run["files"] == 10000 and run["retained"] and len(run["steps"]) == 5
        assert run["fresh_databases"] and not run["instrumented"]
        assert [r["first"] for r in run["steps"]] == ["baseline", "candidate"] * 2 + ["baseline"]
        for row in run["steps"]:
            assert row["baseline"]["sites"] == row["candidate"]["sites"]
            assert row["baseline"]["edges"] == row["candidate"]["edges"] == 50000
        for arm in ("baseline", "candidate"):
            for metric in ("ms", "cpu_ms"):
                assert run["median_" + metric][arm] == median(r[arm][metric] for r in run["steps"])
    managed = read("managed")
    assert (
        managed["files"] == managed["equal_rows"]["history"] == managed["equal_rows"]["source_chunks"] == 2000
    )
    assert (
        managed["checkouts"] == 4
        and managed["selective_refresh_isolated"]
        and managed["every_digest_checked"]
    )
    assert [r["action"] for r in managed["steps"]] == ["init"] + [
        "unchanged",
        "edit",
        "selected",
        "catchup",
    ] * 5
    for action, stats in managed["median_ms"].items():
        rows = [r for r in managed["steps"] if r["action"] == action]
        for arm in ("baseline", "candidate"):
            assert stats[arm] == median(r[arm]["ms"] for r in rows)
            assert {r[arm]["caller"] for r in rows} == {"app0/unit0.py:5"}
        assert stats["reduction_percent"] == round(100 * (1 - stats["candidate"] / stats["baseline"]), 2)
    assert read("watch")["all_answers_equal_to_rebuild"]
    layouts = read("storage")
    assert {r["files"] for r in layouts} >= {200, 3000, 10000}
    for method, proof in (
        ("join", "sets"),
        ("scalar", "sets"),
        ("postings", "sets"),
        ("join", "ranges"),
        ("postings", "ranges"),
    ):
        latest = [
            r
            for r in layouts
            if r.get("lookup") == method and r.get("grant_proof", "sets") == proof and r["repeats"] == 150
        ]
        assert len(latest) == 6 and len({(r["files"], r["workload"]) for r in latest}) == 6
        print("Shadow", method, proof, "passes", sum(r["gates_passed"] for r in latest), "of", len(latest))
    for r in layouts:
        assert r["decoded_and_rankings_equal"] and r["rebuild_equal"]
        assert len(r["cases"]) == 9
        assert r["saving_percent"] == round(100 * (1 - r["shadow_bytes"] / r["original_bytes"]), 2)
        for c in r["cases"].values():
            assert c["delta_p95_percent"] == round(
                100 * (c["shadow"]["p95_ms"] / c["original"]["p95_ms"] - 1), 2
            )
        failed = [k for k, v in r["cases"].items() if v["delta_p95_percent"] > 10]
        assert failed == r["failed_latency"]
        assert r["gates_passed"] == (not failed and r["saving_percent"] >= 20)


def team_storage():
    crossings = []
    for source in ("capacity", "capacity-repeat"):
        data = read(source)
        assert [row["added_files_per_checkout"] for row in data] == [100, 1000]
        for row in data:
            n = row["added_files_per_checkout"]
            local = row["private"]
            assert [x["files"] for x in local] == [n + 3, n * 2 + 5, n * 3 + 7]
            for i, part in enumerate(local):
                assert part["consumers"] == ["shipping", "warehouse"][:i]
                assert part["chunks"] > 0 and 0 <= part["free_bytes"] < part["bytes"]
            assert len(row["releases"]) == 5
            last = 0
            for i, r in enumerate(row["releases"]):
                assert r["policy"] > 0 and set(r["publisher"]) == {"directory", "graph", "store", "builders"}
                assert min(r["publisher"].values()) > 0
                hub = r["hub"]
                assert hub["revisions"] == 3 + i and last < hub["revision_bytes"] < hub["bytes"]
                last = hub["revision_bytes"]
                assert len(r["signed_bytes"]) == (1 if i else 3) and min(r["signed_bytes"]) > 0
                assert len(r["replicas"]) == 2
                for saved in r["replicas"]:
                    assert saved["files"] == 3 * n + 7 and saved["chunks"] == 0
                    assert saved["consumers"] == ["shipping", "warehouse"] and saved["bytes"] > 0
            r = row["releases"][-1]
            full = local[-1]["bytes"]
            shared = (
                r["hub"]["bytes"] + r["policy"] + sum(r["publisher"].values()) + r["replicas"][0]["bytes"]
            )
            crossings.append([shared // (full - k["bytes"]) + 1 for k in local[:2]])
    assert crossings == [[3, 5], [2, 4], [3, 6], [2, 4]]


def write_projection():
    records = read("storage-write")
    assert Counter((r["base_files"], r["workload"]) for r in records) == Counter(
        (f, w) for f in (500, 3000) for w in ("graph", "regions", "contracts")
    )
    steps = (
        "before",
        "leading",
        "edit",
        "different_grant",
        "delete",
        "restore",
        "polyglot",
        "remove_calls",
        "parse_error",
        "repair",
    )
    scopes = {"reader", "orders", "nested", "overlap", "multilingual", "absent"}
    calls = positive = divergent = timed = 0
    missed = []
    for record in records:
        history = record["history"]
        assert [r["step"] for r in history] == list(steps)
        assert (
            record["older_reader_guard"] and record["partial_grant_falls_back"] and record["roll_back_equal"]
        )
        assert record["repeats"] == 150 and record["crash"]["recovered"] and record["crash"]["exit"] == 73
        assert record["crash"]["uncommitted_wal_bytes"] > 32768
        assert history[0]["words"] == history[5]["words"]
        for i, row in enumerate(history):
            a, b = row["bytes"]
            assert row["saving_percent"] == round(100 * (1 - b / a), 2) >= 20
            assert min(row["logical_bytes"]) > 0 and min(row["wal"]) >= 0 and row["first"] in (0, 1)
            assert len(row["update_ms"]) == 2 and all(t > 0 for t in row["update_ms"]) == bool(i)
            assert 0 < row["paths"] <= row["words"] and 0 < row["nodes"] <= row["words"]
            checks = row["checks"]
            assert set(checks["preparation"]) == scopes and checks["checks"] == 60
            assert all(s["extra_ms"] >= 0 for s in checks["preparation"].values())
            calls += checks["checks"]
            positive += checks["nonempty"]
            divergent += len(checks["unsafe_integer_order"])
            if i != 9:
                assert not checks["reads"]
        assert set(checks["reads"]) == {"reader", "nested"}
        for scope, samples in checks["reads"].items():
            assert len(samples) == 2
            for r in samples:
                assert len(r["p95_ms"]) == len(r["median_ms"]) == 3
                assert all(0 < median_ms <= tail for median_ms, tail in zip(r["median_ms"], r["p95_ms"]))
                timed += 1
                if r["p95_ms"][2] > r["p95_ms"][0] * 1.1:
                    missed.append((record["base_files"], record["workload"], scope, r["terms"]))
    assert (calls, positive, divergent, timed) == (3600, 1636, 154, 24)
    assert missed == [
        (500, "graph", "reader", ["fee", "buy"]),
        (500, "regions", "reader", ["fee", "buy"]),
        (3000, "regions", "reader", ["fee", "buy"]),
    ]
    print(
        f"Writable projection missed the 10% limit in {len(missed)} of {timed} warm read classes. Keep the current writer."
    )


def order_comparison(records):
    """Validate the additional write histories and report every miss against the reference."""
    import replay_word_order

    assert replay_word_order.controls() == 2000
    scenarios = [(n, k) for n in (500, 3000, 10000) for k in ("graph", "regions", "contracts")]
    assert [(r["base_files"], r["workload"]) for r in records] == scenarios
    original = {(r["base_files"], r["workload"]): r for r in read("storage-write")}
    expected_steps = [s["step"] for s in next(iter(original.values()))["history"]] + ["rename_batch"]
    summary = []
    counts = Counter()
    misses = []
    setup = []
    for key, record in zip(scenarios, records, strict=True):
        n, mix = key
        history = record["history"]
        assert record["repeats"] == 150 and record["partial_grant_falls_back"]
        assert record["crash"]["recovered"] and record["crash"]["exit"] == 73 and record["roll_back_equal"]
        assert [s["step"] for s in history] == expected_steps
        times = []
        costs = []
        for i, step in enumerate(history):
            checks = step["checks"]
            assert checks["checks"] == 60 and 0 < checks["nonempty"] <= 60
            counts["cases"] += 60
            counts["nonempty"] += checks["nonempty"]
            counts["states"] += 1
            if key in original and i < len(history) - 1:
                other = original[key]["history"][i]
                assert all(step[name] == other[name] for name in ("step", "words", "nodes", "paths"))
                assert checks["nonempty"] == other["checks"]["nonempty"]
            a, b = step["bytes"]
            assert step["saving_percent"] == round(100 * (1 - b / a), 2)
            assert len(checks["preparation"]) == 6
            for scope, item in checks["preparation"].items():
                note = item["order"]
                assert note["build_ms"] >= 0
                counts[note["mode"]] += 1
                if item["fallback"]:
                    assert note["mode"] == "authorized_view"
                else:
                    assert note["mode"] == "ordered" and 0 <= note["extra"] <= step["nodes"]
                    assert note["temp_bytes"] >= 0 and note["temp_bytes"] % 4096 == 0
                    counts["max_pages_bytes"] = max(counts["max_pages_bytes"], note["temp_bytes"])
                if scope != "reader":
                    assert item["control_first"] is (i % 2 == 0)
                    assert item["control_ms"] > 0 and item["extra_ms"] > 0
                    times.append((item["control_ms"], item["extra_ms"] + note["build_ms"]))
                    setup.append((scope, item["control_ms"], item["extra_ms"], note["build_ms"]))
            if step["step"] not in ("repair", "rename_batch"):
                assert not checks["reads"]
                continue
            assert {s: len(r) for s, r in checks["reads"].items()} == {"reader": 2, "nested": 2}
            for scope, group in checks["reads"].items():
                for row in group:
                    assert len(row["p95_ms"]) == len(row["median_ms"]) == 3
                    assert all(0 < x <= y for x, y in zip(row["median_ms"], row["p95_ms"], strict=True))
                    normal, decoded, adjusted = row["p95_ms"]
                    costs.append((decoded / normal, adjusted / normal))
                    counts["timed"] += 1
                    counts["old_misses"] += decoded > normal * 1.1
                    counts["new_misses"] += adjusted > normal * 1.1
                    if adjusted > normal * 1.1:
                        misses.append((n, mix, step["step"], scope, row["terms"], normal, adjusted))
        assert len(costs) == 8 and len(times) == 55
        a, b = zip(*times, strict=True)
        old, new = zip(*costs, strict=True)
        end = history[-1]
        changed = end["checks"]["preparation"]["reader"]["order"]["extra"]
        summary.append(
            [
                f"{n:,} {mix}",
                f"{end['saving_percent']:.2f}%",
                f"{changed:,} / {end['nodes']:,}",
                f"{median(a):.2f} / {median(b):.2f}",
                sum(x > 1.1 for x in old),
                sum(x > 1.1 for x in new),
                f"{100 * (max(new) - 1):+.2f}%",
            ]
        )
    assert counts["cases"] == 5940 and counts["timed"] == 72 and len(setup) == 495
    assert counts["new_misses"] == len(misses)
    return summary, counts, misses, setup


def order_report():
    rows, counts, _, samples = order_comparison(read("storage-order"))
    reported_rows("After edits", rows)
    assert counts["ordered"] == 594 and counts["states"] == 99 and counts["nonempty"] == 2703
    assert counts["max_pages_bytes"] == 60 * 1024 and counts["old_misses"] == 2 and not counts["new_misses"]
    before = [a for _, a, _, _ in samples]
    after = [b + c for _, _, b, c in samples]
    assert all(x > y for x, y in zip(before, after, strict=True))
    assert round(median(before), 2) == 232.52 and round(median(after), 2) == 132.77
    at = after.index(max(after))
    assert samples[at][0] == "multilingual"
    assert round(before[at] / 1000, 2) == 17.92 and round(after[at] / 1000, 2) == 8.91
    print(f"Order map missed the 10% limit in {counts['new_misses']} of {counts['timed']} follow-up classes.")


def verify_contrast():
    """Recompute contrast for every map label color, including the pre-fix misses."""

    def luminance(color):
        def linear(channel):
            value = channel / 255
            return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

        r, g, b = map(linear, color)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    contrast = read("contrast")
    rows = contrast["states"]
    assert len({(r["page"], r["width"]) for r in rows}) == len(rows) == 34
    assert sum(r["nodes"] for r in rows if r["page"].endswith(".html")) == 604
    assert sum(r["nodes"] for r in rows) == 638
    assert all(r["below_threshold"] == 0 and r["minimum"] >= 4.5 for r in rows)
    assert sum(r["sampled_pixels"] for r in rows) == 266122
    palette = contrast["palette"]
    assert set(palette) == {"route", "topic", "url", "code"}
    for name, variants in palette.items():
        assert variants["first"]["nodes"] == variants["now"]["nodes"] > 0
        for stage in ("first", "now"):
            sample = variants[stage]
            text, bg = (luminance(sample[key]) for key in ("foreground", "background"))
            ratio = (max(text, bg) + 0.05) / (min(text, bg) + 0.05)
            assert round(ratio, 2) == sample["minimum"]
            assert (ratio < 4.5) == (stage == "first" and name != "code")
            assert sample["below_threshold"] == (sample["nodes"] if ratio < 4.5 else 0)
    assert contrast["tour"]["audio_tracks"] == 0 and contrast["tour"]["video_seconds"] == 48


def verify_archives(folder, archives):
    """Match the local preview, even if a different build has the same package version."""
    paths = [*folder.glob("*.whl"), *folder.glob("*.tar.gz")]
    if {p.name for p in paths} != set(archives):
        raise SystemExit(
            "The candidate directory must contain exactly the recorded wheel and source archive."
        )
    for path in paths:
        item = archives[path.name]
        if (
            path.is_symlink()
            or not path.is_file()
            or path.stat().st_size != item["bytes"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]
        ):
            raise SystemExit(f"Candidate file differs from the tested build: {path.name}")
    print("Both local archives match the tested build.")


def suite_rows(suites):
    names = {
        "mac_core": "macOS · core checkout",
        "mac_archive": "macOS · core archive",
        "mac_full": "macOS · expanded with coverage",
        "linux_floor": "Linux · core archive",
        "linux_core": "Linux · core archive",
        "linux_full": "Linux · archive with CI packages and compilers",
        "postgres": "macOS · hub with PostgreSQL 16",
    }
    assert set(suites) == set(names)
    for key, label in names.items():
        run = suites[key]
        yield [
            label,
            run["python"],
            f"{run['run']:,}",
            f"{run['passed']:,}",
            f"{run['skipped']:,}",
            f"{run['duration_s']:,.2f}",
        ]


def engineering(archive_dir=None):
    checks = read("verification")
    assert checks["documentation"]["mcp_tools"] == 45
    assert checks["documentation"]["pages"] == 51
    assert checks["automation_tests"] == 9
    assert checks["documentation"]["references"] == 2128
    assert checks["documentation"]["search_entries"] == 865
    assert checks["private_dashboard"] and checks["private_portal"] and checks["linux_wheel_journey"]
    assert len(checks["browsers"]) == 3
    editor = checks["editor"]
    assert editor["citation"] == "shipping/listener.py:1" and editor["multi_root"]
    assert editor["unsaved_rejected"] and editor["confirmed_profiles"] == 2
    assert editor["staged"] and editor["missing_cli"] and editor["node_tests"] == 6
    assert len(checks["archives"]) == 2
    assert all(re.fullmatch("[a-f0-9]{64}", a["sha256"]) for a in checks["archives"].values())
    if archive_dir is not None:
        verify_archives(archive_dir, checks["archives"])
    all_tests = set(checks["tests"])
    assert len(all_tests) == len(checks["tests"]) > 1300
    suites = checks["suites"]
    reported_rows("Test environment", list(suite_rows(suites)))
    assert suites["mac_archive"]["python"] == suites["mac_full"]["python"] == "3.13.7"
    assert suites["linux_floor"]["python"] == "3.9.23" and suites["mac_core"]["python"] == "3.9.6"
    passed = set()
    for name, run in suites.items():
        included = set(run["only"]) if name == "postgres" else all_tests
        skipped = set(run["omitted"])
        assert skipped <= included <= all_tests and run["duration_s"] > 0
        assert len(skipped) == sum(run["skip_reasons"].values()) == run["skipped"]
        assert len(included) == run["run"] == run["skipped"] + run["passed"]
        passed.update(included - skipped)
    assert passed == all_tests, "Some test IDs did not run on any platform"
    coverage = checks["coverage"]
    percent = 100 * (1 - coverage["missed"] / coverage["statements"])
    assert round(percent) == coverage["reported_percent"] >= coverage["threshold"] == 80
    delta = read("coverage")
    assert delta["base"] == "6e363ea9faefbf9de9ca36b3206d633dd726783b"
    modules = delta["modules"]
    assert len(modules) == 152 and all(name.startswith("contextvoyage/") for name in modules)
    assert sum(m["statements"] for m in modules.values()) == coverage["statements"]
    assert sum(m["missed"] for m in modules.values()) == coverage["missed"]
    for m in modules.values():
        lines, absent = m["changed_statements"], m["changed_missed"]
        assert lines == sorted(set(lines)) and absent == sorted(set(absent))
        assert set(absent) <= set(lines) and len(absent) <= m["missed"] <= m["statements"]
        assert len(lines) - len(absent) <= m["statements"] - m["missed"]
    assert sum(bool(m["changed_statements"]) for m in modules.values()) == 19
    assert sum(len(m["changed_statements"]) for m in modules.values()) == 947
    assert sum(len(m["changed_missed"]) for m in modules.values()) == 43
    perf = read("release")
    for key, cost in perf["measured"].items():
        assert 0 < cost <= perf["targets"][key] <= perf["ci_limits"][key]
    assert read("abstention")["recovered"] == read("abstention")["services"] == 100
    assert read("incidents")["correct_abstentions"] == read("incidents")["negative"] == 12
    assert read("incidents")["correct_diagnoses"] == read("incidents")["positive"] == 23
    print(f"{len(passed)} distinct unit tests executed successfully across the recorded environments.")


def direct_names():
    from benchmarks import benchmark_caller_recovery as retry
    from benchmarks import benchmark_language_search as languages

    def consistent(first, second):
        for a, b in zip(first["trials"], second["trials"], strict=True):
            assert a.keys() == b.keys()
            assert all(a[k] == b[k] for k in a if k not in {"ms", "tokens"})

    def header(data):
        assert data["manifest"] == languages.PIN and data["tokenizer"] == "o200k_base"
        for row in data["setup"]:
            assert row["build_ms"] >= 0 and row["session_ms"] >= 0

    results = [read(name) for name in ("multilingual", "multilingual-repeat")]
    langs = set(languages.grid.LANGUAGES)
    compilers = set(languages.grid.COMPILERS)
    supported = {"py", "cs", "rs"}
    assert len(langs) == 8 and compilers | supported == langs - {"kt"}
    for i, report in enumerate(results):
        header(report)
        assert report["seed"] == languages.SEED
        assert len(report["trials"]) == 1176
        assert report["summary"] == languages.summary(report["trials"])
        for arm, family, hits, version, schema, tokens in (
            ("literal", langs, langs, "git version 2.50.1", 0, 56),
            ("codegraph", langs, langs, "1.6.7", 485, 1733),
            ("contextvoyage", langs, supported, "1.1.84", 197, 476),
            ("compiler", compilers, compilers, "1.1.84", 197, 541 - i),
        ):
            rows = [r for r in report["setup"] if r["arm"] == arm]
            assert len(rows) == 2 * len(family)
            assert {(r["language"], r["holdout"]) for r in rows} == {
                (lang, h) for lang in family for h in (True, False)
            }
            assert all(r["version"] == version and r["schema_tokens"] == schema for r in rows)
            summary = report["summary"][arm]
            assert summary["positive"] == summary["ungraded"] == 21 * len(family)
            assert summary["errors"] == 0 and summary["median_tokens"] == tokens
            assert summary["shown"] == summary["reached"] == 21 * len(hits)
            assert summary["shown_by_language"] == {l: 21 if l in hits else 0 for l in family}
    consistent(*results)
    repeats = [read(name) for name in ("recovery", "recovery-repeat")]
    for i, report in enumerate(repeats):
        header(report)
        assert {(r["language"], r["holdout"]) for r in report["setup"]} == {
            (lang, h) for lang in langs for h in (True, False)
        }
        assert len(report["setup"]) == 16
        assert all(
            r["tools"] == 45 and r["schema_tokens"] == 5210 and r["version"] == "1.1.84"
            for r in report["setup"]
        )
        stats = report["summary"]
        assert stats == retry.summarize(report["trials"])
        assert stats["trials"] == 336 and stats["first"] == 63 and stats["shown"] == stats["positive"] == 168
        assert stats["ungraded"] == stats["ungraded_with_hits"] == stats["ungraded_with_comments"] == 168
        assert not stats["missing"] and not stats["truncated"]
        assert stats["retried"] == 273 and stats["extra_calls"] == 819 and stats["tool_calls"] == 1155
        assert stats["median_total_tokens"] == (1404.5, 1400)[i]
        assert stats["first_tokens"] == (477.5, 476)[i]
        assert stats["median_extra_tokens"] == (944, 946)[i] and stats["median_extra_calls"] == 3
    consistent(*repeats)
    events = read("recovery-grants")
    records = events["observations"]
    assert events["reconciled"] == len(records) == len({e["check"] for e in records}) == 15
    assert {e["check"] for e in records if e["outcome"] == "denied"} == {"read_revoked", "explore_only"}
    assert {e["check"] for e in records if e["outcome"] == "error"} == {
        "source_off",
        "wrong_digest",
        "old_file_after_removal",
        "old_digest_after_refresh",
        "retention_removed",
        "previous_retained_file",
    }
    assert sum(e["outcome"] == "ok" for e in records) == 7
    print(
        "Across eight languages, all 168 lines visible after a text lookup. All 168 controls also matched text."
    )


def original_grep_answers(rows):
    """Diagnose formatting sensitivity, without changing the strict exact-site result."""
    recoverable = set()
    wrong = set()
    for (case, arm), row in zip(choices.schedule(), rows):
        if row["choice"] != "grep" or row["passed"] or len(row["sites"]) != 1:
            continue
        path, line, *text = row["sites"][0].split(":", 2)
        if not text:
            continue
        assert case.state == "saved" and line.isdecimal()
        assert choices.corpus.sources()[path].splitlines()[int(line) - 1] == text[0]
        stripped = [f"{path}:{line}"]
        if stripped == list(case.expected):
            assert row["response"] == case.outcome and choices.corpus.patch_passes(case, stripped)
            recoverable.add((case.key, arm))
        else:
            wrong.add((case.key, arm))
    assert recoverable == {("rename", k) for k in choices.ARMS if k not in {"compact", "native"}}
    assert wrong == {("test", k) for k in ("native", "explore", "skill")}


def verify_decisions(module, rows, *, interrupted=False):
    """Reapply fixed edit tests and compare answers against the pinned labels.

    The model's original view is not saved. Retain the measured coverage flags
    for packets, failed reads and missing literals instead of inventing visibility.
    """
    if interrupted:
        assert module is queries and len(rows) == 44
        assert sum(r["tokens"] for r in rows) == 103486 and sum(r["passed"] for r in rows) == 3
    else:
        assert len(rows) == len(list(module.schedule()))
    assert [r["number"] for r in rows] == list(range(1, len(rows) + 1))
    assert all(r["tokens"] == r["prompt_tokens"] + r["output_tokens"] for r in rows)
    if module is choices:
        assert choices.corpus.fingerprint() == choices.PIN
        if rows[0].get("menu", "initial") == "initial":
            original_grep_answers(rows)
        first = rows[0].get("menu", "initial") == "initial"
        assert len([r for r in rows if choices.ARMS[r["arm"]] is not None]) == 120
        assert all(r["retrieval"] == "ok" for r in rows)
        assert sum(r["choice"].startswith("mcp.") for r in rows) == (0 if first else 86)
        assert sum(r["choice"].startswith("cli.") for r in rows) == (33 if first else 62)
        assert sum(r["passed"] for r in rows) == (64 if first else 72)
        assert sum(r["truncated"] for r in rows) == (0 if first else 6)
        assert all(r["choice"] == "cli.explore_dependencies" for r in rows if r["truncated"])
        if not first:
            assert sum(r["choice"].startswith("mcp.") for r in rows if r["arm"] == "explore") == 22
            assert all(r["choice"].startswith("cli.") for r in rows if r["arm"] == "both")
        assert read("museum") == {
            t.key: {
                "question": t.question,
                "expected": list(t.expected),
                "status": t.outcome,
                "state": t.state,
                "edit": bool(t.edit),
            }
            for t in choices.corpus.TASKS
        }
        for (case, arm), row in zip(module.schedule(), rows):
            assert (case.key, arm) == (row["task"], row["arm"])
            exact = set(row["sites"]) == set(case.expected)
            patched = choices.corpus.patch_passes(case, row["sites"])
            assert patched is row["patch_passed"] and exact is row["exact"]
            correct = exact and row["response"] == case.outcome and patched is not False
            assert (correct and row["retrieval"] == "ok") is row["passed"]
        return
    assert module.tasks.fingerprint() == module.PIN
    for (i, case, arm, *_), row in zip(module.schedule(), rows):
        assert arm == row["arm"]
        exact = sorted(row["sites"]) == sorted(case.sites)
        status = row["status"] == case.status
        if module is guided:
            assert (i, case.key) == (row["domain"], row["key"])
            assert (exact and status and row["all_citations_in_packet"]) is row["passed"]
            continue
        if module is queries:
            assert (module.tasks.PROJECTS[i][0], case.kind) == (row["domain"], row["key"])
            allowed = {"read", "grep", "invalid"}
            if arm != "native":
                allowed.update({queries.TOOL, "tool_error"})
            assert len(row["actions"]) == 2
            for n, action in enumerate(row["actions"]):
                assert action["tool"] in allowed or (n == 1 and action["tool"] == "finish")
                assert action["cites"] >= 0 and action["read_ms"] >= 0
                if action["tool"] in {"read", "grep", queries.TOOL}:
                    assert re.fullmatch("[a-f0-9]{64}", action["text_sha256"])
                else:
                    assert action["text_sha256"] is None and action["cites"] == 0
            assert row["wall_s"] >= row["setup_s"] + row["inference_s"] - 0.002
        else:
            assert (module.tasks.DOMAINS[i][0], case.key) == (row["domain"], row.get("task", row.get("key")))
        verify = module.tasks.execute if module is edits else module.tasks.verify
        patched = verify(i, case, row["sites"])
        assert patched is row["patch"]
        valid_sites = exact and row["grounded"]
        if module is edits:
            assert row["exact_sites"] is valid_sites
        success = valid_sites and status
        if module is queries:
            assert row["matched"] is success
            success = success and row["evidence_observed"]
        assert (success and patched is not False) is row["passed"]


def reported_rows(title, expected):
    """Fail on a stale number in a published results table, even when the raw run is consistent."""
    lines = (HERE / "results.md").read_text(encoding="utf8").splitlines()
    (start,) = [i for i, line in enumerate(lines) if line.startswith("| " + title + " |")]
    actual = []
    for line in lines[start + 2 :]:
        if not line.startswith("| "):
            break
        actual.append([v.strip() for v in line.strip("|").split("|")])
    assert len(actual) == len(expected), (title, len(actual), len(expected))
    for row, predicted in zip(actual, expected):
        assert row == [str(x) for x in predicted], (title, row, predicted)


def paired_rows(results):
    labels = ("Native reads", "CLI", "CLI with skill", "Explore", "Compact", "Review", "Full", "Combined")
    for key, label in zip(choices.ARMS, labels):
        r = results[key]
        pairs = "—" if key == "native" else f"{r['gained']} / {r['lost']}"
        yield [
            label,
            r["passed"],
            r["edits"],
            pairs,
            f"{r['median_tokens']:,g}",
            f"{r['total_tokens']:,}",
            f"{r['median_seconds']:.2f}",
        ]


QUERY_MENUS = ("Native", "Add Explore", "Add Explore and examples")


def edit_breakdown(rows):
    """Separate retrieval misses from later decisions on the 24 positive questions."""
    for arm, name in zip(queries.ARMS, QUERY_MENUS, strict=True):
        subset = [r for r in rows if r["arm"] == arm and r["patch"] is not None]
        observed = [r for r in subset if r["evidence_observed"]]
        withheld = sum(r["status"] in {"unknown", "no_match"} for r in observed)
        invalid = sum(not r["grounded"] for r in observed)
        wrong = sum(r["status"] == "found" and not r["passed"] for r in observed)
        passed = sum(r["passed"] for r in subset)
        assert len(subset) == 24 and len(observed) == withheld + invalid + wrong + passed
        yield [name, len(subset) - len(observed), withheld, invalid, wrong, passed]


def query_tables(results):
    performance, cost = [], []
    for key, title in zip(queries.ARMS, QUERY_MENUS, strict=True):
        r = results[key]
        paired = r["versus_native"]
        assert r["total"] == 32 and r["edits"] == 24
        assert r["passed"] == r["verified_edits"] + r["abstentions_correct"]
        performance.append(
            [
                title,
                r["passed"],
                r["verified_edits"],
                r["abstentions_correct"],
                r["evidence_observed"],
                r["chose_explore"],
                "—" if key == "native" else f"{paired['gained']} / {paired['lost']}",
            ]
        )
        cost.append(
            [
                title,
                f"{r['median_tokens']:,g}",
                f"{r['total_tokens']:,}",
                f"{r['median_setup_s']:.2f}",
                f"{r['median_inference_s']:.2f}",
                f"{r['median_wall_s']:.2f}",
            ]
        )
    return performance, cost


def verify_interrupted_repeat(partial, completed):
    """The overlapping trials must remain separately inspectable and unweighted."""

    def decisions(item):
        timing = {"setup_s", "wall_s", "inference_s", "tokens", "prompt_tokens", "actions"}
        return (
            {k: v for k, v in item.items() if k not in timing},
            [{k: v for k, v in action.items() if k != "read_ms"} for action in item["actions"]],
        )

    assert len(partial) == 44 and len(completed) >= 45
    differences = []
    for a, b in zip(partial, completed[: len(partial)], strict=True):
        assert decisions(a) == decisions(b)
        if a["prompt_tokens"] != b["prompt_tokens"]:
            differences.append(b["prompt_tokens"] - a["prompt_tokens"])
    assert len(differences) == 8 and max(map(abs, differences)) == 14
    assert (completed[44]["number"], completed[44]["key"], completed[44]["arm"]) == (
        45,
        "runtime",
        "with_explore",
    )


def row_choices(initial, extra):
    """Compare two presentations on the same schedule. Keep trial families separate."""
    import replay_row_choices as lab

    lab.self_test()
    verify_decisions(queries, extra)
    assert {r["protocol"] for r in extra} == {lab.fingerprint()}
    for previous, current in zip(initial, extra, strict=True):
        assert (previous["arm"], previous["key"], previous["domain"]) == (
            current["arm"],
            current["key"],
            current["domain"],
        )
        assert current["variant"] == lab.VARIANTS[current["arm"]]
        assert (
            0 <= len(current["sites"]) <= current["available"] <= sum(r["cites"] for r in current["actions"])
        )
        labels = current["labels"]
        if current["variant"] != "named_rows":
            assert not labels
            continue
        assert len(labels) == 2
        for name, action in zip(labels, current["actions"], strict=True):
            assert name in {*lab.ALIASES, *queries.READS, "invalid", "finish"}
            if name in lab.ALIASES:
                assert action["tool"] in (queries.TOOL, "invalid", "tool_error")
            else:
                assert action["tool"] in (name, "invalid")

    def group(rows, arm):
        return [r for r in rows if r["arm"] == arm]

    summary = queries.summary(extra)["results"]
    titles = {
        "native": "Native with row IDs",
        "with_explore": "Named lookups with row IDs",
        "with_examples": "Examples with row IDs",
    }
    counts = []
    costs = []
    overlaps = []
    for arm, label in titles.items():
        result = summary[arm]
        assert result["total"] == 32 and result["edits"] == 24
        paired = result["versus_native"]
        change = "—" if arm == "native" else f"{paired['gained']} / {paired['lost']}"
        counts.append(
            [
                label,
                result["passed"],
                result["verified_edits"],
                result["abstentions_correct"],
                result["chose_explore"],
                change,
            ]
        )
        costs.append(
            [
                label,
                f"{result['median_tokens']:,g}",
                f"{result['total_tokens']:,}",
                f"{result['median_wall_s']:.2f}",
            ]
        )
        if arm == "with_explore":
            continue
        before, now = group(initial, arm), group(extra, arm)
        changes = queries.guided.paired(now, before)

        def actions(record):
            return [(a["tool"], a["text_sha256"], a["cites"]) for a in record["actions"]]

        same = [(a, b) for a, b in zip(before, now, strict=True) if actions(a) == actions(b)]
        overlaps.append(
            [
                label,
                len(same),
                changes["gained"],
                changes["lost"],
                sum(a["passed"] for a, b in same),
                sum(b["passed"] for a, b in same),
            ]
        )
    return counts, costs, overlaps


def row_report():
    def load_trials(name):
        with (EVIDENCE / f"{name}.jsonl").open(encoding="utf8") as data:
            return [json.loads(line, object_pairs_hook=pilot.unique) for line in data]

    counts, costs, overlaps = row_choices(load_trials("queries"), load_trials("rows"))
    reported_rows("Numbered view", counts)
    reported_rows("Numbered cost", costs)
    reported_rows("Compared with original", overlaps)
    print("Replayed 96 additional choices on the same 32 questions. Separate from the primary studies.")


def reported_costs():
    totals = read("agents")
    reported_rows("First run", list(paired_rows(totals["coding"])))
    if "labeled" in totals:
        reported_rows("Labeled run", list(paired_rows(totals["labeled"])))
    if "queries" in totals:
        performance, cost = query_tables(totals["queries"]["results"])
        reported_rows("Query choices", performance)
        reported_rows("Query costs", cost)
    for key, title, names in [
        ("guided", "Method", ("Git with context", "Complete tiny project", "Explore via Codex", "CLI brief")),
        (
            "sites",
            "Evidence supplied",
            ("Git with context", "Read all", "Full Explore", "Relationships alone"),
        ),
    ]:
        rows = []
        for label, r in zip(names, totals[key]["results"].values()):
            cost = [f"{r['median_tokens']:,g}", f"{r['total_tokens']:,}"]
            duration = f"{r['median_inference_s']:.2f} s"
            if key == "guided":
                counts = [r["correct_positive"], r["correct_negative"]]
                duration = f"{r['median_read_ms']:g} ms / " + duration
            else:
                counts = [r["shown"], r["verified_edits"], r["abstentions_correct"]]
            rows.append([label, r["passed"], *counts, *cost, duration])
        reported_rows(title, rows)
    first = []
    for name, label, git in [
        ("blind-final", "Museum", "Git literal"),
        ("blind-sites", "Six workspaces", "Git with context"),
    ]:
        data = read(name)
        for arm, tool in [
            ("git" if name == "blind-final" else "git_context", git),
            ("codegraph", "CodeGraph"),
            ("contextvoyage", "ContextVoyage"),
        ]:
            r = data["summary"][arm]
            matches = [t for t in data["trials"] if t["arm"] == arm]
            for metric, column in [
                ("answer_tokens", "median_tokens"),
                ("schema_tokens", "median_schema_tokens"),
                ("ms", "median_ms"),
            ]:
                assert round(median(t[metric] for t in matches), 2) == r[column]
            assert sum(t["shown"] for t in matches) == r["shown"]
            first.append(
                [
                    f"{label} · {tool}",
                    f"{r['complete']} / {r['positive']}",
                    f"{r['shown']} / {r['required']}",
                    f"{r['median_tokens']:,g}",
                    f"{r['median_schema_tokens']:,g}",
                    f"{r['median_ms']:,.2f}",
                ]
            )
    reported_rows("Set · interface", first)
    languages = read("multilingual")
    rows = []
    for arm, name in [
        ("literal", "Git literal"),
        ("codegraph", "CodeGraph Explore"),
        ("contextvoyage", "ContextVoyage Explore without compilers"),
        ("compiler", "ContextVoyage Explore with compilers, four applicable languages only"),
    ]:
        r = languages["summary"][arm]
        startup = [t for t in languages["setup"] if t["arm"] == arm]
        times = [f"{median(t[key] for t in startup):,.0f}" for key in ("build_ms", "session_ms")]
        rows.append(
            [
                name,
                f"{r['shown']} / {r['positive']}",
                r["ungraded"],
                f"{r['median_tokens']:,g}",
                f"{r['median_lines']:g}",
                f"{r['median_ms']:.2f}",
                " / ".join(times),
            ]
        )
    reported_rows("Interface", rows)
    rounds = []
    for mode, title in (("auto", "Automatic"), ("none", "No source")):
        result = read("session-final")["results"][mode]
        a, b = result["rounds"]
        assert (a["full"], a["brief"]) == (b["full"], b["brief"])
        saved = 100 * (1 - (a["prompt"] + b["prompt"]) / (a["full"] + b["full"]))
        assert round(saved, 2) == result["combined_saving_percent"]
        rounds.append(
            [
                title,
                f"{a['full']:,}",
                f"{a['brief']:,}",
                f"{a['prompt']:,}",
                f"{b['prompt']:,}",
                f"{b['saving_percent']:.2f}%",
                f"{saved:.2f}%",
            ]
        )
    reported_rows("Source policy", rounds)


def studies(compare_tree):
    blind = read("blind-final")
    if compare_tree:
        inputs = source_digest()
        # Pin both complete trees. The release changes just the package and Helm
        # versions and the changelog heading. Keep the measured preview immutable.
        if inputs == read("verification")["inputs"]:
            expected_python = blind["python_tree_sha256"]
            print("Matched the measured preview inputs.")
        else:
            assert inputs == {
                "files": 747,
                "sha256": "649870c6b72369d0a61f5d855d3ee53f65d750ed21116865230a06eedcfd8462",
            }, "Checkout differs from both the measured preview and v1.1.85"
            expected_python = "7d6fd05c8a3af14649898baf8e08eba3f4c45dcb1501f2226355b8de384f5772"
            print("Matched the v1.1.85 release inputs.")
        tree = hashlib.sha256()
        for file in sorted((ROOT / "contextvoyage").rglob("*.py")):
            if "node_modules" not in file.parts:
                tree.update(file.relative_to(ROOT).as_posix().encode() + b"\0" + file.read_bytes() + b"\0")
        assert tree.hexdigest() == expected_python, "Package source differs from the expected tree"
    for search, extended in ((blind, False), (read("blind-sites"), True)):
        assert search["python_tree_sha256"] == blind["python_tree_sha256"]
        names = {"contextvoyage", "codegraph", "git_context" if extended else "git"}
        assert set(search["summary"]) == names
        assert search["corpus_sha256"] == (sites.PIN if extended else choices.PIN)
        counts = {key: len(needed) for _, _, _, cases in searches.cases(extended) for key, _, needed in cases}
        assert len(search["trials"]) == 3 * len(counts)
        for name, totals in search["summary"].items():
            rows = [t for t in search["trials"] if t["arm"] == name]
            assert {r["task"]: r["required"] for r in rows} == counts
            positives = sum(bool(n) for n in counts.values())
            assert totals["positive"] == positives
            assert totals["ungraded_abstentions"] == len(counts) - positives
            assert sum(r["required"] for r in rows) == totals["required"] == sum(counts.values())
            assert sum(r["complete"] is True for r in rows) == totals["complete"]
            assert sum(r["text_complete"] is True for r in rows) == totals["text_complete"]
            assert sum("error" in r for r in rows) == totals["tool_errors"]
            assert [r["task"] for r in rows if r["complete"] is False] == totals["failures"]
            assert all(r["complete"] is None for r in rows if not r["required"])
    for mode in ("auto", "none"):
        group = read("session-final")["results"][mode]
        assert group["requests"] == 38 and group["all_answers_equal"]
        a, b = group["rounds"]
        assert not a["references"] and b["references"] == 19
        assert b["saving_percent"] == round(100 * (1 - b["prompt"] / b["full"]), 2) >= 30
    # Validate the original observations separately. They are not extra paired trials.
    log = (EVIDENCE / "queries-interrupted.jsonl").read_text(encoding="utf8")
    partial = [json.loads(line, object_pairs_hook=pilot.unique) for line in log.splitlines()]
    verify_decisions(queries, partial, interrupted=True)
    totals = read("agents")
    trials = 0
    for name, module, size in (
        ("coding", choices, 192),
        ("guided", guided, 160),
        ("patch", edits, 60),
        ("sites", sites, 240),
        ("labeled", choices, 192),
        ("queries", queries, 96),
    ):
        path = EVIDENCE / (name + ".jsonl")
        rows = [json.loads(line, object_pairs_hook=pilot.unique) for line in path.read_text().splitlines()]
        assert len(rows) == size
        verify_decisions(module, rows)
        assert module.summary(rows) == totals[name], name
        if name in ("coding", "labeled"):
            assert {r.get("menu", "initial") for r in rows} == {"labeled" if name == "labeled" else "initial"}
        if name == "queries":
            verify_interrupted_repeat(partial, rows)
            reported_rows("Edit outcomes", list(edit_breakdown(rows)))
        trials += len(rows)
    assert trials == 940
    reported_costs()
    return trials


def main():
    if not __debug__:
        raise SystemExit("Enable assertions to verify the measurements")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-tree",
        action="store_true",
        help="Verify the complete set of listed inputs and package code against the preview or v1.1.85.",
    )
    parser.add_argument(
        "--above", type=Decimal, help="Check a strict overall target after verifying evidence."
    )
    parser.add_argument(
        "--archives", type=Path, metavar="DIR", help="Also verify the exact wheel and source archive in DIR."
    )
    args = parser.parse_args()
    states = backlog()
    first_use()
    check_client_worksheet()
    check_team_worksheet()
    operations()
    team_storage()
    languages()
    performance()
    write_projection()
    order_report()
    engineering(args.archives)
    direct_names()
    trials = studies(args.check_tree)
    row_report()
    old, total = scorecard()
    print("Roadmap", dict(states))
    print(f"Recomputed summaries for {trials} local model trials. No human observations inferred.")
    print(f"Weighted assessment {old:.1f} → {total:.1f} / 100. Grades are reviewer judgments.")
    if args.above is not None and total <= args.above:
        raise SystemExit("Above-target condition is unmet")


if __name__ == "__main__":
    main()
