# Measuring agent context

## Compare method retrieval

From the repository root, run this small check with Python and SQLite FTS5. The gold site includes the decorator line. Both strategies read the same index. Set `--k` to the number of suggestions an agent can inspect.

```sh
work=$(mktemp -d)
python3 -m depvoyage --db "$work/shop.sqlite" index example --code --region-chunks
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

## Compare agent outcomes

Use this offline scorer to compare an agent with ordinary search (`grep`) against the same agent with search and DepVoyage (`grep+context`). Run both on the same pinned checkouts with the same model and token budget. Randomize order and reset the agent between attempts. Freeze labels independently before running the agents. Keep private trials and their labels outside the checkout.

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
python3 -m depvoyage --db "$db" index "$SPRING" --git --code --semantic \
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

The [recorded experiment snapshot](https://github.com/linson007/depvoyage/blob/be9554f/benchmarks/spring_shadow_results.json) was checked in on 24 December 2026. It covers 80 trials on [Spring PetClinic microservices](https://github.com/spring-petclinic/spring-petclinic-microservices/tree/d7f2bb11fb82f8d9de7ce894f920fa8ca5dfda63). The [five questions](../benchmarks/spring_shadow.json) cover four cross-service file sets and one absent endpoint. Each trial had five turns including the answer. An exact result requires the complete expected file set with no extras. The [recorded runs](../benchmarks/spring_shadow_results.json) also include positive File@5, tokens, latency and action choices.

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
3. Set `MODEL_URL` to the approved chat API base ending in /v1 and `DEPVOYAGE_MODEL_TOKEN` if needed. We used a local Qwen3.6-35B-A3B-Q4_K_M model with reasoning disabled and alias `local-review`. Run once as shown and once with `--first-lookup`. Seed 42 controls arm order. The CLI exits 2 if any trial is incomplete. For native-only testing omit the three provider arms.

```sh
python3 -m benchmarks.benchmark_shadow benchmarks/spring_shadow.json --db "$DB" \
  --allow petclinic --endpoint "$MODEL_URL" --model local-review --turns 5 --seed 42 \
  --arm literal --arm bm25 --arm semantic --arm hybrid --arm native \
  --arm native+graphify --arm native+repowise --arm combined
```

## Build cases from your own history

The public tests cannot tell you how well DepVoyage works on your code. `benchmark_cases` proposes cases from your Git history for your team to review.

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

The summary includes explicit labels alongside the five-run addressed proxy and optional Git line changes. Save the returned `feedback` array as input to `depvoyage.review --feedback`. Only explicit usefulness votes enter suppression. New reports retain the selected extension-specific rule, such as `removed_route:.java`. Earlier reports use the category. Missing labels stay unknown.

## Retrieval and capacity experiments

Build one fixed and one region-aligned snapshot of the pinned PetClinic fixture. Use the same checkout prefix and local model for both.

```sh
python3 -m depvoyage --db fixed.sqlite index "$CHECKOUTS" --git --code --semantic
python3 -m depvoyage --db aligned.sqlite index "$CHECKOUTS" --git --code --semantic --region-chunks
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
