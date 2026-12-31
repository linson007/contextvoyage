// Each chapter also has a readable alternative and a next step.
export const chapters = [
  {
    name: "Build the index", title: "One index for three repositories",
    rows: [["Orders", "orders/api.py"], ["Shipping", "shipping/listener.py"], ["Warehouse", "warehouse/release.py"]],
    caption: "DepVoyage reads the files you select and saves code relationships in a local SQLite index.",
    text: "Select Orders, Shipping and Warehouse from the Commerce sample. DepVoyage parses the files without starting the services. It saves relationships and source locations in SQLite. The sample also retains searchable code. Refresh after edits and check `depvoyage doctor` for gaps.",
    file: "engine.py", fn: "store_edge", link: ["Explore the four index layers", "system.html"],
  },
  {
    name: "Find code", title: "Where do we cancel an order?",
    rows: [["Route", "POST /v1/orders/cancel"], ["Handler", "cancel_order"], ["Source", "orders/api.py:1"]],
    caption: "Start with an API route. Open the handler to see which event it sends.",
    text: "Ask `locate_code` for the implementation of `POST /v1/orders/cancel`. The route points to line 1. The handler publishes an event on line 3. If you only know the business question, method search can combine word matches with optional local embeddings. Open the cited code to check the result.",
    file: "context.py", fn: "locate_code", link: ["Find a method from a question", "context.html#retrieve-method-context"],
  },
  {
    name: "Trace dependencies", title: "Who receives the cancellation?",
    layout: "tree",
    rows: [["Orders publishes", "order.cancelled"], ["Shipping listens", "shipping/listener.py:1"], ["Warehouse listens", "warehouse/release.py:1"]],
    caption: "The shared topic connects two subscribers to Orders, even without a direct function call.",
    text: "The parser distinguishes a publish call from a comment. DepVoyage connects it to subscriber declarations through `topic:order.cancelled`. Use `references` to find consumers across repositories. Try excluding Warehouse below. The result changes even though its code still subscribes.",
    file: "context.py", fn: "references", link: ["Follow the service connections", "dashboard.html?view=connections"],
  },
  {
    name: "Review changes", title: "Can we remove the event?",
    layout: "table",
    rows: [["Before removal", "2 linked consumers"], ["After removal", "0 linked consumers"], ["Check with", "Shipping and Warehouse"]],
    caption: "Compare revisions to find former consumers. Check owners and suggested tests before merging.",
    text: "The new revision has no publish call. A comparison with the previous revision still identifies two teams to consult. Check the suggested cancellation test and verify how each service will receive future updates. If parsing failed, the current consumer count would be unknown.",
    file: "change_review.py", fn: "review_change", link: ["Compare deletion with a parse error", "dashboard.html?view=review"],
  },
  {
    name: "Investigate incidents", title: "Why did the request time out?",
    rows: [["Staging trace", "Orders → Warehouse"], ["Warehouse", "HTTP 504"], ["Possible source", "warehouse/release.py:3"]],
    caption: "A trace and a log point to a Warehouse timeout. Check the deployed code and downstream latency.",
    text: "For this separate example, include the Partners repository with its synthetic staging trace and log. `diagnose_incident` follows the failed request from Orders to Warehouse. A timeout signal and HTTP 504 point to the outbound release call. The deployed revision is unknown, so verify it before concluding what caused the failure.",
    file: "incidents.py", fn: "diagnose_incident", link: ["Inspect the staging trace", "dashboard.html?view=traces"],
  },
  {
    name: "Connect a coding agent", title: "Give your agent source evidence",
    rows: [["Check coverage", "index_status"], ["Review a file", "review_change"], ["Verify a citation", "get_evidence"]],
    caption: "Use the dashboard or CLI yourself, or let an agent query the index through read-only MCP tools.",
    text: "Back in the three-repository index, an agent checks coverage and asks about `orders/api.py` through the Model Context Protocol (MCP). This request reads the index before the edit. It returns citations for Shipping and Warehouse. The agent can check the cited lines before writing an answer. Use gateway grants to limit access in a shared deployment.",
    file: "engine.py", fn: "dispatch", link: ["Connect an agent", "docs.html#connect-a-coding-agent"],
  },
];
export const seconds = 8;

export function tourPage({ repo, sourceRef, esc }, read, sample) {
  const source = (file, fn) => {
    const line = read("depvoyage/" + file).split("\n").findIndex(s => s.trimStart().startsWith("def " + fn + "("));
    if (line < 0) throw Error("Missing tour source " + fn);
    return `<a href="${repo}/blob/${sourceRef}/depvoyage/${file}#L${line+1}">${file} · ${fn}</a>`;
  };
  const paragraph = text => esc(text).replace(/`([^`]+)`/g, "<code>$1</code>");
  const code = text => `<pre><code>${esc(text.trim())}</code></pre>`;
  const results = (citations, note, hidden = false) => `<div${hidden ? " hidden" : ""}>
    <strong>${citations.length} visible subscriber${citations.length === 1 ? "" : "s"}</strong>
    ${citations.map(row => `<code>${esc(row.join(":"))}</code>`).join("")}
    <p>${note}</p>
  </div>`;
  return `<main class="wrap tour" id="main">
    <h1>How DepVoyage works</h1>
    <p>Find the code that cancels an order, trace its effects across services and review a change. Then investigate a staging timeout and see what a coding agent can verify.</p>
    <div class="player">
      <video controls playsinline preload="none" poster="tour.png" src="tour.mp4" aria-label="DepVoyage in 48 seconds, from code search to incident investigation and agent tools" aria-describedby="movie-info"></video>
      <div>
        <p id="movie-info">48 seconds · Silent · <a href="#steps">Read the walkthrough</a> · <a href="docs.html#review-two-repositories">Try the sample locally</a></p>
        <div class="chapters" role="group" aria-label="Video chapters" hidden>
          ${chapters.map(({name}, i) => `<button data-seek="${i*seconds}"><span>0:${String(i*seconds).padStart(2,"0")}</span>${name}</button>`).join("")}
        </div>
        <a href="tour.mp4" download>Download video (MP4)</a>
      </div>
    </div>
    <section id="steps">
      <h2>Follow the Commerce example</h2>
      ${chapters.map(({name,text,file,fn,link}, i) => `<section>
        <h3>${i+1}. ${name}</h3>
        <p>${paragraph(text)}</p>
        ${i === 1 ? code(sample.publisher) : ""}
        ${i === 5 ? `<details><summary>See the MCP request</summary>${code(JSON.stringify(sample.request,null,2))}</details>` : ""}
        ${i === 2 ? `<div class="scope-demo">
          <label hidden><input type="checkbox" checked> Include Warehouse in the index</label>
          <div aria-live="polite">
            ${results(sample.citations, "Both subscribers appear when all three repositories are indexed.")}
            ${results(sample.limited, "Only Orders and Shipping are indexed. Warehouse still subscribes, but its code is outside this selection.", true)}
          </div>
        </div>` : ""}
        <a href="${link[1]}">${link[0]} →</a>
        <small>Source · ${source(file,fn)}${i === 5 ? " · " + source("graph.py","run_tool") : ""}</small>
      </section>`).join("")}
      <h2>Run the review locally</h2>
      <p><a href="docs.html#install-it-yourself">Install the CLI</a> and run this in a trusted directory with Git 2.28+ and no existing commerce folder. This example selects three repositories and skips agent setup.</p>
      ${code(`depvoyage sample commerce
cd commerce
depvoyage init --only orders --only shipping --only warehouse --yes --client none
depvoyage doctor
depvoyage review --file orders/api.py --mode before`)}
      <p>Look for Shipping and Warehouse in the output. The CLI reads the selected file from the Git base and uses the workspace index for the other files. <a href="tools.html#review_change">See the indexed review’s MCP inputs</a>.</p>
      <h2>Explore more workflows</h2>
      <ul>
        <li><a href="dashboard.html?view=database">Trace a database column</a> through queries and application mappings.</li>
        <li><a href="dashboard.html?view=batches">Follow a batch export</a> from a Spring job to the service reading its file.</li>
        <li><a href="dashboard.html?view=planner">Plan a topic rename</a> before editing the publisher.</li>
        <li><a href="products.html">Compare Teams and Enterprise</a> for shared ownership, access and release reviews.</li>
      </ul>
    </section>
  </main>`;
}
