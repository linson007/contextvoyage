# Teams vs Enterprise

Both are free and open source. Run either locally or host Enterprise in your own cloud.

- **Teams**

  Trace callers across your team’s repositories and choose tests for a pull request.

  [Set up Teams](#review-a-change-with-teams) [Review demo](https://linson007.github.io/contextvoyage/dashboard.html?view=review)

- **Enterprise**

  Map dependencies across teams, assign owners and see what’s blocking a release.

  [Set up Enterprise](#coordinate-a-release-with-enterprise) [Release demo](https://linson007.github.io/contextvoyage/enterprise-dashboard.html)

## Where to run Enterprise

[Deployment guide](DEPLOYMENTS.md)

- [**Native** Run on one computer with Git and SQLite. No Docker required.](DEPLOYMENTS.md#native-enterprise)
- [**Docker Compose** Run a shared PostgreSQL hub on a laptop or virtual machine.](DEPLOYMENTS.md#docker-compose-on-a-laptop)
- [**Kubernetes** Use Helm with external PostgreSQL in the cloud or on premises.](DEPLOYMENTS.md#kubernetes-with-helm)

**Hybrid setup** · Keep your code local and [publish signed dependency data](DEPLOYMENTS.md#publish-from-local-git) from selected repositories.

## Compare features

| Capability | Teams | Enterprise |
| --- | --- | --- |
| Deployment | Local computer | [Local computer, VM or Kubernetes](#where-to-run-enterprise) |
| Ownership | File and service owners within one team | Primary and contributing teams by path |
| Indexing | Selected local checkouts | Managed Git jobs or signed publications from CI |
| Dependencies | Trace callers and services across repositories | Map cross-team links and spot gaps in coverage |
| Agent access | Local MCP server for your workspace | Gateway permissions for each user |
| Review | Source citations, tests and a Markdown draft | Expected commits and owner decisions |
| Release checks | Advisory review | Optional release gate in protected CI |

In the [shared Enterprise pilot](#enterprise-pilot-limits), PostgreSQL stores signed publications. Graphs, team assignments and reviews use SQLite.

## Review a change with Teams

[Install ContextVoyage from a trusted checkout](../GUIDE.md#install-from-this-checkout). Run `contextvoyage init` in your project and choose **Teams**. Use `contextvoyage init --terminal` for the text menu.

For example, to check who uses the pricing code in Orders, put the Orders, Cart and Support checkouts under `~/shop`. Replace the names and file path with your own. These commands leave your agent settings alone.

```sh
contextvoyage init --teams ~/shop --yes --only orders --only cart --only support --client none
contextvoyage doctor ~/shop
contextvoyage team-review --workspace shop orders/src/pricing.py
contextvoyage web --workspace shop
```

Use **Connections** to inspect a caller in Cart or Support. Open **Team review**, check the source citations and choose tests to run. Review the Markdown draft for private details before sharing it. Draft history stays in your browser.

After edits, run `contextvoyage refresh --workspace shop`. To review deleted code against the previous index, [review the Git changes before refreshing](SMALL_TEAM.md#review-git-edits).

[Start with one checkout](SMALL_TEAM.md#check-one-real-checkout) · [Change the selection](SMALL_TEAM.md#change-a-saved-workspace) · [Share a team configuration](SMALL_TEAM.md#share-a-portable-workspace) · [Connect an assistant](../GUIDE.md#connect-a-coding-agent)

### Evaluate Teams

Try a change with known callers, then repeat it with a checkout missing. Compare review time, missed callers and incorrect suggestions. Have a teammate confirm the selected repositories and revisions before repeating the review. You can [compare saved drafts](SMALL_TEAM.md#compare-saved-reviews) in the private dashboard.

## Coordinate a release with Enterprise

**On one computer**, [install the CLI](../GUIDE.md#install-from-this-checkout) and replace `~/shop` with the trusted folder containing your Git checkouts.

```sh
contextvoyage init ~/shop
```

Choose **Enterprise** and **This computer without Docker**. [Create the organization](ORGANIZATION.md#interactive-enterprise-setup), register each repository once and assign its primary team. Check **Teams & repositories → Indexing** for missing revisions. You can [try the disposable Commerce pilot](ORGANIZATION.md#try-the-commerce-pilot) first.

**For a shared service**, [choose a host](#where-to-run-enterprise). The commands below print setup steps. They leave your infrastructure unchanged.

```sh
contextvoyage init --enterprise --deployment compose
contextvoyage init --enterprise --deployment helm
```

1. [Configure signing](ENTERPRISE.md#publish-from-each-repository) and [start the shared service](ENTERPRISE.md#run-the-shared-service). Publish approved revisions from trusted CI or local Git. Source text [stays local by default](ENTERPRISE.md#share-searchable-source).
2. [Check the expected revisions](ENTERPRISE.md#check-expected-revisions) against independent release records. Use **Enterprise review** to investigate missing or stale commits.
3. [Register the release](ENTERPRISE.md#register-a-release) and [enable the authenticated portal](ENTERPRISE.md#start-the-shared-portal) to collect owner decisions. A repository grant alone does not permit a review.

## Follow one Commerce release

Follow a single order cancellation through three read-only demos. They use synthetic data and require no login.

1. **Developer** · In the [Teams dashboard](https://linson007.github.io/contextvoyage/dashboard.html?view=review), choose **Build review draft** for `orders/api.py`. Find Shipping and Warehouse under **Who to involve**.
2. **Release operator** · In the [Enterprise dashboard](https://linson007.github.io/contextvoyage/enterprise-dashboard.html), open **Publication details** to find the pending Warehouse revision.
3. **Service owner** · In the [review portal](https://linson007.github.io/contextvoyage/review-portal.html), filter by `blocked` and expand **Migration history** to read the decision. In **Incident timeline**, try 21 September 2026 at 14:13 UTC.

[Explore the repository map](https://linson007.github.io/contextvoyage/dashboard.html?view=map) · [Check team ownership](https://linson007.github.io/contextvoyage/enterprise-dashboard.html?view=directory)

## When should we use both?

Keep Teams for daily reviews. Add Enterprise when another service owner needs to confirm compatibility. A developer can [compare local commits with permitted release revisions](ENTERPRISE.md#compare-a-local-change-with-the-shared-graph) while keeping the workspace private.

Both review commands can succeed while reporting gaps. To hold a release, [run the separate gate in protected CI](ENTERPRISE.md#enforce-the-release-policy). Require independent tests and owner approval.

## Enterprise pilot limits

- **Release scope.** Each portal has one active release. The hub tracks one deployed revision per repository and environment. Service-level approvals, canary rollouts and a complete deployment history are outside the pilot.
- **Access.** [Administrators and team operators](ORGANIZATION.md#control-access-and-delegated-administration) have separate permissions. The portal accepts one issuer and audience. Writes require repository access, reviewer registration and the `contextvoyage:review` scope.
- **Release gate.** Protected CI checks the approved plan and the latest decision for each repository on a trusted query host. The result is local and unsigned. Independently verify that the plan covers the full change and all affected services.
- **Operations.** Shared deployments need one writable replica for the directory and reviews. Independent read replicas use separate graphs. [Back up PostgreSQL and private state](DEPLOYMENTS.md#check-readiness-and-recovery). The pilot does not provide a highly available portal.

## One open-source project

Teams and Enterprise use the same [MIT-licensed package](../LICENSE). All features are available without a subscription, license key or per-seat fee. Capacity depends on your infrastructure and workload.

You run the services and pay for the infrastructure. ContextVoyage does not offer managed hosting or a production support SLA.

## Upgrade an existing installation

[Follow the upgrade guide](../GUIDE.md#upgrade-contextvoyage) before switching from an older package. Preserve installed extras, refresh the workspace and restart running processes. See [release compatibility](../CHANGELOG.md#release-compatibility) for minimum versions.

Back up the [directory](ORGANIZATION.md#upgrade-and-recover) and [review database](ENTERPRISE.md#back-up-and-upgrade). To change hosts, [transfer the installation and verify the rebuilt graph](DEPLOYMENTS.md#move-an-enterprise-installation) before switching clients.
