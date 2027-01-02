"""A faster query path must match the ordinary restricted view within the same grant."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from contextvoyage import engine, graph, relations

SCOPED = {
    "definition",
    "alias_definition",
    "package_definition",
    "py_calls",
    "py_receiver",
    "py_argument",
    "py_result",
    "svc_declared",
    "svc_defaults",
    "svc_module",
    "svc_catalog",
    "svc_codeowner",
    "deploy_selector",
    "rust_definition",
    "cs_definition",
    "kotlin_definition",
}
INDIRECT = {
    "route_context",
    "spring_route_context",
    "spring_proof",
    "spring_lookup",
    "spring_url_lookup",
    "spring_client_proof",
    "sql_support",
    "grpc_proof",
    "java_receiver_declared",
    "java_dispatch",
    "di_hidden",
    "future_role",
}


class BindingViews(unittest.TestCase):
    def fixture(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        engine.initialize_schema(db)
        for folder in ("app/open", "app/open2", "app/private", "app2/open", "store"):
            path = folder + "/run.py"
            db.execute("INSERT INTO files VALUES(?,?,NULL)", (path, "d" * 64))
            db.executemany(
                "INSERT INTO bindings VALUES(?,?,?,?,?)",
                ((path, "id", role, "target", 1) for role in sorted(SCOPED | INDIRECT)),
            )
        return db

    def assert_same(self, db, expected):
        self.assertEqual(relations.path_bindings(db), "temp.path_bindings")
        rows = list(db.execute("SELECT * FROM temp.path_bindings ORDER BY path,role,line,node"))
        reference = [
            r for r in db.execute("SELECT * FROM bindings ORDER BY path,role,line,node") if r[2] in SCOPED
        ]
        self.assertEqual(rows, reference)
        self.assertEqual({r[0].rsplit("/", 1)[0] for r in rows}, set(expected))
        self.assertEqual({r[2] for r in rows}, SCOPED if expected else set())
        return rows

    def test_folder_grants_change_and_reject_repository_scope(self):
        db = self.fixture()
        self.assertEqual(relations.path_bindings(db), "bindings")
        graph.restrict(db, ["app"])
        self.assert_same(db, ["app/open", "app/open2", "app/private"])
        db.execute("UPDATE temp.permitted SET prefix='store/'")
        self.assert_same(db, ["store"])
        db.execute("DELETE FROM temp.permitted")
        self.assert_same(db, [])
        db.execute("INSERT INTO temp.permitted VALUES('app2/')")
        self.assert_same(db, ["app2/open"])
        db.execute("INSERT OR REPLACE INTO main.metadata VALUES('compiler_scope','repository')")
        self.assert_same(db, [])

    def test_nested_grants_recheck_compiler_destinations(self):
        db = self.fixture()
        db.executemany(
            "INSERT INTO bindings VALUES('app/open/run.py','id','definition',?,2)",
            [
                (f"return:{language}:{folder}/callee",)
                for language in ("typescript", "java", "kotlin", "go")
                for folder in ("app/private", "app/open")
            ],
        )
        graph.restrict(db, ["app/open", "store"])
        rows = self.assert_same(db, ["app/open", "store"])
        self.assertEqual(sum(r[-1] == 2 for r in rows), 4)
        self.assertNotIn("private", str(rows))
        db.execute("INSERT INTO temp.permitted VALUES('app/private/')")
        rows = self.assert_same(db, ["app/open", "app/private", "store"])
        self.assertEqual(sum(r[-1] == 2 for r in rows), 8)
        db.execute("DELETE FROM temp.permitted WHERE prefix='app/private/'")
        self.assertNotIn("private", str(self.assert_same(db, ["app/open", "store"])))

    @patch("contextvoyage.evidence.datetime")
    def test_python_imports_and_owners_match_the_general_view(self, clock):
        clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name in ("orders", "orders2"):
                folder = root / name
                folder.mkdir()
                (folder / "CODEOWNERS").write_text(f"* @commerce/{name}\n")
                (folder / "fees.py").write_text("def net_fee(value):\n    return value - 1\n")
                (folder / "use.py").write_text(
                    "from fees import net_fee as cost\ndef submit(amount):\n    return cost(amount)\n"
                )
            with closing(sqlite3.connect(":memory:")) as db:
                engine.index(db, root, code=True, region_chunks=True)
                graph.restrict(db, ["orders"])

                def lookup():
                    return [
                        graph.run(db, "contextvoyage_explore", **options)
                        for options in (
                            dict(query="Who calls net_fee?"),
                            dict(query="orders/fees.py:1", sites="callers"),
                            dict(query="submit", source="none"),
                        )
                    ]

                fast = lookup()
                self.assertEqual(fast[1]["sites"][0]["at"], "orders/use.py:3")
                self.assertIn("team:commerce/orders", str(fast[0]["ownership"]))
                self.assertNotIn("orders2", str(fast))
                db.execute("DROP VIEW temp.path_bindings")
                self.assertEqual(relations.path_bindings(db), "bindings")
                self.assertEqual(fast, lookup())
