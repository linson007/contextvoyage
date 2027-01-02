# 00 · Executive summary

This is the original review of v1.1.84. The [candidate assessment](implementation/README.md) covers the subsequent changes, including the [baseline summary correction](implementation/results.md#release-evidence-and-a-private-branch).

**Adopt ContextVoyage for advisory local change review. Pilot it across teams. Fix the baseline summary before using it for release decisions.** The project is strongest when a change crosses repository boundaries and the original link disappears. The [weighted assessment](15-scorecard.md) is **70/100**. It reflects engineering judgment across 24 areas.

## The most important result

Orders renamed an event in a private checkout. The developer's refreshed graph showed zero linked consumers. The approved shared release showed Shipping and Warehouse. A narrower grant showed Shipping alone. All three traversals were complete within their respective data. [The signed replay](evidence/shared.json) verified that the private edit remained local.

In a separate [installed CLI test](evidence/journey.json), the team review correctly identified Warehouse as unavailable locally. Its summary dropped the warning and stayed in REVIEW. The same omission occurred with divergent and unlisted revisions. This matters to agents and CI consumers that read only summary fields. It does not establish that every release gate approves the change.

**Start with [H1](16-prioritized-roadmap.md#first-pull-request--h1).** The reproduction and post-fix check are ready. The estimated effort is 1–2 engineering days. Until then inspect top-level gaps, revision rows and checked scope. Preserve prior evidence before refreshing after a deletion.

## What to keep and what to improve

| Finding | Decision |
|---|---|
| [Onboarding](03-onboarding.md) took 2.95 and 3.12 seconds across four scripted commands after installation. A known subscriber was cited. | Keep the disposable sample. Test the full first-use journey with people, including package choice and client reload. |
| [CLI and MCP](04-cli-and-mcp.md) expose 65 top-level spellings, 45 tools in Full and one in Explore. | Group help by task, preserve stable command names and choose profiles deliberately. |
| [Language probes](06-language-support.md) located eight declarations. Two original caller examples linked with compilers off, six with applicable helpers. | Show effective resolution capability before a user interprets an empty result. Prioritize C# and Kotlin uncertainty. |
| [Agent evidence](08-coding-agent-effectiveness.md) helped with aliases and indirect tests. Full source was cheaper on a tiny fixture. | Run paired end-to-end client tasks before making token-saving claims. |
| [Storage](09-performance-and-storage.md) is dominated in part by repeated search strings. A single edit still requires substantial workspace work. | Profile scanning and link resolution first. Test dictionary encoding in shadow databases before considering a migration. |
| [Release checks](13-engineering-and-reliability.md) found all 51 live HTML files and all 175 published wheel entries matched the clean build. | Keep the build checks. Correct the historical benchmark paths they missed. |
| [Operations](10-team-and-enterprise-fit.md) verified 2,750 gateway requests including 275 expected denials across repeated rounds. | Keep a bounded shared pilot until the organization demonstrates its own load, recovery and policy objectives. |

## First three decisions

1. **Correct the summary and repair the historical replay instructions.** Both are reproduced, isolated and inexpensive relative to architectural work.
2. **Expose coverage, analysis mode and freshness across surfaces.** A verified citation does not detect an unindexed new file. A matched commit does not establish that the working tree is unchanged.
3. **Deliver a private, side-by-side comparison.** Join approved prior evidence to the local diff without sending private proposal content. Invest in a unified overlay only after visibility, branch drift, moves, deletion and revocation cases pass.

The [implementation plan](16-prioritized-roadmap.md) contains 20 work items with owners, estimates, prerequisites and acceptance tests. The [evidence runbook](evidence/README.md) separates fresh measurements from historical comparisons. No application, configuration, site source, index format or release was changed.
