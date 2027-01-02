import { playground, playgroundExamples } from "./playground.mjs";
import { tourPage } from "./tour.mjs";
import { compare } from "./compare.mjs";
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { posix as path } from "node:path";
import { Marked } from "marked";
import GithubSlugger from "github-slugger";
import { sourcegraph } from "./sourcegraph.mjs";
import { home, indexLayers, layout, productChoices } from "./templates.mjs";

process.chdir(import.meta.dirname);
const repo = "https://github.com/linson007/contextvoyage";
const siteUrl = "https://linson007.github.io/contextvoyage/";
const read = (file) => readFileSync("../" + file, "utf8");
const git = (...args) => execFileSync("git", args, { cwd: "..", encoding: "utf8" }).trim();
const rev = git("rev-parse", "--short", "HEAD");
const sourceRef = git("rev-parse", "HEAD");
const files = new Set(git("ls-files").split("\n"));
const [tools, compact, reviewTools, exploreTools] = JSON.parse(
  execFileSync(
    "python3",
    ["-c", "import json; from contextvoyage.graph import TOOLS, COMPACT, REVIEW_TOOLS, EXPLORE_TOOLS; print(json.dumps([TOOLS, sorted(COMPACT), sorted(REVIEW_TOOLS), sorted(EXPLORE_TOOLS)]))"],
    { cwd: ".." },
  ),
);
const workflows = [
  ["find-code", "Find code"],
  ["map-dependencies-across-repositories", "Trace dependencies"],
  ["plan-a-change-from-a-ticket", "Plan a change"],
];
const groups = {
  "Get started": {
    "GUIDE.md": "Overview & setup",
    "architecture/README.md": "Cross-language example",
    "editors/vscode/README.md": "VS Code extension",
  },
  "Everyday workflows": {
    SMALL_TEAM: "Review changes with Teams",
    INVESTIGATION: "Investigate incidents",
    DATABASE: "Check database impact",
    BATCHES: "Trace batch jobs & files",
  },
  "Coding agents": {
    "setup.md": "Connect an agent",
    AGENT_CONTEXT: "Explore for coding",
    CONTEXT: "Retrieve code context",
    tools: "MCP tool reference",
    SHADOW: "Agent evaluation",
  },
  "Architecture & reference": {
    SYSTEM: "Architecture",
    DEVELOPER: "Developer reference",
    COMPILER: "Compiler analysis",
    INJECTION: "Framework dependencies",
    SPRING: "Spring injection",
    SLICES: "Dependency slices",
    DISCOVERY: "Semantic search",
    PROVIDERS: "Graphify & Repowise",
  },
  "Deploy & operate": {
    PRODUCTS: "Teams vs Enterprise",
    DEPLOYMENTS: "Local, Docker & cloud",
    ORGANIZATION: "Organization setup",
    ENTERPRISE: "ContextVoyage Enterprise",
    "GATEWAY.md": "Shared gateway",
    IDENTITY: "Identity & access",
    OPERATIONS: "Troubleshooting & operations",
    READINESS: "Production readiness",
    "SECURITY.md": "Security",
  },
  "Evidence & limits": {
    CODEGRAPH: "CodeGraph comparison",
    ACCURACY: "Accuracy & limits",
    PUBLIC_BENCHMARK: "Public benchmarks",
    EVALUATION: "Cross-repository study",
    TEAM: "Team load tests",
  },
  Project: {
    ROADMAP: "Roadmap",
    "CHANGELOG.md": "Project updates",
    "CONTRIBUTING.md": "Contributing",
    REGRESSIONS: "Engineering appendix",
  },
  Archive: {
    USER_WORKFLOWS: "Small-team usability",
    ENTERPRISE_REVIEW: "Enterprise review",
  },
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
  description: "Compare Teams and Enterprise for local code review and shared release readiness. Run Enterprise on one computer, with Docker Compose or on Kubernetes.",
});
pages.get("architecture/ORGANIZATION.md").description = "Onboard teams, assign repositories, index Git projects and trace dependencies in a private or shared ContextVoyage installation.";
pages.get("architecture/INJECTION.md").description = "Trace FastAPI, NestJS and .NET providers, follow ASP.NET Core routes and compare Spring predictions with running Boot applications.";
pages.get("architecture/SPRING.md").description = "Follow an injected Java call to a Spring bean or factory, compare profiles and verify qualifier and primary selection with source citations.";
pages.get("architecture/BATCHES.md").description = "Trace Spring Batch XML and Java jobs through schedules, steps, readers and writers to the services that import their files.";
pages.get("GUIDE.md").description = "Install or upgrade ContextVoyage, connect a coding agent, and review changes with the local dashboard, CLI and MCP tools.";
const descriptions = {
  database: "Check SQL declarations, foreign keys, MyBatis queries and ORM properties before changing a database column.",
  walkthrough: "Follow a partial cancellation from the Orders API to its subscribers, warehouse policy and unanswered carrier questions.",
  "small-team": "Review a local Git change across repositories, check former subscribers and draft a reviewer list from cited source lines.",
  vscode: "Run ContextVoyage on a saved file or staged changes from a local VS Code extension development host.",
  setup: "Configure a coding agent in a trusted repository, select folders and verify local MCP access with a known caller.",
  context: "Choose a revision, find a method from a question and verify callers and dependencies with a coding agent.",
  "agent-context": "Ask a coding question, follow cited callers and verify a managed workspace or a scoped snapshot.",
  codegraph: "Compare ContextVoyage and CodeGraph on source retrieval, contract changes and shared access for coding agents.",
  tools: "Compare Explore, Review, Compact and Full MCP tools, check input limits and copy example arguments.",
  changelog: "Find versioned changes to ContextVoyage and check whether your installation needs a refresh, restart or migration.",
  developer: "Look up SQLite index tables, find implementation files by workflow and trace refresh jobs and gateway queries through ContextVoyage.",
  system: "Explore how ContextVoyage agents use lexical search, the symbol graph, service contracts and optional semantic search through MCP.",
  compiler: "Choose compiler scope and trace TypeScript, Java, Kotlin and Go calls across files with optional compiler helpers.",
  slices: "Follow the values and decisions that lead to a warehouse request with forward and backward code slices.",
  discovery: "Find candidate entry points from a customer phrase using a local semantic model and verify the source.",
  providers: "Import Graphify and Repowise exports and compare the evidence they add to a cross-service change review.",
  investigation: "Investigate a warehouse timeout and distinguish observed trace failures from paths inferred from code.",
  gateway: "Choose Unix or HTTP access, configure repository grants and verify shared MCP requests against a private index.",
  enterprise: "Pilot shared publication, check pull requests and collect owner decisions for a multi-team release.",
  deployments: "Run Enterprise locally, with PostgreSQL and Docker Compose on one host or with Helm in Kubernetes. Move directory records and verify a rebuilt graph.",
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
  contributing: "Run tests, build the documentation, verify Commerce demos and prepare a ContextVoyage release.",
  regressions: "Look up regression fixtures for compiler calls, workspace review, framework injection and gateway workloads.",
};
for (const page of pages.values()) page.description ??= descriptions[page.base];
for (const file of files) {
  if (/^architecture\/[^/]+\.md$/.test(file) && !pages.has(file))
    register("Architecture & reference", file, read(file).split("\n")[0].replace(/^# /, ""));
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

// Keep the original section IDs, including those in collapsed groups.
function chapter(section, {workflow = false} = {}) {
  const tag = section.startsWith("<h3 ") ? "h3" : "h2";
  return '<details class="chapter"' + (workflow ? ' name="workflow"' : '') + '><summary>' + section.replace(`</${tag}>`, `</${tag}></summary>`) + "</details>";
}

function guideSections(page, sections) {
  const [intro, ...quick] = sections[1].split(/(?=<h3 id=")/);
  const start = sections[0] + intro + quick.map(section => chapter(section)).join("");
  const remaining = new Map(sections.slice(2).map(s => [s.match(/^<h2 id="([^"]+)"/)[1], s]));
  const groups = [
    ["workspaces", "Workspaces and indexing", ["choose-a-deployment", "select-a-workspace", "manage-repositories-and-delete-a-workspace", "choose-an-active-worktree", "refresh-individual-repositories", "index-local-repositories", "what-the-graph-represents"]],
    ["review-and-planning", "Reviews and planning", ["review-files-before-changing-them", "review-a-repository-or-a-small-workspace", "explore-services-and-packages", "plan-a-business-change", "investigate-a-change-or-a-failed-request"]],
    ["dashboard-and-examples", "Dashboard and examples", ["open-the-local-dashboard", "try-the-commerce-demo", "follow-a-change-across-four-languages"]],
    ["further-reading", "Comparisons and project information", ["contextvoyage-vs-repowise-vs-graphify", "validation", "contributing", "license"]],
  ];
  function take(id, options) {
    if (!remaining.has(id)) throw Error("Unknown or repeated guide section " + id);
    const html = remaining.get(id);
    remaining.delete(id);
    return chapter(html, options);
  }
  const agents = take("connect-a-coding-agent") + take("retrieve-context-for-a-particular-change");
  page.headings = page.headings.filter(h => ["quick-start", "install-it-yourself", "review-two-repositories",
    "run-a-first-review", "connect-a-coding-agent"].includes(h.id));
  const tasks = workflows.map(([id, label]) => {
    page.headings.push({id, label});
    return take(id, {workflow:true});
  }).join("");
  const reference = groups.map(([id, label, ids]) => {
    page.headings.push({id, label});
    return `<details class="chapter guide-group"><summary><h2 id="${id}">${label}</h2></summary>${ids.map(id => take(id)).join("")}</details>`;
  }).join("");
  if (remaining.size) throw Error("Ungrouped guide sections " + [...remaining.keys()]);
  return start + agents + '<section class="guide-workflows"><h2>Everyday workflows</h2>' + tasks +
    '</section><h2>More guides</h2>' + reference;
}

const profiles = {
  Explore: {count: exploreTools.length, task: "Find callers, paths and owners", flag: "use --explore", verify: "contextvoyage_explore"},
  Review: {count: reviewTools.length, task: "Review changes and check citations", flag: "use --review-tools", verify: "review_change and get_evidence"},
  Compact: {count: compact.length, task: "Find methods and read source", flag: "use --compact", verify: "locate_code and file_at"},
  Full: {count: tools.length, task: "Explore dependencies, databases and batches", flag: "omit all profile flags", verify: "find_symbol and references"},
};
function setupPromptHTML(name) {
  const text = `Read ${siteUrl}setup.md and set up ContextVoyage in this repository with the ${name} profile. For a new entry, ${profiles[name].flag}. Preserve existing entries and report any mismatch.`;
  // Give narrow displays a natural URL break without altering copied text.
  return esc(text).replace("/contextvoyage/", "/<wbr>contextvoyage/").replace(/--[\w-]+/g, '<span class="profile-flag">$&</span>');
}
function profileChoices() {
  return `<div class="agent-choices"><h2 id="choose-a-profile">Choose a profile</h2>
    <p>Open a task and copy its prompt into your coding agent in a trusted repository. The agent can read the entire selected index. <a href="security.html#what-stays-on-disk">Check what gets saved</a>.</p>
    <details class="chapter" name="agent-profile">
      <summary>Use the terminal from your agent<span>CLI + Skills</span></summary>
      <pre><code>Read ${siteUrl}setup.md and set up ContextVoyage in this repository with the CLI skill only. Use --skill and preserve existing MCP settings.</code></pre>
      <p>Reload your agent and ask it to verify a known caller. <a href="agent-context.html#install-the-cli-skill">Check the installed skill</a> or use <code>--both</code> to include MCP.</p>
    </details>
    ${Object.entries(profiles).map(([name, {count, task, verify}]) => `<details class="chapter" name="agent-profile">
      <summary>${task}<span>${name} · ${count} ${count === 1 ? "tool" : "tools"}</span></summary>
      <pre><code>${setupPromptHTML(name)}</code></pre>
      <p>Reload the client. ${name === "Explore"
        ? `Ask <code>${verify}</code> about a known caller and <a href="agent-context.html#ask-and-verify">check the cited line</a>.`
        : `Call <code>index_status</code> and check the client’s tool list for ${verify}.${name === "Compact" ? " Reading lines requires retained source." : ""}`}</p>
    </details>`).join("")}
    <p>Profiles change the tools available to the agent. Repository selection and gateway grants control access. <a href="tools.html">Compare the profiles</a> or <a href="setup.md">read the raw setup prompt</a>.</p></div>`;
}


function organizeSections(page, html) {
  const sections = html.split(/(?=<h2 id=")/);
  if (page.base === "products") {
    const [intro, hosts, features, ...guides] = sections;
    return productChoices(intro, hosts) +
      `<section class="comparison-table" aria-labelledby="compare-features">${features}</section>
       <div class="product-guides">${guides.map(section => chapter(section)).join("")}</div>`;
  }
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
  if (page.base === "docs") return guideSections(page, sections);
  if (page.base === "setup") {
    page.headings.unshift({id:"choose-a-profile", label:"Choose a profile"});
    search.push(["Choose a profile", page.label, "setup.html#choose-a-profile", "MCP setup prompt"]);
    const [title, instructions] = sections[0].split("</h1>");
    return title + "</h1>" + profileChoices() + '<h2>Instructions for the agent</h2>' +
      chapter('<h3 id="initial-setup">Installation and verification</h3>' + instructions) +
      sections.slice(1).map(section => chapter(section)).join("");
  }
  if (!["accuracy", "context", "shadow", "enterprise", "organization", "compiler"].includes(page.base)) return html;
  return sections[0] + sections.slice(1).map(section => chapter(section)).join("");
}

function render(page) {
  const slugger = new GithubSlugger();
  let section;
  const md = new Marked({
    walkTokens(token) {
      if (page.base === "products" && token.type === "table") {
        for (const [capability] of token.rows) capability.header = true;
      }
      if (!["link", "image"].includes(token.type)) return;
      if (token.href.startsWith("https://linson007.github.io/contextvoyage/")) {
        const local = token.href.slice("https://linson007.github.io/contextvoyage/".length);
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
        // Keep each option together when the setup examples wrap on phones.
        const example = page.base === "products"
          ? esc(text).replace(/--[a-z][\w-]*/g, '<span class="flag">$&</span>')
          : esc(text);
        return "<pre><code>" + example + "</code></pre>";
      },
      html({ text }) {
        if (page.base === "system") {
          switch (text.trim()) {
            case "<!-- index layers -->": return indexLayers;
            case "<!-- layer notes -->": return '<div class="layer-notes"><div>';
            case "<!-- next layer -->": return "</div><div>";
            case "<!-- end layers -->": return "</div></div>";
          }
        }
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
      contextvoyage_explore: {query:"Who consumes order.cancelled?"},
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
      <p>For coding, try <a href="#explore-mode">Explore</a>. For a first local API or event review, start with the <a href="#review-tools">focused review profile</a>. Choose the <a href="#compact-mode">compact profile</a> to find methods and read files. Omit all profile flags for Full. Profiles change the available tools, leaving workspace access unchanged.</p>` +
      `<p>For tools with <code>offset</code> or <code>after</code>, pass the first response’s
      <code>snapshot_info.generation</code> as <code>expected_generation</code> on later pages.
      Restart from the first page if the snapshot changes.</p>` +
      `<h2 id="explore-mode">Explore mode</h2>
      <p>Preview the single-tool profile with <code>contextvoyage connect --workspace shop --explore --print</code>.
      Ask <a href="#contextvoyage_explore"><code>contextvoyage_explore</code></a> for a caller, a path or a contract reader.
      Check cited source, visible owners, tests and gaps. Read the <a href="agent-context.html">coding guide</a>
      for freshness checks and <a href="gateway.html#limit-tools-and-check-service-health">gateway permissions</a>.</p>
      <h2 id="review-tools">Review tools</h2>
      <p>Preview the ${reviewTools.length}-tool local profile with <code>contextvoyage connect --workspace shop --review-tools --print</code>.
      Start with <code>index_status</code> and supply paths or a mapped requirement to <code>review_change</code>.
      Only this profile lets <code>get_evidence</code> read a retained search hit when no fact excerpt exists.
      Supply the returned path, line and digest.
      This profile retains the same workspace permissions.</p>
      <p>${reviewTools.map(name=>`<a href="#${name}"><code>${name}</code></a>`).join(" · ")}</p>
      <h2 id="compact-mode">Compact mode</h2>
      <p>Run
      <code>contextvoyage serve --workspace shop --compact</code> with your workspace name.
      Use <code>contextvoyage connect --workspace shop --compact --print</code> to preview the configuration.
      The local stdio server exposes only these ${compact.length} tools. It retains access to the selected index.
      Use <a href="gateway.html">gateway grants</a> to restrict access.</p>
      <p>${compactLinks.join(" · ")}</p>
      <p><a href="context.html#review-changed-files-with-an-agent">Review changed files with an agent</a>
      or check the <a href="context.html#proposal-limits">limits of proposal simulations</a>.</p>` +
      `<p>Switching from Review to Compact drops ${reviewTools.filter(name => !compact.includes(name)).map(name => `<code>${name}</code>`).join(", ")}. <a href="setup.html#choose-a-profile">Choose a setup prompt</a>.</p>
      <label class="profile-picker">Show tools for <select id="tool-profile">
        <option>Full</option><option>Explore</option><option>Review</option><option>Compact</option>
      </select> <output id="tool-count">${tools.length} tools</output></label>` + rows.join("")
    );
  }
  const html = organizeSections(page, md.parse(read(page.file)));
  if (!page.title) throw new Error("Missing title for " + page.file);
  return html.replaceAll("<table>", '<div class="table"><table>').replaceAll("</table>", "</table></div>");
}
for (const page of catalog) page.html = render(page);
const common = { workflows, catalog, repo, rev, sourceRef, esc, groups: Object.keys(groups), siteUrl };
const output = new Map();
const tour = {
  url: "how-it-works.html", title: "How ContextVoyage works",
  description: "Trace an order cancellation, review a change and investigate a timeout in 48 seconds. See how a coding agent finds the caller with contextvoyage_explore.",
};
const sample = JSON.parse(execFileSync("python3", ["-m", "scripts.site_tour"], { cwd: ".." }));
output.set(tour.url, layout(common, tour, tourPage(common, read, sample)));
search.push(["How ContextVoyage works", "Video · Code search, dependencies, reviews, incidents and MCP", tour.url,
  "how it works how indexing works indexer internals SQLite tools/call review_change walkthrough tutorial product tour"]);
for (const page of catalog) {
  const deploymentsPage = page.base === "products"
    ? `<main id="main" class="deployments wrap"><article id="contextvoyage-team-or-enterprise">${page.html}</article></main>`
    : undefined;
  output.set(page.url, layout(common, page, deploymentsPage));
}
// Reuse the shipped dashboard UI with read-only data from the built-in sample.
const demo = execFileSync("python3", ["-m", "scripts.dashboard_demo"], { cwd: "..", encoding: "utf8", maxBuffer: 4 * 1024 * 1024 });
writeFileSync("dist/commerce.js", "window.commerceData=" + demo + ";");
for (const name of ["web.css", "web.tasks.js", "web.review.js", "web.planner.js", "web.organization.js", "web.connections.js", "web.js"]) copy("../contextvoyage/" + name, name);
for (const name of ["preview.css", "preview.js"]) copy(name, name);
const workspace = read("contextvoyage/web.html")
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
copy("../contextvoyage/web.portal.js", "web.portal.js");
copy("portal-preview.js", "portal-preview.js");
const portal = read("contextvoyage/web.portal.html")
  .replace("<head>", `<head><meta name="robots" content="noindex"><meta http-equiv="Content-Security-Policy" content="connect-src 'none'; form-action 'none'">`)
  .replace('href="/review/style.css"', `href="web.css?v=${rev}"`)
  .replace('<script defer src="/review/app.js"></script>', `<script defer src="commerce.js?v=${rev}"></script>
    <script defer src="portal-preview.js?v=${rev}"></script>
    <script defer src="web.portal.js?v=${rev}"></script>`)
  .replace(/<header>.*<\/header>/, "")
  .replace(/<form id="login"[\s\S]*?<\/form>/, "");
if (portal.includes("password") || portal.includes("/review/")) throw Error("Unexpected live portal markup");
output.set("commerce-portal.html", portal);
const dashboards = [
  ["dashboard.html", "Teams", "Teams dashboard", "commerce.html", "docs.html#review-two-repositories"],
  ["enterprise-dashboard.html", "Enterprise", "Enterprise dashboard", "commerce-enterprise.html", "organization.html"],
  ["review-portal.html", "Review portal", "Enterprise review portal", "commerce-portal.html", "enterprise.html#start-the-shared-portal"],
];
const agentDemo = {
  url: "playground.html", title: "Agent playground",
  description: "Replay a coding agent’s CLI commands and MCP requests. Check the indexed code behind routes, subscribers, reviews, failures, database queries and batch exports.",
};
const demoBar = (url, guide, title) => {
  const tabs = [[agentDemo.url, agentDemo.title], ...dashboards].map(([path, name]) =>
    `<a href="${path}"${path === url ? ' aria-current="page"' : ""}>${name}</a>`).join("");
  return `<div class="demo-bar">
    ${title ? `<h1>Interactive dashboard demo<span class="visually-hidden"> · ${title}</span></h1>` : ""}
    <nav aria-label="Switch demo">${tabs}</nav>
    <p>Read-only sample</p>
    <a href="${guide}">Setup guide →</a>
  </div>`;
};
copy("playground.js", "playground.js");
copy("playground.css", "playground.css");
const examples = playgroundExamples(common, read, sample, JSON.parse(demo).scenarios);
output.set(agentDemo.url, layout(common, agentDemo, playground(common, examples,
  demoBar(agentDemo.url, "setup.html#choose-a-profile"))));
search.push([agentDemo.title, "Live demo · Commerce", agentDemo.url, "terminal CLI MCP replay", ["live demo", "agent demo"]]);
for (const {id, question, label, request} of examples) {
  const keywords = `terminal CLI MCP ${request.params.name}` + (id === "caller" ? " suggested test" : "");
  search.push([question, "Agent playground · " + label, agentDemo.url + "#" + id, keywords, [question.toLowerCase()]]);
}
for (const [url, , title, frame, guide] of dashboards) {
  search.push([title, "Interactive dashboard demo · Commerce", url]);
  if (url !== "review-portal.html") {
    search.push(["Batch & exports", "Spring Batch jobs, XML steps, schedules and file exchanges · " + title, url + "?view=batches"]);
    search.push(["Database", "SQL tables, MyBatis mappings and column impact · " + title, url + "?view=database"]);
    search.push(["API & events", "Exposed APIs, outbound calls and message topics · " + title, url + "?view=api"]);
  }
  output.set(url, layout(common, {url, title, description: `Explore the ${title} with synthetic data from the read-only Commerce sample.`}, `
    <main id="main" class="demo-page">
      ${demoBar(url, guide, title)}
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
  title: "ContextVoyage vs Graphify vs Repowise",
  description: "Choose ContextVoyage, Graphify or Repowise by task. Compare compiler call accuracy across seven projects and explore a five-repository change review.",
};
// Enrich the generated headings so searches for annotations and flags
// reach the guide without duplicating a result for the same section.
for (const [anchor, terms, preferred] of [
  ["developer.html#sqlite-tables", "SQLite table inventory index schema bindings edges files"],
  ["developer.html#code-map", "source code map implementation files"],
  ["system.html#five-capabilities-served-to-agents-through-cli-and-mcp", "context engine context graph local-first code intelligence"],
  ["tools.html#review-tools", "--review-tools", "--review-tools"],
  ["agent-context.html#install-the-cli-skill", "CLI + Skills --skill --both", "cli skill"],
  ["setup.html#choose-a-profile", "MCP profiles Explore Review Compact Full", "mcp profiles"],
  ["tools.html#explore-mode", "--explore one tool", "--explore"],
  ["agent-context.html#explore-for-coding-agents", "one coding tool", "explore"],
  ["agent-context.html#try-the-commerce-example", "contextvoyage explore CLI coding example", "contextvoyage explore"],
  ["codegraph.html#contextvoyage-and-codegraph", "compare CodeGraph first answers", "codegraph"],
  ["agent-context.html#refresh-during-an-edit","--watch-interval local edits","--watch-interval"],
  ["enterprise.html#choose-pr-gate-checks", "CI", "ci"],
  ["tools.html#compact-mode", "--compact", "--compact"],
  ["docs.html#quick-start", "quickstart"],
  ["docs.html#connect-a-coding-agent", "Codex Claude Cursor"],
  ["agent-context.html#ask-and-verify", "who calls caller path symbols contextvoyage explore", "who calls"],
  ["docs.html#run-a-first-review", "blast radius", "blast radius"],
  ["security.html#security-policy", "privacy retention","privacy"],
  ["database.html#mybatis-coverage", "MyBatis MyBatis-Plus mapper XML resultMap resultType @TableField @Select","mybatis"],
  ["database.html#orm-coverage", "JPA Hibernate SQLAlchemy Django Prisma TypeORM EF Core"],
  ["database.html#sql-coverage", "DDL SQL ALTER TABLE foreign key impact remove_column SET search_path schema"],
  ["products.html#teams-vs-enterprise", "pricing cost free"],
  ["products.html#where-to-run-enterprise", "enterprise hosting local cloud native hybrid deployment options", "enterprise hosting"],
  ["deployments.html#docker-compose-on-a-laptop", "docker compose postgresql laptop local --deployment", "docker compose"],
  ["deployments.html#kubernetes-with-helm", "helm kubernetes cloud postgres on premises", "kubernetes"],
  ["deployments.html#move-an-enterprise-installation", "migrate organization transfer enterprise restore", "migrate organization"],
  ["operations.html#troubleshoot-a-busy-local-workspace", "troubleshooting", "troubleshooting"],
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
  if (preferred) entry[4] = [preferred];
}
search.push(
  ["Review a partial cancellation", "Impact analysis · Commerce demo", "dashboard.html?view=impact"],
  [comparison.title, "Compare", comparison.url],
  ["Choose by task", "Compare · Graphify Repowise incident history change review", "compare.html#scenarios"],
  ["Compare call accuracy", "Compare · ContextVoyage Repowise F1 precision recall folder-isolated repository-wide compiler scope", "compare.html#accuracy"],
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
// Route common task phrases to a canonical result without hiding other matches.
for (const [url, phrases] of [
  ["dashboard.html?view=impact", ["partial cancellation"]],
  ["dashboard.html?view=review", ["order.cancelled"]],
  ["docs.html#quick-start", ["get started"]],
  ["docs.html#connect-a-coding-agent", ["connect an agent"]],
  ...workflows.map(([id, label]) => ["docs.html#" + id, [label.toLowerCase()]]),
  ["context.html#retrieve-method-context", ["find a method"]],
  ["docs.html#run-a-first-review", ["review changes"]],
  ["dashboard.html?view=traces", ["investigate incidents"]],
  ["system.html#lexical-search", ["bm25"]],
  ["system.html#symbol-graph", ["ast"]],
  ["system.html#semantic-search", ["hybrid search", "hybrid rag"]],
  ["context.html#java-and-contract-evidence", ["scip"]],
  ["tools.html", ["which tools"]],
  ["security.html#what-stays-on-disk", ["source retention"]],
  ["compare.html#scenarios", ["compare tools"]],
  ["docs.html#keep-the-index-current", ["stale index"]],
  ["enterprise.html#compare-a-private-proposal-with-published-callers", ["my branch with central index", "published evidence", "private changes"]],
  ["docs.html#review-two-repositories", ["missing consumer", "excluded subscriber"]],
  ["docs.html#select-a-workspace", ["wrong workspace"]],
  ["agent-context.html#language-coverage", ["kotlin callers", "compiler preflight"]],
  ["agent-context.html#check-exact-relationship-lines", ["relationship sites", "--sites", "exact relationship lines"]],
  ["agent-context.html#let-an-editor-offer-numbered-choices", ["numbered choices", "sitechoices"]],
  ["agent-context.html#let-the-model-choose-a-relationship", ["relationship form"]],
  ["compiler.html#kotlin-jvm-calls", ["kotlin jvm", "kotlinc", "kotlin compiler", "kotlin calls"]],
  ["operations.html#compact-a-read-only-replica", ["compact replica", "compact words", "reduce replica size"]],
  ["enterprise.html#compare-live-topics-with-private-changes", ["live topics", "private topic changes", "published subscribers"]],
  ["agent-context.html#inspect-an-unverified-caller", ["call_path_unverified", "missing caller", "unverified caller"]],
  ["codegraph.html#direct-names-in-eight-languages", ["compare literal search", "git grep"]],
]) {
  const entry = search.find(item => item[2] === url);
  if (!entry) throw Error("Missing task destination " + url);
  entry[3] = [entry[3], ...phrases].join(" ");
  entry[4] = [...(entry[4] ?? []), ...phrases];
}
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
    home({ ...common, explorePrompt: setupPromptHTML("Explore"), question: sample.explore.params.arguments.query },
      pages.get("CHANGELOG.md").headings.find(({label}) => /^v\d/.test(label))),
  ),
);
output.set(sourcegraph.url, layout(common, sourcegraph, sourcegraph.content));
const suggested = [
  [agentDemo.title, "Live demo · CLI and MCP", agentDemo.url],
  ["Get started", "Quick start · Setup and samples", "docs.html#quick-start"],
  ["Install ContextVoyage", "Quick start", "docs.html#install-it-yourself"],
  ["Connect a coding agent", "Quick start", "docs.html#connect-a-coding-agent"],
  ["Explore for coding agents", "Caller and path examples", "agent-context.html"],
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
