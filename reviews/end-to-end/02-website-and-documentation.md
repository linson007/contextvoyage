# 02 · Website and documentation

**Assessment** — The generated site is unusually well connected to runnable examples. The greatest friction is choosing a workflow when the same concept, such as “review,” has different source and revision semantics.

## What was checked

- Local documentation checker verified 2,064 references and tool input names. The build generated 51 pages, 847 search entries and 45 tools. The [browser suite](../../site/check.cjs) reported 15 diagrams and no problems. It exercises navigation, search, pinned links, responsive layouts, playground modes, read-only samples and API request restrictions.
- [Independent measurements](evidence/layout.jsonl) covered the homepage, playground, user guide, tools, Teams dashboard, Enterprise dashboard, review portal and setup at 1366×810 and 390×844. All 16 outer documents had one H1, zero horizontal excess, zero missing image alt attributes and no links without text, an accessible label or an image with alt. These checks leave label quality for human review. Embedded views have separate repository tests.
- Visual inspection of the homepage at both widths and phone playground and Teams dashboard showed usable primary actions. The phone playground fits all nine task buttons before the terminal, leaving little room for the first result. The Teams preview has product tabs, an example link and a view selector before its first metrics. Test a direct jump to the first citation. Keep “Read-only sample” visible.
- The homepage names the category clearly and offers two relevant actions. The first screen does not show a concrete answer or the distinction between a saved graph and a change comparison. Show a compact example immediately after the actions. Suggested copy follows.

> Removing the Orders publisher? Shipping and Warehouse subscribed before the edit. Compare both revisions to see the source lines and owners. Check which repositories are included.

## Content audit

| Surface | Strength | Change to make |
|---|---|---|
| [README](../../README.md), 1,166 whitespace-delimited words | Working disposable example and local privacy warning | Put the sample before requesting access to real code. Add an immediate clean-up link and a one-line explanation of missing checkouts. |
| [Guide](../../GUIDE.md), 17,267 words and 25 level-two sections | Deep task coverage, generated schema references | Add a one-screen chooser for saved lookup, working edits, staged diff, committed branches and shared releases. Link into the existing detailed material. |
| [Agent setup](../../setup.md), 4,065 words | Explicit trust, scope and upgrade controls | Put the three primary use cases and profile selection first. Setup recommends Review for an unspecified task, README leads with Explore and plain serve exposes Full. Explain all three. |
| [Security](../../SECURITY.md) and [gateway](../../GATEWAY.md) | Strong distinction between local and granted reads | Bring the relevant warning to the connect flow. Show how to remove a skill, an MCP entry and the index separately. |
| [Architecture](../../architecture/README.md) and [updates](../../CHANGELOG.md) | Detailed limitations and historical evidence | Show “current behavior” beside dated results. Keep benchmark restrictions, older results and current counts separate. |
| Search, comparisons and demos | Search supports tool arguments and guide headings. Public samples use synthetic data. | Add query tests for “my branch with central index”, “missing consumer”, “wrong workspace”, “Kotlin callers”. Show the date and evaluated version next to each competitor result. |

The build intentionally keeps the legacy spelling `sourcegraphcomparision.html` unlisted and noindexed. Preserve existing URLs if renamed. The deployment and product comparison pages should explain that “hybrid” currently means signed publishing. See [the measured distinction](11-hybrid-indexing.md).

## Acceptance checks

Use five first-time participants for a directional test. Starting at the homepage, at least four should reach the sample, identify both former subscribers, then explain why excluding Warehouse changes the result without help. Record median and slowest time, wrong turns and abandoned tasks. Repeat at phone width with keyboard-only navigation, zoom and a screen reader. Check canonical URLs, metadata, indexability, sample CSP and cited links on a preview build. Do not infer conversion, ranking or accessibility conformance from a passing build. No production analytics or assistive technology session was available. The [read-only deployment comparison](evidence/published.json) verified all 51 live HTML files against the local build byte for byte on 1 January 2027. The browser interactions ran locally. Live JavaScript, fonts, screenshots, cache headers and network performance were outside that HTML comparison.


## Broken historical replay D1

[The CodeGraph instructions](../../architecture/CODEGRAPH.md#reproduce-the-study) use the current package name when archiving two earlier commits. Both tree listings contain `depvoyage`. The documented first archive failed with “pathspec ... did not match any files”. The [benchmark](../../benchmarks/benchmark_explore.py) already detects the historical module. Correct the two archive paths and both compiler working directories. Run npm inside each directory to avoid a symlinked temporary prefix on macOS. The [reproduction steps](evidence/README.md) worked with the first historical checkout. Add an offline test that uses `git cat-file -e` to confirm referenced historical paths in a full checkout.
