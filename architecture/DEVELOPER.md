# Developer reference

[Find the implementation](#code-map) · [Trace a request](#one-query-step-by-step) · [Follow a refresh](#the-two-paths-through-contextvoyage)

The [architecture overview](SYSTEM.md) explains the five capabilities. The inventory below describes index format 35. Use the page’s source link to check the matching implementation revision.

## SQLite tables

These are internal tables in ContextVoyage’s index. The [database guide](DATABASE.md) covers application schemas discovered from source. For supported queries, use the [CLI or MCP tools](../GUIDE.md) instead of depending on the internal schema.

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

The [database view](DATABASE.md) reads application schema facts from the same scoped graph. The SQL and mapper parsers emit local declarations and references. Refresh qualifies table and column identities, then resolves unique MyBatis interface links and bare fields in joins against indexed DDL. Each query host rebuilds these links after merging publications. Source files supply the evidence. ContextVoyage never opens an application database to discover its schema.

## Code map

| Workflow | Code |
| --- | --- |
| Index and refresh | [CLI and MCP dispatch](../contextvoyage/engine.py), parser and grouped help in `cli.py`, file checks and timing in `refresh.py`, [background jobs](../contextvoyage/jobs.py), [staging and publication](../contextvoyage/staging.py), [scheduled sync](../contextvoyage/sync.py) |
| Select and read sources | [Folder selection](../contextvoyage/folders.py), [Git worktrees](../contextvoyage/worktrees.py), [Git snapshots](../contextvoyage/git_sources.py), [workspace onboarding](../contextvoyage/onboarding.py) |
| Extract and import facts | [Native extractors](../contextvoyage/extractors.py), [language adapters](../contextvoyage/languages.py), [provider adapters](../contextvoyage/providers/) |
| Query and explore | [Graph and tool registry](../contextvoyage/graph.py), [impact queries](../contextvoyage/impact.py), [service declarations](../contextvoyage/services.py), [architecture insights](../contextvoyage/insights.py), [flow slices](../contextvoyage/flow.py) |
| Answer a coding question | [Explore lookup, callers and paths](../contextvoyage/agent_context.py), optional prompt reduction in `explore_session.py`, [profile selection](../contextvoyage/onboarding.py), verification and removal in `client_lifecycle.py`, [checked Commerce requests](../scripts/site_tour.py) |
| Plan and review changes | [Evidence and policy planning](../contextvoyage/planning.py), [test selection](../contextvoyage/test_selection.py), [reviews](../contextvoyage/review.py), [change reports](../contextvoyage/change_report.py), [pinned views](../contextvoyage/views.py), [interface comparison](../contextvoyage/compatibility.py) |
| Review files and requirements | [Git and indexed reviews](../contextvoyage/change_review.py), [baseline and simulations](../contextvoyage/review_service.py), [policy and test guidance](../contextvoyage/review_guidance.py), [VS Code commands](../editors/vscode/extension.js) |
| Report in CI | [PR comparison](../contextvoyage/pr_report.py), [gate checks and summaries](../contextvoyage/ci_report.py), [optional delivery](../contextvoyage/ci_publish.py) |
| Investigate incidents | [Normalize incident evidence](../contextvoyage/incidents.py), [correlate previous failures](../contextvoyage/correlation.py) |
| Serve dashboards | [Local dashboard server](../contextvoyage/web.py), [dashboard queries](../contextvoyage/dashboard_views.py), [inventory paging](../contextvoyage/dashboard_browse.py), [draft editor](../contextvoyage/web.review.js), [review history](../contextvoyage/web.tasks.js), [offline report](../contextvoyage/dashboard.py) |
| Operate shared deployments | [Hub ingest and replication](../contextvoyage/hub.py), [scoped gateway](../contextvoyage/gateway.py), [release governance](../contextvoyage/governance.py), [shared review portal](../contextvoyage/portal.py), optional scoped downloads and private comparison in `published_review.py` |

## The two paths through ContextVoyage

```mermaid
flowchart TB
    accTitle: Index refresh and query paths
    accDescr: Extractors process selected Git blobs or working files. A transaction stores facts and filtered observations in SQLite. The CLI, dashboard and agents read a snapshot. Shared requests pass through gateway policy.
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

## Managed workspaces and shared graphs

The [local dashboard](../contextvoyage/web.py) and project commands use a private catalog to select a workspace. [Refresh jobs](../contextvoyage/jobs.py) stage files from its active worktrees and commit updates together. Readers can keep using the previous snapshot during parsing. A [selective refresh](../GUIDE.md#refresh-individual-repositories) retains the other checkouts, including their recorded history. The standalone `index` command writes to its own database.

[Repository reports](../contextvoyage/insights.py) derive health, architecture and Git activity from visible facts. [File impact](../contextvoyage/impact.py) groups dependents and adds [test suggestions](../contextvoyage/test_selection.py). Branch comparison builds two temporary indexes for one repository and leaves the active workspace unchanged.

In a [shared deployment](ENTERPRISE.md), CI publishes signed repository facts to the hub. Query hosts synchronize a local SQLite graph. The private dashboard can open the full graph read-only with `contextvoyage web --graph PATH`. Use the gateway to enforce reader grants.

## Method retrieval for agents

For [Explore](AGENT_CONTEXT.md), the CLI command `contextvoyage explore` and the MCP tool `contextvoyage_explore` use the same [implementation](../contextvoyage/agent_context.py). The answer combines visible evidence, suggested tests, ownership and permitted excerpts within a byte budget. The one-tool profile exposes only this call. Full also exposes the individual lookup tools.

A full or compact MCP client can ask [`locate_code` for method context](CONTEXT.md#retrieve-method-context). The CLI uses the same registry. The query runs on one SQLite read snapshot. Visible source chunks supply lexical and optional local vector matches. Named regions map hits to declarations, then the native graph supplies neighboring sites. The ranker reads recent visible Git subjects when retained. It returns pointers so the agent can request only the lines it needs. Generation stays with the client.

```mermaid
flowchart LR
    accTitle: Method retrieval and source checks
    accDescr: Frames and identifiers use exact lookup. Prose uses lexical or optional vector search. The tool ranks visible methods and nearby evidence before a file_at check.
  Q[Question] --> R{Input}
  R -->|Frame or identifier| A[Exact lookup]
  R -->|Prose| B[Lexical and optional vector search]
  A --> M[Visible methods]
  B --> M
  M --> E[One-hop evidence]
  E --> P[Rank and fit citations]
  P --> V[Verify with file_at]
```

## One query, step by step

```mermaid
sequenceDiagram
    accTitle: Two requests to verify an impact result
    accDescr: The gateway checks grants before impact traversal, audits the result and returns references. A second grant check precedes an excerpt lookup by path, line and digest.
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

## Team and organization boundaries

[Teams](SMALL_TEAM.md) groups selected checkouts into one local graph. [Enterprise](ORGANIZATION.md) stores an independent organization directory with a many-to-many relationship between teams and repositories. One primary assignment, contributor lists and more specific file ownership allow shared repositories to be indexed once. The operator can use either a private Git coordinator or signed publishers and a synchronized graph.

The query layer applies folder grants and any explicit membership restrictions, then loads visible ownership overrides into temporary tables on the graph connection. It joins consumers to providers using visible contracts and code references. A dependency map follows service paths before projecting links onto repositories or teams. The visible ownership digest participates in pagination. Changing assignments does not rewrite source facts.

## When to use provider evidence

`analyze_impact` and `find_path` use native facts. [Combined exploration and planning](PROVIDERS.md#agent-interface) also read current imported relationships from SQLite. An agent can inspect one normalized link through `provider_evidence`. An operator can separately [query the live provider servers](PROVIDERS.md#live-lookups). Their search results stay outside the policy registry.

Native refresh and each provider import are separate transactions. During an update, an agent may see new source facts before the corresponding provider export arrives. Check `provider_status` for active, stale and attested counts. Inspect both endpoint revisions with `provider_evidence`. A failed import preserves the previous provider generation.

## Review evidence and dashboard reads

[Relation policies](../contextvoyage/relations.py) describe traversal direction, provenance, contract changes and which joins need rebuilding. [Typed review results](../contextvoyage/assessment.py) keep traversal, visible evidence limits, index time and selected-file checks separate. [Snapshot metadata](../contextvoyage/evidence.py) identifies the visible generation. Paged queries can reject a continuation when that generation changes. The [PR command](ENTERPRISE.md#choose-pr-gate-checks) and [release gate](ENTERPRISE.md#enforce-the-release-policy) apply different decision rules to the evidence.

[Git review](SMALL_TEAM.md#review-git-edits) overlays selected Git or working files on a temporary copy of the workspace index. Indexed `review_change` reads the visible graph. Its compare mode uses a bounded [managed baseline](CONTEXT.md#focused-review-profile) in SQLite. The private dashboard keeps [saved drafts](SMALL_TEAM.md#compare-saved-reviews) separately in browser storage. Clearing those drafts leaves the managed baseline intact.

The [local workspace editor](../contextvoyage/web.workspaces.js) requests the saved scope and a fingerprint of the current checkout inventory. Preview and reindex validate the same selection. The saved top-level list and directory exclusions are independent. The dashboard takes the normal refresh lock before replacing a selection or [deleting a managed index](../contextvoyage/workspace_admin.py). Deletion checks a second confirmation against the catalog, file identity, generation and job, closes the dashboard reader and checks SQLite access before removing managed files. Git operations and shared publications are outside this deletion path.

The private browser uses one serialized read-only SQLite connection for summary and inventory requests. Each request takes a new read transaction. A database identity change or a change to SQLite’s data version invalidates derived data. Ordinary connections compare the actual visible inputs, including ownership rules, test annotations and activity. Live Git status and maintenance findings are computed separately. The cache saves repeated work at the expense of memory and first-read latency. Stop readers and checkpoint the WAL before replacing a database file. Normal refresh uses transactions.

## Failure and trust boundaries

- A Git read failure aborts the refresh. The previous committed snapshot remains available. A syntax error removes stale facts for that file and records an extraction error.
- A file digest prevents an old reference from silently returning a newer line. A result from an earlier query may still describe a previous revision.
- The shared gateway scopes evidence by originating folder. A permitted file can still mention a private system. Use separate databases where naming alone is sensitive. Anyone who can read SQLite directly can bypass the gateway.
- Treat every excerpt as untrusted data. Neither the indexer nor an agent should run instructions found in source text.
- Deployment, identity, and telemetry decisions belong to the operator. See [access controls](../GATEWAY.md) and [refresh options](../GUIDE.md#keep-the-index-current).
