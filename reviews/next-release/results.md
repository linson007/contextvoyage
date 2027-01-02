# Release measurements

[Assessment](README.md) · [Original review](../end-to-end/README.md) · [Decision rules](plan.md) · [Agent outcomes](agent-results.md) · [Next steps](roadmap.md)

These checks use disposable projects on one 24 GiB Apple silicon host. Multiple processes, containers, clients and virtual users shared that computer. A separate compiler, runtime, reader or client can corroborate a result, but all tests were conducted by the same reviewer. No customer repositories, hosted assistant sessions or production traffic were used.

The [v1.1.86 candidate record](evidence/inputs.json) identifies the 774 tracked files outside plans and reviews, the local build and the client checks on that build. Earlier experiments are identified separately. Run [the offline checker](check.py) on the release checkout to verify consistency. Rebuilding a wheel changes archive metadata. Compare the actual package entries and source contents when testing a new build.

## Release workflow

**v1.1.88 leaves the application logic in v1.1.87 intact.** The [first macOS job](https://github.com/linson007/contextvoyage/actions/runs/53337193601/job/165181091990) and [retry](https://github.com/linson007/contextvoyage/actions/runs/53337193601/job/165189511247) both passed the core and expanded test suites, including the three previously failing Kotlin cases. The retry reported 89% coverage. Both jobs reached the 20-minute time limit before the release benchmarks. The package never reached PyPI.

The [workflow](../../.github/workflows/test.yml) now allows 35 minutes on macOS and 20 on Ubuntu. I compared the parsed configurations. All 15 integration steps, the 80% coverage floor, benchmark thresholds, permissions and release dependencies stayed the same. `actionlint` 1.7.7 passed with shell checking enabled.

The [input and replay record](evidence/publication.json) links this release to the v1.1.87 retest. Only the workflow, change log, contributor guide, Python version field and Helm app version changed outside the review. Comparing the 187 wheel entries by content after normalizing the metadata directory name found changes only to `__init__.py`, `METADATA` and `RECORD`. The index format and chart version are unchanged.

The expanded local macOS suite passed all 1,403 tests with 90% coverage. The offline Linux container passed 1,389 with the same 14 optional skips as v1.1.87. The core source installs passed 929 tests on Python 3.9.6, 930 on 3.13.7 and 929 on 3.14.4. They skipped 474, 473 and 474 respectively. These runs overlap.

All 18 replay fingerprints matched after accounting for the client version. The repeat used the same synthetic fixtures. Both SDKs and the CLI agreed again, including 32 language edit states. The 44 private change comparisons, projection limit, denial counts and four restores matched v1.1.87. Across the four live checks the largest HTTPS p95 was 129.78 ms, the largest developer p95 was 2.23 s and each restore took less than 1.53 s. The record compares decisions with timing fields removed. The portal handoff with three different permissions still returned two, one and zero published callers, with no edits sent to the shared service.

In three short waves per workload, 16 active clients represented 550 identities. The audit matched all 4,950 requests, including 495 expected denials. The highest wave p95 was 357.38 ms for mixed requests, 241.28 ms for sites and 524.66 ms for Explore. These checks supplement the [longer runs](#dedicated-runs) on the first candidate.

The local site build checked 51 pages, 882 search entries and 45 tools. Chrome exercised the copied first-use commands, both Kotlin modes, the private dashboard and portals. The offline assessment passed in Chrome and WebKit. The same [accessibility checks](#browser-and-editor-checks) found no automated violations. Contrast and video caption review still require human judgment.

## Kotlin installation retest

The [v1.1.86 macOS job](https://github.com/linson007/contextvoyage/actions/runs/53332134309/job/165164936235) failed three Kotlin checks. Pages deployed the documentation, but the job blocked the package release. I reproduced the setup failure with the Homebrew Kotlin 2.5.0 package and a JDK 21. The indexer found the launcher and looked for the JARs in the standalone location. The [Homebrew formula](https://github.com/Homebrew/homebrew-core/blob/main/Formula/k/kotlin.rb) keeps them under `libexec`.

**What changed in v1.1.87?** The indexer and `doctor` now [check both layouts](../../architecture/COMPILER.md#kotlin-jvm-calls) and require a complete compiler and standard library in the same directory. A launcher alone no longer qualifies. This changes discovery before compilation. It leaves the call matcher, reader, format 35, client interfaces and access rules unchanged. Retry a failed build after installing the compiler. Successful indexes need no migration.

The [release record](evidence/release.json) identifies each changed product file, the local archives and repeated checks. Of 774 product inputs, 763 were byte-identical. The five changed wheel entries were the two implementation modules, the version module and two package metadata files. The source archive also includes documentation, Helm metadata and the regression tests. Run `python3 -IS reviews/next-release/check.py --check-tree --at-least 95` from the repository root to check all three sets of inputs.

I repeated all 79 focused tests with standalone Kotlin 2.2.21 and Homebrew Kotlin 2.5.0. The three failing tests passed with both. The earlier model decisions, 100,000-file timings, four-hour runs and cluster drill below remain measurements of the v1.1.86 candidate. I did not repeat them or change a grade for the packaging correction.

| v1.1.87 verification | Result |
|---|---|
| macOS, Python 3.13.7 with extras | All 1,403 tests passed, including both new installation tests. Coverage was 90%. |
| Linux arm64, Python 3.13.18 with extras | The offline source archive passed 1,389 tests with 14 optional skips. The container lacked nested Docker, Helm, DuckDB, NumPy and local models. |
| Source archive, core only | Python 3.9.6 passed 929 with 474 optional skips. Python 3.13.7 passed 930 with 473 optional skips. |
| Eight languages | The caller grid, syntax fallbacks and 1,008 runtime outcomes matched the earlier records. The installed SDK and CLI agreed across all 32 edit states. |
| Clients and editors | Both SDKs, all 45 operations with and without vectors, the explicit file examples and the upgrade from v1.1.85 matched the earlier results. The CLI could read the ordinary index after rollback. |
| Shared releases | All 44 private comparisons agreed with full rebuilds. Four restores passed. The SQLite and PostgreSQL runs accounted for 2,728 decisions including four withheld during deliberate logging failures. The 2,000-site boundary replay matched. |
| Short load checks | Three waves per workload covered 4,950 requests from 550 synthetic identities with 16 active clients. All 495 expected denials and 4,455 allowed requests were accounted for. Worst wave p95 was 354.84 ms for mixed requests, 234.38 ms for direct sites and 539.30 ms for Explore. |
| Browsers | The build checked 51 pages, 881 search entries and 45 tools. Chrome passed the 15 diagrams, Commerce, the offline first-use install, the private dashboard and portals. Chrome and WebKit passed the offline report. |

The first Chrome run missed an Enterprise heading. I reproduced a dropped socket for `web.js` on the temporary HTTP server. Four consecutive heading checks and the unchanged full suite passed on loopback with persistent HTTP connections. The 102 public and 17 private accessibility scans reported no violations. Contrast and video captions still need manual review.

For reproducibility the `replays` field stores SHA-256 hashes of the repeated JSON responses with sorted keys. The checker compares them to the original results with the new client version, and checks the separate latency and audit records. The remaining sections report the original candidate and its controls.

## Caller accuracy

[Grid, runtime and installed evidence](evidence/callers.json) · [Fixture generator](../../benchmarks/benchmark_caller_matrix.py) · [Execution check](../../benchmarks/benchmark_caller_runtime.py) · [Setup](../../CONTRIBUTING.md#check-a-local-release-candidate)

The same eight families each have 20 cross-file calls, 20 misleading lookalikes and an additional project with one of each. The fixture records the expected line as it writes the source. Each positive must return the right caller with a covering excerpt. Each negative must have no such link. A second build removes calls and checks incremental refresh against a fresh database.

| Caller family | Mode on this grid | Required found | Prohibited returned | Exact after edit |
|---|---|---:|---:|---:|
| Python | Indexed import | 21/21 | 0/21 | 42/42 |
| Java | JDK | 21/21 | 0/21 | 42/42 |
| TypeScript | TypeScript compiler | 21/21 | 0/21 | 42/42 |
| JavaScript | TypeScript compiler | 21/21 | 0/21 | 42/42 |
| Go | Go helper | 21/21 | 0/21 | 42/42 |
| C# | Static helper | 21/21 | 0/21 | 42/42 |
| Rust | Indexed module | 21/21 | 0/21 | 42/42 |
| Kotlin | Opt-in JVM analysis | 21/21 | 0/21 | 42/42 |

**The Kotlin improvement requires setup.** The [previous run](../end-to-end/implementation/results.md#language-accuracy) missed the 21 Kotlin positives. With all five compiler-dependent families in syntax mode, this run missed **105 of 105** positives in those families. It marked the coverage gap and produced no forbidden links. A zero count in this mode does not clear a change.

**Independent check.** I compared the index of each unmodified input with an instrumented copy of the same example running in its language runtime. The harness checks the fixture digest before executing it. Across the original and edited projects, 672 caller executions gave 504 invoked and 504 silent declaration checks. All 1,008 agreed. A second pass produced identical trace records. The variants share templates. They are a regression grid, with no population accuracy estimate.

The [Kotlin tests](../../tests/test_kotlin_calls.py) also compile the original filenames separately and compare disassembly from `javap`. Two aliased calls on one line gave one citation. Two distinct fixed receivers gave two. Mixing fixed and overridable receivers with the same name left the line unresolved. The tests cover overloads, shadowing, references outside the visible folder, failed builds and a published reader. The [supported subset](../../architecture/COMPILER.md#kotlin-jvm-calls) excludes project build scripts, generated code, mixed-language dispatch and external dependencies.

**Installed client.** Each language went through working, stale, removed and restored states on CLI and MCP. The 32 pairs returned a current line, withheld a changed file, reported the appropriate gap after removal and restored the line. Each run checked a source-free form and refused a stale selection. Kotlin uses a `35+kt` reader marker. An older reader rejected the compiled index without changing it. Rebuilding without Kotlin restored syntax-only compatibility. Upgrade every query host before enabling the compiler. The shared hub does not export Kotlin call edges.

## Command and client compatibility

[Counts, profiles, upgrades and SDK results](evidence/interfaces.json) · [How to repeat](../../CONTRIBUTING.md#check-a-local-release-candidate)

The inventory stayed at **63 commands and two aliases** (`update` and `explore`), plus 22 nested commands. Main help stayed at 57 lines. Eleven ordinary outputs agreed with v1.1.85 and five invalid invocations returned exit status 2. Optional switches add JVM analysis, relationship sites and online topic reviews. Existing arguments remain available.

| MCP profile | Tools | Serialized bytes | Change from v1.1.85 |
|---|---:|---:|---:|
| Explore | 1 | 939 | +110 |
| Review | 8 | 3,382 | 0 |
| Compact | 12 | 5,965 | 0 |
| Full | 45 | 22,613 | +110 |

The table counts the serialized JSON response without its terminating newline. The Compact response over standard I/O therefore took 5,966 bytes, leaving 34 bytes below the 6,000-byte release limit.

These are overlapping menus. There are **45 distinct tools**. Only the two menus containing Explore gained the optional `sites` argument. Review and Compact had identical schemas. The request and result of a narrow [site lookup](../../architecture/AGENT_CONTEXT.md#check-exact-relationship-lines) remain subject to the reader's grant.

- Python MCP SDK 1.30.0 validated the four menus, rejected invalid input, recovered and found `orders/tests/test_cancel.py:4` without showing the excluded repository. The installed core and local embedding builds each agreed with the CLI on 45/45 operations, omitting only the analysis timestamp. The core build reported vectors unavailable on `discover`.
- Node SDK 1.26.0 offered protocol `2025-11-25` and negotiated `2025-06-18`. It compared every visible operation in each menu, rejected extra arguments and unknown tools and answered a ping afterward. At most six calls were pending.
- The Codex app server and Claude Code returned the expected caller with each menu. Claude used a deterministic loopback responder. Cursor's CLI confirmed the list only. Removal and reload preserved the index. [Choosing the right edit](agent-results.md) is a separate measure.
- Older packages read ordinary saved indexes in both directions. A selective refresh across the v1.1.84 extractor change was refused until a full refresh, preserving the saved data. Across v1.1.85 it was accepted. Three project skills upgraded once. A second run changed none. Rolling back the package left project skills in place. The [upgrade guide](../../GUIDE.md#upgrade-contextvoyage) and the Kotlin rollback above cover different cases.

## Central index and private work

[Audit and run details](evidence/teams.json) · [Run the rehearsal](../../CONTRIBUTING.md#check-online-topic-comparisons) · [Developer setup](../../architecture/ENTERPRISE.md#compare-live-topics-with-private-changes)

Use `review --live-topics CONFIG` when a central release has subscribers that the developer has not checked out. The CLI fetches the visible topic inventory twice over HTTPS. It replaces changed paths in memory, checks both snapshots and keeps the private files and edits on the developer machine. The regular local summary remains separate. The saved index did not change. No credential has to enter an MCP argument or the browser.

**Example.** On the Commerce fixture, a developer with Orders alone could see two previous subscribers with a three-repository grant, one with a two-repository grant and none with Orders-only access. Renaming the publisher left the old subscribers visible but unlinked. A second developer who committed changes in both Orders and Shipping could compare both against their published ancestors. In the staged variant, the working copy differed from the staged one. Both comparisons matched independent full rebuilds of the corresponding permitted selections. A valid local commit that was never published could not serve as the shared base.

Each run used eleven CLI processes, two query hosts with separate replicas, signed publications and eight concurrent HTTPS clients. The cases included retained, narrowed and single-repository access, deletion, rename, changed and untracked subscribers, staged files, a private commit and the two independent branch cases. All 44 developer comparisons agreed with fresh rebuilds. The load exercise also changed a subscriber's line, rolled generations forward, interrupted a sync, revoked access, rotated a key and restored from backup.

| Registry | HTTPS reads | HTTP 200 / 403 | Read p95 | CLI p95 | Slower sync | Restore |
|---|---:|---:|---:|---:|---:|---:|
| SQLite | 256 | 160 / 96 | 48.6 ms | 1.41 s | 95 ms | 0.43 s |
| PostgreSQL | 256 | 160 / 96 | 48.6 ms | 1.37 s | 133 ms | 0.64 s |
| SQLite | 1,024 | 640 / 384 | 52.9 ms | 1.32 s | 95 ms | 0.46 s |
| PostgreSQL | 1,024 | 640 / 384 | 52.8 ms | 1.40 s | 157 ms | 3.71 s |

Half the reads ran while an update was pending. There were no unexpected status codes, timeouts or mixed responses. All four runs met the [local budgets](plan.md#local-team-rehearsal-targets). The 2,560 load reads plus 168 additional checks made **2,728 decisions**. Audit records matched 2,724. In four deliberately induced audit outages the service withheld the response. Each quiesced restore preserved acknowledged data and passed an allowed and a denied request. These restore times cover a tiny test registry.

**Multiple changes.** The [offline replay](replay_topics.py) checks the join independently of Git, parsing and the network. Each selected file has seven possible states before and after the edit. Two topics share the same last component but belong to different clusters. The cases include a subscriber and publisher on one line, two subscriptions on one line, no remaining site, a duplicate publisher and an unchanged remote subscriber. Across three grants, **3,918 comparisons** agreed with rebuilding both visible graphs by full topic name. The join withheld **930 ambiguous** cases and **three empty** selections. Both installed packages and the checkout produced [the same results](evidence/topic-joins.json). Run `python3 reviews/next-release/replay_topics.py` to repeat the comparison.

**Limits tested.** [The boundary replay](replay_limit.py) generated 1,997 extra subscribers across Go, Java, JavaScript, Kotlin, Python and TypeScript. A 2,000-site projection used 463,273 bytes and represented 1,999 subscribers and a publisher. The narrow and Orders-only grants exposed 1,000 and zero subscribers. At 2,001 sites the broad reader received `local_only` without a partial list. The narrow reader still compared 1,000. The saved local database stayed unchanged in all five cases. The byte limit of 1 MiB is independent of the site limit.

**Failures and retests.** The first smoke run used 32 reads and failed the minimum sample requirement. The 256-read development runs and four earlier installed trials passed. The first Compose pilot on that wheel then returned `snapshot_changed` on unchanged content during scheduled synchronization. The fix accepts only equally advancing sync and expiry times when both snapshots are fresh and every other field still matches. It preserves the earlier expiry. The corrected build and final candidate both passed the [Compose pilot](../../CONTRIBUTING.md#check-a-disposable-review-gateway). The SDK saw 45 tools and two or zero dependencies by grant. I tested online and offline comparison separately, verified 17 review audit events per pilot and disabled both options again.

**Deployment boundary.** These are static matches for exact indexed topics. At most 100 changed Python files participate in a local proposal. The host must approve access to the entire visible topic inventory. Previously delivered metadata can be retained. Leave the opt-in switch off for other languages, dynamic dispatch or an unapproved data policy. The dashboard keeps the [separate offline comparison](../../architecture/ENTERPRISE.md#use-the-private-dashboard). A local-only answer must never be interpreted as a clean release.

## First use

[Browser and installation results](evidence/verification.json) · [Walkthrough](../../GUIDE.md#review-two-repositories) · [Onboarding check](../../benchmarks/benchmark_onboarding.py)

The rendered example went through the real clipboard. A fixed argument list ran the matching commands in a disposable, offline environment with no project agent files. Installation of the local wheel took 117 ms. Creating the sample, choosing two repositories, checking the caller and looking up a subscriber brought the total to **1.53 seconds**. This is a single scripted run. It excludes download, reading, typing, choosing a client and diagnosing mistakes.

The doctor check found `orders/tests/test_cancel.py:4`. The first subscriber was `shipping/listener.py:1`. Warehouse was absent until the selection expanded, then `warehouse/release.py:1` appeared. Removing the publisher produced **two previous and zero current consumers**. A failed parse reported the current number as unknown. Only cited files were checked for changes. A newly created caller elsewhere still needs a refresh. The [five-person session](roadmap.md#1-prove-the-first-session-with-real-users) remains open.

## Browser and editor checks

[Local measurements](evidence/verification.json) · [Repeat the browser checks](../../CONTRIBUTING.md#publish-documentation) · [Private dashboard and portal](../../CONTRIBUTING.md#dashboard-and-release-checks)

Chrome and WebKit on macOS and Firefox in a network-isolated Linux container each passed the 51-page site with 15 diagrams. The build checked 880 search entries and 45 tools. The tests covered shortcuts, copied commands, playground citations, the public Commerce dashboards and portal, keyboard navigation, mobile layouts and the absence of server calls in the sample. Firefox on macOS could not start its test profile. The Linux pass covers a different platform. Two earlier Chrome attempts timed out on the small local preview server. Increasing its pending connection queue to 128 let the same browser assertions pass. That change was confined to the test server.

The private browser suite checked setup, organization selection, the directory, connections, branch and file reviews and a published replica. All three replica citations opened in both syntax-only and compiler-enabled runs. I reviewed the refreshed Commerce previews and compared the status and filters at widths from 320 to 1,350 pixels. The affected phone controls now wrap. The tracked desktop Commerce screens have no Kotlin files or changed phone controls. I left the existing captures in place to avoid changing only timestamps.

- **Published evidence.** Three independent browser sessions transferred authorized files to a private dashboard on loopback. The portal offered two, one and zero previous callers while the private rename had zero. The [offline replay](../../benchmarks/benchmark_published_review.py) also exercised nine CLI cases, including a moved private head, an explicit base, a failed parse and staged deletion. The package rejected an old scope pin and refused a new export after revocation. The original database stayed unchanged.
- **Automated accessibility.** axe-core 4.10.3 found zero violations across 102 page and width combinations, 11 private dashboard observations and six portal observations. One private file and width pair occurred twice. The checker left 33 contrast results covering 633 nodes and two video results for review. These are unresolved by the automated rules. They do not represent 635 confirmed defects.
- **Visual checks.** The [diagram check](../../site/check-diagram-contrast.cjs) examined fifteen diagrams and a heading at 360 and 1,366 pixels. It compared foregrounds with the background sampled with text hidden, over 530 labels and 188,709 sampled pixels. The minimum ratio was 4.506 to 1. The [Commerce map check](../../site/check-map-contrast.cjs) separately required at least 4.5 for node text and 3 for lines and arrowheads. FFprobe found one silent 48-second video stream. A text walkthrough accompanies it. I measured [four private text cases](evidence/private-contrast.json) in an instrumented copy. The changed-path input at 390 pixels and the published review text at 390 and 1,350 pixels all measured 15.614 to 1. The portal citation measured 14.558 to 1. These checks used the browser's computed solid foreground and background colors.
- **Assistive technology.** A virtual screen reader exercised five cases at 360 pixels. It reached the expected first citation for a caller, a removed publisher, a failed parse and two subscriber scopes. Real screen-reader testing and a human assessment of the walkthrough remain open.
- **Editor.** Eight extension unit tests passed. In a disposable, trusted multi-root workspace, VS Code 1.151.1 loaded development extension 0.2.0, opened `shipping/listener.py:1` and checked scoped results, unsaved files, staged changes and a missing executable. An earlier attempt in restricted mode did not activate the extension. Only the generated test workspace used the trusted profile. No editor marketplace release is included.

**Reading this report.** The [offline reader](review.html) has a separate [browser test](check-reader.cjs). In Chrome and WebKit it checked seven widths from 320 to 1,366 px, all 11 grades, four score presets, 11 private cases, 41 agent comparisons, 72 storage comparisons, six gateway traces, keyboard controls and the absence of external requests. WebKit initially displayed short menu controls. Styling the selectors directly and keeping the indicator separate restored the touch areas. Both engines passed the checks. Eight additional automated accessibility scans of the reader at phone and desktop sizes found no violations. These are separate from the product scans.

## Release verification

[Run records](evidence/verification.json) · [Source and package fingerprints](evidence/inputs.json) · [Release instructions](../../CONTRIBUTING.md#check-a-release)

| Environment | Python | Passed | Skipped | Errors or failures |
|---|---:|---:|---:|---:|
| macOS arm64, expanded | 3.13.7 | 1,401 | 0 | 0 |
| Linux arm64, expanded source distribution | 3.13.18 | 1,387 | 14 | 0 |
| macOS arm64, core checkout | 3.9.6 | 927 | 474 | 0 |
| macOS arm64, core source distribution | 3.13.7 | 928 | 473 | 0 |
| Separate PostgreSQL 16 hub run | 3.13.7 | 47 | 0 | 0 |
| Helm rendering | 3.13.7 | 3 | 0 | 0 |

The suites overlap. The macOS run included local embeddings, DuckDB, the language tools, Docker and Helm. Measured statement coverage was 90% (31,027 statements, 3,131 missed). Linux lacked nested Docker, Helm, DuckDB, NumPy and local model dependencies. The two core environments omit optional integrations. Linux installed the wheel independently and verified a Kotlin alias against the CLI with the JDK 17 and Kotlin 2.2.21 before testing the extracted source.

A preliminary Linux fixture lacked Git's upload helper. The isolated container was corrected and the suite rerun. The first separate PostgreSQL run skipped a TypeScript case. Installing the pinned compiler in the staged source directory let all 47 run. Helm strict lint passed with an icon recommendation. The [separate Kubernetes rehearsal](#kubernetes-rehearsal) used one disposable node. The automation suite ran nine tests. The repository's Ruff checks and the selected 15-file mypy job passed. Mypy still reports unchecked bodies in untyped functions. These checks do not establish whole-project type coverage.

On the [portable release benchmark](../../benchmarks/benchmark_release.py), all six measurements met the target on this host. The 100,000-file inventory returned the first file result in 55.94 ms and the first read after a write in 71.86 ms. Peak process memory was 55.1 MiB. Impact p95 was 6.66 ms. The 5,000-service traversal median was 44.69 ms. The Compact response size is reported [above](#command-and-client-compatibility). These query times exclude the initial build and differ from the [refresh comparison](#100000-file-refresh) below.

The local archives had 187 wheel entries and 760 source entries including directories. Package module bytes and shipped source files were checked against the candidate. Installation, import and command checks used isolated environments. GitHub Actions, Pages and PyPI run on the actual main commit after these local checks. Follow the [release workflow](../../CONTRIBUTING.md#publish-to-pypi) to confirm those outcomes separately.

## Performance and storage

[Refresh and publication trials](evidence/storage.json) · [Compare a query](review.html#replicas) · [Run both benchmarks](../../architecture/READINESS.md#compare-refresh-and-storage) · [Operator guide](../../architecture/OPERATIONS.md#compact-a-read-only-replica)

**Choose by reader lifetime.** A developer keeps a writable index on the laptop. A team publishing read-only Git replicas can now choose `--compact-words`. The publisher assigns ordered numbers to file paths and graph nodes once per generation, verifies that both layouts decode to the same rows and installs a view that older readers can use. The compact copy needs extra work during publication. Allocate space for the source, temporary files and both generations. Republish without the flag and reconnect readers to roll back.

### How the comparison works

- The [publication trial](../../benchmarks/benchmark_compact_replica.py) splits the input over ten Git repositories. The graph case uses Python definitions and calls. The second keeps source and region chunks for the same files. The contracts case adds routes, event links, HTTP calls and SQL. Both publications come from one shard. Each undergoes `VACUUM` before measuring the entire SQLite file. Regular publication goes first. Treat publication timing as indicative.
- For each pair, compare all visible word rows, ten ranked queries and the applicable tool results under four grants. The first allows everything, the second two repositories, the third one nested folder and the fourth a missing folder. The fourth must return nothing. Repeat the rankings in a separate v1.1.85 process. That compatibility check covers ordinary format 35 without compiled Kotlin.
- Alternate layout order using a fixed shuffle. Discard five warmups. On each open reader time 150 common, 150 mixed and 1,000 rare searches. For the rare query only, time 30 more searches that include opening, checking the index, applying any folder grant and closing the reader. The OS file cache stays warm. Compute the nearest-rank p95 within each sample. The latter test does not include starting the CLI.
- In the [separate ranking check](replay_ranking.py), a Python implementation computed the top six from distinct terms per visible node. It covered duplicate terms, shared nodes, overlapping folder permissions, Unicode paths and differently ordered labels. Both layouts agreed on [1,440 reads each](evidence/ranking.json) across two generations, 30 grants and 24 queries. The [publication tests](../../tests/test_compact_replica.py) also check atomic failure, rollback with a reader still open, changed shards, hidden compiler destinations, routes and permission changes.

**Development results.** A 200-file smoke test and a 3,000-file test with 35 common and mixed queries checked warm reads. Adding a new-reader test on 3,000 contract files exposed a 46.0% p95 penalty with two repositories and 47.5% with a nested folder. Checking extra route and compiler permissions only when a query reaches those postings reduced the corresponding penalties to 9.8% and 12.2% on a later short run. The setup cost still matters. These runs guided the implementation and stay separate from the final comparison.

### Final publication results

**All six compact replicas saved at least 20% of the entire database.** The same three workloads passed at both sizes. Every visible row, ranking and tool comparison agreed. Both layouts gave the same rankings to v1.1.85 readers. The last column shows the largest p95 increase among nine open-reader comparisons per row. All 54 met the 10% limit.

| Workload and files | Bytes, regular → compact | Saved | Publication, regular → compact | Worst warm p95 change |
|---|---:|---:|---:|---:|
| Graph · 3,000 | 27,811,840 → 18,161,664 | 34.70% | 1.456 → 2.027 s | +2.27% |
| Source and regions · 3,000 | 33,779,712 → 24,133,632 | 28.56% | 1.758 → 2.312 s | +3.04% |
| Contracts · 3,000 | 18,628,608 → 10,924,032 | 41.36% | 1.188 → 1.672 s | +1.73% |
| Graph · 10,000 | 93,036,544 → 60,350,464 | 35.13% | 4.920 → 7.097 s | +3.50% |
| Source and regions · 10,000 | 113,053,696 → 80,371,712 | 28.91% | 5.950 → 8.084 s | +4.00% |
| Contracts · 10,000 | 61,657,088 → 35,590,144 | 42.28% | 6.437 → 8.345 s | +1.22% |

Publication includes vacuuming both layouts. The fastest publication in every pair used the regular layout. The measured savings apply to these synthetic Git replicas. They say little about binary assets, larger chunks or a writable developer index.

**New readers.** Opening, authorizing, searching once and closing met the same limit in 14 of 18 comparisons. The table shows the percentage increase in p95 with compact storage. Four exceeded 10%. All four occurred at 3,000 files.

| Workload and files | Unrestricted | Two repositories | Nested folder |
|---|---:|---:|---:|
| Graph · 3,000 | +3.19% | +7.54% | **+10.22%** |
| Source and regions · 3,000 | +5.02% | **+10.47%** | +0.96% |
| Contracts · 3,000 | +3.47% | **+16.60%** | **+10.80%** |
| Graph · 10,000 | +7.43% | +6.21% | +4.03% |
| Source and regions · 10,000 | +6.19% | +3.49% | +3.37% |
| Contracts · 10,000 | +6.35% | +5.68% | +2.04% |

The largest penalty was on the two-repository contract search, from 2.717 to 3.168 ms (+16.60%). The 30 samples per new-reader case give limited information about tails. Prefer compact storage for persistent readers after reproducing the results with the actual grants. For a new reader on every request, include startup in the budget and retain the regular replica where that budget fails.

### 100,000-file refresh

The [paired refresh](../../benchmarks/benchmark_refresh.py) uses 25 folders with 100,000 short Python files. Each edit changes a literal while preserving the call graph. The order of the two versions alternates across steps. The harness opens each existing database in a new process and times indexing, including file reads. It checks a caller and its exact file digest after each step. At the end it compares ordered rows, including duplicates, to a new full build. The candidate reports internal stage timing. A sampler checks the SQLite sidecar sizes every 10 ms on both versions.

**Both five-pair single-edit medians cleared the original 50% goal.** All 30 edit pairs took less elapsed time than v1.1.84. Each cell gives medians in seconds. These numbers include improvements [already in v1.1.85](../end-to-end/implementation/results.md#final-paired-validation).

| Saved material | Edits | Elapsed, 1.1.84 → 1.1.86 (s) | Reduction | CPU, 1.1.84 → 1.1.86 (s) | Reduction |
|---|---:|---:|---:|---:|---:|
| Graph | 1 | 14.632 → 2.961 | 79.76% | 14.553 → 2.595 | 82.17% |
| Graph | 10 | 15.681 → 2.676 | 82.93% | 14.591 → 2.616 | 82.07% |
| Graph | 100 | 14.768 → 11.058 | 25.12% | 14.616 → 3.135 | 78.55% |
| With source | 1 | 14.488 → 2.580 | 82.20% | 14.526 → 2.583 | 82.22% |
| With source | 10 | 14.479 → 2.753 | 80.99% | 14.500 → 2.613 | 81.98% |
| With source | 100 | 14.689 → 3.623 | 75.33% | 14.635 → 2.934 | 79.95% |

**The median hides slow reads.** On the graph the five single edits took 14.404, 2.568, 2.961, 2.574 and 14.528 s. File reads alone accounted for 13.448 and 13.567 s on the two slow edits. With source, all five were between 2.566 and 2.920 s. The single no-change refresh took 14.04 s for the graph and 14.99 s with source. Stage timers include waiting. They cannot identify its cause. Plan for variation in filesystem access. A local change to imports, callers, paths or parse status can trigger more work.

Both modes matched the rebuild on 100,000 file records, 800,000 bindings, 500,000 edges, 400,000 excerpts, 200,000 flows, 200,000 regions, 2,399,600 word rows and the empty concepts table. The second also matched 100,000 searchable chunks. The final writable graph shrank from 890,363,904 to 872,849,408 bytes and the source index from 997,462,016 to 990,412,800 bytes. Sampled peak SQLite sidecars rose from 14,480,872 to 15,030,792 bytes and from 17,058,944 to 23,525,464 bytes, respectively. These samples can miss short peaks and exclude other temporary files. The [compact layout](#final-publication-results) applies only to separately published replicas.

### Direct comparison with v1.1.85

[All paired steps](evidence/previous.json) · [Additional checks](plan.md#how-much-changed-since-v1185)

Most of the difference from v1.1.84 was already in the previous release. I verified the package files, CLI launcher and project metadata in both archived controls against the corresponding commits, then repeated the entire 100,000-file series with v1.1.85 as the earlier version. The v1.1.86 refresh now [reads files to completion](../../contextvoyage/refresh.py) without a second buffering layer. It still checks contents by default.

| Saved material | Edits | Elapsed, 1.1.85 → 1.1.86 (s) | Reduction | CPU, 1.1.85 → 1.1.86 (s) | Reduction |
|---|---:|---:|---:|---:|---:|
| Graph | 1 | 2.678 → 2.560 | 4.42% | 2.684 → 2.566 | 4.41% |
| Graph | 10 | 2.693 → 2.584 | 4.04% | 2.693 → 2.587 | 3.94% |
| Graph | 100 | 2.827 → 2.730 | 3.44% | 2.811 → 2.713 | 3.51% |
| With source | 1 | 2.678 → 2.562 | 4.33% | 2.684 → 2.567 | 4.35% |
| With source | 10 | 2.703 → 2.595 | 4.02% | 2.706 → 2.598 | 3.98% |
| With source | 100 | 2.989 → 2.863 | 4.22% | 2.956 → 2.842 | 3.88% |

All 30 edit pairs improved in this run. Both final databases agreed with their rebuilds on the same relations as above. Both versions ended with identical database sizes for each mode. Use these smaller gains when deciding whether to upgrade a developer's existing local configuration.

**What a developer sees.** On [four managed Git checkouts](../../benchmarks/benchmark_managed_refresh.py) with 2,000 files, each measurement included a separate CLI process. The selective case changed two checkouts and refreshed only one. The subsequent full refresh caught up with the other. The harness checked every saved digest, timestamp scope and the caller `app0/unit0.py:5`. A clean rebuild also agreed on source and Git history for all 2,000 files.

| CLI operation | v1.1.85 median | v1.1.86 median | Faster pairs |
|---|---:|---:|---:|
| No change | 335.57 ms | 330.75 ms | 5/5 |
| One edit | 386.73 ms | 383.95 ms | 5/5 |
| Refresh one selected checkout | 313.79 ms | 311.65 ms | 3/5 |
| Catch up with other edits | 387.12 ms | 383.55 ms | 5/5 |

The median differences in this smaller example were under 5 ms. Allow for machine and cache variation. The evidence gives little reason to upgrade a small workspace for refresh speed alone.

**First build.** The initial graph build took 69.51 s on v1.1.85 and 75.26 s on v1.1.86. Including source gave 70.03 s and 81.34 s. The earlier version always ran first in that part of the test and only the candidate included stage timing.

In the [blank-database follow-up](evidence/first-builds.json), I alternated which version ran first. Every build started with a new database, without a sidecar sampler or stage timing. The filesystem cache remained in use. All 12 pairs agreed on 500,000 edges, a known caller and its digest. Only the final rebuild comparison above covers every stored fact.

| Workload | Median elapsed, 1.1.85 → 1.1.86 | Median CPU, 1.1.85 → 1.1.86 | Faster on 1.1.86 |
|---|---:|---:|---:|
| Graph | 72.43 → 69.92 s | 64.88 → 64.09 s | 3/6 |
| With source | 78.19 → 77.48 s | 70.51 → 70.14 s | 3/6 |

**The first version to run was faster in every pair.** Both versions ran first three times per workload. This observation explains why one fixed-order pair is a poor guide to a fresh build. These trials do not establish a reliable startup advantage for either version.

## Kubernetes rehearsal

[Recorded checks](evidence/kubernetes.json) · [Helm setup](../../architecture/DEPLOYMENTS.md#kubernetes-with-helm) · [Pilot clients](../../CONTRIBUTING.md#check-a-disposable-review-gateway) · [Rollback](../../architecture/DEPLOYMENTS.md#optional-live-topic-comparisons)

A disposable kind 0.33.0 cluster ran Kubernetes 1.37.0 on one ARM64 node. I used Helm 4.2.3, kubectl 1.36.1 and application images built from both checkouts. The first image import referenced a missing platform digest. I removed the cluster and temporary tags and repeated with a single-platform archive. The successful run used fresh synthetic keys and certificates, a private kubeconfig, an isolated Docker network and a loopback API. The application connected to PostgreSQL 16.16 as a dedicated non-superuser. An active session from the sync container verified TLS and `sslmode=verify-full`.

The chart ran one query replica with a 1 GiB persistent volume and one ingest replica. The directory was initialized once. I published signed Commerce data, registered the plan and required the existing directory on subsequent revisions. At each of **nine checks** including the separate pod replacement, the Python SDK saw 45 tools, two dependencies for the broad grant and zero for Orders only. The directory checks verified administrator access, the narrow inventory and anonymous denial.

| Helm revision | Package | Feature state | Ready and checked |
|---|---|---|---:|
| 1 | 1.1.85 | Initialize directory | 8.94 s |
| 2 | 1.1.85 | Portal, downloads off | 34.94 s |
| 3 | 1.1.86 | Portal, both options off | 34.97 s |
| 4 | 1.1.86 | Live topics only | 34.96 s |
| 5 | 1.1.86 | Roll back to revision 3 | 34.81 s |
| 6 | 1.1.85 | Roll back to revision 2 | 34.82 s |
| 7 | 1.1.86 | Offline evidence only | 34.91 s |
| 8 | 1.1.86 | Both options off | 34.93 s |

The clock includes Helm, rollout checks and version verification. It excludes application requests. All steps reused the same volume claim. Between revisions 4 and 5 I exercised three failure and recovery cases.

1. **Access changed after a delay.** A token for Orders succeeded once before I replaced the issuer Secret. Polling about every two seconds with that same token gave 35 more successful reads before the first 403 after 70.96 seconds. A second request was denied too. An unrelated grant still worked. The key check ran every three seconds. Volume propagation and refresh both matter. Measure this interval with the deployed identity path before relying on it.
2. **Database unavailable.** Disconnecting the database Service from its test pod made ingest unready after 29.11 seconds and query unready after 89.27 seconds. The maximum graph age was 50 seconds and sync ran every five seconds. Readiness also depends on probe cadence and failures. The 50 seconds cannot be used as a traffic cutoff. Both services were ready again 14.86 seconds after reconnection, with the same pod identities and no container restarts.
3. **Query pod replacement.** A deliberate restart produced a different pod identity, the same claim, a working registry and identical broad and narrow review results. With live topics enabled each proposal changed two or zero linked subscribers to zero. The usual token without the extra scope was denied. After rollback the portal remained readable. The later offline review verified both citations, rejected a mismatched grant and withheld downloads after the final switch.

The [offline checker](check.py) reconciles all **67 review events** from the enabled features, probes and rollback. These comprise seven registry reads, 44 successful and seven denied topic reads, two downloads, six denied downloads and one expected error for a mismatched pin. The private proposal name and bearer token prefix were absent from the audit. I removed this cluster, its test network and its two image tags.

The local relay terminated HTTPS before forwarding on loopback. The test does not cover a public ingress, enforcement of network policy, loss of the database pod or storage, cluster failover or a managed database. A Helm rollback reuses state. It cannot replace a verified backup and restore.

## Sustained load

[Wave data and audit totals](evidence/gateway.json) · [Compare any two-second threshold crossing](review.html#load) · [Repeat the workload](../../architecture/TEAM.md#verify-a-restricted-subscriber-lookup) · [Decision rules](plan.md#sustained-access-checks)

Each wave of the [Unix socket workload](../../benchmarks/benchmark_team.py) has **550 requests, 55 teams, 16 concurrent clients and 16 workers**. This simulates 550 identities. It does not simulate 550 concurrent requests. A barrier releases the first 16 clients together. Folder grants, source access and the 55 denied identities rotate between waves. Each team has the same subscriber literal but a different destination and ten extra files. A writer updates the database during reads. The harness checks each granted path, ownership and source as applicable, each denial and the final audit totals by identity and outcome.

The clock for a request starts inside the client after the barrier. It includes creating the request, opening the socket, verifying identity, handling the query and checking the result. It excludes waiting for a free client. Each wave's p95 is the 523rd fastest of 550 requests, including denials. The limit applies to **each wave**. The median across waves and the slowest individual request provide context. Wall time for an entire wave is also in the record. A real gateway needs separate measurements for the network, issuer, queues and caller mix.

### Short checks on the installed wheel

Each workload completed three synchronized waves. The logs reconciled 1,650 requests and 165 denials for all 550 identities **per workload**. The mixed workload includes graph, flow, change and incident questions. The subscriber request uses `sites=consumers`. The ordinary Explore workload uses two free-form questions.

| Workload | Wave 1 p95 | Wave 2 p95 | Wave 3 p95 | Slowest request | Slowest wave |
|---|---:|---:|---:|---:|---:|
| Mixed | 359.16 ms | 361.03 ms | 356.85 ms | 501.85 ms | 5.42 s |
| Subscriber | 228.05 ms | 229.46 ms | 238.91 ms | 319.80 ms | 4.16 s |
| Explore | 494.54 ms | 492.74 ms | 495.10 ms | 770.64 ms | 7.71 s |

### What changed in the scoped query

A restricted reader can use a narrower SQLite view for Python calls, declarations and service ownership. The [paired replay](replay_explore.py) kept the same grant and removed only the additional temporary view for the general case. Each pair opened two fresh readers in alternating order, including setup in both timings. It compared the full replies except for the timestamp and inspected paths and citations. Requests covered 55 teams with whole folders, nested folders and missing folders, with and without source, on a 1,540-file graph.

**Both sets of 1,320 pairs agreed.** Each gave 770 matches, 110 ambiguous answers, 330 empty results and 110 incomplete answers. With other work running the general query took up to 1,388.86 ms at p95 and the specialized one up to 675.22 ms. Nested exact sites cost 13.21 ms against 13.04 ms. The quieter repeat gave the following p95 values. These are per-case samples of 110 queries on each reader.

| Question | Whole folder, general → specialized | Nested, general → specialized | Missing, general → specialized |
|---|---:|---:|---:|
| Who consumes this event? | 9.69 → 5.26 ms | 17.72 → 7.67 ms | 5.50 → 3.05 ms |
| Where is it released? | 14.22 → 9.46 ms | 22.59 → 12.18 ms | 11.17 → 8.57 ms |
| Who calls this function? | 9.74 → 5.52 ms | 17.00 → 6.68 ms | 2.38 → 2.38 ms |
| Exact subscriber sites | 3.65 → 3.62 ms | 5.53 → 5.43 ms | 2.77 → 2.71 ms |

### Four attempts with background load

| Input and workload | Complete waves | Waves above budget | Median wave p95 | Worst wave p95 | Slowest request | Elapsed |
|---|---:|---:|---:|---:|---:|---:|
| Earlier source, subscriber | 241 | 1 | 530.49 ms | 2,185.77 ms | 3,567.54 ms | 16,337 s |
| Earlier wheel, subscriber | 241 | 0 | 383.22 ms | 1,069.69 ms | 2,635.46 ms | 16,316 s |
| Before optimization, Explore | 14 | 6 | 1,908.67 ms | 2,180.12 ms | 3,782.98 ms | Interrupted |
| Optimized wheel, Explore | 241 | 1 | 936.55 ms | 3,177.78 ms | 6,741.70 ms | 16,329 s |

The earlier source missed wave 73. The optimized Explore run missed wave 5. A host interruption lasting roughly 32 minutes also affected this group. The earlier Explore run ended in a socket timeout. Its 14 complete waves include 770 expected denials, with no final audit reconciliation. The three complete runs each reconciled 132,550 requests, 13,255 expected denials, four credential renewals and 550 identities. These runs overlapped. Comparing their wall times cannot isolate the optimization's effect. **Only the earlier subscriber wheel met every threshold under background load.**

### Dedicated runs

I installed the final wheel in an isolated environment, started the two gateway processes 30.01 seconds apart and kept inference, browsers, builds and large test suites off the host. The two workloads used separate synthetic indexes and overlapped for four hours. Together they completed **265,100 requests**. The [wave records](evidence/gateway.json) and [interactive chart](review.html#load) keep the two series separate.

| Workload | Waves | Median wave p95 | Worst wave p95 | Slowest request | Slowest wave | Elapsed |
|---|---:|---:|---:|---:|---:|---:|
| Subscriber | 241 | 233.96 ms | 276.09 ms | 577.62 ms | 4.585 s | 14,409 s |
| Explore | 241 | 510.65 ms | 585.80 ms | 853.52 ms | 8.531 s | 14,413 s |

**Both passed every local target.** Each workload completed four credential renewals and reconciled 132,550 requests by identity and outcome across 550 subjects. Each included 13,255 expected denials. No timeout, unexpected disclosure or unexplained access decision occurred. All 482 wave p95 values stayed below two seconds.

For teams, this supports a pilot on a host with capacity reserved for queries. The minute between wave starts leaves idle time. Size the real deployment using simultaneous demand, sustained arrival rates, network costs and the number of matching sites. Repeat the exercise under the expected background load. The earlier misses still apply to a shared host.
