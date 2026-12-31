"""Offline event extraction, payload deltas and visible consumer evidence."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from benchmarks import benchmark_events
from contextvoyage import ci_report, engine, event_contracts, graph, pr_report, review, web
from contextvoyage.extractors import extract
from tests.test_hub import commit
from tests.test_service_links import installed

JAVA = installed("tree_sitter_java")
TS = installed("tree_sitter_typescript")
PY_PUB = 'broker.publish({"order_id": 1}, topic="orders")\n'
PY_SUB = '@broker.subscriber("orders")\ndef receive(evt):\n    return evt["order_id"]\n'


def topics(path, source):
    return {
        (r, t if t.startswith("topic:") else "unknown")
        for _, r, t, _ in extract(path, source)
        if r in ("publishes", "consumes")
    }


class EventSites(unittest.TestCase):
    def test_score_requires_line_role_and_dynamic_marker(self):
        labels = {"f": [[1, "consumes", "x"], [2, "negative"], [3, "publishes", None], [4, "consumes", None]]}
        report = benchmark_events.score(
            labels,
            [
                ("f", 1, "publishes", "topic:x"),
                ("f", 2, "consumes", "topic:x"),
                ("f", 3, "publishes", "unresolved:F:3"),
                ("f", 3, "publishes", "topic:guess"),
            ],
        )
        self.assertEqual(report["matched"], 0)
        self.assertEqual(len(report["unexpected"]), 3)
        self.assertEqual(report["false_links"], [("f", 2)])
        self.assertEqual(report["flagged"], [])
        self.assertEqual(report["guessed"], [("f", 3, "publishes")])
        self.assertEqual(report["silent"], [("f", 4, "consumes")])

    def test_faststream_positional_and_decorators(self):
        events = topics(
            "a.py",
            """from faststream.kafka import KafkaBroker as Stream, KafkaRouter
b = Stream()
r = KafkaRouter()
@r.subscriber("input")
@b.publisher("reply")
def handle(item):
    b.publish("body", "output")
unrelated.publisher("ignored")
b.publisher("unbound")
""",
        )
        self.assertEqual(
            events, {("publishes", "topic:output"), ("publishes", "topic:reply"), ("consumes", "topic:input")}
        )
        self.assertEqual(topics("a.py", 'bus.publish("first","body")'), {("publishes", "topic:first")})

    def test_faststream_route_and_constant(self):
        code = """from faststream.kafka import KafkaRoute, KafkaPublisher
OUT="out"
r=KafkaRoute(fn,"in","more",publishers=(KafkaPublisher(OUT),))
KafkaPublisher("ignored")
"""
        self.assertEqual(
            topics("r.py", code),
            {("publishes", "topic:out"), ("consumes", "topic:in"), ("consumes", "topic:more")},
        )
        self.assertFalse(topics("r.py", code.replace("faststream.kafka", "unrelated")))

    @unittest.skipUnless(TS, "requires TypeScript grammar")
    def test_kafkajs_arrays_shorthand_and_unknown_spreads(self):
        self.assertEqual(
            topics(
                "a.js",
                """const topic="orders"
producer
 .send({topic, messages:[]})
consumer.subscribe({topics:[topic, "other", runtime()]})""",
            ),
            {
                ("publishes", "topic:orders"),
                ("consumes", "topic:orders"),
                ("consumes", "topic:other"),
                ("consumes", "unknown"),
            },
        )
        self.assertEqual(
            topics("a.ts", 'consumer.subscribe({topic:"bad",...options})'), {("consumes", "unknown")}
        )
        self.assertFalse(topics("a.ts", 'admin.createTopics({topics:[{topic:"orders"}]})'))

    @unittest.skipUnless(TS, "requires TypeScript grammar")
    def test_nest_typed_clients_and_shadowing(self):
        code = """import {ClientKafka as Bus} from "@nestjs/microservices"
import {Producer} from "kafkajs"
let client: Bus
client.emit("orders", {order_id: 1})
function other(client: Email) { client.send("newsletter", {}) }
class Billing {
    constructor(private readonly bus: Bus) {}
    notify() { this.bus.send("charges", {}) }
}
class Sender {
    get publisher(): Producer { return getPublisher() }
    send() { this.publisher.send(message) }
}
class Mail { notify() { this.bus.send("mail", {}) } }
"""
        self.assertEqual(
            topics("events.ts", code),
            {("publishes", "topic:orders"), ("publishes", "topic:charges"), ("publishes", "unknown")},
        )
        self.assertFalse(
            topics(
                "events.ts",
                code.replace("@nestjs/microservices", "unrelated").replace("kafkajs", "unrelated"),
            )
        )

    @unittest.skipUnless(installed("tree_sitter_go"), "requires Go grammar")
    def test_sarama_literals_and_dynamic_value(self):
        code = """package main
import "github.com/IBM/sarama"
var a = sarama.ProducerMessage{Topic:"orders"}
var b = sarama.ProducerMessage{Topic:config.Topic}
"""
        self.assertEqual(topics("main.go", code), {("publishes", "topic:orders"), ("publishes", "unknown")})
        self.assertFalse(topics("main.go", code.replace("IBM", "unrelated")))

    @unittest.skipUnless(installed("tree_sitter_kotlin"), "requires Kotlin grammar")
    def test_kotlin_kafka_in_scope_only(self):
        code = """import org.apache.kafka.clients.consumer.KafkaConsumer
fun load() {
    val c = KafkaConsumer<String, String>(props).apply { subscribe(listOf(configured)) }
    c.subscribe(listOf("a", "b"))
}
fun other() {
    c.subscribe(listOf("unrelated"))
}
"""
        self.assertEqual(
            topics("main.kt", code),
            {("consumes", "topic:a"), ("consumes", "topic:b"), ("consumes", "unknown")},
        )
        self.assertFalse(topics("main.kt", code.replace("org.apache.kafka", "unrelated")))


class EventContracts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "sample"
        self.root.mkdir()

    def write(self, path, code):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(code)
        return file

    def index(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.assertFalse(engine.index(db, self.root)["errors"])
        return db

    @unittest.skipUnless(JAVA and TS, "requires Java and TypeScript grammars")
    def test_three_producer_and_three_consumer_languages(self):
        self.write("python/on.py", PY_SUB)
        self.write(
            "java/On.java",
            """class On {
@KafkaListener(topics="orders")
void receive(Map<String,Object> event) { use(event.get("order_id")); }
}""",
        )
        self.write(
            "typescript/on.ts",
            """class On {
@EventPattern("orders")
receive(event: Data) { use(event.order_id); }
}""",
        )
        for filename, code in [
            ("emit.py", PY_PUB),
            (
                "Emit.java",
                'class E { void emit() { kafkaTemplate.send("orders", "key", Map.of("order_id", 4)); }}',
            ),
            (
                "emit.ts",
                """const topic="orders"
producer.send({topic, messages: [{value:JSON.stringify({order_id: 4})}]})""",
            ),
        ]:
            with self.subTest(filename=filename):
                path = self.write("source/" + filename, code)
                base = self.index()
                path.write_text(code.replace("order_id", "id"))
                head = self.index()
                result = pr_report.build(base, head, base)
                [change] = [c for c in result["candidates"] if c["category"] == "changed_event_payload"]
                self.assertEqual(change["compatibility"], "unverified")
                self.assertEqual(change["removed_keys"], ["order_id"])
                self.assertEqual(change["added_keys"], ["id"])
                self.assertEqual(
                    {(r["path"], r["line"]) for r in change["consumer_reads"]},
                    {("java/On.java", 3), ("typescript/on.ts", 3), ("python/on.py", 3)},
                )
                self.assertTrue(all(r["digest"] and r["side"] == "head" for r in change["consumer_reads"]))
                self.assertIn("Possible read of", pr_report.markdown(result))
                self.assertNotIn("order_id", ci_report.summary(result))
                path.unlink()

    @unittest.skipUnless(TS, "requires TypeScript grammar")
    def test_nest_direct_object_and_opaque_envelope(self):
        path = self.write(
            "src/send.ts",
            """import { ClientKafka } from "@nestjs/microservices"
let client: ClientKafka
client.emit("placed", {order_id: "never_index_value"})
client.send("other", {key: "a", value: 1})
""",
        )
        db = self.index()
        payloads = [
            (topic, keys) for topic, role, keys in review.facts(db, "src/send.ts") if role == "event_payload"
        ]
        self.assertEqual(payloads, [("topic:placed", '["order_id"]')])
        path.write_text(path.read_text().replace("order_id", "id"))
        engine.index(db, self.root)
        self.assertEqual(review.facts(db, "src/send.ts"), review.facts(self.index(), "src/send.ts"))

    def test_managed_git_and_scoped_review(self):
        path = self.write("orders/emit.py", PY_PUB)
        listener = self.write("shipping/on.py", PY_SUB)
        for folder in self.root.iterdir():
            commit(folder, 1700000000)
        work = web.Workspace(self.home / "state", demo=False)
        key = work.add(self.root, {})["key"]
        path.write_text(PY_PUB.replace("order_id", "id"))
        args = {"paths": ["orders/emit.py"], "analysis_mode": "compare"}
        draft = work.run("change_review", key, args=args)
        self.assertIn("shipping/on.py:3", draft["markdown"])
        self.assertIn("Possible read of", draft["markdown"])
        work.run("refresh", key)
        with closing(sqlite3.connect(work.home / (key + ".sqlite"))) as db:
            data = graph.run(db, "review_change", **args)
            [change] = data["changes"]
            self.assertEqual(change["consumer_reads"][0]["subscription_line"], 1)
            graph.restrict(db, ["orders"])
            self.assertEqual(event_contracts.readers(db, "topic:orders", {"order_id"}), ([], False))
            self.assertNotIn("shipping", str(graph.run(db, "review_change", **args)))
        listener.write_text(PY_SUB.replace("order_id", "id"))
        stale = work.run("change_review", key, args=args)
        self.assertIn("stale_callers", stale["report"]["gaps"])

    def test_faststream_multi_topic_read(self):
        code = """from faststream.kafka import KafkaBroker
stream = KafkaBroker()
@stream.subscriber("other",
                   "orders", runtime())
def receive(event):
    return event["order_id"]
"""
        self.write("ship/on.py", code)
        db = self.index()
        self.assertEqual(
            topics("ship/on.py", code),
            {("consumes", "topic:orders"), ("consumes", "topic:other"), ("consumes", "unknown")},
        )
        for target in ("orders", "other"):
            [hit], truncated = event_contracts.readers(db, "topic:" + target, {"order_id"})
            self.assertEqual((hit["subscription_line"], hit["line"]), (3, 6))
            self.assertFalse(truncated)
        self.assertEqual(
            topics("a.py", code.split("@")[0] + 'stream.subscriber(pattern="orders.*")'),
            {("consumes", "unknown")},
        )

    def test_topic_cluster_scope_and_refresh(self):
        self.write(
            "contextvoyage.services.json",
            json.dumps(
                {
                    "services": [
                        dict(name=n, path=n, kafka_cluster="other" if n == "other" else "main")
                        for n in ("api", "ship", "other", "different")
                    ]
                }
            ),
        )
        self.write("api/emit.py", PY_PUB)
        self.write("other/on.py", PY_SUB)
        self.write("different/on.py", PY_SUB.replace("orders", "unrelated"))
        path = self.write("ship/on.py", PY_SUB)
        db = self.index()

        def hits(source):
            return event_contracts.readers(source, "topic:main/orders", {"order_id"})[0]

        self.assertEqual([r["path"] for r in hits(db)], ["ship/on.py"])
        path.write_text(PY_SUB.replace("order_id", "id"))
        engine.index(db, self.root)
        self.assertEqual(hits(db), [])
        self.assertEqual(hits(db), hits(self.index()))

    def test_same_named_handlers_and_limits(self):
        self.write("service/a.py", PY_SUB.replace("orders", "other") + PY_SUB.replace("order_id", "id"))
        for i in range(22):
            self.write(f"service/h{i}.py", PY_SUB)
        db = self.index()
        reads, truncated = event_contracts.readers(db, "topic:orders", {"order_id"})
        self.assertTrue(truncated)
        self.assertEqual(len(reads), 20)
        self.assertNotIn("service/a.py", [r["path"] for r in reads])

    def test_nested_shadowed_or_reassigned_receiver_is_not_a_read(self):
        self.write(
            "py/on.py",
            """@broker.subscriber("orders")
def on(evt):
    def helper(evt): return evt["order_id"]
    evt = other()
    return evt.get("order_id")
""",
        )
        self.assertEqual(event_contracts.readers(self.index(), "topic:orders", {"order_id"}), ([], False))

    @unittest.skipUnless(JAVA and TS, "requires Java and TypeScript grammars")
    def test_opaque_mixed_and_ambiguous_events(self):
        for i, expr in enumerate(
            [
                "JSON.stringify({...dynamic, order_id})",
                "JSON.stringify({[key]:1})",
                'JSON.stringify({order_id: 1}, ["id"])',
                "JSON.stringify({order_id})},{value:JSON.stringify({id})",
                'JSON.stringify({"not a key":1})',
                "JSON.stringify(payload)",
            ]
        ):
            self.write(f"shop/{i}.ts", 'producer.send({topic:"orders", messages:[{value:' + expr + "}]})")
        self.write("shop/E.java", 'class E { void run(){kafkaTemplate.send("orders", Map.of(key,value));}}')
        self.write("shop/dup.py", PY_PUB + PY_PUB)
        db = self.index()
        for (path,) in db.execute("SELECT path FROM files"):
            self.assertFalse(any(r == "event_payload" for _, r, _ in review.facts(db, path)), path)
