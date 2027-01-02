# 10 · Who should adopt it?

**Recommendation** — Choose by ownership, checkout coverage and trust boundaries before headcount. A small agency with unrelated clients needs stronger separation than a larger team sharing one repository. All headcounts below illustrate adoption scenarios. Capacity requires separate validation.

| User or team | Start here | What must be true before expanding |
|---|---|---|
| Solo developer, 1–5 repositories | Local Teams, one scoped workspace, Explore or CLI skill | Verify a known call and one deletion. Compare against ordinary file search before paying maintenance cost. |
| Consultant | Separate roots, workspace names, client configuration and retention per customer | Use distinct OS identities or environments where required. Verify the selected root, backups, reports and client history before switching. |
| Startup, 2–10 people | Teams per developer with portable selection and a shared set of test questions | Onboard a second laptop without copying a private database. Keep contracts and expected repositories explicit. |
| Growing team, 10–50 | Shared conventions, CODEOWNERS, pinned CI comparison, optional single-host gateway | Assign a person to refresh, monitor and restore the index. Measure actual missed callers. |
| Multi-team organization, 50–250 | Native Enterprise pilot for directory and ownership, private developer workspaces | Resolve ownership collisions and unassigned paths. Ensure a local summary cannot be mistaken for organization-wide approval. |
| Large enterprise, 250–2,000 | Dedicated publishers, shared PostgreSQL hub and granted SQLite query replicas, separate local review | Pilot one business flow. Measure concurrent workload, publication lag, rollback, user revocation and stale replica behavior. |
| Very large enterprise, 2,000+ | Bounded domains with an identified operator and per-domain SLOs | No organization-wide promise on present evidence. Require representative data volume, region failover, capacity and independent tenant isolation reviews. |
| Regulated or disconnected | Approved local install, pre-provisioned dependencies, minimum source retention | Review stored evidence, outbound agent policy, backups and deletion. Offline access requires its own approval and expiry controls. No compliance certification is implied. |
| Open source | Reproducible sample and CI artifacts based on public revisions | Avoid committing local editor state, databases, source copies or machine-specific paths. Verify contribution setup on a clean host. |

## Repository shape changes the answer

| Shape | Recommended handling | Acceptance scenario |
|---|---|---|
| Monorepo | Delineate teams by path. Choose compiler scope based on the narrowest grant. | Confirm a known cross-module link and the narrower view independently. |
| Many services | Group by business flow and publish a revision per service. | Remove a topic and verify former consumers in another repository. |
| Shared library | Pair version declarations with exact symbol evidence where available. | Two versions in use. Identify callers of the selected version and label alternatives. |
| Polyglot or legacy | Inventory grammars, build groups, code generation, schemas, batch files and missing adapters. | Follow a route to a database or export and identify the point where evidence stops. |
| Overlapping ownership | Separate primary team, contributors, CODEOWNERS and access grants. | A contributor receives credit without gaining unrelated repository access. |
| Partial checkout or worktrees | Keep current selection explicit. Compare a local change and a scoped shared snapshot separately. | Switch worktrees, delete a contract and retain prior citations. Use [the hybrid test](11-hybrid-indexing.md). |

## Measured load and operations

A [real Unix gateway benchmark](../../benchmarks/benchmark_team.py) used one OS user, 550 synthetic signed subjects, 55 teams, 32 concurrent clients and 16 handlers. Each round shifted team assignments and denied every tenth subject. It checked outcomes against audit totals.

| Workload | Rounds | Verified | Expected denials | Round p95 range | Worst p99 |
|---|---:|---:|---:|---:|---:|
| [Mixed](evidence/load-mixed.jsonl) | 3 | 1,650 | 165 | 770–828 ms | 962 ms |
| [Explore](evidence/load-explore.jsonl) | 2 | 1,100 | 110 | 1,141–1,144 ms | 1,191 ms |

The initial [mixed](evidence/first-mixed.jsonl) and [Explore](evidence/first-explore.jsonl) runs each finished only one round because a round exceeded the requested three seconds. They are excluded from the repeated-run table. These figures measure a local socket and tiny files under concurrent host load. They exclude time waiting for a client thread. They do not demonstrate 550 concurrent developers, remote identity latency or multi-region operation.

## Deployment choice

- **Local only** works today. Each developer owns compute, disk and recovery. A portable selection helps align coverage without copying indexes.
- **Shared only** works for published snapshot questions with a gateway and policy. It cannot see an uncommitted edit on a laptop.
- **Local replica** means a managed query replica in this design. A private Git index seeded with a base is a separate facility. Giving a raw shared SQLite file to a developer can invalidate the intended access model.
- **Hybrid publishing** is supported. A unified private overlay needs the [additional work](11-hybrid-indexing.md) below.
- **Federation** of identity is distinct from merging independent graphs. No transparent multi-hub join was demonstrated. Prefer one approved scope per request until provenance and policy composition are explicit.
- **CI publication** is appropriate for durable release evidence. Verify signed bundle revision, expected repository set, decision state and publication freshness. Start advisory.
- **Offline** local analysis can continue for approved local data. A saved scoped baseline may be old. Do not label it current.

## Cost worksheet for a pilot

Measure active developers × local index bytes × retained copies, plus the hub's retained publication history, replica count × replica size, backups and peak temporary disk during rebuild. Measure changed bundle bytes × publication rate × number of receiving replicas. Track indexing CPU minutes, engineering support hours, and per-task model input and output tokens. Compare with developer time saved on independently verified tasks. Use actual hosting rates and the team's data classification. No price or fleet extrapolation is supported by the local runs.
