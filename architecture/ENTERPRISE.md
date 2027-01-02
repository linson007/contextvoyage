# One service graph for many teams

**Start with a controlled pilot.** [Publish a revision as a service team](#publish-from-each-repository) · [Interpret a PR check in CI](#choose-pr-gate-checks) · [Track an owner decision](#track-consumer-migrations) · [Verify expected revisions as an operator](#check-expected-revisions)

**ContextVoyage Enterprise** is free, self-hosted and [MIT-licensed](../LICENSE). Platform operators run the shared graph and service owners review releases. [Compare deployments](PRODUCTS.md), review the [Enterprise pilot limits](PRODUCTS.md#enterprise-pilot-limits) or [start with local Team reviews](SMALL_TEAM.md). For a first deployment, [onboard teams and repositories](ORGANIZATION.md) and choose between managed Git and signed CI. For the shared service, [configure publishers](#publish-from-each-repository), [run the hub](#run-the-shared-service) and [check revisions](#check-expected-revisions) before enabling the optional [review portal](#start-the-shared-portal).

For [team assignments](ORGANIZATION.md#one-team-and-many-repositories), start in the directory. For a stale publication, [compare the branch head](OPERATIONS.md#reconcile-a-branch-head) before asking an owner to approve a release.

With signed CI, each repository publishes its own dependency facts after a merge. A central store keeps the latest good copy of each one. Query hosts combine them into a graph that agents, people and pull requests can ask who is affected by a change.

```mermaid
flowchart LR
    accTitle: Publication and query hosts
    accDescr: Signed builds and push notifications reach the ingest service. PostgreSQL supplies two query hosts serving agents and pull requests.
    A["Repository build"] -->|signed facts| B["Ingest service"]
    G["Git push webhook"] -->|new commit| B
    B --> C[("PostgreSQL")]
    C --> D["Query host 1"]
    C --> E["Query host 2"]
    D --> F["Agents and pull requests"]
    E --> F
```

Query hosts answer from a local copy, so they keep working while the store is down. If one repository sends unusable facts, the others still update.

The [organization directory](ORGANIZATION.md#connect-a-shared-graph) reconciles the expected inventory with actual publications on one query host. Define primary owners, contributors and path overrides separately from repository read grants. Use [Dependency map](ORGANIZATION.md#trace-dependencies) to trace callers and providers by repository, service or team. For the single-host pilot, a managed Git worker can maintain a dedicated local graph without the ingest service.

## Start with a pilot

Choose [native Enterprise, Docker Compose or Kubernetes](DEPLOYMENTS.md). Native mode keeps Git and SQLite on the operator's machine. The [Compose rehearsal](DEPLOYMENTS.md#docker-compose-on-a-laptop) runs the shared services with PostgreSQL on one computer. You can also [publish approved local commits](DEPLOYMENTS.md#publish-from-local-git) to a hub in your network or cloud.

Run `contextvoyage init` on the operator host and choose **Enterprise** in the browser to [create teams and assign repositories](ORGANIZATION.md#interactive-enterprise-setup). Use `contextvoyage init --enterprise --organization PATH` for a custom directory in the terminal. Signing, gateway access and release policy are separate setup steps.

1. Choose 20 to 50 connected services with active owners.
2. Ask those teams to list their real dependencies before they see any results.
3. Compare the lists with `impact_summary`. Record missed and wrong links.
4. Declare names the analysis could not work out, then measure again.

The bundled tests check specific code patterns. They do not tell you how accurate the graph is on your code.

## Name your services

Service names come from Spring application names, checkout folders and Kubernetes services. Add `contextvoyage.services.json` where those are missing or ambiguous. A declaration takes precedence.

```json
{
  "services": [
    {
      "name": "orders",
      "path": "services/orders",
      "hosts": ["orders.internal"],
      "gateway": [{"host": "api.shop.example", "prefix": "/orders", "strip": true}],
      "owner": "team:commerce/orders",
      "kafka_cluster": "commerce",
      "database": "orders-primary",
      "environment": "prod"
    }
  ]
}
```

Only `name` and `path` are required. Paths are relative to the file. A repository can declare services only inside its own folder.

Use `defaults` to fill gaps without declaring a new service boundary. A single object applies below the registry by default. A list can give each object a unique relative path. The nearest value wins for each field, and an explicit service value takes precedence. Keep the `services` list even when it is empty.

```json
{
  "defaults": [
    {"environment": "dev", "owner": "team:library"},
    {"path": "books", "kafka_cluster": "east", "database": "catalog"}
  ],
  "services": [
    {"name": "books", "path": "books",
     "gateway": [{"host": "{}", "prefix": "/library/{}", "strip": true}]}
  ]
}
```

Here the gateway host `{}` accepts a TypeScript endpoint table with a runtime base. It does not match arbitrary literal hosts. In a prefix, `{}` matches one path segment. The example strips `/library/v12` from `/library/v12/books/:id` before matching a handler in `books`. A literal prefix takes precedence over an equally long parameterized match.

- **Topics** join by name across all services until you set `kafka_cluster`. Set it wherever two clusters reuse a topic name. Match it in [Kafka observation imports](CONTEXT.md#reconcile-kafka-traffic). Use the observed and declared topic roles in the dashboard to check the evidence.
- **Tables** stay separate for each service until you set `database`. Services with the same value share tables. Match it to one known `db.namespace` for [SQL observation imports](CONTEXT.md#reconcile-database-access).
- **Owners** come from explicit service declarations, then CODEOWNERS, Backstage `catalog-info.yaml` and finally registry defaults.
- **Environment** is an optional service label shown by `list_services`. Use deployment records to select revisions for an environment graph.

### Check inferred links

- TypeScript clients can pass `{uri: settings.platforms.catalog.endpoints.detail, verb: "get"}`. The platform must map to one uppercase builder such as `BOOKS(env)` returning an `endpoints` object. ContextVoyage looks for one template per key under the same package prefix before `/lib/`, or in the same directory otherwise. Dynamic keys and conflicting templates stay unresolved.
- An inline TypeScript template such as the one below can use a matching gateway rule with host `{}` or a unique registry service named `catalog`. Interpolations occupying whole path segments can match handler parameters. The verb and route must match. Keep the registry in the index so the join can cite its source.
- If a unique platform builder defines a local `baseUri` such as `${env.origin}/library/v2`, an inline call to `/books/${id}` uses `/library/v2/books/{}`. With conflicting bases the call keeps its written path.
- Spring servlet context paths can reference keys in the same properties or YAML file. Application YAML can supply HTTP URLs under arbitrary keys. A whole path segment like `${api.version:v2}` uses its version default when no local value replaces it. Check deployed overrides separately.
- Kafka sends through `MessageBuilder.withPayload(...).setHeader(KafkaHeaders.TOPIC, "receipt").build()` need a single explicit topic header. A library listener using `${mail.topic.name}` can inherit one agreed topic from sibling main resources in the same repository. Conflicting values suppress that inference. A template such as `receipt.${region}` becomes `receipt.*`. The marker represents a placeholder and does not match arbitrary literal topics.

- Spring URL properties may include same-file `${key}` references. Files ending in `-application.properties` can also supply URLs under role names. If a module lacks the key, a single distinct value under `src/main/resources` in the same top-level repository can supply it. Check runtime overrides separately.
- Spring reads URL values under `clients.<service>.<setting>` in application YAML and properties. Supported Java expressions include `@Value` with `#{null}` as the default, `env.getProperty` and `environment.getRequiredProperty` with a single key, and selected `UriComponentsBuilder` chains. For a runtime suffix such as `env.getProperty("clients.catalog.detail." + variant)`, the index needs at least two visible suffixes in one main-resource module that all resolve to the same URL. Builder calls that change the path and custom resolver methods require other evidence.
- In Spring YAML, `spring.cloud.stream.bindings.events.destination` maps a literal StreamBridge binding to its destination in that module. Input names ending in `-in` or `-in-0` and function input aliases identify consumers. Placeholders occupying whole dot-separated segments become `*` markers. A partial segment such as `${topic}-suffix` cannot establish a topic link. Only identical normalized names join, and a placeholder alone is insufficient.
- [Database schema and impact](DATABASE.md) connects SQL declarations, literal column uses, ORM properties and MyBatis XML. Configure the same `database` for migrations and clients that share a database. Verify dynamic SQL separately. Deploy matching publisher, hub and reader versions, rebuild all source indexes, republish and sync to enable these facts.

```typescript
client({ uri: `${env.platforms.catalog.baseUri}/books/${id}`, verb: "get" })
```

```yaml
catalog-origin: https://catalog.example
clients:
  catalog:
    detail:
      read: ${catalog-origin}/books/42
      preview: ${catalog-origin}/books/42
```

In **Connections**, expand a team pair to inspect consumers and providers together. A declared `kafka_cluster` qualifies matched topics and identifies the cluster. An unqualified topic appears as an event. Inspect [direct links and their assignment rules](ORGANIZATION.md#trace-dependencies) before using a match to identify reviewers.

Run `contextvoyage refresh` after edits, then check `contextvoyage list_services` and the dashboard’s **API & events**, [Batch & exports](BATCHES.md) and **Connections** views. Java, Go and TypeScript syntax extraction use the existing [optional language grammars](../GUIDE.md#what-the-graph-represents).

For batch deployments, upgrade publishers and readers, refresh each index and republish bundles. XML and Java bean references are recomputed after merging visible facts. Verify the exact location in `list_batches --section files` and use `dependency_map --kind artifact` to check repository links. Run observations are supplied separately and can carry sensitive operational metadata.

## Publish from each repository

Hub bundles summarize internal calls and preserve selected contract facts. [Explore](AGENT_CONTEXT.md#roll-out-to-a-team) reports `analysis.call_graph` as `published_summary` and sets `published_call_summary` in `gaps` on a hub replica. Including source enables permitted excerpts but does not restore all internal edges. Keep an authorized full repository index at the published revision for coding tasks that need caller or path verification.

Create one key per repository and give the public half to the hub administrator.

Use Python 3.12 for the hub extra, matching the container image and CI examples. Run these commands from a private directory outside the source checkout.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade "contextvoyage[hub]"
contextvoyage-hub keygen orders.pem
```

The hub policy lists which repositories each key may publish. The optional webhook settings record default-branch expectations independently of the latest signed publication.

```json
{
  "keys": {"orders": {"public_key": "PUBLIC_KEY_FROM_KEYGEN", "repositories": ["orders"], "environments": ["prod"]}},
  "github": {"secret_file": "/settings/github-secret", "organizations": ["shop"]}
}
```

Copy the [publishing workflow](../examples/ci/publish-facts.yml) into each repository. Check out the code into a subfolder with the repository's name, because that folder becomes the first part of every path. Use unique repository names. Send webhooks to `/v1/webhooks/github` or `/v1/webhooks/gitlab`.

To publish a signed bundle outside CI, run `contextvoyage-hub push orders.bundle --url https://hub.example/v1/bundles` with the file produced by `contextvoyage-hub export`. Substitute your ingest endpoint and check the returned `status` before assuming the publication is current.

Bundles omit source chunks by default and retain `.contextvoyage.jsonl` evidence lines, including observed service and topic metadata. Keep sensitive values out of manifests. Pass `--excerpts` to include the other cited lines, or see [source search](#share-searchable-source). Without a verified expectation the hub uses commit time to select a publication, breaking ties only for the same revision or a direct child. Publication time cannot establish a branch head. A single verified expectation can select its matching signed bundle even when clocks differ.

Push events for GitHub and GitLab are tracked by repository, provider and default branch. The hub combines authenticated before/after transitions and signed parent evidence. An ambiguous order or forced update stays pending until resolved. A duplicate delivery cannot displace an expected descendant. Check `contextvoyage-hub status` for heads, uncertainty and candidate commits. [Reconcile the verified ref](OPERATIONS.md#reconcile-a-branch-head) before a rollback. Environment deployments and expected release SHAs remain independent.

No build system access? Run `python3 -m contextvoyage.checkouts repos.json /srv/checkouts` to keep a set of approved clones up to date, then index that folder.

### Link shared libraries

For a private multi-module analysis, [generate a local source and library plan](COMPILER.md#plan-java-dependencies). Recreate the plan for each revision and review missing dependencies. Keep POM pins, inventories and classpath plans under operator control. Use separate indexes for different [Spring configurations](SPRING.md#select-runtime-conditions). On each `contextvoyage-sync` run provide the same Java options, profile and any private switch file for that environment. Changing the switches can change bean selection without changing a Git revision. To include exported compile dependencies, review `--transitive` paths against the effective build before refreshing. The default stays direct. [Evidence scores](CONTEXT.md#relationship-confidence) describe individual links. Historical ticket correlations require retained subjects and stay out of shared hub exports.

A declared dependency can identify candidate consumers. Publishers can resolve [local Maven properties and managed versions](COMPILER.md#maven-declarations) without running a build. Reindex and republish after upgrading. The [pinned library helper](COMPILER.md#java-library-calls) adds local invocation targets. The hub omits these code-level links and optional dependency records. For exact uses, import a [SCIP manifest](CONTEXT.md#refresh-compiler-exports-with-git) before `export`. Global symbols join by exact identity. Treat version-independent Maven matches as candidates. With source publication and the matching grammars, the query host rebuilds unambiguous Java, TypeScript, TSX and Go invocation edges. Verify access separately for each checkout.

Upgrade query hosts and publishers together before publishing the new Java, Kafka and database facts. Reindex each checkout and renew its exports. A shared configuration file can mount only controllers from its own signed repository. For a configuration repository maintained separately, verify service routing independently.

### Share searchable source

Source stays in each repository by default. Sharing it lets agents search code and configuration across teams, and puts a copy in the central store. Get your security team's agreement first.

1. Index with `--code` and export with `--source` in each repository that takes part.
2. Set `query.source` in the chart, or pass `--source` to `contextvoyage-hub sync`.

Both sides must opt in. Folder grants apply to source as they do to facts. Recognizable credentials in configuration files are hidden, but this is best effort and program code is copied as is. See the [security policy](../SECURITY.md).

### Record deployments

The main graph follows the latest published commit. Add an environment graph to ask about the commits that are running.

1. List the allowed `environments` beside the key in the hub policy.
2. After each deployment, run the [deployment workflow](../examples/ci/record-deployment.yml) or `contextvoyage-hub deploy`.
3. Add the name to `query.environments` in the chart. Its graph is served at `/mcp/prod`.

The hub keeps the 20 newest commits of each repository and every deployed one. It stores one deployed revision per repository and environment. A deployment of an unpublished commit stays pending until its bundle arrives. A repository with no recorded deployment is missing from that graph.

## Run the shared service

For a single VM use [Compose with an HTTPS proxy](DEPLOYMENTS.md#docker-compose-on-a-server). For an existing directory [restore in maintenance mode](DEPLOYMENTS.md#restore-into-kubernetes) before enabling the portal. Build the application image and chart from the same revision so that readiness checks and operator commands match.

The [Helm chart](../deploy/helm/contextvoyage) runs the ingest service and the query hosts. From the root of the intended release checkout, use its package version for the image tag. Push the image to a registry the cluster can pull from.

```sh
release_version=$(python3 -c 'from contextvoyage import __version__; print(__version__)')
docker build -f deploy/Dockerfile -t "registry.example/contextvoyage:${release_version}" .
docker push "registry.example/contextvoyage:${release_version}"
helm install contextvoyage deploy/helm/contextvoyage \
  --set image.repository=registry.example/contextvoyage --set-string image.tag="$release_version" \
  --set query.origin=https://context.example --set query.issuer=https://id.example
```

To bootstrap a persistent organization directory, [enable the single-replica Helm option](ORGANIZATION.md#deploy-the-directory-with-helm). The default chart leaves it disabled.

Create three Secrets beforehand. Their names are in [values.yaml](../deploy/helm/contextvoyage/values.yaml).

| Secret | Contents |
| --- | --- |
| `contextvoyage-store` | `url`, a PostgreSQL connection URL |
| `contextvoyage-publishers` | `policy.json` and any webhook secret files |
| `contextvoyage-issuer` | `issuer.json` with [folder and group grants](IDENTITY.md#grant-access-by-group) |

Add an ingress with TLS and request limits, then allow it under `networkPolicy.ingressFrom`. Changes to `issuer.json` apply after the mounted Secret propagates and the access process reloads it. Verify a denial on each replica and each environment before relying on a revocation. Restart the ingest deployment after changing `policy.json`.

For an upgrade, start with a [backed-up test store](OPERATIONS.md#upgrade-the-publication-store). Keep one query endpoint or use affinity through mixed versions. In the approved staging context with a private values file containing the registry, HTTPS addresses and Secret names, inspect the render before upgrading.

```sh
helm lint deploy/helm/contextvoyage -f staging.yaml --set-string image.tag="${release_version:?}"
helm template contextvoyage deploy/helm/contextvoyage -f staging.yaml --set-string image.tag="$release_version"
helm upgrade contextvoyage deploy/helm/contextvoyage -f staging.yaml --set-string image.tag="$release_version" --wait
kubectl rollout status deployment/contextvoyage-ingest
kubectl rollout status statefulset/contextvoyage-query
```

Repeat the multi-page read on different replicas after sync and the same grant change on every host. Restart from the first page if the snapshot changes. A Helm rollback restores earlier manifests. Restore matching policies, store and directory backups separately before reopening traffic.

To try it on one machine, use a file as the store. Concurrent first connections can share the new SQLite file. Each process must run as its owner, and the file must exclude group and other access. Keep the store in a private directory.

```sh
contextvoyage-hub ingest --store store.sqlite --policy policy.json orders.bundle
contextvoyage-hub sync --store store.sqlite --db graph.sqlite
contextvoyage --db graph.sqlite impact_summary --service orders
```

### Withdraw a repository

For a lasting withdrawal, revoke the repository’s publishing authorization in the hub policy and restart ingest first. Then run `contextvoyage-hub remove --store store.sqlite orders` as a hub operator, using `--store` or `CONTEXTVOYAGE_STORE` to select the intended hub store. The next successful sync removes the repository from the default graph and its environment graphs. Review separate retention for backups and exported snapshots.

## Read route matches

An exact literal route takes precedence. A request for `GET /books/47.json` can match `/books/{id}.json` at the resolved service. A different verb, another service or an XML suffix does not match. Placeholder names can change. Single-segment parameters retain prefixes, suffixes and supported integer, float, UUID and slug constraints. Unsupported converters, arbitrary regexes and catch-all patterns can leave a request unlinked.

Equally specific handlers are candidates. The map flags multiple providers and shows a representative citation for each service pair. Check the route table and host aliases before relying on an inferred match. Refresh the entire workspace once after upgrading. Rebuild and republish signed inputs with the same settings where appropriate. The next hub sync recomputes derived links. Update the hub and readers before sending new Java implementation evidence.

## Ask who is affected

Choose one starting input for `impact_summary` from `node`, `nodes`, `path` or `service`. It also accepts [a set of changed paths](CONTEXT.md#review-changed-files-with-an-agent) through `paths`. It returns total counts and one entry for each affected service or team, with its owners and a cited line. Follow `next_offset` for more pages. If `search_incomplete` lists a reason, more services may be affected.

For `impact_summary`, the first dependent evidence starts at level 1. Following calls inside the same service costs no additional depth. Crossing into another service adds one level. The `hops` field reports the lowest such level. For example, `contextvoyage --db graph.sqlite impact_summary --service orders --depth 2` can follow several local calls before crossing a service boundary. Check `search_incomplete` for depth or edge limits. Evidence chains show up to 40 links. Other graph tools retain their own traversal limits.

`unresolved_calls.total` counts unresolved edges from visible folders. `unresolved_calls.not_indexed` lists names inferred from visible TypeScript platforms and `clients.<service>.<setting>` references with no indexed service in that reader’s scope. Each entry includes distinct call-site counts and a breakdown by caller service root. The list spans the visible index, while impact groups start from the supplied input. Treat these names as leads. Runtime calls and other naming conventions can be missing, and a restricted view may omit the provider.

`file_history` lists recent commits for a file or folder. Fetch enough commits in CI, because a shallow clone has less history.

Counts cover only the folders the caller can read. A caller with narrow access sees a smaller number, with no hint about what was left out.

## Report on pull requests

`contextvoyage-pr` compares the base and proposed commits, then asks the shared graph who uses the routes, topics and packages the change touches.

```sh
contextvoyage-pr base.sqlite head.sqlite --graph graph.sqlite
```

The default command prints private Markdown. To send that detailed report to GitHub, set `GITHUB_TOKEN` and pass `--post owner/repository#number`. The command updates the first marked bot comment it finds in the first 3,000 comments. Otherwise it creates a comment. For count-only delivery, see [GitHub Checks and GitLab notes](#publish-checks-and-merge-request-notes). The [pull request workflow](../examples/ci/pull-request-impact.yml) shows remote reporting with a short-lived token. Use `--hub-url https://context.example/mcp` in place of `--graph graph.sqlite` and set `CONTEXTVOYAGE_TOKEN` for a reader with [impact_summary access](../GATEWAY.md#limit-tools-and-check-service-health). Owner names appear as code, so the comment notifies nobody.

The report covers what static analysis can see. An empty report does not mean a change is safe.

### Read the two revision sides

`consumer_comparison` groups visible evidence by service root and contract. Side counts are distinct services. A service visible on both sides counts once in the union, even if it uses several contracts. Base evidence retains its earlier digest and contacts. A missing owner calls for verification even when a previous contact is known. Shared-only matches cannot be placed on a revision from a different snapshot. Inspect `shared_only_count` and partial results. Null counts mean that evidence is unavailable. Check [citation and baseline limits](SMALL_TEAM.md#draft-a-team-review) before treating a partial comparison as a complete list.

Inspect `consumer_comparison.selected_consumers` separately when a migration edits both ends. For [pinned revisions](CONTEXT.md#choose-the-right-revision), build base and proposed databases with identical extractor settings and pin every participating repository on each side. A dynamic event name can make consumer evidence partial. The `unresolved` gate remains opt-in. A `changed_event_payload` finding lists supported [payload keys](ACCURACY.md#cross-language-event-contracts). `consumer_reads` uses the proposed snapshot for possible reads of removed keys, nested paths and fields whose known literal types changed. [Schema notes](ACCURACY.md#schema-compatibility) identify reader risks. Require a matching registry or oasdiff check when a verified compatibility verdict is needed. A shared-only caller may have no matching read evidence. Count-only CI output omits key names and locations.

For `unknown_start`, inspect `unverified_contracts.base`, `.head` and `.both` in the detailed report. A base-only route can require an earlier publication to check former callers. A head-only route may need the proposed revision indexed. For either side, check visibility and publication identity first. A missing start in a responding graph does not establish that the service has no consumers. Older endpoints may return only the general flag. Count-only CI output omits contract names.

For example, changing `server.servlet.context-path` from `/v1` to `/v2` can move a Java controller from `GET /v1/users` to `GET /v2/users`. The report cites the unchanged controller and the configuration lines, queries the former route for Cart and preserves the number of changed Git paths. Use the same supported Java parser and profile on both revisions. Review missing inputs, conflicting prefixes and unresolved starts independently. [Try it locally](SMALL_TEAM.md#review-a-changed-servlet-prefix).

### Choose PR gate checks

**Selected evidence checks passed** applies only to the selected flags. **Contract review required** asks reviewers to validate changes and consumers even on a successful check. **Policy not checked** means PR impact did not assess a business requirement. Run independent contract tests before approval. Count-only check summaries omit source names, owners and citations.

By default, `--gate` exits 2 for incomplete traversal, omitted Git paths, incomplete pinned consumer evidence, unresolved event names, batch components or file locations relevant to the change, known visible repository coverage gaps, changed files with parse errors, visible graph parse errors or missing owners. A missing, stale, degraded or unknown repository can hide callers even if traversal reaches none of its files. For topic changes, a dynamic subscription in the visible graph can also hide a match. General unresolved calls and compiler diagnostics remain opt-in checks. Without `--gate`, the report marks incomplete evidence and the command remains advisory.

To replace the default gate, specify every required check on the trusted CI command line. This example keeps all four defaults and adds compiler gaps.

```sh
contextvoyage-pr base.sqlite head.sqlite --graph graph.sqlite --summary-only --gate \
  --gate-on coverage --gate-on changes --gate-on graph --gate-on owners --gate-on compiler
```

`coverage` checks traversal, pinned snapshots and visible repository health. `changes` checks changed-file parse failures, `graph` checks parse failures in the queried graph and `owners` checks missing owners. The optional `unresolved` and `compiler` checks cover all visible unresolved calls and compiler gaps. A narrower list can allow a merge with incomplete evidence. Keep the list in trusted CI configuration. A custom list requires `--gate` and determines the exit decision, GitHub Check conclusion, summary and JUnit cases. An operating error still exits 2. Posting remains opt-in.

For two private `--git` snapshots, `path_coverage` counts changed Git paths, reviewed paths and omissions. Renames count as removal and addition. A reviewed path appears in the indexed comparison. Files that failed to parse in the proposed snapshot remain outside this count. JUnit includes the counts in the suite output even when all checks pass. A changed unsupported file, excluded path or mode-only edit can be omitted. Reports expose omission counts without the skipped names. The `coverage` check holds on `unreviewed_paths` or, for Git comparisons missing a usable inventory, `unverified_paths`. Filesystem-only comparisons label Git coverage unverified without an additional hold.

Refresh both revisions with the same current extractor and indexing options before comparing. Keep the previous snapshots separately if you need the older baseline. This refresh rebuilds the extracted facts. A shallow checkout omits boundary commits from co-change suggestions, so fetch more history when those suggestions matter.

Before upgrading a required PR job, run the new client without `--gate` against its pinned inputs and inspect the private coverage flags. Upgrade the gateway with the PR client to pick up shared checks for dynamic subscriptions. Use the [separate governance gate](#enforce-the-release-policy) with an explicit release inventory for release decisions. The PR client can check only the inventory and evidence it receives. Repositories outside the grant, or omitted from the graph without a corresponding registration or publication, can still hide consumers.

For a [batch change](BATCHES.md), inspect `unresolved_batch` in private JSON. Dynamic destinations and missing workflow links can hide consumers. The `coverage` check holds on this flag. A literal export becoming unresolved cannot establish removal. A confirmed removal can include up to 20 cited readers in the base snapshot. Check the storage account and environment with the owners before changing the file format.

A unique route that retains the same service boundary, method and normalized path appears under `route_moves`. Ambiguous matches remain candidates for review.

Large local PRs read a single graph snapshot and merge affected paths across batches. Each batch of up to 100 nodes traverses the graph once. Citations are read as pages are consumed. No results are shared across connections or grants. Reports return at most 5,000 other services and flag omitted pages or groups with `service_limit`. With `nodes` grouped by service, `impact_summary` accepts `detail="files"` and returns whole `member_paths` lists within a 2,048-path page budget.

Remote PRs use the aggregate interface for compatibility. When a repeated group lacks identities, its `files` count is a lower bound marked `files_lower_bound`.

When the gateway supplies `snapshot_info.generation`, the PR client sends it as `expected_generation` on subsequent pages and batches. Older gateways that supply only `analysis.generation` still get a response-by-response comparison. A conflicting token or invalid page offset stops the report. Restart the entire review after checking the gateway and grants.

A replica can keep the same oldest timestamp while newer shards change. Multi-request remote reports without a generation report `unverified_snapshot` and hold when `coverage` is selected. Refresh or synchronize after upgrading. Team grouping counts files and selects citations for that specific owner. A jointly owned file can appear in multiple groups.

A change to an Express mount can change the indexed handler URL even when the controller file stays the same. Compare both refreshed graphs and inspect the [router registration](COMPILER.md#express-registrations) and its mount. A computed or ambiguous mount can leave the URL unresolved.

For supported [JAX-RS constants](COMPILER.md#java-method-resolution), `effective_routes` can include a handler whose digest stayed constant. Verify both the changed declaration and affected callers. Compiler-supplied path hints can lack that syntax dependency. A javac attribution failure appears in unresolved call counts. Verify inferred links from [compiler retries](COMPILER.md#java-method-resolution) with the build before relying on the published graph. Check the full compiler status before relying on a clean parser count. Inspect [Protobuf changes](ACCURACY.md#schema-compatibility) separately from the external compatibility check.

### Check Cucumber steps

When a PR changes tracked `.feature` files, add Java step hints to the private JSON report. Use the language dependencies and two private `--git --code` indexes of the same single repository. Point the option at that Git root with both commits available. The shared graph can still supply impact analysis.

```sh
contextvoyage-pr base.sqlite head.sqlite --graph graph.sqlite \
  --cucumber-repo /path/to/repo --json private-review.json --summary-only --gate
```

An omitted feature still triggers the default `coverage` check. Inspect `cucumber.base` and `cucumber.head` separately. Each side scans all recognized English steps in the changed files, including unchanged lines and background steps. A tag-only change can have identical matches. Verify tags, tables, hooks, scenario outlines and runner configuration separately. An empty `cucumber` object means no tracked feature paths changed.

Each step lists its line and up to two Java candidates with path, line and digest. A single candidate is `inferred`. Two or more are `ambiguous`. A missing candidate is `unresolved`. Placeholders such as `<quantity>` and step text over 2,048 characters are `unsupported`. A feature with no recognized steps reports `no_recognized_steps`. All other feature scans are partial.

The reader recognizes literal `io.cucumber.java.en` annotations, simple quoted strings, words, common numbers and one optional alphabetic ending. It skips custom parameters, regular expressions, dynamic annotation values and other unsupported patterns. The `unsupported_definitions` count only covers recognized annotations in retained Java. Runtime glue selection and bindings still need a Cucumber run. The command stops on non-regular features, more than 100 changed features, or over 8 MiB of feature input or 5,000 step lines per side.

Only enable this flag for authorized local reviews. It reads committed feature blobs, including tracked features outside normal parser coverage, and retained Java source. Private JSON identifies source locations. Count-only outputs and posted comments omit these hints.

### Count-only CI reports

From a trusted job with the base and head indexes and a read-only shared graph, run one of the following.

```sh
contextvoyage-pr base.sqlite head.sqlite --graph graph.sqlite --summary-only
contextvoyage-pr base.sqlite head.sqlite --graph graph.sqlite --job-summary --gate
contextvoyage-pr base.sqlite head.sqlite --graph graph.sqlite --junit review.xml --gate
```

All three commands print counts and fixed guidance. The second appends a table to the file named by `GITHUB_STEP_SUMMARY` in GitHub Actions. The third writes JUnit XML for CI readers such as a GitLab test report. Collect the report even on a failed job. By default it includes four checks for incomplete analysis, changed files with parse failures, visible graph parse failures and services missing owners. XML failures reflect these checks even without `--gate`. Only the gate changes the advisory exit status. An operational failure can also exit 2 and may leave no new report. Use fresh output paths for every job.

The summary contains no source citations, paths or team names. Keep explicit `--output` and `--json` artifacts private. `--post` sends the detailed comment and cannot be combined with `--summary-only`. For a read-only job omit `--post`, `--github-check`, `--gitlab-mr` and all publishing credentials and permissions. An empty flag list covers only the available evidence.

## Check expected revisions

On a trusted query host, an operator with full graph access can compare the synchronized snapshot with an independent list of expected commits. Obtain the list from the release plan or CI records. Copying revisions from the graph under review would hide missing updates.

Save the following as `expected.json` outside indexed sources. Replace the illustrative hashes with full lowercase Git commit IDs. Use an empty environment for the default graph or the exact deployment environment for a deployed graph. Choose a positive maximum sync age in seconds.

```json
{
  "environment": "",
  "max_sync_age_seconds": 3600,
  "repositories": {
    "orders": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "cart": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  }
}
```

```sh
contextvoyage --db graph.sqlite enterprise-review --expect expected.json orders/api.py
contextvoyage --db graph.sqlite enterprise-review --expect expected.json --json orders/api.py
```

The report includes the local sequence, sync timestamp, file and parse error counts, and expected and indexed revisions. Investigate missing, empty, pending, stale, rejected or mismatched publications. Reconcile unlisted repositories with the release plan. For an expired sync, refresh the query host. A future timestamp warrants a clock check. A recent sync can still contain an old publication.

The manifest checks expectations only. It never filters access. The draft can name every repository in the graph. Keep both inputs and output private. The command rejects `--allow`, an unsynchronized database or an environment mismatch. It provides no gateway endpoint. Use [scoped MCP queries](../GATEWAY.md) for delegated access.

A successful command can report gaps. A matching revision does not establish extraction coverage, field compatibility or consumer readiness. Keep approval with service owners.

## Track consumer migrations

Try the [Enterprise dashboard demo](https://linson007.github.io/contextvoyage/enterprise-dashboard.html) with synthetic staging data. In a private dashboard, select the synchronized shared graph to open **Organization**. Check the environment, sequence, pending publications and service owners. The view covers the current query host’s graph. Check each deployment environment on its corresponding host.

With both a synchronized hub graph and `--review-state reviews.sqlite`, **Organization** also shows the active policy decision, evidence counts and migration stages. Recorded evidence can become outdated after a publication changes. Always check the current policy and supporting tests. The view is read-only.

Run `contextvoyage web --graph graph.sqlite` as the operator. Choose **Enterprise review**, enter indexed paths and load or paste the expected JSON. Choose **Check coverage**. Filter to repositories needing attention and expand a row to compare commits. The dashboard request limit is 64 KiB including JSON encoding. Use the CLI for larger reviews. Standalone replicas without hub sync metadata offer **Team review** only.

For each displayed consumer, select a status and record the owner decision or test reference. The progress count requires both **Verified** and nonempty evidence. These entries are operator notes. They do not run tests or grant approval.

Choose **Save notes** and **Download Markdown** separately. Rerunning or leaving with unsaved work prompts for confirmation. Cancel to keep editing. A failed rebuild leaves the previous draft available. **Restore notes** checks the path set, environment, sequence, age policy, repository rows and listed consumers. A changed snapshot may require a new review. The downloaded JSON is editable and unauthenticated. Verify its contents independently. Keep it and the separately downloaded Markdown private. Neither download changes the graph or shares data with other operators.

## Administer a shared review

Use this workflow for a controlled pilot on one query host. The private dashboard and its **Enterprise review** notes remain local. The optional portal at `/review` uses the HTTP gateway and stores shared decisions separately. The gateway reads one synchronized graph and one local governance database. Multiple independent replicas do not share review history.

### Register a release

To require an exact inventory and matching primary teams, [bind this release to the organization directory](ORGANIZATION.md#bind-a-release-to-the-directory) at registration. Include the same `--organization` flag before `status` and `gate`. Missing or mismatched directories hold a bound release.

Use the trusted operator account on the query host. Keep the release plan, state, graph, issuer policy and audit outside checkouts in a service-owned directory with mode 0700. Run `umask 077`. Obtain the complete repository inventory, change paths, full base and head commits and expected consumer revisions from the release owner. The proposed head must be published on the graph being checked. Use an isolated candidate graph for pre-merge pilots. A normal default branch graph can still be at the base.

The example covers two repositories. Replace every synthetic ID and revision before use. Reviewer IDs are the pseudonymous `caller_id` values in the [gateway audit](../GATEWAY.md#deploy-for-separate-accounts). Verify the identity with the owner before registering it. Each repository has a business domain, an owner label, and one or more explicitly authorized reviewers. Listing a reviewer cannot grant repository access.

```json
{
  "version": 1,
  "change": "orders",
  "base": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "head": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "environment": "",
  "max_sync_age_seconds": 3600,
  "paths": ["orders/api.py"],
  "repositories": {
    "orders": {
      "domain": "Commerce",
      "owner": "team:shop/orders",
      "revision": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "reviewers": ["1111111111111111111111111111111111111111111111111111111111111111"]
    },
    "cart": {
      "domain": "Checkout",
      "owner": "team:shop/cart",
      "revision": "cccccccccccccccccccccccccccccccccccccccc",
      "reviewers": ["2222222222222222222222222222222222222222222222222222222222222222"]
    }
  }
}
```

Save as `release.json`. Install the checkout with the HTTP extra on the gateway host. Run these commands in the private state directory.

```sh
umask 077
contextvoyage-governance --state reviews.sqlite register release.json
contextvoyage-governance --state reviews.sqlite show
contextvoyage-governance --state reviews.sqlite status --graph graph.sqlite
contextvoyage-governance --state reviews.sqlite history cart --version 1
```

To inspect the active policy on the operator machine, run `contextvoyage web --graph graph.sqlite --review-state reviews.sqlite` and open **Enterprise review**. Filter to repositories awaiting verification. **Reload policy** recomputes the check. The view is read-only and shows the complete registered domain. Never share the private dashboard link.

The newest registered version is active. Increase the version for every change to the plan, including reviewer changes. This starts a new set of decisions. Previous decisions remain accessible to the operator. Use separate state files and gateway instances for simultaneous release plans. The status command returns the private impact report and pending repositories. Expect exit 2 while reviews are outstanding. When a release changes, [check the graph and policy together](READINESS.md#check-release-changes-during-synchronization) on each query host before returning it to service.

### Start the shared portal

[Preview the review portal](https://linson007.github.io/contextvoyage/review-portal.html) with a fictional registry, migration history, source citations and incident windows. This public sample accepts no credentials or updates. The following steps are for your own authenticated deployment.

Configure [federated identity](IDENTITY.md) and the [service account ceiling](../GATEWAY.md#streamable-http) first. Set the audience to `https://context.example/mcp` for this example. Terminate TLS at the same origin, preserve Host and Origin, disable caching and redact Authorization in the proxy. Keep the local bind address private. Use the graph for the plan's exact environment as the primary database.

```sh
python3 -m contextvoyage.http_gateway --db graph.sqlite --policy uid-policy.json \
  --audit requests.audit.jsonl --federation issuer.json \
  --origin https://context.example --issuer https://id.example \
  --review-state reviews.sqlite
```

Open `https://context.example/review` and enter a short-lived access token. The browser holds the token in memory. Sign out before leaving a shared device. The portal accepts whole registered repository grants with `impact_summary` and the `contextvoyage:read` scope. Narrower folder grants remain available through MCP. Search and source citations require `search_code` and `file_at` respectively, plus retained source. Every query, draft export and baseline download rechecks access.

The registry lists only visible repositories. Filter by name, domain, status or owner. Compare expected and indexed commits and expand **Migration history** for up to 50 recent entries. To record a decision, the token also needs **contextvoyage:review** and the caller must be a registered reviewer for that repository. Enter a test or compatibility evidence reference before selecting **verified**. All authorized readers of that repository can read the reference. Do not paste credentials or information about inaccessible repositories.

Concurrent edits are checked against the last event number, policy version and publication digest. Reload the registry after a conflict. A newer publication at the same Git revision invalidates prior verification when its bundle changes. A failed audit write rolls back the update. Revocation applies to subsequent requests. Removing an old decision from a release requires a superseding update or a new policy version.

### Compare a local change with the shared graph

Select **Download scoped baseline** in the registry. Keep the JSON private. Move it to the local development machine through an approved channel and run the following command after refreshing the workspace.

```sh
contextvoyage team-review --workspace shop --baseline baseline.json orders/api.py
```

The local report pairs the visible release pins with the last indexed checkout commits by repository name. A missing, different or unlisted checkout is flagged. Working tree changes can differ even when commits match. No local files or prompts are uploaded. Use the portal's **Change review** for visible callers on the published graph.

With `--json`, a mismatch appears as `baseline_differences` in `gaps`, `summary.gaps` and `snapshot_info.limitations`. The summary becomes `UNKNOWN` unless a blocker takes precedence. A complete traversal of the visible graph can still have these limitations. Regenerate older drafts to include baseline warnings in their summaries.

### Compare a private proposal with published callers

This optional pilot transfers one **read-only, scoped snapshot from the portal to the developer**. It is disabled by default. A service owner can enable `--review-evidence` on the HTTP gateway alongside `--review-state` after approving offline copies. Leave it off when policy requires immediate revocation. The local command never calls a server. No local checkout, patch, new symbol, path or prompt is sent to the portal.

1. Open the registry using your normal grant. Check the policy version, environment and registered change paths. Select **Download published evidence**. Keep the file private outside the checkout. Record the SHA-256 value from the authenticated portal separately. A checksum obtained from the file itself cannot establish its origin.
2. From the private workspace, select all original registered paths, even for a deletion. Set `PUBLISHED_FILE` to the full path of the download and `PUBLISHED_SHA256` to the portal value. Use `--staged` to compare the Git staging area. Include an added replacement path with another `--file` if needed.

   ```sh
   ctxv review --workspace "$PWD" --file orders/api.py \
     --published-evidence "$PUBLISHED_FILE" --evidence-sha256 "$PUBLISHED_SHA256" --json
   ```

3. Compare **published callers** with **local proposal**. Check the named repository, Git base and original file digest. Keep the two sets separate. Even a matching release head says nothing about unscanned or excluded files. If the comparison is unavailable, rerun without the two evidence options for a private review. Delete the download according to the same retention rules as a private draft.

#### Use the private dashboard

From the private workspace run `ctxv web --workspace "$PWD"`. Open **Team review → Local Changes** and choose **Compare changes** with working files or staged files. Select the registered paths. For a staged deletion, leave the original path selected even if a working copy now exists.

Open **Compare with published callers**. Select the authorized JSON and paste the separate SHA-256 from the portal. Choose **Build review draft**. The browser sends the file contents to this computer's authenticated loopback dashboard. The dashboard verifies them using the same checks as the CLI. It does not contact the portal or store the download in the index. Use the CLI for files over 32 KiB or if the paths and file exceed the 64 KiB dashboard request limit. The CLI accepts up to 1 MiB.

The two columns have different scopes. Open **Published revisions and scope** to check the registered paths and release pins against the selected paths and private Git base. A missing or mismatched base requires investigation. The lower summary, editable Markdown and browser draft history omit the downloaded caller details. They can still include local callers, private paths and coverage warnings. The panel clears when the selection changes, the page closes or the snapshot expires. **Remove download from review** clears the inputs. Delete the separately downloaded file according to your team's retention rules.

#### Evidence exchange v1

Rehearse the workflow with `python3 -m benchmarks.benchmark_published_review` from a checkout with Git and the identity extra. The signed Commerce fixture gives a developer only Orders. After a private topic rename the local side shows zero visible consumers. The prior side shows Shipping and Warehouse, only Shipping, or neither depending on the grant. The script checks every published citation against the committed source, a staged deletion, revocation and the unchanged local index. The publisher and portal use in-process transport. Use `--cli` with an absolute path to check a trusted installed build.

The server rechecks the normal read grant, directory, whole-repository selection, `impact_summary` permission, audit availability, policy version, graph generation and release pins at export time. The request accepts only the version and scoped generation shown in the registry. The registered policy supplies paths. A stale sync, uncertain head, missing publication digest or changed grant prevents export. The original pin-only **Download scoped baseline** format remains separate.

The UTF-8 JSON artifact identifies the server origin, environment, policy version, scoped generation, capture, sync and expiry times, permitted repository names with full Git revisions and publication digests, original path digests, and visible service citations with owners, relation, path, line and digest. The artifact omits source, prompts, account identifiers, graph chains and excluded repository names or totals. Partial traversal, pagination, sampling and parse gaps are explicit. The download expires after at most 15 minutes or at the release sync deadline, whichever comes first.

The CLI checks the independently supplied digest, format, sizes, timestamps and paths before use. It binds the changed repository by the exact active top-level checkout, selected Git base and original file digests. Different or ambiguous bases keep the lists separate and flag uncertainty. An expired copy supplies no callers. A downloaded file cannot detect later revocations or changing heads. Verify current access and revisions in the portal before sharing. The comparison stays advisory and never authorizes a release.

A `matched_base` result applies to the original registered paths. If you include other files, such as a new replacement publisher, the local section lists `additional_paths`. The summary flags `published_scope_differs` and stays `UNKNOWN` unless a blocker takes precedence. Check these files separately. The published list cannot answer questions about extra private files.

### Compare live topics with private changes

Use this **CLI-only** option when a developer keeps one or two repositories and the release owner operates the [review gateway](../GATEWAY.md#streamable-http). It compares static event publishers and subscribers for topics touched by the selected Git changes. For other changes keep the [separate views](#compare-a-private-proposal-with-published-callers). The private dashboard continues to accept only the offline comparison. No credentials go into a browser or MCP arguments.

**Before enabling it**, the service owner must approve disclosure of the topic metadata in every granted release repository. Use the same package version on the synchronizer, gateway and CLI. Register the release, enable [online comparisons](DEPLOYMENTS.md#optional-live-topic-comparisons) and give the reviewer the HTTPS origin, policy version, environment, exact permitted repository names and an access token with both scopes. Do not request a team-wide replica.

1. Initialize the local parent directory with each Git checkout named after its registered repository. Refresh after switching branches or committing. Each selected repository must have one active primary checkout on a named branch. Start at the release revisions. For private commits on top of a release, pin the published bases as shown below.
2. Outside the workspace, save the short-lived bearer token in an owner-only file. Save a separate JSON configuration, also owner-only. Use absolute file paths, replace the example values and set the local branch names explicitly. The example grants access to three repositories and has only Orders on the laptop. The optional `ca_file` names an owner-only PEM trust anchor for an internal service. Omit it for system trust.

   ```json
   {
     "origin": "https://reviews.example.org",
     "version": 1,
     "environment": "",
     "repositories": ["orders", "shipping", "warehouse"],
     "checkouts": {"orders": "feature"},
     "token_file": "/private/short-lived-token"
   }
   ```

3. Run from the initialized parent directory. Choose working files, including supported untracked files, or the staging area. Run without `--live-topics` for an ordinary local review.

   ```sh
   ctxv review --workspace "$PWD" --live-topics /private/access.json --json
   ctxv review --workspace "$PWD" --live-topics /private/access.json --staged --json
   ```

   For an already committed proposal in a single checkout, add `--base "$PUBLISHED_REVISION"` with the full registered Git revision. The local commit must descend from that revision. Any selected staged or working edits are compared against the same base. Inspect `live_topics.local_heads` and `base_revisions` separately.

   For work across multiple branches, set `checkouts` to your local repositories and add `bases` in the configuration file. For example, replace the single `checkouts` entry above with the two fields in this object. Substitute the full commit IDs from the approved release and omit `--base`.

   ```json
   {
     "checkouts": {"orders": "order-change", "shipping": "ship-change"},
     "bases": {
       "orders": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
       "shipping": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
     }
   }
   ```

   Every local checkout needs exactly one base, including a checkout that has no changes. Keep Warehouse in `repositories` if granted, even when you have no Warehouse checkout. The CLI checks that each base is both a local ancestor and the published revision. A divergence in either repository withholds the entire live comparison. Missing Git objects or a partial configuration stop the command. Obtain the pinned history from your normal trusted Git remote before retrying.

4. Require `live_topics.status` to equal `compared`. Check the origin, environment, branch, generation, publication digests and exact grant. Each site carries its path, line, file digest and `published` or `local` origin. In `previous` and `proposed` inspect the publisher and subscriber rows, including rows with `linked: false`. For example, renaming a publisher leaves its old subscribers visible and unlinked unless a replacement exists. The linked count is a count of distinct subscriber sites. The ordinary local summary keeps its own scope. Do not add these counts or treat them as a release decision.

The CLI compares **all supported Git changes** in the initialized selection. It accepts changed Python files with exact indexed topics, up to 100 changed files. Leave off `--file`, `--repo`, offline evidence and other comparison modes. A Git change in a folder excluded by the index blocks the live comparison. Git-ignored untracked files and unstaged edits in staged mode are outside the selection. A replacement removes every previous site on that path. A deletion supplies no current sites. This comparison cannot infer runtime routing, distinguish brokers that share a literal, recover skipped files or establish that every real subscriber was indexed. Linked sites describe static matches in the visible release.

The CLI makes two independent HTTPS reads with the same constant body. Neither request includes private files, selections, hashes or topics. The server rechecks identity, grants, scope, revisions and freshness on each read. It returns scoped release metadata and all visible indexed topic sites with equality tags, up to 2,000 sites and 1 MiB. Tags can be guessed from known names. Treat them as sensitive. A client can keep what it has already read. Apply the [retention rules](../SECURITY.md#shared-release-reviews) even when offline downloads are disabled.

If access fails, the projection changes, a checkout moves, a publisher is ambiguous or the evidence is incomplete, the comparison returns `local_only` with a reason and adds `live_topics_unavailable` to the report. No previously fetched sites are shown as current. A configuration error or unreadable local Git input can stop the command earlier. Verify the selected scope, refresh a changed checkout and retry. The two reads must agree on the grant, generation, publications and every site. A routine sync can advance the sync time and expiry by the same amount. Both snapshots must still be fresh when the CLI finishes checking local files. The report keeps the earlier expiry, and the comparison has a 30-second time limit. A backwards clock or a changed freshness window returns `local_only`. This is an advisory observation at a point in time. Rerun before relying on it.

#### Earlier replacement experiment

The portal export omits topic identifiers, so it cannot reconstruct a proposed cross-team graph. A separate experiment in the checkout, `python3 -m benchmarks.benchmark_private_overlay`, uses three synthetic repositories and an explicit test grant to complete, static Python topic facts. Install the identity extra first. The experiment pins repository identities, the active branch, base commits, original digests, publication and grant. It replaces changed files locally and retains removed publishers only on the prior side. It compares each result against a full rebuild of the allowed checkouts.

The experiment falls back to separate views on a stale replica, a changed grant or branch, a moved publication, ambiguous identity, parse error or incomplete set. The CLI option above uses its own authenticated protocol. Other changed languages, dynamic topics, path-level ownership and paging still require separate validation.

### Enforce the release policy

Run the gate directly on the trusted query host in a protected CI step. Supply the expected version, base and head from trusted release inputs. Keep this command and its state outside pull request control. Never give untrusted jobs direct graph or state access.

```sh
contextvoyage-governance --state reviews.sqlite gate --graph graph.sqlite \
  --version 1 --base aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
  --head bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
```

Require exit zero for this check. Exit 2 holds a release. Treat every other failure as a hold too. The gate checks the declared environment, revision set, sync age, traversal and ownership gaps, parse errors, unresolved calls, publication provenance and latest verification for **every registered repository**, including the producer. An extra indexed repository also requires reconciliation. The gate reports the decision and snapshot identifiers without repository details. Keep these results within the release audience. Ordinary scoped queries stay advisory.

The operator supplies the repository inventory and changed paths. The gate cannot discover omitted repositories absent from both graph and plan, validate that the paths cover the full diff, authenticate a pasted test reference or prove compatibility. Require independent CI test results and owner approval. Run a fresh gate at release time. Its unsigned output is a local decision record. The CLI does not send registration or gate results to the gateway audit.

### Investigate a release window

For a deployed graph, set the exact environment, for example `prod`. Optionally include an `observations` list inside a registered repository. The following entry uses a synthetic artifact and a timezone-aware interval.

```json
{
  "artifact": "orders-2.7.1",
  "start": "2026-12-25T10:00:00Z",
  "end": "2026-12-25T10:15:00Z",
  "reference": "trace-batch-42"
}
```

Use **Incident timeline** to review observations in descending start order and filter by artifact, repository or reference. Enter the incident time in UTC to select intervals containing it. The start is inclusive and the end exclusive. These are operator-supplied records. Confirm deployment versions, traffic and time bounds against [runtime evidence](OPERATIONS.md). The portal cannot infer live exposure or incident cause from the default branch.

### Back up and upgrade

The portal is disabled until `--review-state` is configured. Existing MCP clients and indexes require no migration. Stop writes or use SQLite's backup API for consistent backups of the state database. Retain the corresponding graph, release plan, issuer policy and audit under the same access controls. Recheck grants, bundle identities and version before resuming after a restore. Do not point multiple Helm replicas at independent copies of the same review state. Use a single authoritative portal instance. Disable the portal by removing the flag and restarting the gateway.

## Inspect a query host

After synchronization, run `contextvoyage web --graph /state/private/graph.sqlite` on a trusted machine. This is a private operator view of the complete local file. It does not apply gateway folder grants. Keep the URL private. The dashboard never needs store credentials.

Choose **Hub & freshness** to inspect the environment, local sequence, last successful sync, last graph update and publication times. Pending rows show the revision still awaited. Rejected bundles and stale replica shards are flagged. Reload the status after the next sync. Use **Services** and **Packages** to investigate the effects of a stale dependency.

A sync compares the repository manifest with local state, including revisions and bundle digests. A restored store can reuse old sequence numbers. The next sync reconciles those entries and removes repositories missing from the restored store. Back up the store before a restore and check the resulting list.

## Operate it

Publishers send complete fact bundles for their repositories. On sync, each query host stores the whole graph for its selected environment in SQLite. Sync compares repository manifests, applies changed bundles and refreshes links across the graph. Measure memory, storage and sync latency with representative bundles before expanding the pilot. The regular test matrix uses SQLite. A [disposable PostgreSQL and Helm rehearsal](READINESS.md#shared-deployment-rehearsal) covers a small fixture. Qualify your own staging topology separately.

- **Freshness** `index_status` lists `stale_repositories`, where a newer commit is known or the last facts were unusable. `contextvoyage-hub status` lists published bundles under `repositories`. Check `pending` and `deployments` separately for repositories without a published bundle.
- **Metrics** Watch request errors, latency, graph age and `contextvoyage_hub_sync_age_seconds` on the metrics port. An idle sync updates only the sync timestamp.
- **Audit** `python3 -m contextvoyage.audit_export` writes each record to standard output as JSON lines or CEF and remembers its position. After a crash it can repeat a record, so remove duplicates downstream if that matters.
- **Upgrades** The hub accepts facts only from the same index format. Upgrade the hub and builds together when the format changes, then republish each repository.
- **Backups** Back up PostgreSQL. Query hosts rebuild their graph from it.

## What is not covered

- C# support includes [ASP.NET Core routes](INJECTION.md#aspnet-core-routes), [selected typed HTTP clients](INJECTION.md#typed-httpclient-and-aspire), [service registration and constructor injection](INJECTION.md#net-service-registration), class and interface regions, source search and related impact traversal. General C# call analysis is unavailable. Refresh with the updated language extra and review retention before publishing private replicas.
- Rust supports [syntax-based calls](AGENT_CONTEXT.md#language-coverage). Ruby, PHP, Scala, Swift and Terraform are not analyzed. Repositories in those languages appear only through formats such as OpenAPI, GraphQL and SQL.
- Calls whose address is known only at run time stay unresolved. Add [trace evidence](../GUIDE.md#add-partner-and-runtime-evidence) for those.
- Spring Cloud Config prefixes require a unique matching application and supported shared configuration. Independent hub publishers cannot mount controllers in other repositories. A URL variable that is assigned more than once also stays unresolved.
- Render and lint the Helm chart, then validate the image, chart, PostgreSQL and your identity provider together in staging.

## Publish checks and merge request notes

By default `contextvoyage-pr` posts nothing. In a trusted job with a single root Git checkout indexed at the proposed commit, choose a destination. Both delivery modes require a single 40-character lowercase Git commit ID at the index root. Replace the sample targets and database paths. Use `--summary-only` for count-only logs.

```sh
contextvoyage-pr base.sqlite head.sqlite --graph shared.sqlite --summary-only --github-check owner/repository
contextvoyage-pr base.sqlite head.sqlite --graph shared.sqlite --summary-only --gitlab-mr '123!45'
```

The [GitHub Checks API](https://docs.github.com/en/rest/checks/runs) needs a trusted `GITHUB_TOKEN` with checks write access and uses `GITHUB_API_URL` or the public API. Rerun on each new commit. Each invocation creates a completed neutral check, or success or failure with `--gate`. Configure required checks independently in the repository. For detailed private Markdown, `--repository-url https://github.com/owner/repository` links contract candidates to the pinned base or head file. Verify the target repository and audience first. Shared graph evidence stays unlinked. JSON includes suggested reviewers and changes to the set of reachable contract nodes.

For the [GitLab notes API](https://docs.gitlab.com/api/notes/) set `GITLAB_TOKEN` for a dedicated account with API and merge request note access. `CI_API_V4_URL` defaults to the public GitLab API. The command checks the current merge request head before writing and updates its own marked note. A concurrent push can still race the write. Serialize jobs and rerun on updates. The note identifies the reviewed commit. Use the job exit status with `--gate` for enforcement.

Both destinations receive counts and fixed guidance. The existing `--post` option shares detailed Markdown. Test with disposable projects before wider rollout.
