"""A reproducible end-to-end coding and enterprise review example."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from benchmarks import benchmark_agent_review as scenario
from benchmarks import benchmark_explore
from contextvoyage import engine, graph


class AgentReview(unittest.TestCase):
    def test_comparison_tables_match_the_recorded_measurements(self):
        root = Path(benchmark_explore.__file__).resolve().parents[1]
        study = json.loads((root / "benchmarks/explore_results.json").read_text())
        guide = (root / study["guide"]).read_text(encoding="utf-8")
        for name, title in (
            ("first_18", "First run"),
            ("cross_file_18", "Cross-file challenge"),
            ("regression_cross_18", "Cross-file replay after fixes"),
            ("regression_58", "Replay of all 58 questions"),
        ):
            run = study["runs"][name]
            group = run["groups"].get("all") or next(iter(run["groups"].values()))
            table = guide.split("| " + title + " |", 1)[1].split("\n\n", 1)[0]
            rows = table.splitlines()[2:]
            arms = ("main_compact", "main_planned", "syntax", "explore", "codegraph")
            self.assertEqual(len(rows), len(arms), name)
            for row, arm in zip(rows, arms):
                stats = group[arm]
                count = stats.get("complete_after_reads", stats["complete"])
                shown = stats.get("shown_after_reads", stats["shown"])
                tokens = stats.get("median_tokens_with_reads", stats["median_tokens"])
                cells = [s.strip() for s in row.strip("|").split("|")]
                self.assertEqual(
                    cells[1:],
                    [
                        f"{count} / {group['questions']}",
                        f"{shown} / {group['lines']}",
                        f"{tokens:,}".removesuffix(".0"),
                        str(stats.get("reads", 0)),
                    ],
                    (name, arm),
                )
        replay = study["runs"]["regression_cross_18"]
        self.assertEqual(replay["labels_sha256"], study["runs"]["cross_file_18"]["labels_sha256"])
        self.assertEqual(study["codegraph_dedup"]["labels_sha256"], replay["labels_sha256"])
        first = replay["groups"]["cross_file"]
        rows = guide.split("| Mode | Tokens in 18 first replies", 1)[1].split("\n\n", 1)[0].splitlines()[2:]
        self.assertEqual(len(rows), 3)
        for row, result in zip(rows, (first["explore"], first["codegraph"], study["codegraph_dedup"])):
            fields = ("first_tokens", "second_tokens", "reused_lines", "second_lines")
            values = [int(cell.strip().replace(",", "")) for cell in row.strip("|").split("|")[1:]]
            self.assertEqual(values, [result["repeat"][key] for key in fields])

    def test_cross_file_set_is_disjoint_and_requires_multiple_files(self):
        original = benchmark_explore.selection()
        fresh = benchmark_explore.selection(cross_file_only=True)
        self.assertFalse(original & fresh)
        self.assertEqual(sum(len(benchmark_explore.CASES[p]) for p in original), 58)
        self.assertEqual(len(fresh), 6)
        for project in fresh:
            callers, trace, _ = benchmark_explore.CASES[project]
            for question, required in (callers, trace):
                files = {line.rsplit(":", 1)[0] for line in required}
                self.assertGreaterEqual(len(files), 2, question)

    def test_repeat_metrics_do_not_change_first_answer_credit(self):
        first = dict(complete=True, shown=["a.py:1"], cited_only=[], missing_files=0, bytes=120, tokens=40)
        second = dict(
            complete=False, shown=[], bytes=30, tokens=10, first_lines=2, second_lines=1, reused_lines=0
        )
        case = dict(
            project="demo",
            query="Where?",
            group="demo",
            required=["a.py:1"],
            answers={"codegraph": dict(first, repeat=second)},
        )
        results = benchmark_explore.summary(dict(profiles={"codegraph": {}}, cases=[case]))
        counts = results["groups"]["all"]["codegraph"]
        self.assertEqual(counts["complete"], 1)
        self.assertEqual(counts["shown"], 1)
        self.assertEqual(counts["repeat"]["first_tokens"], 40)
        self.assertEqual(counts["repeat"]["second_tokens"], 10)
        self.assertEqual(counts["repeat"]["second_shown"], 0)
        self.assertEqual(results["lines_by_task"][0]["hits"]["codegraph"], "1")

    def test_repeat_checks_path_number_and_text_for_both_formats(self):
        for codegraph in (True, False):

            def output(path, start, lines):
                if codegraph:
                    return f"**\x60{path}\x60**\n" + "\n".join(
                        f"{n}\t{text}" for n, text in enumerate(lines, start)
                    )
                return json.dumps(dict(snippets=[dict(path=path, line=start, untrusted_lines=lines)]))

            first = output("a.py", 1, ["x()", "y()", "z()", "", "w()"])
            change = output("a.py", 2, [" y()", "modified()", "", "x()"])
            self.assertEqual(
                benchmark_explore.overlap(first, change, codegraph=codegraph),
                dict(first_lines=4, second_lines=3, reused_lines=1),
            )
            other = output("b.py", 1, ["x()"])
            self.assertFalse(benchmark_explore.overlap(first, other, codegraph=codegraph)["reused_lines"])

    def test_recorded_replay_matches_labels_and_counts(self):
        study = json.loads(Path(benchmark_explore.__file__).with_name("explore_results.json").read_text())
        for name, results in study["runs"].items():
            group = results["groups"].get("all") or next(iter(results["groups"].values()))
            manifest = []
            counts = {arm: [0, 0] for arm in results["profiles"]}
            for case in results["lines_by_task"]:
                project, question = case["project"], case["question"]
                sites = dict(benchmark_explore.CASES[project])[question]
                manifest.append((project, question, sites))
                self.assertEqual(set(case["hits"]), set(counts), name)
                for arm, bits in case["hits"].items():
                    self.assertEqual(len(bits), len(sites))
                    self.assertFalse(set(bits) - {"0", "1"})
                    counts[arm][0] += "0" not in bits
                    counts[arm][1] += bits.count("1")
            self.assertEqual(
                hashlib.sha256(json.dumps(manifest).encode()).hexdigest(), results["labels_sha256"], name
            )
            self.assertEqual(len(manifest), group["questions"])
            self.assertEqual(sum(len(row[2]) for row in manifest), group["lines"])
            for arm, (complete, shown) in counts.items():
                stats = group[arm]
                self.assertEqual(complete, stats.get("complete_after_reads", stats["complete"]), name)
                self.assertEqual(shown, stats.get("shown_after_reads", stats["shown"]), name)

    def test_previous_and_remaining_contracts(self):
        report = scenario.replay()
        self.assertEqual(report["all_changed_paths"], {"previous": 4, "current": 1})
        self.assertEqual(
            report["affected_teams"],
            ["team:shop/" + s for s in ("billing", "finance", "shipping", "warehouse")],
        )
        self.assertEqual(report["suggested_tests"], ["orders/tests/test_cancel.py"])
        self.assertIn("unknown_start", report["incomplete"])

    def test_scoped_storage_and_negative_controls(self):
        with tempfile.TemporaryDirectory() as directory, closing(sqlite3.connect(":memory:")) as db:
            root = Path(directory)
            scenario.sample(root)
            engine.index(db, root, code=True)

            def ask(q):
                return graph.run(db, "contextvoyage_explore", query=q)

            self.assertEqual(
                ask("Who writes to s3://reports/orders.csv?")["matches"][0]["path"], "orders/export.xml"
            )
            self.assertEqual(
                ask("Who reads column:shop/orders.amount?")["matches"][0]["path"], "billing/total.sql"
            )
            self.assertEqual(ask("Who reads table:shop/orders?")["matches"][0]["path"], "billing/total.sql")
            self.assertEqual(ask("artifact:s3://reports/missing.csv")["status"], "no_visible_matches")
            self.assertEqual(ask("Who reads orders.gross?")["status"], "no_visible_matches")
            self.assertEqual(ask("Who writes orders.amount?")["status"], "no_visible_matches")
            owners = ask("Which teams consume order.cancelled?")["ownership"]
            self.assertEqual({o["path"] for o in owners}, {"shipping/listener.py", "warehouse/release.py"})
            self.assertEqual({o["owners"][0] for o in owners}, {"team:shop/shipping", "team:shop/warehouse"})
            self.assertTrue(all(o["origin"] == "codeowners" for o in owners))
            rule = root / "shipping/CODEOWNERS"
            rule.write_text("* @shop/dispatch\n")
            changed = graph.run_tool(
                db, "contextvoyage_explore", {"query": "Who consumes order.cancelled?"}, root=root
            )
            self.assertEqual(changed["analysis"]["changed_paths"], ["shipping/CODEOWNERS"])
            self.assertFalse(changed["snippets"])
            graph.restrict(db, ["finance", "archive"])
            result = ask("artifact:s3://reports/orders.csv")
            self.assertEqual([r["path"] for r in result["matches"]], ["finance/import.xml"])
            self.assertNotIn("orders/export", json.dumps(result))
            self.assertEqual(result["ownership"][0]["owners"], ["team:shop/finance"])
            self.assertNotIn("team:shop/orders", json.dumps(result))
            self.assertFalse(ask("Who reads orders.amount?")["matches"])
            self.assertFalse(ask("Who writes s3://reports/orders.csv?")["matches"])

    def test_scoring_requires_source_at_the_right_line(self):
        gold = {"a.py:2": "pass"}
        answer = "**" + chr(96) + "a.py" + chr(96) + "**\n1\tpass\n2\treturn x"
        self.assertFalse(benchmark_explore.score(answer, gold, codegraph=True)["complete"])
        self.assertTrue(
            benchmark_explore.score(answer.replace("return x", "pass"), gold, codegraph=True)["complete"]
        )
        self.assertFalse(benchmark_explore.score('{"matches":[{"path":"a.py","line":2}]}', gold)["complete"])
        self.assertTrue(
            benchmark_explore.score(
                '{"snippets":[{"path":"a.py","line":1,"untrusted_lines":["","pass"]}]}', gold
            )["complete"]
        )
