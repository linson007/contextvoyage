"""Rust syntax links stay inside declared modules and visible source."""

import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from contextvoyage import engine, graph


@unittest.skipUnless(importlib.util.find_spec("tree_sitter_rust"), "optional Rust grammar")
class RustLinks(unittest.TestCase):
    def setUp(self):
        parent = tempfile.TemporaryDirectory()
        self.addCleanup(parent.cleanup)
        self.root = Path(parent.name).resolve()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.write("src/pricing.rs", "pub fn fee(amount: u32) -> u32 { amount / 5 }\n")
        self.write("src/main.rs", 'mod pricing;\nfn main() { println!("{}", pricing::fee(25)); }\n')

    def write(self, path, source):
        name = self.root / path
        name.parent.mkdir(exist_ok=True, parents=True)
        name.write_text(source)
        return name

    def index(self):
        engine.index(self.db, self.root, code=True, region_chunks=True)
        return list(
            self.db.execute("SELECT src,dst,path,line FROM edges WHERE rel='rust_calls' ORDER BY src,line")
        )

    def explore(self, question, **args):
        return graph.run(self.db, "contextvoyage_explore", query=question, **args)

    def test_declared_module_and_source(self):
        self.write("Cargo.toml", '[package]\nname = "demo"\n')
        self.write("target/debug/pricing.rs", "fn fee() {}")
        self.write("unrelated/main.rs", "fn main() { pricing::fee(0); }")
        self.assertEqual(
            self.index(), [("rust:src/main.rs.main", "rust:src/pricing.rs.fee", "src/main.rs", 2)]
        )
        result = self.explore("Who calls fee?")
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["evidence"][0]["quality"], "Inferred")
        self.assertEqual(result["evidence"][0]["line"], 2)
        self.assertEqual({s["path"] for s in result["snippets"]}, {"src/main.rs", "src/pricing.rs"})
        self.assertEqual(self.explore("src/main.rs:2", to="fee")["status"], "found")
        self.assertNotIn("target/debug", json.dumps(graph.index_status(self.db)))

    def test_borrowed_generic_impl_is_searchable_without_inventing_dispatch(self):
        self.write(
            "src/writer.rs",
            "struct Writer<T>(T);\n"
            "fn flush() {}\n"
            "impl<'a,T> Stream for &'a mut Writer<T> {\n"
            "    fn drain(self) { flush(); }\n"
            "}\n"
            "impl<T> Inspect for &Writer<T> {\n"
            "    fn check(self) { flush(); }\n"
            "}\n"
            "impl<T> Writer<T> { fn reset(self) { flush(); } }\n",
        )
        edges = self.index()
        for method, line in (("drain", 4), ("check", 7)):
            found = graph.run(self.db, "find_symbol", symbol=f"Writer#{method}")["matches"]
            self.assertEqual([(hit["path"], hit["line"]) for hit in found], [("src/writer.rs", line)])
            self.assertEqual(found[0]["candidates"], [])
            self.assertEqual(self.explore("Who calls " + method + "?")["status"], "unresolved")
        self.assertEqual(
            [(src, n) for src, dst, _, n in edges if dst.endswith(".flush")],
            [("rust:src/writer.rs.Writer.reset", 9)],
        )

    def test_alias_local_inline_impl_and_shadow(self):
        self.write(
            "src/main.rs",
            """mod pricing;
use pricing::fee as charge;
fn pay() { charge(1); }
fn local(charge: fn(u32)) { charge(2); }
fn closure() { let charge = |x| x; charge(3); }
fn nope() { something!(pricing::fee(4)); println!("pricing::fee(5)"); }
fn nested() { fn charge() {} charge(); }
mod helpers { pub fn calculate() {} }
fn total() { helpers::calculate(); }
struct Shop;
impl Shop {
 fn price() { Self::tax(); }
 fn tax() {}
}
fn checkout() { Shop::price(); }
// fn comment() { charge(10); }
""",
        )
        rows = self.index()
        self.assertEqual(
            [(src.split(".")[-1], dst.split(".")[-1]) for src, dst, _, _ in rows],
            [("price", "tax"), ("checkout", "price"), ("pay", "fee"), ("total", "calculate")],
        )
        self.assertEqual(self.explore("checkout -> tax")["status"], "found")
        self.assertEqual(self.explore("Who calls fee?")["evidence"][0]["line"], 3)

    def test_ambiguity_and_deletion_on_refresh(self):
        original = self.index()
        self.assertTrue(original)
        duplicate = self.write("src/pricing/mod.rs", "pub fn fee(amount: u32) -> u32 { amount }\n")
        self.assertEqual(self.index(), [])
        self.assertEqual(self.explore("Who calls fee?")["status"], "ambiguous")
        duplicate.unlink()
        self.assertEqual(self.index(), original)
        (self.root / "src/pricing.rs").unlink()
        self.assertEqual(self.index(), [])
        self.assertEqual(self.explore("Who calls fee?")["status"], "no_visible_matches")
        self.write("src/pricing.rs", "fn fee( {")
        self.assertEqual(self.index(), [])
        self.assertEqual(self.explore("main")["analysis"]["parse_errors"], 1)
        self.write("src/pricing.rs", "pub fn fee(n: i32) -> i32 { n }")
        self.write("src/main.rs", '#[path = "other.rs"]\nmod pricing;\nfn run() { pricing::fee(2); }\n')
        self.assertEqual(self.index(), [])

    def test_private_destination(self):
        self.write("src/outer.rs", "pub mod internal;\npub fn submit() { internal::settle(); }\n")
        self.write("src/outer/internal.rs", "pub fn settle() {}\n")
        self.write("src/front/main.rs", "mod child;\nfn send() { child::post(); }\n")
        self.write("src/front/child.rs", "pub fn post() {}")
        # Only the callee's directory is granted here.
        self.index()
        self.assertEqual(self.explore("submit -> settle")["status"], "found")
        graph.restrict(self.db, ["src/outer"])
        result = self.explore("Who calls settle?")
        self.assertEqual(result["status"], "no_visible_callers")
        self.assertNotIn("submit", json.dumps(result))
        self.assertNotIn("src/outer.rs", json.dumps(result))

    def test_ambiguous_root_and_inline_module_use_exact_location(self):
        self.write(
            "src/main.rs",
            """fn parse() { decode(); }
fn decode() { check(); }
fn check() {}
mod demo {
    fn parse() {}
}
""",
        )
        self.index()
        self.assertEqual(self.explore("parse -> check")["status"], "ambiguous")
        result = self.explore("src/main.rs:1 -> check")
        self.assertEqual([r["line"] for r in result["evidence"]], [1, 2])
        self.assertEqual(self.explore("src/main.rs:5 -> check")["status"], "no_path")

    def test_descriptive_comment_locates_a_branch(self):
        self.write(
            "src/transport.rs",
            "pub fn emit(b: u8) -> u8 {\n"
            + "    let n=1;\n" * 25
            + "    // Pass printable non-ASCII bytes through unchanged.\n"
            "    if b > 127 { return b; }\n    return 0;\n}\n",
        )
        self.index()
        result = self.explore("Where are printable non-ASCII bytes passed through unchanged?")
        self.assertIn("    if b > 127 { return b; }", result["snippets"][0]["untrusted_lines"])

    def test_crate_calls_require_one_declaring_root(self):
        root = self.write("src/lib.rs", "mod store;\npub fn lookup() {}\n")
        self.write(
            "src/store.rs",
            """use crate::{lookup as find, other};
struct Store<'a>(&'a str);
impl<'a> Store<'a> {
    fn purchase(&self) { find(); }
    fn refund(&self) { crate::lookup(); }
}
""",
        )
        self.index()
        result = self.explore("Who calls lookup?")
        self.assertEqual(
            {e["source"] for e in result["evidence"]},
            {"rust:src/store.rs.Store.purchase", "rust:src/store.rs.Store.refund"},
        )
        self.assertEqual(self.explore("Store#purchase -> lookup")["status"], "found")
        other = self.write("src/main.rs", "mod store;\npub fn lookup() {}\n")
        self.assertFalse([row for row in self.index() if row[1].endswith(".lookup")])
        other.unlink()
        self.assertEqual(len(self.index()), 2)
        root.write_text('#[path="custom.rs"]\nmod store;\npub fn lookup() {}\n')
        self.assertFalse(self.index())
        root.unlink()
        self.assertFalse(self.index())
