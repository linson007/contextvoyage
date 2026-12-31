"""Spring injection evidence stays separate from javac declarations and impact edges."""

import hashlib
import json
import sqlite3
import subprocess
import unittest
from pathlib import Path

from benchmarks import benchmark_spring
from contextvoyage import engine, graph, java_analysis, sync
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

    def test_private_inventory_validation(self):
        filename = self.home / "inventory.json"
        digest = hashlib.sha256(b"").hexdigest()
        for path, owner, methods in [
            ("../Foo.java", "demo.Foo", ["ok"]),
            ("/tmp/Foo.java", "demo.Foo", ["ok"]),
            ("app/Foo.java", "demo/Foo", ["ok"]),
            ("app/Foo.java", "demo.Foo", []),
            ("app/Foo.java", "demo.Foo", ["ok", "ok"]),
            ("app/Foo.java", "demo.Foo", ["property=value"]),
            ("app/Foo.java", "demo.Foo", [None]),
        ]:
            filename.write_text(
                json.dumps(
                    dict(
                        profile="",
                        properties_sha256=digest,
                        files={path: dict(sha256=digest, classes={owner: methods})},
                    )
                )
            )
            with self.assertRaises(ValueError):
                java_analysis.spring_inputs(self.root, None, None, filename)
        with self.assertRaisesRegex(ValueError, "outside"):
            java_analysis.spring_inputs(self.root, None, None, self.write("local.json", "{}"))
        with self.assertRaisesRegex(ValueError, "requires Java"):
            engine.index(self.index(), self.root, spring_factories=filename)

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

    def test_factory_forwarding_follows_the_selected_constructor_only(self):
        source = (
            IMPORTS
            + """
class Order {
    Payment selected;
    Order(Payment value) { this.selected = value; }
    Order(String s, Payment value) { this.selected = value; }
    void run() { selected.pay(); }
}
@Configuration class Setup {
    @Bean Order order(@Qualifier("wire") Payment in) { return new Order("a", in); }
}
"""
        )
        self.write(UNIT + "Order.java", source)
        self.refresh()
        row = self.call("run")["spring_injection"]
        self.assertEqual((row["kind"], row["bean"], row["reason"]), ("factory", "transfer", "qualifier"))
        for changed in [
            source.replace("void run()", "void reset(Payment other){selected=other;} void run()"),
            source.replace("void run()", "Order duplicate(){return new Order(selected);} void run()"),
            source.replace('new Order("a", in)', 'new Order("a", new Card())'),
            source.replace("this.selected = value;", "if (value != null) this.selected = value;"),
        ]:
            self.write(UNIT + "Order.java", changed)
            self.refresh()
            self.assertNotIn("spring_injection", self.call("run"))

    def test_inventory_scopes_ambiguity_and_refresh(self):
        source = self.write(
            UNIT + "Order.java",
            IMPORTS
            + """
import org.springframework.boot.autoconfigure.condition.ConditionalOnMissingBean;
@Configuration class Setup {
    @Bean @ConditionalOnMissingBean @Primary Payment live() { return new Other(); }
    @Bean @ConditionalOnMissingBean @Primary Payment standby() { return new Other(); }
}
@Service class Order {
    @Autowired Payment p;
    void run() { p.pay(); }
}
""",
        )
        self.provider.write_text(IMPORTS + BEANS.replace("@Primary", ""))
        flags = self.home / "switches.json"
        flags.write_text('{"secret_switch":true}')
        inventory = self.home / "factories.json"
        options = dict(profile="qa", spring_properties=flags, spring_factories=inventory)

        def select(methods):
            inventory.write_text(
                json.dumps(
                    dict(
                        profile="qa",
                        properties_sha256=hashlib.sha256(flags.read_bytes()).hexdigest(),
                        files={
                            UNIT + "Order.java": dict(
                                sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                                classes={"demo.Setup": methods},
                            )
                        },
                    )
                )
            )

        self.refresh()
        self.assertEqual(self.call("run")["spring_injection"]["status"], "conditional")
        for methods, expected in [
            (["live"], "live"),
            (["standby"], "standby"),
            (["live", "standby"], "ambiguous"),
            (["unknown"], "conditional"),
        ]:
            select(methods)
            self.refresh(**options)
            result = self.call("run")["spring_injection"]
            self.assertEqual(result.get("bean", result["status"]), expected)
            self.assertTrue(result["factory_inventory"])
            self.assertNotIn("secret_switch", str(result))
        select(["live"])
        self.refresh(**options)
        self.assertEqual(self.refresh(**options)["reindexed"], 0)
        for key, value in [("profile", "prod"), ("spring_properties", None)]:
            with self.assertRaisesRegex(ValueError, "digest"):
                self.refresh(**{**options, key: value})
        source.write_text(source.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "indexed Java"):
            self.refresh(**options)
        self.assertEqual(self.call("run")["spring_injection"]["bean"], "live")
        self.refresh()
        self.assertNotIn("factory_inventory", self.call("run")["spring_injection"])

    def test_closed_world_requires_explicit_mode_and_known_build_evidence(self):
        source = (
            IMPORTS
            + """
import external.BuildType;
import org.springframework.boot.autoconfigure.condition.*;
class Dependency extends BuildType {}
@Configuration class Setup {
    @Bean @ConditionalOnClass(BuildType.class) @Qualifier("local")
    Payment service() { return new Other(); }
}
@Service class Order {
    @Autowired @Qualifier("local") Payment payment;
    void run() { payment.pay(); }
}
"""
        )
        path = self.write(UNIT + "Order.java", source)
        self.refresh()
        self.assertEqual(self.call("run")["spring_injection"]["status"], "conditional")
        self.refresh(spring_closed_world=True)
        entry = self.call("run")["spring_injection"]
        self.assertEqual(entry["bean"], "service")
        self.assertTrue(entry["closed_world"])
        self.assertNotIn("factory_inventory", entry)
        path.write_text(source.replace("extends BuildType", ""))
        self.refresh(spring_closed_world=True)
        self.assertEqual(self.call("run")["spring_injection"]["status"], "conditional")
        self.refresh()
        self.assertNotIn("closed_world", self.call("run")["spring_injection"])
        with self.assertRaisesRegex(ValueError, "without a factory"):
            self.refresh(spring_closed_world=True, spring_factories=path)

    def test_nested_all_properties_and_missing_bean(self):
        path = self.write(
            UNIT + "Order.java",
            IMPORTS
            + """
import org.springframework.boot.autoconfigure.condition.ConditionalOnMissingBean;
import org.springframework.context.annotation.Conditional;
import org.springframework.boot.autoconfigure.condition.AllNestedConditions;
class Switch extends AllNestedConditions {
    Switch(){ super(ConfigurationPhase.REGISTER_BEAN); }
    @ConditionalOnProperty(name=Flags.PREFIX+".orders") static class Orders {}
    @ConditionalOnProperty(name="open",matchIfMissing=true) static class Open {}
}
class Flags { static final String PREFIX="shop"; }
@Configuration @Conditional(Switch.class) class Setup {
    @Bean @ConditionalOnMissingBean Payment fallback(){ return new Other(); }
}
@Service class Order {
    @Autowired Payment payment;
    void run(){payment.pay();}
}
""",
        )
        self.provider.write_text(
            IMPORTS + "interface Payment {void pay();} class Other implements Payment {public void pay(){}}"
        )
        settings = self.home / "switches.json"
        for flags, expected in [
            ({"shop.orders": True}, "matched"),
            ({"shop.orders": True, "open": False}, "missing"),
            ({"shop.orders": False}, "missing"),
        ]:
            settings.write_text(json.dumps(flags))
            self.refresh(spring_closed_world=True, spring_properties=settings)
            self.assertEqual(self.call("run")["spring_injection"]["status"], expected)
        settings.write_text('{"shop.orders":true}')
        path.write_text(path.read_text().replace("extends AllNestedConditions", "extends Custom"))
        self.refresh(spring_closed_world=True, spring_properties=settings)
        self.assertEqual(self.call("run")["spring_injection"]["status"], "conditional")

    def test_bean_presence_backoff_absence_and_cycles(self):
        source = (
            IMPORTS
            + """
import org.springframework.boot.autoconfigure.condition.*;
interface Marker {}
@Configuration class Setup {
    @Bean @ConditionalOnBean(Marker.class) Payment available(){return new Other();}
    @Bean @ConditionalOnMissingBean(Marker.class) Payment fallback(){return new Other();}
}
@Service class Order {
    @Autowired Payment payment;
    void run(){payment.pay();}
}
"""
        )
        self.provider.write_text(
            IMPORTS + "interface Payment {void pay();} class Other implements Payment {public void pay(){}}"
        )
        path = self.write(UNIT + "Order.java", source)
        self.refresh(spring_closed_world=True)
        self.assertEqual(self.call("run")["spring_injection"]["bean"], "fallback")
        path.write_text(source + "@Service class Known implements Marker {}")
        self.refresh(spring_closed_world=True)
        self.assertEqual(self.call("run")["spring_injection"]["bean"], "available")
        for extra in (
            "@Service @ConditionalMystery class Maybe implements Marker {}",
            "@Service @ConditionalOnBean(Payment.class) class Circular implements Marker {}",
        ):
            path.write_text(source + extra)
            self.refresh(spring_closed_world=True)
            self.assertEqual(self.call("run")["spring_injection"]["status"], "conditional")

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
        self.provider.write_text(IMPORTS + BEANS.replace("@Service", '@Profile("(prod | stage) & !(qa | dev)") @Service'))
        self.refresh(profile="prod,qa")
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

    def test_composed_switch_and_nested_configuration(self):
        self.write(
            UNIT + "ConditionalOnCheckout.java",
            IMPORTS
            + """import java.lang.annotation.*;
@Target({ElementType.TYPE, ElementType.METHOD})
@Retention(RetentionPolicy.RUNTIME)
@ConditionalOnProperty(prefix=Flags.PREFIX, name=Flags.ENABLED, matchIfMissing=true)
@interface ConditionalOnCheckout {}
class Flags {
    static final String PREFIX = "shop." + "checkout";
    static final String ENABLED = "enabled";
}
""",
        )
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """@Configuration @ConditionalOnCheckout @Import({Payments.Refunds.class}) class Payments {
    @Bean Payment sale(){return new Card();}
    @Configuration static class Refunds {
        @Bean Payment refund(){return new Transfer();}
    }
    @Configuration static class Audit {
        @Bean Payment audit(){return new Other();}
    }
}
@Service class Order {
    @Autowired @Qualifier("audit") Payment audit;
    void log(){audit.pay();}
    @Autowired @Qualifier("sale") Payment sale;
    @Autowired @Qualifier("refund") Payment refund;
    void charge(){sale.pay();}
    void cancel(){refund.pay();}
}""",
        )
        settings = self.home / "settings.json"
        for flags, sale, refund in [
            ({"other": True}, "conditional", "conditional"),
            ({"shop.checkout.enabled": True}, "sale", "refund"),
            ({"shop.checkout.enabled": False}, "missing", "conditional"),
            ({"shop.checkout.enabled": None}, "sale", "refund"),
        ]:
            settings.write_text(json.dumps(flags))
            self.refresh(spring_properties=settings)
            self.assertEqual(self.call("log")["spring_injection"]["bean"], "audit")
            for method, expected in (("charge", sale), ("cancel", refund)):
                row = self.call(method)
                bean = row["spring_injection"]
                self.assertEqual(bean.get("bean", bean["status"]), expected)
                if expected in ("missing", "conditional"):
                    self.assertNotIn("receiver_candidates", row)

    def test_profile_import_order_and_alternate_registration(self):
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """@Configuration class First {
    @Bean Payment store(){return new Card();}
}
@Service class Order {
    @Autowired @Qualifier("store") Payment store;
    void run(){store.pay();}
}
@Configuration @Profile("shop") @Import(First.class) class Last {}
""",
        )
        self.refresh(profile="shop")
        self.assertEqual(self.call("run")["spring_injection"]["bean"], "store")
        self.refresh(profile="admin")
        self.assertEqual(self.call("run")["spring_injection"]["status"], "conditional")
        self.write(
            UNIT + "Admin.java",
            IMPORTS + """@Configuration @Profile("admin") @Import(First.class) class Admin {}""",
        )
        self.refresh(profile="admin")
        self.assertEqual(self.call("run")["spring_injection"]["bean"], "store")

    def test_unsupported_composition_stays_conditional(self):
        self.write(
            UNIT + "Order.java",
            IMPORTS
            + """import java.lang.annotation.*;
@ConditionalOnProperty(name="on") @interface ConditionalNoRetention {}
@Retention(RetentionPolicy.RUNTIME)
@ConditionalOnProperty(name="on") @ConditionalOnOther @interface ConditionalComplex {}
@Retention(RetentionPolicy.RUNTIME)
@ConditionalOnProperty(name="on") @interface ConditionalCustom {String value() default "a";}
@Configuration class Payments {
    @Bean @ConditionalNoRetention Payment a(){return new Card();}
    @Bean @ConditionalComplex Payment b(){return new Card();}
    @Bean @ConditionalCustom Payment c(){return new Card();}
}
@Service class Order {
    @Autowired @Qualifier("a") Payment a;
    @Autowired @Qualifier("b") Payment b;
    @Autowired @Qualifier("c") Payment c;
    void first(){a.pay();}
    void second(){b.pay();}
    void third(){c.pay();}
}""",
        )
        settings = self.home / "settings.json"
        settings.write_text('{"on":true}')
        self.refresh(spring_properties=settings)
        for method in ("first", "second", "third"):
            self.assertEqual(self.call(method)["spring_injection"]["status"], "conditional")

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
