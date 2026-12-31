"""Compile visibility, mediation and trust boundaries for offline Java plans."""

import hashlib
import json
import sqlite3
import unittest
from contextlib import closing

from contextvoyage import engine, java_build
from tests.test_enterprise_validation import Workspace
from tests.test_java import INSTALLED


def dependency(name, version=1, extra=""):
    return f"<dependency><groupId>demo</groupId><artifactId>{name}</artifactId><version>{version}</version>{extra}</dependency>"


def pom(name, *dependencies, metadata=""):
    return f"""<project><groupId>demo</groupId><artifactId>{name}</artifactId><version>1</version>
    {metadata}<dependencies>{"".join(dependencies)}</dependencies></project>"""


def unit(name):
    return "shop/" + name + "/src/main/java"


def exclude(artifact):
    return f"<exclusions><exclusion><groupId>demo</groupId><artifactId>{artifact}</artifactId></exclusion></exclusions>"


class Transitive(Workspace):
    def modules(self, **items):
        modules = "".join(f"<module>{name}</module>" for name in items)
        self.write("shop/pom.xml", pom("root", metadata=f"<modules>{modules}</modules>"))
        for name, deps in items.items():
            self.write(f"shop/{name}/pom.xml", pom(name, *deps))
            self.write(unit(name) + "/Holder.java", "")

    def plan(self, **kwargs):
        return java_build.plan(self.root, "shop", kwargs.pop("inventory", {}), transitive=True, **kwargs)

    def test_maven_exclusions_follow_the_path(self):
        self.modules(
            app=[dependency("left", extra=exclude("shared")), dependency("right")],
            other=[dependency("right", extra=exclude("*"))],
            left=[dependency("mid")],
            right=[dependency("mid")],
            mid=[
                dependency("shared"),
                dependency("opt", extra="<optional>true</optional>"),
                dependency("prov", extra="<scope>provided</scope>"),
                dependency("ignored", extra="<scope>runtime</scope>"),
            ],
            shared=[],
            opt=[],
            prov=[],
            ignored=[],
        )
        config, report = self.plan()
        self.assertFalse(report["unresolved"])
        self.assertEqual(config["sources"][unit("app")], list(map(unit, ("left", "mid", "right", "shared"))))
        self.assertEqual(config["sources"][unit("mid")], list(map(unit, ("opt", "prov", "shared"))))
        self.assertEqual(config["sources"][unit("other")], [unit("right")])
        self.assertIn(
            dict(source=unit("app"), target=unit("shared"), via=[unit("right"), unit("mid")]),
            report["transitive"],
        )
        self.assertNotIn([unit("app"), unit("shared")], report["dependencies"])

    def test_gradle_api_and_cycles(self):
        modules = ("app", "lib", "api", "internal", "annotation")
        self.write("shop/settings.gradle", "include " + ", ".join(f"':{name}'" for name in modules))
        for name in modules:
            self.write(unit(name) + "/Sample.java", "")
        self.write("shop/app/build.gradle", "dependencies { implementation project(':lib') }")
        self.write("shop/api/build.gradle", "dependencies { api project(':lib') }")
        self.write(
            "shop/lib/build.gradle.kts",
            """dependencies {
          api(project(":api"))
          compileOnlyApi(project(":annotation"))
          compileOnly("demo:local:1")
          implementation(project(":internal"))
        }""",
        )
        config, report = self.plan()
        self.assertEqual(config["sources"][unit("app")], list(map(unit, ("annotation", "api", "lib"))))
        self.assertEqual(config["sources"][unit("lib")], list(map(unit, ("annotation", "api", "internal"))))
        self.assertEqual(report["unresolved"], [[unit("lib"), "no trusted JAR for demo:local:1"]])
        self.write("shop/api/build.gradle", "dependencies { api 'demo:lib:1' }")
        self.write(
            "shop/app/build.gradle", "dependencies { implementation project(':lib'); api 'demo:lib:2' }"
        )
        with self.assertRaisesRegex(ValueError, "competing Gradle"):
            self.plan()

    def test_approved_poms_and_managed_version(self):
        self.modules(app=[dependency("lib")])
        path = self.home / "lib-1.pom"
        lock = self.home / "poms.json"
        path.write_text(pom("lib", dependency("api"), dependency("opt", extra="<optional>true</optional>")))

        def pin():
            lock.write_text(json.dumps({"demo:lib:1": hashlib.sha256(path.read_bytes()).hexdigest()}))

        pin()
        self.write(
            "shop/app/pom.xml",
            pom(
                "app",
                dependency("lib"),
                metadata="<dependencyManagement><dependencies>"
                + dependency("api", 2)
                + "</dependencies></dependencyManagement>",
            ),
        )
        with self.assertRaisesRegex(ValueError, "transitive"):
            java_build.plan(self.root, "shop", {}, poms=lock)
        with self.assertRaisesRegex(ValueError, "outside"):
            self.plan(poms=self.write("poms.json", lock.read_text()))
        config, report = self.plan(poms=lock, inventory={"demo:api:2": "b" * 64})
        self.assertEqual(
            report["transitive"], [dict(source=unit("app"), target="demo:api:2", via=["demo:lib:1"])]
        )
        self.assertEqual(config["libraries"], {unit("app"): {"api-2.jar": "b" * 64}})
        path.write_text(pom("other"))
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.plan(poms=lock)
        pin()
        with self.assertRaisesRegex(ValueError, "coordinates"):
            self.plan(poms=lock)

    def test_nearest_and_first_declared(self):
        self.modules(
            app=[dependency("left"), dependency("right"), dependency("direct", 3)],
            left=[dependency("direct"), dependency("leaf", 2)],
            right=[dependency("leaf")],
        )
        _, report = self.plan()
        self.assertEqual(
            [r["target"] for r in report["transitive"] if r["source"] == unit("app")], ["demo:leaf:2"]
        )
        with self.assertRaisesRegex(ValueError, "limit"):
            list(
                java_build.reachable(
                    "0",
                    {str(i): [java_build.Dependency(str(i + 1), True)] for i in range(34)},
                    {},
                    maven_build=True,
                )
            )

    @unittest.skipUnless(INSTALLED, "JDK and Java parser required")
    def test_compiler_and_refresh(self):
        self.modules(app=[dependency("mid")], mid=[dependency("leaf")], leaf=[])
        self.write(unit("app") + "/App.java", "class App { void use(){Leaf.rate();} }")
        leaf = self.write(unit("leaf") + "/Leaf.java", "public class Leaf { public static void rate() {} }")
        manifest = self.home / "plan.json"
        with closing(sqlite3.connect(":memory:")) as db:

            def calls():
                self.assertFalse(engine.index(db, self.root, java_classpath=manifest)["errors"])
                return db.execute("SELECT dst FROM edges WHERE rel='java_calls'").fetchall()

            direct, report = java_build.plan(self.root, "shop", {})
            self.assertNotIn("transitive", report)
            manifest.write_text(json.dumps(direct))
            self.assertEqual(calls(), [])
            manifest.write_text(json.dumps(self.plan()[0]))
            self.assertEqual(calls(), [("java:" + unit("leaf") + "/Leaf.java.Leaf.rate",)])
            leaf.write_text("public class Leaf {}")
            self.assertEqual(calls(), [])
