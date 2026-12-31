import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from contextvoyage import engine, extractors, spring_config, sync
from tests.test_hub import commit


class Priorities(unittest.TestCase):
    def test_profile_expressions(self):
        for expr in ("qa & east", "prod | east", "qa & !west", "(qa | prod) & !(west | dev)"):
            self.assertTrue(spring_config.matches(expr, "qa,east"))
        for expr in (
            "qa & !east",
            "prod | west",
            "qa & east | prod",
            "qa && east",
            "(qa | east",
            "qa | (west & )",
            "!" * 15 + "qa",
            "!",
        ):
            self.assertFalse(spring_config.matches(expr, "qa,east"))
        self.assertFalse(spring_config.matches("!qa", None))

    def test_nested(self):
        query = "${BASE:${server.url:https://backup}}/v2"
        self.assertEqual(extractors.expand(query, {}), "https://backup/v2")
        self.assertEqual(extractors.expand(query, {"server.url": "https://upstream"}), "https://upstream/v2")
        self.assertEqual(extractors.expand(query, {"BASE": "https://primary"}), "https://primary/v2")
        self.assertEqual(extractors.expand("${x}", {"x": "${y}", "y": "${x}"}), "")

    def test_imports(self):
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
            root = Path(tmp)
            (root / "application.properties").write_text(
                "spring.config.import=routes.properties\nshop.topic=base\n"
            )
            settings = root / "routes.properties"
            settings.write_text("shop.topic=orders\ntoken=never-visible")
            sha = commit(root, 1700000000)
            settings.write_text("shop.topic=changed")
            options = {"profile": "qa,east", "spring_imports": ["routes.properties"], "code": True}

            def topic():
                return db.execute("SELECT dst FROM edges WHERE rel='resolves_to'").fetchall()

            sync.refresh(db, root, pins=[sha], **options)
            self.assertEqual(topic(), [("topic:orders",)])
            self.assertFalse(db.execute("SELECT * FROM chunks WHERE path='routes.properties'").fetchall())
            self.assertNotIn("never-visible", "".join(db.iterdump()))
            (root / "application.properties").write_text(
                "spring.config.import=optional:routes.properties\nshop.topic=base\n"
            )
            commit(root, 1700000010)
            sync.refresh(db, root, **options)
            self.assertEqual(topic(), [("topic:changed",)])
            settings.write_text("spring.config.import=application.properties")
            commit(root, 1700000020)
            with self.assertRaises(ValueError):
                sync.refresh(db, root, **options)
            self.assertEqual(topic(), [("topic:changed",)])
            for path in ("../escape.properties", "/etc/routes.properties", "https://example.org/x"):
                with self.assertRaises(ValueError):
                    engine.index(db, root, True, profile="qa", spring_imports=[path])

    def test_policy(self):
        from contextvoyage.review_policy import propose

        rules = {"api:.java": {"minimum": 0.7}}
        votes = [{"id": str(i), "rule": "api:.java", "useful": False} for i in range(10)]
        draft = propose(rules, votes)
        self.assertEqual(draft["rollback"], rules)
        self.assertNotIn("suppress", rules["api:.java"])
        self.assertTrue(draft["rules"]["api:.java"]["suppress"])
        self.assertIsNone(draft["metrics"]["api:.java"]["resolved"]["interval"])
        with self.assertRaises(ValueError):
            propose(rules, votes + votes)
        self.assertEqual(propose(rules, votes[:9])["rules"], rules)
        missing = [{"id": str(i), "rule": "api:.java"} for i in range(10, 20)]
        sparse = propose(rules, votes + missing)
        self.assertEqual(sparse["rules"], rules)
        self.assertEqual(sparse["metrics"]["api:.java"]["unrated"], 10)
