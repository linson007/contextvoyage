"""Synthetic checks for selection, scoring, and the original reference manifest."""

import hashlib
import json
from unittest.mock import patch

from benchmarks import audit_mounted_routes as mounted
from benchmarks import benchmark_frozen as replay
from benchmarks import reference_sites as ref
from tests.test_enterprise_validation import Workspace


class ReferenceTests(Workspace):
    def test_selection_does_not_depend_on_order_or_concrete_target(self):
        rows = [("file.py", i, "py_calls", f"target-{i}") for i in range(1, 70)]
        rows += [("file.py", i, "py_calls", None) for i in range(70, 80)]
        rows += [("file.py", i, "py_calls", "unresolved") for i in range(80, 90)]
        sample = ref.select(rows, "pinned")
        self.assertEqual(sample, ref.select(reversed(rows), "pinned"))
        self.assertEqual(len(sample["files"]["file.py"]), 36)
        with self.assertRaises(ValueError):
            ref.select([*rows, rows[0]], "pinned")
        changed = ref.select([(p, n, r, "another" if n < 70 else t) for p, n, r, t in rows], "pinned")
        self.assertEqual(
            [s[0] for s in sample["files"]["file.py"]], [s[0] for s in changed["files"]["file.py"]]
        )

    def test_exact_score_rejects_extra_targets_missing_rows_and_silent_drops(self):
        files = {"a": [[1, "r", "one"], [2, "r", None], [3, "r", "unresolved"]]}
        rows = [("a", 1, "r", ["one", "other"]), ("a", 2, "r", ["bad"]), ("a", 3, "r", [])]
        score = ref.compare(files, rows)
        self.assertEqual(score["correct"], 0)
        self.assertEqual(score["false_links"], 1)
        self.assertEqual(score["unexpected_targets"], 2)
        self.assertEqual(score["flagged"], 0)
        self.assertEqual(len(score["misses"]), 3)
        for invalid in [rows[:1] + rows[2:], rows + [rows[0]], rows + [("a", 4, "r", [])]]:
            with self.assertRaises(ValueError):
                ref.compare(files, invalid)
        hits = ref.compare(files, [("a", 1, "r", ["one"]), ("a", 2, "r", []), ("a", 3, "r", ["unresolved"])])
        self.assertEqual((hits["correct"], hits["flagged"], hits["misses"]), (1, 1, []))

    def test_extraction_never_imports_the_project(self):
        self.write("netbox/orders/prices.py", "raise Exception()\ndef total(x): return x\n")
        self.write(
            "netbox/tasks.py",
            "from orders.prices import total as price\ndef f(): return price(5)\n"
            "def g(price): return price(8)\n",
        )
        self.assertEqual(
            list(ref.python(self.root)),
            [("netbox/tasks.py", 2, "py_calls", "python:netbox/orders/prices.py.total")],
        )
        base = "api/src/main/java/org/openmrs/"
        self.write(base + "Price.java", "class Price {\npublic static int quote() { return 1; }\n}")
        self.write(
            base + "other/Api.java",
            "import org.openmrs.Price;\nclass Api {\n int run() {\n return Price.quote();\n}\n}",
        )
        self.assertEqual(
            list(ref.java(self.root)),
            [(base + "other/Api.java", 4, "java_calls", "java:" + base + "Price.java.Price.quote")],
        )
        self.write(
            "api/a.ts",
            "app.use('/api', router);\nrouter.get('/orders', handler);\nrouter.get(name, handler);\n",
        )
        self.assertEqual(
            list(ref.express(self.root, "api", "ts")),
            [
                ("api/a.ts", 1, "handles", None),
                ("api/a.ts", 2, "handles", "route:GET /api/orders"),
                ("api/a.ts", 3, "handles", "unresolved"),
            ],
        )

    def test_score_only_the_registered_graph(self):
        from tests.test_hub import commit

        self.write("shop/api.py", 'broker.publish({},topic="orders")\n')
        revision = commit(self.root / "shop", 1700000000)
        labels = {
            "shop": dict(
                revision=revision, java_modules=False, files={"api.py": [[1, "publishes", "topic:orders"]]}
            )
        }

        def browser(root, home, key, spec, attribution):
            (home / "other.sqlite").touch()
            return [1350, 390]

        with patch.object(replay.enterprise, "dashboard", side_effect=browser):
            result = replay.run(self.root, labels, True)["shop"]
        self.assertEqual((result["exact_matches"], result["unexpected_targets"]), (1, 0))

    def test_separate_mount_audit_uses_actual_mount_and_keeps_wrong_extras(self):
        source = "import api from './controllers/store.js';\napp.use('/catalog', api);"
        path = "api/src/controllers/store.ts"
        spec = dict(revision="v", files={path: [[3, "handles", "route:GET /"], [4, "handles", "unresolved"]]})
        gap = dict(path=path, line=3, role="handles", missing=["route:GET /"], extra=["route:GET /catalog"])
        raw = dict(revision="v", expected=1, gaps=[gap])
        self.assertEqual(mounted.audit(spec, raw, source)["matched"], 1)
        self.assertEqual(gap["missing"], ["route:GET /"])
        gap["extra"].append("route:GET /wrong")
        self.assertEqual(mounted.audit(spec, raw, source)["matched"], 0)
        for invalid in ["", source + "\napp.use('/other', api);"]:
            with self.assertRaises(ValueError):
                mounted.audit(spec, raw, invalid)

    def test_recorded_results_match_the_locked_sites(self):
        results = json.loads(replay.LABELS.with_name("frozen_results.json").read_bytes())
        self.assertEqual(results["labels_sha256"], replay.EXPECTED_LABELS)
        self.assertEqual(results["analyzer_sha256"], replay.ANALYZER)
        for name, spec in json.loads(replay.LABELS.read_bytes()).items():
            report = results["projects"][name]
            self.assertEqual(report["revision"], spec["revision"])
            self.assertEqual(report["checked_lines"], sum(map(len, spec["files"].values())))
            self.assertEqual(report["dashboard_widths"], [1350, 390])
            self.assertEqual(report["unexpected_targets"], sum(len(g["extra"]) for g in report["gaps"]))

    def test_locked_inputs_and_refusal_before_fetch(self):
        raw = replay.LABELS.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), replay.EXPECTED_LABELS)
        self.assertEqual(set(json.loads(raw)), set(ref.REPOS))
        with (
            patch.object(replay, "fingerprint", return_value="edited"),
            patch.object(replay.enterprise, "fetch", side_effect=AssertionError),
            patch("sys.argv", ["replay", "--fetch", "--frozen"]),
            self.assertRaisesRegex(ValueError, "original checkout"),
        ):
            replay.main()
