"""Spring Batch configurations and read-only file lineage with synthetic inputs."""

import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing

from contextvoyage import batch_catalog, engine, graph, pr_report, review, web
from tests.test_enterprise import Workspace
from tests.test_hub import commit

JAVA_PARSER = importlib.util.find_spec("tree_sitter_java") and importlib.util.find_spec("tree_sitter")
NS = 'xmlns="http://www.springframework.org/schema/beans" xmlns:b="http://www.springframework.org/schema/batch"'
JAVA_PATH = "orders/src/main/java/ExportConfig.java"
XML_PATH = "finance/Import.xml"
JAVA = """package shop;
import org.springframework.batch.core.Job;
@Configuration class ExportConfig {
 @Autowired JobLauncher launcher;
 @Qualifier("exportJob") Job job;
 @Scheduled(cron="0 0 2 * * *", zone="UTC")
 void start() { launcher.run(job, params); }
 @Bean Job exportJob() {
    return new JobBuilder("nightlyOrders", repo)
        .start(exportStep()).next(uploadStep()).build();
 }
 @Bean Step exportStep() {
    return new StepBuilder("writeOrders", repo)
        .<Order,Order>chunk(100, tx)
        .reader(reader())
        .writer(writer())
        .build();
 }
 @Bean FlatFileItemWriter<Order> writer(){
   return new FlatFileItemWriterBuilder<Order>().name("csv")
      .resource(new FileSystemResource("orders.csv"))
      .delimited().names("id","amount").build();
 }
 @Bean JdbcCursorItemReader<Order> reader(){
    return new JdbcCursorItemReaderBuilder<Order>().sql("select * from orders").build();
 }
 @Bean Step uploadStep() {
    return new StepBuilder("upload",repo).tasklet(upload(),tx).build();
 }
 @Bean Tasklet upload() {
    return (contrib,ctx)-> {
      S3Client client = S3Client.create();
      client.putObject(PutObjectRequest.builder().bucket("reports").key("orders.csv").build(),RequestBody.fromFile(Path.of("orders.csv")));
      return RepeatStatus.FINISHED;
    };
 }
}
"""
XML = """<beans xmlns="http://www.springframework.org/schema/beans"
 xmlns:b="http://www.springframework.org/schema/batch">
 <b:job id="importOrders">
   <b:step id="fetch" next="notify">
     <b:tasklet><b:chunk reader="input" writer="database" commit-interval="50"/></b:tasklet>
   </b:step>
   <b:step id="notify"><b:tasklet ref="notifyOps"/></b:step>
 </b:job>
 <bean id="input" class="org.springframework.batch.item.file.FlatFileItemReader">
   <property name="resource" value="s3://reports/orders.csv"/>
 </bean>
 <bean id="database" class="org.springframework.batch.item.database.JdbcBatchItemWriter">
   <property name="sql" value="INSERT INTO orders (id) VALUES (?)"/>
 </bean>
 <bean id="notifyOps" class="shop.Notify"/>
</beans>"""


class BatchXML(Workspace):
    def test_namespaces_transitions_tables_and_citations(self):
        self.write({XML_PATH: XML})
        engine.index(self.db, self.root, code=True)
        job = graph.run(self.db, "list_batches")["items"][0]
        self.assertEqual(job["name"], "importOrders")
        trail = job["evidence"][0]["trail"]
        for role, value in (
            ("First step", "fetch"),
            ("Chunk size", "50"),
            ("Import", "s3://reports/orders.csv"),
            ("Transition", "fetch → notify"),
            ("Tasklet", "notifyOps"),
            ("Writes table", "~finance/orders"),
        ):
            self.assertIn((role, value), [(r["role"], r["symbol"]) for r in trail])
        for row in trail:
            source = graph.run(
                self.db, "file_at", path=row["path"], revision_id=row["digest"], line=row["line"], count=1
            )
            self.assertEqual(source["untrusted_lines"], [XML.splitlines()[row["line"] - 1]])
        self.assertTrue(self.linked(job["node"], "xml:finance/Import.xml#input"))
        self.assertFalse(self.edges("reads_table"))
        self.assertFalse(graph.run(self.db, "list_batches", status="unresolved")["items"])

    def test_anonymous_xml_split_branches_have_separate_local_steps(self):
        self.index(
            {
                "shop/daily.xml": f"""<beans {NS}>
        <b:job id="daily">
          <b:split id="publish" next="audit">
            <b:flow><b:step id="prepare" next="send"/><b:step id="send"><b:tasklet ref="deliver"/></b:step></b:flow>
            <b:flow><b:step id="prepare" next="archive"/><b:step id="archive"><b:tasklet ref="store"/></b:step></b:flow>
          </b:split>
          <b:step id="audit"><b:tasklet ref="record"/></b:step>
        </b:job>
        <bean id="deliver" class="shop.Deliver"/>
        <bean id="store" class="shop.Store"/>
        <bean id="record" class="shop.Record"/>
        </beans>"""
            }
        )
        job = graph.run(self.db, "list_batches")["items"][0]
        self.assertEqual(len(self.edges("declares_flow")), 3)
        trail = job["evidence"][0]["trail"]
        self.assertFalse(job["evidence"][0]["unresolved"])
        self.assertEqual(len({t["node"] for t in trail if t["symbol"] == "prepare"}), 2)
        self.assertEqual(
            {t["symbol"] for t in trail if t["relation"] == "batch_transition"},
            {"prepare → send", "prepare → archive", "publish → audit"},
        )
        self.assertEqual(
            {t["symbol"] for t in trail if t["relation"] == "uses_tasklet"}, {"deliver", "store", "record"}
        )

    def test_xml_decision_and_listener_refs_preserve_wildcard_outcomes(self):
        self.index(
            {
                "shop/sync.xml": f"""<beans {NS}>
          <b:job id="sync">
            <b:step id="download" next="check"/>
            <b:decision id="check" decider="route">
              <b:next on="VALID" to="publish"/>
              <b:fail on="*"/>
            </b:decision>
            <b:step id="publish"><b:listeners><b:listener ref="audit"/></b:listeners></b:step>
          </b:job>
          <bean id="route" class="shop.Route"/>
          <bean id="audit" class="shop.Metrics"/>
        </beans>"""
            }
        )
        job = graph.run(self.db, "list_batches")["items"][0]["evidence"][0]
        self.assertFalse(job["unresolved"])
        trail = {(r["role"], r["symbol"]) for r in job["trail"]}
        self.assertIn(("Decider", "route"), trail)
        self.assertIn(("Listener", "audit"), trail)
        self.assertIn(("Transition", "check → publish [VALID]"), trail)
        self.assertIn(("Outcome", "check fail *"), trail)

    def test_parent_step_inline_reader_and_branching(self):
        self.index(
            {
                "shop/parent.xml": f"""<beans {NS}>
        <b:step id="base" abstract="true"><b:tasklet><b:chunk commit-interval="2">
          <b:reader><bean class="org.springframework.batch.item.file.FlatFileItemReader">
            <property name="resource"><bean class="org.springframework.core.io.FileSystemResource">
              <constructor-arg value="in/weekly.csv"/>
            </bean></property>
          </bean></b:reader>
        </b:chunk></b:tasklet></b:step>
        </beans>""",
                "shop/jobs.xml": """<job xmlns="https://www.springframework.org/schema/batch" id="weekly">
        <step id="prepare" parent="base">
          <next on="FAILED" to="rollback"/><next on="*" to="publish"/>
        </step>
        <step id="publish"><tasklet ref="deliver"/></step>
        <step id="rollback"><tasklet ref="restore"/></step>
        </job>""",
            }
        )
        job = graph.run(self.db, "list_batches")["items"][0]
        self.assertEqual(len(self.edges("conditional_step")), 2)
        self.assertFalse(self.edges("next_step"))
        self.assertIn("prepare → rollback [FAILED]", str(job))
        self.assertIn("prepare → publish [*]", str(job))
        self.assertIn("in/weekly.csv", str(job))
        self.assertTrue(job["evidence"][0]["unresolved"])
        self.assertEqual(len(self.edges("starts_step")), 1)

    def test_cross_file_unique_bean_and_incremental_deletion(self):
        bean = f'<beans {NS}><bean id="input" class="example.MyItemReader"/></beans>'
        self.index(
            {
                "shop/jobs.xml": XML.replace('id="input"', 'id="other"'),
                "shop/reader.xml": bean,
                "shop/src/test/resources/mock.xml": bean,
                "sibling/reader.xml": bean,
            }
        )
        self.assertTrue(any(dst == "xml:shop/reader.xml#input" for _, _, dst in self.edges("uses_reader")))
        self.index({"shop/duplicate.xml": bean})
        self.assertTrue(all(dst.startswith("unresolved:") for _, _, dst in self.edges("uses_reader")))
        (self.root / "shop/duplicate.xml").unlink()
        self.index()
        self.assertTrue(any(dst == "xml:shop/reader.xml#input" for _, _, dst in self.edges("uses_reader")))
        (self.root / "shop/reader.xml").unlink()
        self.index()
        self.assertNotIn("shop/reader.xml", str(graph.run(self.db, "list_batches")))
        with closing(sqlite3.connect(":memory:")) as fresh:
            engine.index(fresh, self.root)
            for table in ("bindings", "edges", "words"):
                self.assertEqual(
                    sorted(fresh.execute("SELECT * FROM " + table)),
                    sorted(self.db.execute("SELECT * FROM " + table)),
                )

    def test_xml_parent_fallback_is_unique_scoped_and_local_first(self):
        child = "shop/jobs/src/main/resources/jobs.xml"
        parent = "shop/common/src/main/resources/template.xml"
        duplicate = "shop/legacy/src/main/resources/template.xml"
        local = "shop/jobs/src/main/resources/template.xml"
        template = f"""<beans {NS}>
          <b:step id="base" abstract="true"><b:tasklet><b:chunk commit-interval="20"/></b:tasklet></b:step>
          <bean id="sink" class="example.StockItemWriter"/>
        </beans>"""
        self.index(
            {
                child: f"""<beans {NS}><b:job id="daily">
                  <b:step id="send" parent="base"><b:tasklet><b:chunk writer="sink"/></b:tasklet></b:step>
                </b:job></beans>""",
                parent: template,
                "other/common/src/main/resources/template.xml": template,
                "shop/common/src/test/resources/template.xml": template,
                "shop/common/src/testFixtures/resources/template.xml": template,
            }
        )

        def target(relation):
            [(src, _, dst)] = self.edges(relation)
            self.assertEqual(src, "step:" + child + "#daily/send")
            return dst

        self.assertEqual(target("uses_parent"), "step:" + parent + "#base")
        self.assertTrue(target("uses_writer").startswith("unresolved:"))
        trail = graph.run(self.db, "list_batches")["items"][0]["evidence"][0]["trail"]
        self.assertIn(("20", parent, 2), [(r["symbol"], r["path"], r["line"]) for r in trail])
        self.index({duplicate: template})
        self.assertTrue(target("uses_parent").startswith("unresolved:"))
        self.index({local: template})
        self.assertEqual(target("uses_parent"), "step:" + local + "#base")
        for path in (duplicate, local):
            (self.root / path).unlink()
        self.index()
        self.assertEqual(target("uses_parent"), "step:" + parent + "#base")
        graph.restrict(self.db, ["shop/jobs"])
        self.assertFalse(self.edges("uses_parent"))
        self.assertNotIn(parent, str(graph.run(self.db, "list_batches")))

    def test_legacy_beans_and_aliases(self):
        self.index(
            {
                "shop/legacy.xml": f"""<beans {NS} xmlns:p="http://www.springframework.org/schema/p">
        <bean id="reconcile" class="org.springframework.batch.core.job.SimpleJob">
          <property name="steps"><list><ref bean="import"/><ref bean="export"/></list></property>
        </bean>
        <bean id="import" class="org.springframework.batch.core.step.tasklet.TaskletStep" p:tasklet-ref="work"/>
        <bean id="export" class="org.springframework.batch.core.step.factory.SimpleStepFactoryBean">
          <property name="itemWriter" ref="sink"/>
        </bean>
        <bean id="writer" class="org.springframework.batch.item.file.FlatFileItemWriter" p:resource="stock.csv"/>
        <alias name="writer" alias="sink"/>
        </beans>"""
            }
        )
        self.assertIn("stock.csv", str(graph.run(self.db, "list_batches")))
        self.assertIn(
            ("step:shop/legacy.xml#export", "uses_writer", "xml:shop/legacy.xml#writer"),
            self.edges("uses_writer"),
        )

    def test_safe_xml_no_dtd_no_foreign_jobs_or_credentials(self):
        external = f"""<!DOCTYPE beans [<!ENTITY ref SYSTEM "file:///never-read">]><beans {NS}><b:job id="test"/></beans>"""
        for source in [
            external,
            XML[:125],
            f"<beans {NS}>" + ("<beans>" * 99) + ("</beans>" * 99) + "</beans>",
        ]:
            parsed = engine.parse_file("a.xml", source.encode())
            self.assertEqual(parsed.error, "ValueError")
            self.assertFalse(parsed.edges or parsed.ports)
        self.index(
            {
                "shop/foreign.xml": f'<beans {NS}><job id="unrelated"><step id="fake"/></job></beans>',
                "shop/jobs.xml": XML.replace(
                    "s3://reports/orders.csv", "sftp://username:secret@example.test/file.csv?code=secret"
                ),
            }
        )
        self.assertEqual(graph.run(self.db, "list_batches")["total"], 1)
        self.assertEqual(graph.run(self.db, "list_batches", section="files")["total"], 0)
        self.assertEqual(graph.run(self.db, "list_batches", status="unresolved")["total"], 1)
        for table in ("edges", "bindings", "excerpts", "words"):
            self.assertNotIn("secret", str(list(self.db.execute("SELECT * FROM " + table))))

    def test_unknown_resource_does_not_claim_removal(self):
        self.index({XML_PATH: XML})
        facts = review.facts(self.db, XML_PATH)
        self.index({XML_PATH: XML.replace("s3://reports/orders.csv", "#{jobParameters['input']}")})
        self.assertFalse(list(review.candidates(facts, review.facts(self.db, XML_PATH))))

    def test_qualified_exchange_and_same_basename_controls(self):
        self.index(
            {
                "finance/import.xml": XML,
                "producer/export.xml": XML.replace("FlatFileItemReader", "FlatFileItemWriter"),
                "isolated/other.xml": XML.replace("s3://reports/", "s3://other/"),
                "first/local.xml": XML.replace("s3://reports/", "").replace(
                    "FlatFileItemReader", "FlatFileItemWriter"
                ),
                "second/local.xml": XML.replace("s3://reports/", ""),
            }
        )
        self.assertEqual(graph.run(self.db, "dependency_map", kind="artifact")["total"], 1)
        files = graph.run(self.db, "list_batches", section="files")
        self.assertEqual(files["total"], 4)
        self.assertEqual(sorted(r["total"] for r in files["items"]), [1, 1, 1, 2])
        graph.restrict(self.db, ["finance"])
        self.assertEqual(graph.run(self.db, "dependency_map", kind="artifact")["total"], 0)
        restricted = graph.run(self.db, "list_batches", section="files")
        self.assertEqual(restricted["total"], 1)
        self.assertNotIn("producer", str(restricted))

    def test_nested_grants_do_not_disclose_the_other_definition(self):
        self.index(
            {
                "shop/open/job.xml": XML.replace('id="input"', 'id="other"'),
                "shop/hidden/reader.xml": f'<beans {NS}><bean id="input" class="internal.SecretItemReader"/></beans>',
            }
        )
        self.assertIn("SecretItemReader", str(graph.run(self.db, "list_batches")))
        graph.restrict(self.db, ["shop/open"])
        for result in (
            graph.run(self.db, "list_batches"),
            graph.run(self.db, "expand_node", node="step:shop/open/job.xml#importOrders/fetch"),
            graph.run(self.db, "analyze_impact", intent="input"),
        ):
            self.assertNotIn("hidden", str(result))
            self.assertNotIn("SecretItemReader", str(result))

    def test_cli_mcp_filters_generation_and_pagination(self):
        self.index({"shop/first.xml": XML, "other/second.xml": XML, "shop/src/test/resources/third.xml": XML})
        page = graph.run(self.db, "list_batches", limit=1)
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["next_offset"], 1)
        self.assertEqual(graph.run(self.db, "list_batches", tests="include")["total"], 3)
        self.assertEqual(graph.run(self.db, "list_batches", service="shop", query="orders.csv")["total"], 1)
        for args in (dict(limit=0), dict(limit=26), dict(section="bad"), dict(tests=True), dict(offset=-1)):
            with self.assertRaises(ValueError):
                graph.run(self.db, "list_batches", **args)
        with self.assertRaises(ValueError):
            graph.run(self.db, "list_batches", expected_generation="wrong")
        request = dict(
            jsonrpc="2.0",
            id=1,
            method="tools/call",
            params=dict(name="list_batches", arguments={"section": "jobs"}),
        )
        self.assertIn("importOrders", str(engine.dispatch(self.db, request)))
        self.assertNotIn("importOrders", str(engine.dispatch(self.db, request, granted_tools=["list_files"])))
        path = self.home / "index.sqlite"
        with closing(sqlite3.connect(path)) as out:
            self.db.backup(out)
        data = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-m",
                    "contextvoyage",
                    "--db",
                    str(path),
                    "list_batches",
                    "--section",
                    "jobs",
                    "--query",
                    "importOrders",
                ]
            )
        )
        self.assertEqual(data["items"], graph.run(self.db, "list_batches")["items"])

    def test_observations_are_separate_from_jobs(self):
        record = dict(
            source="service:orders",
            relation="observed_run",
            target="run:orders/nightly",
            environment="qa",
            observed_at="2026-12-01T02:00:00Z",
            status="COMPLETED",
            duration_ms=2000,
        )
        self.index({"orders/run.contextvoyage.jsonl": record})
        self.assertEqual(graph.run(self.db, "list_batches")["total"], 0)
        self.assertEqual(
            graph.run(self.db, "list_batches", section="runs")["items"][0]["evidence"][0]["duration_ms"], 2000
        )
        self.assertEqual(
            graph.run(self.db, "expand_node", node=record["target"])["evidence"][0]["status"], "COMPLETED"
        )
        for extra in (
            dict(status="invalid"),
            dict(duration_ms=True),
            dict(target="run:others/nightly"),
            dict(duration_ms=-2),
            dict(observed_at="2026-01-01"),
            dict(parameters="password"),
        ):
            self.assertTrue(
                engine.parse_file("run.contextvoyage.jsonl", json.dumps({**record, **extra}).encode()).error
            )

    def test_xml_encoding_and_kubernetes(self):
        self.assertTrue(engine.parse_file("jobs.xml", XML.encode("utf-16")).edges)
        if not importlib.util.find_spec("yaml"):
            self.skipTest("PyYAML")
        self.index(
            {
                "ops/k8s/stock.yaml": """apiVersion: batch/v1
kind: CronJob
metadata: {name: stock}
spec:
  schedule: "15 3 * * *"
  timeZone: Etc/UTC
  suspend: true
  jobTemplate: {}
"""
            }
        )
        schedules = graph.run(self.db, "list_batches", section="schedules")
        self.assertIn("cron 15 3 * * * · Etc/UTC", str(schedules))
        self.assertIn("Suspended", str(schedules))
        self.assertEqual(graph.run(self.db, "list_batches")["total"], 0)


@unittest.skipUnless(JAVA_PARSER, "Java grammar")
class BatchJava(Workspace):
    def test_job_decider_and_exports_from_a_completion_listener(self):
        self.index(
            {
                JAVA_PATH: """import org.springframework.batch.core.Job;
          class Reports {
            @Bean Job billing(Step prepare, Step archive, Step audit, JobExecutionDecider policy,
                              JobExecutionListener finish) {
              return new JobBuilder("billing",repo)
                .start(prepare).next(policy).on("APPROVED").to(archive)
                .from(policy).on("*").to(audit).end().listener(finish).build();
            }
            @Bean JobExecutionDecider policy(){ return (job,step)->decision; }
            @Bean Step prepare(){ return new StepBuilder("prepare", repo).tasklet((s,c)->done,tx).build(); }
            @Bean Step archive(){ return new StepBuilder("archive", repo).tasklet((s,c)->done,tx).build(); }
            @Bean Step audit(){ return new StepBuilder("audit", repo).tasklet((s,c)->done,tx).build(); }
          }""",
                "orders/src/main/java/Notice.java": """@Component("finish")
          class Notice implements JobExecutionListener {
            AmazonS3 storage;
            public void afterJob(JobExecution execution) { storage.putObject("reports","done.txt","done"); }
          }""",
                "auditor/input.contextvoyage.jsonl": '{"source":"service:auditor","relation":"declared_import","target":"artifact:s3://reports/done.txt"}',
            }
        )
        job = graph.run(self.db, "list_batches")["items"][0]
        site = job["evidence"][0]
        self.assertFalse(site["unresolved"])
        self.assertIn(("Decider", "Reports.policy"), [(r["role"], r["symbol"]) for r in site["trail"]])
        self.assertIn("policy → archive [APPROVED]", str(site))
        self.assertIn("policy → audit [*]", str(site))
        self.assertIn("done.txt", str(site))
        exports = graph.run(self.db, "list_batches", section="exports", query="billing")
        self.assertEqual(exports["total"], 1)
        self.assertIn("Notice.afterJob", str(exports))
        impact = graph.run(self.db, "impact_summary", node=job["node"])
        self.assertEqual([r["service"] for r in impact["groups"]], ["auditor"])
        self.assertIn("Notice.afterJob", str(impact["groups"][0]["evidence"][0]["chain"]))

    def test_java_split_converges_after_each_parallel_flow(self):
        self.index(
            {
                JAVA_PATH: """import org.springframework.batch.core.Job;
        class Reports {
          @Bean Job publish(Flow inventory, Flow price, Flow delivery, Step audit) {
            return new JobBuilder("publish", repo).start(inventory).split(executor)
                .add(price, delivery).next(audit).end().build();
          }
          @Bean Flow inventory(){ return new FlowBuilder<SimpleFlow>("inventory").start(load()).build(); }
          @Bean Flow price(){ return new FlowBuilder<SimpleFlow>("price").start(priceStep()).build(); }
          @Bean Flow delivery(){ return new FlowBuilder<SimpleFlow>("delivery").start(ship()).build(); }
          @Bean Step load(){ return new StepBuilder("load", repo).tasklet((s,c)->done, tx).build(); }
          @Bean Step priceStep(){ return new StepBuilder("priceStep", repo).tasklet((s,c)->done, tx).build(); }
          @Bean Step ship(){ return new StepBuilder("ship", repo).tasklet((s,c)->done, tx).build(); }
          @Bean Step audit(){ return new StepBuilder("audit", repo).tasklet((s,c)->done, tx).build(); }
        }"""
            }
        )
        job = graph.run(self.db, "list_batches")["items"][0]
        trail = job["evidence"][0]["trail"]
        self.assertFalse(job["evidence"][0]["unresolved"])
        self.assertEqual(
            {t["symbol"] for t in trail if t["relation"] == "batch_transition"},
            {"inventory → audit", "price → audit", "delivery → audit"},
        )
        self.assertEqual(
            {t["symbol"] for t in trail if t["role"] in ("Flow", "First flow")},
            {"inventory", "price", "delivery"},
        )

    def test_boot_to_batch_to_file_to_other_service(self):
        self.index({JAVA_PATH: JAVA, XML_PATH: XML})
        job = graph.run(self.db, "list_batches", service="orders")["items"][0]
        self.assertEqual(job["name"], "nightlyOrders")
        site = job["evidence"][0]
        self.assertFalse(site["unresolved"])
        trail = site["trail"]
        self.assertEqual(
            [r["symbol"] for r in trail if r["relation"] in ("starts_step", "includes_step")],
            ["writeOrders", "upload"],
        )
        self.assertIn("cron 0 0 2 * * * · UTC", str(trail))
        self.assertIn("1 id", str(trail))
        self.assertIn("~orders/orders", str(trail))
        target = "artifact:s3://reports/orders.csv"
        for seed in (job["node"], "table:~orders/orders", "artifact:local:orders#orders.csv", target):
            impact = graph.run(self.db, "impact_summary", node=seed)
            self.assertEqual(
                [r["service"] for r in impact["groups"] if r["service"] == "finance"], ["finance"]
            )
        path = graph.run(
            self.db,
            "find_path",
            node=next(iter(self.edges("schedules")))[0],
            end="xml:finance/Import.xml#input",
            direction="forward",
            depth=10,
        )
        self.assertTrue(path["path_found"])
        launch = next(row for row in path["evidence"] if row["relation"] == "launches_job")
        self.assertEqual(launch["definition"]["line"], 9)
        self.assertEqual(launch["definition"]["path"], JAVA_PATH)
        self.assertEqual(graph.run(self.db, "dependency_map", kind="artifact")["total"], 1)

    def test_java_factories_qualifiers_conditions_and_dynamic_resource(self):
        self.index(
            {
                "app/Steps.java": """import org.springframework.batch.core.Step;
        @Configuration class Steps {
          StepBuilderFactory steps;
          @Bean(name="extract") Step load(@Qualifier("out") ItemWriter<Order> writer){
            return steps.get("load").<Order,Order>chunk(10).writer(writer).build();
          }
          @Bean("out") @StepScope ItemWriter<Order> writer() {
            FlatFileItemWriter<Order> x = new FlatFileItemWriter<>();
            x.setResource(new FileSystemResource(input()));
            return x;
          }
        }""",
                "app/Jobs.java": """import org.springframework.batch.core.Job;
        @Configuration class Jobs {
          JobBuilderFactory jobs;
          @Bean Job export(@Qualifier("extract") Step input, Step fallback) {
            return jobs.get("download").start(input).on("FAILED").to(fallback)
                .from(input).on("*").end().end().build();
          }
          @Bean Step fallback(){ return new StepBuilder("recover",repo).tasklet(task,tx).build(); }
        }""",
                "app/Controller.java": """class Controller {
          JobLauncher runner;
          @PostMapping("/export") void run(@Qualifier("export") Job injection) {
            runner.run(injection, params);
          }
        }""",
            }
        )
        job = graph.run(self.db, "list_batches")["items"][0]
        self.assertEqual(job["name"], "download")
        self.assertIn("HTTP", str(job))
        self.assertIn("Steps.writer", str(job))
        self.assertIn("FAILED", str(job))
        self.assertIn("conditional_step", {r for _, r, _ in self.edges("conditional_step")})
        self.assertTrue(job["evidence"][0]["unresolved"])
        self.assertTrue(self.linked("route:POST /export", job["node"]))
        self.assertEqual(len(self.edges("writes_artifact")), 1)
        self.assertTrue(next(iter(self.edges("writes_artifact")))[2].startswith("unresolved:"))
        self.assertFalse(self.edges("reads_artifact"))

    def test_mixed_java_xml_launcher_and_component(self):
        self.index(
            {
                "shop/src/main/resources/job.xml": f"""<beans {NS} xmlns:t="http://www.springframework.org/schema/task">
        <b:job id="stock"><b:step id="copy"><b:tasklet ref="copyTasklet"/></b:step></b:job>
        <bean id="entry" class="shop.Kickoff"/>
        <t:scheduled-tasks><t:scheduled ref="entry" method="launch" fixed-delay="1000"/></t:scheduled-tasks>
        </beans>""",
                "shop/src/main/java/shop/Kickoff.java": """package shop;
           class Kickoff {
              JobLauncher runner;
              Job stock;
              void launch() { runner.run(stock, params); }
           }
           @Component("copyTasklet") class Copy implements Tasklet {
              public RepeatStatus execute(StepContribution s,ChunkContext c) {
                Files.writeString(Path.of("reports/report.json"), "test");
                return RepeatStatus.FINISHED;
              }
           }""",
            }
        )
        trail = graph.run(self.db, "list_batches")["items"][0]["evidence"][0]["trail"]
        self.assertIn("fixed-delay 1000", str(trail))
        self.assertIn("reports/report.json", str(trail))
        self.assertTrue(
            self.linked(
                "job:shop/src/main/resources/job.xml#stock",
                "java:shop/src/main/java/shop/Kickoff.java.Copy.execute",
            )
        )

    def test_spring_batch_6_and_job_operator(self):
        self.index(
            {
                "svc/Config.java": """import org.springframework.batch.core.job.Job;
           class Config {
              JobOperator operator;
              @Scheduled(fixedRate=5_000L) void launch() { operator.start("cleanup",params); }
              @Bean Job cleanup(JobRepository repo, Step step) { return new JobBuilder(repo).start(step).build(); }
              @Bean Step step(JobRepository repo) { return new StepBuilder(repo).tasklet(action,tx).build(); }
           }"""
            }
        )
        result = graph.run(self.db, "list_batches")
        self.assertEqual(result["items"][0]["name"], "cleanup")
        self.assertIn("fixedRate 5000", str(result))
        self.assertEqual(len(self.edges("launches_job")), 1)

    def test_unrelated_calls_and_comment_controls(self):
        self.index(
            {
                "tools/Pipeline.java": """import other.JobBuilder;
            import other.JobLauncher;
            import other.Scheduled;
            import other.Files;
            class Pipeline {
              JobLauncher task;
              @Scheduled(cron="0 0 2 * * *") void run() { task.run(job,p); Files.writeString("fake.csv", "data"); }
              @Bean Job job() { return new JobBuilder("other", repo).start(step()).build(); }
              // new StepBuilder("bad").tasklet(x).build();
              void write() { queue.writer(writer).build(); queue.putObject("wrong", "bucket"); }
            }"""
            }
        )
        self.assertFalse(
            self.edges("writes_artifact", "declares_step", "declares_job", "schedules", "launches_job")
        )

    def test_standalone_exporters_and_nonliteral_transfers(self):
        self.index(
            {
                "shop/FilesController.java": """class FilesController {
          AmazonS3 store;
          ChannelSftp sftp;
          @GetMapping("/report") void export() {
            Files.write(Path.of("report.xlsx"),bytes);
            store.putObject("reports","daily/report.xlsx",new File("report.xlsx"));
            sftp.put("report.xlsx","report.xlsx");
            Files.readString(Path.of("in.csv"));
            new FileOutputStream(new File("results.pdf"));
          }
        }"""
            }
        )
        self.assertEqual(graph.run(self.db, "list_batches")["total"], 0)
        self.assertEqual(graph.run(self.db, "list_batches", section="exports")["total"], 4)
        self.assertEqual(
            graph.run(self.db, "list_batches", section="exports", status="unresolved")["total"], 1
        )
        self.assertEqual(
            {d for _, _, d in self.edges("reads_artifact")},
            {"artifact:local:shop#report.xlsx", "artifact:local:shop#in.csv"},
        )
        self.assertIn(
            "artifact:s3://reports/daily/report.xlsx", {d for _, _, d in self.edges("writes_artifact")}
        )

    def test_update_xml_reader_and_schema_change(self):
        self.index({JAVA_PATH: JAVA, XML_PATH: XML})
        before = review.facts(self.db, JAVA_PATH)
        self.index({JAVA_PATH: JAVA.replace('"id","amount"', '"id","subtotal"')})
        changed = [category for category, *_ in review.candidates(before, review.facts(self.db, JAVA_PATH))]
        self.assertCountEqual(changed, ["removed_artifact_field", "added_artifact_field"])
        self.index({XML_PATH: XML.replace("s3://reports/orders.csv", "s3://reports/other.csv")})
        self.assertEqual(graph.run(self.db, "dependency_map", kind="artifact")["total"], 0)

    def test_review_workflow_and_batch_test_candidates(self):
        self.index(
            {
                JAVA_PATH: JAVA,
                XML_PATH: XML,
                "orders/src/test/java/IntegrationTest.java": """@SpringBatchTest
            @ContextConfiguration(classes=ExportConfig.class)
            class IntegrationTest { @Test void integrates() {} }""",
            }
        )
        impact = graph.run(self.db, "impact_summary", paths=[JAVA_PATH, XML_PATH])
        self.assertEqual(impact["selected_consumers"][0]["service"], "finance")
        self.assertEqual(impact["tests"]["candidates"][0]["line"], 2)
        self.assertIn("artifact:s3://reports/orders.csv", pr_report.contracts(self.db, [JAVA_PATH])[0])


class ManagedBatch(Workspace):
    def test_managed_refresh_distinguishes_a_resource_refactor_from_a_removal(self):
        path = "orders/export.xml"
        literal = XML.replace("FlatFileItemReader", "FlatFileItemWriter")
        self.write(
            {
                path: literal,
                XML_PATH: XML,
                "orders/files.xml": f"""<beans {NS}>
            <bean id="location" class="org.springframework.core.io.UrlResource">
              <constructor-arg value="s3://reports/orders.csv"/>
            </bean></beans>""",
            }
        )
        for repo in self.root.iterdir():
            commit(repo, 1700000000)
        workspace = web.Workspace(self.home / "state", demo=False)
        key = workspace.add(self.root, {})["key"]
        for replacement, uncertain in [
            ('ref="location"', False),
            ('value="#{jobParameters.destination}"', True),
        ]:
            self.write({path: literal.replace('value="s3://reports/orders.csv"', replacement)})
            workspace.run("refresh", key, args={})
            with closing(sqlite3.connect(workspace.home / (key + ".sqlite"))) as db:
                report = graph.run(db, "review_change", paths=[path], analysis_mode="compare")
                self.assertFalse(report["removed_contracts"])
                self.assertFalse(report["changes"])
                self.assertEqual(report["summary"]["previous_consumers"], 1)
                self.assertEqual(report["summary"]["current_consumers"], None if uncertain else 1)
                self.assertEqual(report["consumer_comparison"]["partial"], uncertain)
                self.assertEqual("unresolved_batch" in report["gaps"], uncertain)

    def test_managed_refresh_retains_former_reader(self):
        self.write(
            {"orders/export.xml": XML.replace("FlatFileItemReader", "FlatFileItemWriter"), XML_PATH: XML}
        )
        for repo in self.root.iterdir():
            commit(repo, 1700000000)
        workspace = web.Workspace(self.home / "state", demo=False)
        key = workspace.add(self.root, {})["key"]
        path = "orders/export.xml"

        def query(action, **args):
            return workspace.run(action, key, args=args)

        self.assertEqual(query("batches", kind="files")["items"][0]["total"], 2)
        dest = self.root / path
        dest.write_text(dest.read_text().replace("s3://reports/orders.csv", "s3://reports/replacement.csv"))
        query("refresh")
        self.assertEqual(query("batches", kind="files")["total"], 2)
        report = query("change_review", paths=[path], analysis_mode="compare")["report"]
        self.assertEqual({r["category"] for r in report["changes"]}, {"removed_export", "added_export"})
        self.assertEqual(report["summary"]["previous_consumers"], 1)
        with closing(sqlite3.connect(workspace.home / (key + ".sqlite"))) as db:
            saved = graph.run(db, "review_change", paths=[path], analysis_mode="compare")
            self.assertEqual(saved["removed_contracts"][0]["callers"][0]["path"], XML_PATH)
            self.assertEqual(saved["summary"]["previous_consumers"], 1)
            graph.restrict(db, ["orders"])
            limited = graph.run(db, "review_change", paths=[path], analysis_mode="compare")
            self.assertNotIn(XML_PATH, str(limited))

    def test_catalog_paging_and_validation(self):
        self.index(
            {
                "svc/a.xml": f"<beans {NS}>"
                + "".join(f'<b:job id="job{i:03}"/>' for i in range(30))
                + "</beans>"
            }
        )
        first = batch_catalog.browse(self.db)
        self.assertEqual(first["total"], 30)
        second = batch_catalog.browse(self.db, offset=first["next_offset"])
        self.assertEqual(len(second["items"]), 5)
        self.assertIsNone(second["next_offset"])
        for args in (
            dict(query=[]),
            dict(filters={"bad": ""}),
            dict(offset=True),
            dict(scope=3),
            dict(kind="api"),
        ):
            with self.assertRaises(ValueError):
                batch_catalog.browse(self.db, **args)
        self.assertFalse(batch_catalog.browse(self.db, filters={"team": "team:other"})["items"])


class SpringSettings(Workspace):
    def test_job_name_only_retains_bounded_literals_and_masks_excerpts(self):
        path = "orders/application.properties"
        self.index(
            {
                path: "stock.job-name=nightlyStock\nother.jobName=${private_value}\n"
                "nested.stock.job-name=ignore\ntoo.job-name=" + "x" * 121
            }
        )
        destinations = {dst for _, _, dst in self.edges("batch_job_name")}
        self.assertEqual(
            destinations,
            {
                f"batch:{path}#nightlyStock",
                f"unresolved:{path}:2#other.jobName",
                f"unresolved:{path}:4#too.job-name",
            },
        )
        for table in ("edges", "excerpts", "words", "bindings"):
            self.assertNotIn("private_value", str(list(self.db.execute("SELECT * FROM " + table))))
        self.assertEqual(
            self.db.execute("SELECT body FROM excerpts WHERE path=? AND line=1", (path,)).fetchone(),
            ("[batch configuration omitted]",),
        )

    @unittest.skipUnless(JAVA_PARSER, "Java grammar")
    def test_configured_job_name_is_a_cited_label_only(self):
        properties = "orders/src/main/resources/application.properties"
        override = "orders/src/main/resources/application-night.properties"
        job = """class Jobs {
            @Bean Job exportJob() { return new JobBuilder(props.getJobName(), repo).build(); }
            @Bean Job auditJob() { return new JobBuilder("audit", repo).build(); }
        }"""
        self.index(
            {
                JAVA_PATH: job,
                properties: "stock.job-name=stockExport",
                override: "stock.job-name=nightlyStock",
                "orders/src/test/resources/application.properties": "stock.job-name=fixture",
                "orders/src/integrationTest/resources/application.properties": "stock.job-name=fixture",
                "orders/src/test/java/Fixture.java": job,
                "other/application.properties": "stock.job-name=unrelated",
            }
        )
        jobs = graph.run(self.db, "list_batches")["items"]
        self.assertEqual([item["name"] for item in jobs], ["audit", "stockExport"])
        self.assertTrue(jobs[1]["node"].endswith("/?"))
        self.assertEqual(jobs[1]["evidence"][0]["role"], "Unknown")
        self.assertFalse(self.edges("launches_job"))
        self.assertEqual(graph.run(self.db, "list_batches", query="stockExport", tests="include")["total"], 1)
        engine.index(self.db, self.root, profile="night")
        item = batch_catalog.browse(self.db, query="nightlyStock")["items"][0]
        self.assertEqual(item["node"], jobs[1]["node"])
        citation = next(r for r in item["evidence"][0]["trail"] if r["relation"] == "batch_job_name")
        self.assertEqual(
            (citation["path"], citation["line"], citation["symbol"]), (override, 1, "nightlyStock")
        )
        self.assertEqual(citation["quality"], "Inferred")
        graph.restrict(self.db, ["orders/src/main/java"])
        restricted = graph.run(self.db, "list_batches", status="unresolved")
        self.assertEqual([item["name"] for item in restricted["items"]], ["?"])
        self.assertNotIn("nightlyStock", str(restricted))

    @unittest.skipUnless(JAVA_PARSER, "Java grammar")
    def test_ambiguous_job_names_and_refresh(self):
        properties = "orders/src/main/resources/application.properties"
        job = (
            "class Export { @Bean Job send() { return new JobBuilder(config.getJobName(), repo).build(); } }"
        )
        self.index({JAVA_PATH: job, properties: "stock.jobName=exportStock"})
        self.assertEqual(graph.run(self.db, "list_batches")["items"][0]["name"], "exportStock")
        for extra in ("other.job-name=exportOther", "other.job-name=${unknown}"):
            self.index({properties: "stock.jobName=exportStock\n" + extra})
            self.assertEqual(graph.run(self.db, "list_batches", status="unresolved")["total"], 1)
        self.index(
            {
                properties: "stock.jobName=exportStock",
                "orders/src/main/java/Other.java": job.replace("class Export", "class Other"),
            }
        )
        self.assertEqual(graph.run(self.db, "list_batches", status="unresolved")["total"], 2)
        (self.root / properties).unlink()
        self.index()
        with closing(sqlite3.connect(":memory:")) as fresh:
            engine.index(fresh, self.root)
            self.assertEqual(
                graph.run(self.db, "list_batches")["items"], graph.run(fresh, "list_batches")["items"]
            )

    @unittest.skipUnless(JAVA_PARSER and importlib.util.find_spec("yaml"), "Java grammar and PyYAML")
    def test_yaml_label_and_citation_follow_profile_selection(self):
        path = "orders/src/main/resources/application.yml"
        self.write(
            {
                JAVA_PATH: "class Jobs { @Bean Job send() { return new JobBuilder(stock.getJobName(), repo).build(); } }",
                path: """stock:
  job-name: daily
---
spring.config.activate.on-profile: weekend
stock:
  job-name: weekly
""",
            }
        )
        for profile, expected, line in ((None, "daily", 2), ("weekend", "weekly", 6)):
            engine.index(self.db, self.root, profile=profile)
            item = graph.run(self.db, "list_batches")["items"][0]
            self.assertEqual(item["name"], expected)
            citation = item["evidence"][0]["trail"][0]
            self.assertEqual((citation["path"], citation["line"]), (path, line))

    def test_boot_startup_and_property_profiles(self):
        properties = "shop/src/main/resources/application.properties"
        override = "shop/src/main/resources/application-night.properties"
        xml = f"""<beans {NS} xmlns:t="http://www.springframework.org/schema/task">
        <b:job id="daily"/>
        <bean id="work" class="example.Work"/>
        <t:scheduled-tasks><t:scheduled ref="work" method="publish" cron="${{jobs.cron}}" zone="UTC"/></t:scheduled-tasks>
        </beans>"""
        self.index(
            {
                "shop/src/main/resources/daily.xml": xml,
                properties: "jobs.cron=0 30 10 * * *\nspring.batch.job.name=daily",
                override: "jobs.cron=0 0 2 * * *\nspring.batch.job.enabled=false",
            }
        )
        self.assertEqual(graph.run(self.db, "list_batches", trigger="Startup")["total"], 1)
        schedules = graph.run(self.db, "list_batches", section="schedules")
        self.assertIn("0 30 10 * * *", str(schedules))
        self.assertNotIn("0 0 2 * * *", str(schedules))
        self.assertEqual(schedules["items"][0]["name"], "work.publish")
        engine.index(self.db, self.root, profile="night")
        self.assertEqual(graph.run(self.db, "list_batches", trigger="Startup")["total"], 0)
        schedules = graph.run(self.db, "list_batches", section="schedules")
        self.assertIn("0 0 2 * * *", str(schedules))
        self.assertNotIn("0 30 10 * * *", str(schedules))
        self.assertFalse(schedules["items"][0]["evidence"][0]["unresolved"])
        (self.root / override).unlink()
        engine.index(self.db, self.root, profile="night")
        self.assertEqual(graph.run(self.db, "list_batches", trigger="Startup")["total"], 1)
        self.assertIn("0 30 10 * * *", str(graph.run(self.db, "list_batches", section="schedules")))

    def test_xml_composite_delegate_fields_and_schedule_identity(self):
        xml = f"""<beans {NS} xmlns:t="http://www.springframework.org/schema/task">
        <b:job id="deliver"><b:step id="write">
          <b:tasklet><b:chunk writer="composite" commit-interval="10"/></b:tasklet>
        </b:step></b:job>
        <bean id="composite" class="org.springframework.batch.item.support.CompositeItemWriter">
          <property name="delegates"><list><ref bean="stock"/></list></property>
        </bean>
        <bean id="stock" class="org.springframework.batch.item.file.FlatFileItemWriter">
          <property name="resource" value="stock.csv"/>
          <property name="lineAggregator"><bean class="org.springframework.batch.item.file.transform.DelimitedLineAggregator">
            <property name="fieldExtractor"><bean class="org.springframework.batch.item.file.transform.BeanWrapperFieldExtractor">
              <property name="names"><list><value>sku</value><value>count</value></list></property>
            </bean></property>
          </bean></property>
        </bean>
        <t:scheduled-tasks><t:scheduled ref="work" method="run" fixed-rate="42"/></t:scheduled-tasks>
        </beans>"""
        self.index({XML_PATH: xml})
        trail = graph.run(self.db, "list_batches")["items"][0]["evidence"][0]["trail"]
        self.assertIn("stock.csv", str(trail))
        self.assertIn("2 count", str(trail))
        exported = graph.run(self.db, "list_batches", section="exports", query="stock.csv deliver")
        self.assertEqual(exported["total"], 2)
        self.assertIn("artifact:local:finance#stock.csv", [item["node"] for item in exported["items"]])
        before = review.facts(self.db, XML_PATH)
        self.index({XML_PATH: "\n" + xml})
        self.assertFalse(list(review.candidates(before, review.facts(self.db, XML_PATH))))

    def test_unsafe_location_controls(self):
        from contextvoyage.batch import resource

        for value in (
            "s3://example/",
            "s3://example/a/../b",
            "sftp://user:pass@files/out",
            "file:///Users/example/private",
            "file:/home/example/key",
            "file:../secret.csv",
            "classpath:../secret.csv",
            "../x.csv",
            "s3://host/dir//a",
            "https://example.net/foo?key=secret",
        ):
            self.assertIsNone(resource(XML_PATH, value), value)


@unittest.skipUnless(JAVA_PARSER, "Java grammar")
class SpringIntegration(Workspace):
    def test_typed_fallback_constructor_qualifier_and_inline_tasklet(self):
        source = """import org.springframework.batch.core.Job;
        @Configuration class Jobs {
          JobLauncher launcher;
          final Job sales;
          Jobs(@Qualifier("runSales") Job incoming) { this.sales = incoming; }
          @Scheduled(cron="${jobs.cron}") void invoke(){launcher.run(sales,p);}
          @Bean Job runSales(Step onlyStep){return new JobBuilder("sales",r).start(onlyStep).build();}
          @Bean Step write(){return new StepBuilder("write",r).tasklet((contrib,context)->{
              Files.writeString(Path.of("sales.csv"),"one");
              return RepeatStatus.FINISHED;
          },tx).build();}
        }"""
        self.index(
            {JAVA_PATH: source, "orders/src/main/resources/application.properties": "jobs.cron=0 45 5 * * *"}
        )
        job = graph.run(self.db, "list_batches", trigger="Scheduled")["items"][0]
        self.assertIn("sales.csv", str(job))
        self.assertIn("0 45 5 * * *", str(job))
        self.assertFalse(job["evidence"][0]["unresolved"])
        self.index({"orders/duplicate.xml": f'<beans {NS}><b:step id="other"/></beans>'})
        self.assertEqual(graph.run(self.db, "list_batches", status="unresolved")["total"], 1)
        self.index({JAVA_PATH: source.replace('Qualifier("runSales")', 'Qualifier("invalid")')})
        self.assertEqual(graph.run(self.db, "list_batches", trigger="Scheduled")["total"], 0)

    def test_custom_xml_writer_and_quartz(self):
        self.index(
            {
                "app/src/main/resources/job.xml": f"""<beans {NS}>
          <b:job id="ledger"><b:step id="send"><b:tasklet><b:chunk writer="out" commit-interval="1"/></b:tasklet></b:step></b:job>
          <bean id="out" class="demo.Sink"/>
          <bean id="trigger" class="org.springframework.scheduling.quartz.CronTriggerFactoryBean">
            <property name="jobDetail" ref="jobDetail"/>
            <property name="cronExpression" value="0 0 3 * * ?"/>
          </bean>
          <bean id="jobDetail" class="org.springframework.scheduling.quartz.JobDetailFactoryBean">
            <property name="jobClass" value="demo.Launch"/>
          </bean>
        </beans>""",
                "app/src/main/java/demo/Launch.java": """package demo;
          class Launch extends QuartzJobBean {
            JobLauncher launcher;
            Job ledger;
            protected void executeInternal(JobExecutionContext context) { launcher.run(ledger,p); }
          }
          class Sink implements ItemStreamWriter<Record> {
            public void write(Chunk<Record> items) { Files.writeString(Path.of("ledger.csv"),"test"); }
          }""",
            }
        )
        job = graph.run(self.db, "list_batches", trigger="Scheduled")["items"][0]
        self.assertIn("0 0 3 * * ?", str(job))
        self.assertIn("ledger.csv", str(job))
        self.assertIn("Sink.write", str(job))
        self.assertFalse(job["evidence"][0]["unresolved"])
        exported = graph.run(self.db, "list_batches", section="exports", query="ledger.csv")
        file_item = next(item for item in exported["items"] if item["node"].startswith("artifact:"))
        self.assertIn(
            ("Job", "ledger"), [(r["role"], r["symbol"]) for r in file_item["evidence"][0]["trail"]]
        )
        self.assertIn("0 0 3 * * ?", str(file_item))

    def test_java_quartz_trigger_and_job_detail(self):
        self.index(
            {
                "app/job.xml": f'<beans {NS}><b:job id="batchJob"/></beans>',
                "app/Timer.java": """package api;
            import org.quartz.JobBuilder;
            class Timer {
              @Bean JobDetail detail(){return JobBuilder.newJob(Worker.class).build();}
              @Bean Trigger trigger(){return TriggerBuilder.newTrigger().forJob(detail())
                .withSchedule(CronScheduleBuilder.cronSchedule("0 0 4 * * ?")).build();}
            }
            class Worker implements org.quartz.Job {
              JobLauncher launcher;
              Job batchJob;
              public void execute(JobExecutionContext context){launcher.run(batchJob,p);}
            }""",
            }
        )
        self.assertEqual(graph.run(self.db, "list_batches", trigger="Scheduled")["total"], 1)
        self.assertIn("0 0 4 * * ?", str(graph.run(self.db, "list_batches")))


class ReviewCoverage(Workspace):
    def test_unknown_destination_does_not_turn_into_a_contract_removal(self):
        from contextvoyage import ci_report

        producer = "orders/export.xml"
        original = XML.replace("FlatFileItemReader", "FlatFileItemWriter")
        self.index({producer: original, XML_PATH: XML})
        self.write({producer: original.replace("s3://reports/orders.csv", "#{jobParameters['dest']}")})
        with closing(sqlite3.connect(":memory:")) as head:
            engine.index(head, self.root)
            report = pr_report.build(self.db, head, self.db)
            self.assertTrue(report["unresolved_batch"])
            self.assertTrue(report["consumer_comparison"]["partial"])
            self.assertIsNone(report["consumer_comparison"]["current_count"])
            self.assertIn("unresolved_batch", report["incomplete"])
            self.assertTrue(ci_report.held(report))
            self.assertIn("Verify batch configuration", ci_report.summary(report))
            self.assertNotIn("orders.csv", ci_report.summary(report))
            self.assertIn("Unresolved batch", pr_report.markdown(report))
            self.assertNotIn("artifact:s3://reports/orders.csv", report["changed_contracts"]["removed"])
            self.assertFalse(report["candidates"])
            unrelated = graph.run(head, "impact_summary", paths=[XML_PATH])
            self.assertNotIn("unresolved_batch", unrelated)

    def test_known_location_retains_importer_in_pinned_review(self):
        producer = "orders/export.xml"
        original = XML.replace("FlatFileItemReader", "FlatFileItemWriter")
        self.index({producer: original, XML_PATH: XML})
        self.write({producer: original.replace("s3://reports/orders.csv", "s3://reports/daily.csv")})
        with closing(sqlite3.connect(":memory:")) as head:
            engine.index(head, self.root)
            report = pr_report.build(self.db, head, self.db)
            self.assertEqual(report["consumer_comparison"]["previous_count"], 1)
            self.assertEqual(report["consumer_comparison"]["prior_callers"], 1)
            self.assertEqual(
                report["consumer_comparison"]["rows"][0]["previous"]["evidence"][0]["relation"],
                "reads_artifact",
            )
            self.assertEqual(report["consumer_comparison"]["current_count"], 0)
            previous = next(c for c in report["candidates"] if c["category"] == "removed_export")
            self.assertIn(XML_PATH, str(previous))
            self.assertIn("Previous reader", pr_report.markdown(report))
            self.assertIn("artifact:s3://reports/orders.csv", report["changed_contracts"]["removed"])
            self.assertIn("artifact:s3://reports/daily.csv", report["changed_contracts"]["added"])
            self.assertFalse(report["unresolved_batch"])


class ResourceBeans(Workspace):
    def setUp(self):
        super().setUp()
        self.writer = "warehouse/batch/export.xml"
        self.resource = "warehouse/config/files.xml"
        self.workflow = XML.replace("FlatFileItemReader", "FlatFileItemWriter").replace(
            'value="s3://reports/orders.csv"', 'ref="fileLocation"'
        )
        self.location = f"""<beans {NS}>
        <bean id="fileLocation" class="org.springframework.core.io.UrlResource">
          <constructor-arg value="s3://reports/orders.csv"/>
        </bean>
        </beans>"""
        self.index({self.writer: self.workflow, self.resource: self.location, XML_PATH: XML})

    def test_inline_and_referenced_resources_share_one_contract(self):
        original = review.facts(self.db, self.writer)
        inline = self.workflow.replace('ref="fileLocation"', 'value="s3://reports/orders.csv"')
        self.index({self.writer: inline})
        direct = review.facts(self.db, self.writer)
        self.assertFalse(list(review.candidates(original, direct)))
        self.assertFalse(list(review.candidates(direct, original)))
        self.write({self.writer: self.workflow.replace('ref="fileLocation"', 'ref="missing"')})
        with closing(sqlite3.connect(":memory:")) as head:
            engine.index(head, self.root)
            report = pr_report.build(self.db, head, self.db)
            self.assertTrue(report["unresolved_batch"])
            self.assertFalse(report["candidates"])
            self.assertFalse(any(report["changed_contracts"].values()))

    def test_dynamic_location_cannot_prove_a_file_or_downstream_table_was_removed(self):
        self.write(
            {self.resource: self.location.replace("s3://reports/orders.csv", "#{parameters.destination}")}
        )
        with closing(sqlite3.connect(":memory:")) as head:
            engine.index(head, self.root)
            report = pr_report.build(self.db, head, self.db)
            self.assertTrue(report["unresolved_batch"])
            self.assertTrue(report["consumer_comparison"]["partial"])
            self.assertFalse(any(report["changed_contracts"].values()))
            self.assertFalse(report["candidates"])

    def test_deleted_definition_leaves_writer_unresolved(self):
        (self.root / self.resource).unlink()
        with closing(sqlite3.connect(":memory:")) as head:
            engine.index(head, self.root)
            report = pr_report.build(self.db, head, self.db)
            self.assertTrue(report["unresolved_batch"])
            self.assertTrue(report["consumer_comparison"]["partial"])
            self.assertNotIn("artifact:s3://reports/orders.csv", report["changed_contracts"]["removed"])
            self.assertEqual([c["category"] for c in report["candidates"]], ["removed_resource"])

    def test_resource_move_keeps_downstream_schema_out_of_changed_contracts(self):
        self.write({self.resource: self.location.replace("orders.csv", "updated.csv")})
        with closing(sqlite3.connect(":memory:")) as head:
            engine.index(head, self.root)
            report = pr_report.build(self.db, head, self.db)
            self.assertFalse(report["unresolved_batch"])
            self.assertEqual(report["consumer_comparison"]["previous_count"], 1)
            self.assertEqual(
                report["changed_contracts"],
                {
                    "added": ["artifact:s3://reports/updated.csv"],
                    "removed": ["artifact:s3://reports/orders.csv"],
                },
            )

    def test_cross_file_resource_tracks_removal_and_refresh(self):
        result = graph.run(self.db, "list_batches", section="files")
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["total"], 2)
        self.assertEqual(graph.run(self.db, "dependency_map", kind="artifact")["total"], 1)
        result = graph.run(self.db, "expand_node", node="artifact:s3://reports/orders.csv")
        writer = next(r for r in result["evidence"] if r["relation"] == "writes_resource")
        self.assertEqual(writer["path"], self.writer)
        self.assertEqual(writer["definition"]["path"], self.resource)
        self.assertEqual(writer["definition"]["line"], 3)
        impact = graph.run(self.db, "impact_summary", paths=[self.resource])
        self.assertEqual([g["service"] for g in impact["groups"]], ["finance"])
        self.index({self.resource: self.location.replace("reports/", "other/")})
        self.assertEqual(graph.run(self.db, "dependency_map", kind="artifact")["total"], 0)
        self.assertEqual(graph.run(self.db, "list_batches", section="files")["total"], 2)
        (self.root / self.resource).unlink()
        self.index()
        self.assertEqual(
            graph.run(self.db, "list_batches", section="exports", status="unresolved")["total"], 1
        )
        self.assertFalse(self.edges("resource_location"))

    def test_hidden_resource_does_not_leak_to_nested_readers(self):
        graph.restrict(self.db, ["warehouse/batch"])
        for result in (
            graph.run(self.db, "list_batches"),
            graph.run(self.db, "list_batches", section="exports"),
            graph.run(self.db, "expand_node", node="xml:warehouse/batch/export.xml#input"),
            graph.run(self.db, "impact_summary", paths=[self.writer]),
        ):
            self.assertNotIn("orders.csv", str(result))
            self.assertNotIn("warehouse/config", str(result))
        self.assertEqual(graph.run(self.db, "list_batches", section="files")["total"], 0)

    def test_nested_grant_to_both_sources_preserves_the_exchange(self):
        graph.restrict(self.db, ["warehouse/batch", "warehouse/config"])
        result = graph.run(self.db, "list_batches", section="files")
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["total"], 1)
        self.assertNotIn(XML_PATH, str(result))

    @unittest.skipUnless(JAVA_PARSER, "Java grammar")
    def test_java_qualified_resource_and_same_class_method(self):
        config = """package orders;
        class Export {
          @Bean @Qualifier("csv") Resource destination(){
            return new FileSystemResource("s3://reports/orders.csv");
          }
          @Bean FlatFileItemWriter<Stock> writer(@Qualifier("csv") Resource file) {
            return new FlatFileItemWriterBuilder<Stock>().resource(file).build();
          }
        }"""
        for source in (config, config.replace("resource(file)", "resource(destination())")):
            self.index({JAVA_PATH: source})
            result = graph.run(self.db, "list_batches", section="exports", service="orders")
            self.assertEqual(result["total"], 1)
            self.assertEqual(result["items"][0]["name"], "s3://reports/orders.csv")
            self.assertIn("destination", str(result))

    @unittest.skipUnless(JAVA_PARSER, "Java grammar")
    def test_xml_reader_can_use_java_resource(self):
        self.index(
            {
                self.writer: self.workflow.replace('ref="fileLocation"', 'ref="daily"'),
                "warehouse/batch/Resources.java": """class Resources {
                        @Bean Resource daily(){return new UrlResource("s3://reports/weekly.csv");}
                    }""",
            }
        )
        files = graph.run(self.db, "list_batches", section="files", service="warehouse")
        self.assertEqual(files["items"][0]["name"], "s3://reports/weekly.csv")


class ScheduleEvidence(Workspace):
    def test_multiple_schedules_and_sensitive_placeholders(self):
        xml = f"""<beans {NS} xmlns:t="http://www.springframework.org/schema/task">
          <bean id="publisher" class="example.Publisher"/>
          <t:scheduled-tasks>
            <t:scheduled ref="publisher" method="run" cron="0 0 8 ? * MON#2"/>
            <t:scheduled ref="publisher" method="run" cron="${{stock.cron}}"/>
          </t:scheduled-tasks>
        </beans>"""
        self.index(
            {
                "warehouse/timer.xml": xml,
                "warehouse/application.properties": "stock.cron=arbitrary private value should stay hidden",
            }
        )
        result = graph.run(self.db, "list_batches", section="schedules")
        self.assertEqual(result["total"], 2)
        self.assertIn("0 0 8 ? * MON#2", str(result))
        self.assertNotIn("private value", str(result))
        self.assertNotIn("private value", str(list(self.db.execute("SELECT * FROM excerpts"))))
        self.assertEqual(
            graph.run(self.db, "list_batches", section="schedules", status="unresolved")["total"], 1
        )
        before = review.facts(self.db, "warehouse/timer.xml")
        self.index({"warehouse/timer.xml": xml.replace("MON#2", "TUE#2")})
        after = review.facts(self.db, "warehouse/timer.xml")
        self.assertCountEqual(
            [c for c, *_ in review.candidates(before, after)], ["added_schedule", "removed_schedule"]
        )

    def test_runs_sort_by_time_across_offsets_and_filter_per_service(self):
        def row(stamp, environment):
            return json.dumps(
                dict(
                    source="service:shop",
                    relation="observed_run",
                    target="run:shop/billing",
                    status="COMPLETED",
                    environment=environment,
                    observed_at=stamp,
                )
            )

        self.index(
            {
                "shop/evidence.contextvoyage.jsonl": row("2026-12-13T07:00:00+05:30", "staging")
                + "\n"
                + row("2026-12-13T03:00:00Z", "production")
            }
        )
        first = graph.run(self.db, "list_batches", section="runs", service="shop", limit=1)
        self.assertEqual(first["items"][0]["evidence"][0]["environment"], "production")
        page = graph.run(
            self.db,
            "list_batches",
            section="runs",
            offset=first["next_offset"],
            expected_generation=first["snapshot_info"]["generation"],
        )
        self.assertEqual(page["items"][0]["evidence"][0]["environment"], "staging")
        self.assertIsNone(page["next_offset"])

    @unittest.skipUnless(JAVA_PARSER, "Java grammar")
    def test_message_trigger_and_startup_are_individually_filterable(self):
        self.index(
            {
                "svc/src/main/resources/orders.xml": XML,
                "svc/src/main/java/Launch.java": """class Launch implements CommandLineRunner {
                JobLauncher launcher; Job importOrders;
                @KafkaListener(topics="stock") void consume(String event){ launcher.run(importOrders,p); }
                public void run(String... args) { launcher.run(importOrders,p); }
            }""",
            }
        )
        for trigger in ("Startup", "Message"):
            jobs = graph.run(self.db, "list_batches", trigger=trigger, language="Spring XML")
            self.assertEqual(jobs["total"], 1)
            dashboard = batch_catalog.browse(self.db, filters={"role": trigger})
            self.assertEqual(dashboard["total"], 1)
            self.assertEqual(dashboard["facets"]["roles"], ["Message", "Startup"])
            self.assertEqual(dashboard["counts"]["steps"], 2)
        self.assertFalse(graph.run(self.db, "list_batches", trigger="HTTP")["items"])
        with self.assertRaises(ValueError):
            graph.run(self.db, "list_batches", section="files", trigger="Scheduled")

    @unittest.skipUnless(
        JAVA_PARSER and shutil.which("javac") and shutil.which("java"), "JDK and Java grammar"
    )
    def test_compiler_refresh_preserves_java_xml_workflow(self):
        self.write(
            {
                "shop/src/main/resources/jobs.xml": XML,
                "shop/src/main/java/Kickoff.java": """@interface Scheduled {String cron();}
                 interface Job {}
                 interface JobLauncher { void run(Job job, Object parameters); }
                 class Kickoff {
                   JobLauncher launcher; Job importOrders;
                   @Scheduled(cron="0 0 6 * * *") void run(){launcher.run(importOrders,null);}
                 }""",
            }
        )
        for enabled in (False, True, False):
            status = engine.index(self.db, self.root, java=enabled, code=True)
            self.assertFalse(status["errors"])
            job = graph.run(self.db, "list_batches", trigger="Scheduled")
            self.assertEqual(job["total"], 1)
            self.assertIn("0 0 6 * * *", str(job))
            self.assertIn("s3://reports/orders.csv", str(job))

    @unittest.skipUnless(JAVA_PARSER, "Java grammar")
    def test_object_download_has_separate_remote_and_local_citations(self):
        self.index(
            {
                "svc/Fetch.java": """class Fetch {
            S3AsyncClient client;
            void fetch() {
                client.getObject(q -> q.bucket("store").key("daily.csv"), Path.of("cache","daily.csv"));
                client.putObject(q -> q.bucket("store").key("x?private=secret"), body);
            }
        }""",
                "svc/Other.java": """import other.S3Client;
            class Other { S3Client client;
                void fetch(){client.getObject(msg,Path.of("unrelated.csv"));}
            }""",
            }
        )
        self.assertEqual({n for _, _, n in self.edges("reads_artifact")}, {"artifact:s3://store/daily.csv"})
        self.assertIn("artifact:local:svc#cache/daily.csv", {n for _, _, n in self.edges("writes_artifact")})
        self.assertEqual(len(self.edges("writes_artifact")), 2)
        for table in ("words", "bindings", "edges", "excerpts"):
            self.assertNotIn("secret", str(list(self.db.execute("SELECT * FROM " + table))))
