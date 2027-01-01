const icon = (d, size = 18) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const arrow = icon('<path d="M4 12h15m-6-6 6 6-6 6"/>');
const outward = icon('<path d="M5 19 18 6M6 6h12v12"/>', 16);
const lens = icon('<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>', 18);
const branch = icon(
  '<circle cx="6" cy="5" r="2"/><circle cx="18" cy="5" r="2"/><circle cx="12" cy="19" r="2"/><path d="M6 7v2q0 3 3 3h6q3 0 3-3V7m-6 5v5"/>',
);
const cube = icon('<path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10"/>');

// Keep the comparison copy and link destinations in PRODUCTS.md.
export function productChoices(intro, hosts) {
  const symbols = new Map([
    ["Teams", icon('<circle cx="9" cy="8" r="3.5"/><path d="M2 20v-1a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v1M16 5a3.5 3.5 0 0 1 0 6.6M18 14.5a5 5 0 0 1 4 5.5"/>', 23)],
    ["Enterprise", icon('<rect x="8.5" y="2" width="7" height="5.5" rx="1.3"/><path d="M12 8v4m-7 4v-4h14v4"/><rect x="2" y="16" width="6" height="5.5" rx="1.3"/><rect x="16" y="16" width="6" height="5.5" rx="1.3"/>', 23)],
    ["Native", icon('<rect x="4" y="4" width="16" height="12" rx="1.5"/><path d="M2 19.5h20"/>')],
    ["Docker Compose", cube],
    ["Kubernetes", icon('<path d="M6 18a4.5 4.5 0 0 1-.5-9 6.5 6.5 0 0 1 12.7 1A4 4 0 0 1 18 18Z"/>')],
  ]);
  const decorate = html => html.replace(/<strong>([^<]+)<\/strong>/g, (original, label) =>
    symbols.has(label) ? `<strong>${symbols.get(label)}${label}</strong>` : original);
  return `<div class="product-options">${decorate(intro)}</div>
    <section class="deployment-choices" aria-labelledby="where-to-run-enterprise">${decorate(hosts)}</section>`;
}

export function home({ esc, explorePrompt, question }, latest) {
  return `<main id="main">
  <div class="hero wrap">
    <div class="pitch">
      <div class="eyebrow">Local-first code intelligence</div>
      <h1>A context engine <em>for your codebase.</em></h1>
      <p>ContextVoyage connects code, APIs, events and databases across your repositories in a searchable graph. You and your coding agent can trace a change from one service to the next, with file and line citations.</p>
      <div class="actions"><a class="cta" href="how-it-works.html">Watch how it works · 48s ${arrow}</a><a class="secondary" href="dashboard.html?view=review">Try the demo ${arrow}</a></div>
      <a class="engine-link" href="system.html">Explore the four index layers ${arrow}</a>
    </div>
  </div>
  <nav class="wrap workflows" aria-label="Explore code context by task">
    <a href="how-it-works.html#ask-an-agent"><strong>Find code ${arrow}</strong>Which test calls the order cancellation handler?</a>
    <a href="dashboard.html?view=map"><strong>Trace dependencies ${arrow}</strong>Which services listen for the cancellation event?</a>
    <a href="dashboard.html?view=review"><strong>Review changes ${arrow}</strong>Who needs to review the change, and which tests should run?</a>
    <a href="investigation.html#automated-root-cause-analysis"><strong>Investigate incidents ${arrow}</strong>Which service failed in the imported trace?</a>
  </nav>
  <section class="wrap quick" id="setup" aria-labelledby="setup-title">
    <div>
      <h2 id="setup-title">Try it locally</h2>
      <p>Run <code>contextvoyage init</code> to save searchable code in a local SQLite index. No LLM is required. A connected agent can read every folder you select.</p>
      <p>Paste the Explore prompt into your coding agent to get one MCP tool, <a href="agent-context.html"><code>contextvoyage_explore</code></a>. For reviews or direct file reads, <a href="setup.html#choose-a-profile">compare profiles</a>.</p>
      <div class="setup-links">
        <a href="docs.html#connect-a-coding-agent">Connect an agent ${arrow}</a>
        <a href="docs.html#install-it-yourself">Install with uv ${arrow}</a>
        <a href="docs.html#review-two-repositories">Run the sample ${arrow}</a>
      </div>
    </div>
    <div class="terminal">
      <div class="terminalbar">Agent setup · Explore</div>
      <pre><code>${explorePrompt}</code></pre>
      <a class="sample-answer" href="how-it-works.html#ask-an-agent">See the answer to “${esc(question)}” ${arrow}</a>
    </div>
    <details class="setup-options">
      <summary>More setup options</summary>
      <div class="setup-links">
        <a href="setup.html">Read the setup prompt ${arrow}</a>
        <a href="context.html#focused-review-profile">Set up the Review profile ${arrow}</a>
        <a href="context.html#retrieve-method-context">Find method context ${arrow}</a>
        <a href="context.html#plan-a-multi-part-lookup">Try a multi-part question ${arrow}</a>
        <a href="organization.html#interactive-enterprise-setup">Set up Enterprise locally ${arrow}</a>
        <a href="deployments.html#docker-compose-on-a-laptop">Run Enterprise with Docker or Helm ${arrow}</a>
        <a href="docs.html#run-a-first-review">Run your first review ${arrow}</a>
        <a href="docs.html#choose-what-to-index">Choose folders ${arrow}</a>
        <a href="docs.html#choose-an-active-worktree">Select a Git worktree ${arrow}</a>
        <a href="docs.html#select-a-workspace">Switch workspaces ${arrow}</a>
        <a href="docs.html#manage-repositories-and-delete-a-workspace">Manage repositories and delete a workspace ${arrow}</a>
        <a href="docs.html#upgrade-contextvoyage">Upgrade ContextVoyage ${arrow}</a>
        <a href="readiness.html#compatibility-in-1x">Check 1.x compatibility ${arrow}</a>
      </div>
    </details>
  </section>
  <section class="wrap explore">
    <h2>Explore ContextVoyage</h2>
    <details><summary>More demos</summary>
  <section class="quick" id="dashboard" aria-labelledby="dashboard-title">
    <div>
      <h2 id="dashboard-title">Try it with sample code</h2>
      <p>Try the read-only Commerce sample. Compare removing the publish call with introducing a syntax error. A broken file leaves the current subscriber count unknown.</p>
      <p>Use the source links to choose reviewers. Run independent contract tests to check actual API responses and event payloads.</p>
      <a href="docs.html#open-the-local-dashboard">Open the dashboard on your code ${arrow}</a>
    </div>
    <div id="review">
      <a href="dashboard.html?view=review">${branch}<span>Review an event removal<small>Check former consumers, file reviewers and a suggested test</small></span>${arrow}</a>
      <a href="dashboard.html?view=planner">${branch}<span>Try Change Planner<small>Preview a topic rename and inspect affected subscribers</small></span>${arrow}</a>
      <a href="dashboard.html?view=map">${branch}<span>Trace repository dependencies<small>Follow an event from Orders to its consumers</small></span>${arrow}</a>
      <a href="dashboard.html?view=files">${cube}<span>Review a file<small>Find callers and tests for orders/api.py</small></span>${arrow}</a>
      <a href="dashboard.html?view=batches">${branch}<span>Trace a batch export<small>Follow a Spring job from inventory to a CSV file</small></span>${arrow}</a>
      <a href="dashboard.html?view=api">${branch}<span>Browse APIs and events<small>Find handlers, outbound calls and topic subscribers</small></span>${arrow}</a>
      <a href="dashboard.html?view=database">${cube}<span>Check a database column<small>Trace total_amount through SQL, MyBatis and ORM mappings</small></span>${arrow}</a>
      <a href="dashboard.html?view=connections">${branch}<span>Compare service connections<small>Expand the API call and event between Orders and Shipping</small></span>${arrow}</a>
    </div>
  </section>
    </details>
    <details><summary>Teams and Enterprise</summary>
  <section class="home-section" id="teams" aria-labelledby="teams-title">
    <div class="section-heading">
      <h2 id="teams-title">Choose a deployment</h2>
      <a href="products.html">Compare Teams and Enterprise ${arrow}</a>
    </div>
    <div class="deployment-cards">
      <div>
        <h3>Teams</h3>
        <p>Select repositories for one team. Trace callers across local checkouts, verify source lines and find tests to run before merging.</p>
        <a href="dashboard.html?view=directory">Explore a team workspace ${arrow}</a>
        <a href="dashboard.html?view=review">Try Team review ${arrow}</a>
        <a href="small-team.html#change-a-saved-workspace">Add or remove repositories ${arrow}</a>
        <a href="small-team.html#draft-a-team-review">Review your own code ${arrow}</a>
        <a href="vscode.html">Review in VS Code ${arrow}</a>
      </div>
      <div>
        <h3>Enterprise pilot</h3>
        <p>Manage several teams on one computer, or run a shared release pilot on a VM or Kubernetes.</p>
        <a href="products.html#where-to-run-enterprise">Compare local and cloud options ${arrow}</a>
        <a href="organization.html">Onboard teams and repositories ${arrow}</a>
        <a href="enterprise-dashboard.html?view=directory">Explore team ownership ${arrow}</a>
        <a href="enterprise-dashboard.html?view=map">Trace cross-team dependencies ${arrow}</a>
        <a href="enterprise-dashboard.html?view=connections">Compare team connections ${arrow}</a>
        <a href="enterprise-dashboard.html">Try the release dashboard ${arrow}</a>
        <a href="review-portal.html">Try the migration review portal ${arrow}</a>
        <a href="enterprise.html">Set up a shared graph ${arrow}</a>
        <a href="enterprise.html#choose-pr-gate-checks">Choose PR gate checks ${arrow}</a>
      </div>
    </div>
  </section>
    </details>
    <details><summary>Guides and comparisons</summary>
  <section class="home-section" aria-labelledby="guides-title">
    <div class="section-heading">
      <h2 id="guides-title">Documentation and reference</h2>
      <a href="walkthrough.html">Read the product walkthrough ${arrow}</a>
    </div>
    ${[[
      ["Explore for coding", "Ask one question for callers, owners, source and suggested tests.", "agent-context.html"],
      ["Agent context", "Find methods from a question and verify callers and dependencies.", "context.html"],
      ["Change review", "Check Git changes and API or event contracts before merging.", "docs.html#run-a-first-review"],
      ["Incident investigation", "Correlate imported traces with indexed evidence.", "investigation.html#automated-root-cause-analysis"],
      ["Compare tools", "Choose a tool by task, compare seven public projects and try the Commerce example.", "compare.html"],
      ["CodeGraph comparison", "Compare the source lines returned for the same coding questions.", "codegraph.html"],
      ["MCP tool reference", "Choose Explore, Review, Compact or the full registry.", "tools.html"],
    ], [
      ["Framework dependency resolution", "Trace FastAPI, NestJS and .NET providers, ASP.NET Core routes and outbox saves.", "injection.html"],
      ["Runtime validation", "Check five applications and compare default, closed-world and factory-assisted Spring results.", "accuracy.html#application-container-validation"],
      ["Spring dependency injection", "Trace a Java call to its bean and compare deployment settings.", "spring.html"],
      ["System architecture", "Explore the four index layers behind ContextVoyage’s agent tools.", "system.html"],
      ["Agent evaluation", "Review the Spring PetClinic results and their limits.", "shadow.html"],
    ]].map((items, index) => {
      const links = items.map(([title, body, url]) => `<li><a href="${url}"><strong>${title}</strong><small>${body}</small>${arrow}</a></li>`).join("");
      return index === 0 ? `<ul class="resource-list" id="integrations">${links}</ul>`
        : `<details><summary>Frameworks, architecture and evaluations</summary><ul class="resource-list">${links}</ul></details>`;
    }).join("")}
  </section>
    </details>
  </section>
  <div class="news"><div class="wrap"><strong>Latest update</strong><a href="changelog.html#${latest.id}">${esc(latest.label)} ${arrow}</a></div></div>
</main>`;
}

export function layout({ workflows, catalog, repo, rev, sourceRef, esc, groups, siteUrl }, page, customContent) {
  const current = (url) => (page?.url === url ? 'aria-current="page"' : "");
  const link = (url, label) => `<a ${current(url)} href="${url}">${esc(label)}</a>`;
  const legacyTitle = {
    "docs.html": "contextvoyage",
    "enterprise-review.html": "contextvoyage-at-a-large-e-commerce-company",
    "walkthrough.html": "how-contextvoyage-works",
    "contributing.html": "find-the-code",
    "system.html": "from-source-snapshots-to-agent-answers",
    "team.html": "evaluating-a-shared-index-for-500-or-more-developers",
    "small-team.html": "from-one-repository-to-a-team-of-five-to-ten",
  }[page?.url];
  const onGuide = page?.group && !["products.html", "system.html"].includes(page.url);
  const onDemo = ["dashboard.html", "enterprise-dashboard.html", "review-portal.html"].includes(page?.url);
  const primaryLink = (url, label, active) =>
    `<a ${current(url)}${active ? ' class="section-current"' : ""} href="${url}">${esc(label)}</a>`;
  const brand =
    '<a class="brand" href="index.html"><img src="mark.svg" width="33" height="33" alt="">ContextVoyage</a>';
  const title = esc(page
    ? page.title.endsWith("ContextVoyage") ? page.title : page.title + " · ContextVoyage"
    : "ContextVoyage · A context engine for your codebase");
  const shortcuts = {
    "Everyday workflows": workflows.map(([id, label]) => ["docs.html#" + id, label]),
    "Evidence & limits": [["compare.html", "Compare tools"]],
  };
  const nav = groups
    .map(
      (name) =>
        `<section><h3>${name}</h3>${(shortcuts[name] ?? []).map(([url, label]) => link(url, label)).join("")}${catalog
          .filter((item) => item.group === name)
          .map((item) => link(item.url, item.label))
          .join("")}</section>`,
    )
    .join("");
  const anchors = (page?.headings ?? []).map(({ id, label }) => link("#" + id, label)).join("");
  const guide = page?.html?.replace("</h1>", `</h1>${anchors
    ? `<details class="compact-toc"><summary>On this page</summary><nav aria-label="On this page">${anchors}</nav></details>`
    : ""}`);
  const description = esc(page
    ? page.description ?? page.label + " · ContextVoyage documentation for developers and coding agents."
    : "ContextVoyage is a local-first code context engine for developers and coding agents. Find code, trace dependencies, review changes and investigate incidents across repositories.");
  const canonical = siteUrl + (page?.url ?? "");
  return `<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title}</title><meta name="description" content="${description}">
${page?.unlisted ? '<meta name="robots" content="noindex">' : ""}
<link rel="canonical" href="${canonical}">
<meta property="og:type" content="website"><meta property="og:site_name" content="ContextVoyage">
<meta property="og:url" content="${canonical}"><meta property="og:title" content="${title}">
<meta property="og:description" content="${description}">
<meta name="twitter:card" content="summary"><meta name="twitter:title" content="${title}">
<meta name="twitter:description" content="${description}">
<link rel="icon" href="mark.svg"><link rel="stylesheet" href="style.css?v=${rev}">
<script defer src="search.js?v=${rev}"></script>${page?.diagrams ? '<script defer src="mermaid.min.js"></script>' : ""}
<script defer src="app.js?v=${rev}"></script></head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header><div class="wrap top">${brand}
<button class="toggle" aria-label="Main menu" aria-expanded="false" aria-controls="primary">${icon('<path d="M3 5h18M3 12h18M3 19h18"/>', 22)}</button>
<nav id="primary" aria-label="Main">
${primaryLink("docs.html", "Docs", onGuide)}${link("how-it-works.html", "How it works")}${primaryLink("dashboard.html", "Demos", onDemo)}${link("system.html", "Architecture")}${link("products.html", "Deployments")}
</nav><button class="search" aria-label="Search documentation" aria-keyshortcuts="/">${lens}<span>Search</span><kbd aria-hidden="true">/</kbd></button>
</div></header>
${
  page && !customContent
    ? `<main id="main" class="docs wrap">
<aside class="sidebar"><button aria-expanded="false" aria-controls="directory">Browse guides</button><nav id="directory" aria-label="Guides">${nav}</nav></aside>
<article${legacyTitle ? ` id="${legacyTitle}"` : ""}><div class="byline"><span>${page.group}</span><a href="${repo}/blob/${sourceRef}/${page.file === "tools" ? "contextvoyage/graph.py" : page.file}">View source ${outward}</a></div>${guide}</article>
<aside class="toc">${anchors ? `<nav aria-label="On this page"><h3>On this page</h3>${anchors}</nav>` : ""}</aside>
</main>`
    : customContent
}
<footer><div class="wrap">${brand}<a href="${repo}">GitHub</a><a href="changelog.html">Updates</a><a href="public-benchmark.html">Benchmarks</a><a href="contributing.html">Contribute</a><a href="security.html">Security</a><a href="${repo}/blob/${sourceRef}/LICENSE">MIT license</a><a class="rev" href="${repo}/commit/${sourceRef}">Build ${rev} ${outward}</a></div></footer>
<dialog aria-label="Search documentation"><form method="dialog"><input aria-label="Search" placeholder="Search guides, tools and arguments…" type="search" autofocus><button type="button" class="close-search">Close</button></form><p class="search-status" role="status"></p><div class="results"></div></dialog>
</body></html>`;
}

export const indexLayers = `<figure class="context-stack" aria-label="Agents query four layers through MCP. Source files and optional inputs feed the same SQLite index.">
  <div class="stack-agents">
    <div><b>Review agent</b><small>review_change</small></div>
    <div><b>Incident agent</b><small>diagnose_incident</small></div>
    <div><b>Coding agent</b><small>contextvoyage_explore</small></div>
  </div>
  <div class="stack-tools"><b>Read-only tools over MCP</b><span>Local workspace or shared gateway with folder permissions</span></div>
  <div class="stack-layers">
    <a href="#lexical-search"><b>1 · Lexical</b><span>BM25 and literal search</span><small>search_code</small></a>
    <a href="#symbol-graph"><b>2 · Symbol graph</b><span>AST, compiler and SCIP</span><small>find_symbol</small></a>
    <a href="#service-contracts"><b>3 · Contracts</b><span>Routes, topics and consumers</span><small>references</small></a>
    <a href="#semantic-search"><b>4 · Semantic</b><span>Embeddings and hybrid retrieval</span><small>locate_code</small></a>
  </div>
  <div class="stack-base"><b>One SQLite snapshot per query</b><span>Refresh from working files or index a specific Git revision.</span></div>
  <div class="stack-inputs">
    <div><b>Source files</b><span>Code and text</span></div>
    <div><b>Symbols</b><span>Parsers and optional symbol imports</span></div>
    <div><b>Configuration</b><span>Routes and event names</span></div>
    <div><b>Code chunks</b><span>Optional local embeddings</span></div>
  </div>
</figure>`;
