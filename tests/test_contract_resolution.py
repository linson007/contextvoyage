"""Refresh, visibility, ambiguity and payload shape regression cases."""

import ast
import json
import unittest

from contextvoyage import engine, event_contracts, graph, pr_report, review
from tests.test_enterprise_validation import Workspace
from tests.test_service_links import installed

HELPER = """namespace Tool;
public static class Format { public static string Render<T>(T item){return "";} }
"""
SEND = """using Tool;
namespace Client;
public class Reporter {
  void Report(){ Format.Render<int>(42); }
}
"""
OUTBOX = """namespace Events;
interface IOrderingIntegrationEventService { }
class Store(IIntegrationEventLogService log) : IOrderingIntegrationEventService {
  public async Task AddAndSaveEventAsync(IntegrationEvent evt) {
    await log.SaveEventAsync(evt, ctx.GetCurrentTransaction());
  }
}
"""
ENQUEUE = """using Events;
class Handler(IOrderingIntegrationEventService store) {
  async Task Run(){
    var evt=new ShippedIntegrationEvent();
    await store.AddAndSaveEventAsync(evt);
  }
}
"""
PAYMENT = """class Payment(IEventBus bus) {
  async Task Pay(){
    IntegrationEvent evt;
    if (ok) {evt=new PaidIntegrationEvent();}
    else {evt=new FailedIntegrationEvent();}
    await bus.PublishAsync(evt);
  }
}"""
COMMAND = '''class Orders {
    async Task Save(NpgsqlConnection connection) {
        var command=connection.CreateCommand();
        command.CommandText = """
            INSERT INTO purchases SELECT * FROM source_rows
            """;
        await command.ExecuteNonQueryAsync();
    }
}'''


@unittest.skipUnless(installed("tree_sitter", "tree_sitter_c_sharp"), "C# parser required")
class Dotnet(Workspace):
    def rows(self, db, role):
        return db.execute("SELECT src,dst,path,line FROM edges WHERE rel=? ORDER BY dst", (role,)).fetchall()

    def test_explore_same_class_and_split_class_refresh(self):
        path = "shop/calc/Basket.cs"
        self.write(
            path,
            """namespace Store;
partial class Basket {
    int Total(int items) => this.Adjust(items);
    int Adjust(int items) { return ApplyDiscount(items); }
    static int ApplyDiscount(int count, int percent = 5) => count * (100 - percent);
}
class Other {
    int ApplyDiscount(int amount) => 0;
}
""",
        )
        db = self.index()

        def ask(question):
            return graph.run(db, "contextvoyage_explore", query=question)

        dest = "Basket#ApplyDiscount"
        route = ask("How does Total reach " + dest + "?")
        self.assertEqual(route["status"], "found")
        self.assertEqual(
            [(e["line"], e["relation"], e["provenance"]) for e in route["evidence"]],
            [(3, "cs_calls", "inferred"), (4, "cs_calls", "inferred")],
        )
        self.assertEqual(ask("Who calls ApplyDiscount?")["status"], "ambiguous")
        self.assertEqual(ask("Who calls Other#ApplyDiscount?")["status"], "no_visible_callers")
        self.assertEqual(ask("Who calls " + dest + "?")["evidence"][0]["line"], 4)
        peer = self.write("shop/parts/Peer.cs", "namespace Store; partial class Basket { }")
        engine.index(db, self.root, code=True)
        self.assertEqual(self.rows(db, "cs_calls"), [])
        peer.unlink()
        engine.index(db, self.root, code=True)
        self.assertEqual(self.rows(db, "cs_calls"), self.rows(self.index(), "cs_calls"))
        self.assertEqual(ask("How does Total reach " + dest + "?")["status"], "found")

    def test_ordinary_calls_exclude_shadowing_ambiguous_shapes_and_other_receivers(self):
        self.write(
            "shop/lib/Format.cs",
            """class Labels {
    int Label(int count) => count;
    int Run(System.Func<int, int> Label) => Label(1);
    int Escape(System.Func<int, int> @Label) => Label(1);
    int Local() { int Label(int arg) => 1; return Label(2); }
    int Ref(Labels other) => other.Label(3);
    int Shadow() { System.Func<int,int> Label = x => 3; return Label(1); }
    System.Func<int> Later() => () => Label(4);
    int Pick(int n) => n;
    int Pick(string n) => 3;
    int Choose() => Pick(4);
    public virtual int Score() => 1;
    int Dynamic() => Score();
    int Missing() => Label();
    int Extra() => Label(1,2);
    static int Static() => Label(1);
    int Direct(System.Func<int, int> Label) => this.Label(6);
}
""",
        )
        db = self.index()
        [(src, dst, _, line)] = self.rows(db, "cs_calls")
        self.assertEqual((src.split(".")[-1], dst.split(".")[-1], line), ("Direct", "Label", 17))
        self.assertEqual(graph.run(db, "contextvoyage_explore", query="Who calls Pick?")["status"], "ambiguous")

    def test_overloaded_callers_do_not_join_different_bodies(self):
        self.write(
            "shop/Fees.cs",
            """namespace Store;
public static class Fees {
    public static int Cost(int count) => Charge(count);
    public static int Cost(int count, int factor) => count * factor;
    static int Charge(int count) => count + 1;
}
""",
        )
        self.write(
            "shop/Cart.cs",
            """namespace Store;
class Cart {
    int Checkout() => Fees.Cost(10);
    int Estimate() => Fees.Cost(10, 4);
}
""",
        )
        db = self.index()

        def ask(q):
            return graph.run(db, "contextvoyage_explore", query=q)

        [(site)] = ask("Who calls Charge?")["evidence"]
        self.assertEqual((site["path"], site["line"]), ("shop/Fees.cs", 3))
        self.assertEqual(ask("Cost -> Charge")["status"], "ambiguous")
        self.assertEqual(ask("Fees.cs:3 -> Charge")["status"], "found")
        self.assertEqual(ask("Fees.cs:4 -> Charge")["status"], "no_path")
        self.assertEqual(ask("Checkout -> Charge")["status"], "found")
        self.assertEqual(ask("Estimate -> Charge")["status"], "no_path")

    def test_local_csharp_does_not_admit_cross_folder_call(self):
        self.write("shop/private/Format.cs", HELPER)
        self.write(
            "shop/local/Reporter.cs",
            SEND.replace("void Report()", "void Send() => Report();\n  void Report()"),
        )
        db = self.index()
        self.assertEqual(len(self.rows(db, "cs_calls")), 2)
        self.assertEqual(
            graph.run(db, "contextvoyage_explore", query="How does Send reach Render?")["status"], "found"
        )
        graph.restrict(db, ["shop/local"])
        [(src, dst, path, _)] = self.rows(db, "cs_calls")
        self.assertTrue(src.endswith(".Send") and dst.endswith(".Report"))
        self.assertEqual(path, "shop/local/Reporter.cs")
        self.assertEqual(
            graph.run(db, "contextvoyage_explore", query="How does Send reach Report?")["status"], "found"
        )
        hidden = graph.run(db, "contextvoyage_explore", query="Who calls Render?")
        self.assertNotIn("private", json.dumps(hidden))
        self.assertEqual(hidden["status"], "no_visible_matches")

    def test_calls_require_unique_name_and_shape(self):
        helper = self.write("shop/lib/Format.cs", HELPER)
        caller = self.write("shop/app/Reporter.cs", SEND)
        self.write("another/Format.cs", HELPER)
        db = self.index()
        [(src, dst, _, n)] = self.rows(db, "cs_calls")
        self.assertEqual(
            (src, dst, n),
            (
                "csharp:shop/app/Reporter.cs.Client.Reporter.Report",
                "csharp:shop/lib/Format.cs.Tool.Format.Render",
                4,
            ),
        )
        for other in (
            SEND.replace("Report()", "Report(Other Format)"),
            SEND.replace("using Tool;", "using Format = Other;"),
            SEND.replace("Format.Render", "var Format = other; Format.Render"),
            SEND.replace("Render<int>(42)", "Render<int>(42,42)"),
        ):
            caller.write_text(other)
            engine.index(db, self.root, code=True)
            self.assertEqual(self.rows(db, "cs_calls"), [])
        caller.write_text(SEND)
        helper.write_text(
            HELPER.replace(
                "public static string", "public static int Render<T>(int x){return x;} public static string"
            )
        )
        engine.index(db, self.root, code=True)
        self.assertEqual(self.rows(db, "cs_calls"), [])
        helper.write_text(HELPER)
        engine.index(db, self.root, code=True)
        self.assertEqual(self.rows(db, "cs_calls"), self.rows(self.index(), "cs_calls"))
        graph.restrict(db, ["shop/app"])
        self.assertFalse(self.rows(db, "cs_calls"))

    def test_optional_parameters_in_constructors_with_scoped_imports(self):
        helper = self.write("shop/lib/Format.cs", HELPER.replace("T item", "T item,int count=1"))
        using = self.write("shop/app/Imports.cs", "global using Tool;")
        caller = SEND.replace("using Tool;", "").replace("void Report()", "public Reporter()")
        self.write("shop/app/src/Reporter.cs", caller)
        self.write("shop/sibling/Reporter.cs", caller)
        db = self.index()
        [(src, _, path, _)] = self.rows(db, "cs_calls")
        self.assertEqual(path, "shop/app/src/Reporter.cs")
        self.assertTrue(src.endswith(".Reporter.Reporter"))
        helper.write_text(
            helper.read_text().replace(
                "public static string", "public static int Render<T>(int x){return 1;} public static string"
            )
        )
        engine.index(db, self.root, code=True)
        self.assertFalse(self.rows(db, "cs_calls"))
        helper.write_text(HELPER)
        using.write_text("global using Other;")
        engine.index(db, self.root, code=True)
        self.assertFalse(self.rows(db, "cs_calls"))

    def test_generic_caller_and_nested_using_require_unique_visible_type(self):
        self.write("shop/lib/Format.cs", HELPER.replace("namespace Tool;", "namespace Client.Tool;"))
        src = SEND.replace("using Tool;\nnamespace Client;", "namespace Client;\nusing Tool;").replace(
            "Reporter {", "Reporter<T> {"
        )
        caller = self.write("shop/app/Reporter.cs", src)
        db = self.index()
        [(owner, target, _, _)] = self.rows(db, "cs_calls")
        self.assertTrue(owner.endswith(".Client.Reporter<T>.Report"))
        self.assertTrue(target.endswith(".Client.Tool.Format.Render"))
        for example in (
            src.replace("Reporter<T>", "Reporter<Format>"),
            src.replace("namespace Client;\nusing Tool;", "using Tool;\nnamespace Client;"),
            src.replace("using Tool;", "using Other;"),
            src.replace("using Tool;", "using Tool; using Format = Client.Other;"),
        ):
            caller.write_text(example)
            engine.index(db, self.root, code=True)
            self.assertFalse(self.rows(db, "cs_calls"))
        caller.write_text(src.replace("namespace Client;", "namespace Client {") + "}")
        engine.index(db, self.root, code=True)
        self.assertEqual(len(self.rows(db, "cs_calls")), 1)
        self.write("shop/other/Format.cs", HELPER)
        engine.index(db, self.root, code=True)
        self.assertFalse(self.rows(db, "cs_calls"))

    def test_generic_receivers_do_not_create_bare_static_or_di_targets(self):
        self.write("shop/lib/Format.cs", HELPER.replace("class Format", "class Format<TValue>"))
        self.write("shop/app/Reporter.cs", SEND)
        self.write("shop/lib/Save.cs", OUTBOX.replace("class Store(", "class Store<T>("))
        self.write("shop/app/Handler.cs", ENQUEUE)
        db = self.index()
        self.assertFalse(self.rows(db, "cs_calls"))
        self.assertFalse(self.rows(db, "queues_event"))
        self.assertFalse(self.rows(db, "injects"))

    def test_transaction_proof_is_revoked_with_sink(self):
        sink = self.write("shop/lib/Save.cs", OUTBOX)
        self.write("shop/app/Handler.cs", ENQUEUE)
        db = self.index()
        [(owner, target, _, _)] = self.rows(db, "queues_event")
        self.assertEqual(target, "topic:dotnet:shop:ShippedIntegrationEvent")
        [item] = graph.run(db, "expand_node", node=owner, direction="forward")["evidence"]
        self.assertEqual(item["outbox_save"]["path"], "shop/lib/Save.cs")
        self.assertEqual(item["outbox_save"]["line"], 5)
        self.assertFalse(self.rows(db, "publishes"))
        restricted = self.index()
        graph.restrict(restricted, ["shop/app"])
        self.assertEqual(self.rows(restricted, "queues_event"), [])
        sink.write_text(OUTBOX.replace("ctx.GetCurrentTransaction()", "null"))
        engine.index(db, self.root, code=True)
        self.assertFalse(self.rows(db, "queues_event"))
        self.assertFalse(db.execute("SELECT 1 FROM bindings WHERE role='di_outbox'").fetchall())

    def test_second_outbox_implementation_with_no_save_blocks_evidence(self):
        self.write("shop/lib/Save.cs", OUTBOX)
        self.write("shop/app/Handler.cs", ENQUEUE)
        db = self.index()
        self.assertEqual(len(self.rows(db, "queues_event")), 1)
        other = self.write(
            "shop/app/Other.cs",
            "using Events; class Other : IOrderingIntegrationEventService { public Task AddAndSaveEventAsync(IntegrationEvent e) => Task.CompletedTask; }",
        )
        engine.index(db, self.root, code=True)
        self.assertFalse(self.rows(db, "queues_event"))
        other.unlink()
        engine.index(db, self.root, code=True)
        self.assertEqual(len(self.rows(db, "queues_event")), 1)

    def test_conditional_publications_remain_unresolved(self):
        path = self.write("shop/Pay.cs", PAYMENT)
        db = self.index()
        self.assertEqual(
            [row[1] for row in self.rows(db, "may_publish")],
            ["topic:dotnet:shop:FailedIntegrationEvent", "topic:dotnet:shop:PaidIntegrationEvent"],
        )
        self.assertTrue(self.rows(db, "publishes")[0][1].startswith("unresolved:"))
        for value in (
            PAYMENT.replace("new PaidIntegrationEvent()", "other"),
            PAYMENT.replace("await bus", "evt = other; await bus"),
            PAYMENT.replace("else {evt=new FailedIntegrationEvent();}", ""),
        ):
            path.write_text(value)
            engine.index(db, self.root, code=True)
            self.assertEqual(self.rows(db, "may_publish"), [])

    def test_executed_sql_and_mutation_guards(self):
        command = self.write("shop/Save.cs", COMMAND)
        self.write(
            "shop/contextvoyage.services.json", json.dumps({"defaults": {"database": "orders"}, "services": []})
        )
        db = self.index()
        for rel, table in (("reads_table", "source_rows"), ("writes_table", "purchases")):
            [(_, dst, _, line)] = self.rows(db, rel)
            self.assertEqual((dst, line), ("table:orders/" + table, 5))
        for changed in (
            COMMAND.replace("ExecuteNonQueryAsync", "Prepare"),
            COMMAND.replace('= """', '= $"""'),
            COMMAND.replace("await command", "command.CommandText = query; await command"),
            COMMAND.replace("NpgsqlConnection", "Fake"),
        ):
            command.write_text(changed)
            engine.index(db, self.root, code=True)
            for role in ("reads_table", "writes_table"):
                self.assertFalse(self.rows(db, role))


class Payloads(Workspace):
    def test_mixed_unknown_and_empty_arrays(self):
        def parse(value):
            return event_contracts.structure(ast.parse('{"items":' + value + "}", mode="eval").body)

        before = parse('[{"sku":1},{"sku":2}]')
        self.assertEqual(before["items[].sku"], "number")
        for other in ("[]", "[x]", '[{"sku":1},{"other":2}]', '[{"other":x}]', '[{"other":"x"},{"other":2}]'):
            self.assertEqual(event_contracts.changes(before, parse(other)), ([], [], []))
        self.assertEqual(
            event_contracts.changes(before, parse('[{"ref":2}]'))[:2], (["items[].sku"], ["items[].ref"])
        )

    def test_payload_review_cites_array_readers(self):
        self.write("sub/on.py", '@broker.subscriber("goods")\ndef on(msg):\n return msg["items"][0]["sku"]\n')
        publisher = self.write(
            "pub/send.py", 'broker.publish({"items":[{"sku":1,"amount":2}]},topic="goods")'
        )
        base = self.index()
        publisher.write_text('broker.publish({"items":[{"amount":"sensitive"}]},topic="goods")')
        report = pr_report.build(base, self.index(), base)
        [change] = report["candidates"]
        self.assertEqual(change["removed_paths"], ["items[].sku"])
        self.assertEqual(
            change["changed_types"], [dict(path="items[].amount", before="number", after="string")]
        )
        self.assertEqual([(r["key"], r["line"]) for r in change["consumer_reads"]], [("items[].sku", 3)])
        self.assertNotIn("sensitive", str(report))
        self.assertEqual(change["compatibility"], "unverified")

    @unittest.skipUnless(
        installed("tree_sitter", "tree_sitter_java", "tree_sitter_typescript"), "requires Java/TS"
    )
    def test_cross_language_array_shapes_and_reads(self):
        self.write(
            "java/On.java",
            """class On {
          @KafkaListener(topics="goods")
          void receive(Map<String,Object> event) { use(event.get("items").get(0).get("sku")); use(event.get("items").get("[]").get("sku")); }
        }""",
        )
        self.write(
            "js/on.ts",
            'class On { @EventPattern("goods") receive(event: Data){use(event.items[0].sku); use(event.items["[]"].sku);} }',
        )
        for name, source in [
            (
                "E.java",
                'class E {void emit(){kafkaTemplate.send("goods",Map.of("items", List.of(Map.of("sku",2))));}}',
            ),
            (
                "send.ts",
                'producer.send({topic:"goods",messages:[{value:JSON.stringify({items:[{sku:2}]})}]})',
            ),
        ]:
            path = self.write("pub/" + name, source)
            base = self.index()
            path.write_text(source.replace("sku", "ref"))
            [item] = pr_report.build(base, self.index(), base)["candidates"]
            self.assertEqual(item["removed_paths"], ["items[].sku"])
            self.assertEqual(len(item["consumer_reads"]), 2)
            self.assertEqual({r["path"] for r in item["consumer_reads"]}, {"java/On.java", "js/on.ts"})
            path.unlink()

    def test_numeric_avro_reader_directions_never_clear_external_gate(self):
        def schema(kind):
            return json.dumps(dict(type="record", name="Cost", fields=[dict(name="total", type=kind)]))

        path = self.write("cost.avsc", schema("int"))
        before = self.index()
        path.write_text(schema("long"))
        after = self.index()
        for old, new, want in [(before, after, "promotion"), (after, before, "unsupported")]:
            with old, new:
                report = review.compare(old, new)
            [change] = report["candidates"]
            self.assertEqual(change["new_reader_old_writer"], want)
            self.assertNotEqual(change["old_reader_new_writer"], want)
            self.assertEqual(change["compatibility"], "unverified")
            self.assertEqual(report["missing_compatibility_checks"], ["cost.avsc"])
