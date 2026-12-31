// Read-only adapter for the bundled Commerce workspace. No dashboard server is involved.
window.commercePreview = (() => {
  const data = window.commerceData;
  const pages = ["home", "directory", "map", "health", "symbols", "architecture", "files", "services", "connections",
    "links", "review", "planner", "impact", "api", "batches","database", "traces", "runtime", "search"];
  const enterprise = document.body.hasAttribute("data-enterprise");
  if (enterprise) pages.push("freshness");
  const narrow = matchMedia("(max-width: 600px)");
  const host = location.protocol === "file:" ? window : window.parent;
  const requested = new URLSearchParams(host.location.search).get("view");
  const initial = pages.includes(requested) ? requested : "home";
  const includes = (text, query = "") => text.toLowerCase().includes(query.trim().toLowerCase());

  function glob(mask, path) {
    const pattern = Array.from(mask), text = Array.from(path);
    let i = 0, j = 0, star = -1, retry = 0;
    while (i < text.length) {
      if (pattern[j] === "*") {
        star = j++;
        retry = i;
      } else if (pattern[j] === "?" || pattern[j] === text[i]) {
        i++;
        j++;
      } else if (star >= 0) {
        j = star + 1;
        i = ++retry;
      } else return false;
    }
    return pattern.slice(j).every(char => char === "*");
  }

  function searchScope({filters={}, folder="", masks=""}) {
    const maskList = masks.split(",").map(mask => mask.trim()).filter(Boolean);
    if (maskList.length > 32 || maskList.includes("!")) {
      throw Error("Use up to 32 comma-separated file masks. Add a pattern after !.");
    }
    const includes = maskList.filter(mask => !mask.startsWith("!"));
    const excludes = maskList.filter(mask => mask.startsWith("!")).map(mask => mask.slice(1));
    const directory = folder.trim().replace(/(.)\/+$/, "$1");
    if (directory && directory !== "." && directory.split("/").some(part => ["", ".", ".."].includes(part))) {
      throw Error("Use a folder relative to the workspace root, such as orders or orders/tests.");
    }
    return path => {
      const browse = data.team_views[filters.team]?.browse || data.browse;
      const file = browse.files.items.find(f=>f.path===path);
      if (!file || ["language","service","role"].some(k=>filters[k] && filters[k]!==file[k])) return false;
      if (filters.owner && !file.owners.includes(filters.owner)) return false;
      if ("scope" in filters && filters.scope!==(path.includes("/") ? path.split("/")[0] : ".")) return false;
      if (directory && directory !== "." && !path.startsWith(directory+"/")) return false;
      const matchesMask = mask => glob(mask, mask.includes("/") ? path : path.split("/").at(-1));
      return (!includes.length || includes.some(matchesMask)) && !excludes.some(matchesMask);
    };
  }

  function findInFiles(args) {
    const {query, match_case, whole_words, after} = args;
    const allows = searchScope(args);
    const literal = query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const word = "[\\p{L}\\p{N}_]";
    const pattern = new RegExp(whole_words ? `(?<!${word})${literal}(?!${word})` : literal, match_case ? "gu" : "giu");
    const files = [];
    let size = 0;
    for (const [path, source] of Object.entries(data.sources)) {
      if (after && path < after[0]) continue;
      if (!allows(path)) continue;
      const lines = source.split("\n"), hits = new Map();
      let line = 0, offset = 0;
      for (const match of source.matchAll(pattern)) {
        while (offset + lines[line].length < match.index) offset += lines[line++].length + 1;
        if (after && path === after[0] && line < after[1]) continue;
        if (!hits.has(line)) hits.set(line, []);
        hits.get(line).push([match.index - offset, match[0].length]);
      }
      for (const [line, spans] of hits) {
        if (size === 25) {
          const previous = files.at(-1);
          return {files, after:[previous.path, previous.matches.at(-1).line]};
        }
        if (files.at(-1)?.path !== path) files.push({path, digest:data.reviews[path].file.digest, matches:[]});
        const [first, last] = [Math.max(0, line - 2), Math.min(lines.length, line + 7)];
        const rows = lines.slice(first, last).map((text, i) => ({line:first + i + 1, text, spans:[]}));
        let endLine = line;
        for (const [start, length] of spans) {
          let i = line, column = start, remaining = length;
          while (remaining > 0 && i < last) {
            const text = lines[i], end = Math.min(text.length, column + remaining);
            if (column < end || column === text.length) {
              rows[i - first].spans.push([Array.from(text.slice(0, column)).length, Array.from(text.slice(0, end)).length]);
            }
            remaining -= end - column + 1;
            endLine = Math.max(endLine, i++);
            column = 0;
          }
        }
        files.at(-1).matches.push({line:line + 1, count:spans.length, clipped:false,
          lines:rows.slice(0, endLine - first + 3)});
        size++;
      }
    }
    return {files, after:null};
  }

  function run(action, args = {}, value) {
    const matches = (text) => includes(text, args.query);
    switch (action) {
      case "ticket": {
        const scenario = args.rename_topic ? "rename" : args.remove ? "remove" : "none";
        return data.tickets[scenario];
      }
      case "summary": {
        const files = data.team_views[args.team]?.browse.files;
        const search = args.search && files ? {...data.summary.search,
          ...Object.fromEntries(["folders","services","languages","owners","roles"].map(k=>[k,files[k]])),
          scopes:data.summary.search.scopes.filter(([root])=>files.items.some(f=>f.path.startsWith(root+"/")))} : data.summary.search;
        return {...data.summary, search, enterprise, directory:enterprise, governance: enterprise,
        workspace_team: enterprise ? null : data.summary.workspace_team,
        team_options: enterprise ? data.directory.teams.map(t=>["team:"+t.id,t.name]) : []};
      }
      case "organization":
        if (!enterprise || args.method !== "directory") throw Error("The Commerce sample is read-only.");
        return data.directory;
      case "dependency_map": {
        if (args.section === "unresolved") return data.unresolved;
        const maps = enterprise ? data.organization_dependencies : data.dependencies;
        const sample = maps[args.level || "repository"][args.section || "links"];
        if (args.focus && !sample.nodes.includes(args.focus)) throw Error("Choose an indexed Commerce name.");
        // Every Commerce relationship is one service hop from Orders.
        const filtered = sample.items.filter(r => (!args.kind || r.kind===args.kind) &&
          (!args.focus || (args.direction!=="dependents" && args.focus===r.source) ||
            (args.direction!=="dependencies" && args.focus===r.target)));
        const offset=args.offset||0, end=offset+(args.limit||50);
        const counts = new Map();
        for (const {source,target} of filtered) {
          const key = JSON.stringify([source,target]);
          if (!counts.has(key)) counts.set(key,{source,target,count:0});
          counts.get(key).count++;
        }
        const pairs = [...counts.values()].sort((a,b)=>b.count-a.count ||
          a.source.localeCompare(b.source) || a.target.localeCompare(b.target));
        return {...sample,pairs:pairs.slice(0,40),pairs_total:pairs.length,
          items:filtered.slice(offset,end),total:filtered.length,next_offset:end<filtered.length?end:null};
      }
      case "freshness": {
        const report = data.release.freshness;
        if (!args.team) return report;
        const id=args.team.slice(5);
        const names = new Set(data.directory.repositories.filter(r=>[r.primary,...r.contributors,...Object.values(r.paths)].includes(id)).map(r=>r.name));
        return {...report,repositories:report.repositories.filter(r=>names.has(r.name))};
      }
      case "governance_status": return data.release.policy;
      case "browse": {
        const f = args.filters || {}, report = (data.team_views[args.team]?.browse || data.browse)[args.section || args.view];
        const normalize = v => (v || "").toLowerCase().replace(/[^a-z0-9]/g,"");
        const items = report.items.filter(i=>{
          if (["role","language","service","kind","relation"].some(k=>f[k] && i[k]!==f[k])) return false;
          if (f.owner && !i.owners.includes(f.owner) || f.tests==="exclude" && i.test) return false;
          if (f.folder && !(f.folder==="." ? !i.path.includes("/") : i.path.startsWith(f.folder.replace(/\/$/,"")+"/"))) return false;
          if (args.view==="links") return (!f.source || i.source.startsWith(f.source+":")) &&
            (!f.type || i.target.startsWith(f.type+":")) && (!f.focus || [i.source,i.target].includes(f.focus)) &&
            includes([i.source,i.relation,i.target,i.path].join(" "),f.query);
          if (args.view==="symbols") return includes(i.path,f.path) && (normalize(i.name).includes(normalize(f.query)) ||
            normalize(i.name.split("_").map(s=>s[0]).join(""))===normalize(f.query));
          return includes(i.path,f.query) && (!f.status || i.statuses.includes(f.status));
        });
        if (f.sort) items.sort((a,b)=>String(a[f.sort==="owner"?"owners":f.sort]||"").localeCompare(String(b[f.sort==="owner"?"owners":f.sort]||"")) || a.path.localeCompare(b.path));
        if (args.view==="symbols" && f.query) items.sort((a,b)=>Number(normalize(b.name).startsWith(normalize(f.query)))-Number(normalize(a.name).startsWith(normalize(f.query))));
        return {...report,items,total:items.length};
      }
      case "database": {
        const pages = data.team_views[args.team]?.database || data.database;
        const page = pages.find(p=>p.table===(args.table||null) && p.column===(args.column||null));
        if (!page) throw Error("Choose an indexed Commerce table or column.");
        if (!args.query) return page;
        const words = args.query.toLowerCase().split(/\s+/).filter(Boolean);
        const items = page.items.filter(row=>{
          const table = row.table || page.table;
          const details = pages.filter(p=>p.table===table && p.column && (!row.column || p.column===row.column));
          return details.some(p=>p.items.some(e=>words.every(w=>includes(
            [table,p.column,e.path,e.source,e.target,e.service].join(" "),w))));
        });
        return {...page, items, total:items.length};
      }
      case "batches":
      case "api": {
        const {kind = action==="batches" ? "jobs" : "exposed", method = "", scope = null, tests = false, offset = 0} = args;
        const {sections, methods, scopes, scope_label, page_size, citations} = action==="batches" ? (enterprise ? data.organization_batches : data.batches) : enterprise ? data.organization_catalog : data.api;
        const tokens = (args.query || "").toLowerCase().trim().split(/\s+/).filter(Boolean);
        const items = [], f=args.filters || {};
        const available = sections[kind].filter(item=>item.evidence.some(e=>!f.team || e.teams.includes(f.team)));
        const evidenceRows=available.flatMap(item=>item.evidence).filter(e=>!f.team || e.teams.includes(f.team));
        const unique=k=>[...new Set(evidenceRows.flatMap(e=>e[k]))].sort();
        const facets={services:unique("service"),owners:unique("owners"),languages:unique("language"),roles:unique("role")};
        if (kind==="jobs") facets.roles=[...new Set(facets.roles.flatMap(role=>role.split(" · ")))].sort();
        for (const item of sections[kind]) {
          if (method && item.method !== method) continue;
          const evidence = item.evidence.filter(e =>
            (!f.owner || e.owners.includes(f.owner)) && (!f.team || e.teams.includes(f.team)) &&
            ["service","language"].every(k=>!f[k] || f[k]===e[k]) &&
            (!f.role || (kind==="jobs" ? e.role.split(" · ").includes(f.role) : f.role===e.role)) &&
            (scope === null || e.scope === scope) && (tests || !e.test) && (!args.unresolved || e.unresolved) &&
            tokens.every(t => `${item.method || ""} ${item.name} ${e.search}`.toLowerCase().includes(t)));
          if (evidence.length) items.push({...item, total: evidence.length, evidence: evidence.slice(0, citations)});
        }
        const counts = action==="batches" ? Object.fromEntries(Object.entries(sections).map(([key,rows])=>[
          key,rows.filter(item=>item.evidence.some(e=>(!f.team||e.teams.includes(f.team)) && (tests||!e.test) && (scope===null||scope===e.scope))).length
        ])) : undefined;
        return {counts,methods,available_methods:available.map(item=>item.method), scopes, scope_label, facets, items: items.slice(offset, offset + page_size),
          total: items.length, next_offset: offset + page_size < items.length ? offset + page_size : null};
      }
      case "expand_node": return data.nodes[args.node];
      case "file_review": {
        const review = data.reviews[args.path];
        if (!review) throw Error("Choose an indexed Commerce file.");
        const source = review.source;
        const start = Number.isInteger(args.line) && args.line > 0 ? args.line - 1 : 0;
        if (args.digest && args.digest !== review.file.digest) throw Error("Choose the current Commerce file.");
        return {...review, manifest_excerpt:data.manifest_excerpts?.[args.path]?.[start + 1] ?? null,
          source: source && {...source, line:start + 1,
          untrusted_lines: data.sources[args.path].split("\n").slice(start, start + 25).map(line => line.slice(0, 400))}};
      }
      case "services": {
        const services = (data.team_views[args.team]?.services || data.services).filter(s => matches(s.service + " " + s.root));
        const items = services.filter(s=>!args.status || s.unowned);
        items.sort((a,b)=>(args.sort==="risk" ? b.errors+b.unowned-a.errors-a.unowned : 0) ||
          a.service.localeCompare(b.service) || a.root.localeCompare(b.root));
        return {items,total:items.length};
      }
      case "service_map": return data.maps[args.root];
      case "connections": return enterprise ? data.organization_connections : data.connections;
      case "components": {
        const report = (data.team_views[args.team]?.reports || data.reports)[args.section];
        const items = report.items.filter(i => matches(i.root == null ? i.path : i.root + " " + i.name));
        if (args.query) items.sort((a,b) => Number(b.root === args.query) - Number(a.root === args.query));
        const focused = items[0];
        const cycle = focused?.dependencies.filter(dep=>dep.mutual) || [];
        return {...report, items, cycle, total: items.length};
      }
      case "reconcile": return data.runtime;
      case "diagnose_incident":
        return data.incidents[data.summary.traces.findIndex(t =>
          t.trace === args.trace && t.environment === args.environment)];
      case "plan_business_change": {
        const conditions = Array.isArray(args.conditions) ? args.conditions : [];
        const item = data.plans.find(({plan,capability}) => capability === (args.capability || "") &&
          plan.requirement === args.requirement && plan.conditions.join() === conditions.join());
        if (!item || (args.remove && !Object.hasOwn(item.removals,args.remove))) throw Error("Choose a sample proposal and conditions.");
        return args.remove ? {...item.plan, ...item.removals[args.remove]} : item.plan;
      }
      case "change_review":
      case "impact_summary": {
        if (args.node) return data.impacts[args.node];
        const paths = Array.isArray(args.paths) ? args.paths : [];
        const change = data.changes.find(change => change.paths.join("\n") === paths.join("\n"));
        if (!change) throw Error("Choose a sample Commerce change.");
        return change[action === "impact_summary" ? "result" : enterprise ? "enterprise" : "draft"];
      }
      case "find_in_files": return findInFiles(args);
      case "search_code": {
        const allows=searchScope(args);
        const terms = [...new Set(args.query.toLowerCase().match(/[\p{L}\p{N}]+/gu))];
        if (!terms.length) throw Error("Include searchable words");
        const results = [];
        for (const [path, source] of Object.entries(data.sources)) {
          if (!allows(path)) continue;
          const lines = source.split("\n");
          const text = (path + "\n" + source).toLowerCase();
          const coverage = terms.filter(term => text.includes(term)).length;
          if (!coverage) continue;
          const exact = lines.findIndex(matches);
          const index = exact >= 0 ? exact : Math.max(0, lines.findIndex(line => terms.some(term => includes(line, term))));
          const start = Math.max(0, index - 2);
          results.push({path, digest:data.reviews[path].file.digest, start:start + 1,
            line:index + 1, body:lines.slice(start, index + 3).join("\n"),
            score:coverage + Number(text.includes(args.query.trim().toLowerCase()))});
        }
        results.sort((a, b) => b.score - a.score);
        return {matches:results.slice(args.offset, args.offset+25), after:results.length > args.offset+25 ? args.offset+25 : null, truncated:false};
      }
      default: throw Error("Run contextvoyage web locally for this operation.");
    }
  }

  function choices(name, label, pairs) {
    const select = document.createElement("select");
    select.name = name;
    select.setAttribute("aria-label", label);
    for (const [value, text] of pairs) select.add(new Option(text, value));
    select.onchange = () => document.querySelector("#results").replaceChildren();
    return select;
  }

  function prepare(id) {
    const menu = document.querySelector("#sections");
    const url = new URL(host.location.href);
    if (id === "home") url.searchParams.delete("view");
    else url.searchParams.set("view", id);
    host.history.replaceState(host.history.state, "", url);
    const title = `${menu.selectedOptions[0].textContent} · ${enterprise ? "Enterprise" : "Teams"} Commerce demo`;
    document.title = host.document.title = title;
    narrow.onchange = id === "home" ? () => document.querySelector("nav [data-page=home]").click() : null;
    window.scrollTo(0, 0);
    if (id === "home" && !enterprise) {
      const title = document.querySelector("#view > .row");
      title.append(document.querySelector("#view .notice [data-page=impact]"));
      document.querySelector("#view .notice").remove();
      document.querySelector("#view > p").textContent = "Select a node to see how Orders connects to Shipping and Warehouse.";
      title.querySelector("button").className = "primary";
      const review = document.createElement("button");
      review.id = "review-order";
      review.dataset.file = "orders/api.py";
      review.textContent = "Review orders/api.py";
      title.querySelector("h1").after(review);
    }
    if (id === "directory") {
      const hint = document.querySelector("#view > p");
      hint.textContent = "This sample is read-only. ";
      const guide = document.createElement("a");
      guide.id = "workspace-guide";
      guide.href = enterprise ? "organization.html#remove-ownership-or-delete-a-registration" :
        "small-team.html#change-a-saved-workspace";
      guide.target = "_top";
      guide.textContent = enterprise ? "How to delete a team or repository registration" :
        "How to add or remove repositories and delete a workspace";
      hint.append(guide);
    }
    if (id==="runtime") for (const input of document.querySelectorAll("#runtime-check input")) input.readOnly=true;
    if (id === "review") {
      const field = document.querySelector("#draft textarea");
      const select = choices("paths", enterprise ? "Sample change" : "Sample changed files",
        data.changes.map(c => [c.paths.join("\n"), c.paths.join(" + ")]));
      select.value = "orders/api.py";
      if (!enterprise) {
        select.id = field.id;
        select.required = true;
        select.setAttribute("aria-describedby", field.getAttribute("aria-describedby"));
        select.removeAttribute("aria-label");
        select.onchange = null;
      }
      field.replaceWith(select);
    }
    if (id === "impact") {
      const requirement = choices("requirement", "Sample proposal",
        [...new Set(data.plans.map(p=>p.plan.requirement))].map(value => [value, value]));
      const conditions = choices("conditions", "Order conditions",
        [...new Set(data.plans.map(p=>p.plan.conditions.join(",")))].map(value=>[value,value.replaceAll(",",", ").replaceAll("_"," ") || "No conditions"]));
      const paths = choices("paths", "Sample changed files",
        data.changes.map(c => [c.paths.join("\n"), c.paths.join(" + ")]));
      const retirement = choices("retirement", "Proposed removal (optional)",
        [["","None"], ["topic:order.cancelled","order.cancelled event"], ["route:POST /v1/orders/cancel","POST /v1/orders/cancel"]]);
      retirement.setAttribute("aria-describedby", "removal-hint");
      for (const [field, select] of [["impact-remove", retirement], ["impact-requirement", requirement], ["impact-conditions", conditions], ["impact-paths", paths]]) {
        select.id = field;
        select.onchange = null;
        select.removeAttribute("aria-label");
        document.getElementById(field).replaceWith(select);
      }
      paths.value = "orders/api.py";
    }
    if (id === "architecture" && document.querySelector('[data-section="guide"][aria-pressed="true"]'))
      document.querySelector("#filter").remove();
    if (id === "health") document.querySelector('[data-section="changes"]').remove();
    if (id === "search") {
      const results = document.querySelector("#results");
      const observer = new MutationObserver(() => {
        if (results.childElementCount) results.scrollIntoView({block:"nearest"});
      });
      observer.observe(results, {childList:true});
    }
  }

  document.querySelector("header").hidden = true;
  document.querySelector("aside .brand").remove();
  document.querySelector("aside .bottom").textContent = "Synthetic Commerce data · Read-only";
  document.querySelector("aside label").remove();
  document.querySelector("#project").hidden = true;
  return {host, pages, run, prepare, initial, narrow, scenarios:enterprise ? null : data.scenarios};
})();
