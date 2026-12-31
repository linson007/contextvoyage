"""Agent method retrieval across visible source, graph and optional embeddings."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import benchmark_context
from contextvoyage import engine, graph, semantic
from tests.support import AVAILABLE
from tests.test_java import INSTALLED as JAVAC
from tests.test_service_links import installed


class MethodContext(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.write(
            "shop/billing.py",
            """def charge():
    requests.post("https://ledger.example/charge")
def retry_payment():
    charge()
def checkout():
    retry_payment()
""",
        )

    def write(self, path, body):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body)

    def locate(self, query, **kwargs):
        return graph.run(self.db, "locate_code", query=query, kind="context", **kwargs)

    def test_method_neighbors_and_strict_replay(self):
        engine.index(self.db, self.root, code=True, region_chunks=True)
        query = "Where are payments retried?"
        hit = self.locate(query)["matches"][0]
        self.assertEqual((hit["symbol"], hit["line"], hit["end"]), ("retry_payment", 3, 4))
        self.assertEqual({e["line"] for e in hit["evidence"]}, {4, 6})
        self.assertTrue(all(e["digest"] == hit["digest"] for e in hit["evidence"]))
        self.assertIn("retry", hit["matched_terms"])
        case = {"query": query, "task": "coding", "gold_function_sites": ["shop/billing.py::retry_payment@3"]}
        with self.db:
            replay = list(benchmark_context.retrieve(self.db, [case], ["context"]))
            self.assertEqual(benchmark_context.evaluate(replay, 1)[0]["function_sites@1"]["hits"], 1)

    def test_compact_mcp_readback(self):
        engine.index(self.db, self.root, code=True, region_chunks=True)

        def call(tool, **arguments):
            request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments},
            }
            response = engine.dispatch(self.db, request, compact=True)["result"]
            self.assertFalse(response.get("isError"))
            return response["content"][0]["text"]

        raw = call("locate_code", query="Where are payments retried?", kind="context", max_bytes=2048)
        self.assertLessEqual(len(raw.encode()), 2048)
        hit = json.loads(raw)["matches"][0]
        self.assertEqual(hit["symbol"], "retry_payment")
        (self.root / "shop/billing.py").write_text("unindexed change")
        page = call("file_at", path=hit["path"], line=hit["line"], revision_id=hit["digest"], count=2)
        self.assertEqual(json.loads(page)["untrusted_lines"], ["def retry_payment():", "    charge()"])

    def test_operation_and_same_file_mentions(self):
        self.write(
            "shop/api.py",
            """@app.get("/orders")
def get_order():
    return "order"

@app.post("/orders")
def submit(order):
    return save_order(order)

@app.put("/orders/{id}")
def replace_order(order):
    return save_order(order)

def save_order(order):
    return order

@app.post("/orders/{id}/refunds")
def refund_order(order):
    return order
""",
        )
        engine.index(self.db, self.root, code=True, region_chunks=True)
        hits = self.locate("Where do we handle creating and updating orders?", limit=10)["matches"]
        self.assertEqual({h["symbol"] for h in hits[:2]}, {"submit", "replace_order"})
        self.assertEqual({h["symbol"] for h in hits if h.get("route_hint")}, {"submit", "replace_order"})
        helper = next(h for h in hits if h["symbol"] == "save_order")
        self.assertIn(helper["mention_line"], (7, 11))
        self.assertFalse(any("route_hint" in h for h in self.locate("GET /orders")["matches"]))
        self.assertFalse(
            any(
                "route_hint" in h
                for h in self.locate("Where do we validate order reads on fetch?")["matches"]
            )
        )
        checks = self.locate("Reject invalid orders")["matches"]
        self.assertTrue(any(h.get("route_hint") == "validation" for h in checks))
        graph.restrict(self.db, ["shop/billing.py"])
        self.assertFalse(
            any("route_hint" in h or "mention_line" in h for h in self.locate("create orders")["matches"])
        )

    def test_ambiguous_and_qualified_mentions(self):
        self.write(
            "shop/api.py",
            """@app.post("/orders")
def submit(order):
    save_order(order)
    return remote.send_order(order)

def save_order(order):
    return order
def save_order(order, user):
    return user
def send_order(order):
    return order
""",
        )
        engine.index(self.db, self.root, code=True, region_chunks=True)
        hits = self.locate("Where do we create orders?", limit=10)["matches"]
        self.assertEqual(hits[0]["route_hint"], "operation")
        self.assertTrue({"save_order", "send_order"}.issubset({h["symbol"] for h in hits}))
        self.assertFalse(any("mention_line" in h for h in hits))

    def test_budget_and_exact_misses(self):
        self.write(
            "shop/large.py",
            "def pay():\n"
            + "".join(
                f'    requests.get("https://example.com/payment/authorize/transaction/approval/retry/reference/{i}")\n'
                for i in range(40)
            ),
        )
        engine.index(self.db, self.root, code=True)
        for query in ("GET /retry_payment", "Missing#retry_payment", "topic:retry_payment"):
            self.assertEqual(self.locate(query)["matches"], [])
        result = self.locate("symbol:pay", max_bytes=2048)
        self.assertTrue(result["truncated"])
        self.assertTrue(result["budget_limited"])
        self.assertLessEqual(len(json.dumps(result)), 2048)
        self.assertEqual(result["matches"][0]["symbol"], "pay")
        with self.assertRaises(ValueError):
            self.locate("pay", max_bytes=100)
        with self.assertRaises(ValueError):
            graph.run(self.db, "locate_code", query="pay", max_bytes=2048)
        with self.assertRaises(ValueError):
            self.locate("pay", mode="combined")

    def test_scoped_graph_history_and_fallback(self):
        self.write("other/hidden.py", "def retry_payment(): pass")
        engine.index(self.db, self.root, code=True, region_chunks=True)
        with self.db:
            self.db.execute(
                "INSERT INTO edges VALUES('other/hidden.py','hidden','calls','python:shop/billing.py.retry_payment',1)"
            )
            self.db.execute(
                "INSERT INTO history VALUES('shop/billing.py','abc',42,'fix retry payment sensitive')"
            )
            self.db.execute("UPDATE chunks SET vector=x'00000000'")
        graph.restrict(self.db, ["shop"])
        with patch.object(semantic, "encode", side_effect=semantic.Unavailable("offline")):
            result = self.locate("retry payment")
        self.assertEqual(result["fallback"], "semantic_unavailable")
        self.assertTrue(result["matches"][0]["history_match"])
        self.assertNotIn("sensitive", json.dumps(result))
        self.assertNotIn("hidden", json.dumps(result))
        with (
            patch.object(semantic, "encode", side_effect=ValueError("checksum")),
            self.assertRaisesRegex(ValueError, "checksum"),
        ):
            self.locate("retry payment")

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_java"), "Java")
    def test_spring_validation_is_a_write_hint(self):
        self.write(
            "shop/InvoiceResource.java",
            """@RestController
class InvoiceResource {
    @GetMapping("/invoices")
    String getInvoiceStatus() { return "ok"; }
    @PostMapping("/invoices")
    void store(Invoice invoice) { validateInvoice(invoice); }
    @PutMapping("/invoices/{id}")
    void change(Invoice invoice) { validateInvoice(invoice); }
    void validateInvoice(Invoice invoice) {}
}
""",
        )
        engine.index(self.db, self.root, code=True, region_chunks=True)
        hits = self.locate("Reject invoices with invalid status")["matches"]
        self.assertEqual(
            {h["symbol"] for h in hits if h.get("route_hint") == "validation"}, {"store", "change"}
        )
        self.assertEqual(self.locate("Where are invoices updated?")["matches"][0]["symbol"], "change")
        self.assertEqual(self.locate("GET /invoices")["matches"][0]["symbol"], "getInvoiceStatus")

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_java"), "Java")
    def test_java_context_headers_and_continuation(self):
        source = (
            """class Settlement {
  // Recover a declined purchase
  @Deprecated
  void retryAuthorization() {
"""
            + "    System.out.println(1);\n" * 18
            + """    restTemplate.getForObject("https://ledger.example/pay", String.class);
  }
  void cancel() {}
}
"""
        )
        self.write("shop/Settlement.java", source)
        engine.index(self.db, self.root, code=True, region_chunks=True)
        hit = self.locate("Where do we retry authorization?")["matches"][0]
        self.assertEqual(hit["symbol"], "retryAuthorization")
        self.assertEqual(hit["evidence"][0]["line"], 23)
        headers = [
            h
            for (h,) in self.db.execute(
                "SELECT header FROM code_search WHERE header LIKE '%retryAuthorization%'"
            )
        ]
        self.assertEqual(len(headers), 2)
        for term in ("Settlement", "retry authorization", "declined purchase", "@Deprecated"):
            self.assertTrue(all(term in h for h in headers))
        lines = graph.run(self.db, "file_at", path=hit["path"], revision_id=hit["digest"], count=25)
        self.assertEqual(lines["untrusted_lines"], source.split("\n")[:25])

    @unittest.skipUnless(JAVAC, "JDK and Java grammar")
    def test_compiler_caller_for_leaf_method(self):
        self.write(
            "shop/Payment.java",
            """class Payment {
  void submit() { authorize(); }
  void authorize() {}
  void refund(int n) {}
  void refund(String n) {}
  void cancel() { refund(1); }
}
""",
        )
        engine.index(self.db, self.root, code=True, java=True)
        leaf = self.locate("Payment#authorize")["matches"][0]
        self.assertEqual([(e["relation"], e["line"]) for e in leaf["evidence"]], [("java_calls", 2)])
        for hit in self.locate("Payment#refund")["matches"]:
            self.assertFalse(hit.get("evidence"))

    @unittest.skipUnless(AVAILABLE, "Local embeddings")
    def test_model_and_scoped_reranking(self):
        engine.index(self.db, self.root, code=True, region_chunks=True, embeddings=True)
        graph.restrict(self.db, ["shop"])
        result = self.locate("Where do we retry payment?")
        self.assertIn("scoped_rerank", result["retrieval_strategy"])
        self.assertEqual(result["matches"][0]["symbol"], "retry_payment")
