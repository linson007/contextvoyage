# Review a change across local repositories

Use Teams for a single checkout or several local repositories. [Check one checkout](#check-one-real-checkout), [change the workspace](#change-a-saved-workspace) or [review a Git edit](#review-git-edits).

| Question | Command from the workspace root | When to refresh |
| --- | --- | --- |
| Who depends on the saved file? | `contextvoyage team-review --workspace "$PWD" orders/api.py` | Refresh first if the saved snapshot is stale. |
| Who depended on the code I just removed? | `contextvoyage review --explain` | Review the Git edit before refreshing. Other files use the saved index. |

**ContextVoyage Teams** runs locally and is free under the [MIT license](../LICENSE). [Start with one checkout](#check-one-real-checkout) or [reuse a team configuration](#share-a-portable-workspace). For shared release decisions, [compare Teams and Enterprise](PRODUCTS.md).

```mermaid
flowchart LR
    accTitle: Private review in a local workspace
    accDescr: Selected checkouts feed a private SQLite index used by the dashboard, an MCP agent and a Markdown review.
    A[Selected checkouts] --> B[Private SQLite index]
    B --> C[Local dashboard]
    B --> D[Agent via MCP]
    B --> E[Markdown review]
```

Start with a change whose callers you already know. For example, Orders calculates a price in `src/pricing.py`. Its HTTP handler in `api.py` returns that price to Cart and Support. The goal is to follow the same change locally and across all three repositories.

## Work across repositories

Run `contextvoyage init` and choose **Teams** in your browser, or use `contextvoyage init --teams` for terminal setup. The dashboard selects the current team on every page. Its name defaults to the workspace folder. Set **Team name** when adding the workspace in the dashboard or pass `--team-name` during `init`. The team covers all indexed files in the workspace, including files with other reviewer labels or no recorded owner.

Index all relevant checkouts under one parent to resolve their relationships. Use **Manage → Workspaces → Choose repositories** for a new selection or [change a saved workspace](#change-a-saved-workspace). Open **Team workspace** to trace a repository, then **Dependency map** to see service or owner links. [Try this with Orders, Shipping and Warehouse](ORGANIZATION.md#one-team-and-many-repositories).

```sh
contextvoyage init ~/shop --teams --team-name "Commerce engineering" --client none --yes
contextvoyage dependency_map --workspace shop --focus orders --direction dependents --depth 2
contextvoyage dependency_map --workspace shop --section unresolved
```

Select the owner labels in CODEOWNERS or the service registry to investigate responsibilities. Those labels describe files within your workspace. For multiple administrative teams, shared repository ownership and scheduled Git indexing, [start an Enterprise directory](ORGANIZATION.md). Keep local drafts and checkout selections when switching.

## Run the disposable example

From this source checkout, run the [workflow tests](../tests/test_team_workflow.py) on macOS or Linux with Git and uv installed.

```sh
uv run --no-project --python 3.13 --with-requirements requirements/identity.txt python -m unittest -v tests.test_team_workflow
```

The suite creates temporary Git repositories, builds private indexes, launches MCP over stdio and uses a temporary Unix socket. Ten synthetic identities use one OS account. Five see both callers and five can see only Cart. Each request must have a distinct audit identity. Without the optional identity dependencies the federated load test skips.

## Check one real checkout

[Install the latest ContextVoyage release](../GUIDE.md#quick-start). [Team reviews require v0.10.4 or later](../CHANGELOG.md#release-compatibility). After upgrading an existing workspace, run one full refresh before selective refresh. Substitute your own directories and paths below.

```sh
contextvoyage init ~/shop/orders --yes --client none
contextvoyage doctor ~/shop/orders
contextvoyage list_services --workspace orders
contextvoyage impact_summary --workspace orders --path src/pricing.py
contextvoyage python_impact --workspace orders src/pricing.py total
```

A managed Git checkout uses its folder name for the default service. Explicit service declarations, nested checkouts and detected modules can define separate services. Expect the local handler in `own_service_evidence`, which samples up to three citations. The `groups` field lists other affected services. Use `python_impact` for direct symbol references. Verify a citation in source, change a caller and run `contextvoyage refresh --workspace orders`. Check that the result changes. Run doctor again after fixing any parse errors.

The commands deliberately leave client settings alone. To use an assistant, run [connect](../GUIDE.md#connect-a-coding-agent) for the desired workspace and ask the client to call `index_status`. A successful doctor probe verifies the local server. Client configuration and connection are separate checks.

## Add the other repositories

```sh
contextvoyage init ~/shop --yes --only orders --only cart --only support --client none
contextvoyage doctor ~/shop
contextvoyage impact_summary --workspace shop --path orders/src/pricing.py
contextvoyage refresh --workspace shop --repo cart
contextvoyage web --workspace shop
```

The parent workspace has its own index. It does not inherit refreshes from the standalone Orders index. Check both caller names, CODEOWNERS and cited lines. Edit a route in Cart and refresh just Cart. Verify Support is unchanged. Use a full workspace refresh for checkout layout changes. Under **Services**, inspect the Orders map and impact coverage.

## Change a saved workspace

Run `contextvoyage web --workspace shop` and open **Team workspace**. Choose **Manage workspaces** in the header or **Manage → Workspaces** to see all saved folders. The active workspace appears first. These controls require ContextVoyage v1.1.11 or later. If they are missing, run `contextvoyage --version`, upgrade using your original installer and restart the dashboard. The controls manage local indexes only. The [public demo](https://linson007.github.io/contextvoyage/dashboard.html?view=connections) lets you explore the results.

![Managing a private Commerce workspace with controls for adding repositories, removing one checkout and deleting the workspace](workspace-management.png)

1. **Add repositories** lists immediate Git checkouts under the trusted parent. Clone a new checkout there first and reopen the list. Existing checkouts are selected. Check new ones and uncheck any you want to leave out. For a standalone Git root, select the checkout and its siblings in a separate parent workspace. If that parent is already saved, review its current selection before changing it.
2. Select **Review changes**. Check the parent path, added and removed repositories, missing checkouts, affected HTTP aliases and count of supported files. **Save & reindex** updates this workspace. A stale selection or a busy writer requires another review.
3. To remove one checkout directly, use **Remove from workspace** on its row, then **Remove & reindex**. A linked worktree group leaves together. Nested checkouts inside an omitted folder leave with it. Removing the last checkout keeps the workspace available for future additions.
4. Wait for the full refresh, then check **Connections** and **Dependency map**. Failed or cancelled refreshes retain the prior index. Other workspaces keep their own snapshots. Rebuild review drafts that refer to earlier selections.

The resulting list is fixed, including after a previous `--repos-only` setup. Selected loose folders, root files, directory exclusions and the root service registry keep their existing scope. To change those folder choices, use [the CLI picker](../GUIDE.md#choose-what-to-index). The dashboard removes aliases for omitted targets only after showing them for review. A portable `team.json` file stays unchanged, so edit it separately before reusing it.

To verify the result or return to automatic discovery of immediate Git checkouts, run the appropriate commands below. The last command replaces the fixed list, so review the parent directory first.

```sh
contextvoyage workspaces list
contextvoyage dependency_map --workspace shop --section nodes
contextvoyage init --workspace shop --repos-only --yes --client none
```

**Delete workspace** removes the saved entry, private index including retained source and imports, and indexing history. It clears this workspace’s saved searches and reviews in the current browser. Stop watchers, MCP readers and any gateway using the index before confirming. Back up any evidence you still need. If an idle index still reports active readers on macOS, update the dashboard to v1.1.12 or later and restart it. Keep SQLite sidecar files with the index. Re-adding the same folder creates a new database path. **Remove from list only** keeps the private index, so record the path and manage retention separately. Both actions leave Git files, external configuration and other copies alone. [Check storage and access boundaries](../SECURITY.md#operating-boundaries).

### Recover a discarded exclusion

A checkout list controls which top-level folders to scan. An exclusion such as `docs` skips that directory name at every depth. The dashboard preserves the latter when you edit the former. If a checkout is itself named `docs`, review the exclusion first. `init --exclude` replaces the exclusion list and `init --clear-exclusions` explicitly clears it. Both retain the existing folder selection. `--all-folders` resets both choices.

An older editor could discard exclusions. The intended names cannot be inferred from a saved list. Stop readers and check the original rules with the workspace owner. For an existing `shop` workspace with Orders and Cart, restore the full set of exclusions first. The example assumes `docs` is the only rule.

```sh
contextvoyage init --workspace shop --exclude docs --yes --client none
contextvoyage init --workspace shop --only orders --only cart --yes --client none
contextvoyage refresh --workspace shop
contextvoyage doctor --workspace shop
contextvoyage list_files --workspace shop --limit 100
```

Check every page of paths for both checkouts. In **Files**, search for `docs/` and verify the excluded contents are absent. Check the saved rules under **Add repositories**. If excluded material was already indexed, review copies, client history and backups. Create a fresh private index when changing the retention boundary.

## Share a portable workspace

Save the following as `team.json` in a trusted location. Share only the checkout names and HTTP aliases. Each teammate chooses their own parent directory. No credentials, local paths or client settings belong in this file.

```json
{
  "repositories": ["orders", "cart", "support"],
  "hosts": {"orders.internal": "orders"}
}
```

```sh
contextvoyage init ~/shop --team-config team.json --client none --yes
contextvoyage doctor ~/shop
```

Every entry must be a distinct immediate Git checkout. The root's loose files stay outside the selection. The host map links calls such as `http://orders.internal/orders` to handlers in Orders. Use an empty object for no aliases. A conflicting declared host can leave the call unresolved. Refreshes reuse the saved settings and reject missing checkouts in the current selection. Removing a checkout in the dashboard changes which repositories this index includes. The dashboard, `doctor` and review still compare the selection with the list imported from `team.json`. An omitted team checkout remains visible as a gap. Adding a checkout back does not restore a dropped host alias. Rerun the init command to apply the current JSON, restore aliases or establish the original inventory after upgrading an older edited workspace. A new explicit `init --only` selection replaces the team settings.

When setup finds a linked producer and a caller in a different file, it prints a review command and caller line. Open the citation to check the dependency before relying on it.

## Review Git edits

A unique HTTP route moved within a service appears in `route_moves` with its original path, destination and new line. Local working, staged, pinned and managed comparisons check the service boundary, method and normalized path. Include both files when selecting Git edits. A renamed whole-segment parameter can preserve the route. Changed literal suffixes, constrained parameters, multiple matching handlers and cross-service moves can leave a removal for review. Verify the new handler and callers before relying on a move. Managed comparisons require an unrestricted local baseline with the original route identity. A refresh with older saved data can still report a possible removal.

Run `contextvoyage review --workspace shop --repo orders --base main --explain` before refreshing to compare selected working files with a local branch tip. Use a full commit ID for a reproducible base. For a commit preview use `contextvoyage review --workspace shop --staged --json`. Use `contextvoyage worktrees list` for repository names. With multiple checkouts, select one for a custom base. Unborn branches require a first commit. Resolve conflicts and avoid symlinks.

In **Team review → Local Changes**, choose whether to compare HEAD with the working tree or the staging area. Files outside your selection come from the saved index. If your team allows offline downloads, you can also [compare with published callers](ENTERPRISE.md#use-the-private-dashboard).

Teams with a separate release service can also [compare event changes online](ENTERPRISE.md#compare-live-topics-with-private-changes) from the CLI. A developer can keep a single checkout and see affected published subscriber lines without uploading the local change. When two services change together, list each branch and published base in the same private configuration. Configure this only with the release owner's approval.

Each side reparses up to 100 selected paths in a temporary copy without compiler enrichment. Remaining files come from the saved index and can differ from either revision. The comparison needs disk space for a copy. File reads are sequential, so pause concurrent edits. Check `before`, `changes`, `impact`, `deleted_paths` and `gaps` together. For a single checkout, look under **Within changed services** in the base section for earlier local caller citations. A deletion can appear as an unknown current path. Moves may look like a removal and addition. An empty selection reports only input metadata. No tests run and an advisory report can exit zero with gaps. Use branch comparison for two full revisions or Team review for non-Git folders.

### Review a changed servlet prefix

With the [Java grammar](COMPILER.md) installed, index both Accounts and Cart before editing. For a controller with `@GetMapping("/users")` and a Cart client calling `https://accounts/v1/users`, change just `server.servlet.context-path=/v1` to `/v2` in the Accounts application settings. Run this in the workspace named `services`.

```sh
contextvoyage review --workspace services --file accounts/src/main/resources/application.properties --explain
```

The Git selection still has one path. `effective_routes` connects the previous and current configuration lines to the unchanged controller. Check the Cart citation on the base side. A missing prefix means the controller uses its declared path. A conflicting or unresolved value produces `unresolved_route_context`. Confirm the active settings and rebuild both sides. Editing an unrelated property leaves the effective route unchanged.

### Check a shared JAX-RS constant

For `@Path(Names.ROOT)` where `Names.java` is in the same directory and package, run a full refresh before editing. Change just `ROOT`, then run `contextvoyage team-review --workspace services accounts/Names.java` after refreshing. For supported syntax-resolved paths, inspect `effective_routes` for the previous and current handler and declaration lines. If a comparison cannot establish both endpoints, check the unresolved targets and gaps. A local staged comparison uses the selected staged contents. Refresh if other indexed Java files in the package have also changed on disk.

## Draft a Team review

In a managed Git workspace choose **Before change** for HEAD, **Proposed change** for selected working files or **Compare changes** for both. These use the same temporary comparison as `contextvoyage review --mode compare`. Other files come from the saved workspace. The default **Indexed draft** retains the citation editor and selected-file freshness checks. Use **Search all changes** to filter paths across Git pages. Under **Overview → Needs attention → Review guidance**, choose a project type for a shortcut and the default draft checklist in this tab. For example, **Event-driven** takes you to publishers and consumers. The selection leaves graph scope unchanged. Opening a trusted local file in VS Code or Cursor uses your installed URL handler. The separate [VS Code extension](../editors/vscode/README.md) can run a Git review from the editor.

When source is retained, review looks up the nearest indexed `package.json` and `pyproject.toml` for each selected file. It can suggest `npm test`, `npm run test:unit`, `npm run test:integration`, `python -m pytest` or `python -m tox`. Python configuration requires a TOML reader. Inspect the configuration and working directory before running anything. These are configuration hints. The tools never execute project scripts or verify runner availability.

For each visible policy, verify the endpoint, conditions and expiry. Unmapped routes, events and operations can offer a draft `implements` declaration. Replace the placeholder with a confirmed capability in a project `.contextvoyage.jsonl` file, review the change and refresh. Suggestions are limited to 20 visible contracts and never modify files. A missing mapping may exist outside the current grants.

[Open Team review](https://linson007.github.io/contextvoyage/dashboard.html?view=review) to inspect the Commerce example. The demo switcher lets you [follow the release](PRODUCTS.md#follow-one-commerce-release) into the Enterprise dashboard and portal. Draft editing and downloads are available locally.

When `init` finds a suitable handler or publisher, it prints a first review command. For the three-repository example, refresh the workspace after editing files and run either format.

```sh
contextvoyage team-review --workspace shop orders/src/pricing.py
contextvoyage team-review --workspace shop --json orders/src/pricing.py orders/api.py
```

In `contextvoyage web --workspace shop`, open **Team review**. **Local Changes** groups staged, unstaged and untracked files by active Git checkout. Select up to 100 files and choose **Build review draft**. Use **Reload Git status** after editing or staging files. For a clean checkout or a change already committed, use **Add paths manually** or **Find indexed files**. **Files → Review this change** starts a draft from one file. Workspaces without local Git checkouts also accept pasted paths.

To build a change across views, choose **Add to review** beside files, declarations, comparison results, policy evidence, API entries, incident callers or search hits. Use **Review selected** to copy up to 100 paths into the draft form. The selection stays in the current tab for that workspace until you clear it or reload. Clearing the selection leaves paths already copied to the form intact. The sidebar restores recent list filters. Use **Reset** to start over.

In **Files**, choose **Local Git changes** for indexed paths only. Open **Team review** to see unindexed changes as well. **Go to line** in file review uses retained source. Follow the ownership citation to check the matching rule where available.

After a refresh, **Who to involve** distinguishes previous, retained and new relationships. **Check for a move or removal** identifies a disappearing route or publisher. Try `contextvoyage team-review --workspace shop orders/api.py --json` after removing a publication. An unknown path can still have previous evidence. A parse failure alone produces no deletion claim.

![Team review showing Shipping and Warehouse as previous subscribers](consumer-review.png)

Removing `order.cancelled` in the [Commerce example](#run-the-disposable-example) shows **2 previous consumers · 0 current consumers**. Check `shipping/listener.py:1` and `warehouse/release.py:1` on the base, involve both owners and verify `orders/tests/test_cancel.py`. A second contract used by Warehouse gives another row for that service. The distinct total counts Warehouse once. Missing ownership is flagged even when historical contact details exist. The test list combines suggestions from both sides without running them. **Policy not checked** means this review did not evaluate an explicit business requirement.

The `consumer_comparison` fields `previous_count`, `current_count` and `union_count` count distinct visible service roots outside the selected services on each side and across the two. For a coordinated migration, inspect `selected_consumers.previous` and `selected_consumers.current` for participating services and their citations. For example, run `contextvoyage review --file orders/api.py --file shipping/listener.py --file warehouse/release.py --json` in Commerce. Both consumers can be in the change while the external count is zero. Rows preserve the contract, file, line, digest and owners for each revision. Counts reflect displayed evidence and can be partial. A null count means that side is unavailable. For each side in `incomplete_sides`, positive counts are lower bounds. A parser failure anywhere in the visible snapshot can hide a subscriber. Partial comparisons keep observed owners and citations and withhold the **New** and **Previous only** labels. Repair failed files and retry with a known base. Saved drafts and downloaded Markdown carry these labels. Reopen a base file from the dashboard only when the indexed content still matches the citation.

Check `workspace_coverage` at the last refresh. `source_repositories` identifies checkouts with supported source files, including tests. `contract_only` identifies checkouts with recognized declarations and no supported source. `metadata_only` includes checkouts containing only ownership or other non-contract files. `no_indexed_inputs` can indicate an empty checkout or excluded or unsupported inputs. Each list shows up to 100 names. Run `contextvoyage refresh --repo shipping` after correcting the selection or restoring missing source, then rerun `contextvoyage doctor`.

Traversal limits, additional unread result pages, omitted Git changes and known workspace coverage gaps can also leave consumer counts partial. Review the warning and narrow the selection or inspect further pages with `impact_summary` in a client that exposes it.

An unresolved publication can leave the current count unavailable. An unresolved subscription may hide another consumer of the reviewed topic. Check `unresolved_events` on either side before acting. A [payload key](ACCURACY.md#cross-language-event-contracts) change can leave both counts unchanged. Inspect `changes` for `changed_event_payload`. In **Payload key renamed** in the [Commerce review](https://linson007.github.io/contextvoyage/dashboard.html?view=review), open `shipping/listener.py:3` to see a read of the removed key. Compare the removed `parcel.zone` with the new `parcel.region` and review the literal type change on `parcel.weight`. Check both the subscription and the read against the proposed revision. Run the subscriber tests even when all links are retained.

Ordinary service citations show up to three examples. A path review with test suggestions can include up to 20 per service to cover distinct contracts, with up to 500 additional citations across the response. If the comparison is partial, check the other callers and omitted paths before classifying a consumer as new or removed.

**After upgrading**, refresh the intended scope once before editing. For indexed comparisons, the private baseline keeps one generation of up to 100 touched paths and 2,000 facts including settings and sampled evidence. A subsequent change can replace the baseline even when it touches another file. An older index, a different scope, a parser upgrade, a failed parse or an exhausted limit can leave `baseline_unavailable`. Use two pinned snapshots for missing history. A no-op refresh preserves a valid baseline. Restricted readers cannot request this private history.

Separately, a managed refresh examines up to 500 prior route and publication facts from changed files and retains up to 500 affected paths. Each report shows at most 20 missing contracts and 20 direct callers per contract. No-op refreshes preserve this information. Another edit to the same path replaces it. Reconfiguration, changed scope, a different active checkout or a parser rebuild can clear it. A moved endpoint can look like a removal. Compare the relevant Git revisions for a complete comparison of indexed changes. Historical details are unavailable to scoped readers and published graphs.

The file list comes from read-only local `git status`. The report starts from those paths in the last indexed snapshot. ContextVoyage follows dependency links, looks up owners and ranks test candidates, then formats the results as Markdown. This works without an LLM or an API key. **Who to involve** shows the owners and source citations for potentially affected services. Refresh the workspace to bring new files and edits into the analysis. A deleted file can still point to evidence in the previous index. Use **Compare branches** for a committed base/head comparison.

The private dashboard and `contextvoyage team-review --workspace shop orders/api.py` check the selected indexed files against disk when building a draft. A file can be changed in Git and still match the index. Modified, missing and unreadable files trigger warnings in the summary and Markdown. Select **Reindex and rebuild draft** to refresh the whole workspace. Deleted paths may then disappear from the index. Keep the old draft if you need that evidence. The CLI can refresh with `contextvoyage refresh --workspace shop`. Private Git reviews and indexed drafts also compare up to 200 unselected caller files cited by the review against the saved index. Inspect `consumer_comparison.caller_check` for changed paths and the number left unchecked. A stale citation preserves the contact for follow-up. Counts on affected sides use verified witnesses only. New, uncited and historical files can still differ. Shared and standalone indexes, MCP queries and `--allow` reads receive no disk check. Look for `impact.analysis.working_tree` in JSON and the index time in Markdown. A match verifies only the checked file contents at draft time. An unparsed file elsewhere can hide a subscriber and now appears in review gaps.

Check **Indexed file versions** for each checkout's capture time, branch, commit and file digest. Commit IDs describe the checkout at indexing time and can exclude uncommitted edits. Include these details in Markdown only when appropriate for the audience. Check skipped inputs and unresolved calls, choose **Edit draft**, and append a verification checklist or question for owners. **Copy Markdown** and **Download Markdown** use the current text.

### Compare saved reviews

Changing the file selection marks the displayed draft as covering the previous selection. A failed build leaves that draft available. When a successful rebuild would replace unsaved edits, the dashboard asks first. Download the draft or choose **Save in this browser** to keep up to five private drafts per workspace at this dashboard origin. Under **Review history**, select **Earlier save** and **Later save**, then choose **Compare saved reviews**.

The comparison covers paths, components, owners, tests, commands, contracts, policy evidence, citations, coverage and revisions. Inspect the saved Markdown side by side. Use **Reopen saved Markdown** to edit historical text.

Saving stores these private details in browser storage even when you edit the draft text. Clear saved reviews before sharing a browser profile. Older saves support only paths, components and text. Comparisons cover captured results and can omit sampled evidence. They cannot reconstruct either full graph. Saved text can be stale. Rebuild before relying on it. **Clear saved reviews** erases this browser history. Shared and public views cannot save drafts. In the Commerce demo, choose a sample file set and use **Preview draft**.

### Verify and edit the draft

Look for the handler in Orders and caller citations in Cart and Support. Verify field use in source before requesting a migration. Suggested tests are candidates. Run them separately. Inspect unknown paths, missing owners and unresolved calls even if traversal finished. The review only covers the selected index. A checkout omitted at setup can be invisible. Keep drafts private until you have checked the audience.

Check the four counts at the top of the summary. Local citations show a sample of evidence within the changed services. When no other service appears, **Reviewed files and same-service evidence** opens automatically. Check whether other checkouts were omitted. Review flags count distinct issues reported by the analysis, including unknown paths and removed contracts.

Expand **Choose citations and tests**, deselect irrelevant entries and choose **Regenerate from selection**. Coverage warnings and previous contracts stay in the draft. **Undo regeneration** restores the previous draft and its selection once. Leaving the review loses this history. Inspect the result before sharing. If your organization operates a shared portal, [compare the release baseline locally](ENTERPRISE.md#compare-a-local-change-with-the-shared-graph).

## Choose how teammates read the graph

- **Individual development** — Each developer runs the same folder selection against their own checkouts. Uncommitted edits stay local. Compare branch and commit selections with `contextvoyage worktrees list --workspace shop` when results differ.
- **One shared host** — An operator indexes trusted checkouts under a dedicated account and runs the [gateway](../GATEWAY.md) with folder grants. The operator can identify the managed SQLite path from `contextvoyage connect --workspace shop --print`. Give teammates the gateway relay configuration only. The direct MCP command and private dashboard have full index access, including searchable source. Use [signed identities](IDENTITY.md) if multiple readers share one OS account.

Before relying on the results, repeat a known change for each access group and check ownership, stale links, audit records and revocation. A restricted reader can get an empty result even when another team depends on the change. Treat impact as review assistance.
