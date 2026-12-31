import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks import benchmark_alerts, benchmark_method_votes, benchmark_recovery
from contextvoyage import java_compatibility, latency, query_plan, review_policy
from tests.test_service_links import installed


class Rounds(unittest.TestCase):
    @unittest.skipUnless(installed("tree_sitter_java"), "Java grammar")
    def test_literal_retry(self):
        from contextvoyage import languages, syntax_retry

        grammar = languages.parser("java")
        for raw, valid in [
            (b'class A { String s = "a\x00b"; }', True),
            (b"class A { int i\x00d; }", False),
            (b'class A { String s = "a\x00b" }', False),
        ]:
            result = syntax_retry.retry(grammar, grammar.parse(raw), "java", "A.java", raw)
            self.assertEqual(not result.root_node.has_error, valid)
            self.assertEqual(result.root_node.text, raw)

    def test_camel(self):
        self.assertEqual(query_plan.bare_camel("fix nextKey and getCount"), ["nextKey", "getCount"])
        self.assertEqual(query_plan.bare_camel("Map.nextKey getCount()"), [])

    def test_overloads(self):
        rows = [{"path": "Map.java", "symbol": name} for name in ("get", "get", "get", "add")]
        self.assertEqual(benchmark_method_votes.diversify(rows, "get items")[2]["symbol"], "add")
        self.assertEqual(benchmark_method_votes.diversify(rows, "Map.get()"), rows)

    def test_fast_bins(self):
        db = unittest.mock.Mock()
        db.execute.return_value.fetchone.return_value = (0, 225000)
        with patch.object(latency, "investigate", return_value=[{"service": "a"}]):
            alerts = latency.scan(db, "sample", 75000)
            self.assertEqual(alerts[0]["available_ms"], 225000)
            self.assertEqual(benchmark_alerts.score(alerts, 200000, "a")["delay_ms"], 25000)
            self.assertEqual(latency.scan(db, "sample"), [])
            with self.assertRaises(ValueError):
                latency.scan(db, "sample", 1000)

    def test_holdout(self):
        rules = {"alert": {}}
        train = [{"id": str(i), "rule": "alert", "useful": False} for i in range(15)]
        validation = [{"id": "v1", "rule": "alert", "useful": True}, {"id": "v2", "rule": "alert"}]
        result = review_policy.shadow(rules, train, validation)
        self.assertEqual(result["proposed"], review_policy.propose(rules, train)["proposed"])
        self.assertEqual(result["shadow"]["additional_hidden"], 2)
        self.assertEqual(result["shadow"]["useful_hidden"], 1)
        self.assertEqual(result["shadow"]["unrated_hidden"], 1)
        with self.assertRaises(ValueError):
            review_policy.shadow(rules, train, train[:1])

    def test_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "Client.java"
            src.write_text("class Client {}")
            api = root / "api.jar"
            dependency = root / "other.jar"
            with ZipFile(api, "w") as jar:
                jar.writestr("example/Record.class", b"")
            with ZipFile(dependency, "w") as jar:
                jar.writestr("META-INF/versions/11/example/Record.class", b"")
            with (
                patch("contextvoyage.java_compatibility.subprocess.run", side_effect=AssertionError),
                self.assertRaisesRegex(ValueError, "duplicates API"),
            ):
                java_compatibility.check([src], api, api, [dependency])

    def test_wrong_layer(self):
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
            file = Path(tmp) / "offline"
            file.write_bytes(b"sample")
            digest = benchmark_recovery.fingerprint(file)
            with self.assertRaisesRegex(ValueError, "Snapshot mismatch"):
                benchmark_recovery.restore(db, file, file, (digest, "wrong"))
            self.assertFalse(db.execute("SELECT * FROM sqlite_master").fetchall())
