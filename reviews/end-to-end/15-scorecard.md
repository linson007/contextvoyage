# 15 · Decision scorecard

This scorecard applies to the original v1.1.84 checkout. See the [candidate scorecard](implementation/README.md#assessment-using-the-original-weights) for the same dimensions after implementation.

**Overall judgment — 70/100 rounded.** The underlying weighted score is 69.6. The score reflects suitability across the entire proposed scope, including operated enterprise installations. Test results and measured outcomes are listed separately.

| Dimension | Weight | Grade / 5 | Points | Confidence | Most important evidence |
|---|---:|---:|---:|---|---|
| [Code intelligence](07-accuracy-and-retrieval.md) | 18 | 3.5 | 12.6 | Medium | Strong contract examples and controls. Compiler dependence and missed C# and Kotlin callers. |
| [Coding agents](08-coding-agent-effectiveness.md) | 15 | 3 | 9.0 | Medium-low | Controlled local model and replay evidence. No independent production-client outcome study. |
| [Performance and storage](09-performance-and-storage.md) | 12 | 3 | 7.2 | Medium | Fast bounded queries, expensive whole-tree refresh and repeated word storage. |
| [Team scalability](10-team-and-enterprise-fit.md) | 12 | 3 | 7.2 | Medium | Signed hub and scoped reads work. Private proposal and remote callers require separate views. |
| [Onboarding](03-onboarding.md) | 10 | 4 | 8.0 | Medium | Fast scripted sample. Human choice and optional dependency friction remain. |
| [CLI and MCP](04-cli-and-mcp.md) | 8 | 3.5 | 5.6 | High for inventory | Strong reusable registry. 65 top-level names and differing profile defaults. |
| [Access and governance](12-security-and-governance.md) | 8 | 4 | 6.4 | Medium | Functional isolation and revocation evidence. Real organizational controls unverified. |
| [Dashboard](05-dashboard-and-integrations.md) | 5 | 4 | 4.0 | Medium | Chrome checks and public parity. Limited user and accessibility testing. |
| [Docs and site](02-website-and-documentation.md) | 5 | 4 | 4.0 | High for parity | Generated references and deployment agree. Broken historical reproduction and long setup. |
| [Engineering](13-engineering-and-reliability.md) | 5 | 4 | 4.0 | Medium-high | Expanded suite, packaging and release automation. Summary consistency gap. |
| [Positioning](14-competitive-analysis.md) | 2 | 4 | 1.6 | Medium-low | Differentiated cross-contract example. Limited independent adoption evidence. |
| **Total** | **100** | | **69.6** | | |

Each row contributes weight × grade ÷ 5. A grade of 0 means absent, 1 experimental, 2 narrow useful subset, 3 viable with significant constraints, 4 strong tested workflow with remaining gaps, 5 independently validated across the intended deployment range. Half points express a mixed judgment. Confidence describes evidence strength and has no numerical weight.

## Decisions that override the score

| Workflow | Decision now | Condition for broader use |
|---|---|---|
| Individual and trusted small team | Adopt for advisory discovery and change review | Verify a known caller and excluded scope, check freshness before decisions |
| Cross-team review | Run a scoped pilot | Confirm expected coverage, reconcile old and new evidence, address H1 before relying on summaries |
| Automatic blocking or approval from a summary | Hold | Baseline, revision, scope and parse gaps must propagate consistently. Validate actual CI gate separately. |
| Transparent private overlay | Design and prototype | Pass the two-grant and branch-drift tests in [the hybrid plan](11-hybrid-indexing.md) |
| Organization-wide mandatory deployment | Hold | Demonstrate representative load, user outcomes, policy changes, backup recovery and operational ownership |

Do not try to raise a grade by adding tools or increasing test count. Rerun the same measurements, add new held-out cases, record changes in task outcomes and explain any change in reviewer judgment. The [roadmap](16-prioritized-roadmap.md) gives the next checkpoints.
