import importlib.util
import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from contextvoyage import engine, graph, java_build, java_libraries
from tests.test_enterprise_validation import Workspace
from tests.test_java import INSTALLED

PARENT = """<project><groupId>demo</groupId><artifactId>root</artifactId><version>1</version>
<modules><module>core</module><module>app</module></modules>
<properties><lib.version>2</lib.version></properties>
<dependencyManagement><dependencies><dependency><groupId>demo</groupId><artifactId>library</artifactId>
<version>${lib.version}</version></dependency></dependencies></dependencyManagement>
</project>"""
BASE = (
    """<project><parent><groupId>demo</groupId><artifactId>root</artifactId><version>1</version></parent>"""
)
APP = (
    BASE
    + """<artifactId>app</artifactId><dependencies>
<dependency><groupId>demo</groupId><artifactId>core</artifactId><version>${project.version}</version></dependency>
<dependency><groupId>demo</groupId><artifactId>library</artifactId></dependency>
<dependency><groupId>demo</groupId><artifactId>test</artifactId><version>2</version><scope>test</scope></dependency>
</dependencies></project>"""
)
CORE = "orders/core/src/main/java"
UNIT = "orders/app/src/main/java"


class Builds(Workspace):
    def setUp(self):
        super().setUp()
        self.write("orders/pom.xml", PARENT)
        self.write("orders/core/pom.xml", BASE + "<artifactId>core</artifactId></project>")
        self.write("orders/app/pom.xml", APP)
        self.file = self.write(CORE + "/Core.java", "public class Core { public static void rate(){} }")
        self.write(UNIT + "/App.java", "public class App { void calc(){Core.rate();} }")

    def test_inherit(self):
        config, report = java_build.plan(self.root, "orders", {"demo:library:2": "a" * 64})
        self.assertEqual(report["unresolved"], [])
        self.assertEqual(config["sources"], {UNIT: [CORE]})
        self.assertEqual(config["libraries"], {UNIT: {"library-2.jar": "a" * 64}})
        self.write("orders/app/pom.xml", APP.replace("</parent>", "<relativePath/></parent>"))
        config, report = java_build.plan(self.root, "orders", {"demo:library:2": "a" * 64})
        self.assertTrue(report["unresolved"])
        self.assertFalse(config["libraries"])
        self.write("orders/app/pom.xml", APP.replace("root", "other"))
        with self.assertRaisesRegex(ValueError, "coordinates"):
            java_build.plan(self.root, "orders", {})

    def test_invalid_paths(self):
        with self.assertRaises(ValueError):
            java_libraries.source_plan({CORE: ["unrelated/src/main/java"]})
        self.write("orders/pom.xml", PARENT.replace("<module>core", "<module>../elsewhere"))
        with self.assertRaises(ValueError):
            java_build.plan(self.root, "orders", {})
        with self.assertRaises(ValueError):
            java_build.plan(self.root, "../", {})

    def test_applied_script_and_dynamic_include(self):
        self.write("cart/settings.gradle", "include ':app'\ninclude ':core'\ninclude dynamicName")
        self.write("cart/app/build.gradle", "apply from: 'dependencies.gradle'")
        self.write(
            "cart/app/dependencies.gradle",
            """dependencies {
          implementation(project(path: ':core'))
          if (false) {
             implementation 'demo:wrong:1'
          }
        }""",
        )
        for module in ("core", "app"):
            self.write("cart/" + module + "/src/main/java/Example.java", "")
        config, report = java_build.plan(self.root, "cart", {})
        self.assertEqual(config["sources"], {"cart/app/src/main/java": ["cart/core/src/main/java"]})
        self.assertEqual(report["unresolved"], [[".", "dynamic Gradle include skipped"]])

    def test_gradle(self):
        self.write("cart/settings.gradle.kts", 'include(":core", ":app")')
        self.write(
            "cart/gradle/libs.versions.toml",
            '''[versions]
lib = "2"
[libraries]
data-client = {module = "demo:client", version.ref="lib"}
unused = "demo:unused:7"''',
        )
        self.write(
            "cart/app/build.gradle.kts",
            """dependencies {
          implementation(project(":core"))
          api(libs.data.client)
          testImplementation("unused:tests:2")
          implementation("no:dynamic:$release")
          /* implementation("no:comment:1") */
          compileOnly 'demo:base:9'
        }""",
        )
        self.write("cart/core/src/main/java/Core.java", "")
        self.write("cart/app/src/main/java/App.java", "")
        config, report = java_build.plan(
            self.root, "cart", {"demo:client:2": "a" * 64, "demo:base:9": "b" * 64}
        )
        self.assertEqual(config["sources"], {"cart/app/src/main/java": ["cart/core/src/main/java"]})
        expected = {"base-9.jar"}
        if importlib.util.find_spec("tomllib") or importlib.util.find_spec("tomli"):
            expected.add("client-2.jar")
            self.assertEqual(len(report["unresolved"]), 1)
        else:
            self.assertEqual(len(report["unresolved"]), 3)
        self.assertEqual(set(config["libraries"]["cart/app/src/main/java"]), expected)

    def test_gradle_without_toml_preserves_literals(self):
        self.write("cart/gradle/libs.versions.toml", '[libraries]\nlib = "demo:lib:1"')
        self.write(
            "cart/build.gradle",
            """dependencies {
            api(libs.lib)
            implementation 'demo:core:2'
        }""",
        )
        self.write("cart/src/main/java/App.java", "")
        with patch.dict("sys.modules", {"tomllib": None, "tomli": None}):
            config, report = java_build.plan(
                self.root, "cart", {"demo:core:2": "a" * 64, "demo:lib:1": "b" * 64}
            )
        self.assertEqual(config["libraries"], {"cart/src/main/java": {"core-2.jar": "a" * 64}})
        self.assertIn([".", "Gradle version catalog requires Python 3.11+ or tomli"], report["unresolved"])
        self.assertEqual(len(report["unresolved"]), 2)

    @unittest.skipUnless(INSTALLED, "JDK and Java parser required")
    def test_plan_refresh_and_direction(self):
        self.write(CORE + "/Invalid.java", "class Invalid { void run(App app) {app.calc();} }")
        manifest = self.home / "manifest.json"
        with (
            patch("sys.argv", ["plan", str(self.root), "orders", "--output", str(manifest)]),
            patch("builtins.print"),
        ):
            java_build.main()
            with self.assertRaises(FileExistsError):
                java_build.main()
        self.assertEqual(json.loads(manifest.read_bytes())["sources"], {UNIT: [CORE]})
        with closing(sqlite3.connect(":memory:")) as db:

            def refresh():
                return engine.index(db, self.root, java_classpath=manifest)

            self.assertFalse(refresh()["errors"])
            calls = "SELECT dst FROM edges WHERE rel='java_calls'"
            self.assertEqual(db.execute(calls).fetchall(), [("java:" + CORE + "/Core.java.Core.rate",)])
            self.assertEqual(refresh()["reindexed"], 0)
            self.file.write_text("public class Core {}")
            refresh()
            self.assertEqual(db.execute(calls).fetchall(), [])

    @unittest.skipUnless(INSTALLED, "JDK and Java parser required")
    def test_dispatch(self):
        path = UNIT + "/Dispatch.java"
        self.write(
            path,
            """interface Rate {default int rate(){return 0;} }
class Parent { public int rate(){return 1;} }
class Inherit extends Parent implements Rate {}
class Direct implements Rate { public int rate(){return 2;} }
class Unrelated { public int rate(){return 3;} }
class Dispatch {int use(Rate rate){ return rate.rate(); }}""",
        )
        with closing(sqlite3.connect(":memory:")) as db:
            engine.index(db, self.root, java_modules=True)
            prefix = "java:" + path + "."
            row = graph.run(db, "expand_node", node=prefix + "Dispatch.use", direction="forward")["evidence"][
                0
            ]
            self.assertEqual(row["target"], prefix + "Rate.rate")
            self.assertEqual(row["dispatch_candidates"], [prefix + "Direct.rate", prefix + "Parent.rate"])
            self.assertEqual(row["dispatch_confidence"]["score"], 2)
            self.assertEqual(row["confidence"]["score"], 4)
