"""Tests for an editor using explicit file choices with a fresh Explore transaction."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if not sys.flags.isolated or sys.flags.no_site:
    sys.path.insert(0, str(HERE.parents[1]))

from contextvoyage import engine, graph
from contextvoyage.site_review import review_sites
from contextvoyage.explore_session import EditScope
from path_review import explicit_choices, path_ids, requested_value

REQUEST = "Change `job.queued` to `job.planned` for subscriptions. "
FILES = ["log/night.py:4", "log/night.py:8", "archive/main.py:3", "archived/main.py:4", "log/day.py:6"]


class ExplicitPaths(unittest.TestCase):
    def test_path_file_and_folder(self):
        self.assertEqual(path_ids("Review only log/night.py.", FILES), [1, 2])
        self.assertEqual(path_ids("Include only night.py and day.", FILES), [1, 2, 5])
        self.assertEqual(path_ids("Just log/.", FILES), [1, 2, 5])
        self.assertEqual(path_ids("Only archive.", FILES), [3])
        self.assertEqual(path_ids("Every path except log/.", FILES), [3, 4])
        self.assertEqual(path_ids("Select all matches excluding archived/ and log/day.py.", FILES), [1, 2, 3])
        self.assertEqual(path_ids("Update every file.", FILES), [1, 2, 3, 4, 5])

    def test_malformed_incomplete_or_ambiguous(self):
        for text in [
            "Only log.",
            "Only main.py.",
            "Only main.",
            "Only missing.",
            "Only log/night.py and missing.",
            "Only NIGHT.",
            "Only day, day.",
            "Only day and log/.",
            "Only ../log/.",
            "Only ./log/.",
            "Only /archive/",
            "Only log/*.py.",
            "All jobs except later.",
            "Every file. Keep archive intact.",
            "Only night. Only day.",
            "Only day and anything else.",
            "Every file except x and day.",
            "Each file except day. Leave night alone.",
            "Which lines ran in production?",
            "Any file outside these folders.",
            "",
            "Take the last two.",
            "All files?",
            "Only " + 5000 * "x",
            "Only the second and first files.",
            "Only log//.",
        ]:
            with self.subTest(text=text[:60]):
                self.assertEqual(path_ids(text, FILES), [])

    def test_locations_are_bounded(self):
        for rows in [
            [],
            FILES + FILES,
            ["x:0"],
            ["x:-1"],
            ["a:x:3"],
            ["../x:1"],
            ["/tmp/x:1"],
            ["x//y:2"],
            ["a\\file:2"],
            ["a:100000000000"],
            [f"x:{k + 1}" for k in range(9)],
        ]:
            self.assertEqual(path_ids("Every file.", rows), [])

    def test_source_free_scope(self):
        def choose(text, **changes):
            menu = dict(
                status="matched", rows=[dict(id=n, at=at) for n, at in enumerate(FILES, 1)], truncated=False
            )
            return explicit_choices(text)(dict(menu, **changes))

        self.assertEqual(choose(REQUEST + "Only archive and day."), {"rows": [3, 5]})
        self.assertEqual(choose(REQUEST + "All files except night."), {"rows": [3, 4, 5]})
        self.assertEqual(choose(REQUEST + "All files.", truncated=True), {"rows": []})
        self.assertEqual(choose("Every path.", status="ambiguous"), {"rows": []})
        self.assertEqual(choose("Every path.", rows=[]), {"rows": []})
        for k in (0, True, 2):
            with self.assertRaises(ValueError):
                choose("Every path.", rows=[dict(id=k, at=FILES[0])])

    def test_quote_is_from_the_instruction(self):
        text = REQUEST + "Only log/."

        def ask(guide, data, schema):
            self.assertEqual(data, dict(request=text, relationship="consumers"))
            self.assertEqual(schema["properties"]["replacement"]["enum"], ["", "job.planned", "job.queued"])
            self.assertFalse(schema["additionalProperties"])
            return dict(replacement="job.planned")

        self.assertEqual(requested_value(text, "consumers", ask), "job.planned")
        self.assertIsNone(requested_value(text, "consumers", lambda *_: {"replacement": ""}))
        for invalid in [
            None,
            {},
            {"replacement": None},
            {"replacement": "other"},
            {"replacement": "job.planned", "x": 1},
        ]:
            with self.assertRaises(ValueError):
                requested_value(text, "consumers", lambda *_: invalid)
        for text in ["Change this.", "Change `one` to `one`.", "Change `one()` to `two()`."]:
            self.assertIsNone(requested_value(text, "consumers", ask))


class CurrentEvidence(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        for name in ("log", "archive", "public"):
            root = self.root / name
            root.mkdir()
            (root / "read.py").write_text(
                '@broker.subscriber("job.queued")\ndef receive(value):return value\n'
            )
        engine.index(self.db, self.root, code=True)
        self.reads = 0
        self.policy = EditScope(("public/",))

    def read(self):
        self.reads += 1
        answer = graph.run_tool(
            self.db,
            "contextvoyage_explore",
            dict(query="job.queued", sites="consumers", source="none"),
            root=self.root,
        )
        self.assertFalse(answer["snippets"])
        return answer

    def test_verified_paths(self):
        for text, files in (
            ("Review every match except archive.", ["log"]),
            ("Only archive.", ["archive"]),
            ("Review every match.", ["archive", "log"]),
            ("Only public.", []),
            ("Every file except public.", []),
            ("Only read.py.", []),
        ):
            with self.subTest(text=text):
                self.reads = 0
                result = review_sites(self.read, explicit_choices(REQUEST + text), scope=lambda: self.policy)
                self.assertEqual([r["path"] for r in result.evidence], [f + "/read.py" for f in files])
                self.assertEqual(self.reads, 2 if files else 1)
                self.assertEqual(result.status, "selected" if files else "abstained")

    def test_changed_policy_or_file_stops_the_proposal(self):
        original = self.policy
        for change in ("policy", "file"):
            self.policy = original

            def choose(packet):
                self.assertNotIn("public", json.dumps(packet))
                if change == "file":
                    (self.root / "log/read.py").write_text("# changed")
                else:
                    self.policy = EditScope(("public/", "log/"))
                return explicit_choices("Only log.")(packet)

            with self.assertRaises(ValueError):
                review_sites(self.read, choose, scope=lambda: self.policy)


if __name__ == "__main__":
    unittest.main()
