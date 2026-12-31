"""R2 · A servlet prefix can change an API without changing any Java source."""

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from contextvoyage import change_evidence, engine, graph, pr_report, review, route_changes, web
from tests.test_hub import commit
from tests.test_service_links import installed

PROPS = "accounts/src/main/resources/application.properties"
JAVA = "accounts/src/main/java/Users.java"
CART = "cart/api.py"
OLD = "spring.application.name=accounts\nserver.servlet.context-path=/v1\n"
NEW = OLD.replace("/v1", "/v2")


@unittest.skipUnless(installed("tree_sitter", "tree_sitter_java"), "Java grammar")
class EffectiveRoutes(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.private = Path(scratch.name).resolve() / "home"
        self.root = self.private.parent / "services"
        self.write(JAVA, '@RestController class Users {\n@GetMapping("/users") void read(){}\n}\n')
        self.write(PROPS, OLD)
        self.write(CART, 'import requests\ndef fetch(): return requests.get("https://accounts/v1/users")\n')
        self.write("cart/CODEOWNERS", "* @cart-reviewers\n")
        self.write(
            "accounts/other/src/main/java/Orders.java",
            '@RestController class Orders { @GetMapping("/orders") void get(){} }',
        )
        self.write(
            "accounts/other/src/main/resources/application.properties", "server.servlet.context-path=/else\n"
        )
        self.write("cart/other.py", 'import requests\nrequests.get("https://accounts/else/orders")\n')

    def write(self, path, body):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(body)
        return file

    def index(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.assertFalse(engine.index(db, self.root)["errors"])
        return db

    def transition(self, result, old="/v1", new="/v2"):
        (row,) = result["effective_routes"]
        self.assertEqual(row["module"], "accounts/")
        self.assertEqual(row["reason"], "server.servlet.context-path")
        for side, prefix in (("base", old), ("head", new)):
            entry = row[side]
            self.assertEqual(entry["target"], f"route:GET {prefix}/users")
            self.assertEqual((entry["path"], entry["line"]), (JAVA, 2))
            if prefix:
                (site,) = entry["configuration"]
                self.assertEqual((site["path"], site["line"]), (PROPS, 2))
                self.assertTrue(site["digest"])
            else:
                self.assertEqual(entry["configuration"], [])
        if old == "/v1":
            (caller,) = row["base"]["callers"]
            self.assertEqual((caller["path"], caller["line"]), (CART, 2))
            self.assertTrue(caller["digest"])

    def test_r2_pinned_and_pr(self):
        base = self.index()
        self.write(PROPS, NEW)
        head = self.index()
        comparison = review.compare(base, head)
        self.assertEqual(comparison["changed"], [PROPS])
        self.transition(comparison)
        for db in (base, head):
            db.rollback()
        for visible in (base, head):
            report = pr_report.build(base, head, lambda **kw: graph.run(visible, "impact_summary", **kw))
            self.assertEqual(report["changed_files"], 1)
            self.assertIn("unknown_start", report["incomplete"])
            side = "head" if visible is base else "base"
            route = "/v2/users" if visible is base else "/v1/users"
            self.assertIn("route:GET " + route, report["unverified_contracts"][side])
            self.assertIn("Missing from shared graph", pr_report.markdown(report))
            self.transition(report)
            self.assertIn("service-http:GET accounts/v1/users", report["changed_contracts"]["removed"])
            self.assertIn("service-http:GET accounts/v2/users", report["changed_contracts"]["added"])
            self.assertEqual([s["service"] for s in report["services"]], ["cart"])
            text = pr_report.markdown(report)
            for fragment in (
                "server.servlet.context-path",
                PROPS + ":2",
                JAVA + ":2",
                CART + ":2",
                "/v1/users",
                "/v2/users",
            ):
                self.assertIn(fragment, text)
            for db in (base, head):
                db.rollback()

    def test_r2_managed_git_and_restricted(self):
        for folder in self.root.iterdir():
            commit(folder, 1700000000)
        workspace = web.Workspace(self.private, demo=False)
        key = workspace.add(self.root, {})["key"]
        self.write(PROPS, NEW)
        subprocess.run(["git", "-C", self.root / "accounts", "add", "-u"], check=True)

        def cli(*flags):
            return subprocess.check_output(
                [
                    sys.executable,
                    "-m",
                    "contextvoyage",
                    "review",
                    "--home",
                    self.private,
                    "--workspace",
                    "services",
                    *flags,
                ],
                text=True,
            )

        for flags in ([], ["--staged"]):
            result = json.loads(cli(*flags, "--json"))
            self.transition(result)
            self.assertEqual(result["paths"], [PROPS])
            self.assertEqual(result["summary"]["services"], 1)
        self.assertIn("server.servlet.context-path", cli("--explain"))
        workspace.run("refresh", key)
        workspace.run("refresh", key)
        draft = workspace.run("change_review", key, args={"paths": [PROPS]})
        self.transition(draft["report"])
        self.assertIn(CART + ":2", draft["markdown"])
        with closing(sqlite3.connect(self.private / (key + ".sqlite"))) as db:

            def compare():
                return graph.run(db, "review_change", paths=[PROPS], analysis_mode="compare")

            self.transition(compare())
            graph.restrict(db, ["accounts/src/main/resources"])
            hidden = compare()
            self.assertIn("baseline_unavailable", hidden["gaps"])
            self.assertNotIn(CART, str(hidden))
            self.assertNotIn(JAVA, str(hidden))

    def test_r2_prefix_add_remove_and_unrelated_property(self):
        for first, last, old, new in [
            (OLD, "spring.application.name=accounts\n", "/v1", ""),
            ("spring.application.name=accounts\n", NEW, "", "/v2"),
            (OLD, OLD + "other.setting=changed\n", "/v1", "/v1"),
        ]:
            self.write(PROPS, first)
            base = self.index()
            self.write(PROPS, last)
            result = review.compare(base, self.index())
            if old == new:
                self.assertFalse(result["effective_routes"])
                self.assertFalse(result["candidates"])
            else:
                self.transition(result, old, new)

    def test_r2_bounded_baseline_and_failed_parsing(self):
        base = self.index()
        before, used = route_changes.snapshot(base, [PROPS], limit=1)
        self.assertLessEqual(used, 1)
        self.write(PROPS, NEW)
        head = self.index()
        after = route_changes.snapshot(head, [PROPS])[0]
        self.assertEqual(route_changes.compare(before, after, []), ([], ["baseline_unavailable"]))
        head.execute("UPDATE files SET error='unusable' WHERE path=?", (JAVA,))
        broken = route_changes.snapshot(head, [PROPS])[0]
        self.assertEqual(broken["accounts/"].get("gap"), "baseline_unavailable")
        head.execute("UPDATE files SET error=NULL WHERE path=?", (JAVA,))
        head.execute("DELETE FROM edges WHERE path=?", (PROPS,))
        head.execute("UPDATE files SET error='invalid configuration' WHERE path=?", (PROPS,))
        bad_config = route_changes.snapshot(head, [PROPS])[0]
        self.assertEqual(bad_config["accounts/"].get("gap"), "baseline_unavailable")

    def test_r2_multiple_methods_on_the_same_handler_line(self):
        db = self.index()
        key, owner, line = db.execute(
            "SELECT src,dst,line FROM edges WHERE path=? AND rel='spring_handler'", (JAVA,)
        ).fetchone()
        for other in ("service-http:POST accounts/v1/users", "service-http:GET accounts/v1/secret"):
            db.execute("INSERT INTO edges VALUES(?,?,?,?,?)", (JAVA, other, "spring_handler", owner, line))
        target = "route:GET /v1/users"
        nodes = change_evidence.contract_nodes(db, JAVA, owner, "handles", target, line)
        self.assertEqual(nodes, {target, key})

    def test_r2_legacy_index_hides_local_mounts_before_first_refresh(self):
        db = self.index()
        # 1.1.11 qualified local Spring routes before storing their proof sites.
        db.execute("DELETE FROM bindings WHERE role IN ('route_context','spring_route_context')")
        db.execute("UPDATE metadata SET value=replace(value, ':http-routes2','') WHERE key='extractors'")
        db.commit()
        with closing(sqlite3.connect(":memory:")) as scoped:
            db.backup(scoped)
            graph.restrict(scoped, ["accounts/src/main/java", "accounts/other", "cart"])
            for table in ("edges", "words", "concepts", "bindings"):
                visible = list(scoped.execute(f"SELECT * FROM {table} WHERE path=?", (JAVA,)))
                self.assertNotIn("/v1", str(visible))
            self.assertFalse(graph.run(scoped, "impact_summary", path=JAVA)["groups"])
            self.assertIsNone(
                scoped.execute("SELECT 1 FROM edges WHERE path=? AND rel='http_client'", (CART,)).fetchone()
            )
            self.assertTrue(
                scoped.execute(
                    "SELECT 1 FROM edges WHERE rel='handles' AND dst='route:GET /else/orders'"
                ).fetchone()
            )
        graph.restrict(db, ["accounts", "cart"])
        self.assertTrue(graph.run(db, "impact_summary", path=JAVA)["groups"])

    def test_r2_conflicting_unresolved_and_hidden_settings(self):
        self.write("cart/raw.py", 'import requests\nrequests.get("https://accounts/users")\n')
        base = self.index()
        with closing(sqlite3.connect(":memory:")) as scoped:
            base.backup(scoped)
            graph.restrict(scoped, ["accounts/src/main/java", "cart"])
            visible = list(scoped.execute("SELECT rel,dst FROM edges WHERE path=?", (JAVA,)))
            self.assertNotIn("/v1", str(visible))
            self.assertFalse(graph.run(scoped, "impact_summary", path=JAVA)["groups"])
        for value in (OLD + "server.servlet.context-path=/v2\n", OLD.replace("/v1", "${UNKNOWN}")):
            self.write(PROPS, value)
            head = self.index()
            self.assertFalse(graph.run(head, "impact_summary", path=JAVA)["groups"])
            result = review.compare(base, head)
            self.assertFalse(result["effective_routes"])
            self.assertIn("unresolved_route_context", result["comparison_gaps"])
            base.rollback()
