"use strict";
const $ = (s) => document.querySelector(s),
  view = $("#view"),
  project = $("#project"),
  dialog = $("dialog");
const preview = window.commercePreview;
if (!preview && location.hash) {
  const [token, initial] = location.hash.slice(1).split(":");
  sessionStorage.token = token;
  if (initial) localStorage.project = initial;
  history.replaceState(null, "", "/");
}
let key = preview ? "demo" : localStorage.project || "demo",
  page = "home",
  info,
  serial = 0;
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const pages = {
  home: ["Overview", "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"],
  directory: ["Team workspace", "M9 12a4 4 0 1 0 0-8a4 4 0 1 0 0 8M2 21v-2a6 6 0 0 1 6-5h2a6 6 0 0 1 6 5v2M16 4a4 4 0 0 1 0 8M17 14a6 6 0 0 1 5 6"],
  map: ["Dependency map", "M3 9h6v6H3zM15 3h6v6h-6zM15 15h6v6h-6zM9 12h3M12 6v12M12 6h3M12 18h3"],
  health: ["Repository health", "M3 12h5l3-8 4 16 3-8h4"],
  symbols: ["Symbols", "M8 5l-6 7 6 7m8-14 6 7-6 7M14 3l-4 18"],
  architecture: ["Architecture", "M3 4h6v6H3zM15 4h6v6h-6zM9 15h6v6H9zM6 10v2h12v-2M12 12v3"],
  files: ["Files", "M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h6"],
  services: ["Services", "M3 3h7v7H3zM14 14h7v7h-7zM6 10v7h8M14 6h6v4"],
  connections: ["Connections", "M4 6h5v5H4zM15 13h5v5h-5zM9 8h4a2 2 0 0 1 2 2v3"],
  packages: ["Packages", "M3 6l9-4 9 4v12l-9 4-9-4zM3 6l9 5 9-5M12 11v11"],
  links: [
    "Dependency graph",
    "M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4H6v4m6-4h6v4",
  ],
  review: ["Team review", "M5 3h14v18H5zM8 8h8M8 12h8M8 16h4"],
  compare: ["Compare branches", "M6 3v18m12-18v9q0 5-12 5M2 7l4-4 4 4m4 0 4-4 4 4"],
  planner: ["Change Planner", "M4 4h16v16H4zM8 9h8M8 13h4M8 17h6"],
  impact: ["Impact analysis", "M13 2 4 14h7l-1 8 10-13h-8z"],
  database: ["Database", "M4 6a8 3 0 1 0 16 0a8 3 0 1 0-16 0M4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0"],
  batches: ["Batch & exports", "M4 4h16v5H4zM4 15h9v5H4zM8 9v6m8 2h6l-3-3m3 3-3 3"],
  api: ["API & events", "m8 6-6 6 6 6m8-12 6 6-6 6M14 3l-4 18"],
  runtime: ["Runtime evidence","M3 12h5l3-8 4 16 3-8h4"],
  traces: ["Incidents", "M2 12h5l3-9 4 18 3-9h5"],
  search: ["Code search", "M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0m-2 6 6 6"],
  repos: ["Workspaces", "M2 5h8l2 3h10v12H2zM2 11h20"],
  freshness: ["Hub & freshness", "M3 12h4l3-8 4 16 3-8h4"],
  tools: ["Integrations", "M9 4v4m6-4v4M6 8h12v3a6 6 0 0 1-12 0zM12 17v5"],
};
const icon = (id) =>
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' +
  pages[id][1] +
  '"/></svg>';
$("nav").innerHTML = activities.map(([heading,ids])=>{
  const items=ids.filter(id=>!preview || preview.pages.includes(id))
    .map(id=>'<button data-page="'+id+'">'+icon(id)+pages[id][0]+'</button>').join("");
  return (items && heading ? "<small>"+heading.toUpperCase()+"</small>" : "")+items;
}).join("");
const sectionMenu = $("#sections");
sectionMenu.onchange = () => $('nav [data-page="' + sectionMenu.value + '"]').click();
function updateSections(id) {
  const buttons = [...document.querySelectorAll("nav button")];
  sectionMenu.replaceChildren();
  for (const [title, ids] of activities) {
    const group = document.createElement("optgroup");
    group.label = title || "Workspace";
    for (const b of buttons.filter(b=>ids.includes(b.dataset.page)))
      group.append(new Option(b.textContent, b.dataset.page));
    if (group.children.length) sectionMenu.append(group);
  }
  sectionMenu.value = id;
}
const raw = (data) => "<pre>" + esc(JSON.stringify(data, null, 2)) + "</pre>";
const badge = (v, t = "") =>
  '<span class="badge ' + t + '">' + esc(v) + "</span>";
const panel = (title, body, action = "") =>
  '<section class="panel"><div class="row"><h2>' +
  esc(title) +
  "</h2>" +
  action +
  "</div>" +
  body +
  "</section>";
const jump = (id, label) =>
  '<button class="link" data-page="' + id + '">' + esc(label) + " →</button>";
const note = (s, w = "") =>
  '<div class="notice ' + w + '">' + esc(s) + "</div>";
const more = (r) =>
  "<details><summary>Full analysis · JSON</summary>" + raw(r) + "</details>";
const empty = () =>
  note(
    "No matches in this index. Try a shorter query or check the file coverage. " +
      info.coverage,
    "warn",
  );
const limited = (r) =>
  r.truncated
    ? note(
        "Partial results. Narrow the query and check the analysis limits.",
        "warn",
      )
    : "";
const prompt = (name, placeholder, value = "", required = true) =>
  '<input aria-label="' +
  esc(placeholder) +
  '" name="' +
  name +
  '" placeholder="' +
  esc(placeholder) +
  '" value="' +
  esc(value) +
  '" ' +
  (required ? "required" : "") +
  ">";
const form = (id, fields, title) =>
  '<form class="row" id="' +
  id +
  '">' +
  fields +
  '<button class="primary">' +
  title +
  "</button></form>";
function label(k) {
  if (k==="demo") return "Commerce demo";
  if (k==="shared") return info.organization_name || "Shared graph";
  const name=info.repos[k]?.split("/").pop();
  return Object.values(info.repos).filter(p=>p.split("/").pop()===name).length>1 ? info.repos[k] : name;
}
async function api(action, args = {}, value = "", repo = key) {
  if (preview) return preview.run(action, args, value);
  if (info && repo===key && ("offset" in args || "after" in args || action==="file_review" || action==="ticket")) {
    const generation=info.status.native.generation;
    if (!generation && (args.offset || args.after)) throw Error("Refresh the workspace before paging.");
    if (generation) args={...args,_generation:generation};
  }
  const res = await fetch("/api", {
    method: "POST",
    redirect: "error",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + sessionStorage.token,
    },
    body: JSON.stringify({ action, key: repo, args, value }),
  });
  const data = await res.json();
  if (!res.ok) throw Error(data.error);
  return data;
}
const pretty = text => text.replaceAll("_"," ");
const nodeLabel = id => id.replace(/^([^:]+):/, (_,kind) => pretty(kind)+" · ");
const relation = name => ({py_calls:"Python call",py_receiver:"Python receiver",cs_calls:"C# call",rust_calls:"Rust call", queues_event:"Transactional outbox", may_publish:"Possible publication", ts_calls:"TypeScript call",
  go_calls:"Go call",java_calls:"Java call",kotlin_calls:"Kotlin call",provided_by:"provided by"})[name] || pretty(name);
const owners = f => esc(f.owners.map(o=>o.replace(/^team:/,"")).join(", ") || (f.code === false ? "Metadata" : "No owner recorded")) +
  (f.owner_source ? " · "+esc(f.owner_source.replace("codeowners","CODEOWNERS")) : "");
const choices = (key, title, values, filters, label=title) =>
  `<select name="${key}" aria-label="${esc(label)}"><option value="">${esc(title)}</option>` +
  (filters[key] && !values.some(v=>(Array.isArray(v)?v[0]:v)===filters[key])
    ? `<option selected value="${esc(filters[key])}">${esc(filters[key])} (outside current choices)</option>` : "") +
  values.map(pair => {
    const [v,label] = Array.isArray(pair) ? pair : [pair,pair];
    return `<option value="${esc(v)}" ${filters[key]===v?"selected":""}>${esc(label)}</option>`;
  }).join("") + "</select>";
function facets(r,f,role=true,roleLabel="All roles") {
  return (role ? choices("role",roleLabel,r.roles,f) : "") +
    choices("language","All languages",r.languages,f) + choices("service","All services",r.services,f) +
    choices("owner","All owners",r.owners.map(o=>[o,o.replace(/^team:/,"")]),f);
}
const teamPages = new Set(["files","symbols","health","architecture","services","packages","links","api","batches","database","search","freshness"]);
const teamSelections = new Map();
function changeTeam(value) {
  if (value === (teamSelections.get(key) || "")) return;
  teamSelections.set(key,value);
  for (const name of teamPages) {
    positions.delete(key+":"+name);
    listPositions.delete(key+":"+name);
  }
}
// Keep paths and filters in memory only. History holds an opaque entry number.
const navigationHost = preview?.host || window;
const navigationHistory = navigationHost.history;
const visits = new Map();
let visit = 0, nextVisit = 0;
function saveVisit() {
  visits.set(visit,{page,key,team:selectedTeam(),filter:currentFilter,offset:currentOffset,detail:currentDetail,top:window.scrollY});
}
navigationHost.addEventListener("popstate", async event=>{
  const saved = visits.get(event.state?.visit);
  if (!saved) return;
  try {
    await render(saved.page,saved.filter,saved.offset,saved.detail,saved.key,{restore:event.state.visit,team:saved.team});
    if (visit===event.state.visit) window.scrollTo(0,saved.top);
  } catch (error) { fail(error); }
});
function selectedTeam() {
  const value = teamSelections.get(key);
  return info?.team_options?.some(([id])=>id===value) ? value : "";
}
function teamPicker(id,team) {
  if (info.workspace_team) {
    if (preview || (key==="demo" && id==="repos")) return "";
    return `<label class="dashboard-team">Team <select aria-label="Team" disabled><option>${esc(info.workspace_team)}</option></select></label>`;
  }
  if (!teamPages.has(id) || !info.team_options?.length) return "";
  return `<label class="dashboard-team">Team ${choices("team","All teams",info.team_options,{team},"Team")}</label>`;
}
const range = (r,offset) => badge(r.items.length ? `Showing ${offset+1}–${offset+r.items.length} of ${r.total}` : `Showing 0 of ${r.total}`);
const baskets = new Map(), positions = new Map();
function basket() {
  if (!baskets.has(key)) baskets.set(key,new Set());
  return baskets.get(key);
}
function addPath(path) {
  if (preview || !path || path.startsWith("@") || /[\r\n]/.test(path)) return "";
  const chosen = basket().has(path);
  return `<button data-pick="${esc(path)}" aria-pressed="${chosen}">${chosen?"Remove from review":"Add to review"}</button>`;
}
const fileActions = f => `<div class="actions"><button data-impact-file="${esc(f.path)}" data-digest="${esc(f.digest)}">File impact & tests</button> ${addPath(f.path)}</div>`;
function coverageBar() {
  const s = info.status.native, c = info.readiness;
  const compilers = [["typescript","TypeScript"],["java","Java"],["go","Go"],["kotlin","Kotlin"]].filter(([,name])=>c.languages[name]);

  const time = s.last_completed_refresh, age = Math.floor((Date.now()-Date.parse(time))/60000);
  const stamp = preview ? "Commerce snapshot" : !time ? "Index age unknown" :
    age>=1440 ? Math.floor(age/1440)+"d ago" : age>=60 ? Math.floor(age/60)+"h ago" : Math.max(0,age)+"m ago";
  const scope = page==="map" || page==="connections" ? "Independent selection" :
    !teamPages.has(page) ? "Organization-wide" : selectedTeam() ? "Team results" : "All teams";
  const problems = [
    s.parse_errors+" parse errors", s.unresolved_targets+" unresolved targets",
    (s.stale_repositories.length ? s.stale_repositories.length+(s.stale_repositories.length===25?"+":"")+" flagged stale" : info.repos[key] ? "Local snapshot · edits unchecked" : !Object.keys(s.revisions).length ? (preview ? "Static sample without a Git revision" : "Revision unavailable") : "No stale revisions flagged"),
    c.deferred ? "Detailed coverage on Overview" : Object.keys(c.conflicts).length+" ambiguous names", s.truncated && "Status samples limited",
    s.skipped?.unsupported_files && s.skipped.unsupported_files+" unsupported",
    !s.source_search && "Source search off",
    ...Object.keys(c.missing).map(name=>name+" parser missing"),
    ...compilers.map(([k,name])=>name+(s[k+"_unresolved_calls"] ? " · "+s[k+"_unresolved_calls"].count+" compiler gaps" : " compiler off"))
  ].filter(Boolean);
  return `<div class="coverage row"><div><strong>${esc(stamp)}</strong> · ${s.files} indexed files${teamPages.has(page) && selectedTeam() ? " across the graph" : ""} · ${info.enterprise ? scope+" · " : ""}${esc(problems.join(" · "))}</div>
    <div class="actions"><button data-find>Find anything</button>
    ${!preview && key in info.repos ? '<button data-refresh="'+esc(key)+'">Reindex</button>' : key==="shared" ? jump("freshness","Check sync") : ""}
    ${preview ? "" : '<button data-basket hidden></button><button data-clear-basket hidden>Clear selection</button>'}</div></div>`;
}
function syncBasket() {
  if ($("[data-clear-basket]")) $("[data-clear-basket]").hidden = !basket().size;
  for (const b of document.querySelectorAll("[data-basket]")) {
    b.hidden = !basket().size;
    b.textContent = "Review selected ("+basket().size+")";
  }
  for (const b of document.querySelectorAll("[data-pick]")) {
    const selected = basket().has(b.dataset.pick);
    b.textContent = selected ? "Remove from review" : "Add to review";
    b.setAttribute("aria-pressed",String(selected));
  }
}
const frameworkNames = {fastapi:"FastAPI", nestjs:"NestJS", dotnet:".NET"};
function injectionNote(info) {
  if (!info) return "";
  return `<p class="confidence-note spring-note injection-note"><strong>${esc(frameworkNames[info.framework])}</strong> · ${esc(info.kind)}
    <br>Provider · ${citation(info.provider)}
    ${info.registration ? "<br>Registration · " + citation(info.registration) : ""}</p>`;
}

function springNote(bean) {
  if (!bean) return "";
  const reasons = {single:"one matching type", qualifier:"@Qualifier or @Named",
    primary:"@Primary", qualifier_primary:"qualifier and @Primary"};
  const gaps = {missing:"No matching bean in this compiler unit.",
    ambiguous:"Multiple beans match. Check the application context.",
    conditional:"A condition needs runtime configuration."};
  const detail = bean.status === "matched"
    ? `<strong>${esc(bean.bean)}</strong> · ${esc(reasons[bean.reason])}<br>
       ${bean.origin === "factory" ? "@Bean factory" : bean.origin === "properties" ? "@ConfigurationProperties" : "Component"} · ${citation(bean.provider)}
       ${bean.implementation === "dynamic" ? "<br>The factory determines the implementation at runtime." : ""}`
    : esc(gaps[bean.status] || "Check the application context.");
  return `<p class="confidence-note spring-note">Spring ${esc(bean.kind)} injection${bean.factory_inventory ? " · factory inventory" : bean.closed_world ? " · closed-world model" : ""} · ${citation(bean.injection)}<br>${detail}</p>`;
}

function confidenceNote(e) {
  if (!e.confidence) return "";
  const candidates = e.dispatch_candidates || [];
  const basis = {local:"local allocation", argument:"indexed arguments", array:"array initializer", spring:"Spring injection"};
  const hint = id => e.receiver_candidates?.[id]
    ? " · suggested by "+esc(basis[e.receiver_candidates[id]]) : "";
  return `<p class="confidence-note">Evidence ${esc(e.confidence.score)}/4 · ${esc(e.confidence.reason)}</p>
    ${springNote(e.spring_injection)}${injectionNote(e.injection)}
    ${e.outbox_save ? `<p class="confidence-note">Transaction save call · ${citation(e.outbox_save)}<br>Delivery is unverified.</p>` : ""}
    ${e.declared_by ? "<p class=confidence-note>Declared by <code>"+esc(e.declared_by)+"</code></p>" : ""}
    ${candidates.length ? "<p>Possible dispatch · "+esc(e.dispatch_confidence.score)+"/4</p><ul>"+
      candidates.map(id=>"<li>"+esc(nodeLabel(id))+hint(id)+"</li>").join("")+"</ul>" : ""}
    ${e.dispatch_truncated ? "<p>Dispatch search limit reached.</p>" : ""}`;
}
function edges(items) {
  return items.map(e => `<details><summary>${esc(nodeLabel(e.source))} → ${badge(relation(e.relation))} → ${esc(nodeLabel(e.target))}</summary>
    <p>${citation(e)} · ${esc(e.service || e.provider || "Indexed source")}</p>
    ${confidenceNote(e)}${e.body ? "<pre>" + esc(e.body) + "</pre>" : "<p>No retained excerpt. Verify in the original source.</p>"}
    ${e.digest ? fileActions(e) : ""}${more(e)}</details>`).join("") || empty();
}
function graph(items, large = false, total = items.length) {
  const core = items.filter(e=>/^(handles|consumes|publishes|calls_|(observed|declared)_(publish|consume))/.test(e.relation));
  const vertical = matchMedia("(max-width: 600px)").matches;
  // Prioritize connected paths over isolated edges on the small overview canvas.
  const connected = !large && vertical ? core.filter(e=>core.some(other=>other!==e &&
    [other.source,other.target].some(id=>id===e.source || id===e.target))) : [];
  const selected = (connected.length ? connected : !large && core.length ? core : items).slice(0,large ? 20 : 10);
  if (!selected.length) return note("No connections in this selection. Check Files for parse errors or clear the filters.");
  const nodes = new Map(),
    lines = [];
  function add(id) {
    if (!nodes.has(id)) nodes.set(id, { id, rank: 0 });
    return nodes.get(id);
  }
  for (const e of selected) {
    let a = add(e.source),
      b = add(e.target);
    lines.push([a, b, e.relation]);
  }
  for (let i = 0; i < 5; i++)
    for (const [src,dst,rel] of lines) {
      // Place handlers after routes without reversing the indexed arrows.
      const [a,b] = ["handles","consumes","declared_consume","observed_consume","mentions"].includes(rel) ? [dst,src] : [src,dst];
      if (a !== b) b.rank = Math.min(5, Math.max(b.rank, a.rank + 1));
    }
  const columns = [
    ...new Set(Array.from(nodes.values(), (n) => n.rank)),
  ].sort();
  const groups = columns.map((col) =>
    [...nodes.values()].filter((n) => n.rank === col),
  );
  const w = vertical ? Math.max(...groups.map(g => g.length)) * 170 : columns.length * 186,
    h = vertical ? columns.length * 88 : Math.max(290, ...groups.map((g) => g.length * 96));
  groups.forEach((g, i) =>
    g.forEach((n, j) => {
      n.x = vertical ? ((j + 0.5) * w) / g.length : 93 + i * 186;
      n.y = vertical ? 44 + i * 88 : ((j + 0.5) * h) / g.length;
    }),
  );
  const links = lines
    .map(([a, b, rel]) => {
      const x = (a.x + b.x) / 2;
      const y = (a.y + b.y) / 2;
      const sign = vertical ? 0 : Math.sign(b.x - a.x);
      const dx = sign ? sign * 75 : 0,
        dy = sign ? 0 : Math.sign(b.y - a.y) * 30;
      const bend = vertical ? `${a.x} ${y} ${b.x} ${y}` : `${x} ${a.y + dy} ${x} ${b.y - dy}`;
      return `<path d="M${a.x + dx} ${a.y + dy} C${bend} ${b.x - dx} ${b.y - dy}" marker-end="url(#arrow)" stroke="var(--map-link)" stroke-width="2" fill="none"><title>${esc(relation(rel))}</title></path>`;
    })
    .join("");
  const boxes = [...nodes.values()]
    .map(({ id, x, y }) => {
      const type = id.split(":")[0],
        color =
          {
            unresolved: "#b23426", topic: "var(--map-topic)",
            url: "var(--map-url)",
            route: "var(--map-route)",
            http: "var(--map-route)",
          }[type] || "var(--map-code)";
      let name = id.slice(type.length + 1).replace(/^https?:\/\//, "");
      if (/^(python|typescript|java|go|kotlin|javascript)$/.test(type))
        name = name.split(".").pop();
      return `<g transform="translate(${x - 75},${y - 30})" role="button" tabindex="0" data-node="${esc(id)}"><title>${esc(id)}</title><rect width="150" height="60" rx="10" stroke="${color}" fill="white"/><circle cx="15" cy="17" r="4" fill="${color}"/><text x="25" y="21" font-size="12" fill="${color}" font-weight="600">${esc(type.toUpperCase())}</text><text x="10" y="43" font-size="13" fill="#19233b" font-weight="550">${esc(name.length > 18 ? name.slice(0, 17) + "…" : name)}</text></g>`;
    })
    .join("");
  return `<div class="canvas ${large ? "large" : ""}"><svg viewBox="0 0 ${w} ${h}" aria-label="Dependency map"><defs><marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10Z" fill="var(--map-link)"/></marker></defs>${links + boxes}</svg><div class="controls"><button data-zoom="1.3" aria-label="Zoom out">−</button> <button data-zoom="0">Fit</button> <button data-zoom="0.75" aria-label="Zoom in">+</button></div></div><div class="legend"><span><i class="blue"></i>Routes</span><span><i class="violet"></i>Code & other</span><span><i class="gold"></i>Topics</span><span><i></i>URLs</span> · Showing ${selected.length} of ${total} links · arrows follow the listed relation</div>`;
}
function wireGraph(container=document) {
  const svg = container.querySelector(".canvas svg");
  if (!svg) return;
  const initial = svg.getAttribute("viewBox"),
    v = svg.viewBox.baseVal;
  let start;
  svg.onpointerdown = (e) => {
    if (e.target.closest("[data-node]")) return;
    svg.setPointerCapture(e.pointerId);
    start = [e.clientX, e.clientY, v.x, v.y];
  };
  svg.onpointermove = (e) => {
    if (start) {
      const scale = svg.getScreenCTM().a;
      v.x = start[2] + (start[0] - e.clientX) / scale;
      v.y = start[3] + (start[1] - e.clientY) / scale;
    }
  };
  svg.onlostpointercapture = () => (start = null);
  container.querySelectorAll("[data-zoom]").forEach(
    (btn) =>
      (btn.onclick = () => {
        const f = Number(btn.dataset.zoom);
        if (!f) return svg.setAttribute("viewBox", initial);
        if (v.width * f < 80 || v.width * f > 20000) return;
        v.x += (v.width * (1 - f)) / 2;
        v.y += (v.height * (1 - f)) / 2;
        v.width *= f;
        v.height *= f;
      }),
  );
}
function workspaceCoverage(scope) {
  if (!scope || (key==="demo" && !scope.repository_count)) return "";
  const names = values => values.map(value => '<code>' + esc(value) + '</code>').join(", ");
  const repositories = scope.repositories || [], selected = scope.folders || [];
  const sources = Object.entries(scope.languages).map(([lang,n]) => esc(lang)+" ("+n+")").join(", ");
  const inventory = scope.expected == null ? "Wider coverage unknown. Check for omitted repositories." :
    scope.missing.length ? "Configured checkouts outside this index · " + names(scope.missing) +
      ". Check the selection or reapply your team configuration." : "All configured team checkouts were present.";
  const skipped = Object.keys(scope.unsupported_extensions);
  const time = value => esc(value?.slice(0,19).replace("T"," ") || "unknown") + (value ? " UTC" : "");
  return '<section class="workspace-coverage" aria-label="Workspace coverage">' +
    '<p><strong>Selected repositories (' + scope.repository_count + ')</strong> · ' +
      (names(repositories) || "No Git checkouts recorded") +
      (scope.truncated ? " · Showing the first 100 names per list" : "") + '</p>' +
    (selected.length && selected.join("\n")!==repositories.join("\n") ? '<p>Selected folders · '+names(selected)+'</p>' : "") +
    '<p>' + inventory + '</p>' +
    (scope.no_indexed_inputs?.length ? note("No indexed files · " + scope.no_indexed_inputs.join(", ") + " · check empty or unsupported inputs", "warn") : "") +
    (scope.metadata_only?.length ? note("Metadata only · " + scope.metadata_only.join(", ") + " · check skipped inputs and refresh", "warn") : "") +
    (scope.contract_only?.length ? '<p>Contract only · '+names(scope.contract_only)+'</p>' : "") +
    (scope.code_files ? '<p>Supported source at last refresh · ' + sources + " · " + scope.failed + " parse errors</p>" :
      note("No supported source files. The index can be read. Select a supported project to check source callers." +
        (skipped.length ? " Skipped extensions include " + skipped.join(", ") + "." : ""), "warn")) +
    '<p>Compilers · '+esc(scope.compilers.join(", ") || "none enabled")+' · Last refresh · '+time(scope.refreshed_at)+
      (scope.refreshed_at !== scope.full_refresh ? ' · Last full refresh · '+time(scope.full_refresh) : '')+'</p></section>';
}

function setupGuide() {
  if (key === "shared") return panel("Shared graph", jump("review", pages.review[0]) + jump("freshness", "Check synchronization") + jump("services", "Explore services"));
  const hidden = localStorage["guide:" + key] === "done";
  const steps = hidden
    ? ""
    : '<ol><li>' +
      (key === "demo"
        ? jump("repos", "Add a local workspace") + " or run <code>contextvoyage init</code> in your project."
        : jump("repos", "Refresh after edits") + " or keep <code>contextvoyage refresh --watch</code> running in your project.") +
      "</li>" +
      "<li>" + jump("health","Review repository health") + " or " + jump("architecture","Explore the architecture") + "</li>" +
      "<li>" + jump("tools", "Copy your MCP configuration") +
      (key === "demo" ? " for this sample." : " or run <code>contextvoyage connect</code> with claude, codex or cursor.") +
      " Reload the agent and ask it to run <code>index_status</code>.</li></ol>" +
      '<details id="firstReview"><summary>Try a two-repository review</summary>' +
      '<p>In a trusted folder with Git installed, create the Commerce sample in a new directory. Start with Orders and Shipping.</p>' +
      '<pre>contextvoyage sample commerce\ncontextvoyage init commerce --only orders --only shipping --yes --client none\ncontextvoyage doctor commerce\ncontextvoyage team-review --workspace commerce orders/api.py</pre>' +
      '<p>Verify <code>shipping/listener.py:1</code> subscribes to <code>order.cancelled</code>. Reopen the dashboard and add Warehouse to find the second consumer.</p>' +
      '<p>The private SQLite index contains searchable source. Connected agents can read all selected files. This sample needs no compiler. Java, Go and TypeScript compiler analysis needs optional tools.</p></details>';
  return panel(
    hidden ? "Suggested questions" : "Get started",
    workspaceCoverage(info.status.native.workspace_coverage) + steps + (info.suggestions.length ? "" : empty()) + info.suggestions.map(([question, filter]) =>
      '<button class="link" data-filter="' + esc(filter) + '">' +
      esc(question) + " →</button>").join(" "),
    '<button class="link" id="guide">' + (hidden ? "Show setup" : "Dismiss setup") + "</button>",
  );
}
function skippedInputs({
  folders,
  unsupported_files: total,
  unsupported_files_by_extension: formats,
}) {
  const rows = (counts) =>
    Object.entries(counts)
      .sort(([a, x], [b, y]) => y - x || a.localeCompare(b))
      .map(
        ([name, count]) =>
          `<div class="list row"><span>${esc(name)}</span><b>${count.toLocaleString()}</b></div>`,
      )
      .join("");
  return (
    `<details open><summary>Skipped inputs · ${total.toLocaleString()} unsupported ${total === 1 ? "file" : "files"}</summary>` +
    (total
      ? formats
        ? `<p>Unsupported files by extension · no analysis for these formats. Include supported contracts such as OpenAPI, GraphQL or SQL and refresh.</p><div class="skip-counts">${rows(formats)}</div>`
        : "<p>Run a full workspace refresh to see counts by extension.</p>"
      : "") +
    (Object.keys(folders).length
      ? `<p>Skipped folders (contents excluded from file counts)</p>${rows(folders)}`
      : "") +
    "</details>"
  );
}

function overview(result, service) {
  const s = info.status.native,
    c = info.counts;
  const r = info.readiness;
  const metrics = [
    ["files", "Code incl. tests", r.code],
    ["services", "Code with owners", r.code ? Math.round(100*(r.code-r.unowned)/r.code)+"%" : "Unknown"],
    ["health", "Candidate tests", r.tests],
    ["files", "Unresolved targets", s.unresolved_targets],
  ];
  const kinds = [["HTTP",["handles","defines_operation"]],["gRPC",["declares_rpc","grpc_calls"]],
    ["Messaging",["publishes","consumes","declared_publish","declared_consume","observed_publish","observed_consume"]],["GraphQL",["resolves_field","uses_operation"]],
    ["Tables",["defines_table","reads_table","writes_table"]],["Packages",["depends_on"]],
    ["Schemas",["declares_field","declares_avro"]]];
  const contracts = kinds.map(([label,rels])=>[label,rels.reduce((sum,k)=>sum+(c[k]||0),0)])
    .filter(([,n])=>n).map(([k,n])=>badge(k+" · "+n)).join(" ");
  const cards = metrics
    .map(
      ([id, title, n]) =>
        `<button class="tile" data-page="${id}">${title}<strong>${n.toLocaleString()}</strong><span>${icon(id)}</span></button>`,
    )
    .join("");
  const failedJava = s.java_unresolved_calls?.attribution_failed;
  const retry = s.java_unresolved_calls?.cast_retry;
  const injections = s.spring_injections;
  const health = [
    ["Parse errors", s.parse_errors, "errors"],
    ["Unresolved targets", r.edge_count ? s.unresolved_targets+" / "+r.edge_count+" edges · "+(100*s.unresolved_targets/r.edge_count).toFixed(1)+"%" : "No stored edges", "unresolved"],
    ...["typescript","java","go","kotlin"].filter(k=>s[k+"_unresolved_calls"]).map(k=>[k+" compiler gaps",s[k+"_unresolved_calls"].count,"unresolved"]),
    ...(injections ? [["Spring injection sites", (injections.matched || 0)+" of "+
      Object.values(injections).reduce((a,b)=>a+b,0)+" matched"]] : []),
    ...Object.entries(s.framework_injections || {}).map(([key,count]) => [esc(frameworkNames[key])+" injections", count]),
    ["Source search", s.source_search ? "Enabled" : "Disabled"],
  ]
    .map(
      ([l, n, status]) => status
        ? `<button class="list row" data-status="${status}">${l} ${badge(n, (typeof n==="string" ? s.unresolved_targets : n) ? "bad" : "")}</button>`
        : `<div class="list row">${l} ${badge(n)}</div>`,
    )
    .join("");
  return (
    (key === "demo"
      ? '<div class="notice row">Explore a sample order cancellation across three services.' +
        jump("impact", "Try impact analysis") +
        "</div>"
      : "") +
    (!preview ? `<div class="actions start-review"><button class="primary" data-page="review">${key in info.repos ? "Review my local changes" : "Pick a change"}</button>
      ${jump("impact","Explore a proposed change")}${jump("files","Find a file")}${jump("symbols","Find a symbol")}${jump("services","Explore a service")}</div>` + setupGuide() : "") +
    (info.attention ? attention() : "") + '<div class="metrics">' +
    cards + '</div><p>Contract evidence · ' + (contracts || "None found. Check code references and file coverage.") +
    '</p><div class="grid">' +
    panel("Graph preview", graph(result.items,false,result.total) +
      "<p>Preview prioritizes HTTP and messaging links from the first 200 matches.</p>",
      '<div class="actions"><label class="map-choice">'+choices("service","All services",result.services,{service})+
      '</label><button class="link" data-map="'+esc(service)+'">Explore graph →</button></div>') +
    panel(
      "Index health",
      health +
        (retry ? `<p class="notice warn">Java compiler retry · ${esc(retry.casts)} receiver casts. Verify these inferred calls against a project build.</p>` : "") +
        (failedJava ? `<p class="notice warn">Java compiler analysis failed for ${esc(failedJava.calls)} calls in ${esc(failedJava.files)} files. Only syntax evidence is available for those calls.</p>` : "") +
        '<button class="list row" data-status="tests">Test files <span class="link">Browse tests →</span></button>' +
        "<p>Last indexed</p><b>" +
        esc(s.last_completed_refresh ? new Date(s.last_completed_refresh).toLocaleString() : "Unavailable") +
        "</b><p>" +
        esc(info.coverage) +
        "</p>" +
        "<p>"+esc(Object.entries(r.languages).map(([k,n])=>k+" · "+n).join(", ") || "No supported inputs detected. Check workspace selection.")+"</p>" +
        (s.parse_errors || ["TypeScript","Java","Go","Kotlin","JavaScript","C#"].some(l=>r.languages[l]) ?
          "<details><summary>Check parser and compiler setup</summary><p>Check errors in Files. Install optional grammars with <code>uv tool install --force --python 3.13 'contextvoyage[languages]'</code>, restart and refresh. For cross-file calls, build a separate index with <code>contextvoyage --db analysis.sqlite index .</code> and applicable flags <code>--typescript</code>, <code>--java</code> or <code>--go</code>. For trusted Kotlin/JVM units that compile with just the JDK and standard library, install the standalone Kotlin compiler and add <code>--kotlin</code>. Open with <code>contextvoyage web --graph analysis.sqlite</code>.</p></details>" : "") +
        (s.skipped ? skippedInputs(s.skipped) : ""),jump("health","Review files"),
    ) +
    "</div>" +
    (info.attention ? "" : attention()) + panel(
      "Indexed folders",
      info.folders
        .map(
          (f) =>
            `<button class="list row" data-folder="${esc(f.folder)}"><b>${esc(f.folder)}</b><span>${f.files} files　${badge(f.errors ? f.errors + " errors" : "No recorded errors", f.errors ? "bad" : "")}　→</span></button>`,
        )
        .join("") || empty(),
      counted(info.folders.length,"folder"),
    )
  );
}
const watching = new Map();

function jobControls(id, job) {
  if (id === key && $("#compare button")) {
    $("#compare button").disabled = !!job;
    $("#compare button").textContent = job ? "Waiting for refresh…" : "Compare revisions";
  }
  for (const button of document.querySelectorAll("[data-refresh],[data-remove],[data-edit-repos],[data-delete-workspace]")) {
    const d = button.dataset;
    if ((d.refresh || d.remove || d.editRepos || d.deleteWorkspace) !== id) continue;
    button.disabled = !!job;
    if (button.dataset.repo === undefined) continue;
    const repo = button.dataset.repo;
    const counts = job?.counts?.[repo];
    let text = "Reindex";
    if (job && (!job.targets?.length || job.targets.includes(repo))) {
      if (!counts || (!counts[0] && counts[1])) text = "Queued";
      else if (counts[0] < counts[1]) text = counts.join(" / ");
      else text = "Staged";
    }
    button.textContent = text;
  }
}

async function watchJob(id, openAfter = null, startArgs = null) {
  if (watching.has(id)) return;
  const box = document.createElement("div");
  box.className = "job";
  $("#jobs").append(box);
  const pending = { targets: startArgs?.repos || [] };
  watching.set(id, pending);
  jobControls(id, pending);
  try {
    if (startArgs) await api("start", startArgs, "", id);
    while (true) {
      const job = await api("job", {}, "", id);
      if (job.state !== "running") {
        if (job.state !== "completed") throw Error(job.phase || "Refresh status unavailable.");
        if (openAfter === serial) await select(id);
        else if (page === "repos") await render(page);
        else if (key===id && page==="connections" && dialog.open && $("#connection-choices"))
          $(".coverage")?.insertAdjacentHTML("afterend",note("Refresh finished. Choose a connection target or reopen this view to load the new snapshot."));
        else if (key===id && ["home","directory","map","files","health","links","connections","symbols","architecture","packages","services","api","batches"].includes(page))
          await render(page,currentFilter,currentOffset,currentDetail);
        else if (key===id) $(".coverage")?.insertAdjacentHTML("afterend",note("Refresh finished. Reopen this view to load the new snapshot."));
        return true;
      }
      watching.set(id, job);
      jobControls(id, job);
      const counts = job.total && ["Applying changes", "Parsing"].includes(job.phase)
        ? ` · ${job.done} / ${job.total}` : "";
      const name = job.root.split("/").pop();
      const target = job.targets.length ? " / " + job.targets.join(", ") : "";
      box.innerHTML = `<div class="row"><div><b>${esc(name + target)}</b> · ${esc(job.phase + counts)}</div>
        <button data-cancel="${id}" data-job="${job.id}" ${job.cancelling || job.phase === "Committing" ? "disabled" : ""}>${job.cancelling ? "Cancelling…" : "Cancel"}</button></div>
        <progress aria-label="Indexing progress" ${counts ? `value="${job.done}" max="${job.total}"` : ""}></progress>`;
      await new Promise((resolve) => setTimeout(resolve, 750));
    }
  } catch (err) {
    fail(err);
  } finally {
    box.remove();
    watching.delete(id);
    jobControls(id, null);
  }
}

function followJobs() {
  for (const [id, job] of watching) jobControls(id, job);
  if (info.job?.state === "running") watchJob(key);
  for (const [id, details] of Object.entries(info.workspaces || {})) {
    if (details.job?.state === "running") watchJob(id);
  }
}

function tools() {
  return (
    panel("Offline exports","<p>Import trusted Graphify or Repowise JSON up to 128 MiB. Exports can contain private source and paths. Readers with access to both files may see the link. Revision matching is automatic when available. Attest only after independently checking identical inputs when revisions are missing.</p><p>Stale links are excluded. Regenerate from the current snapshot. Keep the original JSON to restore an export by importing it again.</p>") +
    ["Graphify", "Repowise"]
      .map((name) => {
        const provider = name.toLowerCase(),
          status = info.status.exports[provider];
        return panel(
          name,
          (status
            ? "<p>" +
              badge(status.active + " active", "good") +
              " " +
              badge(status.stale + " stale", status.stale ? "bad" : "") +
              " " +
              badge(status.attested + " attested") +
              "</p>"
            : "<p>No active export in this index.</p>") +
            (info.artifacts || []).filter(a=>a.provider===provider).map(a=>`<div class="list">
              <p>${esc(a.imported)} · ${a.links} links · ${esc(a.revision || "No revision")} → ${esc(a.peer_revision || "No peer revision")}</p>
              <small>Artifact SHA-256 · ${esc(a.artifact)}</small>
              <button data-remove-export="${provider}" data-artifact="${esc(a.artifact)}">Remove entire ${name} export</button></div>`).join("") +
            (key === "demo" || key === "shared"
              ? jump("repos", "Add a local workspace to import exports")
              : form(
                  provider,
                  '<label><input type="checkbox" name="attest"> I verified this export matches these indexed files.</label>' +
                    prompt(
                      "path",
                      provider === "graphify"
                        ? "Path to graph.json"
                        : "Path to contracts.json",
                    ),
                  "Preview import",
                )),
        );
      })
      .join("") +
    panel(
      "MCP server",
      "<p>Copy this configuration into your coding agent. The stdio server starts when the agent connects. This grants read access to the whole selected index. Keep private paths out of shared settings. Check the executable and database paths on the client machine, then run index_status after connecting.</p>" +
        raw({ mcpServers: { contextvoyage: info.mcp } }) +
        '<button id="copy">Copy configuration</button>' +
        `<p>Compact mode offers ${info.compact.length} common tools with the same index access. Use a gateway for folder grants.</p>
        <details><summary>Compact tools</summary><p>${esc(info.compact.join(", "))}</p></details>
        <button data-copy="${esc(JSON.stringify({mcpServers:{contextvoyage:{...info.mcp,args:[...info.mcp.args,"--compact"]}}}, null, 2))}">Copy compact configuration</button>` +
        (info.explore_mcp ? `<p>Explore mode offers one coding tool, <code>contextvoyage_explore</code>. It checks cited files in this workspace before returning indexed source. Try “Who calls checkout?” after connecting.</p>
        <button data-copy="${esc(JSON.stringify({mcpServers:{contextvoyage:info.explore_mcp}}, null, 2))}">Copy Explore configuration</button>` : ""),
    )
  );
}
function pager(offset, next, size) {
  const button = (pos, title) => `<button data-offset="${pos}">${title}</button>`;
  return '<div class="row">' +
    (offset ? button(Math.max(0, offset - size), "← Previous") : "") +
    (next != null ? button(next, "Next →") : "") + "</div>";
}

function fileButton(file, title, line = 1) {
  return `<button class="link" data-file="${esc(file.path)}" data-digest="${esc(file.digest)}" data-line="${line}">${esc(title)}</button>`;
}

function citation(item) {
  const label = item.path + ":" + item.line;
  return item.digest && item.line > 0 && !item.path.startsWith("@")
    ? fileButton(item, label, item.line) : esc(label);
}

function numberedLines(lines, start, target) {
  return "<pre>" + lines.map((text, i) => {
    const n = start + i;
    const row = String(n).padStart(4) + "  " + esc(text);
    return n === target ? "<mark>" + row + "</mark>" : row;
  }).join("\n") + "</pre>";
}

function testBadge(file) {
  return file.test ? badge("Test file", "test-file") : file.test_support ? badge("Test support") : "";
}

function testDetails(file) {
  if (!file.test_reason) return "";
  const methods = file.test_methods || [];
  const rows = methods.map(m =>
    `<div class="list">${badge("@" + m.annotation)} ${file.source_available ? fileButton(file, m.name + "() · line " + m.line, m.line) : esc(m.name) + "() · line " + m.line}</div>`
  ).join("");
  return `<section class="test-details">${testBadge(file)} ${esc(file.test_reason)}
    ${rows}${file.more_test_methods ? "<p>First 20 methods shown.</p>" : ""}
    ${file.test ? "<p>Identified from the index. No tests were run.</p>" : ""}</section>`;
}

function filesPage(data, filters, offset) {
  const options = [["tests","Test files"], ["test_support","Java test support"],["unowned","Unowned code"],
    ["errors","Parse errors"],["unresolved","Unresolved calls"],["history","Git history"],["source","Retained source"],["metadata","No source"]];
  if (key in info.repos) options.push(["changed","Local Git changes"]);
  const controls = form("files",prompt("query","Filter paths",filters.query,false) +
    choices("status","All statuses",options,filters) + choices("folder","All folders", [...new Set([...(selectedTeam()?[]:info.folders.map(f=>f.folder)),...data.folders,filters.folder].filter(Boolean))],filters) +
    (data.deferred ? '<button name="details" value="all" type="button" id="load-facets">Load all filters</button>' : facets(data,filters)) + choices("sort","Code first",[["path","Path"],["service","Service"],["owner","Owner"],["risk","Gaps first"],["recent","Last commit"]],filters),"Filter");
  const rows = data.items.map(f => `<div class="pick-row">
    <button class="list row file-row" data-file="${esc(f.path)}" data-digest="${esc(f.digest)}">
      <span>${testBadge(f)} <b>${esc(f.path)}</b><small>${esc(f.role+" · "+f.language+" · "+f.service)} · ${owners(f)}</small></span>
      <span>${f.error ? badge("Parse error","bad") : ""} ${f.unresolved>f.compiler_gaps ? badge((f.unresolved-f.compiler_gaps)+" unresolved targets","warn") : ""}
      ${f.compiler_gaps ? badge(f.compiler_gaps+" compiler gaps","warn") : ""}
      ${/\.(ts|java|go|kt)$/.test(f.path) && !info.status.native.enabled_compilers.includes(f.path.slice(f.path.lastIndexOf("."))) ? badge("Compiler off") : ""}
      ${badge(f.source_available ? "Source" : "Metadata only")} →</span></button>${addPath(f.path)}</div>`).join("");
  const hint = filters.status==="changed" ? "<p>Indexed paths in Git status. Refresh for new content. Team review also lists unindexed changes.</p>" :
    filters.status==="test_support" ? "<p>Java test folders without a recognized test method or test filename. Check fixtures and missed tests.</p>" : "";
  return panel("Indexed files", controls + hint + (data.warning ? note(data.warning,"warn") : "") +
    (rows || note(data.files ? "No matching indexed files. Reset the filters or check folder coverage." :
        "No indexed files in this scope. Check assignments and indexing status.")) +
    pager(offset,data.next_offset,25),range(data,offset)+jump("files","Reset"));
}

const counted = (n, label) => n + " " + label + (n === 1 ? "" : "s");

function traceTime(at) {
  const time = new Date(at / 1e6).toISOString();
  return `<time datetime="${time}">${time.replace("T", " ").replace("Z", " UTC")}</time>`;
}

function incidentList() {
  const traces = info.traces.slice(0, 100);
  if (!traces.length) {
    const setup = key === "shared"
      ? "Import request telemetry on the system that builds this graph, then refresh its index."
      : "To investigate your own requests, add normalized .incident.jsonl telemetry to an indexed folder and reindex.";
    return panel("No request traces in this workspace", `<p>${setup}</p>` +
      '<p>Choose Commerce demo from the workspace menu to investigate a sample timeout. Each line of a normalized telemetry file contains one record.</p><pre>{"kind":"span","service":"shop","environment":"dev","trace":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","span":"1111111111111111","at":1790000000100000000,"error":true}</pre>');
  }
  return panel("Recent request traces",
    (key === "demo" ? "<p>Try the Commerce sample. An order cancellation hit a warehouse timeout in staging.</p>" : "") +
    (info.traces.length > 100 ? "<p>Showing the 100 most recent of "+traces[0].total+" traces.</p>" : "") +
    '<label>Filter recent traces <input id="trace-filter" type="search" placeholder="ID, environment, service, HTTP code or error"></label> <span id="trace-count" role="status">Showing '+traces.length+' recent traces</span>' +
    traces.map((t, i) => `<button class="list row trace-choice" data-trace="${i}" aria-pressed="false">
      <span>${badge(t.environment)} <code>${esc(t.trace)}</code>
        <small>${esc(t.services)} · ${counted(t.errors,"error")} ${esc(t.http || "")}</small><small>Last record ${traceTime(t.latest)} · ${counted(t.records, "trace record")}</small></span>
      <span>Inspect trace →</span></button>`).join(""));
}

function incidentResult(trace, environment, r) {
  const { status, findings, gaps } = r.analysis;
  const outcomes = {
    likely: "Likely failure",
    inconclusive: "Diagnosis inconclusive",
    conflicting_evidence: "Conflicting evidence",
    multiple_candidates: "Multiple possible failures",
    no_observed_failure: "No failure recorded",
  };
  const gapLabels = {
    truncated_evidence: "The analysis reached its evidence limit.",
    missing_parents: "Some parent operations are missing from the trace.",
    disconnected_roots: "The trace contains multiple disconnected starting operations.",
    unmarked_error_details: "Some operations report error details without an error status.",
    unmarked_ancestor: "An upstream operation has no explicit error status.",
    later_success: "A later attempt reported success.",
    ambiguous_resends: "The outcome of a retry is unclear.",
  };
  const kinds = { span: "Operation (span)", log: "Log", metric: "Metric", kubernetes: "Kubernetes warning", alert: "Alert" };
  const source = f=>`${citation(f)} ${addPath(f.path)}`;
  const event = i=>`<a href="#event-${i}">#${i+1} ${esc(r.evidence[i].service)}</a>`;
  const spans = r.evidence.map((fact,i)=>({fact,i})).filter(e=>e.fact.kind==="span").sort((a,b)=>a.fact.at-b.fact.at);
  const tree = spans.map(({fact,i})=>{
    const parent=spans.find(e=>e.fact.span===fact.parent);
    return `<li>${event(i)} ${fact.error?badge("Error","bad"):""} ${parent ? "child of "+event(parent.i) : fact.parent?"Parent missing":"Root"}
      ${fact.end ? " · "+((fact.end-fact.at)/1e6).toFixed(2)+" ms" : ""}${fact.resend ? " · resend "+fact.resend : ""}</li>`;
  }).join("");
  const retries = r.analysis.http_resends.map(g=>`<p>HTTP attempts · ${g.attempts.map(event).join(" → ")} · ${esc(g.outcome.replaceAll("_"," "))}</p>`).join("");
  const forks = r.analysis.failure_branches.map(g=>`<p>Failure branches from ${event(g.parent)} · ${g.children.map(event).join(", ")}</p>`).join("");
  const timeline = r.evidence.map((fact, i) => ({ fact, i })).sort((a, b) => a.fact.at - b.fact.at)
    .map(({ fact, i }) => {
      const signals = [fact.error && "Error recorded", fact.http_status && `HTTP ${fact.http_status}`,
        fact.failure?.replaceAll("_", " "), fact.signal].filter(Boolean);
      return `<li id="event-${i}" class="list"><div class="row"><strong>#${i+1} ${esc(fact.service)} · ${esc(kinds[fact.kind])}</strong>
        ${traceTime(fact.at)}</div>
        ${fact.span ? `<small>Span ${esc(fact.span)}${fact.parent ? " · parent "+esc(fact.parent) : ""}${fact.end ? " · "+((fact.end-fact.at)/1e6).toFixed(2)+" ms" : ""}</small>` : ""}
        ${fact.revision ? `<small>Deployed ${esc(fact.revision)}</small>` : ""}
        ${fact.path && fact.line ? citation(fact) : ""}
        ${!fact.trace ? badge("Nearby context") : ""}
        ${r.candidates.includes(i) ? badge("Possible failure origin", "bad") : ""}
        ${signals.length ? `<p>${esc(signals.join(" · "))}</p>` : ""}
        ${fact.url ? `<p><code>${esc(fact.url)}</code></p>` : ""}</li>`;
    }).join("");
  const callerLinks = r.reconciliation.filter(link => link.callers.length);
  return panel("Trace investigation",
    `<p>${badge(environment)} Trace <code>${esc(trace)}</code></p>
    <h3>${esc(outcomes[status] || "Diagnosis")}</h3>` +
    (gaps.length ? `<ul class="trace-gaps">${gaps.map(gap => `<li>${esc(gapLabels[gap] || gap)}</li>`).join("")}</ul>` : "") +
    (findings.length ? findings.map(f => `<div class="trace-finding"><strong>${esc(f.service)} · ${esc(f.cause?.replaceAll("_", " ") || "Cause uncertain")}</strong>
      <p>${esc(f.explanation)}</p><p><strong>What to check next</strong><br>
      ${esc(f.next_check)}</p>
      <p>Failure path · ${f.ancestry.map(event).join(" ← ")}</p>
      ${f.sources.map(s=>`<div class="list">${badge(s.kind.replaceAll("_"," "))} ${badge("Deployment "+s.deployment,s.deployment==="mismatch"?"bad":"")}
        ${s.key ? `<p>${esc(s.key)} = ${esc(s.value)}</p>` : ""} ${source(s)}
        ${s.indexed_revision ? `<small>Indexed ${esc(s.indexed_revision)}${s.changed_from ? " · changed from "+esc(s.changed_from) : ""}</small>` : ""}</div>`).join("")}
      ${f.prior_failures.map(p=>`<p>Prior failure · ${traceTime(p.at)} · ${esc(p.trace)} ${citation(p)}</p>`).join("")}</div>`).join("") :
      "<p>The indexed operations for this request have no explicit error status.</p>") +
    retries + forks + `<details><summary>Span relationships · ${spans.length}</summary><ul>${tree}</ul></details><h3>Recorded evidence</h3><p>Events are ordered by time. Nearby context comes from the same service and environment within 60 seconds of the service’s trace interval.</p>
    <ol class="trace-events">${timeline}</ol><h3>Possible callers in source</h3>` +
    (callerLinks.length ? "<p>These indexed call sites match URLs in the evidence. Verify the deployed revision and caller before attributing the failure.</p>" +
      callerLinks.map(link => `<div class="list"><strong>${esc(link.service)}</strong> ${badge(link.caller_identity === "visible_mapping" ? "Service mapping found" : "Caller unverified")}<p><code>${esc(link.method || "Unknown method")} ${esc(link.url)}</code></p>
        ${link.template ? `<p>Matched template <code>${esc(link.template)}</code></p>` : ""}
        <ul>${link.callers.map(f => `<li>${source(f)} · ${esc(f.context?.function || f.source)}
          ${f.service_site ? `<p>Service mapping ${source(f.service_site)}</p>` : ""}
          ${(f.context?.definitions || []).map(([name,line])=>fileButton(f,"Definition · "+name+":"+line,line)).join(" ")}
          ${(f.context?.controls || []).map(([line,branch])=>fileButton(f,"Branch · "+branch+":"+line,line)).join(" ")}</li>`).join("")}</ul></div>`).join("") :
      "<p>No indexed call sites matched the URLs in the evidence.</p>") + (preview ? "" : exportPanel(r)+(key in info.repos ? jump("compare","Compare deployed revisions") : "")) + more(r));
}

function testList(tests, live = true) {
  if (!tests) return "";
  return `<h3>Suggested tests · ${tests.candidates.length}${tests.truncated ? "+" : ""}</h3>
    ${tests.candidates.map(t => `<div class="list">${live && t.side !== "base" ? fileButton(t, t.path, t.line) : (t.side === "base" ? "Base · " : "") + esc(t.path)}
    ${badge(t.reason.replaceAll("_"," "))} ${t.error ? badge("Parse error", "bad") : ""}</div>`).join("") || "<p>No matching tests found. Check the service test suite.</p>"}
    <p>Suggestions only. No tests were run.</p>${live ? '<button class="link" data-status="tests">Browse all test files →</button>' : ""}`;
}

function symbolRows(r) {
  return r.items.map(s => `<div class="list"><div class="row"><div>${badge(s.kind)} <b>${esc(s.name)}</b> ${testBadge(s)}
    ${s.header ? "<br><code>"+esc(s.header)+"</code>" : ""}<br>${fileButton(s,s.path+":"+s.line,s.line)}
    ${s.language ? "<small>"+esc(s.language+" · "+s.service)+" · "+owners(s)+"</small>" : ""}</div>
    <div>${s.incoming!=null && s.candidates.length ? badge(s.incoming+" incoming · "+s.outgoing+" outgoing call sites") : ""}
    ${s.candidates.length===6 ? badge("First 6 candidates") : ""}${s.candidates.map((n,i)=>`<button data-node="${esc(n)}">${s.candidates.length>1 ? esc("Candidate "+(i+1)+" · "+n.slice(n.indexOf(":")+1).split(".").slice(-2).join(".")) : "Inspect calls"} →</button> <button data-node-impact="${esc(n)}">Symbol impact${s.candidates.length>1?" "+(i+1):""}</button>`).join("") || badge("Source only")}</div></div>
    ${s.language ? fileActions(s)+`<button class="link" data-copy="${esc(s.path+":"+s.line)}">Copy reference</button>` : ""}</div>`).join("");
}

function reportTabs(options, selected) {
  return '<div class="row tabs">' + Object.entries(options).map(([id, label]) =>
    `<button data-section="${id}" aria-pressed="${id === selected}">${label}</button>`).join("") + "</div>";
}

function healthPage(r,section,f,offset) {
  const c = r.readiness;
  const metrics = [["Code incl. tests",c.code],["Parse errors",r.counts.errors || 0],
    ["Unowned code",c.unowned],["Test files",c.tests]];
  const titles = {health:"Review queue",debt:"Technical debt",changes:"Git activity"};
  const statuses = section==="changes" ? ["errors","unresolved","unowned","test_support"] :
    ["errors","unresolved","unowned","maintenance","drift","hotspot","test_gap","test_support"];
  const ignored = changedPaths(f.ignored || "");
  const controls = prompt("query","Filter paths",f.query,false) + facets(r,f) +
    choices("status","All signals",statuses.map(k=>[k,pretty(k)+" · "+(r.counts[k]||0)]),f) +
    choices("sort","Default order",[["risk","Gaps first"],["service","Service"],["owner","Owner"],["recent","Last commit"],["history","Most commits"],["path","Path"]],f) +
    (section==="changes" ? `<label>Changed since <input type="date" name="since" value="${esc(f.since)}"></label>` :
     preview ? "" : `<label>Function lines <input type="number" name="lines" min="1" value="${esc(f.lines || 60)}"></label>
       <label>Control blocks <input type="number" name="blocks" min="1" value="${esc(f.blocks || 10)}"></label>
       <input type="hidden" name="ignored" value="${esc(f.ignored||"")}">`);
  const rows = r.items.map(i=>`<div class="list"><div class="row"><div>${fileButton(i,i.path)}<small>${esc(i.service)} · ${owners(i)}</small></div>
    <div>${i.error ? badge("Parse error","bad") : ""} ${i.unresolved>i.compiler_gaps ? badge((i.unresolved-i.compiler_gaps)+" unresolved targets","warn") : ""} ${i.compiler_gaps ? badge(i.compiler_gaps+" compiler gaps","warn") : ""}
    ${testBadge(i)} ${i.commits ? badge(counted(i.commits,"commit")+" · "+i.last_change) : ""}
    ${i.hotspot ? badge("Hotspot","warn") : ""}${i.test_gap ? badge("No service tests found","warn") : ""}</div></div>
    ${i.findings.map(v=>`<div>${badge(v.kind,"warn")} ${fileButton(i,v.reason+" · L"+v.line,v.line)}</div>`).join("")}
    ${fileActions(i)}
    ${!preview && i.findings.length ? `<button class="link" data-ignore="${esc(i.path)}">Hide maintenance findings for this file</button>` : ""}</div>`).join("");
  const tiles = metrics.map(([name,n]) => name==="Test files"
    ? `<button class="tile" data-status="tests">${name} →<strong>${n}</strong></button>`
    : `<div class="tile">${name}<strong>${n}</strong></div>`).join("");
  const groups = c.groups.map(g=>`<button class="row list" data-area="${esc(g.service)}">${esc(g.service)} · ${esc(g.root)}
    <span>${g.code} code · ${g.unowned} unowned · ${g.tests} tests · ${g.errors} errors</span></button>`).join("");
  const dates = r.history_start ? " Earliest recorded date "+new Date(r.history_start*1000).toISOString().slice(0,10)+"." : "";
  return '<div class="metrics">'+tiles+'</div><details><summary>By service · '+(r.files-c.code)+' other inputs</summary>'+groups+"</details>" +
    (r.counts.test_support ? '<button class="link" data-status="test_support">Review Java test support files →</button>' : "") +
    reportTabs(titles,section) + panel(titles[section],
    (section==="changes" ? "" : "<p>Check functions at either threshold (defaults of 60 lines or 10 blocks), identical files with a function of at least five lines and private Python helpers without indexed callers. Dynamic calls can be missed. Hotspots meet a threshold and have at least two commits. Test gaps flag changed code in services with no indexed tests. Drift means different declared ranges, which may overlap.</p>") +
    "<p>Up to 200 recent non-merge commits per repository, 20 per file, ending at the indexed revision. Shallow clones may have less."+dates+" Signal counts cover "+r.files+" indexed files in this scope.</p>" +
    (ignored.length ? `<button data-ignore="">Restore hidden findings · ${ignored.length} files</button>` : "")+
    form("filter",controls,"Filter") + (rows || note(section==="changes" && !r.counts.history ? "No history available. Reindex a local Git checkout with commits." : "No matching signals. Clear filters or check file coverage.")) +
    pager(offset,r.next_offset,20), range(r,offset)+`<button class="link" data-section="${section}">Reset</button>`);
}

function peerLinks(peer) {
  return peer.links.map(l=>`<details><summary>${esc(nodeLabel(l.contract))}</summary>
    ${l.provider_candidates>1 ? note(counted(l.provider_candidates,"possible provider")+" in scope. Verify the destination.","warn") : ""}
    ${l.evidence.some(e=>e.ambiguous_implementation) ? note("Several handlers match the declared operation. Verify the implementation.","warn") : ""}
    ${l.evidence.map(e=>fileButton(e,relation(e.relation)+" · "+e.path+":"+e.line,e.line)+(e.quality?" "+esc(e.quality):"")).join(" ")}</details>`).join("");
}
function architecturePage(r, section, query, offset) {
  const tabs = reportTabs({architecture:"Connected groups",services:"Services",folders:"Folders",files:"Files",guide:"Onboarding guide"}, section);
  const controls = form("filter",prompt("query","Find a "+r.level,query,false),"Find");
  const unit = u => `<button data-unit="${esc(u.root || u.name)}">${esc(u.name)}${u.mutual ? " ↔" : ""}<small>${counted(u.links.length,"link")}</small></button>${peerLinks(u)}`;
  const lane = (title, neighbors, total) => `<div><h3>${title} · ${total}</h3>${neighbors.map(unit).join("") || "<p>None indexed</p>"}</div>`;
  const contracts = u => u.contracts.map(c => `<div class="list">${badge(relation(c.relation))} ${fileButton(c,c.target+" · "+c.path+":"+c.line,c.line)}</div>`).join("");
  const summary = u => `<strong>${esc(u.name)}</strong><small>${owners(u)}</small>
    <p>${counted(u.files,"file")} · ${counted(u.tests,"test file")}</p>${fileButton(u,u.path)}
    ${r.level==="file" ? "" : `<button class="link" data-folder="${esc(u.root)}">Browse files →</button>`}${fileActions(u)}`;
  const first = r.items[0];
  const intro = panel(section==="guide" ? "Workspace guide" : "Explore by "+r.level,
    controls + range(r,offset) + `<p>${r.total} matches · ${r.links} links · ${r.clusters} connected groups across the workspace</p>${esc(r.scope)} ${esc(r.api_evidence||"")}`,
    (query ? `<button class="link" data-section="${section}">Clear filter</button>` : "") + (section==="guide" ? `<button data-copy="${esc(r.markdown)}">Copy all matches as Markdown</button>` : ""));
  if (!first) return tabs + intro + empty();
  if (section==="guide") return tabs + intro + r.items.map(u => panel(u.name,
    `<p>${owners(u)} · ${counted(u.files,"file")} · ${counted(u.tests,"test file")}</p>Start with ${fileButton(u,u.path)}
    <p>Used by ${esc(u.dependents.map(v=>v.name).join(", ") || "no indexed services")} · Uses ${esc(u.dependencies.map(v=>v.name).join(", ") || "no indexed services")}</p>${contracts(u)}`)).join("") + pager(offset,r.next_offset,20);
  return tabs + intro + panel("Group "+first.cluster+" · "+first.cluster_size+" connected units",
    (r.cycle?.length ? note("Dependency cycle with "+r.cycle.map(u=>u.name).join(", "),"warn") : "")+
    `<div class="lanes">${lane("Used by",first.dependents,first.incoming)}<div class="focus-unit">${summary(first)}</div>
    ${lane("Uses",first.dependencies,first.outgoing)}</div>` + contracts(first),`<button class="link" data-section="${section}">All units →</button>`) +
    panel("Browse units",r.items.map(i => `<button class="list row" data-unit="${esc(i.root || i.name)}"><b>${esc(i.name)}</b>
      <span>Group ${i.cluster} · ${i.incoming} incoming · ${i.outgoing} outgoing →</span></button>`).join("") + pager(offset,r.next_offset,20));
}

function comparePage() {
  if (key==="shared") return note("Branch comparison reads a Git checkout in a local workspace. Select or add that workspace to compare commits.") +
    jump("repos","Manage workspaces");
  const options = Object.entries(info.checkouts || {}).filter(([,g]) => g.active && g.members[g.active].commit)
    .map(([id,g]) => `<option value="${esc(id)}">${esc(g.active === "." ? label(key) : g.active)} · ${esc(g.members[g.active].branch || "detached")}</option>`).join("");
  if (!options) return note("Add or reindex a local Git checkout with commits to compare revisions.") + jump("repos","Manage workspaces");
  return panel("Compare committed changes", `<p>Use local branch names, HEAD or full commit IDs. Both revisions are indexed separately. Uncommitted edits are excluded.</p>` +
    form("compare",`<select aria-label="Repository" name="repository">${options}</select>` +
    '<label>Base<input name="base" list="branches" placeholder="Branch or commit" required></label>' +
    '<label>Head<input name="head" list="branches" value="HEAD" required></label>' +
    '<datalist id="branches"></datalist><label><input type="checkbox" name="merge"> Compare head to merge base</label>',"Compare revisions") +
    '<button class="link" id="swap">Swap base and head</button>');
}

async function loadBranches() {
  const select = $("#compare select");
  const list = $("#branches");
  const repository = select.value;
  list.replaceChildren();
  try {
    const data = await api("branches",{repository});
    if (select.value === repository) list.innerHTML = data.branches.map(name => `<option value="${esc(name)}"></option>`).join("");
  } catch {
    // Auto-completion is optional. Submitting checks the current revision.
  }
}

function comparison(r) {
  const pinned = (side, path, line = 1) => {
    const ref = Object.values(r[side+"_revisions"])[0];
    return `<button class="link" data-pinned="${esc(ref)}" data-source-path="${esc(path)}" data-line="${line || 1}">${side} · ${esc(path)}:${line || 1}</button>`;
  };
  const evidence = (side, rows) => rows.map(e=>`<p>${pinned(side,e.path,e.line)} ${esc(e.reason || e.relation || "")} ${addPath(r.prefix+e.path)}</p>`).join("");
  const locations = path => ["base","head"].filter(side=>r.file_status[path] !== (side==="base" ? "added" : "deleted"))
    .map(side=>pinned(side,path)).join(" ");
  const checks = r.missing_compatibility_checks.map(p=>`<p>Missing compatibility check · ${locations(p)}</p>`).join("");
  const issues = [r.parse_errors.length && r.parse_errors.length+" files with parse errors across revisions",
    r.missing_compatibility_checks.length && r.missing_compatibility_checks.length+" missing compatibility checks"].filter(Boolean);
  const sha = obj => esc(Object.values(obj).map(s=>s.slice(0,10)).join(", "));
  return panel("Change review",`<p>${sha(r.base_revisions)} → ${sha(r.head_revisions)} · Suggested reviewers · ${esc(r.reviewers.join(", ") || "No owners found")}</p>
    ${issues.length ? note(issues.join(" · "),"warn") : ""}
    ${(r.route_moves || []).map(m => note("Moved " + m.route + " from " + m.before + " to " + m.after)).join("")}
    ${r.changed_parse_errors.length ? note("Unparsed changes · "+r.changed_parse_errors.join(", "),"bad") : ""}
    <p>${preview ? "" : '<button data-start-comparison>Start review from changed files</button>'}</p><p>Source opens a retained excerpt from the selected commit. Team review uses the current workspace index. Check for differences before sharing.</p>
    <details open><summary>${counted(r.changed.length,"changed indexed file")}</summary>${r.changed.map(p=>`<div class="list">${badge(r.file_status[p])} ${r.diff[p] ? esc("+"+r.diff[p].added+" / −"+r.diff[p].removed) : ""} ${locations(p)} ${addPath(r.prefix+p)}</div>`).join("")}</details>
    ${checks}
    ${r.external_checks.map(c=>`<p>${esc(c.tool)} · ${c.compatible ? "Compatible" : "Check compatibility"} ${locations(c.path)}</p>`).join("")}
    ${r.check_errors.length ? note("Compatibility check errors · "+r.check_errors.length,"warn") : ""}
    <h3>Potential contract changes · ${r.candidates.length}</h3>
    ${r.candidates.slice(0,100).map(c=>`<div class="list">${badge(c.category.replaceAll("_"," "),"warn")} ${esc(c.source)} → ${esc(c.target)}
      <small>${pinned(c.side,c.path,c.line)} ${addPath(r.prefix+c.path)}</small></div>`).join("")}
    <p>${esc(r.scope)}${r.candidates.length>100 ? " Showing the first 100 candidates." : ""}</p>
    ${r.head_context.map(h=>`<h4>Head context · ${esc(r.candidates[h.candidate_index].category.replaceAll("_"," "))}</h4>
      <p>${esc(h.scope)}${h.truncated?" First eight locations.":""}</p>${evidence("head",h.locations)}`).join("")}
    <div class="review-findings">${Object.entries(r.impact).map(([side,i]) => `<div><h3>${side==="base" ? "Base" : "Head"} impact</h3>
      <p>Changed services · ${esc(i.changed_services.join(", "))}</p>
      ${i.search_incomplete.length ? note(i.search_incomplete.join(", "),"warn") : ""}
      ${counted(i.totals.own_service_files,"local file")} · ${counted(i.totals.services,"other service")} · ${counted(i.totals.teams,"team")}
      ${i.groups.map(g=>`<div class="list">${esc(g.service)} · ${owners(g)}${evidence(side,g.evidence)}</div>`).join("")}
      ${evidence(side,i.own_service_evidence)}
      <h4>Suggested tests · ${i.tests?.candidates.length || 0}</h4>${evidence(side,i.tests?.candidates || [])}</div>`).join("")}</div>${exportPanel(r)}${more(r)}`);
}


function impactForm() {
  const demo = key === "demo";
  return panel("Choose a starting point", `
    <div class="impact-modes" role="group" aria-label="How to analyze impact">
      <button type="button" aria-pressed="true" aria-controls="impact-proposal" data-impact-mode="proposal">Describe a change</button>
      <button type="button" aria-pressed="false" aria-controls="impact-files" data-impact-mode="files">Check changed files</button>
    </div>
    <form id="impact-proposal" class="impact-form">
      <p>${preview ? "Change the sample order conditions to see which partner policies apply." :
        "Start with a business requirement to find matching capabilities and check partner policies."}</p>
      <label for="impact-requirement">Business requirement</label>
      ${!preview && !info.capabilities.length ? `<p>No capabilities declared. Check changed files below or add a line to <code>rules.contextvoyage.jsonl</code> and reindex.</p>
        <pre>{"source":"capability:order cancellation","relation":"implements","target":"route:POST /v1/orders/cancel"}</pre>` : ""}
      <datalist id="capabilities">${info.capabilities.map(c=>`<option value="${esc(impactNode(c))}">${esc(c)}</option>`).join("")}</datalist>
      <input list="capabilities" id="impact-requirement" name="requirement" required value="${demo ? "Allow partial order cancellation" : ""}">
      ${capabilityField("impact-capability")}
      <label for="impact-conditions">${preview ? "Order conditions" : "Conditions (optional)"}</label>
      <input id="impact-conditions" name="conditions" ${preview ? "" : 'aria-describedby="impact-conditions-hint"'}
        value="${demo ? "paid, before_dispatch" : ""}">
      ${preview ? "" : '<small id="impact-conditions-hint">Separate conditions with commas. Indexed examples · '+esc(info.conditions.join(", ") || "None found")+"</small>"}
      <label for="impact-remove">Proposed removal (optional)</label>
      <input name="retirement" id="impact-remove" placeholder="topic:order.cancelled" aria-describedby="removal-hint" maxlength="512">
      <small id="removal-hint">${preview ? "Select a sample contract to check its current callers." : "Use an exact route:, scoped-route:, topic: or field: identifier. The preview leaves the index unchanged."}</small>
      <button class="primary" type="submit">Analyze proposal</button>
    </form>
    <form id="impact-files" class="impact-form" hidden>
      <p>Find dependent services, owners and suggested tests from indexed file paths.</p>
      <label for="impact-paths">${preview ? "Sample changed files" : "Changed file paths"}</label>
      <textarea id="impact-paths" name="paths" rows="3" spellcheck="false" required
        ${preview ? "" : 'aria-describedby="impact-paths-hint"'}>${demo ? "orders/api.py" : ""}</textarea>
      ${preview ? "" : '<small id="impact-paths-hint">Enter up to 100 workspace-relative paths, one per line. The check uses the current index.</small>'}
      <div class="impact-actions">
        <button class="primary" type="submit">Analyze files</button>
        <button type="button" class="link" data-page="files">Browse indexed files →</button>
        ${preview ? "" : '<button type="button" id="use-basket">Use review selection</button>'}
        ${!preview && key !== "shared" && !demo ?
          '<button type="button" id="impact-changes">Use local changes</button> <button type="button" class="link" data-page="compare">Compare committed changes →</button>' : ""}
      </div>
    </form>
    ${preview ? "" : "<p>For provider-specific analysis or field changes, use the CLI or MCP tools. A blocked proposal conflicts with a declared policy. Confirm unknown support with the owner.</p>"}
    <p id="impact-status" role="status"></p>
    <p id="impact-error" role="alert"></p>`);
}

const editImpact = label => `<button class="link" type="button" data-impact-edit>${label}</button>`;
const impactNode = value => value.replace(/^(alias|capability|url|rule|team):/, "");
const impactCitations = facts => facts.length ? `<ul class="impact-citations">${facts.map(e => `<li>${citation(e)} ${addPath(e.path)}</li>`).join("")}</ul>` : "";

function removalImpact(preview) {
  const r = preview.impact;
  const status = {required_field:"Required field", review_consumers:"Review consumers", unknown:"Needs verification"};
  return `<section class="removal-impact">
    <h3>Proposed removal</h3>
    <div class="row"><code>${esc(preview.node)}</code>${badge(status[preview.status], preview.status === "required_field" ? "bad" : "warn")}</div>
    <p>${esc(preview.scope)}</p>
    ${preview.gaps.length ? note("Check · " + preview.gaps.map(g => g.replaceAll("_", " ")).join(" · "), "warn") : ""}
    ${preview.providers.length ? "<strong>Declarations</strong>" + impactCitations(preview.providers) : ""}
    ${preview.required_by.length ? "<strong>Required by</strong>" + impactCitations(preview.required_by) : ""}
    <strong>${counted(r.totals.services, "other service")} · ${counted(r.totals.own_service_files, "local file")}</strong>
    ${impactCitations(r.own_service_evidence)}
    ${r.groups.map(g => `<div class="list"><strong>${esc(g.service)}</strong> · ${owners(g)}${impactCitations(g.evidence)}</div>`).join("")}
    ${r.next_offset !== null ? "<p>Showing the first 50 services. Check further callers with impact_summary.</p>" : ""}
  </section>`;
}

function capabilityField(id) {
  const values = (info.capabilities || []).filter(c=>c.startsWith("capability:"));
  const control = preview
    ? `<select id="${id}" name="capability"><option value="">Match from wording</option>
        <option value="capability:partial order cancellation">Partial order cancellation</option></select>`
    : `<input id="${id}" list="${id}-ids" name="capability" placeholder="Match from wording" maxlength="512">
       <datalist id="${id}-ids">${values.map(c=>`<option value="${esc(c)}"></option>`).join("")}</datalist>`;
  return `<label for="${id}">Capability (optional)</label>${control}`;
}

function policyIntent(intent) {
  if (!intent) return "";
  const reason = {
    ambiguous:"More than one capability fits. Choose the one you intend to change.",
    negated:"The wording appears negative. Confirm the intended action before using a positive policy.",
    unconfirmed:"These matches are suggestions. Choose an exact capability to check a rule.",
    unmapped:"No visible capability matched. Check the rules and selected repositories.",
  };
  return intent.requires_confirmation ? note(reason[intent.status] || "Confirm the intended capability.", "warn") +
    (intent.candidates?.length ? '<p>Possible capabilities · '+esc(intent.candidates.join(", "))+'</p>' : "") :
    `<p><strong>Selected capability</strong> · ${esc(intent.capability)} · ${esc(intent.status)}</p>`;
}

function policyReason(system) {
  const messages = {missing_rule:"No matching rule. Confirm with the partner.", missing_conditions:"Missing conditions. Confirm the labels before applying this rule.", unverified:"Rule details unavailable."};
  return messages[system.reason] ? `<p>${messages[system.reason]}</p>` : "";
}

function policyRule(rule, fact, git=false) {
  const applies = rule.applicability==="conditions_met";
  const title = rule.applicability==="expired" ? "Expired policy" : !applies ? "Conditional policy" :
    rule.relation==="blocks" ? "Blocking policy" : "Support policy";
  const location = esc(rule.path)+":"+rule.line;
  return `<details class="impact-policy"><summary>${title} · ${location}</summary>
    <p>${esc(rule.reference || "No rule reference")} · ${esc(pretty(rule.applicability))}</p>
    <p>Conditions · ${esc(rule.conditions?.join(", ") || "None required")}
      ${rule.missing_conditions?.length ? " · Missing "+esc(rule.missing_conditions.join(", ")) : ""}
      · Expires ${esc(rule.expires || "unspecified")}</p>
    <p>${git ? "Check the selected Git side at " + location : citation(fact || rule)}
      ${fact && !git ? addPath(rule.path) : ""}</p>
    ${fact?.untrusted_excerpt ? "<pre>"+esc(fact.untrusted_excerpt)+"</pre>" : ""}</details>`;
}

function proposalImpact(r, edit = editImpact("Edit proposal")) {
  const outcome = {blocked: "Blocked", needs_confirmation: "Needs confirmation", review_required: "Review required"};
  const policy = {
    blocked: ["Blocked", "bad"], conflict: ["Conflicting policies", "bad"],
    unknown: ["Needs confirmation", "warn"], expired: ["Policy expired", "warn"], declared_support: ["Declared support", ""],
  };
  const systems = [...r.blockers, ...r.external_systems.filter(d => !r.blockers.some(b => b.endpoint === d.endpoint))]
    .map(d => {
      const proofs = d.rules.map(rule => policyRule(rule, r.evidence[rule.citation])).join("");
      const calls = r.evidence.filter(e => e.target === d.endpoint && e.relation.startsWith("calls_"));
      const owners = r.owners.filter(o => o.entity === d.endpoint).map(o => impactNode(o.owner));
      const rules = r.constraints.filter(c => c.endpoint === d.endpoint);
      return `<div class="list">
        <div class="row"><strong>${esc(impactNode(d.endpoint))}</strong>${badge(...policy[d.status])}</div>
        ${owners.length ? `<small>${esc(owners.join(", "))}</small>` : ""}
        ${rules.map(c => `<p>Recorded constraint: ${esc(impactNode(c.rule))} · ${citation(r.evidence[c.citation])} ${addPath(r.evidence[c.citation].path)}</p>`).join("")}
        ${policyReason(d)}${proofs}${impactCitations(calls.slice(0, 3))}
      </div>`;
    }).join("");
  const coverage = [
    r.truncated && "The dependency search reached an analysis limit.",
    r.coverage.native.parse_errors && "Some indexed files could not be parsed.",
    r.coverage.native.stale_repositories?.length && "Some repository snapshots are stale.",
  ].filter(Boolean);
  return panel("Proposal impact", policyIntent(r.intent) +
    (r.matches.length ? `<p><strong>Matched capability</strong> · ${esc(r.matches.map(impactNode).join(", "))}</p>` :
      note("No indexed capability matched this requirement. Try the name of a capability declared in this workspace.", "warn")) +
    (r.discovery?.length ? `<h3>Possible starting files</h3><p>Check these source matches before mapping the proposal. They establish no partner policy.</p>
      ${r.discovery.map(f=>`<div class="list">${citation(f)} ${addPath(f.path)}
        ${f.mapping_draft ? `<details><summary>Review a suggested route mapping</summary>
          <p>Confirm the service and route with its owner before adding this line to a .contextvoyage.jsonl file. Refresh after editing.</p>
          <pre>${esc(JSON.stringify(f.mapping_draft))}</pre></details>` : ""}</div>`).join("")}` : "") +
    (r.alternatives.length ? `<p><strong>Other matches</strong> · ${esc(r.alternatives.map(impactNode).join(", "))}</p>` : "") +
    `<p><strong>Conditions checked</strong> · ${esc(r.conditions.join(", ") || "None supplied")}</p>` +
    (coverage.length ? note(coverage.join(" "), "warn") : "") +
    (r.removal ? removalImpact(r.removal) : "") +
    (r.matches.length ? `<h3>External systems</h3>
      ${systems || "<p>No external endpoints were reached in this analysis.</p>"}` : "") +
    (r.owners.length ? `<h3>Ownership</h3>${r.owners.map(o=>`<p>${esc(impactNode(o.entity))} · ${esc(impactNode(o.owner))} ${citation(r.evidence[o.citation])}</p>`).join("")}` : "") +
    `<details><summary>Index coverage · ${r.coverage.native.parse_errors} parse errors · ${r.coverage.native.unresolved_targets} unresolved targets</summary>
    ${r.coverage.native.skipped ? skippedInputs(r.coverage.native.skipped) : ""}</details>` +
    (r.actions.length || r.review_tasks.length ? `<details open><summary>Review checklist</summary><ul>
      ${r.actions.map(action => `<li>${esc(action.replace(" for url:", " for "))}</li>`).join("")}
      ${r.review_tasks.map(t => `<li>${esc(t.action)}${impactCitations(t.citations.map(i => r.evidence[i]))}</li>`).join("")}</ul></details>` : "") +
    (r.evidence.length ? `<details><summary>Dependency evidence · ${r.evidence.length}</summary>
      ${edges(r.evidence)}</details>` : "") +
    "<p>Review the cited evidence before acting. The index can miss dependencies and policies.</p>" + more(r),
    `<div class="impact-actions">${badge(r.matches.length ? outcome[r.assessment] : "No matching capability",
      r.blockers.length ? "bad" : "warn")}${edit}</div>`);
}

const fileImpactPageSize = 10;

function outsideErrors(r) {
  return r.parse_errors.elsewhere && counted(r.parse_errors.elsewhere,"file") +
    " outside the reached services could not be parsed. Callers may be missing.";
}
function compilerWarning(r) {
  const analysis = r.analysis;
  if (!analysis) return "";
  const missing = [[".go","Go"],[".ts","TypeScript"],[".java","Java"],[".kt","Kotlin"]]
    .filter(([ext,name])=>info.readiness?.languages[name] && !analysis.enabled_compilers.includes(ext))
    .map(([,name])=>name);
  const notes = [];
  if (analysis.compiler_gaps) notes.push(counted(analysis.compiler_gaps, "unresolved compiler call") + " in the visible index.");
  if (missing.length && !r.totals.services) notes.push("No compiler coverage recorded for " + missing.join(", ") + ". Check for missed callers.");
  return notes.join(" ");
}
function fileImpact(r, paths, offset) {
  const known = paths.filter(path => !r.unknown_paths.includes(path));
  const coverageLabels = {
    depth_limit: "The dependency search reached its depth limit.",
    edge_limit: "The dependency search reached its link limit.",
    seed_limit: "Some starting points were omitted because the analysis limit was reached.",
    stale_repository: "A reached repository snapshot is stale.",
    uncertain_branch_head: "Branch head uncertain. Verify the provider ref and reconcile the hub.",
  };
  const gaps = [
    ...r.search_incomplete.filter(reason => reason !== "unknown_start").map(reason =>
      coverageLabels[reason] || reason.replaceAll("_", " ")),
    outsideErrors(r), compilerWarning(r),
    r.parse_errors.in_scope && counted(r.parse_errors.in_scope, "file") + " could not be parsed in the reached services.",
    ...unresolvedMessages(r),
  ].filter(Boolean);
  const missing = r.unknown_paths.length ? `<div class="notice warn">
    <strong>${known.length ? "Incomplete analysis" : "No files matched"}</strong>
    <p>The following paths are missing from this index or outside its scope.</p>
    <ul>${r.unknown_paths.map(path => `<li><code>${esc(path)}</code></li>`).join("")}</ul></div>` : "";
  const edit = editImpact("Edit changed files");
  if (!known.length) return panel("File impact", missing, edit);
  const groups = r.groups.map(g => `<div class="list">
    <strong>${esc(g.service)}</strong><small>${esc(g.owners.join(", ") || "No owner recorded")}</small>
    ${g.evidence.length ? `<ul class="impact-citations">${g.evidence.map(e => `<li>${citation(e)} ${addPath(e.path)} · ${esc(
      e.relation === "consumes" && e.target.startsWith("topic:") ? "Subscribes to " + e.target.slice(6) :
        e.relation.replaceAll("_", " "))}</li>`).join("")}</ul>` : ""}</div>`).join("");
  const step = (pos, title) => `<button type="button" data-impact-offset="${pos}">${title}</button>`;
  return panel("File impact", missing +
    (gaps.length ? `<div class="notice warn"><strong>Coverage gaps</strong>
      <ul>${gaps.map(gap => `<li>${esc(gap)}</li>`).join("")}</ul></div>` : "") + unindexedServices(r) +
    `<p><strong>Changed services</strong> · ${esc(r.changed_services.join(", ") || "None identified")}</p>
    <p><strong>Owners of changed files</strong> · ${esc(r.changed_owners.join(", ") || "None recorded")}</p>
    <details><summary>${counted(known.length, "indexed file")} checked</summary>
      <ul>${known.map(path => `<li>${fileButton({path}, path)} ${addPath(path)}</li>`).join("")}</ul></details>
    <h3>Downstream impact</h3>
    <p>${counted(r.totals.services, "other service")} · ${counted(r.totals.teams, "downstream team")}</p>
    ${groups || "<p>No downstream services were found in this index.</p>"}
    ${offset || r.next_offset != null ? `<div class="impact-actions">
      ${offset ? step(Math.max(0, offset - fileImpactPageSize), "← Previous services") : ""}
      <span>${offset + 1}–${offset + r.groups.length} of ${r.totals.services}</span>
      ${r.next_offset != null ? step(r.next_offset, "Next services →") : ""}</div>` : ""}
    ${r.totals.own_service_files ? `<details><summary>${counted(r.totals.own_service_files, "related file")} in changed services</summary>
      ${impactCitations(r.own_service_evidence)}</details>` : ""}
    ${testList(r.tests)}
    <p>Review the cited dependencies before acting. The index can miss callers.</p>` + more(r), edit);
}

function unresolvedMessages(r) {
  const {total, not_indexed: missing = []} = r.unresolved_calls;
  return [total && counted(total, "unresolved call") + " across the index",
    missing.length && counted(missing.length, "client target name") + " without an indexed service"].filter(Boolean);
}

function unindexedServices(r) {
  const missing = r.unresolved_calls.not_indexed || [];
  return missing.length ? `<details><summary>Client targets without an indexed service</summary><ul>` +
    missing.map(target => `<li>${esc(target.name)} · ${counted(target.calls, "call site")} · ` +
      Object.entries(target.callers).map(([root, sites]) => `${esc(root || "Workspace")} (${sites})`).join(", ") + "</li>").join("") +
    "</ul></details>" : "";
}

function setupImpact() {
  const token = serial;
  const modes = [...view.querySelectorAll("[data-impact-mode]")];
  const forms = modes.map(button => document.getElementById(button.getAttribute("aria-controls")));
  const results = $("#results"), status = $("#impact-status"), error = $("#impact-error");
  let active = 0, request = 0, paths;
  const reset = () => {
    request++;
    for (const form of forms) form.querySelector(".primary").disabled = false;
    status.textContent = error.textContent = "";
    results.replaceChildren();
  };
  modes.forEach((button, index) => button.onclick = () => {
    if (active === index) return;
    reset();
    modes[active].setAttribute("aria-pressed", "false");
    forms[active].hidden = true;
    active = index;
    button.setAttribute("aria-pressed", "true");
    forms[active].hidden = false;
  });
  async function run(action, args, show) {
    reset();
    const submit = forms[active].querySelector(".primary");
    const pending = request;
    const current = () => pending === request && token === serial;
    submit.disabled = true;
    status.textContent = "Analyzing impact…";
    try {
      const data = await api(action, args);
      if (!current()) return;
      results.innerHTML = show(data);
      const heading = results.querySelector("h2");
      heading.tabIndex = -1;
      heading.focus({preventScroll: true});
      results.scrollIntoView({block: "start"});
    } catch (err) {
      if (current()) error.textContent = err.message;
    } finally {
      if (current()) {
        submit.disabled = false;
        status.textContent = "";
      }
    }
  }
  const analyzeFiles = (offset = 0) => run("impact_summary", {paths, offset, limit: fileImpactPageSize},
    r => fileImpact(r, paths, offset));
  for (const form of forms) {
    form.addEventListener("input", reset);
    form.addEventListener("submit", e => {
      e.preventDefault();
      e.stopPropagation();
      const fields = form.elements;
      if (form.hidden || form.querySelector(".primary").disabled) return;
      if (fields.paths) {
        paths = changedPaths(fields.paths.value);
        if (!paths.length || paths.length > 100) {
          error.textContent = "Enter 1 to 100 unique workspace-relative paths.";
          fields.paths.focus();
          return;
        }
        analyzeFiles();
      } else {
        const requirement = fields.requirement.value.trim();
        if (!requirement) {
          error.textContent = "Enter a business requirement.";
          fields.requirement.focus();
          return;
        }
        const conditions = fields.conditions.value.split(",").map(condition => condition.trim()).filter(Boolean);
        const remove = fields.retirement.value.trim();
        const capability = fields.capability.value.trim();
        run("plan_business_change", {requirement, conditions, ...(capability ? {capability} : {}), ...(remove ? {remove} : {})}, proposalImpact);
      }
    });
  }
  results.addEventListener("click", e => {
    const button = e.target.closest("[data-impact-offset], [data-impact-edit]");
    if (!button) return;
    if ("impactEdit" in button.dataset) {
      forms[active].querySelector("input:not([readonly]), textarea, select").focus({preventScroll: true});
      forms[active].closest(".panel").scrollIntoView({block: "start"});
    } else analyzeFiles(Number(button.dataset.impactOffset));
  });
}

function impactBody(r, reviewedFile = null) {
  const onlySelf = r.tests?.candidates.length === 1 && r.tests.candidates[0].path === reviewedFile;
  const links = (facts) => facts.map((e) =>
    fileButton(e, e.path + ":" + e.line + " · " + relation(e.relation), e.line)).join(" ");
  const issues = [
    ...r.search_incomplete.map((s) => s.replaceAll("_", " ")),
    outsideErrors(r), compilerWarning(r),
    r.parse_errors.in_scope && r.parse_errors.in_scope + " parse errors in reached services",
    ...unresolvedMessages(r),
  ].filter(Boolean);
  const groups = r.groups.map((g) =>
    `<div class="list"><b>${esc(g.service)}</b> · ${owners(g)}<br>${links(g.evidence)}</div>`
  ).join("");
  return `${badge(counted(r.totals.own_service_files,"local file"))} ${badge(counted(r.totals.services,"other service"))} ${badge(counted(r.totals.teams,"team"))}
    ${issues.length ? note(issues.join(" · "), "warn") : ""}${unindexedServices(r)}
    <p>Visible candidates only. Missing links can hide dependencies.</p>
    ${previousContracts(r)}${links(r.own_service_evidence)}
    ${groups || "<p>No other services found on this page.</p>"}
    ${onlySelf ? "" : testList(r.tests)}`;
}

function reviewPage(data, offset, line) {
  const {file: f, impact: r, source, history} = data;
  const mcp = JSON.stringify({name: "impact_summary", arguments: {path: f.path, limit: 10, offset}});
  const step = (pos, text) => `<button data-file="${esc(f.path)}" data-digest="${esc(f.digest)}" data-line="${line}" data-start="${pos}">${text}</button>`;
  const commits = history.commits.map((c) =>
    `<p><code>${esc(c.commit.slice(0, 10))}</code> · ${esc(c.committed_at.slice(0, 10))} ${esc(c.untrusted_subject)}</p>`
  ).join("");
  return `<div class="file-review"><h2>${esc(f.path)}</h2>
    <p>${esc(f.service)} · ${owners(f)} ${f.owner_sites.map(e=>fileButton(e,e.path+":"+e.line,e.line)).join(" ")}</p>
    <div class="actions">${addPath(f.path)} <button data-copy="${esc(f.path)}">Copy path</button> ${editorLink(f.path,line)}</div>
    <p>Indexed snapshot. Refresh after editing to include changes.</p>
    ${f.error ? note(f.error, "bad") : ""}
    ${f.compiler_gaps ? note(f.compiler_gaps+" unresolved compiler calls. Inspect the compiler diagnostics before drawing conclusions.","warn") : ""}
    ${testDetails(f)}
    <div class="row"><h3>Change impact</h3><button data-draft-path="${esc(f.path)}">Review this change →</button></div>
    ${impactBody(r, f.path)}
    <div class="row">${offset ? step(offset - 10, "← Previous") : ""}${r.next_offset != null ? step(r.next_offset, "Next →") : ""}</div>
    <h3>Indexed source preview</h3>
    ${source ? `<form class="row" id="jump-line" data-path="${esc(f.path)}" data-digest="${esc(f.digest)}"><input aria-label="Line number" name="line" type="number" min="1" max="100000000" required value="${line}"><button>Go to line</button></form>` : ""}
    ${source ? numberedLines(source.untrusted_lines.slice(0,24), line, line) +
      '<div class="row source-pages">' +
      (line > 1 ? fileButton(f, "← Earlier lines", Math.max(1, line - 24)) : "") +
      (source.untrusted_lines.length > 24 ? fileButton(f, "Later lines →", line + 24) : "") + "</div>" +
      (source.clipped ? "<p>Long lines clipped at 400 characters.</p>" : "") :
      data.manifest_excerpt ? numberedLines([data.manifest_excerpt],line,line) +
        "<p>Indexed manifest citation · one untrusted line, limited to 400 characters.</p>" :
      "<p>Source was not retained for this file.</p>"}
    ${data.symbols.items.length ? "<h3>Declarations</h3>"+symbolRows(data.symbols)+(data.symbols.next_offset != null ? `<button data-symbols="${esc(f.path)}">Browse all declarations in this file →</button>` : "") : ""}
    ${data.companions.length ? "<h3>Often changed together · up to 5</h3>"+data.companions.map(c => fileButton(c,c.path+" · "+c.commits+" commits")).join(" ") : ""}
    <details><summary>Recent commits · ${history.commits.length}${history.truncated?"+":""}</summary>
      ${commits || "<p>No history in this snapshot. Reindex a local Git checkout to refresh history.</p>"}</details>
    ${preview ? "" : `<h3>Repeat this analysis</h3>
    <div class="row"><button data-copy="${esc(data.cli)}">Copy CLI command</button>
    <button data-copy="${esc(mcp)}">Copy MCP call parameters</button></div>`}
    ${more(r)}</div>`;
}

function catalogPage(data,f,offset) {
  const items = data.items.map(s =>
    `<button class="list row" data-service="${esc(s.root)}">
      <span><b>${esc(s.service)}</b> ${badge(s.identity)}<br>${esc(s.root || "Project root")} · ${s.files} files · ${s.code} code · ${s.tests} tests · ${s.unowned} unowned code · ${s.errors} errors
      <small>${esc([...(s.metadata.hosts||[]),s.metadata.kafka_cluster,s.metadata.environment,s.metadata.database].filter(Boolean).join(" · "))}</small></span>
      <span>${owners(s)} →</span></button>`
  ).join("");
  const conflicts = Object.entries(info.readiness.conflicts).map(([name,roots])=>
    note("Ambiguous service "+name+" · "+roots.map(r=>r||"Project root").join(", "),"warn")).join("");
  const sample = JSON.stringify({services:[{name:"orders",path:"apps/orders",owner:"team:shop/orders",hosts:["orders.internal"]}]},null,2);
  return panel("Service catalog", conflicts +
    '<details><summary>Define components and owners</summary><p>Adapt this contextvoyage.services.json at the project root. Choose unique names and relative paths, then refresh.</p>' +
    '<pre>'+esc(sample)+'</pre><button data-copy="'+esc(sample)+'">Copy registry example</button></details>' +
    form("filter",prompt("query","Filter services",f.query,false)+choices("status","All ownership statuses",[["unowned","Unowned code"]],f)+choices("sort","By name",[["risk","Most errors and ownership gaps"]],f),"Filter") +
    (items || empty()) + pager(offset,data.next_offset,50),range(data,offset)+jump("services","Reset"));
}

function mapPage(data, offset) {
  const r = data.impact;
  const lane = (title, peers) => `<div><h3>${title} · ${peers.length}</h3>` +
    (peers.map(s=>`<button class="list" data-service="${esc(s.root)}"><b>${esc(s.service)}</b> ${s.mutual?"↔":""}</button>${peerLinks(s)}`).join("") || "<p>No indexed peers. Check coverage before ruling out a dependency.</p>") + "</div>";
  const map = `<div class="service-map">${lane("Depends on this service", data.dependents)}
    <strong>→ ${esc(data.name)} →</strong>${lane("This service uses", data.dependencies)}</div>`;
  const issues = [
    ...r.search_incomplete.map((v) => v.replaceAll("_", " ")),
    outsideErrors(r), compilerWarning(r),
    r.parse_errors.in_scope && r.parse_errors.in_scope + " parse errors in reached services",
    ...unresolvedMessages(r),
    r.omitted_seeds && r.omitted_seeds + " starting nodes omitted",
  ].filter(Boolean);
  const rows = r.groups.map((g) =>
    `<div class="list"><button class="link" data-service="${esc(g.root)}">${esc(g.service)} →</button>
    ${owners(g)}
    <p>${g.files} files · ${g.hops} graph steps · ${esc(g.relations.map(relation).join(", "))}</p>` +
    g.evidence.map((f) => fileButton(f, f.path + ":" + f.line, f.line)).join(" ") + "</div>"
  ).join("");
  const local = r.own_service_evidence.map((f) =>
    fileButton(f, f.path + ":" + f.line + " · " + f.relation, f.line)
  ).join(" ");
  return panel("Service dependencies", map + (data.external.length ? "<h3>URL destinations</h3>"+data.external.map(e=>fileButton(e,nodeLabel(e.target),e.line)).join(" ") : "") +
    "<p>Direct contract and code links can differ from the downstream file traversal below. Arrows point from caller to provider. Select a service to explore its connections.</p>" +
    fileActions({path:data.entry}) + "<small>Suggested starting file · "+esc(data.entry)+"</small><br>" +
    `<button data-folder="${esc(data.root)}">Browse ${esc(data.root || "workspace")} files →</button>`, backToList("Catalog")) +
    panel("Impact coverage", "<p>Traversal covers visible indexed links. New or excluded files may be missing.</p>" +
      (issues.length ? note(issues.join(" · "), "warn") : "") + unindexedServices(r) +
      (local ? `<p>Within this service · ${r.totals.own_service_files} files</p>${local}` : "") +
      `<p>${r.totals.services} other services · ${r.totals.teams} teams · ${r.totals.files} external files</p>` +
      (rows || "<p>No dependent services found. Missing links can hide dependencies.</p>") +
      pager(offset, r.next_offset, 50) + more(r),
      badge(!r.complete ? "Partial traversal" : issues.length ? "Limited evidence" : "Visible links checked", issues.length ? "warn" : ""));
}

function packagesPage(data, f, offset) {
  if (data.usage) {
    const versions = Object.entries(data.services_by_version).map(([v,n]) =>
      `<div class="list row"><b>${esc(v)}</b>${badge(counted(n,"service"))}</div>`).join("");
    const rows = data.usage.map(u =>
      `<div class="list"><div class="row"><span><b>${esc(u.service)}</b> · ${owners(u)}<br>${fileButton(u,u.path+":"+u.line,u.line)}</span>
      ${badge(u.version || "Unspecified")}<button class="link" data-filter="${esc(u.path)}">Graph →</button></div>${fileActions(u)}</div>`).join("");
    const providers = data.provided_by.map(path=>fileButton({path},path)).join(" ");
    return panel(data.package,versions+"<p>"+esc(data.scope)+"</p>"+(providers?"<p>Internal providers · first five</p>"+providers:""),backToList("Inventory"))+
      panel("Declarations",(rows || note("No declarations found in this selection.")) + pager(offset,data.next_offset,50),range({...data,items:data.usage},offset)) + exportPanel(data.usage);
  }
  const noInventory = !data.manifests.length && !data.total && !data.services.length;
  const controls = prompt("query","Filter packages",f.query,false) +
    choices("ecosystem","All ecosystems",["npm","maven","pypi","gomod"],f)+
    choices("service","All consumers",data.services,f) + prompt("version","Version contains",f.version,false) +
    choices("status","All declarations",[["multiple","Multiple ranges"],["unknown","Unspecified"],["internal","Internal providers"]],f);
  const providers = Object.entries(data.internal).map(([k,paths])=>
    `<div class="list">${esc(k)} · ${paths.map(path=>fileButton({path},path)).join(" ")}</div>`).join("");
  return panel("Package inventory",(noInventory ? "" : form("filter",controls,"Filter"))+
    `<p>Direct dependencies across ${selectedTeam() ? "consumers in the selected team" : "all consumers"}. Different ranges may overlap. Unspecified means no readable range was indexed.</p>`+
    `<details><summary>${data.manifests.length} supported manifests · ${data.manifests.filter(m=>m.error).length} errors</summary>
    <p>Include package.json, pyproject.toml, requirements.txt, go.mod, build.gradle, build.gradle.kts or libs.versions.toml and run <code>contextvoyage refresh</code>.</p>
    ${data.manifests.map(m=>fileButton(m,m.path+(m.error?" · parse error":""))).join(" ")}</details>`+
    (providers?"<details><summary>Internal packages</summary>"+providers+"</details>":"")+
    (data.items.map(row=>`<button class="list row" data-package="${esc(row.name)}"><span>${esc(row.name)}
      <small>${counted(row.service_count,"service")} · ${counted(row.owners.length,"owner")}${row.multiple?" · Compare ranges":""}${row.providers.length?" · Internal":""}</small></span>
      <span>${row.versions.map(v=>badge(v||"Unspecified")).join(" ")} →</span></button>`).join("") ||
      note(noInventory ? "No supported manifests indexed for this scope. Check the team assignment and included files." :
        data.manifests.some(m=>m.error) ? "No matching direct declarations. Check manifest parse errors above." :
        Object.values(f).some(Boolean) ? "No matching direct declarations. Reset the filters to see all declarations." :
        "No direct declarations found in the indexed manifests.")) +
    pager(offset,data.next_offset,50),range(data,offset)+(noInventory ? "" : jump("packages","Reset")))+(data.items.length ? exportPanel(data.items) : "")+
    panel("Compare local inventory",`<p>Load npm package-lock v2/v3, CycloneDX JSON or one OSV advisory. This tab only. Matches use package names, without version or vulnerability evaluation.</p>
    <label>Local JSON (up to 10 MB) <input type="file" id="compare-inventory" accept=".json"></label><div id="inventory-result" role="status"></div>`);
}
async function compareInventory(input) {
  const output = $("#inventory-result"), file = input.files[0];
  if (!file) return;
  try {
    if (file.size>10000000) throw Error("Choose a JSON file under 10 MB.");
    const data = JSON.parse(await file.text());
    let rows, kind;
    if (data.bomFormat==="CycloneDX" && Array.isArray(data.components)) {
      kind = "Top-level SBOM components";
      rows = data.components.map(c=>[c.name,c.version]);
    } else if ([2,3].includes(data.lockfileVersion) && data.packages) {
      kind = "Lock entries including transitive dependencies";
      rows = Object.entries(data.packages).filter(([p])=>p.includes("node_modules/"))
        .map(([p,c])=>[c.name || p.split("node_modules/").pop(),c.version]);
    } else if (typeof data.id==="string" && Array.isArray(data.affected)) {
      kind = "Advisory "+data.id+" · candidate names only";
      rows = data.affected.map(c=>[c.package?.name,c.package?.ecosystem]);
    } else throw Error("Expected a package-lock, CycloneDX or OSV JSON document.");
    rows = rows.filter(([name])=>typeof name==="string" && name);
    output.innerHTML = `<h3>${esc(kind)} · ${rows.length}</h3><p>Select a name to search direct declarations.</p><div id="inventory-rows"></div>`;
    const list = output.querySelector("#inventory-rows");
    function draw(start) {
      list.innerHTML = rows.slice(start,start+50).map(([name,v])=>`<button class="list row" data-dependency="${esc(name)}">${esc(name)} ${badge(v||"Unspecified")}</button>`).join("") +
        `<p>${start+1}–${Math.min(rows.length,start+50)} of ${rows.length}</p>` +
        (start ? '<button data-step="-50">Previous</button>' : "")+(start+50<rows.length ? '<button data-step="50">Next</button>' : "");
      list.onclick = e=>{if (e.target.dataset.step) draw(start+Number(e.target.dataset.step));};
    }
    if (rows.length) draw(0);
  } catch (err) {
    output.textContent = err instanceof SyntaxError ? "Invalid JSON. Check the export." : err.message;
  }
}

async function organization(token) {
  const [sync,review,directoryData,dependencies,links] = await Promise.allSettled([
    api("freshness"), info.governance && api("governance_status"),
    info.directory && api("organization",{method:"directory"}),
    info.directory && api("dependency_map",{level:"team",limit:1}),
    api("browse",{view:"links",filters:{}})
  ]);
  if (token!==serial) return "";
  const hub = sync.value || {repositories:[]};
  const attention = hub.repositories.filter(r => r.status !== "indexed");
  const metrics = !sync.value ? [] : [
    ["freshness", "Repositories in graph", hub.repositories.length],
    ["freshness", "Sync issues", attention.length, "issues"],
  ];
  let release = "";
  if (info.governance) {
    try {
      const policy = review.value;
      if (!policy) throw review.reason;
      const pending = new Set(policy.pending);
      const remaining = pending.size;
      const total = policy.registry.length;
      metrics.push(["review", "Evidence recorded", total - remaining, "recorded"], ["review", "Awaiting review", remaining, "pending"]);
      const stages = policy.registry.filter(r=>pending.has(r.name)).slice(0,5).map(r => `<div class="list row">
        <b>${esc(r.name)}</b><small>${esc(r.domain)} · ${esc(r.owner)}</small>
        ${badge("Last stage · "+r.stage)}
        ${badge("Verification required","warn")}</div>`).join("");
      release = panel("Release readiness · Policy " + policy.version,
        `<p>${total - remaining} of ${total} repositories verified · ${esc(policy.report.paths.join(", "))}</p>
         <progress aria-label="Verified repositories" max="${total || 1}" value="${total - remaining}"></progress>` +
        (policy.gaps.length ? note(policy.gaps.map(g => g.replaceAll("_"," ")).join(" · "), "warn") : "") +
        (remaining>5 ? "<p>First 5 of "+remaining+" awaiting verification</p>" : "") +
        stages + jump("review","Inspect release evidence"),
        badge(policy.decision.toUpperCase(),policy.decision === "pass" ? "good" : "bad"));
    } catch {
      release = note("Release policy unavailable. Check the registered plan and graph before proceeding.", "warn");
    }
  } else {
    release = panel("Release readiness", "<p>Compare the synchronized graph with the revisions expected by service owners.</p>" +
      jump("review", "Check expected revisions"));
  }
  const cards = metrics.map(([id,title,n,subset=""]) =>
    `<button class="tile" data-subset="${subset}" data-page="${id}">${title}<strong>${n}</strong><span>${icon(id)}</span></button>`).join("");
  let directory = "";
  if (directoryData.status==="rejected") directory = note("Directory unavailable. Check Teams & repositories.","warn");
  if (directoryData.value) {
    const data = directoryData.value;
    const c = data.counts;
    const map = dependencies.value;
    directory = panel(data.settings?.name || "Set up ContextVoyage Enterprise",
      (!data.settings ? "<p>Create your organization, onboard teams and assign repositories. Index their code to trace dependencies across teams.</p>" :
        `<p>${counted(c.teams,"team")} · ${c.indexed} of ${c.registered} registered repositories have a snapshot</p>` +
        DirectoryUI.healthLinks(c,true) +
        (!map ? note("Dependency map unavailable.","warn") : `<p>${map.counts.services} services · ${map.total}${map.truncated?"+":""} cross-team links · ${map.counts.unresolved} unresolved targets</p>`)) +
      '<div class="actions">' + jump("map","Trace dependencies") + jump("services","View services") + '</div>',
      `<button class="primary" data-page="directory">${data.settings ? "Teams & repositories" : "Start setup"}</button>`);
    if (!data.settings || (!c.registered && !c.unregistered && !hub.repositories.length && !info.governance && sync.value))
      return directory;
  }
  const synchronized = ["hub","replica"].includes(hub.mode);
  const update = synchronized ? (hub.sequence!=null ? "Sequence "+esc(hub.sequence)+" · " : "")+
    "Last sync "+localTime(hub.synced) : "Last graph update "+localTime(hub.refreshed);
  return directory + (cards ? `<div class="metrics">${cards}</div>` : "") +
    (!sync.value ? note("Publication status unavailable. Check Hub & freshness.","warn") : panel(synchronized ? "Deployment · " + (hub.environment || "Latest publications") : "Graph snapshot",
      `<p>${update}</p>` +
      (info.directory ? "<p>Graph counts cover publications and indexed repositories. Check the directory for missing snapshots and worker jobs.</p>" : "") +
      (attention.length>5 ? "<p>First 5 of "+attention.length+" sync issues</p>" : "") +
      attention.slice(0,5).map(r => `<div class="list row"><b>${esc(r.name)}</b>${badge(r.status,"warn")}</div>`).join("") +
      jump("services","Service owners") + jump("architecture","Cross-service dependencies"),
      jump("freshness","Publication details"))) + release +
    panel("Graph preview", !links.value ? note("Graph preview unavailable.","warn") : graph(links.value.items, false, Object.values(info.counts).reduce((a,b)=>a+b,0)), jump("links","Explore graph"));
}

function operatorReview(data) {
  const pending = new Set(data.pending);
  const pub = data.report.publication;
  const publications = new Map(pub.repositories.map(r => [r.repository,r]));
  const rows = data.registry.map(r => {
    const publication = publications.get(r.name);
    const state = publication?.status || "missing";
    return `<div class="list" data-pending="${pending.has(r.name)}">
      <div class="row"><b>${esc(r.name)}</b>${badge(state.replaceAll("_"," "),publication && !publicationIssue(publication)?"good":"warn")}</div>
      ${preview && state==="pending" ? `<p>Expected <code>${esc(publication.expected.slice(0,12))}</code> · Indexed <code>${esc(publication.actual.slice(0,12))}</code></p>
        <p>The index is behind the release plan. Check the owner’s migration decision separately.</p>${jump("freshness","Check publication")}` : ""}
      ${state==="matched" && publicationIssue(publication) ? DirectoryUI.healthDetails(publication.analysis) : ""}
      <small>${esc(r.domain)} · ${esc(r.owner)} · Last stage · ${esc(r.stage)}${r.at ? " · "+localTime(r.at) : ""}</small>
      ${pending.has(r.name) ? badge("Verification required","warn") : badge("Evidence recorded","good")}</div>`;
  }).join("");
  return panel("Active release · Policy " + data.version,
    `<p>${esc(pub.environment || "Default environment")} · ${esc(data.base.slice(0,12))} → ${esc(data.head.slice(0,12))} · Sequence ${esc(pub.sequence)}</p>
    <p>${esc(data.report.paths.join(", "))}</p>
    ${data.gaps.length ? note(data.gaps.map(g=>g.replaceAll("_"," ")).join(" · "),"warn") : note("Policy checks passed. Confirm independent test results and release approval.")}
    <div class="row"><label><input id="onlyPending" type="checkbox"> Awaiting verification (${pending.size})</label>
    <label><input id="onlyRecorded" type="checkbox"> Evidence recorded (${data.registry.length-pending.size})</label>
    <span id="review-count" role="status"></span>
    <button id="reload-policy">Reload policy</button></div>
    <div class="publication-list">${rows}</div>` +
    more(data),badge(data.decision.toUpperCase(),data.decision==="pass"?"good":"bad"));
}

// Refresh only the active policy. The independent plan, draft and migration notes
// below it may contain edits the user has not downloaded yet.
async function loadActivePolicy(target) {
  const restoreFocus = target.contains(document.activeElement);
  target.innerHTML = '<p role="status">Reading release policy…</p>';
  try {
    const policy = await api("governance_status");
    if (!target.isConnected) return;
    target.innerHTML = operatorReview(policy);
    const pending = $("#onlyPending"), recorded = $("#onlyRecorded");
    pending.checked = currentFilter.subset==="pending";
    recorded.checked = currentFilter.subset==="recorded";
    function applyReview() {
      currentFilter = {subset:pending.checked ? "pending" : recorded.checked ? "recorded" : ""};
      filterRows("[data-pending]","#review-count",row=>row.dataset.pending==="true" ? !recorded.checked : !pending.checked);
    }
    pending.onchange = ()=>{ recorded.checked=false; applyReview(); };
    recorded.onchange = ()=>{ pending.checked=false; applyReview(); };
    applyReview();
  } catch {
    if (!target.isConnected) return;
    target.innerHTML = panel("Active release unavailable",
      note("Check the registered plan and graph. Checking a separate plan below does not verify the active release.","warn"),
      '<button id="reload-policy">Retry policy</button>');
  }
  const reload = target.querySelector("#reload-policy");
  reload.onclick = ()=>loadActivePolicy(target);
  if (restoreFocus) reload.focus({preventScroll:true});
}

function filterRows(selector,output,keep) {
  const rows = [...view.querySelectorAll(selector)];
  let count = 0;
  for (const row of rows) {
    row.hidden = !keep(row);
    if (!row.hidden) count++;
  }
  $(output).textContent = count ? `Showing ${count} of ${rows.length}` : `No matches in ${rows.length} records`;
}
function localTime(stamp) {
  return stamp && Number.isFinite(Date.parse(stamp))
    ? esc(new Date(stamp).toLocaleString(undefined,{timeZoneName:"short"})) : "Unavailable";
}
function freshnessPage(data) {
  const time = localTime;
  const hub = ["hub","replica"].includes(data.mode);
  const localGraph = !hub && info.enterprise;
  const age = (Date.now()-Date.parse(data.synced))/60000;
  const elapsed = !Number.isFinite(age) ? "unknown" : age<0 ? "future timestamp" : age>=1440 ? Math.floor(age/1440)+" days" : Math.floor(age)+" minutes";
  const statuses = new Map();
  for (const row of data.repositories) statuses.set(row.status,(statuses.get(row.status)||0)+1);
  const rows = data.repositories.map((r) =>
    `<div class="list" data-freshness="${esc(r.status)}"><div class="row"><b>${esc(r.name)}</b>${badge(r.status, r.status === "indexed" ? (hub?"good":"") : "bad")}</div>
      <p>${r.published ? (hub ? "Published " : "Indexed ")+time(r.published) : "Timestamp not recorded"} · ${esc([r.branch,r.revision].filter(Boolean).join(" · ") || (hub ? "No applied revision" : "No indexed commit"))}</p>
      ${info.enterprise && r.revision ? DirectoryUI.healthDetails(r.analysis) : ""}
      ${r.uncertain ? note("Branch head uncertain. Check the provider ref and reconcile the hub before relying on this snapshot.","warn") : ""}
      ${(r.heads||[]).map(hd=>`<p>${esc(hd.provider)} · ${esc(hd.branch||"unknown branch")} · ${hd.uncertain?"Unverified":"Expected"} <code>${esc(hd.candidates.join(", "))}</code></p>`).join("")}
      ${r.target && !r.uncertain ? "<p>Waiting for " + esc(r.target) + "</p>" : ""}
      ${r.error ? note(r.error, "warn") : ""}</div>`).join("");
  const gaps = data.repositories.filter((r) => r.status !== "indexed").length;
  return panel(data.mode==="replica" ? "Replica synchronization" : hub ? "Hub synchronization" : "Index status",
    (hub ? `<p>Environment · ${esc(data.environment || "Latest publications")}${data.sequence==null ? "" : " · Sequence "+esc(data.sequence)}</p>
      <p>Last successful sync · ${time(data.synced)} · ${preview ? "Fixed sample snapshot" : "Sync age "+elapsed}</p>` :
      localGraph ? "<p>Revisions reflect the last completed index. Check the directory for queued jobs and missing repositories.</p>" +
        '<button data-page="directory" data-directory-tab="jobs">Check indexing</button>' :
      "<p>Indexed means captured at refresh time. It does not check subsequent edits. Build a Team review to verify selected local files.</p>"+jump("review","Check selected files")) +
    `<p>Last graph update · ${time(data.refreshed)} · Checked ${esc(new Date().toLocaleString(undefined,{timeZoneName:"short"}))}</p>` +
    (preview ? "<p>Read-only sample from the staging release.</p>" : localGraph ? "" : key === "shared" ? "<p>Read-only snapshot. Reload to see the latest local sync.</p>" :
      "<p>To inspect a synchronized graph, start the dashboard with <code>contextvoyage web --graph /path/to/graph.sqlite</code>.</p>"),
    '<button data-page="freshness">Reload status</button>') +
    panel("Repository freshness", (hub ? "<p>Pending awaits publication. Rejected requires a corrected publication. Stale means the applied revision is behind.</p>" : "") +
      '<label>Repository status <select id="fresh-filter"><option value="">All statuses</option>'+
      `<option value="issues">Sync issues (${gaps})</option>` +
      [...statuses].map(([s,n])=>`<option value="${esc(s)}">${esc(s)} (${n})</option>`).join("")+'</select></label> <span id="fresh-count" role="status"></span>' + (rows || (info.enterprise ? "<p>No graph records in this scope. Check repository assignments and indexing.</p>" :
        "<p>No Git repository records in this index. See Overview for indexed folders.</p>")) +
      (info.enterprise || key === "shared" ? jump("services","Inspect services") : jump("repos","Manage and reindex workspaces")),
      badge(data.repositories.length + (data.repositories.length===1 ? " repository" : " repositories")) + (!data.repositories.length ? "" : gaps ? badge(gaps+" need attention","bad") : badge(hub?"No flagged revisions":"Snapshot only")));
}

const dbRoles = {
  defines_column:"Definition", model_type:"Model type", primary_key:"Primary key", foreign_key:"Foreign key",
  unique_key:"Unique key", not_null:"Not null", indexes_column:"Index",
  references_column:"Foreign key link", maps_column:"Property", inferred_column:"Inferred property",
  schema_read:"Inferred read", schema_filter:"Inferred filter", schema_join:"Inferred join", schema_property:"Inferred property",
  binds_column:"Parameter", reads_column:"Read", writes_column:"Write", filters_column:"Filter",
  joins_column:"Join", reads_all_columns:"Wildcard read", positional_insert:"Positional insert",
  uncertain_columns:"Unresolved SQL", drops_column:"Drop", alters_column:"Alter",
  renames_column:"Rename from", renamed_column:"Rename to",
};

function databasePage(data, query) {
  const {table,column,items,total,offset,next_offset:next} = data;
  const tableButton = (id, label) =>
    `<button class="link" data-db-table="${esc(id)}">${esc(label)}</button>`;
  const columnButton = (id,name,label) =>
    `<button class="link" data-db-table="${esc(id)}" data-db-column="${esc(name)}">${esc(label)}</button>`;
  const crumbs = table ? `<div class="db-path">${tableButton("","All tables")} <span>/</span>
    ${column ? tableButton(table,table.slice(6))+" / <strong>"+esc(column)+"</strong>" : esc(table.slice(6))}</div>` : "";
  const range = next != null || offset ? `${offset+1}–${offset+items.length} of ${total}` : total;
  const scope = (data.parse_errors ? note(counted(data.parse_errors,"file")+" with errors in this index. Check Repository health for missing evidence.","warn") : "") +
    `<p class="db-scope">${esc(data.scope)}</p>`;
  if (column) {
    const messages = {
      column_level_usage:"No exact column evidence was found. Verify the identifier and source coverage.",
      column_definition_missing:"No definition in this scope. Check migrations and database settings.",
      multiple_column_definitions:"Several definitions were found. Check the deployed migration order.",
      verify_naming_conventions:"Check inferred property names against the configured naming strategy.",
      check_inferred_table:"An unqualified field matched one joined table in the indexed definitions. Verify the deployed schema.",
      verify_migration_order:"Check the deployed order of these migrations."
    };
    const sites = possible => items.filter(row=>row.possible===possible).map(row=>
      `<li class="db-site" data-db-role="${esc(row.relation)}">
        <div>${badge(dbRoles[row.relation] || pretty(row.relation), possible?"warn":row.relation==="writes_column"?"good":"")}</div>
        <div><code>${esc(row.detail)}</code> ${citation(row)}
          ${row.mapper_method ? "<br>Mapper interface · "+citation(row.mapper_method) : ""}</div>
        <small>${esc(row.service)} · ${owners(row)}</small></li>`).join("");
    const exact = sites(false), possible = sites(true);
    return crumbs + panel("Column impact",
      `<div class="row db-actions"><code class="db-id">${esc(data.node).replaceAll(".",".<wbr>")}</code>
       ${data.exact ? `<button data-node-impact="${esc(data.node)}">Affected services</button>
          <button data-node="${esc(data.node)}">View graph links</button>` : ""}</div>
       <p>${counted(data.exact,"named fact")} · ${counted(data.possible,"possible use")} · ${range} shown</p>` +
      data.gaps.filter(g=>messages[g]).map(g=>note(messages[g],"warn")).join("") +
      (exact ? `<ul class="db-sites">${exact}</ul>` : "") +
      (possible ? `<h3>Possible uses</h3><p>Check these statements manually. They do not identify this column explicitly.</p>
       <ul class="db-sites">${possible}</ul>` : "") + pager(offset,next,25) + scope);
  }
  const title = table ? "Columns" : "Database tables";
  const search = `<form id="database-search" class="row"><input name="query" type="search" maxlength="250"
    aria-label="Search database" placeholder="Table, column, property or file" value="${esc(query)}">
    <button class="primary">Search</button>${query ? tableButton(table||"","Clear search") : ""}</form>`;
  const serviceNames = row => esc(row.services.join(", ")) +
    (row.service_count>row.services.length ? " and "+(row.service_count-row.services.length)+" more" : "");
  const badges = (c,keys) => keys.filter(k=>c[k]).map(k=>badge(dbRoles[k])).join(" ");
  const rows = items.map(row=>{
    const c = row.counts;
    if (!table) {
      const local=row.database.startsWith("~");
      return `<li class="db-entry"><div>${tableButton(row.table,row.name)}
        <small>${local ? "Service scope · "+esc(row.database.slice(1)||"root") : "Database · "+esc(row.database)}</small></div>
        <div><strong>${row.columns}</strong> ${row.columns===1?"column":"columns"} <small>${serviceNames(row)}</small></div>
        <div>${c.defines_table ? badge("Declared") : badge("Referenced")}
        ${c.maps_table ? badge("Mapped") : ""} ${c.reads_table ? badge("Read") : ""} ${c.writes_table ? badge("Write","good") : ""}</div></li>`;
    }
    const related = (ids,verb) => ids.map(id=>{
      const dot=id.lastIndexOf(".");
      return `<small>${verb} ${columnButton("table:"+id.slice(7,dot),id.slice(dot+1),id.slice(7))}</small>`;
    }).join("");
    const reads=(c.reads_column||0)+(c.filters_column||0)+(c.joins_column||0)+(c.schema_read||0)+(c.schema_filter||0)+(c.schema_join||0);
    const metrics = [[reads,"read"],[c.writes_column,"write"],[(c.maps_column||0)+(c.inferred_column||0)+(c.schema_property||0),"mapping"]]
      .filter(([n])=>n).map(([n,s])=>n+" "+s+(n===1?"":"s")).join(" · ");
    return `<li class="db-entry"><div>${columnButton(table,row.column,row.column)}
      <small>${esc(row.types.join(" / ") || (row.model_types?.length ? "Model · "+row.model_types.join(" / ") : "Type unknown"))}</small></div>
      <div>${badges(c,["primary_key","foreign_key","unique_key","not_null","indexes_column","drops_column","alters_column","renames_column","renamed_column"])}
      ${related(row.references,"References")}${related(row.referenced_by,"Referenced by")}
      <small>${esc(row.properties.join(", "))}${row.sampled?" · Sample":""}</small></div>
      <div>${esc(metrics || "Inspect evidence")}<small>${serviceNames(row)}</small></div></li>`;
  }).join("");
  const citations = data.table_evidence?.length ? `<details class="db-tables">
    <summary>Table evidence · ${data.table_evidence.length} shown</summary>
    ${data.table_evidence.map(e=>`<div class="list">${badge(dbRoles[e.relation] || pretty(e.relation))} ${citation(e)} · ${esc(e.service)}</div>`).join("")}
    ${data.table_evidence_omitted ? `<p>${data.table_evidence_omitted} more facts. Filter the dependency graph by table ID.</p>` : ""}
    </details>` : "";
  const hint = table ? "Select a column to check its impact. Read counts include filters and joins." :
    "Choose a table to inspect keys, properties and column usage. Tables stay local to a service unless a shared database is configured.";
  return crumbs + panel(title,`<p>${hint}</p>` + citations + search +
    (data.possible ? note(counted(data.possible,"statement")+" may use other columns. Check possible uses in Column impact.","warn") : "") +
    `<p role="status">${total ? range+" "+(table?"column":"table")+(total===1?"":"s") : "No matches"}</p>` +
    (rows ? `<ul class="db-entries">${rows}</ul>` :
      note(query ? "Clear the search or try a different name." :
        table ? "Only table-level evidence is available. Check SQL and mapper coverage." :
        "Refresh the index with SQL migrations, mapper XML or supported ORM models in scope.")) +
    pager(offset,next,25) + scope);
}

const batchSections = {
  jobs: ["Batch jobs", "Expand a job to see its launchers, steps, readers and writers. Branches show possible paths."],
  schedules: ["Schedules", "Inspect Spring schedules, Quartz cron expressions and Kubernetes CronJobs. Timing reflects source configuration."],
  steps: ["Steps & flows", "Find a step, its parent job and the components that process each chunk or task."],
  exports: ["Exports", "Inspect batch writers and standalone file outputs. A writer can target a database or message broker."],
  imports: ["Imports", "Follow readers back to indexed files, tables and other inputs."],
  files: ["File exchanges", "Compare exporters and importers by exact location. Local paths stay within their source module."],
  runs: ["Observed runs", "Only supplied execution records appear here. Check the environment and timestamp before relying on a run."],
};

function batchEvidence(item, kind) {
  const details = item.evidence.map(e => {
    // An inline XML step is declared on the same line as its membership.
    const trail = e.trail.filter(r => !(r.role==="Definition" && r.node.startsWith("xml:"))).map(r => `<div class="batch-fact" data-depth="${Math.min(r.depth,4)}" data-relation="${esc(r.relation)}">
      <span>${esc(r.role)}</span>
      <div><code>${esc(r.symbol)}</code>${r.unresolved ? badge("Unresolved","warn") : ""}
        <small>${citation(r)} · ${esc(r.quality)}</small></div></div>`).join("");
    const value = e.observed_at ? `${badge(e.status)} ${esc(e.environment)} · ${esc(e.observed_at)}${e.duration_ms == null ? "" : " · "+esc(e.duration_ms)+" ms"}` :
      `<code>${esc(e.symbol)}</code>`;
    return `<li>
      <div class="catalog-evidence-role">${kind==="jobs" ? "Trigger · " : ""}${esc(e.role)} ${e.test ? badge("Test") : ""}</div>
      <div>${value}<small>${citation(e)} · ${esc(e.language)} · ${esc(e.service)} · ${owners(e)}</small>
        ${trail ? '<div class="batch-trail">'+trail+'</div>' : ""}
        ${e.truncated ? note("Showing a bounded sample. Inspect graph links for additional evidence.") : ""}
        ${e.unresolved ? note("Some references are dynamic, ambiguous or outside this index. Check the cited source.","warn") : ""}
        ${fileActions(e)}
      </div></li>`;
  }).join("");
  const actions = item.node.length <= 512 ? `<div class="actions batch-actions">
    <button data-node="${esc(item.node)}">Inspect graph links</button>
    <button data-node-impact="${esc(item.node)}">Check impact</button>
  </div>` : "";
  const row = item.evidence[0];
  const brief = kind==="jobs" ? [row.role, ...row.trail.filter(r=>["starts_step","includes_step"].includes(r.relation) && !r.depth).map(r=>r.symbol)] :
    kind==="files" ? [...new Set(item.evidence.map(e=>e.role))] : row.trail.filter(r=>["scheduled_at","batch_setting"].includes(r.relation)).map(r=>r.symbol);
  return `<details class="catalog-operation batch-operation">
    <summary><div><code>${esc(item.name)}</code>${item.evidence.some(e=>e.unresolved) ? badge("Unresolved","warn") : ""}
    ${brief.length ? "<small>"+esc(brief.slice(0,5).join(" · "))+ (brief.length>5?" …":"") +"</small>" : ""}</div>
    <span class="catalog-count">${item.total} ${item.total===1 ? "source" : "sources"}</span></summary>
    ${actions}<ul class="catalog-evidence">${details}</ul>
    ${item.total>item.evidence.length ? "<p>Showing the first "+item.evidence.length+" locations. Filter by folder or service for additional sources.</p>" : ""}
  </details>`;
}

const catalogSections = {
  exposed: ["Exposed APIs", "Browse route handlers, OpenAPI operations and GraphQL fields."],
  outbound: ["Outbound calls", "Browse destinations called by indexed code, including other services in this workspace."],
  topics: ["Message topics", "Expand a topic to see publishers and consumers. Filter by role to check declared and observed traffic."],
  rpc: ["gRPC", "Browse protobuf RPCs, handlers and callers."],
  schemas: ["Schemas", "Browse indexed OpenAPI, Avro and protobuf fields by schema."],
};

function apiCatalogPage(data, filters, offset, batches) {
  const sections = batches ? batchSections : catalogSections;
  const kind = filters.kind || (batches ? "jobs" : "exposed");
  const [title, hint] = sections[kind];
  const verbs = kind === "exposed" || kind === "outbound";
  const options = (choices, selected) => choices.map(([value, label]) =>
    `<option value="${esc(value)}"${value === selected ? " selected" : ""}>${esc(label)}</option>`).join("");
  const tabs = Object.entries(sections).map(([id, [label]]) =>
    `<button type="button" data-catalog-section="${id}" aria-pressed="${id === kind}">${label}${batches ? ' <span class="batch-count">'+esc(data.counts[id])+'</span>' : ""}</button>`).join("");
  const scopeLabel = data.scope_label === "Repository" ? "All repositories" : "All folders";
  // The empty scope is meaningful for files outside any checkout. Reserve a
  // distinct value for "all" and prefix every indexed option.
  const scopes = options([["", scopeLabel], ...data.scopes.map(([id, name]) => ["@" + id, name])],
    filters.scope == null ? "" : "@" + filters.scope);
  const methods = options([["", "All methods"], ...data.methods.map(m => [m, data.available_methods.includes(m) ? m : m+" · no indexed entries"])], filters.method || "");
  const filtered = filters.query || filters.scope != null || filters.method || filters.tests || filters.unresolved || Object.keys(filters.filters||{}).length;
  const noResults = filtered ? "No matches. Clear filters to see this category in the selected scope." :
    preview ? "No non-test entries in this sample category. Try including test code." :
    "No non-test entries indexed for this scope. Check test code, supported formats and parser coverage in Repository health.";
  const controls = `<form id="catalog-filter">
    <label class="catalog-search">Search <input type="search" name="query" maxlength="250"
      placeholder="${batches ? "Job, step, file or table" : kind === "topics" ? "Topic, file or symbol" : "Path, destination or symbol"}" value="${esc(filters.query || "")}"></label>
    <label>${data.scope_label}<select name="scope" aria-label="${esc(data.scope_label)}">${scopes}</select></label>
    ${verbs ? `<label>HTTP method <select name="method" aria-label="HTTP method">${methods}</select></label>` : ""}
    <button class="primary">Apply filters</button>
    <label class="catalog-tests"><input type="checkbox" name="tests"${filters.tests ? " checked" : ""}> Include test code</label>
    <label class="catalog-tests"><input type="checkbox" name="unresolved"${filters.unresolved ? " checked" : ""}> Unresolved only</label>
    <div class="search-facets">${facets(data.facets,filters.filters || {},true,kind==="jobs" ? "All triggers" : "All roles")}</div>
    ${filtered
      ? '<button type="button" class="link" data-catalog-reset>Clear filters</button>' : ""}
  </form>`;
  let lastSection;
  const rows = data.items.map(item => {
    const section = item.section && item.section !== lastSection ? `<h3>${esc(item.section)}</h3>` : "";
    lastSection = item.section;
    if (batches) return section + batchEvidence(item, kind);
    const evidence = item.evidence.map(e => `<li>
      <div class="catalog-evidence-role">${esc(e.role)}${e.test ? badge("Test") : ""}</div>
      <div>${citation(e)} <code>${esc(e.symbol)}</code>
        <small>${esc(e.language)} · ${esc(e.service)} · ${owners(e)}</small>
        ${e.unresolved ? note("Destination unresolved. Check configuration or dynamic routing before relying on this entry.","warn") : ""}
        ${fileActions(e)}</div>
    </li>`).join("");
    return section + `<details class="catalog-operation" data-method="${esc(item.method)}">
      <summary>${item.method ? `<span class="catalog-method">${esc(item.method)}</span>` : ""}
        <code>${esc(item.name)}${item.evidence.some(e=>e.unresolved) ? badge("Unresolved","warn") : ""}</code><span class="catalog-count">${item.total} ${item.total === 1 ? "source" : "sources"}</span>
      </summary>
      <ul class="catalog-evidence">${evidence}</ul>
      ${item.total > item.evidence.length ? "<p>Showing the first " + item.evidence.length +
        " source locations. Filter by repository, path or symbol to find others.</p>" : ""}
    </details>`;
  }).join("");
  let count = "No matches";
  if (data.items.length) {
    count = offset || data.next_offset != null
      ? `Showing ${offset + 1}–${offset + data.items.length} of ${data.total}`
      : `${data.total} ${data.total === 1 ? "result" : "results"}`;
  }
  return `<section class="panel catalog" aria-labelledby="catalog-title">
    <div class="catalog-sections" role="group" aria-label="Catalog category">${tabs}</div>
    <h2 id="catalog-title">${title}</h2>
    <p>${hint} Dropdowns apply immediately. Use Apply filters for search text.</p>
    ${controls}
    <p class="catalog-status" role="status">${count}</p>
    <div class="catalog-operations">${rows || note(noResults)}</div>
    ${pager(offset, data.next_offset, 25)}
    ${preview || !data.items.length ? "" : exportPanel(data.items)}
  </section>`;
}

function catalogFilters(form) {
  return {
    kind: currentFilter.kind || (page==="batches" ? "jobs" : "exposed"),
    query: form.elements.query.value.trim(),
    scope: form.elements.scope.value ? form.elements.scope.value.slice(1) : null,
    method: form.elements.method?.value || "",
    filters:Object.fromEntries(["service","owner","language","role"].map(k=>[k,form.elements[k].value]).filter(([,v])=>v)),
    tests: form.elements.tests.checked, unresolved: form.elements.unresolved.checked,
  };
}

const backToList = title => `<button class="link" data-list>← ${title}</button>`;
let currentFilter = "", currentDetail = false, currentOffset = 0;
const listPositions = new Map();
const searchHistory = new Map();
let searchRun;

function searchForm() {
  return `<form id="search" class="code-search">
    <div class="search-fields">
      <label>Search for<textarea name="query" rows="2" maxlength="2000" required autocomplete="off" autocapitalize="off" spellcheck="false"></textarea></label>
      <label>Mode<select name="mode">
        <option value="text">Text</option>
        ${preview ? "" : '<option value="regex"'+(info.search.regex?"":" disabled")+'>Regular expression</option>'}
        <option value="keywords">Ranked keywords</option>
      </select></label>
    </div>
    ${info.search.folders.length>500 ? "<small>Showing the first 500 directory suggestions. Type a full directory to search beyond them.</small>" : ""}
    <fieldset class="search-filters">
      <legend>Filters</legend>
      <div class="search-facets">${choices("scope",info.search.label==="Repository"?"All repositories":"All source folders",info.search.scopes.map(([id,n])=>["@"+id,n]),{})}${facets(info.search,{})}</div>
      <div class="row search-switches">
        <label><input type="checkbox" name="match_case"> Match case</label>
        <label><input type="checkbox" name="whole_words"> Whole words</label>
      </div>
      <div class="search-fields search-scope">
        <label>Directory<input name="folder" list="search-folders" maxlength="1000" placeholder="Entire indexed workspace" spellcheck="false"><datalist id="search-folders">${info.search.folders.filter(f=>f!==".").slice(0,500).map(f=>`<option value="${esc(f)}"></option>`).join("")}</datalist></label>
        <label>File masks<input name="masks" maxlength="1000" placeholder="*.py,!test_*.py" spellcheck="false"></label>
      </div>
    </fieldset>
    <small>${preview ? "Sample keyword ranking uses term coverage. Regex and semantic search require a local installation." :
      (info.search.regex ? "" : "Install the regex extra with pip install 'contextvoyage[regex]' and restart for RE2. ") +
      "Semantic search is available through search_code on a vector index. The dashboard uses lexical search."}</small>
    ${preview ? "" : '<label><input type="checkbox" id="remember-search"> Remember the last 10 searches in this browser for this workspace. Uncheck to erase.</label>'}
    <div class="row search-actions">
      <button class="primary" type="submit">Find</button>
      <span id="searchHint">Shift+Enter adds a line.</span>
      <label class="search-recent" hidden>Recent searches<select name="recent"></select></label>
    </div>
  </form>`;
}

function codeSearchPage() {
  const worker = info.local_worker_search;
  const jobs = '<button class="link" data-page="directory" data-directory-tab="jobs">Check indexing →</button>';
  const browse = jump("files","Find files") + jump("symbols","Find symbols");
  if (info.status.native.source_search) {
    if (worker && !worker.has_source) return panel("Code search enabled",
      "<p>No searchable source has been indexed yet. Check repository jobs and supported inputs.</p>" +
      (worker.running ? "" : "<p>Run the local Git worker to process the queued repositories.</p>") + jobs +
      '<button data-page="search">Reload search</button>' + browse);
    return panel("Find in files", (worker ? "<p>Search retained source from completed jobs at committed Git revisions.</p>" : "") + searchForm());
  }
  if (worker) return panel("Enable private code search",
    "<p>Save searchable copies of committed source from managed repositories in the local worker graph. Enable this only on an approved private operator host. Readers of the graph can access retained source.</p>" + browse,
    '<button class="primary" data-enable-code-search>Enable private code search</button>');
  return panel("Source search unavailable", (key==="shared"
    ? "<p>This query graph contains no searchable source. For approved repositories, publish with <code>--source</code> and synchronize the query graph with <code>--source</code>.</p>"
    : "<p>This index has no searchable source. Browse indexed paths or declarations.</p>") + browse);
}

function searchMode(f) {
  const mode = f.elements.mode.value;
  f.querySelector(".search-switches").hidden = mode === "keywords";
  f.elements.whole_words.disabled = mode === "regex";
  $("#searchHint").textContent = {
    text: "Shift+Enter adds a line.",
    regex: "RE2 syntax · Shift+Enter adds a line.",
    keywords: "Ranks keywords. Filters apply to the first 500 ranked chunks.",
  }[mode];
}

function updateSearchHistory(f) {
  const recent = f.elements.recent, history = searchHistory.get(key) || [];
  recent.replaceChildren(new Option("Choose a previous search", ""), ...history.map((entry, index) => {
    const query = entry.query.replace(/\s+/g, " ").trim().slice(0, 80) || "(Whitespace)";
    const settings = entry.mode === "keywords" ? ["Keywords",entry.folder,entry.masks] : [
      entry.mode === "regex" && "Regex", entry.folder, entry.masks,
      entry.match_case && "Match case", entry.mode === "text" && entry.whole_words && "Whole words",
    ];
    settings.push(entry.scope,entry.language,entry.owner,entry.service,entry.role);
    return new Option([query, ...settings.filter(Boolean)].join(" · "), index);
  }));
  recent.parentElement.hidden = !history.length;
}

function saveSearches() {
  const name = "searches:"+key;
  if ($("#remember-search")?.checked) localStorage.setItem(name,JSON.stringify(searchHistory.get(key) || []));
  else if (!preview) localStorage.removeItem(name);
}

function setupSearch(f) {
  if (!f) return;
  const remember = $("#remember-search");
  if (remember) {
    const stored = localStorage.getItem("searches:"+key);
    remember.checked = !!stored;
    if (stored) {
      try {
        const history = JSON.parse(stored);
        if (Array.isArray(history)) searchHistory.set(key,history.filter(e=>typeof e?.query==="string").slice(0,10));
      } catch { remember.checked=false; }
    }
    remember.onchange=()=>{
      if (!remember.checked) searchHistory.delete(key);
      saveSearches();
      updateSearchHistory(f);
    };
  }
  updateSearchHistory(f);
  f.elements.recent.onchange = () => {
    const entry = (searchHistory.get(key) || [])[f.elements.recent.value];
    if (!entry) return;
    for (const [name, value] of Object.entries(entry)) {
      const field = f.elements.namedItem(name);
      if (!field || (name==="mode" && value==="regex" && !info.search.regex)) continue;
      if (field.type === "checkbox") field.checked = value;
      else field.value = value;
    }
    searchMode(f);
    f.requestSubmit();
  };
  f.elements.mode.onchange = () => searchMode(f);
  f.elements.query.focus();
}

function matchSnippet(hit) {
  const lines = hit.lines.map(row => {
    const chars = Array.from(row.text);
    let pos = 0, html = row.left ? "…" : "";
    for (const [start, end] of row.spans) {
      html += esc(chars.slice(pos, start).join("")) +
        `<mark>${start === end ? "▏" : esc(chars.slice(start, end).join(""))}</mark>`;
      pos = end;
    }
    return `<span class="search-line"><span class="search-line-number">${row.line}</span><span>${html + esc(chars.slice(pos).join(""))}${row.clipped ? "…" : ""}</span></span>`;
  });
  return '<pre>' + lines.join("") + "</pre>";
}

async function showSearch(args, cursors = [null], moveFocus = false, request = ++requestId) {
  const token = serial;
  const {query, mode, folder, masks, match_case, whole_words} = args;
  const ranked = mode === "keywords";
  const filters = Object.fromEntries(["owner","language","service","role","scope"].filter(k=>args[k]).map(k=>[k,k==="scope"?args[k].slice(1):args[k]]));
  const team = selectedTeam();
  if (team) filters.team = team;
  let r;
  try {
    r = ranked
      ? await api("search_code", {query, filters, folder, masks, offset:cursors.at(-1) || 0})
      : await api("find_in_files", {query, filters, folder, masks, match_case,
        whole_words: mode === "text" && whole_words, regex: mode === "regex", after: cursors.at(-1)});
  } catch (err) {
    if (token === serial && request === requestId) throw err;
    return;
  }
  if (token !== serial || request !== requestId) return;
  searchRun = {args, cursors, next: r.after};
  const navigation = (r.after || cursors.length > 1) ? `<div class="row search-pager">
    ${cursors.length > 1 ? '<button data-search-page="previous">← Previous</button>' : ""}
    <span>Page ${cursors.length}</span>
    ${r.after ? '<button data-search-page="next">Next →</button>' : ""}
    </div>` : "";
  const references = ranked ? r.matches.map(m=>m.path+":"+m.line) : r.files.flatMap(f=>f.matches.map(m=>f.path+":"+m.line));
  const actions = preview || !references.length ? "" : '<button data-select-hits>Add result files on this page to review</button>'+
    `<button data-copy="${esc(references.join("\n"))}">Copy references</button>`+exportPanel(r);
  if (ranked) {
    const terms = query.match(/[\p{L}\p{N}]+/gu) || [];
    const pattern = new RegExp("("+terms.slice(0,24).join("|")+")","giu");
    const highlight = text=>text.split(pattern).map((s,i)=>i%2?"<mark>"+esc(s)+"</mark>":esc(s)).join("");
    $("#results").innerHTML = panel("Ranked results", (r.truncated ? note("Ranking limited to 500 chunks. Narrow the query.","warn") : "") +
      (r.matches.map(m => `<div class="list">${fileButton(m, m.path + ":" + m.line, m.line)}
        ${addPath(m.path)}<pre>${highlight(m.body)}</pre></div>`).join("") || empty()) + navigation + actions);
    if (moveFocus) $("#results").scrollIntoView({block:"start"});
    return;
  }
  const count = r.files.reduce((total, file) => total + file.matches.length, 0);
  const groups = r.files.map(file => `<details class="search-file" open>
    <summary><strong>${esc(file.path)}</strong> ${badge(counted(file.matches.length, "matching line"))}</summary>
    ${addPath(file.path)}${file.matches.map(hit => `<div class="search-hit">
      <div class="row">${fileButton(file, "Line " + hit.line, hit.line)}
        <small>${counted(hit.count, "occurrence")}${hit.clipped ? " · Preview clipped" : ""}</small>
        <button class="link search-copy" data-copy="${esc(file.path + ":" + hit.line)}">Copy reference</button>
      </div>${matchSnippet(hit)}
    </div>`).join("")}</details>`).join("");
  $("#results").innerHTML = panel("Search results",
    (groups || '<p>No matches in retained source for this scope.</p>') + navigation + actions,
    `<span class="search-result-count" role="status" tabindex="-1">${counted(count, "matching line")} in ${counted(r.files.length, "file")}${navigation ? " on this page" : ""}</span>`);
  if (moveFocus) {
    $(".search-result-count").focus({preventScroll:true});
    $("#results").scrollIntoView({block:"start"});
  }
}

async function render(id = "home", filter = "", offset = 0, detail = false, workspace = key, nav = {}) {
  if (!allowReplacement()) {
    if (nav.restore) navigationHistory.pushState({visit},"");
    $("#sections").value = page;
    project.value = key;
    return;
  }
  if (visit) saveVisit();
  if (nav.restore) visit = nav.restore;
  else if (!visit || id!==page || workspace!==key) {
    visit = ++nextVisit;
    navigationHistory[visit===1 ? "replaceState" : "pushState"]({visit},"");
    if (visits.size>100) visits.delete(visits.keys().next().value);
  }
  if (["files","symbols","health","architecture","services","packages","links","connections"].includes(page))
    positions.set(key+":"+page,{filter:currentFilter,offset:currentOffset,detail:currentDetail,top:window.scrollY});
  if (workspace !== key) {
    key = workspace;
    localStorage.project = key;
  }
  if (nav.team!==undefined) changeTeam(nav.team);
  if (nav.team===undefined && detail && (id === "packages" || id === "services") && page===id && !currentDetail)
    listPositions.set(key+":"+page,{filter:currentFilter,offset:currentOffset});
  const pathFields = id === "links" && page === "links" && $("#path")
    ? new FormData($("#path")) : null;
  currentFilter = filter;
  currentDetail = detail;
  currentOffset = offset;
  const token = ++serial;
  page = id;
  $("#error").textContent = "";
  dialog.close();
  view.textContent = "Reading index…";
  const data = await api("summary", {
    dashboard:true, team:id==="search" ? teamSelections.get(key) || "" : "",
    files:id==="files", overview:id==="home", details:id==="services",
    workspaces:id==="repos", compare:id==="compare" || id==="directory",
    tools:id==="tools", search:id==="search", impact:["impact","review","planner"].includes(id),
    traces:id==="traces"
  });
  if (serial !== token) return;
  if (offset && info && info.status.native.generation!==data.status.native.generation)
    throw Error("Index changed. Reopen the list to start from a consistent snapshot.");
  info = data;
  if (teamSelections.get(key) && !selectedTeam()) changeTeam("");
  const team = teamPages.has(id) ? selectedTeam() : "";
  const teamArgs = team ? {team} : {};
  if (!preview) {
    $("aside .bottom").lastChild.textContent=info.enterprise ? " Enterprise graph" : " Local workspace";
    const manage=$("header .primary");
    manage.dataset.page=info.directory ? "directory" : "repos";
    manage.textContent=info.directory ? "Manage teams" :
      key==="shared" ? "Workspaces" : Object.keys(info.repos).length ? "Manage workspaces" : "＋ Add workspace";
  }
  pages.directory[0] = info.enterprise ? "Teams & repositories" : "Team workspace";
  $('nav [data-page="directory"]').lastChild.textContent = pages.directory[0];
  pages.home[0] = info.enterprise ? "Organization" : "Overview";
  $('nav [data-page="home"]').lastChild.textContent = pages.home[0];
  pages.review[0] = info.enterprise ? "Enterprise review" : "Team review";
  $('nav [data-page="review"]').lastChild.textContent = pages.review[0];
  const workspaceGroup = (name,keys)=>keys.length ? `<optgroup label="${name}">` +
    keys.map(k=>`<option value="${esc(k)}">${esc(label(k))}</option>`).join("")+"</optgroup>" : "";
  project.innerHTML = workspaceGroup("Sample",["demo"]) +
    workspaceGroup(info.directory ? "Organization operator" : "Synchronized graph",info.shared ? ["shared"] : []) +
    workspaceGroup("Local checkouts",Object.keys(info.repos));
  project.value = key;
  updateSections(id);
  if (!preview) document.title = pages[id][0]+" · ContextVoyage";
  for (const item of document.querySelectorAll("nav button")) {
    const current = item.dataset.page===id;
    item.classList.toggle("active",current);
    if (current) item.setAttribute("aria-current","page");
    else item.removeAttribute("aria-current");
  }
  $("#crumb").textContent = label(key) + "  /  " + pages[id][0];
  const demo = key === "demo";
  const descriptions = {
    directory: info.enterprise && !info.directory ? "This replica lists indexed repositories. Use the organization operator dashboard (contextvoyage web --organization) to edit assignments." : info.enterprise ? "Check team assignments, repository coverage and indexing progress." : "Explore repositories in your team's workspace.",
    map: "Trace direct and indirect dependencies from consumers to providers, with evidence from the index.",
    review: info.enterprise ? "Compare expected revisions, investigate gaps and track consumer migrations." :
      preview ? "Inspect the source and ownership of an event change, then try a draft for another Commerce file." :
      "Prepare a Markdown draft for your pull request with affected teams, source citations and suggested tests.",
    health: "Choose a file to inspect its source, owners, impact and suggested tests.",
    symbols: "Find declarations by name and inspect indexed callers and callees.",
    architecture: "Follow direct links between services or folders. Select a neighbor to change focus.",
    connections: "Choose a team or service, then expand a pair to inspect contracts and source lines.",
    compare: key==="shared" ? "Requires a local Git workspace." : "Review the impact of a proposed change before merging.",
    files: "Select a file to check its owner, source and dependent services.",
    services: detail ? "Dependencies may cross team boundaries. The team filter applies to the service list." : "Explore service ownership, direct links and downstream impact.",
    packages: "Compare declared dependency versions across services.",
    freshness: "Check publication times, pending revisions and stale repositories.",
    home: info.enterprise ? "Check repository publications and owner verification before release." : "Explore your services, dependencies and index health.",
    links:
      "Drag to pan, zoom with + and −, or select a node to inspect its connections.",
    database: "Follow SQL and ORM mappings from a table to the files that use each column.",
    batches: "Trace scheduled work and file exchanges. Static links describe possible execution paths.",
    api: "Explore interfaces and integrations found in the indexed source.",
    search: "Find text across the retained source in this workspace.",
    planner: "Trace a ticket through the saved index, simulate a contract change and review the evidence.",
    impact: "Check a business requirement or changed files. Use Change Planner to simulate a contract edit.",
    runtime:preview ? "Fixed sample inputs from staging. Compare the recorded observations with static dependencies." : "Review a dependency against the latest observations in a chosen environment.",
    traces: "Investigate a recorded request using imported telemetry. A trace follows a request across services and can show where it failed.",
    repos: (key==="shared" ? "Review the current graph’s repositories and manage local workspaces." :
      "Add or remove repositories, manage private indexes or delete a local workspace.") + ` ContextVoyage v${esc(info.version)}.`,
    tools: "Import exports into local workspaces. Agent configuration reads the whole selected index.",
  };
  let body = "", connectionData;
  if (id === "map" || id === "directory") body = '<div id="directory-panel"></div>';
  if (id === "api" || id === "batches") {
    const filters = filter || {};
    const data = await api(id, {...filters, filters:{...filters.filters,...teamArgs}, offset});
    if (serial !== token) return;
    body = apiCatalogPage(data, filters, offset, id==="batches");
  }
  const f = typeof filter==="string" ? {query:filter} : filter;
  if (id==="database") {
    const schema = await api("database",{...f,...teamArgs,offset,limit:25});
    if (serial!==token) return;
    body = databasePage(schema,f.query||"");
  }
  if (id==="runtime") body=runtimeForm();
  if (id==="home" && info.enterprise) body = await organization(token);
  if (id==="home" && !info.enterprise) {
    const result = await api("browse",{view:"links",filters:f});
    if (serial!==token) return;
    body = overview(result,f.service || "");
  }
  if (id==="links") {
    const r = await api("browse",{view:id,filters:f,offset,...teamArgs});
    if (serial!==token) return;
    const nodes = [...new Set(r.items.flatMap(e=>[e.source,e.target]))];
    body = panel("Find connections",
      form("filter",prompt("query","Filter by node, path or relation",f.query,false)+
        choices("relation","All relations",r.relations.map(k=>[k,relation(k)]),f)+
        choices("source","Source type",r.sources,f)+choices("type","Target type",r.targets,f)+
        choices("service","Evidence service",r.services,f)+choices("owner","Evidence owner",r.owners,f)+
        choices("folder","Evidence folder",r.folders,f)+choices("tests","Include tests",[["exclude","Exclude tests"]],f)+
        choices("sort","By path",[["relation","By relation"]],f)+
        (f.focus ? `<input type="hidden" name="focus" value="${esc(f.focus)}">` : ""),"Filter")+
      (f.focus ? note("Direct neighbors of "+nodeLabel(f.focus)) : "") +
      "<p>Indexed relations point from source to target. Use Architecture to group by component, folder or file.</p>" +
      jump("architecture","Group connections") + (preview ? "<p>Run contextvoyage web locally to trace paths and export results.</p>" : "") +
      '<datalist id="endpoints">'+nodes.map(n=>`<option value="${esc(n)}">${esc(nodeLabel(n))}</option>`).join("")+"</datalist>" +
      (r.items.length ? graph(r.items,true,r.total) : "") + edges(r.items)+pager(offset,r.next_offset,200),
      range(r,offset)+jump("links","Reset"));
    if (!preview) body += exportPanel(r.items);
  }
  if (id === "links" && !preview)
    body =
      panel(
        "Trace a path",
        "<p>Search endpoints on this page or select nodes across pages. Forward follows arrows, backward reverses them, both allows either.</p>" + form(
          "path",
          prompt("node", "Start node ID") +
            prompt("end", "End node ID") +
            '<select name="direction" aria-label="Direction"><option>both</option><option>forward</option><option>backward</option></select>',
          "Find path",
        ),
      ) +
      '<div id="pathResult"></div>' +
      body;
  if (id === "compare") body = comparePage();
  if (id==="symbols") {
    const filters = detail ? {...f,path:detail} : f;
    const r = await api("browse",{view:id,offset,filters,...teamArgs});
    if (serial!==token) return;
    const emptySymbols = key==="shared" && !r.kinds.length && !info.status.native.source_search
      ? note("This shared graph has no published declarations. Use a local workspace or a shared graph with published source to search symbols.") +
        jump("files","Browse indexed files") + jump("links","Explore indexed dependencies")
      : note("No matching parsed declarations. Check the filters and parser coverage in Repository health.");
    body = panel("Declarations", (detail ? "<p>In <b>"+esc(detail)+"</b></p>" : "") +
      form("filter",prompt("query","Function, class or initials",f.query,false) +
        (detail ? "" : prompt("path","Path contains",f.path,false)) +
        choices("kind","All kinds",r.kinds,f) + facets(r,f,false) +
        choices("tests","Include tests",[["exclude","Exclude tests"]],f),"Search") +
      (symbolRows(r) || emptySymbols) +
      pager(offset,r.next_offset,25),range(r,offset)+jump("symbols","Reset"));
  }
  if (id==="architecture") {
    const section = detail || id;
    body = architecturePage(await api("components",{section,offset,query:f.query,...teamArgs}),section,f.query,offset);
  }
  if (id==="health" || id==="files") {
    const section = id==="health" ? detail || id : "";
    const r = await api("browse",{view:id,section,filters:f,offset,...teamArgs});
    body = section ? healthPage(r,section,f,offset) : filesPage(r,f,offset);
  }
  if (id==="services") {
    body = detail ? mapPage(await api("service_map",{root:filter,offset}),offset)
      : catalogPage(await api("services",{...f,offset,...teamArgs}),f,offset);
  }
  if (id === "connections") {
    const picked = [f.first, f.second].filter(Boolean).map(t => t.replace(/^service:/, ""));
    connectionData = await api("connections", {view:"explore", targets:picked, direction:f.direction || "both", kind:f.kind || "", offset});
    if (serial!==token) return;
    body = ConnectionUI.page(connectionData, f, offset);
  }
  if (id === "packages") {
    const data = detail
      ? await api("package_details", {package:filter,offset,...teamArgs})
      : await api("inventory", {...f,offset,...teamArgs});
    if (token!==serial) return;
    body = packagesPage(data, f, offset);
  }
  if (id === "review") {
    body = draftForm();
    if (info.governance) body = '<div id="active-policy"></div>' + body;
  }
  if (id === "freshness") body = freshnessPage(await api("freshness",teamArgs));
  if (serial !== token) return;
  if (id === "repos" && !preview) {
    const shared = key!=="shared" ? null : await (info.directory ? api("organization",{method:"directory"}) : api("freshness"));
    if (serial!==token) return;
    body = workspaces(shared);
  }
  if (id === "tools") body = tools();
  if (id === "search") body = codeSearchPage();
  if (id === "planner") body = plannerForm();
  if (id === "impact") body = impactForm();
  if (id === "traces") body = incidentList();
  if (token !== serial) return;
  view.innerHTML =
    '<div class="row"><h1>' +
    pages[id][0] +
    "</h1>" +
    "</div><p>" +
    descriptions[id] +
    "</p>" + teamPicker(id,team) + (id==="directory" || (id==="review" && preview && !info.enterprise) ? "" : coverageBar()) +
    (info.status.native.parse_errors && id!=="directory"
      ? note("Partial index. Check parser errors below.", "warn") +
        more(info.status.native.error_samples)
      : "") +
    body +
    '<div id="results"></div>';
  syncBasket();
  const picker = $(".dashboard-team select:enabled");
  if (picker) picker.onchange = async () => {
    const search = id==="search" && $("#search");
    const rerun = search && $("#results").hasChildNodes();
    const nextTeam = picker.value;
    // Only retain free text. Facets, detail IDs and offsets belong to the old inventory.
    const next = ["api","batches"].includes(id) ? {kind:f.kind,query:f.query} :
      id==="architecture" || detail && ["services","packages"].includes(id) ? "" : {query:f.query || ""};
    const request = serial+1;
    try {
      await render(id,next,0,["services","packages","symbols"].includes(id) ? false : detail,key,{team:nextTeam});
      if (serial!==request || page!==id) return;
      $(".dashboard-team select")?.focus({preventScroll:true});
      if (search && $("#search")) {
        const form = $("#search");
        for (const field of form.elements) {
          if (!field.name || ["recent","folder","scope","service","role","language","owner"].includes(field.name)) continue;
          const original = search.elements[field.name];
          if (field.type==="checkbox") field.checked = original.checked;
          else field.value = original.value;
        }
        searchMode(form);
        if (rerun && form.elements.query.value.trim()) form.requestSubmit();
      }
    } catch (error) { fail(error); }
  };
  if (id==="connections") ConnectionUI.mount(connectionData);
  if (id==="map" || id==="directory") {
    await DirectoryUI.mount($("#directory-panel"), {
      preview: Boolean(preview), team:!info.directory, enterprise:info.enterprise,
      operator: !preview && info.directory,
      tab:id==="map"?"map":f.tab || "overview",level:f.level || (info.enterprise?"team":"repository"),focus:f.focus,
      listState:f.listState, mapState:f.mapState,
      onView:state=>{ if (token===serial) currentFilter=state; },
      request:(method,params) => method==="dependency_map" ? api(method,params) : api("organization",{method,params}),
      onDirectory:key==="shared" ? name=>{
        info.organization_name = name;
        const workspace = label(key);
        project.querySelector('option[value="shared"]').textContent = workspace;
        $("#crumb").textContent = workspace + "  /  " + pages[id][0];
      } : undefined,
      cite:citation,openMap:(level,focus) => render("map",{level,focus}),
      openConnections:first=>render("connections",{first}),
      repoAction: !preview && key in info.repos && !info.checkouts?.["."] ?
        name=>info.checkouts?.[name]?.active ? removeRepositoryButton(key, info.checkouts[name].active) : "" : null,
      teamActions: !preview && key in info.repos ? workspaceActions(key) :
        (!preview && !info.enterprise ? jump("repos","Add a workspace") : ""),
    });
    if (serial!==token) return;
  }
  if ($("#add")) {
    const add=$("#add");
    add.oninput=event=>{
      if (event?.target.name==="team_name") return;
      $("#pick-checkouts").replaceChildren();
      add.querySelector("button").textContent=add.elements.scope.value==="pick"?"Choose repositories":"Add & index";
    };
  }
  if ($(".map-choice select")) $(".map-choice select").onchange = e=>render("home",{service:e.target.value}).catch(fail);
  if ($("#compare-inventory")) $("#compare-inventory").onchange = e=>compareInventory(e.target);
  if ($("#path")) for (const input of $("#path").querySelectorAll("input")) input.setAttribute("list","endpoints");
  if ($("#load-facets")) $("#load-facets").onclick=()=>render("files",{...currentFilter,details:"all"},offset).catch(fail);
  if ($("#project-advice")) $("[name=project-type]").onchange=e=>{
    if (e.target.value) projectProfiles.set(key,e.target.value);
    else projectProfiles.delete(key);
    $("#project-advice").innerHTML=projectGuidance(e.target.value);
  };
  wireHistory();
  if (pathFields) {
    for (const [name,value] of pathFields) $("#path").elements.namedItem(name).value = value;
  }
  if (id === "api" || id === "batches") $("#catalog-filter").onchange = e => {
    if (e.target.name !== "query") e.currentTarget.requestSubmit();
  };
  if ($("#compare select")) {
    $("#swap").onclick = () => {
      const base = $("#compare [name=base]"), head = $("#compare [name=head]");
      [base.value, head.value] = [head.value, base.value];
      $("#results").replaceChildren();
      $("#error").textContent = "";
    };
    $("#compare").oninput = () => $("#results").replaceChildren();
    $("#compare select").onchange = () => {
      $("#results").replaceChildren();
      $("#compare [name=base]").value = "";
      $("#compare [name=head]").value = "HEAD";
      loadBranches();
    };
    loadBranches();
  }
  if ($("#active-policy")) loadActivePolicy($("#active-policy"));
  if ($("#planFile")) $("#planFile").onchange = async e => {
    const file = e.target.files[0];
    if (!file) return;
    e.target.value = "";
    const field = $("#draft [name=manifest]");
    e.target.disabled = true;
    field.disabled = true;
    $("#draft button").disabled = true;
    try {
      if (file.size > 65536) throw Error("Use enterprise-review in the CLI for large manifests.");
      const contents = await file.text();
      if (token !== serial) return;
      field.value = contents;
      $("#error").textContent = "";
      field.dispatchEvent(new Event("input",{bubbles:true}));
    } catch (err) {
      if (token === serial) fail(err);
    } finally {
      if (token === serial) {
        e.target.disabled = false;
        field.disabled = false;
        $("#draft button").disabled = false;
      }
    }
  };
  if (preview) preview.prepare(id);
  else followJobs();
  wireGraph();
  if (id === "review" && !info.enterprise) setupTeamReview();
  const status = $("#fresh-filter");
  if (status) {
    if (f.subset && ![...status.options].some(option=>option.value===f.subset))
      status.add(new Option(f.subset+" (0)",f.subset));
    status.value = f.subset || "";
    status.onchange = ()=>{
      currentFilter = {subset:status.value};
      filterRows("[data-freshness]","#fresh-count",row=>status.value==="issues"
        ? row.dataset.freshness!=="indexed" : !status.value || row.dataset.freshness===status.value);
    };
    status.onchange();
  }
  if ($("#trace-filter")) $("#trace-filter").oninput = e=>{
    filterRows("[data-trace]","#trace-count",row=>{
      const t=info.traces[row.dataset.trace];
      return [t.trace,t.environment,t.services,t.http,t.errors?"error":"",new Date(t.latest/1e6).toISOString()].join(" ").toLowerCase().includes(e.target.value.toLowerCase().trim());
    });
  };
  if (id === "planner") setupPlanner();
  if (id === "impact") setupImpact();
  if ($("#impact-changes")) $("#impact-changes").onclick=async e=>{
    const button=e.currentTarget;
    try {
      const {repositories,total}=await api("local_changes");
      if (!button.isConnected) return;
      if (repositories.some(r=>r.error)) throw Error("Git status incomplete. Check Team review.");
      if (!total) throw Error("No Git changes found. Browse Files to choose paths.");
      if (total>100) throw Error("More than 100 changes. Select a subset in Team review.");
      const field=$("#impact-paths");
      field.value=repositories.flatMap(r=>r.changes.map(f=>f.path)).join("\n");
      field.dispatchEvent(new Event("input",{bubbles:true}));
      $("#impact-status").textContent="Paths from Git status. Analysis uses indexed contents. Team review can check for edits since indexing.";
    } catch (err) { if (button.isConnected) $("#impact-error").textContent=err.message; }
  };
  if ($("#use-basket")) $("#use-basket").onclick = ()=>{
    if (!basket().size) { $("#impact-error").textContent="Add files to review from Files or Code search first."; return; }
    const field = $("#impact-paths");
    field.value=[...basket()].join("\n");
    field.dispatchEvent(new Event("input",{bubbles:true}));
  };
  if (id === "search") setupSearch($("#search"));
  if (!preview) window.scrollTo(0, 0);
}
let exportRows;
function exportPanel(rows) {
  exportRows = rows;
  return '<p><button data-export-page>Export this page · JSON</button> Review private paths, source and owners before sharing.</p>';
}
let finderRequest = 0;
function openFinder() {
  showDetail('<h2>Find anything</h2><p>Search this workspace across all teams.</p>'+form("finder",prompt("query",preview ? "File, symbol, service, route or page" : "File, symbol, service, package, route or page"),"Find")+'<div id="found"></div>');
  $("#finder input").focus();
}
async function findAnything(query) {
  const target = $("#found");
  const matches = v=>v.toLowerCase().includes(query.toLowerCase());
  const request = ++finderRequest;
  const results = await Promise.allSettled([
    api("browse",{view:"files",filters:{query}}),api("browse",{view:"symbols",filters:{query}}),
    api("services",{query}),api("browse",{view:"links",filters:{query}}),
    preview ? {packages:[]} : api("inventory",{query})]);
  if (request!==finderRequest || !target.isConnected) return;
  const sources = ["Files","Symbols","Services","Routes and links","Packages"];
  const failed = sources.filter((_,i)=>results[i].status==="rejected");
  const [files,symbols,services,links,packages] = results.map(r=>r.value || {items:[],packages:[]});
  const group = (name,rows,total=rows.length)=>rows.length ? `<h3>${name} · ${Math.min(5,rows.length)} of ${total}</h3>`+rows.slice(0,5).join(" ") : "";
  target.innerHTML = group("Pages",Object.entries(pages).filter(([id,[name]])=>(!preview||preview.pages.includes(id))&&matches(name)).map(([id,[name]])=>jump(id,name)))+
    group("Files",files.items.map(f=>fileButton(f,f.path)),files.total)+
    group("Symbols",symbols.items.map(s=>fileButton(s,s.name+" · "+s.path,s.line)),symbols.total)+
    group("Services",services.items.map(s=>`<button data-service="${esc(s.root)}">${esc(s.service)}</button>`),services.total)+
    group("Routes and links",links.items.map(e=>`<button data-focus="${esc(matches(e.source)?e.source:e.target)}">${esc(nodeLabel(e.source)+" → "+nodeLabel(e.target))}</button>`),links.total)+
    group("Packages",packages.packages.map(k=>`<button data-package="${esc(k)}">${esc(k)}</button>`),packages.total) || note("No matches in available sources.");
  if (failed.length) target.insertAdjacentHTML("afterbegin",note("Unavailable sources · "+failed.join(", "),"warn"));
}
function fail(err) {
  if (dialog.open) {
    let error = $("#detail [role=alert]");
    if (!error) {
      error = document.createElement("p");
      error.setAttribute("role","alert");
      $("#detail").prepend(error);
    }
    error.textContent = err.message;
    error.scrollIntoView();
    return;
  }
  if (view.textContent==="Reading index…") view.innerHTML = panel("Page unavailable",jump(page,"Retry"));
  $("#error").textContent = err.message;
  $("#error").scrollIntoView();
}
async function select(k) {
  await render("home", "", 0, false, k);
}
project.onchange = () => select(project.value).catch(fail);
if (!preview) window.addEventListener("beforeunload", e => {
  if (editedReview()) { e.preventDefault(); e.returnValue = true; }
});
document.onkeydown = (e) => {
  if (e.isComposing || !info) return;
  const shortcut = (e.metaKey || e.ctrlKey) && (e.key.toLowerCase() === "k" || e.shiftKey && e.key.toLowerCase() === "f");
  if (shortcut && !dialog.open) {
    e.preventDefault();
    if (e.key.toLowerCase()==="k") return openFinder();
    const query = $("#search textarea");
    if (query) query.focus();
    else render("search").catch(fail);
  }
  if (e.key === "Enter" && !e.shiftKey && e.target.matches("#search textarea")) {
    e.preventDefault();
    const form = e.target.form;
    if (!form.querySelector("button").disabled) form.requestSubmit();
  }
  if (["Enter"," "].includes(e.key) && e.target.matches("svg [data-node]")) {
    e.preventDefault();
    e.target.dispatchEvent(new MouseEvent("click", { bubbles: true }));
  }
};
let requestId = 0;
document.addEventListener("input", (e) => {
  const form = e.target.form;
  if (!form || !["search","draft","path"].includes(form.id)) return;
  if (form.id === "draft" && !info.enterprise) return;
  requestId++;
  if (form.id === "draft" && !preview) {
    if ($("#markdown")) $("#release-status").textContent = "Inputs changed. The displayed review covers the previous plan.";
    return;
  }
  $(form.id === "path" ? "#pathResult" : "#results").replaceChildren();
  $("#error").textContent = "";
});
const previousDetails = [];
function showDetail(html) {
  const detail = $("#detail");
  if (dialog.open) {
    previousDetails.push([detail.innerHTML,dialog.scrollTop]);
    if (previousDetails.length > 12) previousDetails.shift();
  } else previousDetails.length = 0;
  detail.innerHTML = (previousDetails.length ? '<button data-back>← Back</button>' : "") + html;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
document.onclick = async (e) => {
  const b = e.target.closest("button,[data-node]");
  if (!b) return;
  const d = b.dataset,
    token = serial;
  try {
    if (!preview && (d.editRepos || d.deleteWorkspace)) {
      const id=d.editRepos || d.deleteWorkspace;
      if (!(id in info.repos)) return;
      b.disabled=true;
      try {
        if (d.editRepos) await editRepositories(id, d.omit, token);
        else await confirmWorkspaceDeletion(id, token);
      } finally {
        b.disabled=watching.has(id);
      }
      return;
    }
    if (d.pinned) {
      const line = Number(d.line);
      const repository = $("#compare select").value;
      b.disabled=true;
      const original=b.textContent;
      b.textContent="Reading pinned revision…";
      let source;
      try { source=await api("compare_source", {repository, ref:d.pinned, path:d.sourcePath, line}); }
      finally { b.textContent=original; b.disabled=false; }
      if (token===serial && b.isConnected) showDetail(`<h2>${esc(source.path)}</h2><p>Commit <code>${esc(source.commit)}</code></p>` +
        numberedLines(source.untrusted_lines,source.line,line) + "<p>Indexed excerpt · lines limited to 400 characters.</p>");
    }
    if (b.id === "guide") {
      const name = "guide:" + key;
      localStorage[name] = localStorage[name] === "done" ? "" : "done";
      await render();
    }
    if ("back" in d && previousDetails.length) {
      const [html,top] = previousDetails.pop();
      $("#detail").innerHTML = html;
      if (!previousDetails.length) $("#detail [data-back]")?.remove();
      dialog.scrollTop = top;
      return;
    }
    if (d.draftPath) {
      if (/[\r\n]/.test(d.draftPath)) throw Error("Review requires one path per line.");
      if (page !== "review") await render("review");
      if (page !== "review") return;
      dialog.close();
      const form = $("#draft"), field = form.elements.paths;
      if (!info.enterprise) form.reset();
      field.value = d.draftPath;
      field.dispatchEvent(new Event("input", {bubbles: true}));
      if (info.enterprise && !preview) $("#draft [name=manifest]").focus();
      else form.requestSubmit();
      return;
    }
    if ("dbTable" in d) {
      await render("database",{table:d.dbTable||undefined,column:d.dbColumn});
      return;
    }
    if (d.catalogSection) {
      const filters = catalogFilters($("#catalog-filter"));
      if (filters.kind !== d.catalogSection) {
        await render(page, {...filters, filters:{}, kind: d.catalogSection, method: ""});
        $(`[data-catalog-section="${d.catalogSection}"]`)?.focus({preventScroll: true});
      }
      return;
    }
    if ("catalogReset" in d) {
      const kind = currentFilter.kind;
      await render(page, {kind});
      $("#catalog-filter [name=query]")?.focus({preventScroll: true});
      return;
    }
    if ("clearBasket" in d) {
      basket().clear();
      syncBasket();
    }
    if (d.page) {
      const state = b.closest("nav") && positions.get(key+":"+d.page);
      if (state && page!==d.page) {
        await render(d.page,state.filter,state.offset,state.detail);
        window.scrollTo(0,state.top);
      } else {
        const reload = page==="freshness" && d.page===page && !b.closest("nav");
        const globalLink = teamPages.has(d.page) && !b.closest("nav") &&
          ((page==="home" && info.enterprise) || b.closest("#found"));
        const directory = {tab:d.directoryTab,listState:{filter:d.directoryFilter || ""}};
        await render(d.page,d.directoryTab ? directory : d.subset ? {subset:d.subset} : reload ? currentFilter : "",
          0,false,key,globalLink ? {team:""} : {});
      }
    }
    if ("map" in d) await render("links",{service:d.map});
    if ("find" in d) openFinder();
    if ("enableCodeSearch" in d) {
      if (!confirm("Store searchable copies of committed source from managed repositories in this private graph and worker storage?")) return;
      b.disabled = true;
      try {
        await api("enable_code_search");
        if (token === serial) await render("search");
      } finally { b.disabled = false; }
    }
    if ("ignore" in d) {
      const filters = Object.fromEntries(new FormData($("#filter")));
      filters.ignored = d.ignore ? [...changedPaths(filters.ignored || ""),d.ignore].join("\n") : "";
      await render("health",filters,0,currentDetail);
    }
    if (d.area) await render("health",{service:d.area},0,currentDetail);
    if ("startComparison" in d) {
      const paths=exportRows.changed.map(p=>exportRows.prefix+p);
      if (!paths.length || paths.length>100 || paths.some(p=>/[\r\n]/.test(p))) throw Error("Select 1 to 100 changed files individually.");
      await render("review");
      if (page!=="review") return;
      $("#review-paths").value=paths.join("\n");
      $("#review-paths").dispatchEvent(new Event("input",{bubbles:true}));
      $("#review-extra-paths").open=true;
      $("#draft").requestSubmit();
    }
    if ("selectHits" in d) {
      const paths = new Set([...basket(), ...Array.from(document.querySelectorAll("#results [data-pick]"),b=>b.dataset.pick)]);
      if (paths.size>100) throw Error("Review up to 100 files at once.");
      baskets.set(key,paths);
      syncBasket();
    }
    if (d.pick) {
      if (basket().has(d.pick)) basket().delete(d.pick);
      else if (basket().size>=100) throw Error("Review up to 100 files at once.");
      else basket().add(d.pick);
      syncBasket();
    }
    if ("basket" in d) {
      const paths = [...basket()];
      const fresh = page!=="review";
      if (fresh) await render("review");
      if (page!=="review") return;
      const field = $("#draft").elements.paths;
      field.value = [...new Set([...changedPaths(fresh ? "" : field.value),...paths])].join("\n");
      field.dispatchEvent(new Event("input",{bubbles:true}));
      if ($("#review-extra-paths")) $("#review-extra-paths").open = true;
      field.focus();
    }
    if ("exportPage" in d) download(page+".json",JSON.stringify(exportRows,null,2));
    if ("list" in d) {
      const state = listPositions.get(key+":"+page);
      await render(page,state?.filter,state?.offset);
    }
    if (d.endpoint) {
      const input = $("#path").elements.namedItem(d.endpoint);
      input.value = d.value;
      input.dispatchEvent(new Event("input", {bubbles:true}));
      dialog.close();
      input.focus();
    }
    if (d.searchPage && searchRun) {
      const {args, cursors, next} = searchRun;
      b.disabled = true;
      $("#error").textContent = "";
      try {
        await showSearch(args, d.searchPage === "next" ? [...cursors, next] : cursors.slice(0, -1), true);
      } finally {
        b.disabled = false;
      }
    }
    if (d.symbols) await render("symbols", "", 0, d.symbols);
    if (d.section) await render(page,"",0,d.section);
    if (d.unit) await render("architecture",d.unit,0,currentDetail);
    if ("folder" in d) await render("files", {folder: d.folder});
    if ("status" in d) await render("files", {status: d.status});
    if ("file" in d || d.impactFile) {
      const showSource = b.closest(".test-details, .source-pages, .catalog-evidence, .review-findings, .impact-citations") || Number(d.line) > 1;
      const line = Number(d.line || 1), offset = Number(d.start || 0);
      const review = await api("file_review", {path: d.file || d.impactFile, line, offset, digest: d.digest || null});
      if (token !== serial) return;
      showDetail(reviewPage(review, offset, line));
      if (showSource) $(".file-review mark")?.scrollIntoView({block:"center"});
    }
    const origin = b.closest("#found") ? {team:""} : {};
    if ("service" in d) await render("services", d.service, 0, true, key, origin);
    if (d.dependency) await render("packages",{query:d.dependency});
    if ("package" in d) await render("packages", d.package, 0, true, key, origin);
    if ("offset" in d) await render(page, currentFilter, Number(d.offset), currentDetail);
    if ("filter" in d) await render("links", d.filter);
    if (d.focus) await render("links",{focus:d.focus},0,false,key,origin);
    if (d.workspace) await render(d.view,"",0,false,d.workspace);
    if (d.open) await select(d.open);
    if (
      d.remove &&
      confirm(
        "Remove " +
          label(d.remove) +
          " from the list? The source and private index will remain on disk.",
      )
    ) {
      await api("remove", {}, "", d.remove);
      if (d.remove === key) await select("demo");
      else await render("repos");
    }
    if (d.cancel) {
      b.disabled = true;
      await api("cancel", {}, d.job, d.cancel);
      b.textContent = "Cancelling…";
    }
    if (d.removeExport && confirm("Remove all links for this export? Keep its JSON to restore it by reimporting.")) {
      await api("remove_export",{provider:d.removeExport,artifact:d.artifact});
      if (token===serial) await render("tools");
    }
    if (d.refresh) {
      if (d.tree!==undefined && !confirm("Use "+d.tree+" for "+d.group+" and refresh the whole workspace? The previous worktree leaves the index. Your files and local edits stay on disk.")) return;
      b.disabled = true;
      const args = d.tree !== undefined
        ? { switch: [d.group, d.tree] }
        : d.repo === undefined ? {} : { repos: [d.repo] };
      watchJob(d.refresh, null, args);
    }
    if (d.copy) {
      await navigator.clipboard.writeText(d.copy);
      b.textContent = "Copied";
    }
    if (b.id === "copy") {
      await navigator.clipboard.writeText(
        JSON.stringify({ mcpServers: { contextvoyage: info.mcp } }, null, 2),
      );
      b.textContent = "Copied";
    }
    if (b.id === "close") dialog.close();
    if (d.nodeImpact) {
      const offset = Number(d.start || 0);
      const result = await api("impact_summary",{node:d.nodeImpact,limit:10,offset});
      if (token !== serial) return;
      const step = (pos,title)=>`<button data-node-impact="${esc(d.nodeImpact)}" data-start="${pos}">${title}</button>`;
      const scope = d.nodeImpact.startsWith("column:") ?
        "<p>Named column dependencies across the workspace. Check possible uses separately in Database.</p>" : "";
      showDetail("<h2>Impact · "+esc(nodeLabel(d.nodeImpact))+"</h2>"+scope+impactBody(result)+
        (offset ? step(offset-10,"Previous") : "")+(result.next_offset!=null ? step(result.next_offset,"Next") : "")+more(result));
    }
    if (d.node) {
      const edgesFor = items => items.length ? items.map(e =>
        `<div class="list">${badge(relation(e.relation))} ${esc(nodeLabel(e.target===d.node ? e.source : e.target))}
        <br>${e.digest && !e.path.startsWith("@") ? fileButton(e,e.path+":"+e.line,e.line) : esc(e.path)}
        ${confidenceNote(e)}${e.body ? "<details><summary>Source</summary><pre>"+esc(e.body)+"</pre></details>" : ""}</div>`).join("") : "<p>None indexed</p>";
      const r = await api("expand_node", { node: d.node });
      if (token !== serial) return;
      showDetail(
        "<h2>" +
        esc(nodeLabel(d.node)) +
        "</h2>" +
        limited(r) +
        `<button data-node-impact="${esc(d.node)}">Impact of changing this</button>`+
        "<h3>Callers & incoming links</h3>" + (edgesFor(r.evidence.filter(e=>e.target===d.node))) +
        "<h3>Callees & outgoing links</h3>" + (edgesFor(r.evidence.filter(e=>e.source===d.node))) +
        [...new Map(r.evidence.filter(e=>e.digest && !e.path.startsWith("@")).map(e=>[e.path,e])).values()].map(e=>"<p>"+esc(e.path)+"</p>"+fileActions(e)).join("") +
        '<button data-focus="' +
        esc(d.node) +
        '">Focus graph</button> <button data-copy="' +
        esc(d.node) +
        '">Copy node ID</button>' +
        ($("#path") ? ` <button data-endpoint="node" data-value="${esc(d.node)}">Use as start</button>
          <button data-endpoint="end" data-value="${esc(d.node)}">Use as end</button>` : ""));
    }
    if (d.trace !== undefined) {
      const request = ++requestId;
      const { trace, environment } = info.traces[d.trace];
      const results = $("#results");
      $("#error").textContent = "";
      for (const choice of view.querySelectorAll("[data-trace]")) {
        choice.setAttribute("aria-pressed", choice === b);
      }
      results.innerHTML = '<p role="status">Reading trace…</p>';
      let r;
      try {
        r = await api("diagnose_incident", { trace, environment });
      } catch (err) {
        if (token === serial && request === requestId) {
          results.replaceChildren();
          fail(err);
        }
        return;
      }
      if (token !== serial || request !== requestId) return;
      results.innerHTML = incidentResult(trace, environment, r);
      const heading = results.querySelector("h2");
      heading.tabIndex = -1;
      heading.focus({preventScroll: true});
      results.scrollIntoView({block:"start"});
    }
  } catch (err) {
    if ((d.file || d.impactFile) && dialog.open) dialog.close();
    fail(err);
    if (d.refresh) {
      b.disabled = false;
      b.textContent = "Retry";
    }
  }
};
document.onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target,
    id = f.id,
    request = ++requestId,
    token = serial,
    a = Object.fromEntries(new FormData(f)),
    btn = f.querySelector("button"),
    old = btn.textContent;
  btn.disabled = true;
  btn.textContent = id === "add" ? "Indexing…" : "Working…";
  $("#error").textContent = "";
  if (id !== "draft") $("#results").innerHTML = "";
  if (id === "path") $("#pathResult").replaceChildren();
  try {
    if (id==="runtime-check") {
      const r=await api("reconcile",{...a,max_age_seconds:Number(a.max_age_seconds)});
      if (token===serial && request===requestId) $("#results").innerHTML=runtimeResult(r);
    }
    if (id === "add") {
      const scope = {repos_only:a.scope==="git"};
      if (a.team_name?.trim()) scope.team_name = a.team_name.trim();
      if (a.scope==="pick") {
        const picker=$("#pick-checkouts");
        if (!picker.querySelector("input")) {
          const result=await api("team_checkouts",{},a.path);
          if (token!==serial || f.elements.path.value!==a.path || f.elements.scope.value!=="pick") return;
          if (!result.names.length) throw Error("No immediate Git checkouts. Enter the parent folder.");
          picker.selection=result;
          picker.innerHTML='<p>Select repositories to index together. The saved list stays fixed on refresh.</p>'+
            (result.excluded.length ? "<p>Excluded directory names · "+esc(result.excluded.join(", "))+". Use contextvoyage init to change exclusions.</p>" : "")+
            (result.preserved.length ? "<p>Other folders and root files kept in scope · "+esc(result.preserved.join(", "))+"</p>" : "")+
            '<div class="dir-import">'+result.names.map(n=>`<label class="dir-check"><input type="checkbox" value="${esc(n)}" ${result.checked.includes(n)?"checked":""}>${esc(n)}</label>`).join("")+"</div>";
          return;
        }
        scope.selection_id=picker.selection.selection_id;
        scope.only=[...picker.querySelectorAll("input:checked")].map(el=>el.value);
        if (!scope.only.length) throw Error("Select at least one repository.");
      }
      const scan = await api("preview_scope",scope,a.path);
      let changes="";
      if (scope.only) {
        const result=$("#pick-checkouts")?.selection;
        if(!result || f.elements.path.value!==a.path || f.elements.scope.value!=="pick") return;
        const added=scope.only.filter(n=>!result.checked.includes(n));
        const removed=result.checked.filter(n=>!scope.only.includes(n));
        if (result.existing) changes=`Replace the saved selection with a fixed list?
Added · ${added.join(", ") || "None"}
Removed from the index · ${removed.join(", ") || "None"}
Git files on disk are unchanged.

`;
      }
      if (token!==serial || !confirm(changes+`Index ${scan.count} supported files under ${a.path}?
Repositories · ${scan.repositories.join(", ") || "None"}
Included · ${scan.only?.join(", ") || "All folders in scope"}
Skipped · ${scan.skipped.unsupported_files} unsupported files
Excluded directories · ${scan.exclude.join(", ")}
Examples
${scan.examples.join("\n")}

This stores searchable source in a private local index.`)) return;
      const r = await api("start_add", scope, a.path);
      await watchJob(r.key, token);
    }
    if (["graphify", "repowise"].includes(id)) {
      const input = {provider:id, attest:a.attest==="on"};
      const plan = await api("import",{...input,preview:true},a.path);
      if (token!==serial || !confirm(`Replace the ${id} projection?
${plan.links} links · ${plan.added} added · ${plan.removed} removed · ${plan.skipped} skipped · ${plan.duplicates} duplicates
Artifact SHA-256 · ${plan.artifact}
Keep the previous JSON to restore it.`)) return;
      const result = await api("import",{...input,artifact:plan.artifact,generation:plan.generation},a.path);
      if (token !== serial) return;
      await render("tools");
      $("#results").innerHTML = note(
        result.links +
          " links imported · " +
          result.skipped +
          " skipped · " +
          result.removed +
          " removed",
        result.skipped ? "warn" : "",
      );
      $("#results").scrollIntoView();
    }
    if (id === "draft") {
      const paths = changedPaths(a.paths);
      if (!paths.length || paths.length > 100) throw Error("Enter 1 to 100 file paths.");
      const result = await api("change_review", {paths, manifest:a.manifest});
      if (token === serial && request === requestId && allowReplacement()) {
        showEnterpriseDraft(result);
        $("#release-status").textContent = "";
      }
    }
    if (id==="finder") await findAnything(a.query);
    if (id === "files") await render("files", Object.fromEntries(Object.entries(a).filter(([,v]) => v.trim())));
    if (id === "database-search") {
      await render("database",{table:currentFilter.table,query:a.query.trim()});
      $("#database-search input")?.focus({preventScroll:true});
    }
    if (id === "catalog-filter") {
      const focused = document.activeElement?.name;
      await render(page, catalogFilters(f));
      if (page === "api" || page==="batches") {
        const field = $("#catalog-filter")?.elements.namedItem(focused || "query");
        field?.focus({preventScroll: true});
      }
    }
    if (id === "filter") await render(page,page==="architecture" ? a.query : a,0,currentDetail);
    if (id==="jump-line") {
      const line = Number(a.line);
      const review = await api("file_review",{path:f.dataset.path,digest:f.dataset.digest,line});
      if (token===serial && dialog.open) showDetail(reviewPage(review,0,line));
    }
    if (id === "compare") {
      btn.textContent="Indexing committed snapshots…";
      const r = await api("compare",a);
      if (token === serial && JSON.stringify(Object.fromEntries(new FormData(f))) === JSON.stringify(a))
        $("#results").innerHTML = comparison(r);
    }
    if (id === "path") {
      const r = await api("find_path", a);
      if (token !== serial || request !== requestId) return;
      $("#pathResult").innerHTML = panel(
        r.path_found ? "Path found" : "No path found in this search",
        limited(r) +
          (r.path_found && !r.evidence.length
            ? "Same node"
            : note("Weakest evidence on this path · "+r.path_confidence+"/4")+graph(r.evidence,true)+edges(r.evidence)),
      );
      wireGraph($("#pathResult"));
    }
    if (id === "search") {
      const args = {
        query: a.query, mode: a.mode, folder: a.folder, masks: a.masks,
        scope:a.scope, owner:a.owner, language:a.language, service:a.service, role:a.role,
        match_case: a.match_case === "on", whole_words: f.elements.whole_words.checked,
      };
      const recent = searchHistory.get(key) || [];
      const signature = JSON.stringify(args);
      searchHistory.set(key, [args, ...recent.filter(entry => JSON.stringify(entry) !== signature)].slice(0, 10));
      saveSearches();
      updateSearchHistory(f);
      await showSearch(args, [null], false, request);
    }
  } catch (err) {
    if (request === requestId && (token === serial || ["filter","files","import","catalog-filter"].includes(id))) fail(err);
  } finally {
    btn.disabled = false;
    btn.textContent = id==="add" && $("#pick-checkouts input") ? "Index selection" : old;
  }
};
if (!preview && key === "setup") deploymentSetup().catch(fail);
else render(preview?.initial).catch((err) =>
  key === "demo" ? fail(err) : select("demo").catch(fail),
);
