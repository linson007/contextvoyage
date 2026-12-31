"""Offline consistency checks for pinned public call targets and score comparisons."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from benchmarks import benchmark_scip_public as study


class PublicSCIP(unittest.TestCase):
    def test_baseline(self):
        data = json.loads(study.RESULTS.read_text())
        projects = data["projects"]
        self.assertEqual(projects.keys(), study.PROJECTS.keys())
        for key, (owner, sha, language) in study.PROJECTS.items():
            with self.subTest(project=key):
                raw = (study.BASE / "scip_sites" / (key + ".json")).read_bytes()
                labels = json.loads(raw)
                row = projects[key]
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row["labels_sha256"])
                self.assertEqual(
                    (owner + "/" + key, sha, language), (row["repository"], row["revision"], row["language"])
                )
                self.assertEqual(labels["revision"], sha)
                self.assertRegex(labels["export_digest"], r"^[0-9a-f]{64}$")
                expected = study.unpack(labels)
                self.assertEqual(len(expected), row["expected"])
                self.assertEqual(len(expected), sum(map(len, labels["files"].values())))
                self.assertEqual(study.pack(expected)["targets"], labels["targets"])
                self.assertGreater(len(expected), 0)
                for field, value in labels["coverage"].items():
                    self.assertEqual(row[field], value)
                for name in ("contextvoyage", "repowise"):
                    counts = row[name]
                    self.assertEqual(counts["scored_lines"], len({e[:2] for e in expected}))
                    self.assertEqual(counts["tp"] + counts["fn"], len(expected))
                    for field, value in study.accuracy.metrics(
                        counts["tp"], counts["fp"], counts["fn"]
                    ).items():
                        self.assertEqual(counts[field], value)
        for name in ("contextvoyage", "repowise"):
            self.assertEqual(data["micro"][name], study.aggregate([row[name] for row in projects.values()]))

    def test_replay(self):
        initial = json.loads(study.RESULTS.read_text())["projects"]
        data = json.loads(study.REPLAY.read_text())
        for layout in ("checkout_before", "root", "checkout"):
            report = data[layout]
            projects = report["projects"]
            self.assertEqual(projects.keys(), initial.keys())
            for key, row in projects.items():
                with self.subTest(layout=layout, key=key):
                    for field in ("labels_sha256", "revision", "expected"):
                        self.assertEqual(row[field], initial[key][field])
                    score = row["contextvoyage"]
                    self.assertEqual(score["tp"] + score["fn"], row["expected"])
                    self.assertEqual(score["scored_lines"], initial[key]["contextvoyage"]["scored_lines"])
                    for field, value in study.accuracy.metrics(score["tp"], score["fp"], score["fn"]).items():
                        self.assertEqual(score[field], value)
                    if layout == "root":
                        self.assertFalse(study.regression(row, initial[key]))
            self.assertEqual(
                report["micro"]["contextvoyage"], study.aggregate([row["contextvoyage"] for row in projects.values()])
            )

    def test_followup_preserves_reference_and_thresholds(self):
        previous = json.loads(study.REPLAY.read_text())
        current = json.loads(study.FOLLOWUP.read_text())
        for layout in ("root", "checkout"):
            report = current[layout]
            self.assertEqual(report["layout"], layout)
            self.assertEqual(report["projects"].keys(), study.PROJECTS.keys())
            for key, row in report["projects"].items():
                with self.subTest(layout=layout, project=key):
                    base = previous[layout]["projects"][key]
                    for field in ("labels_sha256", "revision", "expected", "covered_files"):
                        self.assertEqual(row[field], base[field])
                    score = row["contextvoyage"]
                    self.assertEqual(score["tp"] + score["fn"], row["expected"])
                    self.assertEqual(score["scored_lines"], base["contextvoyage"]["scored_lines"])
                    self.assertFalse(study.regression(row, base))
                    for field, value in study.accuracy.metrics(score["tp"], score["fp"], score["fn"]).items():
                        self.assertEqual(score[field], value)
            self.assertEqual(
                report["micro"]["contextvoyage"],
                study.aggregate([row["contextvoyage"] for row in report["projects"].values()]),
            )

    def test_same_line_and_go_test_coverage(self):
        calls = {("main.go", 2, "go:x.go.A"), ("main.go", 2, "go:x.go.B"), ("main_test.go", 1, "go:x.go.A")}
        self.assertEqual(study.unpack(study.pack(calls)), calls)
        result = study.evaluate(calls, {("main.go", 2, "go:x.go.A")}, "go")
        self.assertEqual(result["fn"], 2)
        self.assertEqual(result["non_test"]["fn"], 1)
        self.assertEqual(result["scored_lines"], 2)

    def test_regression(self):
        base = {"errors": 0, "indexed_files": 5, "contextvoyage": {"tp": 9, "fp": 2}}
        self.assertFalse(study.regression(base, base))
        for change in (
            {"errors": 1},
            {"indexed_files": 4},
            {"contextvoyage": {"tp": 8, "fp": 1}},
            {"contextvoyage": {"tp": 10, "fp": 3}},
        ):
            self.assertTrue(study.regression({**base, **change}, base))

    def test_versioned_external_predictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wiki.db"
            db = sqlite3.connect(path)
            db.executescript("""
                CREATE TABLE repositories(head_commit);
                INSERT INTO repositories VALUES('rev');
                CREATE TABLE graph_edges(source_node_id,target_node_id,call_lines_json,edge_type);
                INSERT INTO graph_edges VALUES('A.java::f','B.java::B::g#2(int)','[1,2]','calls');
                INSERT INTO graph_edges VALUES('A.java::f','B.java::B::h','[3]','imports');
            """)
            db.close()
            with self.assertRaisesRegex(ValueError, "revision"):
                list(study.repowise(path, "java", "other"))
            self.assertEqual(
                list(study.repowise(path, "java", "rev")),
                [("A.java", 1, "java:B.java.B.g"), ("A.java", 2, "java:B.java.B.g")],
            )
