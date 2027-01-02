# 14 · When to choose ContextVoyage

**Recommendation** — Sell the ability to verify a proposed change across code, events, database contracts and file handoffs. For a small self-contained edit, start with native tools. For organization-wide search or narrative onboarding, evaluate whether an existing platform already satisfies the task. Keep extraction quality and setup cost visible alongside tool counts.

## Direct comparison on this checkout

The [paired benchmark](evidence/paired.json) ran the pinned seven synthetic questions with identical required source lines. The script scores text shown. Model use and patch outcomes require separate testing. A citation without the required text receives separate credit.

| Configuration | Complete questions | Lines shown | Median returned tokens |
|---|---:|---:|---:|
| Historical 1.1.68 Compact after 12 additional reads | 4/7 | 10/15 | 933 including reads |
| Historical 1.1.68 planned after 13 additional reads | 5/7 | 11/15 | 1,101 including reads |
| 1.1.84 Explore with grammars | 3/7 | 11/15 | 591 |
| 1.1.84 Explore plus relevant helpers | 7/7 | 15/15 | 607 |
| [CodeGraph](https://github.com/colbymchenry/codegraph) 1.6.7 Explore | 5/7 | 12/15 | 214 |

In this run CodeGraph missed one line in the TypeScript re-export path and both subscriber lines. Its median answer was about one third the size of compiler-assisted Explore. The separate [contract replay](evidence/paired-review.json) found the four labeled references for the old event, column and export both before and after editing in ContextVoyage. CodeGraph's first answers showed none of those four in either snapshot. Neither included the designated decoy lines. This comparison uses a scenario built around ContextVoyage capabilities. Other tools, repeated searches and hand-tuned commands can give different results.

## Evidence against overgeneralizing

The earlier [18-question public cross-file comparison](../../architecture/CODEGRAPH.md#cross-file-challenge) reported 10 complete for ContextVoyage with helpers, four without and nine for CodeGraph. That is a one-question lead with helpers on a small selected set. It was not newly collected in this review. The [historical FastAPI comparison](../../architecture/ACCURACY.md#fastapi-call-comparison) found the same 23 of 23 chosen sites in ContextVoyage and Repowise. [FluentValidation](../../architecture/ACCURACY.md#fluentvalidation-call-comparison) moved from zero to ten of 13 after development. A repaired replay should not be described as an independent first run.

Only CodeGraph and the local model comparisons were executed for this assessment. The sources below identify alternatives and comparison tasks, without claiming relative performance or feature absence. Public references checked 1 January 2027.

| Alternative | What to compare | Task for a fair follow-up |
|---|---|---|
| [Codex](https://developers.openai.com/codex/cli/features/), [Claude Code](https://code.claude.com/docs/en/overview), [Cursor](https://cursor.com/blog/semsearch) | Native repository exploration, semantic search and editing | Same model where possible, same seed checkout, time budget and hidden tests. Compare end-to-end outcome with and without the integration. |
| [ripgrep](https://github.com/BurntSushi/ripgrep) and [LSP](https://microsoft.github.io/language-server-protocol/) | Fast text matches and language-aware navigation | Allow iterative search and editor references. Measure alias, overload and newly created file cases. |
| [CodeGraph](https://github.com/colbymchenry/codegraph), [GitNexus](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/mcp-reference.md) and [Repowise](https://pypi.org/project/repowise/) | Graph discovery, MCP and review workflows | Freeze ordinary single-repo changes and event-driven multi-repo changes separately. Include indexing and refresh in the cost comparison. |
| [Sourcegraph Code Search](https://sourcegraph.com/docs/code-search) and [Zoekt](https://github.com/sourcegraph/zoekt) | Broad indexed search and repository discovery | Search a large granted corpus, repeat after a branch update, then verify contract impact using all available tools. Compare operator effort and hardware separately. |
| [DeepWiki](https://docs.devin.ai/work-with-devin/deepwiki) | Generated architecture narratives and linked explanations | Ask a newcomer to describe a service, identify the exact old consumer and verify its revision. Grade comprehension separately from evidence retrieval. |
| [Aider repository map](https://aider.chat/docs/repomap.html), [RepoMapper](https://github.com/pdavis68/RepoMapper/) and [Repomix](https://repomix.com/guide/) | Compact structural orientation or a packaged code context | Fix a prompt budget and evaluate small repositories where reading the full source is affordable, then repeat with many irrelevant modules. |

## Positioning and investment

- **Lead** with a two-revision, owner-linked contract review. Show both what changed and which consumers still reference the old contract.
- **Integrate** with native search, compiler navigation and existing organization indexes. Keep an escape path to raw evidence for ambiguity.
- **Avoid** universal “better than” copy, an unsupported token-saving claim and enterprise sizing based on synthetic users alone.
- **Revisit** site copy only after a blind second cohort. Freeze task labels, include competitor-favorable tasks, keep failed runs, use realistic tool retries and publish per-task results. Repeat with the same access, source retention and supported compilers.
