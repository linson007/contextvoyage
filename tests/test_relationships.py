"""Synthetic controls for evidence ranking, Git ticket correlations and reference reviews."""

import json
import sqlite3
import unittest
from contextlib import closing
from copy import deepcopy
from pathlib import Path

from benchmarks import benchmark_dispatch, benchmark_receivers, review_bytecode
from contextvoyage import engine, evidence, graph


class ReceiverStudy(unittest.TestCase):
    def test_unmatched_and_ambiguous_targets(self):
        path = "src/test/java/Call.java"
        labels = {path: [[1, 2, "app.Impl", "rate(int)"]]}
        owner = "java:src/main/java/app/Impl.java.Impl."
        with closing(sqlite3.connect(":memory:")) as db:
            engine.initialize_schema(db)
            db.execute("INSERT INTO files VALUES(?, 'digest',NULL)", (path,))

            def exact():
                return benchmark_receivers.dispatch(db, labels)["exact"]

            self.assertEqual(exact(), 0)
            for method, expected in [("rate(int)", 1), ("rate(long)", 0)]:
                db.execute(
                    "INSERT INTO edges(path,src,rel,dst,line) VALUES(?,'caller','java_calls',?,2)",
                    (path, owner + method),
                )
                self.assertEqual(exact(), expected)

    def test_locked_measurements(self):
        labels = benchmark_receivers.labels()
        folder = Path(benchmark_receivers.__file__).parent
        first = json.loads((folder / "receiver_first.json").read_text())
        replay = json.loads((folder / "receiver_results.json").read_text())
        for measurement in (first, replay):
            self.assertEqual(measurement["labels_sha256"], benchmark_receivers.LABELS)
            self.assertEqual(set(measurement["projects"]), set(labels))
            for name, spec in labels.items():
                result = measurement["projects"][name]
                self.assertEqual(result["revision"], spec["revision"])
                self.assertEqual(result["dashboard_widths"], [1350, 390])
                if "calls" in spec:
                    sites = [(path, line) for path, rows in spec["calls"].items() for _, line, _, _ in rows]
                    self.assertEqual([(r["path"], r["line"]) for r in result["dispatch"]["results"]], sites)
                else:
                    for kind in ("direct", "inherited", "hidden"):
                        expected = sum(len(checks[kind]) for checks in spec["visibility"].values())
                        self.assertEqual(
                            result["visibility"]["scores"][kind], dict(checks=expected, matched=expected)
                        )
        self.assertFalse(benchmark_receivers.passed(first["projects"]["jsoup"]))
        self.assertTrue(all(map(benchmark_receivers.passed, replay["projects"].values())))


class Relationships(unittest.TestCase):
    def test_ordinal_confidence(self):
        for relation, origin, target, score in (
            ("java_calls", "compiler", "java:fn", 4),
            ("observed_call", "observed", "service:a", 4),
            ("depends_on", "declared", "maven:a", 3),
            ("mentions", "documented", "url:/", 1),
            ("py_receiver", "inferred", "python:f", 2),
            ("calls_get", "static", "unresolved:q", 0),
        ):
            rating = evidence.confidence(dict(relation=relation, provenance=origin, target=target))
            self.assertEqual(rating["score"], score)
            self.assertTrue(rating["reason"])
        self.assertEqual(
            evidence.confidence(dict(provenance="static", target="url:x", conditional=True))["score"], 1
        )

    def test_weakest_link(self):
        with closing(sqlite3.connect(":memory:")) as db:
            engine.initialize_schema(db)
            db.execute("INSERT INTO files VALUES('a/A.java','digest',NULL)")
            db.executemany(
                "INSERT INTO edges VALUES('a/A.java',?,?,?,1)",
                [("java:a", "java_calls", "java:b"), ("java:b", "http_client", "http:x")],
            )
            result = graph.run(db, "find_path", node="java:a", end="http:x")
            self.assertEqual(result["path_confidence"], 2)
            self.assertEqual([e["confidence"]["score"] for e in result["evidence"]], [4, 2])
            self.assertNotIn("path_confidence", graph.run(db, "find_path", node="java:a", end="missing"))

    def test_independent_issues_only(self):
        with closing(sqlite3.connect(":memory:")) as db:
            engine.initialize_schema(db)
            for prefix in ["a", "b", "c", "copy", "late", "mass", "unrelated"]:
                db.execute("INSERT INTO revisions VALUES(?,?)", (prefix + "/", prefix))
                db.execute("INSERT INTO files VALUES(?, 'hash',NULL)", (prefix + "/use.py",))
            for i in range(2):
                for repo in ("a", "b", "c", "copy", "late", "mass", "unrelated"):
                    subject = f"PAY-{i + 10} fix"
                    if repo == "unrelated":
                        subject = "OTHER-10 PAY-10" if i else "PAY-10"
                    commit = ("c" if repo == "copy" else repo) + str(i)
                    db.execute(
                        "INSERT INTO history VALUES(?,?,?,?)",
                        (repo + "/use.py", commit, 86400 * 8 if repo == "late" else i, subject),
                    )
                for n in range(20):
                    file = f"mass/{n}.py"
                    if not i:
                        db.execute("INSERT INTO files VALUES(?,'hash',NULL)", (file,))
                    db.execute(
                        "INSERT INTO history VALUES(?,?,?,?)", (file, "mass" + str(i), i, f"PAY-{10 + i}")
                    )

            def related():
                return graph.run(db, "file_history", path="a/use.py")["cross_repository"]

            self.assertEqual([m["path"] for m in related()["matches"]], ["b/use.py"])
            self.assertEqual(related()["matches"][0]["distinct_issues"], 2)
            self.assertNotIn("cross_repository", graph.run(db, "file_history", path="a/"))
            db.execute("UPDATE history SET subject='PAY-10' WHERE path='b/use.py'")
            self.assertFalse(related()["matches"])
            db.execute("UPDATE history SET subject='PAY-11' WHERE commit_id='b1'")
            graph.restrict(db, ["a", "late"])
            self.assertNotIn("b/use.py", json.dumps(related()))
            self.assertEqual(related()["matches"], [])


class Review(unittest.TestCase):
    def test_packet(self):
        sample = review_bytecode.sites()
        self.assertEqual(len(sample), 98)
        one = review_bytecode.packet(sample)
        saved = Path(review_bytecode.__file__).with_name("bytecode_review_packet.json")
        self.assertEqual(json.loads(saved.read_bytes()), one)
        self.assertNotIn("java-jar", json.dumps(one))
        one["reviewer"] = "first"
        with self.assertRaises(ValueError):
            review_bytecode.validate(sample, one)
        for row in one["sites"]:
            row.update(target=sample[row["id"]][1], rationale="synthetic")
        two = deepcopy(one)
        with self.assertRaises(ValueError):
            review_bytecode.reconcile(sample, one, two)
        two["reviewer"] = "second"
        two["sites"][0]["target"] = "abstain"
        two["sites"][1]["target"] = "different.Owner#x()V"
        report = review_bytecode.reconcile(sample, one, two)
        self.assertEqual(report["agreement"], 96)
        self.assertEqual(len(report["needs_adjudication"]), 2)
        two["sites"].pop()
        with self.assertRaises(ValueError):
            review_bytecode.reconcile(sample, one, two)

    def test_label_removal(self):
        doc = """## V1
```java
// demo/One.java
package demo;
import lib.annotations.callgraph.DirectCall;
class One {
 @DirectCall(name="call", line=5, resolvedTargets="Ldemo/Two;", prohibitedTargets={"Ldemo/Three;"})
 public void run(Two x) { x.call(); }
}
```"""
        ((_, _, clean, labels),) = benchmark_dispatch.cases(doc)
        self.assertNotIn("DirectCall", clean)
        self.assertNotIn("Three", clean)
        self.assertIn("x.call", clean.splitlines()[4])
        self.assertEqual(labels, [(5, "call", ["demo/Two"], ["demo/Three"])])
