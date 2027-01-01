// Each chapter also has a readable alternative and a next step.
export const tourChapters = ({explore, caller}) => [
  {
    name: "Build the index", replay: "index", title: "One index for three repositories",
    rows: [["Orders", "orders/api.py"], ["Shipping", "shipping/listener.py"], ["Warehouse", "warehouse/release.py"]],
    caption: "ContextVoyage reads the files you select and saves code relationships in a local SQLite index.",
    text: "Select Orders, Shipping and Warehouse from the Commerce sample. ContextVoyage parses the files without starting the services. It saves relationships and source locations in SQLite. The sample also retains searchable code. Refresh after edits and check `contextvoyage doctor` for gaps.",
    file: "engine.py", fn: "store_edge", link: ["Explore the five capabilities", "system.html"],
  },
  {
    name: "Find code", replay: "route", title: "Where do we cancel an order?",
    rows: [["Route", "POST /v1/orders/cancel"], ["Handler", "cancel_order"], ["Source", "orders/api.py:1"]],
    caption: "Start with an API route. Open the handler to see which event it sends.",
    text: "In Compact or Full, ask `locate_code` for the implementation of `POST /v1/orders/cancel`. The route points to line 1. The handler publishes an event on line 3. Open the cited code to check the result.",
    file: "context.py", fn: "locate_code", link: ["Find a method from a question", "context.html#retrieve-method-context"],
  },
  {
    name: "Trace dependencies", replay: "subscribers", title: "Who receives the cancellation?",
    layout: "tree",
    rows: [["Orders publishes", "order.cancelled"], ["Shipping listens", "shipping/listener.py:1"], ["Warehouse listens", "warehouse/release.py:1"]],
    caption: "The shared topic connects two subscribers to Orders, even without a direct function call.",
    text: "Ask `contextvoyage_explore` “Who consumes order.cancelled?” The topic connects Orders to two subscriber declarations. In Full, you can also follow `references` on `topic:order.cancelled`. Try excluding Warehouse below. The result changes even though its code still subscribes.",
    file: "context.py", fn: "references", link: ["Follow the service connections", "dashboard.html?view=connections"],
  },
  {
    name: "Review changes", replay: "event", title: "Can we remove the event?",
    layout: "table",
    rows: [["Before removal", "2 linked consumers"], ["After removal", "0 linked consumers"], ["Check with", "Shipping and Warehouse"]],
    caption: "Compare revisions to find former consumers. Check owners and suggested tests before merging.",
    text: "The new revision has no publish call. A comparison with the previous revision still identifies two teams to consult. Check the suggested cancellation test and verify how each service will receive future updates. If parsing failed, the current consumer count would be unknown.",
    file: "change_review.py", fn: "review_change", link: ["Compare deletion with a parse error", "dashboard.html?view=review"],
  },
  {
    name: "Investigate incidents", replay: "timeout", title: "Why did the request time out?",
    rows: [["Staging trace", "Orders → Warehouse"], ["Warehouse", "HTTP 504"], ["Possible source", "warehouse/release.py:3"]],
    caption: "A trace and a log point to a Warehouse timeout. Check the deployed code and downstream latency.",
    text: "For this separate example, include the Partners repository with its synthetic staging trace and log. `diagnose_incident` follows the failed request from Orders to Warehouse. A timeout signal and HTTP 504 point to the outbound release call. The deployed revision is unknown, so verify it before concluding what caused the failure.",
    file: "incidents.py", fn: "diagnose_incident", link: ["Inspect the staging trace", "dashboard.html?view=traces"],
  },
  {
    name: "Ask a coding agent", replay: "caller", title: explore.params.arguments.query,
    rows: [["MCP tool", explore.params.name], ["Caller", `${caller.path}:${caller.line}`], ["Cited line", caller.code]],
    caption: "Explore finds a test that calls the handler. Check the cited line and run the test after your edit.",
    text: "Back in the three-repository sample, the Explore profile gives the agent one read-only MCP tool, `contextvoyage_explore`. One call finds the test and the line that invokes the handler.",
    file: "agent_context.py", fn: "contextvoyage_explore", link: ["Connect a client with Explore", "agent-context.html#connect-a-client"],
  },
];
export const seconds = 8;

// A Commerce file starts at the opening triple quote, sometimes one line below its key.
export function commerceSource({ repo, sourceRef }, read) {
  const fixture = read("contextvoyage/web.py").split("\n");
  return (path, line, expected) => {
    const key = fixture.findIndex(row => row.includes(`"${path}"`));
    const start = fixture[key]?.includes('"""') ? key : key + 1;
    const number = start + line;
    const code = fixture[number - 1]?.split('"""').at(-1).trim();
    if (key < 0 || !fixture[start]?.includes('"""') || !code?.includes(expected))
      throw Error(`The Commerce citation no longer matches ${path}:${line}`);
    return {file: `${path}:${line}`, code, href: `${repo}/blob/${sourceRef}/contextvoyage/web.py#L${number}`};
  };
}

export function tourPage({ repo, sourceRef, esc }, read, sample) {
  const chapters = tourChapters(sample);
  const sourceURL = (file, line) => `${repo}/blob/${sourceRef}/contextvoyage/${file}#L${line}`;
  const caller = commerceSource({repo, sourceRef}, read)(sample.caller.path, sample.caller.line, sample.caller.code);
  const source = (file, fn) => {
    const line = read("contextvoyage/" + file).split("\n").findIndex(s => s.trimStart().startsWith("def " + fn + "("));
    if (line < 0) throw Error("Missing tour source " + fn);
    return `<a href="${sourceURL(file, line + 1)}">${file} · ${fn}</a>`;
  };
  const paragraph = text => esc(text).replace(/`([^`]+)`/g, "<code>$1</code>");
  const code = text => `<pre><code>${esc(text.trim())}</code></pre>`;
  const results = (citations, note, hidden = false) => `<div${hidden ? " hidden" : ""}>
    <strong>${citations.length} visible subscriber${citations.length === 1 ? "" : "s"}</strong>
    ${citations.map(row => `<code>${esc(row.join(":"))}</code>`).join("")}
    <p>${note}</p>
  </div>`;
  return `<main class="wrap tour" id="main">
    <h1>How ContextVoyage works</h1>
    <p>Find the code that cancels an order, trace its effects across services and review a change. Then investigate a staging timeout and see what a coding agent can verify.</p>
    <div class="player">
      <video controls playsinline preload="none" poster="tour.png" src="tour.mp4" aria-label="ContextVoyage in 48 seconds, from code search to incident investigation and agent tools" aria-describedby="movie-info"></video>
      <div>
        <p id="movie-info">48 seconds · Silent · <a href="#steps">Read the walkthrough</a> · <a href="#run-locally">Try the sample locally</a></p>
        <div class="chapters" role="group" aria-label="Video chapters" hidden>
          ${chapters.map(({name}, i) => `<button data-seek="${i*seconds}"><span>0:${String(i*seconds).padStart(2,"0")}</span>${name}</button>`).join("")}
        </div>
        <a href="tour.mp4" download>Download video (MP4)</a>
      </div>
    </div>
    <section id="steps">
      <h2>Follow the Commerce example</h2>
      ${chapters.map(({name,text,file,fn,link,replay}, i) => `<section${i === 5 ? ' id="ask-an-agent"' : ""}>
        <h3>${i+1}. ${name}</h3>
        <p>${paragraph(text)}</p>
        ${i === 1 ? code(sample.publisher) : ""}
        ${i === 3 ? `<details id="review-request"><summary>Inspect the file before removal with Review</summary>
          <p>This <code>review_change</code> request reads the saved index before the edit. To identify former consumers after removal, compare both revisions.</p>
          ${code(JSON.stringify(sample.review,null,2))}</details>` : ""}
        ${i === 5 ? `<figure class="caller-example">
          <figcaption>${esc(sample.explore.params.arguments.query)}</figcaption>
          <code><a href="${caller.href}" title="Open the cited line in the Commerce sample on GitHub">${esc(sample.caller.path)}:${sample.caller.line}</a></code>
          <code>${esc(sample.caller.code)}</code>
        </figure>
        <p>Open the cited line to verify the call. Check <code>gaps</code> and <code>analysis.working_tree</code> before editing, then run the suggested test.</p>
        <details id="explore-request"><summary>See the Explore MCP request</summary>
          ${code(JSON.stringify(sample.explore,null,2))}
          <p><a href="tools.html#contextvoyage_explore">Check the tool inputs</a>. Set <code>source</code> to <code>none</code> to omit excerpts.</p>
        </details>` : ""}
        ${i === 2 ? `<div class="scope-demo">
          <label hidden><input type="checkbox" checked> Include Warehouse in the index</label>
          <div aria-live="polite">
            ${results(sample.citations, "Both subscribers appear when all three repositories are indexed.")}
            ${results(sample.limited, "Only Orders and Shipping are indexed. Warehouse still subscribes, but its code is outside this selection.", true)}
          </div>
        </div>` : ""}
        <a href="${link[1]}">${link[0]} →</a>
        <a class="replay-link" href="playground.html#${replay}">Replay in the terminal →</a>
        <small>Source · ${source(file,fn)}${i === 5 ? " · " + source("engine.py","dispatch") + " · " + source("graph.py","run_tool") : ""}</small>
      </section>`).join("")}
      <h2 id="run-locally">Try Explore and Review locally</h2>
      <p><a href="docs.html#install-it-yourself">Install the CLI</a> and run this in a trusted directory with Git 2.28+ and no existing commerce folder. This example selects three repositories and skips agent setup.</p>
      ${code(`contextvoyage sample commerce
cd commerce
contextvoyage init --only orders --only shipping --only warehouse --yes --client none
contextvoyage doctor
contextvoyage explore 'Who calls cancel_order?' --workspace "$PWD"
contextvoyage review --file orders/api.py --mode before`)}
      <p>Explore should find the test at <code>${esc(sample.caller.path)}:${sample.caller.line}</code>. Review should list Shipping and Warehouse. The review reads the selected file from the Git base and uses the workspace index for the other files.</p>
      <p>Preview an agent configuration with <code>contextvoyage connect --explore --print</code>. The profile selects tools. For a shared deployment, <a href="gateway.html#limit-tools-and-check-service-health">set gateway permissions</a> for folders and source access.</p>
      <h2>Explore more workflows</h2>
      <ul>
        <li><a class="replay-link" href="playground.html#column">Trace a database column</a> through queries and application mappings. <a href="dashboard.html?view=database">Explore the schema →</a></li>
        <li><a class="replay-link" href="playground.html#batch">Follow a batch export</a> from a Spring job to the service reading its file. <a href="dashboard.html?view=batches">Inspect the job →</a></li>
        <li><a class="replay-link" href="playground.html#rename">Plan a topic rename</a> before editing the publisher. <a href="dashboard.html?view=planner">Open Change Planner →</a></li>
        <li><a href="products.html">Compare Teams and Enterprise</a> for shared ownership, access and release reviews.</li>
      </ul>
    </section>
  </main>`;
}
