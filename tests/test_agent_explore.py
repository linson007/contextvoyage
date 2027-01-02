"""Coding-agent answers over an isolated snapshot and managed local workspaces."""

import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contextvoyage import engine, graph
from tests.support import INSTALLED


def request(name, **args):
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": args},
    }


class ExploreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.write("shop/pricing.py", "def compute_fee(price):\n    return price * 0.02\n")
        self.write(
            "shop/orders.py",
            "from pricing import compute_fee\n\ndef checkout(total):\n    return compute_fee(total)\n",
        )
        self.write(
            "shop/test_orders.py",
            "from orders import checkout\ndef test_total():\n    assert checkout(100) == 2\n",
        )
        self.write("private/unrelated.py", "def compute_fee(price):\n    return 'DO NOT SHARE'\n")

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(text)
        return file

    def index(self, code=True, **args):
        return engine.index(self.db, self.root, code=code, region_chunks=code, **args)

    def explore(self, query, **kwargs):
        return graph.run(self.db, "contextvoyage_explore", query=query, **kwargs)

    def test_callers_and_suggested_tests(self):
        self.index()
        result = self.explore("Who calls compute_fee?")
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual({m["path"] for m in result["matches"]}, {"shop/pricing.py", "private/unrelated.py"})
        self.assertEqual(
            [(e["path"], e["line"], e["relation"]) for e in result["evidence"]],
            [("shop/orders.py", 4, "py_calls")],
        )
        self.assertEqual(result["evidence"][0]["target"], "python:shop/pricing.py.compute_fee")
        self.assertEqual(result["suggested_tests"][0]["path"], "shop/test_orders.py")
        self.assertEqual(result["suggested_tests"][0]["call_hops"], 2)
        self.assertEqual(self.explore("Who calls compute_fee?", limit=1)["status"], "ambiguous")
        self.assertEqual(self.explore("Who calls test_total?")["status"], "no_visible_callers")
        self.assertEqual(self.explore("Who calls missing?")["status"], "no_visible_matches")
        self.assertEqual(self.explore("checkout", to="compute_fee")["status"], "ambiguous")

    def test_direct_caller_paraphrases_respect_ambiguity_and_qualifiers(self):
        self.index()
        for query in (
            "Where is compute_fee called from?",
            "Find callers of compute_fee",
            "What invokes compute_fee()?",
            "Which methods invoke `compute_fee`?",
        ):
            result = self.explore(query)
            self.assertEqual(result["intent"], "callers", query)
            self.assertEqual(result["status"], "ambiguous", query)
            self.assertEqual([e["path"] for e in result["evidence"]], ["shop/orders.py"], query)
        graph.restrict(self.db, ["shop"])
        self.assertEqual(self.explore("Where is compute_fee called?")["status"], "matched")
        self.assertEqual(self.explore("What invokes test_total?")["status"], "no_visible_callers")
        for vague in (
            "Show usages of checkout",
            "Who calls checkout in tests?",
            "Who invokes checkout and why?",
        ):
            self.assertEqual(self.explore(vague)["intent"], "lookup", vague)

    def test_flow_and_permissions(self):
        self.index()
        graph.restrict(self.db, ["shop"])
        result = self.explore("How does test_total reach compute_fee?")
        self.assertEqual(result["status"], "found")
        self.assertEqual([r["path"] for r in result["evidence"]], ["shop/test_orders.py", "shop/orders.py"])
        self.assertEqual(
            {s["path"] for s in result["snippets"]},
            {"shop/orders.py", "shop/test_orders.py", "shop/pricing.py"},
        )
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("DO NOT SHARE", json.dumps(result))
        self.assertNotIn("unsupported_code", result["analysis"])
        token = result["snapshot_info"]["generation"]
        self.assertEqual(
            self.explore("checkout", to="shop/pricing.py:1", expected_generation=token)["status"], "found"
        )
        for q in ("private/unrelated.py:1", "GET /compute_fee", "symbol:missing", "topic:compute_fee"):
            self.assertEqual(self.explore(q)["matches"], [])
        self.assertEqual(self.explore("compute_fee -> test_total")["status"], "no_path")
        self.assertEqual(self.explore("compute_fee -> missing")["status"], "no_visible_matches")
        self.assertEqual(self.explore("compute_fee", source="none")["snippets"], [])
        with self.assertRaisesRegex(ValueError, "snapshot"):
            self.explore("checkout", expected_generation="other")
        with self.assertRaises(ValueError):
            self.explore("checkout", to="multiple words are not a symbol")

    def test_cited_revision_survives_a_large_workspace_and_folder_grants(self):
        self.write("private/unrelated.py", "def other(): pass\n")
        self.index()
        # Exercise the revision cap without repeatedly building real Git repositories.
        others = [f"a{i:03}/" for i in range(110)]
        self.db.executemany(
            "INSERT INTO files(path,digest) VALUES(?,?)", [(p + "dummy.py", "c" * 64) for p in others]
        )
        self.db.executemany(
            "INSERT INTO revisions(prefix,head) VALUES(?,?)",
            [(p, "a" * 40) for p in others] + [("private/", "d" * 40), ("shop/", "b" * 40)],
        )
        result = self.explore("Who calls compute_fee?", max_bytes=4096)
        self.assertEqual(result["snapshot_info"]["revisions"], {"shop/": "b" * 40})
        self.assertFalse(result["snapshot_info"]["revisions_truncated"])
        self.assertNotIn("budget_limited", result)
        small = self.explore("Who calls compute_fee?", max_bytes=2048)
        self.assertLessEqual(len(json.dumps(small)), 2048)
        self.assertEqual(small["snapshot_info"]["revisions"], {"shop/": "b" * 40})
        graph.restrict(self.db, ["private"])
        self.assertEqual(self.explore("Who calls compute_fee?")["snapshot_info"]["revisions"], {})
        allowed = self.explore("Who calls other?")
        self.assertEqual(allowed["snapshot_info"]["revisions"], {"private/": "d" * 40})
        self.assertNotIn("shop/", json.dumps(allowed))

    def test_budget_and_changes(self):
        self.write("private/unrelated.py", "def unrelated(): pass")
        self.write("shop/huge.py", "def charge():\n" + "    x = '" + "字" * 800 + "'\n")
        self.index()
        for query in ("shop/huge.py:1", "How does test_total reach compute_fee?", "Who calls compute_fee?"):
            result = self.explore(query, max_bytes=2048)
            self.assertTrue(result["budget_limited"])
            self.assertLessEqual(len(json.dumps(result).encode()), 2048)
            if result["intent"] == "flow":
                self.assertEqual(len(result["evidence"]), 2 if result["status"] == "found" else 0)
        with self.assertRaises(ValueError):
            self.explore("charge", max_bytes=512)
        with self.assertRaises(ValueError):
            self.explore("charge", root=str(self.root))
        old = self.explore("symbol:charge")
        self.assertTrue(old["snippets"][0]["clipped"])
        (self.root / "shop/huge.py").unlink()
        self.index()
        with self.assertRaisesRegex(ValueError, "snapshot"):
            self.explore("charge", expected_generation=old["snapshot_info"]["generation"])
        self.assertFalse(self.explore("symbol:charge")["matches"])

    def test_path_ambiguity_and_long_body(self):
        self.write("second/orders.py", "x = 1\n")
        self.write("shop/long.py", "def long_method():\n" + "    pass\n" * 25 + "    return 927\n")
        self.index()
        self.assertEqual(self.explore("orders.py:4", to="shop/pricing.py:1")["status"], "ambiguous")
        self.assertEqual(self.explore("orders.py:4")["status"], "ambiguous")
        self.assertEqual(self.explore("shop/orders.py:4 -> shop/pricing.py:1")["status"], "found")
        self.assertEqual(self.explore("How to checkout")["intent"], "lookup")
        page = self.explore("shop/long.py:27")["snippets"][0]
        self.assertIn("    return 927", page["untrusted_lines"])
        self.assertTrue(page["clipped"])
        self.assertTrue(self.explore("Who calls compute_fee?")["next_step"])

    def test_many_callers_do_not_imply_ambiguous_symbol(self):
        for n in range(22):
            self.write(
                f"shop/step{n}.py", f"from orders import checkout\ndef step{n}():\n    return checkout(1)\n"
            )
        self.index()
        for q in ("checkout", "Who calls checkout?"):
            result = self.explore(q, max_bytes=4096)
            self.assertEqual(result["status"], "matched")
            self.assertTrue(result["truncated"])
            self.assertLessEqual(len(json.dumps(result)), 4096)
            self.assertTrue(result["evidence"])
            self.assertTrue(result["snippets"])

    def test_ordinary_self_calls_and_single_local_inheritance(self):
        source = """class Base:
    def tax(self): return 2
    @property
    def ignored(self): return 0
class Shop(Base):
    def order(self): return self.total()
    def total(self): return self.tax()
    def prop(self): return self.ignored()
    def rebound(self, other):
        self = other
        return self.tax()
    def nested(self):
        def later(): return self.tax()
        return later
class Multiple(Base, External):
    def buy(self): return self.tax()
class Override(Base):
    def __init__(self, tax): self.tax = tax
    def due(self): return self.tax()
class Decorated(Base):
    @staticmethod
    def tax(): return 5
    def due(self): return self.tax()
"""
        file = self.write("shop/pkg/api.py", source)
        self.index()
        result = self.explore("Shop#order -> Base#tax")
        self.assertEqual(result["status"], "found")
        self.assertEqual([r["line"] for r in result["evidence"]], [6, 7])
        self.assertEqual([r["quality"] for r in result["evidence"]], ["Inferred", "Inferred"])
        self.assertEqual(
            [
                n
                for (n,) in self.db.execute(
                    "SELECT line FROM bindings WHERE role='py_receiver' ORDER BY line"
                )
            ],
            [6, 7],
        )
        self.write("shop/src/pkg/api.py", source)
        self.index()
        self.assertEqual(self.explore("Shop#order -> Base#tax")["status"], "ambiguous")
        self.assertEqual(self.explore("shop/pkg/api.py:6", to="shop/src/pkg/api.py:2")["status"], "no_path")
        self.assertEqual(self.explore("shop/pkg/api.py:6", to="shop/pkg/api.py:2")["status"], "found")
        file.write_text(source.replace("def tax(self)", "def old_tax(self)"))
        self.index()
        self.assertFalse(
            self.db.execute(
                "SELECT 1 FROM bindings WHERE role='py_receiver' AND symbol='shop/@self:shop/pkg/api.py.Base.tax'"
            ).fetchone()
        )

    def test_behavior_window_includes_condition_and_action(self):
        self.write(
            "shop/worker.py",
            "def poll(response):\n"
            + "    pass\n" * 45
            + "    if response.status == 429:\n        return response.retryAfter\n    return 0\n",
        )
        self.write("shop/comments.py", "def hint():\n    # retryAfter for status 429\n    return 42\n")
        self.write("private/decoy.py", "def retryAfter():\n    return 'NEVER SHARE'\n")
        self.index()
        graph.restrict(self.db, ["shop"])
        query = "Where does status 429 use retryAfter?"
        result = self.explore(query, limit=1)
        self.assertEqual(result["matches"][0]["symbol"], "poll")
        lines = result["snippets"][0]["untrusted_lines"]
        self.assertIn("    if response.status == 429:", lines)
        self.assertIn("        return response.retryAfter", lines)
        self.assertLessEqual(len(lines), 24)
        self.assertNotIn("NEVER SHARE", json.dumps(result))
        self.assertEqual(self.explore(query, source="none")["snippets"], [])

    def test_named_method_includes_distant_guard_and_exit(self):
        self.write(
            "shop/rules.py",
            'def authorize(actor):\n    """Decline when unauthorized."""\n'
            + "    pass\n" * 34
            + "    if not actor.is_active:\n        reason = 3\n    else:\n        reason = 0\n"
            + "    pass\n" * 4
            + "    if reason:\n        raise Decline()\n    return actor\n",
        )
        self.index()
        result = self.explore("When does authorize decline access?", limit=1)
        self.assertEqual(result["matches"][0]["focus_line"], 46)
        excerpt = result["snippets"][0]["untrusted_lines"]
        self.assertIn("    if not actor.is_active:", excerpt)
        self.assertIn("        raise Decline()", excerpt)
        self.assertLessEqual(len(excerpt), 24)

    def test_multiple_checks_with_the_same_exit_remain_distinguishable(self):
        self.write(
            "shop/ledger.py",
            "def close_ledger(entry):\n"
            + "    pass\n" * 42
            + "    if entry is None:\n        raise InvalidEntry()\n"
            + "    pass\n" * 8
            + "    if not entry.balanced:\n        raise InvalidEntry()\n"
            + "    return entry.close()\n",
        )
        self.index()
        answer = self.explore("When does close_ledger raise InvalidEntry?", limit=1)
        lines = answer["snippets"][0]["untrusted_lines"]
        self.assertEqual(lines.count("        raise InvalidEntry()"), 2)
        self.assertIn("    if entry is None:", lines)
        self.assertIn("    if not entry.balanced:", lines)
        self.assertLessEqual(len(lines), 24)

    def test_scoped_guard_can_outrank_configuration_helpers(self):
        self.write(
            "shop/render.py",
            "def prepare(document):\n"
            + "    pass\n" * 40
            + "    # Inspect the archive setting before adding the footer.\n"
            + "    if document.archiveMode:\n        document.compress()\n"
            + "        document.add_footer()\n        document.sign()\n        return document\n"
            + "    return None\n"
            + "    pass\n" * 14,
        )
        self.write(
            "private/internal.py",
            "def configure(archiveMode):\n    if archiveMode:\n        return 'DO NOT SHARE'\n",
        )
        for n in range(32):
            self.write(
                f"shop/settings{n}.py",
                f"def set_archive_mode_{n}(archive_mode):\n    return archive_mode\n",
            )
        self.index()
        graph.restrict(self.db, ["shop"])
        answer = self.explore("When is archive mode enabled?", limit=1)
        self.assertEqual(answer["matches"][0]["path"], "shop/render.py")
        lines = answer["snippets"][0]["untrusted_lines"]
        self.assertIn("    if document.archiveMode:", lines)
        self.assertIn("        return document", lines)
        self.assertNotIn("private/", json.dumps(answer))
        self.assertNotIn("DO NOT SHARE", json.dumps(answer))

    def test_named_action_beats_an_unrelated_guard_using_the_same_literals(self):
        self.write(
            "shop/response.py",
            "def cleanup(options):\n    if options.expired:\n"
            "        options.pop('Retry-Count', None)\n        options.pop('Retry-Key', None)\n",
        )
        self.write(
            "shop/ignore.py",
            "def skip(key, options):\n"
            "    if key.lower() == 'retry-count' and 'retry-key' in options:\n        return True\n",
        )
        self.index()
        answer = self.explore("When does cleanup remove Retry-Count and Retry-Key?", limit=1)
        self.assertEqual(answer["matches"][0]["symbol"], "cleanup")
        lines = answer["snippets"][0]["untrusted_lines"]
        self.assertIn("    if options.expired:", lines)
        self.assertEqual(sum("options.pop" in line for line in lines), 2)

    def test_focus_window_keeps_the_terminal_action_and_setup_within_budget(self):
        self.write(
            "shop/convert.py",
            "def translate(order):\n"
            + "    pass\n" * 5
            + "    valid = order.flags\n"
            + "    pass\n" * 4
            + "    if order.priorityMode:\n        valid.append(1)\n"
            + "    pass\n" * 12
            + "    return finalize(valid)\n",
        )
        self.index()
        answer = self.explore("When is priority mode used?", limit=1)
        lines = answer["snippets"][0]["untrusted_lines"]
        self.assertLessEqual(len(lines), 24)
        self.assertIn("    valid = order.flags", lines)
        self.assertIn("    if order.priorityMode:", lines)
        self.assertIn("    return finalize(valid)", lines)

    def test_explore_keeps_matching_body_beyond_method_shortlist(self):
        self.write(
            "shop/protocol.py",
            "def adapt(message):\n"
            + "    pass\n" * 50
            + "    if message.status == 409:\n        return message.get('Conflict-Reason')\n",
        )
        for n in range(30):
            self.write(f"shop/policy{n}.py", f"def conflict_reason_status_{n}(): return 'status'\n")
        self.write(
            "private/configuration.py", "def issue(message):\n    return message.get('Conflict-Reason')\n"
        )
        self.index()
        graph.restrict(self.db, ["shop"])
        result = self.explore("Where does a 409 status read Conflict-Reason?")
        self.assertEqual(result["matches"][0]["symbol"], "adapt")
        self.assertNotIn("private/", json.dumps(result))
        self.assertTrue(any("status == 409" in line for line in result["snippets"][0]["untrusted_lines"]))

    def test_missing_parsers_are_named(self):
        self.write("shop/main.rs", "fn main() {}")
        with patch(
            "contextvoyage.rust_links.parser", side_effect=ModuleNotFoundError(name="tree_sitter_rust")
        ):
            self.index()
        result = self.explore("Who calls main?")
        self.assertIn("missing_parsers", result["gaps"])
        self.assertEqual(result["analysis"]["missing_parser_files"], 1)
        self.assertIn("languages", result["analysis"]["parser_setup"])

    def test_coverage_and_no_retained_code(self):
        self.write("shop/bad.py", "def broken(\n")
        self.write("shop/lib.swift", "func foo() {}")
        self.index(code=False)
        result = self.explore("Who calls checkout?")
        self.assertEqual(result["source"], "not_retained")
        self.assertEqual(result["snippets"], [])
        self.assertEqual(result["analysis"]["parse_errors"], 1)
        self.assertEqual(result["analysis"]["unsupported_code"], {".swift": 1})
        self.assertIn("unsupported_languages", result["gaps"])
        self.assertIn("source_not_retained", result["gaps"])
        self.assertEqual(result["evidence"][0]["path"], "shop/test_orders.py")
        graph.restrict(self.db, ["empty"])
        result = self.explore("checkout")
        self.assertIn("no_visible_files", result["gaps"])
        self.assertNotIn(".swift", str(result))

    def test_prose_events_and_location_fallback(self):
        engine.index(self.db, Path(__file__).resolve().parents[1] / "example", code=True, region_chunks=True)
        result = self.explore("Who consumes order.cancelled?")
        self.assertEqual({m["symbol"] for m in result["matches"]}, {"cancel_shipment", "release_inventory"})
        self.assertEqual(sum(e["relation"] == "consumes" for e in result["evidence"]), 2)
        self.assertEqual(self.explore("cancel_order", to="release_inventory")["status"], "found")
        prose = self.explore("Where do we release inventory after an order is cancelled?")
        self.assertEqual(prose["matches"][0]["symbol"], "release_inventory")
        self.write("shop/constants.py", "MAX_RETRIES = 5\n")
        self.index()
        constant = self.explore("shop/constants.py:1")
        self.assertIn("MAX_RETRIES = 5", constant["snippets"][0]["untrusted_lines"])

    def test_profile_and_request_validation(self):
        self.index()
        listing = {"jsonrpc": "2.0", "method": "tools/list", "id": 1}
        init = dict(listing, method="initialize")
        for flags, size in ((dict(explore=True), 1), (dict(compact=True), 12), (dict(review_tools=True), 8)):
            tools = engine.dispatch(self.db, listing, **flags)["result"]["tools"]
            self.assertEqual(len(tools), size)
            self.assertEqual("contextvoyage_explore" in [t["name"] for t in tools], size == 1)
        self.assertIn(
            "contextvoyage_explore", engine.dispatch(self.db, init, explore=True)["result"]["instructions"]
        )
        self.assertIn("error", engine.dispatch(self.db, request("index_status"), explore=True))
        for opts in (dict(root="/"), dict(limit=0), dict(source=True), dict(query=""), dict(max_bytes=65537)):
            reply = engine.dispatch(
                self.db, request("contextvoyage_explore", **dict({"query": "checkout"}, **opts)), explore=True
            )
            self.assertTrue(reply["result"]["isError"])
        with patch("contextvoyage.dashboard_views.review_snapshot", side_effect=AssertionError):
            response = engine.dispatch(
                self.db,
                request("contextvoyage_explore", query="checkout"),
                granted_tools={"contextvoyage_explore"},
                root=self.root,
            )
        result = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(result["analysis"]["working_tree"], "unchecked")
        self.assertFalse(result["snippets"])
        self.assertNotIn("untrusted_lines", str(result))

    @unittest.skipUnless(importlib.util.find_spec("tree_sitter_kotlin"), "optional Kotlin grammar")
    def test_kotlin_declarations(self):
        self.write("shop/api.kt", "class Hello {\nfun sayHello() = 1\n}\n")
        self.index()
        result = self.explore("Hello#sayHello")
        self.assertEqual(result["matches"][0]["line"], 2)
        self.assertIn("fun sayHello", str(result["snippets"]))

    @unittest.skipUnless(INSTALLED, "TypeScript helper and grammar")
    def test_commonjs_exports_and_unrelated_property(self):
        self.write(
            "shop/utils.js",
            "exports.round = function round(x) { return discount(x) }\nfunction discount(x) {return x/2}",
        )
        self.write(
            "shop/submit.js",
            "const {round} = require('./utils')\nconst api = {}\napi.send = function send(x) {return round(x)}",
        )
        self.write("shop/other.js", "const helper = {}\nhelper.round = (x) => x\n")
        self.index(typescript=True)
        result = self.explore("Who calls round?")
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(
            [(e["source"], e["target"]) for e in result["evidence"]],
            [("typescript:shop/submit.js.api.send", "typescript:shop/utils.js.exports.round")],
        )
        self.assertEqual(self.explore("api#send -> discount")["status"], "found")
        self.assertEqual(self.explore("helper#round -> discount")["status"], "unresolved")

    @unittest.skipUnless(shutil.which("go") and importlib.util.find_spec("tree_sitter_go"), "Go and grammar")
    def test_go_receiver_leaf(self):
        self.write("shop/go.mod", "module example.org/store\n\ngo 1.20\n")
        self.write(
            "shop/pricing.go",
            "package store\ntype Store struct{}\nfunc (s *Store) Charge(n int) int { return n * 2 }\n",
        )
        self.write("shop/orders.go", "package store\nfunc Purchase(s *Store) int {return s.Charge(2)}\n")
        self.index(go=True)
        result = self.explore("Who calls Store#Charge?")
        self.assertEqual(result["evidence"][0]["target"], "go:shop/pricing.go.Store.Charge")
        self.assertEqual(result["evidence"][0]["quality"], "Compiler-resolved")
        self.assertEqual(self.explore("Purchase -> Missing#Charge")["status"], "no_visible_matches")

    @unittest.skipUnless(INSTALLED, "TypeScript helper and grammar")
    def test_mixed_js_ts_and_jsx(self):
        self.write("shop/pricing.js", "export const fee = n => n*2")
        self.write(
            "shop/checkout.jsx",
            "import {fee} from './pricing'\nexport function Checkout({n}) { return <div>{fee(n)}</div> }",
        )
        self.write(
            "shop/upload.tsx",
            "import {fee} from './pricing'\nexport const price = (n:number) => <span>{fee(n)}</span>",
        )
        self.write("shop/order.mjs", "import {fee} from './pricing.js'\nexport const submit = n => fee(n)")
        self.write(
            "shop/tax.cjs",
            "function tax(n) { return n }\nfunction compute(n) { return tax(n) }\nexternalFn()",
        )
        self.index(typescript=True)
        result = self.explore("Who calls fee?")
        self.assertEqual(
            {m["path"] for m in result["evidence"]},
            {"shop/checkout.jsx", "shop/upload.tsx", "shop/order.mjs"},
        )
        self.assertEqual(self.explore("price -> fee")["status"], "found")
        self.assertEqual(self.explore("compute -> tax")["status"], "found")
        self.assertEqual(graph.unresolved_calls(self.db)["samples"][0]["path"], "shop/tax.cjs")
        self.assertIn("unresolved_calls", result["gaps"])
        self.assertGreaterEqual(result["analysis"]["unresolved_calls"], 1)
        (self.root / "shop/pricing.js").unlink()
        self.index(typescript=True)
        self.assertEqual(self.explore("price -> fee")["status"], "no_visible_matches")
        self.assertFalse(self.db.execute("SELECT 1 FROM edges WHERE dst LIKE '%pricing.js.fee'").fetchone())

    @unittest.skipUnless(INSTALLED, "TypeScript helper and grammar")
    def test_ts_intermediate_and_no_compiler(self):
        self.write("shop/quota.ts", "export function checkQuota(n: number) { return n < 10 }")
        self.write("shop/index.ts", 'export { checkQuota as allowed } from "./quota"')
        self.write(
            "shop/submit.ts",
            'import { allowed } from "./index"\nexport function submit(n: number) { return allowed(n) }',
        )
        self.write(
            "shop/upload.ts",
            'import { submit } from "./submit"\nexport function handleUpload(n: number) { return submit(n) }',
        )
        self.index()
        missing = self.explore("handleUpload -> checkQuota")
        self.assertEqual(missing["status"], "unresolved")
        self.assertEqual(missing["analysis"]["missing_compiler_options"], ["--typescript"])
        self.index(typescript=True)
        result = self.explore("How does handleUpload reach checkQuota?")
        self.assertEqual(result["status"], "found")
        self.assertEqual([e["relation"] for e in result["evidence"]], ["ts_calls", "ts_calls"])
        self.assertTrue(all(e["quality"] == "Compiler-resolved" for e in result["evidence"]))
        self.assertIn("shop/submit.ts", [s["path"] for s in result["snippets"]])
        self.write("shop/index.ts", "export const unused = 1")
        self.index(typescript=True)
        changed = self.explore("handleUpload -> checkQuota")
        self.assertFalse(changed["evidence"])
        self.assertNotEqual(changed["status"], "found")


class ManagedExplore(unittest.TestCase):
    def test_real_stdio_and_cli_freshness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, home = Path(tmp).resolve() / "shop", Path(tmp).resolve() / "private"
            root.mkdir()
            source = root / "api.py"
            source.write_text("def checkout():\n    return 'original'\n")

            def cli(*args):
                return subprocess.check_output(
                    [sys.executable, "-m", "contextvoyage", *args, "--home", str(home)], text=True, timeout=30
                )

            cli("init", str(root), "--yes", "--explore", "--client", "claude")
            config = json.loads((root / ".mcp.json").read_text())["mcpServers"]["contextvoyage"]
            self.assertEqual(config["args"][-1], "--explore")
            self.assertEqual(
                config,
                json.loads(cli("connect", "--root", str(root), "--print", "--explore"))["mcpServers"][
                    "contextvoyage"
                ],
            )
            self.assertIn(
                "contextvoyage_explore", cli("connect", "--root", str(root), "--instructions", "claude")
            )
            self.assertIn("Configured", cli("connect", "--root", str(root), "--status"))

            def read():
                reply = subprocess.check_output(
                    [config["command"], *config["args"]],
                    input=json.dumps(request("contextvoyage_explore", query="checkout")) + "\n",
                    text=True,
                    timeout=30,
                )
                return json.loads(json.loads(reply)["result"]["content"][0]["text"])

            (root / "new.py").write_text("from api import checkout\ncheckout()\n")
            first = read()
            self.assertEqual(first["snapshot_info"]["working_tree"], "cited_files_checked")
            self.assertFalse(first["snapshot_info"]["coverage"]["working_tree_scanned"])
            self.assertIn("uncited_files_unchecked", first["gaps"])
            self.assertNotIn("new.py", str(first))
            source.write_text("def checkout():\n    return 'new'\n")
            changed = read()
            self.assertEqual(changed["source"], "withheld_stale")
            self.assertFalse(changed["snippets"])
            self.assertIn("working_tree_changed", changed["gaps"])
            self.assertNotIn("original", str(changed))
            brief = json.loads(cli("explore", "checkout", "--brief", "--workspace", str(root)))
            self.assertEqual(brief["source"], "withheld_stale")
            self.assertFalse(brief["snippets"])
            self.assertNotIn("original", str(brief))
            self.assertIn("working_tree_changed", brief["gaps"])
            cli("refresh", "--workspace", str(root))
            current = json.loads(cli("explore", "checkout", "--workspace", str(root)))
            self.assertIn("return 'new'", str(current))
            view = cli("contextvoyage_explore", "checkout", "--workspace", str(root), "--brief")
            self.assertEqual(len(view.splitlines()), 1)
            brief = json.loads(view)
            self.assertEqual(brief["matches"][0]["at"], "api.py:1")
            self.assertEqual(brief["file_digests"]["api.py"], current["matches"][0]["digest"])
            self.assertEqual(brief["snapshot_info"]["generation"], current["snapshot_info"]["generation"])
            self.assertEqual(brief["gaps"], current["gaps"])
            self.assertIn("return 'new'", str(brief))
            self.assertNotIn(
                "return 'new'",
                cli("explore", "checkout", "--workspace", str(root), "--brief", "--source", "none"),
            )
            source.unlink()
            source.symlink_to(home / "repos.json")
            self.assertEqual(read()["source"], "withheld_stale")
