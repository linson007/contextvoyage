"""Offline checks of the frozen labels, captured outcomes and comparator."""

import sqlite3
import unittest
from collections import Counter, defaultdict
from contextlib import closing

from benchmarks import benchmark_multilang_calls as calls
from benchmarks import benchmark_outbox as events
from tests.test_coverage_replays import report


class SourceReplays(unittest.TestCase):
    def test_closed_world_uses_same_runtime_reference_without_inventory(self):
        reference, run = report("container_source"), report("container_closed")
        self.assertTrue(run["closed_world"])
        self.assertFalse(run["with_factories"])
        self.assertEqual(set(reference["projects"]), set(run["projects"]))
        counts = Counter()
        for name, project in run["projects"].items():
            baseline = reference["projects"][name]
            self.assertEqual(project["revision"], baseline["revision"])
            if "runs" not in project:
                self.assertEqual(project["dashboard_widths"], [1350, 390])
                self.assertTrue(all(x["matched"] for x in project["cases"]))
                continue
            self.assertEqual(len(project["runs"]), len(baseline["runs"]))
            for actual, old in zip(project["runs"], baseline["runs"]):
                self.assertIsNone(actual["inventory_sha256"])
                self.assertTrue(actual["provider_checked"])
                self.assertEqual(actual["dashboard_widths"], [1350, 390])
                for key in ["profile", "properties"]:
                    self.assertEqual(actual[key], old[key])
                self.assertEqual(len(actual["results"]), len(old["results"]))
                for current, original in zip(actual["results"], old["results"]):
                    for key in ["site", "runtime", "factory_source"]:
                        self.assertEqual(current[key], original[key])
                    self.assertFalse(current["factory_inventory"])
                    if current["runtime"]:
                        self.assertTrue(current["closed_world"])
                        self.assertEqual(current["predicted"], current["runtime"]["bean"])
                    else:
                        self.assertIsNone(current["predicted"])
                    counts[current["outcome"]] += 1
        self.assertEqual(counts, Counter(matched=15, inactive_unselected=13))

    def test_pinned_sites_and_separate_first_measurements(self):
        fingerprint = report("container_closed")["analyzer_sha256"]
        for prefix, holdout, total, controls, first in [
            ("multilang", False, 39, 12, 24),
            ("serilog", True, 14, 6, 0),
        ]:
            specs = calls.labels(holdout)
            before, after = [report(prefix + "_" + suffix) for suffix in ("first", "results")]
            self.assertEqual(after["analyzer_sha256"], fingerprint)
            self.assertNotEqual(before["analyzer_sha256"], fingerprint)
            for run in (before, after):
                self.assertEqual(run["labels_sha256"], calls.HOLDOUT if holdout else calls.DIGEST)
                self.assertEqual(set(run["projects"]), set(specs))
                self.assertEqual(
                    sum(p["contextvoyage"]["matched"] for p in run["projects"].values()),
                    first if run is before else total,
                )
            self.assertEqual(sum(p["contextvoyage"]["controls"] for p in after["projects"].values()), controls)
            for name, spec in specs.items():
                project = after["projects"][name]
                self.assertEqual(project["dashboard_widths"], [1350, 390])
                self.assertEqual(project["errors"], 0)
                for trial in (before["projects"][name], project):
                    self.assertEqual(trial["revision"], spec["revision"])
                expected = defaultdict(set)
                for path, sites in spec["sites"].items():
                    for line, target, method in sites:
                        if target:
                            calls.record(expected, path, line, target, method)
                for tool in ("contextvoyage", "repowise"):
                    self.assertEqual(project[tool], calls.score(spec, expected))
                    self.assertEqual(project[tool]["differences"], [])
                if holdout:
                    self.assertEqual(before["projects"][name]["repowise"], project["repowise"])

    def test_scoring_rejects_wrong_revisions_and_counts_extra_edges(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE repositories(head_commit TEXT)")
            db.execute("INSERT INTO repositories VALUES ('other')")
            with self.assertRaises(ValueError):
                calls.repowise(db, dict(revision="expected"))
        spec = dict(sites={"A.cs": [[3, "B.cs", "B.One"], [5, None, None]]})
        rows = defaultdict(set)
        for line, path, name in [(3, "B.cs", "N.B.One#2"), (3, "C.cs", "B.One"), (5, "D.cs", "X.Two")]:
            calls.record(rows, "A.cs", line, path, name)
        score = calls.score(spec, rows)
        self.assertEqual([score[k] for k in ("matched", "additional_targets", "controls_linked")], [1, 1, 1])
        self.assertEqual(len(score["differences"]), 2)

    def test_fluent_holdout_preserves_extra_targets_and_unresolved_overloads(self):
        spec = calls.labels(fluent=True)["FluentValidation"]
        before, after = report("fluent_first"), report("fluent_results")
        self.assertEqual(before["analyzer_sha256"], report("serilog_results")["analyzer_sha256"])
        self.assertNotEqual(before["analyzer_sha256"], after["analyzer_sha256"])
        targets = defaultdict(set)
        for path, sites in spec["sites"].items():
            for line, dest, name in sites:
                if dest and name != "DefaultValidatorOptions.Configurable":
                    calls.record(targets, path, line, dest, name)
        for run in (before, after):
            project = run["projects"]["FluentValidation"]
            self.assertEqual(run["labels_sha256"], calls.FLUENT)
            self.assertEqual(project["revision"], spec["revision"])
            self.assertEqual(project["dashboard_widths"], [1350, 390])
            self.assertEqual(project["errors"], 0)
            self.assertEqual(project["contextvoyage"], calls.score(spec, targets if run is after else {}))
            self.assertEqual(project["contextvoyage"]["matched"], 10 if run is after else 0)
            for tool in ("contextvoyage", "repowise"):
                data = project[tool]
                self.assertEqual((data["expected"], data["controls"], data["controls_linked"]), (13, 103, 0))
            self.assertEqual(project["repowise"]["matched"], 13)
            self.assertEqual(project["repowise"]["additional_targets"], 4)

    def test_outbox_source_evidence(self):
        recorded = report("outbox_results")
        self.assertEqual(recorded["revision"], events.benchmark_aspire.SPEC["revision"])
        self.assertEqual(recorded["analyzer_sha256"], report("container_closed")["analyzer_sha256"])
        self.assertEqual(recorded["dashboard_widths"], [1350, 390])
        items = recorded["results"]
        self.assertEqual(
            Counter(row["relation"] for row in items), Counter(queues_event=7, may_publish=2, reads_table=1)
        )
        for row in items:
            if row["relation"] == "queues_event":
                proof = row["outbox_save"]
                self.assertEqual((proof["path"], proof["line"]), (events.PREFIX + events.SINK, 40))
                self.assertEqual(len(proof["digest"]), 64)
            elif row["relation"] == "reads_table":
                self.assertEqual(row["target"], "table:~eShop/ordering.orders")
            else:
                self.assertEqual(row["line"], 32)
                self.assertNotIn("outbox_save", row)
