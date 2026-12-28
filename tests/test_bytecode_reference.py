"""Controls for the published bytecode sample, independent of installed JDK tools."""

import json
import unittest
from unittest.mock import patch

from benchmarks import benchmark_bytecode as bench
from benchmarks import bytecode_reference as ref


class Reference(unittest.TestCase):
    def test_program_counters_are_scoped_to_each_method(self):
        source = """  int run();
    Code:
       0: aload_0
       1: invokevirtual  #2 // Method lib/Price.quote:()I
       4: invokeinterface #3, 1 // InterfaceMethod lib/Port.send:()V
       9: return
    LineNumberTable:
      line 20: 0
      line 21: 4

  void unsupported();
    Code:
       1: invokevirtual  #2 // Method lib/Price.other:()I

  void run();
    Code:
       1: invokestatic #2 // Method lib/Price.other:()I
    LineNumberTable:
      line 55: 0
"""
        self.assertEqual(
            list(ref.instructions(source)),
            [
                (20, "Method lib/Price.quote:()I"),
                (21, "InterfaceMethod lib/Port.send:()V"),
                (55, "Method lib/Price.other:()I"),
            ],
        )

    def test_pins_and_scoring_survive_the_replay(self):
        projects, labels = bench.locked()
        self.assertEqual(set(projects), set(labels))
        for name in ("bytecode_first.json", "bytecode_results.json"):
            results = json.loads(ref.PROJECTS.with_name(name).read_bytes())
            self.assertEqual(results["projects_sha256"], bench.PROJECTS_HASH)
            self.assertEqual(results["labels_sha256"], bench.LABELS_HASH)
            if name == "bytecode_results.json":
                self.assertEqual(results["analyzer_sha256"], bench.ANALYZER)
            for key, spec in projects.items():
                run = results["projects"][key]
                self.assertEqual(run["revision"], spec["revision"])
                self.assertEqual(run["dashboard_widths"], [1350, 390])
                checks = [s for sites in labels[key]["files"].values() for s in sites]
                self.assertEqual(
                    len(checks),
                    len({(p, line) for p, sites in labels[key]["files"].items() for line, _, _ in sites}),
                )
                for _, _, target in checks:
                    if target:
                        self.assertIn(target.split(":")[1], {spec["sha256"][d] for d in spec["libraries"]})
                scored = run["with_libraries"]
                self.assertEqual(scored["expected"], sum(bool(s[2]) for s in checks))
                self.assertEqual(scored["checked_lines"], len(checks))
                self.assertEqual(scored["controls"], len(checks) - scored["expected"])
                self.assertEqual(
                    scored["exact"], scored["expected"] - len(scored["gaps"]) + scored["false_links"]
                )
                self.assertEqual(scored["unexpected_targets"], sum(len(g["extra"]) for g in scored["gaps"]))

    def test_no_fetch_on_changed_inputs(self):
        with (
            patch.object(bench, "LABELS_HASH", "modified"),
            patch.object(bench, "fetch", side_effect=AssertionError),
            patch("sys.argv", ["bench", "--fetch"]),
        ):
            with self.assertRaisesRegex(ValueError, "sample have changed"):
                bench.main()
