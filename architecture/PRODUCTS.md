# Teams vs Enterprise

**Both deployments are free and open source.** Choose Teams for one developer or team. Pilot Enterprise when multiple teams need to coordinate a release. Run `contextvoyage init` to choose Teams or Enterprise in your browser. Use `contextvoyage init --terminal` for a text menu. You can use both deployments together.

[Set up a local team](SMALL_TEAM.md#check-one-real-checkout) · [Manage several teams from local Git](ORGANIZATION.md#start-with-existing-git-checkouts) · [Publish from CI](ENTERPRISE.md#publish-from-each-repository)

- **ContextVoyage Teams**

  Connect one team’s local repositories. Trace callers across checkouts, check source lines and choose tests for a pull request.

  [Set up Teams](#review-a-change-with-teams) [Try the demo](https://linson007.github.io/contextvoyage/dashboard.html?view=review)

- **ContextVoyage Enterprise**

  Onboard teams, assign repositories and map dependencies across the organization. Track indexing coverage, compare commits and collect owner evidence before a release.

  [Set up Enterprise](#coordinate-a-release-with-enterprise) [Try the dashboard](https://linson007.github.io/contextvoyage/enterprise-dashboard.html)

Explore [the repository map](https://linson007.github.io/contextvoyage/dashboard.html?view=map) or [the Enterprise team directory](https://linson007.github.io/contextvoyage/enterprise-dashboard.html?view=directory). To edit assignments and run Git indexing yourself, [start the disposable pilot](ORGANIZATION.md#try-the-commerce-pilot).

## Follow one Commerce release

Use the demo switcher to see how the same change looks to three people. All data is synthetic. No login, uploads or live services are required.

1. **Developer** — In the [Teams dashboard](https://linson007.github.io/contextvoyage/dashboard.html?view=review), choose **Build review draft** for `orders/api.py`. Follow the cancellation event to Shipping and Warehouse under **Who to involve**, then use **Preview draft** to see the Markdown.
2. **Release operator** — In the [Enterprise dashboard](https://linson007.github.io/contextvoyage/enterprise-dashboard.html), check why the staging release is on hold. Open **Publication details** to see which Warehouse revision is pending. In **Enterprise review**, choose **Check coverage** and filter to repositories needing attention.
3. **Service owner** — In the [review portal](https://linson007.github.io/contextvoyage/review-portal.html), filter the registry by `blocked`. Expand **Migration history** to read the Warehouse decision. In **Incident timeline**, enter 21 September 2026 at 14:13 UTC to see the artifacts observed during the sample incident.

The read-only sample replays synthetic results. Recording decisions is available to authorized reviewers in a [configured Enterprise portal](ENTERPRISE.md#start-the-shared-portal). In that portal, use the timeline to display and filter operator-supplied artifact windows from the release plan. Verify them separately against live telemetry.

## One open-source project

Both deployments use the same [MIT-licensed package](../LICENSE). Every feature, including access controls and release governance, is available without a subscription or license key. The license places no limits on users or repositories. Capacity depends on your infrastructure and workload.

You run the services and cover their operating costs. The shared Enterprise portal is a self-hosted pilot. ContextVoyage does not provide managed hosting or a production support SLA.

## Compare features

| Capability | Teams | Enterprise |
| --- | --- | --- |
| Primary users | Developers and reviewers | Platform engineers and service owners |
| Ownership | One local team with file and service owner labels | Multiple teams, primary and contributing teams and path assignments |
| Repository coverage | Add or remove local Git checkouts in a private workspace | Registered inventory with managed Git jobs or signed CI publishers |
| Connections | Expand a pair of services or owner labels to inspect source | Compare assigned teams by API, event, database, package or code link |
| Dependency map | Trace repository, service and owner relationships | Compare links across teams and check missing or stale publications |
| Deployment | Local computer | [Native, Docker Compose on one machine or Helm in a Kubernetes cluster](DEPLOYMENTS.md) |
| Storage | Private SQLite index | Local SQLite or shared PostgreSQL publications with SQLite query graphs, directory and review state |
| Agent access | Local MCP reads the selected index | Gateway grants limit each caller’s access |
| Change review | Caller citations, owners, suggested tests and Markdown export | Adds expected commits, publication gaps and sync age |
| Collaboration | Share a checkout list and an edited draft | Register reviewers and track migration evidence by release |
| Release decision | Advisory report | Optional policy gate in protected CI |

Both workflows depend on the quality of the indexed evidence. The shared graph omits source text by default. [Enable source sharing](ENTERPRISE.md#share-searchable-source) only for approved repositories.

## Review a change with Teams

Suppose Orders changes how it calculates prices. On macOS or Linux with uv installed, put the Orders, Cart and Support Git checkouts under `~/shop`. Substitute your own checkout names and indexed path.

```sh
uv tool install contextvoyage
contextvoyage init --teams ~/shop --yes --only orders --only cart --only support --client none
contextvoyage doctor ~/shop
contextvoyage team-review --workspace shop orders/src/pricing.py
contextvoyage web --workspace shop
```

Choose **Team workspace** to see the selected repositories. [Add or remove checkouts](SMALL_TEAM.md#change-a-saved-workspace), then expand a pair under **Connections** to inspect the API or event behind it. Open **Dependency map** to follow consumer and provider links. Open **Team review** and build a draft from your changed files. Use the owner and test sections to inspect callers in Cart and Support and decide what to verify. Select citations and tests, then download the edited draft. Run those tests separately. Check for missing repositories and remove private details before sharing. After edits, run `contextvoyage refresh --workspace shop`.

These commands leave agent settings alone. [Connect an assistant](../GUIDE.md#connect-a-coding-agent) or [share a portable team.json](SMALL_TEAM.md#share-a-portable-workspace) so colleagues can index their own checkouts.

Indexed drafts show the snapshot generation when available. In the private dashboard you can include indexed branches, commits and file digests in Markdown and [compare up to five saved drafts](SMALL_TEAM.md#compare-saved-reviews) two at a time. A checkout commit can differ from the indexed working files. A [scoped Enterprise baseline](ENTERPRISE.md#compare-a-local-change-with-the-shared-graph) compares the last indexed local commits with release pins.

Teammates exchange Markdown manually. Draft history stays in the browser. The separate [PR reporting command](ENTERPRISE.md#report-on-pull-requests) can publish a detailed GitHub comment or count-only results in trusted CI. A team configuration uses exact checkout names and has no schema version or checkout aliases.

### Evaluate Teams

Time how long it takes reviewers to verify the first caller with their usual workflow and with Teams. Replay known changes, including one with an omitted checkout. Agree on pilot thresholds for missed callers, incorrect suggestions and review time before the trial. Check whether a teammate can repeat the review after independently confirming the checkout selection and revisions.

## Coordinate a release with Enterprise

Run `contextvoyage init ~/shop` and choose **Enterprise** to [create an organization](ORGANIZATION.md#interactive-enterprise-setup) and onboard the Orders, Cart and Support teams. Register each repository once. Assign its primary team, other contributors and any path overrides. Use **Teams & repositories → Indexing** to check for missing revisions. A [managed worker](ORGANIZATION.md#index-and-refresh-repositories) can index reviewed Git sources on one trusted host.

For independent releases, check which commits each owner verified. A platform operator sets up the signed hub once. Developers can keep using Teams.

1. [Install the hub extra](ENTERPRISE.md#publish-from-each-repository) in a dedicated Python 3.12 environment, as used by the deployment image and CI examples.
2. [Configure repository signing](ENTERPRISE.md#publish-from-each-repository) and [start the shared service](ENTERPRISE.md#run-the-shared-service). Publish each repository from trusted CI and synchronize the query host.
3. Prepare [expected.json](ENTERPRISE.md#check-expected-revisions) from independent release records. On the trusted host with the synchronized graph, run the checks below.

```sh
contextvoyage --db graph.sqlite enterprise-review --expect expected.json orders/api.py
contextvoyage web --organization org.sqlite --graph graph.sqlite
```

Open **Enterprise review** and check missing or stale commits. A local workspace alone shows **Team review**. Keep the operator dashboard private. Its notes stay local.

**Organization** shows the current query host's graph. Its policy panel requires both a synchronized hub graph and `--review-state reviews.sqlite` with the registered release state. Check each deployment environment on its corresponding query host.

For shared decisions, [register a release](ENTERPRISE.md#register-a-release) and [enable the authenticated portal](ENTERPRISE.md#start-the-shared-portal). Repository access and review permission are separate.

### Enterprise pilot limits

- **Release and deployment scope.** One active release per portal and SQLite state file. The hub tracks one deployed revision per repository and environment, including monorepos. Service-level approvals, regions, clusters, canaries and append-only deployment history are outside the pilot.
- **Administration and access.** [Directory administrators and team operators](ORGANIZATION.md#control-access-and-delegated-administration) use separate scopes. Operators register JSON plans and reviewer IDs through the CLI. The gate evaluates the newest decision for each repository and holds if that decision fails verification, evidence, reviewer or bundle checks. The portal accepts a pasted bearer token from one issuer and audience. Writes require repository access, reviewer registration and the `contextvoyage:review` scope. Follow the [portal setup guide](ENTERPRISE.md#start-the-shared-portal) for access limits.
- **Release gate.** Protected CI reads local graph and state files on a trusted query host. It checks declared paths and repositories and flags extra repositories in the graph. The result is unsigned and local. Independently verify the plan covers the full diff and all affected services.
- **Operations.** Compose runs the shared services on one host. Helm supports independent query replicas with their own SQLite graphs. The directory and optional review portal each require one authoritative query replica. Back up [PostgreSQL and private state](DEPLOYMENTS.md#check-readiness-and-recovery). A highly available portal is outside the pilot.

## When should we use both?

Keep Teams for day-to-day work. Add Enterprise when another service owner must verify compatibility before you ship. Developers can [compare local commits with permitted release revisions](ENTERPRISE.md#compare-a-local-change-with-the-shared-graph) without giving their workspace to the operator.

Both review commands can succeed while reporting gaps. To hold a release, [run the separate gate in protected CI](ENTERPRISE.md#enforce-the-release-policy). Require independent tests and owner approval.

## Upgrade an existing installation

[Upgrade to the latest release](../GUIDE.md#upgrade-contextvoyage). Team reviews and shared release governance require v0.10.4 or later. The Enterprise **Organization** view requires v0.10.5 or later. The [team directory, repository selection and dependency maps](ORGANIZATION.md) require v1.1.9 or later. See [release compatibility](../CHANGELOG.md#release-compatibility) for details. Preserve installed extras, refresh the workspace and restart running processes. Existing indexes at the current format need no migration. The new directory, authenticated portals and team access checks stay disabled until configured. [Back up an existing directory](ORGANIZATION.md#upgrade-and-recover) before changing serving versions. [Back up the review database](ENTERPRISE.md#back-up-and-upgrade) before upgrades.
