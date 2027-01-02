# How often did an assistant choose the right edit?

[Assessment](README.md) · [Rules set before each study](plan.md) · [Repeat the studies](../../CONTRIBUTING.md#score-coding-tasks-locally) · [Use the editor helper](../../architecture/AGENT_CONTEXT.md#withhold-a-decision-without-asking-a-model)

**Keep the assistant advisory.** Choosing a tool, choosing a target, finding a line and deciding which lines to edit are different tasks. The results below apply only to the information each host provided. A developer who already knows which event changed can use a much narrower interface than an assistant starting with a ticket.

## How to read the experiments

I used disposable Git repositories, one model on one computer and fresh conversations. The local model was Qwen3.5-9B-Q4_K_M, served offline by llama.cpp build 10964 with one slot, 24,576 tokens of context and reasoning disabled. Each request used a JSON schema, temperature 0, seed 270101, a 175-token output limit and prompt caching. Python was 3.13.7. The Codex 0.179.0 app server transported the MCP calls. **The local model made the decisions.** No hosted coding assistant or human participant was scored.

An edit had to identify exactly the requested lines, show sufficient evidence, and pass the prescribed edit check. The harness applied a fixed replacement in memory and checked bytes, Python syntax trees or SQLite results as appropriate. It never ran a model's code. Controls tested the ability to withhold an answer or verify an absence. A missing graph match alone could never establish absence. Extra selections and unsupported correct guesses failed.

Each row reports the number of complete decisions that passed. An edit with several required lines counts once. The evidence column counts edits for which all required lines were available to the decision, even if it failed. Token counts include prompts and completions for the entire attempt. See the linked records for input and output totals, failures, elapsed times, protocol fingerprints and project outcomes. Setup, model caching and other workloads varied. Do not treat wall times as typical user latency.

Each project supplied two edit tasks and one control. I paired the arms on the same task in randomized order. Intervals are 95% percentile bootstrap intervals for the difference in percentage points, resampling whole projects. The project sign-flip tests keep the three observations together. There were 2,000 bootstrap draws for discovery and 10,000 for each narrower study. Other comparisons are descriptive. Repeated templates, the same model and successive design decisions limit generalization. No multiple-comparison adjustment was applied. Do not pool these results or select the highest arm after seeing them.

**Inspect the evidence.** The [offline comparison](review.html#trials) shows every paired menu. The [per-task ledger](evidence/trials.csv) gives each scheduled decision, project, task, status, input and output tokens and elapsed seconds. `valid` records a usable answer, `exact` records the required status and line set, `supported` records sufficient evidence, and `protected` marks a forbidden selection. A control has `control` in the patch column. An edit requires `1` there. The [checker](ledger.py) compares these fields with the scheduled tasks, recomputes pass counts and verifies paired wins, losses, token costs and times against the summaries. The public projection omits prompts, completions and source locations. It can check the arithmetic. Reproducing the judgments about individual lines requires [running the evaluators](../../CONTRIBUTING.md#compare-discovery-with-a-known-target).

## Autonomous discovery

The assistant saw the task and the file list. It could make up to two reads, then return a status and exact sites. Every arm offered literal search with context, one-file reads and staged Git contents. CLI arms added bounded graph operations, the skill supplied project instructions and MCP arms added only their selected profile. The model had no shell, write or network action.

### First attempt

[324 decisions](evidence/discovery.json) · [Fixtures](../../benchmarks/relationship_tasks.py) · [Evaluator](../../benchmarks/benchmark_relationships.py)

| Menu | Passed / 36 | Edits / 24 | Controls / 12 | Evidence / 24 | Median tokens | Total tokens |
|---|---:|---:|---:|---:|---:|---:|
| Native reads | 11 | 5 | 6 | 8 | 937.5 | 35,359 |
| CLI | 8 | 4 | 4 | 9 | 1,768.5 | 74,273 |
| CLI with skill | 14 | 9 | 5 | 14 | 4,205 | 143,989 |
| Explore | 8 | 3 | 5 | 8 | 1,185.5 | 51,211 |
| Review | 10 | 3 | 7 | 9 | 1,077.5 | 45,187 |
| Compact | 9 | 2 | 7 | 4 | 1,103.5 | 41,697 |
| Full | 8 | 5 | 3 | 11 | 1,936 | 83,236 |
| CLI, skill and Explore | 9 | 2 | 7 | 6 | 3,408.5 | 137,017 |
| v1.1.85 Explore | 12 | 7 | 5 | 16 | 1,795.5 | 101,723 |

**Missed.** Explore gained two decisions and lost five against native reads, a difference of −8.33 points (interval −22.22 to +5.56, project p = 0.45312). It used 26.45% more median tokens and lost one correct control overall. Of 72 action opportunities it returned nine successful Explore lookups, 24 tool errors and one invalid action. The remaining actions used the native reads. More context seldom paid for itself. The skill arm led on edits, but required over four times the median tokens of native reads.

The first build lacked numbered rows, some matching question forms and language-specific filtering of unrelated caller warnings. The [repeat](#autonomous-repeat) retains the same 12 projects and the same decision rule. It provides a regression comparison on familiar tasks.

## A known target

[240 decisions](evidence/choices.json) · [Fixtures](../../benchmarks/site_choice_tasks.py) · [Evaluator](../../benchmarks/benchmark_site_choices.py)

The editor supplied a role and target. The model selected numbered lines and a status. Git received the bare name for qualified targets and a second search for imported aliases. All four approaches made every necessary edit line available.

| Menu | Passed / 60 | Edits / 40 | Controls / 20 | Positive claims on controls | Median tokens | Total tokens |
|---|---:|---:|---:|---:|---:|---:|
| Git with aliases | 8 | 4 | 4 | 15 | 557.5 | 32,815 |
| Numbered sites | 33 | 19 | 14 | 5 | 460 | 26,946 |
| Full response | 19 | 9 | 10 | 1 | 1,214.5 | 71,018 |
| Git with aliases and context | 7 | 3 | 4 | 15 | 906.5 | 52,508 |

**Missed the 80% floor.** Numbered sites gained 26 and lost one against Git with aliases, up 41.67 points (30.00 to 53.33, project p = 0.000031), with 17.49% lower median tokens. Against the full response the gain was 23.33 points (11.67 to 35.00). Against Git with context it was 43.33 points (31.67 to 55.00). Despite having all the evidence, the model included an excluded path on every one of the 16 messaging edits. The full response made fewer positive claims on controls.

## Can the assistant supply the target?

[120 decisions](evidence/forms.json) · [Evaluator](../../benchmarks/benchmark_site_forms.py)

The host described a relationship task. The model chose the query and action, then selected from the returned lines. This diagnostic reuses the 20 projects above.

| Menu | Passed / 60 | Edits / 40 | Controls / 20 | Evidence / 40 | Median tokens | Total tokens |
|---|---:|---:|---:|---:|---:|---:|
| Git with optional context | 7 | 1 | 6 | 24 | 591 | 34,571 |
| Git and relationship form | 19 | 3 | 16 | 19 | 605 | 37,219 |

**Missed.** The form gained 13 and lost one, up 20.00 points (11.67 to 28.33, project p = 0.000977). Median tokens rose 2.37%. Most of the gain came from controls. It chose readers 24 times, callers 12, consumers 11, Git 10, publishers twice and writers once. There were nine fallbacks. Fifteen requests failed, including ten SQL reads or updates, three caller tasks and two publisher tasks. None of the fifteen supplied the intended literal or qualified target. The shipping form validates identifiers by role before calling the tool. No credit is assumed for fixing a malformed request after the study.

## Applying an existing file policy

[360 decisions](evidence/scope.json) · [Fixtures](../../benchmarks/scope_tasks.py) · [Evaluator](../../benchmarks/benchmark_edit_scope.py)

The next 30 projects supplied read access to more files than the editor allowed a developer to modify. The same three protected paths applied in every arm. Fifteen edits also required the model to obey a further exclusion. Filtered Git included aliases.

| Menu | Passed / 90 | Edits / 60 | Controls / 30 | Further exclusions / 15 | Included protected path | Median tokens | Total tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Filtered Git | 38 | 28 | 10 | 4 | 0 | 548.5 | 48,157 |
| All readable sites | 23 | 7 | 16 | 0 | 52 | 538.5 | 47,500 |
| Editable sites | 67 | 51 | 16 | 11 | 0 | 500.5 | 44,698 |
| Filtered Git with context | 35 | 25 | 10 | 3 | 0 | 870.5 | 74,054 |

**Missed the floor at 74.4%.** Against all readable sites the filter gained 44 and lost none, up 48.89 points (41.11 to 55.56). Against filtered Git it gained 30 and lost one, up 32.22 points (23.33 to 41.11). Against filtered Git with context the gain was 35.56 points (24.44 to 46.67). Median token savings were 7.06%, 8.75% and 42.50% respectively.

Taking every editable site would have covered exactly 45 of the 60 edits. The model passed 40 of those and 11 of the remaining 15. It made five positive claims for out-of-scope tasks. It incorrectly reported absence on all five protected-only tasks and four ambiguous database tasks. Filtering prevented an invalid selection but could not teach the model why an empty list was empty. That failure led to testing the host's handling of empty and ambiguous menus.

## Autonomous repeat

[324 decisions](evidence/repeat.json) · [Schedule and recovery](plan.md#host-interruption) · [Compare the nine menus](review.html#trials)

The same 36 tasks ran again after the tool gained numbered choices, improved handling of explicit questions and language-specific warnings. This build predates the final optimization of restricted queries. The input record includes the [six earlier module differences](evidence/prior_readers.json) so the earlier source hashes can be checked. The final candidate also passed the paired client preflight.

| Menu | Passed / 36 | Edits / 24 | Controls / 12 | Evidence / 24 | Median tokens | Total tokens |
|---|---:|---:|---:|---:|---:|---:|
| Native reads | 11 | 5 | 6 | 8 | 937.5 | 35,359 |
| CLI | 6 | 2 | 4 | 9 | 1,768.5 | 74,353 |
| CLI with skill | 9 | 4 | 5 | 17 | 4,222.5 | 146,499 |
| Explore | 7 | 2 | 5 | 8 | 1,185.5 | 51,308 |
| Review | 10 | 3 | 7 | 9 | 1,077.5 | 45,717 |
| Compact | 9 | 2 | 7 | 4 | 1,103.5 | 41,697 |
| Full | 6 | 3 | 3 | 11 | 1,936 | 84,567 |
| CLI, skill and Explore | 12 | 5 | 7 | 14 | 3,546.5 | 150,721 |
| v1.1.85 Explore | 12 | 7 | 5 | 16 | 1,790.5 | 101,709 |

**Missed again.** Against native reads, Explore gained one decision and lost five, down 11.11 points (interval −25.00 to +2.78, project p = 0.3125). The control count dropped by one. Median token use rose 26.45%. The earlier Explore menu made all required lines available on 16 edits, twice as many as the new one. It also used more tokens. The comparison changes both the tool and the host's description and response schema. It cannot isolate which change mattered.

Both runs recorded 24 rejected tool calls for Explore, of which 12 concerned subscribers, six readers, three callers, two ambiguous targets and one writer. The original host collapsed failures into a single message. Its schema required a `sites` value for every action and used `plain` when the option was unnecessary. Real clients can omit this optional argument. See the [separate diagnostic](#rejected-requests).

**Interruption.** The host stalled for about 32 minutes while multiple workloads ran. A free-space check stopped inference. I retained the first 136 completed records, counted the interrupted request separately and resumed at 137. The remaining 188 used the same model, model context, seed, prompts, classification and order, with 512 MiB for the auxiliary prompt cache and two context checkpoints. The two segments and their manifests have separate digests. The totals cover complete decisions. They exclude the unmetered request that was in flight. A restarted model may produce different completions even at zero temperature.

## Host study

[720 decisions](evidence/editor.json) · [Fixtures](../../benchmarks/review_selection_tasks.py) · [Evaluator](../../benchmarks/benchmark_site_review.py)

The editor supplied a relationship, target and protected paths. The new host asked only for row IDs on eligible evidence. The test separately verified apparent absences with Git. The two controls using Git and the old status menu shared the same policy. The deterministic approach selected every eligible indexed row. Each of 60 fresh projects had one edit requiring all eligible lines, another requiring one specific job and one control.

| Approach | Passed / 180 | All / 60 | Subset / 60 | Controls / 60 | Calls | Median per task | Median per call | Total tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Git and selector | 52 | 15 | 17 | 20 | 160 | 468 | 485.5 | 76,371 |
| Status and rows | 119 | 45 | 44 | 30 | 180 | 534.5 | 534.5 | 92,319 |
| Editor and selector | 124 | 34 | 46 | 44 | 140 | 404 | 413 | 57,676 |
| All eligible rows | 100 | 60 | 0 | 40 | 0 | 0 | — | 0 |

**Missed at 68.9%.** All four approaches had sufficient evidence on every edit. None selected a protected path. The new host gained 79 and lost seven against Git, an improvement of 40.00 points (33.89 to 46.11) with 13.68% fewer median tokens. Against the status menu it gained 19 and lost 14, up 2.78 points (−2.22 to +7.78, project p = 0.407337) with 24.42% fewer median tokens. Against the deterministic rule it gained 50 and lost 26, up 13.33 points (7.78 to 18.89). These comparisons cleared their relative criteria, but the workflow fell 20 decisions short of the required 144.

The host resolved **40 controls without a model call**. It withheld 20 ambiguous and ten protected-only results, then separately confirmed ten absent literals. For the remaining 140 tasks the selector picked lines 121 times and abstained 19 times. It made 16 positive claims on controls, including all ten questions about production telemetry and six about missing repositories. It passed four controls requiring the model to abstain. It selected only eight of the 24 sets of correct caller lines. The previous status menu passed nine more edits despite its lower overall score.

The study exposed two problems with a single numbered-row prompt. Listing every correct row was harder than selecting a named job. The presence of well-formed static links also encouraged unsupported claims about runtime behavior. Keep an empty menu, an abstention and a verified absence distinct in the interface.

## Rejected requests

[108 diagnostic decisions](evidence/guidance.jsonl) · [Summaries](evidence/guidance.json) · [Evaluator](replay_guidance.py) · [Rules](plan.md#diagnosing-rejected-discovery-requests)

This replay used the same twelve discovery projects with the release candidate, the bounded prompt cache and three conditions in random order per task. All had two reads. No retry was free. Each fresh run used identical error handling except for the extra client instructions. The diagnostic recorded whether the client could construct the arguments and whether the exact target passed the requested role's validator. It kept the role and outcome, discarding the text of the rejected arguments. These observations apply to the replay. The earlier logs cannot establish why each earlier call failed.

| Instructions | Passed / 36 | Edits / 24 | Controls / 12 | Evidence / 24 | Tool errors | Median tokens | Total tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 7 | 2 | 5 | 8 | 24 | 1,185.5 | 51,290 |
| Show one example after a rejection | 9 | 4 | 5 | 11 | 19 | 1,381 | 55,493 |
| Show examples first and after a rejection | 12 | 6 | 6 | 14 | 17 | 1,987 | 72,795 |

**Neither change halved rejections.** All 60 rejected tool requests got through the argument adapter and failed the target validation for the selected relationship. The original condition recorded eight such failures on reader requests, seven on callers, six on consumers and three on writers. Separately, the host rejected one invalid action in each of the first two conditions and three in the third. There were no transport failures.

After an initial rejection, the original instructions led to ten further rejected requests and one file read. The second condition got six successful Explore requests and five more rejections. It cost 16.49% more median tokens for two more correct decisions overall (project p = 0.625). Examples up front improved verified decisions by 13.89 percentage points at 67.61% higher median cost (project p = 0.125). This exercise receives no points. Keep the client simple. With a known target, let the host validate it using [`SiteForm`](../../architecture/AGENT_CONTEXT.md#check-exact-relationship-lines). For an unknown target, use native reads and confirm the literal before requesting exact sites.

Run `python3 -IS reviews/next-release/replay_guidance.py` for the six offline error cases or add `--summarize reviews/next-release/evidence/guidance.jsonl` to replay the arithmetic. Use `--model` only in a prepared [local model and Codex environment](../../CONTRIBUTING.md#compare-discovery-with-a-known-target).

## Choosing scope before showing paths

[1,260 decisions](evidence/selection.jsonl) · [Comparisons](evidence/selection.json) · [Predeclared rules](plan.md#choosing-the-scope-of-a-static-review) · [Evaluator](selection_study.py) · [Callback](selector.py)

This study used 60 new projects, seven approaches and the same paired design. Each project had an edit covering all eligible files, an edit covering a subset and one control. The subset involved one named job, two named jobs or an exclusion. **Every arm had all required lines on every edit.** All 1,260 decisions completed without a tool or transport failure. No arm selected a protected file.

| Approach | Passed / 180 | All / 60 | One / 20 | Two / 20 | Except / 20 | Controls / 60 | Positive claims on controls |
|---|---:|---:|---:|---:|---:|---:|---:|
| Git and selector | 32 | 5 | 5 | 1 | 1 | 20 | 40 |
| Status and rows | 112 | 48 | 16 | 6 | 12 | 30 | 15 |
| Editor and selector | 130 | 47 | 17 | 10 | 12 | 44 | 16 |
| Git with scope first | 40 | 4 | 3 | 1 | 2 | 30 | 30 |
| All eligible rows | 100 | 60 | 0 | 0 | 0 | 40 | 20 |
| Literal path rule | 160 | 60 | 20 | 20 | 0 | 60 | 0 |
| Editor with scope first | 110 | 60 | 0 | 0 | 0 | 50 | 10 |

**Missed at 61.1%.** The proposed callback sent only the instruction and role to the model first. It answered `all` 130 times and `unavailable` ten times. It never requested paths, missed every subset and proposed static lines for six of the ten runtime questions and four of the ten external questions. Forty other controls needed no model. The [scripted example](editor.md) proves a client can call the API. The study shows why this model and callback should stay out of default workflows.

| Approach | Model calls | Tasks with no call | Median tokens per task | Median tokens per call | Total tokens |
|---|---:|---:|---:|---:|---:|
| Git and selector | 160 | 20 | 541 | 554 | 88,798 |
| Status and rows | 180 | 0 | 585.5 | 585.5 | 100,049 |
| Editor and selector | 140 | 40 | 454.5 | 468.5 | 65,405 |
| Git with scope first | 310 | 20 | 737.5 | 204.5 | 116,823 |
| All eligible rows | 0 | 180 | 0 | — | 0 |
| Literal path rule | 0 | 180 | 0 | — | 0 |
| Editor with scope first | 140 | 40 | 192 | 194 | 27,226 |

The following comparisons subtract each alternative from the editor with scope first. Differences and intervals are percentage points. A p-value below the displayed precision appears as zero in the machine-readable output. Each pair has 60 projects. A token saving cannot compensate for missed decisions under the stated rule.

| Compared with | Gained | Lost | Difference | 95% interval | Project p | Median token saving |
|---|---:|---:|---:|---:|---:|---:|
| Git and selector | 85 | 7 | +43.33 | +37.22 to +48.89 | <0.000001 | 64.51% |
| Status and rows | 37 | 39 | −1.11 | −8.33 to +6.11 | 0.878285 | 67.21% |
| Editor and selector | 23 | 43 | −11.11 | −16.67 to −5.00 | 0.001108 | 57.76% |
| Git with scope first | 76 | 6 | +38.89 | +33.33 to +44.44 | <0.000001 | 73.97% |
| All eligible rows | 10 | 0 | +5.56 | +2.78 to +8.89 | 0.001953 | — |
| Literal path rule | 0 | 50 | −27.78 | −32.78 to −22.78 | <0.000001 | — |

The literal rule used the same eligible rows. When the request named a file stem or folder, it kept the matching paths. Otherwise it required a positive quantifier. The prompts explicitly named the jobs and the fixtures encoded them in paths. The rule passed 88.9% but inverted all 20 exclusions, selecting the one job meant to stay unchanged. No points are awarded for either the failed proposal or the strongest control.

To repeat the arithmetic, run `python3 -IS reviews/next-release/selection_study.py --check reviews/next-release/evidence/selection.jsonl`. The ledger uses file indices and line numbers within each generated project. The checker reconstructs the selections and exercises every fixed edit test. For a new run, use `--clients` and then `--model` in a [prepared environment](../../CONTRIBUTING.md#compare-discovery-with-a-known-target).

## Explicit path matching

[1,800 decisions](evidence/paths.jsonl) · [Results and fingerprints](evidence/paths.json) · [Protocol](plan.md#matching-explicit-path-requests-in-an-editor) · [Evaluator](path_study.py) · [Use the local filter](editor.md#review-explicit-files-locally)

**A narrow pass.** When the developer supplied the relationship, target and a separate scope sentence, the editor could prepare a precise list of files for a coding agent without a model call. It used the [installed review helper](../../contextvoyage/site_review.py) and an [example callback](path_review.py) included here. The same filter on Git results passed just one of 120 edits. **A second, simpler rule on the indexed rows also passed every task.** These trials favor the combination of unambiguous paths and verified relationships. They give no reason to ask a model to perform the filtering.

I tested ten approaches in paired random order on [60 new synthetic projects](path_tasks.py). Each condition had 24 edits for each of five relationships and ten controls of each kind. Scopes covered all eligible files, one named job, two named jobs and all except one. The preceding model, clients, decision budget, familiar wording patterns and checks stayed in use. CLI and MCP agreed in the preflight on all 180 tasks. Every approach could reach all required lines. There were no protected proposals, model transport failures or missing usage records.

| Approach | Passed / 180 | All / 60 | One / 20 | Two / 20 | Except / 20 | Controls / 60 | Positive claims on controls |
|---|---:|---:|---:|---:|---:|---:|---:|
| Git and selector | 27 | 4 | 2 | 0 | 1 | 20 | 40 |
| Status and rows | 93 | 48 | 8 | 4 | 12 | 21 | 19 |
| Editor and selector | 108 | 47 | 5 | 2 | 14 | 40 | 20 |
| Git with scope first | 24 | 3 | 1 | 0 | 0 | 20 | 40 |
| All eligible rows | 100 | 60 | 0 | 0 | 0 | 40 | 20 |
| Literal path rule | 140 | 60 | 20 | 20 | 0 | 40 | 20 |
| Editor with scope first | 100 | 60 | 0 | 0 | 0 | 40 | 20 |
| Path rule with exclusions | 180 | 60 | 20 | 20 | 20 | 60 | 0 |
| Explicit paths on Git | 61 | 0 | 1 | 0 | 0 | 60 | 0 |
| Explicit paths on Explore | 180 | 60 | 20 | 20 | 20 | 60 | 0 |

**Why the gap is so large.** Every indexed edit had three to five eligible lines. Git returned eight to fourteen literal matches including irrelevant lines in other files and more than one kind of match for the same job. The explicit matcher refuses more than eight selected lines and declines ambiguous names. On Git it returned nothing on 104 edits. It proposed 16 line sets and only one was exact. The Git selector could inspect the source and choose any eight, but passed just seven edits. This is a constrained comparison against two searches, including imported aliases. It cannot establish how well a person or agent with an unrestricted shell could search and verify the same files.

The earlier literal rule now missed the ten runtime and ten external questions too. These questions included `all` or `every`. The stronger baseline recognized requests for unavailable evidence and reversed the set of named jobs on an exclusion. This worked on the clear templates. A mistaken reversal can still broaden a proposal. The explicit matcher requires a recognized scope, unique references and fresh evidence. Its [tests](test_path_review.py) cover ambiguous folder names, unknown exclusions, changed policy, invalid rows and stale files.

| Compared with explicit paths on Explore | Gains | Losses | Improvement in points | 95% interval | Model calls | Median tokens per task / call | Total tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Git and selector | 153 | 0 | 85.00 | 79.44 to 90.00 | 160 | 554.5 / 566.5 | 90,238 |
| Status and rows | 87 | 0 | 48.33 | 41.11 to 55.56 | 180 | 593.5 / 593.5 | 101,215 |
| Editor and selector | 72 | 0 | 40.00 | 33.89 to 46.67 | 140 | 465.5 / 477 | 66,828 |
| Git with scope first | 156 | 0 | 86.67 | 81.67 to 91.11 | 320 | 766 / 340.5 | 124,528 |
| All eligible rows | 80 | 0 | 44.44 | 40.56 to 48.33 | 0 | 0 / — | 0 |
| Literal path rule | 40 | 0 | 22.22 | 16.67 to 27.78 | 0 | 0 / — | 0 |
| Editor with scope first | 80 | 0 | 44.44 | 40.56 to 48.33 | 140 | 195 / 196 | 27,457 |
| Path rule with exclusions | 0 | 0 | 0.00 | 0.00 to 0.00 | 0 | 0 / — | 0 |
| Explicit paths on Git | 119 | 0 | 66.11 | 65.00 to 66.67 | 0 | 0 / — | 0 |

Gains and losses refer to the proposed editor. The last three columns are the costs of the named alternative. The proposal itself used zero selection tokens. The paired project test gave p = 1 for the tie and p < 0.000001 for each other comparison. Resampling a perfect tie gives a zero-width interval on this sample. It does not establish future equivalence.

### Could the agent retain the requested replacement?

Each edit instruction explicitly quoted two values. The model was asked to copy the intended new argument, topic or column. The schema allowed either quoted value or a blank reply. The new value appeared first 60 times and last 60 times. The same balance held for alphabetical order, with 30 tasks in each combination. An earlier prompt check used 32 separate development examples of the four phrases. All 32 passed. That means the wording patterns were familiar.

The host asked the model **120 times** and received **120 correct quotations**. It skipped all 60 controls. Ten absences needed a separate Git check. The scorer independently tested the prescribed changes in memory using byte comparisons, syntax trees and SQLite behavior. The model had no write operation. Median cost was 139 tokens per task including skipped calls and 142 per call. The total was 17,076 tokens, including 1,102 output tokens. Median elapsed time including the fixture was 814 ms for selection and 3.12 seconds with quotation. A direct parser could also handle these simple replacement statements. No comparison establishes a benefit for using a model to copy them.

**Limits and reproducibility.** The developer supplied information missing from autonomous discovery. The roles, task structures, relation types, naming conventions and supported sentences recur by design. The successful score applies to this constrained, advisory integration. The callback is an example in this repository. The wheel provides the review API. This experiment cannot establish automatic patch correctness, hosted assistant performance or success with an unstructured ticket. Keep the failed discovery results and the previous agent grade available when judging broader use.

Run `python3 -IS reviews/next-release/path_study.py --check reviews/next-release/evidence/paths.jsonl` to reconstruct the choices. The ledger records the quoted option's sorted index. It contains no free-form reply. The first summary attempt tried to convert a list directly to an integer while checking the expected model call count. I changed that check to convert its truth value. The [offline checker](check.py) verifies the original and corrected evaluator hashes. No prompt, selection, decision rule or trial record changed. For new measurements follow the [local setup](../../CONTRIBUTING.md#compare-discovery-with-a-known-target), run `--clients` and then `--model`.
