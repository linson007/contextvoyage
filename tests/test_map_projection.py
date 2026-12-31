"""Map performance changes must keep the reference projection and access boundaries."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from benchmarks import benchmark_review
from contextvoyage import dependency_map, engine, graph, organization, services


class MapProjection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "work"
        self.path = Path(folder.name) / "index.sqlite"
        self.root.mkdir()

    def test_q1_realistic_fixtures_and_scope(self):
        for dense in (False, True):
            for restricted in (False, True):
                with tempfile.TemporaryDirectory() as name:
                    base = Path(name)
                    report = benchmark_review.map_benchmark(
                        base, base / "index.sqlite", 500, 2, dense=dense, restricted=restricted
                    )
                    size = 10 if restricted else 50
                    self.assertEqual(report["checked"]["links"], size * (size - 1) if dense else 1)
                    self.assertEqual(
                        report["checked"]["shared_total"], size // 2 * (size - 1) if dense else 0
                    )
                    self.assertFalse(report["checked"]["truncated"])
                    self.assertEqual(
                        set(report["warm"]), {"repeat_page", "render", "collect", "focus", "shared_focus"}
                    )

    def test_q1_common_folder_work_is_bounded_and_no_evidence_is_dropped(self):
        benchmark_review.map_fixture(self.root, self.path, 5000, True)
        with closing(sqlite3.connect(self.path)) as db:
            catalog = services.Catalog(db)
            with patch.object(catalog, "owners", wraps=catalog.owners) as resolve:
                result = dependency_map.collect(db, catalog=catalog)
            self.assertEqual(result[4]["files"], 5100)
            self.assertEqual(len(result[2]), 2450)
            self.assertLessEqual(resolve.call_count, 100)
            with patch.object(dependency_map, "uniform_ownership", return_value=False):
                reference = dependency_map.collect(db, service_names={})
            self.assertEqual(result, reference)
            self.assertEqual(
                dependency_map.render(result, level="team", focus="team:shared", offset=25),
                dependency_map.render(reference, level="team", focus="team:shared", offset=25),
            )
            with patch.object(dependency_map, "MAX_LINKS", 7):
                page = dependency_map.render(result, level="team", limit=3)
                self.assertTrue(page["truncated"])
                self.assertEqual(page["total"], 7)
                self.assertFalse(result[4]["truncated"])
                limited = graph.run(db, "dependency_map")
                self.assertTrue(limited["counts"]["truncated"])
                self.assertTrue(limited["truncated"])

    def test_q1_file_specific_overrides_nesting_and_grant_invalidation(self):
        for folder in ("shop", "shop/nested", "other"):
            (self.root / folder).mkdir()
            (self.root / folder / ".git").mkdir()
            (self.root / folder / "CODEOWNERS").write_text("* @group/default\n")
        consumer = '@broker.subscriber("notice")\ndef listen(event): pass\n'
        for path in ("shop/a.py", "shop/b.py", "shop/c.py", "shop/nested/api.py"):
            (self.root / path).write_text(consumer)
        (self.root / "shop/nested/CODEOWNERS").write_text("* @nested\n*.py @nested/python\n")
        (self.root / "other/api.py").write_text('def send():\n    broker.publish("notice", 1)\n')
        entries = dict(
            shop=dict(primary="sales", contributors=["both"], paths={"b.py": "pricing"}),
            other=dict(primary="events", contributors=[], paths={}),
        )
        ownership = organization.Ownership("example", entries)
        with closing(sqlite3.connect(self.path)) as db:
            engine.index(db, self.root)
            organization.bind(db, ownership)
            data = graph.run(db, "dependency_map", level="team")
            token = data["snapshot_info"]["generation"]
            self.assertEqual(
                {x["source"] for x in data["items"]}, {"team:sales", "team:both", "team:pricing"}
            )
            row = next(x for x in data["items"] if x["source"] == "team:pricing")
            self.assertEqual(row["evidence"][0]["path"], "shop/b.py")
            rows = graph.run(db, "dependency_map")["items"]
            self.assertEqual({x["source"] for x in rows}, {"shop", "shop/nested"})
            self.assertTrue(any("team:nested/python" in x["consumer"]["owners"] for x in rows))
            for change in ("reassign", "refresh", "restrict"):
                if change == "reassign":
                    entries["shop"]["paths"] = {"b.py": "reassigned"}
                    organization.bind(db, ownership)
                elif change == "refresh":
                    (self.root / "shop/CODEOWNERS").write_text("* @one\nc.py @two\n")
                    engine.index(db, self.root)
                else:
                    graph.restrict(db, ["shop"])
                    organization.bind(db, ownership)
                with self.assertRaisesRegex(ValueError, "Restart"):
                    graph.run(db, "dependency_map", level="team", expected_generation=token)
                result = dependency_map.collect(db)
                with patch.object(dependency_map, "uniform_ownership", return_value=False):
                    self.assertEqual(result, dependency_map.collect(db, service_names={}))
                page = graph.run(db, "dependency_map", level="team")
                token = page["snapshot_info"]["generation"]
                if change == "restrict":
                    self.assertEqual(page["total"], 0)
                    self.assertNotIn("team:events", str(page))
                    self.assertNotIn("other/api.py", str(page))
                else:
                    self.assertIn("team:reassigned", str(page))
                    self.assertNotIn("team:pricing", str(page))
                    if change == "refresh":
                        self.assertTrue(any("team:two" in e.owners for e in result[0]))
