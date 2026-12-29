"""Offline checks for the opt-in container experiment. Never run Docker in discovery."""

import hashlib
import importlib.util
import json
from collections import Counter
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import benchmark_containers as study
from benchmarks import container_runtime as runtime


class Containers(unittest.TestCase):
    def test_runtime_is_required_and_distinct_from_source_labels(self):
        label = study.injections.PROJECTS["fastapi"]
        for name, source_match, expected in (
            ("impl", True, True),
            ("override", True, False),
            ("impl", False, False),
        ):
            report = dict(errors=0, cases=[dict(source="caller", target="impl", matched=source_match)])
            with patch.object(study.injections, "check", return_value=report):
                observed = [["DV", "caller", name]]
                result = study.framework(None, "fastapi", label, observed, False)
                self.assertEqual(result["cases"][0]["matched"], expected)
                for bad in ([], observed * 2, [["DV", "other", name]]):
                    with self.assertRaises(ValueError):
                        study.framework(None, "fastapi", label, bad, False)

    def test_profile_controls_and_incomplete_observations(self):
        spec = dict(boot="3", sites={"owner:service": [], "off:item": []}, controls=["platform"])
        case = dict(profile="local", active=["owner", "platform"])
        rows = [
            ["BOOT", "3", "local"],
            ["PRESENT", "owner:service", "example.Consumer"],
            ["DV", "owner:service", "service", "example.Service", "example.Config", "service"],
            ["ABSENT", "off:item"],
            ["PRESENT", "platform", "example.Platform"],
        ]
        result = study.bindings(spec, case, rows)
        self.assertIsNone(result["off:item"])
        self.assertEqual(result["owner:service"]["bean"], "service")
        self.assertEqual(result["platform"], "example.Platform")
        for invalid in (
            [],
            rows[:-1],
            rows + [rows[-1]],
            rows[:2] + rows[3:],
            [*rows[:2], rows[2][:4], *rows[3:]],
            [["BOOT", "3", "local,extra"], *rows[1:]],
            [*rows[:3], ["PRESENT", "off:item", "unexpected"], rows[-1]],
        ):
            with self.assertRaises(ValueError):
                study.bindings(spec, case, invalid)

    @unittest.skipUnless(
        importlib.util.find_spec("tree_sitter") and importlib.util.find_spec("tree_sitter_java"),
        "Requires Java grammar",
    )
    def test_factory_class_selects_the_declaration_and_rejects_overloads(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "src/demo/Config.java"
            source.parent.mkdir(parents=True)
            value = """package demo;
class Config {
    static class A { @Bean Object same() { return this; } }
    static class B {
        @Bean
        Object same() { return this; }
    }
}
"""
            source.write_text(value)

            def locate(name):
                return study.factory_citation(
                    root, ["src"], {"factory_class": name, "factory_method": "same"}
                )

            self.assertEqual(
                locate("demo.Config$B"),
                {
                    "path": "src/demo/Config.java",
                    "line": 5,
                    "digest": hashlib.sha256(source.read_bytes()).hexdigest(),
                },
            )
            self.assertEqual(locate("demo.Config$A")["line"], 3)
            for name in ("demo.Config$Absent", "demo.Config", "../demo.Config$B"):
                with self.assertRaises(ValueError):
                    locate(name)
            source.write_text(value.replace("class B {", "class B { Object same(int n){return this;}"))
            with self.assertRaises(ValueError):
                locate("demo.Config$B")
            source.write_text(value.replace("package demo;", "package other;"))
            with self.assertRaises(ValueError):
                locate("demo.Config$B")

    def test_frozen_matrix_does_not_pass_predictions_to_probes(self):
        specs = runtime.manifest()
        self.assertEqual(set(specs), {"config", "dataflow", "fastapi", "nest", "eShopOnWeb"})
        for name, spec in specs.items():
            dockerfile = runtime.HERE / "containers" / (name + ".Dockerfile")
            self.assertIn("@sha256:", dockerfile.read_text().splitlines()[0])
            for helper in spec["helpers"]:
                self.assertTrue((dockerfile.parent / helper).is_file())
            for case in spec.get("runs", []):
                args = runtime.arguments(spec, case)
                self.assertEqual(args, runtime.arguments(spec, dict(case, active=[])))
                self.assertIn("--spring.profiles.active=" + case["profile"], args)
                for key, flag in case["properties"].items():
                    self.assertIn("--" + key + "=" + str(flag).lower(), args)

    def test_missed_bindings_and_inactive_selections_are_distinct(self):
        evidence = dict(path="A.java", line=17, digest="a" * 64)
        found = dict(status="matched", bean="provider", origin="factory", provider=evidence)
        actual = dict(bean="provider")
        self.assertEqual(study.outcome(actual, found, evidence), "matched")
        self.assertEqual(study.outcome(actual, dict(found, bean="other"), evidence), "wrong")
        self.assertEqual(study.outcome(actual, found, dict(evidence, line=18)), "wrong")
        self.assertEqual(study.outcome(actual, {"status": "conditional"}, evidence), "unresolved")
        self.assertEqual(study.outcome(None, found, evidence), "inactive_prediction")
        self.assertEqual(study.outcome(None, {}, evidence), "inactive_unselected")

    def test_reject_modified_source_before_build(self):
        with TemporaryDirectory() as tmp, patch.object(runtime, "git", return_value=b"file\0"):
            root = Path(tmp).resolve()
            spec = dict(
                sources=["file"],
                source_sha256=hashlib.sha256(b"file\0" + hashlib.sha256(b"pinned").digest()).hexdigest(),
            )
            (root / "file").write_text("pinned")
            runtime.copy_inputs(root, spec, root / "good")
            (root / "file").write_text("unverified")
            with self.assertRaises(ValueError):
                runtime.copy_inputs(root, spec, root / "changed")

    def test_published_observations_keep_all_runtime_cases(self):
        specs = runtime.manifest()
        observations = []
        for label, matches, inactive_predictions in (("first", 8, 2), ("results", 10, 0)):
            report = json.loads((runtime.HERE / ("container_" + label + ".json")).read_bytes())
            self.assertEqual(report["inputs_sha256"], runtime.INPUTS)
            self.assertEqual(set(report["projects"]), set(specs))
            # Python 3.9 distinguishes a missing counter from an explicit zero.
            counts = Counter(inactive_prediction=0)
            measured = []
            for name, spec in specs.items():
                project = report["projects"][name]
                self.assertEqual(project["revision"], spec["revision"])
                if "modules" not in spec:
                    self.assertEqual(project["dashboard_widths"], [1350, 390])
                    self.assertEqual(len(project["cases"]), len(study.injections.PROJECTS[name]["cases"]))
                    for row in project["cases"]:
                        self.assertTrue(row["matched"] and row["source_match"])
                        self.assertEqual(row["target"], row["runtime"])
                        measured.append(row["runtime"])
                    continue
                self.assertEqual(len(project["runs"]), len(spec["runs"]))
                for case, run in zip(spec["runs"], project["runs"]):
                    self.assertEqual(run["dashboard_widths"], [1350, 390])
                    self.assertEqual(run["profile"], case["profile"])
                    self.assertEqual(run["properties"], case["properties"])
                    if label == "results":
                        self.assertNotEqual(run["provider_checked"], run["conditional_checked"])
                    self.assertEqual([row["site"] for row in run["results"]], list(spec["sites"]))
                    measured.append(run["controls"])
                    for row in run["results"]:
                        active = row["site"].split(":")[0] in case["active"]
                        self.assertEqual(bool(row["runtime"]), active)
                        self.assertEqual(row["outcome"].startswith("inactive_"), not active)
                        counts[row["outcome"]] += 1
                        measured.append(row["runtime"])
            observations.append(measured)
            self.assertEqual(
                counts,
                Counter(
                    matched=matches,
                    unresolved=15 - matches,
                    inactive_prediction=inactive_predictions,
                    inactive_unselected=13 - inactive_predictions,
                ),
            )
        self.assertEqual(*observations)

    def test_resolved_factory_replay_preserves_scores_and_corrects_two_citations(self):
        old = json.loads((runtime.HERE / "container_results.json").read_bytes())
        replay = json.loads((runtime.HERE / "container_factories.json").read_bytes())
        self.assertEqual(replay["inputs_sha256"], old["inputs_sha256"])
        counts = Counter()
        for name, project in replay["projects"].items():
            previous = old["projects"][name]
            if name not in ("config", "dataflow"):
                self.assertEqual(previous["cases"], project["cases"])
                continue
            self.assertEqual(len(project["runs"]), 4)
            for prior, run in zip(previous["runs"], project["runs"]):
                self.assertEqual(run["dashboard_widths"], [1350, 390])
                self.assertEqual(run["properties"], prior["properties"])
                self.assertEqual(run["profile"], prior["profile"])
                self.assertEqual(len(run["results"]), len(prior["results"]))
                for before, now in zip(prior["results"], run["results"]):
                    self.assertEqual(before["site"], now["site"])
                    self.assertEqual(before["outcome"], now["outcome"])
                    if not now["runtime"]:
                        self.assertIsNone(now["factory_source"])
                        continue
                    actual = now["runtime"]
                    self.assertEqual({k: actual[k] for k in ("type", "bean")}, before["runtime"])
                    self.assertTrue(actual["factory_method"])
                    self.assertTrue(actual["factory_class"])
                    self.assertEqual(len(now["factory_source"]["digest"]), 64)
                    counts[now["original_label_agrees"]] += 1
                    if not now["original_label_agrees"]:
                        self.assertEqual(now["site"], "configServerHealthIndicator:environmentRepository")
                        self.assertEqual(now["outcome"], "unresolved")
                        self.assertTrue(
                            now["factory_source"]["path"].endswith("/config/CompositeConfiguration.java")
                        )
                        self.assertEqual(now["factory_source"]["line"], 43)
        self.assertEqual(dict(counts), {True: 13, False: 2})

    def test_docker_isolation(self):
        with patch.object(runtime.subprocess, "check_output", return_value="log\nDV\ta\tb\n") as run:
            self.assertEqual(runtime.observe("image"), [["DV", "a", "b"]])
            args = run.call_args.args[0]
            for option in ("--network=none", "--read-only", "--cap-drop=ALL", "--rm", "10001:10001"):
                self.assertIn(option, args)
            self.assertFalse({"-v", "--volume", "--mount", "--privileged", "-p"} & set(args))
