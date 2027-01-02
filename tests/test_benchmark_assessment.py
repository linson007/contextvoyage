"""Offline checks for the paired comparisons. No classifier or external client."""

import importlib.util
import io
import json
import sys
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import benchmark_blind_search as blind
from benchmarks import benchmark_client_queries as queries
from benchmarks import benchmark_coding_tasks as choices
from benchmarks import benchmark_edit_scope as scoped
from benchmarks import benchmark_evidence_sites as views
from benchmarks import benchmark_guided_tasks as guided
from benchmarks import benchmark_patch_choices as edits
from benchmarks import benchmark_relationships as discovery
from benchmarks import benchmark_site_choices as selection
from benchmarks import benchmark_site_forms as forms
from benchmarks import benchmark_site_review as editor
from benchmarks import benchmark_tool_parity as parity


class AssessmentTests(unittest.TestCase):
    @unittest.skipUnless(
        sys.platform in ("darwin", "linux")
        and importlib.util.find_spec("jwt")
        and importlib.util.find_spec("cryptography"),
        "Unix gateway and identity extra",
    )
    def test_long_team_run_uses_short_credentials_and_checks_rotated_audits(self):
        from benchmarks import benchmark_team as team
        from contextvoyage import identity

        with TemporaryDirectory() as tmp:
            issuer, tokens = team.credentials(Path(tmp), 1, ["orders"], 14400)
            policy = json.loads(issuer.read_text())
            self.assertNotIn("max_token_seconds", policy)
            self.assertEqual(identity.folders_for_token(policy, tokens[0]), ["orders"])
        # Force the renewal window and small audit segments without waiting an hour.
        output = io.StringIO()
        with (
            patch.object(team, "TOKEN_SECONDS", 300),
            patch.object(team.gateway, "AUDIT_BYTES", 512),
            redirect_stdout(output),
        ):
            team.benchmark(
                users=10,
                teams=3,
                clients=2,
                workers=2,
                sites=True,
                rotate_grants=True,
                max_rounds=2,
                interval=1,
            )
        first, second, summary = map(json.loads, output.getvalue().splitlines())
        self.assertEqual([first["denied"], second["denied"]], [1, 1])
        self.assertEqual(summary, dict(verified_requests=20, denied=2, audited_subjects=10, renewals=2))
        with self.assertRaises(ValueError):
            team.benchmark(max_rounds=2, duration=1)

    def test_editor_selection_evidence_and_costs(self):
        self.assertEqual(editor.tasks.fingerprint(), editor.PIN)
        plan = list(editor.schedule())
        self.assertEqual(len(plan), len(set(plan)))
        self.assertEqual(Counter(a for i, t, a in plan), dict.fromkeys(editor.ARMS, 180))
        counts = Counter()
        records = []
        for n, (i, task, arm) in enumerate(plan, 1):
            subset = len(task.lines) == 1
            if arm == "review":
                counts[task.key] += 1
            visible = list(task.lines)
            if subset or task.key in ("outside", "runtime"):
                visible.append("elsewhere/source.py:1")
            selected = visible if arm == "all" else list(task.lines)
            ambiguous = task.key in ("ambiguous", "two_databases")
            status = "found" if selected else task.status
            values = dict(
                status=status,
                selected=selected,
                available=visible,
                ambiguous=ambiguous,
                search_empty=task.key == "absent",
                omitted=int(task.key == "protected"),
            )
            if arm == "scoped" or (arm == "git" and visible):
                route = "decided"
            elif arm == "git":
                route = "no_eligible_lines"
            elif visible:
                route = "selected" if selected else "abstained"
            elif ambiguous:
                route = "ambiguous"
            else:
                route = "protected_only" if task.key == "protected" else "no_visible_matches"
            calls = int(arm != "all" and (arm == "scoped" or bool(visible)))
            tokens = (8 if arm == "review" else 10) * calls
            records.append(
                dict(
                    number=n,
                    domain=editor.tasks.DOMAINS[i][0],
                    key=task.key,
                    arm=arm,
                    setup_s=1,
                    wall_s=2,
                    route=route,
                    calls=calls,
                    input_tokens=tokens - calls,
                    output_tokens=calls,
                    tokens=tokens,
                    **values,
                    **editor.score(i, task, values),
                )
            )
        self.assertEqual(
            counts, {**dict.fromkeys(editor.tasks.ROLES, 24), **dict.fromkeys(editor.tasks.CONTROLS, 10)}
        )
        result = editor.summary(records)
        self.assertTrue(result["criteria_met"])
        self.assertEqual(result["results"]["all"]["passed"], 100)
        self.assertEqual(result["results"]["review"]["model_calls"], 140)
        self.assertEqual(result["results"]["review"]["subset_passed"], 60)
        self.assertIsNone(result["review_vs"]["all"]["median_token_reduction_percent"])
        self.assertEqual(result["review_vs"]["scoped"]["median_token_reduction_percent"], 20)
        with self.assertRaises(ValueError):
            editor.summary(records[1:])
        first = records[0]
        for edit in (
            dict(route="ignored"),
            dict(calls=5),
            dict(passed=not first["passed"]),
            dict(tokens=-1),
            dict(error="invalid", passed=True),
        ):
            with self.assertRaises(ValueError):
                editor.summary([dict(first, **edit), *records[1:]])
        for r in records:
            if r["arm"] == "scoped":
                r.update(input_tokens=8, tokens=9)
        self.assertFalse(editor.summary(records)["criteria_met"])

    def test_protected_and_invalid_selections_cannot_pass(self):
        i, task, _ = next(row for row in scoped.schedule() if row[1].lines)
        files, policy, _ = scoped.tasks.project(i)
        scope = scoped.EditScope(policy)
        excluded = next(p for p in files if p.startswith(policy[0])) + ":1"
        seen = [*task.lines, excluded]
        for invalid in ([], [0], [True], [1.0], [1, 1], [len(seen) + 1], "1"):
            result = scoped.decide(i, task, scope, dict(status="found", rows=invalid), {}, seen, self.fail)
            self.assertIsNone(result["status"])
            self.assertFalse(result["passed"])
        answer = dict(status="found", rows=list(range(1, len(seen) + 1)))
        result = scoped.decide(i, task, scope, answer, {}, seen, lambda ids: seen)
        self.assertTrue(result["selected_protected"])
        self.assertFalse(result["passed"] or result["patch"])
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            scoped.decide(i, task, scope, answer, {}, seen, lambda ids: [])

    def test_edit_scope_replays_a_complete_paired_schedule(self):
        self.assertEqual(scoped.tasks.fingerprint(), scoped.PIN)
        schedule = list(scoped.schedule())
        self.assertEqual(len(set(schedule)), 360)
        self.assertEqual(Counter(arm for i, task, arm in schedule), dict.fromkeys(scoped.ARMS, 90))
        records = []
        for n, (i, task, arm) in enumerate(schedule, 1):
            scope = scoped.EditScope(scoped.tasks.project(i)[1])
            selected = list(task.lines)
            available = selected or (["editable/item.py:1"] if task.key in ("runtime", "outside") else [])
            packet = dict(
                status="ambiguous" if task.key in ("ambiguous", "two_databases") else "matched",
                empty_literal_search=task.key == "absent",
                protected_omitted=int(task.key == "protected"),
            )
            reply = dict(status=task.status, rows=list(range(1, len(selected) + 1)))
            result = scoped.decide(i, task, scope, reply, packet, available, lambda ids: selected)
            self.assertTrue(result["passed"])
            tokens = 8 if arm == "scoped" else 10
            records.append(
                dict(
                    number=n,
                    domain=scoped.tasks.DOMAINS[i][0],
                    key=task.key,
                    arm=arm,
                    grounded=True,
                    input_tokens=tokens - 1,
                    output_tokens=1,
                    tokens=tokens,
                    wall_s=1,
                    **result,
                )
            )
        result = scoped.summary(records)
        self.assertTrue(result["criteria_met"])
        self.assertEqual(result["results"]["scoped"]["edits_passed"], 60)
        self.assertEqual(result["results"]["scoped"]["subset_passed"], 15)
        self.assertEqual(result["scoped_vs"]["visible"]["paired_interval"], [0, 0])
        for changed in (records[:-1], records[::-1]):
            with self.assertRaises(ValueError):
                scoped.summary(changed)
        for edit in (dict(passed=False), dict(input_tokens=-1), dict(status="invalid"), dict(tokens=1)):
            with self.assertRaises(ValueError):
                scoped.summary([dict(records[0], **edit), *records[1:]])
        # A tie against one of the primary controls is insufficient.
        for row in records:
            if row["arm"] == "visible":
                row.update(tokens=8, input_tokens=7)
        self.assertFalse(scoped.summary(records)["criteria_met"])

    def test_host_form_reproduces_the_frozen_relationship_menu(self):
        from contextvoyage import graph
        from contextvoyage.explore_session import SiteForm

        form = SiteForm(next(t for t in graph.TOOLS if t["name"] == "contextvoyage_explore"))
        self.assertEqual(form.actions, forms.ROLES)
        for i, task, arm in forms.schedule():
            if arm == "form":
                args = form.arguments(dict(action=task.role, query=task.query), source="auto")
                self.assertEqual(args, dict(selection.query(task), source="auto"))

    def test_vector_check_explains_missing_cache_without_downloading(self):
        from contextvoyage import semantic

        with TemporaryDirectory() as tmp, patch.object(semantic, "DIRECTORY", Path(tmp) / "minilm"):
            with patch.object(semantic, "urlopen", side_effect=AssertionError("network")):
                with self.assertRaisesRegex(SystemExit, "contextvoyage.semantic fetch"):
                    parity.semantic_cache()
                self.assertFalse(semantic.DIRECTORY.exists())
                semantic.DIRECTORY.mkdir()
                for name in semantic.FILES:
                    (semantic.DIRECTORY / Path(name).name).write_bytes(b"wrong")
                with self.assertRaisesRegex(SystemExit, "Cannot verify"):
                    parity.semantic_cache()
                with patch.object(semantic, "artifacts", return_value=iter([b"verified"])):
                    self.assertEqual(parity.semantic_cache(), str(Path(tmp).resolve()))

    def test_request_form_receives_only_the_instruction(self):
        i, task, _ = next(row for row in forms.schedule() if row[1].key == "absent")
        self.assertEqual(len(list(forms.schedule())), 120)
        inputs = []
        choices = iter([dict(action="git", query="another.word"), dict(status="no_match", rows=[])])

        def offline(policy, prompt, schema):
            inputs.append(json.loads(prompt))
            return next(choices), dict(prompt_tokens=4, completion_tokens=2, total_tokens=6)

        with (
            patch.object(forms, "infer", side_effect=offline),
            patch.object(selection, "git_rows", return_value=dict(rows=[], empty_literal_search=True)),
        ):
            row = forms.trial(i, task, "native", (Path("/synthetic/root"), None, None))
        self.assertEqual(inputs[0], dict(instruction=task.instruction, actions=forms.GIT))
        self.assertEqual(row["tokens"], 12)
        self.assertTrue(row["exact"])
        self.assertFalse(row["supported"] or row["passed"])
        for bad in ("--option", "../other", "a && b", "", "foo\nbar", 3, True):
            with self.assertRaises(ValueError):
                forms.read(None, dict(action="git", query=bad), forms.GIT)
        with self.assertRaises(ValueError):
            forms.read(None, dict(action="consumers", query=task.query), forms.GIT)

    def test_known_target_selection_checks_identifiers_and_scope(self):
        i, task, _ = next(row for row in selection.schedule() if row[1].lines)
        seen = list(task.lines)
        for bad in ([], [0], [-1], [True], [1.0], [1, 1], [len(seen) + 1], "1"):
            result = selection.grade(i, task, {"rows": bad, "status": "found"}, {}, seen, self.fail)
            self.assertFalse(result["passed"] or result["grounded"])
        for key in ("absent", "ambiguous", "two_databases"):
            i, task, _ = next(row for row in selection.schedule() if row[1].key == key)
            reply = dict(rows=[], status=task.status)
            result = selection.grade(i, task, reply, {}, [], self.fail)
            self.assertTrue(result["exact"])
            self.assertFalse(result["passed"] or result["supported"])

    def test_known_target_replays_every_decision_before_counting(self):
        self.assertEqual(selection.tasks.fingerprint(), selection.PIN)
        records = []
        for n, (i, task, arm) in enumerate(selection.schedule(), 1):
            rows = list(task.lines)
            reply = dict(rows=list(range(1, len(rows) + 1)), status=task.status)
            packet = dict(status="ambiguous" if not rows else "matched", empty_literal_search=not rows)
            result = selection.grade(i, task, reply, packet, rows, lambda ids: [rows[k - 1] for k in ids])
            self.assertTrue(result["passed"])
            tokens = 8 if arm == "sites" else 10
            records.append(
                dict(
                    number=n,
                    domain=selection.tasks.DOMAINS[i][0],
                    key=task.key,
                    arm=arm,
                    tokens=tokens,
                    input_tokens=tokens - 1,
                    output_tokens=1,
                    wall_s=1,
                    **result,
                )
            )
        score = selection.summary(records)
        self.assertTrue(score["criteria_met"])
        self.assertEqual(score["results"]["sites"]["edits_passed"], 40)
        self.assertEqual(score["sites_vs"]["git"]["paired_interval"], [0, 0])
        for changed in (records[:-1], records[::-1], [dict(records[0], passed=False), *records[1:]]):
            with self.assertRaises(ValueError):
                selection.summary(changed)
        row = next(r for r in records if r["arm"] == "sites" and r["patch"] is None)
        row.update(passed=False, exact=False, grounded=False, error="RuntimeError", status=None, tokens=None)
        score = selection.summary(records)
        self.assertFalse(score["criteria_met"])
        self.assertEqual(score["results"]["sites"]["controls_passed"], 19)
        self.assertEqual(score["results"]["sites"]["errors"], {"RuntimeError": 1})

    def test_autonomous_discovery_pin_and_schedule(self):
        self.assertEqual(discovery.tasks.fingerprint(), discovery.PIN)
        self.assertEqual(len(list(discovery.schedule())), 324)
        with self.assertRaises(ValueError):
            discovery.check([])

    def test_codex_session_uses_local_project_tools_without_background_plugin_fetches(self):
        from benchmarks import benchmark_client_setup as setup

        with TemporaryDirectory() as folder:
            root = Path(folder)
            original = {"HOME": folder, "CODEX_HOME": str(root / "isolated")}
            # Stop at process creation. This regression must also run without a Codex installation.
            with patch.object(setup.subprocess, "Popen", side_effect=FileNotFoundError) as launch:
                with self.assertRaises(FileNotFoundError), setup.codex_tools(root, original):
                    self.fail("A session should not start when the executable is missing")
            command = launch.call_args.args[0]
            self.assertIn("app-server", command)
            disabled = {command[i + 1] for i, flag in enumerate(command) if flag == "--disable"}
            self.assertTrue({"apps", "plugins"} <= disabled)
            child = launch.call_args.kwargs["env"]
            self.assertEqual(child["GIT_ALLOW_PROTOCOL"], "file")
            self.assertEqual(child["CODEX_HOME"], original["CODEX_HOME"])
            self.assertNotIn("GIT_ALLOW_PROTOCOL", original)

    def test_blind_sets_use_materialized_source_and_no_credit_for_an_empty_label(self):
        for extended, total, positive, required in ((False, 24, 19, 23), (True, 60, 42, 54)):
            rows = {}
            for _, _, files, cases in blind.cases(extended):
                for key, _, sites in cases:
                    self.assertNotIn(key, rows)
                    expected = {}
                    for site in sites:
                        p, n = site.rsplit(":", 1)
                        expected[site] = files[p].splitlines()[int(n) - 1].strip()
                    rows[key] = blind.grade(expected, set(), expected)
                    self.assertIs(blind.grade({}, set(), expected)["complete"], False if sites else None)
            self.assertEqual(len(rows), total)
            self.assertEqual(sum(r["complete"] is True for r in rows.values()), positive)
            self.assertEqual(sum(r["required"] for r in rows.values()), required)
        text = "store/job.py:1  def cost():\nstore/job.py:2     return 3\nstore/job.py:3 "
        lines, pointers = blind.normalize(text, "git_context")
        self.assertEqual(
            lines, {"store/job.py:1": "def cost():", "store/job.py:2": "return 3", "store/job.py:3": ""}
        )
        self.assertFalse(pointers)

    def test_query_edits_and_unknowns_require_retrieved_evidence(self):
        self.assertEqual(queries.tasks.fingerprint(), queries.PIN)
        plan = list(queries.schedule())
        self.assertEqual(len(set(plan)), 96)
        self.assertEqual(Counter(arm for _, _, arm in plan), dict.fromkeys(queries.ARMS, 32))
        with self.assertRaises(ValueError):
            queries.summary([])
        for i, case, arm in plan:
            if arm != "native":
                continue
            files, _ = queries.tasks.project(i)
            seen = {f"{p}:{n}" for p, body in files.items() for n, _ in enumerate(body.splitlines(), 1)}
            answer = {"status": case.status, "sites": list(case.sites)}
            search = [queries.tasks.PROJECTS[i][5] + ".retry", "archived_value"]
            self.assertTrue(queries.grade(i, case, answer, seen, search)["passed"])
            if case.kind != "runtime":
                self.assertFalse(queries.grade(i, case, answer, set(), [])["passed"])
            if case.sites:
                self.assertFalse(queries.tasks.verify(i, case, case.sites[:-1]))
                wrong = [*case.sites, "archive/worker.py:2"]
                self.assertFalse(queries.tasks.verify(i, case, wrong))
                answer["sites"] *= 2
                self.assertFalse(queries.grade(i, case, answer, seen, search)["passed"])

    def test_queries_use_a_closed_read_menu_and_exact_file_names(self):
        files, cases = queries.tasks.project(0)
        for tool, value in (
            ("read", "../policy.py"),
            ("grep", ""),
            ("grep", "new\nline"),
            ("grep", "x" * 513),
            ("other", "depot/policy.py"),
            (queries.TOOL, "bins"),
        ):
            action = {"tool": tool, "text": value}
            name, _, refs = queries.evidence(action, queries.READS, files, None, None, None)
            self.assertEqual((name, refs), ("invalid", set()))
        answers = iter(
            [
                {"tool": "read", "text": "depot/worker.py"},
                {"tool": "finish", "text": ""},
                {"status": "found", "sites": list(cases[0].sites)},
            ]
        )

        def prescribed(system, prompt, schema):
            return next(answers), {"total_tokens": 3, "prompt_tokens": 2, "completion_tokens": 1}

        result = queries.trial(0, cases[0], "native", files, None, None, None, prescribed)
        self.assertTrue(result["passed"] and result["patch"])
        self.assertEqual([a["tool"] for a in result["actions"]], ["read", "finish"])
        self.assertEqual(result["tokens"], 9)

    def test_protocol_fixture_streams_the_same_read_and_result(self):
        from benchmarks.benchmark_claude_protocol import CALL, DONE, PREFIX, check_protocol, response
        from benchmarks.benchmark_client_setup import QUERY, TOOL

        for block in [
            dict(type="tool_use", id=CALL, name=PREFIX + TOOL, input=QUERY),
            dict(type="text", text=DONE),
        ]:
            mime, raw = response(block, False)
            self.assertEqual(mime, "application/json")
            body = json.loads(raw)
            self.assertEqual(body["content"], [block])
            mime, raw = response(block, True)
            self.assertEqual(mime, "text/event-stream")
            events = [json.loads(s[6:]) for s in raw.decode().splitlines() if s.startswith("data: ")]
            self.assertEqual(
                [e["type"] for e in events],
                [
                    "message_start",
                    "content_block_start",
                    "content_block_delta",
                    "content_block_stop",
                    "message_delta",
                    "message_stop",
                ],
            )
            payload = events[1]["content_block"]
            update = events[2]["delta"]
            if "input" in block:
                payload["input"] = json.loads(update["partial_json"])
            else:
                payload["text"] = update["text"]
            self.assertEqual(payload, block)
            self.assertEqual(events[-2]["delta"]["stop_reason"], body["stop_reason"])
        for name in ["analyze_impact", TOOL]:
            with self.assertRaises(ValueError):
                check_protocol(None, {}, {"analyze_impact"}, name, {}, None)

    def test_full_profile_requests_round_trip_through_the_cli(self):
        from benchmarks.benchmark_tool_parity import argv, comparable, questions
        from contextvoyage import cli, graph

        inputs = questions("provider-key", "a" * 64)
        parser = cli.build_parser()
        self.assertEqual(set(inputs), set(graph.FUNCTIONS))
        for descriptor in graph.TOOLS:
            name = descriptor["name"]
            with self.subTest(name=name):
                args = inputs[name]
                command = argv(name, descriptor["inputSchema"], args)
                parsed = vars(parser.parse_args(command))
                self.assertEqual(args, {k: parsed[k] for k in args})
        example = {"snapshot_info": {"analyzed_at": 1, "generation": "one"}, "analyzed_at": 2}
        self.assertEqual(comparable([example]), [{"snapshot_info": {"generation": "one"}, "analyzed_at": 2}])

    def test_every_transport_label_and_adapter_is_present(self):
        from contextvoyage import graph

        class Listing:
            def send(self, number, method, args):
                return {"tools": graph.TOOLS}

        with TemporaryDirectory() as folder:
            trial = choices.Trial(Path(folder).resolve(), "saved")
            menu = trial.prepare("both", choices.corpus.TASKS[10], Listing(), "help", labeled=True)
            self.assertEqual(len(trial.choices), 2 * len(graph.TOOLS) + len(choices.NATIVE) + 1)
            self.assertTrue(all(label in menu for label in trial.choices))
            self.assertEqual(set(trial.args), set(choices.SCHEMAS))
            for name, args in trial.args.items():
                schema = choices.SCHEMAS[name]
                self.assertTrue(set(schema["required"]) <= args.keys() <= schema["properties"].keys(), name)

    def test_relation_study_oracles_and_pairing(self):
        self.assertEqual(views.tasks.fingerprint(), views.PIN)
        plan = list(views.schedule())
        self.assertEqual(len(plan), 240)
        self.assertEqual(len(set(plan)), len(plan))
        with self.assertRaises(ValueError):
            views.summary([])
        rows = []
        for i, task, arm in plan:
            files, _ = views.tasks.fixture(i)
            for site in task.sites:
                filename, n = site.split(":")
                self.assertTrue(files[filename].splitlines()[int(n) - 1].strip())
            answer = {"status": task.status, "sites": list(task.sites)}
            packet = {"sites": [{"at": site} for site in task.sites]}
            outcome = views.grade(i, task, "citation_view", packet, answer)
            self.assertTrue(outcome["passed"])
            for bad in (None, {}, ["missing:1"], [True]):
                invalid = views.grade(i, task, "citation_view", packet, dict(answer, sites=bad))
                self.assertFalse(invalid["passed"])
            if task.change:
                self.assertFalse(views.tasks.verify(i, task, ()))
                self.assertFalse(views.tasks.verify(i, task, ("draft/notes.py:2",)))
            rows.append(
                dict(
                    domain=views.tasks.DOMAINS[i][0],
                    key=task.key,
                    arm=arm,
                    tokens=100,
                    read_ms=1,
                    inference_s=1,
                    **outcome,
                )
            )
        report = views.summary(rows)
        for summary in report["results"].values():
            self.assertEqual(summary["passed"], 60)
            self.assertEqual(summary["verified_edits"], 24)
            self.assertEqual(summary["abstentions_correct"], 18)
        for contrast in report["citation_view_vs"].values():
            self.assertEqual(contrast["by_template"]["paired_sign_flip_p"], 1)
            self.assertEqual(contrast["by_domain"]["paired_sign_flip_p"], 1)
        self.assertEqual(report["fallback_simulation"]["full_responses"], 18)
        self.assertEqual(report["fallback_simulation"]["passed"], 60)
        item = next(r for r in rows if r["arm"] == "citation_view" and r["has_sites"])
        item["passed"] = False
        self.assertEqual(views.summary(rows)["fallback_simulation"]["passed"], 59)
        item["has_sites"] = False
        self.assertEqual(views.summary(rows)["fallback_simulation"]["passed"], 60)
        rows[-1] = rows[0]
        with self.assertRaises(ValueError):
            views.summary(rows)

    def test_manifests_and_pairing(self):
        self.assertEqual(choices.corpus.fingerprint(), choices.PIN)
        self.assertEqual(guided.tasks.fingerprint(), guided.PIN)
        self.assertEqual(edits.tasks.fingerprint(), edits.PIN)
        arms = list(choices.schedule())
        self.assertEqual(len(arms), 24 * 8)
        self.assertEqual(Counter((t.key, a) for t, a in arms).most_common(1)[0][1], 1)
        fixed = list(guided.schedule())
        self.assertEqual(len(fixed), 40 * 4)
        self.assertEqual(len({(d, t.key, a) for d, t, a in fixed}), len(fixed))
        held = list(edits.schedule())
        self.assertEqual(len(held), 30 * 2)
        self.assertEqual(len({(d, t.key, a) for d, t, a, _ in held}), len(held))
        for left, right in zip(held[::2], held[1::2]):
            self.assertEqual(left[:2], right[:2])
            self.assertNotEqual(left[2], right[2])
            self.assertEqual(
                [k for k in left[3] if k in edits.NATIVE], [k for k in right[3] if k in edits.NATIVE]
            )
            for _, _, arm, displayed in (left, right):
                self.assertEqual(displayed, edits.MENUS[arm])
                self.assertEqual(edits.TOOL in displayed, arm == "with_explore")
        for experiment in (choices, guided, edits):
            with self.assertRaises(ValueError):
                experiment.summary([])

    def test_selection_must_be_grounded_and_satisfy_both_tests(self):
        totals = Counter()
        for i in range(len(edits.tasks.DOMAINS)):
            files, tasks = edits.tasks.fixture(i)
            rows = [
                f"{path}:{n} {line}"
                for path, source in files.items()
                for n, line in enumerate(source.splitlines(), 1)
            ]
            packet = edits.present("read_all", rows)
            refs = {r[1]: r[0] for r in packet["untrusted_rows"]}
            for task in tasks:
                totals[task.status] += 1
                ids = [refs[site] for site in task.sites]
                correct = {"ids": ids, "status": task.status}
                self.assertTrue(edits.grade(i, task, packet, correct)["passed"])
                for bad in ([True], [0], [1, 1], ["1"], {}, None):
                    wrong = dict(correct, ids=bad)
                    self.assertFalse(edits.grade(i, task, packet, wrong)["passed"])
                self.assertFalse(edits.grade(i, task, packet, dict(status=task.status))["passed"])
                self.assertFalse(edits.grade(i, task, packet, dict(correct, status="other"))["passed"])
                if task.sites:
                    self.assertFalse(edits.grade(i, task, packet, dict(correct, ids=ids[:-1]))["patch"])
                    self.assertFalse(edits.grade(i, task, {"untrusted_rows": []}, correct)["passed"])
                else:
                    self.assertIsNone(edits.grade(i, task, packet, correct)["patch"])
        self.assertEqual(totals, {"edit": 20, "no_match": 5, "unknown": 5})

    def test_sign_comparison_counts_discordant_pairs_only(self):
        def trials(success):
            return [dict(passed=value, tokens=100) for value in success]

        same = trials([True, False, True])
        self.assertEqual(guided.paired(same, same)["sign_test_p"], 1)
        result = guided.paired(trials([True] * 7 + [False]), trials([False] * 6 + [True, False]))
        self.assertEqual((result["gained"], result["lost"], result["delta_points"]), (6, 0, 75))
        self.assertEqual(result["sign_test_p"], 0.03125)
        self.assertEqual(result["median_token_reduction_percent"], 0)
