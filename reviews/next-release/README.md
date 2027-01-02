# ContextVoyage v1.1.88 assessment

**95.8/100** on the original weighted review, following [90.1/100 on v1.1.85](../end-to-end/implementation/README.md) and [69.6/100 on v1.1.84](../end-to-end/15-scorecard.md). Developers can now see how a private Python event change would affect subscribers across a live, permission-scoped release, even when those repositories are absent from the laptop. Start with one group. Keep automatic approval and broad rollout on hold.

[Interactive review](review.html) · [Results and failures](results.md) · [Agent comparisons](agent-results.md) · [Editor example](editor.md) · [Decision rules](plan.md) · [Improvement plan](roadmap.md) · [Original review](../end-to-end/README.md)

Two candidates stopped before PyPI. The [v1.1.87 retest](results.md#kotlin-installation-retest) fixed the v1.1.86 compiler discovery failure. The [v1.1.88 build](results.md#release-workflow) gives the macOS runner time to complete all the checks after both v1.1.87 runs timed out. The original model decisions, timing comparisons and long load runs remain attributed to the build that produced them. Neither correction earns extra points.

## Who should use it

- **One developer** can [index two repositories](../../GUIDE.md#review-two-repositories) and check a known caller. Confirm the reported analysis mode before treating an empty answer as evidence. Keep the writable index local.
- **A small team** can select the same repositories, agree on an expected caller and an excluded folder, then let each developer refresh their own checkout. [Exact sites](../../architecture/AGENT_CONTEXT.md#check-exact-relationship-lines) help with a known event, function or database column. Keep native search available for discovery.
- **A team with a central index** can [compare a private proposal](../../architecture/ENTERPRISE.md#compare-live-topics-with-private-changes) with the published release. On Commerce, renaming the publisher in one checkout shows two, one or zero previous subscribers depending on the grant. The changed files stay local. Use an explicit published base for each branch. A stale or missing base leaves the local result separate.
- **A larger organization** should start with [one group and one release](roadmap.md#3-pilot-the-central-release-with-local-feature-branches). Approve the release metadata the client can retain. Measure busy periods, revocation and recovery on the actual service. Keep central sharing off where that disclosure is unacceptable. The directory and review service still use a single authoritative query replica.

Use this build for advisory review. Require the developer to check current files, permissions and tests. Hold automatic approval, automatic editing and an organization-wide mandate.

## Assessment using the original weights

| Dimension | Weight | 1.1.85 / 5 | 1.1.88 / 5 | Points | Why |
|---|---:|---:|---:|---:|---|
| Code intelligence | 18 | 4.5 | 5 | 18.0 | [Eight caller families](results.md#caller-accuracy) gave 168/168 required and zero prohibited links. All 1,008 independent runtime checks agreed. Five families need compiler setup. Dynamic and generated code need separate evidence. |
| Coding agents | 15 | 4 | 4.5 | 13.5 | [Explicit files in an editor](agent-results.md#explicit-path-matching) passed 180/180, tying a simpler rule on indexed lines. The model quoted 120/120 supplied replacements. The developer supplied the target and scope. [Autonomous discovery](agent-results.md#autonomous-repeat) still missed its goal. |
| Performance and storage | 12 | 4.5 | 5 | 12.0 | [Published replicas](results.md#final-publication-results) saved 28.6–42.3% of disk with all 54 warm comparisons within budget. Four new-reader cases missed. Both [100,000-file refresh](results.md#100000-file-refresh) medians met the original target, with large timing variation. Single edits were [4.3–4.4% faster than v1.1.85](results.md#direct-comparison-with-v1185). |
| Team scalability | 12 | 4.5 | 5 | 12.0 | [44 private comparisons](results.md#central-index-and-private-work) matched full authorized rebuilds across two registries. Both [dedicated workloads](results.md#dedicated-runs) passed with 265,100 requests. Earlier runs missed under contention. A production pilot remains necessary. |
| Onboarding | 10 | 4.5 | 4.5 | 9.0 | [First use](results.md#first-use) reached the caller from a clean environment. Human setup time and a newcomer's understanding of scope remain unknown. |
| CLI and MCP | 8 | 5 | 5 | 8.0 | [Two SDKs](results.md#command-and-client-compatibility) exercised the same four profiles. Installed CLI and MCP agreed on all 45 operations. There are still 63 commands, two aliases and 22 nested commands. |
| Access and governance | 8 | 4.5 | 4.5 | 7.2 | [Access checks](results.md#central-index-and-private-work) cover narrowed grants, revoked credentials and withheld audit failures. Operators still need approval for retained metadata and service objectives. |
| Dashboard | 5 | 4.5 | 4.5 | 4.5 | [Private and public browser checks](results.md#browser-and-editor-checks) cover scoped reviews, keyboard navigation, narrow screens and stale files. Real assistive technology testing remains open. |
| Docs and site | 5 | 5 | 5 | 5.0 | [Three browser engines](results.md#browser-and-editor-checks) exercised the site. Copied examples worked and the generated reference matched the schema. The macOS Firefox test needed a Linux fallback. |
| Engineering | 5 | 5 | 5 | 5.0 | [Independent installs](results.md#release-verification) and the [retest](results.md#kotlin-installation-retest) on Linux and macOS cover the Python floor, expanded suite, package contents, database restore and upgrades. |
| Positioning | 2 | 4 | 4 | 1.6 | The [earlier comparison](../end-to-end/implementation/results.md#first-answers-and-reuse) and [new experiments](agent-results.md) support specific use cases. They do not measure adoption, preference or willingness to pay. |

Each contribution is weight × grade ÷ 5. These are my engineering judgments about the documented workflows. The number reflects my assessment of this build. It cannot establish a success rate or serve as independent certification. I kept all eleven weights and the half-point scale. Only four dimensions could move up in the [review plan](plan.md). The [original assessment](../end-to-end/15-scorecard.md) defines 5 as independent validation across the intended deployment range. As in the last round, I count checks by separate compilers, runtimes, readers and clients for the specified modes. I ran them myself. They share synthetic inputs and one host.

**How sensitive is the result?** Keeping the previous coding agent grade gives **94.3/100**. Requiring outside review for every 5 and capping those grades at 4.5 gives **89.8/100**. The increase for agents applies only to an opt-in editor integration using the packaged review helper and a [reference callback in this checkout](editor.md#review-explicit-files-locally). A team evaluating autonomous discovery alone should use the prior grade. A failed access check, missing caller for a supported case or misleading comparison overrides any numerical assessment.

## Before upgrading

1. [Back up state and settings](../../GUIDE.md#upgrade-contextvoyage). Ordinary indexes and existing tool profiles stay compatible with v1.1.85. Upgrade readers and reload clients before enabling new options. [Compiled Kotlin](../../architecture/COMPILER.md#kotlin-jvm-calls) needs an upgraded reader. Rebuild without that option before reverting the package.
2. [Try compact publication](../../architecture/OPERATIONS.md#compact-a-read-only-replica) on a second read-only replica. Measure reader startup separately from repeated lookups. To reverse, republish without `--compact-words` and reconnect readers.
3. [Enable live topic comparison](../../architecture/DEPLOYMENTS.md#optional-live-topic-comparisons) separately from downloads. It requires both server approval and a distinct token scope. It covers up to 100 changed Python files against a complete visible set of static topic links, up to 2,000 sites and 1 MiB. Disable the option and remove the scope to return to local review.

## Verify the assessment

From a checkout of this tag, run the following with Python 3.13. Use the [benchmark instructions](../../CONTRIBUTING.md#check-a-local-release-candidate) to run the original experiments with their dependencies.

```sh
python3 -IS reviews/next-release/check.py --check-tree --at-least 95
python3 -IS reviews/next-release/test_selector.py
python3 -IS reviews/next-release/test_path_review.py
```

The first check uses Git and the Python standard library. It checks the [774 candidate inputs](evidence/inputs.json), the [eleven file changes for v1.1.87](evidence/release.json) and the [five file changes for v1.1.88](evidence/publication.json), recalculates the recorded comparisons, checks the limits on grade increases and adds the printed points. It reports failed studies even when the total clears the threshold. The optional minimum is inclusive. The checker cannot recreate the original model decisions, timings, human experience or operating environment.

Open `reviews/next-release/review.html` locally in a browser to change the grades and explore [private changes](review.html#branches), [agent results](review.html#trials), [storage](review.html#replicas) and [load](review.html#load). It uses embedded measurements and makes no network requests. With the [browser dependencies](../../CONTRIBUTING.md#publish-documentation) installed, run `node reviews/next-release/check-reader.cjs` to check the controls.

The [improvement plan](roadmap.md) keeps the original 20 items visible and gives owners, time estimates and stop conditions for the outstanding field work.
