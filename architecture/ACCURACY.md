# Accuracy and limitations

Use these results to decide which evidence needs inspection. Each row measures a different task.

| Evaluation | What was measured | Limits |
| --- | --- | --- |
| [Public HTTP study](EVALUATION.md) | 31 expected method pairs and a historical field change | Development regression on one application |
| [Language checks](PUBLIC_BENCHMARK.md) | Direct calls in seven public projects | Compiler and syntax coverage vary |
| [Additional Python sites](../benchmarks/fresh_sites.json) | 9 of 10 labeled calls found and 0 of 10 named distractors linked | Selected sites in h11 and packaging. A constructor was missed |
| [Enterprise dashboard study](#enterprise-dashboard-study) | Nine pinned repositories with separate scores for initial measurements, development and follow-up validation | Desktop and mobile browser checks plus selected source sites |
| [Public event benchmark](#public-event-benchmark) | 54 static sites, 13 negative controls and 8 dynamic calls across 25 public files | Selected examples and integration code used for development |
| Synthetic ambiguity check | 100 of 100 intended HTTP pairs, zero unexpected pairs, zero links for 100 unknown hosts and 100 ambiguous imports | Generated repetition of the same route and package name |

Run `python3 -m benchmarks.benchmark_abstention` for the synthetic check. The Python package fallback considers multi-part absolute imports with a unique matching definition. It does not execute imports, evaluate the installed package environment or infer dynamic exports. One-hop re-exports and simple constructor fields have limited support.

A node listed in `unknown_nodes` or queried with status `unknown_node` is absent from the visible index. Inspect `search_incomplete` for traversal limits and `output_truncated` for clipped conflict evidence. Missing links never establish safety. Check parser errors, active compilers, revision and folder grants before acting.

These samples do not estimate precision on a new organization. A stronger study needs independent reviewers to label unseen repositories, expected links and expected abstentions before predictions are inspected.

## Enterprise dashboard study

On 28 December 2026 we tested DepVoyage against nine pinned public repositories. The most useful result for a new team is the split in the two follow-up projects. Default indexing matched eight of eight selected Python calls in pretix. All eight Kill Bill routes came back unresolved. Verify a sample of your own framework's routes and calls before relying on a change review.

### First run and development replay

We selected source locations and wrote [expected relationships and controls](../benchmarks/enterprise_sites.json) before scoring v1.1.25. Fineract had appeared in earlier evaluations. The other six contributed 37 matches out of 46 expected relationships on the corrected first run. We used these seven projects to improve extraction. The replay is a regression check. The same team selected and scored the examples, without independent adjudication or random sampling.

| Pinned project | What we checked | First run | Replay | Files with errors / indexed | Dashboard |
| --- | --- | --- | --- | --- | --- |
| [Apache Fineract](https://github.com/apache/fineract/tree/e79106f3d3735911a464550939b50af161ef2b01) | JAX-RS routes and Avro field types | 8/8 | 8/8 | 0/8,913 | Both widths |
| [Mall](https://github.com/macrozheng/mall/tree/dcaa93b3150352e5044708d7211b5bed0af4509f) | Spring routes | 8/8 | 8/8 | 0/658 | Both widths |
| [Shopizer](https://github.com/shopizer-ecommerce/shopizer/tree/6a4a0a65a3408ee8f62597b51d1b3aac24b77dee) | Spring routes including aliases | 5/6 | 6/6 | 0/1,235 | Both widths |
| [JHipster sample app](https://github.com/jhipster/jhipster-sample-app/tree/cd6f935f6733d51b7051d1f50d418263ebc0dcd2) | Spring routes and separate Angular controls | 8/8 | 8/8 | 0/501 | Both widths |
| [Django Oscar](https://github.com/django-oscar/django-oscar/tree/b2231ba8e6a8c3161515ccf4ec9e59ffc0439da5) | Python calls within and across files | 8/8 | 8/8 | 0/856 | Both widths |
| [Vendure](https://github.com/vendure-ecommerce/vendure/tree/1d61dbc3ae1fcb9a399fbbd4a10e44007397b2ea) | TypeScript GraphQL operations and schema fields | 5/8 | 8/8 | 14/3,871 | Both widths |
| [Gitea](https://github.com/go-gitea/gitea/tree/6261c24e14f64951a824318338d77a19022a060c) | Grouped Go routes and module dependencies | 3/8 | 8/8 | 57/3,652 | Both widths |
| Total | Selected relationships | 45/54 | 54/54 | 71/19,686 | 7/7 |

The raw score was **45/56**. We mistakenly labeled two GET aliases inside a [Shopizer block comment](https://github.com/shopizer-ecommerce/shopizer/blob/6a4a0a65a3408ee8f62597b51d1b3aac24b77dee/sm-shop/src/main/java/com/salesmanager/shop/store/api/v1/product/ProductApi.java#L304-L324) as active. We retained the original result, scored that line as one negative control and reran the scorer on the original indexes. No unexpected link appeared at any of the 15 corrected negative sites. Separately, the analyzer flagged three of four runtime-dependent HTTP calls as unresolved on the first run and four of four on replay.

The nine recovered relationships were one Spring alias, three literal GraphQL operations and five Go routes. Go support here recognizes Gitea's web router with a literal empty mount and nested literal groups. Other routers, prefixes computed at runtime and interpolated operations need separate testing.

### Follow-up projects

We froze extraction before selecting the [two follow-up cases](../benchmarks/enterprise_holdout.json). Each supplied eight expected links and two negative controls. Neither project produced links at the negative sites.

| Pinned project | Selected evidence | Default matches | Files with errors / indexed | Dashboard |
| --- | --- | --- | --- | --- |
| [Kill Bill](https://github.com/killbill/killbill/tree/36c3921d0d81cdad34371925ce828382d4336764) | JAX-RS accounts and invoices using shared path constants | 0/8 | 2/1,976 | Both widths |
| [pretix](https://github.com/pretix/pretix/tree/8dcb625506a15b14844488c6c48b9198f7b8dfb3) | Python order and invoice calls | 8/8 | 1/1,440 | Both after query fix |

An optional full Kill Bill run with Temurin 21.0.7 failed inside javac during analysis. Restricting the workspace to the `jaxrs` folder with the same JDK resolved **8/8** and both dashboard widths passed. That run indexed 155 files with no file errors. Use it to investigate path constants within this module. It excludes callers and definitions elsewhere in the repository.

The first pretix overview exceeded the browser's 30-second timeout. We changed the dashboard query to look up Python definitions by both symbol and role, then reran both widths with the original timeout. This change did not affect the extracted relationships.

### Scope and reproduction

Each project used a separate private workspace and a clean Git revision. We indexed source with the language parsers and refreshed the unchanged workspace. No upstream application, project build or upstream test suite ran. At 1350 and 390 pixels wide, Chrome checked the DepVoyage overview, health, path filter, file digest, change impact and one highlighted source line per project. It also checked page width, browser exceptions and HTTP errors. These checks exercise the desktop and narrow layouts in Chrome.

The [recorded results](../benchmarks/enterprise_results.json) include misses, label hashes, file counts and single-run timings. Each expected match requires the specified file, line, relation and target. A wrong extra target also appears as a gap. On the final default runs, 87 of 92 selected lines matched their retained excerpts. The remaining five, two Avro lines and three Go module lines, were intentionally masked as deployment metadata. The 74 files with errors include TypeScript, Go and JavaScript. The examples leave most of the 23,102 indexed files unscored.

We also made three controlled edits to a temporary copy of Fineract's loan Avro schema. The comparison found the changed ID type, removed account number default and new field without a default. It still requested a compatibility check. Nested event payload tests use synthetic examples. This study provides no measured production rate for event compatibility, whole-repository precision or runtime reachability.

From a checkout of this release with Python 3.13, Node and Chrome installed, run these commands. The fetches use GitHub and the temporary indexes retain local source until cleanup.

```sh
python3 -m pip install -e '.[languages]'
npm ci --prefix site --ignore-scripts
python3 -m benchmarks.benchmark_enterprise --fetch --dashboard
python3 -m benchmarks.benchmark_enterprise --fetch --holdout --dashboard
# Optional separate run with a JDK on PATH
python3 -m benchmarks.benchmark_enterprise --fetch --holdout --project killbill --only jaxrs --java-modules --dashboard
```

Use `--project shopizer` to select a project, or replace `--fetch` with `--root /path/to/checkouts` for clean, pinned folders named by manifest key. Omit `--dashboard` to skip Chrome. Browser failures fail the run. Add `--strict` to fail on file errors, unmatched labels, unexpected links or missing citations. Expect a nonzero strict result on both full sets at this release.

## Python event coverage

`KafkaConsumer("order.changed", "order.cancelled")` and `AIOKafkaConsumer` contribute each resolvable positional topic. Top-level imports and simple aliases from `kafka` and `aiokafka` are supported. A dynamic argument can leave the count partial even when a neighboring literal matches. A subscription call needs receiver evidence such as a known broker constructor or a conventional name like `broker` or `consumer`. This heuristic can miss wrappers, renamed objects, list-based subscriptions and runtime imports. A matching name alone cannot verify delivery.

When the receiver is a supported FastStream Kafka broker, the first positional argument to `publish` is the message and the second is the topic. A generic `bus.publish(topic, message)` uses the opposite convention. FastStream Kafka subscriptions and routes can reference several positional topics, with a separate warning for unresolved arguments. Check imports, router prefixes and runtime bindings when reviewing a wrapper.

## Cross-language event contracts

A topic can stay the same while a field disappears. On the base and proposed revisions, the publisher must have one unambiguous publication for that topic in the same file. The comparison uses the resolved topic, including its configured Kafka cluster. A key rename appears as one removal and one addition.

| Language | Supported payloads | Possible current reads |
| --- | --- | --- |
| Python | Inline dictionary on supported publish and send calls | A single payload parameter under `@broker.subscriber`, read with `event["order_id"]` or `event.get("order_id")` |
| Java | `Map.of` in a recognized Kafka template send | `@KafkaListener` with a single map parameter and a literal `get` or `getOrDefault` key |
| JavaScript and TypeScript | KafkaJS `messages` with matching inline `JSON.stringify` objects, or simple inline objects on typed NestJS `ClientKafka` calls | `@EventPattern` and `@MessagePattern` with one parameter and a direct property or literal subscript read |

Open **Payload key renamed** in the [Commerce review](https://linson007.github.io/depvoyage/dashboard.html?view=review). Orders now sends `id`. Shipping still reads `order_id`. The parcel also changes from `zone` to `region` and the weight becomes a string.

![The producer now sends id and the Shipping subscriber still reads order_id on line 3](event-payload.png)

Run this disposable example with the `languages` extra installed. It compares two snapshots without running the sample applications.

```sh
work=$(mktemp -d)
mkdir -p "$work/app/orders" "$work/app/shipping"
printf '%s\n' 'class Orders { void send() { kafkaTemplate.send("cancelled", Map.of("order_id", 7)); } }' > "$work/app/orders/Orders.java"
printf '%s\n' '@broker.subscriber("cancelled")' 'def receive(event): return event["order_id"]' > "$work/app/shipping/listener.py"
python3 -m depvoyage --db "$work/base.sqlite" index "$work/app"
printf '%s\n' 'class Orders { void send() { kafkaTemplate.send("cancelled", Map.of("id", 7)); } }' > "$work/app/orders/Orders.java"
python3 -m depvoyage --db "$work/head.sqlite" index "$work/app"
python3 -m depvoyage.review "$work/base.sqlite" "$work/head.sqlite"
```

Find `changed_event_payload` under `candidates`, or under `changes` in a managed comparison. Check `removed_keys` for `order_id` and `consumer_reads` for `shipping/listener.py:2`. Each possible read includes the head file digest, read line and subscription line. At most 20 reads appear per change. Inspect `consumer_reads_truncated` for additional results. A default value may make a read optional. Test the actual serialized event with each subscriber.

The comparison tracks up to 64 paths, four levels deep, using ASCII identifier keys of up to 64 characters. Top-level changes stay in `removed_keys` and `added_keys`. Check `removed_paths` and `added_paths` for direct children of objects visible on both sides. A renamed parent produces a parent change. For example, change the Java payload above from `Map.of("parcel", Map.of("zone", "west", "weight", 1))` to `Map.of("parcel", Map.of("region", "west", "weight", "1"))`. Use `event["parcel"]["zone"]` in the listener. Look for `parcel.zone` in `consumer_reads` and a number-to-string change at `parcel.weight` in `changed_types`.

Only known literal categories on both sides can establish a type change. Numbers share one category. Arrays have no element inference. A dynamic child, spread, duplicate key or excess depth can hide the subtree. Mixed KafkaJS batches and ambiguous publications can suppress comparison. Indirect reads, transformations and serializers need tests. A missing read gives no compatibility guarantee. Go and Kotlin event support here covers topic references only.

## Schema compatibility

Compare snapshots with `python3 -m depvoyage.review base.sqlite head.sqlite`. Look for `changed_type` with `field`, `before_type`, `after_type` and the proposed line. For OpenAPI 3, inline objects and array items can also report a newly required property. For example, a required SKU under an inline array can appear as `Order.lines[].sku`. Dots and open brackets in literal property names are escaped. Local references remain separate graph links. External references, arbitrary compositions and runtime validation need a separate check.

Avro comparisons cover inline records, arrays, map values and nullable wrappers with one non-null branch. A new field may need a default for new readers of older data. A removed field may need a default for older readers of new data. `removed_avro_default` flags the loss of a declared default. See [Avro schema resolution](https://avro.apache.org/docs/1.12.0/specification/#schema-resolution). The comparison records default presence only. Named references, aliases, promotions, defaults, logical types and multi-record unions still require verification. The local hints remain `unverified` and do not satisfy `missing_compatibility_checks`. Use the [enterprise review workflow](ENTERPRISE.md#choose-pr-gate-checks) and a matching Schema Registry or oasdiff result.

Run `depvoyage refresh` after upgrading and before editing. Rebuild both sides with matching settings, restart readers and republish shared indexes. The saved index format and permissions have not changed. The new extractor version forces a fresh parse.

## Public event benchmark

Run from a checkout with Python 3.13, Git and the language grammars installed. The two commands download pinned Git objects into temporary bare repositories and read selected blobs. They do not build, import or run the upstream projects. For offline use, replace `--fetch` with `--objects /path/to/repositories` and supply one trusted Git directory per project using the repository name.

```sh
python3 -m pip install -e '.[languages]'
python3 -m benchmarks.benchmark_events --fetch --check
python3 -m benchmarks.benchmark_events --fetch --validation --check
```

| Fixed labels | Files | Exact static matches in 1.1.22 | Exact static matches now | Dynamic calls flagged in 1.1.22 | Dynamic calls flagged now | False links at negative controls now |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [First four projects](../benchmarks/event_sites.json) | 21 | 26/37 | 37/37 | 0/3 | 3/3 | 0/10 |
| [NestJS validation](../benchmarks/event_validation.json) | 4 | 12/17 | 17/17 | 2/5 | 5/5 | 0/3 |

Each static label requires the exact file, line, direction and topic. A wrong topic counts as a miss and an extra. The first run also produced two wrong topics from FastStream message values. A dynamic call must produce an unresolved marker at the correct site without a concrete guess. Missing files, parse failures and unexpected edges fail `--check`. The latest replay had no unreadable files or extra event edges.

The first group covers [Spring Kafka](https://github.com/spring-projects/spring-kafka/tree/6b9112bce83e62db95231dbb3a30a75d1509e11c/samples), [KafkaJS](https://github.com/tulios/kafkajs/tree/55b0b416308b9e597a5a6b97b0a6fd6b846255dc/examples), [FastStream](https://github.com/ag2ai/faststream/tree/3045ce7d080d51ac60a5325f71dec81be79c79a9/docs/docs_src/getting_started) and the [OpenTelemetry Demo](https://github.com/open-telemetry/opentelemetry-demo/tree/312df1f4dd3e8e32800bf1be195d85057e0daf20/src). The demo uses a Go Sarama producer and Kotlin Kafka subscriptions with deployment-dependent topics. The separate [NestJS](https://github.com/nestjs/nest/tree/9c589290e1de81708ee19043f4afed66b4876437/integration/microservices) run exposed five missed typed client calls and three silent dynamic sends. Those findings informed the subsequent changes. Both sets are now regression checks. They measure selected topic sites. Cross-language key comparisons are tested separately with [synthetic fixtures](../tests/test_event_contracts.py).
