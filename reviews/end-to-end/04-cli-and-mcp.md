# 04 · CLI and MCP

**Finding** — The primary CLI is both a workflow launcher and a generated graph API. Hiding the API behind task-oriented help is a lower-risk simplification than removing working commands.

## Interface census

The [parser capture](evidence/inventory.py) found 65 top-level spellings, 63 distinct actions after aliases, 22 nested paths and 146 distinct command-level long flag spellings excluding help and global options. The invocation help in this environment had 166 lines. The 45 registry entries generate CLI actions, leaving 18 additional primary actions. `analyze_impact` maps to `query`, `contextvoyage_explore` also accepts `explore`, and `upgrade` accepts `update`. Initialization has 34 local option names and standalone indexing has 24.

[Every command and profile](evidence/commands.md) is categorized. Nine entries merit prominent help, 36 are advanced, five administrative and 13 have overlapping user intent. The grouping is a design proposal. Usage frequency remains unknown. There is insufficient evidence to classify a command as internal-only or remove one in 1.x.

| MCP surface | Tools | Bytes | o200k tokens | Primary task |
|---|---:|---:|---:|---|
| Explore | 1 | 829 | 213 | One-question caller, path, owner or contract discovery |
| Review | 8 | 3,382 | 797 | Indexed review, tests, policy, evidence and incident checks |
| Compact | 12 | 5,965 | 1,467 | Locate, inspect and follow an exact revision |
| Full | 45 | 22,503 | 5,226 | Specialized contracts, providers, detailed graph and incident operations |

These [measurements](evidence/inventory.json) include the minified JSON-RPC result envelope with ID 1, before grants and without a trailing newline. The [Explore benchmark](evidence/explore.json) counts the inner payload, 785 bytes and 197 tokens. An MCP client may defer, cache or reformat schemas. Use this proxy to compare discovery costs. Actual billing depends on the client. The Compact wire benchmark uses 5,966 of its 6,000-byte target. Preserve room for clearer descriptions by testing the payload before increasing that cap.

## Decisions for overlapping workflows

| User intent | Preferred first step | Preserve as follow-up |
|---|---|---|
| Understand a function | `explore` | `locate_code` for ranked methods, `find_symbol` for node IDs, `list_symbols` for browsing |
| Follow a dependency | Explore with two endpoints | `references` or `expand_node` for one hop, `find_path` or `explain_dependency` for explicit nodes |
| Review changes | `review --mode compare` for Git edits | `team-review` for saved files, `review_change` for indexed MCP, `enterprise-review` for publication expectations |
| Assess a requirement | `ticket` for a private planning report | `query`, `investigate_change` and `plan_business_change` for analysis at different levels of detail |
| Operate a deployment | `org` for membership and workers | `enterprise` for transfer, readiness and publication, dedicated entry points for long-running services |

## Improvement criteria

- Present “Start”, “Explore”, “Review” and “Operate” with a searchable complete listing. Keep all existing spellings, JSON, flags, exit semantics and scripts working. Explicitly list `index` and `serve`, which appear in usage but lack short action help in [engine.py](../../contextvoyage/engine.py).
- Make the selected workspace, profile, granted scope and source policy inspectable without exposing private paths in shared logs. Preserve configured profiles on reconnect. A profile limits the menu. Authorization is separate.
- Generate a task-to-profile chooser using [the same registry](../../contextvoyage/graph.py) as the site. Add close-choice tests for `review` versus `review_change`, and symbol versus literal lookup. Preserve the [v1 input contract](../../tests/mcp-v1.json).
- Measure first-tool selection on unseen prompts and time to a **verified** answer. [The model experiment](08-coding-agent-effectiveness.md) is too small to justify switching everyone to a single profile.
