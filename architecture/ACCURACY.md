# Accuracy and limitations

Use these results to decide which evidence needs inspection. Each row measures a different task.

| Evaluation | What was measured | Limits |
| --- | --- | --- |
| [Public HTTP study](EVALUATION.md) | 31 expected method pairs and a historical field change | Development regression on one application |
| [Language checks](PUBLIC_BENCHMARK.md) | Direct calls in seven public projects | Compiler and syntax coverage vary |
| [Additional Python sites](../benchmarks/fresh_sites.json) | 9 of 10 labeled calls found and 0 of 10 named distractors linked | Selected sites in h11 and packaging. A constructor was missed |
| [Public event benchmark](#public-event-benchmark) | 54 static sites, 13 negative controls and 8 dynamic calls across 25 public files | Selected examples and integration code used for development |
| Synthetic ambiguity check | 100 of 100 intended HTTP pairs, zero unexpected pairs, zero links for 100 unknown hosts and 100 ambiguous imports | Generated repetition of the same route and package name |

Run `python3 -m benchmarks.benchmark_abstention` for the synthetic check. The Python package fallback considers multi-part absolute imports with a unique matching definition. It does not execute imports, evaluate the installed package environment or infer dynamic exports. One-hop re-exports and simple constructor fields have limited support.

A node listed in `unknown_nodes` or queried with status `unknown_node` is absent from the visible index. Inspect `search_incomplete` for traversal limits and `output_truncated` for clipped conflict evidence. Missing links never establish safety. Check parser errors, active compilers, revision and folder grants before acting.

These samples do not estimate precision on a new organization. A stronger study needs independent reviewers to label unseen repositories, expected links and expected abstentions before predictions are inspected.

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

Open **Payload key renamed** in the [Commerce review](https://linson007.github.io/depvoyage/dashboard.html?view=review). Orders now sends `id`. Shipping still reads `order_id`.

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

The comparison accepts up to 64 distinct top-level ASCII identifier keys of up to 64 characters. It skips dynamic or spread keys, opaque arguments, mixed KafkaJS batches and ambiguous sites. Nested fields, types, runtime payload transforms and indirect reads can escape detection. A missing read gives no compatibility guarantee. Go and Kotlin support here covers topic references only.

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
