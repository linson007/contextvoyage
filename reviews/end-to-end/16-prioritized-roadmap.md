# 16 · Improvement plan

This is the original plan for v1.1.84. See [implementation by item](implementation/roadmap.md) for the current status and [field validation](implementation/pilot.md) for the remaining decisions.

**Next change** — Correct baseline warnings in the review summary. Then make coverage and freshness explicit, and pilot a private comparison against authorized published evidence. Preserve local use, installed profiles, public inputs and existing indexes throughout the first milestone.

The priorities below are a recommended sequence. P0 blocks reliance on the affected workflow, P1 is the next adoption investment, and P2 needs evidence from the earlier gates. Estimates are person-days including focused tests and documentation. They are planning ranges for someone familiar with the codebase, excluding pilot recruitment and external approvals. Roles are proposed owners. No assignment, deployment or release is implied.

## First pull request · H1

**User story** — As a developer with only two of three authorized repositories, I need a summary that tells me my release baseline differs before I forward a review.

1. Add assertions beside [test_scoped_baseline](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/tests/test_team_workflow.py#L143) for missing, different and unlisted commits. Include a matched control, a dirty checkout, a prior blocker and a removal. Verify current failures before changing the implementation.
2. In [change_report.py](../../contextvoyage/change_report.py) move summary and snapshot projection into an idempotent finalization function. Ensure [engine.py](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/contextvoyage/engine.py#L1586) applies optional baseline comparison before the final result is returned. Preserve existing non-baseline callers. Avoid mutating the saved index.
3. Reuse [decision](https://github.com/linson007/contextvoyage/blob/6e363ea9faefbf9de9ca36b3206d633dd726783b/contextvoyage/review_service.py#L575). Preserve BLOCKED when a blocker exists. Otherwise a baseline mismatch should produce UNKNOWN. Preserve existing limitations and prevent duplicate flags. Keep `impact.complete` scoped to traversal.
4. Check both JSON and Markdown, document the finding in the user and [Enterprise](../../architecture/ENTERPRISE.md) guides, update the changelog and run the repository verification checklist. No database migration or schema removal is required.
5. Build the candidate wheel into an isolated environment. Run the commands below using the path to that installed executable. The second command should pass only after remediation.

```sh
python3 -m unittest tests.test_team_workflow tests.test_review_reliability tests.test_v1_contract
out=$(mktemp)
python3 reviews/end-to-end/evidence/journey.py "$(command -v contextvoyage)" > "$out"
python3 reviews/end-to-end/evidence/check_baseline.py --expect-fixed "$out"
```

The [current recorded example](evidence/journey.json) is a permanent pre-fix control. Keep its expected failure separate from new results. Roll back the projection change if matched outcomes, existing flags or blocker precedence regress. Until corrected, require readers to examine top-level gaps and baseline rows.

## Implementation backlog

### Milestone 1 · Make review results safe to interpret

| ID | Priority | Owner | Days | Needs | Deliverable and acceptance gate |
|---|---|---|---:|---|---|
| H1 | P0 | Review backend | 1–2 | — | [Finalize baseline results](11-hybrid-indexing.md). All five mismatch cases propagate the gap and both matched controls stay clean. Add a blocked control. |
| D1 | P1 | Docs and CI | 0.5–1 | — | [Repair both historical archive commands](02-website-and-documentation.md#broken-historical-replay-d1). Check referenced paths against pinned Git trees, run the synthetic comparison from a new directory and confirm both compiler locks exist. |
| F1 | P1 | Index and UX | 3–5 | H1 | [Separate coverage from traversal](07-accuracy-and-retrieval.md). Label checked citations, unscanned working files, unknown inventory, excluded scope and revision age consistently across CLI, MCP and dashboard. A newly added subscriber cannot be presented as a fully scanned working tree. Reveal no excluded names or counts. |
| U1 | P1 | Developer experience | 2–4 | — | [Add grouped help and recovery](04-cli-and-mcp.md). Keep all 65 spellings and nested paths. Show one runnable scoped retry for an unambiguous missing target, explain intentional client opt-out and retain ambiguity checks. |
| L1 | P1 | Language tooling | 3–5 | F1 | [Preflight analysis capability](06-language-support.md). Given every probe, distinguish syntax, enabled compiler, unresolved caller and unsupported receiver. Never infer complete Kotlin or C# call coverage from parsing alone. |

### Milestone 2 · Prove usefulness across workspaces

| ID | Priority | Owner | Days | Needs | Deliverable and acceptance gate |
|---|---|---|---:|---|---|
| H2 | P1 | Platform and access | 3–5 | H1, F1 | [Specify a versioned evidence exchange](11-hybrid-indexing.md). Keep current pin exports readable. Define repository identity, permitted published path, publication generation, scope, expiry, integrity and offline policy. Approve the exact allowed data flow before integration. |
| H3 | P1 | Review backend and UI | 6–10 | H2 | [Side-by-side local and shared report](11-hybrid-indexing.md). Broad reader sees two prior consumers, narrow reader only the allowed one, private proposal zero current links. Show old and new separately. No upload of private contents, proposed identifiers or uncommitted paths. Add moving-head, expired and disconnected tests. |
| A1 | P1 | Agent evaluation | 4–7 | U1 | [Complete the benchmark adapters](08-coding-agent-effectiveness.md) and capture real client runs. Freeze at least 20 unseen tasks, native baseline and all eight arms in separate workspaces. Report unsupported calls separately. Record final patch tests, citations, wall time and token totals. |
| A2 | P1 | Integrations | 3–5 | A1, F1 | [Align task-based setup](03-onboarding.md). Client-specific install, upgrade, scope check and removal for Codex, Claude Code and Cursor. Verify actual listing and known caller after reload. Keep existing selections. Promote a default only if paired results improve correctness or reduce total cost without reducing correctness. |
| D2 | P1 | Docs and design | 3–5 | U1, F1 | [Unify onboarding and comparison copy](02-website-and-documentation.md). Demonstrate deleted publisher and scope in one visible example. Add search checks for four difficult intents. Four of five first-time testers reach a correct citation within five minutes and all identify client scope. |
| P1a | P1 | Index performance | 4–7 | — | [Instrument refresh](09-performance-and-storage.md). Measure scan, hashing, extraction, join families, publish and peak temporary bytes. Compare 1, 10 and 100 edits against a fresh build on stable hardware. Keep event, deletion, comment and cross-file controls. |
| P1b | P1 | Index performance | 6–10 | P1a, F1 | Prototype narrower invalidation with safe full fallback. Reduce same-host median single-edit time by at least 50% on the 100k fixture over five paired runs. Require equal visible edges, citations and removals after edits, renames, path switches and toolchain changes. |
| O1 | P1 | Platform operations | 4–7 | H2 | [Rehearse a shared service](12-security-and-governance.md). Verify rotation, revocation, audit unavailability, failed publication, old replica, backup and restore under the pilot team's required recovery objectives. Reconcile every action and require zero unauthorized results. |

### Milestone 3 · Invest only after evidence

| ID | Priority | Owner | Days | Needs | Deliverable and acceptance gate |
|---|---|---|---:|---|---|
| S1 | P2 | Storage | 5–8 | P1a | [Try dictionary-encoded search in a shadow database](09-performance-and-storage.md). Require at least 20% whole-index savings on two representative workloads, ≤10% p95 degradation for each query class and identical scoped and unscoped results. Reject migration on any correctness loss. |
| L2 | P2 | Language tooling | 5–9 | L1 | Add ordinary-class C# static calls only when a unique non-shadowed target is provable. Freeze 20 positive and 20 negative cases and one separate holdout. Require no new control links. Scope Kotlin typed analysis separately against demonstrated demand. |
| A3 | P2 | Agent integration | 3–5 | A1, O1 | [Test repeated-response suppression](08-coding-agent-effectiveness.md) in a stateful opt-in client. Save ≥30% repeated retrieval tokens on a multi-step set while retaining exact evidence. Invalidate on edits, changed grants, changed generation or retention mode. |
| V1 | P2 | UX and editor | 3–6 | D2 | [Improve task continuity](05-dashboard-and-integrations.md). Open one citation from a phone replay and one from a real editor host. Test zoom, keyboard, screen reader, staged multi-root project and missing executable. Maintain Commerce isolation. |
| H4 | P2 | Platform architecture | 8–15 | H3, P1b, O1 | [Private overlay feasibility pilot](11-hybrid-indexing.md). Changed facts replace only proven identities. Deletions preserve prior references. Equal full-checkout evidence on supported fixtures. Ambiguous or stale comparison falls back to separate views. |
| Q1 | P2 | Maintainers | 3–6 | H1, U1 | [Separate CLI construction from execution](13-engineering-and-reliability.md). Compare command tree, documented flags, schema, default output and exit behavior before and after. Preserve v1 compatibility. |
| M1 | P2 | Product research | 3–6 | A1, D2 | [Run a blind competitive study](14-competitive-analysis.md). Publish versions, source pins, all failures, cost and per-task denominators. Keep repaired replays separate. Update positioning only where outcomes hold. |

## Planning envelope

The 20 tickets include one P0 (1–2 person-days), twelve P1 items (41.5–71 person-days) and seven conditional P2 items (30–55 person-days). The first milestone totals 9.5–17 person-days. Avoid budgeting the entire list as a single release. Re-estimate after H1 and the first five onboarding sessions. Costs exclude production infrastructure, time waiting on external approvals and model service fees.

## Sequencing and decisions

- **First sprint** — Start H1, D1 and U1. Collect P1a measurements independently. Then finalize F1 before changing setup language. If only one engineer is available, complete in that order, deferring P1a until after F1.
- **Second milestone** — Run H2 with a service owner and a reviewer. Start H3 only with an approved privacy model. A1 and the user sessions can proceed independently. Test P1b against the old fixture on the same host.
- **Pilot exit** — Require H3, O1, the adoption test and known coverage for the pilot's languages. Keep comparisons advisory. Choose between S1, L2 and H4 according to the largest measured user cost. Avoid a simultaneous schema and overlay rollout.
- **Release discipline** — For every implementation change follow [AGENTS.md](../../AGENTS.md) and [CONTRIBUTING.md](../../CONTRIBUTING.md). Update affected guides, generated-reference inputs and tests together. Use the unchanged baseline as a comparison. For a future physical index change, prototype a disposable rebuild, retain the old index, verify reader compatibility, document migration and switch back on failure. No index or chart version change follows from this review.

## Suggested outcome targets

The targets below are proposed decision thresholds. Establish the unobserved baselines before treating them as commitments.

| Outcome | Initial evidence | Recheck |
|---|---|---|
| Consistent summaries | 5/5 mismatch records omit the baseline flag from summary | 0 omissions, with no new false warnings in matched controls |
| First useful answer | 2.95 and 3.12 seconds scripted after install | ≥4/5 newcomers within five minutes from homepage |
| Missing scope | Private 0, full shared 2, scoped shared 1 | All three correctly labeled in one permitted workflow |
| Agent utility | Local classification only | At least a 10 percentage point improvement in verified task success **or** 20% lower median total tokens without reduced success. Report uncertainty and extend the sample if inconclusive. |
| Refresh cost | See [100k evidence](09-performance-and-storage.md) | ≥50% lower single-edit median, unchanged correctness |
| Storage | 62.7% reduction on one isolated packed table pair | ≥20% whole-index saving, two representative datasets, ≤10% read penalty |
| Access and recovery | 275 expected denials in repeated local test | Zero unauthorized results, complete audit reconciliation, pilot-specific freshness and recovery targets achieved |
