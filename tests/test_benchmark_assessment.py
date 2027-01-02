"""Offline checks for the paired comparisons. No classifier or external client."""

import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import benchmark_blind_search as blind
from benchmarks import benchmark_client_queries as queries
from benchmarks import benchmark_coding_tasks as choices
from benchmarks import benchmark_evidence_sites as views
from benchmarks import benchmark_guided_tasks as guided
from benchmarks import benchmark_patch_choices as edits


class AssessmentTests(unittest.TestCase):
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
