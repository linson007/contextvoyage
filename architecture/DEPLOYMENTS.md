# Run Enterprise locally or in the cloud

Choose where the organization runs independently of which repositories it covers. **Native Enterprise** can manage many teams on one trusted computer. Use **Docker Compose** for a signed publication hub on one laptop or VM. Use **Helm** for a Kubernetes cluster in your network or cloud. All three are self-hosted. Treat shared serving as a controlled pilot.

| Deployment | Where Git runs | Where state lives | Who connects |
| --- | --- | --- | --- |
| [Native](#native-enterprise) | Local worker or a trusted Git provider | Private SQLite directory and graph | Local operator and CLI |
| [Compose](#docker-compose-on-a-laptop) | Approved publishers outside the stack | PostgreSQL and persistent Docker volumes | Authenticated clients on loopback or through an HTTPS proxy |
| [Helm](#kubernetes-with-helm) | Approved publishers or CI | External PostgreSQL and one volume per query pod | Authenticated clients through your ingress |
| [Hybrid](#publish-from-local-git) | Inside your network | Local directory plus a separate signed hub | Selected facts travel over HTTPS |

**PostgreSQL stores shared publications**, including revision history, branch expectations and deployment records. Each query host builds a SQLite graph from that store. Directory assignments, the local job queue and optional release decisions also use SQLite. Keep one writable directory and one review authority. A second independent copy would diverge. Back up these files and the publication store separately.

The [PostgreSQL license](https://www.postgresql.org/about/licence/) permits commercial use. Check the [Docker Desktop license](https://docs.docker.com/subscription-billing/desktop-license/) for your organization. Some commercial installations require a subscription. A Linux server can use Docker Engine and the Compose plugin without installing Desktop.

## Native Enterprise

Use the [core CLI](../GUIDE.md#install-it-yourself) and Git on macOS or Linux. This path works without Docker, PostgreSQL or a cloud account. Run the first command from a trusted parent of your Git checkouts. Use the second for terminal setup.

```sh
contextvoyage init ~/shop
contextvoyage init --enterprise --deployment native ~/shop
```

In the browser choose **Enterprise** and **This computer without Docker**. Enable Git indexing only for the approved folder. [Assign repositories](ORGANIZATION.md#interactive-enterprise-setup) and check a known link. Local jobs read committed revisions. Use `contextvoyage web` to reopen the private dashboard. Keep it on loopback.

The other [setup choices](../GUIDE.md#choose-a-deployment) print commands. They leave the directory, Docker daemon and cluster untouched.

```sh
contextvoyage init --enterprise --deployment compose
contextvoyage init --enterprise --deployment helm
```

## Docker Compose on a laptop

Use a trusted source checkout matching the release, Git, Python 3.12 or 3.13 and Docker with [Compose 2.23.1 or later](https://docs.docker.com/reference/compose-file/configs/) for inline `configs.content` and `up --wait`. Run these commands from the checkout root with an unused project name and a new absolute configuration path outside Git. The [pilot helper](../scripts/compose_setup.py) uses disposable Commerce repositories. It never scans your working repositories.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install '.[identity]'
export CONTEXTVOYAGE_CONFIG="$HOME/.contextvoyage-commerce"
export COMPOSE_FILE=deploy/compose.yaml COMPOSE_PROJECT_NAME=contextvoyage-commerce
python3 -m scripts.compose_setup pilot "$CONTEXTVOYAGE_CONFIG"
docker compose build settings
docker compose up -d --wait
python3 -m scripts.compose_setup publish "$CONTEXTVOYAGE_CONFIG"
python3 -m scripts.compose_setup check "$CONTEXTVOYAGE_CONFIG"
```

Expect two dependencies from Orders to Shipping and Warehouse. The check verifies the HTTPS certificate, administrator inventory, an Orders-only reader and an anonymous denial. It waits up to a minute for publication sync. The gateway serves `https://127.0.0.1:8177/mcp` and `/organization`. The pilot certificate is self-signed for loopback and lasts 30 days. The helper trusts only its local certificate for these calls. Keep the issuer key and 15-minute token private. Generate another token with the first command below.

```sh
python3 -m scripts.compose_setup token "$CONTEXTVOYAGE_CONFIG"
docker compose ps
docker compose down
```

`down` keeps the named volumes. Restart with the same configuration, project name and `docker compose up -d --wait`. Use `down --volumes` only to destroy a disposable installation. Remove its private configuration separately. Choose different `CONTEXTVOYAGE_QUERY_PORT` and `CONTEXTVOYAGE_INGEST_PORT` values before setup if the defaults are busy. Keep those values for later commands.

## Docker Compose on a server

Use a different project and fresh settings for real data. The [Compose file](../deploy/compose.yaml) runs PostgreSQL 16 on an internal network with no published database port. A one-shot offline installer reads only the `server` subdirectory. The ingest and sync services receive the application database URL through a private file. The gateway receives the issuer policy and state volume. All three application services run as UID 10001. The default image tag is `contextvoyage:local`. Set `CONTEXTVOYAGE_IMAGE` to a unique tag for each release. Build it locally or pull the approved image before startup.

1. Prepare a [publisher policy](ENTERPRISE.md#publish-from-each-repository) and an [issuer policy](IDENTITY.md#example-policy) with public verification keys and explicit grants. Use a real HTTPS audience such as `https://context.example/mcp`. Identify the administrator by the [gateway caller ID](IDENTITY.md#link-callers-to-teams). Protect all inputs with owner-only permissions.
2. In the same source checkout and virtual environment, set `PRIVATE` to the private input directory and `ADMIN_ID` to that verified 64-character ID. If using webhooks, pass `--github-secret FILE` or `--gitlab-secret FILE` and reference `/settings/github-secret` or `/settings/gitlab-secret` in the policy.
3. For a new organization run the following commands. For a migration, stop after the build and [restore before starting the gateway](#restore-into-compose).

```sh
export COMPOSE_FILE=deploy/compose.yaml COMPOSE_PROJECT_NAME=contextvoyage-server
export CONTEXTVOYAGE_CONFIG="$HOME/.contextvoyage-server"
python3 -m scripts.compose_setup configure "$CONTEXTVOYAGE_CONFIG" \
  --name Commerce --administrator "$ADMIN_ID" \
  --policy "$PRIVATE/policy.json" --issuer-policy "$PRIVATE/issuer.json"
docker compose build settings
docker compose up -d --wait
```

Terminate TLS at a trusted host proxy. The real configuration binds plaintext HTTP on loopback only. Forward signed publication routes to `127.0.0.1:8178` and the [gateway routes](../GATEWAY.md#streamable-http) to `127.0.0.1:8177`. Preserve the public Host and Origin, restrict ingress, set request limits and exclude health checks, credentials and request bodies from public logs. Keep the proxy closed until you have tested full, limited and revoked identities. Use `/organization` to register teams and repositories. [Send signed bundles](ENTERPRISE.md#publish-from-each-repository) from approved publishers.

Keep the original configuration with protected backups. Editing bootstrap values does not rename an existing organization or rotate database credentials. To refresh issuer keys or grants, replace private policy files in `server` atomically and rerun `docker compose up -d --wait`. Test a revocation. Coordinate database credential changes with PostgreSQL and the mounted credentials. Startup rejects unrelated passwords on a reused credentials volume.

## Kubernetes with Helm

Use the same [application image](../deploy/Dockerfile) and [chart](../deploy/helm/contextvoyage) for cloud or on-premises Kubernetes. Provision a private PostgreSQL database with a dedicated owner that can create the hub tables, encrypted storage, backups and a tested restore. Use [PostgreSQL certificate and host verification](https://www.postgresql.org/docs/current/libpq-ssl.html) with `sslmode=verify-full` and a trusted CA. Provide local or block volumes supporting SQLite locks and hard links. Do not share a graph file between pods.

Follow [shared service installation](ENTERPRISE.md#run-the-shared-service) to build and publish the image and supply the three Secrets. Put a verified `administrator` in the issuer Secret for a new directory. Restrict access to pods, logs, Secrets, volumes and exec sessions. Adapt these [values](../deploy/helm/contextvoyage/values.yaml) in `staging.yaml`. The chart defaults to denying incoming traffic in clusters enforcing NetworkPolicy. Allow only your approved ingress peers and configure TLS.

For a private database CA, add its PEM certificates as `root.crt` in the same Secret as the PostgreSQL URL and set `store.caKey: root.crt`. Only containers connecting to the store mount this certificate. The chart sets [libpq defaults](https://www.postgresql.org/docs/current/libpq-envars.html) for host verification and the certificate path. Keep `sslmode=verify-full` in the URL and omit `sslrootcert` there so the mounted file is used. Rotate the Secret and restart ingest and query pods after changing it.

```yaml
image:
  repository: registry.example/contextvoyage
  tag: "your-release"
query:
  origin: https://context.example
  issuer: https://id.example
  replicas: 1
  organization:
    enabled: true
    name: Commerce
  maxSyncAgeSeconds: 300
```

Review the rendered resources and the current Kubernetes context first. For an existing organization use [maintenance mode](#restore-into-kubernetes) in place of a fresh installation.

```sh
helm lint deploy/helm/contextvoyage -f staging.yaml
helm template contextvoyage deploy/helm/contextvoyage -f staging.yaml
helm install contextvoyage deploy/helm/contextvoyage -f staging.yaml --wait
```

The directory and optional review portal each require one query replica. For independent read replicas leave both off and [check snapshot affinity](ENTERPRISE.md#run-the-shared-service). The chart deploys no Git checkout worker. Keep Git permissions with the publishers.

## Publish from local Git

Keep the Git repositories, worker cache and signing keys on the trusted operator host. Publication is a separate, explicit command. It never runs as a side effect of setup, refresh, an MCP query or a dashboard action. Shared metadata can still reveal names, paths and relationships. Review the [publication and source retention policy](ENTERPRISE.md#share-searchable-source) before approving any repository.

Install the `hub` extra on the publisher. Register and index each selected local repository from the same trusted checkout parent. Use [one Ed25519 key per repository](ENTERPRISE.md#publish-from-each-repository) and authorize each public key for its exact repository at the receiving hub. A private publisher file for Orders can look like this.

```json
{
  "providers": {},
  "publish": {
    "url": "https://ingest.example/v1/bundles",
    "keys": {
      "orders": {
        "id": "orders-ci",
        "file": "/private/publishers/orders.pem",
        "provider": "local",
        "project": "orders"
      }
    }
  }
}
```

```sh
export ORG="$HOME/.contextvoyage/dashboard/organization.sqlite"
chmod 600 "$PRIVATE/publish.json"
contextvoyage enterprise publish --organization "$ORG" --checkout-root "$HOME/shop" \
  --integrations "$PRIVATE/publish.json" --repo orders
```

Repeat `--repo` for each approved registration. The operator file and local project IDs must agree. Each selected HEAD must match a successful local index. Uncommitted edits and full source are excluded. Each repository is published independently. If a later upload fails, check hub status and retry the outstanding publications. For automatic publication from GitHub, GitLab or CI use the [existing publisher workflow](ORGANIZATION.md#connect-a-shared-graph). Directory edits and review decisions do not synchronize continuously between installations.

## Move an Enterprise installation

Use a planned cutover with one authoritative writer. Rehearse with private test infrastructure first. A transfer covers one organization and one applied graph. For the Compose and Helm examples below, export the default graph. Rebuild separate environment graphs from their deployment records.

1. Pause changes to Git HEADs, publications, organization settings and release decisions. Drain the worker and check [inventory and coverage](ORGANIZATION.md#inspect-coverage-and-queue-selected-jobs). Resolve missing, unregistered, pending, rejected or stale publications. Stop indexing and sync after the graph catches up. Keep protected backups of the original directory, reviews, audit logs and hub.
2. Export in a private operator directory. For a [registered release](ENTERPRISE.md#register-a-release), add `--review-state "$REVIEWS"` to include **all** plans, directory bindings, decisions and evidence. For an existing signed hub add `--graph "$GRAPH"`. Without this flag the command expects the native worker graph beside the directory.
3. Record the printed SHA-256 separately through a trusted channel. Set `DIGEST` to that value on the receiving host. Use a private encrypted transport and keep the JSON file mode at `0600`. The digest detects changes. It cannot authenticate the sender by itself.

```sh
umask 077
export TRANSFER="$PRIVATE/enterprise.json"
contextvoyage enterprise export --organization "$ORG" --output "$TRANSFER"
```

The export preserves the installation ID, settings, team members, assignments, repository access, retired source identities, directory event history and exact revisions. Signed graphs also pin bundle digests. It excludes Git checkouts, index contents, worker jobs and caches, signing keys, issuer policies, service configuration, request logs and PostgreSQL data. Free-text review evidence can contain sensitive information. The transfer limit is 128 MiB. Existing files and installations are never overwritten.

To export from a shared host, block writes and use a fresh filename in the gateway container. Add `--review-state /state/private/reviews.sqlite` if reviews are enabled. These commands print the digest and stream the private file without a terminal. For Helm, replace `docker compose exec -T gateway` with `kubectl exec contextvoyage-query-0 -c gateway --`. Protect the local copy and remove the temporary container file after verification.

```sh
umask 077
export TRANSFER="$PRIVATE/shared.json"
docker compose exec -T gateway python -m contextvoyage enterprise export \
  --organization /state/private/organization.sqlite --graph /state/private/graph.sqlite \
  --output /tmp/shared.json
(set -C && docker compose exec -T gateway cat /tmp/shared.json > "$TRANSFER")
```

### Restore on a local machine

For a native source, choose a new private directory under an existing parent. Every repository must be an enabled managed Git registration for a local rebuild. A paused repository stays paused and cannot be fetched during this restore. Restore the matching committed checkouts independently. Run the worker once to rebuild enabled registrations. Use the original provider configuration in place of `--checkout-root` for provider-managed sources.

```sh
export DEST="$HOME/commerce-restored"
contextvoyage enterprise restore "$TRANSFER" --sha256 "$DIGEST" --target local --output "$DEST"
contextvoyage org --state "$DEST/organization.sqlite" --checkout-root "$HOME/shop" worker
contextvoyage enterprise verify "$TRANSFER" --sha256 "$DIGEST" --target local --directory "$DEST"
```

The first command reports `verified: false` until a graph is rebuilt and checked. For signed publications on a single machine, restore the trusted store first. Use `--target hub --sync` with a private `CONTEXTVOYAGE_STORE` SQLite path or PostgreSQL connection. Signed history requires the original bundle identities even when returning to a laptop.

### Restore into Compose

Start with a **new** Compose project, new volumes and the server configuration described above. Bring up only the database and ingest service. For a native source, [publish the approved revisions](#publish-from-local-git) through the trusted ingest proxy. For a signed source, recover the original publications from a store backup or replay the exact signed bundles. Confirm the receiving store has the intended inventory before the restore. Keep normal traffic closed.

```sh
docker compose up -d --wait postgres ingest
```

After publication, stream the private transfer to a one-off sync container. It rebuilds the graph from the configured store and checks it before installing the new directory. Enable `CONTEXTVOYAGE_REVIEWS=true` only if the restored state includes a registered release.

```sh
docker compose run --no-deps --rm -T sync -m contextvoyage enterprise restore - \
  --sha256 "$DIGEST" --target hub --output /state/private --sync < "$TRANSFER"
export CONTEXTVOYAGE_EXISTING_ONLY=true
docker compose up -d --wait
docker compose exec -T gateway python -m contextvoyage enterprise verify - \
  --sha256 "$DIGEST" --target hub --directory /state/private < "$TRANSFER"
```

Keep `CONTEXTVOYAGE_EXISTING_ONLY=true` for future starts to prevent an empty replacement directory. Use `docker compose exec -T gateway python -m contextvoyage org --state /state/private/organization.sqlite show` to inspect the directory. Retain the original configuration and persistent volumes.

### Restore into Kubernetes

Provision the signed publications and three Secrets. Use a fresh release with the same single-replica values as above. Keep other clients and writers out during the maintenance window. The maintenance container has the store credential and volume, so restrict exec access to the operator.

```sh
helm install contextvoyage deploy/helm/contextvoyage -f staging.yaml --set query.maintenance=true --wait
kubectl exec -i contextvoyage-query-0 -c maintenance -- \
  python -m contextvoyage enterprise restore - --sha256 "$DIGEST" \
  --target hub --output /state/private --sync < "$TRANSFER"
helm upgrade contextvoyage deploy/helm/contextvoyage -f staging.yaml \
  --set query.maintenance=false --set query.organization.existingOnly=true --wait
kubectl exec -i contextvoyage-query-0 -c gateway -- \
  python -m contextvoyage enterprise verify - --sha256 "$DIGEST" \
  --target hub --directory /state/private < "$TRANSFER"
```

Persist `query.organization.existingOnly: true` in the values file for later upgrades. Set `query.reviews: true` only with a registered `/state/private/reviews.sqlite`. The chart refuses multiple query replicas with a directory, review state or maintenance mode.

### Optional evidence downloads

Keep downloads disabled when current access must be confirmed on every read. For a pilot, first confirm that offline access to repository names, revisions, paths, owners and citations is approved. Use the [evidence exchange checklist](ENTERPRISE.md#evidence-exchange-v1) and a registered release in `/state/private/reviews.sqlite`. Upgrade the image and CLI together. No volume migration is required.

| Deployment | Enable after approval | Roll back |
| --- | --- | --- |
| Compose | Set `CONTEXTVOYAGE_REVIEWS=true` and `CONTEXTVOYAGE_REVIEW_EVIDENCE=true`. Recreate the gateway with `docker compose up -d --wait gateway`. | Set `CONTEXTVOYAGE_REVIEW_EVIDENCE=false` and recreate the gateway. |
| Helm | Set `query.replicas: 1`, `query.reviews: true` and `query.reviewEvidence: true` in the existing configuration. Render the updated chart, check the gateway arguments and apply the upgrade. | Set `query.reviewEvidence: false`, then apply the upgrade again. |

Confirm the live portal still opens. With an authorized read-only test identity, compare the downloaded citations to the granted release and reconcile the audit entry. With a narrower grant, check that the old generation no longer works and that the new download includes only the permitted repositories. After rollback, verify that the download action is unavailable. The setting cannot recall copies already saved. Expiry limits use by the CLI and leaves the underlying files readable. Follow the approved retention and deletion policy.

### Optional live topic comparisons

The [live CLI comparison](ENTERPRISE.md#compare-live-topics-with-private-changes) is disabled by default. It needs a registered review plan, the same release on the publisher's sync worker, the HTTPS gateway and the CLI, and explicit approval to send the granted topic metadata. The offline evidence switch is independent. No database migration is required.

| Deployment | Enable after approval | Roll back |
| --- | --- | --- |
| Compose | Set `CONTEXTVOYAGE_REVIEWS=true` and `CONTEXTVOYAGE_REVIEW_TOPICS=true`. Recreate the gateway with `docker compose up -d --wait gateway`. | Set `CONTEXTVOYAGE_REVIEW_TOPICS=false` and recreate the gateway. |
| Helm | Set `query.replicas: 1`, `query.reviews: true` and `query.reviewTopics: true`. Check the rendered arguments before applying. | Set `query.reviewTopics: false` and reapply. |
| Standalone | Add `--review-topics` alongside `--review-state`. | Remove `--review-topics` and restart the gateway. |

Grant both `contextvoyage:read` and `contextvoyage:topics`, whole-repository visibility including the registered change, and both `impact_summary` and `explore_dependencies`. Confirm the live result against a known subscriber, check a narrower grant and verify two successful `topic_snapshot` audit records. Test a missing scope and rollback with a fresh CLI request. Each must withhold all remote evidence. Leave this off when the recipient cannot retain the metadata.

### Verify and roll back

Require `verified: true` and compare team, repository, plan and decision counts. A verified transfer can still have a release decision of `hold`. Check the [release gate](ENTERPRISE.md#enforce-the-release-policy) independently. Recheck grants, indexing coverage, one expected dependency and its citation with both a full and a restricted reader. Confirm an excluded repository stays hidden. Verify administrator and reviewer IDs against the real issuer. An operator can add an administrator with `org --state PATH settings NAME --administrator ID` after verification. Repeat the flag for every administrator to retain.

A hub restore preserves provider IDs and leaves their Git jobs on the publisher. Future indexing requires publication. Native restore queues new jobs. If verification fails, keep the destination closed, correct the publication set or configuration and retry in a fresh destination. Resume the original installation only after stopping destination writers. If writes already occurred, reconcile those changes before switching back. A Helm rollback alone cannot restore a database or volume.

## Check readiness and recovery

| Signal | What to check |
| --- | --- |
| Ingest `GET /healthz` | The HTTP process responds. |
| Ingest `GET /readyz` | The policy loads and the initialized store answers. A read-only PostgreSQL session or an unavailable store returns 503. |
| `contextvoyage enterprise ready --graph /state/private/graph.sqlite --port 8177 --max-age 300` | A local gateway listener and a recent, synchronized hub graph. Repeat `--graph` for each environment. |
| Authenticated gateway `/health` | Check a real identity, repository grants and the visible index before admitting clients. |

The default sync interval is 15 seconds. `CONTEXTVOYAGE_MAX_SYNC_AGE` and `query.maxSyncAgeSeconds` default to 0, allowing the last synchronized graph to stay available during a store outage. Set a positive age in seconds to flag older replicas. Kubernetes removes unready pods from normal service traffic. Compose marks a container unhealthy and a proxy must enforce that status. A fresh sync can still contain pending or missing repositories. Check [publication health](OPERATIONS.md#check-organization-indexing) separately.

Source retention is off by default. Keep `CONTEXTVOYAGE_SOURCE=false` and `query.source=false` unless you have reviewed publisher and reader permissions. Back up the volume containing `/state/private` with writers stopped or use consistent SQLite backups. Include the publication database, configuration, policy files and audits in your recovery plan. [Rehearse upgrades and recovery](READINESS.md#shared-deployment-rehearsal) before increasing traffic.
