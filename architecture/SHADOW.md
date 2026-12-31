# Measuring agent context

The [CodeGraph comparison](CODEGRAPH.md) measures first-answer source coverage using the same questions for both tools. It separates development cases, the first check before tuning and a later test on four other repositories.

| Question | Recorded result | What remains uncertain |
| --- | --- | --- |
| [Did retrieval find the edited methods?](#replay-method-retrieval-on-spring-petclinic) | Both strategies found every changed method site in the first five results for 4 of 22 eligible subjects | A commit subject can reveal identifiers that a user would omit |
| [Did the repair pass tests?](#3032-repair-and-tool-choice) | Five selected QuixBugs edits passed 37 upstream and 254 generated examples | Passing the examples does not establish maintainer acceptance or an advantage over another workflow |
| [Did feedback change the review policy?](#3335-review-decisions-and-java-platforms) | The RevHelper replay left the policy unchanged with 1,116 training and 366 validation labels | Historical categories cannot establish usefulness for a new team |
| [Did diagnosis identify the failing service?](#incident-replay) | The paired synthetic run classified 23 positives and abstained on 35 negatives | Real incidents can have incomplete telemetry or competing explanations |

Use the [paired outcome protocol](#compare-agent-outcomes) to measure accepted fixes that pass tests. Keep the retrieval, repair, review and incident denominators separate.

In the PetClinic sample, seven cases needed more than five sites. All 30 context responses reported truncation. Commit subjects and edited methods are proxies for developer questions and answers.

[Find changed Java methods](#2125-finding-the-changed-java-methods) · [Compare repair and tool choice](#3032-repair-and-tool-choice) · [Verify recovery and permissions](#3640-snapshot-recovery-and-permissions) · [Replay incidents](#incident-replay) · [Measure agent outcomes](#compare-agent-outcomes)

## Compare method retrieval

From the repository root, run this small check with Python and SQLite FTS5. The gold site includes the decorator line. Both strategies read the same index. Set `--k` to the number of suggestions an agent can inspect.

```sh
work=$(mktemp -d)
python3 -m contextvoyage --db "$work/shop.sqlite" index example --code --region-chunks
echo '[{"task":"coding","query":"Where do we release inventory after an order is cancelled?","gold_function_sites":["fulfilment/warehouse.py::release_inventory@1"]}]' > "$work/cases.json"
python3 -m benchmarks.benchmark_context "$work/cases.json" --db "$work/shop.sqlite" --strategy auto-functions --strategy context --k 1
```

The `context` strategy measures the methods that fit the default response budget, including the cost of carrying links. Compare `function_sites@1`, latency and truncation. For your own evaluation, freeze independent queries and declaration lines before tuning. Include ambiguous overloads, missing handlers and restricted grants. A successful lookup alone cannot establish that an agent can fix a bug.

### Replay method retrieval on Spring PetClinic

With a full [PetClinic microservices](https://github.com/spring-petclinic/spring-petclinic-microservices) clone in `$REPO` and the local semantic model installed, run

```sh
python3 -m benchmarks.benchmark_git_context "$REPO" --revision 0c39b29a45925503fabdffa810e25ca330b21f17 --count 30 --method-context --semantic
```

On 30 December 2026, both `context` and `auto-functions` returned all changed production files in the top five for 7 of 30 subjects and all changed method sites for 4 of 22 eligible subjects. Mean method-site recall was 21.9% and 21.1% respectively. Seven cases required more than five sites. All 30 context responses flagged truncation. The validation heuristic left these aggregate scores unchanged. We used this sample for tuning. Commit subjects and edited methods are imperfect proxies for independent questions and answers. See `benchmarks/method_context_results.json` for the measurements.

#### Write handler ranking

We repeated the command above with route and helper hints enabled. The first sample informed tuning. To replay the ten earlier changes held out from tuning, use `--revision 8513779b791de694c54816d29f5c8df9fbf59183 --count 10` with the same flags.

| Sample | Strategy | All files in top five | All method sites in top five | Mean site recall |
| --- | --- | --- | --- | --- |
| Development | Previous context | 7/30 | 4/22 | 21.9% |
| Development | Context with write hints | 8/30 | 7/22 | 35.5% |
| Earlier changes | Auto functions | 0/10 | 0/5 | 15.0% |
| Earlier changes | Context with write hints | 0/10 | 0/5 | 15.0% |

Six earlier changes required more than five files, and one required more than five method sites. The earlier sample shows no advantage over ordinary method search. Both samples use the same project. Test with independent questions and accepted fixes before drawing conclusions about agent performance.

## Evaluate planned lookup

The [opt-in planner](CONTEXT.md#plan-a-multi-part-lookup) shares its exact lookup path with method context. To compare prose ranking, use the same pinned database for every strategy. Score sites by path, symbol and declaration start, including decorators. The full success measure requires every target in five slots. The feasible subset excludes cases with more than five distinct targets. Mean recall gives partial credit and reciprocal rank records how early the first correct site appears.

### Frozen three-project pilot

The 60 cases in `benchmarks/planner_cases.json` cover Requests, Flask and Click. Each case pairs a business question written for this experiment with an upstream test name and a manually selected source location or set of locations. The second replay removes the test prefix and replaces underscores with spaces. It uses the same labels, so the two runs are correlated. The labels are source-checked development proxies. Independent reviewers have not verified them.

Use a disposable folder and a Python environment with the [optional local model](DISCOVERY.md) for the second command. The benchmark indexes Git objects without running the projects. It excludes tests, examples and docs and restricts each reader to the corresponding source package. The runner verifies the case checksum and pinned declaration sites before scoring. Seed 42 varies strategy order within each case.

```sh
work=$(mktemp -d)
git clone --depth 1 --branch v2.32.5 https://github.com/psf/requests.git "$work/requests"
git clone --depth 1 --branch 3.1.2 https://github.com/pallets/flask.git "$work/flask"
git clone --depth 1 --branch 8.2.1 https://github.com/pallets/click.git "$work/click"
python3 -m benchmarks.benchmark_planner "$work" --ablate > "$work/lexical.json"
python3 -m benchmarks.benchmark_planner "$work" --semantic --ablate > "$work/semantic.json"
```

Each report contains per-case measurements, the fixture and optional model checksums, grants, parse errors, p95 tool latency, average response bytes, retries and truncation. `--ablate` removes one fusion weight at a time for the business questions. It keeps candidate selection and the base ranker intact. A zero-weight channel can still affect the shortlist. Latency excludes scoring and network transport. The default 8,192-byte response cap applies to context and planned methods.

| Questions | Index | Automatic | Functions | Context | Planned |
| --- | --- | ---: | ---: | ---: | ---: |
| Business | Lexical | 43.3% | 50.8% | 53.3% | 59.2% |
| Business | With vectors | 48.3% | 54.2% | 54.2% | 54.2% |
| Test names | Lexical | 71.7% | 77.5% | 80.0% | 78.3% |
| Test names | With vectors | 73.3% | 80.8% | 81.7% | 80.0% |

Values are project-averaged method-site recall at five. For business questions the lexical difference versus the strongest baseline was +5.8 percentage points. The paired bootstrap interval ranged from −1.7 to +13.3 points. With vectors it was zero with an interval from −10 to +10 points. These descriptive intervals use 2,000 resamples within projects and hold the baseline fixed. Three projects cannot establish generalization. Keep planned lookup opt-in pending independent gains, latency checks and agent outcomes.

The [aggregate results](../benchmarks/planner_results.json) include per-project timing and experiments that remove one vote at a time. On business questions, p95 latency with vectors was 76, 104 and 131 ms for planned lookup on Requests, Flask and Click. Context took 74, 102 and 120 ms respectively. These measurements came from one machine with concurrent work. The same scoped search index is used for both passes within one call, then closed.

On the pinned 30-change PetClinic replay, planned lookup recovered all files in 8/30 changes and all method sites in 6/22, compared with 8/30 and 7/22 for context. Of the 15 cases with at most five target method sites, the corresponding counts were 6/15 and 7/15. This regression is another reason to preserve the existing default. The Train Ticket run in the aggregate report used an earlier planner build before clause-specific alias handling and final response metadata. Treat it as a development baseline and rerun on your target build.

### Private cases and negative controls

Freeze an independently reviewed JSON array outside the checkout. Use opaque IDs and pin **all** visible Git revisions. Each required site can be a single string or a nonempty array of acceptable alternatives. An empty outer list explicitly asks for abstention. Replace the illustrative pin and site with your own.

```json
[
  {"id":"a1","task":"coding","query":"Where do we retry payment calls?","revisions":{"":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},"gold_function_sites":[["src/pay.py::retry@4","src/pay.py::backoff@11"]]},
  {"id":"a2","task":"coding","query":"symbol:absent_method","revisions":{"":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},"gold_function_sites":[]}
]
```

Record the SHA-256 of the approved file before tuning. Use the original digest as `$FROZEN_SHA`. Repeat `--allow` for additional visible folders.

```sh
python3 -m benchmarks.benchmark_context "$CASES" --db "$DB" --allow src \
  --frozen-sha256 "$FROZEN_SHA" --strategy auto --strategy auto-functions \
  --strategy context --strategy planned --k 5
```

The runner rejects changed files and revision mismatches. It lists cases with unavailable required sites separately, including missing parsers and restricted targets. Those cases cannot earn abstention credit. A completed, untruncated empty lookup earns credit on a negative control. Keep reports private. Only the query and task go to retrieval. Use disjoint repositories and later revisions for a prospective comparison and retire any holdout used for tuning.

For historical Java changes add `--method-context --details` to both [parent replay commands](#historical-changes). Per-commit rows contain counts, first relevant rank, bytes and latency without queries or paths. For model-driven localization, `benchmark_shadow` accepts `--arm planned` with or without `--first-lookup`. Measure accepted fixes separately with the paired outcome workflow below.

## Open source Java replay

Install the language extras, SQLite FTS5 and a JDK. The [replay](../benchmarks/benchmark_open_java.py) reads pinned Git objects and runs ContextVoyage's javac helper without executing the projects. Fetch the pinned commits with sufficient first-parent history. Use a full clone if shallow history is insufficient.

```sh
work=$(mktemp -d)
git clone --no-checkout https://github.com/spring-petclinic/spring-petclinic-rest.git "$work/spring-petclinic-rest"
git clone --no-checkout https://github.com/spring-projects/spring-retry.git "$work/spring-retry"
git clone --no-checkout https://github.com/resilience4j/resilience4j.git "$work/resilience4j"
python3 -m benchmarks.benchmark_open_java "$work" --count 10 --workers 3 > "$work/results.json"
```

The [recorded results](../benchmarks/open_java_results.json) use ten changes per project. Each query is a commit subject, searched against its parent with region chunks and no vectors. The file labels cover modified production Java files. Only 18 changes had edits overlapping pre-existing parsed methods. The table counts changes where every labeled method site was in the top five, including changes with more than five sites.

| Project | Eligible changes | BM25 | Functions | Context | Planned |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spring PetClinic REST | 3 | 0 | 1 | 0 | 0 |
| Spring Retry | 9 | 4 | 5 | 4 | 5 |
| Resilience4j | 6 | 1 | 2 | 2 | 2 |

Planned lookup found every modified file in 17/30 changes, versus 16/30 for context and 16/30 for functions. For complete method localization it trailed functions by one case. Keep it opt-in. Commit subjects can name changed symbols and omit rationale. These labels cannot establish accepted fixes or human review quality. The 16 eligible review candidates all came from PetClinic REST. None has an independent usefulness label.

For each project, ten historical heads share the oldest sampled parent as their starting point. Up to three workers seed and refresh independent databases. All 30 views matched fresh builds on file digests and errors, edges, regions, and searchable chunk headers and bodies. Each base retained its pin and contents. The run used macOS clonefile. Logical file sizes include shared blocks. Concurrent on-disk refresh and sequential in-memory clean build timings have different conditions. This test cannot establish physical storage savings, distributed throughput or vector performance.

The separate compiler check inspects the owner repository call at line 128 of PetClinic REST's pinned `ClinicServiceImpl.java`. Selecting `h2,jdbc` and `h2,jpa` produced their respective repositories. Enabling both implementations returned ambiguity. This checks source evidence without booting a Spring container.

## Additional open source evaluations

These are development measurements from 30 December 2026. Use disposable local directories, the language extras and a JDK. Each runner pins its own inputs. Keep benchmark tools separate from the serving process.

### Retrieval and coding

[Transfer results](../benchmarks/transfer_results.json) cover ten historical changes each from Apache Commons Text, Apache Commons CSV and Spring Data Commons. Planned lookup can now join adjacent words into a compound identifier during the existing bounded retry. Switching this signal on and off found all modified production files in 13/30 changes and all old method sites in 4/22 in both runs. Commons Text had parse errors in all ten parent and child snapshots. Keep the full denominator and inspect parser coverage before drawing conclusions. The comparison runs the extra condition last and cannot isolate latency effects.

```sh
work=$(mktemp -d)
for project in apache/commons-text apache/commons-csv spring-projects/spring-data-commons jkoppel/QuixBugs; do
  git clone --no-checkout "https://github.com/$project.git" "$work/${project##*/}"
done
python3 -m benchmarks.benchmark_transfer "$work"
python3 -m benchmarks.benchmark_repairs "$work/QuixBugs"
```

[QuixBugs repair results](../benchmarks/repair_results.json) cover five manually selected Python tasks. The coding agent queried MCP over the buggy program directory, read source with digest checks and edited the five functions before consulting the references. Four initial queries found the intended file first. “Power set” needed a second query with the joined identifier. The updated planner found all five on replay. This is a tuning case. The repairs passed 41 upstream pytest cases in a disposable checkout. The offline runner only replays the recorded substitutions and compares executable syntax trees with the pinned solutions. All five matched after dropping module-level string literals. This establishes a reference-based acceptance criterion. Human approval, a matched grep control and independently reset model sessions are still outstanding.

For [paired member lookup](../benchmarks/member_results.json), also clone `apache/commons-codec`, `apache/commons-io` and `google/gson` into the same folder. Run `python3 -m benchmarks.benchmark_transfer "$work" --members`. Each pair uses one parent index, with and without explicit member votes. Complete method-site recovery at five rose from 4/22 to 5/22 on the original projects. Commons Text mean recall fell from 0.70 to 0.65 amid parse errors. Complete file recovery stayed at 13/30. On the three additional repositories both arms recovered 9/23 method sets and 18/30 file sets. Keep planned lookup opt-in.

On a disposable worker without credentials or private files, `python3 -m benchmarks.benchmark_mutations "$work/QuixBugs" --run` executes [nine additional paired repairs](../benchmarks/mutation_results.json). Both arms use three retrieval slots and up to 12 deterministic edits to the imported module if retrieved. Lexical lookup counts distinct query words found as substrings in each file. Planned lookup calls compact MCP. The first edit passing alternating examples faces all JSON examples with a three-second batch timeout. Planned lookup passed 7/9 and lexical lookup 8/9. All passing edits matched the reference AST. The lexical Levenshtein repair also matched but timed out on the full suite, which includes a case skipped by upstream pytest. Neither arm retries after final scoring. This bounded search uses the known test module and hand-selected mutation operators. It measures neither autonomous model success nor maintainer approval.

With the [local semantic model](DISCOVERY.md), run `python3 -m benchmarks.benchmark_tool_choice`. A local embedding selector chose the designated first tool for [5/12 full and 10/12 compact prompts](../benchmarks/tool_choice_results.json). With three granted tools it matched 4/4 eligible prompts and picked a permitted alternative for the eight unavailable targets. It always selects a tool. The single-label scoring can penalize valid alternatives. This experiment measures selection from real MCP descriptions without executing the chosen actions or evaluating a full agent.

### Incident evidence

Fetch [RCAEval](https://huggingface.co/datasets/phamquiluan/RCAEval) into a disposable folder. The optional replay requires DuckDB. The recorded inputs include hashes for the index and every trace file.

```sh
python3 -m pip install duckdb==2.0.1 huggingface_hub
hf download phamquiluan/RCAEval --repo-type dataset --include 'cases.parquet' 're3ob_*/traces.parquet' 're3tt_*/traces.parquet' 're2ob_*_1/traces.parquet' --local-dir "$work/rca"
for folder in "$work"/rca/re[23]*/; do
  cp "$folder/traces.parquet" "$work/rca/$(basename "$folder").parquet"
done
python3 -m benchmarks.benchmark_rcaeval "$work/rca"
```

The [60-case replay](../benchmarks/rcaeval_results.json) uses public fault injections and their independently supplied service labels. The selection logic knows the injection time. For Online Boutique it picks the first trace with a nonzero gRPC status in the seven minutes after injection and repeats the selection before injection. Codes 1–16 indicate observed errors, code 4 maps to a deadline, and absent codes provide no error signal. The tool receives spans without the label, RPC name, deployment source or linked logs. All 30 post-injection traces were inconclusive. No primary was reported in the preceding windows either. A failing caller alone cannot establish the root service. An error-bearing trace can also belong to unrelated traffic.

All 4,152,676 Train Ticket spans lacked status codes. A separate latency baseline compares seven-minute windows with at least 20 positive durations per service in each. It ranks services whose p95 doubled. It found the injected service first in 5/30 and within three in 8/30, abstained on 16 and raised six alerts in earlier windows. These are diagnostic experiments. The earlier windows are controls by time, without independent confirmation of health. No automatic routing or RCA thresholds changed.

### Windowed incident replay

Run `python3 -m benchmarks.benchmark_windows "$work/rca" RE2-OB` and repeat for `RE3-OB` and `RE3-TT`. For an authorized trace capture in the same Parquet schema use `python3 -m contextvoyage.latency capture.parquet --at-ms "$BOUNDARY_MS"` with the Unix time in milliseconds and DuckDB installed. The operator gets ranked hypotheses. The service label never enters the ranker.

Compare 150 seconds before the boundary with two consecutive 150-second windows after it. Each operation needs ten positive durations per window. Require a sustained doubling of p95 with a one-millisecond smoothing term or a five-point increase in observed gRPC errors. Missing codes supply no positive error evidence. Halve a caller's score when an affected callee appears on linked parent and child spans in at least ten distinct traces. The separate RPC experiment maps interfaces to lowercased service names using Online Boutique conventions.

| [Cases](../benchmarks/window_results.json) | Service p95 first | Operation first | Propagation first | RPC mapping first | Earlier alerts with propagation |
| --- | ---: | ---: | ---: | ---: | ---: |
| RE3 Online Boutique, development | 1/30 | 0/30 | 0/30 | 28/30 | 0 |
| RE3 Train Ticket, development | 12/30 | 11/30 | 12/30 | 12/30 | 4 |
| RE2 Online Boutique, held-out first repetitions | 13/30 | 12/30 | 19/30 | 11/30 | 0 |

On RE2, propagation found 21/30 within three and RPC mapping found 24/30. The same deployment appears in development and evaluation. The RPC naming assumption transferred poorly at rank one. Earlier controls shift the boundary back 300 seconds. Traffic, missing spans and a known injection time limit generalization. No automatic remediation follows.

### Java compatibility

From a trusted, isolated JDK environment, run `python3 -m contextvoyage.java_compatibility old.jar new.jar Consumer.java` on a minimal consumer selected from a visible SCIP occurrence. The operator supplies both JARs and can supply Java files directly. The checker records hashes, compiles each side separately with processing disabled and distinguishes baseline failure from a compile regression. It does not fetch dependencies, run application code or establish wire compatibility. Missing transitive classes can affect the outcome.

```sh
for v in 1.14.1 1.10.0; do
  curl -fsSL "https://repo.maven.apache.org/maven2/org/apache/commons/commons-csv/$v/commons-csv-$v.jar" -o "$work/csv-$v.jar"
done
python3 -m benchmarks.benchmark_dto "$work"
```

The [Apache Commons CSV comparison](../benchmarks/dto_results.json) uses two synthetic consumers of the real CSVRecord API. Compiling against 1.10.0 after 1.14.1 lost getBytePosition. The getRecordNumber control compiled with both.

For an indexed multi-repository Git workspace with compiler exports, run

```sh
python3 -m contextvoyage.java_compatibility old.jar new.jar --db "$DB" --checkouts "$ROOT" --symbol "$EXACT_SCIP_SYMBOL" --allow api --allow consumer
```

Supply the full versioned symbol. Omit grants only for an authorized full index. Selection requires one visible defining repository and 1–64 distinct Java source files referencing the exact symbol in other checkouts. More than 1,000 occurrences fail selection. Compilation groups pinned, digest-checked blobs by repository. Duplicate basenames within a group are rejected. Other project files are absent. For either mode, repeat `--dependency common.jar --dependency annotations.jar` to append trusted dependencies to both classpaths after the API JAR. The report records their hashes in classpath order. The checker rejects class names duplicated between dependencies or between a dependency and either API. It compares version-specific classes conservatively across all Java versions and ignores module descriptors. Verify that the dependency versions apply to both builds. Treat a failed baseline as inconclusive.

### Concurrent snapshots and search

The [logical overlay experiment](../benchmarks/layer_results.json) stored edge additions, removals, counts and pins for ten Spring HATEOAS revisions with ten workers. Each reconstructed edge set matched a clean build, including multiplicities. These are edge-only comparisons built from full snapshots. The experiment excludes source, search indexes and production lifecycle costs.

```sh
mkdir -p "$work/pair"
for project in spring-hateoas spring-ws; do
  git clone --no-checkout "https://github.com/spring-projects/$project.git" "$work/pair/$project"
done
python3 -m contextvoyage --db "$work/vectors.sqlite" index "$work/pair" --git --code --region-chunks --semantic \\
  --revision spring-hateoas=1da55a60741c97c4391c10c0b68088c1561a24a4 \\
  --revision spring-ws=67bee6682ae57ebed7a3a3e3ce7fc0adcc4741a3
python3 -m benchmarks.benchmark_layers "$work/pair" --vectors "$work/vectors.sqlite"
```

The optional vector replay uses three prompts across three grants, 96 requests and 16 clients. The single-project grants saw 9,048 and 14,871 chunks. Both together saw 23,919. Two Spring WS UTF-16 XML test fixtures failed parsing. Each top-ten result matched the serial scoped result. Concurrent p95 was 11,277 ms including connection setup, grant installation, visible count and exact search. An in-memory experiment materialized three grant-specific matrices in 291 ms using 73,479,168 bytes of vector payload. Its encoding and ranking p95 was 16.39 ms, excluding setup, metadata lookups and response assembly. The timings cover different operations. Do not infer an end-to-end speedup. The prototype assumes immutable grants and index contents and is disabled in production. Omit `--vectors` for the edge test alone.

Add `--content` to the layer command to include file digests and errors, region multiplicity, search text and vector bytes. All [ten concurrent views](../benchmarks/content_layer_results.json) matched their full builds in both directions. Before per-file inference, after five edits, [192 of 212 chunks](../benchmarks/vector_delta_results.json) were replaced in the bytewise comparison. This measures logical rows including embedding bytes. It does not measure FTS postings, query parity, or deployment overhead. The production reader still uses full snapshots.

Run `python3 -m benchmarks.benchmark_vector_cache "$work/vectors.sqlite"` to compare the [optional gateway cache](../GATEWAY.md#optional-semantic-cache) and streaming over fresh restricted connections. The [paired replay](../benchmarks/vector_cache_results.json) verified identical top-ten paths, lines and digests for 96 requests per arm with 16 clients. Local p95 was 10,347 ms streaming and 71 ms warm, after 240 ms of warmup and about 86 MiB of estimated entries. This excludes socket transport and authentication. Three repeated queries and three stable grant sets favor reuse.

## Five follow-up evaluations

These runs use the earlier public projects and disposable work folder. Historical results above describe earlier builds. The new runs separate tuning cases from new samples.

### 1. Planner transfer

```sh
for project in apache/commons-cli apache/commons-validator google/error-prone; do
  git clone --no-checkout "https://github.com/$project.git" "$work/${project##*/}"
done
python3 -m benchmarks.benchmark_transfer "$work" --identifiers
```

Across [30 new Java changes](../benchmarks/identifier_results.json) the planner recovered all target files at five in 22 cases and all method sites in 10 of 21 eligible cases. Disabling bare call and initialism hints produced identical totals. BM25 found 18 file sets and seven method sets. Auto-functions found 20 and 11. No parse errors were reported. The planner still missed all four eligible Error Prone method sets.

### 2. Repair and tool selection

With the local model installed, use a disposable worker without credentials or private data. Run `python3 -m benchmarks.benchmark_mutations "$work/QuixBugs" --run --autonomous`. This executes third-party code. A local encoder ranks real compact MCP descriptions and can retry retrieval once, then select `file_at` for up to three digest-checked 25-line reads. Unhandled choices stop the attempt. The filtered arm considers only the three supported search tools whose required arguments can be supplied from the query. Both selectors use fixed prompts, argument construction and mutation operators.

In the [four-arm replay](../benchmarks/autonomous_results.json), planned and lexical retrieval each passed 8/9, the full selector passed 4/9 and filtering passed 7/9. The initialism change recovered the greatest common divisor case. Filtering was introduced after seeing selector failures. These are repeated development tasks, with the test module known to the evaluator. Passing repairs also matched the reference AST. There was no maintainer review or independent language-model trial.

### 3. Incident timing

```sh
hf download phamquiluan/RCAEval --repo-type dataset --include 'cases.parquet' 're2tt_*_1/traces.parquet' --local-dir "$work/rca"
for folder in "$work"/rca/re2tt_*/; do
  cp "$folder/traces.parquet" "$work/rca/$(basename "$folder").parquet"
done
python3 -m benchmarks.benchmark_windows "$work/rca" RE2-TT --blind
```

Use `python3 -m contextvoyage.latency capture.parquet --scan` to scan up to one hour of RCAEval spans over complete 150-second wall-clock bins without supplying the injection time. Each alert uses one preceding bin and two following bins, so its earliest availability is five minutes after the indicated boundary. Score the first alert only. Across [30 additional Train Ticket injections](../benchmarks/blind_results.json) the scan ranked the cause first 17 times, raised six alerts before injection and abstained once. Given the time, operation scoring found 28, propagation 27 and the service baseline 23. A propagation discount can penalize the real cause. Repeating the same `--blind` command with `RE2-OB` on the [previous Online Boutique cases](../benchmarks/blind_ob_results.json) found 19/30 first, with zero earlier alerts and one abstention. These same cases already informed the earlier comparison. These are injected faults in a known architecture. Performance on naturally occurring outages remains unmeasured.

### 4. Spring and review evidence

Run `python3 -m benchmarks.benchmark_profile_runtime "$HOME/.m2/repository" "$work" --run` in an isolated JDK 17+ environment with trusted Spring 6.2.8 and Micrometer 1.15.1 JARs in the Maven cache and the Commons CSV JARs above. This executes a synthetic Spring context. The [runtime check](../benchmarks/profile_runtime_results.json) matched all 35 configuration selector decisions across seven active profile lists and five expressions. Twenty beans were active. Adding dependencies turned an inconclusive baseline failure into a confirmed API compile regression. This does not validate arbitrary Spring Boot configurations.

After cloning RevHelper below, run `python3 -m benchmarks.benchmark_revhelper "$work/reviews" --by-question`. In the [validation sample](../benchmarks/question_results.json), 58/104 comments with a positive question ratio were labeled useful, compared with 204/262 others. This descriptive split cannot establish causation or justify suppressing a rule. The proposal tool now accounts for recorded comments without ratings.

### 5. Vector stability and concurrency

Run `python3 -m benchmarks.benchmark_vector_delta "$work/QuixBugs" --incremental` with the local model. Compare [previous mixed-file batches](../benchmarks/compact_results.json) with [per-file inference](../benchmarks/stable_results.json). After five edits, the clean-build delta replaced 20 of 212 source chunks, down from 192. The incremental build matched the clean top ten on five queries, up from one. Removing old chunks by path and start alone reduced the new logical layer from 131,072 to 90,112 bytes. These small SQLite files include page overhead. The compact layer requires the exact original base and remains experimental. Add `--concurrency` to synchronize independent writers for the same pinned source pair. Every reconstructed view matched its target. At 1, 10 and 100 simultaneous views, local creation and verification p95 was 61, 380 and 3,121 ms respectively. All 100 layers together occupied 9,011,200 logical bytes. This workload repeats one small change set and excludes embedding inference, base storage and serving queries.

Refresh the pinned two-project semantic index above and run `python3 -m benchmarks.benchmark_vector_cache "$work/vectors.sqlite" --stress`. This [larger workload](../benchmarks/stress_results.json) checks 384 warm reads at 32 clients across six grants, including nested folders, against 18 serial streaming controls. All rankings matched. Warm p95 was 244 ms after 382 ms of warmup, with about 122 MiB of estimated cache entries. The two Spring WS UTF-16 XML fixtures still failed parsing. Timing includes connection setup and scope installation. Repeated prompts and fixed grants limit the result to a local cache workload.

## Additional validation rounds

These measurements extend the previous five rounds. The open-source replays use the same disposable folder layout.

### 6. Explicit Java filenames

Clone `apache/commons-lang`, `apache/commons-compress` and `jhy/jsoup` alongside Commons CLI, Commons Validator and Error Prone. Run `python3 -m benchmarks.benchmark_transfer "$work" --owners`. In the [paired replay](../benchmarks/owner_results.json) a Java filename vote improved complete method sets at five from 10/21 to 11/21 on the previous three projects. It recovered 4/19 with and without the vote on the new three. Complete file sets stayed at 22/30 and 20/30 respectively. Only one Commons Lang change had eligible method sites. All ten of its parent and child snapshots reported a parse error. A separate inspection found a Java test with embedded null characters at the pinned tip. Keep the planner opt-in.

### 7. First alert confidence

For RCAEval captures with unknown fault time, try `python3 -m contextvoyage.latency capture.parquet --scan --strong`. This keeps operations with severity at least two before the caller discount. Run the following after preparing the first repetitions above.

```sh
hf download phamquiluan/RCAEval --repo-type dataset --include 're2ob_*_2/traces.parquet' --local-dir "$work/rca"
for folder in "$work"/rca/re2ob_*_2/; do
  cp "$folder/traces.parquet" "$work/rca/$(basename "$folder").parquet"
done
python3 -m benchmarks.benchmark_alerts "$work/rca"
```

The [alert comparison](../benchmarks/alert_results.json) scores only the earliest completed alert. An alert available before or at injection cannot score a hit. The columns give default and strong counts out of 30 each.

| Cohort | Correct first service | Early alerts | No alert |
| --- | ---: | ---: | ---: |
| Train Ticket, first repetition | 17 → 23 | 6 → 3 | 1 → 2 |
| Online Boutique, first repetition | 19 → 18 | 0 → 0 | 1 → 3 |
| Online Boutique, new second repetition | 19 → 19 | 1 → 0 | 2 → 5 |

On the new repetition the median delay for correct results increased from 241 to 252 seconds. These captures reuse the same system and fault types. Keep the stronger filter optional.

### 8. Spring XML

Run `python3 -m benchmarks.benchmark_xml "$work/pair/spring-ws"`. The [new index](../benchmarks/xml_results.json) reported zero errors across 1,059 files. Both previously failing UTF-16 SOAP fixtures matched the original blob hashes and the first two decoded lines. This check uses a fresh index without embeddings. Historical vector results above used the previous snapshot.

### 9. New coding repairs

On an isolated disposable worker with the sentence encoder installed, run `python3 -m benchmarks.benchmark_verified_repairs "$work/QuixBugs" --run`. This executes pinned third-party programs and recorded edits. The filtered selector found all five requested functions in its first three paths. The coding agent used digest-checked reads and wrote edits before comparing upstream solutions. Every unmodified implementation failed at least one upstream check. The [five fixes](../benchmarks/verified_results.json) passed 40 upstream examples and 250 seeded cases using separate expected-value calculations. All five executable syntax trees matched the reference. These tasks were selected manually. Generated controls came from the same session. The replay does not supply independent maintainer approval or measure model-to-model differences.

### 10. Constrained vector cache

Run `python3 -m benchmarks.benchmark_budget "$work/vectors.sqlite"` with the two-project semantic snapshot above. The [budget replay](../benchmarks/budget_results.json) used four clients, four alternating grants and 24 requests at each of 22, 27 and 32 MiB. All 72 rankings matched streaming. After warmup the combined grant never retried its oversized matrix. Smaller entries still competed for space, causing 6, 14 and 14 build attempts respectively. Local p95 was 554, 284 and 284 ms. This measures one repeated query against the pre-XML-refresh vector snapshot. Memory limits cover estimated retained entries. Streaming and inference require additional memory.

## Rounds 11 through 20

Use the previous disposable workspace, model and repository layout. The recorded runs pin public inputs. Results from repeated tasks inform development decisions.

### 11. Java literal parsing

Run `python3 -m benchmarks.benchmark_java_literals "$work"`. The [two Apache snapshots](../benchmarks/literal_results.json) indexed 704 Commons Lang files and 248 Commons Text files without errors, recovering two and six test methods respectively. A grammar retry temporarily substitutes one byte per null character. It requires a clean syntax tree and checks every substitution lies inside a string fragment. The extractor reads original bytes. This check never executes the indexed Java programs.

### 12 and 13. Method localization

```sh
for project in apache/commons-collections FasterXML/jackson-core square/javapoet; do
  git clone --no-checkout "https://github.com/$project.git" "$work/${project##*/}"
done
python3 -m benchmarks.benchmark_method_votes "$work"
python3 -m benchmarks.benchmark_method_votes "$work" --camel
```

The [first comparison](../benchmarks/method_vote_results.json) measures linking Javadoc hits to the next method and deferring the third and later same-name overloads on broad questions. Neither experiment improved complete method sets. Javadoc matching reduced mean method-site recall in Commons Collections from 0.10 to 0.05 and in Commons Lang from 0.007 to zero. Both experiments stay out of normal lookups. The previous projects were Commons Lang, Commons Compress and jsoup. The new projects were Commons Collections, Jackson Core and JavaPoet. Each contributed ten commit subjects. Generic merge messages provide little evidence. The complete method-set metric also penalizes changes touching more than five sites.

The [second comparison](../benchmarks/camel_results.json) added unqualified lower camel-case names without requiring parentheses. It recovered one additional method set in Commons Collections, moving the new cohort from 1/22 to 2/22 at five. The previous cohort stayed at 4/19. The change followed inspection of missed subjects and is a tuning result. All 60 parent and child snapshots parsed without errors. Keep planned retrieval opt-in.

### 14 and 15. Incident timing

```sh
hf download phamquiluan/RCAEval --repo-type dataset --include 're2tt_*_2/traces.parquet' --local-dir "$work/rca"
for folder in "$work"/rca/re2tt_*_2/; do
  cp "$folder/traces.parquet" "$work/rca/$(basename "$folder").parquet"
done
python3 -m benchmarks.benchmark_alerts "$work/rca" --timing
python3 -m contextvoyage.latency capture.parquet --scan --strong --bin-seconds 75
```

The [timing comparison](../benchmarks/timing_results.json) also requires the first Train Ticket repetition and second Online Boutique repetition. Scan output includes `available_ms`, the end of the second observation bin. The operator accepts 75 or 150 seconds. The default stays at 150. Each arm scores its first alert, with early alerts counted as failures. On the new 30 Train Ticket injections the results were

| Setting | Correct | Early | Silent | Median delay for correct alerts |
| --- | ---: | ---: | ---: | ---: |
| 150 seconds | 12 | 12 | 0 | 247.5 s |
| 150 seconds, strong | 20 | 5 | 0 | 250 s |
| 75 seconds | 5 | 21 | 0 | 106 s |
| 75 seconds, strong | 18 | 6 | 1 | 117 s |
| Earliest of short strong and long normal | 9 | 14 | 0 | 125 s |

Delays cover different subsets of correct cases. Taking the first alert from either detector increased early alerts and stays in the benchmark. Short bins have fewer observations and can miss low-traffic operations.

### 16. Seven additional repairs

Run `python3 -m benchmarks.benchmark_verified_repairs "$work/QuixBugs" --run --additional` only on a disposable isolated worker. It executes pinned code and recorded edits. Six natural-language queries located the target within three paths. Heap sorting required a retry with the known identifier. The [seven recorded edits](../benchmarks/extra_repair_results.json) passed 49 upstream examples and 352 generated cases, including two extra checks for wrapping with leading spaces. Five matched the reference AST. Next permutation and text wrapping used different implementations. This was one coding session with known tasks and self-authored controls. Maintainers did not review the fixes.

### 17. Independent feedback files

Run `python3 -m contextvoyage.review_policy rules.json feedback.json --holdout validation.json`. The holdout must use disjoint comment IDs. The report counts additional comments that would be hidden, including useful and unrated ones. Categories without holdout coverage are listed separately. The held-out labels never change the proposal.

Run `python3 -m benchmarks.benchmark_revhelper "$work/reviews" --holdout` after cloning RevHelper below. Using 1,116 evaluation labels, the [frozen proposal](../benchmarks/review_holdout_results.json) suppressed neither category and would hide zero of 366 validation comments. This does not validate the effect of a real suppression or measure ContextVoyage user satisfaction.

### 18. Java classpath ambiguity

Repeat the [Commons CSV check](#java-compatibility). The [duplicate control](../benchmarks/dto_results.json) supplied an older API JAR again as a dependency and was rejected. A missing class could otherwise resolve from the old API. The Spring runtime comparison with separate dependencies still matched 35 decisions.

### 19. Cache memory

Repeat the two-project `--stress` and budget replays. Sharing path and digest strings only within a single visible matrix reduced the [estimated cache size](../benchmarks/packed_stress_results.json) from 128,254,681 to 112,344,825 bytes. All 384 reads matched serial controls. Warm p95 increased from 244 to 254 ms. At 32 MiB the [budget comparison](../benchmarks/packed_results.json) recorded six build attempts after warmup, down from 14. At 22 MiB attempts rose from six to eight. Concurrent request order affects eviction. These timings use the earlier pinned vector snapshot and do not establish a latency improvement.

### 20. Source-search recovery

Run `python3 -m benchmarks.benchmark_vector_delta "$work/QuixBugs" --recover`. The [offline recovery test](../benchmarks/recovery_results.json) checks hashes of closed base and layer files, rejects a mismatched base, recreates search tables in a disposable database, checks SQLite and FTS integrity and compares all 212 chunks and vectors to a clean build. All 20 literal, BM25, semantic and hybrid rankings matched. Local restoration took about 17 ms excluding fingerprint generation and parity checks. Fingerprints assume trusted immutable inputs. This experiment omits graph tables, policy, publication, rollback and live reader failover. Never serve its partial database.

## Rounds 21 through 40

### 21–25. Finding the changed Java methods

Use the Java grammar and full public history. The [paired results](../benchmarks/prompt_results.json) include commit IDs, counts, latency and response sizes. The script indexes only the parent for retrieval. The child supplies the retrospective prompt and scoring labels. Commit messages can name the solution, so these results cannot predict performance on an unseen developer request.

```sh
for project in apache/commons-math apache/commons-net junit-team/junit4 google/guava; do
  git clone --no-checkout "https://github.com/$project.git" "$work/${project##*/}"
done
python3 -m benchmarks.benchmark_prompt_evidence "$work"
```

21. Added four projects with ten eligible changes each, including Guava's `guava/src/`. All 40 parent indexes reported zero parse errors. The subject alone recovered every changed production file in the first five results for 20 changes. All modified method sites were present in the top five for 9 of 25 changes with site labels.
22. Removing merge prefixes and pull request suffixes left both totals unchanged.
23. Adding up to 512 characters of cleaned subject and body reached 21/40 file cases and 10/25 method cases.
24. Searching the explicit identifiers when present reached 20/40 and 11/25. Guava gained two file cases while Commons Net and JUnit each lost one. Planned lookup now recognizes explicit Java references like `Cart::total` and single names inside backticks. These hints use the caller's visible symbols.
25. Combining detail, function and identifier rankings by reciprocal rank reached 23/40 and 10/25 with three retrievals. The replay sums response bytes and request latency. Automatic rewriting and fusion remain experimental.

### 26–29. Incident alerts and Spring configuration

Use DuckDB with the [RCAEval dataset](https://huggingface.co/datasets/phamquiluan/RCAEval). Keep the cases table separate from detector inputs.

```sh
hf download phamquiluan/RCAEval --repo-type dataset --include 'cases.parquet' 're2ob_*_3/traces.parquet' 're2tt_*_3/traces.parquet' --local-dir "$work/rca"
for folder in "$work"/rca/re2*_3; do
  cp "$folder/traces.parquet" "$folder.parquet"
done
python3 -m benchmarks.benchmark_detection "$work/rca"
python3 -m contextvoyage.latency capture.parquet --scan --batched --strong --bin-seconds 75
```

26. The [third repetitions](../benchmarks/detection_results.json) cover 30 OB and 30 TT injected faults. A correct first alert must be available after injection and rank the labeled service first. The normal scan got 28/60 correct. Strong filtering reached 39/60, with five early alarms, twelve wrong services and four silent cases.
27. `--batched` aggregates shared bins in memory. All alert lists matched the loop at both 150 and 75 seconds. Median 150-second scan runtime fell from 250 to 100 ms on OB and 362 to 166 ms on TT in this local run. Use a bounded worker for dense captures. The one-hour limit bounds time coverage only.
28. `--corroborated` retains strong alerts or shifts with at least 50 observations per bin and sustained increases of 50 ms or ten percentage points of errors. It scored 38/60. Short strong windows reached 42/60 with seven early alerts and eleven wrong services. Median delay among correct predictions was 114.5 seconds on OB and 132.5 seconds on TT. Defaults stay unchanged. Injected faults do not establish natural outage accuracy.
29. Spring imports now accept an [explicitly approved sibling](SPRING.md) with the optional prefix. A missing approved blob still fails refresh. The pinned regression tests cover precedence, private values and rollback after a nested import.

### 30–32. Repair and tool choice

Use the QuixBugs checkout and the local encoder described above. Run the repair command only on a disposable isolated worker without credentials. It executes third-party Python.

```sh
python3 -m benchmarks.benchmark_verified_repairs "$work/QuixBugs" --remaining --run
python3 -m benchmarks.benchmark_tool_retry "$work/QuixBugs"
```

30. [Five more repairs](../benchmarks/remaining_repairs.json) cover flattening, Hanoi, postfix conversion, square roots and knapsack. All originals failed or timed out. All edits passed 37 upstream examples. The runner excludes knapsack cases above 100,000 capacity-by-item cells, skipping the same large example as upstream. Square root needed a second lookup by identifier.
31. All five passed 254 generated examples, including exhaustive small knapsack subset comparisons and Hanoi moves derived from binary positions. Four executable syntax trees matched the upstream reference. Square root passed tolerance checks with a different expression. These are recorded agent edits with test acceptance only. No maintainer acceptance is implied.
32. [Prompt-only MCP selection](../benchmarks/tool_retry_results.json) read the target among up to three files for 28/31 JSON tasks in 110 calls. Always adding a second query with underscores or initials took 219 or 176 calls respectively. Neither increased coverage. This tests an encoder choosing among filtered tools, with predetermined arguments and a digest-bound read.

### 33–35. Review decisions and Java platforms

```sh
python3 -m contextvoyage.review_policy rules.json feedback.json --holdout validation.json > shadow.json
python3 -m contextvoyage.review_policy rules.json feedback.json --holdout validation.json --verify shadow.json
python3 -m contextvoyage.java_compatibility before.jar after.jar Consumer.java --release 11
```

33. Verification recomputes the complete proposal including rollback rules and both sets of labeled records. A changed report or changed evidence fails verification. Regenerate reports created before the evidence digests were added.
34. Newly suppressed categories with fewer than ten held-out usefulness ratings, missing ratings or any useful comment hidden block verification with a nonzero exit. The [RevHelper replay](../benchmarks/review_holdout_results.json) returned unchanged on 1,116 training and 366 validation labels. These are historical comment categories. A local developer pilot is still needed. Verification never writes rules and all changes require human review.
35. Use the same optional `--release` with explicit sources or selected indexed consumers. Repeat the [Commons CSV exercise](#java-compatibility) on JDK 17 or later. The [platform control](../benchmarks/dto_results.json) using Stream.toList failed its Java 11 baseline and compiled on both sides at 17. A failed baseline cannot establish an API regression.

### 36–40. Snapshot recovery and permissions

Use closed, trusted, rollback-journal Git indexes in a private directory. Prevent concurrent writers. Save the reported head SHA-256 separately with the original revision manifest. Set `EXPECTED_SHA256` from that trusted record when recovering.

```sh
python3 -m contextvoyage.snapshot_delta create base.sqlite head.sqlite change.delta
python3 -m contextvoyage.snapshot_delta restore base.sqlite change.delta recovered.sqlite --expected "$EXPECTED_SHA256"
python3 -m benchmarks.benchmark_snapshot_delta "$work/spring-hateoas"
python3 -m benchmarks.benchmark_vector_cache "$work/vectors.sqlite" --mixed
```

36. The [Spring HATEOAS drill](../benchmarks/snapshot_delta_results.json) stored changed 4 KiB blocks for three seeded indexes. Delta sizes ranged from 7% to 13% of full size. Recovery still reads the base and writes a full file. Budget disk space accordingly. This is an offline transfer format.
37. Restore checks base and target digests, block boundaries, current format, generation, revision syntax, SQLite integrity and foreign keys. Wrong bases, damaged records, WAL files, sidecars and existing destinations fail closed. Publication requires filesystem hard links and creates a new private file. Check expected repository pins before serving.
38. Each recovered index matched the original bytes. Sixteen workers compared 192 scoped literal searches across production and test folders with the original heads.
39. A temporary symlink switched to each recovered copy and back. Existing readers retained their pins and new readers observed the requested revision. The drill changes no deployment settings. Use the normal publication process for live rollouts and retain a known good generation.
40. The [mixed semantic workload](../benchmarks/mixed_results.json) uses the pinned two-project vector index, 48 clients, seven grants and a 128 MiB cache budget. All 672 requests matched 21 serial controls, including 96 empty results. Warm p95 was 429 ms locally. A restricted reader with zero visible chunks now returns immediately without encoding a query. This in-process trial excludes network and gateway authentication time.

## Review policy proposals

Run `python3 -m contextvoyage.review_policy rules.json feedback.json > proposal.json` privately. Supply the category-to-rule object and an array of events with distinct comment IDs, a rule name such as `removed_route:.java` and optional boolean `useful`, `correct` and `resolved` labels. Missing labels stay unknown. Proposals include current and proposed hashes, rollback rules and Wilson intervals. Supply one event for every observed comment, including those with no feedback. Suppression requires ten or more explicit usefulness votes and a 95% upper bound below 50% even when every unrated observation is assumed useful. The report separates that sensitivity check from the interval over actual votes. Unreported comments cannot enter the denominator. These are pilot thresholds. Review a shadow replay, verify the current hash and obtain human approval before manually adopting the proposed rules. The utility never edits a running policy.

```sh
git clone --no-checkout https://github.com/masud-technope/RevHelper-Replication-Package-MSR2017.git "$work/reviews"
python3 -m benchmarks.benchmark_revhelper "$work/reviews"
```

[RevHelper label replay](../benchmarks/revhelper_results.json) reproduced 618 useful labels among 1,116 evaluation rows and 262 among 366 validation rows. The dataset checks aggregation on human review comments. ContextVoyage's own usefulness rate remains unknown.

## Compare agent outcomes

Use this offline scorer to compare an agent with ordinary search (`grep`) against the same agent with search and ContextVoyage (`grep+context`). Run both on the same pinned checkouts with the same model and token budget. Randomize order and reset the agent between attempts. Freeze labels independently before running the agents. Keep private trials and their labels outside the checkout.

The example below uses fictional trial records to demonstrate the format. The scorer only reads JSON. It does not launch agents, run patches or validate human judgments.

```sh
work=$(mktemp -d)
cat > "$work/labels.json" <<'JSON'
[{"id":"change1","task":"coding","independent":true,"revisions":{"shop/":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}]
JSON
cat > "$work/trials.json" <<'JSON'
[
  {"id":"change1","arm":"grep","model":"demo","token_budget":5000,"revisions":{"shop/":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},"adjudicated":true,"completed":true,"accepted":false,"tests_passed":false,"tokens":3000,"tool_calls":7,"latency_ms":9000,"cost":0.03},
  {"id":"change1","arm":"grep+context","model":"demo","token_budget":5000,"revisions":{"shop/":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},"adjudicated":true,"completed":true,"accepted":true,"tests_passed":true,"tokens":2800,"tool_calls":5,"latency_ms":8000,"cost":0.03}
]
JSON
python3 -m benchmarks.benchmark_outcomes "$work/labels.json" "$work/trials.json"
```

| Task | Independent labels and trial results | Successful outcome |
| --- | --- | --- |
| `coding` | Record `tests_passed` and independent `accepted` on each trial | Both are true |
| `review` | Put distinct finding IDs in the label's `expected` array and adjudicated IDs in each trial's `found` array | All expected findings and no extras |
| `incident` | Use the same arrays for service and mechanism pairs, such as `["warehouse/timeout"]` | Exact agreement, including multiple failures |

Include clean reviews and quiet periods with `expected: []`. An unfinished run counts as a failure even if its output is empty. Reported precision and recall count individual findings. Success requires completion. Compare wins, losses, the success difference in percentage points, mean usage and total cost divided by successes. Use one cost unit throughout. A null ratio means the denominator was zero.

For the five-condition study, supply one trial per case for each of `grep`, `lexical`, `graph`, `hybrid` and `planned`. Keep ordinary search available throughout. Add indexed text, then symbol navigation, then hybrid retrieval with contracts, then planned lookup. Record the same model, budget and revisions for each case across conditions. Run `python3 -m benchmarks.benchmark_outcomes labels.json trials.json --five-arms`. The report compares each condition against grep. Missing, duplicate or mismatched trials fail validation. The runner providing the trial data must enforce tool access and record independent acceptance.

### Separate retrieval from task completion

For Java history, run `python3 -m benchmarks.benchmark_git_context "$REPO" --revision "$SHA" --count 30 --method-context` from this checkout with the Java grammar installed. This adds `context` to the baseline strategies and uses region-aligned source for every arm. Add `--semantic` for the pinned local model. Use a full commit ID and keep the time cutoff consistent.

For the [Spring localization experiment](#spring-localization-experiment), add `--arm context` to `benchmark_shadow`. The agent can request ranked methods, dependency citations, literal search and numbered file reads. With `--first-lookup`, the context arm uses the original question and spends a turn. Labels remain local. The chosen model endpoint receives questions and retrieved evidence, so only use an approved endpoint. These runs measure file localization separately from the outcomes above.

## Agent lookup replay

The [26 December development results](../benchmarks/agent_context_results.json) cover three public service graphs, the five PetClinic questions, 60 historical changes and two synthetic checks. They use Python 3.13.7, optional Java parsing, SQLite and the [pinned local MiniLM model](DISCOVERY.md). No agent generated patches or comments in this replay.

### Structured questions

The pinned PetClinic index contained 149 files and no parse errors. Automatic, guided and focused method lookup returned the exact files and method locations on all five questions including the negative. They reported no truncation. We checked each label against source at the pin. For example, the bulk visits handler starts at line 72, while another overload of `read` starts at line 67. The first five BM25 files covered two of the four positives. Semantic, hybrid and reranked search covered all four but each supplied extra files and none abstained on the negative. These questions include the method and route. They test route resolution with a strong hint.

### Historical changes

The history runner takes the latest eligible first-parent changes through each pin. It searches the parent using the commit subject, then scores files modified under `src/main/java` and previously existing methods that intersect old-side edits. It excludes additions, deletions, renames without modifications and test sources from the file answer key. A hit requires **all** locations in the first five. The method columns use `function_sites@5` with file, name and declaration start line. The JSON also includes `functions@5` by file and name for comparison. The second column for each project counts cases with at least one correct file.

| Strategy | PetClinic all files | Any | All methods | Train Ticket all files | Any | All methods |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Automatic | 9/30 | 18/30 | 2/22 | 3/30 | 10/30 | 0/28 |
| Automatic with `kind=functions` | 6/30 | 14/30 | 4/22 | 2/30 | 10/30 | 0/28 |
| Guided | 5/30 | 14/30 | 2/22 | 0/30 | 2/30 | 0/28 |
| BM25 | 5/30 | 9/30 | 1/22 | 1/30 | 9/30 | 0/28 |
| Semantic | 4/30 | 9/30 | 1/22 | 1/30 | 9/30 | 0/28 |
| Hybrid | 5/30 | 13/30 | 1/22 | 3/30 | 8/30 | 0/28 |
| Rerank | 5/30 | 13/30 | 1/22 | 2/30 | 8/30 | 0/28 |

For locating files, automatic lookup covered every target in 12 of 60 cases. The method query covered every target method in 4 of 50 cases and at least one in 12. File-oriented automatic lookup covered all methods in 2 cases and at least one in 8. BM25 covered all methods in 1 case and at least one in 8. Use `kind=functions` when the task is to locate methods. It can spend several result slots on one file.

Five PetClinic and 24 Train Ticket changes touched more than five eligible files. Seven and 25 respectively had more than five target methods. We retained these cases. Automatic lookup recovered a mean 39.1% and 13.2% of target files per change. The respective BM25 means were 20.4% and 8.4%. One Train Ticket parent and two heads had parse errors. The changed-line filter kept 89 of 111 PetClinic candidates and 109 of 148 Train Ticket candidates. Every excluded citation was on an unchanged line. This measures eligibility, without assigning a correctness label to any suggestion.

We used PetClinic during ranking development. Train Ticket had already been used to develop service extraction. Commit subjects can be terse, include a solution or describe a broad merge. The default cutoff includes all dates. These proxies leave method localization and independent validation open. For a prospective study choose a cutoff after model training with `--after` in epoch seconds and keep the [paired human trials](READINESS.md#run-a-paired-historical-study) separate.

With full local histories, set `$SPRING` to a workspace containing the PetClinic repository as `petclinic`, and `$TRAIN` to the Train Ticket repository. Prepare the same MiniLM model or omit `--semantic` and its dependent strategies for a lexical comparison.

```sh
db=$(mktemp -d)/routes.sqlite
python3 -m contextvoyage --db "$db" index "$SPRING" --git --code --semantic \
  --revision petclinic=d7f2bb11fb82f8d9de7ce894f920fa8ca5dfda63
python3 -m benchmarks.benchmark_context benchmarks/spring_shadow.json --db "$db" \
  --strategy auto --strategy auto-functions --strategy guided --strategy bm25 --strategy semantic --strategy hybrid --strategy rerank
python3 -m benchmarks.benchmark_git_context "$SPRING/petclinic" --count 30 --semantic \
  --revision 0c39b29a45925503fabdffa810e25ca330b21f17
python3 -m benchmarks.benchmark_git_context "$TRAIN" --count 30 --semantic \
  --revision 313886e99befb94be6cd45f085c98e0019f59829
```

### Snapshot checks

We checked five pinned PetClinic changes on a filesystem supporting copy-on-write. For each change we indexed the first parent with `--git --code`, then built the head both [from the base](CONTEXT.md#choose-the-right-revision) and in a fresh database. The [recorded runs](../benchmarks/agent_context_results.json) list the pins, tables and prompts. Across the five runs the seeded indexes reprocessed 87 files and removed 31. Clean builds indexed 596 files. Each pair agreed on all 14 compared tables. All 40 file and function queries and all 43 review candidates agreed across the runs. We ignored timestamps and generation IDs when comparing query results. All base files kept their original digests. This checks the tested SQLite snapshots. Filesystem support and rollback journal mode determine whether block sharing is available.

### Compiler check

With a trusted JDK, Maven, scip-java, the Java grammar and the `scip` extra, run `python3 -m benchmarks.benchmark_scip` in an isolated environment. It builds a synthetic provider and a separate Maven consumer, downloads build dependencies and places the Maven repository in temporary storage. The run with JDK 21.0.7, Maven 3.9.16 and scip-java 0.12.3 imported 26 occurrences. A second refresh reused both exports. `references` returned one local and one cross-JAR caller of `Api.buy`. Restricting the grant to the provider left only the local caller. `symbol_occurrences` found the `Api.Order` type definition and three references, including `Handler.java` in the consumer. Requesting version 1.1 against the indexed 1.0 returned zero exact results. With `versions=all` the same lookup returned four candidates marked `exact=false`, or three when scoped to the provider. This exercises [commit-bound imports](CONTEXT.md#refresh-compiler-exports-with-git) and syntax-confirmed invocations. Larger builds and dynamic dispatch need separate checks.

## Spring localization experiment

The [recorded experiment snapshot](https://github.com/linson007/contextvoyage/blob/be9554f/benchmarks/spring_shadow_results.json) was checked in on 24 December 2026. It covers 80 trials on [Spring PetClinic microservices](https://github.com/spring-petclinic/spring-petclinic-microservices/tree/d7f2bb11fb82f8d9de7ce894f920fa8ca5dfda63). The [five questions](../benchmarks/spring_shadow.json) cover four cross-service file sets and one absent endpoint. Each trial had five turns including the answer. An exact result requires the complete expected file set with no extras. The [recorded runs](../benchmarks/spring_shadow_results.json) also include positive File@5, tokens, latency and action choices.

| Available tools | Model chose first action | Supplied first lookup | Mean tokens with supplied lookup |
| --- | ---: | ---: | ---: |
| Literal | 2/5 | 2/5 | 1,748 |
| BM25 | 4/5 | 3/5 | 2,960 |
| Semantic | 4/5 | 4/5 | 3,590 |
| Hybrid | 3/5 | 4/5 | 3,130 |
| Native graph | 4/5 | 5/5 | 2,341 |
| Native + Graphify | 4/5 | 5/5 | 5,209 |
| Native + Repowise | 4/5 | 5/5 | 3,087 |
| Native + both | 4/5 | 5/5 | 4,276 |

With free choice the local model never called the graph. Two incomplete trials counted as failures. In the second condition the first action used a path substring from the question and spent one turn. The graph arms used one hop of `explore_dependencies`. All graph arms could also read pages, search literal substrings and request lexical search. The literal baseline uses the index's line scanner. Restricted lexical search ranks by local overlap. These runs preceded the separate `locate_code` tool. The sample is too small to establish a general provider advantage. Start with native and measure any provider on the tasks where its additional evidence matters.

### Direct route lookup after the experiment

A separate manual local replay of the same five questions through `locate_code` used the updated extractor and no model. Native matched all five expected file sets. Combined returned all expected files and added a JavaScript client to the controller-only question. Filtering that query with `--kind implementations` returned just the controller. That replay used an updated file inventory that included profile files. The linked JSON records the earlier model trials.

### Repeat the comparison

1. Check out the pinned tree as `petclinic` under an isolated workspace. To initialize the Repowise workspace, the experiment also included a second Git checkout named `contracts` with an empty OpenAPI paths object. The folder grant excluded this second checkout.
2. Prepare the [local embedding model](DISCOVERY.md). Index the workspace with `--git --code --semantic`. For provider arms follow the [export and import guide](PROVIDERS.md). The run used Graphify 0.9.132 with `graphify extract . --code-only` and Repowise 0.65.0 with `repowise init . --no-prose --yes --embedder mock`. The operator attested Graphify's exact snapshot. There were 1,021 active Graphify links and 47 active Repowise links. Review skipped records and extraction warnings before drawing conclusions.
3. Set `MODEL_URL` to the approved chat API base ending in /v1 and `CONTEXTVOYAGE_MODEL_TOKEN` if needed. We used a local Qwen3.6-35B-A3B-Q4_K_M model with reasoning disabled and alias `local-review`. Run once as shown and once with `--first-lookup`. Seed 42 controls arm order. The CLI exits 2 if any trial is incomplete. For native-only testing omit the three provider arms.

```sh
python3 -m benchmarks.benchmark_shadow benchmarks/spring_shadow.json --db "$DB" \
  --allow petclinic --endpoint "$MODEL_URL" --model local-review --turns 5 --seed 42 \
  --arm literal --arm bm25 --arm semantic --arm hybrid --arm native \
  --arm native+graphify --arm native+repowise --arm combined
```

## Build cases from your own history

The public tests cannot tell you how well ContextVoyage works on your code. `benchmark_cases` proposes cases from your Git history for your team to review.

```sh
python3 -m benchmarks.benchmark_cases mine "$REPO" --after 2026-01-01 > cases.json
python3 -m benchmarks.benchmark_cases pairs cases.json > pairs.json
```

`mine` pairs each fix with the commit that probably caused it and a clean commit of similar size. The suspected cause comes from `git blame` and is often wrong. Check each case against the incident, list its `expected` findings, then set `reviewed` to true. `pairs` stops if no case is reviewed or a reviewed case has no expected findings.

### Results on public Java projects

The [original results](../benchmarks/java_cases_results.json) supply the pins and the regular expressions for the [latest replay](../benchmarks/agent_context_results.json). Both runs use quoted service names as a proxy. The latest matcher recovered 97 of 101 pairs, up from 90. Two additional Train Ticket pairs were test-only. The Train Ticket client missed by the matcher uses a different path from the target controller. The three remaining PiggyMetrics names appear in OAuth client registration. We left them unmatched. Train Ticket reported nine parse errors and PiggyMetrics one. Mall Swarm had none.

| Project | Previous | Latest | Extra |
| --- | ---: | ---: | ---: |
| Train Ticket | 85/90 | 89/90 | 2 |
| Mall Swarm | 5/5 | 5/5 | 0 |
| PiggyMetrics | 0/6 | 3/6 | 0 |

From trusted local copies with HEAD at the recorded pins, run the following.

```sh
python3 -m benchmarks.benchmark_cases services "$TRAIN" --pattern 'ts-[a-z0-9-]+-service'
python3 -m benchmarks.benchmark_cases services "$MALL" --pattern 'mall-[a-z-]+'
python3 -m benchmarks.benchmark_cases services "$PIG" --pattern '[a-z]+-service'
```

The original experiment recorded the following tuning history.

| Project | Service links found | Wrong or test-only | Used for tuning |
| --- | ---: | ---: | --- |
| train-ticket | 85 of 90 | 2 | Yes. It was 33 before private URL helpers were followed |
| mall-swarm | 5 of 5 | 0 | No |
| piggymetrics | 0 of 6 | 0 | No. Three expected links are not calls. Three are missed because of Spring Cloud Config |

We also tried to predict which files were edited in the same commit, starting from one of them. Searching for the class name did better than following direct calls.

| Project | Files to find | Direct calls: correct of suggested | Text search: correct of suggested |
| --- | ---: | ---: | ---: |
| PetClinic, 12 commits | 130 | 4 of 11 | 19 of 51 |
| Apollo, 3 commits | 28 | 3 of 30 | 7 of 39 |

Files edited together do not always depend on each other. Use both search and the graph when you look for related files.

## Historical review pairs

Use `python3 -m benchmarks.benchmark_regressions "$REPO" --fix "$FIX_SHA"` to inspect changed paths and blame deleted lines on the fix's first parent. Pure additions have no blame candidates. Moves, formatting and intervening changes can mislead attribution. Manually verify against linked incidents, reversions and PRs. Select a distinct reviewed clean control for every regression. Use full commit IDs and an exhaustive set of expected path and category pairs.

```json
[{"fix":"FIX_SHA","introduced":"INTRO_SHA","clean":"CLEAN_SHA","expected":[{"path":"api.py","category":"removed_route"}]}]
```

Run `python3 -m benchmarks.benchmark_regressions "$REPO" --pairs pairs.json --after "$CUTOFF_EPOCH"`. The exclusive commit time cutoff applies to all three commits. Set it after the model training period. The runner compares first-parent snapshots without checking out code, requires the introduction to be an ancestor of the fix, and reports native candidate precision and recall, unmatched findings and false alarms on clean controls. A path and category count once per review. Use [outcome scoring](CONTEXT.md#evaluate-retrieval-and-outcomes) for independently labeled model drafts and human controls.

## Follow up on review drafts

Save the initial shadow report. Repeat the [graded review](CONTEXT.md#filter-review-suggestions-in-shadow-mode) five times against the final head with the same base, configuration and feedback. Run the following on those private reports.

```sh
python3 -m benchmarks.benchmark_followup initial.json final1.json final2.json final3.json final4.json final5.json --checkouts "$CHECKOUTS"
```

The addressed proxy counts a draft if its path, category and relationship are absent from verified candidates in all five final runs. The runner rejects inconsistent pins, configuration changes, parse errors, skips and abstentions. Omitting `--checkouts` skips the line comparison. With trusted Git history, outdated measures changes to the cited head line. Base-only citations and generated artifacts lack that measure. Renames can affect both results. A repeated model response can be correlated across runs. Review usefulness and causal resolution still need independent labels.

## Incident replay

Run `python3 -m benchmarks.benchmark_incidents` for the 35 synthetic OTLP cases. Adding `--paired-quiet` creates a matching healthy trace for every confirmed cause. The 58-case run correctly located and classified all 23 positive cases and abstained on all 35 negatives. No primary site was reported on the 24 quiet traces. Synthetic fixtures use the same limited failure vocabulary as the classifier. For historical data, prepare the corresponding [deployed snapshot](CONTEXT.md#choose-the-right-revision) with the traces in scope. Run `python3 -m benchmarks.benchmark_incidents --db "$DB" --cases labels.json` once per snapshot. Use independent incident labels and include quiet traces with visible successful spans. Missing telemetry cannot count as a correct abstention.

```json
[
  {"id":"incident-01","environment":"prod","trace":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","status":"likely","service":"warehouse","cause":"timeout"},
  {"id":"quiet-01","environment":"prod","trace":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","status":"no_observed_failure","cause":null}
]
```

For a stricter historical cohort add `--paired-quiet`, identify the same service on both labels and set `"pair":"warehouse-01"` on both. Each pair needs distinct traces, one confirmed cause and one quiet trace in the same environment. Both traces must carry the same full service revision. With `--views`, set the same view and prefix on both labels to verify that revision against the selected checkout. Duplicate trace IDs, missing revisions and mixed deployments fail the check. Precision counts correct diagnoses per primary prediction and recall counts correct diagnoses per confirmed cause. A correct diagnosis requires the expected status, service and supported mechanism. Inspect `quiet_false_alarms` and `failures` separately.

Keep these labels and reports private. Start with offline evaluation, log suggestions silently on consenting teams, then compare against human controls with randomized assignment before expanding. Track per-category usefulness, addressed and outdated rates, false alarms, cost and latency. Public fixtures cannot establish production outcomes.

### Replay across deployments and collect feedback

Use [named views](CONTEXT.md#named-views-and-rolling-deployments) with `python3 -m benchmarks.benchmark_incidents --views views.json --cases labels.json`. Add `"view":"blue"` to each example label and `"prefix":"warehouse/"` to each confirmed cause for the corresponding checkout. Include at least one quiet control per view. The runner checks snapshot pins and the labeled service's visible trace revision. Keep independent ground truth separate from the results.

For historical regression pairs, add `--guards` to `benchmark_regressions` to score comparison changes and false alarms using the same cutoff. Label those changes independently before replay. For human outcomes, run `benchmark_followup` as above and use the emitted comment IDs to join an exported JSON array through `--outcomes outcomes.json`.

```json
[{"id":"ID_FROM_RUN","useful":true,"correct":true,"resolved":false}]
```

The summary includes explicit labels alongside the five-run addressed proxy and optional Git line changes. Save the returned `feedback` array as input to `contextvoyage.review --feedback`. Only explicit usefulness votes enter suppression. New reports retain the selected extension-specific rule, such as `removed_route:.java`. Earlier reports use the category. Missing labels stay unknown.

## Retrieval and capacity experiments

Build one fixed and one region-aligned snapshot of the pinned PetClinic fixture. Use the same checkout prefix and local model for both.

```sh
python3 -m contextvoyage --db fixed.sqlite index "$CHECKOUTS" --git --code --semantic
python3 -m contextvoyage --db aligned.sqlite index "$CHECKOUTS" --git --code --semantic --region-chunks
for db in fixed.sqlite aligned.sqlite; do
  python3 -m benchmarks.benchmark_context benchmarks/spring_shadow.json --db "$db" \
    --strategy guided --strategy bm25 --strategy semantic --strategy hybrid --strategy rerank
  python3 -m benchmarks.benchmark_rank "$db" benchmarks/spring_shadow.json --allow petclinic
done
python3 -m benchmarks.benchmark_capacity --repos 200 --clients 16 --requests 400
python3 -m benchmarks.benchmark_capacity --repos 200 --clients 16 --requests 400 --method-context
```

The guided strategy calls `locate_code`. The model-driven `benchmark_shadow` also accepts `--arm guided`, `--arm auto` and `--arm rerank`. The ranking experiment builds eight in-memory hash tables over visible vectors only. It compares approximate and exact chunk neighbors, then fits a linear reranker on other questions' hybrid candidates while holding one question out. File scores count only eligible positive questions. This small experiment cannot estimate performance on independent repositories.

The [recorded replay](../benchmarks/context_pilot_results.json) counted a hit when all required files appeared in the first five results. The fifth question tests absence and is excluded from File@5.

| Chunk boundaries | Chunks | BM25 | Semantic | Hybrid | Fixed reranker | Learned reranker | Approximate chunk recall@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 354 | 1/4 | 3/4 | 4/4 | 4/4 | 4/4 | 16% |
| Named regions | 484 | 2/4 | 3/4 | 4/4 | 4/4 | 4/4 | 12% |

Direct guided lookup returned the expected file sets on all five questions with both chunk modes. Three queries flagged truncated exploration, so a matching answer does not establish exhaustive coverage. No model selected the tools in this replay. Approximate search and learned ranking remain experimental. On the separate curated five-repository fixture without the TypeScript compiler, native recovered 5/6 links, native with Graphify 6/6, native with Repowise 5/6 and combined 6/6. Neither negative probe was reported in these runs. See [provider setup](PROVIDERS.md).

The capacity command creates temporary one-file Git checkouts. It measures cold and unchanged refresh, one edit, parallel scoped search and file reads, then backup restoration and a read check. One local run with 200 repositories verified 400 sessions at 16 clients. Cold indexing took 3.11 s, unchanged refresh 269 ms, one edit 308 ms and p99 reads 49.7 ms. The tiny database restored in 1.3 ms. A separate synchronized mixed gateway run verified 550 requests at 32 clients with p99 of 155 ms. These are local observations on small fixtures.

The separate `--method-context` run verified method identity and source digest on 400 of 400 scoped reads. Median latency was 186 ms, p95 was 233 ms and p99 was 280 ms. Each request could see one repository with one small Python file and no vectors. Measure again with representative repository sizes, grants and concurrency before sizing a deployment.

For an existing snapshot use `python3 -m benchmarks.benchmark_capacity --db "$DB" --workload workload.json --allow orders --clients 8 --limits limits.json`. The read-only mode issues one query per workload entry, checks any exact expected path sets, and skips index writes and restoration.

```json
[{"tool":"index_status"},{"tool":"search_code","arguments":{"query":"order_limit"},"expected_paths":["orders/api.py"]}]
```

Supply operator-selected upper bounds as a JSON object, for example `{"p99_ms":250,"refresh_age_ms":120000}`. A missed threshold exits nonzero. Refresh age measures time since index completion. Verify deployment currency separately. Any query error or unexpected file set fails the run. Use [readiness checks](READINESS.md) for real workload selection, availability monitoring and recovery objectives.
