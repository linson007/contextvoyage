# Shared access on Linux and macOS

The [CLI skill](architecture/AGENT_CONTEXT.md#install-the-cli-skill) uses a local index under the shell account. Keep gateway-only agents on the authorized MCP connection without local index access.

For the ContextVoyage rename, use the MCP server name `contextvoyage` and update explicit Explore grants to `contextvoyage_explore`. Configure the issuer and gateway together using the `contextvoyage:` scope names.

| Client | Transport | Identity and requirements |
| --- | --- | --- |
| One local agent | [stdio](GUIDE.md#connect-a-coding-agent) | Core CLI and the selected local workspace |
| Several accounts on a host | [Unix relay](#deploy-for-separate-accounts) | Peer UID and operator grants, optional [federation](architecture/IDENTITY.md) |
| Remote MCP client | [Streamable HTTP](#streamable-http) | `http` extra, issuer policy and an access token |

[Try the gateway under your own account](#try-it-under-your-own-account) before deploying it for other users. In the exercise, verify that Fulfilment is visible, Partners is hidden and revoking the grant removes access. [Check the identity rules](architecture/IDENTITY.md) if a signed subject has narrower access.

The 1.x local workflow is stable. Treat shared deployment as a controlled pilot. Before rolling out an upgrade, [rehearse recovery](architecture/READINESS.md#upgrade-and-rollback), compare tool grants and verify that each test identity can read only its authorized evidence. Retest with tokens issued and revoked by the intended provider.

For folder grants inside a Git checkout, index with `--compiler-scope restricted` and keep that flag on sync. Repository-wide indexes reject folder grants. Upgrade readers before writers. For grants to entire sibling checkouts, use [workspace scope](architecture/COMPILER.md#choose-a-compiler-scope).

For a single trusted developer, use the standalone server in [the user guide](GUIDE.md). For multiple OS accounts on one host, the optional gateway owns the database. Agents run a stdio relay that only needs access to a Unix socket.

The retained-line fallback for `get_evidence` applies only to the local `--review-tools` server. Gateway clients still need a stored fact excerpt or a separate grant for `file_at` to read retained source.

The gateway reads the connecting process's effective UID using [Linux SO_PEERCRED](https://man7.org/linux/man-pages/man7/unix.7.html) or [macOS getpeereid](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man3/getpeereid.3.html). Each request opens a new connection, reloads the policy and uses a fresh read-only database connection. A policy change applies to the next request. In-flight calls can complete.

To require both a trusted Unix account and a signed access token, see [federated access](architecture/IDENTITY.md).

After changing [service mappings](architecture/ENTERPRISE.md#name-your-services), test both full and restricted queries. A TypeScript endpoint-table link requires access to its builder and platform mapping. Registry defaults describe services and do not grant access. Keep Java source groups within one top-level folder.

## Optional semantic cache

Set `CONTEXTVOYAGE_VECTOR_CACHE_MIB=128` in the gateway process environment and restart to try [cached exact search](architecture/SHADOW.md#concurrent-snapshots-and-search). The default is 0, with a maximum of 4096 per process. No extra dependencies beyond the semantic model are required. Keep it off for highly variable grants or tight memory budgets. The estimate covers retained vectors and identifiers. Cold builds, concurrent requests, sorting and the model need additional memory. Oversized entries fall back to streaming. The process remembers up to 256 oversized keys so repeat searches skip failed allocations. Changes to the visible generation or grants trigger a new size check. Adjacent chunks share path and digest strings within each authorized matrix. This reduces retained identifiers while keeping each grant separate. Cache hits can proceed while a different matrix is built. Concurrent cold builds remain serialized. Compare timings and access scopes before rollout.

An authorized folder with no visible code chunks returns empty semantic matches without loading the encoder. Visible code without embeddings still requires a semantic index. See the [mixed-grant replay](architecture/SHADOW.md#rounds-21-through-40).

## Method context permissions

Upgrade all gateway and replica readers before enabling [Kotlin JVM analysis](architecture/COMPILER.md#kotlin-jvm-calls). Older gateways refuse snapshots with the `35+kt` marker. Use restricted compiler scope for folder grants. Verify that a caller inside the grant cannot expose a destination in another folder through search or graph traversal. Disable the option at the writer and republish before rolling the gateway back.

For [compacted Git replicas](architecture/OPERATIONS.md#compact-a-read-only-replica), keep direct database access private. Reconnect on a grant change. Compare a known positive and a denied lookup on each host before directing traffic to it. Measure grant setup as well as warm queries.

When a client selects [planned lookup](architecture/CONTEXT.md#plan-a-multi-part-lookup), the extra lexical search runs under the same grants and snapshot. The retry reuses a request-local scoped FTS index when it fits. Larger scopes may scan visible matches twice. MCP omits a `locate_code` next step outside the effective tool list.

A grant for `locate_code` also permits [method context](architecture/CONTEXT.md#retrieve-method-context). Review that grant before upgrading. It can return visible method identifiers, neighboring relationships and citation metadata, and use retained Git subjects for ranking. Source reads still require `file_at`. Restart gateway readers and reconnect clients. Test a denied caller as well as an allowed method after refreshing region-aligned indexes. For a configured topic, verify that the setting citation disappears when its folder is excluded. A visible listener alone cannot establish the effective deployment value.

## Keep a review on one snapshot

For a signed hub, check [branch expectations and reconciliation](architecture/OPERATIONS.md#reconcile-a-branch-head) independently of deployment and release pins. A stale or uncertain head can hide a consumer. `index_status` lists visible `uncertain_repositories`. Reviewers should restart after synchronization.

Pass the first response's `snapshot_info.generation` as `expected_generation` on every subsequent page. Equivalent synchronized readers can serve one review when their publication digests, environment, source setting, assignments, freshness, analysis version and grants agree. A host-local last-refresh time can differ. Rejected publications and missing deployed facts can retain different last-good data. Those snapshots cannot establish cross-host equivalence. Restart from page one if a continuation is rejected.

During a rolling upgrade use request affinity or a single query endpoint. Keep directory mode on one query replica. Rebuild and compare grants and page results on every host before balancing traffic. [Read the upgrade and rollback procedure](architecture/READINESS.md#upgrade-and-rollback).

## Serve a team directory

For the [Enterprise directory](architecture/ORGANIZATION.md#control-access-and-delegated-administration), add `--organization /state/private/organization.sqlite` to the gateway command. The HTTPS gateway serves `/organization` and its same-origin API separately from `/review`. Forward both the page and its subpaths through the existing TLS proxy. Use a single authoritative directory. Keep the loopback operator dashboard private.

For directory reads, grant `dependency_map`, `contextvoyage:read` and at least one whole repository. Allow `file_at` and `impact_summary` separately for citation and impact controls. Partial grants still scope MCP reads to folders. Scoped maps only connect visible endpoints. Remote administrators also need `contextvoyage:admin`, their registered caller ID and complete directory repository grants. Team owners with `contextvoyage:manage` can queue or cancel managed jobs on their primary repositories. Neither role authorizes release decisions.

For [batch and file evidence](architecture/BATCHES.md), add `list_batches` to the caller's allowed tools when appropriate. Grant `expand_node`, `file_at`, `dependency_map` and `impact_summary` independently. Folder restrictions apply to cited files, bean links and counts. A nested grant omits method bridges that could reveal a hidden XML class binding. The catalog grants no scheduler or storage access.

Test with a visible writer and an excluded reader before rollout. For a [configured job name](architecture/BATCHES.md#check-a-configured-job-name), repeat the query with the Java folder alone. A name supplied only by the excluded properties file should revert to `?`. Check that a parent template in an excluded sibling module is absent from the evidence trail.

Read **indexed**, **missing** and **stale** as revision coverage. **Degraded** means the applied revision has a visible parse failure. **Analysis unknown** means the host lacks the file facts to answer. See [analysis health and repair](architecture/ORGANIZATION.md#separate-applied-revisions-from-analysis-health). The directory, map and portal filter before counting. A source-free publication may carry path and parser metadata. Source access still requires permitted retained source.

[Interactive Enterprise setup](architecture/ORGANIZATION.md#interactive-enterprise-setup) opens a private loopback dashboard on the operator host. Use `contextvoyage init --terminal` for the text menu. Keep the setup link private. Registration deletion requires local confirmation and is unavailable through the gateway. Removing a team assignment retains access rules. Deleting the registration removes its directory access list but leaves issuer and gateway grants in place.

Both gateways reload assignments on each request. Team access enforcement intersects explicit repository access and membership with existing grants. Enable federation first. A UID alone supplies no team identity. Empty access lists deny the repository in this mode. Verify a reader, team operator and revoked identity across MCP, directory and review before rollout. Local commands with direct database access run as the trusted operator.

The private dashboard's [workspace actions](GUIDE.md#manage-repositories-and-delete-a-workspace) are available only on the operator host. The gateway exposes no endpoint for adding local checkouts or deleting local indexes. Review grants after any scope change. Stop the gateway before deleting its index and update the database path before restarting it. A file owner or directory assignment in **Connections** describes responsibility. Access still depends on grants and any configured membership checks.

Managed jobs queued from the directory portal are processed by the [organization’s Git worker](architecture/ORGANIZATION.md#index-and-refresh-repositories). [Private worker code search](architecture/ORGANIZATION.md#search-code-in-locally-managed-repositories) can be enabled on the operator host. For signed deployments, use the [source publication and query-host settings](architecture/ENTERPRISE.md#share-searchable-source).

## Sharing imported evidence

Import [Graphify and Repowise exports](architecture/PROVIDERS.md#use-existing-exports) as the database operator. Agents behind the gateway can use `provider_status`, `explore_dependencies`, `provider_evidence` and `plan_business_change` against the resulting snapshot. A relationship needs both its source and peer files in the caller’s scope. If one side is absent, the agent cannot retrieve that link by its evidence key.

Keep [live provider queries](architecture/PROVIDERS.md#live-lookups) and dashboard generation under operator control. Neither command authenticates against the socket. The private dashboard's repository filters, including **API & events**, work within the entire index opened by the operator. Gateway grants govern gateway sessions. A generated HTML file contains the evidence visible when it was created. Revoking a grant cannot retract a copy already shared.

## Try it under your own account

From the repository root, use a new private directory for this exercise.

```sh
mkdir -m 700 .contextvoyage
python3 -m contextvoyage --db .contextvoyage/example.sqlite index example
printf '{"users":{"%s":["fulfilment"]}}\n' "$(id -u)" > .contextvoyage/policy.json
python3 -m contextvoyage.gateway serve --socket .contextvoyage/mcp.sock \
  --db .contextvoyage/example.sqlite --policy .contextvoyage/policy.json \
  --audit .contextvoyage/requests.audit.jsonl
```

In another terminal, start the relay or configure your MCP client with absolute paths.

```json
{
  "mcpServers": {
    "contextvoyage": {
      "command": "/path/to/.venv/bin/python",
      "args": ["-m", "contextvoyage.gateway", "relay", "--socket", "/path/to/.contextvoyage/mcp.sock"]
    }
  }
}
```

Ask for the impact of order cancellation. Only evidence originating under `fulfilment/` is visible. Add `partners` to the folder list and repeat to include the guide. Replace the list with `[]` to revoke access. Stop the gateway with Ctrl-C.

## Deploy for separate accounts

- Run the gateway and indexer as a dedicated service account. Keep code, Python environment, policy, database, audit file and parent directories protected from client writes. Keep the database and log private to the service account (0600). Exclude all service state from the indexed inputs. Avoid sharing an OS account across users.
- Put the socket in a separate service-owned directory with group traversal permission and no group or public writes. Use the intended client group for the socket (0660). Check group ownership after startup. Grant clients read access to a trusted copy of the relay code. Do not grant database or checkout access through that group.
- Map numeric UIDs to **exact folders**. With a parent of Git checkouts, each top-level folder represents one checkout. Use a longer path such as `platform/services/orders` to share part of a monorepo. A single Git root uses directories inside that checkout. Root-level files are invisible. Example policy for two accounts follows.

```json
{"users":{"1001":["orders","warehouse"],"1002":["shipping"]}}
```

- Update the service-owned JSON policy by atomic replacement. Empty or invalid grants, unknown UIDs and unreadable policies deny access. Review grants when a directory or UID changes ownership. Allowed source lines can still mention other services. Shared identifiers such as topic names can connect permitted sources.
- The audit file records UID, timestamp, method, recognized tool, processing duration and outcome for tool calls, denied requests and transport rejections. Verified tokens also supply a stable `caller_id` computed as the SHA-256 digest of Python’s default JSON serialization of the issuer and subject pair. Treat this as pseudonymous data. An unauthenticated HTTP rejection has no caller ID. Arguments and returned data are excluded. If the log cannot be written, the gateway withholds tool results. Rotate it in a protected directory. Local logs can be modified by the service account.
- The relay accepts newline-delimited MCP messages up to 64 KiB. The default is 16 active queries. Pending reads use a separate bounded pool and a five-second message deadline. Configure 1–128 with `--workers`. See [capacity testing and rollout](architecture/TEAM.md). Keep the socket local. The optional token check runs on the same host. For SSH session selection and publishing read replicas, see [operations](architecture/OPERATIONS.md).

## Streamable HTTP

The [Enterprise deployment guide](architecture/DEPLOYMENTS.md) covers single-host Compose and Kubernetes. The local Commerce rehearsal uses `--tls-directory` with `tls.crt` and a private `tls.key`. Real shared deployments use a trusted HTTPS proxy with the configured external host and origin. Keep the private setup dashboard and ingest health endpoints outside the proxy. The [readiness checks](architecture/DEPLOYMENTS.md#check-readiness-and-recovery) complement authenticated access tests.

Install the optional `http` extra. Configure the [issuer policy](architecture/IDENTITY.md) with audience `https://context.example/mcp`, trusted public keys, subject grants and issuer `https://id.example`. Grant the dedicated service UID only the folders the server may expose. Each request intersects that ceiling with the authenticated subject's folders and requires the `contextvoyage:read` scope.

```sh
python3 -m contextvoyage.http_gateway --db "$DB" --policy "$UID_POLICY" --audit "$AUDIT" \
  --federation "$ISSUER_POLICY" --origin https://context.example --issuer https://id.example --port 8177
```

The [Commerce portal demo](https://linson007.github.io/contextvoyage/review-portal.html) is a static, read-only example. It accepts no access tokens.

For an approved offline pilot, add `--review-evidence` alongside `--review-state` to enable the [published evidence download](architecture/ENTERPRISE.md#compare-a-private-proposal-with-published-callers). It uses the same whole-repository grants and `impact_summary` permission. The registered release supplies all query paths. No client can supply a proposal. Disable the option for live-only access policies. No additional MCP tool is installed.

For [Compose and Helm](architecture/DEPLOYMENTS.md#optional-evidence-downloads), use the explicit gateway switch in addition to the review portal setting. Both deployments default to disabled downloads.

The independent [live topic option](architecture/DEPLOYMENTS.md#optional-live-topic-comparisons) uses the same HTTPS endpoint and an extra token scope. The CLI calls `/review/api` with `topic_snapshot` and empty parameters. Both the server switch and the scope are required. The response includes sensitive topic metadata within the whole-repository grant. No private proposal is accepted and no write permission is needed.

Add `--review-state reviews.sqlite` to enable the optional [shared Enterprise portal](architecture/ENTERPRISE.md#start-the-shared-portal). Register a plan first. Serve `/review` and its assets and API on the gateway origin. Only registered whole-repository grants participate. Updates require the additional `contextvoyage:review` scope and the registered caller ID. Access to MCP stays read-only. The private `contextvoyage web` server and its Find in Files view are separate and must never be proxied.

When the issuer policy alone should decide access, replace `--policy` with `--token-grants-only`. Every request still needs a valid token.

The service binds to 127.0.0.1 unless you pass `--host`. It accepts 32 concurrent connections. Change that with `--concurrency`. Terminate TLS at a trusted reverse proxy, preserve the public Host, enforce body, rate and timeout limits, and disable logging of authorization headers and request bodies. Expose POST `/mcp` and GET `/.well-known/oauth-protected-resource/mcp` and `/.well-known/oauth-protected-resource`. Any Origin header must exactly match the configured origin. The external authorization server handles client registration, interactive sign-in and token issuance. Use a short-lived access token in the Authorization bearer header. Never place credentials in URLs.

This stateless [MCP HTTP transport](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports) accepts JSON requests with Accept listing both application/json and text/event-stream. It supports version 2025-06-18, JSON responses and 202 for accepted notifications. GET streams are disabled. [Resource discovery](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) points to the configured issuer. Verify user revocation, key rollover and audit availability with the actual proxy and identity provider before rollout.

Use `repository_coverage.issues` to identify applied revisions with unknown or degraded analysis. A metadata-only publication can have zero parse errors. Inspect its supported source and contract inputs before relying on a missing link. Counts on sides listed in `consumer_comparison.incomplete_sides` are lower bounds when present and unavailable when null.

Impact responses summarize visible parse errors and compiler gaps separately from traversal. `analysis.working_tree` remains `unchecked`. Gateway reads never check files on the operator’s disk. Local and remote views can differ with folder grants. For a required release decision, check the complete declared scope on the trusted query host with the [governance gate](architecture/ENTERPRISE.md#enforce-the-release-policy). Upgrade and restart clients and servers for the additional fields. Older gateways may lack timestamps or file membership detail.

## Limit tools and check service health

For a coding agent that needs locations, callers, test suggestions and owner citations, allow [Explore](architecture/AGENT_CONTEXT.md) only in its approved folders. For example, this policy gives the local account access to two folders and one tool.

```json
{"users":{"1001":{"folders":["orders","shipping"],"tools":["contextvoyage_explore"]}}}
```

This grant permits searches against indexed text and returns metadata including matched terms, paths, graph facts and owner identifiers. It omits source windows. To enable excerpts, grant `["contextvoyage_explore","file_at"]` to the same principal at every applicable policy layer. That also grants direct reads of retained files. `get_evidence` alone does not enable these windows. `source=none` is a per-call preference. Authorization comes from server-side grants. Folder arrays with no tool restrictions include new registry entries, so review them before upgrading.

The optional [sites argument](architecture/AGENT_CONTEXT.md#check-exact-relationship-lines) uses the same grants. It can return a path, line and evidence without an excerpt. Verify the permitted folders and source policy with a known allowed and excluded target after a server upgrade.

Use a gateway relay for shared accounts. `serve --explore` is a local profile with direct index access. Check `tools/list` and exercise a visible caller, an excluded caller, a request for excerpts and a revoked grant before rolling out. For follow-ups pin the visible `expected_generation`. Shared sessions rely on published revisions. A client cannot request a server-side comparison with a local checkout. See [team verification](architecture/TEAM.md#exercise-explore-under-load).

Restricted Go gRPC paths require the supporting generated stub, module and applicable registration to be visible. Older indexes without those citations omit these links under grants until refreshed. Keep a separate checkout of generated stubs in scope only for authorized readers. Nested grants can expose same-file C# calls when both methods are visible. Recheck these examples with the intended identities after republication.

The full profile adds [`database_schema`](architecture/DATABASE.md). Grant it explicitly in tool allowlists when readers may inspect table and column names, mappings and citations. Compact and Review profiles are unchanged. Existing `simulate_proposal` grants can return column details and other graph tools can expose the new identifiers. A permitted query can name a table whose declaration is hidden. Interface links require visible mapper evidence. Schema-based inference is suppressed when a supporting schema file is outside the grant. Test both granted and excluded paths after upgrading, republishing and restarting readers.

The operator can enable [closed-world Spring analysis](architecture/SPRING.md#spring-closed-world) during standalone indexing or sync. Readers can see `closed_world` on eligible Spring evidence. Keep replicas for different modes separate. Rebuild and republish after an upgrade. No new gateway input is required. Nested folder grants omit `cs_calls` and `queues_event` because their evidence depends on other files. A visible `may_publish` alternative can still name an event type.

The [Spring factory inventory](architecture/SPRING.md#spring-factory-inventory) is an operator input to standalone indexing and sync. The gateway exposes no upload action for it. Keep indexes for distinct contexts separate. Assisted Java evidence can disclose which factory was active. Nested grants omit Spring selections. [C# contracts](architecture/INJECTION.md#typed-events-and-table-mappings) can reveal event names and table mappings through existing graph queries.

Review existing `locate_code` grants before rollout. Its `auto` task can reveal visible indexed locations, digest and commit IDs, configuration citations, topic names and database identifiers. The `incident` task can include individual observation records. It can resolve a frame against visible indexed paths without opening a client path. Grant `@runtime` separately for synchronized telemetry. Use `reconcile` to see grouped signals. Service associations use visible mappings. A visible client edge can still name an external target. Each inferred Spring path also requires access to its supporting configuration. Compact stdio now lists 12 tools including `locate_code`. This leaves gateway allowlists unchanged. Restart the gateway and test both allowed and excluded paths after refreshing and republishing indexes.

The 1.1 registry adds `explain_dependency`, `suggest_tests`, `check_policy` and `simulate_proposal`. Review grants before upgrading. These tools can reveal visible graph paths, test files, declared policy excerpts and current consumers respectively. A requirement alone can now select mapped implementation files for `review_change`. Restricted calls exclude the private comparison baseline. A generation is scoped to the visible folders. Pin subsequent paged queries using `expected_generation` and restart on rejection. The local `--review-tools` and `--compact` profiles restrict discovery and calls in that stdio session. Neither profile applies gateway grants. Only the local focused profile can fall back to retained source when `get_evidence` finds no matching fact excerpt. Grant `file_at` separately for retained source over the gateway.

Both `plan_business_change` and `review_change` can include native caller and ownership evidence for an exact proposed removal. Review access to both tools before restarting shared servers. Grant `review_change` only to readers authorized for both change impact and declared policy evidence in their visible folders. The combined tool includes these results even if the individual tool names are absent. For impact alone grant `impact_summary`. Restart after upgrading and check discovery under each grant.

A UID or federated subject may keep its existing folder array for all tools or use an object like this one.

```json
{"users":{"1001":{"folders":["orders"],"tools":["index_status","find_path"]}}}
```

When adding [file review](architecture/CONTEXT.md#review-changed-files-with-an-agent) to an existing allowlist, check each permission separately. For example, `list_files` returns visible paths and digests, `impact_summary` reports candidate dependents and `file_at` reads retained source. A local `serve --compact` configuration connects directly to an index and does not apply gateway policy.

`impact_summary` can also return client target names inferred from the reader’s allowed files. A visible caller can name a target outside the grant. Inline TypeScript joins that depend on a service registry, and Spring joins that depend on configuration, require access to their supporting files. Check both the caller and provider grants after refreshing shared indexes.

The optional environment on `reconcile` is a freshness comparison. The reply can include all visible environments. Isolate sensitive telemetry using the same folder grants as other evidence. Grant `reconcile` separately for guided incident follow-up.

The PR client uses `impact_summary` with `--hub-url` and a bearer token from `CONTEXTVOYAGE_TOKEN`. Repository health and unresolved subscriber evidence reflect the caller’s grants. Upgrade both the gateway and the client to use the current [coverage checks](architecture/ENTERPRISE.md#choose-pr-gate-checks) in a required job.

Review guidance shares the caller’s visible index. Policy conditions, mapping suggestions and test commands can reveal visible declarations. Keep review output private and verify missing dependencies with owners. No additional tool grants are required.

[Framework injection links](architecture/INJECTION.md) can include paths and digests for providers and registrations. A grant containing a nested folder suppresses these derived links and their counts. Source-free hub exports omit them. Full private replicas can retain C# source with `--code`. Rebuild and check the effective grants before sharing.

An [ASP.NET route](architecture/INJECTION.md#aspnet-core-routes) derived from a token transformer requires visibility of the naming convention and its implementation. [Typed client links](architecture/INJECTION.md#typed-httpclient-and-aspire) also require their configuration evidence. A restricted reader can still see the caller’s own literal URL. Refresh and republish the full checkout before serving these routes.

For [relationship scores and cross-repository history](architecture/CONTEXT.md#relationship-confidence), refresh private Git indexes before serving them. Only use `--code` when subject and source retention are approved. The history query requires visible files in multiple repositories. Local Java declarations and candidate bodies can reveal type names. Restrict grants accordingly. Nested folder grants suppress `receiver_candidates`, [Spring injection evidence](architecture/SPRING.md) and its counts because input arguments, array declarations and bean definitions can lie outside the grant. A private index can reveal bean names, provider locations and decisions influenced by configuration. Separate deployment contexts before publishing. Refresh publisher indexes with the chosen [compiler settings](architecture/COMPILER.md#plan-java-dependencies), republish and restart readers. Hub exports omit these Java details and ticket correlations. No new MCP argument or permission is required.

For tools with `offset` or `after`, pass the first response’s `snapshot_info.generation` as `expected_generation` on subsequent calls. For older impact servers, compare `analysis.generation` across responses. The identifier varies with graph generation and folder grants. Restart on a change. Refresh older indexes and republish replicas before requiring this check.

Previous local caller records are excluded from scoped queries. Gateway reviews use indexed evidence only. They never run the private caller digest check against a checkout.

After upgrading, refresh publishers, republish shared indexes and restart readers to include updated Kafka subscriptions, Java initializer calls, Python imports and Express routes where supported. Local inline payload comparisons require two compatible snapshots with the extracted key facts. Source-free hub bundles omit local payload shapes, subscriber reads and Avro default markers. Published schema field identifiers can include nested paths. Private Java constant origins and Protobuf comparison bindings require local snapshots.

Inspect scoped Java compiler gap counts in `index_status` when available. Check `cast_retry` and `attribution_failed` in the publisher index before publishing. Source-free bundles omit these local diagnostics. Local [JAR call targets](architecture/COMPILER.md#java-library-calls) and optional dependency declarations are excluded from hub exports. A gateway directly serving a private index can expose visible library names, binary signatures and archive digests. Check grants before sharing.

An absent compiler report does not establish complete analysis. Refresh both revisions with matching settings before comparing them. Refresh before editing to establish a new baseline. Restricted reviews have no private baseline, so an empty result cannot rule out affected subscribers.

Both folder lists and tool lists intersect when federation is enabled. Clients see only allowed tools. Request `GET /health` with the same bearer token and `index_status` permission for visible file and parse error counts, mode and last completed refresh. Expose that path only through the same protected proxy. Monitor the timestamp separately because a successful read can serve a stale snapshot.

Pass `--metrics-port 9177` for Prometheus request counts, latency and index age. The endpoint has no sign-in, so keep it on a private network. Use the [audit exporter](architecture/ENTERPRISE.md#operate-it) to send records to your log platform.

Alert on an increase in `contextvoyage_requests_total{outcome="audit_unavailable"}`. The MCP gateway withheld the response because the audit write failed. Reconcile client attempts with durable log rows and these withheld requests separately. Restore the private log path and verify a successful audited read before resuming. The counter resets with the process. It cannot recover a missing audit record. The [local recovery rehearsal](architecture/READINESS.md#rehearse-access-and-recovery) exercises this failure.

Use one writer per audit path. Each record is flushed to disk before its result is returned. Concurrent requests can share one flush. At 64 MiB the gateway renames the segment with a timestamp and starts a new private file. Archive or delete completed segments under your retention policy and monitor free space. Rotation alone does not cap total disk use.
