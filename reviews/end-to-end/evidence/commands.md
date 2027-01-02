# Command and tool crosswalk

The categories are proposed navigation groups. Overlap means test the choice between related tasks before consolidating. No removal is recommended from counts alone. Flags count per-parser optional arguments, excluding help, positionals and inherited global options. Each tool also belongs to Full. A dash in the last column means Full only for tools, or no MCP counterpart for standalone commands.

| Primary command | Flags | Category | MCP equivalent | Smaller profiles |
|---|---:|---|---|---|
| `sample` | 0 | Essential | — | — |
| `review` | 14 | Essential | — | — |
| `workspaces` | 0 | Advanced | — | — |
| `worktrees` | 0 | Advanced | — | — |
| `compare` | 5 | Advanced | — | — |
| `upgrade / update` | 0 | Administrative | — | — |
| `init` | 34 | Essential | — | — |
| `refresh` | 11 | Essential | — | — |
| `doctor` | 2 | Essential | — | — |
| `connect` | 11 | Essential | — | — |
| `web` | 11 | Essential | — | — |
| `org` | 4 | Administrative | — | — |
| `enterprise` | 0 | Administrative | — | — |
| `ticket` | 11 | Overlap | — | — |
| `team-review` | 4 | Overlap | — | — |
| `enterprise-review` | 4 | Administrative | — | — |
| `index` | 24 | Advanced | — | — |
| `query` | 3 | Overlap | `analyze_impact` | — |
| `contextvoyage_explore / explore` | 7 | Essential | same | Explore |
| `workspace_report` | 7 | Advanced | same | Compact |
| `list_symbols` | 7 | Overlap | same | Compact |
| `dependency_map` | 11 | Advanced | same | — |
| `impact_summary` | 13 | Advanced | same | Compact |
| `package_usage` | 5 | Advanced | same | — |
| `list_files` | 8 | Advanced | same | Compact |
| `list_batches` | 12 | Advanced | same | — |
| `list_services` | 6 | Advanced | same | — |
| `file_history` | 3 | Advanced | same | — |
| `index_status` | 2 | Essential | same | Review, Compact |
| `expand_node` | 4 | Overlap | same | Compact |
| `find_path` | 4 | Overlap | same | — |
| `python_impact` | 2 | Advanced | same | — |
| `field_impact` | 3 | Advanced | same | — |
| `simulate_change` | 3 | Advanced | same | — |
| `discover` | 2 | Advanced | same | — |
| `code_slice` | 3 | Advanced | same | — |
| `get_evidence` | 2 | Advanced | same | Review |
| `plan_business_change` | 9 | Overlap | same | — |
| `explore_dependencies` | 5 | Advanced | same | — |
| `provider_evidence` | 2 | Advanced | same | — |
| `provider_status` | 2 | Advanced | same | — |
| `inspect_flow` | 2 | Advanced | same | — |
| `diagnose_incident` | 3 | Advanced | same | Review, Compact |
| `start_investigation` | 2 | Advanced | same | — |
| `next_investigation_step` | 4 | Advanced | same | — |
| `trace_failure_cause` | 2 | Advanced | same | — |
| `evaluate_hypothesis` | 2 | Advanced | same | — |
| `explain_root_cause` | 2 | Advanced | same | — |
| `investigate_change` | 6 | Overlap | same | Compact |
| `locate_code` | 7 | Overlap | same | Compact |
| `symbol_occurrences` | 4 | Advanced | same | — |
| `search_code` | 4 | Advanced | same | Review, Compact |
| `file_at` | 4 | Advanced | same | Compact |
| `find_symbol` | 3 | Overlap | same | — |
| `references` | 4 | Overlap | same | — |
| `database_schema` | 8 | Advanced | same | — |
| `reconcile` | 6 | Advanced | same | — |
| `explain_dependency` | 3 | Overlap | same | Review |
| `suggest_tests` | 2 | Advanced | same | Review |
| `check_policy` | 4 | Advanced | same | Review |
| `simulate_proposal` | 3 | Advanced | same | — |
| `review_change` | 7 | Overlap | same | Review, Compact |
| `serve` | 5 | Administrative | — | — |

## Nested commands

- **org** (administrative) — `init`, `settings`, `team`, `remove-team`, `repo`, `import`, `discover`, `assign`, `queue`, `cancel`, `worker`, `show`, `enable-code-search`, `audit`
- **enterprise** (administrative) — `export`, `restore`, `verify`, `publish`, `ready`
- **workspaces** (advanced) — `list`
- **worktrees** (advanced) — `list`, `select`

[Raw flag names and MCP inputs](inventory.json) · [Assessment](../04-cli-and-mcp.md)
