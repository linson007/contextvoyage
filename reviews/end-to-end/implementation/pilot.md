# Field validation and rollout decisions

The local checks cover scripted use and disposable deployments. This worksheet is for observations still missing from the assessment. Leave the results empty until people have actually participated. Keep personal data, access tokens, project names, paths, timestamps and recordings out of this repository.

## 1. Five newcomers

**Owner** · Product engineer with a facilitator. Allow half a day for setup and observation, plus recruiting. Include one solo developer, a multi-repository teammate, a coding assistant user, a platform engineer and an access reviewer. Test on an isolated machine or user profile. Show the candidate homepage and provide a local candidate wheel through the normal package installation route. Record any preinstalled prerequisites separately. A published package may still be the old version.

Give the participant this task without coaching them on the commands.

> From a clean directory, try the sample and select only Orders and Shipping. Find someone who depends on the cancellation event. Open the exact source line and explain which repositories a connected assistant could read. Explain whether another subscriber could exist. Then show what happens when you add Warehouse to the index.

Start the timer at the homepage. Stop at the first verified citation or when the person abandons the task. Include setup decisions, installation, errors and retries. Separately record failures, needed help and any unexpected permission. If assistance becomes necessary, mark it and report assisted and unassisted results separately. Keep failures in the denominator.

The facilitator checks for `shipping/listener.py:1`, the correct subscriber declaration and the explanation that a profile limits tools and a local client can read the entire selected index. Warehouse is outside the first selection and can still contain a subscriber. The expanded selection adds `warehouse/release.py:1`. Missing evidence alone cannot establish safety.

Use a private worksheet. The [checker](pilot.py) takes only booleans and counts, rejects incomplete roles or extra fields, and prints aggregates. Use elapsed whole seconds rounded up. Record the failed trial's actual duration even when its citation is unverified. Check the sheet before sharing the aggregate. The first gate requires at least four verified citations within 300 seconds and all five scope explanations correct.

```sh
umask 077
pilot=$(mktemp -d)
check=reviews/end-to-end/implementation/pilot.py
python3 "$check" --template > "$pilot/newcomers.json"
# Fill the private worksheet from observations.
python3 "$check" --check "$pilot/newcomers.json"
```

A missing or malformed record exits 2. A completed worksheet below the threshold exits 1. A pass exits 0. Review every permission surprise separately. A successful worksheet never updates the score or enables deployment automatically.

## 2. Real assistive technology and editor

**Owner** · Accessibility tester and an editor user. Allow one day. On a physical phone or desktop with the user's preferred screen reader, run the caller, subscriber and change replays at default text size and enlarged text. Use keyboard alone on desktop. Check the following outcomes.

- Hear the file and line, new-tab cue and source text. Open the exact citation, go back and resume at the expected control.
- Switch from two subscribers to one. Switch from removal to parse failure. Verify that the current count changes from zero to unknown and that previous links remain clearly labeled.
- At 200% zoom, reach wide diagrams and tables with the keyboard. Check focus visibility, dismissal, contrast and diagram descriptions. The silent tour has a written alternative.
- In a trusted two-root VS Code workspace, open a clean citation, make an unsaved edit, then compare staged and working state. Confirm a stale or mismatched destination stays closed. Repeat with the CLI missing.

Record the device, operating system, reader and editor versions without device IDs. Treat a wrong destination, hidden uncertainty or keyboard trap as a blocker for that path.

## 3. Assisted development in real clients

**Owner** · Developer experience lead. Budget four to seven engineering days plus client and account approval. Obtain authorization for each environment and vendor. Use isolated test accounts, fresh homes, synthetic or specifically approved repositories and pinned clients. Use the same task, tool permissions, context limits, model revision, billing scope and completion tests within a comparison.

1. Before opening results, freeze at least 20 genuinely new tasks, the exact source commits, negative controls, expected citations, test harness and allowed commands. Include aliases, a removal, ambiguous names, staged changes, missing checkouts, an API or SQL change, a cross-service feature and an incident. Keep tasks used by the local experiments out of this cohort.
2. Randomize and reset the native, CLI, CLI with skill, Explore, Review, Compact, Full and combined configurations. Check actual tool discovery after reload. Confirm the Commerce caller and excluded scope in each client first. If an arm is unavailable in a particular client, report it separately.
3. Allow interactive tool choice and arguments. Run the submitted change against held-out tests in a disposable runner. Have a reviewer who cannot see the tool brand inspect correctness, scope, unrelated changes, suggested tests and unsupported claims. Keep timeouts and tool errors in the denominator.
4. Report results by client, task family and repository. Count first calls, fallbacks, unsupported calls, changed files, exact verified solutions and correct abstentions. Report controls separately. In the [local follow-up](results.md#choosing-from-returned-lines), the menu with the most successful edits failed every control. Distinguish missing evidence from a wrong decision when the required lines were visible. Include total input and output tokens, schema costs, setup and wall time. Preserve paired wins and losses. Estimate uncertainty by resampling independent repositories. Extend inconclusive groups.
5. Change a default only if evidence supports at least a 10 percentage point increase in verified success, or a 20% lower median total token cost with no reduction in success, and no access regression. A short repeated response alone cannot meet the task gate.

### Run the paired comparison offline

Use the [client study worksheet](client_pilot.py) with Python 3.13 once per client and model. It schedules trials and scores independently reviewed outcomes. It does not run clients, read a project, execute a patch or send results anywhere. Store trial data and any mapping to real workspaces in a private, approved location outside the checkout.

```sh
umask 077
study=$(mktemp -d)
scorer=reviews/end-to-end/implementation/client_pilot.py
python3 "$scorer" --template 20 > "$study/plan.json"
# Complete the private plan and save its original copy before collecting results.
python3 "$scorer" --schedule "$study/plan.json" > "$study/runs.json"
# Perform the trials in order. Enter every result, including failed attempts.
python3 "$scorer" --check "$study/plan.json" "$study/runs.json"
```

**Before running the schedule**, set `client` to `codex`, `claude` or `cursor`. Choose one primary comparison against `native`. Save the exact client build, model revision, tool versions, prompts, menus, budgets, setup, permissions and billing rules together. Use the lowercase 64-character SHA-256 of that private manifest as `environment_sha256`. The two digests in the worksheet bind records to the supplied plan. They cannot prove when labels were created or who judged a patch.

For each menu, record `verified` after preflight or `unavailable` for an unsupported configuration. Stop for a wrong caller or scope. Verify native reads separately. `cli` adds the executable, `skill` includes its instructions and `both` adds Explore to that combination. `explore`, `compact`, `review` and `full` are the MCP profiles. Keep native reads available in each comparison. Native and the chosen comparison must both work.

Assign each of the 20 to 1,000 tasks a positive integer `group` for its independent repository or related repository set and a `kind` of `caller`, `change`, `impact`, `incident` or `abstain`. Include changes and negative controls. Set `case_sha256` from a separate frozen file per case containing the task, exact revisions, expected result and test oracle. Set `independently_labeled` only after independent labeling. Keep the original plan and ordered run list. Regenerating the schedule replaces observations if redirected to the same file.

| Observations | How to record them |
|---|---|
| `status`, `first_tool` | Record `done`, `timeout`, `error` or `unsupported`. Record `native`, `cli`, `mcp` or `none` for the first tool family. A failed attempt stays in the denominator. |
| `fallback`, `unsupported_calls`, `files_changed` | Record a boolean for switching to another method after a miss, plus nonnegative counts of unsupported calls and changed files. |
| `scope_ok`, `tests_passed`, `citations_verified`, `accepted` | Record booleans for expected access, the held-out oracle, required evidence and blinded acceptance. On negative controls, verify that withholding the answer was justified. A change needs a changed file. A correct abstention needs zero changes. |
| `input_tokens`, `schema_tokens`, `output_tokens` | Include the whole attempt and setup. Schema tokens are already included in the input. If token accounting is unavailable, leave all three null. The tool withholds the cost comparison for that pair of menus. |
| `setup_ms`, `wall_ms` | Record whole milliseconds. Include setup, retries and errors in positive wall time. |

**How to read the result.** The report shows paired wins, losses and the difference in percentage points, plus token totals, medians, case groups and failure counts. It draws 2,000 paired bootstrap samples of repository groups for a descriptive 95% interval. With one group the interval is unavailable. Treat small or related samples as exploratory. Only the primary comparison affects the exit code. Any scope failure in any menu prevents a positive result. Exit 2 means an invalid worksheet. Exit 1 means the observed results do not qualify. Exit 0 means the primary comparison met one of the two numerical targets above with at least one verified success. Review individual losses, metering gaps and uncertainty before changing a default.

No human or vendor results are bundled in this worksheet. The [report checker](check.py) exercises the 10-point and 20% boundaries, incomplete data, failed controls and missing measurements with in-memory examples.

## 4. Team pilot

**Owner** · Service owner, access administrator and developer representative. Budget four to seven days plus the organization's observation window. Before enablement record the team's required recovery time, tolerated revision loss, freshness deadline, load mix, tail latency objective, data retention and escalation contact. Secure approval for the exact [offline fields](../../../architecture/ENTERPRISE.md#evidence-exchange-v1). If immediate revocation is required, keep downloads disabled and use the online portal and separate local review.

| Exercise | Pass condition | If it fails |
|---|---|---|
| Register and publish a release | Each expected head, owner and digest is independently known. An invalid publication leaves the previous release intact. | Pause publication and preserve the last verified graph. |
| Compare one local checkout | Two prior consumers for the broad reader, one for the narrower grant, none for Orders alone. A private rename has zero current links. No proposed name or content appears in requests, exports or audit. | Disable downloads. Keep local comparison and online review separate. |
| Change access and revision | Old pins fail on a new read. Every grant reduction, key rotation, stale replica and audit failure has an expected outcome. No unauthorized result, including counts. | Withdraw the affected service and reconcile the audit and identity policies. |
| Exercise deployment load | Meet the organization's concurrency and tail objectives during refresh. Include real query mix, cold reads, branch switches, high fan-out, synchronized refresh and network interruption. | Limit traffic and isolate the slow operation before expanding. |
| Restore an independent installation | Recover the directory, audit and decisions, restore publications and rebuild the replica. Verify authorized and denied reads inside the agreed objectives. | Keep the destination closed and return to the original installation only after reconciling writes. |

[Deployment instructions](../../../architecture/DEPLOYMENTS.md#optional-evidence-downloads) · [Restore and readiness](../../../architecture/READINESS.md#rehearse-access-and-recovery) · [Rollout decisions](README.md)

### Check the team's own objectives

Use the [local worksheet](team_pilot.py) with Python 3.13. Keep the plan, the supporting logs and the observations under the operator's control, outside this repository. It reads only counts, decisions and a plan digest. It does not read a server configuration, operate a service or approve an installation.

```sh
umask 077
team=$(mktemp -d)
check=reviews/end-to-end/implementation/team_pilot.py
python3 "$check" --template > "$team/plan.json"
# Enter the policy and objectives before running the pilot.
python3 "$check" --prepare "$team/plan.json" > "$team/observations.json"
# Keep the plan unchanged. Enter measured counts and drill outcomes in the observations file.
python3 "$check" --check "$team/plan.json" "$team/observations.json"
```

1. Set `downloads` and `immediate_withdrawal` to booleans. If access must end immediately, disable downloads and test the online portal separately from private review. Only plan a download pilot after policy approval. The worksheet includes different controls for these modes. The two, one and zero caller counts refer to the disposable Commerce rehearsal. Define the actual control set privately for the team's own repositories.
2. Choose a representative load period, request mix and refresh activity in advance. Enter the minimum concurrent clients and request sample, maximum allowed timeouts and maximum p95 response time. Record `requests` as all attempts in that period, including expected denials and timeouts. For `p95_ms`, sort the measured durations including time spent waiting for timeouts. Use the value at rank 0.95 × attempts rounded up, starting at one. Record times as whole units rounded up. A run with only timeouts supplies no usable p95.
3. Record the worst publication lag as `freshness_s`, the time from restore start to an independently verified authorized and denied read as `restore_s` and the interval of acknowledged changes lost as `data_loss_s`. Use seconds for all three. A loss objective of zero requires verified recovery of every acknowledged change.
4. Reconcile **all gateway decisions**, including drills outside the load period. Count each once in `decisions`. Enter `logged` and those withheld during the deliberate audit outage in `withheld_without_log`. Match each to independently expected access. Require a normal audited path and an outage control. Check the action identities as well as the totals. Record unexplained events, unauthorized disclosures and wrong denials even when the totals balance.
5. Record every drill outcome. A `false` is a failed check and a missing outcome is incomplete. The command exits 2 for invalid or unfinished records, 1 for an unmet check, and 0 for a completed worksheet meeting its criteria. Preserve the original plan and a private copy of the observations before repeating a run. The digest checks consistency only. The team must still judge workload relevance and authorize any rollout.

The [report checker](check.py) exercises both branches with generated values, including changed objectives, missing observations, a withheld response and a scope failure. These controls do not represent an operator's results.

Keep storage changes in a shadow copy until the same-size measurements pass on representative team data and a reader migration and rollback are rehearsed. Keep automatic blocking, transparent replacement of shared facts and organization-wide mandatory rollout separate decisions.
