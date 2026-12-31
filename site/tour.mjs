// Each chapter is also a readable alternative to the silent animation.
export const chapters = [
  {
    name: "Choose repositories", title: "Who relies on order cancellations?",
    rows: [["Orders", "orders/api.py"], ["Shipping", "shipping/listener.py"], ["Warehouse", "warehouse/release.py"]],
    caption: "Start with three local checkouts. Only selected code can appear in the results.",
    text: "The Commerce sample has four repositories. Select Orders, Shipping and Warehouse. Leave out Partners. DepVoyage reads the selected files without starting the services.",
    file: "web.py", fn: "sample",
  },
  {
    name: "Parse Python", title: "Read the structure of line 3",
    rows: [["orders/api.py", "await broker.publish(…)"], ["Call", "broker.publish"], ["Keyword", 'topic="order.cancelled"']],
    caption: "Python turns the source into a syntax tree. The call and its arguments are separate parts.",
    text: "Parsing gives the code a structure. Python’s `ast.parse` finds a call inside `cancel_order`. Its topic argument contains the string `order.cancelled`. A comment with the same words would have no call.",
    file: "extractors.py", fn: "python",
  },
  {
    name: "Extract relationships", title: "Match the same topic in three files",
    rows: [["cancel_order", "publishes   order.cancelled"], ["cancel_shipment", "consumes    order.cancelled"], ["release", "consumes    order.cancelled"]],
    caption: "The extractor recognizes the publish call and two subscriber decorators. Each fact keeps its source line.",
    text: "Extraction gives the syntax meaning. DepVoyage recognizes `broker.publish` in Orders and `@broker.subscriber` in Shipping and Warehouse. All three point to `topic:order.cancelled`. A computed topic name can remain unresolved.",
    file: "extractors.py", fn: "integration",
  },
  {
    name: "Build the index", title: "Save the links in SQLite",
    rows: [["publishes", "orders/api.py:3"], ["consumes", "shipping/listener.py:1"], ["consumes", "warehouse/release.py:1"]],
    caption: "One local index holds the relationships and searchable source. Refresh it when the files change.",
    text: "The index is a local SQLite database. It stores searchable source and the relationships extracted from it. Each row in the `edges` table records a file, source symbol, relationship, target and line. The shared target lets a query connect the publisher to both subscribers. Run `depvoyage refresh` after edits and check `depvoyage doctor` for gaps.",
    file: "engine.py", fn: "store_edge",
  },
  {
    name: "Call an MCP tool", title: "Ask about the Orders file",
    rows: [["Method", "tools/call"], ["Tool", "review_change"], ["Argument", 'paths = ["orders/api.py"]']],
    caption: "The agent asks for a review. The server checks the tool and arguments, then reads the saved index.",
    text: "With the Model Context Protocol (MCP), a coding agent can list available tools with `tools/list`. After checking `index_status`, it sends `tools/call`. The server checks the active profile and grants. `run_tool` validates the arguments and calls `review_change`.",
    file: "engine.py", fn: "dispatch",
  },
  {
    name: "Verify the answer", title: "Two services depend on this event",
    rows: [["Orders", "orders/api.py:3"], ["Shipping", "shipping/listener.py:1"], ["Warehouse", "warehouse/release.py:1"]],
    caption: "Open both subscriber lines before removing the event. The code shows a dependency. Test delivery separately.",
    text: "The indexed review follows the topic to Shipping and Warehouse. The agent receives JSON as text in `result.content[0].text`. Each service in `impact.groups` includes source evidence. Missing repositories or parse failures can hide consumers.",
    file: "change_review.py", fn: "review_change",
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
    <h1>From source code to an agent’s answer</h1>
    <p>Who needs to know if Orders stops sending cancellation events? Follow one line of Python through DepVoyage.</p>
    <div class="player">
      <video controls playsinline preload="none" poster="tour.png" src="tour.mp4" aria-label="How DepVoyage finds two event subscribers" aria-describedby="movie-info"></video>
      <div>
        <p id="movie-info">48 seconds · Silent · <a href="#steps">Read the walkthrough</a></p>
        <div class="chapters" role="group" aria-label="Video chapters" hidden>
          ${chapters.map(({name}, i) => `<button data-seek="${i*seconds}"><span>0:${String(i*seconds).padStart(2,"0")}</span>${name}</button>`).join("")}
        </div>
        <a href="tour.mp4" download>Download video (MP4)</a>
      </div>
    </div>
    <section id="steps">
      <h2>How it works</h2>
      ${chapters.map(({name,text,file,fn}, i) => `<section>
        <h3>${i+1}. ${name}</h3>
        <p>${paragraph(text)}</p>
        ${i === 1 ? code(sample.publisher) : ""}
        ${i === 4 ? `<details><summary>See the MCP request</summary>${code(JSON.stringify(sample.request,null,2))}</details>` : ""}
        ${i === 5 ? `<div class="scope-demo">
          <label hidden><input type="checkbox" checked> Include Warehouse in the index</label>
          <div aria-live="polite">
            ${results(sample.citations, "Both subscribers appear when all three repositories are indexed.")}
            ${results(sample.limited, "Only Orders and Shipping are indexed. Warehouse still subscribes, but its code is outside this selection.", true)}
          </div>
        </div>` : ""}
        <small>Source · ${source(file,fn)}${i === 4 ? " · " + source("graph.py","run_tool") : ""}</small>
      </section>`).join("")}
      <h2>Try the same review</h2>
      <p><a href="dashboard.html?view=review">Open the demo</a> to compare a deleted publish call with a file that fails to parse. Only the deletion shows zero current consumers. Both reviews keep the two previous subscribers.</p>
      <p>Or <a href="docs.html#install-it-yourself">install the CLI</a> and run this in a trusted directory with Git 2.28+ and no existing commerce folder. This example selects three repositories and skips agent setup.</p>
      ${code(`depvoyage sample commerce
cd commerce
depvoyage init --only orders --only shipping --only warehouse --yes --client none
depvoyage doctor
depvoyage review --file orders/api.py --mode before`)}
      <p><a href="system.html">System design</a> · <a href="docs.html#connect-a-coding-agent">Connect an agent</a> · <a href="tools.html#review_change">review_change inputs</a></p>
    </section>
  </main>`;
}
