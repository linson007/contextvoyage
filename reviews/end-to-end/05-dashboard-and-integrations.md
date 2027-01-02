# 05 · Dashboard, client and gateway review

**Assessment** — The shared Commerce UI and browser checks are strengths. The next improvement should help users recognize which data they are seeing when they switch from the browser to a terminal or agent.

| Surface | Checked behavior | Remaining risk and recommendation |
|---|---|---|
| Private dashboard | [Chrome suite](../../site/check-dashboard.cjs) passed including compiled GET with three citations, provider and job lists, organization indexing, team selection and both setup paths | Pin the source scope, indexing time and the current change mode next to actions. A private snapshot and a Git review can answer different questions. |
| Public Commerce | [Public suite](../../site/check.cjs) passed. Local workspace management, tool configuration, Git branch comparison and package inventory have explicit exclusions. The Enterprise sample adds freshness. | Keep the samples isolated and read-only. Explain each absent capability once at the relevant handoff to the local guide. |
| Portal | [Portal checks](../../site/check-portal.cjs) exercised authenticated paths with disposable identities. The public preview contains no authenticated backend. | Test operator workflows separately from reviewers. Keep revision pins, publication health and evidence access visible at export time. |
| VS Code | [Two Node tests](../../editors/vscode/extension.test.js) passed for literal active paths, workspace boundaries and staged mode. Installation is from source through the development host. | Test a packaged build in an actual extension host with spaces, multiple roots, remote folders and a missing CLI. Retain the documented local-only scope until verified. |
| Codex, Claude Code, Cursor | Disposable `connect CLIENT --both` completed for all three and status listed the clients. [Onboarding tests](../../tests/test_onboarding.py) cover project configuration conflicts, preservation and skill-only setup. | A configuration file or successful local probe does not establish a live client session. Add a per-client smoke checklist with version, tool listing, known citation, update, disconnect and rollback. |
| Gateway | [Gateway tests](../../tests/test_gateway.py) distinguish authorized tools, folder visibility, source access, freshness and audit. [Hub tests](../../tests/test_hub.py) also ran with PostgreSQL. | Make advertised capabilities explicit after applying grants. Rerun a previously permitted action after a grant change and display a safe recovery suggestion. |

## Consistency contract

For each interface expose the query kind, selected revision or generation, visibility boundary, source availability, coverage gaps and whether the disk was checked. Keep private local paths out of shared responses. The same authorized snapshot and query should agree on path, line and relationship. A differing result needs an explanation when the data or access differs.

The [tour checks](../../scripts/site_tour.py) already compare Explore, Review and references with Warehouse included and excluded. Extend this fixture with a newly created subscriber, removed publisher, a failed parse and stale baseline. Check JSON, Markdown, dashboard draft, MCP and portal independently. Use the summary mismatch in [the hybrid report](11-hybrid-indexing.md) as the first regression case.

## API usability

Stdio is the smallest supported local integration. The Unix gateway adds OS identity and optional federation. Remote Streamable HTTP needs separate policy and deployment. Use the [gateway examples](../../GATEWAY.md) for these distinct workflows. Keep private dashboard endpoints out of external integration guidance. Provide a minimal client recipe for initialize, tools/list, one permitted read, an expected-generation retry and a denied read. Test documented error categories on each transport. Include recovery for missing source retention separately from absent declarations.

The [stdio replay](evidence/stdio.json) verified 20 citations in each of Full and Compact. Four calls reached the first citation. Startup through discovery took 344 and 363 ms respectively on this host, with subsequent first-citation medians of 3.05 and 3.34 ms. This scripted workflow excludes model deliberation, network transport and human interaction.
