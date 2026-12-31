import { tourPage } from "./tour.mjs";
import { compare } from "./compare.mjs";
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { posix as path } from "node:path";
import { Marked } from "marked";
import GithubSlugger from "github-slugger";
import { sourcegraph } from "./sourcegraph.mjs";
import { home, layout } from "./templates.mjs";

process.chdir(import.meta.dirname);
const repo = "https://github.com/linson007/depvoyage";
const siteUrl = "https://linson007.github.io/depvoyage/";
const read = (file) => readFileSync("../" + file, "utf8");
const git = (...args) => execFileSync("git", args, { cwd: "..", encoding: "utf8" }).trim();
const rev = git("rev-parse", "--short", "HEAD");
const sourceRef = git("rev-parse", "HEAD");
const files = new Set(git("ls-files").split("\n"));
const [tools, compact, reviewTools, exploreTools] = JSON.parse(
  execFileSync(
    "python3",
    ["-c", "import json; from depvoyage.graph import TOOLS, COMPACT, REVIEW_TOOLS, EXPLORE_TOOLS; print(json.dumps([TOOLS, sorted(COMPACT), sorted(REVIEW_TOOLS), sorted(EXPLORE_TOOLS)]))"],
    { cwd: ".." },
  ),
);
const groups = {
  "Get started": {
    "GUIDE.md": "Overview & setup",
    "architecture/README.md": "Product walkthrough",
    SMALL_TEAM: "DepVoyage Teams",
    "editors/vscode/README.md": "VS Code extension",
    "setup.md": "Agent setup prompt",
    AGENT_CONTEXT: "Explore for coding",
    CONTEXT: "Agent context",
    tools: "MCP reference",
    "CHANGELOG.md": "Project updates",
  },
  "Understand the system": {
    SYSTEM: "System design",
    DATABASE: "Database schema and impact",
    COMPILER: "Compiler analysis",
    INJECTION: "Framework dependency resolution",
    SPRING: "Spring dependency injection",
    BATCHES: "Batch jobs and file exchanges",
    SLICES: "Dependency slices",
    DISCOVERY: "Semantic search",
    PROVIDERS: "Graphify & Repowise",
    INVESTIGATION: "Change & incident reviews",
  },
  "Deploy & operate": {
    PRODUCTS: "Teams vs Enterprise",
    "GATEWAY.md": "Shared gateway",
    ORGANIZATION: "Organization setup",
    ENTERPRISE: "DepVoyage Enterprise",
    IDENTITY: "Identity & access",
    OPERATIONS: "Operations",
    READINESS: "Production readiness",
    "SECURITY.md": "Security",
  },
  Evaluate: {
    CODEGRAPH: "CodeGraph comparison",
    USER_WORKFLOWS: "Usability review (historical)",
    ENTERPRISE_REVIEW: "Enterprise review (historical)",
    ACCURACY: "Accuracy & limits",
    SHADOW: "Agent evaluation",
    PUBLIC_BENCHMARK: "Public benchmarks",
    EVALUATION: "Cross-repository study",
    TEAM: "Team load tests",
  },
  Project: { ROADMAP: "Roadmap", "CONTRIBUTING.md": "Contributing" },
  "Engineering appendix": { REGRESSIONS: "Engineering appendix" },
};
const pages = new Map();
function register(group, key, label) {
  const file = key.includes(".") || key === "tools" ? key : "architecture/" + key + ".md";
  const base =
    { "GUIDE.md": "docs", "architecture/README.md": "walkthrough", "editors/vscode/README.md": "vscode" }[file] ??
    path.basename(file, ".md").toLowerCase().replaceAll("_", "-");
  if (!/^[a-z0-9-]+$/.test(base) || base === "index" || [...pages.values()].some((p) => p.base === base))
    throw new Error("Invalid or duplicate page name " + file);
  pages.set(file, { file, label, group, base, url: base + ".html", headings: [] });
}
for (const [group, items] of Object.entries(groups))
  for (const [key, label] of Object.entries(items)) register(group, key, label);
Object.assign(pages.get("architecture/PRODUCTS.md"), {
  description: "Compare one team’s local repository map with multi-team ownership, indexing and shared release readiness in Enterprise.",
});
pages.get("architecture/ORGANIZATION.md").description = "Onboard teams, assign repositories, index Git projects and trace dependencies in a private or shared DepVoyage installation.";
pages.get("architecture/INJECTION.md").description = "Trace FastAPI, NestJS and .NET providers, follow ASP.NET Core routes and compare Spring predictions with running Boot applications.";
pages.get("architecture/SPRING.md").description = "Follow an injected Java call to a Spring bean or factory, compare profiles and verify qualifier and primary selection with source citations.";
pages.get("architecture/BATCHES.md").description = "Trace Spring Batch XML and Java jobs through schedules, steps, readers and writers to the services that import their files.";
pages.get("GUIDE.md").description = "Install or upgrade DepVoyage, connect a coding agent, and review changes with the local dashboard, CLI and MCP tools.";
const descriptions = {
  database: "Check SQL declarations, foreign keys, MyBatis queries and ORM properties before changing a database column.",
  walkthrough: "Follow a partial cancellation from the Orders API to its subscribers, warehouse policy and unanswered carrier questions.",
  "small-team": "Review a local Git change across repositories, check former subscribers and draft a reviewer list from cited source lines.",
  vscode: "Run DepVoyage on a saved file or staged changes from a local VS Code extension development host.",
  setup: "Configure a coding agent in a trusted repository, select folders and verify local MCP access with a known caller.",
  context: "Choose a revision, find a method from a question and verify callers and dependencies with a coding agent.",
  "agent-context": "Ask a coding question, follow cited callers and verify a managed workspace or a scoped snapshot.",
  codegraph: "Compare DepVoyage and CodeGraph on source retrieval, contract changes and shared access for coding agents.",
  tools: "Compare Explore, Review, Compact and Full MCP tools, check input limits and copy example arguments.",
  changelog: "Find versioned changes to DepVoyage and check whether your installation needs a refresh, restart or migration.",
  system: "Trace Git files through extraction, SQLite indexing, graph traversal and cited answers for coding agents.",
  compiler: "Choose compiler scope and trace TypeScript, Java and Go calls across files with optional compiler helpers.",
  slices: "Follow the values and decisions that lead to a warehouse request with forward and backward code slices.",
  discovery: "Find candidate entry points from a customer phrase using a local semantic model and verify the source.",
  providers: "Import Graphify and Repowise exports and compare the evidence they add to a cross-service change review.",
  investigation: "Investigate a warehouse timeout and distinguish observed trace failures from paths inferred from code.",
  gateway: "Choose Unix or HTTP access, configure repository grants and verify shared MCP requests against a private index.",
  enterprise: "Pilot shared publication, check pull requests and collect owner decisions for a multi-team release.",
  identity: "Connect a federated issuer and verify how signed subject grants intersect with local gateway permissions.",
  operations: "Troubleshoot a busy workspace, failed refresh, stale branch or deployment mismatch on a shared index.",
  readiness: "Check compiler scope, back up local state and rehearse upgrades, rollback and shared deployment pilots.",
  security: "Report a vulnerability privately and review source retention, client permissions and outbound operations.",
  "user-workflows": "Read the December 2026 historical assessment of small-team review workflows and its proposed usability pilot.",
  "enterprise-review": "Review the historical Enterprise pilot findings for v0.10.0 and find current deployment readiness checks.",
  accuracy: "Compare call targets, framework registrations and runtime observations with pinned datasets and inspect known misses.",
  shadow: "Measure method retrieval, coding repairs, review quality and incident diagnosis with reproducible agent evaluations.",
  "public-benchmark": "Reproduce public service resolution and compiler benchmarks and inspect coverage limits by workload.",
  evaluation: "Follow an Angular request to a Java handler and reproduce the pinned PetClinic cross-repository study.",
  team: "Inspect Unix gateway latency and expected denials with 550 simulated users and concurrent refreshes.",
  roadmap: "Check implemented review workflows and upcoming validation for local indexes, agents and shared deployments.",
  contributing: "Run tests, build the documentation, verify Commerce demos and prepare a DepVoyage release.",
  regressions: "Look up regression fixtures for compiler calls, workspace review, framework injection and gateway workloads.",
};
for (const page of pages.values()) page.description ??= descriptions[page.base];
for (const file of files) {
  if (/^architecture\/[^/]+\.md$/.test(file) && !pages.has(file))
    register("Understand the system", file, read(file).split("\n")[0].replace(/^# /, ""));
}

rmSync("dist", { recursive: true, force: true });
mkdirSync("dist");
const copy = (file, name) => copyFileSync(file, "dist/" + name);
copy("../setup.md", "setup.md");
for (const name of ["style.css", "app.js", "mark.svg", "tour.mp4", "tour.png"]) copy(name, name);
for (const font of ["manrope", "newsreader"]) {
  const folder = "node_modules/@fontsource-variable/" + font + "/";
  copy(folder + "LICENSE", font + "-license.txt");
  copy(folder + "files/" + font + "-latin-wght-normal.woff2", font + ".woff2");
}
copy("node_modules/@fontsource-variable/newsreader/files/newsreader-latin-wght-italic.woff2", "italic.woff2");
copy("node_modules/mermaid/dist/mermaid.min.js", "mermaid.min.js");
copy("node_modules/mermaid/THIRD_PARTY_NOTICES", "mermaid-notices.txt");
copy("node_modules/mermaid/LICENSE", "mermaid-license.txt");

const esc = (s) =>
  s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const catalog = [...pages.values()];
const search = [];
// These combinations are checked by the handlers after schema validation.
const argumentNotes = {
  database_schema: "Start with no arguments or filter using query. Use a returned table ID to list columns. Give that table and an unqualified column name for evidence. Query applies only to lists. Check possible uses and inferred mappings separately.",
  simulate_proposal: "For remove_column, set node to an exact table ID and replacement to the current column name. Check details.column_impact and the broader table references separately.",
  list_batches: "Use trigger with jobs only. A configured job name can label a job without identifying its trigger. Use the returned node for impact. The default excludes test fixtures. Choose files for exchanges and runs for supplied observations.",
  index_status: "When available, spring_injections counts visible Java call sites by bean selection status. framework_injections counts inferred FastAPI, NestJS and .NET links.",
  expand_node: "For injects links, check injection.provider and the optional injection.registration. For Spring calls, check spring_injection for the injection point, provider citation and selection reason. A dynamic factory can return different implementations. Check closed_world for complete-input assumptions and outbox_save for a second queues_event citation.",
  find_path: "Follow injects links from consumers to providers. Inspect spring_injection on individual Java links. Bean suggestions do not alter the shortest path.",
  dependency_map: "Use links to filter by relationship. Supply an exact focus for a direction or depth beyond one hop. Nodes and unresolved targets are separate sections.",
  impact_summary: "Choose exactly one of node, nodes, path, paths or service. File detail requires nodes grouped by service.",
  review_change: "Supply paths, a requirement or both. Conditions and removal previews require a requirement.",
  plan_business_change: "Use field and new_type together or request a removal. Both operations need a mode that includes native facts.",
};
function describeField(spec) {
  const number = value => value.toLocaleString("en-US");
  const details = [spec.items ? "array of " + spec.items.type + "s" : spec.type];
  if (spec.enum) details.push(spec.enum.join(", "));
  for (const [min, max, unit] of [
    [spec.minimum, spec.maximum, ""],
    [spec.minLength, spec.maxLength, " characters"],
    [spec.minItems, spec.maxItems, " items"],
  ]) {
    if (max != null)
      details.push((min == null ? "up to " + number(max) : number(min) + "–" + number(max)) + unit);
  }
  if (spec.items) details.push("each " + describeField(spec.items));
  return details.join(" · ");
}

// Keep the original heading IDs for bookmarks, search results and guide links.
function organizeSections(page, html) {
  const sections = html.split(/(?=<h2 id=")/);
  if (page.base === "changelog") {
    const recent = sections.splice(0, 6);
    const archive = new Map();
    const headings = page.headings.splice(5);
    for (const [i, section] of sections.entries()) {
      const { label, id } = headings[i];
      const period = label.match(/[A-Z][a-z]+ 20\d\d/)?.[0] ?? "Earlier releases";
      if (id === "release-compatibility") {
        page.headings.push(headings[i]);
        continue;
      }
      if (!archive.has(period)) {
        const anchor = "archive-" + period.toLowerCase().replaceAll(" ", "-");
        page.headings.push({id:anchor, label:period});
        archive.set(period, [`<details class="chapter"><summary id="${anchor}">${period}</summary>`]);
      }
      archive.get(period).push(section);
    }
    return recent.join("") + [...archive.values()].map(parts => parts.join("") + "</details>").join("")
      + sections.filter(s => s.startsWith('<h2 id="release-compatibility"')).join("");
  }
  if (!["docs", "accuracy", "context", "shadow", "enterprise", "organization"].includes(page.base)) return html;
  return sections.map((section, i) => {
    if (!i || (page.base === "docs" && i === 1)) return section;
    return '<details class="chapter"><summary>' + section.replace("</h2>", "</h2></summary>") + "</details>";
  }).join("");
}

function render(page) {
  const slugger = new GithubSlugger();
  let section;
  const md = new Marked({
    walkTokens(token) {
      if (!["link", "image"].includes(token.type)) return;
      if (token.href.startsWith("https://linson007.github.io/depvoyage/")) {
        const local = token.href.slice("https://linson007.github.io/depvoyage/".length);
        token.href = local.startsWith("#") ? "index.html" + local : local || "index.html";
        return;
      }
      if (/^(https?:|mailto:|#)/.test(token.href)) return;
      const [relative, hash] = token.href.split("#");
      const name = path.normalize(path.join(path.dirname(page.file), decodeURIComponent(relative)));
      let href = pages.get(name)?.url;
      if (name === "architecture") href = "walkthrough.html";
      if (!href && /^architecture\/[\w.-]+\.(png|jpg|webp)$/.test(name) && files.has(name)) {
        href = path.basename(name);
        copy("../" + name, href);
      }
      if (!href) {
        const kind = files.has(name) ? "blob" : "tree";
        if (kind === "tree" && ![...files].some(file => file.startsWith(name.replace(/\/$/, "") + "/")))
          throw new Error(page.file + " references an untracked file or directory " + name);
        href = repo + "/" + kind + "/" + sourceRef + "/" + name;
      }
      token.href = href + (hash ? "#" + hash : "");
    },
    renderer: {
      heading({ tokens, depth, text }) {
        const label = text
          .replaceAll(/[`*_]/g, (m) => (m === "_" ? "_" : ""))
          .replaceAll(/\[([^\]]+)\]\([^)]+\)/g, "$1");
        const id = slugger.slug(label);
        const title = ({
          "context.html#review-a-change": "Compare two index snapshots",
          "shadow.html#five-follow-up-evaluations": "Planner transfer, tool selection and incident timing",
          "shadow.html#additional-validation-rounds": "Java filenames, alert confidence and cache limits",
          "shadow.html#rounds-11-through-20": "Java parsing, repairs and source recovery",
          "shadow.html#rounds-21-through-40": "Method lookup, deployment windows and permissions",
        })[page.url + "#" + id] ?? label;
        if (depth === 1) page.title = label;
        if (depth === 2 || (page.base === "docs" && ["install-it-yourself","review-two-repositories","run-a-first-review"].includes(id))) page.headings.push({ id, label:title });
        section = [title, page.label, page.url + "#" + id, ""];
        search.push(section);
        return (
          "<h" + depth + ' id="' + esc(id) + '">' + (title === label ? this.parser.parseInline(tokens) : esc(title)) + "</h" + depth + ">\n"
        );
      },
      codespan({ text }) {
        if (section) section[3] += " " + (text.match(/--[a-z][\w-]*/g) ?? []).join(" ");
        return false;
      },
      code({ text, lang }) {
        if (lang === "mermaid") {
          page.diagrams = true;
          return '<div class="diagram"><pre class="mermaid">' + esc(text) + "</pre></div>";
        }
        if (section && ["sh", "bash", "shell"].includes(lang)) {
          const flags = text.match(/--[a-z][\w-]*/g) ?? [];
          section[3] += " " + [...new Set(flags)].join(" ");
        }
        return "<pre><code>" + esc(text) + "</code></pre>";
      },
      html({ text }) {
        return /^\s*<\/?(?:details|summary)>/.test(text) ? text : esc(text);
      },
    },
  });
  if (page.file === "tools") {
    page.title = "MCP tool reference";
    search.push([page.title, "Tools", page.url]);
    page.headings.push({id:"explore-mode", label:"Explore mode"});
    search.push(["Explore mode",page.title,"tools.html#explore-mode"]);
    page.headings.push({id:"review-tools", label:"Review tools"});
    search.push(["Review tools",page.title,"tools.html#review-tools"]);
    page.headings.push({ id: "compact-mode", label: "Compact mode" });
    search.push(["Compact mode", page.title, "tools.html#compact-mode"]);
    const compactLinks = compact.map((name) => `<a href="#${name}"><code>${name}</code></a>`);
    const examples = {
      depvoyage_explore: {query:"Who consumes order.cancelled?"},
      index_status: {}, review_change: {paths:["orders/api.py"]},
      locate_code: {query:"order.cancelled", task:"auto"},
      impact_summary: {path:"orders/api.py"},
      database_schema: {table:"table:~orders/sales.orders",column:"total_amount"},
      search_code: {query:"order.cancelled"},
    };
    const rows = [...tools].sort((a, b) => a.name.localeCompare(b.name)).map((tool) => {
      const { name, description, inputSchema: schema } = tool;
      page.headings.push({ id: name, label: name });
      search.push([name, description, "tools.html#" + name, Object.keys(schema.properties).join(" ")]);
      const fields = Object.entries(schema.properties)
        .map(
          ([field, spec]) =>
            "<li><code>" +
            esc(field) +
            "</code> · " +
            esc(describeField(spec)) +
            (schema.required.includes(field) ? " · required" : " · optional") +
            "</li>",
        )
        .join("");
      const detail = esc([description, argumentNotes[name]].filter(Boolean).join(" "));
      const profiles = ["Full", ...(reviewTools.includes(name) ? ["Review"] : []), ...(compact.includes(name) ? ["Compact"] : []), ...(exploreTools.includes(name) ? ["Explore"] : [])];
      const example = examples[name];
      if (example && (schema.required.some(k => !(k in example)) || Object.keys(example).some(k => !(k in schema.properties))))
        throw new Error("Outdated MCP example for " + name);
      return `<section class="tool-entry" data-profiles="${profiles.join(" ")}"><h2 id="${name}" class="tool-name"><code>${name}</code></h2><p><small>${profiles.join(" · ")}</small>${detail}</p>${
        fields ? `<ul>${fields}</ul>` : "<p>No arguments required.</p>"
      }${example ? `<p>Example arguments</p><pre><code>${esc(JSON.stringify(example))}</code></pre>` : ""}</section>`;
    });
    return (
      `<h1>MCP tool reference</h1><p>Find arguments and limits for all ${tools.length} read-only tools. Use Search to find a tool or an argument such as <code>expected_generation</code>. <a href="docs.html#connect-a-coding-agent">Connect a coding agent</a> to get started.</p>
      <p>For coding, try <a href="#explore-mode">Explore</a>. For a first local API or event review, start with the <a href="#review-tools">focused review profile</a>. Choose the <a href="#compact-mode">compact profile</a> to find methods and read files. Switching from Review to Compact removes ${reviewTools.filter(name => !compact.includes(name)).map(name => `<code>${name}</code>`).join(", ")}. Omit all profile flags for Full. Profiles change the available tools, leaving workspace access unchanged.</p>` +
      `<p>For tools with <code>offset</code> or <code>after</code>, pass the first response’s
      <code>snapshot_info.generation</code> as <code>expected_generation</code> on later pages.
      Restart from the first page if the snapshot changes.</p>` +
      `<h2 id="explore-mode">Explore mode</h2>
      <p>Preview the single-tool profile with <code>depvoyage connect --workspace shop --explore --print</code>.
      Ask <a href="#depvoyage_explore"><code>depvoyage_explore</code></a> for a caller, a path or a contract reader.
      Check cited source, visible owners, tests and gaps. Read the <a href="agent-context.html">coding guide</a>
      for freshness checks and <a href="gateway.html#limit-tools-and-check-service-health">gateway permissions</a>.</p>
      <h2 id="review-tools">Review tools</h2>
      <p>Preview the ${reviewTools.length}-tool local profile with <code>depvoyage connect --workspace shop --review-tools --print</code>.
      Start with <code>index_status</code> and supply paths or a mapped requirement to <code>review_change</code>.
      Only this profile lets <code>get_evidence</code> read a retained search hit when no fact excerpt exists.
      Supply the returned path, line and digest.
      This profile retains the same workspace permissions.</p>
      <p>${reviewTools.map(name=>`<a href="#${name}"><code>${name}</code></a>`).join(" · ")}</p>
      <h2 id="compact-mode">Compact mode</h2>
      <p>Run
      <code>depvoyage serve --workspace shop --compact</code> with your workspace name.
      Use <code>depvoyage connect --workspace shop --compact --print</code> to preview the configuration.
      The local stdio server exposes only these ${compact.length} tools. It retains access to the selected index.
      Use <a href="gateway.html">gateway grants</a> to restrict access.</p>
      <p>${compactLinks.join(" · ")}</p>
      <p><a href="context.html#review-changed-files-with-an-agent">Review changed files with an agent</a>
      or check the <a href="context.html#proposal-limits">limits of proposal simulations</a>.</p>` +
      `<label class="profile-picker">Show tools for <select id="tool-profile">
        <option>Full</option><option>Explore</option><option>Review</option><option>Compact</option>
      </select> <output id="tool-count">${tools.length} tools</output></label>` + rows.join("")
    );
  }
  const html = organizeSections(page, md.parse(read(page.file)));
  if (!page.title) throw new Error("Missing title for " + page.file);
  return html.replaceAll("<table>", '<div class="table"><table>').replaceAll("</table>", "</table></div>");
}
for (const page of catalog) page.html = render(page);
const common = { catalog, repo, rev, sourceRef, esc, groups: Object.keys(groups), siteUrl };
const output = new Map();
const tour = {
  url: "how-it-works.html", title: "How DepVoyage works",
  description: "Watch a Python publish call become a searchable SQLite relationship, then follow an MCP review to both subscribers in the Commerce sample.",
};
const sample = JSON.parse(execFileSync("python3", ["-m", "scripts.site_tour"], { cwd: ".." }));
output.set(tour.url, layout(common, tour, tourPage(common, read, sample)));
search.push(["How indexing works", "Video · Parsing, extraction and MCP commands", tour.url,
  "how it works indexer internals parser extractors SQLite syntax tree tools/call review_change walkthrough tutorial"]);
for (const page of catalog) {
  const deploymentsPage = page.base === "products"
    ? `<main id="main" class="deployments wrap"><article id="depvoyage-team-or-enterprise">${page.html}</article></main>`
    : undefined;
  output.set(page.url, layout(common, page, deploymentsPage));
}
// Reuse the shipped dashboard UI with read-only data from the built-in sample.
const demo = execFileSync("python3", ["-m", "scripts.dashboard_demo"], { cwd: "..", encoding: "utf8", maxBuffer: 4 * 1024 * 1024 });
writeFileSync("dist/commerce.js", "window.commerceData=" + demo + ";");
for (const name of ["web.css", "web.tasks.js", "web.review.js", "web.planner.js", "web.organization.js", "web.connections.js", "web.js"]) copy("../depvoyage/" + name, name);
for (const name of ["preview.css", "preview.js"]) copy(name, name);
const workspace = read("depvoyage/web.html")
  .replace("<head>", `<head><meta name="robots" content="noindex"><meta http-equiv="Content-Security-Policy" content="connect-src 'none'">`)
  .replace('<script defer src="/web.workspaces.js"></script>', "")
  .replace('src="/web.connections.js"', `src="web.connections.js?v=${rev}"`)
  .replace('src="/web.tasks.js"', `src="web.tasks.js?v=${rev}"`)
  .replace('src="/web.organization.js"', `src="web.organization.js?v=${rev}"`)
  .replace('src="/web.planner.js"', `src="web.planner.js?v=${rev}"`)
  .replace('src="/web.review.js"', `src="web.review.js?v=${rev}"`)
  .replace('href="/web.css"', `href="web.css?v=${rev}"`)
  .replace('<script defer src="/web.js"></script>', `<link rel="stylesheet" href="preview.css?v=${rev}">
    <script defer src="commerce.js?v=${rev}"></script>
    <script defer src="preview.js?v=${rev}"></script>
    <script defer src="web.js?v=${rev}"></script>`);
output.set("commerce.html", workspace);
output.set("commerce-enterprise.html", workspace.replace("<body>", "<body data-enterprise>"));
copy("../depvoyage/web.portal.js", "web.portal.js");
copy("portal-preview.js", "portal-preview.js");
const portal = read("depvoyage/web.portal.html")
  .replace("<head>", `<head><meta name="robots" content="noindex"><meta http-equiv="Content-Security-Policy" content="connect-src 'none'; form-action 'none'">`)
  .replace('href="/review/style.css"', `href="web.css?v=${rev}"`)
  .replace('<script defer src="/review/app.js"></script>', `<script defer src="commerce.js?v=${rev}"></script>
    <script defer src="portal-preview.js?v=${rev}"></script>
    <script defer src="web.portal.js?v=${rev}"></script>`)
  .replace(/<header>.*<\/header>/, "")
  .replace(/<form id="login"[\s\S]*?<\/form>/, "");
if (portal.includes("password") || portal.includes("/review/")) throw Error("Unexpected live portal markup");
output.set("commerce-portal.html", portal);
const demos = [
  ["dashboard.html", "Teams", "Teams dashboard", "commerce.html", "docs.html#review-two-repositories"],
  ["enterprise-dashboard.html", "Enterprise", "Enterprise dashboard", "commerce-enterprise.html", "organization.html"],
  ["review-portal.html", "Review portal", "Enterprise review portal", "commerce-portal.html", "enterprise.html#start-the-shared-portal"],
];
for (const [url, label, title, frame, guide] of demos) {
  const tabs = demos.map(([path, name]) =>
    `<a href="${path}"${path === url ? ' aria-current="page"' : ""}>${name}</a>`).join("");
  search.push([title, "Interactive dashboard · Commerce demo", url]);
  if (url !== "review-portal.html") {
    search.push(["Batch & exports", "Spring Batch jobs, XML steps, schedules and file exchanges · " + title, url + "?view=batches"]);
    search.push(["Database", "SQL tables, MyBatis mappings and column impact · " + title, url + "?view=database"]);
    search.push(["API & events", "Exposed APIs, outbound calls and message topics · " + title, url + "?view=api"]);
  }
  output.set(url, layout(common, {url, title, description: `Explore the ${title} with synthetic data from the read-only Commerce sample.`}, `
    <main id="main" class="demo-page">
      <div class="demo-bar"><h1>Commerce demo<span class="visually-hidden"> · ${title}</span></h1>
        <nav aria-label="Switch demo">${tabs}</nav>
        <p>Read-only sample</p>
        <a href="${guide}">Setup guide →</a>
      </div>
      <div class="sample-task">${{
        "dashboard.html": '<a href="dashboard.html?view=review">Review the event removal</a> · Check both former subscribers in the selected repositories.',
        "enterprise-dashboard.html": 'Which Warehouse revision is holding up staging? <a href="enterprise-dashboard.html?view=freshness">Publication details</a> · <a href="review-portal.html">Owner decision</a>',
        "review-portal.html": 'Filter the registry by <b>blocked</b> and open Migration history. <a href="review-portal.html?view=timeline">Inspect the incident timeline</a>',
      }[url]}</div>
      <noscript><p>The interactive sample requires JavaScript. <a href="${guide}">Read the setup guide</a>.</p></noscript>
      <iframe width="100%" height="720" src="${frame}?v=${rev}" title="${title}"></iframe>
    </main>`));
}

const plans = JSON.parse(read("benchmarks/provider_example.json"));
const comparison = {
  url: "compare.html",
  title: "DepVoyage vs Graphify vs Repowise",
  description: "Choose DepVoyage, Graphify or Repowise by task. Compare compiler call accuracy across seven projects and explore a five-repository change review.",
};
// Enrich the generated headings so searches for annotations and flags
// reach the guide without duplicating a result for the same section.
for (const [anchor, terms, preferred] of [
  ["tools.html#review-tools", "--review-tools MCP profiles", "--review-tools"],
  ["tools.html#explore-mode", "--explore one tool", "--explore"],
  ["codegraph.html#depvoyage-and-codegraph", "compare CodeGraph first answers", "codegraph"],
  ["agent-context.html#refresh-during-an-edit","--watch-interval local edits","--watch-interval"],
  ["enterprise.html#choose-pr-gate-checks", "CI", "ci"],
  ["tools.html#compact-mode", "--compact", "--compact"],
  ["docs.html#quick-start", "quickstart"],
  ["docs.html#connect-a-coding-agent", "Codex Claude Cursor"],
  ["agent-context.html#ask-and-verify", "who calls caller path symbols depvoyage explore", "who calls"],
  ["docs.html#run-a-first-review", "blast radius", "blast radius"],
  ["security.html#security-policy", "privacy retention","privacy"],
  ["database.html#mybatis-coverage", "MyBatis MyBatis-Plus mapper XML resultMap resultType @TableField @Select","mybatis"],
  ["database.html#orm-coverage", "JPA Hibernate SQLAlchemy Django Prisma TypeORM EF Core"],
  ["database.html#sql-coverage", "DDL SQL ALTER TABLE foreign key impact remove_column SET search_path schema"],
  ["products.html#teams-vs-enterprise", "pricing cost free"],
  ["operations.html#troubleshoot-a-busy-local-workspace", "troubleshooting"],
  ["docs.html#manage-repositories-and-delete-a-workspace", "uninstall"],
  ["injection.html#fastapi-dependencies", "FastAPI Depends Annotated dependency injection"],
  ["injection.html#nestjs-providers", "NestJS @Inject @Module useClass constructor"],
  ["injection.html#typed-httpclient-and-aspire", "Aspire C# AddHttpClient AddDotnetProject HttpRequestMessage Service Discovery"],
  ["injection.html#aspnet-core-routes", "ASP.NET Core C# Minimal API MapGet RouteTokenTransformerConvention MVC"],
  ["accuracy.html#aspnet-route-validation", "PublicApi runtime route table EndpointDataSource eShopOnWeb C#"],
  ["injection.html#net-service-registration", ".NET C# AddScoped AddTransient AddSingleton IServiceCollection"],
  ["injection.html#typed-events-and-table-mappings", "IEventBus AddSubscription PublishAsync EF Core ToTable"],
  ["accuracy.html#eshop-event-and-table-checks", "eShop event source checks database mapping"],
  ["accuracy.html#public-scip-replay", "SCIP precision recall F1 tsconfig paths overloads generic receivers hawkBit PetClinic Commons Lang NestJS Zod Gin client-go Repowise"],
  ["accuracy.html#fastapi-call-comparison", "full-stack-fastapi-template Repowise Python call sites"],
  ["accuracy.html#spring-factory-inventory-replay", "Spring registered factories 15/15 assisted replay"],
  ["spring.html#spring-closed-world", "--spring-closed-world closed_world ConditionalOnBean ConditionalOnMissingBean AllNestedConditions"],
  ["accuracy.html#spring-closed-world-replay", "Spring source model runtime Config Server Data Flow"],
  ["accuracy.html#fluentvalidation-call-comparison", "FluentValidation C# generic callers namespace-relative imports overloads"],
  ["accuracy.html#cross-file-call-comparison", "RocketMQ TypeORM Hangfire Serilog Repowise static methods"],
  ["injection.html#c-sharp-static-calls", "C# cs_calls optional parameters global using method families"],
  ["injection.html#transaction-saves-and-sql", "queues_event outbox_save may_publish CommandText reads_table writes_table"],
  ["spring.html#spring-factory-inventory", "Spring factory inventory --spring-factories factory_inventory"],
  ["accuracy.html#spring-runtime-validation", "Spring Boot application context runtime validation"],
  ["accuracy.html#application-container-validation", "Docker NestJS FastAPI eShopOnWeb Data Flow Config Server runtime dependency checks"],
  ["spring.html#composed-property-conditions", "Spring @Import ConditionalOnProperty feature switches marker annotations"],
  ["spring.html#configuration-properties", "@EnableConfigurationProperties @ConfigurationProperties"],
  ["batches.html#batch-jobs-and-file-exchanges", "Spring Batch XML jobs tasklets chunk reader writer exporter", "spring batch"],
  ["batches.html#trace-a-spring-boot-launcher", "Spring Batch JobBuilder StepBuilder JobLauncher JobOperator @Scheduled cron Quartz startup"],
  ["batches.html#check-a-configured-job-name", "stock.job-name stock.jobName application.properties inferred label"],
  ["batches.html#coverage-and-limits", "XML parent bean sibling module template inheritance"],
  ["batches.html#supply-external-evidence", "observed_run declared_import declared_export SFTP S3 batch files"],
  ["spring.html#how-resolution-works", "Spring bean resolution @Autowired @Qualifier @Primary @Bean"],
  ["spring.html#select-runtime-conditions", "@Profile @ConditionalOnProperty --spring-profile --spring-properties"],
  ["accuracy.html#spring-injection-validation", "Mall JHipster Shopizer"],
]) {
  const entry = search.find(item => item[2] === anchor);
  if (!entry) throw new Error("Missing search destination " + anchor);
  entry[3] = (entry[3] ?? "") + " " + terms;
  if (preferred) entry[4] = preferred;
}
search.push(
  ["Review a partial cancellation", "Impact analysis · Commerce demo", "dashboard.html?view=impact"],
  [comparison.title, "Compare", comparison.url],
  ["Choose by task", "Compare · Graphify Repowise incident history change review", "compare.html#scenarios"],
  ["Compare call accuracy", "Compare · DepVoyage Repowise F1 precision recall folder-isolated repository-wide compiler scope", "compare.html#accuracy"],
  ["Compare evidence for partial cancellation", "Compare · TypeScript compiler Graphify Repowise warehouse policy", "compare.html#demo"],
  ["Plan Java dependencies", "Compiler · transitive Maven and Gradle dependencies, pinned POMs", "compiler.html#plan-java-dependencies"],
  ["Paired agent outcomes", "Evaluation · coding tests, review precision and incident controls", "shadow.html#compare-agent-outcomes"],
  ["Plan a coding question", "Multi-part lookup · planned retrieval, query decomposition, plan.unmatched, clause_ids", "context.html#plan-a-multi-part-lookup"],
  ["Evaluate planned lookup", "Planner replay · method recall, feasible hits, per-case ranking", "shadow.html#evaluate-planned-lookup"],
  ["Rank API write handlers", "Method context · route_hint, mention_line, validation and update requests", "context.html#find-write-handlers-from-a-question"],
  ["Method context for AI agents", "Code intelligence · code RAG, method retrieval, callers and dependencies", "context.html#retrieve-method-context"],
  ["Relationship confidence", "Agent context · evidence scores and path strength", "context.html#relationship-confidence"],
  ["Cross-repository history", "Agent context · shared issue keys and paired commits", "context.html#cross-repository-history"],
  ["Java receivers and module visibility", "Accuracy · JUnit, jsoup, Joda-Time, Resilience4j and Maven Resolver", "accuracy.html#java-receivers-and-module-visibility"],
  ["Java dispatch validation", "Accuracy · OPAL JCG and pending library review", "accuracy.html#java-dispatch-validation"],
  ["Java library calls", "Compiler · SHA-256 pinned JARs and source sets", "compiler.html#java-library-calls"],
  ["Published bytecode validation", "Accuracy · Commons CSV, MyBatis Spring and Quartz", "accuracy.html#published-bytecode-validation"],
  ["How Repowise builds relationships", "Providers · contract matching and Maven dependencies", "providers.html#how-repowise-builds-relationships"],
  ["Resolution replay", "Accuracy · Java initializers, Python imports and Express mounts", "accuracy.html#resolution-replay"],
  ["Frozen source validation", "Accuracy · OpenMRS, NetBox, NodeBB and Directus", "accuracy.html#frozen-source-validation"],
  ["Java compiler recovery", "Accuracy · Kill Bill receiver casts and missing declarations", "accuracy.html#java-compiler-recovery"],
  ["Historical schema changes", "Accuracy · Protobuf field numbers, RPC signatures and Avro", "accuracy.html#historical-schema-changes"],
  ["Enterprise dashboard study", "Accuracy · Nine public repositories and held-out projects", "accuracy.html#enterprise-dashboard-study"],
  ["Provider benchmarks", "Compare", "compare.html#benchmarks"],
  ["Investigate a warehouse timeout", "Incidents · Commerce demo", "dashboard.html?view=traces"],
  ["Change Planner", "Ticket analysis and topic rename · Commerce demo", "dashboard.html?view=planner"],
  ["Try Team review", "Change review · Commerce demo", "dashboard.html?view=review"],
  ["Review a payload key change", "Nested fields, literal types and subscriber reads · Commerce demo", "dashboard.html?view=review"],
  ["Review an event removal", "Former consumers, reviewers and parse errors · Commerce demo", "dashboard.html?view=review", "order.cancelled"],
  ["Set up two repositories", "First review · Commerce sample", "docs.html#review-two-repositories"],
  ["Check incomplete PR evidence", "CI gate · Visible repositories and unresolved events", "enterprise.html#choose-pr-gate-checks"],
  ["Compare service connections", "Callers, providers and teams · Commerce demo", "dashboard.html?view=connections"],
  ["Compare team connections", "APIs, events and Kafka topics · Enterprise dashboard", "enterprise-dashboard.html?view=connections"],
  ["Trace repository dependencies", "Dependency map · Teams dashboard", "dashboard.html?view=map"],
  ["Explore team ownership", "Teams, repositories and indexing · Enterprise dashboard", "enterprise-dashboard.html?view=directory"],
  ["Trace cross-team dependencies", "Dependency map · Enterprise dashboard", "enterprise-dashboard.html?view=map"],
  ["See a team workspace", "Indexed repositories · Teams dashboard", "dashboard.html?view=directory"],
);
output.set(comparison.url, layout(common, comparison,
  compare(common, JSON.parse(read("benchmarks/comparison.json")), plans,
    JSON.parse(read("benchmarks/scip_followup_results.json")),
    JSON.parse(read("benchmarks/scip_public_results.json")),
    JSON.parse(read("benchmarks/scip_recall_results.json")))));
output.set(
  "index.html",
  layout(
    common,
    null,
    home(common, pages.get("CHANGELOG.md").headings.find(({label}) => /^v\d/.test(label))),
  ),
);
output.set(sourcegraph.url, layout(common, sourcegraph, sourcegraph.content));
const suggested = [
  ["How indexing works", "48-second video", tour.url],
  ["Install DepVoyage", "Quick start", "docs.html#install-it-yourself"],
  ["Connect a coding agent", "Quick start", "docs.html#connect-a-coding-agent"],
  ["Review an event removal", "Commerce demo", "dashboard.html?view=review"],
  ["Focused MCP review tools", "Reference", "tools.html#review-tools"],
  ["Set up two repositories", "First review · Commerce sample", "docs.html#review-two-repositories"],
];
writeFileSync("dist/search.js", "window.siteSearch=" + JSON.stringify({ entries: search, suggested }) + ";");
const publicUrls = [...output.keys()]
  .filter(url => !url.startsWith("commerce") && url !== sourcegraph.url)
  .map(url => `  <url><loc>${siteUrl}${url === "index.html" ? "" : url}</loc></url>`);
writeFileSync("dist/sitemap.xml", `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${publicUrls.join("\n")}
</urlset>
`);
writeFileSync("dist/robots.txt", `User-agent: *\nSitemap: ${siteUrl}sitemap.xml\n`);
for (const [url, html] of output) {
  for (const [, ref] of html.matchAll(/(?:href|src)="([^"]+)"/g)) {
    if (/^(https?:|mailto:)/.test(ref)) continue;
    const [targetUrl, anchor] = ref.split("#");
    const [file] = targetUrl.split("?");
    const target = output.get(file || url);
    if (
      (!target && !readdirSync("dist").includes(file)) ||
      (anchor && !target?.includes('id="' + decodeURIComponent(anchor) + '"'))
    )
      throw new Error(url + " contains a broken link to " + ref);
  }
  writeFileSync("dist/" + url, html);
}
console.log(
  "Checked " + output.size + " pages, " + search.length + " search entries and " + tools.length + " tools.",
);
