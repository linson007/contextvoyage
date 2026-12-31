"""Synthetic Java archives, scoped classpaths and Maven metadata."""

import hashlib
import json
import sqlite3
import subprocess
import unittest
from contextlib import closing
from zipfile import ZipFile

from contextvoyage import engine, graph, java_context, java_libraries, sync, web
from tests.test_enterprise_validation import Workspace
from tests.test_java import INSTALLED

UNIT = "orders/src/main/java"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Maven(Workspace):
    def test_local_property_chain_and_management(self):
        pom = """<project xmlns="http://maven.apache.org/POM/4.0.0">
<parent><groupId>demo</groupId><artifactId>parent</artifactId><version>2</version></parent>
<artifactId>consumer</artifactId>
<properties><library>rates</library><rev>${project.version}.0</rev></properties>
<dependencyManagement><dependencies>
<dependency><groupId>demo</groupId><artifactId>rates</artifactId><version>${rev}</version></dependency>
<dependency><groupId>demo</groupId><artifactId>unused</artifactId></dependency>
</dependencies></dependencyManagement>
<dependencies>
<dependency><groupId>${project.groupId}</groupId><artifactId>${library}</artifactId></dependency>
</dependencies></project>"""
        file = self.write("orders/pom.xml", pom)
        db = self.index()
        self.assertEqual(
            set(db.execute("SELECT rel,dst,line FROM edges WHERE rel IN ('depends_on','requests_version')")),
            {("depends_on", "maven:demo:rates", 10), ("requests_version", "maven:demo:rates@2.0", 10)},
        )
        file.write_text(pom.replace("<rev>${project.version}.0", "<rev>${missing}"))
        engine.index(db, self.root, code=True)
        self.assertFalse(db.execute("SELECT 1 FROM edges WHERE rel='requests_version'").fetchone())
        self.assertTrue(db.execute("SELECT 1 FROM edges WHERE rel='depends_on'").fetchone())

    def test_controls_and_cycles(self):
        start = "<project><properties><a>${b}</a><b>${a}</b></properties><dependencies>"
        row = "<dependency><groupId>acme</groupId><artifactId>lib</artifactId>{}</dependency>"
        for extra in (
            "<scope>test</scope>",
            "<scope>provided</scope>",
            "<scope>${a}</scope>",
            "<optional>${b}</optional>",
            "<type>pom</type>",
            "<classifier>tests</classifier>",
        ):
            self.assertFalse(
                list(java_context.maven("pom.xml", start + row.format(extra) + "</dependencies></project>"))
            )
        optional = start + row.format("<optional>true</optional>") + "</dependencies></project>"
        self.assertEqual(
            list(java_context.maven("pom.xml", optional)),
            [("file:pom.xml", "optional_dependency", "maven:acme:lib", 1)],
        )
        with self.assertRaises(ValueError):
            list(java_context.maven("pom.xml", "<!DOCTYPE project><project/>"))


class Archives(Workspace):
    def test_pin_paths_and_class_overlap(self):
        jar = self.home / "a.jar"
        with ZipFile(jar, "w") as z:
            z.writestr("lib/Cost.class", b"sample")
            z.writestr("lib/Cost.java", b"source")
            z.writestr("META-INF/MANIFEST.MF", b"Class-Path: b.jar\n")
            z.writestr("META-INF/versions/17/lib/Cost.class", b"version")
            z.writestr("META-INF/services/javax.annotation.processing.Processor", b"unused")
        manifest = self.home / "manifest.json"
        sha = digest(jar)
        manifest.write_text(json.dumps({UNIT: {jar.name: sha}}))
        units, _ = java_libraries.prepare(manifest, self.root, self.home)
        with ZipFile(units[UNIT][0]) as z:
            self.assertEqual(z.namelist(), ["lib/Cost.class"])
        (self.home / "link.jar").symlink_to(jar)
        (self.home / "b.jar").write_bytes(jar.read_bytes())
        for obj in (
            {UNIT: {"../a.jar": sha}},
            {UNIT: {"link.jar": sha}},
            {UNIT: {"a.jar": "0" * 64}},
            {UNIT: {"a.jar": sha, "b.jar": sha}},
            {"../src/main/java": {"a.jar": sha}},
        ):
            manifest.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):
                java_libraries.prepare(manifest, self.root, self.home)
        inside = self.write("manifest.json", json.dumps({UNIT: {jar.name: sha}}))
        with self.assertRaises(ValueError):
            java_libraries.prepare(inside, self.root, self.home)


@unittest.skipUnless(INSTALLED, "JDK and Java grammar")
class Libraries(Workspace):
    def setUp(self):
        super().setUp()
        self.source = self.write(
            UNIT + "/Use.java",
            """import lib.Cost;
class Use {
    int a() { return Cost.read(1); }
    String b() { return Cost.read("x"); }
    void c() { Cost.read(null); }
    void d() { Cost.hide(); }
    void e() { System.currentTimeMillis(); }
    void f() { Cost
        .take(new String[0]); }
    void g() { Cost.read(unknown); }
    Object h(int[] values) { return values.clone(); }
}
""",
        )
        self.jar = self.home / "rates.jar"
        self.manifest = self.home / "manifest.json"
        self.create()

    def create(self, updated=False):
        file = self.home / "Cost.java"
        file.write_text(
            """package lib;
public class Cost {
  public static int read(int value){return value;}
  public static String read(String value){return value;}
  public static Integer read(Integer value){return value;}
  private static void hide(){}
  public static <T> void take(T[] items){}
}
""".replace("return value;", "return 2;" if updated else "return value;", 1)
        )
        subprocess.run(["javac", "-proc:none", "-d", str(self.home), str(file)], check=True)
        with ZipFile(self.jar, "w") as z:
            z.write(self.home / "lib/Cost.class", "lib/Cost.class")
        self.manifest.write_text(json.dumps({UNIT: {self.jar.name: digest(self.jar)}}))

    def calls(self, db):
        return dict(db.execute("SELECT line,dst FROM edges WHERE rel='java_external_calls'"))

    def expected(self):
        prefix = "java-jar:" + digest(self.jar) + ":lib.Cost#"
        return {
            3: prefix + "read(I)I",
            4: prefix + "read(Ljava/lang/String;)Ljava/lang/String;",
            9: prefix + "take([Ljava/lang/Object;)V",
        }

    def test_scoped_compiler_evidence_and_invalidation(self):
        self.write("other/src/main/java/Use.java", self.source.read_text())
        with closing(sqlite3.connect(":memory:")) as db:

            def index():
                return engine.index(db, self.root, java_classpath=self.manifest)

            self.assertFalse(index()["errors"])
            self.assertEqual(self.calls(db), self.expected())
            self.assertEqual(index()["reindexed"], 0)
            self.assertFalse(
                db.execute(
                    "SELECT 1 FROM edges WHERE rel='java_external_calls' AND path LIKE 'other/%'"
                ).fetchone()
            )
            evidence = graph.run(db, "expand_node", node=self.expected()[3], direction="backward")["evidence"]
            self.assertEqual([(r["line"], r["provenance"]) for r in evidence], [(3, "compiler")])
            self.assertEqual(graph.unresolved_calls(db, ".java")["library_edges"], 3)
            old = self.calls(db)
            self.jar.write_bytes(b"edited")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                index()
            self.assertEqual(self.calls(db), old)
            self.create(True)
            index()
            self.assertEqual(self.calls(db), self.expected())
            self.assertNotEqual(self.calls(db), old)
            with closing(sqlite3.connect(":memory:")) as scoped:
                db.backup(scoped)
                graph.restrict(scoped, ["other"])
                self.assertNotIn("library_edges", graph.unresolved_calls(scoped, ".java"))
            engine.index(db, self.root, java_modules=True)
            self.assertFalse(self.calls(db))

    def test_inherited_receiver_and_declaring_class(self):
        source = self.home / "Port.java"
        source.write_text("""package lib;
public interface Port extends java.io.Closeable, Cost.Parent {}""")
        cost = self.home / "Cost.java"
        cost.write_text("package lib; public class Cost {public interface Parent {void send();}}")
        subprocess.run(["javac", "-proc:none", "-d", str(self.home), str(source), str(cost)], check=True)
        with ZipFile(self.jar, "w") as z:
            for name in ("lib/Port.class", "lib/Cost.class", "lib/Cost$Parent.class"):
                z.write(self.home / name, name)
        self.manifest.write_text(json.dumps({UNIT: {self.jar.name: digest(self.jar)}}))
        self.source.write_text("""class Use {
    void work(lib.Port port) throws Exception {
        port.send();
        port.close();
        port.toString();
    }
}""")
        with closing(sqlite3.connect(":memory:")) as db:
            engine.index(db, self.root, java_classpath=self.manifest)
            prefix = "java-jar:" + digest(self.jar) + ":lib."
            self.assertEqual(self.calls(db), {3: prefix + "Port#send()V", 4: prefix + "Port#close()V"})
            result = graph.run(db, "expand_node", node="java:" + UNIT + "/Use.java.Use.work")
            self.assertEqual(
                [e["declared_by"] for e in result["evidence"] if e["relation"] == "java_external_calls"],
                [prefix + "Cost$Parent#send()V", "java-platform:java.io.Closeable#close()V"],
            )

    def test_managed_refresh_from_private_sidecar(self):
        work = web.Workspace(self.home / "dashboard", demo=False)
        key = work.add(self.root, {}, java_modules=True)["key"]
        directory = work.home / (key + ".classpath")
        directory.mkdir()
        self.jar.rename(directory / self.jar.name)
        self.manifest.rename(directory / self.manifest.name)
        work.index(key, self.root)
        with closing(sqlite3.connect(work.home / (key + ".sqlite"))) as db:
            self.assertEqual(set(self.calls(db)), {3, 4, 9})
            self.assertNotIn(str(directory), str(list(db.execute("SELECT * FROM metadata"))))
            self.assertEqual(work.index(key, self.root)["reindexed"], 0)
            directory.rename(self.home / "disabled")
            work.index(key, self.root)
            self.assertFalse(self.calls(db))

    def test_sync_refresh_with_pinned_git_source(self):
        from contextvoyage import hub
        from tests.test_hub import commit

        commit(self.root / "orders", 1700000000)
        self.source.write_text("class Use {}")
        with closing(sqlite3.connect(":memory:")) as db:
            sync.refresh(db, self.root, java_classpath=self.manifest)
            self.assertEqual(self.calls(db), self.expected())
            _, rows = hub.load(hub.export(db, self.root, "orders"))
            self.assertNotIn("java-jar:", str(rows))
            sync.refresh(db, self.root, java_modules=True)
            self.assertFalse(self.calls(db))
