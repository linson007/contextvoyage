# Batch jobs and file exchanges

A warehouse team changes the order of two columns in a stock export. Which job writes the file, what starts it and who might read the old layout?

**Follow the export** — `nightlyStock` → `exportStock` → `stock.csv` → partner reader. The declaration identifies a possible exchange. Check an observation for the run you care about.

Open [Batch & exports in Commerce](https://linson007.github.io/contextvoyage/dashboard.html?view=batches). Expand **nightlyStock** and follow **exportStock** from the inventory table to `stock.csv`. Open **File exchanges** to see the partner declaration beside the warehouse writer. Use **Check impact** to identify readers and **Inspect graph links** to verify the evidence. The sample uses fictional locations and a supplied staging observation.

[![Warehouse batch job with cited steps, table and CSV writer](batch-exports.png)](batch-exports.png)

## Start from a Spring Boot application

For a controller that calls `JobLauncher.run` directly, start in **API & events** to find the endpoint. Open **Batch & exports**, choose **Batch jobs**, filter by **HTTP** and expand the job. Check the launch method, the first step and each cited writer. A scheduled worker with no HTTP routes can appear here too. Check **Schedules** for tasks that run without a Spring Batch job.

When the application and worker live in separate repositories, index both under the same workspace. Inspect the HTTP or message handoff in **API & events** and the worker's own launcher in **Batch & exports**. A shared job name alone cannot connect two services. Open **File exchanges** to look for a matching output and input. For an exporter that writes files directly, start in **Exports**.

## Try an XML export

With [ContextVoyage installed](../GUIDE.md#install-it-yourself), create a disposable directory and index these files. This example supplies source for analysis. It needs no Spring runtime, object store credentials or network connection.

```sh
work=$(mktemp -d)
mkdir -p "$work/shop/warehouse" "$work/shop/partner"
cat > "$work/shop/warehouse/stock.xml" <<'XML'
<beans xmlns="http://www.springframework.org/schema/beans"
       xmlns:b="http://www.springframework.org/schema/batch">
  <b:job id="nightlyStock">
    <b:step id="exportStock">
      <b:tasklet>
        <b:chunk reader="inventory" writer="stockFile" commit-interval="100"/>
      </b:tasklet>
    </b:step>
  </b:job>
  <bean id="inventory" class="org.springframework.batch.item.database.JdbcCursorItemReader">
    <property name="sql" value="select sku, quantity from inventory"/>
  </bean>
  <bean id="stockFile" class="org.springframework.batch.item.file.FlatFileItemWriter">
    <property name="resource" value="s3://commerce-reports/stock.csv"/>
  </bean>
</beans>
XML
echo 'spring.batch.job.name=nightlyStock' > "$work/shop/warehouse/application.properties"
cat > "$work/shop/partner/files.contextvoyage.jsonl" <<'JSONL'
{"source":"service:partner","relation":"declared_import","target":"artifact:s3://commerce-reports/stock.csv"}
JSONL
contextvoyage --db "$work/example.sqlite" index "$work/shop" --code
contextvoyage --db "$work/example.sqlite" list_batches --section jobs --trigger Startup
contextvoyage --db "$work/example.sqlite" list_batches --section files --query stock.csv
contextvoyage --db "$work/example.sqlite" dependency_map --kind artifact
contextvoyage --db "$work/example.sqlite" impact_summary --node 'artifact:s3://commerce-reports/stock.csv'
```

Expect one named job and one exchange with two citations. The startup property is evidence of a selection. Whether the application actually starts the job depends on the loaded context and [Spring Boot configuration](https://docs.spring.io/spring-boot/reference/io/spring-batch.html). A remote Spring resource needs an appropriate resource loader and writer at runtime. ContextVoyage never instantiates these beans or checks delivery.

## Trace a Spring Boot launcher

Install the [language parsers](../GUIDE.md#follow-a-change-across-four-languages) for Java and YAML. In the same shell, add a launcher to the XML example. The Java fragment is a parser fixture with infrastructure supplied by the application. The explicit qualifier selects the XML job.

```sh
cat > "$work/shop/warehouse/Kickoff.java" <<'JAVA'
import org.springframework.batch.core.Job;
import org.springframework.batch.core.launch.JobLauncher;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.scheduling.annotation.Scheduled;

class Kickoff {
    JobLauncher launcher;
    @Qualifier("nightlyStock") Job stock;

    @Scheduled(cron = "${stock.cron}", zone = "UTC")
    void run() { launcher.run(stock, parameters); }
}
JAVA
echo 'stock.cron=0 0 2 * * *' >> "$work/shop/warehouse/application.properties"
contextvoyage --db "$work/example.sqlite" index "$work/shop" --code
contextvoyage --db "$work/example.sqlite" list_batches --trigger Scheduled --query inventory
contextvoyage --db "$work/example.sqlite" list_batches --section schedules
```

Check both **Startup** and **Scheduled** before assuming the job runs only at night. An effective `spring.batch.job.enabled=false` suppresses the startup selection. An explicit launcher can still run. Specify `--spring-profile` when indexing profile-specific settings. A job without an identified launcher shows **Unknown**. The index does not assume automatic execution from a single job bean.

For Java configuration, the extractor follows builder receiver chains. The same job could instead be defined in Java as shown below. Avoid registering both definitions in the same application context.

```java
@Bean
Job nightlyStock(JobRepository repository, @Qualifier("exportStock") Step export) {
    return new JobBuilder("nightlyStock", repository).start(export).build();
}

@Bean
Step exportStock(JobRepository repository, PlatformTransactionManager tx,
                 ItemReader<Stock> inventory, ItemWriter<Stock> stockFile) {
    return new StepBuilder("exportStock", repository)
        .<Stock, Stock>chunk(100, tx).reader(inventory).writer(stockFile).build();
}
```

## Check a configured job name

When a Java builder gets its name from a method call, the job's graph ID can end in `/?`. The catalog can display a name from a property such as `stock.job-name` or `stock.jobName`. Try this with the Java parser installed. The fixture needs no Spring runtime.

```sh
trial=$(mktemp -d)
mkdir -p "$trial/src/warehouse/src/main/java" "$trial/src/warehouse/src/main/resources"
cat > "$trial/src/warehouse/src/main/java/Jobs.java" <<'JAVA'
class Jobs {
    @Bean Job exportJob() {
        return new JobBuilder(stock.getJobName(), repository).build();
    }
}
JAVA
echo 'stock.job-name=nightlyStock' > "$trial/src/warehouse/src/main/resources/application.properties"
contextvoyage --db "$trial/jobs.sqlite" index "$trial/src" --code
contextvoyage --db "$trial/jobs.sqlite" list_batches --section jobs --query nightlyStock
```

Expect **nightlyStock** with an **Unknown** trigger. Check **Configured job name** for the property file and line. Use the returned `node` for impact queries. The label is an inference from visible configuration. It cannot establish which property the method reads, select a job for startup or prove a run.

The catalog needs one unnamed job and one distinct literal value in the same module and source set. It considers single-prefix keys in application properties or YAML, applies the selected [Spring profiles](SPRING.md#ordered-profiles) and keeps test settings separate. A missing setting, conflicting values, a placeholder or several unnamed jobs leave `?`. Use `--status unresolved` to find them. A literal builder name takes precedence.

## Read the evidence

| Open | Check |
| --- | --- |
| Batch jobs | Trigger, job identity, steps and transitions. A branch is a possible route. A step can be reusable or parallel. |
| Schedules | Spring `@Scheduled`, XML `task:scheduled`, selected Quartz trigger patterns and Kubernetes CronJobs. Check the zone, suspension and unresolved properties. |
| Steps & flows | Parent steps, nested flows, tasklets, chunk sizes, readers, processors, writers, delegates, deciders, listeners and conditional outcomes. |
| Exports and Imports | Look for the operation and its destination. A batch writer can write a database. A Java method can export a file without a batch job. Expand a file operation to follow the component back to its job, including supported composite writers and completion listeners. |
| File exchanges | Exact locations with cited reads, writes or explicit service declarations. Filter by folder or repository to narrow the sources, then clear that filter to compare both sides. |
| Observed runs | Supplied records, newest first. Check the environment, timestamp, status and optional duration. |

Use **Unresolved only** for ambiguous names, missing beans and dynamic destinations. Expand the evidence before acting. A missing parser, partial grant, stale index or unsupported pattern can leave a gap without an unresolved row. Search covers the displayed evidence trail, bounded to 40 facts and eight levels of traversal. Each item shows up to 12 source locations. The dashboard pages 25 items at a time. Tests are excluded by default.

With a saved workspace, run `contextvoyage list_batches --workspace shop --section exports --status unresolved`. In **Full** MCP, call `list_batches` with the same arguments as JSON. Omit `--compact` and the review profile to expose this tool.

```json
{"section":"jobs","query":"stock","trigger":"Scheduled","tests":"exclude","limit":10}
```

Choose `jobs`, `schedules`, `steps`, `exports`, `imports`, `files` or `runs`. Use `trigger` with jobs only. The default page size is 10. Request up to 25 items. When `next_offset` is present, pass it as `offset` with the original filters and the snapshot generation as `expected_generation`. Restart from the first page if the snapshot changed. Pass a returned `node` to `expand_node` or `impact_summary`. Use `file_at` with the cited path, line and digest as `revision_id` when retained source is available.

## Supply external evidence

Use a tracked `*.contextvoyage.jsonl` file in the relevant service to record a known external exchange or a sanitized job observation. Keep one JSON object per line, at most 400 characters. Use the same service in the source and run ID, a timestamp with a time zone, and an environment. Omit duration when unavailable.

```jsonl
{"source":"service:warehouse","relation":"declared_export","target":"artifact:sftp://partner.example/reports/stock.csv"}
{"source":"service:warehouse","relation":"observed_run","target":"run:warehouse/nightlyStock","observed_at":"2026-09-21T02:05:00Z","environment":"staging","status":"COMPLETED","duration_ms":28000}
```

The accepted statuses are `STARTING`, `STARTED`, `STOPPING`, `STOPPED`, `COMPLETED`, `FAILED`, `ABANDONED` and `UNKNOWN`. Use a nonnegative integer for `duration_ms`. Extra properties, job parameters, signed URLs and embedded credentials are rejected. A malformed record makes the file a parse error. Keep secrets, payloads, business data and exception text out of the input. An observation describes one supplied occurrence. There is no polling, execution, retry or scheduler control.

## Coverage and limits

- **Configuration.** The XML reader recognizes Spring beans, batch and task namespaces with arbitrary prefixes. It handles nested steps, aliases, parent references, inline beans, selected legacy job and step factories, and literal properties. Anonymous [split flows](https://docs.spring.io/spring-batch/reference/step/controlling-flow.html) get local names such as `branch[1]` in XML order. These labels distinguish parallel branches in the catalog and can change when branches move. It rejects DTDs and malformed XML and loads no external entities or imports. Selected files are read independently. It cannot prove which contexts are loaded together.
- **Java.** The syntax parser recognizes [job builders](https://docs.spring.io/spring-batch/reference/job/configuring-job.html), [chunk steps](https://docs.spring.io/spring-batch/reference/step/chunk-oriented-processing/configuring.html), legacy builder factories, bean aliases, common qualifiers, direct launcher and operator calls, and selected file and storage APIs. It follows explicit `JobExecutionDecider` beans and job or step execution listeners. A branch records a possible transition. A listener can write an output even after a failed step. The optional Java compiler can add ordinary call evidence. Dynamic builders, reflective registration, custom adapters and indirect launch chains can be absent.
- **Shared resources.** A writer can use `<property name="resource" ref="dailyFile"/>` in XML, or a qualified Java `Resource` parameter. Check both the reference and the resource declaration. The resolver follows a uniquely named resource across indexed XML and Java configurations. Profile-dependent alternatives, missing resource factories and duplicate bean names can prevent a join.
- **Resolution.** Bean lookup starts in the same module and source set. For an explicit XML `parent="base"`, a missing local bean can resolve to one unique `base` in another module under the same top-level folder and source set. Duplicate candidates stay unresolved. Check the parent definition and application imports before relying on inheritance. Ordinary reader and writer references stay local. An unqualified typed job or step can use a unique local candidate when the default name does not match. Named qualifiers never use that fallback. This analysis is separate from [compiler-assisted Spring injection](SPRING.md).
- **Schedules.** Literal [Spring schedule settings](https://docs.spring.io/spring-framework/reference/integration/scheduling.html) and simple references such as `${stock.cron}` can be cited from selected application YAML and properties files. Scheduling infrastructure, defaults, environment substitutions and daylight saving behavior need runtime verification. A Kubernetes CronJob alone cannot identify an application job.
- **Data.** Literal Spring resources, Java file operations, selected S3 calls and explicit declarations can identify a file. An ordinary Java file write may be an internal temporary file. SFTP, FTP and Azure Blob calls without a complete endpoint can still provide local evidence. Supply a declaration for a verified remote destination. Exact supported remote forms include `s3://`, `gs://`, `sftp://`, `ftp://`, `az://` and Azure Blob HTTPS locations. Local and classpath paths are scoped to a source module or folder. Matching basenames, globs, placeholders, relative path traversal or a transfer without a host cannot establish a cross-service exchange. Compare mounts, accounts, environments, encoding and actual contents separately.
- **Reviews.** Review changes to declared jobs, steps, literal timings, schedule settings, resource locations, imports, exports and indexed ordered field names. Missing components or dynamic destinations can set `unresolved_batch` and hold the [coverage check](ENTERPRISE.md#choose-pr-gate-checks). Check former readers after removal with a managed refresh or a base comparison. Switching between a literal and a bean reference to the same file keeps the exchange intact. A removed resource declaration can leave its writer unresolved. Check `unresolved_batch` before treating the file itself as removed. Column names come from supported extractor settings. Confirm delimiters, data types, compatibility, restart behavior and replay safety with independent tests.

## How the index connects batch jobs

The [Spring XML reader](../contextvoyage/batch_xml.py) preserves namespaces and line numbers. The [Java reader](../contextvoyage/batch_java.py) reuses the syntax tree. Both store declarations, resource operations and ordered column evidence in `edges`. They record bean definitions and references as `batch_def` and `batch_ref` in `bindings`. The defining source distinguishes jobs and steps that share a name.

After profile selection, the [batch resolver](../contextvoyage/batch.py) links each resource reference to its definition and, when unique, its artifact. Adding or removing a definition can change the result for an unchanged reader. Shared publishers send declarations and bindings so query hosts can rebuild links after merging repositories.

The [catalog](../contextvoyage/batch_catalog.py) follows incoming triggers separately from outgoing work. It supplies the same visible evidence to the CLI, dashboard and MCP. The public demo embeds only the reviewed Commerce sample.

## Upgrade shared readers

Upgrade readers before publishers. Refresh the index with its original flags, republish affected signed bundles or shards, and restart the dashboard, MCP servers and gateways. The on-disk format and optional dependency groups are unchanged. The next index pass refreshes extractor facts. Existing snapshots lack the new evidence until refreshed.

Review [source retention](../SECURITY.md) and [gateway permissions](../GATEWAY.md) before sharing. Service names, file locations, schedules, owners and supplied observations can be sensitive even without source text. Nested folder grants suppress XML method bridges that could depend on a hidden binding. A restricted view can show only one end of an exchange.
