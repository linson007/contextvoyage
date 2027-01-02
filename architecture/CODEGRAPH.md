# ContextVoyage and CodeGraph

**1 January 2027 · Coding-agent evaluation**

If you know the exact name, try a [literal search](#direct-names-in-eight-languages) first. On small examples in eight languages it found every direct call at a lower response cost. Import aliases, contracts and similar names are reasons to inspect relationships as well.

Choose by the work the agent must do. For teams that need to trace an event, a schema change or a file handoff across repositories, start a [scoped ContextVoyage pilot](AGENT_CONTEXT.md#roll-out-to-a-team). For a developer working primarily in Swift, C++, PHP or Ruby, [CodeGraph's language coverage](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/README.md#supported-languages) is a reason to try it first. Run your own tasks before standardizing either choice.

On **six new projects with cross-file calls**, ContextVoyage Explore returned every required source line for **10 of 18** questions, CodeGraph for **9 of 18** and the previous ContextVoyage workflow for **5 of 18** after 48 extra reads. Explore supplied more complete caller lists. CodeGraph did better on questions about behavior. A one-question difference on a selected sample leaves the overall ranking uncertain.

An earlier first run on six different projects yielded **11 of 18** for ContextVoyage and **10 of 18** for CodeGraph. The much larger difference on the [58-question replay](#development-and-regression-results) includes questions used to improve ContextVoyage. Use these measurements to decide what to test in your repositories. The metric measures source retrieval. An agent can still write an incorrect patch with every line in hand.

[Try Explore](AGENT_CONTEXT.md) · [Inspect the measurements](../benchmarks/explore_results.json) · [Read the questions and scorer](../benchmarks/benchmark_explore.py) · [Reproduce the study](#reproduce-the-study)

## What changed in ContextVoyage

| Problem seen in the earlier workflow | Change in 1.1.71 | What to verify |
| --- | --- | --- |
| The compiler had an incoming TypeScript call, yet the leaf declaration was hard to reach. | [Declaration lookup](../contextvoyage/context.py) checks qualified destinations of visible compiler and service links. | `How does handleUpload reach checkQuota?` returns `upload.ts:2` and `submit.ts:2` through an aliased re-export. The target is `quota.ts:1`. |
| An agent needed to choose a search strategy and another tool to read source. | [Explore](../contextvoyage/agent_context.py) combines lookup, directed paths, caller sites, visible owners, nearby tests, short excerpts and limitations. | Try the [one-tool profile](AGENT_CONTEXT.md#connect-a-client). The existing focused review and compact profiles are still available. |
| Empty results could conceal an unsupported source file, stale evidence or disabled compiler. | Answers report visible analysis gaps. Managed local reads compare cited files with indexed digests and withhold outdated excerpts. | Delete a file, break its syntax, switch off a checker and query with an old generation. A matching digest only verifies the checked file at read time. |
| Missing language and receiver links interrupted paths. | Optional [Rust syntax](../contextvoyage/rust_links.py), more JavaScript and Kotlin declarations, and selected Python, C# and Go receivers now supply evidence. | Inspect provenance. Distinct receivers and overloads must stay separate. Inferred calls need confirmation. |
| A current snapshot alone could hide the effect of removing a contract. | A [paired example](../benchmarks/benchmark_agent_review.py) connects first answers to the existing two-revision review. | Identify the previous subscribers and owners, then check the still-present references on the new side. |
| An agent could wait a minute for a refresh. | An opt-in [metadata poll](AGENT_CONTEXT.md#refresh-during-an-edit) schedules an early managed refresh. | Measure idle cost and save-to-answer time on the actual storage and language mix. |

## Cross-file challenge

Each of the six libraries below contributes one caller question and one path question that require source from at least two files, plus one question about a branch. All 18 questions and 51 required locations were recorded before either tool ran. The [label manifest](../benchmarks/explore_results.json) has SHA-256 `2b66a1dc26b8745c06f2e74fe6b15fdabdddcd88b1d1d7669edfd5bec7ecd8a2`. The baseline was [main at d97c779](https://github.com/linson007/contextvoyage/tree/d97c779353255fad83e0bcffd2179dedecc3104d). These questions are separate from the original 58. All six ContextVoyage indexes reported zero file errors. That check cannot detect missed relationships.

| Cross-file challenge | Complete questions | Required lines shown | Median returned tokens per question | Extra file reads |
| --- | ---: | ---: | ---: | ---: |
| ContextVoyage 1.1.70 Compact, context lookup plus reads | 5 / 18 | 21 / 51 | 3,780 | 48 |
| ContextVoyage 1.1.70 Compact, planned lookup plus reads | 5 / 18 | 21 / 51 | 3,889.5 | 48 |
| Explore with grammars, optional compilers off | 4 / 18 | 27 / 51 | 926.5 | 0 |
| Explore with applicable compilers | 10 / 18 | 34 / 51 | 1,153 | 0 |
| CodeGraph 1.6.7 default Explore | 9 / 18 | 30 / 51 | 3,699.5 | 0 |

| Source selection | ContextVoyage complete | CodeGraph complete | Evidence to check |
| --- | --- | --- | --- |
| [Werkzeug](https://github.com/pallets/werkzeug/tree/8c997aa1b7b7ebdf837be46896f26e1ac5d57ef9), Python | Caller | Path, behavior | Explore returned five calls to `iri_to_uri`. It missed the route through a locally constructed request object and the second `NotFound` check. |
| [Yup](https://github.com/jquense/yup/tree/ff31eee8a2b10c938bb3a22544d9e33957a8cf01), TypeScript | Caller, path | Caller, path, behavior | Explore showed the edge exclusion and clipped the final sort. |
| [Gorilla Mux](https://github.com/gorilla/mux/tree/db9d1d0073d27a0a2d9a8c1bc52aa0af4374d265), Go | Caller, path, behavior | None | The compiler separated `Route#Path` from the router method and reached `newRouteRegexp`. |
| [Commons CSV](https://github.com/apache/commons-csv/tree/8541db44cf5453f0d990b9dccb52e7a57f738911), Java | Caller, path | Caller | Both tools missed the branch handling trailing data after a quoted field. |
| [Json.NET](https://github.com/JamesNK/Newtonsoft.Json/tree/aa5337a19beb99e513d36c7a8c0b17fff4f4ad26), C# | Caller, path | Path, behavior | Explore followed the naming strategy across files. CodeGraph returned the guard that leaves dictionary keys unchanged. |
| [serde_json](https://github.com/serde-rs/json/tree/718f0a6065a20e3fc9a8a20de02e09c74cd27ac4), Rust | None | Path | Neither showed both calls wrapped in macros. Explore could not narrow the formatter and missed a method on a borrowed receiver. |

**Read the split before the total.** ContextVoyage and CodeGraph respectively completed 5 and 2 caller questions, 4 and 4 paths, and 1 and 3 behavior questions. A path score only checks source lines. Inspect directed links before relying on it. None of the trials measured generated patches or independent task success.

### What changed after the cross-file challenge

The first answers exposed three problems. Configuration setters could displace the code that checked an option. A window could end after one error check and miss the next. The Rust extractor omitted methods in implementations on reference types. [Synthetic checks](../tests/test_agent_explore.py) now cover these ranking and excerpt cases. [Rust tests](../tests/test_rust_links.py) verify that borrowed methods become searchable without assigning calls to the owned type.

Replaying the same questions after those changes recovered all five missed behavior answers. This is **regression evidence**. The labels influenced the work, and the added coverage does not establish performance on unseen tasks.

| Cross-file replay after fixes | Complete questions | Required lines shown | Median returned tokens per question | Extra file reads |
| --- | ---: | ---: | ---: | ---: |
| ContextVoyage 1.1.70 Compact, context lookup plus reads | 5 / 18 | 21 / 51 | 3,770 | 48 |
| ContextVoyage 1.1.70 Compact, planned lookup plus reads | 5 / 18 | 21 / 51 | 3,879.5 | 48 |
| Explore with grammars, optional compilers off | 9 / 18 | 39 / 51 | 926.5 | 0 |
| Explore with applicable compilers | 15 / 18 | 46 / 51 | 1,151.5 | 0 |
| CodeGraph 1.6.7 default Explore | 9 / 18 | 30 / 51 | 3,699.5 | 0 |

Three navigation questions remain incomplete. In Werkzeug, `send_from_directory` delegates to `send_file`, which constructs a request locally before invoking `wrap_file`. Explore did not resolve that receiver. In serde_json, calls wrapped by a macro and multiple formatting implementations complicate caller and path resolution. Inspect those source locations directly. Missing edges cannot establish that a change is safe.

## Earlier first answers on six projects

The questions and required locations were fixed before running either tool on the following six checkouts. Each contributes one caller question, one path and one behavior question. The first run used the implementation available at that point. Several later improvements came from studying these failures. The first run is retained separately in `runs.first_18`.

| First run | Complete questions | Required lines shown | Median returned tokens per question | Extra file reads |
| --- | ---: | ---: | ---: | ---: |
| ContextVoyage 1.1.68 Compact, context lookup plus reads | 6 / 18 | 30 / 60 | 3,850.5 | 48 |
| ContextVoyage 1.1.68 Compact, planned lookup plus reads | 6 / 18 | 30 / 60 | 3,785 | 48 |
| Explore with grammars, optional compilers off | 5 / 18 | 32 / 60 | 1,168 | 0 |
| Explore with applicable compilers | 11 / 18 | 42 / 60 | 1,196.5 | 0 |
| CodeGraph 1.6.7 default Explore | 10 / 18 | 43 / 60 | 3,808 | 0 |

An entry below names the questions for which **every required line** appeared. The questions test code retrieval. An agent might solve the task with less evidence or fail despite having every line. We did not run a coding model or score generated patches.

| Source selection | ContextVoyage with applicable compilers | CodeGraph | What separated them |
| --- | --- | --- | --- |
| [Click](https://github.com/pallets/click/tree/fb0a8e1a6283e5267478120a6cc0a01909fff3b0), Python | Caller, path | Behavior | Explore recovered all three calls to `_build_prompt` and the formatting path. CodeGraph showed the negative-answer branch. |
| [Cobra](https://github.com/spf13/cobra/tree/7e347144575b042e329f09a3d14110197f6d293a), Go | Caller, path | Path | ContextVoyage showed both calls to `findSuggestions` in `args.go`. Both missed the complete prefix-selection branch. |
| [Immer](https://github.com/immerjs/immer/tree/06364d1444eb72619418154391762dc589c65890), TypeScript | Caller, path, behavior | Path, behavior | ContextVoyage showed both `processResult` call sites. One other file, `src/types/types-external.ts`, failed to parse in every ContextVoyage configuration. The three tasks remained in the denominator. |
| [Humanizer](https://github.com/Humanizr/Humanizer/tree/087e1b924ae9e71368d20634a1c05d19d9862414), C# | None | Caller, path | ContextVoyage initially indexed classes without indexing ordinary method declarations. CodeGraph returned the caller and the path through the C# source. |
| [Commons IO](https://github.com/apache/commons-io/tree/3b7d3babba6a946fff1deb9187233f41de822a5f), Java | Caller, path | Caller, path | Both found the path through `doGetPath`. Neither supplied the whole prefix check in `concat`. |
| [itoa](https://github.com/dtolnay/itoa/tree/9339ca99a43c550b5ee36e2afe524d1c90413461), Rust | Path, behavior | Path, behavior | Both missed two `divmod100` call sites in macro definitions. This label includes literal sites even when neither tool expands macros. |

The largest configuration effect came from enabling compilers. On this run they raised complete answers from 5 to 11. A deployment that installs only grammar packages should use the grammar-only numbers. The dependency-free Python installation has different coverage again.

### What the metric counts

- **Versions.** The first 58 questions used [ContextVoyage 1.1.68 at c0c6efc](https://github.com/linson007/contextvoyage/tree/c0c6efc0fa08f84e62b74ef152a2ff8fcdef8d17) as the baseline. The early Explore process identified itself as 1.1.69, a development stamp. Public 1.1.69 contains different changes. The later cross-file challenge used 1.1.70 and the 1.1.71 feature worktree. The comparison executable was [the published CodeGraph 1.6.7 package](https://www.npmjs.com/package/@colbymchenry/codegraph/v/1.6.7). The separate implementation review used [CodeGraph main at f3623e3](https://github.com/colbymchenry/codegraph/tree/f3623e3f74d42693e84e160f1243ee3416dd948f). Main includes newer status and synchronization changes.
- **Same source.** The harness extracts regular files from pinned Git commits into disposable folders. Filters select library roots, exclude most tests, and for ripgrep use only `crates/globset/src`. Inline Rust tests remain. Both tools see the same selected code. There is no application build, dependency restoration, Git history or tuning of CodeGraph options to individual repositories. The source selection affects import resolution.
- **Same prompt.** A new stdio MCP session receives each question. The two Explore tools get only `query`. ContextVoyage uses `--code --region-chunks` and its default 8,192-byte answer cap. Selected projects also use `--typescript`, `--go` or `--java`. CodeGraph uses its own adaptive defaults. These are different answer budgets. A fresh session excludes any benefit from [CodeGraph's repeated-source suppression](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/src/mcp/explore-dedup.ts).
- **Older workflow.** `locate_code` was called with `kind=context` in Compact and Full, and with `kind=planned` in Compact. It returned locations and evidence. To retrieve source the harness made up to four `file_at` calls in candidate and evidence order. Each requested 16 lines beginning two lines before the cited site. Already covered sites were skipped. The policy never looked at the answer key. An experienced agent might choose different follow-ups.
- **Scoring.** A hit requires the selected relative path, correct line number and exact stripped line text. The scorer reads numbered CodeGraph source blocks or ContextVoyage source windows. It records recognized citations separately. All selected lines are required, including intermediate calls and some branch conditions. Identical text from a different line fails. Incorrect extra material carries no penalty. `missing_files` counts files with at least one omitted label per question. It is only a potential follow-up indicator.
- **Cost.** Token counts use `tiktoken` 0.12.0, `o200k_base`, over returned MCP text. For the old workflow the table includes the extra responses. Tool definitions are measured separately by serializing the `tools/list` array as compact JSON. These counts exclude the agent prompt, tool inputs, protocol overhead, completion, retries and later session reuse. They do not measure cost, latency or end-to-end token savings.
- **Sampling.** One implementation team selected the questions, labeled the lines and studied errors. No external adjudication, randomized assignment or representative enterprise sample was used. The first-run results are historical measurements of intermediate builds. Replaying the current checkout tests the updated implementation.

## Development and regression results

Before the cross-file challenge, the study introduced three sets of questions during implementation. Each subsequent build could use what was learned earlier. The 40 development questions include the first two sets. Keep these scores separate from the later replay.

| First use of the questions | Older Compact plus reads | Explore, compilers off | Explore, compilers where applicable | CodeGraph |
| --- | ---: | ---: | ---: | ---: |
| [Flask](https://github.com/pallets/flask/tree/49943b5a94413a530761350f04e896f76e8d620e), [PetClinic](https://github.com/spring-projects/spring-petclinic/tree/3be767b4d6ebde5e331302c546d31a3e6884737c) and [globset](https://github.com/BurntSushi/ripgrep/tree/496a9db8afade4e21334133af92fabff15f7cf4e) | 3 / 9 | 2 / 9 | 3 / 9 | 4 / 9 |
| [HTTPX](https://github.com/encode/httpx/tree/e347fb5e93b91f7cf63a575f595f33db8d90fe20), [chi](https://github.com/go-chi/chi/tree/7a71d40988a63728d8a700c0667325ed29fd3933), [Axios](https://github.com/axios/axios/tree/e9c14fc86c19d0ae803f6b4f0cb318e6c94b1787) and [bstr](https://github.com/BurntSushi/bstr/tree/cb7e1d40741ce6415233d1cd4e211c0cae179165) | 2 / 12 | 4 / 12 | 8 / 12 | 5 / 12 |
| Six later projects above | 6 / 18 | 5 / 18 | 11 / 18 | 10 / 18 |

Early results exposed missing caller sites, methods lost behind file ranking, receiver qualification and excerpts that ended before the relevant branch. After the six-project run, further work added C# method lookup, separated overloaded callers, extended service paths and included nearby conditions for questions naming a method. This makes the current replay useful for catching regressions. It overstates what we know about performance on new questions.

| Replay of all 58 questions | Complete | Source lines | Median tokens including reads | Additional reads |
| --- | ---: | ---: | ---: | ---: |
| Older Full or Compact, context lookup | 20 / 58 | 70 / 159 | 3,813.5 | 144 |
| Older Compact, planned lookup | 21 / 58 | 71 / 159 | 3,664 | 145 |
| Explore without optional compilers | 35 / 58 | 124 / 159 | 1,081 | 0 |
| Explore with applicable compilers | 55 / 58 | 153 / 159 | 1,171.5 | 0 |
| CodeGraph 1.6.7 | 28 / 58 | 106 / 159 | 3,779 | 0 |

The 58 prompts comprise seven synthetic questions, twelve development prompts from [Requests](https://github.com/psf/requests/tree/c184a0aa7339f34552864ca8adcd1b9b5191e9ea), [ky](https://github.com/sindresorhus/ky/tree/1feef4d0774c3704a5bf1e36f3c9f4e10367b72a), [Gin](https://github.com/gin-gonic/gin/tree/151065a00ee345545a7017968d1eedcf3c4cd8dc) and [Express](https://github.com/expressjs/express/tree/2b40687138943154feb41dbf378b3c795db54c72), and the 39 questions in the earlier table. Explore with applicable compilers recovered all required lines for **16 of the last 18** after changes. Across all 58 it reported truncation on 18 answers. Truncation can indicate omitted neighbors as well as source limits.

### How to interpret an answer

- **A correct line can accompany an ambiguous answer.** Two synthetic Python modules define `compute_fee`. Explore returned the right caller, `orders.py:4`, but still flagged the name collision. In [bstr](https://github.com/BurntSushi/bstr/tree/cb7e1d40741ce6415233d1cd4e211c0cae179165), the production and test definitions of `decode_last_lossy` collided. CodeGraph showed all required lines. The name-only Explore response missed one. A separate `src/utf8.rs:829 -> src/utf8.rs:631` follow-up recovered the two call sites. It receives no first-answer credit.
- **A path and a prose answer are different.** A `found` path has directed evidence. A `matched` search result is a candidate. The [Cobra](https://github.com/spf13/cobra/tree/7e347144575b042e329f09a3d14110197f6d293a) prefix question missed the required branch in both tools. In [Humanizer](https://github.com/Humanizr/Humanizer/tree/087e1b924ae9e71368d20634a1c05d19d9862414), separating overloaded callers recovered the `IsUncountable` site and helped surface the branch that returns the original word. In Commons IO, the revised excerpt now includes the entire prefix check. Read the enclosing code before relying on such an answer.
- **A macro body is not an execution trace.** Both tools missed two itoa sites inside macro definitions. The [Rust resolver](../contextvoyage/rust_links.py) handles selected syntax, including some calls in formatting arguments. It does not expand arbitrary macros or resolve traits. The synthetic `println!` case is deliberately simpler.
- **Returning less text can also omit a decisive line.** The per-question bit strings in [the result file](../benchmarks/explore_results.json) use the same order as `CASES`. One means the full source line appeared. For the older tools the strings include the authorized follow-ups. `labels_sha256` records question and line selection. The [integrity test](../tests/test_agent_review.py) checks the labels, bit lengths and sums.

## When a contract disappears

The [Commerce scenario](../benchmarks/benchmark_agent_review.py) removes the publication while keeping the function, renames `orders.amount` to `gross` and moves a batch export from `s3://reports/orders.csv` to `s3://reports/daily.csv`. The downstream files stay unchanged. Two different questions matter.

1. **Which references still exist?** Asking who consumes the old topic, reads the old column and imports the old file found all four required consumer lines in ContextVoyage's first answers, both before and after the edit. CodeGraph Explore returned none of the four required lines in these particular answers. The check used separate copies and a CodeGraph `sync` after the edit. Both tools omitted the three control lines for a similar topic, the same column on a different table and a file in a different bucket. Searching by handler name can still find a function.
2. **Who depended on what changed?** ContextVoyage's [two-snapshot report](../contextvoyage/pr_report.py) compares relationships to the changed producers. Removing a relationship does not erase the downstream reference. The earlier dependency identifies the team that needs to verify the migration.

| Change | Previous consumer evidence | Owners to consult | Consumers still linked to that removed contract on the changed side |
| --- | --- | --- | ---: |
| Publication removed | `shipping/listener.py:1` and `warehouse/release.py:1` | Shipping and Warehouse | 0 |
| Column renamed | `billing/total.sql:1` | Billing | 0 |
| Export moved | `finance/import.xml:9` | Finance | 0 |

Across all changed paths the report counted four previous consumers and one current consumer. Billing still shares the table and its `id` field. The report also proposed `orders/tests/test_cancel.py` and flagged `unknown_start` for a newly introduced destination with no previous starting point. The scenario makes no claim that the service deploys safely or that a test passed. CodeGraph was evaluated on source discovery in this scenario. No equivalent two-revision review was assumed or scored.

## Choosing a system

| Decision | ContextVoyage | CodeGraph |
| --- | --- | --- |
| Agent setup | Guided Codex, Claude Code and Cursor setup, generic stdio MCP, local profiles and a shared relay. | [Installer support](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/README.md#supported-agents) includes more clients, including Gemini, Copilot and OpenCode. |
| Tool discovery | The new Explore profile lists one tool. Full lists 45, Compact 12 and Review 8. Existing profiles remain selectable. | [One listed Explore tool](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/README.md#mcp-tools) with other specialized tools available. |
| Code coverage | Local Python analysis and optional grammars, compiler calls, schema, event, batch and service evidence. Cross-file resolution depends heavily on project layout and helper setup. | A [native parser and resolver](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/README.md#how-it-works) with broad language support and specific [mobile framework bridges](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/README.md#mixed-ios--react-native--expo-bridging). |
| Local edits | Explicit refresh, optional polling and a pre-answer digest check on cited files of managed filesystem workspaces. Pinned generations permit repeatable follow-ups. | [Native filesystem watching](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/src/sync/watcher.ts), background synchronization and project-local lookup. |
| Repeated questions | Excerpts are independently bounded on each call. A client can request `source=none`. | [Session deduplication](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/docs/benchmarks/explore-dedup-ab-cg20.md) is opt-in. See the [repeat trial](#repeating-a-question). |
| Team responsibilities | [Ownership](ENTERPRISE.md), removed contracts, previous consumers, test candidates and policy review are first-class workflows. | The [CLI and viewer](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/README.md#cli-reference) emphasize symbol navigation, project structure, calls and impact. |
| Sharing and data | A gateway can restrict folders and tools per identity. Retained source, index files and publications require protection. | The reviewed documentation centers on local indexed projects and `projectPath`. It did not establish an equivalent to this deployment's per-reader grants. Review the [telemetry controls](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/README.md#telemetry) before an enterprise trial. |
| Operations | A single SQLite writer per index. Optional replicas and [publication workflows](OPERATIONS.md) require administration, backup and restore drills. | Simple project setup. Evaluate native runtime packaging, background state and installer behavior against your workstation policies. |

The measured discovery payloads were 197 tokens for the one-tool ContextVoyage profile and 502 for CodeGraph. The previous Compact and Full registries measured 1,451 and 5,015. A small tool list can simplify configuration. This replay specifies the desired tool, so it cannot measure how often agents independently choose it. CodeGraph's own [agent experiments](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/README.md#benchmark-results) and ContextVoyage's [call-site studies](ACCURACY.md) use other tasks and denominators.

### Repeating a question

The cross-file replay sent each Explore question a second time on the same connection without an edit. Then the harness repeated the experiment with [CodeGraph's optional source suppression](https://github.com/colbymchenry/codegraph/blob/f3623e3f74d42693e84e160f1243ee3416dd948f/src/mcp/explore-dedup.ts#L70-L84). First answers had the same line coverage in both trials. Second replies receive no credit in the earlier tables.

| Mode | Tokens in 18 first replies | Tokens in 18 second replies | Source lines delivered again | All lines in second replies |
| --- | ---: | ---: | ---: | ---: |
| ContextVoyage Explore with compilers | 27,591 | 27,591 | 392 | 392 |
| CodeGraph default | 66,601 | 66,601 | 5,319 | 5,319 |
| CodeGraph with `CODEGRAPH_EXPLORE_DEDUP=1` | 66,601 | 60,536 | 102 | 4,236 |

For each reply the scorer counts distinct nonempty, numbered source lines and compares the file, line number and stripped text within the pair. It then sums the counts. The first two modes resent every measured line. CodeGraph with suppression changed the content substantially. It offered other source, resulting in 9.1% fewer second-reply tokens overall. Only eight of 18 second replies were smaller in bytes. A repeated request is a controlled example. Real agents change questions, compact context and share sessions. Test whether prior text is still available before suppressing excerpts.

## Refresh and shared access

The [watcher test](../benchmarks/benchmark_agent_watch.py) ran on macOS arm64 with a one-second poll. It edited a function, added a caller, removed the original caller, introduced a syntax error and repaired it. For each change it measured from save through the first observed new generation and the answer to `Who calls charge?`. It then compared the status, matches, evidence, proposed tests, excerpts and gaps with a separate full rebuild. All ten comparisons agreed. The invalid edit returned a parse warning and no visible match.

| Synthetic Python files | Save to answer, five operations | Idle CPU time over about 5 s | Idle resident memory, start and end |
| ---: | ---: | ---: | ---: |
| 500 | 0.475–0.781 s | 0.13 s | 39,424 and 39,456 KiB |
| 5,000 | 1.825–1.918 s | 0.66 s | 43,024 and 43,168 KiB |

The measurements cover two short local trials, with no idle generation published during observation. A full metadata scan costs CPU even on a quiet tree. Compiler-heavy projects, large worktrees, bursts and network filesystems need their own measurements. This trial did not time CodeGraph's watcher.

The [Unix gateway trial](TEAM.md#exercise-explore-under-load) used 550 signed identities, 55 teams, one OS account, 16 client threads and a local SQLite WAL writer. It verified 550 requests in 13.89 seconds, with a 611 ms p95. In a separate rotating-grant trial it verified 240 requests including 24 expected denials. The client checked team paths, owners, excerpt access and evidence. The harness reconciled results with its audit file. The test did not exercise 550 simultaneous clients, remote identity infrastructure, high availability or production-sized repositories.

### Gaps to resolve before wider use

The gateway trial used a full index. A [signed hub replica](ENTERPRISE.md#publish-from-each-repository) summarizes internal calls. A [separate publication test](../tests/test_hub.py) checks that Explore warns about this gap both with and without retained source. Validate the exact index topology intended for deployment.

1. **Verify access on actual deployments.** Pilot the [gateway policy](../GATEWAY.md#limit-tools-and-check-service-health) with two real team boundaries and synthetic canaries. Test revocation, nested folders, generated contracts and source permissions. Protect indexes and agent output. Rehearse [upgrade and rollback](READINESS.md#upgrade-and-rollback).
2. **Measure whole tasks.** Freeze unseen tickets before changing ranking. Have independent reviewers label necessary evidence and unacceptable extra references. Use the same agent, prompt budget, permissions, cache policy and acceptance tests. Measure correct patches, missed dependents, unexpected disclosure, elapsed time, repeated text, retries and all tokens. Keep a control arm with the existing agent workflow.
3. **Prioritize language gaps by repository mix.** Measure compiler setup failures, mixed-language service coverage, macro and generated code, ambiguous symbols and behavior questions. Explore still lacks broad native and mobile coverage. Confirm that trusted build evidence is available where syntax alone is weak.
4. **Measure freshness and resilience under contention.** Test the largest team tree, realistic bursts, stale replicas, failover and restore. Evaluate event-driven updates if polling consumes too much CPU. Define latency, freshness and correctness requirements with each team. Stop expansion if a grant leaks data or a critical dependency cannot be verified.

## Museum first answers

**1 January 2027 · Separate synthetic test.** The task was to retrieve source for 24 questions about a small Python and SQL workspace. Examples include an imported alias, a change to a subscriber and a column read. The fixed questions and visible source favor tools that recognize these contracts. The [cross-file challenge](#cross-file-challenge) above remains the comparison on other people's projects.

| First request | Complete positive tasks | Required lines shown | Median answer tokens | Median tool list tokens | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| ContextVoyage development build · Explore | 19 / 19 | 23 / 23 | 834 | 197 | 459 |
| CodeGraph 1.6.7 · Explore | 7 / 19 | 7 / 23 | 270 | 485 | 982 |
| Git 2.50.1 · one literal search | 13 / 19 | 17 / 23 | 56.5 | 0 | 40 |

The scorer received shuffled, anonymous file and line records. Each required line had to match its source after trimming whitespace. Counting numeric citations as well gave the same totals. The table below reports lines shown / required for every task. Five tasks about absence, ambiguity, incomplete access or runtime proof have no required sites. They are ungraded here. All 72 requests returned without transport errors.

| Task | ContextVoyage | CodeGraph | Git |
| --- | ---: | ---: | ---: |
| `feature` | 2 / 2 | 0 / 2 | 2 / 2 |
| `pr` | 1 / 1 | 1 / 1 | 1 / 1 |
| `incident` | 1 / 1 | 1 / 1 | 1 / 1 |
| `rename` | 1 / 1 | 1 / 1 | 1 / 1 |
| `http` | 1 / 1 | 0 / 1 | 1 / 1 |
| `drop` | 1 / 1 | 0 / 1 | 1 / 1 |
| `sql` | 1 / 1 | 0 / 1 | 1 / 1 |
| `absent` | — | — | — |
| `test` | 1 / 1 | 0 / 1 | 0 / 1 |
| `ambiguous` | — | — | — |
| `alias` | 2 / 2 | 0 / 2 | 1 / 2 |
| `shadow` | 1 / 1 | 0 / 1 | 0 / 1 |
| `pricing` | 1 / 1 | 1 / 1 | 0 / 1 |
| `normalize` | 1 / 1 | 1 / 1 | 0 / 1 |
| `stock` | 1 / 1 | 0 / 1 | 0 / 1 |
| `entry` | 1 / 1 | 1 / 1 | 1 / 1 |
| `unused` | — | — | — |
| `subscriber` | 1 / 1 | 0 / 1 | 1 / 1 |
| `publisher` | 1 / 1 | 1 / 1 | 1 / 1 |
| `delivery` | — | — | — |
| `removed` | 2 / 2 | 0 / 2 | 2 / 2 |
| `untracked` | 2 / 2 | 0 / 2 | 2 / 2 |
| `staged` | 1 / 1 | 0 / 1 | 1 / 1 |
| `partial` | — | — | — |

The tools received the same prepared Explore query. Git received a fixed literal term and no second search. Working states were materialized and indexes updated first, including the staged version. This does not test a tool's ability to select Git versions. Extra matches were free. The test measures coverage of required lines, without scoring precision, edits or a user's ability to select the right line. No human made a blind product judgment. The test shares fixtures with the coding-task experiment, so the two results are correlated.

Time includes startup and discovery for each question and excludes indexing. The medians use all 24 requests and the o200k_base tokenizer. ContextVoyage returned more text on this set. A human or agent can refine a cheaper literal search. No overall product ranking follows from one workspace.

Use `benchmarks/agent_tasks.py` for the public task definitions and `benchmarks/benchmark_blind_search.py` for normalization and scoring. The first run used a working copy based on `6e363ea` reporting 1.1.84. The Python tree digest was `4f92b5501141d70a9e322c7ecf44c1e0e9d011d0b49bf7eae7014cd7d88af19f` and the task digest was `06bfffc42918abbef3267d371d0ae20dea1f1c3aa6ebd0e74c8f0c76a912cd42`. Keep later runs separate. The command below writes per-task errors, misses, build costs, timings and sizes.

The optional `--sites` experiment uses the separate manifest in `benchmarks/site_tasks.py`. It asks ten questions in each of six small projects, including an alias, multiple exact subscribers, similar topic names and unrelated SQL. In this experiment Git also returns three surrounding lines on either side of each match. Use the same first-answer rule on 42 positive tasks requiring 54 lines. The other 18 concern runtime evidence, ambiguity or an absent topic. Score those through the separate [coding tasks](../CONTRIBUTING.md#score-coding-tasks-locally). Keep this second result separate from Museum. Shared templates limit the independence of the 60 questions.

## Direct names in eight languages

The [caller grid](../benchmarks) in `benchmark_caller_matrix.py` puts each exact symbol name on the line of its direct call. Each language has 20 variations plus a separate example, and just as many names with no caller. Every question has a declaration and a misleading comment. This design favors literal search. It tests a simpler problem than finding all references through a renamed import or following an event between services.

| First answer | Caller lines shown | Median answer tokens | Median numbered lines | Median tool list tokens |
| --- | ---: | ---: | ---: | ---: |
| Git 2.50.1 · fixed string | 168 / 168 | 56 | 3.5 | 0 |
| CodeGraph 1.6.7 · Explore | 168 / 168 | 1,733 | 182 | 485 |
| ContextVoyage · Explore without compilers | 63 / 168 | 476 | 3 | 197 |
| ContextVoyage · Explore on just the four compiler languages, enabled | 84 / 84 | 541 | 5 | 197 |

Across all eight languages ContextVoyage showed **147 of 168** caller lines in its strongest tested modes. Python, C# and Rust accounted for 63. Enabling Java, Go and the TypeScript checker for both JavaScript and TypeScript added 84. All 21 Kotlin calls remained unverified. Each tool received the same known name. Both Explore tools received `Who calls <name>?` in persistent sessions. Git ran a fresh `git grep -n -F` for each name. The scorer matched file, line and stripped source without tool labels. All 1,176 requests succeeded. A repeat showed the same required lines. Response medians include negative questions. Negative answers and extra matches receive no grade here. The table measures lines available to read. It cannot establish call resolution or edit correctness.

**What if the caller is missing?** In a separate follow-up on the same grid without compilers, a local Full client used literal search and digest-bound source reads whenever Explore returned `call_path_unverified`. The 273 retries took 819 additional calls and showed all 105 missing caller lines. All 168 negative questions also returned matches including comments. The median total response grew from 477.5 to 1,404.5 tokens over all questions. A repeat with explicit generation checks reproduced the same coverage at 1,400 median tokens. Use this [manual check](AGENT_CONTEXT.md#inspect-an-unverified-caller) selectively.

To repeat the first answers and the later follow-up, use the environment from [Reproduce the study](#reproduce-the-study), with the Java, Go and TypeScript prerequisites. The development build reported 1.1.84. Its Python source digest was `349501a4842500a4846ac92583d46112b2010ee25826d1c6bfb6bc4d9559e053`. Both commands check the same generated inputs against a fixed digest and write per-task results.

```sh
python -m benchmarks.benchmark_language_search "$(command -v contextvoyage)" "$cg" > "$work/names.json"
python -m benchmarks.benchmark_caller_recovery "$(command -v contextvoyage)" > "$work/reads.json"
```

### A later Kotlin check

The table above records the earlier first-answer comparison. The subsequent [Kotlin JVM option](COMPILER.md#kotlin-jvm-calls) adds typed direct calls for self-contained source sets. On the same generated grid, the [caller checks](../CONTRIBUTING.md#check-a-local-release-candidate) found 168 of 168 positive sites with the appropriate compilers and zero edges on 168 negative controls. All 336 results after editing agreed with a fresh index. With the five compiler-dependent languages in syntax mode, all 105 of their positives still lacked a verified direct edge.

In a separate local replay, instrumented copies of those programs ran 672 caller functions. Across the original and edited projects, 504 declaration checks observed a call and 504 observed none. The new Explore `sites` answers agreed with those traces on all 1,008 checks. These variations share templates. Silence on one execution cannot rule out a call on another path. This replay does not update the comparison with other tools or measure work on an arbitrary project.

## Reproduce the study

From a full, trusted ContextVoyage checkout on macOS or Linux, use a disposable environment. The recorded run used CPython 3.13.7, Node 26.4, Go 1.27.5 and JDK 21.0.7 on macOS arm64. The optional compiler runs require their toolchains. Install the pinned helper alongside this checkout and the baseline. Only the measurement script needs `tiktoken`. Its vocabulary may download on first use.

```sh
set -eu
work=$(mktemp -d)
python3.13 -m venv "$work/venv"
. "$work/venv/bin/activate"
python -m pip install -e '.[languages,identity]' 'tiktoken==0.12.0'
(cd contextvoyage/compiler && npm ci --ignore-scripts --no-audit --no-fund)
mkdir "$work/base"
# Both pinned snapshots use the original package name.
git archive c0c6efc0fa08f84e62b74ef152a2ff8fcdef8d17 depvoyage | tar -x -C "$work/base"
(cd "$work/base/depvoyage/compiler" && npm ci --ignore-scripts --no-audit --no-fund)
npm install --prefix "$work/cg" --ignore-scripts --no-audit --no-fund @colbymchenry/codegraph@1.6.7
cg="$work/cg/node_modules/.bin/codegraph"
export CODEGRAPH_TELEMETRY=0 DO_NOT_TRACK=1 CODEGRAPH_NO_DAEMON=1
export TIKTOKEN_CACHE_DIR="$work/tokens"
python -m benchmarks.benchmark_explore --codegraph "$cg" --baseline "$work/base" --syntax --tokens --summary
python -m benchmarks.benchmark_agent_review --codegraph "$cg"
python -m benchmarks.benchmark_blind_search --codegraph "$cg" > "$work/museum.json"
python -m benchmarks.benchmark_blind_search --codegraph "$cg" --sites > "$work/sites.json"
```

The first comparison command runs the seven synthetic questions. The next block fetches 17 public projects for the regression set and six more for the separate cross-file challenge. With dependencies and the tokenizer cached, only the fetch step needs network access. The harness reads Git archives and skips links and special files. It runs third-party analysis tools. Use an isolated account with no secrets or private source.

```sh
python - "$work" <<'PY'
from pathlib import Path
import subprocess, sys
from benchmarks.benchmark_explore import PROJECTS, REPOSITORIES
for name, (commit, _) in PROJECTS.items():
    path = Path(sys.argv[1]) / name
    url = "https://github.com/" + REPOSITORIES[name] + ".git"
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "fetch", "--depth=1", url, commit], check=True)
PY
python -m benchmarks.benchmark_explore --codegraph "$cg" --baseline "$work/base" \
  --public-sources "$work" --syntax --tokens --summary > "$work/replay.json"
mkdir "$work/base-70"
git archive d97c779353255fad83e0bcffd2179dedecc3104d depvoyage | tar -x -C "$work/base-70"
(cd "$work/base-70/depvoyage/compiler" && npm ci --ignore-scripts --no-audit --no-fund)
CODEGRAPH_EXPLORE_DEDUP=0 python -m benchmarks.benchmark_explore --codegraph "$cg" --baseline "$work/base-70" \
  --public-sources "$work" --cross-file-only --syntax --tokens --repeat --summary > "$work/cross-file.json"
CODEGRAPH_EXPLORE_DEDUP=1 python -m benchmarks.benchmark_explore --codegraph "$cg" \
  --public-sources "$work" --cross-file-only --tokens --repeat --summary > "$work/dedup.json"
python -m benchmarks.benchmark_agent_watch --files 500
python -m benchmarks.benchmark_agent_watch --files 5000
python -m unittest tests.test_agent_explore tests.test_agent_review tests.test_rust_links
```

Pass `--frozen-only` with `--public-sources` for the earlier 18-question set. Compare `replay.json` to `runs.regression_58` and the `cross_file` group in `cross-file.json` to `runs.regression_cross_18`. The original result is `runs.cross_file_18`. Use [the load commands](TEAM.md#exercise-explore-under-load) for the separate sharing trial. Times, generations, token counts and ranking can vary. The historical first runs document development, so their scores can differ from the current branch. Keep any `--inspect` directory private. It contains returned source text.
