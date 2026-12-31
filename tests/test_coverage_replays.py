"""Offline assertions on the recorded controls. No external code or services."""

import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import benchmark_containers as containers
from benchmarks import benchmark_template_calls as template
from tests.test_service_links import installed


def report(name):
    return json.loads(Path(containers.__file__).with_name(name + ".json").read_bytes())


class Replays(unittest.TestCase):
    def test_same_sites_and_runtime_labels_in_both_modes(self):
        source, assisted = report("container_source"), report("container_assisted")
        self.assertFalse(source["with_factories"])
        self.assertTrue(assisted["with_factories"])
        self.assertEqual(source["analyzer_sha256"], assisted["analyzer_sha256"])
        counts = [Counter(), Counter()]
        for name, spec in containers.runtime.manifest().items():
            plain, extra = [r["projects"][name] for r in (source, assisted)]
            self.assertEqual(plain["revision"], spec["revision"])
            if "modules" not in spec:
                for trial in (plain, extra):
                    self.assertTrue(all(site["matched"] for site in trial["cases"]))
                    self.assertEqual(trial["dashboard_widths"], [1350, 390])
                continue
            for trial in (plain, extra):
                self.assertEqual(len(trial["runs"]), len(spec["runs"]))
            for case, a, b in zip(spec["runs"], plain["runs"], extra["runs"]):
                for run in (a, b):
                    self.assertEqual(run["profile"], case["profile"])
                    self.assertEqual(run["properties"], case["properties"])
                    self.assertEqual(run["dashboard_widths"], [1350, 390])
                    self.assertEqual([x["site"] for x in run["results"]], list(spec["sites"]))
                self.assertIsNone(a["inventory_sha256"])
                self.assertEqual(len(b["inventory_sha256"]), 64)
                self.assertTrue(b["provider_checked"])
                for x, y in zip(a["results"], b["results"]):
                    self.assertEqual(x["runtime"], y["runtime"])
                    self.assertEqual(x["factory_source"], y["factory_source"])
                    self.assertFalse(x["factory_inventory"])
                    if y["runtime"]:
                        self.assertTrue(y["factory_inventory"])
                        self.assertEqual(y["predicted"], y["runtime"]["bean"])
                    else:
                        self.assertIsNone(y["predicted"])
                    counts[0][x["outcome"]] += 1
                    counts[1][y["outcome"]] += 1
        self.assertEqual(
            counts,
            [
                Counter(matched=10, unresolved=5, inactive_unselected=13),
                Counter(matched=15, inactive_unselected=13),
            ],
        )

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_java"), "Java grammar")
    def test_inventory_excludes_dependencies_and_ambiguous_source(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            flags = root / "flags"
            flags.write_text("{}")
            path = root / "a/demo/Container.java"
            path.parent.mkdir(parents=True)
            path.write_text("package demo; class Setup { static class Payments {} }")
            rows = [["FACTORY", "demo.Setup$Payments", "payment"], ["FACTORY", "other.Setup", "hidden"]]
            result = containers.factory_inventory(root, ["a"], rows, "qa", flags)
            self.assertEqual(
                result["files"]["a/demo/Container.java"]["classes"], {"demo.Setup$Payments": ["payment"]}
            )
            with self.assertRaises(ValueError):
                containers.factory_inventory(
                    root, ["a"], rows + [["DV", "owner:field", "payment"]], "qa", flags
                )
            path.with_name("Copy.java").write_bytes(path.read_bytes())
            with self.assertRaises(ValueError):
                containers.factory_inventory(root, ["a"], rows, "qa", flags)

    def test_template_labels_totals_and_controls(self):
        labels = template.LABELS.read_bytes()
        self.assertEqual(hashlib.sha256(labels).hexdigest(), template.EXPECTED)
        spec = json.loads(labels)
        result = report("template_results")
        self.assertEqual(result["revision"], spec["revision"])
        self.assertEqual(result["labels_sha256"], template.EXPECTED)
        self.assertEqual(
            (result["sites"], result["controls"], result["citations"], result["errors"]), (29, 6, 29, 0)
        )
        self.assertEqual(result["dashboard_widths"], [1350, 390])
        rows = [[p, n, r, [v] if v else []] for p, cases in spec["files"].items() for n, r, v in cases]
        for tool in ("contextvoyage", "repowise"):
            self.assertEqual(result[tool], template.score(spec, rows))
        rows[-1][3].append("python:wrong.py.call")
        self.assertEqual(template.score(spec, rows)["false_positive_controls"], 1)
