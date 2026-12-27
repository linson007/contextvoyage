"""V1 validates the protocol on synthetic rows only. No study is performed."""

import hashlib
import json
import unittest
from unittest.mock import patch

from benchmarks import benchmark_study as study


def encode(rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


class StudyProtocol(unittest.TestCase):
    def setUp(self):
        self.labels, self.trials, self.adoption = [], [], []
        for i in range(3):
            team = f"hidden-team-{i}"
            self.adoption.append(
                dict(
                    team=team,
                    setup_minutes=10 + i,
                    maintenance_minutes=3,
                    reviewer_changed_cases=[f"hidden-case-{i * 10}"],
                    rollout_changed_cases=[f"hidden-case-{i * 10}"] if not i else [],
                    unaided_repeat=i != 1,
                    paid_interest=("yes", "no", "undecided")[i],
                )
            )
            for j in range(i * 10, i * 10 + 10):
                key = f"hidden-case-{j}"
                kind = study.SCENARIOS[j % 6]
                found = [] if kind == "control" else ["hidden-service"]
                self.labels.append(
                    dict(
                        team=team,
                        case=key,
                        affected=found,
                        critical=found if j == 0 else [],
                        unsafe=bool(found),
                        scenario=kind,
                        independent=True,
                        historical=True,
                    )
                )
                for workflow in study.WORKFLOWS:
                    self.trials.append(
                        dict(
                            case=key,
                            workflow=workflow,
                            found=found,
                            adjudicated=True,
                            assured_safe=False,
                            tools=3,
                            tokens=20,
                            seconds=40,
                            first_verified_seconds=5 if found else None,
                        )
                    )

    def score(self, digest=None):
        labels = encode(self.labels)
        return study.paired_study(
            labels,
            encode(self.trials).splitlines(),
            encode(self.adoption).splitlines(),
            digest or study.freeze(labels),
        )

    def test_v1_private_aggregates_and_investigation(self):
        result = self.score()
        self.assertEqual((result["teams"], result["cases"], result["trials"]), (3, 30, 150))
        self.assertEqual(result["adoption"]["reviewer_changed_cases"], 3)
        self.assertEqual(result["adoption"]["rollout_changed_cases"], 1)
        self.assertEqual(result["adoption"]["unaided_repeat_teams"], 2)
        self.assertEqual(result["adoption"]["paid_interest"], {"yes": 1, "no": 1, "undecided": 1})
        self.assertEqual(result["adoption"]["median_setup_minutes"], 11)
        self.assertEqual(result["workflows"]["dashboard"]["matched"], 25)
        self.assertFalse(result["investigation_required"])
        self.trials[0].update(found=["hidden-wrong"], first_verified_seconds=None)
        result = self.score()
        self.assertTrue(result["investigation_required"])
        self.assertEqual(result["workflows"]["editor"]["critical_misses"], 1)
        self.assertEqual(result["workflows"]["editor"]["incorrect"], 1)
        self.trials[0].update(found=["hidden-service"], first_verified_seconds=4, assured_safe=True)
        result = self.score()
        self.assertEqual(result["workflows"]["editor"]["critical_misses"], 0)
        self.assertEqual(result["workflows"]["editor"]["false_assurances"], 1)
        self.assertTrue(result["investigation_required"])
        self.assertNotIn("hidden-", json.dumps(result))

    def test_v1_freeze_and_independence(self):
        digest = study.freeze(encode(self.labels))
        self.assertEqual(digest, hashlib.sha256(encode(self.labels)).hexdigest())
        self.labels[0]["critical"] = []
        with self.assertRaises(ValueError):
            self.score(digest)
        for bad in [
            {"independent": False},
            {"historical": False},
            {"team": "hidden-team-1"},
            {"team": ""},
            {"critical": ["other"]},
            {"scenario": "event"},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                study.freeze(encode([{**self.labels[0], **bad}, *self.labels[1:]]))

    def test_v1_requires_all_observations_in_scope(self):
        for bad in [
            {"team": "hidden-team-2"},
            {"reviewer_changed_cases": ["hidden-case-12"]},
            {"rollout_changed_cases": ["hidden-case-1", "hidden-case-1"]},
            {"setup_minutes": -1},
            {"maintenance_minutes": float("inf")},
            {"unaided_repeat": 1},
            {"paid_interest": "unknown"},
        ]:
            with self.subTest(bad=bad), patch.dict(self.adoption[0], bad), self.assertRaises(ValueError):
                self.score()
        with patch.dict(self.trials[0], adjudicated=False), self.assertRaises(ValueError):
            self.score()
        with patch.object(self, "trials", self.trials[:-1]), self.assertRaises(ValueError):
            self.score()
        with patch.object(self, "adoption", self.adoption[:-1]), self.assertRaises(ValueError):
            self.score()
