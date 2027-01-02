# Release and production readiness

ContextVoyage 1.0.0 establishes a stable local change review workflow. The shared gateway, publishing infrastructure and Enterprise portal remain controlled pilots. Production deployment needs evidence from your environment.

**Before rollout**, [rehearse an upgrade and rollback](#upgrade-and-rollback), verify a known citation and check that a restricted reader cannot retrieve excluded evidence. For shared deployments, [rehearse a failed publication](#shared-deployment-rehearsal) before [expanding the pilot](#before-expanding-a-pilot).

For [organization pilots](ORGANIZATION.md), exercise an unassigned repository, a shared repository with two path owners, a failing fetch and a stale CI publication. Check that a restricted reader cannot see another team's records or edges. Rehearse restoring the directory alongside its graph and verify that a bound release holds without its directory. The optional directory is a single-host service.

## Compatibility in 1.x

The supported local path is `init`, `doctor`, `refresh`, `review` for Git edits and `team-review` for indexed files on Linux and macOS. Keep existing command names, documented arguments and advisory exit semantics compatible within 1.x. A successful review means the report ran. It never establishes that deployment is safe.

The [MCP input baseline](../tests/mcp-v1.json) records the tool names, required arguments, types, bounds and compact membership at 1.0.0. [Compatibility tests](../tests/test_v1_contract.py) check the registry and an end-to-end review on retained evidence. Treat new optional arguments, tools and result fields as additive. Clients should check actual tool discovery, tolerate new fields and verify citations with `file_at` using the returned digest. The [focused review profile](CONTEXT.md#focused-review-profile) uses `get_evidence` instead. Scoped clients can see fewer tools. Report formatting, rankings and exact matches can change with extractor improvements. Internal Python APIs, SQLite tables, generated HTML and URL fragments are outside this contract.

## Upgrade and rollback

**Enabling [Explore](AGENT_CONTEXT.md#upgrade-and-roll-back)?** Review folder-only grants and retained source before refreshing. Verify a known caller, an excluded path and the loss of excerpt access when `file_at` is removed from a tool allowlist. On a hub replica expect `published_call_summary`. Confirm internal callers against an authorized full index at the same revision.

**Enabling [Batch & exports](BATCHES.md)?** Refresh existing indexes with the original flags and republish affected bundles. Verify a known job, one file reader and a restricted view before rollout. Review the new `unresolved_batch` coverage warning on a representative change. Keep the previous package and snapshots for rollback.

**Moving to 1.1.60 or later?** Record `compiler_scope` from `index_status` before changing a compiler index. Older indexes without a scope retain folder isolation. Fresh standalone Git checkouts can compile across folders. Managed refreshes and folder selections stay restricted.

Upgrade readers before writers. For grants inside a checkout, use `--compiler-scope restricted` on the index and scheduled sync commands. Repository-wide indexes reject folder grants. For independent access below a top-level folder, use separate indexes. Follow the [scope table](COMPILER.md#choose-a-compiler-scope) before changing grouping. Verify one allowed path and one excluded path on the candidate snapshot before republishing. Repeat both checks on the replica.

**For every upgrade**

1. Record `contextvoyage --version`, `contextvoyage workspaces list`, optional dependencies, enabled compilers, dashboard home and project MCP settings. Choose a known file and save its current review privately.
2. Stop watch jobs, dashboards, stdio servers and writers. Copy the complete private state directory, including SQLite sidecars, and project configuration into protected backup storage. Use a separate test home for a rehearsal. Avoid copying live databases.
3. Upgrade with the original installer. For a pinned uv tool, set `VERSION` to the approved release and use `uv tool install --force "contextvoyage==${VERSION:?}"` for core or `uv tool install --force "contextvoyage[languages]==${VERSION:?}"` for the language extra. Preserve any other installed extras. Run `contextvoyage doctor --workspace shop` and `contextvoyage refresh --workspace shop`, replacing `shop` with a saved name. Run `contextvoyage team-review --workspace shop orders/api.py --json` with your known path. Verify owners, callers, coverage and digest changes against the actual checkout. Restart the clients and repeat the check through MCP.
4. Disposable workspaces created by 0.10.0, 1.1.10 and 1.1.11 were refreshed in place and rolled back from separate backups. A 0.10.18 workspace can also refresh in place. For the 1.1 comparison workflow, refresh before editing to establish a managed baseline. Rebuild both [pinned Git indexes](CONTEXT.md#choose-the-right-revision) with matching options to count omitted paths. Previous callers need an indexed baseline before edits. Older or incompatible indexes may require a rebuild. Reapply optional imports at the correct revisions and check saved folder boundaries. The chart version and index format are independent of package versions.
5. To roll back, stop the new processes, set aside the new state, reinstall the exact previous version with its original extras and restore its matching backup and client settings. Repeat the known-file check before resuming work. Keep evidence produced by different graph generations separate.

Upgrade [hub state and branch expectations](OPERATIONS.md#reconcile-a-branch-head) on a restored copy first. Keep a single endpoint or affinity while versions differ. Run the same signed publication set on two isolated query hosts. Alternate full MCP map pages and PR batches and compare with one host. Then change a grant, assignment, publication, pending status or rejection and confirm continuation fails. The [local replica regression](../tests/test_hub.py) exercises SQLite query graphs. A production load balancer still needs its own test. The directory continues to require one authoritative query replica. For rollback, restore the matching store and policies, rebuild all query databases and discard old page tokens.

For a shared deployment, rehearse the [operational procedures](OPERATIONS.md) separately. Check access and publication identity, republish and synchronize, then compare expected revisions under representative grants. A successful local restore does not validate shared recovery.

## What the repository checks

| Check | Evidence | Remaining limit |
| --- | --- | --- |
| Installability | [Package job](../.github/workflows/test.yml) builds a source archive and wheel. [Isolated smoke test](../scripts/check_dist.py) installs the wheel, checks assets and commands, indexes twice and queries MCP after removing the example sources. | Optional compilers and model files need separate provisioning. |
| Correctness | [Tests](../tests) cover extraction, queries, gateway restrictions, identity, synchronization and incident analysis. | Candidate dependencies and incident rankings require human review. Measure false positives and missed links on representative changes. |
| Capacity | [Team workload](TEAM.md) exercises synthetic identities, concurrent queries and grant changes. | The [CI run](../.github/workflows/test.yml#L42) with 550 identities uses 16 clients. It cannot establish capacity for 550 simultaneous requests. |

## Measure the review workflow

Run these from the checkout in separate processes. The guided Commerce replay compares full and compact stdio listings and verifies two subscriber citations by digest. It reports wire bytes and elapsed time, excluding model reasoning. The inventory runs add mixed-language paths, ownership and synthetic history directly to SQLite, then measure private dashboard reads and verify snapshot consistency across a concurrent commit. They exclude parsing, network and browser layout. The private dashboard retains one filtered file ordering per reader so subsequent pages with the same filters reuse that work. A committed change or database replacement clears it. Live Git status and maintenance reports bypass it. Compare first and warm filter timings separately.

```sh
python3 -m benchmarks.benchmark_review
python3 -m benchmarks.benchmark_review --files 10000
python3 -m benchmarks.benchmark_review --files 100000
python3 -m benchmarks.benchmark_pages --services 5000 --rounds 5
```

Run `python3 -m benchmarks.benchmark_release` for all six measurements. CI enforces a 6,000-byte compact response and 250 MiB memory budget. It reports the tighter latency targets alongside broader runner limits. Above 5,000 files the default Files view can page 25 rows at a time directly from SQLite, including path searches and folder filters with code-first or path ordering. This applies before the full inventory is cached. Global facets, additional sort orders and maintenance analyses still require a full inventory. These timings describe the reader operations, excluding browser rendering and the Overview page.

The last command generates one topic with an independent subscriber file per service in memory. It compares every page, including membership details and digests, between separate impact queries and the local PR iterator. It alternates execution order and reports median total read time. Database setup, HTTP, discovery of changed contracts and report formatting are outside the timing.

For a starting list, run `python3 -m benchmarks.benchmark_cases mine /path/to/repository --after 2026-01-01 --count 25` on an approved local history. Confirm the proposed pairs independently. Before measuring adoption, freeze at least 30 historical changes across teams. Include genuine no-impact cases, duplicate route names, missing parsers and dynamic calls. Have owners label callers, owners, tests and expected unknowns without seeing predictions. Hold back those labels from reviewers. Rotate editor search, ordinary agent search, compact MCP, full MCP and dashboard review across comparable tasks. Track setup time, time to first verified external caller, omitted and incorrect callers, unsupported assurances and reviewer corrections. Record model, tool, grant and snapshot versions. Keep the study private and advisory. Synthetic latency cannot establish reviewer productivity.

### Compare refresh and storage

Use an empty temporary directory and a trusted copy of the previous source. The refresh comparison creates three disposable databases. Allow several GiB for a 100,000-file run. Run the graph and searchable-source variants separately on an idle host.

```sh
prior=$(mktemp -d)
git archive 6e363ea contextvoyage engine.py pyproject.toml | tar -x -C "$prior"
python3 -m benchmarks.benchmark_refresh --baseline "$prior" --files 100000 --repeats 5
python3 -m benchmarks.benchmark_refresh --baseline "$prior" --files 100000 --repeats 5 --code
python3 -m benchmarks.benchmark_refresh --baseline "$prior" --files 10000 --repeats 5 --code --cold-only
python3 -m benchmarks.benchmark_managed_refresh --baseline "$prior" --files 2000 --repeats 5
python3 -m benchmarks.benchmark_word_storage --files 3000 --repeats 100
python3 -m benchmarks.benchmark_word_storage --files 10000 --repeats 150 --lookup scalar
python3 -m benchmarks.benchmark_word_storage --files 10000 --repeats 150 --lookup postings
python3 -m benchmarks.benchmark_word_storage --files 10000 --repeats 150 --lookup join --grant-proof ranges
```

The first comparison alternates execution order on identical files. It checks a caller after each run, compares stored facts with a fresh build at the end and samples SQLite sidecar size every 10 ms. Short-lived peaks can be missed. A graph-preserving Python edit can avoid rebuilding joins. Changes to call lines, imports, contracts and removals take the full path. Measure those separately before setting a service objective.

The `--cold-only` comparison starts each build with an empty database. It disables both stage timing and the sampler, and reports process CPU time alongside elapsed time. Filesystem caches remain warm. Compare several alternating pairs before attributing a change to the indexer.

The managed comparison times complete CLI processes including startup and the status probe. It runs `init`, unchanged refresh, one edit, a selective refresh with another checkout deliberately left behind and a full catch-up. Each arm uses its own private home. Check the selected repository's timestamp, all saved digests, the exact caller and final equality with a clean build including source chunks and Git history. These times describe a different workload from standalone indexing.

The storage comparison builds disposable copies with integer keys for paths and nodes. It checks decoded rows, filtered and unfiltered top-six rankings, negative queries and reconstruction after deletes, renames and insertion. By default a final join restores the node names. `--lookup scalar` looks up each ranked name directly. `--lookup postings` streams distinct node numbers for each search term before grouping them. All three time the same two-term queries. Compare whole database bytes after compaction and p95 per query class.

Review `setup` separately from warm reads. On a new restricted connection the experiment proves that the allowed path ranges give the exact same triples as the existing access filters. This can be expensive. If they differ, for example when a compiler link crosses a nested grant, each lookup goes through the existing filters over the decoded copy. These methods require one immutable generation and a new connection on every grant change. The prototype has no migration or runtime switch. Keep existing indexes until representative query mixes, connection cost, live updates, concurrency and rollback have also been verified.

The default proof compares sets of triples in both directions. With `--grant-proof ranges`, the benchmark checks every dictionary path against the permitted prefixes, then counts packed and restricted rows inside the verified intervals. The restricted view can only remove rows from the same one-to-one decoding. Equal counts therefore establish that the ranges include no filtered rows. This reasoning depends on the immutable copy and that exact view definition. The benchmark still checks output against the original index on every query.

For the [publisher option](OPERATIONS.md#compact-a-read-only-replica), use a separate comparison on synthetic Git checkouts. Supply the path to a trusted previous checkout to run its Python reader in a separate process.

```sh
python3 -m benchmarks.benchmark_compact_replica --files 3000 --repeats 150 --older /trusted/v1.1.85
python3 -m benchmarks.benchmark_compact_replica --files 10000 --repeats 150
python3 -m unittest tests.test_compact_replica
```

Both files are published from the same shard and vacuumed. Require every visible word triple, ranked result, revision and tool answer to match apart from publication IDs and analysis time. The benchmark checks controls separately, then times rare, mixed and common queries with three scopes. The local targets are at least 20% fewer whole-file bytes and at most 10% p95 slowdown in each warm class. Read `first_search` separately. It times 30 new connections per scope with a warm filesystem cache, including revision checks, authorization, one rare search and close. A short-lived CLI can spend more time proving grants than reading the results. Measure this cost, publication time, staging space and queries with many grants in your environment. A false permission result or stale revision blocks rollout regardless of the measurements.

### Rehearse access and recovery

Install the identity extra in a checkout with Git. Run `python3 -m benchmarks.benchmark_operations --rto-seconds 60` for a disposable SQLite rehearsal. The target is an example. Replace it with an agreed recovery objective. The command fails if restored service exceeds the target, a published revision is missing, or any assertion about access, audit outcomes or returned services fails. Run with Python assertions enabled.

For PostgreSQL install the hub extra and use a local Docker engine with `postgres:16-alpine` already present. Run `python3 -m benchmarks.benchmark_operations --rto-seconds 60 --postgres`. The command starts a disposable store on loopback, takes a custom-format `pg_dump`, runs `pg_restore` into a new database and removes the container. It accepts no operator database URL.

Both variants use local signing keys, intercept publication transport and recover into a new location. The clock starts immediately before the database restore and ends after a verified authorized read. Checks include a failed publication, an out-of-date replica, narrowed and revoked grants, signing key rollover and a withheld response during audit failure. Rehearse production-scale restores, identity, ingress and replication separately with the [operator guide](OPERATIONS.md#rehearse-recovery-on-postgresql). Include actual incident detection and operator response in the pilot target.

#### Check release changes during synchronization

Keep one authoritative [review state](ENTERPRISE.md#track-consumer-migrations). On the trusted operator host, compare `contextvoyage-governance --state reviews.sqlite status --graph graph.sqlite` with the release owner's expected version, base, head, inventory and publication identities. Repeat for each candidate graph before routing requests to it. The command can exit 2 for pending reviews even on a fresh graph. Inspect the separate gaps. Keep this full report private.

1. Start a read against the earlier release. Move a subscriber to another line, publish the new commit and interrupt a test sync. Check that the previous citation and digest remain together.
2. Complete sync and change the plan. A read that already opened a snapshot can finish against the earlier revision. A new read using the previous version or generation must fail on the updated service. Reload the registry and get a fresh download.
3. Withhold one replica. While its graph and plan still agree on the previous release, it can serve that release within the sync-age limit. A narrower grant can also succeed if only a hidden repository differs. A successful scoped read alone cannot establish fleet readiness.
4. Restore the lagging replica. Compare the same authorized scope and generation across nodes and check the exact new source line and file digest. Repeat under a narrower grant and verify that the previous broader scope's pin is rejected. Reconcile successful, denied and invalid requests with the audit before reopening traffic.

### Measure dependency maps

Run each workload alone. The map benchmark builds 50 synthetic repositories with shared team ownership. Sparse has one dependency. Dense uses an all-to-all event topic. `--restricted` grants only the first ten repositories. Every run checks visible counts, evidence, order and paging against the render of the same collection. [Separate regressions](../tests/test_map_projection.py) compare against per-file ownership and check grant, assignment and refresh changes.

```sh
for shape in sparse dense
do
  python3 -m benchmarks.benchmark_review --map "$shape" --files 100000 --rounds 20
  python3 -m benchmarks.benchmark_review --map "$shape" --files 100000 --rounds 20 --restricted
done
python3 -m benchmarks.benchmark_review --map dense --topics 42 --files 100000 --rounds 1
```

A December 2026 development run on Apple silicon with Python 3.13.7 measured the following 20-round distributions. Times are median / p95 in milliseconds for the focused team read. Cold opens a SQLite connection with a potentially warm OS cache. Warm reuses a connection and collects the visible graph again on every read. Both exclude setup, network and browser work. Peak memory includes fixture construction.

| Scope | Visible files | Links | Warm before optimization | Cold | Warm | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sparse | 100,052 | 1 | 382.86 / 389.60 | 77.39 / 80.35 | 75.45 / 76.42 | 73.1 |
| Dense | 100,100 | 2,450 | 388.63 / 399.92 | 78.76 / 80.80 | 77.70 / 78.64 | 74.0 |
| Sparse, restricted | 20,012 | 1 | 95.03 / 98.92 | 38.70 / 39.27 | 37.49 / 37.66 | 44.6 |
| Dense, restricted | 20,020 | 90 | 95.94 / 101.72 | 39.09 / 39.46 | 37.94 / 38.23 | 44.4 |

For the full dense case, median collection took 77.63 ms and rendering took 0.34 ms. A subsequent page took 78.01 ms and focusing on the shared team took 78.65 ms. Profiling located repeated owner and repository lookups across files. Collection reuses uniform folder ownership within one read, checks path-specific exceptions individually and skips unnecessary sorting. There is no shared grant cache. The separate 42-topic stress run reached the 100,000-link cap out of 102,900 candidate links and signalled truncation.

Use 150 ms warm p95 and 250 MiB peak process memory as local regression targets for these single-topic fixtures. Measure your own directory, file-specific ownership rules and concurrent traffic before setting a service objective. Three alternating runs of the six release benchmarks on the same machine passed the runner budgets. The median of the three runs moved from 55.53 to 55.60 ms for Files, 72.64 to 71.90 ms after a write, 45.0 to 45.3 MiB, 6.78 to 7.15 ms for impact p95, 42.62 to 43.92 ms for paging and 5,922 to 5,983 compact bytes against v1.1.10.

### Verify pinned Git changes

Use the [Fineract regression runner](../benchmarks/benchmark_fineract.py) from a source checkout with Python 3.13, Git, SQLite FTS5, the [language dependencies](../requirements/languages.txt) and several GiB of temporary disk space. The fetch commands download public objects. The verification runs offline against the pinned commits, without starting Fineract or executing Gradle.

```sh
repo=$(mktemp -d)
git init -q "$repo"
git -C "$repo" remote add origin https://github.com/apache/fineract.git
git -C "$repo" fetch --no-tags --depth=2 origin $(python3 -m benchmarks.benchmark_fineract "$repo" --commits)
git -C "$repo" fetch --no-tags --depth=32 origin $(python3 -m benchmarks.benchmark_fineract "$repo" --recent --commits)
python3 -m benchmarks.benchmark_fineract "$repo"
python3 -m benchmarks.benchmark_fineract "$repo" --recent
```

The default six cases check first parents, exact changed paths, PR gate outcomes, Avro additions and cited Cucumber definitions. Use `--reverse` to change replay order. The separate `--recent` set covers 30 consecutive first-parent changes ending at a fixed revision. It checks reviewed file digests against Git, accounts for omissions, compares the final incremental graph and search sources with a clean build and checks an unchanged refresh. A failed invariant stops the run. Delete the disposable repository after verification.

These are development regressions. The matches measure consistency with Git and the recorded expectations. Use different, independently labeled cases for the paired study below.

### Score independently labeled reviews

Use one approved private index per snapshot and one JSON object per line in a separate labels file. This example matches the Commerce fixture.

```json
{"paths":["orders/api.py"],"services":["shipping","warehouse"],"owners":["team:shop/shipping","team:shop/warehouse"],"tests":["orders/tests/test_cancel.py"],"gaps":[]}
```

Run `python3 -m benchmarks.benchmark_review_labels graph.sqlite labels.jsonl` from a checkout. The local scorer opens one read-only transaction and outputs counts. Include all five arrays, using empty arrays for expected absences. Use unique path sets within a snapshot. Label services by name and owners by their exact downstream team IDs. Resolve ambiguous service names before scoring. The [scorer](../benchmarks/benchmark_review_labels.py) compares returned service names, owner sets, test paths and gap codes independently. Inspect incorrect service-to-owner assignments separately.

Divide matched counts by reported counts for precision and by expected counts for recall. Leave zero denominators undefined. Check controls with unexpected predictions and incomplete or truncated reviews individually. The scorer measures the bounded review output. It cannot establish reviewer productivity, prove caller completeness or replace the independent label study above. Keep labels, snapshots and detailed failures private.

## Shared deployment rehearsal

Start with the [loopback Compose rehearsal](DEPLOYMENTS.md#docker-compose-on-a-laptop). Check the administrator and Orders-only views, interrupt the disposable store, verify the configured sync-age behavior and recover. Rehearse a [restore into an empty destination](DEPLOYMENTS.md#move-an-enterprise-installation) and recheck identity revocation, assignments and release holds before moving live traffic. Use a matching application image and chart for the readiness probes.

In January 2027 a local Commerce rehearsal published three approved Git revisions to a Compose hub running PostgreSQL 16. The restored directory retained all three teams, and the administrator saw both expected dependencies while the restricted reader saw only Orders. A separate restore of signed publications on a single-node kind cluster checked PostgreSQL certificate and host verification, release history and a blocked release. When the database became unreachable, ingest failed readiness but stayed live. The query pod served its saved graph until the configured age limit. Both pods recovered without restarts, and the access restrictions and release hold still applied.

In a December 2026 development rehearsal, the 36 hub tests ran against an isolated PostgreSQL 16.16 database. A custom-format backup of a two-repository test store restored into a fresh database. A new SQLite replica recovered both signed revisions, Cart's API call to Orders and the pending Orders branch. The rehearsal checked the project's public GitHub main ref before and after [reconciliation](OPERATIONS.md#reconcile-a-branch-head). The verified expectation remained pending until the corresponding signed publication arrived.

A separate one-node kind cluster ran Kubernetes 1.34.0, Helm 4.2.3 and the local hub images. Two runs installed v1.1.11, published Orders and Cart, upgraded to a development build, rolled back and repeated the upgrade. The second run used the stamped v1.1.12 candidate. Two query replicas accepted the same scoped snapshot token after upgrade. An Orders-only reader saw no Cart evidence. Both hosts denied a revoked synthetic token after the Secret update while the restricted reader retained access. Observed delays of 62.1 and 56.2 seconds included Secret propagation and polling with `query.keySeconds=3`. These measurements give no upper bound on revocation delay. A separate single-replica directory retained two team assignments and two indexed revisions through a pod restart. The authenticated browser portal checks use disposable identities independently of the static preview.

These checks used loopback requests, local storage and a test issuer. The GitHub and GitLab webhook delivery tests use authenticated synthetic events. Live webhook retries, a live GitLab ref, production identity, TLS ingress, load balancer routing, failover between nodes, recovery objectives and sustained load still need staging evidence. The [operator recovery guide](OPERATIONS.md#rehearse-recovery-on-postgresql) describes a disposable restore. Never treat a successful pod rollout as evidence that the graph is complete or current.

## Before expanding a pilot

1. Assign service and data owners. Review [security boundaries](../SECURITY.md) and classify each source. Restrict index, backup, audit and report access. Verify a revoked user loses access across every replica and an unauthorized user receives no evidence.
2. Follow [operations](OPERATIONS.md) in staging with the intended identity provider, transport and replica topology. Simulate a failed publication and a missing replica. Restore a backup and verify query results and grants. Record recovery time and data loss against agreed targets.
3. Replay a representative mix of MCP queries while indexing and rotating grants. Measure tail latency, error rate, memory, disk usage and snapshot age under expected peak concurrency. Agree on limits and alerts with the service owner before rollout.
4. Pin the reviewed artifact and tool versions. Rebuild incompatible indexes from source. Rehearse rollback with the previous binary and its matching snapshot. Record the version, test results, unresolved risks and rollout owner.

Keep the pilot limited until these checks pass. See [evaluation](EVALUATION.md) for measured workloads and [the roadmap](ROADMAP.md) for planned work.

## Run a paired historical study

Use `python3 -m benchmarks.benchmark_study labels.jsonl trials.jsonl` on private inputs. Freeze at least five historical changes in each of `api`, `event`, `library`, `removal`, `ambiguous` and `control`. Use an opaque case identifier tied to one repository, base, head and pinned snapshot in a private register. Have independent maintainers identify affected components and decide whether a safety assurance would be false before seeing trial results. Keep the labels hidden from participants. Record grant, model, tool and environment versions. Randomize order and avoid showing a reviewer the same change twice.

A label row and one trial row follow. Use separate files. Replace these examples with real observations.

```json
{"case":"change-01","scenario":"event","independent":true,"affected":["shipping"],"unsafe":true}
```

```json
{"case":"change-01","workflow":"compact","found":["shipping"],"seconds":70,"first_verified_seconds":18,"tools":5,"tokens":950,"assured_safe":false}
```

Collect exactly one adjudicated result per case for each workflow. Use `editor` for ordinary search, `agent` without ContextVoyage, `compact` and `full` with MCP, and `dashboard` for a developer review. Use null for absent first verification and zero for unused tools or tokens. Keep incorrect suggestions in the found list. The scorer checks input completeness and prints aggregate metrics, including changes where compact or full MCP identified a labeled component missed by the unaided agent, or the dashboard identified one missed with editor search. Inspect misses and false assurances separately. The scorer cannot establish label independence. The bundled test exercises only synthetic inputs.

### Freeze and check the three-team study

The stricter protocol requires three teams, ten historical changes per team, exactly five changes in each category overall and five adjudicated workflows for each change. Use newly recruited teams and independent owner labels. Exclude all development fixtures and changes used to tune the product. Record the observation window and agree on what counts as a reviewer or rollout change in advance. Obtain permission for any eventual aggregate publication.

Before showing predictions, an independent custodian adds a private `team` ID, `historical: true` and a `critical` subset of `affected` to each label. For instance, `"critical":["shipping"]` identifies a consumer whose omission requires investigation. Validate the 30 rows and store the digest in a separate protected record with the freeze time.

```sh
python3 -m benchmarks.benchmark_study labels.jsonl --freeze
```

After the reviewers finish, have an adjudicator verify each of the 150 trial rows and add `"adjudicated":true`. Record one follow-up row per team, using only its own opaque case IDs and the same observation window. Ask whether someone repeated the workflow without assistance and whether the team would pay to continue. Use `yes`, `no` or `undecided` for interest. Record elapsed setup and ongoing maintenance separately in minutes. Example fields follow.

```json
{"team":"t1","setup_minutes":18,"maintenance_minutes":12,"reviewer_changed_cases":["change-01"],"rollout_changed_cases":[],"unaided_repeat":true,"paid_interest":"undecided"}
```

Set `FROZEN_DIGEST` from the custodian's original record. Recomputing it from the current labels would defeat the freeze check.

```sh
python3 -m benchmarks.benchmark_study labels.jsonl trials.jsonl \
  --frozen-digest "${FROZEN_DIGEST:?}" --adoption adoption.jsonl
```

The report gives workflow counts and denominators, first-evidence and total review medians, adoption aggregates and an `investigation_required` flag. A critical omission or false assurance requires private investigation before making stronger claims. A clean result cannot authorize release. The digest detects changed bytes, while independence, provenance and adjudication require human oversight. Keep trial details, label files, the register and digest private. Only publish approved aggregates with the sample size, missing evidence, selection method and limitations. No participant outcomes are bundled.
