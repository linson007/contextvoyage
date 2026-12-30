const labels = {
  graphify: "Graphify export",
  repowise: "Repowise export",
  native: "DepVoyage",
  "native+graphify": "DepVoyage + Graphify",
  "native+repowise": "DepVoyage + Repowise",
  combined: "All three",
};

export function compare({ repo, sourceRef }, { exports, modes }, plans) {
  const entries = Object.entries(labels);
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
    return `<section data-result="${mode}" data-summary="${name}, ${row.hits.length} of 6 links, ${row.endpoints} endpoints" ${mode === "combined" ? "" : "hidden"}>
      <div class="lab-title"><h3>${name}</h3><strong>${row.hits.length}/6 links · ${row.endpoints} endpoints</strong></div>
      ${exports[mode] ? `<p><b>Direct export check · ${score(exports[mode])}</b> ${mode === "graphify" ? "selected function calls in graph.json" : "selected contracts in contracts.json"}. The map below checks all six links after import.</p>` : ""}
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
    <h1>DepVoyage <em>vs</em> Graphify <em>vs</em> Repowise</h1>
    <p class="intro">Compare the evidence each tool provides for one change across five fictional repositories. The Warehouse blocker comes from a declared rule in this example.</p>
    <nav class="compare-jumps" aria-label="On this page">
      <a href="#demo">Try the comparison</a>
      <a href="#standalone">Standalone results</a>
      <a href="#benchmarks">Combined results and setup</a>
    </nav>
    <section id="demo">
      <h2>Can a customer cancel one item after payment?</h2>
      <p>Assume the order hasn’t shipped. Select a source to see which links it contributes in the recorded run. Export-only views show imported relationships.</p>
      <div class="lab">
        <fieldset class="source-group"><legend class="visually-hidden">Evidence sources</legend>
          <div class="lab-controls">${entries.map(([key, name]) =>
            `<button data-input="${key}" aria-pressed="${key === "combined"}">${name}</button>`).join("")}</div>
        </fieldset>
        <p id="comparison-status" class="visually-hidden" role="status"></p>
        <div>${entries.map(report).join("")}</div>
      </div>
      <p class="note">The diagram shows six selected links. Source names show which inputs found each link independently. Endpoint counts use the full graph from the order route.</p>
    </section>
    <section id="standalone">
      <h2>What each tool found on its own</h2>
      <p>We checked the original exports directly and queried DepVoyage with native facts only. Each check targets the records that tool produces. The denominators differ.</p>
      <div class="table"><table aria-label="Standalone checks"><thead><tr><th>Tool</th><th>Matches</th><th>What we checked</th></tr></thead><tbody>
        <tr><td>Graphify</td><td>${score(exports.graphify)}</td><td>Call edges in graph.json from listen to lookup and release to release_stock.</td></tr>
        <tr><td>Repowise</td><td>${score(exports.repowise)}</td><td>Handler, two event subscriptions and warehouse POST in contracts.json. The warehouse subscription was missing.</td></tr>
        <tr><td>DepVoyage</td><td>${modes.native.hits.length}/6</td><td>All six links above with default parsers. The aliased TypeScript call was missing.</td></tr>
      </tbody></table></div>
      <div class="choices">
        <div><a href="docs.html#quick-start">DepVoyage quick start →</a><p>Find methods and callers from a question or coordinate a release across service owners.</p></div>
        <div><a href="https://github.com/Graphify-Labs/graphify">Graphify on GitHub ↗</a><p>Explore how symbols, documents and subsystems connect in a knowledge graph.</p></div>
        <div><a href="https://github.com/repowise-dev/repowise">Repowise on GitHub ↗</a><p>Check service contracts and find consumers affected by an API change.</p></div>
      </div>
    </section>
    <section id="benchmarks">
      <h2>What changes when you combine them?</h2>
      <p>These six runs use the same DepVoyage queries. The native-enabled modes also check “Allow partial order cancellation” with <code>paid</code> and <code>before_dispatch</code>. Graphify adds the call that reveals a fourth endpoint. Repowise confirms three selected links. With both, the plan retains ${plans.combined.citations} citations across ${plans.combined.relationships} relationships.</p>
      <div class="table"><table aria-label="DepVoyage evidence comparison"><thead><tr><th>Input</th><th>Links</th><th>Endpoints</th><th>False links</th><th>Plan citations</th></tr></thead><tbody>
        ${entries.map(([key, label]) => `<tr><td>${label}</td><td>${modes[key].hits.length}/6</td><td>${modes[key].endpoints}</td><td>${modes[key].false_links}/2</td><td>${plans[key]?.citations ?? "—"}</td></tr>`).join("")}
      </tbody></table></div>
      <p class="note">False links count matches against two deliberately incorrect connections. A dash means the native change plan is outside that run’s scope. Zero endpoints means no complete route through the imported links. These results describe this fixture and adapter coverage only.</p>
      <h3>When to combine tools</h3>
      <p>Start with DepVoyage for change reviews. Its optional TypeScript compiler also finds all six links here. Import an existing Graphify graph for additional call evidence or Repowise contracts for independent confirmation. The blocker comes from a reviewed warehouse rule supplied with the fixture.</p>
      <p><a href="providers.html#use-existing-exports">Connect your exports →</a></p>
      <h3>What if cancellation fails?</h3>
      <p>The sample trace records an HTTP 504 from the warehouse. <a href="providers.html#trace-a-failure-back-to-the-order-api">Follow the timeout back to the order API →</a></p>
      <h3>Reproduce the benchmark</h3>
      <p>Graphify 0.9.132 (code only) and Repowise 0.65.0 (mock embeddings, no prose) ran on the same curated Commerce fixture. DepVoyage used language parsers without the optional TypeScript compiler. The <a href="dashboard.html?view=review">Teams dashboard demo</a> uses a smaller Python sample with three services. Expand <a href="dashboard.html?view=connections">Connections</a> to see an API call and a shared event in that sample. Its counts differ from this five-repository lab.</p>
      <p>For method localization, <a href="shadow.html#evaluate-planned-lookup">compare planned lookup with existing search</a>.</p>
      <p>See <a href="providers.html#how-repowise-builds-relationships">how Repowise matches contracts and Maven packages</a> and how DepVoyage checks <a href="accuracy.html#published-bytecode-validation">Java library calls against published bytecode</a>. Review the <a href="context.html#relationship-confidence">evidence scores</a>, the <a href="accuracy.html#java-dispatch-validation">Java dispatch benchmark</a> and the <a href="accuracy.html#java-receivers-and-module-visibility">five-project receiver and module study</a>. For Spring, <a href="spring.html">trace an injected call to its provider</a> and check the <a href="accuracy.html#spring-injection-validation">Mall, JHipster and Shopizer results</a>. The <a href="accuracy.html#application-container-validation">container study</a> compares DepVoyage with five running applications. It does not score other tools.</p>
      <p>The <a href="accuracy.html#public-scip-replay">public SCIP replay</a> compares DepVoyage and Repowise against 42,963 call targets in seven Java, TypeScript and Go projects. See the per-project scores and how Go test coverage and workspace layout affect recall.</p>
      <p>On a separate <a href="accuracy.html#fastapi-call-comparison">FastAPI call sample</a>, DepVoyage and Repowise each found 23 of 23 calls and left six controls unlinked. The sample covers two Python route files.</p>
      <p>In a <a href="accuracy.html#cross-file-call-comparison">cross-file call comparison</a>, DepVoyage first found 24 of 39 calls across RocketMQ, TypeORM and Hangfire. It then missed all 14 Serilog calls on a fresh sample. After C# fixes, both tools found all 39 and all 14, with no links on 18 controls. These samples cover selected method families. The replays include fixes informed by the misses.</p>
      <p>On the separate <a href="accuracy.html#fluentvalidation-call-comparison">FluentValidation sample</a>, DepVoyage missed all 13 calls on the first run. The update recovered ten and left three overloads unresolved. Repowise matched all 13. Both left 103 framework controls unlinked.</p>
      <p>In the <a href="accuracy.html#spring-factory-inventory-replay">Spring replay</a>, DepVoyage matched 10 of 15 active observations using source and switches, and 15 of 15 after adding factory registrations. The optional <a href="accuracy.html#spring-closed-world-replay">closed-world model</a> also matched 15 of 15 without an inventory, assuming complete sources and switches. The <a href="accuracy.html#transaction-save-checks">eShop source check</a> connects event allocations to transaction saves and identifies a SQL read. These two studies evaluated DepVoyage alone.</p>
      <p>See how the predictions compared with <a href="accuracy.html#spring-runtime-validation">two running Spring Boot applications</a>. The <a href="injection.html">FastAPI, NestJS and .NET guide</a> shows what provider registrations can tell you from source. The <a href="accuracy.html#aspnet-route-validation">ASP.NET route check</a> explains how a naming convention changed 25 URLs in one application.</p>
      <p>The <a href="accuracy.html#resolution-replay">four-project replay</a> recovered five missed calls and cleared eight syntax errors. Compare the <a href="accuracy.html#frozen-source-validation">original scores</a> before and after including Directus application prefixes.</p>
      <p>The <a href="accuracy.html#enterprise-dashboard-study">nine-project study</a> records initial misses and repeat measurements. A separate <a href="accuracy.html#historical-schema-changes">schema replay</a> checks Protobuf and Avro changes against their Git parents.</p>
      <p>A separate <a href="evaluation.html#recorded-local-run">pinned Petclinic run</a> found 31 of 31 selected Angular and Java method pairs with no extra pairs for those callers. The map grouped them into 30 API contracts. This development fixture does not estimate accuracy on other projects.</p>
      <p><a href="providers.html#reproduce-the-five-repository-lab">Run the lab →</a> · <a href="${repo}/blob/${sourceRef}/benchmarks/comparison.py">Export checks</a> · <a href="providers.html#comparison">Raw results and limitations</a></p>
    </section>
  </main>`;
}
