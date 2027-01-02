"""Frozen ordinary-class examples. The final scenario uses an unrelated caller and symbol."""

import json
import unittest

from contextvoyage import engine, graph
from tests.test_enterprise_validation import Workspace
from tests.test_service_links import installed

METHOD = "public static int Fee(int n) => n+1;"
CLASS = "public class Pricing { " + METHOD + " }"
CALL = "Pricing.Fee(10)"
USE = "class Checkout { int Total() => " + CALL + "; }"

POSITIVES = {
    "public": (CLASS, USE),
    "internal": (CLASS.replace("public static", "internal static"), USE),
    "default type visibility": (CLASS.replace("public class", "class"), USE),
    "sealed": (CLASS.replace("class", "sealed class"), USE),
    "constructor": (CLASS, "class Checkout { Checkout(){ var fee = Pricing.Fee(10); } }"),
    "static caller": (CLASS, USE.replace("int Total", "static int Total")),
    "body": (CLASS.replace("=> n+1;", "{return n+1;}"), USE),
    "void": (
        CLASS.replace("int Fee(int n) => n+1;", "void Fee(int n) {}"),
        USE.replace("int Total", "void Total"),
    ),
    "no args": (CLASS.replace("int n", "").replace("n+1", "0"), USE.replace("10", "")),
    "two args": (CLASS.replace("int n", "int n, int m"), USE.replace("10", "10, 20")),
    "default": (CLASS.replace("int n", "int n, int m=0"), USE),
    "explicit default": (CLASS.replace("int n", "int n, int m=0"), USE.replace("10", "10, 5")),
    "same namespace": ("namespace App; " + CLASS, "namespace App; " + USE),
    "block namespace": ("namespace App { " + CLASS + " }", "namespace App { " + USE + " }"),
    "namespace import": ("namespace Tools; " + CLASS, "using Tools; namespace App; " + USE),
    "dotted import": ("namespace Parent.Tools; " + CLASS, "using Parent.Tools; " + USE),
    "relative import": ("namespace App.Tools; " + CLASS, "namespace App; using Tools; " + USE),
    "other members": (CLASS.replace(METHOD, METHOD + " public int Tax()=>0;"), USE),
    "line break": (CLASS, USE.replace(CALL, "Pricing.\nFee(10)")),
    "nested expression": (CLASS, USE.replace(CALL, "1+2*" + CALL)),
}

NEGATIVES = {
    "private": (CLASS.replace("public static", "private static"), USE),
    "protected": (CLASS.replace("public static", "protected static"), USE),
    "instance": (CLASS.replace("static ", ""), USE),
    "partial type": (CLASS.replace("class", "partial class"), USE),
    "generic type": (CLASS.replace("Pricing", "Pricing<T>"), USE),
    "generic method": (CLASS.replace("Fee", "Fee<T>"), USE),
    "overload": (CLASS.replace(METHOD, METHOD + " public static int Fee(string n)=>0;"), USE),
    "instance overload": (CLASS.replace(METHOD, METHOD + " public int Fee(string n)=>0;"), USE),
    "parameter": (CLASS, USE.replace("Total()", "Total(Other Pricing)")),
    "escaped name": (CLASS, USE.replace("Total()", "Total(Other @Pricing)")),
    "field": (CLASS, USE.replace("int Total", "Other Pricing; int Total")),
    "property": (CLASS, USE.replace("int Total", "Other Pricing {get;set;} int Total")),
    "local": (CLASS, "class X { int Total(){ var Pricing = new Other(); return Pricing.Fee(10); } }"),
    "lambda": (CLASS, "class X { void Total(){ Consume(Pricing => Pricing.Fee(10)); } }"),
    "name alias": (CLASS, "using Pricing = Other; " + USE),
    "missing import": ("namespace Other; " + CLASS, USE),
    "too few": (CLASS, USE.replace("10", "")),
    "too many": (CLASS, USE.replace("10", "10, 20")),
    "named argument": (CLASS, USE.replace("10", "other: 10")),
    "by reference": (CLASS, USE.replace("10", "ref value")),
    "caller type parameter": (CLASS, USE.replace("Checkout", "Checkout<Pricing>")),
    "caller base members": (CLASS, USE.replace("Checkout", "Checkout : Base")),
    "nested type": (CLASS, USE.replace("int Total", "class Pricing {} int Total")),
    "comment": (CLASS, USE.replace(CALL, "0 /*" + CALL + "*/")),
    "string": (CLASS, USE.replace(CALL, '"' + CALL + '".Length')),
}


@unittest.skipUnless(installed("tree_sitter", "tree_sitter_c_sharp"), "C# grammar required")
class OrdinaryStatic(Workspace):
    def sites(self, db):
        return db.execute("SELECT path,line FROM edges WHERE rel='cs_calls' ORDER BY path").fetchall()

    def test_frozen_matrix(self):
        for group, expected in ((POSITIVES, True), (NEGATIVES, False)):
            self.assertGreaterEqual(len(group), 20)
            for label, (producer, consumer) in group.items():
                with self.subTest(label=label):
                    self.write("Pricing.cs", producer)
                    self.write("Checkout.cs", consumer)
                    db = self.index()
                    line = consumer[: consumer.index("Fee")].count("\n") + 1
                    self.assertEqual(self.sites(db), [("Checkout.cs", line)] if expected else [])
                    db.close()

    def test_cross_folder_and_refresh(self):
        self.write("shop/main/Pricing.cs", CLASS)
        self.write("shop/main/Checkout.cs", USE)
        self.write("shop/other/Checkout.cs", USE)
        self.write("other/Checkout.cs", USE)
        db = self.index()
        self.assertEqual(self.sites(db), [("shop/main/Checkout.cs", 1)])
        collision = self.write("shop/other/Pricing.cs", CLASS)
        engine.index(db, self.root, code=True)
        self.assertFalse(self.sites(db))
        collision.unlink()
        engine.index(db, self.root, code=True)
        self.assertEqual(self.sites(db), self.sites(self.index()))
        graph.restrict(db, ["shop/other"])
        self.assertNotIn(
            "shop/main", json.dumps(graph.run(db, "contextvoyage_explore", query="Who calls Fee?"))
        )

    def test_bindings_in_other_files_can_disqualify_an_ordinary_receiver(self):
        self.write("shop/Pricing.cs", CLASS)
        self.write("shop/Checkout.cs", USE)
        block = self.write("shop/Global.cs", "")
        db = self.index()
        self.assertEqual(self.sites(db), [("shop/Checkout.cs", 1)])
        for source in (
            "global using Pricing = Other.Pricing;",
            "global using @Pricing = Other;",
            "global using static Other;",
            "public struct Pricing { public static int Fee(int n) => n; }",
            "record Pricing(int Value);",
            "enum Pricing { First }",
        ):
            with self.subTest(source=source):
                block.write_text(source)
                engine.index(db, self.root, code=True)
                self.assertEqual(self.sites(db), [])
                block.write_text("global using Different = Other;")
                engine.index(db, self.root, code=True)
                self.assertEqual(self.sites(db), [("shop/Checkout.cs", 1)])
        self.write("shop/Checkout.cs", "using static Other; " + USE)
        engine.index(db, self.root, code=True)
        self.assertFalse(self.sites(db))

    def test_deconstruction_and_out_variables_hide_the_type(self):
        self.write("Pricing.cs", CLASS)
        for binding in (
            "var (Pricing, _) = (new Other(), 1);",
            "var (_, @Pricing) = (1, new Other());",
            "(Other Pricing, _) = (new Other(), 1);",
            "Assign(out var Pricing);",
            "Assign(out Other @Pricing);",
        ):
            with self.subTest(binding=binding):
                self.write("Client.cs", "class X { int Total(){ " + binding + " return Pricing.Fee(1); } }")
                db = self.index()
                self.assertFalse(self.sites(db))
                db.close()

    def test_pattern_variables_and_escaped_names_do_not_supply_static_receivers(self):
        self.write("Pricing.cs", CLASS)
        self.write("Other.cs", "public class Other { public int Fee(int n)=>n; }")
        for method in (
            "int M(Other x) => x is {} Pricing ? Pricing.Fee(1) : 0;",
            "int M(Other x) => x is Other {} @Pricing ? Pricing.Fee(1) : 0;",
            "int M(Other x) => x switch { {} Pricing => Pricing.Fee(1), _ => 0 };",
            "int M(Other x) { if (x is {} Pricing && Pricing.Fee(1)>0) return 1; return 0; }",
            r"int M(Other Pr\u0069cing) => Pricing.Fee(2);",
            r"int M(Other Pr\U00000069cing) => Pricing.Fee(2);",
            r"int M() { Other Pr\u0069cing = new(); return Pricing.Fee(2); }",
            r"Other @Pr\u0069cing = new(); int M() => Pricing.Fee(2);",
            r"class Pr\u0069cing { public static int Fee(int n)=>n; } int M() => Pricing.Fee(2);",
            r"int M(Other Pr\u200Dicing) => Pricing.Fee(2);",
            "int M(Other Pr\u200dicing) => Pricing.Fee(2);",
            "int M(Other[] xs) => (from x in xs select x into Pricing select Pricing.Fee(2)).First();",
        ):
            with self.subTest(method=method):
                # A different method in the same file still refers to the sibling class.
                extra = (
                    ""
                    if "class " in method or method.startswith("Other ")
                    else "\n int Valid() => Pricing.Fee(1);"
                )
                self.write("Checkout.cs", "class Checkout { " + method + extra + " }")
                db = self.index()
                self.assertEqual(self.sites(db), [("Checkout.cs", 2)] if extra else [])
                db.close()

    def test_alias_and_escaped_overload_invalidate_a_sibling_call(self):
        producer = self.write("Pricing.cs", "namespace Catalog; " + CLASS)
        consumer = self.write("Checkout.cs", "using Catalog; " + USE)
        other = self.write("Other.cs", "class Alternate { public static int Fee(int n) => n; }")
        db = self.index()
        self.addCleanup(db.close)
        self.assertEqual(self.sites(db), [("Checkout.cs", 1)])
        # Unchanged source still needs fresh binding facts after upgrading.
        db.execute(
            "UPDATE metadata SET value=replace(value, ':cs-static4', ':cs-static3') "
            "WHERE key IN ('extractors','filesystem_base')"
        )
        db.execute("DELETE FROM edges WHERE rel='cs_calls'")
        db.commit()
        self.assertGreaterEqual(engine.index(db, self.root, code=True)["reindexed"], 3)
        self.assertEqual(self.sites(db), [("Checkout.cs", 1)])
        self.assertEqual(engine.index(db, self.root, code=True)["reindexed"], 0)
        for where, replacement in (
            (other, r"global using Pr\u0069cing = Alternate; " + other.read_text()),
            (consumer, "using Pricing /* import */ = Alternate; " + consumer.read_text()),
            (other, r"class Pr\u0069cing { public static int Fee(int n) => n; }"),
            (
                producer,
                producer.read_text().replace(METHOD, METHOD + r" public static int F\u0065e(string s)=>0;"),
            ),
            (
                producer,
                producer.read_text().replace(METHOD, METHOD + " public static int @Fee(string s)=>0;"),
            ),
        ):
            with self.subTest(replacement=replacement):
                original = where.read_text()
                where.write_text(replacement)
                engine.index(db, self.root, code=True)
                self.assertEqual(self.sites(db), [])
                where.write_text(original)
                engine.index(db, self.root, code=True)
                self.assertEqual(self.sites(db), [("Checkout.cs", 1)])

    def test_holdout(self):
        self.write(
            "pay/Clock.cs",
            "namespace Time; public sealed class Clock { public static int Day(int hour=0) => hour / 24; }",
        )
        self.write(
            "pay/Batch.cs", "using Time;\nnamespace Jobs;\nclass Batch {\n int Start() => Clock.Day();\n}"
        )
        db = self.index()
        self.assertEqual(self.sites(db), [("pay/Batch.cs", 4)])
        self.write("pay/Consumer.cs", "class Client { int Run(Clock clock) => clock.Day(1); }")
        self.write("pay/Batch.cs", "class Batch {}")
        engine.index(db, self.root, code=True)
        missing = graph.run(db, "contextvoyage_explore", query="Who calls Day?")
        self.assertIn("csharp_receiver_unverified", missing["gaps"])
        self.assertEqual(missing["analysis"]["csharp"], "inferred_subset")
        self.write(
            "pay/Batch.cs", "using Time;\nnamespace Jobs;\nclass Batch {\n int Start() => Clock.Day();\n}"
        )
        engine.index(db, self.root, code=True)
        self.assertEqual(
            graph.run(db, "contextvoyage_explore", query="Who calls Day?")["evidence"][0]["line"], 4
        )
