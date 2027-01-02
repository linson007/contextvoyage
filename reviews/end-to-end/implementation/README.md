# ContextVoyage after implementation

**90.1/100** in the local reassessment, up from **69.6/100** on v1.1.84. The strongest reason to use this build is that a developer can check a private change against callers from a shared release without uploading the change. Start with advisory reviews. Keep organization-wide rollout and automated release decisions on hold.

[All 20 items](roadmap.md) · [Measurements and failures](results.md) · [Private branch walkthrough](../review.html#s22-compare-a-private-branch) · [Compare agent answers](../review.html#s22-eight-menus-on-museum) · [Field checks](pilot.md) · [Original assessment](../15-scorecard.md) · [Offline reader](../review.html#s20)

## What to do with this build

- **One developer** can install the CLI, select a workspace without configuring an assistant and verify a known caller. Refresh before relying on new files. Start with the [two-repository example](../../../GUIDE.md#review-two-repositories).
- **A small team** can use the same CLI and project connections for routine discovery. Compare previous and current consumers for a removal. Rebuild old drafts before using the corrected summary and keep a human reviewer. [Compare the disk cost](results.md#storage-by-team-size) of different selections before requiring every repository on each laptop.
- **A team with a central index** can keep clean release publications on the server and private working or staged files on the developer machine. The [separate comparison](../../../architecture/ENTERPRISE.md#compare-a-private-proposal-with-published-callers) showed two, one or no published consumers depending on the grant. The private rename had zero current links in its one checkout. [Two developers](results.md#two-developers-sharing-a-release) also kept different local subscribers visible without publishing their work. Never subtract counts from different scopes to infer that everyone has migrated.
- **A larger organization** should pilot one release and one developer group first. Leave downloads off until the service owner accepts the disclosure and retention policy. Keep them off if a copy must become unreadable immediately after access changes. Test the [actual recovery and latency objectives](pilot.md#4-team-pilot) before requiring adoption.

## Assessment using the original weights

| Dimension | Weight | Before / 5 | Now / 5 | Points | Why |
|---|---:|---:|---:|---:|---|
| Code intelligence | 18 | 3.5 | 4.5 | 16.2 | [Seven direct-call families](results.md#language-accuracy) now resolve in the strongest tested modes. Roslyn and the graph agree on distinct lines in 77 C# cases after two rounds of corrections. Kotlin typed calls and other receivers remain outside this evidence. |
| Coding agents | 15 | 3 | 4 | 12.0 | [Client trials](results.md#coding-tasks) now cover real lookups, tool selection, abstention and tested edits. Repeat retrieval is cheaper. [Numbered choices with examples](results.md#choosing-from-returned-lines) improved edits but passed no controls. Keep defaults unchanged. |
| Performance and storage | 12 | 3 | 4.5 | 10.8 | [100k refreshes](results.md#final-paired-validation) are faster with equal stored facts. One source run missed 50%. The 22–33% saving in the [rename experiment](results.md#ordering-after-a-batch-rename) is experimental. The current writer saved about 2% on the 100k fixture. |
| Team scalability | 12 | 3 | 4.5 | 10.8 | [One private checkout](results.md#release-evidence-and-a-private-branch) works against scoped shared releases through both CLI and dashboard. Live reconciliation is experimental. [Two replicas](results.md#rolling-publication-and-interrupted-sync) kept old and new citations separate during sync. Load and restore tests are local. |
| Onboarding | 10 | 4 | 4.5 | 9.0 | [Copied examples](results.md#first-use-and-accessibility) now produce a verified source line, show scope changes and explain a deletion and failed parse. Five first-time users have yet to try it. |
| CLI and MCP | 8 | 3.5 | 5 | 8.0 | [Compatibility and clients](results.md#clients-and-interfaces) preserve 65 spellings and all four profiles. Independent SDK and installed CLI results agreed across every operation on both core and semantic builds. |
| Access and governance | 8 | 4 | 4.5 | 7.2 | [3,590 decisions](results.md#access-deployment-and-restore) agreed with expected permissions. Withheld audit failures are counted. Actual policy owners must still accept offline access. |
| Dashboard | 5 | 4 | 4.5 | 4.5 | [Browser and editor checks](results.md#first-use-and-accessibility) cover private and public workflows, stale evidence, mobile and keyboard access. A virtual reader cannot establish human usability. |
| Docs and site | 5 | 4 | 5 | 5.0 | [Three engines](results.md#first-use-and-accessibility) exercised the built site and verified install text. Both historical replays ran from repaired inputs. The generated reference agrees with the tool schemas. |
| Engineering | 5 | 4 | 5 | 5.0 | [Package and platform checks](results.md#engineering-verification) cover the summary defect, supported Python floor, independent installs on two operating systems, PostgreSQL, rollback and editor host. |
| Positioning | 2 | 4 | 4 | 1.6 | [Blinded scoring](results.md#first-answers-and-reuse) distinguishes finding a citation from choosing a correct edit. [Git and CodeGraph](results.md#exact-names-in-eight-languages) found more direct calls by name. Git returned less text. The comparison cannot establish customer preference. |

**How to interpret 90.1.** Each row contributes weight × grade ÷ 5. The 11 weights and half-point scale come from the [original scorecard](../15-scorecard.md). This is a reviewer judgment about the tested working tree. It is neither a measured success rate nor independent certification. The measured preview reported 1.1.84. The release is 1.1.85. The [source fingerprint](evidence/blind-final.json) distinguishes the Python code that was tested.

I interpreted independent validation as evidence from another implementation or runtime across the intended workflow. I conducted these checks myself. If you require outside review for a 5, use the conservative scenario below. The CLI and MCP rating relies on independent SDK, stdio and HTTPS checks. The site rating relies on actual browsers and clean offline installations. Engineering includes independent readers, an installed wheel, extracted source and the previous release reading the upgraded index. The other ratings retain deductions for missing coverage or field evidence. No points were awarded for adding a command, a tool, a benchmark or a roadmap item.

**The margin is narrow.** Lowering engineering by half a grade gives 89.6. Capping all grades at 4.5 gives 88.3. Try these changes in the [reader](../review.html#s20). Treat a failed permission check, a misleading baseline or a missing known caller as a reason to stop the affected rollout regardless of the score.

## Ready now and still to prove

The [implementation record](roadmap.md) covers 11 delivered changes, six items with an outstanding field check and three lab studies. All 20 original IDs are accounted for. Availability of a prototype does not make it safe to deploy.

1. **Before upgrading**, back up the workspace, settings and project skills. Follow the [upgrade procedure](../../../GUIDE.md#upgrade-contextvoyage), refresh the whole workspace, republish affected shared graphs and verify an included and excluded path. Keep the previous package and backup together.
2. **Before changing assistant defaults**, verify the actual Cursor caller after reload and [compare paired tasks](pilot.md#run-the-paired-comparison-offline) in production clients. Require at least 10 percentage points more verified success or 20% fewer median total tokens with no loss in success. Include failed attempts and setup cost.
3. **Before expanding adoption**, conduct the five [newcomer sessions](pilot.md#1-five-newcomers), a real screen-reader and phone check and the operator rehearsal. Keep transparent overlays and storage migration disabled pending separate evidence.

## Verify the report

Run from the repository root with Python 3.13. These checks use the included synthetic records. They verify calculations, coverage of the original roadmap, trial counts, source digest and recorded results. They do not assign the grades or rerun the original experiments.

```sh
python3 reviews/end-to-end/implementation/check.py --check-tree --above 90
```

The strict comparison fails at exactly 90. The checker reports individual refresh and storage misses even when the weighted total clears the threshold. Use [the reproduction notes](../evidence/README.md) for the historical control. For the new implementation, follow the linked benchmark commands in the [measurements](results.md).

The checker recognizes two exact sets of project and Python source hashes. The v1.1.85 release differs from the measured preview only in the package version, Helm appVersion and changelog heading. The recorded archive hashes apply only to the original preview.

To verify the exact local preview as well, add `--archives dist/review-48febe4e` to that command while the preview is available. The [verification record](evidence/verification.json) contains the byte sizes and SHA-256 hashes of both tested files. Archive metadata can change on a rebuild. The local preview is excluded from Git and must stay out of release jobs. The [input list](evidence/inputs.json) names the 698 existing and 49 new project files copied for the build. The checker hashes those files and separately checks the Python package. Unrelated files added later outside the package do not enter this comparison.
