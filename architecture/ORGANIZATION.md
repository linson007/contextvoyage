# Onboard teams and map repository dependencies

[Try the disposable Commerce pilot](#try-the-commerce-pilot) before registering real repositories. Choose [local Git indexing](#start-with-existing-git-checkouts) when the operator controls the checkouts or [CI publication](ENTERPRISE.md#publish-from-each-repository) when teams publish their own snapshots. Review [source retention and access](#search-code-in-locally-managed-repositories) before enabling code search.

Use [Teams](SMALL_TEAM.md) for one local team working across many checkouts. Use Enterprise to create an organization, onboard several teams, assign repositories and maintain a shared view of dependencies. Each installation has one directory. Shared repositories enter the graph once, even when several teams maintain them.

[Explore the read-only Commerce directory](https://linson007.github.io/contextvoyage/enterprise-dashboard.html?view=directory) or [trace the cancellation event](https://linson007.github.io/contextvoyage/enterprise-dashboard.html?view=map). The public demos have no live providers, credentials or editing controls.

**Verify one team first.** Assign a known repository, [inspect indexing coverage](#inspect-coverage-and-queue-selected-jobs) and check a dependency under that team. Then verify an allowed and an excluded repository with a restricted reader. A team filter alone does not enforce access. [Review directory permissions](#control-access-and-delegated-administration) before importing more teams.

## Interactive Enterprise setup

On a trusted operator machine, [install or upgrade the CLI](../GUIDE.md#install-it-yourself) to v1.1.15 or later. Run `contextvoyage init` to open the private setup page in your browser. If you have local Git checkouts, supply their trusted parent folder.

```sh
contextvoyage init ~/shop
```

![Browser setup with Teams and Enterprise choices and optional local Git indexing](browser-setup.png)

Under **Run Enterprise on**, leave **This computer without Docker** selected for the steps below. The [Compose and Kubernetes options](DEPLOYMENTS.md) offer a command to print the setup steps for each host. Selecting one leaves this machine's organization and Git settings unchanged.

1. Check the starting folder and organization path. For local checkouts, select **Enable Git discovery and indexing in the starting folder**. This option is off by default and requires a parent folder outside the checkouts. Leave it off to register repositories for signed CI publication.
2. Choose **Set up Enterprise**, name the organization and click **Create organization**. On a later visit, choose **Manage Enterprise**. The directory is `~/.contextvoyage/dashboard/organization.sqlite` or `organization.sqlite` under your custom `--home`.
3. In **Teams**, create each team with a stable ID such as `shop/orders` and a display name such as Orders. Use **Edit team** to update its details or **Delete team** on its row to delete an unassigned team.
4. Choose **View repositories** for a team. Its ID is preselected as the primary team for new entries. Use **Discover repositories**, check the projects and choose **Import selected repositories** for local Git. For signed CI, register each repository by name. Configure publication separately.
5. Use **Edit repository** to change the primary team or add contributors. Use **Remove from team** to drop that assignment. The local operator can select **Delete registration** on a repository row to remove it for everyone. Review the [deletion effects](#remove-ownership-or-delete-a-registration) first.
6. Check **Indexing** for progress. With local discovery enabled, the worker checks for jobs every five seconds and reads committed revisions. Keep the link private. Press **Ctrl+C** in the terminal to stop the dashboard and worker. [Reopen the dashboard or resume indexing](#reopen-the-enterprise-dashboard) later.
7. Once the revisions are indexed, open [**Repository health**](../GUIDE.md#repository-health-and-git-activity). Expand **By service** to see counts of code files, missing owners, test files and parse errors across the organization index. Filter the review queue by service to inspect individual files.

Open **Manage → Workspaces** to see the current organization’s registered and published repositories, their teams and their index status. **Manage repositories** opens the repository inventory. The **Workspace** picker switches between the organization graph and any saved local workspaces.

Use **Files**, **Dependency map**, **API & events** and [Batch & exports](BATCHES.md) to explore facts from managed Git indexing. [Enable private code search](#search-code-in-locally-managed-repositories) to search text and declarations in the local worker graph. For **Compare branches**, select a local Teams workspace that includes the checkout. A synchronized graph needs approved source publication and [source enabled on the query host](ENTERPRISE.md#share-searchable-source).

Use **Team** in the dashboard catalogs to focus on one team’s files, services, package declarations and other evidence. Repository assignments and the most specific path override determine team scope. CODEOWNERS and registry owners remain visible as reviewer labels. Shared graphs without an organization directory use indexed owner labels. The filter is a dashboard selection. Release checks, cross-team citations and gateway access retain their existing scope.

Browser setup grants no gateway access and leaves assistant settings alone. For other providers, [configure Git integrations](#configure-git-providers). For a signed deployment, [connect a synchronized graph](#connect-a-shared-graph).

### Reopen the Enterprise dashboard

After creating an organization with `init`, reopen it from any folder with:

```sh
contextvoyage web
```

The dashboard looks for a configured `organization.sqlite` under its home directory. Pass the same `--home` if you used one during setup. When browser setup saves a locally approved checkout parent, plain `web` starts a worker for that parent. For a separately named directory database or a dashboard whose worker is supervised separately, pass `--organization /path/to/org.sqlite`. For a synchronized deployment, use `web --organization org.sqlite --graph graph.sqlite`. To go directly to a Teams workspace, pass its path or use `contextvoyage web --workspace NAME`.

### Inspect coverage and queue selected jobs

In **Teams & repositories → Overview**, **Registered** lists directory registrations. **With snapshots** lists registrations with an applied revision, which may be older than the latest publication. A repository can still appear in the graph after its registration is removed. Use **Unregistered** to investigate. **Organization → Repositories in graph** opens the graph inventory. Missing registrations and worker jobs have separate directory filters.

Open an index health count to inspect the affected repositories. For example, open **Degraded analysis** to see parser errors. A matching commit can have incomplete coverage. Use **Trace links** to inspect a dependency and the browser’s Back button to return to the filtered list. In **Connections**, **Map all peers** keeps the first team or service, direction and relationship type. It expands the comparison to all peers. Kafka is grouped with other events on the map.

In **Indexing**, enter a repository name or choose a filter, then press **Filter**. **Queue matching** includes every eligible match across all pages. Check the count and repository names before confirming. Already queued, running and paused jobs, CI publishers and jobs outside your permissions are excluded. To queue just one repository, use its **Index now** or **Retry now** button. Automatic refresh pauses while you edit filters or inspect a queue preview. If a refresh fails, the list shows the last successful results and retries the read. The dashboard never resubmits a queue action on a timer.

### Resume queued indexing

**Index now** queues a managed repository for the organization’s Git worker. Check **Teams & repositories → Indexing** for worker and job status. If you set up local Git indexing with an older version, stop the dashboard and rerun setup once with the same dashboard home and the original trusted parent of your Git checkouts.

```sh
contextvoyage init ~/shop
```

Select **Enable Git discovery and indexing in the starting folder** and choose **Manage Enterprise**. The worker will pick up jobs already in the queue. On later launches, `contextvoyage web` starts the same local worker. The checkout parent is saved in the private worker cache. Keep the approved folder stable and run one coordinator per installation. To start a provider-backed worker, use its [original integrations file](#index-and-refresh-repositories). Signed CI repositories publish through their own pipelines.

### Manage an organization in the terminal

Use `contextvoyage init --terminal` for the deployment menu or `contextvoyage init --enterprise` for the organization menu. Interactive setup falls back to the terminal over SSH or when the browser cannot launch. Use the arrow keys and Enter, or type a number in a basic terminal. **Q** goes back. To request a browser session explicitly, use `contextvoyage init --web`.

For example, with Git checkouts under `~/shop`, start in a private operator directory outside the checkouts. Use the same paths each time.

```sh
umask 077
contextvoyage init --enterprise \
  --organization org.sqlite \
  --checkout-root ~/shop
```

1. Name the organization. Choose **Add team**, enter a stable ID such as `shop/orders` and a display name such as Orders.
2. Choose **Add repositories → Select local Git checkouts**. Select checkouts with Space, then press Enter. Only the selected projects are registered and queued. If you omitted the parent folder, the menu asks for it. Use the original trusted parent on every run.
3. Go back and add a second team. **Link a registered repository** adds the team as a contributor if the repository already has a primary team. Otherwise it becomes primary.
4. Select a team to edit its display name or select a repository to change the primary team, edit contributors, pause or resume managed indexing, or remove that team’s ownership. **All repositories** also lists unassigned entries.
5. Choose **Finish setup**. Each completed action is already saved and audited. Rerun the same command to make changes. Check the directory and process queued work before expecting links in the dashboard.

```sh
contextvoyage org --state org.sqlite show
contextvoyage org --state org.sqlite \
  --checkout-root ~/shop worker
contextvoyage web --organization org.sqlite
```

The worker reads committed Git revisions. For [provider discovery](#configure-git-providers), replace `--checkout-root ~/shop` with `--integrations providers.json` in setup and on the worker. **Register a CI repository by name** records an expected publication. Configure CI independently. Terminal setup starts no server, changes no assistant settings and grants no gateway access.

### Remove ownership or delete a registration

The [Commerce demo](https://linson007.github.io/contextvoyage/enterprise-dashboard.html?view=directory) is read-only. The screenshots below show the same sample in the private operator dashboard under **Teams & repositories**.

**Delete a team.** In **Teams**, select **Delete team** and confirm the team ID shown. Administrators must first clear every reference, including [path assignments](#create-an-organization-from-the-cli) and [access lists](#control-access-and-delegated-administration). Keep at least one team while repositories remain registered.

![Fulfillment team row with Delete team beside Edit team](delete-team.png)

**Remove one assignment.** Choose **View repositories** for the team, then **Remove from team** on the repository row. This clears one primary or contributor assignment and retains the job, other teams, path rules and access list.

![Shipping repository with separate Remove from team and Delete registration buttons](delete-registration.png)

**Delete a registration for all teams.** In **Repositories**, the local operator can select **Delete registration** on the row or in **Edit repository**. This removes the directory record, its assignments, access list and job for all teams. The equivalent terminal action is **Delete registration for all teams**. Wait for any running job to finish and type the exact repository name to confirm. Git checkouts, cached data, existing graph facts, audit history, gateway grants and signed publications remain. A retained publication can appear as unregistered. Review [withdrawal](ENTERPRISE.md#withdraw-a-repository), grants and release plans separately. To register the same repository again, use its original name and source, then restore assignments and access explicitly.

### Unattended setup

Without a terminal or with `--yes`, plain initialization uses Teams. Create a **new** organization without prompts using the command below. An existing path is refused. Follow with [team and repository commands](#create-an-organization-from-the-cli) or [import a reviewed inventory](#import-teams-and-projects).

```sh
contextvoyage init --enterprise --yes \
  --name Commerce \
  --organization commerce.sqlite
```

## Choose where to index

| Workflow | What gets indexed | Where to start |
| --- | --- | --- |
| Teams | Selected local checkouts, including supported working files | [One team and many repositories](#one-team-and-many-repositories) |
| Enterprise on one trusted machine | Committed default branches from reviewed Git sources | [Try the Commerce pilot](#try-the-commerce-pilot) |
| Enterprise with an existing hub | Signed facts from CI or an approved publishing worker | [Connect a shared graph](#connect-a-shared-graph) |

Install the [core CLI](../GUIDE.md#install-it-yourself) at v1.1.9 or later and Git on Linux or macOS. Install the [language extras](../GUIDE.md#install-it-yourself) on builders for the languages you use. The optional hub extra covers publication, identity, HTTP and PostgreSQL. Run the private dashboard only on a trusted operator machine. Keep the private link, databases and working directories out of source control.

## One team and many repositories

Place the checkouts under a common parent. Select them together to resolve cross-repository references in one graph. For example, with `orders`, `shipping` and `warehouse` under `~/shop`, run the following.

```sh
contextvoyage init ~/shop --yes --client none --only orders --only shipping --only warehouse
contextvoyage dependency_map --workspace shop --focus orders --direction dependents
contextvoyage web --workspace shop
```

Open **Team workspace → My team** to see selected repositories. Checkouts with no indexed files show zero services. Loose files beside the checkouts remain available for service analysis. For a plain folder without Git checkouts, the map uses top-level directories as repository names. Open **Dependency map** to trace an individual checkout. Existing file owner labels remain available. No organization setup, account or server is required.

For a new workspace in **Manage → Workspaces**, enter the trusted parent, select **Choose repositories**, check the folders and confirm the scope. For an existing workspace, choose **Team workspace → Add repositories** or **Remove from workspace** and review the changes before reindexing. Editing saves a fixed list, retains other selected folders and removes aliases pointing at omitted checkouts. [Review the scope or delete a private workspace](SMALL_TEAM.md#change-a-saved-workspace). Local changes leave Enterprise registrations and publications alone. Use `init` with an explicit selection to change other folders. A saved selection survives ordinary refreshes. Use `contextvoyage refresh --workspace shop --repo orders` after an edit or a full `contextvoyage refresh --workspace shop` after changing layout. [Share a portable checkout list](SMALL_TEAM.md#share-a-portable-workspace) so teammates can repeat the setup locally.

## Start with existing Git checkouts

For a local Enterprise pilot with repositories already under `~/shop`, run this from a new private operator directory.

```sh
umask 077
contextvoyage web --organization org.sqlite --checkout-root ~/shop --worker-seconds 15
```

Create the organization and add teams. Open **Repositories → Git integrations**, select the `local` provider and choose **Discover repositories**. Switching providers clears previous discovery results and selections. Discover again before importing. Use the checkbox beside each checkout you want, choose its primary team and select **Import selected repositories**. Check **Indexing** before tracing links. Git reads committed HEAD from each selected checkout. The worker creates a private clone. Local edits and the original Teams selection stay separate. Only immediate Git checkouts with supported repository names are listed. Symlinked folders are skipped.

The explicit `--checkout-root` limits this provider to the chosen parent. Use the same trusted, stable directory on each run. Do not substitute a different folder with matching names. To run the coordinator separately, omit `--worker-seconds` and use `contextvoyage org --state org.sqlite --checkout-root ~/shop worker --watch 15`. Newly discovered checkouts require review before registration.

## Try the Commerce pilot

From this project's source checkout with Python 3 and Git, use a fresh temporary directory. The [fixture generator](../scripts/organization_demo.py) writes a local catalog and three synthetic Git repositories. It contacts no external service. Use `python3 -m contextvoyage` here to exercise the current checkout.

```sh
umask 077
lab=$(mktemp -d)
python3 -m scripts.organization_demo "$lab"
python3 -m contextvoyage web --organization "$lab/commerce.sqlite" \
  --home "$lab/dashboard" --integrations "$lab/catalog.json" \
  --worker-seconds 5 --allow-local --port 0
```

1. Choose **Start setup**. Name the organization Commerce. Leave team access enforcement off for this local exercise.
2. Under **Teams**, choose **Discover teams**. Review the three IDs, then **Select all available** and **Import selected teams**. You can also create each team by hand.
3. Open **Repositories → Discover repositories**. Select Orders and choose `shop/orders` as its primary team. Import, then repeat for Shipping and Warehouse. Alternatively, import all three and use **Assign selected** for each team. Registration queues each enabled Git project once.
4. Open **Indexing** and check for three indexed revisions. The list refreshes while jobs are active. Choose **Refresh** for a manual update. The dashboard worker polls while this process runs.
5. Open **Overview → Team map**. Shipping and Warehouse consume `order.cancelled` from Orders. Select Orders, choose **Used by**, and follow the citations to the publisher and subscribers. Verify the path, line, relation and digest. A source-free graph can provide evidence locations even when a complete file preview is unavailable.

![Commerce dependency map showing Shipping and Warehouse consuming the Orders cancellation event, with file citations](dependency-map.png)

Stop with Ctrl+C. In the same shell, use `python3 -m contextvoyage org --state "$lab/commerce.sqlite" show` to inspect the saved installation. Relaunch with the same paths to resume. The local worker uses a dedicated, unsigned graph. Keep it separate from signed production publications. Only use `--allow-local` for approved disposable file URLs.

## Create an organization from the CLI

For a real installation, pick a new private path on local or block storage. The directory stores settings, immutable source identities, teams, memberships, repository assignments, indexing jobs and administrative events. Create teams before repositories. The examples below use existing CI publishers and the installed CLI.

```sh
umask 077
mkdir -m 700 commerce-state
cd commerce-state
contextvoyage org --state org.sqlite init Commerce
contextvoyage org --state org.sqlite team shop/orders "Order management"
contextvoyage org --state org.sqlite team shop/shipping Shipping
contextvoyage org --state org.sqlite team shop/platform Platform
contextvoyage org --state org.sqlite repo orders --primary shop/orders
contextvoyage org --state org.sqlite repo shipping --primary shop/shipping
contextvoyage org --state org.sqlite show
```

Keep repository names identical to published names. Use an ASCII letter, digit or underscore first, then letters, digits, underscores, dots or hyphens, up to 100 characters. Team IDs allow slash-separated components, up to 128 characters in all. Use IDs such as `shop/orders` to match `@shop/orders` in CODEOWNERS.

Register a shared repository once. The primary team is accountable for the repository. Contributors participate in reviews. Use explicit relative paths for monorepos. Longest matching file or directory wins, without globs or trailing slashes.

```sh
printf '%s\n' '{"packages/labels":"shop/shipping"}' > owners.json
contextvoyage org --state org.sqlite repo shared --primary shop/platform \
  --contributor shop/orders --paths owners.json
contextvoyage org --state org.sqlite assign shop/orders orders
contextvoyage org --state org.sqlite audit --limit 10
```

The **team map** follows the most specific path assignment, then the primary and contributing teams, then file owners when there is no assignment. **File review** uses a path override first, then the [service registry, CODEOWNERS, Backstage and registry defaults](ENTERPRISE.md#name-your-services), then repository defaults. For example, assign Shipping to `shop/ops` while its CODEOWNERS names `@shop/shipping`. The map shows `shop/ops` as the consumer and identifies `shop/shipping` as the file owner in the evidence. Each endpoint includes `teams` and `owners` with the `team:` prefix. Directory edits take effect without reindexing. While **Saving…** is visible, the directory pauses navigation and editing until it reloads. Check the updated assignment before opening **Indexing**. If a save fails, correct the entry and retry.

Use `assign - orders` to clear a primary assignment. Explicitly clear references before `remove-team TEAM_ID`. Keep at least one team while repositories remain registered. Moving a primary team into or out of the contributor list is one repository edit. The directory prevents changing a registered source in place. Use a distinct name and review withdrawal and retention for any old publication before a source transition.

## Import teams and projects

The operator can load a reviewed JSON document with `contextvoyage org --state org.sqlite import inventory.json`. Either list can be omitted. A single transaction validates teams first. On error neither list is applied. For example, save this as `inventory.json`.

```json
{
  "teams": [
    {"id": "shop/billing", "name": "Billing"},
    {"id": "shop/platform", "name": "Platform"}
  ],
  "repositories": [
    {"name": "ledger", "primary": "shop/billing", "access": ["shop/billing"]},
    {"name": "clients", "primary": "shop/platform", "contributors": ["shop/billing"],
     "paths": {"billing": "shop/billing"}, "provider": "store", "project": "clients"}
  ]
}
```

The ledger entry expects CI facts. The clients entry queues a managed job. Updates preserve omitted fields and replace supplied lists or mappings. Use an empty list to clear a membership, contributor or access list. Each list accepts up to 10,000 records per import, subject to the input size limit. Browser imports can split into several requests after confirmation. Completed batches remain saved on an interruption. Use the CLI for an atomic import.

### Configure Git providers

Create a private `providers.json` with a `providers` object. This example shows three alternatives. Keep only providers you control. Use absolute token paths and owner-only permissions (0600) for configuration, tokens and signing keys.

```json
{
  "providers": {
    "store": {"kind": "github", "namespace": "example", "token_file": "/run/private/github"},
    "group": {"kind": "gitlab", "namespace": "example/shop", "origin": "https://git.example",
              "token_file": "/run/private/gitlab"},
    "approved": {"kind": "catalog", "teams": {"shop/tools": "Tools"},
                 "repositories": {"tools": "ssh://git@git.example/shop/tools.git"}}
  }
}
```

Use read-only credentials. The worker uses the operator's Git credential setup for cloning. API tokens are used only for discovery. Keep credentials out of URLs. A catalog accepts approved HTTPS and SSH clone URLs. A named GitHub or GitLab provider allows projects within its configured namespace, so limit both Git and API access accordingly. Use a catalog for a strict project allowlist.

```sh
chmod 600 providers.json
contextvoyage org --state org.sqlite --integrations providers.json discover store --kind teams > teams.json
contextvoyage org --state org.sqlite --integrations providers.json discover store > projects.json
```

Review and edit the files before importing. Remove projects outside scope. Add primary team IDs or use the dashboard's bulk assignment controls. Discovery reads [GitHub teams](https://docs.github.com/en/rest/teams/teams#list-teams), [organization repositories](https://docs.github.com/en/rest/repos/repos#list-organization-repositories) or [GitLab groups and projects](https://docs.gitlab.com/api/groups/). Omit `origin` for the public services. A custom GitHub origin uses `/api/v3`. GitLab uses `/api/v4` and includes descendant groups. Subgroup slashes become `--` in suggested repository names. Resolve any collisions before import. Archived and disabled projects are skipped. A full 100th page of 100 results requires a narrower scope. Discovery imports no user identities, permissions or secrets and does not automatically enroll future projects.

```sh
contextvoyage org --state org.sqlite import teams.json
contextvoyage org --state org.sqlite import projects.json
contextvoyage org --state org.sqlite --integrations providers.json worker --parallel 4
```

## Apply directory settings

To show team assignments from an existing, configured directory in one saved Teams workspace, run this from the workspace root. Replace the directory path with your own.

```sh
contextvoyage web --workspace "$PWD" --organization "$HOME/.contextvoyage/org.sqlite"
```

Repository names must match top-level folders. The dashboard reads labels for this workspace only. Switching workspaces drops those labels. This command leaves the directory and saved index unchanged. Run workers separately, without `--workspace`. Team labels grant no access.

For a local Enterprise worker, place an optional [service registry](ENTERPRISE.md#name-your-services) named `contextvoyage.services.json` beside the organization database. Use a dedicated private directory per organization. Paths start with the registered repository name. For example, this assigns two repositories to one Kafka cluster.

```json
{"services":[],"defaults":[
  {"path":"orders","kafka_cluster":"commerce"},
  {"path":"shipping","kafka_cluster":"commerce"}
]}
```

Use an operator-owned regular UTF-8 file up to 1 MiB. Avoid symlinks and group or public write access. A repository declaration takes precedence at the same path. The local worker updates links on its next cycle after edits or removal, even with no scheduled repositories. The registry stays outside the source index. Dashboard reads can show updated labels before that cycle. For existing Teams indexes and signed replicas, put link settings in the indexed repositories and rebuild to change stored relationships.

## Index and refresh repositories

Pick **one** publication mode for the managed worker in an installation. A local graph shows its own managed repositories. Combine managed projects and CI publishers through the signed hub when both must contribute to one graph.

- **Local worker** — Omit `publish` in the provider file. The coordinator uses `org.sqlite.worker/` for private Git caches, per-repository indexes and a local bundle store. It merges accepted updates and resolves cross-repository links into `org.sqlite.graph.sqlite`. No signed publisher policy is applied.
- **Signed worker** — Configure `publish` as described below and synchronize the query host independently. A published job shows the target commit as pending until the query host applies it.
- **CI** — Omit `provider` and `project` in the repository record. CI publishes separately. Scheduling, cancellation and Git retries only apply to managed sources.

For a continuously running worker, run the following under your process supervisor. Alternatively, use `web --organization org.sqlite --integrations providers.json --worker-seconds 30` on a trusted host to poll while the dashboard is open. Run only one coordinator per installation.

```sh
contextvoyage org --state org.sqlite --integrations providers.json worker --watch 30 --parallel 4
```

Each cycle processes due work in batches of up to 64, with 1–16 parallel Git indexers. It reads committed default-branch HEAD, uses incremental indexes and exports facts. Searchable source is opt-in on the private local worker graph. Use CI for compiler flags or custom builds. Interrupted jobs are reclaimed when the coordinator resumes. Failures retry after 60 and 120 seconds, then stop after the third attempt. A single-pass worker exits with status 2 when jobs fail. Inspect **Indexing** and the per-repository revision even when a previous good snapshot is still visible.

### Search code in locally managed repositories

On the trusted operator host, open **Code search → Enable private code search** and confirm. The current worker queues previously indexed repositories again. Check **Teams & repositories → Indexing**, then reopen **Code search** after the relevant jobs finish. To do this from a terminal, use the same directory and trusted checkout parent as the running installation. Stop the existing worker before running a separate pass.

```sh
contextvoyage org --state org.sqlite enable-code-search
contextvoyage org --state org.sqlite --checkout-root ~/shop worker
contextvoyage web --organization org.sqlite
```

For provider-backed managed repositories, use the original `--integrations` file instead of `--checkout-root` on the worker command. Search uses supported committed files from successful repository jobs. Check failed jobs and file coverage if evidence is missing. Paused or cancelled jobs keep their state until you resume or queue them.

The opt-in persists. The worker graph, per-repository indexes, bundles and backups can contain source. See [source retention and rollout precautions](../SECURITY.md#organization-administration). For a rollback to a source-free installation or a worker version that predates this option, stop workers and restore the matching pre-opt-in graph and worker state. Handle source-enabled state and backups under your retention rules.

```sh
contextvoyage org --state org.sqlite settings Commerce --interval 3600 --stale-after 86400
contextvoyage org --state org.sqlite queue --all
contextvoyage org --state org.sqlite cancel --repo clients
contextvoyage org --state org.sqlite queue --repo clients
contextvoyage org --state org.sqlite repo clients --no-enabled
contextvoyage org --state org.sqlite repo clients --enabled
```

Refresh defaults to one hour and the inventory flags snapshots older than one day. Use 0 to disable either timer or 60–31536000 seconds to set it. A cancelled job stays cancelled until queued again. Pausing a repository prevents scheduling and keeps previous facts visible. Let a running job finish before pausing. Re-enable it to queue an immediate check. A managed check only counts toward freshness for the same applied revision. For CI, inspect publication time and the hub sync age.

## Connect a shared graph

For an existing synchronized host, use its graph explicitly. Do not point a worker at the synchronized SQLite file. Create the directory first or let the private dashboard start the wizard.

```sh
contextvoyage web --organization org.sqlite --graph graph.sqlite
contextvoyage org --state org.sqlite --graph graph.sqlite show
contextvoyage --organization org.sqlite --db graph.sqlite dependency_map --level team
```

Compare expected repositories with applied snapshots. Register existing publications from **Repositories → Unregistered** and assign their teams together. Missing, stale, pending and rejected publications need investigation. An expectation in the directory does not authorize ingest or publish a commit. Follow [signed publication and sync](ENTERPRISE.md#publish-from-each-repository) for each CI repository.

For a managed publishing worker, add this top-level field alongside `providers`. Bind each approved repository to a key, provider and project. Use the [hub signing policy](ENTERPRISE.md#publish-from-each-repository) to limit each key to its authorized repositories.

```json
{
  "publish": {
    "url": "https://hub.example/v1/bundles",
    "keys": {
      "clients": {"id": "clients-ci", "file": "/run/private/clients.pem",
                  "provider": "store", "project": "clients"}
    }
  }
}
```

Run the worker with the same `--integrations` file. Only the signing host needs private keys. Use `--graph graph.sqlite` for dashboard reads in this mode. To process jobs in the private dashboard, also supply `--integrations providers.json --worker-seconds 30`. Verify the synchronized revision against independent CI records.

### Separate applied revisions from analysis health

After each batch, run `contextvoyage org --state org.sqlite show`. For a signed deployment, add `--graph graph.sqlite` with the query host’s synchronized copy. In **Teams & repositories**, check **Index health**, then filter **Repositories** or **Indexing** by **Degraded analysis** or **Unknown analysis**.

| Observation | Interpretation |
| --- | --- |
| Indexed | A registered repository has an applied revision. This count can include stale or degraded snapshots. |
| Missing or stale | No revision is available, or the query host is waiting for a newer, accepted or recently verified publication. |
| Degraded | At least one visible file failed to parse on this revision. The job can still succeed. Expand the error count for up to eight affected paths per repository. |
| Analysis unknown | Check for metadata-only coverage, absent file facts or worker totals without evidence of supported source or contracts. Verify the publisher and resynchronize. |
| Failed job | A worker attempt exhausted its retries. Check the Git source and publication settings. An earlier revision may remain readable. |

Inspect `analysis.coverage` on each applied revision. A `source` checkout contains supported code or tests. A `contract_only` checkout has recognized declarations without implementation files. A `metadata_only` checkout may contain CODEOWNERS alongside unsupported code. Count it as unknown, check the languages and exclusions, then reindex the intended source. Parser failures still take precedence as degraded. Worker totals alone cannot establish clean source coverage.

For example, breaking Shipping’s listener can leave **3 indexed · 1 degraded** and just Warehouse linked to Orders. Inspect the listed path on the applied commit, repair the file or parser environment, commit the fix and queue Shipping again. After publishing and synchronizing, check the exact revision and both links. A clean parser count alone cannot establish complete coverage. Summaries show the first 50 affected repositories. Open the directory for the remaining records.

Visible graph file facts take precedence. A worker records only its latest successful revision and parse counts in an optional table in the private directory database. The table is created on the first successful publication after upgrade. Earlier directories remain readable. The fallback applies only to the identical commit and cannot supply file details. Source-free bundles can still include paths and parse failures. A file name does not grant source access. Back up the directory with its graph before rollout. An older worker ignores the extra table. Requeue after switching versions.

## Trace dependencies

In the private operator dashboard, choose **Teams & repositories → Teams** and select **Connections** beside an indexed team. Or [open Connections directly](https://linson007.github.io/contextvoyage/enterprise-dashboard.html?view=connections). In **Team or service** and **Compare with**, type a name, team ID, or service path to narrow the list. Select a match or press **Enter** to use the first match. Expand a pair to inspect the evidence. The arrow points from consumer to provider. A topic subscriber depends on the publisher, so the dependency arrow runs opposite to message delivery.

The Connections picker lists teams from Enterprise onboarding, including teams with no indexed files. Each endpoint uses its most specific path override, then the repository's primary and contributing teams. File owners from CODEOWNERS and other sources appear beside the citation. For an unassigned peer or a peer assigned only to the selected team, a different service appears under its own name. Without an organization directory, the picker uses indexed owner labels.

Each pair combines both directions. Filter by contract type and open a cited file to check the evidence. A shared repository can contribute to several pairs. Assign both Orders and Shipping to the same team and select **Depends on** to see Shipping's connection to the Orders service. Changes to assignments take effect without reindexing. After upgrading, restart the dashboard and check the primary teams, contributors and path overrides under **Teams & repositories** if a selected team has no indexed files.

Connections pages contain up to 250 direct links. A busy pair can continue on the next page. Multiple candidate providers are flagged. A missing link can reflect unindexed services, incomplete extraction or limited visibility. Use **Dependency map** for indirect paths and unresolved targets. The authenticated gateway provides scoped map access. Workspace changes stay on the private operator host.

For a TypeScript consumer of an OpenAPI operation, [build a compiler-enabled index](COMPILER.md#trace-a-qualified-api-call). The map prefers the exact method and qualified URL. It marks literal paths matched to a unique best visible template as inferred. The optional Java handler is inferred. A missing specification, unsupported dynamic URL or unpublished compiler fact can hide a link. A source-free worker supplies only the facts it extracted. Use the cited revision and file digest for independent verification.

For example, add Common as a contributor to both Orders and Shipping. Shipping and Warehouse consume the Orders event. With Common focused on that event, **Depends on** shows Common → Orders. **Used by** shows Shipping → Common and Warehouse → Common. **Both** combines those three pairs. The shared contributor creates no self-link. After an assignment change, restart paging from the first page.

Start with the repository view. Arrows point from a consumer to its provider. To assess a change to Orders, choose **Used by** or `--direction dependents`. To find what Orders calls, choose **Depends on**. Increase depth for indirect consumers or providers. Each direction follows actual service links separately, so sharing a team alone cannot connect unrelated services.

```sh
contextvoyage --organization org.sqlite dependency_map --section nodes
contextvoyage --organization org.sqlite dependency_map --focus orders --direction dependents --depth 3
contextvoyage --organization org.sqlite dependency_map --level team --focus team:shop/orders --kind event
contextvoyage --organization org.sqlite dependency_map --level service
contextvoyage --organization org.sqlite dependency_map --kind artifact
contextvoyage --organization org.sqlite dependency_map --section unresolved
contextvoyage --organization org.sqlite impact_summary --paths orders/api.py --group_by team
```

These commands use the local worker graph. For a synchronized host also supply `--db graph.sqlite` before the tool name. For a Teams index replace `--organization org.sqlite` with `--workspace shop` after the tool name. The full MCP profile exposes `dependency_map` as a read-only tool. Use `--expected_generation` from `snapshot_info.generation` with `--offset` when paging and restart if graph content, ownership or visibility changes.

Inspect the contract and its citations. Matches include HTTP APIs, gRPC, events, database tables, [file exchanges](BATCHES.md), packages and code references where supported. When several visible services provide the same contract, each link reports the number of candidates. Check which one is intended. Declared event, file and table edges contribute when their named service matches the manifest's service. Central declarations about other services and runtime observations require separate verification. A code reference can have only a caller citation. Look for unresolved references, missing client targets, parse errors, unowned files and incomplete repository coverage before drawing conclusions. Unowned endpoints cannot yield team links. The map limits analysis to 100,000 links and indicates truncation. An empty result cannot establish isolation or runtime behavior.

## Control access and delegated administration

Keep the operator dashboard private. For shared use, configure the [HTTPS gateway](../GATEWAY.md#streamable-http) with `--organization org.sqlite` on the same trusted host. Serve `/organization` and its assets and API through the same TLS origin. Use a short-lived bearer token from the configured issuer. The browser holds it in memory. End the session when finished. The organization portal uses the default graph. The same optional access checks apply to environment MCP requests and the [review portal](ENTERPRISE.md#start-the-shared-portal).

| Role | Required in addition to issuer and gateway grants |
| --- | --- |
| Reader | `contextvoyage:read`, `dependency_map` and a whole-repository grant for at least one visible repository |
| Team operator | Reader rights, `contextvoyage:manage` and an owner ID on the primary team. Can queue or cancel its eligible managed jobs. |
| Directory administrator | Reader rights, `contextvoyage:admin`, a registered administrator ID and whole-repository grants for every registered repository |
| Release reviewer | Separate release-plan registration, repository access and `contextvoyage:review` for decisions |

Use verified gateway audit `caller_id` values, consisting of 64 lowercase hexadecimal characters. The following shell variables must contain actual authorized IDs. Repeating a role flag supplies the complete replacement list for that role. Test the grants on a pilot before enforcing access.

```sh
contextvoyage org --state org.sqlite settings Commerce --administrator "$ADMIN_ID"
contextvoyage org --state org.sqlite team shop/orders "Order management" \
  --owner "$LEAD_ID" --member "$READER_ID"
contextvoyage org --state org.sqlite repo orders --access shop/orders --access shop/platform
```

Ownership and membership by themselves never grant read access. With `settings Commerce --enforce-access`, every repository also needs an explicit `access` team that includes the caller as owner or member. Empty lists deny all gateway readers, including administrators. Apply access for the administrator and every intended reader **before** enabling it. A local operator can recover with `settings Commerce --no-enforce-access`. Require federation for membership checks. Direct local file readers and private dashboard operators remain trusted.

The portal hides identities and administrative events from non-administrators. Partial folder grants still work through MCP but do not expose whole repository records in the portal. Citation inspection and impact need their own `file_at` and `impact_summary` grants. A remote administrator can register granted CI names and maintain assignments. Only the operator host can enroll Git sources or discover providers. Inspect **Audit log** or `org --state org.sqlite audit --before SERIAL`. Retain the separate gateway audit for access outcomes.

### Deploy the directory with Helm

Follow [shared service installation](ENTERPRISE.md#run-the-shared-service). Add an `administrator` key to the existing query Secret. Use a verified gateway audit `caller_id` consisting of 64 lowercase hexadecimal characters. A username, email or team slug fails initialization. Correct an invalid Secret and retry the query pod. A failed first bootstrap leaves no initialized directory. Add the following settings to the Helm installation command.

```sh
--set query.organization.enabled=true --set query.replicas=1 --set-string query.organization.name=Commerce
```

The optional directory lives at `/state/private/organization.sqlite` on the query PVC. The chart bootstraps it only on first use. Later name or administrator changes go through the directory. Use the portal to add teams and register signed CI publishers. A single query replica prevents independently edited directories on different volumes. The default chart keeps the directory off and supports multiple independent query hosts. The chart does not deploy a Git worker or a highly available administration service.

## Bind a release to the directory

Prepare a [release plan](ENTERPRISE.md#register-a-release) independently. Include the full directory inventory and use `team:ID` matching each repository's primary owner. Keep reviewer IDs explicit. For this optional policy, use the same directory at registration and evaluation.

```sh
contextvoyage-governance --state reviews.sqlite --organization org.sqlite register release.json
contextvoyage-governance --state reviews.sqlite --organization org.sqlite status --graph graph.sqlite
contextvoyage-governance --state reviews.sqlite --organization org.sqlite gate \
  --graph graph.sqlite --version 1 --base "$BASE" --head "$HEAD"
```

Supply the registered version, base and head from protected CI. A bound release holds on omitted or different directory identity, changed inventory or primary ownership, missing or stale publications, and incomplete managed jobs. The usual revision, evidence and review checks still apply. The [release gate](ENTERPRISE.md#enforce-the-release-policy) runs on a trusted query host. Use a signed hub graph for release decisions. The gate holds with `unsigned_worker` on the local worker graph, which does not verify signed provenance. Registering a later release is an explicit operator action. Existing unbound releases continue to work.

## Upgrade and recover

- To [move directory records and release decisions](DEPLOYMENTS.md#move-an-enterprise-installation), export a synchronized installation and verify revisions after rebuilding. A shared hub keeps the original provider identifiers and has no local Git jobs for those repositories. Publish new revisions from the approved worker host or CI.

- Back up the directory and upgrade all directory writers before deleting registrations. The first deletion adds a private `retired_sources` table to preserve source identities. Older versions ignore it. Stop directory edits if rolling back until the same source checks are in place. No index rebuild is needed for the picker.

- Existing local selections and graph format 35 remain usable. Install the updated package with your existing extras and restart clients. Refresh the whole workspace, or update publishers, rebuild facts and synchronize shared hosts to pick up the latest relationship extraction.
- The organization database is separate and opt-in. Register the existing team first when adopting Enterprise. Import the same repository names, check assignments and compare map citations before enabling narrower access. Keep the Teams indexes for local edits.
- Stop writers for a consistent backup. Preserve the private directory database, worker cache and dedicated graph as a set, including SQLite sidecars if present. Protect release state, signed hub storage, secrets and audits separately. Use owner-only files and directories and a filesystem supporting SQLite locks and hard links. Never reuse a worker graph with a different installation.
- To restore, use the same directory identity and private paths. For a fresh worker rebuild, set aside the old graph and worker cache together while stopped, then queue all enabled managed repositories. For signed graphs, resynchronize from the trusted hub. Check revisions, job health, grants and one known link before resuming writes.
- Roll back clients and serving processes together. Preserve directory and review state. Earlier versions cannot enforce directory access or bound release checks. Keep affected gateways and release gates closed until equivalent protections are in place. Pausing or unassigning a repository retains its facts, history and caches. Follow [withdrawal](ENTERPRISE.md#withdraw-a-repository) and the local retention policy for removals.
