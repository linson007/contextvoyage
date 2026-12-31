"""Exercise allocation evidence, refreshes and permission boundaries."""

import sqlite3
import unittest
from contextlib import closing

from contextvoyage import engine, graph
from tests.test_enterprise_validation import Workspace
from tests.test_java import INSTALLED

PATH = "shop/app/src/main/java/Use.java"
PREFIX = "java:" + PATH + "."
CODE = """interface Rate { default int rate() { return 0; } }
class Parent { public int rate() { return 1; } }
class A extends Parent implements Rate {}
class B implements Rate { public int rate() { return 2; } }
class C implements Rate {}
class Use {
    static void one(Rate r) { r.rate(); }
    static void mixed(Rate r) { r.rate(); }
    static void unknown(Rate r) { r.rate(); }
    static void referenced(Rate r) { r.rate(); }
    void use(Rate other) {
        one(new A()); mixed(new A()); mixed(new B());
        unknown(new B()); unknown(other);
        referenced(new A()); java.util.function.Consumer<Rate> f = Use::referenced;
    }
    void alias() { Rate first = new A(); Rate second = first; second.rate(); }
    void reassigned() { Rate a = new A(); a = new B(); a.rate(); }
    void same(Rate other) { Rate a = new A(); a.rate(); other.rate(); }
    void array() { Rate[] xs = { new B(), new C() }; xs[1].rate(); }
    void variable(int i) { Rate[] xs = { new A() }; xs[i].rate(); }
    void mutated() { Rate[] xs = { new A() }; xs[0] = new B(); xs[0].rate(); }
    void escape() { Rate[] xs = { new A() }; Rate[] ys = xs; xs[0].rate(); }
}"""


@unittest.skipUnless(INSTALLED, "JDK and Java parser required")
class Receivers(Workspace):
    def test_evidence_only(self):
        file = self.write(PATH, CODE)
        with closing(sqlite3.connect(":memory:")) as db:

            def refresh():
                self.assertFalse(engine.index(db, self.root, java_modules=True)["errors"])

            def observed(name):
                rows = graph.run(db, "expand_node", node=PREFIX + "Use." + name, direction="forward")[
                    "evidence"
                ]
                (row,) = (r for r in rows if r["target"] == PREFIX + "Rate.rate")
                self.assertEqual(
                    row["dispatch_candidates"], [PREFIX + t + ".rate" for t in ("B", "Parent", "Rate")]
                )
                self.assertEqual(row["dispatch_confidence"]["score"], 2)
                return row.get("receiver_candidates")

            refresh()
            self.assertFalse(db.execute("SELECT 1 FROM edges WHERE rel GLOB 'java_receiver_*'").fetchone())
            self.assertEqual(observed("one"), {PREFIX + "Parent.rate": "argument"})
            self.assertEqual(observed("alias"), {PREFIX + "Parent.rate": "local"})
            self.assertEqual(observed("array"), {PREFIX + "Rate.rate": "array"})
            for name in (
                "mixed",
                "unknown",
                "referenced",
                "reassigned",
                "same",
                "variable",
                "mutated",
                "escape",
            ):
                with self.subTest(name=name):
                    self.assertIsNone(observed(name))
            file.write_text(CODE.replace("one(new A())", "one(new B())"))
            refresh()
            self.assertEqual(observed("one"), {PREFIX + "B.rate": "argument"})
            graph.restrict(db, ["shop/app"])
            self.assertIsNone(observed("one"))
            self.assertIsNone(observed("alias"))
