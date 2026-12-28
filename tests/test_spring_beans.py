"""Spring injection evidence stays separate from javac declarations and impact edges."""

import json
import sqlite3
import subprocess
import unittest
from pathlib import Path

from benchmarks import benchmark_spring
from depvoyage import engine, graph, java_analysis, sync
from tests.test_enterprise_validation import Workspace
from tests.test_java import INSTALLED

UNIT = "shop/src/main/java/"
IMPORTS = """package demo;
import org.springframework.stereotype.*;
import org.springframework.context.annotation.*;
import org.springframework.beans.factory.annotation.*;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
"""
BEANS = """interface Payment { void pay(); }
@Service("card") @Primary class Card implements Payment {public void pay(){}}
@Component @Qualifier("wire") class Transfer implements Payment {public void pay(){}}
class Other implements Payment {public void pay(){}}
"""


class Simulation(Workspace):
    def test_pinned_study(self):
        specs = benchmark_spring.labels()
        for name in ("spring_first", "spring_results"):
            report = json.loads(Path(benchmark_spring.__file__).with_name(name + ".json").read_bytes())
            self.assertEqual(report["labels_sha256"], benchmark_spring.LABELS)
            self.assertEqual(set(report["projects"]), set(specs))
            for project, result in report["projects"].items():
                spec = specs[project]
                self.assertEqual(result["revision"], spec["revision"])
                self.assertEqual(result["matched"], len(spec["sites"]))
                self.assertEqual(
                    [[r["line"], r["method"], r["actual"]] for r in result["results"]], spec["sites"]
                )
                if name == "spring_results":
                    self.assertTrue(result["spring_citation"])
                    self.assertEqual(result["dashboard_widths"], [1350, 390])

    def test_explicit_inputs_only(self):
        path = self.home / "inputs.json"
        for example in (
            '{"a":true,"a":false}',
            '["foo"]',
            '{"x":5}',
            '{"x":{"flag":"yes"}}',
            '{"a":"${key}"}',
            "{}",
        ):
            path.write_text(example)
            with self.assertRaises(ValueError):
                java_analysis.spring_inputs(self.root, None, path)
        with self.assertRaisesRegex(ValueError, "outside"):
            java_analysis.spring_inputs(self.root, None, self.write("flags.json", '{"a":true}'))
        with self.assertRaisesRegex(ValueError, "requires Java"):
            engine.index(self.index(), self.root, spring_properties=path)


@unittest.skipUnless(INSTALLED, "JDK 17+ and Java parser required")
class SpringBeans(Workspace):
    def setUp(self):
        super().setUp()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.provider = self.write(UNIT + "Beans.java", IMPORTS + BEANS)

    def refresh(self, **opts):
        result = engine.index(self.db, self.root, java_modules=True, **opts)
        self.assertFalse(result["errors"])
        return result

    def call(self, name, owner="Order", file="Order"):
        site = f"java:{UNIT}{file}.java.{owner}.{name}"
        rows = graph.run(self.db, "expand_node", node=site, direction="forward")["evidence"]
        (item,) = (e for e in rows if e["target"].endswith("Payment.pay"))
        return item

    def test_type_qualification_and_visibility(self):
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """@org.springframework.web.bind.annotation.RestController
class Order {
    @Autowired Payment any;
    @javax.inject.Inject @Qualifier("wire") Payment wire;
    @Autowired @Qualifier("other") Payment absent;
    final Payment preferred;
    Payment method;
    Order(@Qualifier("card") Payment in){this.preferred=in;}
    @Autowired void configure(@Qualifier("wire") Payment in){method=in;}
    void first(){ any.pay(); }
    void second(){ this.wire.pay(); }
    void third(){ preferred.pay(); }
    void fourth(){ method.pay(); }
    void fifth(){ absent.pay(); }
    void ordinary(Payment any){any.pay();}
    void same(){any.pay();wire.pay();}
}
""",
        )
        self.refresh()
        for method, kind, reason, bean, impl in [
            ("first", "field", "primary", "card", "Card"),
            ("second", "field", "qualifier", "transfer", "Transfer"),
            ("third", "constructor", "qualifier", "card", "Card"),
            ("fourth", "method", "qualifier", "transfer", "Transfer"),
        ]:
            row = self.call(method)
            evidence = row["spring_injection"]
            self.assertEqual((evidence["kind"], evidence["reason"], evidence["bean"]), (kind, reason, bean))
            self.assertEqual(evidence["provider"]["path"], UNIT + "Beans.java")
            self.assertEqual(evidence["injection"]["path"], UNIT + "Order.java")
            self.assertEqual(len(evidence["provider"]["digest"]), 64)
            self.assertEqual(
                row["receiver_candidates"], {"java:" + UNIT + "Beans.java." + impl + ".pay": "spring"}
            )
            self.assertEqual(len(row["dispatch_candidates"]), 3)
            self.assertEqual(row["dispatch_confidence"]["score"], 2)
        self.assertEqual(self.call("fifth")["spring_injection"]["status"], "missing")
        self.assertNotIn("spring_injection", self.call("ordinary"))
        self.assertNotIn("spring_injection", self.call("same"))
        self.assertFalse(self.db.execute("SELECT 1 FROM edges WHERE rel GLOB 'java_spring_*'").fetchone())
        self.assertEqual(graph.index_status(self.db)["spring_injections"], {"matched": 4, "missing": 1})
        graph.restrict(self.db, ["shop/src"])
        self.assertNotIn("spring_injection", self.call("first"))
        self.assertNotIn("receiver_candidates", self.call("first"))
        self.assertNotIn("spring_injections", graph.index_status(self.db))

    def test_factory_alias_parameters_and_runtime_choice(self):
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """@Configuration class Order {
    @Bean(name={"gold","alias"}) Payment create(){ return new Transfer(); }
    @Bean Payment dynamic(){ return System.nanoTime()>0 ? new Transfer() : new Card(); }
    @Bean Object send(@Qualifier("alias") Payment p){p.pay(); return new Object();}
    @Bean Object decide(@Qualifier("dynamic") Payment p){p.pay(); return new Object();}
}""",
        )
        self.refresh()
        row = self.call("send")
        spring = row["spring_injection"]
        self.assertEqual((spring["origin"], spring["bean"], spring["kind"]), ("factory", "gold", "factory"))
        self.assertEqual(row["receiver_candidates"], {"java:" + UNIT + "Beans.java.Transfer.pay": "spring"})
        row = self.call("decide")
        self.assertEqual(row["spring_injection"]["implementation"], "dynamic")
        self.assertNotIn("receiver_candidates", row)

    def test_refresh_abstention_and_parameter_writes(self):
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """@Component class Order {
    final Payment good;
    Payment unstable;
    Order(Payment p){ this.good=p; this.unstable=p; }
    void change(Payment p){unstable=p;}
    void yes(){good.pay();}
    void no(){unstable.pay();}
}""",
        )
        self.refresh()
        self.assertEqual(self.call("yes")["spring_injection"]["bean"], "card")
        self.assertNotIn("spring_injection", self.call("no"))
        self.assertEqual(self.refresh()["reindexed"], 0)
        for body in (BEANS.replace("@Primary", ""), BEANS.replace("@Component", "@Component @Primary")):
            self.provider.write_text(IMPORTS + body)
            self.refresh()
            row = self.call("yes")
            self.assertEqual(row["spring_injection"]["status"], "ambiguous")
            self.assertNotIn("receiver_candidates", row)
        self.provider.write_text(IMPORTS + BEANS.replace("@Service", '@Profile("!qa") @Service'))
        self.refresh(profile="qa")
        self.assertEqual(self.call("yes")["spring_injection"]["bean"], "transfer")
        self.refresh(profile="prod")
        self.assertEqual(self.call("yes")["spring_injection"]["bean"], "card")
        self.refresh()
        self.assertEqual(self.call("yes")["spring_injection"]["status"], "conditional")

    def test_git_property_selection_rebuilds_and_does_not_store_values(self):
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """@Component class Order {
    @Autowired Payment payment;
    void run(){payment.pay();}
}""",
        )
        self.provider.write_text(
            IMPORTS
            + BEANS.replace(
                "@Service", '@ConditionalOnProperty(prefix="pay",name="active",matchIfMissing=true) @Service'
            )
        )
        for args in (
            ["init", "-q"],
            ["add", "."],
            [
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "Example",
            ],
        ):
            subprocess.run(["git", *args], cwd=self.root / "shop", check=True)
        settings = self.home / "flags.json"
        for active, name in [("onlyForReplay", "card"), (False, "transfer"), (None, "card")]:
            settings.write_text(json.dumps({"pay.active": active}))
            sync.refresh(self.db, self.root, java_modules=True, spring_properties=settings)
            self.assertEqual(self.call("run")["spring_injection"]["bean"], name)
        self.assertNotIn("onlyForReplay", "".join(self.db.iterdump()))
        sync.refresh(self.db, self.root, java_modules=True)
        self.assertEqual(self.call("run")["spring_injection"]["status"], "conditional")

    def test_boot_properties_require_registration_and_constructor_callers_are_distinct(self):
        source = (
            IMPORTS
            + """import org.springframework.boot.context.properties.*;
@ConfigurationProperties(prefix="orders")
class Settings { String read(){ return "ok"; } }
@Configuration
@EnableConfigurationProperties({Settings.class})
class Boot {}
@Service class Consumer {
    @Autowired Consumer(Settings s){ s.read(); }
    Consumer(Settings s, int ignored){ s.read(); }
}
"""
        )
        file = self.write(UNIT + "Config.java", source)
        self.refresh()

        def evidence():
            rows = self.db.execute("""SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
                WHERE rel='java_calls' AND dst LIKE '%.Settings.read' ORDER BY line""")
            return [graph.fact(self.db, row, {}) for row in rows]

        first, second = evidence()
        self.assertNotEqual(first["source"], second["source"])
        self.assertEqual(first["spring_injection"]["bean"], "orders-demo.Settings")
        self.assertEqual(first["spring_injection"]["origin"], "properties")
        self.assertNotIn("spring_injection", second)
        file.write_text(source.replace("@EnableConfigurationProperties({Settings.class})", ""))
        self.refresh()
        self.assertEqual(evidence()[0]["spring_injection"]["status"], "missing")

    def test_primary_decorator_cannot_select_itself(self):
        self.provider.write_text(
            IMPORTS + BEANS.replace('@Service("card") @Primary', '@Service("card")').replace("@Component", "")
        )
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """@Service @Primary class Order implements Payment {
    final Payment delegate;
    Order(Payment inner){ delegate=inner; }
    public void pay(){ delegate.pay(); }
}""",
        )
        self.refresh()
        row = self.call("pay")
        self.assertEqual(row["spring_injection"]["bean"], "card")
        self.assertEqual(row["receiver_candidates"], {"java:" + UNIT + "Beans.java.Card.pay": "spring"})

    def test_factory_settings_and_exclusions(self):
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """@Configuration class Order {
    @Bean("mobile") @Primary @Qualifier("online")
    @ConditionalOnProperty(prefix="channel",name={"mode","region"},havingValue="yes")
    Payment mobile(){return new Transfer();}
    @Bean(autowireCandidate=false) @Qualifier("online") @Primary
    Payment excluded(){return new Other();}
    @Bean @Qualifier("online") Payment alt(){return new Card();}
    @Bean Object send(@jakarta.inject.Named("online") Payment p){p.pay(); return new Object();}
}""",
        )
        settings = self.home / "settings.json"
        for value, name in [("YES", "mobile"), ("no", "alt"), (None, "alt")]:
            settings.write_text(json.dumps({"channel.mode": "yes", "channel.region": value}))
            self.refresh(spring_properties=settings)
            hint = self.call("send")["spring_injection"]
            self.assertEqual(hint["bean"], name)
            self.assertEqual(hint["reason"], "qualifier_primary" if name == "mobile" else "qualifier")
        settings.write_text('{"channel.mode":"yes"}')
        self.refresh(spring_properties=settings)
        self.assertEqual(self.call("send")["spring_injection"]["status"], "conditional")

    def test_foreign_annotations_and_non_managed_classes(self):
        self.write(
            UNIT + "Order.java",
            """package demo;
import other.Service;
import org.springframework.beans.factory.annotation.Autowired;
@Service class Order {
    @Autowired Payment p;
    void run(){p.pay();}
}""",
        )
        self.refresh()
        self.assertNotIn("spring_injection", self.call("run"))
