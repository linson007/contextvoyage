# Measurements and limits

[Assessment](README.md) · [All 20 items](roadmap.md) · [Original scorecard](../15-scorecard.md) · [Unavailable field evidence](pilot.md)

**Choose a workflow**

- **Share an index** · [Compare a private branch](#compare-a-private-branch) · [Two developers](#two-developers-sharing-a-release) · [Permissions and recovery](#access-deployment-and-restore)
- **Review code** · [Language accuracy](#language-accuracy) · [CLI and MCP](#clients-and-interfaces) · [Move an installation](#moving-an-installation)
- **Choose an assistant setup** · [Tool menus](#eight-menus-on-museum) · [Model-selected queries](#when-the-model-supplies-the-query) · [Numbered lines](#choosing-from-returned-lines) · [First answers](#first-answers-and-reuse) · [Repeated reads](#reducing-repeat-cost)
- **Plan capacity** · [Refresh time](#final-paired-validation) · [Disk by team size](#storage-by-team-size) · [Storage experiments](#shadow-storage)
- **Check readiness** · [First use and accessibility](#first-use-and-accessibility) · [Editor handoff](#editor-continuity) · [Engineering checks](#engineering-verification)

## What was measured

The comparison starts from [6e363ea](../README.md), the source of v1.1.84. The measurements refer to the local working tree before the v1.1.85 release stamp. That preview still carried version 1.1.84. The archived source is the control. A new file bearing the same version number cannot be substituted for that control. The [first-answer experiment](evidence/blind-final.json) records a digest of the candidate package's Python sources. The implementation and package were prepared on 1 January 2027. The last client diagnostic and report verification continued on 2 January in India.

Only generated repositories and the project's disposable Commerce sample entered the experiments. Test homes, private keys, model files, downloaded evidence, raw tool responses and databases stay outside this report. The included trial records contain expected or selected synthetic sites and measured outcomes. None of the counts below is a count of customers, human developers or production sessions.

For the main runs the host was arm64 macOS with Python 3.13.7 and SQLite FTS5. The extended installation included optional language grammars, the pinned TypeScript helper, JDK 21 and Go 1.27.5. The core wheel, older interpreter and Linux container were separate checks. Measurements are observations on one varying-load host. Only comparisons on the same task and scope can be paired. Elapsed time includes system load and does not establish a service guarantee.

## Release evidence and a private branch

**The original defect.** Five mixed, missing or different release pin comparisons carried a top-level gap while the summary omitted it. The [old journey](../evidence/journey.json) remains intact. In the [installed candidate](evidence/journey.json) all five preserve `baseline_differences` in the summary and snapshot limitations and return `UNKNOWN`. Both matching controls return `REVIEW` without that warning. A [separate regression](../../../tests/test_team_workflow.py) keeps a blocker ahead of the gap. A complete traversal still describes visible graph links only.

**An uncited new file.** A new subscriber is invisible until refresh. The response flags `uncited_files_unchecked`. Changing a cited file adds `working_tree_changed` and marks the cited working files as `changed_or_unavailable`. After refresh the new subscriber appears. Inventory is unknown without a configured expectation. The saved selection and the authorized gateway view are different scopes.

### Compare a private branch

The [installed CLI exercise](evidence/published.json) first published three signed revisions. The only local checkout held Orders. The test applied the same private topic rename and verified every authorized prior site against a separate copy of the committed file. Each observation used a real project file and a fresh CLI process. The portal requests in this exercise used the in-process application. No proposed identifier, local replacement path or private file was required by the registry. In the [offline reader](../review.html#s22-compare-a-private-branch) use **Next** to compare 13 recorded outcomes. The last four use two workspaces with their own local subscribers.

| What the caller can see | Before, in that download | Current, in private Orders | Interpretation |
|---|---|---|---|
| Orders, Shipping, Warehouse | Shipping and Warehouse | 0 | Two services to contact |
| Orders and Shipping | Shipping | 0 | One visible contact |
| Orders | None visible | 0 | Wider coverage remains unknown |

<picture>
  <source media="(max-width: 560px)" srcset="evidence/published-mobile.png">
  <img src="evidence/published-desktop.png" alt="Private dashboard with Shipping and Warehouse shown under published callers. No current consumers appear under the local proposal. The Orders Git base matches the registered file.">
</picture>

The separate [desktop](evidence/published-desktop.png) and [phone-width](evidence/published-mobile.png) captures use a synthetic dashboard fixture. The revisions, issuer and expiration shown there are examples. The browser handoff below separately used the portal-generated file.

The displayed numbers belong to different snapshots. Adding or subtracting them would be misleading. The [offline download procedure](../../../architecture/ENTERPRISE.md#compare-a-private-proposal-with-published-callers) checks an independent portal checksum and the Git base. Its lifetime is at most 15 minutes and can be shorter to honor the sync deadline. The checksum protects file integrity only. Receiving it through the authenticated portal still matters.

- An additional untracked file produced `published_scope_differs`. A parse failure made the current count unavailable. Both summaries were `UNKNOWN`.
- A new local commit with identical file contents produced `different_base`. Selecting the actual release commit with `--base` restored the match. The saved private index did not change.
- Revocation denied a new download. Earlier files remained usable offline until expiry. An offline deletion and a staged deletion with a restored working file both retained the previous consumer and zero current links. The command-line exercise observed three original publications and nine audited portal requests.
- A separate [Chrome handoff](../../../site/check-handoff.cjs) added six audited requests. Three independent browser sessions opened the registry and downloaded one permitted snapshot each. After logout, only the private loopback dashboard could receive requests. Loading each file with its independent checksum produced the same three rows shown above. No downloaded citation appeared in the Markdown or browser storage. The developer's index remained byte-for-byte unchanged.
- Separate [large-grant checks](../../../tests/test_published_review.py) exercise a page limit, missing or sampled citations, a parse failure outside the narrower scope, invalid pins, duration, malformed documents and ambiguous mappings. Downloaded evidence is optional. Leave it disabled for policies that require immediate withdrawal of all continued access.

**Replacement experiment.** The [private overlay lab](evidence/overlay.json) reconciled a complete, freshly authorized projection of exact topic edges against private Git changes. All seven supported cases agreed with full rebuilds, including an untracked replacement, a removed publisher and a staged change against a dirty tree. Fifteen cases fell back to separate views, including a same-commit branch switch, a namesake checkout, two publishers, changed grants and excessive fan-out. The normal download contains fewer fields. There is no automatic overlay in the shipped read path.

### Two developers sharing a release

[Two concurrent MCP clients](evidence/developers.json) opened separate workspaces both named `commerce`. Each local index included Orders, Shipping and one private service. Neither included Warehouse. The published release contained Orders, Shipping and Warehouse. One reader had access to the full release. The second could read only Orders. Each kept an independent Git staging area and a different topic change.

| Private service | Prior consumers in download | Prior in local Git | Current in working files | Current in staged files |
|---|---|---|---|---|
| Refunds | Shipping, Warehouse | Shipping | Refunds | Shipping |
| Receipts | None visible | Shipping | Shipping | Receipts |

The second reader saw Shipping locally because they already had that checkout. A grant restricts the published view. It does not restrict what a local index may contain. Both private replacements lacked ownership metadata and correctly returned `UNKNOWN` with `missing_owners`. Both comment-only edits returned `REVIEW`. All eight comparisons matched the Orders base and preserved the staged and working contents.

Each session cited its own receiver at line 5, withheld the snippet after a private edit and returned the new digest and line 6 after local refresh. No result mentioned the other private service. Both comparisons repeated unchanged. The shared replica retained its original digest and there were still just three publications. These are two simulated users of one host, with independent settings, a signed fixture, in-process policy and registry calls, the installed CLI and live stdio. The HTTPS deployment exercise below covers transport separately.

Run the [replay](replay_developers.py) from the repository root in a Python 3.13 test environment with the project identity dependencies and `mcp==1.30.0`. Point it at a trusted installation of the candidate.

```sh
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null \
  python3 reviews/end-to-end/implementation/replay_developers.py "$(command -v contextvoyage)"
```

## Access, deployment and restore

The [separate HTTPS exercise](evidence/runtime.json) used a local Commerce Compose deployment, PostgreSQL and a real gateway. The portal remained available before and after enabling downloads. The disabled configuration withheld them, enabling them produced two and zero citations for the respective grants, and returning to the disabled configuration withheld them again. An anonymous request and a pin from a different grant were both rejected. The ten portal outcomes reconcile to four registry reads, two downloads, three denials and one invalid request. The independent Python MCP SDK over HTTPS saw 45 tools and two or zero dependencies under the same two scopes.

[Two restore rehearsals](evidence/runtime.json) recovered all three published revisions. Both rejected a stale replica at readiness and retained the previous publication on a failed write. Each exercised seven read decisions, with six recorded in the audit and one withheld when the audit was unavailable. The metric accounted for the seventh. From restore start to the first verified scoped read, SQLite took 0.2691 seconds and PostgreSQL took 0.5820 seconds. The small fixtures met the 60-second test budget. This excludes rebuilding an entire cluster or restoring a real organization's full operational state.

| [Loopback access runs](evidence/team.json) | Rounds | Requests | Expected denials | Highest round p95 |
|---|---:|---:|---:|---:|
| 55 teams, 32 clients, mixed | 3 | 1,650 | 165 | 1,029 ms |
| 55 teams, 32 clients, Explore | 2 | 1,100 | 110 | 1,396 ms |
| 6 teams, 8 clients, mixed | 9 | 540 | 54 | 450 ms |
| 6 teams, 8 clients, Explore | 5 | 300 | 30 | 626 ms |

Across these 19 synchronized rounds, 3,590 access checks agreed with the expected scope including all 359 denials. The shorter jobs rotated access repeatedly. The latency column reports the slowest round by p95. These are synthetic loopback clients, with no live identity provider or production latency objective. The [operator pilot](pilot.md#4-team-pilot) remains a separate decision.

### Rolling publication and interrupted sync

**A successful scoped download can still be an earlier release.** The [replica experiment](evidence/replicas.json) used two SQLite graphs, one authoritative review state and the actual portal request handler. Each had signed Commerce publications, a temporary issuer, the same service ceiling and three permitted scopes. Three initial publications and four later commits moved, removed and restored subscriptions. Source line numbers and file hashes came directly from the separate Git checkouts.

| Across four changes | Observed |
|---|---|
| Interrupt sync between applying database rows and committing | All 12 reads kept the preceding grant, revision, file digest and line |
| Hold nine authorized reads open per update | All 36 returned a single consistent earlier snapshot after the writer committed |
| Keep the second graph and policy on the earlier release | All 12 scoped reads could still download that release |
| Change the policy before the second graph caught up | Its earlier pins failed. Visible revision mismatches blocked downloads. Scopes without a mismatched repository still worked with fresh pins. |
| Catch up the replica | Both graphs gave identical generation pins for the same scope. Warehouse moved from line 1 to 2, disappeared, then returned at 3. Shipping moved from 1 to 3. |

The audit reconciled **264 requests** per replay. There were 100 successful registry reads, 110 successful downloads, 50 expected rejections of inconsistent versions, generations, scopes or revisions and four denials for a reader lacking Orders. The result only counts requests from one complete run. The initial 216-request version lacked the interrupt and second lag check. Repeating the full test twice gave identical records.

The [replay](replay_replicas.py) pauses just inside the export handler after the read transaction is open. It forces a SQLite error after applying real rows for the rollback case. It calls the actual synchronization and publication code and intercepts transport locally. This is a consistency test. It cannot measure network failover or production throughput. For rollout, use the [operator checks](../../../architecture/READINESS.md#check-release-changes-during-synchronization) with the expected release version, inventory and commits.

```sh
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null \
  python3 reviews/end-to-end/implementation/replay_replicas.py
```

## Language accuracy

The [13 original probes and extended grid](evidence/languages.json) distinguish locating a declaration from linking a caller. All original edit and rebuild controls still agreed. Seven of eight original direct calls now resolve in the strongest tested modes, up from six. The ordinary C# class explains the difference.

| Mode | Correct positive sites | Correct controls | Boundary |
|---|---:|---:|---|
| Python, Rust, C# | 63/63 | 63/63 | Selected imports and module or sibling class patterns |
| Java, TypeScript, JavaScript, Go with compilers | 84/84 | 84/84 | One direct-call family per language |
| Same four without compilers | 0/84 | 84/84 | Syntax alone cannot establish these calls |
| Kotlin syntax | 0/21 | 21/21 | Explicit unsupported typed-call warning |

Each group has 20 positive and 20 similar negative examples per language plus a separate positive and negative holdout. Including Kotlin, the strongest modes found **147/168** expected positives and all 168 controls. No extra or stale sites appeared. Counts within a template are highly correlated, so this grid cannot estimate recall on an unfamiliar service. The [original maturity ratings](../06-language-support.md) stay historical.

[Roslyn 4.11](evidence/binder.json) resolved 43 C# cases independently. The [first comparison](evidence/binder-first.json) found three misattributions. They involved two deconstructions and an `out` variable. The same manifest now agrees on all 20 positives and 23 controls. The local rule is still an inference about an unshadowed sibling declaration. It does not authorize generic, overloaded, inherited, partial or cross-project resolution. [Compiler checks and the limits](../../../architecture/INJECTION.md#c-sharp-static-calls) matter for other receivers.

A [second comparison](evidence/pattern-before.json) exposed ten additional false links. Five property patterns and five escaped declarations hid the class behind another receiver. Two other differences were repeated calls on the same line. The graph stores one citation per caller, target and line. After correcting the binding checks, the [same 34 cases](evidence/pattern-after.json) agree on all nine distinct positive lines across eight cases and all 26 negative cases. The compiler's raw result still shows 11 calls. The original 43 results remained unchanged. Run `python3 -m benchmarks.benchmark_csharp_static --patterns` alongside the first set. A previous extractor stamp triggers fresh analysis even if no C# text changed.

The agent study also found a missing SQL read for an unquoted `zone` column. A [targeted regression](../../../tests/test_database.py) and the post-fix [packet check](evidence/packet-coverage.json) cover it. Refresh the full workspace once after upgrading to recompute changed extractors. No physical index-format bump was made.

### Managed language workspaces

The [installed language replay](evidence/installed-languages.json) took the separate `weekStart` exercise through setup, enabling the applicable compiler, a private edit, removal on refresh and restoration. Each language used its own temporary workspace and one long-lived Explore connection. The [runner](replay_languages.py) checked **32 CLI and SDK response pairs**, apart from the analysis time. All agreed. The 48 `doctor --verify-caller` checks included a similar name with no real call. An expected refusal counts as a correct check.

| Setup | Verified caller after setup | After an edit before refresh | After removal then restoration |
|---|---|---|---|
| Python, C#, Rust | 3/3 without a separate compiler | Stale snippets withheld | 3 disappeared, 3 returned |
| TypeScript, JavaScript, Go, Java | 0/4 with syntax only, 4/4 after compiler selection | Stale snippets withheld | 4 disappeared, 4 returned |
| Kotlin | 0/1, unsupported typed call | No caller verified | Unresolved in both states |

The seven working sessions kept the old indexed citation **with a warning** before the first refresh. The known-caller check refused to verify that stale line. A later refresh required no compiler flags or client restart. This was one held-out example per language.

**Setup issue reproduced.** With npm 11.17.0, `npm ci` using an absolute `--prefix` through a symlink failed with a missing lock entry for `compiler`. The identical lock passed with the resolved path and from inside either directory. The [updated guide](../../../GUIDE.md#resolve-typescript-calls-across-files) runs npm inside the installed helper directory. The test used a clean wheel, pinned language dependencies, TypeScript 5.9.3, Node 26.4.0, Go and JDK 21. The setup keeps the application's own npm files untouched.

Use a Python 3.13 test runner with `mcp==1.30.0`. Point it to the separate trusted installation containing the language dependencies and helper.

```sh
python3 reviews/end-to-end/implementation/replay_languages.py "$(command -v contextvoyage)"
```

## Clients and interfaces

**What stayed compatible.** The [old and new parser comparison](evidence/compat.json) found 63 primary top-level commands, two aliases and 22 nested command paths. Top-level help went from 166 to 57 lines. An existing script can still use any of the 65 spellings. Grouping does not reduce that maintenance surface. The test checked 11 successful invocations and five invalid ones, with the same exit codes. For the old-vs-new output comparison it ignored analysis time and additive coverage and normalized two intentional changes to scope wording. Separate [journey tests](evidence/journey.json) assert the new coverage behavior.

| Project profile | Tools | Main role | Caller check used by the client rehearsal |
|---|---:|---|---|
| Explore | 1 | Caller, path or symbol lookup | `contextvoyage_explore` |
| Review | 8 | Review a selected file | `review_change` |
| Compact | 12 | Review with additional inspection | `review_change` |
| Full | 45 | Specialized queries | `review_change` |

The four advertised tool lists and schemas agree byte for byte with the control. Profiles overlap. Adding the four counts would double-count tools. The [independent Python SDK 1.30.0](evidence/sdk.json) used protocol `2025-06-18` to load each installed entry in a new project, validate all its schemas, recover from an invalid call and verify the known Commerce caller. Every profile excluded Warehouse. A local edit caused Explore to withhold stale source.

The [core wheel comparison](evidence/parity.json) and [wheel with semantic dependencies](evidence/vector.json) used a real stdio connection and fresh CLI processes for every Full operation. Both used the same synthetic repositories, timeout trace and provider input. All 45 results agreed in each configuration. On core, 44 succeeded and both transports returned the expected missing-vector diagnostic for `discover`. With the cached model all 45 succeeded. The only ignored field was `snapshot_info.analyzed_at`. This shows agreement between transports. A shared error in the underlying analysis would still agree.

**Project settings.** [Four isolated projects](evidence/clients.json) used the two-repository selection. A fresh process verified the generated project settings, the known caller and the restricted scope. Removing the generated entries and skills left the index readable and removed the server from each client's listing. Results apply to the versions recorded here and to disposable, explicitly trusted project homes.

| Installed client | Profile discovery | Verified `orders/tests/test_cancel.py:4` through that client | Method |
|---|---|---|---|
| Codex CLI 0.179.0 | 4/4 | 4/4 | Direct app-server call in an ephemeral read-only session |
| Claude Code 2.1.323 | 4/4 | 4/4 | A loopback responder checked the list and sent a prescribed read through the real client |
| Cursor agent 2026.07.08-0c04a8a | 4/4 | Unmeasured | Enabled the generated server, listed every tool, then disabled and removed it |

No logged-in assistant chose those actions. In this installation, `cursor-agent mcp --help` listed login, listing, enable and disable commands. It offered no direct tool invocation. The script verified the caller independently with the local CLI in each project. This cannot substitute for seeing the answer inside an editor. A connected local client has access to the selected index, regardless of the number of tools in its menu. Keep personal or excluded repositories out of the selection.

**In-place rollback.** The [two-wheel rehearsal](evidence/upgrade.json) began with the old package and separate Compact, Explore and Review project settings for the three clients. The same workspace remained readable on upgrade and downgrade. In both directions a selective refresh was refused until a full refresh, and the refused write left the database digest unchanged. A full refresh changed detection of a SQL read of `trips.zone` from absent to present and back. The saved caller and selected repositories stayed the same. All three MCP files were unchanged. The explicit skill upgrade changed three files once and zero on repetition. The new skills survived reinstalling the old wheel, so restore their own backup on rollback.

**Upgrade sequence.** Stop the readers and writers, take a private backup, upgrade the executable and any chosen optional components together, run a full refresh from the saved workspace, verify a known caller and an excluded path, then reload each client. Review [project setup](../../../architecture/AGENT_CONTEXT.md#check-a-project-after-reloading) and [shared republishing](../../../GUIDE.md#upgrade-contextvoyage) before returning a deployment to use.

### Second SDK and error recovery

The [JavaScript client replay](evidence/node.json) used Node 26.4.0 and MCP SDK 1.26.0. Each of the four connections offered protocol `2025-11-25` and negotiated `2025-06-18`. On two runs **66 of 66** profile and tool pairs agreed with the installed core CLI, counting overlapping tools. The inputs validated against the advertised schemas in Ajv. Both paths reported missing vectors for `discover`. The comparison ignores only `snapshot_info.analyzed_at`.

Every operation rejected a request containing an unexpected field. All four sessions rejected an unknown name and answered a final ping. The [client](replay_node.cjs) kept up to six requests pending. This tests response matching and recovery, without establishing parallel execution on the server.

To [repeat](replay_node.py), activate a clean environment containing the trusted core wheel, then run from the checkout with Node and npm available. Only the npm install needs registry access with an empty cache.

```sh
trial=$(mktemp -d)
npm install --prefix "$trial" --ignore-scripts --no-audit --no-fund \
  @modelcontextprotocol/sdk@1.26.0 ajv@8.17.1
NODE_PATH="$trial/node_modules" python3 reviews/end-to-end/implementation/replay_node.py \
  "$(command -v contextvoyage)"
```

### Installation across Python versions

The [interpreter matrix](evidence/versions.json) used six macOS interpreters and the same candidate wheel. Each row installed first with uv as an offline tool, then in a separate clean virtual environment without optional dependencies. The second installation ran both the original command journey and a fresh stdio server for each profile through an independent SDK. All **24 profile sessions** returned the expected test citation, excluded Warehouse and recovered from an invalid call. All six Explore sessions withheld stale snippets.

| CPython | First subscriber including offline install | Matched controls | Flagged mismatches | Profiles |
|---|---:|---:|---:|---:|
| 3.9.6 | 6.16 s | 2/2 | 5/5 | 4/4 |
| 3.10.18 | 3.59 s | 2/2 | 5/5 | 4/4 |
| 3.11.13 | 2.87 s | 2/2 | 5/5 | 4/4 |
| 3.12.11 | 3.33 s | 2/2 | 5/5 | 4/4 |
| 3.13.7 | 3.52 s | 2/2 | 5/5 | 4/4 |
| 3.14.4 | 4.27 s | 2/2 | 5/5 | 4/4 |

Each time is one loaded-host observation. Do not rank interpreters by it. The matrix covers the core wheel. Optional parser and vector dependencies have their own installation constraints. To [repeat the test](replay_versions.py) use a Python 3.13 runner with `mcp==1.30.0`, uv, Git and the listed Python executables. Supply only a trusted candidate wheel in `dist`.

```sh
python3.13 reviews/end-to-end/implementation/replay_versions.py dist/*.whl \
  python3.9 python3.10 python3.11 python3.12 python3.13 python3.14
```

### Moving an installation

**Remove matching entries with the old executable before retiring it.** [Six offline rehearsals](evidence/relocation.json) each installed the candidate in two different directories, one with a space in the name. Moving only the executable path created a conflict for all three project connections. The replacement installation declined all 36 attempts to verify or remove the prior settings, with all project files unchanged. A customized Cursor skill also prevented removal of the entire selected group on all six runtimes, without partially editing the other clients.

The first rehearsal expected every conflict to identify a different parsed command. Python 3.9 and 3.10 stopped earlier on Codex because the standard TOML reader was absent. On those runtimes the test confirmed that existing TOML was preserved, put the synthetic file aside and used a generated-only file. On 3.11 through 3.14 the original Codex configuration and comments were restored byte for byte. Other JSON server entries and a non-ASCII setting survived by value.

1. Back up the project settings and skills. From the previous installation, run `ctxv connect --status` and note each chosen profile. Compare any local edits before disconnecting.
2. For each connection you want to move, use the old executable to remove the matching generated entry. Include `--both` only if the bundled skill should move too. If the old executable is unavailable, compare `ctxv connect --print` with the existing file and edit only the intended entry. Use Python 3.11 or later to merge existing Codex TOML automatically.
3. With the replacement installation, reconnect each client using its original profile. Verify it locally and reload the client. Confirm a known caller and the scope. This exercise checked Explore, Compact and Review tool counts, verified `orders/tests/test_cancel.py:4` twice per runtime and kept the local database byte-for-byte identical. No client account was involved.

[Reproduce the relocation](replay_relocation.py) with the same wheel and interpreter list as above. This check uses uv in offline mode.

```sh
python3.13 reviews/end-to-end/implementation/replay_relocation.py dist/*.whl \
  python3.9 python3.10 python3.11 python3.12 python3.13 python3.14
```

## Refresh and storage

### Ordinary edits across a large tree

The [paired script](../../../benchmarks/benchmark_refresh.py) uses the [original short-function fixture](../09-performance-and-storage.md), 100,000 Python files in 25 folders. Each file defines two functions. Every edit changes an arithmetic literal. This keeps the graph identical. A new path, moved line, changed call, import, error or deletion takes the conservative path. Do not use these timings for a compiler build, an API rename, a contract change or a remote filesystem.

The initial candidate opened files relative to walked directory descriptors and could reuse unchanged joins. Each size had five pairs per mode. The runner changed which version ran first, checked the caller at line 6 and its hash after every measurement, and compared stored rows with a clean final rebuild. Wall time excludes writing the sample, launching Python and checking results. Both sides used a journal sampler every 10 ms. The candidate also reported its phases.

| Initial comparison | Files changed | Old median, s | Candidate median, s | Reduction |
|---|---:|---:|---:|---:|
| [Graph](evidence/paired-refresh.json) | 1 | 14.889 | 2.722 | 81.72% |
| Graph | 10 | 14.873 | 2.772 | 81.36% |
| Graph | 100 | 14.988 | 2.934 | 80.42% |
| [With source search](evidence/paired-source.json) | 1 | 74.094 | 23.736 | 67.97% |
| With source search | 10 | 71.840 | 21.945 | 69.45% |
| With source search | 100 | 68.967 | 26.257 | 61.93% |

The candidate was faster in all 30 edit pairs. Both single-edit comparisons cleared 50%. The graph check compared 100,000 files, 800,000 bindings, 500,000 edges and 400,000 excerpts. The second run also checked regions, flows, concepts, 2,399,600 word rows and the searchable contents of 100,000 chunks. Peak sampled SQLite sidecars were 14,480,872 and 17,058,944 bytes respectively, equal in each pair of builds. Peaks between samples, in-memory sorts and temporary files elsewhere are outside those numbers.

Every supported file is still checked by default. For example, the unchanged candidate with source spent 19.24 of 21.54 seconds reading files. [An independent candidate run](evidence/source100-quiet.json) on the same host took 2.68 seconds for one edit. A reopened query took 11.25 ms and the next 100 queries had a p95 of 10.13 ms. [Another run](evidence/source100.json) and the markedly different times between modes demonstrate how strongly host load affected wall time. Use the paired changes for direction only.

### First build

In the initial source-search run a single fresh build took **494.74 seconds against 402.59** on the control, despite the refresh improvement. A later rebuild of the same candidate within that run took 147.44 seconds. A single build under this varying load is inconclusive. A follow-up alternated five pairs on 10,000 files with source retention, a new database per build, no timing probes and no journal thread. It also recorded CPU time. Operating system caches were left intact.

| Pair | Wall medians in seconds | Process CPU medians in seconds | Lower CPU |
|---|---:|---:|---:|
| [Original → initial change](evidence/cold-reference.json) | 9.713 → 8.693 | 9.577 → 8.552 | 10.70% |
| [Original → bulk build](evidence/cold-variant.json) | 11.345 → 8.224 | 11.159 → 8.091 | 27.49% |
| [Initial change → bulk build](evidence/cold-direct.json) | 10.154 → 8.539 | 10.021 → 8.488 | 15.30% |

The new standalone build skips per-file deletion after clearing all files and creates the search lookup once inside the same transaction. It used less CPU in all five direct pairs and reduced the 10k file from 96,157,696 to 94,416,896 bytes. No schema change was needed. [Interruption and retry controls](../../../tests/test_refresh.py) compare the old state after rollback and verify the new state after retry. Incremental writes still remove each changed file's previous terms.

### A developer with multiple checkouts

The [four-repository rehearsal](evidence/managed.json) measures real CLI processes with 2,000 files and five pairs per operation. Each arm has its own managed index. `init` took 1.872 and 1.870 seconds once. The timings below include process startup. In a compatible large workspace, discovery can verify unchanged content before dispatching work to the parser pool.

| Action | Old, ms | Candidate, ms | Reduction |
|---|---:|---:|---:|
| Refresh unchanged checkouts | 679 | 396 | 41.64% |
| Edit one file, full refresh | 762 | 455 | 40.26% |
| Edit two repositories, refresh just one | 522 | 370 | 29.15% |
| Bring the other checkout up to date | 747 | 460 | 38.42% |

The runner checked each saved digest, timestamps, history cardinality and one exact caller. After a selective refresh the unselected checkout still had its previous hash. The final comparison with a fresh build included search content and 2,000 history rows. The [1,000-file watcher](evidence/watch.json) observed edit, add, delete, invalid syntax and repair in 0.245–0.787 seconds with a one-second poll setting. All five answers agreed with rebuilds. The [earlier watch run](evidence/watch-prior.json) is preserved. This short observation says little about battery use over a workday.

### Final paired validation

The bulk-build version was tested again on the original 100k fixture. Each cell for elapsed time is the control median followed by the candidate median, in seconds. All 45 edit pairs in these three runs improved. **One five-pair run missed the 50% single-edit target.** It overlapped work on the browser test environment. The repeat used the same runner and code after those jobs finished. Other activity on the host was uncontrolled. Both runs are included.

| Saved material | 1 edit | 10 edits | 100 edits | 1 edit, elapsed reduction | 1 edit, CPU reduction |
|---|---|---|---|---:|---:|
| [Graph](evidence/final-graph.json) | 14.736 → 2.709 | 14.743 → 2.746 | 14.896 → 2.927 | 81.62% | 81.61% |
| [Searchable source during other work](evidence/final-source.json) | 20.568 → 10.844 | 19.756 → 2.956 | 25.844 → 14.503 | 47.28% | 79.40% |
| [Searchable source, separate repeat](evidence/quiet-source.json) | 14.757 → 2.706 | 14.791 → 2.749 | 14.914 → 3.126 | 81.66% | 81.65% |

In the repeat, one candidate edit still took 12.32 seconds. The next four took 2.70–2.73 seconds. The same test on an unchanged index took 13.74 seconds. The observed speedup is credible for this edit family. A two-second refresh budget across all machines or changes would be unjustified.

The [file reads](../../../contextvoyage/refresh.py) account for most of the difference. In the slower run the median single edit spent 9.55 of 10.84 seconds opening and reading files. Hashing took 47 ms. In the repeat, reads took 11.05 seconds on the first edit and 2.12–2.15 seconds on each of the other four. Stage timers include time waiting. They cannot establish why the host was slow. Profile file access on the team's actual filesystem and [limit the selected checkouts](#a-developer-with-multiple-checkouts) before changing how the index detects edits.

Each version agreed with a clean rebuild on the eight compared relations, including 2,399,600 search rows. The source runs also agreed on 100,000 searchable chunks. A matching result here cannot establish correctness on different contracts. The [negative and fallback cases](../../../tests/test_refresh.py) exercise changes that must invalidate the graph, a restored timestamp, interrupted writes and a failed refresh.

| Material | Fresh build, s | Main database bytes after build | Largest sampled sidecars, bytes |
|---|---|---|---|
| Graph | 83.53 → 67.81 | 890,052,608 → 872,349,696 | 14,480,872 → 15,030,792 |
| Searchable source | 102.55 → 73.78 and 105.53 → 86.52 | 996,474,880 → 978,796,544 | 17,058,944 → 23,525,464 |

Creating a lookup in bulk reduced the database size by about 2%. Plan for larger transient writes as well as the saved database and backups. The source run's observed journal increase was 6,466,520 bytes. Neither absolute peak disk use nor process memory can be derived from this sampler.

The [release benchmark](evidence/release.json) separately used a 100,000-file inventory, a 5,000-service traversal and a compact MCP listing. All six measurements met the repository's targets. The listing was 5,966 bytes against a 6,000-byte limit, leaving only 34 bytes. Test future descriptions against that limit. It is a wire-size limit, independent of model tokenization.

### Mixed edits after the speedup

A [separate replay](replay_refresh.py) compared every intermediate index against a new in-memory build of the same Commerce tree. Three fixed seeds shuffled 14 groups of edits for three rounds, yielding 52 states per history including the initial build. Each ran in graph, searchable source and fast region modes, on both [Python 3.9.6](evidence/mixed39.json) and [Python 3.13.7](evidence/mixed.json). The 936 comparisons reuse 156 distinct sequence positions per interpreter across modes.

All 936 matched on 13 table multisets, visible search chunks when enabled, three Explore reads and selected impact fields including service groups and test candidates. Each also passed SQLite's quick check. The sequence included moves, removals, temporary files, imports, a same-size write with restored modification time, SQL columns, ownership, coordinated changes, parse failure and recovery. Each history used six shortcuts for literal or comment edits and 46 full join passes. A fresh build used the same analyzer. An attribution defect shared by both builds could still pass.

The ordered input hashes agree across versions and modes. The saved row hashes agree across modes on each interpreter. They differ between interpreters because the intentional syntax error has different diagnostic text. Both versions flagged exactly the three invalid states in each history. Repeat the experiment from the checkout with the interpreter under test.

```sh
python3 reviews/end-to-end/implementation/replay_refresh.py
```

### Storage by team size

**Start with a local index for one developer.** A shared graph pays for an additional set of databases. The saving comes from people keeping smaller private indexes. Once everyone also needs every repository locally, sharing adds storage. The [offline reader](../review.html#s22-storage-by-team-size) lets you vary team size, scope, replica count, publication history and the publisher budget.

The [first measurement](evidence/capacity.json) and [independent rebuild](evidence/capacity-repeat.json) used a trusted installed CLI. Each started with Commerce plus either 100 or 1,000 small Python files in **each** of three repositories. Orders, Orders with Shipping and all three returned zero, one and two visible subscribers. Local indexes include searchable source. The two replicas include facts for the complete signed release with no searchable source. A shared-only setup cannot answer questions about an uncommitted edit.

| Larger fixture, first measurement | 1 developer | 5 developers | 50 developers |
|---|---:|---:|---:|
| All three locally per person | 33.29 MiB | 166.43 MiB | 1,664.26 MiB |
| Shared service only | 35.70 MiB | 35.70 MiB | 35.70 MiB |
| Shared plus local Orders per person | 46.58 MiB | 90.11 MiB | 579.84 MiB |
| Shared plus local Orders and Shipping per person | 57.54 MiB | 144.89 MiB | 1,127.69 MiB |

The numbers multiply measured private database bytes by developer count and add the shared cost once. The shared cost includes the publisher's directory, three build indexes, local graph and store, the central hub, one read replica and the release policy database. All sizes include free database pages after a checkpoint. The first measurement on 3,007 files gives 37,429,248 shared bytes, 11,411,456 local bytes for Orders and 34,902,016 for all three. Adding the second query replica costs another 1,372,160 bytes. The number of developers is an input to the calculation. The test only built one private index for each selection.

- On 3,007 files the first smaller total occurred at two developers with one checkout each and four with two. The repeat agreed. On 307 files the corresponding figures were three and five, then three and six. For five users with two projects each the difference was about 0.04 MiB in opposite directions. Treat that as a tie.
- The comparison uses five rounds with seven retained repository revisions. Four successive one-byte changes to Shipping grew the larger hub from 348,160 to 544,768 bytes. Each sent another 47,189–47,275 signed bytes to the hub. Publication sends the repository bundle. It does not send a one-byte delta.
- These figures omit Git and build checkouts, application files, model weights, settings, audit growth, optional backup copies, temporary files, transport overhead and filesystem allocation. They use SQLite and highly repetitive generated sources. Measure actual repositories and PostgreSQL separately. Source and publication retention are policy decisions.

Run the [capacity replay](replay_capacity.py) with the same prerequisites as the [two-developer check](#two-developers-sharing-a-release). It creates a fresh set of signed publications for each size. The check also runs SQLite integrity checks and verifies the expected services on both independent replicas.

```sh
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null \
  python3 reviews/end-to-end/implementation/replay_capacity.py "$(command -v contextvoyage)"
```

### Shadow storage

**Decision** · Continue testing the packed layout on immutable copies. Keep version 35 readers and writers unchanged. [The experiment](../../../benchmarks/benchmark_word_storage.py) regenerates both copies from synthetic data. A lexical integer ID belongs to one generation. Inserting a path before existing entries can renumber all subsequent rows.

All [recorded runs](evidence/storage.json) verified the decoded triples in both directions and rebuilt after an insertion, removal and rename. They compared the same ranked six results on every timed query, including grant checks, and ran separate missing-folder and negative controls. Tests also cover duplicate terms, ties, Unicode, literal wildcard characters, overlapping grants and a compiler or route link that must stay hidden. Each row below uses five warm-ups followed by 150 timed repetitions per query class, alternating the order randomly. The nine classes combine three term frequencies with unrestricted, two-folder and nested grants. They do not include the cost of opening the connection.

| Workload and files | Original bytes | Packed bytes | Saved | Worst warm p95 change with posting lists and ranges | Two-folder / nested setup, ms |
|---|---:|---:|---:|---:|---:|
| Graph · 3,000 | 27,295,744 | 18,870,272 | 30.87% | +0.85% | 48 / 16 |
| Source regions · 3,000 | 33,243,136 | 24,821,760 | 25.33% | +2.20% | 48 / 16 |
| Contracts · 3,000 | 20,799,488 | 14,147,584 | 31.98% | −1.34% | 68 / 34 |
| Graph · 10,000 | 91,316,224 | 62,816,256 | 31.21% | +6.76% | 173 / 50 |
| Source regions · 10,000 | 111,259,648 | 82,763,776 | 25.61% | +7.89% | 173 / 50 |
| Contracts · 10,000 | 68,718,592 | 46,153,728 | 32.84% | −5.26% | 471 / 285 |

The 20% saving applies to the entire compacted database in each workload. The p95 limit was at most a 10% increase in **every** class. Two of these workloads share a function generator. The third uses HTTP, SQL and topics. The evidence does not establish equivalent savings in a large polyglot product.

| Read strategy | Grant check | Workloads passing both limits | Worst p95 increase | Largest measured grant setup |
|---|---|---:|---:|---:|
| Join after ranking | Full set comparison | 6 / 6 | 9.22% | 1,106 ms |
| Scalar name lookup | Full set comparison | 0 / 6 | 20.18% | 1,074 ms |
| One sorted list per term | Full set comparison | 6 / 6 | 7.68% | 1,080 ms |
| Join after ranking | Verified ranges | 6 / 6 | 9.70% | 470 ms |
| One sorted list per term | Verified ranges | 6 / 6 | 7.89% | 471 ms |

The first six-repeat smoke run missed one latency limit. An earlier 100-repeat run also missed the limit for an unrestricted rare-term search on 10,000 source-region files by 1.85 percentage points. Scalar lookup repeatedly missed this same class. No layout is selected for migration. The [range proof](../../../architecture/READINESS.md) checks every path against the grant and verifies that the existing access filter removed no rows inside those ranges. Otherwise the restricted decoded view is used. Even with that improvement, 471 ms of preparation versus about 5 ms on the original matters to a short-lived client. Recheck setup under real grants and changes before considering deployment.

A production design also needs an update strategy, an explicit migration and a rehearsed switch back. The next experiment measures the cost of maintaining the extra tables and tests what happens to the ordering after edits.

### Writing and recovering a second layout

**Keep the current index format.** The [write experiment](replay_word_updates.py) adds a packed copy of the word triples alongside the existing table in a disposable database. SQLite triggers mirror each insert and delete and remove unreferenced dictionary entries. After each change the runner makes a separate packed-only snapshot with an incompatible test marker for read comparisons. It never opens a supplied database. This experiment does not implement a writer for a migrated production database.

[Six histories](evidence/storage-write.json) use 500 and 3,000 initial files for each workload above. Each has ten states including insertion ahead of the old sort order, editing, a move between folders, deletion, restoration, eight language examples, call removal, a parse failure and repair. Each state is checked under six grants, including an empty result for an absent folder and an overlapping grant. Ten two-term queries include duplicates, ties and misses. The node and path dictionaries are verified against the current table, including reference counts, foreign keys, decoded triples and SQLite integrity.

- **Never sort tied results by insertion ID.** That shortcut disagreed with the text order in 154 of the 600 unrestricted checks after IDs stopped being lexical. Ranking on the decoded name restored all 3,600 comparisons, 1,636 with nonempty results. The unoptimized view and the posting-list query both matched the ordinary top six.
- The read transaction derives visible path IDs from the authorized view. If including every row for those IDs would add a hidden result it uses the full restricted view. A separate partial-grant control forced this fallback. Authorization preparation alone reached 767 ms. Rebuilding the path list for every short read could dominate the entire operation.
- A concurrent reader on each database kept its original generation and triple count across each of 54 paired refreshes. Ending the transaction revealed the new generation. The previous CLI and current version guard accepted the regular copies and rejected the marked research copies at the first and last states.
- A child process exited during a transaction that had deleted all the word rows and spilled 1.9–13.5 MiB of uncommitted pages to the write-ahead log. All six reopenings recovered the previous content and dictionary identities. After removing the extra tables and triggers, a subsequent edit matched the normal writer. This exercises an abrupt writer exit on one host. Power loss, mixed-version writers and reversing a packed-only deployment are still untested.

| Initial size and mix | Packed-only saving at repair | Additional logical bytes while keeping both | Median refresh, current / both, ms | Worst warm p95 change |
|---|---:|---:|---:|---:|
| 500 graph | 27.19% | 737,280 | 72 / 85 | +13.29% |
| 500 source regions | 22.01% | 737,280 | 82 / 87 | +11.96% |
| 500 contracts | 26.96% | 618,496 | 76 / 80 | −14.39% |
| 3,000 graph | 30.74% | 4,435,968 | 442 / 486 | +8.68% |
| 3,000 source regions | 25.19% | 4,435,968 | 461 / 509 | +10.15% |
| 3,000 contracts | 31.85% | 3,653,632 | 647 / 609 | −12.80% |

The percentage compares two separately compacted files after repair. Extra bytes compare the page counts of the two active writers before compaction and exclude journals. Nine different changes contribute to each refresh median. A seeded shuffle determines run order, with other work running on this host. These samples cannot establish a write speedup. Each p95 comparison used 150 timed queries per method after three warmups. The four classes per workload combine a common and a rare pair with unrestricted and nested access. **Three of 24 missed the 10% read limit**, all unrestricted common terms. The earlier immutable experiment allowed efficient sorting by ID. Its timing results cannot be applied to this separate layout.

Use an isolated Python 3.13 environment with the [language requirements](../../../requirements/languages.txt) and an executable installed from the original `6e363ea` wheel. Keep it separate from the candidate. The child exiting with status 73 is the intentional interruption. The parent checks the exact exit and the recovered contents.

```sh
for n in 500 3000
do
  python3 reviews/end-to-end/implementation/replay_word_updates.py \
    --files "$n" --repeats 150 --previous-cli "$previous/bin/contextvoyage"
done
```

Before a format proposal, preserve lexical tie order under edits, reduce per-client preparation, repeat the full scoped read matrix on representative repositories and test a packed-only writer across versions. Keep a verified independent rollback copy.

### Ordering after a batch rename

The [order experiment](replay_word_order.py) targets the three slow classes above. Only a disposable snapshot uses this option. In one read transaction, dictionary IDs that still follow lexical order can be compared as integers. If there are *m* remaining names, multiplying the ordered IDs by *m* + 1 leaves at least *m* positions between neighbors. The experiment walks the dictionary in text order and assigns each remaining name an unused position. It checks the integer limit, keeps only those additional positions in a temporary table and discards them with the connection. The original word table and on-disk format stay unchanged in the application.

During setup the experiment also collects visible path IDs and authorized row counts in one pass over the restricted view. If those IDs could include even one extra row, it uses the original authorized view. A separate test puts a hidden compiler destination and a hidden route on a readable path to force that fallback. Both preparation methods must choose the same path IDs and fallback on the same snapshot. Across successive edits, the runner alternates which method goes first on a separate connection.

The comparison uses the three original workloads with 500, 3,000 and 10,000 files. It retains all ten edit states and then renames one file in ten within its folder. The timing comparison uses common and rare term pairs, each with unrestricted and nested access, after repair and after the batch rename. Each of the eight classes per workload gets three warmups and 150 timed repetitions in shuffled method order. The reference is the ordinary index in the same run. A class misses if its p95 exceeds the reference by more than 10%. Report every class and require at least 20% whole-database savings before considering migration. These thresholds are unchanged.

To run both the independent checks and the [write replay](replay_word_updates.py), use the same language environment as above. This comparison omits the earlier client compatibility run. It checks equality with the regular writer, reader isolation, forced interruption and rollback.

```sh
python3 reviews/end-to-end/implementation/replay_word_order.py
for n in 500 3000 10000
do
  python3 reviews/end-to-end/implementation/replay_word_updates.py \
    --files "$n" --repeats 150 --compare-order
done
```

**Result.** The [nine histories](evidence/storage-order.json) matched the reference on **5,940 ranked results**, including 2,703 with at least one returned node. All 72 timed classes met the warm-read limit with the map. The decoded version missed two in the same run. Its earlier three misses were in a different set of runs. The new setup shortened all 495 paired preparations. All nine interrupted writes recovered. The [independent ordering checks](replay_word_order.py) also matched a separate Python ranking on 2,000 two-term examples with gaps, non-ASCII names, missing terms, duplicates, reversed insertion order and overlapping results.

| After edits | Disk saved | Remapped / nodes | Preparation in ms, old / new | Decoded misses / 8 | Map misses / 8 | Worst map p95 change |
|---|---:|---:|---:|---:|---:|---:|
| 500 graph | 27.80% | 219 / 2,015 | 15.25 / 10.46 | 1 | 0 | -5.94% |
| 500 regions | 22.28% | 219 / 2,015 | 20.49 / 13.44 | 1 | 0 | -13.49% |
| 500 contracts | 27.12% | 144 / 1,411 | 35.18 / 22.35 | 0 | 0 | -14.94% |
| 3,000 graph | 31.22% | 1,219 / 12,015 | 159.86 / 98.95 | 0 | 0 | +0.02% |
| 3,000 regions | 25.38% | 1,219 / 12,015 | 156.78 / 100.15 | 0 | 0 | +0.89% |
| 3,000 contracts | 31.88% | 769 / 8,286 | 260.47 / 145.81 | 0 | 0 | -15.88% |
| 10,000 graph | 31.52% | 4,019 / 40,015 | 537.60 / 342.66 | 0 | 0 | +0.55% |
| 10,000 regions | 25.68% | 4,019 / 40,015 | 584.61 / 399.64 | 0 | 0 | +1.69% |
| 10,000 contracts | 32.83% | 2,519 / 27,536 | 2213.79 / 1120.72 | 0 | 0 | -15.63% |

Disk savings and remapped IDs refer to the snapshot after the batch rename. The preparation figures are medians across five restricted grants and eleven states for each workload. They compare the original two-pass proof with the single-pass proof **including** the order map. They exclude the work common to both, such as opening the database. Map creation also affects unrestricted reads. Added temporary pages reached 60 KiB per connection. This is an allocation measurement and excludes pages the database could reuse.

**Keep version 35.** The median preparation fell from 232.52 to 132.77 ms across the 495 pairs. On one multilingual grant it fell from 17.92 to **8.91 seconds**, almost all spent checking the grant. Short-lived clients would pay the cost before a first answer. Profile that case on representative repositories, keep every grant check, and prove migration and rollback with a production writer before considering a switch. These two-term synthetic results do not cover all query lengths or real team workloads.

## Coding tasks

### What a trial establishes

One local Qwen3.5-9B Q4_K_M model ran at temperature zero and seed 270101 through an offline llama.cpp server. The [model revision and server command](../evidence/README.md) are the same as in the original review. These newer studies use a different seed. No vendor model or personal account received a turn. Git, CLI and MCP reads used generated projects. Only the test harness applied predefined edits to the selected sites. No model-generated code or shell commands ran.

The [manifests and commands](../../../CONTRIBUTING.md#score-coding-tasks-locally) fix inputs and randomize order within paired tasks. [All summaries](evidence/agents.json) include failures. Each experiment has its own denominator. A correct line selected with supplied evidence and an edit selected after choosing a tool measure different behaviors. Repeated templates make per-task significance tests descriptive. Local response time is sensitive to the prompt cache and host load. Model token counts include prompts and generated answers. These counts use the model's tokenizer.

### Eight menus on Museum

The [original 192 attempts](evidence/coding.jsonl) compare 24 questions on each menu. Six have prescribed edits, five require withholding an answer and the rest ask for locations. Every attempt opened a fresh fixture. The classifier selected one tool with preset arguments, could ask for one native follow-up and then returned a status and a set of exact sites. A correct edit also had to pass the fixture checks. The first menu did not spell out every selectable identifier. The combined menu included CLI help, the skill and the one-tool MCP server.

| First run | Correct / 24 | Edits passing / 6 | Wins / losses vs native | Median tokens | Total tokens | Median wall time, s |
|---|---:|---:|---:|---:|---:|---:|
| Native reads | 9 | 3 | — | 747 | 27,076 | 8.09 |
| CLI | 11 | 2 | 5 / 3 | 3,615.5 | 125,881 | 21.93 |
| CLI with skill | 7 | 0 | 1 / 3 | 1,552 | 63,127 | 13.93 |
| Explore | 7 | 0 | 2 / 4 | 683 | 23,137 | 8.43 |
| Compact | 8 | 3 | 0 / 1 | 3,500.5 | 71,791 | 5.79 |
| Review | 7 | 0 | 2 / 4 | 1,287 | 39,694 | 5.69 |
| Full | 7 | 0 | 1 / 3 | 5,872.5 | 146,898 | 6.07 |
| Combined | 8 | 0 | 2 / 3 | 1,812 | 99,239 | 12.98 |

The first run showed a discovery problem. The model chose a ContextVoyage CLI command for 33 of the 192 first actions, including 18 of 24 with the CLI menu. It chose **no MCP action** even when one was offered. All 24 attempts in the Explore menu used a native read instead. The result for a menu measures making the tool available. It does not establish what the model would do after actually reading that tool's output.

No selected action lacked an adapter or returned a tool error in this run. That observation only covers selected actions. The broader [adapter rehearsal](evidence/adapters.json) exercised all 45 operations on each transport. The same eight operations on each side rejected missing input data, including vectors, provider exports and incident traces. Their behavior on populated fixtures is checked in the separate transport tests. The CLI result gained two net successes, or 8.33 points, under the proposed 10-point threshold. No first-run menu reduced median total tokens by 20% while maintaining success.

**Why some answers missed.** In the [offline task comparison](../review.html#s22-eight-menus-on-museum), choose the original menu, CLI, Edit lines and Rename a route. The model used Git grep. It returned `gallery/checkin.py:3` with the full matching decorator appended. This happened for six menus. The prescribed edit failed because the location was malformed. For three other answers the model appended an import line from a test file. Removing that suffix still leaves the wrong line.

The [formatting check](check.py) confirms that every appended line in those nine cases matches the exact fixture text. Accepting the six route references after stripping the suffix would raise CLI from 11 to 12 correct, enough to move the observed difference from 8.33 to 12.5 points. The strict scores stand. Choosing a new rule after seeing this failure would change the decision on the basis of **one task**. A future comparison should agree on the citation format in advance, validate the required file and line before making an edit, and test other routes on new projects. See the [24 questions and labels](evidence/museum.json).

### Showing the exact action names

The [second 192 attempts](evidence/labeled.jsonl) used the same 24 questions, menu order, model and seed. This time each menu included a literal list of valid actions with `cli.` or `mcp.` prefixes. The [runner](../../../benchmarks/benchmark_coding_tasks.py) also supplied adapters for all operations. It still provided the arguments. Other changes to the working tree between runs make this a replication with changes, so a difference cannot be attributed to labels alone. The local server restarted for disk headroom after 19 saved rows, then continued from row 20 with a smaller cache. Counts include each planned attempt once. Wall times are observations under varying load.

| Labeled run | Correct / 24 | Edits passing / 6 | Wins / losses vs native | Median tokens | Total tokens | Median wall time, s |
|---|---:|---:|---:|---:|---:|---:|
| Native reads | 9 | 3 | — | 519 | 25,442 | 8.79 |
| CLI | 7 | 1 | 3 / 5 | 2,027.5 | 86,171 | 19.57 |
| CLI with skill | 10 | 3 | 4 / 3 | 2,909 | 113,818 | 28.41 |
| Explore | 13 | 2 | 6 / 2 | 2,414 | 60,870 | 26.08 |
| Compact | 7 | 2 | 3 / 5 | 3,165.5 | 77,764 | 32.73 |
| Review | 5 | 1 | 2 / 6 | 2,406.5 | 62,352 | 25.32 |
| Full | 9 | 1 | 3 / 3 | 7,235 | 178,900 | 71.26 |
| Combined | 12 | 3 | 5 / 2 | 3,902.5 | 97,255 | 41.61 |

**Tool selection changed more than correctness.** Across the 168 questions with the product available, selections rose from 33 to 148. Of 120 with MCP available, MCP selections rose from zero to 86. The model used MCP for 22 of the 24 Explore questions. With the combined menu it chose the CLI every time. No selected operation returned a tool error or an unsupported choice. Six `explore_dependencies` reads hit the runner's 18,000-character cap. Overall correct answers across menus went from 64 to 72 out of 192. These attempts reuse the same questions.

**Why keep the current defaults?** Explore gained the subscription edit, same-name caller, column read, test, publisher and alias questions over native reads. It lost both the price and lowercase edits. The combined menu also lost those two edits. Observed gains of 16.67 and 12.5 percentage points clear the proposed 10-point threshold on this small set. Two-sided paired sign tests of 0.289 and 0.453 leave substantial uncertainty. Median tokens were 4.65 and 7.52 times the native cost. Try visible action names and the one-tool menu in the [client pilot](pilot.md#3-assisted-development-in-real-clients) alongside a native option. Require new tasks, measured setup cost and end-to-end edit checks before recommending a default.

### Supplied reads and proposed edits

On [40 questions per method](evidence/guided.jsonl), each question had a fixed read. These are five projects with eight repeated question families. The evidence packets were recorded before correcting the missed SQL column. The local classifier saw neither tool choice nor the labels.

| Method | Correct / 40 | Sites / 30 | Withheld correctly / 10 | Median tokens | Total tokens | Median read / model |
|---|---:|---:|---:|---:|---:|---|
| Git with context | 7 | 2 | 5 | 294.5 | 11,688 | 22.41 ms / 4.87 s |
| Complete tiny project | 14 | 9 | 5 | 622.5 | 25,258 | 1.88 ms / 8.93 s |
| Explore via Codex | 22 | 13 | 9 | 1,008.5 | 43,535 | 4.63 ms / 13.27 s |
| CLI brief | 18 | 13 | 5 | 777 | 32,254 | 416.4 ms / 11.45 s |

Explore gained 12 and lost four against full reads, a 20-point difference with a descriptive two-sided paired sign test of 0.077. Against Git it gained 16 and lost one. It still missed 18 tasks, including every edit-location case in this group. Re-reading after the SQL correction raised the [number of complete positive packets](evidence/packet-coverage.json) from 29 to 30. No model outcome is imputed for that correction.

The [next 30 paired tasks](evidence/patch.jsonl) showed exact action names in shuffled order. Both menus withheld all ten unnecessary edits. Native reads passed 2/20 edits. With Explore available the result was 3/20. It was chosen only once. The one net gain corresponds to 3.33 points and a sign test of 1.0. Median token use rose from 579.5 to 699. All 20 positive answer sets were available in the saved Explore and full-read packets, versus 10 in Git context. Merely making the evidence available did little for selection here.

### Relationship lines and the full answer

**Keep the full answer for edit decisions.** The [relationship experiment](../../../benchmarks/benchmark_evidence_sites.py) tested a compact list of sites and links. Both views came from exactly the same Explore response, obtained through the installed Codex client. The model received a fixed question and one prepared read. It could choose lines or abstain. The harness tested prescribed edits. Git supplied literal matches with three lines of context on each side. Full reads supplied every numbered Python and SQL line.

The [240 attempts](evidence/sites.jsonl) cover six generated workspaces with ten questions each. Of 60 questions, 42 have a positive answer set. Of those, 24 need an edit. The remaining 18 questions require a negative answer or abstention. The offline inference service paused for disk headroom after 45 recorded answers. Row 46 was the first unrecorded request and was retried after restart. The file contains exactly one result per planned pair of question and method.

| Evidence supplied | Correct / 60 | All sites visible / 42 | Verified edits / 24 | Correct negatives / 18 | Median tokens | Total tokens | Median model time |
|---|---:|---:|---:|---:|---:|---:|---:|
| Git with context | 14 | 30 | 0 | 14 | 363 | 19,736 | 3.94 s |
| Read all | 13 | 42 | 0 | 11 | 687 | 42,654 | 7.53 s |
| Full Explore | 45 | 42 | 11 | 18 | 1,016 | 59,697 | 10.16 s |
| Relationships alone | 37 | 36 | 8 | 18 | 478 | 28,981 | 5.41 s |

The comparison specified in advance was the short view against Full Explore. The short view cut median tokens by 52.95% and lost 13.33 percentage points in success, with two gains and ten losses. It fails the no-loss requirement. It correctly withheld sites on all six truncated publisher answers. Reusing the original trial whenever the short list was empty would substitute 18 full answers. That simulation restores all required sites and reaches 39/60 correct, 10/24 verified edits and 525 median tokens. It is a secondary calculation on existing rows.

The full answer covered every positive location, yet the model missed all six questions requiring every caller. It got four of six production calls, two publishers and three subscribers. By comparison it passed every SQL selection and update. The full answer gained 31 tasks over Git and 32 over complete reads, with no paired losses in either comparison. The median prepared read took 1.19 ms for full Explore, 1.20 ms for the short list, 9.53 ms for Git and 0.75 ms for the complete files. Explore shared its initialization with ten reads per project, at a median of 999 ms per project.

**Uncertainty matters.** Treating the 60 pairs as independent gives a descriptive two-sided sign test of 0.039 for the short view versus the full answer. Flipping all results together by workspace gives 0.125. Grouping by question template gives 0.25. The six related projects provide little evidence for a population-wide effect size. The [grouped analysis](evidence/agents.json) preserves the unfavorable comparison as well as the controls. The [host example](../../../architecture/AGENT_CONTEXT.md#focus-a-model-on-relationship-lines) keeps the full answer available and uses the short view for inspection.

### When the model supplies the query

The [query experiment](../../../benchmarks/benchmark_client_queries.py) let the model choose up to two reads and supply their arguments. It chose among literal Git search with surrounding lines, a full read of any one listed file and, on two menus, the actual Explore schema. The third menu also gave example questions about other code. Each attempt used a fresh Git project. Explore ran through a fresh Codex app-server session. The model could supply only bounded text to these reads or finish on the second turn. It could never run commands or supply executable edits.

The [32 questions](../../../benchmarks/query_tasks.py) span eight projects. Each contains a production call behind an alias, one or more event subscribers, a SQL assignment, and one control. A correct answer needed the exact cited lines, the correct status, supporting evidence and a passing prescribed edit where applicable. The controls test missing columns or subscriptions, ambiguous definitions and questions requiring runtime evidence. A missing literal needed a search that would have found it. An ambiguous definition needed both definitions in view. The runtime questions required withholding an unsupported conclusion.

**Interrupted attempt.** A background Codex plugin checkout was still writing to its disposable home during cleanup of attempt 45. The run stopped with [44 saved observations](evidence/queries-interrupted.jsonl), three correct answers and 103,486 tokens. Attempt 45 produced no saved decision. The [client harness](../../../benchmarks/benchmark_client_setup.py) now disables plugins and apps for that process and restricts its Git transport to local files. Twenty-four fresh sessions completed and all four profile checks reproduced their earlier results apart from setup time. The complete comparison starts again at row one. The partial log is verified separately and contributes no extra trials to the paired results. The repeat passed the old stopping point. All 44 overlapping rows reproduced the same tool choices, argument hashes, statuses, locations and grading results. Eight prompt counts differed by two to fourteen tokens. Timings are separate observations.

**Keep native reads available.** In the [96 complete attempts](evidence/queries.jsonl), adding Explore alone did not change which questions passed. The model never selected it on that menu. With examples, it used Explore first on 20 questions. It gained one correct caller edit and lost two missing-event controls relative to native reads. The two-sided paired sign test for that comparison was 1.0. Neither menu met the proposed improvement threshold. No selected tool returned a protocol error.

| Query choices | Correct / 32 | Edits / 24 | Controls / 8 | Support rule met / 32 | Tried Explore / 32 | Wins / losses vs native |
|---|---:|---:|---:|---:|---:|---:|
| Native | 6 | 0 | 6 | 12 | 0 | — |
| Add Explore | 6 | 0 | 6 | 13 | 0 | 0 / 0 |
| Add Explore and examples | 5 | 1 | 4 | 15 | 20 | 1 / 2 |

| Query costs | Median tokens | Total tokens | Median setup, s | Median inference, s | Median total, s |
|---|---:|---:|---:|---:|---:|
| Native | 935 | 27,845 | 0.06 | 11.30 | 11.38 |
| Add Explore | 1,373.5 | 41,884 | 0.75 | 14.91 | 15.75 |
| Add Explore and examples | 5,013 | 138,457 | 0.75 | 47.99 | 48.81 |

The support rule applies to answers and controls alike. For example, merely choosing `no_match` without the required search earned no credit. The native menu returned the expected status and sites on eight questions, of which six had the required support. The examples menu matched on nine, of which five had support. Including tool definitions and repeated reads, its median token cost was 5.36 times the native cost.

| Edit outcomes | Missing sites | Withheld | Invalid | Wrong selection | Passed |
|---|---:|---:|---:|---:|---:|
| Native | 18 | 6 | 0 | 0 | 0 |
| Add Explore | 17 | 7 | 0 | 0 | 0 |
| Add Explore and examples | 13 | 9 | 1 | 0 | 1 |

Each row partitions 24 requested edits. Missing sites means at least one required line was absent from the two reads. The remaining columns describe cases where every requested site appeared. Withheld includes `unknown` and `no_match`. Invalid means the response failed the format or source-grounding check. A wrong selection would have named a valid but incorrect set. The examples menu exposed all required sites on eleven edits, yet nine were withheld. Better retrieval alone cannot resolve that second failure.

The six completed studies contain **940 attempts** in all, across overlapping tasks and different protocols. Adding their successes into one accuracy number would be misleading. No result here authorizes autonomous edits or an assistant default.

### Choosing from returned lines

**A follow-up on the same questions.** The [client experiment](replay_row_choices.py) tests two changes after observing the low edit scores. First, the client assigns an ID such as `R7` to each distinct location the tools already returned. It preserves the actual path and line, any returned source at that location, relationship labels, source policy, limitations and gaps. It supplies no new file contents. A citation without source stays empty. It rejects conflicting lines, conflicting digests or invented IDs. Row IDs are meaningful only inside one answer. Treat any source as untrusted.

Second, a client can offer three task names that call the same Explore tool. For example, a caller lookup with `compute_tax` becomes `Who calls compute_tax?`. The other two ask for subscribers of a topic and writers of a qualified column. Only this menu uses those names. The project server still advertises one tool in Explore mode. The names are local to this experiment.

The primary comparison here is named lookups against native reads with the same row format. Both have the same two-read limit. The original examples and native menus are also repeated with the new final format. This changes the last prompt, the presentation of the evidence and the output schema together. It cannot isolate the effect of numbering alone. The comparison reuses earlier questions and remains separate from the original 940 trials. A fresh task set and human review are required before deciding on a default.

Use the [original local classifier settings](../../../CONTRIBUTING.md#score-coding-tasks-locally) and Python 3.13. The first command checks the formatter offline. The second runs scripted adapter checks in disposable projects. Only the third sends synthetic prompts to the loopback classifier.

```sh
study=reviews/end-to-end/implementation/replay_row_choices.py
python3 "$study"
python3 "$study" --clients
log=$(mktemp)
python3 "$study" --model > "$log"
python3 "$study" --summary "$log"
```

**Keep the current defaults.** In [96 follow-up attempts](evidence/rows.jsonl), named lookups yielded two additional correct answers over numbered native reads. Both gains came from one project. The change was 6.25 percentage points, below the proposed ten-point threshold, and median tokens rose by 27%. The two-sided paired sign test gave p = 0.50. Flipping the signs by project gave p = 1.00. Eight small projects give little precision.

| Numbered view | Correct / 32 | Edits / 24 | Controls / 8 | Tried Explore / 32 | Wins / losses vs numbered native |
|---|---:|---:|---:|---:|---:|
| Native with row IDs | 4 | 2 | 2 | 0 | — |
| Named lookups with row IDs | 6 | 4 | 2 | 12 | 2 / 0 |
| Examples with row IDs | 7 | 7 | 0 | 20 | 5 / 2 |

The examples menu gained five answers and lost two against numbered native reads (paired p = 0.453). Six of the seven successful edits were subscriber changes. None of the eight controls passed the full status, citation and support checks. Two received positive claims. Even though the named menu exposed all required lines on 15 edits, the model withheld 11 of those edits. The distinction matters for design. A missing line warrants another search. A visible line still needs to be identified as relevant, especially before changing code.

| Numbered cost | Median tokens | Total tokens | Median total, s |
|---|---:|---:|---:|
| Native with row IDs | 1,096.5 | 31,846 | 19.40 |
| Named lookups with row IDs | 1,393 | 40,784 | 26.29 |
| Examples with row IDs | 3,921.5 | 108,471 | 59.76 |

**Did the same reads lead to a better decision?** The next comparison uses the two menus that preserved the earlier read options. A match requires the same ordered tools, argument hashes and returned citation counts. It does not prove byte-identical responses. Wins and losses cover all 32 pairs in each row. The last two columns consider only matched reads.

| Compared with original | Matched reads / 32 | Wins / 32 | Losses / 32 | Correct on matched reads, before | Correct on matched reads, after |
|---|---:|---:|---:|---:|---:|
| Native with row IDs | 32 | 2 | 4 | 6 | 4 |
| Examples with row IDs | 31 | 7 | 5 | 5 | 6 |

On the examples menu, successful edits rose from one to seven while correct controls fell from four to zero. On the 31 matched pairs, the net gain was one answer. That trade-off is too costly for unattended review. In the [client pilot](pilot.md#3-assisted-development-in-real-clients), score negative controls separately even when aggregate success improves. Test further presentation changes against new projects.

## First answers and reuse

### What came back on the first request

A [deterministic grader](../../../benchmarks/benchmark_blind_search.py) checked the first response against a site list frozen before comparing tools. Adapters supplied normalized lines and pointers. The grader saw neither tool identity nor cost. The columns count tasks with every required line and the number of individual lines actually shown. Numeric pointers without text gave no additional credit on these fixtures. Several tasks have no required lines. Their retrieval results are ungraded, so returning nothing cannot earn a success. The tests measure **availability**. An answer can contain the required lines plus a misleading alternative.

| Set · interface | Complete tasks | Lines shown | Median answer tokens | Median discovery tokens | Median first read, ms |
|---|---:|---:|---:|---:|---:|
| Museum · Git literal | 13 / 19 | 17 / 23 | 56.5 | 0 | 41.12 |
| Museum · CodeGraph | 7 / 19 | 7 / 23 | 270 | 485 | 1,090.31 |
| Museum · ContextVoyage | 19 / 19 | 23 / 23 | 835.5 | 197 | 534.79 |
| Six workspaces · Git with context | 30 / 42 | 42 / 54 | 222 | 0 | 37.38 |
| Six workspaces · CodeGraph | 6 / 42 | 6 / 54 | 284 | 485 | 918.65 |
| Six workspaces · ContextVoyage | 42 / 42 | 54 / 54 | 783.5 | 197 | 425.46 |

[The Museum replay](evidence/blind-final.json) has 24 tasks per interface across five materialized states, including staged and untracked work. Five lack a positive answer set. [Six additional workspaces](evidence/blind-sites.json) have 60 tasks per interface, including 18 without positive labels. Three lines of Git context on each side of a match recovered every production-call task in the second set, while missing a test invocation and one of the required calls in each project. Each project repeats the same ten templates. The second set is a separate retrieval comparison and reuses the inputs from the relationship study.

All 252 requests completed. Each product used its Explore tool in a fresh stdio session for the same fixed question. Git received a literal selected for that case. Time includes starting the reader and discovery. The version check for Git ran for each request. Indexing is separate. This repeat shared the host with other tests and local inference. Initial builds plus required updates across Museum took 3.75 seconds for ContextVoyage and 7.87 seconds for CodeGraph. Building the six other projects took 3.04 and 5.95 seconds respectively. Git needed no index build for search. Repository setup and package installation were excluded. Token counts use `o200k_base` with tiktoken 0.12.0, independent of the local model tokenizer.

The comparators were Git 2.50.1 and CodeGraph 1.6.7. Each report includes the fixture and candidate Python hashes, failures, build costs and individual trials. [Initial Museum run](evidence/blind.json) · [Intermediate run](evidence/blind-replay.json) · [Earlier study and commands](../../../architecture/CODEGRAPH.md#reproduce-the-study). The earlier measurements are retained because tokens and timings can change even when the required lines do not. This comparison supports a narrow claim about finding specific relationships. Literal search was faster and smaller. Neither user preference nor successful code changes can be inferred from a retrieval table.

### Exact names in eight languages

**For a known name, start with literal search.** The [caller grid](../../../benchmarks/benchmark_caller_matrix.py) uses a different frozen question set from Museum. Each positive source line contains the exact name being queried. Each language has 20 active functions, 20 similarly named controls without a caller, and another pair in a separate workspace. These are closely related templates. The symbols are easy to find without understanding the program. There are no renamed imports of the target symbol or multiple required sites here.

The [first pass](evidence/multilingual.json) and the [repeat](evidence/multilingual-repeat.json) used Git 2.50.1 and CodeGraph 1.6.7 and the installed development build. All 152 installed Python files matched the candidate by path and content. Both products received the same question, `Who calls <symbol>?`. Git received the name as a fixed string. Both MCP processes stayed open for all questions in one workspace. A new Git process ran per question. Read timings below exclude MCP startup and tool listing. They include the Git process. The earlier tables above use fresh sessions.

| Interface | Direct lines shown | Ungraded controls | Median tokens | Median numbered lines | Median read, ms | Median build / startup, ms |
|---|---:|---:|---:|---:|---:|---:|
| Git literal | 168 / 168 | 168 | 56 | 3.5 | 21.80 | 0 / 0 |
| CodeGraph Explore | 168 / 168 | 168 | 1,733 | 182 | 12.89 | 988 / 641 |
| ContextVoyage Explore without compilers | 63 / 168 | 168 | 476 | 3 | 1.63 | 388 / 222 |
| ContextVoyage Explore with compilers, four applicable languages only | 84 / 84 | 84 | 541 | 5 | 1.76 | 1,005 / 233 |

In each run, all 1,176 first requests completed. The [grader](../../../benchmarks/benchmark_language_search.py) compared stripped text at the expected path and line after shuffling records with no tool name. The same lines appeared on the repeat. Interface discovery added 485 tokens for CodeGraph, 197 for ContextVoyage or zero for Git. Dynamic fields can change response sizes. The first run is tabulated. The repeat's four compiler languages had a median of 540 tokens.

ContextVoyage showed all 21 positive lines in each of Python, C# and Rust without compilers. Enabling the relevant checkers recovered the **84** Java, TypeScript, JavaScript and Go lines. Use the compiler run in place of the unassisted run for those languages. That gives **147 of 168** in the strongest modes. All 21 Kotlin calls remained unverified. A missing typed link can matter even when a reader can find a name immediately.

### Looking further without changing access

A [post hoc follow-up](../../../benchmarks/benchmark_caller_recovery.py) asked whether a reader can find those lines using retained text without compilers. This uses the **Full** profile on one local index with a 5,210-token tool list. It makes additional calls only for `call_path_unverified`. It searches for the literal name, takes at most four matching chunks and reads up to eight lines from each uncovered match, starting two lines earlier where possible. It checks the returned file digest and path. No expected site is used to select a read.

| Observation across 336 questions | [First run](evidence/recovery.json) | [Repeat with generation checks](evidence/recovery-repeat.json) |
|---|---:|---:|
| Required lines before / after | 63 / 168 | 63 / 168 |
| Questions retried | 273 | 273 |
| Calls added | 819 | 819 |
| Median extra response tokens on a retry | 944 | 946 |
| Median response tokens on all questions before / after | 477.5 / 1,404.5 | 476 / 1,400 |
| Controls with no caller but a comment matching the name | 168 / 168 | 168 / 168 |

All 105 additional positive lines became visible. **Every negative case also returned text.** A caller inference based only on the presence of a match would be wrong on every one of them. On Commerce the first test-file hit is the import on line 1. The indexed file reveals the actual call on line 4. The [recovery guide](../../../architecture/AGENT_CONTEXT.md#inspect-an-unverified-caller) keeps this path manual and explains the profile and source requirements. We did not expand the one-tool profile.

A separate [in-process gateway replay](replay_search_grants.py) checked the same read sequence against three generated Kotlin folders with a maximum grant of two. Removing a folder hid the previous path. Withdrawing direct reads left permitted search hits without excerpts. An old digest failed after an edit. Removing source retention disabled both reads. All [15 audited requests](evidence/recovery-grants.json) reconciled to seven successes, two expected permission denials and six expected unavailable results. No third-folder path or excerpt was returned. The check compares actual matches and generation separately because analysis times change on each read.

Use [the environment and both commands](../../../architecture/CODEGRAPH.md#direct-names-in-eight-languages) for the first-answer and multi-read results. With the language dependencies installed, run the permission controls from the checkout using `python3 reviews/end-to-end/implementation/replay_search_grants.py`. These comparisons measure retrieval only. Choosing a correct edit and correctly declining a change remain separate tests.

### Reducing repeat cost

The [session replay](evidence/session-final.json) sent 19 different Explore questions twice per source policy. It used live stdio for all 76 reads. Every reduced message reconstructed the complete response using only the earlier in-context answer and the new analysis time. Every independent `--brief` answer also reconstructed exactly, including file digests.

| Source policy | Full tokens per round | Brief tokens per round | Session first round | Session repeat | Repeat savings | Two rounds combined |
|---|---:|---:|---:|---:|---:|---:|
| Automatic | 17,371 | 13,057 | 17,504 | 2,079 | 88.03% | 43.63% |
| No source | 13,224 | 10,829 | 13,357 | 2,041 | 84.57% | 41.78% |

The 30% repeat target was met in both modes. A first read cost 0.77% or 1.01% more in session mode. The independent brief view saved 24.83% and 18.11%. Answers still cross the network in full. Previous evidence must remain in the active model context to use a reference. The [client](../../../contextvoyage/explore_session.py) keeps a bounded set of digests, reauthorizes on every read and clears references on errors or unknown version boundaries. [Controls](../../../tests/test_explore_session.py) change grants, source retention, private edits and generations. A client must also reset when it discards or summarizes prior turns.

These savings apply only to the messages prepared by the host. They exclude prompts, model output and later edits. Keep this option explicit unless the full coding-task cost and correctness improve together.

## First use and accessibility

**From homepage to a working answer.** The [two-repository instructions](../../../GUIDE.md#review-two-repositories) start with a deliberately small selection. [The scripted journey](evidence/onboarding.json) found `shipping/listener.py:1`, then `warehouse/release.py:1` after adding the third checkout. Deleting the publisher kept two previous consumers and zero current ones. An invalid edit produced an unknown current count. No client was configured during this exercise.

The [copy check](../../../site/check-first-use.cjs) captures writes to a page-local clipboard and compares both copied guide blocks with the displayed text. The [installation script](../../../benchmarks/benchmark_onboarding.py) checks the entire copy against fixed commands before using argument arrays. No downloaded shell text executes. The browser passes a local wheel to uv in a fresh offline tool directory. Timing includes installation, sample creation, scope selection, doctor and the subscriber lookup. It excludes browser startup, reading, choosing a tool, downloads, the later scope change and human decision time. The original review started the clock after installation.

| Browser journey | Python | Wheel installation, ms | Installation through first subscriber, ms |
|---|---|---:|---:|
| Chrome on macOS | 3.13.7 | 110.79 | 2,224.29 |
| WebKit on macOS | 3.13.7 | 92.80 | 2,240.09 |
| Firefox on Linux | 3.11.2 | 49.04 | 1,084.40 |

Each browser checked 51 pages and 15 diagrams. These are single runs on different interpreters under varying load, so the times are unsuitable for ranking browsers. The [offline exercise](evidence/onboarding.json) also took 2.98 seconds with the 3.13.7 core environment and 6.08 seconds with 3.9.6 outside the browsers. The five-minute human onboarding gate remains open.

### Accessibility and device checks

The first [axe-core 4.10.3 scan](evidence/accessibility.json) found 28 diagram text-alternative failures and 41 scroll regions that could not be reached by keyboard across 51 pages at 360 and 1,366 pixels. Five private states had an unnamed selector. These counts include repeated layouts. The guides now supply diagram titles and descriptions. Keyboard users can reach wide tables and diagrams. A narrow viewport keeps the workspace selector's name.

On the candidate, axe reported **zero violations in 119 checks**. Those cover 102 public page and width combinations, 15 private dashboard or portal states, and two additional widths for the new private comparison. Several results still require manual judgment. Repeated layouts are counted each time.

The scanner could not determine all contrast results. A [separate pixel sample](evidence/contrast.json) found 28 labels below the chosen 4.5 threshold in the graph palette. Darker labels and arrows now have a [browser regression](../../../site/check-map-contrast.cjs). Across 34 follow-up scenes the check sampled 604 public and 34 private text elements. It compared text color and opacity with the captured background at 266,122 pixels that changed when the ink was hidden. The lowest sampled ratio after the change was 4.78. The 48-second tour has a silent video track and a [written walkthrough](../../../site/tour.mjs). The scanner could not determine the caption requirement from the player alone.

The [virtual reader](evidence/speech.json) used Guidepup 0.38.0 at 360 pixels. It identified the correct first link in five states, including removal versus failed parsing and two versus one visible subscribers. At 390 pixels a [touch replay](../../../site/check-touch.cjs) follows a caller citation and exercises map controls. The original zoom buttons measured 30 by 30 pixels. The mobile version now provides at least 44 by 44 pixels. Keyboard checks exercise page zoom, source links, modal dismissal, horizontal scrolling and focus return. These checks do not demonstrate physical-device or screen-reader usability. The [observation plan](pilot.md) keeps those outcomes open.

**Keyboard after a resize.** In a [WebKit reproduction](evidence/keyboard.json) the enlarged diagram had focus for all 16 right-arrow events at 360 pixels. Only nine moved the view. The [page script](../../../site/app.js) now scrolls the focused box by 40 pixels on an unmodified arrow key when space remains in that direction. It preserves modified shortcuts, events from child controls and normal scrolling at the boundary. All 16 attempts moved after the fix. Ten runs of nine widths each in both Chrome and WebKit produced no page errors on the diagram and table resize check. [The browser test](../../../site/check.cjs) exercises a narrow viewport after resizing and checks both directions.

**Reading this report offline.** The first [reader audit](evidence/reader.json) found 17 selected section numbers below the contrast threshold and 44 overflowing code samples without keyboard access. Active and hovered numbers now have darker text. Only tables and code that overflow add a keyboard stop. Both arrow keys and keyboard focus were tested at narrow widths.

Chrome and WebKit each checked 24 sections and the expanded rating controls at 1,366, 390 and 320 pixels. Neither engine reported an automated violation across its 75 views. Axe left the decorative arrows for manual review on each desktop view. The [browser check](../check-reader.cjs) also measures the foreground against the effective background for each navigation label, including hover. The lowest measured ratio was 5.28. It verifies the private branch examples, storage calculator and task comparisons against the saved records. These report checks are separate from the product score.

### Editor continuity

Six [extension tests](../../../editors/vscode/extension.test.js) and two launches of the [real extension host](../../../editors/vscode/extension.host.cjs) exercised VS Code 1.151.1 in disposable profiles. A trusted two-root workspace opened Shipping at line 1 and selected the correct event. An unsaved edit, a digest mismatch and a destination outside the selected root were rejected. The staged report used a different topic from the working file. A missing CLI cleared the result and showed an error.

Earlier host launches stalled while opening the fixture before the extension's review ran. The retained checks use canonical absolute paths and timeouts. The two completed runs passed. This tested the source extension and a scripted selection. It did not test distribution through a marketplace or a user choosing a destination.

## Engineering verification

**Package and rollback.** The candidate retains package version 1.1.84 and index format 35. The [distribution check](../../../scripts/check_dist.py) verifies both archives in a clean build directory. The command-line entry points and installed MCP server were exercised outside the source tree. The [downgrade rehearsal](evidence/upgrade.json) showed that database readability alone cannot establish that extractors have recomputed their facts. A backed-up workspace and a full refresh are part of the [upgrade procedure](../../../GUIDE.md#upgrade-contextvoyage).

The [release benchmark](evidence/release.json) met all six configured targets including 7.216 ms impact p95 on the small fixture, 55 MiB peak reported memory and a 5,966-byte compact response against a 6,000-byte limit. The response has only 34 bytes of margin on this fixture. [Abstention](evidence/abstention.json) recovered 100 services and the [incident benchmark](evidence/incidents.json) matched 23 positive diagnoses and 12 correct abstentions. These checks apply to the specified fixture shapes.

### Test results by environment

The [verification record](evidence/verification.json) contains the common list of 1,337 test identifiers, the omitted cases and reasons for each run, the build input fingerprint and both archive hashes. All six full discoveries produced the same test identifiers. The last row is a focused database rerun of 47 of those tests. No row had a failure or error. Counts overlap.

| Test environment | CPython | Discovered | Passed | Skipped | Seconds |
|---|---|---:|---:|---:|---:|
| macOS · core checkout | 3.9.6 | 1,337 | 880 | 457 | 186.44 |
| macOS · core archive | 3.13.7 | 1,337 | 881 | 456 | 166.57 |
| macOS · expanded with coverage | 3.13.7 | 1,337 | 1,337 | 0 | 529.86 |
| Linux · core archive | 3.9.23 | 1,337 | 876 | 461 | 298.38 |
| Linux · core archive | 3.13.18 | 1,337 | 877 | 460 | 177.78 |
| Linux · archive with CI packages and compilers | 3.13.18 | 1,337 | 1,323 | 14 | 460.31 |
| macOS · hub with PostgreSQL 16 | 3.13.7 | 47 | 47 | 0 | 14.83 |

The core environments omit optional language, compiler, identity and data checks. The expanded Linux run used the extracted source, the CI dependency lock, TypeScript 5.9.3, JDK 21 and Go 1.24.4. It skipped seven checks requiring model or semantic dependencies, two requiring NumPy, one requiring DuckDB, three requiring Helm and one requiring the Docker CLI. The expanded macOS run passed all of these. The Linux containers used arm64 and disabled external networking during tests. These are local runs. The published CI matrix, Pages deployment and registry release require separate verification on a requested push.

### Problems caught during verification

- An intermediate expanded run had five onboarding errors. The CLI-only `--brief` option had reached the tool argument validator. [The dispatcher](../../../contextvoyage/engine.py) now removes the presentation flag from Explore's arguments before validation. The full macOS rerun passed. The independent SDK comparison still sees the same tool inputs.
- A prior Linux test emitted a warning about an open SQLite connection. [The test fixture](../../../tests/test_ticket.py) now closes that connection. The project checks also caught an invalid documentation link before the site was rebuilt.
- The initial source package omitted the changelog and VS Code guide. The [archive check](../../../scripts/check_dist.py) now checks relative links from seven packaged guides against the archive itself. It rejected the earlier archive. The [manifest](../../../MANIFEST.in) now includes the changelog, editor source, instructions and tests. All 180 wheel entries stayed identical. The remaining 15 source links in contributor and architecture material point to CI, site and contributor files that still require the full checkout.
- The macOS Playwright Firefox process exited because it could not find a temporary browser profile, including with a separate persistent test profile. The Firefox result uses a local Linux container with external networking disabled. No macOS Firefox pass is implied.

### Repeating the local checks

Run [the repository checklist](../../../CONTRIBUTING.md) before release. In this checkout the documentation check verified 2,128 references and 45 MCP tool definitions. All nine automation tests passed. The configured Ruff checks passed with 166 files in the format check. The type checker verified 15 selected sources. The site build checked 51 pages and 865 search records. The [offline reader](../review.html#s20) and its separate test scripts stay outside the product site.

### What the Python tests exercised

[Statement coverage](evidence/coverage.json) in the expanded macOS run was **26,999 of 30,091 statements, or 89.72%**. The coverage tool displayed 90% and passed the 80% threshold. Across the 19 package modules with new or modified executable lines, 904 of 947 changed statements executed, or **95.46%**. Both percentages are separate from the weighted assessment. Coverage records which statements ran. It cannot tell whether every alternative or output was checked.

Of the 43 changed statements missed, 12 were in project client setup, including safeguards for modified settings, and seven were in local change review. Some command-line paths run in child processes outside the collected coverage. Independent [installed tests](#clients-and-interfaces) exercise those paths separately. Do not combine their observations with the statement count.

To reproduce this calculation, run the following on the candidate checkout with the original revision available. Use the [expanded test dependencies](../../../CONTRIBUTING.md) and coverage 7.18.0. The [comparison script](coverage_delta.py) includes new Python modules even before they are staged. It excludes deleted lines and all non-package code.

```sh
measure=$(mktemp -d)
export COVERAGE_FILE="$measure/.coverage"
python3 -m coverage run --source=contextvoyage -m unittest discover -v
python3 -m coverage report --fail-under=80
python3 -m coverage json -o "$measure/statements.json"
python3 reviews/end-to-end/implementation/coverage_delta.py "$measure/statements.json" > "$measure/changed.json"
```
