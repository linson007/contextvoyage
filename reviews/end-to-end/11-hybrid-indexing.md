# 11 · Central index and private developer changes

**Decision** — Keep a private local index and use the shared graph for authorized published evidence. First deliver a side-by-side comparison with explicit provenance. A merged organization graph can wait until the comparison is accurate. No developer needs an unrestricted replica to learn who used an existing public contract.

## Reproduced failure H1 · High priority

A developer has Orders and Shipping. Warehouse is in the authorized baseline but has no local checkout. Both Shipping and Warehouse receive the original event.

| Input to local team review | Top-level gaps | Summary gaps | State | Result |
|---|---|---|---|---|
| Both local pins equal the two expected pins | Empty | Empty | REVIEW | Control |
| Warehouse expected, missing locally | baseline_differences | Empty | REVIEW | Missing coverage omitted in summary |
| Orders revision different | baseline_differences | Empty | REVIEW | Revision mismatch omitted |
| Shipping local but unlisted | baseline_differences | Empty | REVIEW | Selection mismatch omitted |
| Orders edited, Warehouse missing | working_tree_changed and baseline_differences | working_tree_changed only | UNKNOWN | Second warning lost |
| All three present and matching | Empty | Empty | REVIEW | Both subscriber services present |

[Installed-wheel reproduction](evidence/journey.py) · [Observed outputs](evidence/journey.json)

`impact.complete` was true across these examples. That can be correct for a bounded local traversal. It must not be interpreted as complete release coverage. `REVIEW` requests human review. Release authorization remains separate. The defect is the inconsistent projection of baseline gaps to summary consumers. Markdown shows the top-level flags, so machine and human readers can arrive at different conclusions.

**Cause** — [engine.py](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/contextvoyage/engine.py#L1586) builds the report and then calls [compare_baseline](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/contextvoyage/change_report.py#L166). The builder has already called [decision](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/contextvoyage/review_service.py#L575) and copied limitations. The comparison appends a gap and the pin rows without recalculating these fields. The existing [test](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/tests/test_team_workflow.py#L143) verifies the top-level gap, pin statuses and Markdown but omits the nested fields.

**First implementation ticket** — Finalize the summary and snapshot limitations once, after optional baseline handling. Preserve existing limitations, deduplicate gaps and retain blocker precedence. Assert all three mismatch variants, combined dirty and mismatch, an already-blocked case and the matched controls. Keep JSON keys compatible. Document a scoped traversal separately from coverage. Until fixed, consumers must read the top-level gaps and pin rows, even if the summary looks clean.

## Independent signed publication experiment

[Probe](evidence/shared.py) · [Results](evidence/shared.json) · [Fixture](../../tests/test_enterprise_transfer.py)

Three Git repositories were indexed at their committed heads. A private developer copy had only two. The topic was renamed on disk before publication. The fixture intercepted transport, validated signed publications in process, asserted that full source was excluded, stored committed versions in a temporary local hub and built a fresh SQLite replica. The separate PostgreSQL hub tests exercise the other store backend.

| View | Services linked to Orders | Traversal complete | Warnings |
|---|---|---|---|
| Refreshed private copy after rename | None | Yes | None |
| Committed replica, full synthetic grant | Shipping, Warehouse | Yes | None |
| Committed replica, Orders and Shipping grant | Shipping | Yes | None |

This is expected isolation. A restricted user must not learn an excluded service name or count. The full-grant result explains the exposure that the changed private copy alone cannot recover. Signed publication excluded the private rename. The exported baseline contains version, environment and revision pins. It does not supply consumer edges.

## What developers can do now

1. In the private workspace inspect `ctxv doctor`, then run `ctxv review --mode compare --json` **before refreshing**. Capture the former contract and old owners. Use `--staged` if reviewing only the index staged in Git. Check unselected caller warnings.
2. In the authorized review portal inspect published impact for the original path and record the release environment, expected revisions, publication health and visible callers. Download the scoped baseline privately if allowed. Follow the [baseline guide](../../architecture/ENTERPRISE.md#compare-a-local-change-with-the-shared-graph).
3. After retaining the original evidence, refresh the private checkout when appropriate. Run `ctxv team-review --workspace "$PWD" --baseline /approved/location/baseline.json orders/api.py --json` using the actual approved path. Inspect both top-level gaps and each pin. The local report may still differ from the working tree.
4. Report two lists, “previously linked in the authorized release” and “observed in my local proposal”. Deduplicate by repository, revision, path, line and relation within each side. Never add their totals. Treat unavailable, unlisted, conflicting and stale evidence as unresolved. Do not send private diffs, new identifiers or unrestricted source to a shared endpoint.

## Proposed product behavior

| Phase | Data flow and controls | Release gate |
|---|---|---|
| 0 · Consistent summaries | Apply H1. Show local traversal scope and release coverage separately. | Same gap set across JSON summaries, draft display and Markdown. |
| 1 · Private comparison | Use an explicitly requested, authorized published evidence export or gateway read for an already published path. Attach issuer, scope, environment, captured time, expiry, publication identity and exact citations. Keep the old baseline format readable. Join locally to the private Git comparison. | No upload of local file contents, local-only paths, proposed names or patches. No new grant. Missing and unauthorized stay distinct internally without disclosing hidden data. |
| 2 · Change reconciliation | Map repository identities explicitly. Treat a local modification as a replacement of its own facts. Tombstone deletions, retain prior consumers in a separate section, and distinguish staged, working, untracked and committed states. | On synthetic full-visibility fixtures, match a fresh three-checkout rebuild. If replacement cannot be proved, mark unknown and show separate evidence. |
| 3 · Operated pilot | Pin service generation and publication digest through pagination. Recheck grants on each read. Detect moving heads, branch changes, publication lag and offline state. Keep audit references free of private proposal text. | Exercise concurrent refresh, revocation, stale data, offline mode, high fan-out and interrupted reads. Disable the combined presentation without losing local review. |

### Acceptance cases for a pilot

- Developer with one of three checkouts and a broad grant sees both prior consumers. Narrowing the grant removes unauthorized evidence without revealing hidden totals.
- A local rename affecting a single subscriber and a new untracked replacement reports old and new targets independently. A deletion without a replacement never revives the old publisher as current.
- Diverged local base, force-updated upstream branch, stale release or changed grant invalidates the comparison. No previously fetched result is presented as newly authorized.
- No connection means local-only results with an explicit timestamp. Previously exported files cannot be remotely revoked. For teams requiring immediate revocation, use online reads and prohibit offline export.
- Same-named repositories, nested worktrees and monorepo path owners require unambiguous identity mapping. Failed parsing means unknown. More consumers than fit on one page require continuation or an explicit lower bound.

**Non-goals for the first iteration** — Bidirectional graph synchronization, uploading private branches, globally writable replicas, executing a developer build in the hub or replacing the current database engine.
