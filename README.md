# ContextVoyage

**A context engine for your codebase.** ContextVoyage builds a searchable graph of code, APIs, events and databases across local repositories. Developers and coding agents can follow file and line citations in the CLI, dashboard or [MCP tools](architecture/SYSTEM.md).

In the [Commerce review](https://linson007.github.io/contextvoyage/dashboard.html?view=review), removing an event publisher leaves zero linked consumers in the new revision. Compare revisions to find both former subscribers, their owners and suggested tests.

[Try the agent demo](https://linson007.github.io/contextvoyage/playground.html) · [Get started](https://linson007.github.io/contextvoyage/docs.html#quick-start) · [MCP reference](https://linson007.github.io/contextvoyage/tools.html)

For Spring Boot and Spring Batch, [trace a batch export](https://linson007.github.io/contextvoyage/dashboard.html?view=batches) from its XML or Java definition to a file reader. [Run the local example](architecture/BATCHES.md) to check launchers, steps and cross-repository impact, or [find a job by its configured name](architecture/BATCHES.md#check-a-configured-job-name).

## Quick start

[Try the Commerce sample](#review-two-repositories), [use your own repositories](GUIDE.md#install-it-yourself) or [choose a coding agent profile](https://linson007.github.io/contextvoyage/setup.html). In the sample, adding Warehouse reveals a second subscriber without changing any code.

On macOS or Linux, run these commands in a trusted repository or the parent folder of several checkouts. The core CLI needs Python 3.9+ and SQLite with FTS5. No API key, hosted database or LLM is required.

```sh
uv tool install contextvoyage
contextvoyage init
```

Choose **Set up Teams**, review the folders and confirm. For Java, Kotlin, C#, Go, Rust, JavaScript, TypeScript or YAML, install with `uv tool install --python 3.13 'contextvoyage[languages]'` instead of the first command.

ContextVoyage stores searchable source in a local SQLite index. Keep the dashboard link private. Each connected agent can read every selected repository.

## Ask a coding agent

Choose how to work from the saved workspace root. For **CLI + Skills**, run `ctxv connect codex --skill` and reload your agent. For **MCP**, run `ctxv connect codex --explore`. Use `--both` to install the skill alongside MCP. Substitute `claude` or `cursor` for Codex. [Preview the skill and check installation](architecture/AGENT_CONTEXT.md#install-the-cli-skill).

From an indexed workspace, use a symbol, a path or a question. Replace the example names with ones in your project.

```sh
contextvoyage explore 'Who calls checkout?' --workspace "$PWD"
contextvoyage explore handleUpload --to checkQuota --workspace "$PWD"
contextvoyage connect --explore --print
```

[Explore](architecture/AGENT_CONTEXT.md) gives an agent one MCP tool, `contextvoyage_explore`. [See the Commerce answer](https://linson007.github.io/contextvoyage/playground.html#caller) to “Who calls `cancel_order`?” and check the suggested test at `orders/tests/test_cancel.py:4`. Existing MCP entries keep their profile.

For a new project, choose Review for indexed change reviews, Compact to look up methods and read retained source, or Full for the entire tool registry. A profile controls the available tools. The selected repositories determine the readable scope.

Use [exact relationship lines](architecture/AGENT_CONTEXT.md#check-exact-relationship-lines) to separate a call from an import, a subscriber from a publisher or a database read from a write. [Compare first answers with CodeGraph](architecture/CODEGRAPH.md) or [try a two-repository example](#review-two-repositories).

## Run a first review

Edit a supported file in a checkout with at least one commit. From the workspace where you ran `init`, check coverage and review your changes.

```sh
contextvoyage doctor
contextvoyage review --explain
```

Check for skipped files and parse errors before interpreting an empty result. Open a cited caller, confirm its owner and run the suggested tests. To review only what you staged against HEAD, use `contextvoyage review --staged --explain`.

Working against a central release? [Compare an authorized release snapshot with your private proposal](architecture/ENTERPRISE.md#compare-a-private-proposal-with-published-callers). No local changes go to the portal. A complete traversal covers only visible indexed links. Refresh after adding files.

For [private event changes against a live release](architecture/ENTERPRISE.md#compare-live-topics-with-private-changes), an authorized developer can keep only Orders locally and still see which published subscribers would lose their link. This optional CLI comparison needs a separately enabled HTTPS gateway and token scope.

Reviews leave the saved index intact. Run `contextvoyage refresh` after editing to update it, then `contextvoyage web --workspace "$PWD"` from the workspace root to explore the dashboard.

## Review two repositories

To try the CLI without indexing your own code, run this example with Git 2.28+ in a directory where `commerce` doesn't exist. It creates four sample checkouts and indexes only Orders and Shipping.

```sh
contextvoyage sample commerce
cd commerce
contextvoyage init --only orders --only shipping --yes --client none
contextvoyage doctor --verify-caller cancel_order orders/tests/test_cancel.py:4
contextvoyage explore "Who consumes order.cancelled?" --workspace "$PWD"
contextvoyage team-review --workspace "$PWD" orders/api.py
```

Check that the Orders test calls `cancel_order` at line 4. Look for the `order.cancelled` subscriber at `shipping/listener.py:1` and its owner, `team:shop/shipping`. [Add Warehouse](GUIDE.md#review-two-repositories) to see a second subscriber and learn how to find previous consumers after removing the publisher. [Remove the sample index](GUIDE.md#manage-repositories-and-delete-a-workspace) when finished.

## Plan a change before editing

Open **Change Planner** in your Teams dashboard or [try the Commerce scenario](https://linson007.github.io/contextvoyage/dashboard.html?view=planner). [Analyze a ticket in the CLI](GUIDE.md#plan-a-change-from-a-ticket) with `contextvoyage ticket --workspace "$PWD" "Cancel an order"`. Confirm suggested files with `--path` and save a private Markdown, HTML or JSON report. With retained source, `--rules` flags simple Python comparisons followed by a raise or a call. Verify these candidates by hand. Dynamic conditions and indirect effects can be missed.

## Check a database change

Open **Explore → Database** or [try Commerce](https://linson007.github.io/contextvoyage/dashboard.html?view=database). Choose `sales.orders` and then `total_amount` to see its declaration, ORM properties, MyBatis reads and writes, and a wildcard query to check manually. [Run the review from the CLI or MCP](architecture/DATABASE.md#reproduce-a-review-locally) with a migration that sets `search_path` and a mapper that names the schema explicitly.

## Find methods from a question

ContextVoyage provides local code intelligence and context retrieval for AI agents. Ask a question through the CLI or MCP and follow the method citations into the indexed source. From this repository, try the [method context walkthrough](architecture/CONTEXT.md#retrieve-method-context).

```sh
db=$(mktemp -d)/example.sqlite
contextvoyage --db "$db" index example --code --region-chunks
contextvoyage --db "$db" locate_code 'Where do we release inventory after an order is cancelled?' --kind context --limit 1
```

The first match is `release_inventory`. Its evidence cites the cancellation subscription and the warehouse request. Your agent can verify those lines with `file_at` and use them to answer the question.

Ask `Who consumes order.cancelled?` with `--kind context` to find both subscribers. For Java listeners using a Spring property, check `resolved_target` and `configuration`. [Compare agent outcomes](architecture/SHADOW.md#compare-agent-outcomes) using paired coding, review and incident cases.

For a question with several parts, try [planned lookup](architecture/CONTEXT.md#plan-a-multi-part-lookup) with `--kind planned`. It can retry weak matches once and identifies unanswered parts. [Compare the measured tradeoffs](architecture/SHADOW.md#evaluate-planned-lookup) before changing your agent defaults.

## Connect a coding agent

Run `contextvoyage connect` in the workspace to configure Claude Code, Codex or Cursor. Reload the client and approve the MCP server if prompted. With Explore, [ask a coding question](#ask-a-coding-agent). With Full, try this question.

> Use ContextVoyage index_status to check coverage. What could break if I change the function at my cursor? Cite files and lines and flag anything you cannot verify.

For agent-led installation, open a trusted project and paste this prompt for Explore or [choose another profile](https://linson007.github.io/contextvoyage/setup.html#choose-a-profile).

```text
Read https://linson007.github.io/contextvoyage/setup.md and set up ContextVoyage in this repository with the Explore profile. For a new entry, use --explore. Preserve existing entries and report any mismatch.
```

## Learn more

- [Full guide](GUIDE.md) · [Choose what to index](GUIDE.md#choose-what-to-index) · [Upgrade ContextVoyage](GUIDE.md#upgrade-contextvoyage)
- [Team workflows](architecture/SMALL_TEAM.md) · [Enterprise on a computer, VM or Kubernetes](architecture/DEPLOYMENTS.md) · [Shared release checks](architecture/ENTERPRISE.md) · [Shared gateway](GATEWAY.md)
- [Publish a smaller read-only replica](architecture/OPERATIONS.md#compact-a-read-only-replica) · [Check search results and disk savings](architecture/READINESS.md#compare-refresh-and-storage)
- [FastAPI, NestJS and .NET dependency injection](architecture/INJECTION.md) · [Five applications checked in containers](architecture/ACCURACY.md#application-container-validation) · [Spring runtime checks](architecture/ACCURACY.md#spring-runtime-validation)
- [ASP.NET Core routes and callers](architecture/INJECTION.md#aspnet-core-routes) · [Route validation in two running apps](architecture/ACCURACY.md#aspnet-route-validation)
- [Spring closed world](architecture/SPRING.md#spring-closed-world) · [Compare calls in RocketMQ, TypeORM, Hangfire and Serilog](architecture/ACCURACY.md#cross-file-call-comparison) · [FluentValidation gaps](architecture/ACCURACY.md#fluentvalidation-call-comparison)
- [C# transaction saves and SQL](architecture/INJECTION.md#transaction-saves-and-sql) · [Array changes and subscriber reads](architecture/ACCURACY.md#cross-language-event-contracts)
- [Spring factory inventories](architecture/SPRING.md#spring-factory-inventory) · [Typed .NET events and EF Core mappings](architecture/INJECTION.md#typed-events-and-table-mappings) · [FastAPI call comparison with Repowise](architecture/ACCURACY.md#fastapi-call-comparison)
- [Spring dependency injection](architecture/SPRING.md) · [Java compiler analysis](architecture/COMPILER.md#java-method-resolution) · [Kotlin JVM calls](architecture/COMPILER.md#kotlin-jvm-calls)
- [Choose between ContextVoyage, Graphify and Repowise by task](https://linson007.github.io/contextvoyage/compare.html#scenarios) · [Compare call accuracy by repository](https://linson007.github.io/contextvoyage/compare.html#accuracy)
- [Choose repository, workspace or restricted compiler analysis](architecture/COMPILER.md#choose-a-compiler-scope)
- [Import SCIP calls](architecture/CONTEXT.md#refresh-compiler-exports-with-git) · [Compare 42,963 Java, TypeScript and Go call targets](architecture/ACCURACY.md#public-scip-replay)
- [How ContextVoyage works](architecture/README.md) · [Accuracy and limits](architecture/ACCURACY.md) · [Project updates](CHANGELOG.md)

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
