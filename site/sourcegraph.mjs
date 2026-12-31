export const sourcegraph = {
  url: "sourcegraphcomparision.html",
  unlisted: true,
  title: "ContextVoyage vs Sourcegraph",
  description: "Compare how ContextVoyage and Sourcegraph find service dependencies, investigate a removed event and coordinate changes across repositories.",
  content: `<main id="main" class="wrap comparison-page">
    <h1>ContextVoyage <em>vs</em> Sourcegraph</h1>
    <p class="intro">Start with ContextVoyage to review who depends on a contract you plan to change. Start with Sourcegraph to search across an organization and roll out edits across many repositories.</p>
    <section>
      <h2>What happens when Orders stops publishing cancellations?</h2>
      <p>Shipping needs to stop dispatching cancelled orders. Warehouse needs to release reserved stock. If you look only at the new revision, you can miss both teams because the publisher is gone.</p>
      <div class="scenario-list">
        <div><h3>Review the change in ContextVoyage</h3>
          <p>Open the <a href="dashboard.html?view=review">Commerce review</a>. Compare the two previous subscribers to the zero current links for <code>order.cancelled</code>. Follow the citations to Shipping and Warehouse, then ask both owners how they will receive cancellations.</p>
        </div>
        <div><h3>Investigate in Sourcegraph</h3>
          <p>Use <a href="https://sourcegraph.com/docs/code-search">Code Search</a> to find the topic in the base revision and inspect the diff. Ask <a href="https://sourcegraph.com/docs/deep-search">Deep Search</a> which handlers still expect the event and whether a replacement exists. Check its sources for each handler.</p>
        </div>
      </div>
      <div class="finding"><h3>What would make the change safe?</h3>
        <p>Verify that a cancelled order stops dispatch and releases stock through the replacement path. A count of zero current links alone proves neither outcome.</p>
      </div>
    </section>
    <section>
      <h2>Choose by task</h2>
      <div class="scenario-list">
        <div><h3>Trace a database change</h3>
          <p>In <a href="dashboard.html?view=database">ContextVoyage</a>, select <code>sales.orders</code> and <code>total_amount</code> to inspect mapped reads and writes. Use Sourcegraph to search for other spellings, generated queries or conventions outside the supported mappings.</p>
        </div>
        <div><h3>Give a coding agent context</h3>
          <p>Both support MCP. Ask a <a href="tools.html#review-tools">ContextVoyage agent</a> for affected consumers, owners and suggested tests. Use <a href="https://sourcegraph.com/mcp">Sourcegraph MCP</a> for code search, definitions, references and follow-up research.</p>
        </div>
        <div><h3>Coordinate a migration</h3>
          <p>Track <a href="enterprise.html#track-consumer-migrations">consumer decisions</a> in ContextVoyage. Use Sourcegraph <a href="https://sourcegraph.com/docs/batch-changes">Batch Changes</a> to preview edits and publish pull requests. Follow adoption over time with <a href="https://sourcegraph.com/docs/code-insights">Code Insights</a>.</p>
        </div>
        <div><h3>Choose a deployment</h3>
          <p>ContextVoyage runs locally without an LLM under the MIT license. Its <a href="products.html">shared deployment</a> is a controlled pilot. Sourcegraph offers <a href="https://sourcegraph.com/pricing">commercial cloud and self-hosted options</a> with enterprise support.</p>
        </div>
      </div>
    </section>
    <section>
      <h2>Check both tools on a change you know</h2>
      <p>Pick a past migration with a known list of consumers. Give both tools the same repositories, permissions and revisions. Count missed consumers and false matches, then time how long it takes to verify the evidence. Check for skipped files and dynamic configuration before trusting an empty result.</p>
      <p class="note">This comparison covers documented workflows. We haven’t benchmarked ContextVoyage against Sourcegraph. See <a href="accuracy.html">what ContextVoyage’s accuracy studies measured</a>.</p>
    </section>
  </main>`,
};
