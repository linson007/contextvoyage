# Project updates

## v1.1.88 · Verified callers and private topic comparisons · 3 January 2027

This release includes the changes from both candidates below. The [macOS job](https://github.com/linson007/contextvoyage/actions/runs/53337193601) passed both test suites twice on v1.1.87, but ran out of time before the release benchmarks. It now has 35 minutes to finish the same checks. Neither candidate reached PyPI.

## v1.1.87 · Verified callers and private topic comparisons · 2 January 2027

- [Kotlin analysis](architecture/COMPILER.md#kotlin-jvm-calls) now finds the compiler and standard library together in either the standalone distribution or Homebrew’s `libexec` directory. `doctor` reports missing libraries even when the launcher is on PATH. After fixing the installation, rerun the failed index or refresh. Existing successful indexes require no migration.
- This candidate fixes the [macOS check](https://github.com/linson007/contextvoyage/actions/runs/53332134309) that stopped publication of v1.1.86.

## v1.1.86 · Verified callers and private topic comparisons · 2 January 2027

This candidate was superseded by v1.1.87 before package publication.

- Folder-scoped lookups prepare simpler queries for Python calls, declarations and service owners. Restart readers to use the change. Existing indexes and grants need no migration.
- The [team benchmark](architecture/TEAM.md#verify-a-restricted-subscriber-lookup) can replay scoped subscriber lookups for fixed waves, verify audit counts per subject and renew credentials during long runs.
- The dashboard shows whether the Kotlin compiler ran. The workspace picker and file and search filters wrap on narrow screens to keep their labels legible.
- In the [VS Code development extension](editors/vscode/README.md#find-a-caller-or-subscriber), select a target and run **ContextVoyage: Find Relationship Sites**. It verifies the snapshot and file before opening a line. Reload the extension after updating the CLI.
- [Compare private topic edits with a live release](architecture/ENTERPRISE.md#compare-live-topics-with-private-changes) using `review --live-topics CONFIG`. The CLI checks published subscribers twice, replaces changed Python sites locally and retains prior links for removals. Set `bases` for separate feature branches descended from the same release. A sync that only advances both timestamps keeps the earlier expiry. This requires an upgraded gateway, an explicit server switch and a separate token scope. Leave it off for local reviews and existing offline comparisons.
- Operators can [compact a read-only replica](architecture/OPERATIONS.md#compact-a-read-only-replica) with `publish_index --compact-words`. This trades extra publication and grant preparation time for a smaller search index. Republish without the flag to switch back. Writable indexes need no migration.
- Replica publication rechecks shard generations and settings before copying. If a worker refreshed a shard in between, retry with a stable copy. The previous replica stays in place.
- Filesystem refresh reads each regular file to the end without an extra buffering layer. The default still checks file contents. Link rejection and the opt-in metadata shortcut are unchanged.
- [Kotlin JVM calls](architecture/COMPILER.md#kotlin-jvm-calls) can be verified with `--kotlin` on trusted standalone units. The default still uses syntax only. Upgrade readers before opting in. Rebuild without this option before a downgrade.
- [Exact relationship lines](architecture/AGENT_CONTEXT.md#check-exact-relationship-lines) are available through the optional Explore `sites` argument on CLI and MCP. Python clients can use `SiteForm` to limit the roles and `SiteChoices` to recheck a selection. The shortlist requires a single target and complete, current evidence within the visible snapshot. Upgrade the server before using the new argument. Existing profiles and ordinary questions work as before.
- An editor can [keep protected paths out of the choices](architecture/AGENT_CONTEXT.md#keep-protected-files-out-of-the-choices) with `EditScope`. The host still receives authorized evidence and must check permissions before writing. A `protected_only` result leaves the menu empty. The optional [Python review helper](architecture/AGENT_CONTEXT.md#withhold-a-decision-without-asking-a-model) skips model calls on empty or ambiguous menus and checks the current policy again before returning selected evidence.

## v1.1.85 · Private change reviews and faster indexing · 2 January 2027

- [Local Changes](architecture/ENTERPRISE.md#use-the-private-dashboard) compares HEAD with working or staged files. For approved downloads up to 32 KiB the private dashboard can display authorized published callers alongside the local proposal. The draft omits the downloaded details.
- [Compare published callers with a private proposal](architecture/ENTERPRISE.md#compare-a-private-proposal-with-published-callers) using an expiring, scoped portal download. Upgrade the HTTP gateway and CLI together to opt in. Existing portals keep offline evidence disabled, including [Compose and Helm deployments](architecture/DEPLOYMENTS.md#optional-evidence-downloads). Pin-only exports still work.
- The [quick start](GUIDE.md#quick-start) distinguishes saved lookups, local edits, staged changes and shared reviews. The CLI groups existing commands by task, shows how to change a fixed folder selection and offers a scoped lookup after initialization. Explore recognizes more direct caller questions. The Commerce playground can jump to the first citation.
- [Doctor and Explore](architecture/AGENT_CONTEXT.md#language-coverage) now separate available parsers, compiler analysis, unresolved calls and files outside a citation check. Use `doctor --verify-caller` to check a known site. Perform a [full refresh](GUIDE.md#upgrade-contextvoyage) after upgrading for SQL columns named `zone` and [C# static helper links](architecture/INJECTION.md#c-sharp-static-calls). C# lookup now accounts for pattern variables, escaped identifier spellings and competing overloads. The [TypeScript setup](GUIDE.md#resolve-typescript-calls-across-files) now covers installed packages and symlinked directories. The physical index format is unchanged.
- [Standalone indexing](GUIDE.md#index-local-repositories) can report per-stage timings. A new filesystem index builds its search lookup once after loading the files. Refresh avoids redundant path work and can reuse joins when a plain Python edit leaves all graph inputs unchanged.
- [Managed refresh](GUIDE.md#select-a-workspace) checks saved files during discovery in large workspaces. Only new, changed or unverified files need parser work. A selective refresh still leaves other repositories and their history untouched.
- [Project connections](architecture/AGENT_CONTEXT.md#check-a-project-after-reloading) can verify each generated MCP profile locally and remove matching entries without deleting the index. Recognized bundled skills can be upgraded. Stateful Python clients can opt into [shorter repeated answers](architecture/AGENT_CONTEXT.md#reduce-repeated-answers-in-a-stateful-client) after a fresh authorized read.
- The [VS Code extension](editors/vscode/README.md) opens a selected current citation after checking the workspace path, saved content and line. An empty result displays its own review scope and limitations. The source archive now includes the extension, its instructions and tests, and this changelog.
- Private [team reviews](GUIDE.md) now include release pin mismatches in the advisory decision and snapshot limitations. Recreate existing drafts to see the updated summary. Saved indexes and baseline downloads remain compatible.
- Corrected both historical package paths in the [CodeGraph replay](architecture/CODEGRAPH.md#reproduce-the-study).
- The [eight-language comparison](architecture/CODEGRAPH.md#direct-names-in-eight-languages) covers direct calls by name and the cost of follow-up reads. The [caller guide](architecture/AGENT_CONTEXT.md#inspect-an-unverified-caller) demonstrates how to distinguish an import from a call while staying within the selected scope.
- The [MCP gateway](GATEWAY.md#limit-tools-and-check-service-health) now counts responses withheld during an audit failure as `audit_unavailable`. Update monitoring after restart. New [recovery and refresh checks](architecture/READINESS.md#compare-refresh-and-storage) use disposable fixtures and leave saved deployments unchanged.
- [Explore](architecture/AGENT_CONTEXT.md#ask-and-verify) supports an optional CLI `--brief` view with direct path and line citations. The [Museum comparison](architecture/CODEGRAPH.md#museum-first-answers) reports first-answer coverage and cost separately from coding outcomes. The [optional client studies](CONTRIBUTING.md#score-coding-tasks-locally) isolate the generated project server from background plugin downloads. Regular client settings stay unchanged.
- Python hosts can [show relationship lines](architecture/AGENT_CONTEXT.md#focus-a-model-on-relationship-lines) with references back to the fresh Explore response. Keep the full answer for edit decisions. A local model missed more tasks with the shorter view.
- Documentation diagrams have accessible titles and descriptions. Keyboard users can scroll wide tables and enlarged diagrams with the arrow keys. Keyboard stops follow the available space after a resize. Focused content responds to arrow keys in WebKit while links, shortcuts and page scrolling at the edges keep their usual behavior. The phone layout keeps the workspace selector's accessible name. In WebKit, closing a Connections picker with Escape returns focus to its button and the Commerce review supports arrow keys after a click. The dependency map uses darker labels and arrows. Zoom controls have larger touch targets on phones and tablets.

## v1.1.84 · Agent playground · 1 January 2027

- The homepage leads with **Try the agent demo** and **Get started**. The four task shortcuts open the matching terminal examples. The [video walkthrough](https://linson007.github.io/contextvoyage/how-it-works.html) remains available by direct link or search.
- **Live demo** now opens the [agent playground](https://linson007.github.io/contextvoyage/playground.html). Replay all six walkthrough chapters, plus column impact, batch exports and a topic rename. Switch between CLI and MCP, change the index scope and compare a removed publisher with a parse error. The Teams dashboard, Enterprise dashboard and review portal remain available in the demo tabs. [Run the examples locally](architecture/AGENT_CONTEXT.md#replay-an-agent-lookup).

## v1.1.83 · Five capabilities in the architecture diagram · 1 January 2027

- The [architecture diagram](architecture/SYSTEM.md#five-capabilities-served-to-agents-through-cli-and-mcp) shows specialized analysis alongside lexical search, the symbol graph, contracts and semantic search. It also shows CLI and MCP access and how query hosts sync PostgreSQL publications into SQLite.

## v1.1.81 · CLI skills for coding agents · 1 January 2027

- [Install the ContextVoyage skill](architecture/AGENT_CONTEXT.md#install-the-cli-skill) for Codex, Claude Code or Cursor with `ctxv connect codex --skill`. Use `--both` to include MCP. Upgrade the CLI to get the bundled instructions. Existing indexes and MCP entries need no migration.

## v1.1.80 · Simpler homepage · 1 January 2027

- Open [Teams and Enterprise](architecture/PRODUCTS.md) from **Deployments** in the main menu. The homepage no longer repeats the comparison under Explore.

## v1.1.79 · Compare Teams and Enterprise · 1 January 2027

- [Compare local and cloud deployments](architecture/PRODUCTS.md#where-to-run-enterprise) and open the setup guide for native Enterprise, Docker Compose or Kubernetes. The comparison now keeps setup instructions, the Commerce walkthrough and pilot limits in expandable sections. No installation or index changes are required.

## v1.1.78 · Run Enterprise locally or in the cloud · 1 January 2027

- Choose native setup, [Docker Compose on one computer or Helm on Kubernetes](architecture/DEPLOYMENTS.md). The default local workflow still needs only the core CLI and Git. Follow the [ContextVoyage upgrade steps](GUIDE.md#upgrade-contextvoyage) first when moving from an older package.
- [Publish selected local revisions](architecture/DEPLOYMENTS.md#publish-from-local-git) or [move an organization and its release history](architecture/DEPLOYMENTS.md#move-an-enterprise-installation). Rebuild and verify the graph before cutover. Transfer files require private handling and a separately trusted digest.
- Rebuild the shared image before upgrading the chart. Check [ingest readiness and graph age](architecture/DEPLOYMENTS.md#check-readiness-and-recovery). Keep one query replica for directory or review writes and back up its state alongside PostgreSQL.

## ContextVoyage package and repository · 1 January 2027

- The Python package, Helm chart, service manifests, configuration paths, access scopes and published site now use the ContextVoyage name. [Upgrade clients and rebuild indexes](GUIDE.md#upgrade-contextvoyage) before restarting shared services.

## v1.1.74 · ContextVoyage rename · 1 January 2027

- The distribution and CLI are now `contextvoyage`. The old console commands are removed. Follow the [installation and migration steps](GUIDE.md#upgrade-contextvoyage) before restarting clients.
- The MCP server is now `contextvoyage` and its Explore tool is `contextvoyage_explore`. Update explicit tool allowlists. Existing index paths, file formats, authorization scopes and optional extras are unchanged.

## v1.1.73 · Try Explore from the homepage · 31 December 2026

- Copy the Explore setup prompt from the [homepage](https://linson007.github.io/contextvoyage/) and follow the [Commerce caller example](https://linson007.github.io/contextvoyage/how-it-works.html#ask-an-agent) from a question to a test and its cited line. The video and text use the same checked MCP answer.
- [Architecture](architecture/SYSTEM.md#how-agents-use-context) explains when to ask `contextvoyage_explore` and when to use a change review. This update changes the guides and site only. Existing client profiles, permissions and indexes stay the same.

## v1.1.72 · Documentation and agent setup · 31 December 2026

- [Get started](GUIDE.md) with the Commerce sample, your own repositories or a coding agent. Find daily workflows in the sidebar and [choose a setup prompt](https://linson007.github.io/contextvoyage/setup.html) for Explore, Review, Compact or Full. Existing client settings and indexes need no changes.
- Find code, trace dependencies and plan a change in [Everyday workflows](GUIDE.md#find-code). The Docs sidebar highlights the selected workflow.
- [Agent evaluation](architecture/SHADOW.md) separates retrieval, repairs, review decisions and incident replay. [Accuracy and limitations](architecture/ACCURACY.md) links results to their evaluation conditions.
- The [homepage](https://linson007.github.io/contextvoyage/) introduces ContextVoyage as a local-first context engine for developers and coding agents. The homepage no longer displays the interactive event map. [Explore the sample dependencies](https://linson007.github.io/contextvoyage/dashboard.html?view=map) or follow sample questions to code search, dependency maps, change reviews and incident investigation.
- The [48-second tour](https://linson007.github.io/contextvoyage/how-it-works.html) now follows an order cancellation from its API handler to a change review, investigates a separate staging timeout and shows how a coding agent checks evidence.
- **Architecture** replaces **Install** in the main menu. The homepage still links to [installation instructions](GUIDE.md#install-it-yourself).
- [Architecture](architecture/SYSTEM.md) now follows a question from indexing through retrieval and verification. The [developer reference](architecture/DEVELOPER.md) holds the SQLite tables, source map and detailed diagrams. Spring, batch and framework internals live in their respective guides.
- The [system design guide](architecture/SYSTEM.md) maps agent tools to four ways of querying the index. Examples explain when BM25, syntax trees, SCIP, service contracts and hybrid retrieval help and what the agent still needs to verify. No upgrade is required.

## v1.1.71 · Explore coding questions in one call · 31 December 2026

- Ask [Explore](architecture/AGENT_CONTEXT.md) about a caller, a path, a behavior or a contract. Check line citations, owners, suggested tests, source windows, analysis gaps and the snapshot generation. Use `contextvoyage explore`, `serve --explore` or Full MCP. Existing Compact and Review profiles keep their tool sets.
- Follow previously missed compiler targets, mixed TypeScript and JavaScript imports, selected Python and C# methods and inferred Rust links. Inspect the module, generated stub and registration behind Go gRPC links. See the [CodeGraph comparison](architecture/CODEGRAPH.md) for measured results and outstanding gaps.
- Save TypeScript and Go compiler choices during local setup and [refresh on edits](architecture/AGENT_CONTEXT.md#refresh-during-an-edit) with `--watch --watch-interval 2`. Managed local answers withhold excerpts if cited files have changed or cannot be verified.
- [Upgrade readers first](architecture/AGENT_CONTEXT.md#upgrade-and-roll-back). Review [gateway grants](GATEWAY.md#limit-tools-and-check-service-health) and [source retention](SECURITY.md#method-retrieval). Folder-only grants include the new tool. Excerpts require `file_at` on the gateway. Install the updated language extra for Rust, refresh with the intended flags, renew imports and republish snapshots. Restricted reads omit older gRPC links without supporting citations. Index format 35 and the chart version are unchanged.

## v1.1.70 · Directory screenshots in the Commerce guide · 31 December 2026

- The [read-only Enterprise demo](https://linson007.github.io/contextvoyage/enterprise-dashboard.html?view=directory) now links to [screenshots of the private dashboard](architecture/ORGANIZATION.md#remove-ownership-or-delete-a-registration). See how to remove one assignment, delete a team or retire a repository registration. No migration is required.

## v1.1.69 · Directory deletion controls · 31 December 2026

- Administrators can choose **Delete team** on a team row. The local operator can choose **Delete registration** on a registered repository row. [Review what deletion retains](architecture/ORGANIZATION.md#remove-ownership-or-delete-a-registration). Restart the dashboard and reload the page after upgrading. Permissions and saved indexes are unchanged.

## v1.1.68 · Trace configured batch jobs and schema-qualified migrations · 31 December 2026

- [Check a Spring Batch job name](architecture/BATCHES.md#check-a-configured-job-name) against its property citation in the dashboard, CLI or Full MCP. A unique setting can label an unnamed job without changing its graph ID or trigger. Explicit XML parents can resolve to a unique sibling module under the same top-level folder and source set.
- [Review SQL migrations](architecture/DATABASE.md#sql-coverage) that set a single literal `search_path`. Later table declarations, alterations, indexes and foreign keys in that file use the schema for unqualified table names.
- Upgrade readers and publishers, refresh indexes with the original flags, renew optional imports, republish shared snapshots and restart readers. Check [folder grants](GATEWAY.md) and [retained job names](SECURITY.md#batch-and-export-evidence) before sharing. Index format 35, tool permissions and optional dependencies are unchanged.

## v1.1.67 · Follow a Python call from source to an MCP review · 31 December 2026

- [Watch how ContextVoyage works](https://linson007.github.io/contextvoyage/how-it-works.html) in 48 seconds or read the six steps. Follow a cancellation event from source code to an MCP review. The homepage groups additional demos, deployments and guides under Explore ContextVoyage. No index refresh or setup changes are needed.

## v1.1.66 · Explore change impact across repositories · 30 December 2026

- The homepage introduces local change reviews for developers and coding agents. Try removing an event publisher to see which teams still need to check their consumers. A separate comparison covers ContextVoyage and Sourcegraph workflows. No index refresh or configuration changes are needed.

## v1.1.65 · Trace Spring Batch jobs and file exchanges · 30 December 2026

- [Browse a warehouse export](https://linson007.github.io/contextvoyage/dashboard.html?view=batches) or [run the XML and Java example](architecture/BATCHES.md). Follow launchers, schedules, steps, readers and writers. Use `list_batches` from the CLI or Full MCP and `dependency_map --kind artifact` to locate importers. Supplied run records remain separate from static evidence.
- Review literal schedule and file changes, ordered fields and former readers. Relevant unresolved batch links now flag incomplete consumer evidence under the [coverage gate](architecture/ENTERPRISE.md#choose-pr-gate-checks). Upgrade publishers and readers, refresh with the original flags, republish signed bundles or replicas and restart readers. Review file locations and [gateway grants](GATEWAY.md) before sharing. The index format and optional dependencies are unchanged.

## v1.1.64 · Review database columns and MyBatis mappings · 30 December 2026

- [Inspect a table or column](architecture/DATABASE.md) in the dashboard, CLI or full MCP profile. Follow keys, SQL operations, MyBatis statements and ORM properties to source. [Try the Commerce example](https://linson007.github.io/contextvoyage/dashboard.html?view=database).
- Review column removals, type changes and explicit migration operations. `simulate_proposal remove_column` focuses on the chosen column. Table references and possible uses remain separate. Java table annotations now describe mappings without implying a write.
- Refresh the complete index with the same flags on format 35, renew compiler imports, republish and sync with matching binaries. Review [gateway permissions](GATEWAY.md#limit-tools-and-check-service-health) and restart readers. SQL, mapper XML, Python and Prisma require no additional packages. Java, TypeScript and C# reuse the language extra.

## v1.1.63 · Review an event removal and choose an MCP profile · 30 December 2026

- [Try the Commerce review](https://linson007.github.io/contextvoyage/dashboard.html?view=review) or [run it locally](GUIDE.md#review-two-repositories). Compare former subscribers with current links, then follow the release through publication and owner review.
- [Filter the MCP reference](https://linson007.github.io/contextvoyage/tools.html) by profile. Find setup commands, privacy guidance and CI checks in site search. [Check compiler scope before upgrades](architecture/READINESS.md#upgrade-and-rollback). This documentation and sample update requires no index refresh, permissions change or new dependencies.

## v1.1.62 · Resolve ordered Spring profiles and replay Java changes · 30 December 2026

- [Rounds 21–40](architecture/SHADOW.md#rounds-21-through-40) add Java member hints, approved optional Spring imports, batched incident scans, review verification, Java release checks and full-index recovery. Empty scoped semantic searches now avoid model work.
- [Rounds 11–20](architecture/SHADOW.md#rounds-11-through-20) cover Java string parsing and method ranking, incident timing, seven repair trials, review holdouts, duplicate JARs, cache memory and recovery. Refresh using the original flags, renew compiler exports and republish shared snapshots. Restart readers to activate the gateway change. No index format change.
- [Five more evaluations](architecture/SHADOW.md#additional-validation-rounds) cover Java filenames, alert thresholds, UTF-16 XML, five new repairs and constrained caches. Refresh with the same flags to pick up XML changes, then republish shared snapshots and restart readers. Review newly readable XML before publication.
- [Five follow-up evaluations](architecture/SHADOW.md#five-follow-up-evaluations) cover bare calls, acronym lookup, MCP-driven repair, incident scans without timestamps, runtime Spring checks and vector stability. Rebuild source embeddings on the next semantic refresh. The indexer now batches chunks by file. Java compatibility accepts repeatable `--dependency` JARs. Review proposals account for missing votes.
- Select [multiple active profiles](architecture/SPRING.md#ordered-profiles) for configuration and Java bean analysis. Refresh and republish when changing the list or its order. The extractor changed. Refresh with the original flags, renew compiler imports, republish shared snapshots and restart readers. Review [pinned property imports](architecture/SPRING.md#import-a-pinned-properties-file) before opting in. No index format or grant change.
- Group Spring profile conditions with parentheses. Planned prose lookup now considers explicit class members. Compare [paired repairs and incident windows](architecture/SHADOW.md#additional-open-source-evaluations), compile consumers selected by exact SCIP symbol and test content overlays. The [gateway vector cache](GATEWAY.md#optional-semantic-cache) is opt-in and requires a gateway restart.
- Planned lookup tries joined words in weak queries. [Inspect public evaluation results](architecture/SHADOW.md#additional-open-source-evaluations) for repairs, RCA, DTO checks, MCP selection, concurrent views and semantic search. [Draft review policy changes](architecture/SHADOW.md#review-policy-proposals) from explicit labels. DuckDB is optional for the RCA replay only.
- [Replay 30 public Java changes](architecture/SHADOW.md#open-source-java-replay) and verify incremental snapshots. The [outcome scorer](architecture/SHADOW.md#compare-agent-outcomes) also accepts five matched agent conditions.

## v1.1.61 · Compare cancellation evidence · 30 December 2026

- [Compare cancellation evidence](https://linson007.github.io/contextvoyage/compare.html#demo) starting with ContextVoyage and its optional TypeScript compiler. The five-repository replay separates link coverage from the extra citations supplied by external tools. The application defaults and saved indexes are unchanged.
- Preserve the Python index refresh result format. The CLI and `index_status` still report compiler scope.

## v1.1.60 · Choose compiler scope · 30 December 2026

- [Resolve calls across a Git checkout](architecture/COMPILER.md#choose-a-compiler-scope) automatically on fresh compiler indexes. Existing indexes keep folder isolation. Upgrade readers first and use `--compiler-scope restricted` for folder grants. No new dependencies or index format changes are required.
- [Compare folder-isolated and repository-wide analysis](architecture/ACCURACY.md#public-scip-replay). Direct checkout indexing reproduced 99.48% F1 across seven public projects.

## v1.1.59 · Compare tools by task · 30 December 2026

- [Compare ContextVoyage, Graphify and Repowise](https://linson007.github.io/contextvoyage/compare.html) for exploration, change review and incident investigation. Switch between precision, recall and F1 to see how workspace layout affects seven projects. No index or deployment changes are needed.

## v1.1.58 · Plan multi-part method lookups and compare retrieval · 30 December 2026

- Try [planned method lookup](architecture/CONTEXT.md#plan-a-multi-part-lookup) in the CLI or full and compact MCP. Check which clauses have evidence and which were omitted. Existing context lookup stays available. Restart clients and readers for the new option. Existing code indexes, permissions and dependencies remain valid.
- [Replay the planner](architecture/SHADOW.md#evaluate-planned-lookup) against 60 pinned questions and upstream test names. Compare feasible hits, rank, recall, response size and latency. Separate unavailable labels from negative controls.

## v1.1.57 · Resolve more compiler calls across packages · 30 December 2026

- [Trace TypeScript path aliases, Go generic receivers and Java test calls](architecture/COMPILER.md). The parser also accepts immediately invoked arrow functions in TypeScript decorators. Refresh with the original flags, renew optional imports and republish shared snapshots. The index format, grants and installation dependencies are unchanged.
- [Review both layouts in the public replay](architecture/ACCURACY.md#public-scip-replay) on the same 42,963 targets.

## v1.1.56 · Rank write handlers for action and validation questions · 30 December 2026

- [Find write handlers](architecture/CONTEXT.md#find-write-handlers-from-a-question) and check same-file helper mentions. [Compare the development and held-out replays](architecture/SHADOW.md#write-handler-ranking). Shorter compact MCP descriptions keep the tool list within 6,000 bytes. Existing code indexes work without a refresh.

## v1.1.55 · Replay public SCIP call benchmarks · 30 December 2026

- [Compare 42,963 call targets](architecture/ACCURACY.md#public-scip-replay) across seven pinned Java, TypeScript and Go projects. Replay the original labels locally or in the dedicated CI workflow. This benchmark needs no index migration or deployment change.
- [Compiler analysis](architecture/COMPILER.md) now includes Go test callers, scoped TypeScript source packages and recursive Java, TypeScript and Go calls. Refresh using the original compiler flags, renew optional imports and republish shared indexes. Existing permissions and index formats remain valid.

## v1.1.54 · Trace configured topics and measure agent outcomes · 30 December 2026

- Ask [who consumes a Kafka topic](architecture/CONTEXT.md#retrieve-method-context) in ordinary language. Inspect the listener and the visible configuration together. Spring profile selection now handles simple lists and alternatives. Partial topic segments stay unresolved.
- Inspect [supported failures](architecture/INVESTIGATION.md#guided-investigation) across branches. [Compare agent outcomes](architecture/SHADOW.md#compare-agent-outcomes) with paired trials. Shadow review feedback now follows language-specific rules.
- Refresh with the original index flags, repeat optional imports, rebuild comparison indexes, republish shared copies and restart readers. The extractor changed. Format 35, permissions and dependencies are unchanged.

## v1.1.53 · Find methods and their dependencies from a question · 30 December 2026

- Ask [`locate_code` for method context](architecture/CONTEXT.md#retrieve-method-context) in the CLI or full and compact MCP. Verify ranked declarations, callers and contracts with digest-bound citations. [Compare retrieval strategies](architecture/SHADOW.md#compare-method-retrieval) against exact method locations.
- Refresh indexes using `--region-chunks` with their original flags to rebuild enriched headers. Renew optional imports, republish shared copies and restart readers and clients. Review [existing tool grants](GATEWAY.md#method-context-permissions). No new dependency or index format is required.

## v1.1.52 · Compare Java, TypeScript and Go calls with SCIP · 30 December 2026

- [Measure call targets](architecture/ACCURACY.md#scip-call-accuracy) against a revision-bound export. The benchmark reports precision, recall, F1 and coverage for comparable lines.
- [Import direct calls](architecture/CONTEXT.md#refresh-compiler-exports-with-git) from TypeScript, TSX and Go alongside Java. Refresh with `--git --code`, the language grammars and the manifest. Repeat manual imports and republish shared snapshots. Existing databases, grants and MCP inputs remain compatible.

## v1.1.51 · Trace service routes and Kafka topics across modules · 29 December 2026

- Follow [TypeScript base paths, Spring configuration and Kafka headers](architecture/ENTERPRISE.md#check-inferred-links). Connections shows the handler’s parameter names when its citations agree.
- Review up to 40 consumer and provider pairs across filtered pages in the [dependency map](GUIDE.md). Use [organization service declarations and team assignments](architecture/ORGANIZATION.md#apply-directory-settings) without editing each repository.
- Run a full `contextvoyage refresh` with your existing language options, reindex worker repositories, rebuild both comparison indexes and republish replicas. Restart readers. No schema migration, new dependencies, gateway grants or MCP inputs are required.

## v1.1.50 · Follow C# helper calls inside generic classes · 29 December 2026

- Resolve [static helper calls](architecture/INJECTION.md#c-sharp-static-calls) from generic callers and namespace-relative imports. Competing declarations, type parameter shadows and ambiguous overloads can still suppress a link.
- On [FluentValidation](architecture/ACCURACY.md#fluentvalidation-call-comparison), 1.1.49 missed all 13 selected calls. The replay found ten and left three overloads unresolved. Both runs left 103 controls unlinked.
- Refresh existing workspaces with the language extra, rebuild both comparison indexes and republish replicas. No new dependencies, database migration, gateway grants or MCP inputs are needed.

## v1.1.49 · Model Spring conditions and trace C# calls and transaction saves · 29 December 2026

- Opt into [closed-world Spring analysis](architecture/SPRING.md#spring-closed-world) when all relevant registrations and switches are known. The [runtime replay](architecture/ACCURACY.md#spring-closed-world-replay) matched 15/15 active observations and left 13 inactive controls unselected, without a factory inventory. The default remains conservative.
- Follow [C# static calls](architecture/INJECTION.md#c-sharp-static-calls), including optional parameters and constructor callers. Review [four projects alongside Repowise](architecture/ACCURACY.md#cross-file-call-comparison), including the original Serilog misses. Narrow parser retries preserve source positions for a Java quote escape and C# LINQ queries.
- Inspect [transaction save citations, branch alternatives and literal SQL operations](architecture/INJECTION.md#transaction-saves-and-sql). A queued event still needs delivery verification.
- Review [array element changes](architecture/ACCURACY.md#cross-language-event-contracts) against visible consumer reads and check [Avro numeric promotion](architecture/ACCURACY.md#schema-compatibility) in both reader directions. External compatibility checks still apply.
- Run a full index refresh with the existing language extra and selected compiler switches. Rebuild both sides of reviews with the same options, republish private replicas and restart readers. No new dependencies, index migration, permission changes or MCP arguments are required.

## v1.1.48 · Check Spring factory registrations and trace typed .NET events · 29 December 2026

- Follow a straight constructor assignment through a direct Spring factory. Optionally supply a [source-pinned factory inventory](architecture/SPRING.md#spring-factory-inventory) to standalone index or sync. CLI, MCP evidence and the private dashboard identify assisted selections.
- Compare [the same eight Spring configurations](architecture/ACCURACY.md#spring-factory-inventory-replay) with and without registration metadata. Source and switches matched 10/15 active observations. Registration assistance matched 15/15. Both left all 13 inactive controls unselected.
- Find [C# typed event contracts and EF Core mappings](architecture/INJECTION.md#typed-events-and-table-mappings). Check the [eShop replay](architecture/ACCURACY.md#eshop-event-and-table-checks) and the [FastAPI comparison with Repowise](architecture/ACCURACY.md#fastapi-call-comparison).
- Allow both CI platforms 20 minutes for the test suites and release benchmarks. All existing checks still apply.
- Run a full refresh with the language extra, rebuild comparison indexes under the same settings, republish private replicas and restart readers. The saved index format, gateway grants and MCP input schema are unchanged.

## v1.1.47 · Trace ASP.NET Core routes across services · 29 December 2026

- Follow [controller and Minimal API routes](architecture/INJECTION.md#aspnet-core-routes) to their callers. Inspect both source locations when a naming convention transforms route tokens.
- Check [Spring provider declarations](architecture/ACCURACY.md#spring-profiles-and-feature-switches) against the actual factory class and method. Two previously unresolved health checks shared a mislabeled factory. The correction leaves the published counts unchanged.
- Trace [typed C# HTTP requests](architecture/INJECTION.md#typed-httpclient-and-aspire) through client setup and Aspire resources. Check the [four eShop source cases](architecture/ACCURACY.md#typed-http-client-checks) separately from the runtime study.
- Compare [35 registrations in two running eShopOnWeb apps](architecture/ACCURACY.md#aspnet-route-validation), including the intermediate attempt that led to 25 incorrect URLs.
- Upgrade the language extra and run a full `contextvoyage refresh`. Rebuild comparison indexes, republish private replicas and restart readers. The CLI, MCP schema, saved index format and gateway grants are unchanged.

## v1.1.46 · Check dependency choices in running applications · 29 December 2026

The report records the 1.1.45 build. Python 3.9 caught an assertion that treated a missing count and an explicit zero differently. That build did not publish. This release corrects the test and preserves the original measurements.

- Compare [FastAPI, NestJS and .NET injection and eight Spring server configurations](architecture/ACCURACY.md#application-container-validation) with the static graph. The opt-in Docker study preserves the first results and five unresolved active cases.
- Follow [composed property conditions and direct configuration imports](architecture/SPRING.md#composed-property-conditions). This removed two provider suggestions for disabled task controllers and recovered two active bindings in Data Flow.
- Run a full Java refresh, rebuild comparison indexes using the same settings and republish private replicas. Restart readers after upgrading. The CLI, MCP schema, permissions and index format are unchanged. Docker is needed only to repeat the study.

## v1.1.44 · Inspect Enterprise coverage and queue matching repositories · 29 December 2026

- Open [directory counts](architecture/ORGANIZATION.md#inspect-coverage-and-queue-selected-jobs) to inspect the matching repositories. Return from dependency maps with the directory tab and filters intact.
- **Queue matching** applies to eligible repositories across all filtered pages. Review the count and targets before confirming. Job updates preserve filters and recover from interrupted reads. Changing Git providers clears previous import choices.
- Keep the first team or service, direction and relationship when opening the map from Connections. Keyboard focus stays on the selected directory tab.
- [Enterprise review](GUIDE.md#explore-the-dashboards) keeps draft edits during policy refreshes and flags matched revisions with unknown analysis. Restart the dashboard or portal after upgrading. No index migration or permission changes are required.

## v1.1.43 · Resume Enterprise indexing · 29 December 2026

- Plain `contextvoyage web` resumes local Git indexing when browser setup has saved an approved checkout parent. **Teams & repositories → Indexing** explains when jobs are waiting for a worker. For an existing local setup, [enable Git discovery and indexing again once](architecture/ORGANIZATION.md#resume-queued-indexing) to save the approval and process the existing queue.

## v1.1.42 · Follow injected dependencies across four frameworks · 29 December 2026

- Trace [FastAPI, NestJS and .NET dependencies](architecture/INJECTION.md) through `injects` links in CLI, MCP and private dashboards. Inspect the provider and registration. Check the [five source examples](architecture/ACCURACY.md#framework-source-checks).
- Follow constructor calls and explicitly enabled configuration properties in Spring Boot. The [runtime study](architecture/ACCURACY.md#spring-runtime-validation) compares bean choices against two running open-source applications and preserves the original misses.
- Upgrade the language extra for C# and run a full refresh. Review source retention before sharing C# indexes. Republish private replicas and restart readers. Nested grants omit framework links. No index format, chart version or gateway permission changes.

## v1.1.41 · Follow Enterprise dashboard counts to matching records · 29 December 2026

- Open [Organization](GUIDE.md#explore-the-dashboards) counts to see the matching repositories or release evidence. Switching teams clears filters from the previous team. Back and Forward restore recent section selections in the same tab.
- Distinguish missing inventory, unavailable services and empty results. Search still shows matches when one source fails. The mobile menu groups pages by task.
- Reuse the most recent team inventory within a private read snapshot and request trace details and agent settings only where needed. Restart the dashboard after upgrading. Existing indexes and permissions are unchanged.

## v1.1.40 · Trace Spring injection from Java calls · 28 December 2026

- Inspect [Spring bean choices](architecture/SPRING.md) in the dashboard, CLI and MCP. Follow the injection and provider citations, check the reason for a match and see when a factory makes a runtime choice. The existing call graph retains other possible implementations.
- Select a profile and supply explicit nonsecret property values to standalone Java indexing and Git sync. Keep property files outside the workspace. [Mall, JHipster and Shopizer](architecture/ACCURACY.md#spring-injection-validation) provide 17 pinned examples.
- Run a full Java refresh after upgrading. Regenerate both sides of comparisons with matching settings, republish private indexes and restart readers. Nested grants omit Spring decisions. No change to the index format, chart version, permissions or required dependencies.

## v1.1.39 · Reopen the Enterprise dashboard · 28 December 2026

- Plain `contextvoyage web` reopens a saved [Enterprise organization](architecture/ORGANIZATION.md#reopen-the-enterprise-dashboard) under the selected dashboard home. Use a project path or `--workspace` to open Teams directly. Restart the dashboard after upgrading and continue with the existing organization and indexes.

## v1.1.38 · Plan changes from tickets · 28 December 2026

- [Review a pasted ticket](GUIDE.md#plan-a-change-from-a-ticket), preview topic renames, inspect candidate Python guards and export private reports from the CLI or the new **Change Planner** dashboard page. Restart the dashboard after upgrading. The public Commerce demo offers three read-only scenarios. Existing indexes work. Guard inspection requires retained source.
- [Compare Python calls in NetBox](architecture/ACCURACY.md#netbox-call-comparison) using the same labeled sites for ContextVoyage, Repowise and Graphify.

## v1.1.37 · Explain Java receivers and follow exported dependencies · 28 December 2026

- Java call details now suggest an implementation from local construction, consistent arguments or an array initializer. The dashboard, CLI and MCP retain the [full set of possible targets](architecture/COMPILER.md#java-method-resolution). Nested grants omit the suggestion. Impact traversal stays unchanged.
- Use the [offline planner](architecture/COMPILER.md#follow-transitive-dependencies) with `--transitive` to inspect compile dependency paths in Maven and Gradle. Supply `--poms` for separately verified external descriptors. Direct planning remains the default.
- The [five-project study](architecture/ACCURACY.md#java-receivers-and-module-visibility) preserves the first run and replay. Fixed indexing of XML declaring ISO-8859-1 and a Kotlin grammar failure on parenthesized suspend functions. The [OPAL development replay](architecture/ACCURACY.md#java-dispatch-validation) now matches all 13 selected sites.
- Review source retention for newly readable XML. Refresh indexes in full, rebuild both sides of comparisons with matching plans, republish shared indexes and restart readers. Regenerate plans to opt in to expanded visibility. Existing manifests remain valid. No change to index format, chart version, permissions or required dependencies.

## v1.1.36 · Shorter README · 28 December 2026

- The [full user guide](GUIDE.md) now holds the detailed workflows and MCP input table. Published guide URLs are unchanged.

## v1.1.35 · Preserve Gradle links on minimal Python installations · 28 December 2026

- [Gradle planning](architecture/COMPILER.md#plan-java-dependencies) reports an unavailable TOML parser and keeps literal dependencies. Use Python 3.11+ or install `tomli` on earlier Python versions for version catalog aliases. No new required package or index migration.
- This release includes the changes listed below. The minimal Python 3.9 check held back publication of v1.1.34.

## v1.1.34 · Explain Java calls and relationship evidence · 28 December 2026

- [Plan Java dependencies](architecture/COMPILER.md#plan-java-dependencies) offline from a local Maven reactor or Gradle build and an optional trusted artifact inventory. Direct source links respect module direction and top-level boundaries. Existing manifests still work.
- Library calls retain qualifying and declaring types. The [bytecode replay](architecture/ACCURACY.md#inherited-calls-in-v1134) matched all 68 previously sampled calls and kept all 30 JDK controls clear. [Java dispatch validation](architecture/ACCURACY.md#java-dispatch-validation) records the initial and corrected results against OPAL JCG. A separate tool prepares and reconciles independent reviews of 98 library study sites.
- [Evidence scores](architecture/CONTEXT.md#relationship-confidence) explain links and paths in the dashboard, CLI and MCP. Git indexes with source retention can surface repeated issue keys across repositories in `file_history`.
- Run a full refresh, requery saved Java library targets, regenerate any build plans for the chosen revision and restart readers. Rebuild both sides of comparisons with matching settings and republish shared indexes. No change to the index format, Helm chart version, permissions or required dependencies.

## v1.1.33 · Trace Java calls into pinned libraries · 28 December 2026

- [Java library analysis](architecture/COMPILER.md#java-library-calls) links calls to the declaring type, JVM method signature and archive digest. Choose a trusted classpath per source set. Library calls stay out of hub exports.
- [Maven extraction](architecture/COMPILER.md#maven-declarations) follows local POM properties and managed versions. Optional JAR dependencies now have a separate relation. The [Repowise comparison](architecture/PROVIDERS.md#how-repowise-builds-relationships) describes how each system uses this evidence.
- The [published bytecode study](architecture/ACCURACY.md#published-bytecode-validation) records the first complete evaluation and a replay after correcting multiline citations. Results include the remaining disagreements.
- Run `contextvoyage refresh` in full before editing, rebuild comparison snapshots with matching inputs and republish shared indexes. Restart readers. The index format, Helm chart version, permissions and required dependencies are unchanged.

## v1.1.32 · Search teams and services in Connections · 28 December 2026

- [Connections](architecture/ORGANIZATION.md#trace-dependencies) adds searchable, scrollable pickers for both targets. A completed background refresh leaves an open picker in place. Restart the dashboard after upgrading.

## v1.1.31 · Use onboarding teams in Enterprise Connections · 28 December 2026

- [Enterprise Connections](architecture/ORGANIZATION.md#trace-dependencies) lists teams from the onboarding directory and scopes links by repository assignments. Links between services on the same team can appear under the peer service, and teams without indexed files show an explanation. Restart the dashboard after upgrading. Existing indexes and directory data work as saved.

## v1.1.30 · Resolve Java initializers, Python imports and Express mounts · 28 December 2026

- [Java calls](architecture/COMPILER.md#java-method-resolution) can originate in blocks and field initializers. Python resolves unshadowed module imports inside nested functions and checks both layouts when a package shares its checkout name.
- Express handler discovery recognizes `SEARCH` and marks unknown or conflicting mounts unresolved. The syntax parsers retry TypeScript type-only wildcard exports and Java varargs with a marker annotation.
- The [four-project replay](architecture/ACCURACY.md#resolution-replay) removes all eight file errors and reports both the original and mounted route scores. The frozen baseline remains available.
- Run `contextvoyage refresh` before editing. Rebuild standalone indexes and both comparison snapshots with matching settings. Republish affected shared indexes and restart readers. Index format, chart version, permissions and optional dependencies are unchanged.

## v1.1.29 · Recover Java compiler links and measure four new projects · 28 December 2026

- The [Java helper](architecture/COMPILER.md#java-method-resolution) retries one specific javac failure on simple receiver casts. The [Kill Bill replay](architecture/ACCURACY.md#java-compiler-recovery) recovered 1,066 distinct call edges in the affected source set. It still reported 3,208 unresolved calls there. Look for `cast_retry` in `index_status` and the private dashboard notice.
- A [frozen evaluation](architecture/ACCURACY.md#frozen-source-validation) compares 126 selected sites in OpenMRS Core, NetBox, NodeBB and Directus. It preserves all first-run mismatches and a separate audit of Directus controller mounts.
- Refresh existing Java compiler workspaces in full, rebuild comparison snapshots, republish affected shared indexes and restart readers. Index format, optional dependencies, permissions and chart version are unchanged.

## v1.1.28 · Resolve shared Java routes and review Protobuf changes · 28 December 2026

This release includes the changes measured in [build 1.1.27](https://github.com/linson007/contextvoyage/commit/4787a212ad6617cdc70fef26da4a6d9eb04e90e2). That build did not ship because concurrent signed deliveries exposed a race when creating a new SQLite publication store.

- [Shared publication](architecture/ENTERPRISE.md) now allows simultaneous first connections to the same local store. Each connection checks ownership and permissions before opening the database.

- [Java review](architecture/COMPILER.md#java-method-resolution) resolves a bounded set of same-package JAX-RS constants without a JDK. An edit to a shared path can now identify unchanged handlers. A specific javac failure degrades the affected compilation unit to syntax analysis and reports the missing call evidence.
- [Nine-project replay](architecture/ACCURACY.md#enterprise-dashboard-study) matched 70 selected relationships across 23,102 indexed files. All 74 previous parser failures produced complete trees with targeted grammar retries. The earlier measurements and the remaining compiler gaps are recorded separately.
- [Historical schema replay](architecture/ACCURACY.md#historical-schema-changes) compares ten public commits with their parents. Review reports flag changed Protobuf field numbers and gRPC request, response or streaming signatures. Verify the actual compatibility policy separately.
- Run a full `contextvoyage refresh` before editing, rebuild comparison snapshots using the same settings, republish shared indexes and restart readers. No index format, package dependency or permission change is required.

## v1.1.26 · Check enterprise projects and nested contract changes · 28 December 2026

- The [nine-project study](architecture/ACCURACY.md#enterprise-dashboard-study) reports first runs, a corrected label, development replays and two follow-up projects. It includes private desktop and mobile dashboard checks. The overview now looks up Python definitions more efficiently for frequently used symbols.
- Spring route aliases survive refresh. The parser recognizes selected Gitea route groups and imported TypeScript GraphQL calls. It flags additional unresolved Angular requests.
- [Event reviews](architecture/ACCURACY.md#cross-language-event-contracts) show nested field changes, literal type changes and possible subscriber reads. [Schema reviews](architecture/ACCURACY.md#schema-compatibility) add inline OpenAPI and Avro fields and Avro reader default warnings. Verify compatibility separately with the relevant tools.
- Run a full `contextvoyage refresh` before editing, rebuild base and head with matching settings, republish shared indexes and restart readers. Index format, permissions and optional dependencies are unchanged.

## v1.1.25 · Make consumer coverage visible in change reviews · 28 December 2026

- [Local reviews and MCP](architecture/SMALL_TEAM.md#draft-a-team-review) show counts as lower bounds when traversal or paging omits possible consumers. Missing evidence can leave a count unavailable. Dashboard and Markdown counts identify their visible scope alongside the numbers.
- [PR coverage checks](architecture/ENTERPRISE.md#choose-pr-gate-checks) hold on known gaps across the visible graph, including unreached stale repositories and unresolved subscribers to an affected topic. Inspect an advisory run before upgrading a required job and upgrade both the PR client and gateway for remote checks.
- The [first local review](GUIDE.md#review-two-repositories) starts with Teams and a known event consumer. The [agent setup prompt](setup.md) selects the focused profile for new entries.

## v1.1.24 · Trace removed event keys to consumer code · 28 December 2026

- [Event review](architecture/ACCURACY.md#cross-language-event-contracts) compares supported Python dictionaries, Java maps and JavaScript or TypeScript objects. A removed key can now point to the exact line where a subscriber on the same topic reads it. Try **Payload key renamed** in the [Commerce review](https://linson007.github.io/contextvoyage/dashboard.html?view=review).
- Improved FastStream, KafkaJS and NestJS topic detection. The index recognizes Go Sarama producer messages and Kotlin Kafka consumer subscriptions. Two [reproducible benchmarks](architecture/ACCURACY.md#public-event-benchmark) exercise 25 pinned public files across five projects.
- Run a full `contextvoyage refresh` before editing. Rebuild base and head with matching settings, republish shared indexes and restart servers. Java, TypeScript, JavaScript, Go and Kotlin syntax checks use the existing `languages` extra. No index format, dependency or permission change is required.

## v1.1.23 · Enable code search for local Enterprise repositories · 28 December 2026

- Opt in to [private Enterprise code search](architecture/ORGANIZATION.md#search-code-in-locally-managed-repositories) on the operator host. The local worker queues existing indexed repositories and retains committed source for text search and symbol browsing. Restart with the updated dashboard and worker, then opt in and check **Indexing**.

## v1.1.22 · Check event consumers across revisions · 28 December 2026

This release includes the changes from v1.1.21, which stopped at the package formatting check before publication.

- [Python event analysis](architecture/ACCURACY.md#python-event-coverage) follows each supported Kafka constructor topic and checks the receiver of subscription calls. Unresolved topics leave counts partial and preserve known evidence.
- [Team review](architecture/SMALL_TEAM.md#draft-a-team-review) lists consumers included in a coordinated edit separately from external services. Private drafts check up to 200 additional cited caller files for stale evidence. Try **Payload key renamed** in the [Commerce demo](https://linson007.github.io/contextvoyage/dashboard.html?view=review) to see how a Python dictionary change can affect subscribers that still use the same topic.
- Run a full `contextvoyage refresh` before editing to rebuild affected facts and establish a new baseline. Restart running servers, rebuild both sides of pinned comparisons and republish shared indexes. The index format, dependencies and gateway permissions are unchanged.

## v1.1.20 · Stabilize the dashboard release check · 28 December 2026

- The [dashboard browser check](CONTRIBUTING.md#dashboard-and-release-checks) waits for the Commerce review draft and its reindex before testing saved drafts. This release includes the dashboard team filters from v1.1.19.

## v1.1.19 · Team scope in the dashboard · 28 December 2026

- [Filter dashboard catalogs by team](GUIDE.md#check-package-usage), including package declarations and version ranges. The Enterprise selector carries across catalogs. [Teams workspaces](architecture/SMALL_TEAM.md#work-across-repositories) automatically select the workspace team and accept an optional display name. Restart the dashboard after upgrading.

## v1.1.18 · Fix Enterprise dashboard views · 28 December 2026

- [Repository Health](GUIDE.md#repository-health-and-git-activity) opens when the selected graph contains more than 5,000 indexed files. The review queue, Technical debt and Git activity show totals and per-service counts from the same snapshot as their file lists. Restart the dashboard after upgrading. Existing indexes and Enterprise assignments need no changes.
- [Workspaces](GUIDE.md#manage-repositories-and-delete-a-workspace) shows the current Enterprise organization and its repositories, including jobs waiting to index. The workspace picker uses the organization name, and **Manage repositories** opens the inventory.
- [Enterprise Review](GUIDE.md#team-and-enterprise-change-reviews) keeps the release plan when you choose another file from its evidence or a plan upload fails. **Symbols** links to available evidence on shared graphs without published declarations. **Compare branches** explains how to open a local Git workspace.

## v1.1.17 · Align repository selection checkboxes · 28 December 2026

- [Git integrations](architecture/ORGANIZATION.md#start-with-existing-git-checkouts) shows a left-aligned checkbox beside each discovered repository on desktop and mobile.

## v1.1.16 · Load the full setup page on macOS · 28 December 2026

- Fixed an intermittent startup problem when Chrome requested several scripts together. Both [browser setup](GUIDE.md#install-it-yourself) and the [private dashboard](GUIDE.md#open-the-local-dashboard) now accept the initial burst of connections.
- Restart `contextvoyage init` or `contextvoyage web` after upgrading. Saved workspaces and organizations need no changes. Dependencies, permissions, the gateway and MCP are unchanged.

## v1.1.15 · Set up Teams and Enterprise in the browser · 28 December 2026

- Run [`contextvoyage init`](GUIDE.md#install-it-yourself) to choose a local workspace or an organization in the browser. Interactive setup falls back to the terminal over SSH or if the browser fails to launch. Use `--terminal` for the text menu. Unattended Teams setup is unchanged.
- [Manage teams and their repositories](architecture/ORGANIZATION.md#interactive-enterprise-setup) in the private dashboard. Opt in to local Git indexing, remove one team’s ownership or confirm a registration deletion for all teams. The shared portal and public demo cannot delete registrations.
- Restart the dashboard after upgrading. No new dependencies, index migration, MCP changes or gateway permissions are required.

## v1.1.14 · Choose Teams or Enterprise during setup · 28 December 2026

- Run `contextvoyage init` in a terminal or choose `--teams` or `--enterprise` directly. Unattended local commands keep the [Teams workflow](GUIDE.md#choose-a-deployment).
- [Manage teams and repositories](architecture/ORGANIZATION.md#interactive-enterprise-setup) from the terminal. Link shared projects, edit ownership and distinguish removing one team from deleting the registration for everyone. Git files and existing publications remain.
- [Back up the directory and upgrade its writers](architecture/ORGANIZATION.md#upgrade-and-recover) before deleting registrations. The first deletion records retired source identities. No new dependencies, index migration, MCP changes or gateway permissions are required.

## v1.1.13 · Review incomplete evidence · 28 December 2026

- [Compare consumers](architecture/SMALL_TEAM.md#draft-a-team-review) without treating a parse failure as a removal or an addition. Recoverable callers keep their citations. The CLI labels unchecked policy, and the Commerce demo contrasts a broken publisher with a removed one.
- Identify [metadata-only repositories](architecture/ORGANIZATION.md) in mixed workspaces and shared deployments. Check the individual checkout even when the revision is indexed and other repositories parsed correctly.
- Trace [literal TypeScript requests](architecture/COMPILER.md#trace-a-qualified-api-call) to a unique visible OpenAPI path template. [Detailed PR reports](architecture/ENTERPRISE.md#report-on-pull-requests) identify which revision supplied a contract missing from the queried graph. Gate behavior and count-only publication are unchanged.
- Restart readers and workers after upgrading. Refresh the workspace before the next edit to populate coverage and saved comparison details. No new dependencies, permission changes, index migration or chart version change.

## v1.1.12 · Review previous consumers and check coverage · 28 December 2026

- Start a [two-repository review](GUIDE.md#review-two-repositories) with `contextvoyage sample commerce`. The private dashboard puts **Manage workspaces** in the header and lists the current workspace first. On macOS, a closed SQLite shared-memory file no longer blocks deletion or initial worker indexing. Active readers, linked files and stale confirmations still prevent deletion.
- Compare [previous and current consumers](architecture/SMALL_TEAM.md#draft-a-team-review), including former owners, tests and configuration-only Spring route changes. Git, saved reviews, MCP, PR summaries and the read-only Commerce walkthrough distinguish unavailable evidence from zero matches. Passing the selected evidence checks leaves contract review to the reviewer.
- Follow [TypeScript, OpenAPI and Java citations](architecture/COMPILER.md) from Connections and dependency maps. Client matching respects literal route fragments, supported parameter types, verbs and service identity. Ordinary JavaScript prose no longer triggers the Express parser. See the [pinned evaluation](architecture/EVALUATION.md#recorded-local-run) and [map measurements](architecture/READINESS.md#measure-dependency-maps).
- Check local scope and parser coverage, including [per-revision organization health](architecture/ORGANIZATION.md). Use the saved MCP profile when repeating setup. Select the business capability explicitly in policy checks when the requirement is ambiguous. See the [study protocol](architecture/READINESS.md#freeze-and-check-the-three-team-study) for independent validation.
- Back up private state, restart the dashboard and perform a [full refresh before editing](architecture/READINESS.md#upgrade-and-rollback). Rebuild pinned snapshots with matching options. Upgrade signed publishers, synchronizers and readers together. Republish, verify [branch expectations](architecture/OPERATIONS.md) and restart paged reads. Ambiguous legacy notifications require reconciliation. Equivalent signed replicas now share a paging identity. Keep the directory on one query replica. Index format 35 and the chart version are unchanged.

## v1.1.11 · Manage workspaces and compare connected teams · 28 December 2026

- [Add and remove repositories or delete a private workspace](GUIDE.md#manage-repositories-and-delete-a-workspace) from the dashboard. Review the affected index and host aliases before committing a change. Git files remain in place.
- Preserve recursive exclusions when editing a saved selection. Restart the dashboard after upgrading. A rule already lost in an older version needs [explicit recovery](architecture/SMALL_TEAM.md#recover-a-discarded-exclusion). The existing index format and MCP inputs are unchanged.
- [Expand team and service pairs](GUIDE.md#compare-team-connections) to see both directions, API calls, Kafka topics and other indexed contracts with source citations. Team filters now follow the selected direction even when a contributor is on both sides. The read-only Commerce demo includes Shipping’s HTTP request and event subscription.

## v1.1.10 · Directory save feedback · 28 December 2026

- The [Enterprise directory](architecture/ORGANIZATION.md) shows when it is saving and disables its controls until the updated inventory arrives. This prevents missed tab changes during a slow save.

## v1.1.9 · Team workspaces and Enterprise onboarding · 28 December 2026

- Select repositories for [one team](architecture/SMALL_TEAM.md). Use [Dependency map](architecture/ORGANIZATION.md#trace-dependencies) in the CLI, full MCP profile, dashboard and Commerce demo to trace consumers, providers and unresolved targets with citations.
- [Onboard an organization](architecture/ORGANIZATION.md) with team ownership, monorepo path overrides, GitHub and GitLab discovery, reviewed imports, parallel managed indexing and signed CI coverage. Check assignments and indexing health in **Teams & repositories**. The team map groups dependencies by assignment and retains file owners in the evidence.
- Add optional [delegated administration](architecture/ORGANIZATION.md#control-access-and-delegated-administration), membership restrictions, audit history and directory-bound release checks. The Helm option uses one query replica. Keep the directory, worker caches and review state private. An unsigned local worker graph cannot pass a release gate. Existing installations retain their selection and permissions until configured. Back up state and [follow the upgrade steps](architecture/ORGANIZATION.md#upgrade-and-recover).

## v1.1.8 · Service connections and client coverage · 27 December 2026

- Use [Connections](GUIDE.md#explore-services-and-packages) to compare direct callers and providers for up to two services or teams, with source citations in the local dashboard and Commerce demo.
- Link [inline TypeScript routes and Spring URI builders](architecture/ENTERPRISE.md#check-inferred-links), retain the root registry with folder selections and parse Go declarations without a final newline. Impact summaries show [visible client target names without an indexed service](architecture/ENTERPRISE.md#ask-who-is-affected).
- Run a full `contextvoyage refresh` with your saved options, or rerun the original standalone index command. Upgrade shared publishers and query hosts, rebuild snapshots and republish. The SQLite format remains 35 and existing MCP inputs still work.

## v1.1.7 · Java workspace refresh and service links · 27 December 2026

- Save [Java compiler options](architecture/COMPILER.md#java-method-resolution) across CLI and dashboard refreshes. Impact summaries count service levels so long local call chains can reach downstream callers.
- Configure [registry defaults and gateway routes](architecture/ENTERPRISE.md#name-your-services) and inspect links from TypeScript clients, Spring properties, Cloud Stream bindings and MyBatis mappers.
- Run a full `contextvoyage refresh` before using `--repo` again. For standalone indexes, repeat the index command with the original options. Upgrade shared publishers and query hosts together, reindex and republish their facts. Index format 35 and MCP inputs are unchanged.

## v1.1.6 · Easier navigation on the project site · 26 December 2026

- Start with [setup](https://linson007.github.io/contextvoyage/#setup) or jump directly to a task in the [read-only Commerce demo](https://linson007.github.io/contextvoyage/#dashboard).
- Browse page sections on mobile and use search to find demo tasks, guides, MCP arguments and CLI flags. Guide source links point to the published build’s commit.

## v1.1.5 · Agent lookup and service evidence · 26 December 2026

- Use [automatic lookup](architecture/CONTEXT.md#automatic-lookup) for frames, paths, topics, routes and prose. Look up `Class#method` and use `--kind functions` to rank multiple methods per file. Compact stdio includes `locate_code` as its twelfth tool. Existing default retrieval strategies remain available.
- Refresh [Java compiler exports](architecture/CONTEXT.md#refresh-compiler-exports-with-git) with Git snapshots. Follow selected Spring configuration, client and Java argument paths with citations. Compare [Kafka observations and declarations](architecture/CONTEXT.md#reconcile-kafka-traffic) with source and filter topic roles in the dashboard.
- Use explicit service mappings for HTTP clients, topics and tables. [Compare reads and writes](architecture/CONTEXT.md#reconcile-database-access) separately with optional `--sql-database` observations.
- Working, staged and indexed comparisons recognize [unique same-service route moves](architecture/SMALL_TEAM.md#review-git-edits) alongside pinned review. Folder-scoped requests still exclude saved private comparisons.
- [Review changed Git lines](architecture/CONTEXT.md#filter-review-suggestions-in-shadow-mode) while keeping indirect impacts visible. Check HTTP verbs, ambiguous templates and deployed revisions in incident findings. Replay [historical changes and quiet controls](architecture/SHADOW.md).
- Refresh indexes with their original options, reload matching optional exports and republish replicas. Upgrade shared components together. Restart clients for the compact profile update. Index format 35 remains unchanged.

## v1.1.4 · Review guides and searchable MCP arguments · 26 December 2026

- [Choose a review workflow](GUIDE.md#choose-a-review-workflow), [compare saved drafts](architecture/SMALL_TEAM.md#compare-saved-reviews) or [review in VS Code](editors/vscode/README.md). The site now includes the editor guide and [agent setup prompt](setup.md).
- Search the [MCP reference](https://linson007.github.io/contextvoyage/tools.html) by argument name and check array item limits. Find CLI flags in shell examples. Documentation checks now compare README input names with the registry.
- Clarified [PR gate selection and publication](architecture/ENTERPRISE.md#choose-pr-gate-checks) and [gateway source access](GATEWAY.md#limit-tools-and-check-service-health). No runtime, dependency or index changes.

## v1.1.3 · Review guidance, saved comparisons and editor commands · 26 December 2026

- [Review a change](architecture/SMALL_TEAM.md#draft-a-team-review) with condition checks, expiry dates, capability mapping suggestions and warning follow-ups. Inspect fixed npm, pytest and tox commands before running them.
- Choose a project type for a relevant shortcut and checklist. Compare any two of the five saved drafts. Open local files in Cursor or VS Code and try the [VS Code extension](editors/vscode/README.md) from source.
- [Choose PR gate checks](architecture/ENTERPRISE.md#report-on-pull-requests) explicitly. Existing gate defaults are unchanged. [Event and library simulations](architecture/CONTEXT.md#proposal-limits) compare visible subscriptions and declared versions.
- Large Files views can page folder searches directly. Managed Kubernetes refreshes limit selector updates to affected repository namespaces. Existing indexes remain readable without a migration.

## v1.1.2 · Consistent review pages · 26 December 2026

- [Remote PR reports](architecture/ENTERPRISE.md#report-on-pull-requests) send the first snapshot generation on later pages and contract batches. They stop on conflicting generations or invalid offsets. Private review drafts explain how to continue a large result.
- [Guided investigations](architecture/INVESTIGATION.md#guided-investigation) accept an optional generation with the candidate span ID. Restart the investigation if the index or folder grants change.

## v1.1.1 · Git coverage and Java review improvements · 26 December 2026

- [Check changed Cucumber features](architecture/ENTERPRISE.md#check-cucumber-steps) against Java step definitions in a private PR report. The optional hints preserve the original path coverage and gate decision.
- [Replay pinned Fineract changes](architecture/READINESS.md#verify-pinned-git-changes) and compare the incremental index with a fresh build. Single-name test recommendations skip unrelated filename parsing while retaining history and direct references.
- [PR reports](architecture/ENTERPRISE.md#publish-checks-and-merge-request-notes) count tracked Git paths missed by the index. The optional gate holds incomplete Git comparisons. Shallow clone boundaries no longer create spurious co-change recommendations.
- [Java analysis](architecture/COMPILER.md#java-method-resolution) recognizes Jakarta REST and JAX-RS routes. Compiler indexing builds the search index in bulk and new databases use less space for repeated terms.
- Avro comparisons retain field names for complex types and PR reports flag added fields. The [focused agent profile](architecture/CONTEXT.md#review-changed-files-with-an-agent) can verify retained search hits and generate instructions for its eight tools.
- Refresh both pinned Git indexes before comparing them. The first refresh rebuilds extracted facts and starts a new managed comparison baseline. Existing databases remain readable.

## v1.1.0 · Compare changes and verify evidence · 26 December 2026

- [Review the Git base and proposed files](architecture/SMALL_TEAM.md#review-git-edits) in the CLI or local dashboard. Reviewers can save private drafts, compare snapshots, expand caller chains and inspect runtime observations.
- [Review a requirement with an agent](architecture/CONTEXT.md#review-changed-files-with-an-agent). Added an eight-tool profile, evidence classifications, generation checks for pagination, sampled citation counts, managed contract comparisons and bounded proposal analysis.
- [Publish optional count-only CI results](architecture/ENTERPRISE.md#publish-checks-and-merge-request-notes). Automatic posting and blocking remain off by default.
- Large Files pages defer global inventory work. Added [performance checks and a paired review study](architecture/READINESS.md#measure-the-review-workflow). The independent study has yet to run.
- Restart clients and refresh managed workspaces to start capturing the last changed contract set. Check [gateway grants](GATEWAY.md) and [local retention](SECURITY.md) before sharing access. Existing indexes and the 1.x input baseline remain supported. No new runtime dependency.

## v1.0.0 · Stable local change reviews · 26 December 2026

- [Review Git edits](GUIDE.md#run-a-first-review) before refreshing, then verify owners, caller evidence, tests and gaps with the CLI or MCP. The Git report also shows base citations within changed services. Shared deployments remain a controlled pilot.
- Established a [1.x compatibility baseline](architecture/READINESS.md#compatibility-in-1x) for local review commands and MCP inputs. Wheel checks compare compact MCP and CLI reviews after removing the example checkout.
- Added [upgrade and rollback steps](architecture/READINESS.md#upgrade-and-rollback) and a [private label scorer](architecture/READINESS.md#score-independently-labeled-reviews). No new core dependency or index format change.

## v0.17.0 · Runtime observation freshness · 26 December 2026

- [Check observation ages](architecture/CONTEXT.md#check-observation-freshness) in a chosen environment. Distinguish current, stale, future and unseen call evidence. An optional reference time supports incident follow-up.
- [Investigation steps](architecture/INVESTIGATION.md#guided-investigation) include a candidate service node, environment and span time. Confirm the service mapping and choose a threshold before calling `reconcile`. The environment is not an access control. Restart existing MCP servers to expose the new options. No index migration.

## v0.16.0 · CI review reports · 26 December 2026

- [Report PR review checks](architecture/ENTERPRISE.md#count-only-ci-reports) in GitHub Actions summaries and JUnit XML. Count-only output keeps file names and ownership details out of the summary. The existing four gate conditions also drive XML failures.
- The installed PR command handles operational errors without printing their private details. Separate output paths from each other and input databases. No new dependency, credentials or index migration.

## v0.15.0 · Contract removal previews · 26 December 2026

- [Preview a proposed removal](architecture/PROVIDERS.md#preview-a-contract-removal) alongside partner policy checks in Impact analysis, Git reviews and MCP. Inspect caller citations, declared required fields and coverage gaps. Try the event and route in the read-only Commerce demo.
- Review [shared tool grants](GATEWAY.md#limit-tools-and-check-service-health) for native caller evidence. Restart servers and reload the dashboard after upgrading. Existing queries are unchanged without `remove`. No index migration.

## v0.14.0 · Large pull request reviews · 26 December 2026

- [Local PR reports](architecture/ENTERPRISE.md#report-on-pull-requests) traverse once per batch across multiple pages. Citations remain tied to the reader's transaction. Remote pagination and permissions are unchanged.
- Enforce the 5,000-service limit across batches, including a partially filled page. Reaching exactly the limit on a complete final page no longer implies truncation.
- The private Files view reuses the last filtered ordering for paging within an unchanged snapshot. Live Git changes and maintenance views bypass this cache.
- Added a [reproducible page comparison](architecture/READINESS.md#measure-the-review-workflow). No index or command changes are required.

## v0.13.0 · Review summaries and draft editing · 26 December 2026

- [Team review](architecture/SMALL_TEAM.md#draft-a-team-review) shows scope, counts and a suggested next check. When no other service is found it expands the evidence within changed services. Commerce demonstrates this with the Shipping and Warehouse subscribers.
- Private draft editing uses structured citation and test choices. Previous contracts and coverage warnings survive regeneration. Undo the last regeneration before leaving the review.
- The homepage diagram labels Shipping as the subscriber that contacts the carrier. Restart the dashboard and reload the page after upgrading. No index migration.

## v0.12.0 · Git and agent reviews · 26 December 2026

- [Review working or staged changes](architecture/SMALL_TEAM.md#review-git-edits) with `contextvoyage review`. Compare contract candidates and callers without replacing the saved workspace.
- [Review indexed files](architecture/CONTEXT.md#review-changed-files-with-an-agent) with `review_change` in full or compact MCP. Optionally check declared policies. Review combined tool grants before restarting shared servers. No index migration.
- Print opt-in project prompts with `contextvoyage connect --instructions`. Existing client settings stay intact.

## v0.11.0 · Previous callers and consistent review pages · 26 December 2026

- [Team review](architecture/SMALL_TEAM.md#draft-a-team-review) distinguishes previous callers of missing routes and event publications from current dependents. File impact and MCP expose the same private evidence. Refresh the managed workspace before editing to establish the initial snapshot.
- Team grouping now counts and cites each team's files. Test-only changes no longer imply package publication solely because a test name uses a different supported convention.
- [Remote PR reviews](architecture/ENTERPRISE.md#report-on-pull-requests) reject mixed graph generations. Multi-request reviews against older servers report `unverified_snapshot` and hold with `--gate`. Upgrade and restart readers, refresh indexes, republish replicas and synchronize query hosts. No index format change.

## v0.10.18 · Review coverage and freshness · 26 December 2026

- [Team review](architecture/SMALL_TEAM.md) checks selected files in the managed CLI and dashboard. Drafts identify unchecked working trees. Impact results separate traversal from evidence gaps. **CI change** — [contextvoyage-pr --gate](architecture/ENTERPRISE.md#report-on-pull-requests) now holds on parse failures anywhere in the visible graph queried for impact.
- Review unique route moves separately from deletions. Large PRs count distinct affected files when identities are available and label lower bounds otherwise. Enterprise review prompts before replacing edited notes or Markdown.
- Try the mobile view picker, investigate unmapped proposals and use `init --compact` for new local agent configurations. The private dashboard reuses file and history results between writes. Restart running services after upgrading. Existing indexes work without migration. Refresh to add the test filename index.

## v0.10.17 · Verify dashboard evidence before sharing · 26 December 2026

- [Team review](architecture/SMALL_TEAM.md) flags selected files that changed after indexing and can rebuild the draft. [Branch comparison](GUIDE.md#compare-branches-and-review-suggested-tests) respects single-checkout boundaries and opens source at each commit.
- Follow incident and policy citations, filter unresolved API destinations, inspect replica sync age and collect search hits for review. [Code search](GUIDE.md) adds team filters, paged keywords and optional browser history.
- Preview local workspace scope and [provider imports](architecture/PROVIDERS.md#how-the-plan-is-built) before confirming. Keep export JSON to restore removed links. Restart the dashboard after upgrading. Existing indexes and Helm settings work without migration.

## v0.10.16 · Review changes across dashboard views · 26 December 2026

- Check coverage, ownership and compiler gaps, filter files and symbols, follow component evidence and [collect files for review](architecture/SMALL_TEAM.md#draft-a-team-review). Try the updated [read-only Commerce demo](https://linson007.github.io/contextvoyage/dashboard.html).
- [Explore dependencies](GUIDE.md#explore-services-and-packages) with paged graph results, version comparisons and local JSON exports. Restart the dashboard after upgrading. Existing indexes work without migration.

## v0.10.15 · Select local Git changes for Team review · 26 December 2026

- Select staged, unstaged and untracked files in [Team Review](architecture/SMALL_TEAM.md#draft-a-team-review). The private dashboard reads Git status from active checkouts and uses the last indexed snapshot to build the Markdown draft without an LLM. Restart the dashboard after upgrading. Existing indexes work without migration.

## v0.10.14 · Clearer dashboard impact analysis · 26 December 2026

- [Check changed files](GUIDE.md#review-files-before-changing-them) or [analyze a business proposal](GUIDE.md#open-the-local-dashboard) from a single starting-point selector. Proposal results show partner policy decisions with citations. File results highlight paths the index could not check and identify downstream teams and suggested tests. Try both workflows in Commerce. Restart the dashboard after upgrading to use them with your existing index.

## v0.10.13 · Clearer Team review drafts · 26 December 2026

- [Prepare a Team review](architecture/SMALL_TEAM.md#draft-a-team-review) with an indexed-file picker, affected owners, source citations and suggested tests. Correct omitted files from the coverage summary. The private dashboard keeps the current draft when inputs change or a rebuild fails, and asks before replacing unsaved edits. Try **Preview draft** in the read-only Commerce demo. Restart the dashboard after upgrading. Existing indexes work without migration.

## v0.10.12 · Documentation and packaging corrections · 26 December 2026

- Clarify [Enterprise setup](architecture/ENTERPRISE.md), [dashboard code search](GUIDE.md#find-text-in-indexed-files) and [optional outbound requests](SECURITY.md#optional-outbound-operations). The dashboard shortcut now uses the same **Code search** label as navigation. Restart the dashboard after upgrading to see the label.
- Include source manifest and dependency changes in the [documentation review check](CONTRIBUTING.md#before-each-commit). Remove a stale source distribution entry and summarize Go receiver coverage in the [engineering appendix](architecture/REGRESSIONS.md#go-receiver-regression-cases).

## v0.10.11 · Clearer incident investigations · 25 December 2026

- [Investigate imported request traces](architecture/INVESTIGATION.md#investigate-a-trace-in-the-dashboard) in the private dashboard and public Commerce demo. See the likely failure, what to check next, recorded evidence and possible source callers. Restart the dashboard to use the updated view with an existing index.

## v0.10.10 · Dashboard API and event catalog · 25 December 2026

- [Browse exposed routes and outbound calls separately](GUIDE.md#browse-apis-and-events), expand message topics to see publishers and consumers, and inspect gRPC and schema evidence. Filter by repository or folder, search source evidence and opt in to test code.
- Try the catalog in the read-only Commerce demo. Restart the private dashboard after upgrading. Existing indexes work without migration.

## v0.10.9 · Find in files on the dashboard · 25 December 2026

- [Search retained source](GUIDE.md#find-text-in-indexed-files) with case, word, directory and file-mask controls, multiline queries and optional RE2 patterns. Browse grouped matching lines, follow source citations and reuse recent searches. Restart the dashboard to use the new controls with an existing source-enabled index. The public Commerce demo supports text and ranked keyword search.

## v0.10.8 · Architecture documentation corrections · 25 December 2026

- Clarify [source and embedding retention](architecture/CONTEXT.md#locate-code-and-request-small-slices), [replica publication](architecture/OPERATIONS.md#separate-indexing-workers-and-replicas) and [release gate decisions](architecture/PRODUCTS.md#enterprise-pilot-limits).
- Correct [compiler coverage](architecture/COMPILER.md), [evidence labels](architecture/README.md#how-to-read-an-answer) and [benchmark results](architecture/SHADOW.md). The walkthrough links all architecture guides, and documentation checks verify the Spring Shadow summary and the walkthrough’s evidence labels against their sources.

## v0.10.7 · Documentation and Commerce demo improvements · 25 December 2026

- [Start from the documentation walkthrough](architecture/README.md) and find setup, dashboard and MCP guides by task. The deployment comparison now distinguishes pilot limits from deployment options. The site exposes searchable headings, accessible comparison controls and shareable Commerce demo views.
- Use the [release compatibility table](#release-compatibility) for shared review requirements. The portal timeline filter now names all three supported fields.

## v0.10.6 · Enterprise pilot limits · 25 December 2026

- [Compare Teams and Enterprise](architecture/PRODUCTS.md) in one guide covering local review artifacts, declared release scope and the shared pilot's limits. Install the latest package for either workflow. The [Enterprise image example](architecture/ENTERPRISE.md#run-the-shared-service) uses the version from its release checkout.

## v0.10.5 · Teams vs Enterprise · 25 December 2026

- [Explore three Commerce demos](architecture/PRODUCTS.md#follow-one-commerce-release) with a shared staging release, repository health, migration history and incident timeline. Synchronized private dashboards now open an organization overview. Restart the dashboard to load the new view. No index migration or new dependency is required.

## v0.10.4 · Team and Enterprise reviews · 25 December 2026

- Draft a [Team review](architecture/SMALL_TEAM.md#draft-a-team-review) with citations, owners and suggested tests. Setup suggests a starting path when it finds a handler or publisher linked to a caller.
- Compare [Enterprise repository revisions](architecture/ENTERPRISE.md#check-expected-revisions) and sync age against an operator manifest. In the [private dashboard](architecture/ENTERPRISE.md#track-consumer-migrations), inspect revision gaps and save consumer migration notes. Team and Enterprise users can open citations and download edited Markdown drafts. Restart the dashboard after upgrading. Both reports are private and advisory. No index migration or new dependency is required.
- Reuse [Team configurations](architecture/SMALL_TEAM.md#share-a-portable-workspace), follow a verified caller suggestion, select citations and tests, and compare local checkout commits with scoped release pins.
- Register a versioned release with `contextvoyage-governance`. Enable the optional [shared portal](architecture/ENTERPRISE.md#administer-a-shared-review) on the HTTP gateway for scoped repository history, migration updates and artifact windows. A separate operator gate can hold a release when policy checks fail. Upgrade the package and restart the gateway. The portal defaults to disabled and uses its own state file.

## v0.10.3 · Dashboard navigation and package versions · 25 December 2026

- See declared dependency versions in [Packages](GUIDE.md#open-the-local-dashboard), open the manifest and return to the filtered inventory. Restart the dashboard to use these changes with an existing index.
- Open indexed files from API entries and incident callers, read the next source lines and search declarations within one file. Code search shows numbered context around each match.
- Browse folders from architecture and service maps, select graph endpoints from nodes and swap Git revisions. Editing a search, path or impact request clears its previous result.

## v0.10.2 · Spring Java test discovery · 25 December 2026

- [Browse test files](GUIDE.md#find-tests-in-a-spring-java-project) in the dashboard, CLI and MCP. Inspect JUnit annotations and method lines, and review Java test helpers separately.
- Find related tests by Spring controller annotations and integration test filenames in a single project. Restart running processes and run a full `contextvoyage refresh` after upgrading to index annotations with the Java parser.

## v0.10.1 · File and repository review · 25 December 2026

- [Automated releases](CONTRIBUTING.md#publish-to-pypi) assign a patch version to each first-parent commit on main. CI checks documentation impact, dashboard coverage and the built distributions before publication.
- [Explore the interactive dashboard](https://linson007.github.io/contextvoyage/dashboard.html) in a browser. Each site build refreshes the Commerce sample and dashboard interface.
- [Review one file or a set of changes](GUIDE.md#review-files-before-changing-them) in the dashboard, CLI or MCP. Find indexed paths with `list_files`, inspect owners and callers, and check suggested tests. Unknown paths make the result incomplete.
- [Explore a repository](GUIDE.md#review-a-repository-or-a-small-workspace) with the health queue, Git activity, symbol navigation, architecture map and Markdown guide. Compare committed branches to see both sides of a deletion.
- [Connect a local agent](architecture/CONTEXT.md#review-changed-files-with-an-agent) with ten tools using `serve --compact`, or keep the full registry. The CLI now suggests `--workspace` when it cannot find a standalone database.
- [Set up a small team](architecture/SMALL_TEAM.md) with a saved Git-only selection and verify what each reader can see. Python impact now follows additional class aliases and receiver calls.

[Upgrade ContextVoyage](GUIDE.md#upgrade-contextvoyage) or [install this checkout](GUIDE.md#install-from-this-checkout), restart dashboard, watch and MCP processes, then run a full `contextvoyage refresh` for each managed workspace to populate Git history. The index remains at format 35.

## v0.10.0 · Shared service graph and index format 35 · 25 December 2026

Many repositories can now feed [one shared graph](architecture/ENTERPRISE.md). Each build publishes signed facts for its own repository, and query hosts apply only what changed.

- **Workspaces** Use `contextvoyage workspaces list` and select a saved workspace with `--workspace`.
- **Dashboard** Explore service dependencies, owners, package versions and repository freshness. Open a synchronized graph or replica read-only with `contextvoyage web --graph PATH`.
- **Reliability** PR gates hold on missing starts, relevant parse errors and incomplete impact results. Hub sync reconciles restored stores. Signed bundles carry parent revisions for same-second commits. SQL facts retain schema names.
- **Linking** Calls match on route templates, configured URLs, constants, gateway routes and declared service names. Kafka topics can be separated by cluster.
- **Impact** `impact_summary`, `list_services` and `package_usage` report totals by service or team, with owners from CODEOWNERS and Backstage.
- **Failures** One bad file or repository no longer blocks publication. The change gate looks at the services a change reaches. Use `--strict` for the earlier behavior.
- **Access** Grants accept nested folders and identity provider groups. Signing keys can refresh automatically.
- **Operations** Prometheus metrics, audit export, a container file and a Helm chart are available.
- **Formats** GraphQL, AsyncAPI, SQL, Helm and Gradle version catalogs are indexed.
- **Libraries** Changing library source now reaches the services that use its package. SCIP symbols link exact uses across repositories.
- **Java** Calls through an interface link to its implementations. Private helper methods that build a URL are followed.
- **Coverage** Impact answers and pull request reports count calls that could not be resolved, so a short list is not mistaken for a complete one.
- **Source search** Publishers and hosts can both opt in to searchable source and configuration.
- **Environments** The shared graph can answer from the commits deployed to staging or prod.
- **History** `file_history` lists recent commits for a file or folder.
- **Pull requests** `contextvoyage-pr` lists affected services, owners and evidence.

Rebuild every index and replica once for format 35. `python -m contextvoyage.publish_index` now prints a JSON report and exits 0 after leaving out a bad repository. Add `--strict` if a pipeline relies on rejection. Links that previously joined two services with the same application name now stay unresolved until you declare which one owns the name.

## v0.9.0 · Unsupported files by extension

Open **Index health → Skipped inputs** to see the total unsupported file count and the most common extensions first. The JSON report adds `unsupported_files_by_extension` alongside `unsupported_files`. Counts group the last extension case-insensitively and list files without an extension separately. Skipped folders are counted separately and their contents are excluded.

After upgrading, restart the dashboard and run `contextvoyage refresh` once from each workspace root to populate the breakdown.

## v0.8.0 · One active Git worktree per repository

[Choose an active worktree](GUIDE.md#choose-an-active-worktree) in **Manage → Workspaces** or with `contextvoyage worktrees select`. Linked checkouts share one entry with branch and commit details. Switching refreshes the workspace atomically and preserves the selected worktree across restarts. Use `contextvoyage compare` to review two committed revisions in temporary indexes.

After upgrading, restart the dashboard, watch and MCP processes. Run `contextvoyage refresh` once from each workspace root to remove duplicate worktree facts. If several linked checkouts are available without their primary checkout, run `contextvoyage init --worktree PATH` to choose one.

## v0.7.0 · Background indexing and selective refresh

[Refresh individual repositories](GUIDE.md#refresh-individual-repositories) with `contextvoyage refresh --repo api --repo consumer` or choose **Reindex** beside a checkout in **Manage → Workspaces**. Track progress, cancel a refresh before commit, and browse the last committed index while processing continues.

Separate workspaces can refresh concurrently. Each workspace stages changes with parallel parsing, then updates affected links in one transaction. Pass `--parallel 4` to choose the worker count. Managed indexes now use SQLite WAL, so keep the dashboard directory on a local disk.

After upgrading, restart dashboard, watch and MCP processes and run `contextvoyage refresh` once from each workspace root.

## v0.6.0 · Workspace repositories in the dashboard

Open **Manage → Workspaces** to see the Git repositories in each shared index, their file counts and errors, and the last workspace refresh time. Nested checkouts count their own files. After upgrading, restart the dashboard and click **Reindex** once for each existing workspace to populate the list. Your saved folder selection stays in place.

## v0.5.0 · Assistant setup and indexing progress

[Choose several assistants](GUIDE.md#connect-a-coding-agent) with the keyboard, preview project settings and check existing entries with `contextvoyage connect --status`. When a matching entry exists, `init` skips the assistant prompt. Repository progress includes file counts, elapsed time and the percentage of checkouts processed. The workspace summary shows coverage and next steps.

## v0.4.1 · Upgrade from the CLI

Coming from v0.4.0 or earlier? Run `uv tool upgrade contextvoyage` once to get the new commands. Check the result with `contextvoyage --version`.

Run [`contextvoyage upgrade`](GUIDE.md#upgrade-contextvoyage) or `contextvoyage update` to upgrade a uv tool installation. These commands check that the active uv tool directory owns the running copy before changing anything.

## v0.4.0 · Repository selection and incident investigation

Upgrade a PyPI tool installation with `uv tool upgrade contextvoyage`. Run `contextvoyage --version` to confirm `0.4.0`.

### Choose which repositories to index

[Select folders during setup](GUIDE.md#choose-what-to-index) and follow each repository as ContextVoyage scans and indexes it. The private index remembers your choices across CLI and dashboard refreshes. Run `contextvoyage init --reconfigure` to change them. For unattended setup, use `--repos-only`, repeat `--only` for a fixed list or repeat `--exclude` to skip directory names at any depth. Use `--all-folders` to restore the default scope.

### Guided incident investigation

Use [`explain_root_cause`](architecture/INVESTIGATION.md#guided-investigation) to follow failures through parent spans, inspect possible source and Kubernetes workload links, and compare competing explanations. Four companion CLI and MCP tools let an agent review candidates individually. Existing indexes need no schema migration for this change. The [PRAXIS replay utility](architecture/EVALUATION.md#praxis-labels-and-captured-traces) audits published labels and scores separately captured traces.

### Trace dependencies across revisions

[Compare changes and deployed revisions](architecture/CONTEXT.md) with incident routing, SCIP call evidence and retrieval tailored to the task. The [interactive comparison](https://linson007.github.io/contextvoyage/compare.html) shows how native evidence, Graphify and Repowise affect the same fixture queries.

## v0.3.0 · Local dashboard and index format 32

[Set up your own project](GUIDE.md#quick-start) with `contextvoyage init`, connect your agent and run `contextvoyage web`. Use `doctor` to check coverage and `refresh --watch` to keep the local index updated. The [dashboard](GUIDE.md#open-the-local-dashboard) includes a commerce demo and private source search. Rebuild existing CLI indexes and replicas once. Path search and conflict detection now look beyond the first 50 facts. Review reports retain successful registry checks when another fails. Gateway audit records distinguish verified callers without recording raw subjects.

This update adds direct package declarations, unique sibling Python imports, explicit incomplete searches, directory filters and optional filesystem caching. Gateway grants can limit tools and folders. Sync supports deployment groups, bounded telemetry batches and retry backoff.

## December 2026 · Revision-aware agent context

[Prepare independent review and deployed views](architecture/CONTEXT.md), search source with opt-in retention and compare static, declared and runtime evidence. Use `locate_code` for one-hop route and topic lookup. Optional integrations include Kubernetes deployment discovery, binary SCIP, HTTP MCP, contract checks and shadow review grading. [Compare retrieval on Spring services](architecture/SHADOW.md). Graphify and Repowise remain optional. That release used an earlier index format. Follow the current upgrade instructions above and reimport provider exports.

## December 2026 · Tracing changes and failures with Graphify and Repowise

[Compare the four input combinations](https://linson007.github.io/contextvoyage/#integrations) on the same order flow. The [integration guide](architecture/PROVIDERS.md#how-the-plan-is-built) traces the evidence from exported calls and contracts to a warehouse policy decision. [Follow a warehouse timeout upstream](architecture/PROVIDERS.md#trace-a-failure-back-to-the-order-api) to see how the same exports help investigate failures.

## December 2026 · Reviewing changes and tracing failures

Developers can now ask [`python_impact`](architecture/COMPILER.md#python-symbol-impact) which files use a Python symbol. The response separates calls and type checks from import-only references. It also lists the dependencies of the changed symbol.

- [HTTP resends and failure branches](architecture/INVESTIGATION.md#http-resends-and-failure-branches) help distinguish an earlier failed attempt from a later success.
- [Historical PR checks](architecture/PUBLIC_BENCHMARK.md#independent-pr-review) show why an agent should review the evidence before proposing edits.
- [Synchronized gateway runs](architecture/TEAM.md#repeated-synchronized-requests) measured access checks and latency with 550 local clients.

**Upgrade** Run the usual index command once to rebuild older indexes in format 29. Rebuild and republish replicas from matching shards.

## December 2026 · Multi-module and service analysis

Java projects can [group related source sets](architecture/PUBLIC_BENCHMARK.md#java-source-sets) for compiler analysis. The [public project evaluation](architecture/PUBLIC_BENCHMARK.md) covers local calls, remote handlers, Kubernetes service discovery and a live payment failure exercise.

## Release compatibility

| Workflow | First supported release | Upgrade step |
| --- | --- | --- |
| Named workspaces and repository-scoped refresh | v0.10.0 | Refresh using the saved workspace selection. |
| Team review drafts and Enterprise release governance | v0.10.4 | Keep installed extras. Refresh the workspace and restart running processes. Back up the Enterprise review state before upgrading. |
| Enterprise Organization overview and release-readiness panel | v0.10.5 | Restart the dashboard. Use a synchronized graph and configured review state for the policy panel. |
| Local Git review and indexed `review_change` | v0.12.0 | Restart MCP servers and check tool grants. |
| Stable local review and MCP input baseline | v1.0.0 | [Rehearse upgrade and rollback](architecture/READINESS.md#upgrade-and-rollback) with a known caller. |
| Focused MCP, managed contract comparisons and private draft history | v1.1.0 | Refresh managed workspaces before editing. Reload the dashboard and verify the configured client profile. |
| Git path coverage and optional Cucumber hints | v1.1.1 | Reindex both Git revisions with matching options. Use retained source for Cucumber hints. |
| Generation checks across remote PR batches and guided investigations | v1.1.2 | Upgrade clients and servers together. Restart an interrupted review on a new snapshot. |
| Configurable PR gates, saved draft comparisons and VS Code commands | v1.1.3 | Keep the default gate or list every required check. Reload the dashboard. Run the extension from source. |
| Automatic agent lookup, service reconciliation and Git-bound SCIP refresh | v1.1.5 | Refresh indexes with the original options and matching exports. Republish shared replicas and restart MCP clients. |
| Team workspace selection, dependency maps and Enterprise directories | v1.1.9 | [Upgrade clients and publishers](architecture/ORGANIZATION.md#upgrade-and-recover), refresh indexes and configure the directory before enabling team access checks. |

See the [upgrade commands](GUIDE.md#upgrade-contextvoyage) and [Enterprise backup instructions](architecture/ENTERPRISE.md#back-up-and-upgrade).
