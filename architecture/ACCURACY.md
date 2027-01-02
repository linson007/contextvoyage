# Accuracy and limitations

[Can the compiler follow this call?](#public-scip-replay) · [Which Spring bean runs?](#spring-runtime-validation) · [How do framework registrations compare with running apps?](#application-container-validation)

For each study, check the scored population and first-run misses before using a replay result. A fix informed by a project needs validation on independent code.

**Read the result in context.** In the [seven-project compiler replay](#public-scip-replay), repository-wide analysis matched 42,783 of 42,963 reference targets. Folder-isolated analysis matched 31,130. Check whether your workspace can use that broader scope and keep the [folder-grant restrictions](../GATEWAY.md) in mind.

<details>
<summary>Browse all studies by workload and limitation</summary>

| Evaluation | What was measured | Limits |
| --- | --- | --- |
| [Public SCIP replay](#public-scip-replay) | 42,963 call targets on 35,915 lines in seven public projects | Compiler modes and RepoWise fast indexing, restricted to lines with mapped calls |
| [SCIP call accuracy](#scip-call-accuracy) | Native Java, TypeScript and Go compiler targets against a separate export | Only lines with a mapped in-repository call |
| [Public HTTP study](EVALUATION.md) | 31 expected method pairs and a historical field change | Development regression on one application |
| [Language checks](PUBLIC_BENCHMARK.md) | Direct calls in seven public projects | Compiler and syntax coverage vary |
| [Additional Python sites](../benchmarks/fresh_sites.json) | 9 of 10 labeled calls found and 0 of 10 named distractors linked | Selected sites in h11 and packaging. A constructor was missed |
| [eShop event and table checks](#eshop-event-and-table-checks) | 26 static sites and three dynamic sends | C# source regression cases |
| [Spring factory inventory replay](#spring-factory-inventory-replay) | Same 15 active and 13 inactive observations in two modes | Source evidence compared with registration assistance |
| [Spring closed world replay](#spring-closed-world-replay) | 15 active matches and 13 inactive controls without a factory inventory | Requires complete inputs, tuned on these configurations |
| [Cross-file call comparison](#cross-file-call-comparison) | 39 Java, TypeScript and C# calls plus 14 additional C# calls | Same-site Repowise comparison with first results preserved |
| [FluentValidation call comparison](#fluentvalidation-call-comparison) | 13 C# calls and 103 framework controls | Separate frozen first run and tuned replay |
| [Transaction save checks](#transaction-save-checks) | Seven saves, two possible payment outcomes and a SQL read | Source evidence only |
| [FastAPI call comparison](#fastapi-call-comparison) | 23 Python calls and six controls | Side-by-side with Repowise on two route files |
| [Typed HTTP client checks](#typed-http-client-checks) | Four eShop HTTP calls across two services | Source labels with configuration citations, independent of the route container study |
| [ASP.NET route validation](#aspnet-route-validation) | 35 method and path pairs from two eShopOnWeb apps, including two file fallbacks | Development replay against endpoint registrations, without request traffic |
| [Application container validation](#application-container-validation) | Five framework bindings plus 15 active and 13 inactive Spring observations | Selected sites repeated under different settings. The replay follows two resolver fixes |
| [Spring runtime validation](#spring-runtime-validation) | 6/9 calls matched initially and 9/9 on replay across two running Spring Boot contexts | Five bindings in small guide applications |
| [Framework source checks](#framework-source-checks) | Five selected FastAPI, NestJS and .NET links with provider citations | Source and browser regressions |
| [Spring injection validation](#spring-injection-validation) | 17 selected calls through five beans in three projects | Source declarations and citations, without runtime or independent human confirmation |
| [Java receivers and module visibility](#java-receivers-and-module-visibility) | 34 Java calls and 45 dependency checks across five projects | Selected from source before scoring, without independent human review |
| [Java dispatch validation](#java-dispatch-validation) | 13 labeled call sites across two OPAL JCG suites | Externally authored examples, with separate first and tuned results |
| [Published bytecode validation](#published-bytecode-validation) | 68 Java library calls and 30 JDK controls across three published projects | Independent bytecode labels with a separate development replay. Inherited methods can differ |
| [Resolution replay](#resolution-replay) | Rechecked the same 126 sites after parser and link fixes, with and without Directus application prefixes | Development data with the original observations preserved |
| [Frozen source validation](#frozen-source-validation) | 90 selected relationships, 24 negative controls and 12 nonliteral route checks | Automated labels, including a Directus path mismatch. No independent human review |
| [Enterprise dashboard study](#enterprise-dashboard-study) | Nine pinned repositories with separate scores for initial measurements, development and follow-up validation | Desktop and mobile browser checks plus selected source sites |
| [Historical schema changes](#historical-schema-changes) | 37 expected differences across ten public Git commits | Selected Protobuf and Avro files. Compatibility still requires external checks |
| [Public event benchmark](#public-event-benchmark) | 54 static sites, 13 negative controls and 8 dynamic calls across 25 public files | Selected examples and integration code used for development |
| Synthetic ambiguity check | 100 of 100 intended HTTP pairs, zero unexpected pairs, zero links for 100 unknown hosts and 100 ambiguous imports | Generated repetition of the same route and package name |

</details>

Run `python3 -m benchmarks.benchmark_abstention` for the synthetic check. The Python package fallback considers multi-part absolute imports with a unique matching definition. It does not execute imports, evaluate the installed package environment or infer dynamic exports. One-hop re-exports and simple constructor fields have limited support.

A node listed in `unknown_nodes` or queried with status `unknown_node` is absent from the visible index. Inspect `search_incomplete` for traversal limits and `output_truncated` for clipped conflict evidence. Missing links never establish safety. Check parser errors, active compilers, revision and folder grants before acting.

These samples do not estimate precision on a new organization. A stronger study needs independent reviewers to label unseen repositories, expected links and expected abstentions before predictions are inspected.

## Public SCIP replay

The latest [compiler follow-up](../benchmarks/scip_followup_results.json) recovered **1,249 of the 1,429 previously missed targets** with each checkout under its own parent. All 180 remaining misses were in hawkBit. The original repository-root layout recovered 252 targets. Extra predictions stayed unchanged in each layout. Both NestJS decorator parse errors cleared. The labels, revisions and scoring rules are unchanged.

| Compiler scope | Matched | Extra | Missed | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Folder-isolated | 31,130 | 234 | 11,833 | 99.25% | 72.46% | 83.76% |
| Repository-wide | 42,783 | 266 | 180 | 99.38% | 99.58% | 99.48% |

| Project | Missed before → after repository-wide | Folder-isolated F1 | Repository-wide F1 | RepoWise F1 |
| --- | ---: | ---: | ---: | ---: |
| Commons Lang | 0 → 0 | 99.51% | 99.51% | 93.45% |
| Spring PetClinic | 2 → 0 | 100.00% | 100.00% | 93.68% |
| Eclipse hawkBit | 387 → 180 | 80.87% | 99.03% | 90.56% |
| NestJS | 318 → 0 | 93.06% | 99.98% | 96.44% |
| Zod | 7 → 0 | 100.00% | 100.00% | 92.62% |
| Gin | 6 → 0 | 99.08% | 100.00% | 90.15% |
| Kubernetes client-go | 709 → 0 | 76.42% | 99.99% | 89.71% |

These are development results on the same 42,963 mapped targets, across 35,915 source lines. The scorer excluded 37,888 folder-isolated and 39,803 repository-wide predictions outside those lines. **Precision only covers scored lines.** RepoWise 0.65.0 fast mode reproduced the original comparison. The [compiler guide](COMPILER.md) describes the local alias handling, opaque Go types and partial Java test signatures behind the changes. Of the remaining hawkBit misses, 108 are in `hawkbit-rest`. Across hawkBit, 52 occur on lines using `methodOn` to construct links through a proxy. Other misses include repository results and generated accessors. Use a complete classpath or verify against the source when a missing relationship matters.

### First compiler replay

On 30 December 2026 we replayed the same 42,963 internal call targets on 35,915 lines in seven public projects. **With the original repository roots, the compiler changes recovered 4,877 targets without increasing extra predictions.** With each checkout in one permission scope, they recovered 5,301 targets and removed 15 extra predictions. Compare before and after within the same layout to measure the code change.

| Analyzer and layout | Matched | Extra | Missed | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original, repository root | 26,001 | 234 | 16,962 | 99.11% | 60.52% | 75.15% |
| Updated, repository root | 30,878 | 234 | 12,085 | 99.25% | 71.87% | 83.37% |
| Original, checkout under parent | 36,233 | 281 | 6,730 | 99.23% | 84.34% | 91.18% |
| Updated, checkout under parent | 41,534 | 266 | 1,429 | 99.36% | 96.67% | 98.00% |
| RepoWise 0.65.0, original run | 37,684 | 2,274 | 5,279 | 94.31% | 87.71% | 90.89% |

These are pooled counts. HawkBit and client-go contribute about 79% of the targets. **Precision applies only to lines with a mapped internal SCIP target.** The updated runs excluded 37,243 and 38,569 predictions elsewhere respectively. There is no independent negative sample or whole-repository precision estimate. We used these projects to develop the changes. The results measure regression performance on familiar data. RepoWise scores come from the original run.

### Effect of compiler changes and layout

Each cell shows matched targets before and after the changes. The [replay data](../benchmarks/scip_recall_results.json) includes extra targets, errors, coverage, non-test Go scores and label hashes. We reproduced the original repository-root counts at `5bbf081` before editing the analyzers. The replay used JDK 21, TypeScript 5.9.3 and Go 1.27.5.

| Project | Targets | Repository root | Checkout under parent |
| --- | ---: | ---: | ---: |
| Commons Lang | 3,961 | 3,930 → 3,961 | 3,930 → 3,961 |
| Spring PetClinic | 307 | 305 → 305 | 305 → 305 |
| Eclipse hawkBit | 20,849 | 14,140 → 14,143 | 20,459 → 20,462 |
| NestJS | 2,079 | 1,361 → 1,717 | 1,361 → 1,761 |
| Zod | 418 | 396 → 411 | 396 → 411 |
| Gin | 2,358 | 443 → 2,313 | 467 → 2,352 |
| Kubernetes client-go | 12,991 | 5,426 → 8,028 | 9,315 → 12,282 |

- **Go** now checks test packages separately and filters inactive release-only build constraints. At repository roots it matched 1,863 Gin and 2,584 client-go test targets. Production matches grew by 7 and 18 respectively. Most of the improvement comes from tests.
- **TypeScript** resolves unique scoped packages with local source entry points. NestJS had two indexing errors in both layouts at this stage. The follow-up above adds support for local path aliases.
- **All three compilers** retain recursive calls. On hawkBit the code change adds only three matches. Of the remaining 6,706 misses at the repository root, 6,426 cross top-level folders. In client-go at least 4,189 of 4,963 misses cross folders.

The replay keeps the original result keys for reproducibility. `root` explicitly uses folder isolation. `checkout` uses one checkout under a dedicated workspace and strips the checkout prefix for scoring. The new `--repository-scope` replay indexes each checkout directly with automatic detection and checks it against the same workspace scores. It reproduced 42,783 matches, 266 extra predictions and 180 misses without changing paths. [Choose a compiler scope](COMPILER.md#choose-a-compiler-scope) before sharing an index.

### Original project results

The files column shows files with imported occurrences divided by language files in the native index. P, R and F1 are percentages. See the [full JSON results](../benchmarks/scip_public_results.json) for hashes, errors, per-tool counts and excluded predictions.

| Project and revision | Files | Targets | ContextVoyage P / R / F1 | RepoWise P / R / F1 |
| --- | ---: | ---: | ---: | ---: |
| [Commons Lang 29ccc76](https://github.com/apache/commons-lang/tree/29ccc7665f3bc5d84155a3092ab2209a053324e6) | 249/500 | 3,961 | 99.02 / 99.22 / 99.12 | 93.13 / 93.76 / 93.45 |
| [Spring PetClinic 3be767b](https://github.com/spring-projects/spring-petclinic/tree/3be767b4d6ebde5e331302c546d31a3e6884737c) | 50/50 | 307 | 100.00 / 99.35 / 99.67 | 98.56 / 89.25 / 93.68 |
| [Eclipse hawkBit 9470635](https://github.com/eclipse-hawkbit/hawkbit/tree/9470635327bb7a15d66b32bcf3e865e1a189ebdd) | 1,025/1,027 | 20,849 | 98.65 / 67.82 / 80.38 | 92.72 / 88.49 / 90.56 |
| [NestJS d0fb875](https://github.com/nestjs/nest/tree/d0fb875e23e3e6baae8537efd41d54709acade0c) | 932/1,600 | 2,079 | 99.93 / 65.46 / 79.10 | 99.19 / 93.84 / 96.44 |
| [Zod ca42965](https://github.com/colinhacks/zod/tree/ca42965df46b2f7e2747db29c40a26bcb32a51d5) | 83/165 | 418 | 100.00 / 94.74 / 97.30 | 97.11 / 88.52 / 92.62 |
| [Gin 75ccf94](https://github.com/gin-gonic/gin/tree/75ccf94d605a05fe24817fc2f166f6f2959d5cea) | 84/92 | 2,358 | 100.00 / 18.79 / 31.63 | 94.26 / 86.39 / 90.15 |
| [Kubernetes client-go 02a19c3](https://github.com/kubernetes/client-go/tree/02a19c375c491042890be396d94a26a69da89563) | 2,096/2,096 | 12,991 | 100.00 / 41.77 / 58.92 | 96.48 / 83.82 / 89.71 |

**Original coverage gaps**

- ContextVoyage matched 3,930 of 3,961 targets in Commons Lang and 305 of 307 in PetClinic. It missed 6,709 in hawkBit. A small Spring sample alone would substantially overstate recall here.
- NestJS had two indexing errors. ContextVoyage missed 718 targets, including [a call to DiscoveryService.getProviders](https://github.com/nestjs/nest/blob/d0fb875e23e3e6baae8537efd41d54709acade0c/integration/discovery/src/webhooks.explorer.ts#L13) through an imported service. The project uses path aliases in its root tsconfig.
- The original [Go helper](../contextvoyage/compiler/analyze_go.go) skipped `_test.go` files. The overall score retains all 1,863 Gin and 2,951 client-go test targets. On non-test files, ContextVoyage recall was 89.49% for Gin and 54.04% for client-go. RepoWise reached 94.95% and 81.46% respectively. Of 4,614 non-test misses in client-go, 3,272 came from `kubernetes/typed/`. Another miss was [the nested call to internal.Parser](https://github.com/kubernetes/client-go/blob/02a19c375c491042890be396d94a26a69da89563/applyconfigurations/admissionregistration/v1/mutatingwebhookconfiguration.go#L72).

**What was compared**

The [ContextVoyage analyzer at ee97e6d](https://github.com/linson007/contextvoyage/commit/ee97e6dad4937088fccd34b153bda5e23a8e31f3) used its optional Java, TypeScript or Go compiler helper without project dependencies. The default syntax index does not emit those compiler relations. RepoWise used fast mode without prose. Both received the same Git revisions. A second ContextVoyage replay from fresh shallow checkouts reproduced all seven reports.

Each reference was extracted from a separate compiler export before scoring. The importer uses ContextVoyage's own syntax checks to find named callers and declarations, so the set of eligible calls depends on that parser. Both tools are scored against identical source lines and qualified target families using the [SCIP scoring rules](#scip-call-accuracy). RepoWise call lines come from `graph_edges`. The adapter translates scope separators and removes overload ordinals and signatures. File paths, enclosing names and invocation line conventions can still differ. These are reproducible measurements of agreement under those choices. They do not rank whole products or establish overload-level accuracy.

### Replay the frozen targets

From the ContextVoyage checkout, use Python 3.13 with the language dependencies, JDK 21, Node and Go. The [runner](../benchmarks/benchmark_scip_public.py) fetches only the pinned commits into a new directory. It reads committed files and runs ContextVoyage’s bundled compiler helpers. It does not install dependencies from the target repositories, invoke their builds or need a live SCIP service.

```sh
python3 -m pip install --require-hashes -r requirements/ci.lock
(cd contextvoyage/compiler && npm ci --ignore-scripts --no-audit --no-fund)
work=$(mktemp -d)
python3 -m benchmarks.benchmark_scip_public "$work" --fetch --check
python3 -m benchmarks.benchmark_scip_public "$work" --checkout-scope --check
python3 -m benchmarks.benchmark_scip_public "$work" --repository-scope --check
python3 -m benchmarks.benchmark_scip_public "$work" --project nest --details
```

Repeat `--project` for subsets. Each layout has its own updated regression thresholds. The [CI workflow](../.github/workflows/scip.yml) checks the labels offline, then replays the pinned checkouts on relevant pull requests and pushes to main. Run it manually with **Public SCIP call accuracy**. A changed label digest, wrong commit, fewer indexed language files, more indexing errors, fewer matches or more extra targets in any project fails the check. The workflow is independent of release publishing. Counts can hide one miss replacing another. Inspect the source lines before accepting a new baseline.

To repeat the comparison, install `repowise==0.65.0` in a separate Python 3.13 environment and put its executable on PATH. From the same shell with the seven fetched checkouts, run the following in a disposable environment without provider credentials. Use fresh sibling copies because the command writes local configuration. The scorer opens each wiki database read-only and verifies its recorded head.

```sh
mkdir -p "$work/home"
for project in commons-lang spring-petclinic hawkbit nest zod gin client-go; do
  git clone --quiet --no-hardlinks "$work/$project" "$work/$project-rw"
  (cd "$work/$project-rw" && HOME="$work/home" repowise init . --mode fast \
    --no-prose --no-hook --no-distill-hook --no-agents --no-workspace --no-claude-md --yes)
done
python3 -m benchmarks.benchmark_scip_public "$work" --repowise
```

### Regenerate the reference

Keep this step separate from replay. External builds can execute arbitrary project code. Use isolated, disposable jobs with no secrets. Record the full Git revision before generation. Write `NAME.scip` outside each checkout, with paths relative to its root.

- PetClinic and hawkBit used scip-java 0.12.3 with Maven and Temurin 21. Run `scip-java index --build-tool maven --output "$work/$project.scip" -- -B -ntp -DskipTests -Dcheckstyle.skip=true -Dspotless.check.skip=true test-compile`. The hawkBit run completed all 38 modules.
- The Commons Lang build produced no SemanticDB output. Copy only the pinned `src/main/java` tree to a clean project. Use the [fixture POM](../benchmarks/benchmark_scip.py) with group `org.apache.commons`, artifact `commons-lang3`, version `3.17.0`, Java release 8, compiler plugin 3.13.0 and no dependencies. Run scip-java with Maven goals `clean compile`. Only production files contributed reference calls.
- NestJS and Zod used scip-typescript 0.6.2 with each repository's root tsconfig and no project dependency installation. Run `scip-typescript index --output "$work/$project.scip"`. External types may be missing. ContextVoyage’s native TypeScript helper uses 5.9.3 and does not load tsconfig aliases.
- Gin and client-go used scip-go 0.2.10 with Go 1.27.5 on macOS arm64. Run `CGO_ENABLED=0 GOWORK=off scip-go index --output "$work/$project.scip"`. Keep tracked generated files and tests. Build tags and platform affect the export.

With the artifacts in place, return to the ContextVoyage checkout. Generate the manifests for the attested commits, freeze the targets in a fresh directory and compare the resulting source lines and target names with the checked-in files. Export fingerprints can change with build metadata.

```sh
for project in commons-lang spring-petclinic hawkbit nest zod gin client-go; do
  sha=$(git -C "$work/$project" rev-parse HEAD)
  python3 -m contextvoyage.scip_manifest --directory "$work" \
    --checkout . "$sha" "$project.scip" > "$work/$project.exports.json"
done
python3 -m benchmarks.benchmark_scip_public "$work" --freeze "$work/new-labels"
python3 -m benchmarks.benchmark_scip_public "$work" --labels "$work/new-labels"
```

## SCIP call accuracy

Use a clean single Git checkout and an export produced from that exact commit. The benchmark runs the selected [native compiler helper](COMPILER.md) in a fresh in-memory index and saves its predictions **before** importing SCIP. It checks the manifest revision and artifact digest. The producer must attest which source it built. Keep build credentials and artifacts in trusted CI.

From the ContextVoyage checkout, install `python3 -m pip install -e '.[languages,scip]'`. Java needs a JDK, TypeScript needs Node and `(cd contextvoyage/compiler && npm ci --ignore-scripts --no-audit --no-fund)`, and Go needs the Go toolchain. Set `repo` to the absolute path of the target checkout and `bundle` to a private directory outside it. With scip-java installed, run this Maven example in an isolated build job.

```sh
sha=$(git -C "$repo" rev-parse HEAD)
(cd "$repo" && scip-java index --build-tool maven --output "$bundle/index.scip")
python3 -m contextvoyage.scip_manifest --directory "$bundle" \
  --checkout . "$sha" index.scip > "$bundle/exports.json"
python3 -m benchmarks.benchmark_scip_accuracy "$repo" \
  --language java --scip-manifest "$bundle/exports.json"
```

For a TypeScript project with a tsconfig, substitute `scip-typescript index --output "$bundle/index.scip"` and `--language typescript`. For a Go module use `scip-go index --output "$bundle/index.scip"` and `--language go`. Use a separate bundle per checkout. A prebuilt [manifest](CONTEXT.md#refresh-compiler-exports-with-git) only needs the final command. Record the indexer and toolchain versions with the JSON report.

Each scored item combines the source path, one-based invocation start line and target file plus qualified method or function name. Multiple calls to the same target on a line count once. Java overloads share a method family. The syntax join needs an unambiguous global caller and callee, both with local declarations. Native predictions on other lines are excluded. Any extra target on a scored line counts as a false positive, including on mixed lines where the export may be incomplete.

- `tp`, `fp` and `fn` count matching, extra and missing targets. Precision divides matches by scored predictions, recall divides matches by expected targets and F1 is their harmonic mean. With no predictions, precision is null and recall and F1 are zero. An empty reference set fails the run.
- Compare `covered_files` (files with imported occurrences) with `indexed_files`, then inspect `linked_calls`, `unmapped_calls`, `scored_lines` and `excluded_predictions`. Missing syntax or symbols can exclude entire lines. These scores measure agreement on covered lines only. They cannot establish whole-project precision, runtime dispatch or framework resolution.
- Add `--details` for up to 25 examples of each error type. Keep these paths and symbol names private. The default report contains counts, scores, revision, version and export fingerprint.

On 30 December 2026, disposable fixtures produced one matching Java invocation (scip-java 0.12.3), two TypeScript calls including a variable-bound arrow (scip-typescript 0.6.2) and two Go calls including a pointer receiver (scip-go 0.2.10). These five calls check interoperability only. Run `python3 -m unittest tests.test_scip_accuracy` to exercise disagreement, exclusions and revision checks. TSX supports imported calls but the native TypeScript helper scores only `.ts`.

## Java build coverage

The [offline planner](COMPILER.md#plan-java-dependencies) identified the following direct source-set links on [eight pinned projects](../benchmarks/java_build_results.json). These counts describe configuration coverage only. They do not establish correctness of each link or successful compilation. The dashboard studies use their own indexing options.

| Project | Build | Consumers with local source links | Direct source links | Approved direct JARs selected |
| --- | --- | --- | --- | --- |
| Apache Fineract | Gradle | 21 | 91 | No inventory |
| Mall | Maven | 6 | 8 | No inventory |
| Shopizer | Maven | 4 | 7 | No inventory |
| JHipster | Maven | 0 | 0 | No inventory |
| Kill Bill | Maven | 0 | 0 | No inventory |
| Commons CSV | Maven | 0 | 0 | 2 |
| MyBatis Spring | Maven | 0 | 0 | 3 |
| Quartz | Maven | 7 | 11 | 1 |

Dynamic Gradle includes, external parents and unavailable managed versions leave gaps. Zero links does not establish independence. For example, Kill Bill has unresolved compile dependencies. The last three projects used only the published study's approved inventory. Its bytecode replay uses explicit classpaths that can also include transitive dependencies. Reproduce these [coverage counts](../benchmarks/benchmark_java_build.py) with the [pinned checkout instructions](../CONTRIBUTING.md).

## Typed HTTP client checks

The [newer eShop repository](https://github.com/dotnet/eShop/tree/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src) separates the HTTP call, client setup and Aspire service registration. We selected eleven C# files and labeled four calls from source. No code from this checkout ran. It is a separate project from eShopOnWeb.

| Client | Source sites | Expected handler | Before → after |
| --- | --- | --- | ---: |
| [WebhooksClient](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/WebhookClient/Services/WebHooksClient.cs) | POST and GET on `/api/webhooks` | [Webhooks.API](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/Webhooks.API/Apis/WebHooksApi.cs) | 0/2 → 2/2 |
| [OrderingService](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/WebApp/Services/OrderingService.cs) | GET and POST on `/api/Orders/` | [Ordering.API](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/Ordering.API/Apis/OrdersApi.cs) | 0/2 → 2/2 |

The [first run](../benchmarks/aspire_first.json) preceded typed client and versioned group support. The [replay](../benchmarks/aspire_results.json) requires a single pair for each labeled call, the expected destination and handler line, and citations for the namespace import, registration and [Aspire project](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/eShop.AppHost/AppHost.cs). No additional pairs appeared in the selected files. The private dashboard opened ten handler and four outbound citations at 1350 and 390 pixels. These development checks do not measure application-wide accuracy or runtime behavior. Read the [limits](INJECTION.md#typed-httpclient-and-aspire) and [replay instructions](../CONTRIBUTING.md#replay-typed-http-clients).

## eShop event and table checks

The [source replay](../benchmarks/benchmark_dotnet_contracts.py) covers 17 files from the same [pinned eShop revision](https://github.com/dotnet/eShop/tree/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src). The [recorded run](../benchmarks/dotnet_contracts.json) found 17 typed event subscriptions, one statically identifiable publication and eight explicit EF Core table mappings. We verified all 29 source citations and the private dashboard at 1350 and 390 pixels.

The [grace period publisher](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/OrderProcessor/Services/GracePeriodManagerService.cs#L60) and [Ordering registration](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/Ordering.API/Extensions/Extensions.cs#L57) share the event type. The [bus uses the runtime type name](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/EventBusRabbitMQ/RabbitMQEventBus.cs#L33). A shared name suggests a candidate link. It does not establish delivery.

Three more sends had no static destination. The payment branch and catalog argument were flagged as unresolved. The Ordering outbox send through an aliased field had no publication evidence. The sample was used during implementation. It checks [source patterns](INJECTION.md#typed-events-and-table-mappings) and cannot measure general recall, broker behavior or database activity.

## Transaction save checks

The [eShop outbox replay](../benchmarks/benchmark_outbox.py) indexes twelve selected files at the same eShop revision. The [recorded results](../benchmarks/outbox_results.json) link seven integration event allocations to the [transaction save](https://github.com/dotnet/eShop/blob/f75cb1d7f56b6a65dbe0eb578a3e8317a542d6bd/src/Ordering.API/Application/IntegrationEvents/OrderingIntegrationEventService.cs#L40). Both payment alternatives remain possibilities for a single unresolved send. The order processor also issues a literal query reading `ordering.orders`. The dashboard check follows one save citation at desktop and mobile widths.

These [source checks](INJECTION.md#transaction-saves-and-sql) do not start a broker or database. They cannot establish that a transaction committed, an outbox worker dispatched an event or a subscriber received it. SQL writes and ambiguous implementations have synthetic regression tests. The original three unresolved sends above remain distinct from the new evidence.

## ASP.NET route validation

**A correct source line can still point to the wrong URL.** The [Web application](https://github.com/dotnet-architecture/eShopOnWeb/tree/4da8212117e87d808d4bbc7da6286fd2147ce606/src/Web) changes `MyAccount` to `my-account`. Applying the default MVC names produced 25 extra paths even though every dashboard link opened the expected file and line.

The [probe](../benchmarks/containers/ApiProbe.cs) starts Web and [PublicApi](https://github.com/dotnet-architecture/eShopOnWeb/tree/4da8212117e87d808d4bbc7da6286fd2147ce606/src/PublicApi) in separate .NET 8 test servers. It reads the route pattern and each HTTP method from `EndpointDataSource`. The [comparison](../benchmarks/benchmark_aspnet.py) counts exact method and path pairs including duplicates, with a leading slash on each path. It compares each app against a separate index of its own source.

| Application | C# files | Registered pairs | v1.1.46 matches | Default token expansion | With convention and fallback support |
| --- | ---: | ---: | ---: | ---: | ---: |
| Web | 64 | 27 | 0 | 0, with 25 extra paths | 27, no extras |
| PublicApi | 35 | 8 | 0 | 8, no extras | 8, no extras |

Compare the [original analyzer](../benchmarks/aspnet_first.json), [intermediate attempt](../benchmarks/aspnet_default_tokens.json) and [replay](../benchmarks/aspnet_results.json). Web includes 25 controller operations and the GET and HEAD static file fallback. PublicApi includes one attribute route and seven Minimal API registrations. The replay checks every declaration in Chrome at 1350 and 390 pixels, including the second page of Web results, file digest and highlighted line. No dashboard route check was possible for the baseline with no declarations.

These are development cases from one known revision. We inspected source and runtime output while building the reader. The counts exclude endpoints without HTTP method metadata. Registration does not establish successful requests, deployed URLs, access rights or caller accuracy. See [supported patterns](INJECTION.md#aspnet-core-routes) and [reproduction instructions](../CONTRIBUTING.md#replay-application-containers).

## Application container validation

**A deployment switch can change which source links are useful.** In Spring Cloud Data Flow, disabling tasks removed the task controller even with scheduling enabled. ContextVoyage originally selected the delete service for that absent controller. It now leaves the selection open.

The [runner](../benchmarks/benchmark_containers.py) starts five open-source applications in Docker. Only the experiment runs application code. Normal indexing and the private dashboard use source evidence. The [input manifest](../benchmarks/container_sites.json) fixes the revisions, source digests, Java modules, call lines, provider declarations, profiles and switches. We inspected source and tested the runtime setup before freezing these inputs and scoring the unchanged v1.1.43 analyzer. This was the first ContextVoyage evaluation of these two Spring projects. The other three reuse the earlier [source examples](#framework-source-checks).

| Application | How the probe identifies the actual dependency | Matching links |
| --- | --- | ---: |
| [FastAPI dependency sample](https://github.com/fastapi/fastapi/blob/3c09ba28f63082a0ff1ab44ad699596d7f4d3673/docs_src/dependencies/tutorial005.py) | [An HTTP test request](../benchmarks/containers/probe.py) must return the sample value and execute the route's declared callables in dependency order | 2/2 |
| [NestJS Cats](https://github.com/nestjs/nest/tree/cc01faea7adbe6a549707b5d77a9016e97b8fc64/sample/01-cats-app) | [The application context](../benchmarks/containers/probe.mjs) must return the controller's exact service from its module. A record created on the service must appear through the controller | 1/1 |
| [eShopOnWeb](https://github.com/dotnet-architecture/eShopOnWeb/tree/4da8212117e87d808d4bbc7da6286fd2147ce606/src/Web) | [ASP.NET TestServer](../benchmarks/containers/Program.cs) runs the app with in-memory data. The page's decorator and underlying service must match their scoped objects and change across scopes | 2/2 |

The analyzer must also cite the expected provider and any registration in the source checks. The probes exercise selected paths. They do not test overrides, other modules, every request or every service lifetime.

### Spring profiles and feature switches

The [Spring probe](../benchmarks/containers/ServerProbe.java) starts each server's own Boot application class. It reads the effective profile, verifies the Boot version and asks Spring which dependencies are registered. For field checks it requires object identity. For repository creation it requires one repository factory dependency after excluding the enclosing configuration. The probe receives consumer identifiers and field selectors. It receives no proposed bean names. The current probe also reads the resolved factory method and its declaring class from Spring’s merged bean definition.

| Project | Matrix | Active matches before → after | Selections for absent consumers before → after |
| --- | --- | ---: | ---: |
| [Config Server 4.3.1](https://github.com/spring-cloud/spring-cloud-config/tree/1221e682a28cdc98765e48030d8a672bc934ecf6/spring-cloud-config-server) on Boot 3.5.8 | `native` and `git`, each with health enabled and disabled | 2/6 → 2/6 | 0/6 → 0/6 |
| [Data Flow 2.11.5](https://github.com/spring-cloud/spring-cloud-dataflow/tree/aded769567a338ee32c1606ab78ec848e89d3b4e/spring-cloud-dataflow-server-core) on Boot 2.7.18 | `local`, four combinations of task and scheduling switches, streams disabled, H2 in memory | 6/9 → 8/9 | 2/7 → 0/7 |

Each observation is one selected call under one configuration. The seven sites repeat across eight contexts. An active match requires the runtime bean name and the correct factory declaration path, starting line and digest. The check records concrete runtime types separately. It does not prove which method body executed. An inactive control checks only whether ContextVoyage selected a provider for an absent consumer. An undecided result on an inactive control cannot establish that the analyzer detected the absence.

The [first run](../benchmarks/container_first.json) matched 8/15 active observations. The [replay](../benchmarks/container_results.json) matched 10/15 after the resolver learned to read a [composed property switch and direct configuration imports](SPRING.md#composed-property-conditions). No active observation selected an incorrect provider. Five remained unresolved.

- In the Git profile, class availability and missing-bean conditions kept two repository factory selections open.
- Both active health checks used a composite repository. A factory constructs the health indicator, which has multiple constructors. The source analysis supplied no injection evidence for those calls.
- Data Flow supplied a scheduler once. Its nested conditions and missing-bean check remain undecided.

**Correction to the original source label.** Two configurations declare `searchPathCompositeEnvironmentRepository`. The original manifest pointed to [the composite profile declaration](https://github.com/spring-cloud/spring-cloud-config/blob/1221e682a28cdc98765e48030d8a672bc934ecf6/spring-cloud-config-server/src/main/java/org/springframework/cloud/config/server/config/EnvironmentRepositoryConfiguration.java#L574). The [factory replay](../benchmarks/container_factories.json) identified [CompositeConfiguration.java at line 43](https://github.com/spring-cloud/spring-cloud-config/blob/1221e682a28cdc98765e48030d8a672bc934ecf6/spring-cloud-config-server/src/main/java/org/springframework/cloud/config/server/config/CompositeConfiguration.java#L43) in both active health checks. The two calls were unresolved in both earlier reports, so the scores are unchanged. The other 13 active observations agreed with their original labels.

The runner now looks up the factory class and method in the pinned source before scoring a prediction. It requires a single source file, matching package, enclosing classes and one method declaration. Missing or overloaded declarations stop the run. The historical inputs and reports remain available for comparison.

The source indexes cover 182 Config Server files and 428 Data Flow files in five modules. They omit the runtime classpaths. There were 2,242 and 6,668 unresolved Java calls respectively in each configuration. We checked the private dashboards at 1350 and 390 pixels, including file search, change impact and caller citations. The replay followed a selected provider in six Spring configurations and a conditional injection in the two Git cases. The three other applications each had a provider check. See [reproduction, build dependencies and safety](../CONTRIBUTING.md#replay-application-containers).

These are development measurements on deliberately chosen examples. They do not estimate repository-wide precision or recall. No production configuration, external Git server, real task execution or deployment traffic was used.

## Spring factory inventory replay

Two fresh runs used the same 1.1.48 analyzer, pinned application sources, eight configurations and seven repeated call sites. The [default report](../benchmarks/container_source.json) uses source, the selected profile and explicit property switches. The [assisted report](../benchmarks/container_assisted.json) adds the [factory inventory](SPRING.md#spring-factory-inventory) for each context.

| Input | Config Server active | Data Flow active | Wrong active selections | Selections for absent consumers |
| --- | --- | --- | --- | --- |
| Source and switches | 2/6 | 8/9 | 0 | 0/13 |
| Also supply registered factories | 6/6 | 9/9 | 0 | 0/13 |

The source pass now follows the two health calls through the selected constructor to the factory argument. It leaves those choices, two Git calls and one scheduler call conditional. The inventory settles the five choices. The other three applications still matched their five selected dependencies. Both runs checked all eleven application configurations at 1350 and 390 pixels. The assisted run also verified the factory inventory label and a linked provider in each Spring configuration.

Before inspecting consumers, the [probe](../benchmarks/containers/ServerProbe.java) reads registered factory owners and method names. The [runner](../benchmarks/benchmark_containers.py) maps unique owners to local files, binds the inventory to the profile, exact flags and source digests, and passes only that inventory to inference alongside the default inputs. Dependency edges, bean identities and expected citations remain in the scorer. Reports store an inventory digest per configuration.

Registration assistance uses facts from the same running context that provides the reference. Its 15/15 result measures matching given those facts. The default source pass matched 10/15. A separate [closed-world run](#spring-closed-world-replay) makes stronger assumptions. The sample does not establish production precision or general Spring coverage. See [replay commands](../CONTRIBUTING.md#replay-application-containers).

## Spring closed world replay

The [1.1.49 run](../benchmarks/container_closed.json) supplied the same profile and property switches as the [1.1.48 default](../benchmarks/container_source.json) and enabled [closed-world inference](SPRING.md#spring-closed-world). Runtime bean names and factory registrations were withheld from inference. The probe supplied the reference for scoring. Config Server matched 6/6 active observations across four configurations and Data Flow matched 9/9 across four. All 13 absent consumers stayed unselected. The other five bindings across FastAPI, NestJS and eShopOnWeb matched. The private dashboard checks ran at 1350 and 390 pixels for all eleven cases.

The five formerly unresolved observations involved health, Git and scheduler providers. The replay assumes that relevant providers are visible and omitted switches are absent. It reuses seven Spring call sites and configurations examined during development. These are regression results. A fresh application with different imports, missing dependencies or external registrations could select a different provider. See [how to reproduce the comparison](../CONTRIBUTING.md#replay-application-containers).

## Spring runtime validation

We started the complete Java samples in two pinned Spring projects and asked the running bean factory which dependencies it supplied. The [probe](../benchmarks/ContextProbe.java) uses Spring’s dependency registry. It checks object identity for three retained fields. For the storage service constructor and the startup factory method it uses the sole application dependency after excluding the factory owner. The probe receives no suggested bean names from ContextVoyage.

| Application | Boot | Bindings | v1.1.40 calls matched | v1.1.42 replay |
| --- | --- | ---: | ---: | ---: |
| [Building a multi-module project](https://github.com/spring-guides/gs-multi-module/tree/d88a2b721bda3798a6a934987157498e66da06c5/complete) | 3.5.11 | 2 | 1/2 | 2/2 |
| [Uploading files](https://github.com/spring-guides/gs-uploading-files/tree/298f7aeae893d24fac738c63e2c1a794bb3619df/complete) | 3.5.4 | 3 | 5/7 | 7/7 |

The [original run](../benchmarks/runtime_first.json) missed the service properties bean and two reads of storage settings inside a constructor. These observations informed support for explicitly enabled [configuration properties](SPRING.md#configuration-properties) and constructor callers. The [replay](../benchmarks/runtime_results.json) required the correct bean name and the digest and path of its implementation source. Several calls share a binding. This small development replay cannot estimate precision or recall for new applications.

The [runner](../benchmarks/benchmark_spring_runtime.py) uses JDK 21, isolated temporary source trees, the applications' own Boot entry classes and a minimal set of [pinned JARs and source digests](../benchmarks/runtime_sites.json). It disables annotation processing and web servers and supplies temporary storage and a sample message. It does not run Maven, Gradle, HTTP requests or production workloads. The experiment verifies startup wiring. It does not observe individual method executions, proxies under load or alternate profiles. [Reproduction and precautions](../CONTRIBUTING.md#check-running-spring-contexts).

## Framework source checks

The [framework checks](../benchmarks/benchmark_injections.py) inspect three source folders without executing those projects. Each selected relationship must identify the consumer and provider, the injection line, the provider path, line and digest and any registration citation. These regression examples were chosen during development.

| Source folder | Files | Inferred links | Selected checks |
| --- | ---: | ---: | --- |
| [FastAPI dependency examples](https://github.com/fastapi/fastapi/tree/3c09ba28f63082a0ff1ab44ad699596d7f4d3673/docs_src/dependencies) | 34 | 34 | 2/2 links from `read_query` through a nested dependency |
| [NestJS Cats application](https://github.com/nestjs/nest/tree/cc01faea7adbe6a549707b5d77a9016e97b8fc64/sample/01-cats-app/src) | 20 | 1 | 1/1 controller to module provider |
| [eShopOnWeb](https://github.com/dotnet-architecture/eShopOnWeb/tree/4da8212117e87d808d4bbc7da6286fd2147ce606/src/Web) | 67 | 6 | 2/2 links through the caching decorator |

All 121 files indexed without parse errors. Unchanged refreshes reprocessed zero files. The [report](../benchmarks/injection_results.json) records 41 inferred links. Only five were checked against source. No runtime accuracy claim follows from those counts. The private dashboards for these projects and both Spring samples passed at 1350 and 390 pixels. Each check opened a dependency path, followed the provider link to the highlighted source and verified the consumer line, file search and impact view.

```sh
python3 -m benchmarks.benchmark_injections --root /tmp/dv-injections --fetch --dashboard
```

## Spring injection validation

We read the pinned Java files and froze the [expected sites](../benchmarks/spring_sites.json) before running [Spring resolution](SPRING.md). Each match requires the correct injection kind, bean name, selection reason, provider kind, construction mode, and the paths, lines and digests of both declarations. Several calls share the same provider. These projects appeared in earlier studies. This is a targeted regression sample with developer-prepared labels.

| Source scope | Injection | Matched calls | Indexed files | Unresolved compiler calls |
| --- | --- | ---: | ---: | ---: |
| [Mall portal](https://github.com/macrozheng/mall/tree/dcaa93b3150352e5044708d7211b5bed0af4509f/mall-portal) | Autowired fields | 9/9 | 95 | 1,307 |
| [JHipster sample](https://github.com/jhipster/jhipster-sample-app/tree/cd6f935f6733d51b7051d1f50d418263ebc0dcd2/src) | Constructor parameters assigned to fields | 6/6 | 489 | 6,507 |
| [Shopizer storefront](https://github.com/shopizer-ecommerce/shopizer/tree/6a4a0a65a3408ee8f62597b51d1b3aac24b77dee/sm-shop) | Qualified field supplied by a factory | 2/2 | 332 | 13,813 |

Shopizer's [image mapper](https://github.com/shopizer-ecommerce/shopizer/blob/6a4a0a65a3408ee8f62597b51d1b3aac24b77dee/sm-shop/src/main/java/com/salesmanager/shop/mapper/catalog/ReadableProductImageMapper.java#L19) requests `img`. The [factory](https://github.com/shopizer-ecommerce/shopizer/blob/6a4a0a65a3408ee8f62597b51d1b3aac24b77dee/sm-shop/src/main/java/com/salesmanager/shop/application/config/LocationImageConfig.java#L25) selects a cloud or local object from deployment settings. Both calls had to identify the factory without claiming either concrete implementation.

The [first report](../benchmarks/spring_first.json) matched all sites. It carries a provisional 1.1.39 version from the development worktree. The published 1.1.39 covers a separate Enterprise change. Use the analyzer digest and [1.1.40 replay](../benchmarks/spring_results.json) for reproduction. The browser probe failed because it selected both a relationship summary and its nested source summary. We narrowed the browser selector and guarded against primary decorators selecting themselves. The replay kept the same predictions. All three private dashboards passed at 1350 and 390 pixels. Each check opened a path, verified the selected bean, followed a provider citation to the highlighted line and checked health, file search, impact and a caller citation. We allowed 120 seconds per browser action.

The [runner](../benchmarks/benchmark_spring.py) verified clean revisions and indexed only the folders in the table with `--java-modules`. No external JARs, profile, property overrides or application builds were used. All 916 files indexed without parse errors. Unchanged refreshes reindexed and removed zero files. Unresolved calls across the selected folders remain substantial. The sample cannot measure whole-project coverage or identify the beans in a live deployment. [Synthetic controls](REGRESSIONS.md#spring-injection-controls) separately exercise competing primary beans and configuration changes.

```sh
python3 -m benchmarks.benchmark_spring --root /tmp/dv-spring-projects --fetch --dashboard --strict
```

## Java receivers and module visibility

We selected five repositories outside the earlier Java studies. We read the source and build declarations and froze the [revisions, sites and expected results](../benchmarks/receiver_sites.json) before measuring predictions. The labels were prepared during development. No independent reviewers have confirmed them. The [runner](../benchmarks/benchmark_receivers.py) verifies the label digest, checks for clean pinned sources before and after each measurement and checks the analyzer fingerprint.

### Which Java method body is suggested?

For each site we selected a visible allocation and a call through a declared type. The expected answer is the exact source path, declaring class and method, including the overload signature where applicable. A missing or additional target fails the site. The baseline uses all visible bodies or the resolved declaration when none are listed. The second column of scores prefers a [receiver suggestion](COMPILER.md#java-method-resolution) when available. Both use the same index. The full list remains visible in the product.

| Pinned checkout | Hierarchy alone | With suggestions | Unresolved Java calls across the checkout |
| --- | ---: | ---: | ---: |
| [JUnit 4](https://github.com/junit-team/junit4/tree/05fe2a64f59127c02135be22f416e91260d6ede6) | 5/18 | 18/18 | 3,360 |
| [jsoup](https://github.com/jhy/jsoup/tree/7c56eb26c8cc772c5c3d0e052dc076a128173c85) | 8/8 | 8/8 | 7,863 |
| [Joda-Time](https://github.com/JodaOrg/joda-time/tree/290a451396637ed9ad52cce61e40382e8095d8fb) | 0/8 | 8/8 | 24,129 |

These 34 calls favor visible construction sites. Several share a method or initializer. Of the 34, 21 had multiple possible bodies. The suggestions matched all 21 and preserved the other 13 matches. The study grouped `src/main/java` with `src/test/java` under `src`, without third-party JARs. It cannot estimate precision on arbitrary calls, runtime dispatch, framework injection or reflection. The [OPAL cases](#java-dispatch-validation) separately exercise argument and array tracking.

### Which compile dependencies are visible?

The [planner](COMPILER.md#follow-transitive-dependencies) used `--transitive` with no JAR or POM inventory. The checks cover selected direct dependencies, dependencies visible through intermediate modules and dependencies that should remain hidden. Each local result also has to agree with the proposed source list. External coordinates are checked in the report only. An inherited match requires a recorded intermediate path.

| Pinned checkout | Consumers | Direct | Inherited | Correctly hidden | Unresolved plan entries |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Resilience4j](https://github.com/resilience4j/resilience4j/tree/e77f3536ac9b6c4764b1b8ac3dae0bca540768e4) | 4 | 5/5 | 13/13 | 11/11 | 49 |
| [Apache Maven Resolver](https://github.com/apache/maven-resolver/tree/5550317b3b035bed4101caf7615ed1f9926263a9) | 3 | 3/3 | 5/5 | 8/8 | 45 |

The 45 checks do not establish complete classpaths. Unresolved entries include unapproved libraries and unsupported build input. We did not run upstream build scripts. These two dashboards used standard workspace indexing separately from the planning checks.

### First run and replay

The [first run](../benchmarks/receiver_first.json) matched all 34 selected calls and 45 visibility checks. Strict mode failed on two other indexed files, an [XML charset fixture](https://github.com/jhy/jsoup/blob/7c56eb26c8cc772c5c3d0e052dc076a128173c85/src/test/resources/htmltests/xml-charset.xml) and a [Kotlin suspend function type](https://github.com/resilience4j/resilience4j/blob/e77f3536ac9b6c4764b1b8ac3dae0bca540768e4/resilience4j-kotlin/src/test/kotlin/io/github/resilience4j/kotlin/circuitbreaker/CoroutineCircuitBreakerTest.kt#L154). The first report carries a provisional `1.1.36` workspace version, distinct from the published documentation release. Use the analyzer fingerprint to identify that run. The [1.1.37 replay](../benchmarks/receiver_results.json) kept every prediction and cleared both file errors across 3,145 indexed files. XML now honors declared ISO-8859-1. Kotlin retries the parenthesized function type with the outer `suspend` modifier blanked for parsing, requires a clean second parse and preserves the original source.

On both runs each unchanged refresh reindexed and removed zero files. All five private dashboards passed at 1350 and 390 pixels, including project identity, home, health, file search, digest, impact, exact source-line citation, layout and browser error checks. We allowed 120 seconds per browser action. The checks do not time user interactions. See [reproduction instructions](../CONTRIBUTING.md).

```sh
python3 -m benchmarks.benchmark_receivers --root /tmp/dv-java-projects --fetch --dashboard --strict
```

## Java dispatch validation

We used all 11 fixtures in the [virtual calls](https://github.com/opalj/JCG/blob/4737aac8c2652acded1c4505961b6af52d06ceeb/jcg_testcases/src/main/resources/java/VirtualCalls.md) and [Java 8 interface methods](https://github.com/opalj/JCG/blob/4737aac8c2652acded1c4505961b6af52d06ceeb/jcg_testcases/src/main/resources/java/Java8InterfaceMethods.md) suites of [OPAL JCG](https://github.com/opalj/JCG). The benchmark authors supply required and prohibited targets. They did not review ContextVoyage. We selected these suites for inheritance and dispatch. They do not measure a whole application's call graph.

| Evaluation | Exact sets | Required targets present | Prohibited targets returned | Other candidates |
| --- | --- | --- | --- | --- |
| [First measurement](../benchmarks/dispatch_first.json) | 10/13 | 13/13 | 1/7 | 2 |
| [Class precedence replay](../benchmarks/dispatch_results.json) | 11/13 | 13/13 | 0/7 | 2 |
| [Receiver suggestion replay](../benchmarks/dispatch_receiver_results.json) | 13/13 | 13/13 | 0/7 | 0 |

The first run included an interface default alongside an inherited superclass body in J8DIM2. Applying class precedence per receiver removed that candidate. That replay kept an extra candidate in VC2 and VC4. The latest development replay uses a consistent concrete argument in VC2 and a literal array index in VC4. The full hierarchy still includes the other bodies. Verify which implementation runs.

The [runner](../benchmarks/benchmark_dispatch.py) checks both fixture hashes, removes imports and answer annotations while keeping line numbers and indexes each example separately without executing the application. It compares the source owner and method at each labeled line, using the suggested set if available, then the full set of visible bodies, then the resolved declaration. A missing required or explicitly forbidden result fails the run. Additional candidates reduce the exact score even when the authors left them unclassified.

```sh
git clone https://github.com/opalj/JCG.git /tmp/contextvoyage-jcg
git -C /tmp/contextvoyage-jcg checkout --detach 4737aac8c2652acded1c4505961b6af52d06ceeb
python3 -m benchmarks.benchmark_dispatch /tmp/contextvoyage-jcg
```

### Independent review of the library sample

The separate 98-site study below still needs two independent reviews. The [review utility](../benchmarks/review_bytecode.py) generates a [label-free review packet](../benchmarks/bytecode_review_packet.json) of pinned links in deterministic order. Send only this packet and the instructions below to each reviewer. Keep the reference labels, predictions and other responses out of their review. Store replies privately.

```sh
python3 -m benchmarks.review_bytecode > /tmp/java-review.json
python3 -m benchmarks.review_bytecode --reviews /tmp/review-a.json /tmp/review-b.json
```

Each reviewer supplies a distinct pseudonym in `reviewer` and completes every `target` and `rationale`. Record the expected symbolic invocation using the binary receiver, method and erased JVM descriptor, for example `demo.Rates#read(I)I`. Use `JDK` for a platform invocation and `abstain` when uncertain. Preserve IDs and links. Reviewers assess owner and signature. Artifact hashes are verified separately.

The comparison reports the count of matching responses out of jointly labeled sites, abstentions, disagreements and agreed labels conflicting with published bytecode. It exits unsuccessfully on unresolved cases. Have a third reviewer document a decision and supporting evidence for each listed ID before publishing a reviewed score. Preserve the frozen labels and original results. Different pseudonyms alone cannot establish reviewer independence.

## Published bytecode validation

On 28 December 2026 we tested [Java library calls](COMPILER.md#java-library-calls) on three projects absent from the earlier enterprise studies. Before implementing the resolver, we locked a sample from the published binaries. On the first complete run, **61/68 library calls** matched the expected target set exactly. After inspecting the disagreements and correcting multiline citations, a fresh download reproduced the same labels and the release replay matched **63/68**. Keep the first measurement separate from the replay. No independent human review took place.

| Project and pinned source | First exact | Replay exact | False links at JDK controls | Library edges across project | Unresolved before → after |
| --- | --- | --- | --- | --- | --- |
| [Apache Commons CSV 1.14.1](https://github.com/apache/commons-csv/tree/e14ef86d34211f9d1b9b6040c5f6dbafc93ba907) | 8/8 | 8/8 | 0/10 | 37 | 5,513 → 5,472 |
| [MyBatis Spring 3.0.4](https://github.com/mybatis/spring/tree/392fbc526aca9767a5ab884554ab3f5d5faa3776) | 23/30 | 25/30 | 0/10 | 323 | 3,184 → 2,860 |
| [Quartz 2.3.2](https://github.com/quartz-scheduler/quartz/tree/3533e4063644c0436ac5e873a75b647703aea6dd) | 30/30 | 30/30 | 0/10 | 270 | 14,379 → 14,109 |

The source-only configuration produced no external JAR edges by design. The library-enabled runs stored 630 such edges. Only the selected call sites were scored. Stored edges and unresolved invocation counts have different units. Libraries can also help javac recover calls within the project. JDK methods and missing libraries still contribute to the unresolved counts.

### What was checked

- The [reference generator](../benchmarks/bytecode_reference.py) uses `javap` on released JARs and verifies the [pinned revisions and SHA-256 digests](../benchmarks/bytecode_projects.json). It runs separately from ContextVoyage. It reads invocation instructions and line tables, keeps single-invocation lines containing the named call in the corresponding source and ranks them by a fixed seed, revision, file and line. It selects up to 30 calls to supplied libraries and ten JDK controls per project. The application's own binary is used only for reference labels.
- The [locked sites](../benchmarks/bytecode_sites.json) require the exact artifact digest, binary owner, method name, parameter and return descriptor on each line. A missing, additional or different target fails the site. The controls ask whether an isolated JDK call acquired a spurious library target. They do not estimate precision across all code.
- All 98 source citations matched. Both runs checked all three private dashboards in Chrome at 1350 and 390 pixels. The 916 indexed files had zero file errors and zero failed attributions. Unchanged refreshes reindexed zero files. No upstream build or application ran.
- The first attempt stopped on a compiler symbol with no module before producing a score. A guard allowed the [first complete measurement](../benchmarks/bytecode_first.json). After that measurement, citing the method token fixed [a split invocation](https://github.com/mybatis/spring/blob/392fbc526aca9767a5ab884554ab3f5d5faa3776/src/main/java/org/mybatis/spring/SqlSessionTemplate.java#L346-L347) and [a chained call](https://github.com/mybatis/spring/blob/392fbc526aca9767a5ab884554ab3f5d5faa3776/src/main/java/org/mybatis/spring/mapper/MapperScannerConfigurer.java#L421-L422). Both analyzer hashes are recorded.

### Five disagreements in v1.1.33

The [release report](../benchmarks/bytecode_results.json) records all five in MyBatis Spring. Four bytecode references name a more specific owner than javac's declaration for `getConfiguration`, `getInputStream`, `setAttribute` and `hasTimeout`. For example, `Resource` inherits `getInputStream` from `InputStreamSource`. A fifth call to `Cursor.close` resolves to `java.io.Closeable.close`, outside the selected libraries. We kept these differences in the score. Check declared and runtime receiver types before using a library edge to assess impact.

### Inherited calls in v1.1.34

The [development replay](../benchmarks/bytecode_inherited.json) kept the original project revisions, libraries and 98 sites. All **68/68** library target sets matched exactly, with zero spurious library targets at 30 JDK controls. Commons CSV matched 8/8, MyBatis Spring 30/30 and Quartz 30/30. All 98 citations matched. The three dashboards passed at 1350 and 390 pixels. This is a regression result on previously examined cases. It cannot estimate unseen-project precision.

The compiler now keeps the qualifying type and the declaring member separately. For example, the bytecode owner can be `Cursor` while the declaration belongs to `java.io.Closeable`. MyBatis Spring's library edge count rose to 326 with 2,857 unresolved invocations. Other project totals were unchanged. Much of each project remains outside the supplied classpath.

To replay this revision with the same prerequisites below, use the measured [commit b307b66](https://github.com/linson007/contextvoyage/commit/b307b66e98fb0b76283f4fadd28c9fcc068aef18) and run `python3 -m benchmarks.benchmark_bytecode --fetch --dashboard --strict`. The `--frozen` analyzer check belongs to v1.1.33.

### Reproduce the release replay

Use the full `v1.1.33` Git checkout with Python 3.13, the `languages` extra, JDK 21 with `javap`, Node and Chrome. The original environment used Temurin 21.0.7. Only the benchmark downloads projects and artifacts.

```sh
npm ci --prefix site --ignore-scripts
python3 -m benchmarks.benchmark_bytecode --fetch --frozen --dashboard
```

Use `--root /path/to/pins` for clean checkouts named `csv`, `mybatis` and `quartz` with the pinned archives in a sibling `jars` folder. Run `python3 -m benchmarks.bytecode_reference --root /path/to/pins` to regenerate the sample alone. Omit `--frozen` to compare a later analyzer. Add `--strict` to fail on any remaining mismatch, missing citation, file error or attribution failure. The five known disagreements fail that check on v1.1.33.

## Resolution replay

We revisited the four [frozen projects](#frozen-source-validation) in v1.1.30 after inspecting their failures. The [replay report](../benchmarks/resolution_results.json) preserves the score against the locked labels and records a second score with full Directus URLs. These projects now serve as regression tests. They cannot estimate accuracy on unseen repositories.

| Selected targets | First run | Replay |
| --- | --- | --- |
| OpenMRS Java calls | 22/24 | 24/24 |
| NetBox Python calls | 21/24 | 24/24 |
| NodeBB literal routes | 18/18 | 18/18 |
| Directus against controller paths | 0/24 | 0/24 |
| **Total using the original labels** | **61/90** | **66/90** |
| Directus against mounted paths | 23/24 | 24/24 |
| **Total using mounted paths** | **84/90** | **90/90** |

The last two rows replace the controller paths for the same 24 registrations. The original [mount audit](../benchmarks/mounted_results.json) was retrospective. In the replay, the runner reads `api/src/app.ts` and joins each controller import to its literal application prefix **before indexing**. For example, the controller path `SEARCH /` becomes `SEARCH /shares`. Missing or duplicate mounts stop the replay. The other 102 sites keep their original expectations.

- [Java initialization blocks and fields](COMPILER.md#java-method-resolution) now supply callers. The OpenMRS index still had 80,789 unresolved invocations across the repository, including calls to libraries without indexed declarations.
- [Python resolution](COMPILER.md#python-imports-and-argument-flow) checks a package that shares its checkout name and follows unshadowed imports inside nested functions.
- [Express route extraction](COMPILER.md#express-registrations) recognizes `SEARCH`. It marked 12/12 dynamic paths or mounts as unresolved, up from 5/12. Neither run linked any of the 24 negative controls.
- [Syntax retries](COMPILER.md#syntax-retries) reduced file errors from eight to zero across 8,587 files. All 126 source lines matched. Unchanged refreshes reindexed zero files. All four private dashboards passed at 1350 and 390 pixels.

We also reran the [nine earlier projects](#enterprise-dashboard-study) with default indexing. All 70 selected relationships matched, no links appeared at the 19 negative controls, and all nine dashboards passed at both widths. A separate Kill Bill run with `--java-modules` reproduced the [compiler sample](#java-compiler-recovery), including the 3,208 unresolved calls in that source set.

With the [same prerequisites](#selection-and-reproduction), run this from the v1.1.30 checkout.

```sh
python3 -m benchmarks.benchmark_frozen --fetch --mounted --dashboard --strict
```

Strict scoring uses mounted paths. Each project also reports `original_exact_matches` and `original_unexpected_targets` against the locked labels. Omit `--mounted` and `--strict` to inspect all original-label differences on the current analyzer. Use the earlier release below to reproduce the first run.

## Frozen source validation

On 28 December 2026 we froze the analyzer before opening four repositories absent from the existing study. The first complete run scored **61/90 exact positive targets**, zero links at 24 negative controls and five explicit unresolved markers across 12 nonliteral route checks. Investigating the Directus results exposed a mismatch between controller paths and mounted URLs. The raw total includes that mismatch and is unsuitable as a general accuracy estimate.

| Project and pinned source | Target | First exact matches | False links at controls | Explicit unresolved | Files | File errors |
| --- | --- | --- | --- | --- | --- | --- |
| [OpenMRS Core](https://github.com/openmrs/openmrs-core/tree/29ee09c12267235598a3673779b7a0a7dae23fbd) | Java static calls with `--java-modules` | 22/24 | 0/6 | — | 1,778 | 1 |
| [NetBox](https://github.com/netbox-community/netbox/tree/d0ccb7fe26ce1ce9397ea8c2a02857287a751dd1) | Python cross-file calls | 21/24 | 0/6 | — | 1,665 | 0 |
| [NodeBB](https://github.com/NodeBB/NodeBB/tree/b80642d60afaf5a097239e4abb6fccec7978275d) | JavaScript route registrations | 18/18 | 0/6 | 5/6 | 1,362 | 0 |
| [Directus](https://github.com/directus/directus/tree/7ef25318fc81c6d713b03e8ba2cc78ee1989facf) | TypeScript route registrations | 0/24 | 0/6 | 0/6 | 3,782 | 7 |

All four private dashboards passed in Chrome at 1350 and 390 pixels. Each run indexed the entire workspace with ContextVoyage's default file filters, then verified that an unchanged refresh reindexed zero files. The browser checked overview, health, file search, digest, change impact, source highlighting, page width and errors. The index reproduced all 126 selected source lines. No upstream project build or test suite ran. Directus is an additional source-available example under [MSCL-1.0-GPL](https://github.com/directus/directus/blob/7ef25318fc81c6d713b03e8ba2cc78ee1989facf/license) at this revision.

A fresh download reproduced every recorded field except elapsed times. Eight indexed files had syntax errors. All seven Directus errors occurred at [TypeScript type-only wildcard exports](https://github.com/directus/directus/blob/7ef25318fc81c6d713b03e8ba2cc78ee1989facf/sdk/src/index.ts#L9). OpenMRS had one error at an [annotated Java varargs declaration](https://github.com/openmrs/openmrs-core/blob/29ee09c12267235598a3673779b7a0a7dae23fbd/api/src/main/java/org/openmrs/api/db/hibernate/HibernateSessionFactoryBean.java#L83).

### Where the first run disagreed

- OpenMRS missed a static initialization block in [Daemon](https://github.com/openmrs/openmrs-core/blob/29ee09c12267235598a3673779b7a0a7dae23fbd/api/src/main/java/org/openmrs/api/context/Daemon.java#L74) and a field initializer in [Security](https://github.com/openmrs/openmrs-core/blob/29ee09c12267235598a3673779b7a0a7dae23fbd/api/src/main/java/org/openmrs/util/Security.java#L49). At that revision the JDK helper needed a method caller. Neither site had one. Across this workspace there were 80,789 unresolved invocations and zero attribution failures.
- NetBox missed calls to `has_feature`, `normalize_port_mapping` and `compute_flow_rate_display`. NodeBB emitted `GET /test` for a router with a [computed debug mount](https://github.com/NodeBB/NodeBB/blob/b80642d60afaf5a097239e4abb6fccec7978275d/src/routes/debug.js#L34). The reference expected an explicit unresolved marker.
- The Directus reference considered literal paths within each controller. ContextVoyage included [application mounts](https://github.com/directus/directus/blob/7ef25318fc81c6d713b03e8ba2cc78ee1989facf/api/src/app.ts#L321-L405) declared in another file. A separate [post-run audit](../benchmarks/mounted_results.json) joined each controller import with its literal mount and matched **23/24** full paths. The remaining miss is [SEARCH /shares](https://github.com/directus/directus/blob/7ef25318fc81c6d713b03e8ba2cc78ee1989facf/api/src/controllers/shares.ts#L147). Six interpolated paths retained a symbolic UUID constraint without the expected unresolved marker. Those six are outside the mount audit. These observations do not verify runtime registration or feature flags.

### Selection and reproduction

The [reference generator](../benchmarks/reference_sites.py) reads source independently of ContextVoyage. It uses simple declarations and explicitly imported public static Java methods, the Python standard library AST for directly imported functions and literal JavaScript and TypeScript router registrations. Negative controls include JDK calls, Python built-ins and middleware. For nonliteral expressions or mounts, the test requires explicit uncertainty. These rules exclude much of each repository. The same team chose the rules and inspected disagreements. A third party has yet to adjudicate the labels.

We ranked eligible locations within each category by SHA-256 of a fixed seed, revision, path, line and relation. We kept up to 24 positives, six controls and six nonliteral checks per project. The [locked manifest](../benchmarks/frozen_sites.json) includes the eligible counts. A second scorer compared exact target sets, including unexpected targets. Both scorers read the same graph. The [first complete results](../benchmarks/frozen_results.json) include the hashes of the 135 tracked analyzer files as a group and the manifest. The first attempt at reading back a dashboard graph stopped because multiple SQLite files existed. The runner now opens the registered graph. Neither the analyzer nor the labels changed during this evaluation.

From a full Git checkout of `v1.1.29` with Python 3.13, the `languages` extra, JDK 21, Node, Chrome and `npm ci --prefix site --ignore-scripts`, run the following. Fetching creates temporary copies of the pinned source.

```sh
python3 -m benchmarks.benchmark_frozen --fetch --frozen --dashboard
```

Use `--root /path/to/checkouts` instead of `--fetch` for clean directories named `openmrs`, `netbox`, `nodebb` and `directus`. Use `python3 -m benchmarks.reference_sites --root /path/to/checkouts` to regenerate the labels without running the analyzer. Reproduce the separate Directus check with `python3 -m benchmarks.audit_mounted_routes --repo /path/to/checkouts/directus`. Omit `--frozen` when comparing a newer analyzer. Add `--strict` to fail on any discrepancy or file error. The recorded results intentionally fail strict scoring. Browser failures cause a nonzero exit even without `--strict`.

## Enterprise dashboard study

On 28 December 2026 we tested ContextVoyage against nine pinned public repositories. A team evaluating a new codebase should check its own framework's routes and calls. The first run on Kill Bill illustrates why. Default indexing left all eight routes unresolved while finding every selected call in pretix.

### Java compiler recovery

The [v1.1.29 replay](../benchmarks/compiler_results.json) reran all 1,976 Kill Bill files with `--java-modules` on Temurin 21.0.7. A [bounded retry](COMPILER.md#java-method-resolution) at three casts in one file recovered the source set where a javac exception previously prevented analysis of 4,374 invocations across 182 files. The failed-attribution count fell to zero. Both Chrome widths showed the retry notice and all eight selected routes still matched.

Within `util/src/main/java` the graph stored **1,066 distinct Java call edges**. The compiler still reported **3,208 unresolved calls** there and 104,867 across the entire repository, including external libraries and JDK calls without indexed declarations. Calls and edges have different units. Repeated edges on the same line collapse, and a local target could lack a represented caller in that release, for example in an initializer.

The [mapper sample](../benchmarks/compiler_sites.json) checked five recovered local targets and two calls without local targets against the [original source](https://github.com/killbill/killbill/blob/36c3921d0d81cdad34371925ce828382d4336764/util/src/main/java/org/killbill/billing/util/dao/EntityHistoryModelDaoMapper.java#L42-L58). All seven matched, including the retained lines. These are regression cases selected during diagnosis. Reproduce with the full command below. Using `--only jaxrs` skips the affected source set.

```sh
python3 -m benchmarks.benchmark_enterprise --fetch --holdout --project killbill --java-modules --dashboard --strict
```

### Reliability replay in build 1.1.27

The [measured commit](https://github.com/linson007/contextvoyage/commit/4787a212ad6617cdc70fef26da4a6d9eb04e90e2) was the 1.1.27 build. These analysis changes shipped in v1.1.28 with an additional fix for simultaneous SQLite store creation.

We retained the original manifests and reran all nine projects after improving same-package JAX-RS resolution and syntax handling. The [recorded replay](../benchmarks/reliability_results.json) includes project revisions, timings, source checks, browser widths and the optional JDK result. The seven development repositories matched 54/54 relationships. Kill Bill and pretix now each match 8/8. These two projects have since been used for development. All nine are regression cases at this release.

- Default indexing matched **70/70 selected relationships** and produced zero links at 19 negative controls. It flagged all four runtime-dependent calls as unresolved. The same five metadata lines remained masked. Desktop and narrow Chrome checks passed on all nine workspaces.
- There were zero file parse errors among the same 23,102 files. The 74 former failures included 57 Go, 14 TypeScript or TSX and three JavaScript files. A clean parse says nothing about unmeasured relationships or successful compilation.
- In a separate whole-repository Kill Bill run with Temurin 21.0.7 and `--java-modules`, the dashboard opened and all eight routes matched. A javac failure still left **4,374 method calls across 182 files** without compiler attribution. Inspect the [compiler status](COMPILER.md#java-method-resolution) before using the call graph. A healthy route sample cannot establish complete caller coverage.

### Original study in v1.1.26

#### First run and development replay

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

#### Follow-up projects

We froze extraction before selecting the [two follow-up cases](../benchmarks/enterprise_holdout.json). Each supplied eight expected links and two negative controls. Neither project produced links at the negative sites.

| Pinned project | Selected evidence | Default matches | Files with errors / indexed | Dashboard |
| --- | --- | --- | --- | --- |
| [Kill Bill](https://github.com/killbill/killbill/tree/36c3921d0d81cdad34371925ce828382d4336764) | JAX-RS accounts and invoices using shared path constants | 0/8 | 2/1,976 | Both widths |
| [pretix](https://github.com/pretix/pretix/tree/8dcb625506a15b14844488c6c48b9198f7b8dfb3) | Python order and invoice calls | 8/8 | 1/1,440 | Both after query fix |

An optional full Kill Bill run with Temurin 21.0.7 failed inside javac during analysis. Restricting the workspace to the `jaxrs` folder with the same JDK resolved **8/8** and both dashboard widths passed. That run indexed 155 files with no file errors. Use it to investigate path constants within this module. It excludes callers and definitions elsewhere in the repository.

The first pretix overview exceeded the browser's 30-second timeout. We changed the dashboard query to look up Python definitions by both symbol and role, then reran both widths with the original timeout. This change did not affect the extracted relationships.

### Study scope and reproduction

Each project used a separate private workspace and a clean Git revision. We indexed source with the language parsers and refreshed the unchanged workspace. No upstream application, project build or upstream test suite ran. At 1350 and 390 pixels wide, Chrome checked the ContextVoyage overview, health, path filter, file digest, change impact and one highlighted source line per project. It also checked page width, browser exceptions and HTTP errors. These checks exercise the desktop and narrow layouts in Chrome.

The [original v1.1.26 results](../benchmarks/enterprise_results.json) include misses, label hashes, file counts and single-run timings. Each expected match requires the specified file, line, relation and target. A wrong extra target also appears as a gap. In the original v1.1.26 default runs, 87 of 92 selected lines matched their retained excerpts. The remaining five, two Avro lines and three Go module lines, were intentionally masked as deployment metadata. The 74 files with errors include TypeScript, Go and JavaScript. The examples leave most of the 23,102 indexed files unscored.

We also made three controlled edits to a temporary copy of Fineract's loan Avro schema. The comparison found the changed ID type, removed account number default and new field without a default. It still requested a compatibility check. Nested event payload tests use synthetic examples. This study provides no measured production rate for event compatibility, whole-repository precision or runtime reachability.

Use the measured commit for an exact replay or a release checkout to compare versions. With Python 3.13, Node and Chrome installed, run these commands. The fetches use GitHub and the temporary indexes retain local source until cleanup.

```sh
python3 -m pip install -e '.[languages]'
npm ci --prefix site --ignore-scripts
python3 -m benchmarks.benchmark_enterprise --fetch --dashboard
python3 -m benchmarks.benchmark_enterprise --fetch --holdout --dashboard
# Optional separate run with a JDK on PATH
python3 -m benchmarks.benchmark_enterprise --fetch --holdout --project killbill --only jaxrs --java-modules --dashboard
```

Use `--project shopizer` to select a project, or replace `--fetch` with `--root /path/to/checkouts` for clean, pinned folders named by manifest key. Omit `--dashboard` to skip Chrome. Browser failures fail the run. Add `--strict` to fail on file errors, unmatched labels, unexpected links or missing citations. Both default sets passed strict mode on v1.1.27. The full optional JDK run failed strict attribution checks with build 1.1.27 on Temurin 21.0.7. It passed in v1.1.29 on the same JDK. Both original sets had file errors on v1.1.26.

## Historical schema changes

We selected [37 expected differences](../benchmarks/schema_history.json) in 11 file comparisons across ten commits, then compared the parent and child blobs. The labels include additions as well as potential breaking changes. They were written before scoring by the same team that used the failures to improve extraction. A license-only change produced zero findings in both versions.

| Project | Example | v1.1.26 matches | v1.1.27 matches |
| --- | --- | --- | --- |
| Google Online Boutique | [Address field numbering](https://github.com/GoogleCloudPlatform/microservices-demo/commit/6f10ac979447ee2c66226a3e5da286f982bb6592) and [currency RPC signature](https://github.com/GoogleCloudPlatform/microservices-demo/commit/22f6fccaf7a0bffd48d1b9c57dbef4a5e9cf6a82) | 18/20 | 20/20 |
| OpenTelemetry Demo | [Zip code type](https://github.com/open-telemetry/opentelemetry-demo/commit/133d089a6d7e082a277a0c4ed134b62ca08b4c7e) and [product review service removal](https://github.com/open-telemetry/opentelemetry-demo/commit/66a5b733574c7dfbe8b6ff1d76fafb1db01d6338) | 14/14 | 14/14 |
| Apache Fineract | [Nullable installment buckets](https://github.com/apache/fineract/commit/2fe1b0e7d3e0c89070bb37a9e354dead4131c69d) and [transaction event additions](https://github.com/apache/fineract/commit/8d75b9a128608becf7e4bb056512b3b18dbfdfc3) | 3/3 | 3/3 |
| Total | No unexpected findings in either run | 35/37 | 37/37 |

The two misses were a field with the same name and a new number, and a method with the same name and new message types. The [results](../benchmarks/reliability_results.json) count exact identifiers, categories and applicable before/after values. The replay checks the first parent, digest and line bounds. Each comparison still reports a missing external compatibility check. It analyzes selected schema files without building any application, evaluating production traffic or proving that a downstream consumer failed.

```sh
python3 -m benchmarks.benchmark_schema_history --fetch --strict
```

For an offline run, replace `--fetch` with `--root /path/to/repositories` containing Git stores named `microservices-demo`, `opentelemetry-demo` and `fineract` with the listed commits, parents and blobs. In the separate [Petclinic caller replay](EVALUATION.md), `python3 -m benchmarks.benchmark_history` identified both Angular visit writers before the server made the date required. The refreshed and clean comparisons agreed. This uses the [TypeScript compiler setup](COMPILER.md#trace-a-qualified-api-call).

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

Open **Payload key renamed** in the [Commerce review](https://linson007.github.io/contextvoyage/dashboard.html?view=review). Orders now sends `id`. Shipping still reads `order_id`. The parcel also changes from `zone` to `region` and the weight becomes a string.

![The producer now sends id and the Shipping subscriber still reads order_id on line 3](event-payload.png)

Run this disposable example with the `languages` extra installed. It compares two snapshots without running the sample applications.

```sh
work=$(mktemp -d)
mkdir -p "$work/app/orders" "$work/app/shipping"
printf '%s\n' 'class Orders { void send() { kafkaTemplate.send("cancelled", Map.of("order_id", 7)); } }' > "$work/app/orders/Orders.java"
printf '%s\n' '@broker.subscriber("cancelled")' 'def receive(event): return event["order_id"]' > "$work/app/shipping/listener.py"
python3 -m contextvoyage --db "$work/base.sqlite" index "$work/app"
printf '%s\n' 'class Orders { void send() { kafkaTemplate.send("cancelled", Map.of("id", 7)); } }' > "$work/app/orders/Orders.java"
python3 -m contextvoyage --db "$work/head.sqlite" index "$work/app"
python3 -m contextvoyage.review "$work/base.sqlite" "$work/head.sqlite"
```

Find `changed_event_payload` under `candidates`, or under `changes` in a managed comparison. Check `removed_keys` for `order_id` and `consumer_reads` for `shipping/listener.py:2`. Each possible read includes the head file digest, read line and subscription line. At most 20 reads appear per change. Inspect `consumer_reads_truncated` for additional results. A default value may make a read optional. Test the actual serialized event with each subscriber.

The comparison tracks up to 64 paths, four levels deep, using ASCII identifier keys of up to 64 characters. Top-level changes stay in `removed_keys` and `added_keys`. Check `removed_paths` and `added_paths` for direct children of objects visible on both sides. A renamed parent produces a parent change. For example, change the Java payload above from `Map.of("parcel", Map.of("zone", "west", "weight", 1))` to `Map.of("parcel", Map.of("region", "west", "weight", "1"))`. Use `event["parcel"]["zone"]` in the listener. Look for `parcel.zone` in `consumer_reads` and a number-to-string change at `parcel.weight` in `changed_types`.

For arrays, compare `{"items":[{"sku":"A","amount":2}]}` with `{"items":[{"ref":"A","amount":"2"}]}`. A visible subscriber reading `event["items"][0]["sku"]` can cite `items[].sku`. Expect a removed member and a type change at `items[].amount`. Index producers and subscribers from all relevant repositories in the same workspace. Numeric indexes refer to a shared item shape, without asserting a particular array length.

Python lists, Java `List.of` and JavaScript or TypeScript literal arrays need 1–16 explicit elements with an identical known shape within the traversal limits. Empty, mixed and dynamic arrays provide no member comparison. These examples use synthetic regression fixtures.

Only known literal categories on both sides can establish a type change. Numbers share one category. A dynamic child, spread, duplicate key or excess depth can hide the subtree. Mixed KafkaJS batches and ambiguous publications can suppress comparison. Indirect reads, transformations and serializers need tests. A missing read gives no compatibility guarantee. Go and Kotlin event support here covers topic references only.

## Schema compatibility

Compare snapshots with `python3 -m contextvoyage.review base.sqlite head.sqlite`. Look for `changed_type` with `field`, `before_type`, `after_type` and the proposed line. For OpenAPI 3, inline objects and array items can also report a newly required property. For example, a required SKU under an inline array can appear as `Order.lines[].sku`. Dots and open brackets in literal property names are escaped. Local references remain separate graph links. External references, arbitrary compositions and runtime validation need a separate check.

For Protobuf, `changed_field_number` flags a new decimal tag on the same named message field. `changed_rpc_signature` flags a change to the input, output or `stream` modifier of a named method. Inspect `field`, `before_value`, `after_value` and the head citation. The comparison needs a unique declaration on both sides. It does not resolve imports, equivalent type aliases, every map or oneof declaration, reserved numbers or field reuse across renames. Run the appropriate compatibility and generated-client checks.

For a primitive numeric field in an Avro `.avsc` file, `int` to `long` gives `new_reader_old_writer=promotion` and `old_reader_new_writer=unsupported`. Reversing the edit reverses the advice. This compares primitive numeric storage types only. Check precision, logical annotations, defaults, unions and registry rules separately. The result retains `compatibility=unverified` and cannot clear an external compatibility gate.

Avro comparisons cover inline records, arrays, map values and nullable wrappers with one non-null branch. A new field may need a default for new readers of older data. A removed field may need a default for older readers of new data. `removed_avro_default` flags the loss of a declared default. See [Avro schema resolution](https://avro.apache.org/docs/1.12.0/specification/#schema-resolution). The comparison records default presence only. Named references, aliases, promotions, defaults, logical types and multi-record unions still require verification. The local hints remain `unverified` and do not satisfy `missing_compatibility_checks`. Use the [enterprise review workflow](ENTERPRISE.md#choose-pr-gate-checks) and a matching Schema Registry or oasdiff result.

Run `contextvoyage refresh` after upgrading and before editing. Rebuild both sides with matching settings, restart readers and republish shared indexes. The saved index format and permissions have not changed. The new extractor version forces a fresh parse.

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

## Cross-file call comparison

The [scorer](../benchmarks/benchmark_multilang_calls.py) checks the caller file and line, cross-file target path and class plus method name. Overload signatures and generated ordinals are ignored. A control is a line where no cross-file project call is expected. An extra target is recorded even when the expected target matches.

| Pinned checkout | Tracked / indexed files | ContextVoyage first | ContextVoyage replay | Repowise 0.65.0 | Controls |
| --- | --- | --- | --- | --- | --- |
| [RocketMQ](https://github.com/apache/rocketmq/tree/d8cd820487930c00bef1f6601bf112c7e5f35db1) · Java | 2828 / 2490 | 11/11 | 11/11 | 11/11 | 4 |
| [TypeORM](https://github.com/typeorm/typeorm/tree/908d33f52c3d0f214fad71bb3e0f32da2401a20b) · TypeScript | 3832 / 3733 | 13/13 | 13/13 | 13/13 | 4 |
| [Hangfire](https://github.com/HangfireIO/Hangfire/tree/01f457f5d4e69a8f96cd52d1ae69347375428303) · C# | 611 / 510 | 0/15 | 15/15 | 15/15 | 4 |
| [Serilog](https://github.com/serilog/serilog/tree/f951c20cbccf2154eb09920437bd95e8b37f75c0) · C# | 1111 / 898 | 0/14 | 14/14 | 14/14 | 6 |

For the [first three projects](../benchmarks/multilang_sites.json), [1.1.48](../benchmarks/multilang_first.json) matched 24/39. The [replay](../benchmarks/multilang_results.json) adds [C# static calls](INJECTION.md#c-sharp-static-calls). The [Serilog labels](../benchmarks/serilog_sites.json) were frozen separately after that work. The [first development build](../benchmarks/serilog_first.json) missed all 14 Serilog calls while Repowise found all 14. The [rerun](../benchmarks/serilog_results.json) handles trailing defaults, global namespace imports in ancestor directories and calls in constructors. Use the analyzer digests to distinguish the two development builds.

Neither tool linked a control or reported an additional target on these replay sites. The whole-checkout replays recorded zero ContextVoyage parse errors after narrow grammar retries for a Java escaped quote and two C# LINQ files. The private dashboard opened indexed source and line citations at 1350 and 390 pixels for each project.

One evaluator selected these sites before scoring. The samples concentrate on a few utility classes. The fixes used the misses, so the reruns measure regression coverage. The study does not estimate repository-wide recall, overload resolution, runtime accuracy or general parity. [Reproduce the indexes separately](../CONTRIBUTING.md#replay-source-comparisons).

## FluentValidation call comparison

We froze a separate [label set](../benchmarks/fluent_sites.json) on [FluentValidation](https://github.com/FluentValidation/FluentValidation/tree/5903fa65863ec66dabf10646b9c09b33130a03e8) before running either indexer. It covers 13 direct calls to `ExtensionsInternal`, `RangeValidatorFactory` and `DefaultValidatorOptions` plus 103 simple `ArgumentNullException.ThrowIfNull` controls across 16 caller files. The controls test one common framework API. A label expects a method family and target path on the given source line.

| Run | Matched | Linked controls | Additional targets |
| --- | --- | --- | --- |
| [ContextVoyage 1.1.49 first run](../benchmarks/fluent_first.json) | 0/13 | 0/103 | 0 |
| [ContextVoyage 1.1.50 replay](../benchmarks/fluent_results.json) | 10/13 | 0/103 | 0 |
| Repowise 0.65.0 | 13/13 | 0/103 | 4 |

The [C# update](INJECTION.md#c-sharp-static-calls) follows imports relative to their declaring namespace and accepts calls from generic classes. The remaining three sites use [two competing overloads](https://github.com/FluentValidation/FluentValidation/blob/5903fa65863ec66dabf10646b9c09b33130a03e8/src/FluentValidation/DefaultValidatorOptions.cs#L70-L80). Repowise's four additional targets correspond to `IRuleBuilder.SetValidator` on the same lines as the range factory calls. Those lines contain two calls, so the extra targets do not establish an error.

ContextVoyage indexed 258 files out of 296 tracked, recorded zero parse errors and passed dashboard navigation and source citation checks at 1350 and 390 pixels in both runs. The first run evaluated an unchanged release on a new project. The replay used the misses for development. One evaluator selected the examples. [Run the comparison](../CONTRIBUTING.md#replay-source-comparisons) before generalizing to another codebase.

## FastAPI call comparison

We selected a new [FastAPI full-stack template revision](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1/backend/app/api/routes) and froze the [site list](../benchmarks/template_sites.json) before indexing it with either tool. The two route files are `login.py` and `users.py`. The sample contains calls to the project's CRUD, security and utility functions plus all six `session.add` and `session.commit` controls. The [scorer](../benchmarks/benchmark_template_calls.py) compares exact caller path, line and target file and function. A control should have no project-local callee.

| Tool | Expected calls found | Extra targets | Controls with a false link |
| --- | --- | --- | --- |
| ContextVoyage 1.1.47 | 23/23 | 0 | 0/6 |
| Repowise 0.65.0, fast mode | 23/23 | 0 | 0/6 |

The template [requires Python 3.14](https://github.com/fastapi/full-stack-fastapi-template/blob/7578e890e346fad139e34ce8900fd6b72ef7ccb1/backend/pyproject.toml). A preliminary ContextVoyage run on 3.13 produced one syntax error in `backend/app/api/deps.py` outside the labels. The [recorded run](../benchmarks/template_results.json) used Python 3.14.4 and had zero parse errors. ContextVoyage verified 29 citations and its private dashboard at 1350 and 390 pixels. No template application code was executed.

These are source-derived labels from one evaluator. This tie concerns direct cross-file calls, with no independent human adjudication. The comparison does not measure framework injection, cross-service accuracy, dashboard quality or review outcomes. See [reproduction](../CONTRIBUTING.md#replay-source-comparisons) and the earlier NetBox comparison below.

## NetBox call comparison

On 28 December 2026, ContextVoyage, Repowise 0.65.0 and Graphify 0.9.132 each matched all 24 expected cross-file Python calls and returned no cross-file targets at six built-in calls. [Recorded counts](../benchmarks/netbox_calls.json) cover [30 previously selected sites](../benchmarks/frozen_sites.json) from the same NetBox revision. Our [source-based label generator](../benchmarks/reference_sites.py) selects simple calls with one call per line. These labels predate this comparison and were visible during development. This is a regression sample. It cannot rank product accuracy, ticket interpretation, performance or cross-service impact.

The [scorer](../benchmarks/benchmark_call_comparison.py) checks revisions, normalizes Python targets by file and qualified name and compares exact sets by source line. It reads ContextVoyage `py_calls`, Repowise `calls` with recorded call lines, and Graphify `calls` with line locations including repeated sites. Precision and recall count targets. The exact-site count includes controls. Graphify reported an incomplete parse of `mkdocs.yml` and 119 files with no symbols. The sample covers only the labeled Python lines. Repowise used fast indexing on a shallow checkout.

To repeat, use Python 3.13 with the [isolated provider environments](PROVIDERS.md#reproduce-the-five-repository-lab). Use disposable copies and a temporary home because provider initialization can write editor settings and Git hooks. Run from the ContextVoyage checkout. Fetching the public source and installing tools require network access. The scorer runs offline.

```sh
lab=$(mktemp -d)
mkdir "$lab/home"
git init -q "$lab/netbox"
git -C "$lab/netbox" fetch --depth=1 --no-tags https://github.com/netbox-community/netbox.git d0ccb7fe26ce1ce9397ea8c2a02857287a751dd1
git -C "$lab/netbox" checkout -q --detach FETCH_HEAD
cp -R "$lab/netbox" "$lab/rw"
cp -R "$lab/netbox" "$lab/gf"
tools="$PWD/.contextvoyage"
(cd "$lab/rw" && env -i HOME="$lab/home" PATH="$tools/rw/bin:/usr/bin:/bin" LANG=en_US.UTF-8 repowise init --yes --mode fast --no-prose)
(cd "$lab/gf" && env -i HOME="$lab/home" PATH="$tools/gf/bin:/usr/bin:/bin" LANG=en_US.UTF-8 graphify . --code-only)
.venv/bin/python -m benchmarks.benchmark_call_comparison "$lab/netbox" "$lab/rw/.repowise/wiki.db" "$lab/gf/graphify-out/graph.json"
```
