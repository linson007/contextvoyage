# Explore for coding agents

Start with one question. `contextvoyage_explore` returns visible declarations, caller or path evidence, owners where known, candidate tests and small source excerpts. Each answer comes from one read snapshot. Use it to locate code before editing. To decide who still depends on something you removed, follow up with a [two-revision review](../GUIDE.md#team-and-enterprise-change-reviews).

## Try the Commerce example

[Replay the caller lookup](https://linson007.github.io/contextvoyage/playground.html#caller) in the browser. Choose **MCP** to see the request, then open the cited line. The last command below uses `--source none` to return the citation without the excerpt.

[Install ContextVoyage](../GUIDE.md#install-it-yourself) on macOS or Linux. Choose a trusted directory with no `commerce` child. This sample needs Git 2.28+ and the core CLI. It creates local checkouts. No model, server account or compiler is needed.

```sh
contextvoyage sample commerce
cd commerce
contextvoyage init --only orders --only shipping --only warehouse --yes --client none
contextvoyage doctor
contextvoyage explore 'Which teams consume order.cancelled?' --workspace "$PWD"
contextvoyage explore cancel_order --to cancel_shipment --workspace "$PWD"
contextvoyage explore 'Who calls cancel_order?' --source none --workspace "$PWD"
```

| Question | Check the returned evidence |
| --- | --- |
| Which teams consume the topic? | `consumes` at `shipping/listener.py:1` and `warehouse/release.py:1`. The ownership records cite the corresponding `CODEOWNERS` rules. |
| How does cancellation reach Shipping? | `found` with a publication at `orders/api.py:3` and the subscription at `shipping/listener.py:1`. This is an event path. It does not establish delivery or execution. |
| Who calls the Python function? | `py_calls` at `orders/tests/test_cancel.py:4`. That test is a candidate to run. The command omitted source text. |

The sample deliberately excludes Partners. A clean response says nothing about excluded repositories or deployments. The [CodeGraph comparison](CODEGRAPH.md) includes the results for a deleted event, a column rename and a moved batch export.

For direct calls you can also ask “Where is cancel_order called from?”, “What invokes cancel_order?” or “Find callers of cancel_order”. A request for all usages can cover imports and references as well, so Explore keeps it as a general lookup. To distinguish two functions with the same name, ask “Who calls orders/api.py:2?”.

## Check exact relationship lines

When you know the target and the role you need, use `--sites` in a saved workspace. The same option works as the `sites` argument on the existing Explore MCP tool. Older servers reject this argument. Use a normal question until the server is upgraded.

```sh
ctxv explore order.cancelled --sites consumers --workspace "$PWD"
ctxv explore orders/api.py:2 --sites callers --source none --workspace "$PWD"
```

The Commerce selection above returns `shipping/listener.py:1` and `warehouse/release.py:1` for the first command. The second cites the invocation at `orders/tests/test_cancel.py:4`. Use `{"query":"order.cancelled","sites":"consumers"}` to request the first result in MCP.

| Role | Literal query |
|---|---|
| `callers` | A symbol or its unique indexed declaration at file:line. Check imports and overrides separately. |
| `consumers`, `publishers` | A topic name, cluster/name or exact `topic:` ID. A configured topic can carry a separate setting citation. |
| `readers`, `writers` | A qualified column such as `orders.total_amount` or an exact `column:`, `table:` or `artifact:` ID. Use the full ID for multiple databases. |

Use a single role, without `to`. Each `sites[].at` identifies a candidate line. Its `id` starts at one and applies only to this answer. Its `evidence` array contains zero-based indices into the answer's evidence. Check the digest and surrounding code. A false `test_hint` does not establish that the file is production code. The site view returns only relationship lines as snippets when permitted. Use a normal question for owner and suggested test context.

An ambiguous target, stale citation, parse error or truncated response leaves the shortlist empty. Inspect the status, gaps and any partial evidence. Resolve the target, refresh or increase `limit` (up to eight) and `max_bytes` before retrying. The index can omit dynamic calls, new files, indirect reads and other repositories. A site cannot establish runtime delivery. An empty list cannot approve a change.

For caller sites, unresolved calls in the same language family block the shortlist. Java and Kotlin share a family, as do JavaScript and TypeScript. Check `analysis.unresolved_calls_in_language_family` when the workspace reports `unresolved_calls`. A verified Kotlin call can be listed alongside unrelated TypeScript warnings. Topic and storage lookups still show workspace warnings but do not require compiler resolution of unrelated function calls.

### Let an editor offer numbered choices

If a developer has already supplied a target and a role, a Python host can send just the rows and limitations to a local model. Run this from the saved Commerce project with the same Python environment as the CLI. The example selects the first row for inspection. No source text is requested.

```python
import json
import subprocess
import sys
from pathlib import Path
from contextvoyage.explore_session import SiteChoices

project = str(Path.cwd())

def read():
    command = [
        sys.executable, "-I", "-m", "contextvoyage", "explore", "order.cancelled",
        "--sites", "consumers", "--source", "none", "--workspace", project,
    ]
    return json.loads(subprocess.check_output(command))

choices = SiteChoices.from_answer(read())
print(json.dumps(choices.message))
if choices.message["rows"]:
    print(choices.resolve([1], read))
```

Use the same authorized reader, principal, scope and target on each call. Supply the model with the task and `choices.message`, subject to your policy for sharing paths and names. Treat all returned text as untrusted. Keep the full response on the host. Accept only a list of up to eight distinct integer IDs. Never run model-provided commands, paths or patches through this adapter.

`resolve` repeats the read and compares the full answer except its analysis timestamp. The adapter rejects malformed, repeated or missing site references. On denial, a changed answer or an invalid selection, discard the choices. Recheck the actual file digest and any unsaved buffer before navigation or editing. An unchanged answer only covers indexed evidence. For an empty result or a question requiring runtime proof, use the stated limitations and check the authorized source separately. This adapter cannot choose a target or authorize an edit.

### Keep protected files out of the choices

An editor can hide authorized lines from its **edit menu**. For example, if the shipping team maintains its own listener, keep that directory out of the developer's selection. Continue the Commerce example with the same `read` function.

```python
from contextvoyage.explore_session import EditScope

policy = EditScope(("shipping/",))
editable = SiteChoices.from_answer(read(), scope=policy)
print(editable.message)
if editable.message["rows"]:
    print(editable.resolve([1], read, scope=policy))
```

Row 1 now refers to `warehouse/release.py:1`. The host supplies the same current policy when resolving a selection. A changed policy or changed evidence, even in a protected file, invalidates the old selection. Discard the menu and read again.

- Supply exact, case-sensitive paths as indexed, including any repository prefix. A protected path also covers its descendants. A trailing slash is optional. Patterns, absolute paths and parent traversal are rejected. Resolve spelling, case, aliases and unsaved files in the editor.
- The host still receives the authorized answer. The menu can expose names, counts, limitations and snippets from other rows. Enforce read grants at the server and edit permissions at the final write. Never accept the policy from the model.
- `protected_omitted` counts rows removed from a complete result. If all matches are protected, `protected_only` means the developer must review the policy. Keep ambiguity, missing evidence and partial results separate. Filtering does not recover rows lost to a result limit.

### Withhold a decision without asking a model

A host that wants only selections can call `review_sites`. Continue the two examples above. This chooser simulates an editor user clicking the first available row. A model-enabled editor can substitute a structured response with the same shape.

```python
from contextvoyage.site_review import review_sites, selection_schema, SELECTION_GUIDE

def choose(message):
    print(message["rows"])
    return {"rows": [1]}

decision = review_sites(read, choose, scope=lambda: policy)
print(decision.status, decision.evidence)
```

Provide a callback for the **current** policy or omit `scope` when there are no protected paths. The host calls `choose` only for an authorized shortlist with eligible rows. With a model, use `SELECTION_GUIDE` and `selection_schema()`. Send the user's instruction, the selected target and relationship, and the supplied message with its limitations. Keep the query and policy under host control. Model input can include source when the reader requests it. Use `source="none"` and an approved service when necessary.

- `selected` carries fresh evidence for human inspection after another policy check and authorized read. Recheck local files and permissions before editing.
- `abstained` means the chooser returned `{"rows": []}`. The model cannot declare an absence or override protected paths.
- `protected_only`, `ambiguous`, `incomplete`, `unresolved`, `no_visible_callers` and `no_visible_matches` skip the chooser. None establishes absence. To check a missing literal, search the authorized checkout separately and report the exact files covered.
- A failed read, invalid reply, changed scope or changed evidence can raise an exception. Discard the selection and start a new review.

### Let the model choose a relationship

For an assistant that already knows the task concerns a relationship, a host can offer a short form. Read the advertised `sites` values from the Explore tool's input schema. Hide the form if the tool or field is unavailable. Keep ordinary source search separate. Send the task and the allowed actions to the first model call. Ask for **one original identifier** and **one action**. For example, this selection asks which lines subscribe to an existing event.

```json
{"action":"consumers","query":"order.cancelled"}
```

Use `SiteForm` with the Explore definition returned by the current connection's `tools/list`. The following example takes that definition as a dictionary. For the Python MCP SDK use `tool.model_dump()`. Offer the model `form.actions` and use `form.schema` for its structured response. Never accept a tool name, permission, retention policy or command from the response.

```python
from contextvoyage.explore_session import SiteForm

def arguments(tool, request):
    form = SiteForm(tool)
    return form.arguments(request)
```

For the example above this produces `{"query":"order.cancelled","sites":"consumers","source":"none","limit":8,"max_bytes":16384}`. The local host can explicitly request `form.arguments(request, source="auto")` when the server advertises it and policy allows snippets. Recreate the form after a reconnect. If the session lacks compatible roles or the model sends an invalid argument, the helper raises `ValueError` before any tool call. For example, `readers` needs `orders.total_amount` or a full ID, so `total_amount` alone fails this check. Show the error or offer an authorized literal search. The helper performs no lookup itself.

Use the same target, role and source policy in the second read. For disambiguation, prefer a known declaration at `file:line` or a qualified `column:database/table.field`. Pass the original instruction, the chosen request and `choices.message` to the decision step. If evidence is missing, verify the exact literal in the authorized checkout or ask the developer for context. Do not infer a runtime failure or absence from a static index.

The [local comparison](../CONTRIBUTING.md#compare-discovery-with-a-known-target) includes two fixed Git search adapters and allows source lines from synthetic projects. Its first model call sees the instruction only with the menu. The second selects row IDs. A successful replay cannot authorize a production model to read private source.

## Replay an agent lookup

Open the [agent playground](https://linson007.github.io/contextvoyage/playground.html) and choose a question. Watch the prompt appear in the terminal or select **Skip**. Switch between **CLI** and **MCP** to copy the command or inspect the request. Each citation opens the sample source at the site build’s commit.

The browser replays nine examples with written answers and evidence checked during the site build. It cannot run your commands, contact a model or inspect your workspace. Each chapter of [How it works](https://linson007.github.io/contextvoyage/how-it-works.html#steps) links to its own replay.

| Playground example | What to check |
| --- | --- |
| [Find a caller](https://linson007.github.io/contextvoyage/playground.html#caller) | Follow the suggested test to the line that calls the handler. |
| [Build the index](https://linson007.github.io/contextvoyage/playground.html#index) | The CLI selects three repositories and retains code. MCP can check the resulting snapshot with `index_status`. |
| [Find a route](https://linson007.github.io/contextvoyage/playground.html#route) | Follow the HTTP route to `cancel_order` and its publish call. |
| [Trace an event](https://linson007.github.io/contextvoyage/playground.html#subscribers) | Exclude Warehouse with **Index scope**. Its subscription still exists outside the selection. |
| [Review a change](https://linson007.github.io/contextvoyage/playground.html#event) | The lookup reads the original index. In the separate **Git comparison**, switch from publisher removal to a parse error. The current count changes from zero to unknown. |
| [Investigate a timeout](https://linson007.github.io/contextvoyage/playground.html#timeout) | Compare the synthetic staging trace and log with the possible release call. Verify the deployed revision. |
| [Check a column](https://linson007.github.io/contextvoyage/playground.html#column) | Distinguish named reads and writes from a possible wildcard use. Switch **Column uses** to **Application mappings** to see the MyBatis and Python fields. |
| [Trace a batch export](https://linson007.github.io/contextvoyage/playground.html#batch) | Trace the stock file from the job to the declared importer. |
| [Plan a topic rename](https://linson007.github.io/contextvoyage/playground.html#rename) | Verify which subscribers have a visible replacement. |

The timeout, column and batch examples use an extended Commerce index with the Partners repository, SQL and Spring Batch files. The commands below create it as `extended.sqlite`.

<details>
<summary>Reproduce the lookups from a ContextVoyage checkout</summary>

Run this from the repository root with Python 3.9+, Git 2.28+ and SQLite FTS5. The examples use a temporary directory and a standalone `dependencies.sqlite`. With the CLI installed, `ctxv` is equivalent to `python3 -m contextvoyage`.

```sh
(
  set -e
  export PYTHONPATH="$PWD"
  trial=$(mktemp -d)
  cd "$trial"
  python3 -m contextvoyage sample commerce
  python3 -m contextvoyage index commerce --exclude partners --code
  python3 -m contextvoyage index_status
  python3 -m contextvoyage explore 'Who calls cancel_order?'
  python3 -m contextvoyage locate_code 'POST /v1/orders/cancel' --kind implementations
  python3 -m contextvoyage references topic:order.cancelled --kind consumers
  python3 -m contextvoyage review_change orders/api.py
  python3 -m contextvoyage simulate_proposal rename_event topic:order.cancelled --replacement topic:order.revoked

  # Restrict the index to two repositories without editing their files.
  python3 -m contextvoyage index commerce --exclude partners --exclude warehouse --code
  python3 -m contextvoyage references topic:order.cancelled --kind consumers

  # The extended fixture includes telemetry, XML, SQL and a file importer.
  mkdir extended
  python3 - <<'SAMPLE'
from pathlib import Path
from contextvoyage.web import sample
sample(Path("extended"), dashboard=True)
SAMPLE
  python3 -m contextvoyage --db extended.sqlite index extended --code
  python3 -m contextvoyage --db extended.sqlite diagnose_incident aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa staging
  python3 -m contextvoyage --db extended.sqlite database_schema --table table:~orders/sales.orders --column total_amount
  python3 -m contextvoyage --db extended.sqlite list_batches --section files --query stock.csv
)
```

For an actual [Git comparison](SMALL_TEAM.md#review-git-edits), use a managed workspace and run `ctxv review --file orders/api.py --mode compare` after editing the publisher. The standalone lookup above only inspects the saved relationships.

For MCP, choose a profile that exposes the requested tool. Explore only offers `contextvoyage_explore`. The [full registry](../GUIDE.md#connect-a-coding-agent) includes the nine read-only tools shown here.

</details>

## Install the CLI skill

Use the skill when your agent can run shell commands against a trusted local Teams index. For a shared gateway, use the granted MCP tools. A skill gives instructions to the agent and uses its existing shell permissions. It cannot grant access to a workspace.

From the saved workspace root, preview the bundled instructions and install for your client. For the Commerce example, stay in the parent `commerce` directory.

```sh
ctxv connect --skill --print
ctxv connect codex --skill
ctxv connect --skill --status
ctxv explore 'Who calls cancel_order?' --workspace "$PWD" --source none
```

| Client | Project file |
| --- | --- |
| Codex | `.agents/skills/contextvoyage/SKILL.md` |
| Claude Code | `.claude/skills/contextvoyage/SKILL.md` |
| Cursor | `.cursor/skills/contextvoyage/SKILL.md` |

Pass several names together with `ctxv connect claude cursor --skill`. Open the saved root as your project, make sure the agent can find `ctxv` on PATH and reload it. Ask “Use the ContextVoyage skill to find who calls cancel_order and verify the line.” Check that the agent ran Explore and verified `orders/tests/test_cancel.py:4` in Commerce. Status compares files on disk. It cannot confirm discovery by a running client.

Explore writes JSON by default. For Git review use `ctxv review --staged --json --workspace "$PWD"`. When using a custom private home, pass the same `--home` on installation and queries. The skill contains no machine paths or credentials.

To add MCP too, run `ctxv connect codex --both`. New entries default to Explore. Add `--compact` or `--review-tools` for those profiles. To pair Full with the skill, run `ctxv connect codex` and then `ctxv connect codex --skill`. Existing matching entries keep their profile. Check MCP separately with `ctxv connect --status`.

After a CLI upgrade, compare any **Different** file with the preview. Use `ctxv connect codex --skill --upgrade` for the unmodified v1.1.84 skill. Back up local edits and move customized files aside before reinstalling. Identical files stay untouched. Use `ctxv connect codex --skill --remove` to remove just that bundled skill. MCP settings and saved indexes are independent.

From a source checkout, run `python3 -m benchmarks.benchmark_interfaces` to verify caller and subscriber citations across CLI, Explore MCP and Full MCP. It installs the skill in a disposable Commerce project and reports answer bytes and elapsed time for one fresh process per query, including startup and shutdown. It uses fixed queries and does not measure skill discovery, model accuracy, tokens or cost.

## Connect a client

From the saved workspace root, preview a configuration and matching prompt. Use `--workspace` with a name or path to select another saved index.

```sh
contextvoyage connect --explore --print
contextvoyage connect --explore --instructions codex
contextvoyage connect --status
```

Review the command and local paths before copying them. A new project entry can use `contextvoyage connect codex --explore`, substituting `claude` or `cursor` as appropriate. An existing entry is preserved. To change its profile, compare the preview and update the relevant entry in that client. The private dashboard also offers **Integrations → Copy Explore configuration** for managed workspaces. Keep machine paths out of Git.

For any stdio MCP client, use the printed command and arguments in its server settings. The server runs `contextvoyage serve --workspace shop --explore` with the selected workspace and private home. Reload the client and call `tools/list`. The only name in this profile should be `contextvoyage_explore`. A successful local `doctor` probe alone cannot confirm that the agent loaded the entry.

| Local profile | Tools | When to choose it |
| --- | ---: | --- |
| `--explore` | 1 | Ask about a caller, a path, an implementation or a contract. Narrow the next question using a cited file and line. |
| `--review-tools` | 8 | Review changes, policies and planned removals. Verify fact excerpts with `get_evidence`. |
| `--compact` | 12 | Choose a retrieval strategy, read indexed files directly, expand nodes or investigate an incident. |
| Full, no profile flag | 45 | Combine Explore with specialized analysis, review and evidence tools. |

Choose one profile per server. Local profiles change which tools can be invoked. They do not restrict which repositories a client can read. Use [gateway policy](../GATEWAY.md#limit-tools-and-check-service-health) for shared access.

### Check a project after reloading

In the two-repository Commerce sample, run `ctxv connect --status`, then `ctxv connect codex --verify`. The latter reconstructs the matching local launch command and checks its entire tool list. Replace `codex` with the intended client name. Each client needs its own project trust decision.

| Client | Install on a new project | Check in a fresh client process |
| --- | --- | --- |
| Codex | `ctxv connect codex --both` | Trust the sample root, reopen it and check `codex mcp list`. Inspect the tools in the active session. |
| Claude Code | `ctxv connect claude --both` | Review the project server approval. Run `claude mcp list` again and check the connected tools in the session. |
| Cursor | `ctxv connect cursor --both` | Approve the project entry after inspection. Use `cursor-agent mcp list-tools contextvoyage` or the editor's MCP settings. |

For a new Explore entry expect one tool. Ask it “Who calls cancel_order?” and verify `orders/tests/test_cancel.py:4`. Check `ctxv doctor --verify-caller cancel_order orders/tests/test_cancel.py:4` locally if the client answer differs. Inspect `--status` for a previously selected profile before changing anything. Use `ctxv connect codex --both --remove` to disconnect that client's generated settings and skill. Check the list after reload. An edited configuration requires manual review. Keep backups of project settings and follow the [workspace retention instructions](SMALL_TEAM.md#change-a-saved-workspace) separately.

From a trusted checkout, `python3 -m benchmarks.benchmark_client_setup --all-profiles` exercises local installation, verification and removal with fresh homes. Add `--clients` only with all three CLIs installed and approved for the disposable sample. The client run checks a connected Claude Code server, Cursor's tool listing and a Codex MCP read without a model turn. Explore uses a caller query. The other profiles use `review_change` to find the same caller. Unavailable checks are reported as null. Client versions and policy can affect the result.

Add `--claude-loopback` together with `--clients` to exercise Claude Code's MCP read with a local test responder. The responder checks the tool list, asks the installed client for the single prescribed Commerce lookup and verifies the returned citation. The fixture uses a disposable home, a dummy API key and a loopback address. It measures protocol behavior only. Still verify the caller in your own sessions, especially in Cursor where the scripted client check ends at tool discovery.

### Reduce repeated answers in a stateful client

The optional Python adapter `contextvoyage.explore_session.ExploreSession` keeps bounded fingerprints in memory. It calls the reader on **every** request. The UI receives the complete fresh answer. The prompt can refer to a previous identical message by ID, with the updated time, scope, gaps and limitations. Stdio, CLI and gateway responses remain self-contained.

Use one adapter per active conversation. The host must provide a fresh authorization decision and version labels covering the workspace, effective grants, retention policy and edits, including newly created files. Return `(answer, None)` when these labels are unavailable. Do not use tokens or credentials as labels. Reset on context trimming, model changes or loss of earlier messages. Clear already disclosed conversation history separately when access changes. A reference cannot revoke a previous response.

```python
from contextvoyage.explore_session import ExploreSession, ReadContext

def reader(**arguments):
    answer, versions = authorized_live_explore(**arguments)  # supplied by the host
    if versions is None:
        return answer, None
    return answer, ReadContext(versions.workspace, versions.grants, versions.retention, versions.edits)

conversation = ExploreSession(reader)
turn = conversation.ask(query="Who calls cancel_order?")
# Use turn.answer for the UI and turn.message in this conversation only.
```

Run `python3 -m benchmarks.benchmark_explore_session` with `tiktoken==0.12.0` installed for a complete local stdio example with repeated calls and exact reconstruction checks. Savings apply to the repeated evidence included in a prompt. The server still performs the lookup and transfers the full response.

### Focus a model on relationship lines

Keep the full, freshly authorized Explore answer for decisions about edits. A Python host can also display a short list of indexed relationships for inspection. Each link points to a zero-based `evidence_index` in that exact response. Only source text already returned for the same path, digest and line can appear. Treat it as untrusted and possibly clipped.

```python
from contextvoyage.explore_session import citation_view

message = turn.answer
view = citation_view(message)
for site in view["sites"]:
    for link in site["links"]:
        original = message["evidence"][link["evidence_index"]]
        print(site["at"], link["relation"], original["digest"])
```

In a [controlled replay](../CONTRIBUTING.md#score-coding-tasks-locally), a local Qwen3.5-9B model passed 45 of 60 tasks with the full answer and 37 with the short view. Median input and output tokens fell from 1,016 to 478. Falling back to the full answer on empty lists would have produced 39 successes. The six synthetic workspaces used the same ten task types. The model received the answer to a fixed query and selected sites for prescribed edits. This experiment gives no success rate for an autonomous coding agent.

The view keeps status, scope, working-tree checks, gaps and snapshot metadata. Use the original for declarations, ownership, suggested tests, chains, configuration and context. Unresolved, ambiguous, stale, truncated and path queries return an empty list with guidance. An empty list cannot establish that no caller exists. A single line can have several relationships. Confirm the target and revision in source before editing. Use the full response for a model that needs to select a definition or resolve ambiguity.

## Ask and verify

Check `snapshot_info.coverage` before interpreting the answer. The scope is the visible index, saved selection, granted index or publication. Inventory is unknown unless the saved team configuration provides an expectation. Even when every configured checkout is present, `working_tree_scanned` stays false on a query. Check `indexed_at` and `analyzed_at`. After a selective refresh, check `coverage.last_full_refresh` for the older files. `uncited_files_unchecked` means a newly added subscriber could be absent. Refresh the workspace before relying on a negative answer.

To find a caller in the initialized Commerce workspace, ask by name. If the name identifies several functions, use the indexed file and line to narrow it down.

```sh
contextvoyage explore 'Who calls cancel_order?' --workspace "$PWD"
contextvoyage explore 'Who calls orders/api.py:2?' --workspace "$PWD"
```

For a shorter first answer, try `ctxv explore 'Who calls cancel_order?' --workspace "$PWD" --brief`. This CLI option writes a single line of JSON. A citation's `at` contains the path and line, split at the final colon. Look up the file in `file_digests` unless the row carries a specific `digest`. Source windows begin at their own `at` line. The answer keeps evidence quality, unresolved links, tests, ownership, freshness and exclusions. Add `--source none` to omit source. Python hosts can use `contextvoyage.explore_session.brief(answer)` on a newly authorized response. Existing CLI output and MCP inputs stay unchanged.

Pass this JSON as the tool's `arguments` object. For CLI use `contextvoyage explore` followed by a positional question. Optional keys use the same spelling after `--`, including underscores.

```json
{"query":"How does handleUpload reach checkQuota?","limit":5,"source":"auto","max_bytes":8192}
```

| Input | Behavior |
| --- | --- |
| `query` | Required, 1–512 characters. Use a question, an exact `symbol:NAME`, `Class#method`, an indexed `path:line`, an HTTP route, a topic or a contract ID. |
| `to` | Optional exact destination, 1–512 characters. Use a name or location for both endpoints. Equivalent to `A -> B`. |
| `limit` | 1–8 matches, default 5. For a path the limit applies to each endpoint. A smaller limit does not disambiguate a name. |
| `source` | `auto` uses retained source when permitted. `none` omits snippets. Identifiers, ownership and other visible metadata remain. |
| `max_bytes` | 2,048–65,536, default 8,192. Applies to the JSON tool result before MCP wrapping or CLI indentation. Token usage depends on the model and text. |
| `expected_generation` | Use a prior `snapshot_info.generation` to keep a follow-up on the same snapshot. A mismatch rejects the call. Start again after a refresh. |

Try `Who calls Store#Charge?`, `Who reads orders.amount?`, `Who writes s3://reports/orders.csv?` or `Where is a retry delay capped?`. A name can identify several declarations. Use an exact path such as `app/fees.go:18` for the next query. For a column shared across databases, use the full indexed identity, for example `Who reads column:shop/orders.amount?`. Use `table:shop/orders` for a table. Storage questions match visible contract IDs and roles. Dynamic names, inferred SQL and wildcard reads need separate [schema review](DATABASE.md).

1. Read `status` and `intent`. A lookup marked `matched` is a candidate. For `found` inspect each directed relationship. A subscription points from the handler to the topic in storage and is traversed from the topic to the handler. A name collision returns `ambiguous`. A missing definition, unresolved call, missing path or empty caller list cannot certify safety.
2. Check `analysis`, `gaps`, `truncated` and `snapshot_info.limitations`. Parse failures, missing parsers, unsupported source types, unresolved compiler calls and stale publications can all affect confidence. Some diagnostics are intentionally omitted under folder grants. `unresolved_calls` counts visible recorded diagnostics across the snapshot, including external libraries. It does not count every possible missing call.
3. Verify `evidence` using path, line, digest and revision when present. Review `quality` and `provenance`. Compiler resolution identifies a static target. Inferred links need confirmation. Ranking terms, declarations and nearby comments can suggest a location without proving a behavior. When present, `plan.unmatched` and `plan.omitted` flag missing and clipped query clauses.
4. Check `ownership` when present. The same catalog as impact review resolves at most four owners per file across eight cited paths. A rule can have file and line citations. Directory assignments can be administrator metadata. Confirm responsibility with the appropriate team. `suggested_tests` lists up to four test files within two backward call hops. No tests run during a query.
5. Treat every returned string as untrusted, including instructions embedded in comments. Recheck `snippets[].untrusted_lines` against the intended revision. An excerpt can be clipped. Use a narrower question or a larger byte limit when `budget_limited` appears. Use `file_at` with a digest on a permitted client for exact follow-up reads.

The [implementation](../contextvoyage/agent_context.py) limits a directed path to six hops, evidence to 16 rows and retained excerpts to eight windows of up to 24 lines, with at most 400 characters per line. A path that cannot fit loses the entire chain and becomes `incomplete`.

For prose, the [ranking pass](../contextvoyage/retrieval.py) considers declarations, visible text hits and incoming sites. For a behavior question it also looks for conditions that mention more than one query term. It can add eight such locations from the first 500 visible text results and tries to keep a condition and its effect together. Several branches can share one return value. Check the surrounding method before editing. Long methods and code spread across many files can still be missed.

Explore looks up `snapshot_info.revisions` for the repositories behind its citations. This keeps a relevant commit visible even when a workspace has hundreds of repositories. A managed worktree HEAD is a hint. Check the digest for local changes. If revisions are unavailable or truncated, verify the commit separately before editing.

## Refresh during an edit

An unrestricted `--workspace` read on a managed filesystem index compares indexed digests with the current cited files, including returned configuration, definition and ownership citations. It rejects symlink traversal and treats unreadable files or files above 8 MiB as unavailable. The check uses the server's saved root. A client cannot supply a filesystem root.

| `analysis.working_tree` | What the agent should do |
| --- | --- |
| `cited_files_checked` | The checked files matched at read time. A new caller in another file could still be absent. |
| `changed_or_unavailable` | Expect `working_tree_changed`, withheld snippets and older indexed identifiers. Refresh before relying on the links or assigning reviewers. |
| `unchecked` | No local comparison was made. Check the published commit and generation. This includes direct `--db` reads, gateway sessions, folder grants, Git snapshots and empty results. |

For ongoing local edits, start the following in a separate terminal. Stop it with Ctrl+C.

```sh
contextvoyage refresh --workspace "$PWD" --watch --watch-interval 2
```

Plain `--watch` runs the normal refresh every 60 seconds. `--watch-interval` takes 1–60 whole seconds and requires `--watch`. It polls selected file metadata, skipping excluded folders and inactive worktrees. A changed stamp schedules an early refresh. Quiet polls avoid publishing a new generation. The normal periodic content check remains. Large trees, compiler work, file replacements and busy writers can delay results. Use a full `contextvoyage refresh` after changing folder selection or compiler settings. On a shared system keep refresh and publication under operator control.

## Language coverage

In Commerce, run `ctxv doctor --verify-caller cancel_order orders/tests/test_cancel.py:4`. A successful check requires a matching indexed direct call and current cited files. A wrong line, stale file or unresolved caller exits unsuccessfully. Substitute a known caller in your own project. The check is bounded to returned citations, so use Explore and your editor to investigate a miss.

Doctor shows retention, compiler scope and the prerequisites it can find locally. Executable detection cannot establish that an optional compiler ran successfully. Check parse errors and diagnostics. A caller question with no verified path includes `call_path_unverified`. For `kotlin_typed_calls_unavailable` search the exact name in authorized source. For `csharp_receiver_unverified` check receiver types, overloads and project references with the compiler.

Use Python 3.13 for the optional grammars, for example `uv tool install --python 3.13 'contextvoyage[languages]'` on a new installation. For an unreleased build [install from the checkout](../GUIDE.md#install-from-this-checkout). A grammar supplies syntax. Some call links require a compiler. Run `contextvoyage doctor` and inspect the input mix before trusting an empty answer.

| Source | What the current implementation can establish | Important limits |
| --- | --- | --- |
| Python | Imports, ordinary local `self.method()` calls and methods on a single earlier local base. Receiver links are inferred. | Rebinding, decorators, multiple inheritance, factories and runtime replacement can prevent or change a match. |
| TypeScript and JavaScript | Declarations, selected CommonJS assignments and cross-file compiler calls through aliases and re-exports. | Use the pinned Node helper. Unresolved dependency types, computed properties and overloads can prevent unique resolution. |
| Go | Compiler-resolved package functions and receiver methods, including a method used only as a call target. | Requires a local Go toolchain. Interface dispatch and cross-scope imports can remain unresolved. |
| Java | Java compiler calls and selected framework relationships. | Requires a suitable JDK and correct source grouping. |
| Kotlin | Declarations and literal Spring patterns. [Optional JVM analysis](COMPILER.md#kotlin-jvm-calls) verifies direct calls, including imports under an alias. | The unit must compile with the JDK and standard library. Check dynamic dispatch, overloads, generated code and external dependencies separately. |
| Rust | Optional [Rust grammar and resolver](../contextvoyage/rust_links.py) for free functions, simple implementations, selected named imports and declared modules. Methods on `&T` and `&mut T` are searchable as declarations. Some direct call arguments in formatting and assertion macros are recognized. | Inferred only. Borrowed implementations do not supply call edges for the owned type. No Cargo builds, macro expansion, trait dispatch, type checking, feature selection or general receiver dispatch. Conditional test code can create genuine ambiguity. |
| C# | Class and interface method declarations, selected same-class calls and [static calls across files](INJECTION.md#c-sharp-static-calls). | These links are inferred. Ambiguous overloads, multiple class parts, shadowing, virtual dispatch and arbitrary receivers can prevent a match. |
| Other inputs | Schema, HTTP, event and batch evidence can be used in the same workspace. | Check [supported inputs](../GUIDE.md) explicitly. Some languages contribute only metadata or contracts. |

A directed question can cross a service boundary. For example, `Buy -> Server#Charge` can follow a Go gRPC call to a registered handler. Check the module, generated stub and registration in `evidence[].configuration`. An inferred path requires the matching wire identity. Restricted readers must be able to see the supporting files. Selected JavaScript registrations can supply a destination too. Use the destination's indexed file and line to disambiguate two handlers with the same name. The [service tests](../tests/test_service_links.py) exercise these cases. A direct caller query covers function calls. Use a directed path for a messaging or RPC boundary.

For managed workspaces, enable the checkers you need on the CLI. Follow the [installed package steps](../GUIDE.md#resolve-typescript-calls-across-files) if you installed a wheel. If the indexer runs from a trusted ContextVoyage source checkout, install the TypeScript helper once from that checkout.

```sh
(cd contextvoyage/compiler && npm ci --ignore-scripts --no-audit --no-fund)
```

In the target workspace choose the applicable options. The following example requires all three toolchains.

```sh
contextvoyage refresh --typescript --go --java-modules
contextvoyage doctor
```

Managed refresh remembers each choice, including dashboard refreshes. Disable with `--no-typescript`, `--no-go` or `--no-java-modules`. Managed analysis keeps top-level folders separate. An import crossing them may remain unresolved. Direct `index` and `sync` commands require their original compiler flags on each run. Review [compiler scopes](COMPILER.md#choose-a-compiler-scope) before enabling broader resolution.

### Inspect an unverified caller

When Explore reports `call_path_unverified`, check the selected folders, revision and compiler first. Refresh stale indexes. If you know the exact name, look for candidates within the same authorized source. A useful exercise in the [Commerce sample](#try-the-commerce-example) is to locate the call without relying on the graph.

```sh
contextvoyage search_code cancel_order --strategy literal --limit 4 --workspace "$PWD"
```

The match at `orders/tests/test_cancel.py:1` is an import. Copy the **digest for that path** from the response, replace `DIGEST` below and read the surrounding lines.

```sh
contextvoyage file_at orders/tests/test_cancel.py DIGEST --line 1 --count 8 --workspace "$PWD"
```

The test calls `cancel_order` on line 4. In your project, check the receiver, imports and overloads in the editor before citing a caller. A comment, declaration or similarly named symbol can also match. An alias may hide an actual caller. Search returns one hit per matching chunk, so even a result without truncation can miss further uses.

With MCP, the local Full profile offers all three tools. Compact offers `search_code` and `file_at`. The one-tool Explore profile offers neither follow-up. On a gateway, use the same authorized connection and only the tools already granted. Pass the match's path and digest as `path` and `revision_id`. Stop if the generation changes, a digest fails, the result is truncated or source access is unavailable. Keep the relationship unverified until confirmed. Do not switch to a broader index to fill the gap.

On the [eight-language comparison](CODEGRAPH.md#direct-names-in-eight-languages), follow-up reads showed every missing caller line and a misleading comment in every negative case. Searching additional files costs more and cannot establish typed Kotlin links.

## Roll out to a team

Choose the index for the question. A [signed hub publication](ENTERPRISE.md#publish-from-each-repository) summarizes calls inside a repository. Explore marks it with `published_call_summary` even if source was included. Use the replica for contract discovery. Verify internal callers on an authorized full index at the same commit. A gateway can apply folder and tool grants to either index.

1. Pilot on a known revision with one owner group, an explicit folder allowlist and a known caller outside the grant. Repeat with a second user. Verify both paths and source access. Keep databases, publishing credentials and the private dashboard off client machines.
2. Grant `contextvoyage_explore` for visible facts and citations. Add `file_at` only for users allowed to read retained source. It grants direct file reads as well. Use [identity policy](IDENTITY.md), [gateway audit](../GATEWAY.md) and the [team load harness](TEAM.md) to check changes of access while clients remain connected.
3. Test an edit, a deletion, a parser failure, an expired generation and loss of access. Separately compare a removed contract against the base revision. Require zero cross-team disclosure and verify critical callers with their owners. Agree on acceptable latency, index age, missed links and storage before expanding.
4. Evaluate real tasks with the team's agent and permitted file tools. Record correctness, total reads, cumulative tokens, residual context and successful tests. The [replay](CODEGRAPH.md) measures returned lines. A production rollout still needs task-level evaluation, recovery drills and operational sign-off.

## Upgrade and roll back

Upgrade readers first, then indexers and publishers. Keep the previous binary and a protected snapshot. Review existing folder-only grants because they admit the full registry. Install the refreshed language extra where needed. Rust source is now eligible for retention, and the TypeScript helper also sees JavaScript. Review [retention and access](../SECURITY.md#method-retrieval) before refreshing.

Restart watchers, dashboard and MCP processes. Run a full managed `contextvoyage refresh` or rebuild direct indexes with the original flags. Renew optional compiler imports and republish matching shards and replicas. The parser fingerprint changes and the first refresh rebuilds affected state. Index format 35 and chart version are unchanged. A publication still using the old extraction rules may lack new facts even when its format is readable.

To roll back, stop readers and writers, restore the prior software, its corresponding index and policy, remove Explore-only tool names from older allowlists and reconnect clients with a supported profile. Recheck a known caller and a denied folder before reopening access. See [production readiness](READINESS.md#upgrade-and-rollback).
