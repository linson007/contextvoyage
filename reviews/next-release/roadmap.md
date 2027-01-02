# What to improve next

[Assessment](README.md) · [Measurements](results.md) · [Agent trials](agent-results.md) · [All 20 original items](../end-to-end/implementation/roadmap.md)

The following order is a recommendation for the next iteration. Effort estimates cover engineering time. Recruiting volunteers, gaining access to a client or cluster, and waiting for a representative load window can take longer. A team can run the first two tracks independently.

## 1. Prove the first session with real users

**Product and accessibility leads · two days plus recruitment · D2, U1, V1**

Start with [five newcomers](../end-to-end/implementation/pilot.md#1-five-newcomers) on the published site. Record installation failures, retries, time to a verified source line, help needed and whether each person understands the read scope. Keep all five attempts. Use the [private worksheet](../end-to-end/implementation/pilot.py).

- At least four of five people should verify their first citation within five minutes each. All five should explain the scope correctly. If a participant expects the tool profile to restrict local files, fix the opt-in prompt and repeat with a new group.
- Have a screen-reader user [open a citation and return to the review](../end-to-end/implementation/pilot.md#2-real-assistive-technology-and-editor). Check one phone, 200% zoom, a scoped-out consumer, a deletion, a parse error and an unsaved VS Code buffer. Treat a stale jump, keyboard trap or undisclosed gap as a blocker for that flow.
- Keep browser timings and virtual-reader checks separate from the human results. Change only the first step where the participant needed assistance before retesting.

## 2. Improve autonomous discovery

**Developer experience and evaluation leads · four to seven days per client · A1, A2, A3, M1**

Prioritize [finding the right target](agent-results.md#can-the-assistant-supply-the-target) before adding another tool. Start with the cases that chose the wrong SQL identifier, ignored an alias, confused a protected file with an absent target or reached beyond the repository.

1. A literal example after rejection [still left 19 errors](agent-results.md#rejected-requests). Test a picker that uses an actual authorized declaration, topic or qualified column. Count the search, any retry and the original task in the cost. Keep an open choice to abstain. Retest with requests that name no file or contain several plausible paths.
2. Run [the client pilot](../end-to-end/implementation/pilot.md#3-assisted-development-in-real-clients) with at least 20 new tasks per approved client. Freeze outcomes and negative controls before exposing the tasks. Include actual edits and tests, a reviewer unaware of the selected tool and a deterministic baseline. Report tool failures and cost by client and repository.
3. Preserve the native control in every comparison. Require at least ten percentage points more verified success or 20% fewer median total tokens without fewer correct tasks. Require no control or access regression. For the editor workflow keep the 80% floor and zero selections outside policy.

The [scope-first model](agent-results.md#choosing-scope-before-showing-paths) missed every subset. Test [local path matching](editor.md#review-explicit-files-locally) only when the developer states the target and scope. Include missing, duplicate and renamed paths. Reject ambiguous instructions and compare against a direct file picker. Require accurate change proposals on real tasks before extending the example.

Until those conditions hold, keep defaults unchanged. Make users confirm proposed edits against current files. Disable the selector on policy or snapshot drift. A source-free UI still needs the same read grants.

## 3. Pilot the central release with local feature branches

**Service owner and access administrator · four to seven days plus an observation window · H1, H2, H3, H4, O1, F1**

Use one release and one group with known owners. Preserve local indexes and back up private state. Start with online comparisons disabled. Review the [fields that leave the service](../../SECURITY.md#shared-release-reviews) with the data owner. An approved reader can retain the returned metadata, including topic tags. A grant change cannot erase a previously saved copy.

| Exercise | Expected result | Stop or reverse if |
|---|---|---|
| Broad, narrow and Orders-only grants | Two, one and zero previous consumers on the Commerce rename. Every returned line belongs to the current grant. | A path or count from another grant survives. |
| A developer commits in Orders and Shipping and then stages a different change | Each local base matches the published ancestor. Both revisions agree with a fresh rebuild for the same authorized set. | The tool mixes staged and working files, mutates the saved index or uploads an edit. |
| Another developer refreshes after a publication | Identical content can survive a routine sync until the earlier expiry. Changed pins, policy, site data or checkout identity withhold the whole comparison. | An old or unproven site is shown as current. |
| Rotate keys and grants, interrupt a sync and lose the audit destination | Reconcile identities and outcomes. Withhold answers on audit failure and count them separately. | A denied reader sees evidence or an expected decision cannot be explained. |
| Restore to a separate installation | Check repository digests, decisions, directory, audit and both an allowed and a denied read. Use the organization's own time and data-loss limits. | A mismatched publication, missing decision or stale replica is accepted. |

Use the [team worksheet](../end-to-end/implementation/pilot.md#check-the-teams-own-objectives) to predeclare service objectives. Include network and issuer latency, concurrent refresh, realistic grant sizes and the worst real fan-out. Measure a shared inference host separately from a dedicated query host. The [single-node rehearsal](results.md#kubernetes-rehearsal) took 70.96 seconds to observe a revocation and 89.27 seconds for query readiness to fail during a database outage. Include Secret propagation, probe thresholds and how the ingress handles existing connections in the service objective. Roll back by [disabling the topic option](../../architecture/DEPLOYMENTS.md#optional-live-topic-comparisons) and removing its extra scope. Preserve the local review. Leave offline downloads as a separate decision.

For non-Python proposals, dynamic routing, unresolved names or more than 2,000 sites, use separate evidence. The next extension should handle one further producer language end to end before broadening the claim. Require complete rebuild equality after renames, deletions, staged changes and independent branch commits. Never return a truncated set as a complete projection.

## 4. Test storage against each team's actual workload

**Storage engineer · two to four days · P1a, P1b, S1**

Choose one small working index, one large graph and one source-retaining replica. Begin with an independent destination and the same trusted input shards. [Publish both layouts](../../architecture/OPERATIONS.md#compact-a-read-only-replica). Measure disk at peak, bytes after compaction, publication time, initial authorization, repeated queries, grant changes and cold restarts. Compare every restricted result and a known negative.

- Prefer the smaller replica where whole-file savings reach 20% and p95 for each important query class stays within 10% of the regular layout. Count opening costs when the client creates a reader on each request.
- Keep the original for short-lived readers if preparation dominates. To roll back, republish without the flag and reconnect readers. Keep the previous generation until the new one passes the same checks.
- Leave writable indexes alone. Before changing them, require recovery from interrupted writes, reorderings, branch switches, removes and duplicate paths. Include empty refreshes and 1, 10 and 100-file edits. Check visible facts and citations against fresh databases.

## 5. Extend caller coverage without weakening exclusions

**Language maintainers · three to five days per family · L1, L2**

Build new fixtures from explicitly approved projects with packaged dependencies. Start with Kotlin receiver calls, overloads, Java interoperability and generated code. Record every unresolved site and its reason. Compare against the actual build and a held-out runtime trace, then repeat after a body change, a move and a delete. Include a nested grant that cannot see the destination. Keep the compiler optional and withhold unsupported results.

For a Kotlin rollback, [rebuild without compiler analysis](../../architecture/COMPILER.md#kotlin-jvm-calls) before reverting the reader. Verify the same known positive and negative under the intended mode. A silent syntax-only result cannot establish that no callers exist.

## Keep the existing release checks

**Release maintainer · every change · D1, Q1**

Run the [release checks](../../CONTRIBUTING.md#check-a-release) and both SDK comparisons. Keep the 65 entry spellings, 22 nested commands and four MCP profiles under review. Evaluate removals against client use and migration cost. Avoid changing a default to improve a menu-size metric. Confirm the generated reference, copied commands, search results, profile grants, upgrade and rollback on an installed package before publishing.
