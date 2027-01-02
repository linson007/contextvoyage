const labels = {
  compiler: "ContextVoyage + TypeScript",
  native: "ContextVoyage parsers",
  graphify: "Graphify export",
  repowise: "Repowise export",
  "native+graphify": "ContextVoyage + Graphify",
  "native+repowise": "ContextVoyage + Repowise",
  combined: "All three",
};

const projects = {
  "commons-lang": "Commons Lang", "spring-petclinic": "Spring PetClinic", hawkbit: "Eclipse hawkBit",
  nest: "NestJS", zod: "Zod", gin: "Gin", "client-go": "Kubernetes client-go",
};

function accuracy({repo, sourceRef}, {root, checkout}, original, previous) {
  const count = n => n.toLocaleString("en-US");
  const pct = n => (100 * n).toFixed(2) + "%";
  const keys = Object.keys(projects);
  const scores = id => {
    const rows = [root, checkout, original].map(report => id ? report.projects[id] : report.micro);
    if (id && !rows.every(row => row.labels_sha256 === rows[0].labels_sha256 && row.revision === rows[0].revision))
      throw new Error("Mismatched comparison inputs for " + id);
    return [rows[0].contextvoyage, rows[1].contextvoyage, rows[2].repowise];
  };
  const names = ["ContextVoyage · folder-isolated", "ContextVoyage · repository-wide", "Repowise · fast"];
  const pooled = scores();
  const metrics = {f1: "F1", precision: "Precision", recall: "Recall"};
  const earlier = previous.checkout.micro.contextvoyage;
  const totals = pooled.map((row, i) => `<tr><th scope="row">${names[i]}</th>${["tp","fp","fn"].map(k =>
    `<td>${count(row[k])}</td>`).join("")}${Object.keys(metrics).map(k => `<td>${pct(row[k])}</td>`).join("")}</tr>`).join("");
  const panels = Object.entries(metrics).map(([metric, label]) => {
    const table = keys.map(id => {
      const values = scores(id).map(row => row[metric]);
      return `<tr><th scope="row">${projects[id]}<small>${count(root.projects[id].expected)} targets</small></th>${values.map((v, i) =>
        `<td class="series-${i}"><span>${pct(v)}</span><meter aria-label="${projects[id]} · ${names[i]} · ${label}" min="0" max="1" value="${v}"></meter></td>`).join("")}</tr>`;
    }).join("");
    return `<div data-scores="${metric}" id="scores-${metric}" ${metric === "f1" ? "" : "hidden"}>
      <div class="table"><table aria-label="${label} by repository"><thead><tr><th>Repository</th>${names.map(name => `<th scope="col">${name}</th>`).join("")}</tr></thead><tbody>${table}</tbody></table></div>
    </div>`;
  }).join("");
  const wins = i => keys.filter(id => scores(id)[i].f1 > scores(id)[2].f1).length;
  return `<section id="accuracy">
    <h2>Which tool finds more internal calls?</h2>
    <p>We checked <strong>${count(pooled[0].tp + pooled[0].fn)} targets on ${count(pooled[0].scored_lines)} lines</strong> in seven Java, TypeScript and Go projects against frozen SCIP compiler exports. ContextVoyage used its optional compilers. Repowise 0.65.0 used fast mode. Graphify was outside this test.</p>
    <div class="finding">
      <h3>When can the compiler follow calls across folders?</h3>
      <p>On lines with mapped internal calls, pooled F1 was <b>${pct(pooled[1].f1)} repository-wide</b> and <b>${pct(pooled[0].f1)} folder-isolated</b>.</p>
      <p>With <b>repository-wide analysis</b>, ContextVoyage leads on F1 in ${wins(1)} of ${keys.length} projects. It missed ${count(pooled[1].fn)} targets, all in hawkBit. With <b>folder-isolated analysis</b>, ContextVoyage leads in ${wins(0)} of ${keys.length}. Repowise has higher pooled recall and F1 in that comparison.</p>
      <p>Repository-wide analysis matched <strong>${count(pooled[1].tp - pooled[2].tp)} more targets</strong> than Repowise with <strong>${count(pooled[2].fp - pooled[1].fp)} fewer extra predictions</strong> on the scored lines.</p>
      <p>On a fresh Git checkout, the optional compilers can follow a call from <code>client/</code> into <code>lib/</code> automatically. For separate folder permissions, use <code>--compiler-scope restricted</code>. In a workspace, each checkout stays separate. <a href="compiler.html#choose-a-compiler-scope">Check your setup →</a></p>
    </div>
    <div class="table" tabindex="0" role="region" aria-label="Pooled call scores">
      <table class="score-summary" aria-label="Pooled call targets"><thead><tr><th>Configuration</th><th>Matched</th><th>Extra</th><th>Missed</th><th>F1</th><th>Precision</th><th>Recall</th></tr></thead><tbody>${totals}</tbody></table>
    </div>
    <div class="metric-line"><h3>By repository</h3><div role="group" aria-label="Score to compare">${Object.entries(metrics).map(([key, name]) =>
      `<button data-metric="${key}" aria-controls="scores-${key}" aria-pressed="${key === "f1"}">${name}</button>`).join("")}</div></div>
    <p class="note">Precision measures how many predictions matched. Recall measures how many expected calls were found. F1 balances the two. Higher is better for all three.</p>
    <div class="score-grid" aria-live="polite">${panels}</div>
    <h3 class="replay-heading">What improved in ContextVoyage?</h3>
    <p>With repository-wide analysis, missed targets fell from ${count(earlier.fn)} to ${count(pooled[1].fn)} after fixes for TypeScript aliases and overloads, Go generic receivers and Java test and builder calls. Extra predictions stayed at ${count(pooled[1].fp)}. <a href="${repo}/blob/${sourceRef}/benchmarks/scip_recall_results.json">Earlier results →</a></p>
    <p class="note">These projects informed the fixes. We scored only lines with a mapped internal call. Extra targets can include differences in source locations or naming. The scores do not measure accuracy across an entire codebase, runtime behavior or agent productivity.</p>
    <p><a href="accuracy.html#public-scip-replay">Method and limitations</a> · <a href="accuracy.html#replay-the-frozen-targets">Repeat the test</a> · <a href="${repo}/blob/${sourceRef}/benchmarks/scip_followup_results.json">ContextVoyage data</a> · <a href="${repo}/blob/${sourceRef}/benchmarks/scip_public_results.json">Repowise data</a></p>
  </section>`;
}

function guide() {
  return `<section id="scenarios">
    <h2>Which tool fits your task?</h2>
    <p>Start with the question you need to answer. These recommendations draw on documented features and the tests below. Several tools can handle the same task.</p>
    <div class="scenario-list">
      <div><h3>Review a change across services</h3><p><a href="#demo">ContextVoyage</a> follows a proposal across handlers, events and partner calls. Add reviewed ownership and policy records to identify a blocker, the team to contact and the questions still open.</p></div>
      <div><h3>Give a coding agent a starting point</h3><p>Try <a href="agent-context.html">Explore</a> for one coding tool or <a href="context.html#retrieve-method-context">method lookup</a> for ranked declarations. <a href="codegraph.html">Compare first answers with CodeGraph</a>. Git returned less text and found every <a href="codegraph.html#direct-names-in-eight-languages">direct call by exact name</a>. Explore found more required lines on the <a href="codegraph.html#museum-first-answers">Museum questions</a> about aliases and contracts.</p></div>
      <div><h3>Understand an unfamiliar system</h3><p><a href="https://github.com/Graphify-Labs/graphify#readme">Graphify ↗</a> connects source, documents and schemas in a graph. Explore clusters to find subsystem boundaries, then follow the evidence behind a link.</p></div>
      <div><h3>Find the history behind a bug</h3><p><a href="https://github.com/repowise-dev/repowise#readme">Repowise ↗</a> brings related changes, past bugs and team decisions into code exploration. Start here when you need to know why a file changed or what changed with it.</p></div>
      <div><h3>Find consumers of a service contract</h3><p>Use <a href="providers.html#how-repowise-builds-relationships">Repowise</a> to match service contracts. For a review that also needs source citations, policy or runtime observations, <a href="providers.html#use-existing-exports">import the contracts into ContextVoyage</a>.</p></div>
      <div><h3>Trace a failed request across services</h3><p><a href="providers.html#trace-a-failure-back-to-the-order-api">ContextVoyage</a> can follow an imported warehouse timeout upstream to an order route. Check the observed trace separately from possible paths inferred from code.</p></div>
      <div><h3>Reuse a graph you already trust</h3><p><a href="#benchmarks">Combine the exports</a> when the sources complement one another. In the Commerce example, Graphify reveals a fourth endpoint and Repowise corroborates the order handler. ContextVoyage keeps the citations together.</p></div>
      <div><h3>Check callers before a refactor</h3><p>For Java, TypeScript and Go, <a href="#accuracy">compare both ContextVoyage scopes with Repowise</a>. For C# overloads, Repowise found all 13 selected FluentValidation calls where ContextVoyage found 10. <a href="#other-studies">See the smaller studies</a>.</p></div>
    </div>
  </section>`;
}


export function compare({ repo, sourceRef }, { exports, modes }, plans, latest, original, previous) {
  const entries = Object.entries(labels);
  const standalone = modes.compiler;
  const coverage = `${standalone.hits.length}/6 links and ${standalone.endpoints} endpoints`;
  const report = ([mode, name]) => {
    const row = modes[mode];
    const plan = plans[mode];
    const sources = mode === "combined" ? ["native", "graphify", "repowise"] : mode.split("+");
    function edge(id, from, to) {
      const found = row.hits.includes(id);
      const citations = sources.filter(s => modes[s].hits.includes(id))
        .map(s => labels[s].split(" ")[0]).join(" + ");
      return `<li class="${found ? "found" : "missing"}"><span>${from} → ${to}</span>
        <small>${found ? citations : "No match"}</small></li>`;
    }
    return `<section data-result="${mode}" data-summary="${name}, ${row.hits.length} of 6 links, ${row.endpoints} endpoints" ${mode === "compiler" ? "" : "hidden"}>
      <div class="lab-title"><h3>${name}</h3><strong>${row.hits.length}/6 links · ${row.endpoints} endpoints</strong></div>
      ${exports[mode] ? `<p><b>Direct export check · ${score(exports[mode])}</b> ${mode === "graphify" ? "selected function calls in graph.json" : "selected contracts in contracts.json"}. The map below checks all six links after import.</p>` : ""}
      ${mode === "compiler" ? `<p>The optional TypeScript compiler resolves <code>checkStatus</code> to <code>lookup()</code>, revealing the carrier’s <code>/check</code> endpoint.</p>` : ""}
      <div class="probe-map">
        <ul>${edge(1, "POST /v1/orders/cancel", "cancel()")}</ul>
        <div class="topic">order.cancelled</div>
        <div class="fork">
          <ul>${edge(2, "Event", "listen()")}${edge(4, "listen()", "lookup()")}</ul>
          <ul>${edge(3, "Event", "release()")}${edge(5, "release()", "release_stock()")}${edge(6, "release_stock()", "POST /release")}</ul>
        </div>
      </div>
      ${plan ? `<p><b>Blocked by warehouse policy.</b> Ask Warehouse integrations to review partial releases with Order management.
        ${plan.carrier_check ? "Shipping also reaches the carrier’s /check endpoint. Partial cancellation support remains unconfirmed." : "The trace stops before the carrier’s /check endpoint."}</p>
        <p class="plan-count">${plan.files} files · ${plan.relationships} relationships · ${plan.citations} citations · ${plan.unknowns} open questions</p>`
      : `<p><b>Decision unresolved.</b> ${mode === "graphify" ? "Both function calls appear, including the aliased shipping call." : "The route, shipping subscription and warehouse HTTP call appear."} These links alone leave gaps between the order route and partner APIs. Team ownership and policy require additional evidence.</p>`}
    </section>`;
  };
  const score = checks => checks.filter(Boolean).length + "/" + checks.length;
  return `<main class="wrap comparison-page" id="main">
    <h1>ContextVoyage <em>vs</em> Graphify <em>vs</em> Repowise</h1>
    <p class="intro">Start with ContextVoyage for cross-service change reviews, Graphify for exploring a system and Repowise for code history. See where the tools overlap and how they performed on the same code.</p>
    <nav class="compare-jumps" aria-label="On this page">
      <a href="#scenarios">Choose by task</a>
      <a href="#demo">Try the comparison</a>
      <a href="#standalone">Export checks</a>
      <a href="#benchmarks">Combine tools</a>
      <a href="#accuracy">Call accuracy</a>
      <a href="#other-studies">More studies</a>
    </nav>
    ${guide()}
    <section id="demo">
      <h2>Can a customer cancel one item after payment?</h2>
      <p><strong>No, under this sample’s warehouse policy.</strong> Even before dispatch, the warehouse blocks partial releases. The carrier’s policy is still unknown.</p>
      <dl class="lab-guide">
        <div><dt>Best standalone coverage</dt><dd>ContextVoyage with the TypeScript compiler found ${coverage} without external exports.</dd></div>
        <div><dt>Same coverage with Graphify</dt><dd>With the compiler off, Graphify supplies the missing call from <code>listen()</code> to <code>lookup()</code> for ContextVoyage.</dd></div>
        <div><dt>Most supporting evidence</dt><dd>All three tools give ${plans.combined.citations} citations for the same ${plans.compiler.relationships} relationships. ContextVoyage with TypeScript gives ${plans.compiler.citations}.</dd></div>
      </dl>
      <p>Choose a configuration to see which links it found in this five-repository example.</p>
      <div class="lab">
        <fieldset class="source-group"><legend class="visually-hidden">Evidence sources</legend>
          <div class="lab-controls">${entries.map(([key, name]) =>
            `<button data-input="${key}" aria-pressed="${key === "compiler"}">${name}</button>`).join("")}</div>
        </fieldset>
        <p id="comparison-status" class="visually-hidden" role="status"></p>
        <div>${entries.map(report).join("")}</div>
      </div>
      <p class="note">The diagram shows six selected links. Source names show which inputs found each link independently. Endpoint counts use the full graph from the order route.</p>
    </section>
    <section id="standalone">
      <h2>What each tool found on its own</h2>
      <p>We checked the original exports directly and queried ContextVoyage with native facts only. Each check targets the records that tool produces. The denominators differ.</p>
      <div class="table"><table aria-label="Standalone checks"><thead><tr><th>Tool</th><th>Matches</th><th>What we checked</th></tr></thead><tbody>
        <tr><td>Graphify</td><td>${score(exports.graphify)}</td><td>Call edges in graph.json from listen to lookup and release to release_stock.</td></tr>
        <tr><td>Repowise</td><td>${score(exports.repowise)}</td><td>Handler, two event subscriptions and warehouse POST in contracts.json. The warehouse subscription was missing.</td></tr>
        <tr><td>ContextVoyage + TypeScript</td><td>${standalone.hits.length}/6</td><td>All six links with the optional compiler, including the aliased shipping call.</td></tr>
        <tr><td>ContextVoyage parsers</td><td>${modes.native.hits.length}/6</td><td>All six links above with default parsers. The aliased TypeScript call was missing.</td></tr>
      </tbody></table></div>
      <p class="note">Graphify found both selected calls, including one missed by the default ContextVoyage parser. The different tasks make these fractions unsuitable for ranking the tools.</p>
    </section>
    <section id="benchmarks">
      <h2>What changes when you combine them?</h2>
      <p>These ${entries.length} configurations use the same ContextVoyage queries. The native-enabled modes also check “Allow partial order cancellation” with <code>paid</code> and <code>before_dispatch</code>. With the compiler off, Graphify adds the call that reveals a fourth endpoint. Repowise confirms three selected links. With both, the plan retains ${plans.combined.citations} citations across ${plans.combined.relationships} relationships.</p>
      <div class="table"><table aria-label="ContextVoyage evidence comparison"><thead><tr><th>Input</th><th>Links</th><th>Endpoints</th><th>False links</th><th>Plan citations</th></tr></thead><tbody>
        ${entries.map(([key, label]) => `<tr><td>${label}</td><td>${modes[key].hits.length}/6</td><td>${modes[key].endpoints}</td><td>${modes[key].false_links}/2</td><td>${plans[key]?.citations ?? "—"}</td></tr>`).join("")}
      </tbody></table></div>
      <p class="note">False links count matches against two deliberately incorrect connections. A dash means the native change plan is outside that run’s scope. Zero endpoints means no complete route through the imported links. These results describe this fixture and adapter coverage only.</p>
      <h3>When to combine tools</h3>
      <p>Start with ContextVoyage for change reviews. Its optional TypeScript compiler also finds all six links here. Import an existing Graphify graph for additional call evidence or Repowise contracts for independent confirmation. The blocker comes from a reviewed warehouse rule supplied with the fixture.</p>
      <p><a href="providers.html#use-existing-exports">Connect your exports →</a></p>
      <h3>What if cancellation fails?</h3>
      <p>The sample trace records an HTTP 504 from the warehouse. <a href="providers.html#trace-a-failure-back-to-the-order-api">Follow the timeout back to the order API →</a></p>
      <h3>Reproduce the benchmark</h3>
      <p>Graphify 0.9.132 (code only) and Repowise 0.65.0 (mock embeddings, no prose) ran on the same curated Commerce fixture. Only the ContextVoyage + TypeScript row uses the optional compiler. All three combines the default parsers with both exports. The <a href="dashboard.html?view=review">Teams dashboard demo</a> uses a smaller Python sample with three services. Expand <a href="dashboard.html?view=connections">Connections</a> to see an API call and a shared event in that sample. Its counts differ from this five-repository lab.</p>
      <p>For method localization, <a href="shadow.html#evaluate-planned-lookup">compare planned lookup with existing search</a>.</p>
      <p><a href="providers.html#reproduce-the-five-repository-lab">Run the lab →</a> · <a href="providers.html#check-the-compiler-baseline">Compiler replay</a> · <a href="${repo}/blob/${sourceRef}/benchmarks/comparison.py">Export checks</a> · <a href="providers.html#comparison">Raw results and limitations</a></p>
    </section>
    ${accuracy({repo, sourceRef}, latest, original, previous)}
    <section id="other-studies">
      <h2>Where Repowise leads or ties</h2>
      <p>These smaller studies use separate samples and scoring rules. The results below include development replays after fixes.</p>
      <div class="table" tabindex="0" role="region" aria-label="Smaller call studies"><table aria-label="Selected call studies"><thead><tr><th>Sample</th><th>ContextVoyage</th><th>Repowise</th><th>What changed</th></tr></thead><tbody>
        <tr><td><a href="accuracy.html#fluentvalidation-call-comparison">FluentValidation · C#</a></td><td>10/13</td><td>13/13</td><td>ContextVoyage recovered ten calls after missing all 13. Three overloads remain unresolved.</td></tr>
        <tr><td><a href="accuracy.html#fastapi-call-comparison">FastAPI · Python</a></td><td>23/23</td><td>23/23</td><td>Both left six negative controls unlinked across two route files.</td></tr>
        <tr><td><a href="accuracy.html#cross-file-call-comparison">RocketMQ, TypeORM and Hangfire</a></td><td>39/39</td><td>39/39</td><td>ContextVoyage initially found 24 calls. Both matched all 39 on replay.</td></tr>
        <tr><td><a href="accuracy.html#cross-file-call-comparison">Serilog · C#</a></td><td>14/14</td><td>14/14</td><td>ContextVoyage missed the first sample and recovered all 14 on replay.</td></tr>
      </tbody></table></div>
      <p>For your own evaluation, freeze the same commits, label expected calls and incorrect alternatives before indexing, then inspect disagreements. <a href="docs.html#quick-start">Start with ContextVoyage →</a></p>
    </section>
  </main>`;
}
