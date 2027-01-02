# 08 · How useful is ContextVoyage to a coding agent?

**Decision** — Offer CLI with the skill for a trusted local workspace, or Explore for a narrow MCP discovery task. Keep Compact readily available for chasing source. Reserve the Review profile for indexed review tasks and Full for specialized workflows. Test these suggestions during onboarding and leave existing clients unchanged.

## 1. Tool choice and answer quality

[Harness](evidence/choice.py) · [64 scored trials](evidence/model.jsonl)

One local Qwen3.5-9B Q4_K_M model classified a retrieval choice, then answered from the corresponding precomputed packet. No shell code from the model was executed. The fixture has four Python files across three repositories. Eight prompts cover subscribers, direct caller, route, suggested test, outgoing HTTP, a directed path, removal and a near-match negative. Each configuration could also select literal grep or read all four files.

| Presented menu | ContextVoyage choices / 8 | Available packets / 8 | Exact file sets / 8 | Missing / extra files | Median total tokens | Median seconds |
|---|---:|---:|---:|---:|---:|---:|
| Read or grep | 0 | 8 | 7 | 0 / 2 | 296.5 | 4.5 |
| CLI help | 3 | 6 | 5 | 5 / 0 | 2,260 | 2.5 |
| CLI help and skill | 7 | 8 | 8 | 0 / 0 | 3,778 | 16.4 |
| MCP Explore | 4 | 8 | 7 | 0 / 2 | 929 | 4.9 |
| MCP Compact | 7 | 8 | 8 | 0 / 0 | 2,335.5 | 9.3 |
| MCP Review | 8 | 4 | 1 | 9 / 0 | 1,101.5 | 2.4 |
| MCP Full | 8 | 8 | 8 | 0 / 0 | 6,756.5 | 3.4 |
| CLI help, skill and Explore | 8 | 8 | 7 | 1 / 0 | 4,174.5 | 3.0 |

**Read the denominator carefully.** The harness supplies arguments and supports a subset of packets. It counted two CLI selections of `python_impact` and four Review selections of `explain_dependency` as unscored evidence and unsuccessful trials. The harness lacked adapters for those labels and made no product call. Review scored 1/4 where packets existed. Many prompts were discovery tasks. The graph responses used the same full dispatch for a permitted label, isolating menu choice rather than testing transport-specific formatting. The skill contains Commerce examples close to these prompts. Combined mode cannot distinguish which transport delivered an identically named choice.

Repeated prompts use a cached local model. Times cover two inference calls and omit retrieval, startup and indexing. Token counts include both prompts and responses as reported by llama.cpp. CLI help was supplied in full every trial, a deliberately expensive discovery scenario. This favors a tiny raw-source baseline. Do not extrapolate to token bills, time saved, human adoption or autonomous edit success.

**Important behavior** — The model chose to read everything on seven native trials and four Explore trials. Both missed the near-match negative by naming two unrelated subscribers. Full selected Explore seven times. Compact selected `locate_code` six times. Menu design affects behavior even on identical source. The separate [MiniLM label matcher](evidence/tool_choice.json) picked the expected tool for 10/12 Compact questions and 4/12 Full. The embedding-based selector ranked the profiles differently from the local model.

## 2. Evidence quality with choice held fixed

[Five decision prompts](evidence/decisions.py) · [15 outputs](evidence/decisions.jsonl)

A second fictional workspace uses an imported alias, a misleading string, two real subscribers, a similar topic and no execution trace. The same model selected the direct file to edit, a test, the subscriber set, whether delivery was proven and whether an exact near-match existed.

| Supplied evidence | Correct | Total tokens for all five | Main observation |
|---|---:|---:|---|
| Single literal search | 3/5 | 636 | Chose a string in a legacy file instead of the aliased call and its indirect test |
| Explore | 5/5 | 4,056 | Recovered both the caller and test |
| All eight small files | 5/5 | 1,401 | Equal answers with lower token cost for this tiny workspace |

This isolates why graph evidence can help and when opening the whole fixture is cheaper. An experienced agent can refine searches and read more files. This experiment deliberately permits one evidence packet, so it cannot establish superiority over an interactive agent.

## 3. Context cost

[Repeated Explore replay](evidence/explore.json) showed 5,327 returned o200k tokens on the seven first calls and 5,327 on repetition. All 31 shown source lines repeated. Start with a client-side duplicate-query check keyed by arguments, generation, effective grants and source policy. Always revalidate freshness and authorization. A cache hit on a live local question must still respect disk changes. Preserve self-contained default responses for clients without state. Measure whether `--source none` causes more follow-ups before making it a default.

## Next experiment

Run actual isolated client sessions for Codex, Claude Code and Cursor using approved test accounts and unseen fixtures. Freeze the client, model, permissions, test oracle and time limit. Randomize arm order and reset state. Include a multi-service feature, PR review, incident, API rename, SQL removal, working-tree addition, staged edit, missing checkout, ambiguous symbol and negative control. Score patches with held-out tests and human review. Capture tool choice, follow-ups, opened files, tokens including schemas, time, exact evidence and unsupported claims. Compare paired outcomes against native Git, search and editor tools. Require no privacy regressions and a predeclared meaningful improvement before promoting a default. Product configuration was tested here. No live commercial client sessions, user accounts or autonomous patches were used.
