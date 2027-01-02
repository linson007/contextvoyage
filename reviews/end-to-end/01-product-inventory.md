# 01 · What ContextVoyage is good for

**Recommendation** — Lead with change review across repositories. “Which consumers would lose this event, who owns them, and which test should I run?” is a better adoption test than whether a graph contains a symbol. The [Commerce replay](evidence/agent_review.json) demonstrates why. After a deletion a current lookup can find no link. A before/after comparison can still identify the original two consumers, the two teams and a candidate test.

## How the system fits together

| Boundary | Inputs and behavior | Main implementation | Implication |
|---|---|---|---|
| Local Teams | Selected checkouts, Git changes, workspace state, retained source | [onboarding](../../contextvoyage/onboarding.py), [web](../../contextvoyage/web.py), [worktrees](../../contextvoyage/worktrees.py) | One developer can start without a daemon. Folder selection sets the local trust boundary. |
| Extraction | Filesystem or pinned Git inputs, optional grammars, compilers, SCIP, providers | [engine](../../contextvoyage/engine.py), [extractors](../../contextvoyage/extractors.py), [providers](../../architecture/PROVIDERS.md) | The same repository can yield different evidence with different switches. |
| Index | SQLite, typed edges, ownership, optional chunks, vectors and history | [developer reference](../../architecture/DEVELOPER.md), [publication](../../contextvoyage/publish_index.py) | Measure total disk, including copies and transient data. |
| Query and review | Bounded graph traversal, location search, Git comparison, tests and policies | [graph](../../contextvoyage/graph.py), [agent context](../../contextvoyage/agent_context.py), [review service](../../contextvoyage/review_service.py) | The revision, scope and type of evidence matter as much as the answer. |
| Interfaces | CLI, stdio MCP, local web, VS Code, gateway and portals | [CLI crosswalk](evidence/commands.md), [gateway](../../GATEWAY.md), [VS Code](../../editors/vscode/README.md) | Shared implementations reduce drift. Different access and disk checks remain intentional. |
| Organization | Teams, repository registry, ownership, Git workers and signed CI facts | [organization](../../architecture/ORGANIZATION.md), [hub](../../contextvoyage/hub.py), [deployments](../../architecture/DEPLOYMENTS.md) | Native management can run locally. Shared PostgreSQL stores publications, SQLite serves query replicas. Directory and review state have separate lifecycles. |
| Delivery | Python package, npm site, Compose, Helm, GitHub workflows | [packaging](../../pyproject.toml), [release](../../CONTRIBUTING.md), [site](../../site/build.mjs) | Changes to documentation can ship packages. Keep internal review evidence separate. |

## Product decisions

- **Keep** the independent local path, source citations, optional source retention for standalone analysis, revision comparison, explicit uncertainty and restricted gateway. These are useful even before an organization hires an operator.
- **Simplify** first use. Start with Explore for discovery, local review for edits and the published graph for organization impact. Move incident tools, providers and administration into task-specific help. Keep their invocation compatible.
- **Prioritize** consistency of evidence and private change review with missing checkouts. Make the product show exactly which view answered each question.
- **Defer** replacing SQLite, expanding into another language or adding a fifth default tool profile until storage attribution and representative errors support those investments.

## Inventory boundaries

[85 canonical parser paths](evidence/inventory.json) include four parents with 22 nested commands, leaving 81 terminal paths. Two aliases and eight package entry points are counted separately. The 45 MCP tools are exposed through the same primary CLI. Seven other entry point names include the short alias `ctxv` plus gateway, sync, web, hub, governance and PR tooling. The [full crosswalk](evidence/commands.md) assigns a navigation category to every action. No usage telemetry was available. These categories are hypotheses for user testing.

**Decision for the next release** — Fix the baseline summary before expanding adoption of review summaries. Keep the [shared pilot limits](../../architecture/READINESS.md) visible in product copy. See [P0 and P1](16-prioritized-roadmap.md).
