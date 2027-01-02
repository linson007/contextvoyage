# Operating change and incident reviews

| Symptom | First check | Verify recovery |
| --- | --- | --- |
| Workspace busy | [Find the active writer](#troubleshoot-a-busy-local-workspace) | One refresh completes and the timestamp advances. |
| Unexpected branch | [Compare the branch head](#reconcile-a-branch-head) | The intended commit matches the indexed revision. |
| Refresh failed | [Inspect indexing jobs](#check-organization-indexing) | The failed repository has a fresh successful job. |
| Stale citation | [Check the last refresh](../GUIDE.md#keep-the-index-current) | Repeat the lookup and check the returned file digest |
| Missing method | Check [compiler scope](COMPILER.md#choose-a-compiler-scope), parse errors and [gateway grants](../GATEWAY.md#method-context-permissions) | Verify a known declaration in a permitted file at the expected revision |
| Deployment mismatch | [Check the release window](#investigate-a-deployment) | The observed revision agrees with the release plan. |
| Ingest unavailable | [Compare liveness and readiness](DEPLOYMENTS.md#check-readiness-and-recovery) | The policy loads, PostgreSQL permits writes and a signed test publication reaches the query host. |
| Migration mismatch | [Check the original pins and destination](DEPLOYMENTS.md#verify-and-roll-back) | The transfer verifies, a known link resolves and restricted access remains limited. |

The following commands are for a pilot on trusted machines. Refresh older indexes before querying. For a reproducible example, run the [warehouse replay](INVESTIGATION.md#try-the-warehouse-example) first and keep the same shell.

For release-specific investigations, [pin each checkout to the deployed commit](CONTEXT.md#choose-the-right-revision). For a proposed change, [compare independent base and head indexes](CONTEXT.md#review-a-change) before checking compatibility.

## Check organization indexing

Use [organization setup and recovery](ORGANIZATION.md#upgrade-and-recover) for the single-coordinator worker and optional shared directory. On a signed query host, check the job and the applied revision separately.

```sh
contextvoyage org --state org.sqlite --graph graph.sqlite show
contextvoyage org --state org.sqlite audit --limit 25
contextvoyage --db graph.sqlite --organization org.sqlite dependency_map --section unresolved
```

For a queued job, check **Teams & repositories → Indexing** and [resume the Git worker](ORGANIZATION.md#resume-queued-indexing) with the approved source. For a missing publication, check the expected name, publisher authorization and sync status. For a failed managed job, check provider access, Git credentials, disk space and key bindings before retrying. A cancelled job needs an explicit queue action. Consult the [schedule and retry rules](ORGANIZATION.md#index-and-refresh-repositories). A visible earlier revision may be stale.

## Troubleshoot a busy local workspace

For local dashboard and CLI indexes, keep the private dashboard directory on a local disk. Each workspace uses one SQLite database in WAL mode. A refresh stages changes before taking the write transaction. Readers can keep using the previous commit. An update to a different workspace can run concurrently.

1. Check the full path under **Manage → Workspaces** and [select the same workspace](../GUIDE.md#select-a-workspace) in the CLI. Check for an active refresh on that workspace. Let it finish or cancel it before commit. A running `--watch` session skips busy cycles.
2. If the first refresh after upgrading reports a lock, close older dashboard, watch and MCP processes that use the index. From the workspace root, run `contextvoyage refresh` once to complete the WAL transition. Restart those processes using the updated installation.
3. From the same root, run `contextvoyage doctor` and check the refresh time and parse errors. If locks persist, check for other writers and verify the location of `--home`. Leave SQLite’s `-wal` and `-shm` files in place.

For [selective refreshes](../GUIDE.md#refresh-individual-repositories), check the timestamp of each repository involved in the review. A recent update to one checkout says nothing about unindexed edits in its callers.

## Investigate a deployment

For an interactive read of an indexed request, open [Incidents in the private dashboard](INVESTIGATION.md#investigate-a-trace-in-the-dashboard). Choose a trace to see the diagnosis, recorded events and possible source callers.

```sh
python3 -m contextvoyage.investigate --db "$lab/db" aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa staging \
  --html "$lab/incident.html"
python3 -m benchmarks.benchmark_incidents
```

The first command emits JSON and a private, self-contained HTML report. It refuses to overwrite an existing report. Use repeated `--allow` flags to restrict an operator export. Sharing a report shares the included data even after access is revoked.

The MCP tool `diagnose_incident` includes candidate sources and prior failures. Inspect each finding in this order.

1. Check whether the trace is complete and whether the current revision matches the deployment. The converter accepts a full 40- or 64-digit Git hash in OTLP resource `service.version`. A normalized span can carry that hash in `revision`. Tags and shortened hashes do not establish a match.
2. Review `sources`. A frame uses the exact index-relative path, including the repository folder in a multi-checkout index. A normalized span can include `"frame":{"file":"warehouse/release.py","line":9}`. The converter looks at code file and line attributes and the innermost usable relative Python traceback location within the last 8 KiB of each exception stack. It keeps one location, never the stack text. Absolute paths and parent traversal are ignored during conversion. The line needs an indexed excerpt or a verified position within retained source. For a pasted stack frame, use [automatic lookup](CONTEXT.md#automatic-lookup) and check ambiguous paths separately. The 400-character record limit still applies.
3. Each source can show an indexed revision and deployment state. In Git mode, `changed_from` identifies the first parent when the line is in a current-side change at the indexed HEAD. A mismatch suppresses change attribution. Unknown deployment means the change is a lead only. The indexer checks at most 100 modified supported files per changed repository, skipping JSONL. It stores hunk coordinates, omitting patch text and commit messages. New files, deletions, renames, older history and missing parents can leave no marker. The Git benchmark's blob counters exclude Git's own diff reads.
4. Python calls such as `requests.post("https://wms.example/release", timeout=float(os.getenv("WMS_TIMEOUT")))` create a `timeout_for` edge. A numeric `WMS_TIMEOUT=1` in the same folder's `application.properties` supplies a `timeout_value` edge. Matching keys end in timeout with a dot or underscore separator and optional ms or seconds suffix. Values may end in ms or s. Up to five declarations per call are returned. This is a naming convention. A properties file cannot establish the actual process environment, units or overrides.
5. For the first ten findings, up to three earlier traces can appear in `prior_failures`. The engine reads up to 100 earlier visible records with trace IDs for the same environment and service, including spans and logs. Within that window it looks for the same URL, HTTP method and failure class or HTTP error category. A missing verb matches only another missing verb. These are historical observations. They never determine the current diagnosis.

### Optional local prioritization

Install mlx-lm in a separate compatible environment and pass `--model-path /trusted/local/model` to `python -m contextvoyage.investigate`. The CLI sets offline mode and offers up to 30 existing observations or source candidates. It accepts at most three valid numeric selections and rechecks selected source digests before displaying excerpts. Invalid output produces no model priorities. The model cannot issue queries, execute remediation or override the deterministic diagnosis. There is no model dependency in the MCP gateway. A selected HTTP call with one matching caller triggers a backward code slice of up to three hops. The model may select up to three follow-up citations from twelve visible upstream locations. The two rounds prioritize evidence. They do not establish execution or change the diagnosis.

## Continuous ingestion

Publish one complete OTLP trace or log export as a new `.otlp.json` file by atomic rename. The same private directory can contain reduced `.incident.jsonl` batches. Avoid duplicate spans across files. Keep the directory outside source control. The polling worker checks for replacements, filters by environment and expires records. Restrict access to `@incidents` as described in [the runtime guide](INVESTIGATION.md#bring-runtime-evidence-into-a-local-index).

```sh
python3 -m contextvoyage.sync /srv/checkouts --db /srv/private/live.sqlite --wal \
  --incidents /srv/private/batches --environment production --interval 10 --max-age 3600
```

A collector or export job must write the files. There is no network ingestion listener. Direct `.otlp.json` ingestion accepts `resourceSpans` and `resourceLogs`. Convert metrics, Alertmanager and Kubernetes exports to `.incident.jsonl` first with [the incident converter](INVESTIGATION.md#bring-runtime-evidence-into-a-local-index).

## Reconcile a branch head

Use `contextvoyage-hub status` with the operator's private store. Compare the published SHA, each expected default branch, candidate revisions and independently supplied release or deployment SHA. A pending branch can be ahead or have an uncertain order. A delayed build, timestamp or retry cannot by itself resolve a conflict. The store keeps up to 64 recent ancestry records per repository, up to 64 deliveries and transitions per tracked branch, and up to 32 branches per repository. If the history is insufficient, check the authoritative ref.

Forward `X-GitHub-Delivery` or `X-Gitlab-Event-UUID` unchanged with authenticated requests. Retry detection combines the delivery identifier with the payload. Missing identifiers fall back to identical payloads. A new push repeating the exact same transition after a rollback can then look like a retry. Recheck the authoritative branch after rollback. Delivery identifiers never determine ancestry or branch order.

For example, on an operator machine with an approved remote named `origin` in the Orders checkout and `CONTEXTVOYAGE_STORE` already configured, check GitHub's current main ref. Pause concurrent publications and deliveries while reconciling. Verify the remote identity and authorize the exact commit before recording the result.

```sh
contextvoyage-hub status
git remote get-url origin
git ls-remote --exit-code origin refs/heads/main
```

Only after the lookup succeeds, set `VERIFIED_HEAD` to the full reviewed commit ID. For GitLab choose `--provider gitlab`. Do not reuse an older shell value after a failed lookup.

```sh
contextvoyage-hub reconcile --provider github --repository orders --branch main --revision "$VERIFIED_HEAD"
contextvoyage-hub sync --db /private/graph.sqlite
contextvoyage-hub status
```

Reconciliation changes the expectation only. A matching, verified signed bundle still needs to be applied. An intentional rollback can require `contextvoyage-hub ingest --replace --policy policy.json orders.bundle`. Verify the selected branch again after re-enabling deliveries. Repeat sync on each host, restart paged reads and recheck independent deployment and release plans. If the provider is unavailable, keep the warning and the existing evidence.

### Upgrade the publication store

Stop writers and back up the store and policies together. Use a consistent SQLite backup including committed WAL data or PostgreSQL's normal consistent backup process. Test restoration on an isolated copy. The first upgraded store connection creates `hub_branch_heads` in a transaction. A pending row from an older installation has no branch identity, so it remains uncertain until the operator reconciles the verified default branch. Existing bundles, deployment pins and signatures are retained. Use unique local names per upstream project.

Upgrade ingest, synchronizers and readers together before switching publishers. Old readers can reject new implementation facts. Synchronize before resuming traffic. For rollback, stop all writers, restore the matching previous store and software, rebuild disposable query databases and verify current refs and deployment pins against the recovered state. Replay missed signed inputs from trusted artifacts. Avoid writing to upgraded state with older binaries.

### Rehearse recovery on PostgreSQL

Use a disposable store on an isolated host, populated only by your test publishers. Keep credentials in PostgreSQL service definitions or a private password file. Set `LAB_DATABASE` and `RESTORED_DATABASE` to different database names on this host. The restore target must be new and empty. Back up keys, policies, audit logs and directory state separately.

```sh
umask 077
backup_dir=$(mktemp -d)
pg_dump --format=custom --file="$backup_dir/hub.dump" --dbname="${LAB_DATABASE:?}" &&
  createdb "${RESTORED_DATABASE:?}" &&
  pg_restore --exit-on-error --no-owner --dbname="$RESTORED_DATABASE" "$backup_dir/hub.dump"
```

After all commands succeed, configure `CONTEXTVOYAGE_STORE` for the restored database using the private test credentials. Run `contextvoyage-hub status`, then `contextvoyage-hub sync --db "$backup_dir/replica.sqlite"`. Compare every revision and environment pin with the pre-backup manifest. Check a known subscriber or API call, a pending branch and a denied read. Validate the independent latest refs before resuming publication. A database restore alone cannot recover an external identity policy.

The optional hub integration suite **clears all publication tables**. For that suite only, create a separate empty throwaway database, install `requirements/identity.txt` and `requirements/postgres.txt`, set `CONTEXTVOYAGE_TEST_POSTGRES` to its private PostgreSQL URL and run `python3 -m unittest -v tests.test_hub`. Unset the variable immediately after the run. Never use a shared or restored database for this command. See [deployment evidence and limits](READINESS.md#shared-deployment-rehearsal).

## Separate indexing workers and replicas

On each worker, group non-overlapping repository checkouts under a parent directory. Preserve globally unique top-level names. Use identical code, parser, compiler and embedding settings. For example, one worker can index the orders and payment repositories while another indexes warehouse and shipping.

```sh
python3 -m contextvoyage --db /private/part-a.sqlite index /srv/group-a --git
python3 -m contextvoyage --db /private/part-b.sqlite index /srv/group-b --git
python3 -m contextvoyage.publish_index --output /private/replica.sqlite /private/part-a.sqlite /private/part-b.sqlite
```

Transfer only trusted, complete SQLite snapshots using your existing secure distribution process. Use the online backup API for an active writer. A raw database copy can omit WAL transactions. The publisher reads a transaction per shard, checks compatibility, preserves the oldest refresh timestamp and runs SQLite integrity checks before atomic replacement. A damaged or incompatible shard is quarantined. The publisher carries forward its last good copy when compatible and when its checkouts are unclaimed. With `--strict`, any quarantined shard aborts publication. Overlapping checkout prefixes always abort publication. Generated host-local files and imported provider links are omitted and counted in the JSON report’s `omitted` field. Files that failed to parse stay listed in `parse_errors`.

The replica keeps searchable source chunks and available chunk embeddings only when all accepted shards and any carried-forward data have source search enabled. Review [source retention](CONTEXT.md#locate-code-and-request-small-slices) before distributing these snapshots. Use single-host sync for generated live telemetry. Static incident fixtures under ordinary repository grants are supported.

Use a private local directory and one publisher per destination. Keep the replica read-only. Existing readers can finish on the old file and new connections see the new snapshot. If a shard changes generation, settings or source policy between inspection and copying, the publisher aborts even when the checkout names match. Retry with a stable set of shards. Re-publish the last trusted shard set to roll back. A failed build leaves the previous replica in place. Independent workers do not share one transaction across hosts. No scheduler, network replication or automatic leader election is included.

To publish from many builds without collecting databases, use the [shared service graph](ENTERPRISE.md).

### Compact a read-only replica

Use this option when many readers share a **published Git replica** and search words take substantial space. Keep the worker indexes in their usual writable format. Try an independent destination first and keep the previous replica and trusted shards available.

```sh
python3 -m contextvoyage.publish_index --strict --compact-words \
  --output /private/candidate.sqlite /private/part-a.sqlite /private/part-b.sqlite
python3 -m contextvoyage --db /private/candidate.sqlite index_status
```

Check the JSON report for `word_storage` equal to `ordered-postings-v1`, `replica_bytes`, the expected checkout count, omissions and parse errors. Compare search order, excluded paths, known callers and source access through the same reader and grants you will deploy. [Measure storage, setup time and warm reads](READINESS.md#compare-refresh-and-storage) separately. Leave room in the private staging directory and SQLite temporary storage for the old and pending databases, the working tables, sorting and a full `VACUUM` copy. Publication does extra work on every rebuild.

Within one immutable snapshot, path and node numbers follow text order. The publisher verifies every decoded triple against the original in both directions before replacing the word table with a read-compatible view. Ordinary SQL readers retain the same columns. Upgraded readers can rank by number before decoding up to six results. They apply grants before ranking. Numeric searches and ordinary word reads share one visibility check. A new reader checks mounted routes and nested compiler targets on demand, as the query reaches them. More than 16 distinct grants use the full authorization predicate. Queries with more than 16 distinct search terms use the standard view. Setup and fallback costs can outweigh the saving on short-lived connections.

Reopen on grant changes. Never reuse numbers, change the dictionaries or write to the replica. To roll back, publish the trusted shards to the same destination without `--compact-words`, then reconnect and restart paged requests. Leave the flag off on subsequent rebuilds. No setting is inherited from the previous file. This option changes neither the writable index format nor the hub, and does not change the [Kotlin reader requirement](COMPILER.md#kotlin-jvm-calls).

## Remote MCP access

Run [the gateway](../GATEWAY.md) against a local replica on each machine. Keep access policies, issuer verification and snapshot versions aligned. Provision a restricted SSH command named `contextvoyage-relay` that runs the normal relay on each server under the intended OS identity. Install ContextVoyage in the virtual environment on each relay host. An administrator can install this wrapper with appropriate ownership and restrict the SSH account to it.

```sh
#!/bin/sh
exec /opt/contextvoyage/.venv/bin/python -m contextvoyage.gateway relay --socket /run/contextvoyage/mcp.sock
```

With federation, configure the relay's private token path and service UID separately on each host. Use preverified SSH host keys. In the MCP client use the absolute path to a Python interpreter with ContextVoyage installed with arguments `["-m","contextvoyage.remote","primary-alias","secondary-alias"]`. Only use trusted SSH config aliases. The launcher probes gateways in order and starts one stdio session. A denial or malformed response stops selection. A connection failure can advance to the next alias. If the active session drops, reconnect to select again. No submitted tool call is replayed. A ping confirms transport and access, not snapshot freshness. Check `index_status` before acting. Rehearse failover, identity revocation and clock skew on staging hosts before production.

## Change gate

Use this gate to evaluate a business requirement against declared partner policies. For pull request coverage, [choose checks with `contextvoyage-pr --gate`](ENTERPRISE.md#choose-pr-gate-checks). For a registered release, [run the governance gate](ENTERPRISE.md#enforce-the-release-policy) on the trusted query host. Each command evaluates its own inputs and has its own exit rules.

```sh
python3 -m contextvoyage.impact_gate --db "$lab/db" "Allow partial order cancellation" \
  --conditions paid --conditions before_dispatch
```

The example exits 1 because the warehouse blocks this change. The gate exits 2 for unresolved or missing coverage and 0 when all reached endpoints have declared support without review flags. Parse errors hold the gate when they are in a service the change reaches. Add `--path orders/api.py` for each changed file, or `--strict` to hold on any parse error. Treat any execution error as a hold. Run against a current, complete and trusted operator index. Never expose privileged evidence or untrusted output in public CI logs. A passing policy check cannot guarantee that the proposed change is safe.

## Refresh independent deployment groups

For a directory of Git checkouts, use one database per group. Repeat `--checkout` for every required member. The command below reads a local deployment export.

```sh
python3 -m contextvoyage.sync ./repos --db orders.sqlite --namespace staging --deployments deployments.json --checkout orders --checkout billing --wal --once
```

Only selected checkouts appear in this database. Each must have an unambiguous completed rollout and a locally available full commit. Without a selection, all checkouts still need pins. Avoid applying a selection to a database intended to cover all services.

On local storage, `--wal` allows concurrent readers. Sync waits up to 20 seconds for database locks. Failures preserve the previous snapshot and emit the last success, failure count and next retry delay. The delay doubles up to 64 times the interval, capped at the greater of 15 minutes and the configured interval. Success resets it and reports elapsed milliseconds. Alert on stale refreshes using [authenticated health](../GATEWAY.md#limit-tools-and-check-service-health).

Publish telemetry batches by atomic rename. Limit each input directory to 1,000 matching files and each export to 128 MiB. Rotate completed batches outside the watched directory. Age limits filter observations and do not remove files. Oversized or malformed batches abort the refresh.
