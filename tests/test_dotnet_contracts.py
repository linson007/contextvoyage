"""Typed event channels, database identity and explicit non-match controls."""

import json
import unittest
from pathlib import Path

from benchmarks import benchmark_dotnet_contracts as contracts
from contextvoyage import engine, graph
from tests.test_enterprise_validation import Workspace
from tests.test_service_links import installed

PUBLISH = """
class Sender(IEventBus bus) {
  async Task Send() {
    var message = new PaidIntegrationEvent();
    await bus.PublishAsync(message);
  }
}
"""
RECEIVE = """
static class Setup {
  static void Listen(this IEventBusBuilder events) {
    events.AddSubscription<PaidIntegrationEvent, PaidHandler>();
  }
}
"""
TABLE = """
class Mapping : IEntityTypeConfiguration<Order> {
    public void Configure(EntityTypeBuilder<Order> builder) {
        builder.ToTable("Orders");
    }
}
"""


@unittest.skipUnless(installed("tree_sitter", "tree_sitter_c_sharp"), "C# grammar")
class Contracts(Workspace):
    def target(self, db, role):
        return sorted(d for (d,) in db.execute("SELECT dst FROM edges WHERE rel=?", (role,)))

    def test_event_paths_follow_the_receiver_and_scope(self):
        src = self.write("shop/pay/Send.cs", PUBLISH)
        self.write("shop/billing/Setup.cs", RECEIVE)
        self.write("other/Setup.cs", RECEIVE)
        self.write(
            "shop/contextvoyage.services.json", json.dumps(dict(services=[], defaults=dict(kafka_cluster="east")))
        )
        db = self.index()
        channel = "topic:dotnet:shop:PaidIntegrationEvent"
        self.assertEqual(self.target(db, "publishes"), [channel])
        self.assertEqual(self.target(db, "consumes"), ["topic:dotnet:other:PaidIntegrationEvent", channel])
        source = "csharp:shop/pay/Send.cs.Sender"
        rows = graph.run(db, "expand_node", node=source, direction="forward")["evidence"]
        self.assertEqual(
            [(r["target"], r["line"]) for r in rows if r["relation"] == "publishes"], [(channel, 5)]
        )
        src.write_text(PUBLISH.replace("await bus", "message = Build(); await bus"))
        engine.index(db, self.root, code=True)
        self.assertTrue(self.target(db, "publishes")[0].startswith("unresolved:"))
        graph.restrict(db, ["shop/billing"])
        self.assertEqual(self.target(db, "publishes"), [])
        self.assertEqual(self.target(db, "consumes"), [channel])

    def test_no_untyped_links_or_dynamic_guesses(self):
        self.write(
            "shop/Fakes.cs",
            PUBLISH.replace("IEventBus", "ILogger") + RECEIVE.replace("IEventBusBuilder", "IClient"),
        )
        self.write("shop/Shadow.cs", PUBLISH.replace("Send()", "Send(Other bus)"))
        self.write("shop/If.cs", RECEIVE.replace("events.Add", "if (enabled) events.Add"))
        self.write("shop/Tables.cs", TABLE.replace("EntityTypeBuilder<Order>", "EntityTypeBuilder<Line>"))
        self.write("shop/Schema.cs", TABLE.replace('"Orders"', '"Orders","tenant"'))
        self.write("shop/Alias.cs", TABLE.replace('"Orders"', "alias"))
        db = self.index()
        for role in ("publishes", "consumes", "defines_table"):
            self.assertEqual(self.target(db, role), [])

    def test_table_scope_and_channel_refresh(self):
        self.write("shop/Mapping.cs", TABLE)
        self.write(
            "shop/Send.cs",
            PUBLISH.replace("PublishAsync(message)", "PublishAsync(new PaidIntegrationEvent())"),
        )
        setup = self.write(
            "shop/Start.cs",
            'builder.AddRabbitMqEventBus("prod")\n.AddSubscription<PaidIntegrationEvent,PaidHandler>();',
        )
        db = self.index()
        self.assertEqual(self.target(db, "defines_table"), ["table:~shop/orders"])
        self.assertEqual(self.target(db, "writes_table"), [])
        self.assertEqual(self.target(db, "consumes"), self.target(db, "publishes"))
        self.write(
            "shop/contextvoyage.services.json", json.dumps(dict(services=[], defaults=dict(database="billing")))
        )
        setup.write_text(setup.read_text().replace("AddRabbitMqEventBus", "AddOther"))
        engine.index(db, self.root, code=True)
        self.assertEqual(self.target(db, "consumes"), [])
        self.assertEqual(self.target(db, "defines_table"), ["table:billing/orders"])


class RecordedContracts(unittest.TestCase):
    def test_eshop_exact_sites_and_dynamic_controls(self):
        report = json.loads(Path(contracts.__file__).with_name("dotnet_contracts.json").read_bytes())
        self.assertEqual(report["revision"], contracts.benchmark_aspire.SPEC["revision"])
        expected = sorted(
            [contracts.PREFIX + p, n, rel, dst]
            for p, rows in contracts.cases().items()
            for n, rel, dst in rows
            if dst
        )
        self.assertEqual(report["contracts"], expected)
        self.assertEqual(report["citations"], 29)
        self.assertEqual(len(report["dynamic"]), 3)
        self.assertEqual(sum(row["flagged"] for row in report["dynamic"]), 2)
        self.assertEqual(report["dashboard_widths"], [1350, 390])
