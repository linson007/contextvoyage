import { commerceSource } from "./tour.mjs";

// Only checked requests and selected Commerce lines reach the page.
export function playgroundExamples(common, read, sample, scenarios) {
  const source = commerceSource(common, read);
  const {caller, explore, review, column, incident, route, subscribers, batch, rename} = sample;
  const {table, column: name} = column.params.arguments;
  const {trace, environment} = incident.params.arguments;
  const events = read("contextvoyage/sample.incident.jsonl").trim().split("\n").map(JSON.parse);
  const handler = source("orders/api.py", 2, "def cancel_order");
  const publisher = source("orders/api.py", 3, 'topic="order.cancelled"');
  const listeners = rows => rows.map(([path, line]) => source(path, line, '@broker.subscriber("order.cancelled")'));
  const both = listeners(sample.citations);
  const extended = {
    cliLabel: "CLI command · Extended Commerce sample",
    mcpLabel: "MCP request · Extended Commerce sample",
  };

  function signal(line, field, value) {
    const event = events[line - 1];
    if (event.trace !== trace || event.environment !== environment ||
        event.service !== "warehouse" || event[field] !== value)
      throw Error("Check the Commerce staging trace");
    return {
      file: `partners/timeout.incident.jsonl:${line}`,
      code: `warehouse · ${field} = ${value}`,
      href: `${common.repo}/blob/${common.sourceRef}/contextvoyage/sample.incident.jsonl#L${line}`,
    };
  }

  // Git comparisons come from the dashboard's disposable before/after checkouts.
  // The MCP request by itself only sees the publisher before the edit.
  function comparison(key, label) {
    const {previous_count, current_count, rows, tests} = scenarios[key].comparison;
    const owners = rows.map(row => row.previous.owners[0]).sort();
    if (owners.join() !== "team:shop/shipping,team:shop/warehouse" || tests[0].path !== caller.path)
      throw Error("Check the owners and suggested test in the Commerce comparison");
    return {
      label, result: `${previous_count} previous consumers → ${current_count ?? "unknown"} current consumers`,
      citations: [publisher, ...both, source(tests[0].path, tests[0].line, "import cancel_order")],
      answer: current_count === null
        ? "The publisher failed to parse. The current count is unknown. Fix the syntax and repeat the comparison before ruling out Shipping or Warehouse."
        : "Removing the publisher leaves no current links. Shipping and Warehouse still subscribe. Check the migration with both teams and run `test_cancel` before merging.",
    };
  }

  return [
    {
      id: "caller", label: "Find a caller", question: explore.params.arguments.query,
      request: explore, command: `ctxv explore '${explore.params.arguments.query}'`,
      citations: [source(caller.path, caller.line, caller.code), handler],
      answer: "The test `test_cancel` calls `cancel_order` with order ID `123`. Run that test after changing the handler.",
      link: ["Inspect the file", "files"],
    },
    {
      id: "index", label: "Build the index", question: "How do I index Orders, Shipping and Warehouse?",
      request: sample.status,
      command: "ctxv sample commerce\nctxv index commerce --exclude partners --code\nctxv index_status",
      cliLabel: "CLI setup in an empty directory", mcpLabel: "MCP status check after CLI setup",
      citations: [publisher, ...both],
      answer: "The CLI builds a searchable SQLite index for the three selected repositories. The status check reports seven files and no parse errors. Refresh after edits. MCP reads the index.",
      link: ["Inspect the workspace", "directory"],
    },
    {
      id: "route", label: "Find a route", question: "Where do we cancel an order?",
      request: route, command: `ctxv locate_code '${route.params.arguments.query}' --kind implementations`,
      citations: [source("orders/api.py", 1, '@app.post("/v1/orders/cancel")'), handler, publisher],
      answer: "Orders handles `POST /v1/orders/cancel` in `cancel_order`. The handler publishes the order ID on `order.cancelled`.",
      link: ["Browse APIs and events", "api"],
    },
    {
      id: "subscribers", label: "Trace an event", question: "Who consumes order.cancelled?",
      request: subscribers, command: `ctxv references ${subscribers.params.arguments.node} --kind consumers`,
      selector: "Index scope",
      variants: [
        {label: "Orders, Shipping and Warehouse", result: "2 visible subscribers", citations: both,
          answer: "Shipping and Warehouse both subscribe to `order.cancelled`. These declarations show who listens. Check traffic to confirm delivery."},
        {label: "Orders and Shipping only", result: "1 visible subscriber", citations: listeners(sample.limited),
          answer: "Only Shipping is visible. Warehouse still subscribes, but this index excludes its repository."},
      ],
      link: ["Follow the connections", "connections"],
    },
    {
      id: "event", label: "Review a change", question: "What breaks if I remove order.cancelled?",
      request: review, command: `ctxv review_change ${review.params.arguments.paths[0]}`,
      cliLabel: "CLI lookup before the edit", mcpLabel: "MCP lookup before the edit",
      selector: "Git comparison",
      variants: [comparison("removed", "Publisher removed"), comparison("unreadable", "Publisher parse error")],
      link: ["Open the review", "review"],
    },
    {
      id: "timeout", label: "Investigate a timeout", question: "Why is Warehouse timing out?",
      ...extended, request: incident, command: `ctxv --db extended.sqlite diagnose_incident ${trace} ${environment}`,
      citations: [signal(2, "http_status", 504), signal(3, "signal", "timeout"),
        source("warehouse/release.py", 3, "https://wms.example/release")],
      answer: "The staging trace links an Orders failure to an HTTP 504 and a timeout in Warehouse. The release call is a candidate. Verify the deployed revision and compare the caller’s deadline with downstream latency.",
      link: ["Inspect the trace", "traces"],
    },
    {
      id: "column", label: "Check a column", question: "Where is total_amount used?",
      ...extended, request: column, command: `ctxv --db extended.sqlite database_schema --table ${table} --column ${name}`,
      selector: "Column uses",
      variants: [
        {label: "SQL queries", result: "1 read, 1 write and 1 possible read",
          citations: sample.queries.map(([path, line], i) => source(path, line,
            ["total_amount AS amount", "SET total_amount", "SELECT *"][i])),
          answer: "The `find` query reads `total_amount` as `amount` and `adjust` writes it. Check `export` separately. Its `SELECT *` makes it a possible dependency."},
        {label: "Application mappings", result: "2 mapped fields",
          citations: sample.mappings.map(([path, line], i) => source(path, line,
            ['column="amount" property="totalAmount"', 'mapped_column("total_amount"'][i])),
          answer: "MyBatis maps the alias `amount` to `OrderSummary.totalAmount`. The Python model maps `total_amount` directly to `Order.total`. Check both fields before renaming the column."},
      ],
      link: ["Explore the schema", "database"],
    },
    {
      id: "batch", label: "Trace a batch export", question: "Who writes stock.csv and who reads it?",
      ...extended, request: batch, command: `ctxv --db extended.sqlite list_batches --section files --query ${batch.params.arguments.query}`,
      citations: [source("warehouse/stock.xml", 4, "nightlyStock"), source("warehouse/stock.xml", 7, 'writer="stockFile"'),
        source("warehouse/stock.xml", 18, "stock.csv"), source("partners/stock.contextvoyage.jsonl", 1, "declared_import")],
      answer: "Warehouse’s `nightlyStock` job writes `stock.csv`. Partners declares an import of that file. Check run records to confirm a specific delivery.",
      link: ["Follow the batch job", "batches"],
    },
    {
      id: "rename", label: "Plan a topic rename", question: "Can I rename order.cancelled to order.revoked?",
      request: rename, command: `ctxv simulate_proposal rename_event ${rename.params.arguments.node} --replacement ${rename.params.arguments.replacement}`,
      citations: [publisher, ...both],
      answer: "Neither Shipping nor Warehouse has a visible subscription to `order.revoked`. Migrate both consumers before retiring `order.cancelled` and verify payload compatibility.",
      link: ["Open Change Planner", "planner"],
    },
  ];
}

export function playground({esc, rev}, cases, bar) {
  const request = (mode, label, text) => `<div data-format="${mode}">
    <h3>${label}</h3><pre><code>${esc(text)}</code></pre>
  </div>`;
  const outcome = ({result, label, citations, answer}) => `<div class="outcome">
    <div class="evidence">
      ${result ? `<p><span>${label} · </span>${result}</p>` : ""}
      <h3>Source evidence</h3>
      ${citations.map(({file, code, href}) => `<a href="${href}" target="_blank" rel="noopener"
        aria-label="${esc(file)} on GitHub, opens in a new tab">
        <span>${esc(file)} <i aria-hidden="true">↗</i></span><samp>${esc(code)}</samp>
      </a>`).join("")}
    </div>
    <div class="response">
      <h3>Agent answer</h3>
      <p>${esc(answer).replace(/`([^`]+)`/g, "<code>$1</code>")}</p>
    </div>
  </div>`;
  const session = item => `
    <section id="${item.id}" class="session" aria-label="${esc(item.question)}">
      <h2><span aria-hidden="true">❯</span> <span class="question">${esc(item.question)}</span></h2>
      <div class="lookup">
        ${request("cli", item.cliLabel ?? "CLI command", item.command)}
        ${request("mcp", item.mcpLabel ?? "MCP request", JSON.stringify(item.request, null, 2))}
      </div>
      ${item.variants ? `<label class="variant" hidden>${item.selector}
        <select>${item.variants.map(choice => `<option>${choice.label}</option>`).join("")}</select>
      </label>${item.variants.map(outcome).join("")}` : outcome(item)}
      <div class="follow-up"><a href="tools.html#${item.request.params.name}">Tool reference</a>
        <a href="dashboard.html?view=${item.link[1]}">${item.link[0]} →</a>
      </div>
    </section>`;
  return `<main id="main" class="playground">
    ${bar}
    <div class="wrap">
      <h1>Ask a coding agent</h1>
      <p>Choose a question to replay a CLI or MCP lookup. Follow the citations into the Commerce sample.</p>
      <button type="button" class="first-citation" hidden>Jump to first citation ↓</button>
      <div class="workspace">
        <nav class="questions" aria-label="Sample questions">
          ${cases.map(({id, label, question}, i) => `<a href="#${id}" title="${esc(question)}">
            <span>0${i+1}</span><strong>${label}</strong>
          </a>`).join("")}
        </nav>
        <div class="console">
          <div class="console-bar">
            <span class="shell"><b aria-hidden="true">&gt;_</b> commerce</span>
            <div role="group" aria-label="Request format" hidden>
              <button data-mode="cli" aria-pressed="true">CLI</button>
              <button data-mode="mcp" aria-pressed="false">MCP</button>
            </div>
            <button class="playback" hidden>Skip</button>
          </div>
          ${cases.map(session).join("")}
          <div role="status" class="visually-hidden"></div>
        </div>
      </div>
      <p class="replay-info">Each replay pairs real ContextVoyage results with a sample answer. No model or shell runs in your browser.
        <a href="agent-context.html#replay-an-agent-lookup">Try it locally →</a> · <a href="products.html">Compare Teams and Enterprise →</a></p>
    </div>
    <script defer src="playground.js?v=${rev}"></script>
  </main>`;
}
