# From source snapshots to agent answers

[Watch a 48-second walkthrough](https://linson007.github.io/depvoyage/how-it-works.html) or read the steps alongside it. Follow a Python publish call through parsing, relationship extraction and SQLite to a local MCP `review_change` request. The example reads the indexed state before an edit.

Follow a removal from Git to the review. The index records the Orders publication and the Shipping subscription. A Git comparison reads the selected edit and checks the saved relationships. Open the previous subscriber at `shipping/listener.py:1` and verify the revision before contacting its owner.

## The two paths through DepVoyage

```mermaid
flowchart TB
    subgraph Refresh
        Pins["Revision pins or Kubernetes deployments"] --> Git
        Git["Local Git commits"] --> Reader["Changed blobs"]
        Tree["Working files"] --> Reader2["File hashes"]
        Reader --> X["Source and contract extractors"]
        Reader2 --> X
        OTLP["OTLP export folder"] --> R["Filter by environment and age"]
        X --> W["SQLite transaction"]
        R --> W
    end
    W --> DB[("One index per access boundary")]
    Exports["Graphify graph.json and Repowise contracts.json"] --> P["Operator import"]
    P --> DB
    DB --> V["Scoped change plan"]
    V --> H["Private HTML snapshot"]
    subgraph Query
        Agent["Coding agent"] --> M["MCP stdio"]
        Agent --> HTTP["Streamable HTTP and bearer token"]
        HTTP --> G
        M -->|shared host| G["Gateway and policy"]
        M -->|private index| Q["Graph tools"]
        G --> Q
        CLI["Command line"] --> Q
        Web["Private local dashboard"] --> Q
        Web --> Jobs["Workspace refresh jobs"]
        Jobs --> Reader2
    end
    Q -->|read snapshot| DB
```

Use local working files for unfinished edits. Use Git mode for reproducible committed snapshots. The optional poller reads local Git revisions and telemetry exports. It can select revisions from [Kubernetes deployment metadata](CONTEXT.md#choose-the-right-revision). For shared access, configure the [HTTP resource server](../GATEWAY.md#streamable-http) or Unix gateway. Only separate operator commands can request [model grading](CONTEXT.md#filter-review-suggestions-in-shadow-mode).

## Method retrieval for agents

A full or compact MCP client can ask [`locate_code` for method context](CONTEXT.md#retrieve-method-context). The CLI uses the same registry. The query runs on one SQLite read snapshot. Visible source chunks supply lexical and optional local vector matches. Named regions map hits to declarations, then the native graph supplies neighboring sites. The ranker reads recent visible Git subjects when retained. It returns pointers so the agent can request only the lines it needs. Generation stays with the client.

```mermaid
flowchart LR
  Q[Question] --> R{Input}
  R -->|Frame or identifier| A[Exact lookup]
  R -->|Prose| B[Lexical and optional vector search]
  A --> M[Visible methods]
  B --> M
  M --> E[One-hop evidence]
  E --> P[Rank and fit citations]
  P --> V[Verify with file_at]
```

## Team and organization boundaries

[Teams](SMALL_TEAM.md) groups selected checkouts into one local graph. [Enterprise](ORGANIZATION.md) stores an independent organization directory with a many-to-many relationship between teams and repositories. One primary assignment, contributor lists and more specific file ownership allow shared repositories to be indexed once. The operator can use either a private Git coordinator or signed publishers and a synchronized graph.

The query layer applies folder grants and any explicit membership restrictions, then loads visible ownership overrides into temporary tables on the graph connection. It joins consumers to providers using visible contracts and code references. A dependency map follows service paths before projecting links onto repositories or teams. The visible ownership digest participates in pagination. Changing assignments does not rewrite source facts.

## Batch workflows and file exchanges

The [Spring XML reader](../depvoyage/batch_xml.py) uses namespace-aware parsing and records source line numbers. The [Java reader](../depvoyage/batch_java.py) reuses the syntax tree. Both write declarations, resource operations and ordered column evidence to `edges`. They store bean names and references as `batch_def` and `batch_ref` in `bindings`. Indexing neither reads the referenced data nor runs the application.

The [batch resolver](../depvoyage/batch.py) runs after effective profile settings have been applied. It rebuilds inferred links on relevant insertions and deletions. A resource reference links to the definition and, when uniquely resolved, to the exact artifact. Cross-service edges need a matching complete remote location. Local paths include their source module or folder. Job and step IDs include their defining source. Shared publications carry the declarations and bindings. Query hosts resolve them again when merging repositories.

The [catalog](../depvoyage/batch_catalog.py) reads visible rows and follows incoming triggers and outgoing work separately. The dashboard, CLI and MCP use the same evidence model. The offline demo embeds only its reviewed Commerce data. Review output keeps previous readers separate from current ones. [Supplied observations](BATCHES.md#supply-external-evidence) are timestamped manifest records.

## Spring injection evidence

The [Java helper](../depvoyage/compiler/AnalyzeJava.java) first collects components, `@Bean` providers and injected variables within a compiler unit. For a call on an injected variable, it compares assignable types, literal qualifiers and explicit conditions, then checks for a unique primary. A factory can be identified even when its returned implementation depends on runtime state.

The [Python compiler adapter](../depvoyage/java_analysis.py) verifies the source paths and suppresses evidence when several calls would collapse into the same stored site. The writer stores the result in `bindings` under the caller, declaration and source line. A Java compiler version change or a new property selection invalidates the compiler facts. The static `java_calls` edge keeps its declared endpoint. The query layer joins visible file digests to the injection and provider locations. Nested grants suppress the bindings. The [Spring guide](SPRING.md) covers the execution model, configuration and limitations.

The optional [closed-world pass](SPRING.md#spring-closed-world) evaluates property switches, literal imports and class or bean conditions before selecting a Spring provider. The mode participates in the compiler fingerprint. The Java helper returns a model flag with the call evidence. Factory inventories use a separate, mutually exclusive mode.

## Framework injection links

The [C# resolver](INJECTION.md#transaction-saves-and-sql) rebuilds `cs_calls` and `queues_event` from per-file declarations and call records in each top-level folder. A queue link carries a separate save citation. Refreshing or deleting the sink invalidates the link. File-local branch alternatives and literal SQL use distinct relationship types. The [payload comparison](ACCURACY.md#cross-language-event-contracts) compares bounded literal paths across revisions and cites visible consumer reads.

For [typed HTTP clients](INJECTION.md#typed-httpclient-and-aspire), the C# reader stores relative request templates, origin registrations, imports and Aspire resource paths. The HTTP resolver joins these facts within a top-level checkout and looks up the method and path in the selected provider. Multiple possible destinations suppress the join. A new host registration invalidates the result even if the user has only changed the startup file.

The [ASP.NET Core reader](INJECTION.md#aspnet-core-routes) stores literal handler templates alongside file-local token, convention and transformer facts. The [HTTP resolver](../depvoyage/http_links.py) derives the effective path before disambiguating routes and matching service hosts. Replacing a convention can invalidate links without changing a controller. Configuration citations on both sides of the join protect nested grants. Source-free replicas can rebuild the joins from those facts.

[FastAPI, NestJS and .NET](INJECTION.md) use an additional relationship called `injects`. Python AST and TypeScript and C# syntax trees produce file-local records in `bindings`. The [resolver](../depvoyage/injection.py) groups them by top-level scope. It follows FastAPI dependencies from route functions, checks Nest module membership and exports, and joins [C# registrations](../depvoyage/dotnet.py) to constructor parameters using visible namespaces. A unique supported match creates an inferred consumer-to-provider link with its own evidence. Provider and registration changes participate in reverse impact traversal.

Staged refreshes mark this resolver dirty on insertion or removal of an input. Joins are rebuilt in the writer transaction, including links from unchanged consumers. Private replica publication repeats the join. Nested grants suppress these links and their proof rows. The optional [Spring runtime experiment](ACCURACY.md#spring-runtime-validation) runs separately from all indexing, dashboard and gateway processes.

## Managed workspaces and shared graphs

The [local dashboard](../depvoyage/web.py) and project commands use a private catalog to select a workspace. [Refresh jobs](../depvoyage/jobs.py) stage files from its active worktrees and commit updates together. Readers can keep using the previous snapshot during parsing. A [selective refresh](../GUIDE.md#refresh-individual-repositories) retains the other checkouts, including their recorded history. The standalone `index` command writes to its own database.

[Repository reports](../depvoyage/insights.py) derive health, architecture and Git activity from visible facts. [File impact](../depvoyage/impact.py) groups dependents and adds [test suggestions](../depvoyage/test_selection.py). Branch comparison builds two temporary indexes for one repository and leaves the active workspace unchanged.

In a [shared deployment](ENTERPRISE.md), CI publishes signed repository facts to the hub. Query hosts synchronize a local SQLite graph. The private dashboard can open the full graph read-only with `depvoyage web --graph PATH`. Use the gateway to enforce reader grants.

## Why an index is useful

Imagine 500 checkouts and 100 agent questions. A full search for each question repeatedly reads unrelated files. DepVoyage pays the parsing cost during refresh. A query reads SQLite terms, relationships and short evidence lines. Git mode checks each checkout's current commit and reads changed blobs. Directory discovery and Git invocations still cost time, even when no files change.

The [database view](DATABASE.md) reads application schema facts from the same scoped graph. The SQL and mapper parsers emit local declarations and references. Refresh qualifies table and column identities, then resolves unique MyBatis interface links and bare fields in joins against indexed DDL. Each query host rebuilds these links after merging publications. Source files supply the evidence. DepVoyage never opens an application database to discover its schema.

These tables illustrate how the index answers common questions.

| Table | Role | Example |
| --- | --- | --- |
| history | Recent commit IDs and times for indexed paths when available | Files frequently changed together |
| revisions | Last indexed commit for a checkout | orders/ → commit SHA |
| files | File digest and parse failure, if any | warehouse/release.py |
| edges | A directed fact and its source location | handler consumes topic |
| words | Terms used to discover starting nodes | cancellation → cancel |
| excerpts | Up to 400 characters from an evidence line | HTTP call at line 9 |
| bindings | Store typed facts used to join declarations, calls, routes, service ownership, deployment metadata and RPCs | imported function → named parameter |
| regions, flows | Group evidence by enclosing syntax and store bounded control and value flow | function → if block |
| incidents | Normalized runtime observations | trace span → service and revision |
| changes_at_head, file_stats | Changed paths at HEAD and per-file statistics | changed checkout file |
| concepts | Authorized label candidates and optional embeddings | order cancellation |
| call_gaps | Unresolved compiler calls and bounded location samples | external library call |
| chunks, code_search, code_trigrams | Optional source slices, full-text search and substring lookup | Up to 16 lines with a declaration header and optional region alignment |
| occurrences | Optional SCIP symbol locations bound to Git revisions | A Java interface implementation |
| spring_settings, spring_specs | Selected profile settings and generated API documents | A QA topic override and a pinned OpenAPI spec |
| provider_links | Optional imported edges bound to both indexed files | Graphify caller and callee |
| provider_terms | Lookup terms for visible imported relationships | Repowise contract ID |
| metadata | Extraction format and parser availability | change triggers rebuild |

The graph joins independent facts through shared identifiers. For example, changing a topic in a properties file changes the path from publisher to subscriber without rewriting either source file. An exact name match can also join unrelated clusters. Keep different environments separate.

## One query, step by step

```mermaid
sequenceDiagram
    participant A as Agent
    participant G as Gateway
    participant Q as Graph tools
    participant D as SQLite
    A->>G: analyze_impact with intent
    G->>G: Resolve caller and load grants
    G->>Q: Restrict evidence by folder
    Q->>D: Find starting nodes and traverse links
    D-->>Q: Facts from one snapshot
    Q-->>G: Candidate paths and evidence references
    G->>G: Record tool outcome
    G-->>A: Bounded result
    A->>G: get_evidence with path, line and digest
    G->>G: Check grants again
    G->>D: Retrieve matching indexed line
    D-->>G: Excerpt or missing reference
    G-->>A: Untrusted text or error
```

An edge records the source expression. Traversal follows potential effects. For example, a consumer *consumes* a topic, so a forward search from that topic follows the edge in reverse. Configuration links work in either direction. A bounded search can stop before finding an alternate path.

## When to use provider evidence

`analyze_impact` and `find_path` use native facts. [Combined exploration and planning](PROVIDERS.md#agent-interface) also read current imported relationships from SQLite. An agent can inspect one normalized link through `provider_evidence`. An operator can separately [query the live provider servers](PROVIDERS.md#live-lookups). Their search results stay outside the policy registry.

Native refresh and each provider import are separate transactions. During an update, an agent may see new source facts before the corresponding provider export arrives. Check `provider_status` for active, stale and attested counts. Inspect both endpoint revisions with `provider_evidence`. A failed import preserves the previous provider generation.

## Failure and trust boundaries

- A Git read failure aborts the refresh. The previous committed snapshot remains available. A syntax error removes stale facts for that file and records an extraction error.
- A file digest prevents an old reference from silently returning a newer line. A result from an earlier query may still describe a previous revision.
- The shared gateway scopes evidence by originating folder. A permitted file can still mention a private system. Use separate databases where naming alone is sensitive. Anyone who can read SQLite directly can bypass the gateway.
- Treat every excerpt as untrusted data. Neither the indexer nor an agent should run instructions found in source text.
- Deployment, identity, and telemetry decisions belong to the operator. See [access controls](../GATEWAY.md) and [refresh options](../GUIDE.md#keep-the-index-current).

## Review evidence and dashboard reads

[Relation policies](../depvoyage/relations.py) describe traversal direction, provenance, contract changes and which joins need rebuilding. [Typed review results](../depvoyage/assessment.py) keep traversal, visible evidence limits, index time and selected-file checks separate. [Snapshot metadata](../depvoyage/evidence.py) identifies the visible generation. Paged queries can reject a continuation when that generation changes. The [PR command](ENTERPRISE.md#choose-pr-gate-checks) and [release gate](ENTERPRISE.md#enforce-the-release-policy) apply different decision rules to the evidence.

[Git review](SMALL_TEAM.md#review-git-edits) overlays selected Git or working files on a temporary copy of the workspace index. Indexed `review_change` reads the visible graph. Its compare mode uses a bounded [managed baseline](CONTEXT.md#focused-review-profile) in SQLite. The private dashboard keeps [saved drafts](SMALL_TEAM.md#compare-saved-reviews) separately in browser storage. Clearing those drafts leaves the managed baseline intact.

The [local workspace editor](../depvoyage/web.workspaces.js) requests the saved scope and a fingerprint of the current checkout inventory. Preview and reindex validate the same selection. The saved top-level list and directory exclusions are independent. The dashboard takes the normal refresh lock before replacing a selection or [deleting a managed index](../depvoyage/workspace_admin.py). Deletion checks a second confirmation against the catalog, file identity, generation and job, closes the dashboard reader and checks SQLite access before removing managed files. Git operations and shared publications are outside this deletion path.

The private browser uses one serialized read-only SQLite connection for summary and inventory requests. Each request takes a new read transaction. A database identity change or a change to SQLite’s data version invalidates derived data. Ordinary connections compare the actual visible inputs, including ownership rules, test annotations and activity. Live Git status and maintenance findings are computed separately. The cache saves repeated work at the expense of memory and first-read latency. Stop readers and checkpoint the WAL before replacing a database file. Normal refresh uses transactions.

## Code map

| Workflow | Code |
| --- | --- |
| Index and refresh | [CLI and MCP dispatch](../depvoyage/engine.py), [background refresh jobs](../depvoyage/jobs.py), [staging and publication](../depvoyage/staging.py), [scheduled sync](../depvoyage/sync.py) |
| Select and read sources | [Folder selection](../depvoyage/folders.py), [Git worktrees](../depvoyage/worktrees.py), [Git snapshots](../depvoyage/git_sources.py), [workspace onboarding](../depvoyage/onboarding.py) |
| Extract and import facts | [Native extractors](../depvoyage/extractors.py), [language adapters](../depvoyage/languages.py), [provider adapters](../depvoyage/providers/) |
| Query and explore | [Graph and tool registry](../depvoyage/graph.py), [impact queries](../depvoyage/impact.py), [service declarations](../depvoyage/services.py), [architecture insights](../depvoyage/insights.py), [flow slices](../depvoyage/flow.py) |
| Plan and review changes | [Evidence and policy planning](../depvoyage/planning.py), [test selection](../depvoyage/test_selection.py), [reviews](../depvoyage/review.py), [change reports](../depvoyage/change_report.py), [pinned views](../depvoyage/views.py), [interface comparison](../depvoyage/compatibility.py) |
| Review files and requirements | [Git and indexed reviews](../depvoyage/change_review.py), [baseline and simulations](../depvoyage/review_service.py), [policy and test guidance](../depvoyage/review_guidance.py), [VS Code commands](../editors/vscode/extension.js) |
| Report in CI | [PR comparison](../depvoyage/pr_report.py), [gate checks and summaries](../depvoyage/ci_report.py), [optional delivery](../depvoyage/ci_publish.py) |
| Investigate incidents | [Normalize incident evidence](../depvoyage/incidents.py), [correlate previous failures](../depvoyage/correlation.py) |
| Serve dashboards | [Local dashboard server](../depvoyage/web.py), [dashboard queries](../depvoyage/dashboard_views.py), [inventory paging](../depvoyage/dashboard_browse.py), [draft editor](../depvoyage/web.review.js), [review history](../depvoyage/web.tasks.js), [offline report](../depvoyage/dashboard.py) |
| Operate shared deployments | [Hub ingest and replication](../depvoyage/hub.py), [scoped gateway](../depvoyage/gateway.py), [release governance](../depvoyage/governance.py), [shared review portal](../depvoyage/portal.py) |
