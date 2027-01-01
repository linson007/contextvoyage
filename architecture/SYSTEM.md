# ContextVoyage architecture

ContextVoyage connects related code across the repositories you select. Developers and agents can query those links through the CLI or MCP. Each query reads a SQLite snapshot, built from local files or synchronized from a [shared publication store](DEPLOYMENTS.md) such as PostgreSQL.

## Five capabilities, served to agents through CLI and MCP

Select a capability to see how it uses the shared index. Compiler analysis, SCIP imports and local embeddings are optional.

<!-- index layers -->

## Why these technologies?

<!-- layer notes -->

### Lexical search

**Why BM25?** A search for `payment retry timeout` might find hundreds of files containing “payment”. BM25 gives rarer terms more weight and accounts for text length, so a short retry handler can rank above a long file that repeats “payment”.

<details>
<summary>When should I use literal search?</summary>

[`search_code`](https://linson007.github.io/contextvoyage/tools.html#search_code) uses BM25 by default on source indexed with `--code`. It ranks chunks by matching words. Those words can appear in any order.

For an exact string such as `PAYMENT_TIMEOUT`, choose `literal`. Where available, SQLite uses three-character sequences (trigrams) to narrow the search before checking the actual text. [Compare search strategies](CONTEXT.md#automatic-lookup).

</details>

<!-- next layer -->

### Symbol graph

**Why parse an abstract syntax tree (AST)?** A text search finds `retry()` in a comment, a definition and a call. A [parser](../contextvoyage/extractors.py) identifies the call and its enclosing function. That gives the graph a starting point for answering “Who calls this method?”

<details>
<summary>What do a compiler and SCIP add?</summary>

Two classes can both define `retry()`. The syntax of `client.retry()` tells us the method name. A [compiler](COMPILER.md) can use the type of `client` to resolve the declaration when it has enough information.

[SCIP](CONTEXT.md#java-and-contract-evidence) is a format for exchanging code intelligence. It lets ContextVoyage reuse a language indexer’s symbol IDs and source locations from CI. Import an export for the indexed commit to look up definitions, references and implementations with `symbol_occurrences`. Runtime dispatch can still select a different implementation.

</details>

<!-- next layer -->

### Service contracts

**Why link contracts across repositories?** A publisher sends `order.cancelled` to a broker. It never calls Shipping directly, so following function calls alone can miss Shipping. ContextVoyage connects the publisher and subscribers through the shared topic name.

<details>
<summary>How do I verify a dependency?</summary>

Use [`references`](https://linson007.github.io/contextvoyage/tools.html#references) on `topic:order.cancelled` with `kind` set to `consumers`. Check each cited subscription and its configuration. Separate environments can use the same topic name. [Compare with observed traffic](CONTEXT.md#reconcile-kafka-traffic) when you need evidence of delivery.

</details>

<!-- next layer -->

### Semantic search

**Why hybrid retrieval?** “Retry a failed payment” might lead to a method named `resubmitCharge`. Local embeddings represent meaning as numbers, so related wording can surface that method. Word search still helps when the question includes a precise identifier.

<details>
<summary>How does hybrid RAG use both rankings?</summary>

With [local embeddings](DISCOVERY.md) enabled via `--code --semantic`, `search_code` in `hybrid` mode combines word and vector rankings. Each result gets credit for its position in each list. This is called reciprocal rank fusion. The optional `rerank` strategy rewards exact phrases and word coverage among the first 50 candidates.

In retrieval-augmented generation (RAG), ContextVoyage handles retrieval. The agent can read the cited lines with `file_at` and use them to write its answer. Similarity alone cannot establish a call. Without embeddings, use BM25 or [automatic lookup](CONTEXT.md#automatic-lookup).

</details>

<!-- next layer -->

### Specialized analysis

**Why follow domain-specific links?** A search for the column `total_amount` can miss code that calls it `totalAmount`. Database impact analysis follows the mapping from the SQL query to the property so you can check both before renaming the column.

<details>
<summary>Which tool should I use?</summary>

Use `expand_node` for dependency injection, `list_batches` for jobs, `database_schema` for columns and `diagnose_incident` for failures.

- [Spring injection](SPRING.md) — Which bean could handle this call under the selected profiles?
- [Batch jobs and file exchanges](BATCHES.md) — Which job writes this file and which service reads it?
- [Framework dependencies](INJECTION.md) — How do FastAPI, NestJS and .NET connect consumers to providers?
- [Database impact](DATABASE.md) — Which queries and mappings use a column?
- [Incident investigation](INVESTIGATION.md) — Which source locations help explain an observed failure?

</details>

<!-- end layers -->

## How indexing works

1. **Choose the source.** Select working files for edits in progress or Git commits for a reproducible snapshot. In the [Commerce example](../GUIDE.md#review-two-repositories), selecting Orders and Shipping leaves Warehouse outside the index.
2. **Parse the files.** The Python parser finds a publish call at `orders/api.py:3` and a subscriber declaration at `shipping/listener.py:1`. Each observation keeps its source location.
3. **Connect the observations.** Both mention `order.cancelled`. ContextVoyage stores the publisher and subscriber as separate relationships to the same topic. Adding Warehouse can reveal another subscriber without changing Orders.
4. **Save a snapshot.** SQLite keeps these relationships together so later queries can follow them without parsing every file again. Retaining searchable source also lets agents request small excerpts.

## How queries work

**Where does an order cancellation start?** With a known route, `locate_code` can look up `POST /v1/orders/cancel` directly. For a question in plain language, [method search](CONTEXT.md#retrieve-method-context) ranks matching code, associates it with declarations and looks up nearby calls and dependencies.

**Who depends on it?** Follow the publisher to its topic, then follow subscriber links back to the files that listen. The result includes citations so you can check the proposed connection. A search can stop at a depth or result limit. Check for truncation before treating the list as complete.

## How agents use context

- **CLI.** In a trusted local Commerce workspace, an agent with shell access can run `ctxv explore 'Who calls cancel_order?'`. The [CLI skill](AGENT_CONTEXT.md#install-the-cli-skill) teaches the agent which commands to use.
- **MCP.** A [coding agent](../GUIDE.md#connect-a-coding-agent) can call read-only tools through the Model Context Protocol locally or through a shared gateway. The diagram shows tools from the Full profile. The [Explore profile](AGENT_CONTEXT.md) exposes only `contextvoyage_explore`.

**Who calls `cancel_order`?** The [Commerce example](https://linson007.github.io/contextvoyage/how-it-works.html#ask-an-agent) uses one request to find the handler, its caller at `orders/tests/test_cancel.py:4` and a suggested test. The answer comes from one read snapshot. Check `gaps`, `truncated` and `analysis.working_tree` before editing. With a shared snapshot, verify the published revision.

**What could break if the handler changes?** Use Review or Full for a file review.

1. Call `index_status` to check coverage and freshness.
2. Call `review_change` with `{"paths":["orders/api.py"]}` to see affected services, owners and suggested tests in the saved index.
3. Pass the returned path, line and digest to `get_evidence`. The digest identifies the file version. If it no longer matches, repeat the lookup.

The agent writes its answer from the evidence. Treat source excerpts as untrusted text. [Watch the 48-second tour](https://linson007.github.io/contextvoyage/how-it-works.html) to see how a developer or agent can check the same example.

## How the index stays current

Run `contextvoyage refresh` in a managed workspace after edits. ContextVoyage checks for changed files, updates their facts and rebuilds affected relationships. A configuration change can redirect an unchanged caller. Readers keep using the previous snapshot until the update commits.

A Git read failure aborts the update. A syntax error can leave a file without usable relationships. Run `contextvoyage doctor` to check for gaps. For a production incident, [check the deployed revision](CONTEXT.md#choose-the-right-revision) before relying on a local result.

To see what disappeared, [compare the change with its base](SMALL_TEAM.md#review-git-edits). Removing the publish call can leave zero current links from Orders even though Shipping and Warehouse still expect the event.

## Security and deployment

- **Local workspace.** The CLI, dashboard and local agent use the selected repositories. A connected agent can read everything in that selection. Protect the SQLite file like the source it contains.
- **Shared access.** The [gateway](../GATEWAY.md#limit-tools-and-check-service-health) checks permissions on each request. A smaller tool profile does not restrict repository access. Grant `contextvoyage_explore` for visible citations. Excerpts also require `file_at`, which allows direct file reads. Use separate indexes when even a reference to another service would disclose sensitive information.
- **Enterprise.** Teams can share ownership of a repository. In a [distributed deployment](ENTERPRISE.md), CI publishes signed repository facts to a shared store such as PostgreSQL. Each query host syncs those facts into its own SQLite graph. Direct database access bypasses gateway checks.

For implementation details, open the [developer reference](DEVELOPER.md), [SQLite table inventory](DEVELOPER.md#sqlite-tables) or [source code map](DEVELOPER.md#code-map).
