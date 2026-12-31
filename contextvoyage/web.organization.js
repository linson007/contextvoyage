"use strict";

// The workspace, authenticated gateway and offline Commerce sample supply separate transports.
const DirectoryUI = (() => {
  const h = value => String(value ?? "").replace(/[&<>"']/g,
    c => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[c]);
  const list = value => value.split(/[,\n]/).map(v => v.trim()).filter(Boolean);
  const when = time => time ? new Date(time * 1000).toLocaleString() : "No check yet";
  const countLabel = (n,unit,plural=unit+"s") => n+" "+(n===1?unit:plural);
  const status = text => '<span class="badge ' +
    (["indexed", "published"].includes(text) ? "good" : ["failed", "stale", "rejected"].includes(text) ? "bad" : "") +
    '">' + h(text) + '</span>';
  const button = (action, text, value = "", style = "") =>
    `<button type="button" data-do="${action}" data-value="${h(value)}" class="${style}">${h(text)}</button>`;
  const group = (label, body, extra = "") =>
    `<section class="panel"><div class="row"><h2>${h(label)}</h2>${extra}</div>${body}</section>`;
  const select = (name, title, choices, selected = "") =>
    `<label>${h(title)}<select name="${name}">${choices.map(([value, label]) =>
      `<option value="${h(value)}"${String(value) === String(selected) ? " selected" : ""}>${h(label)}</option>`
    ).join("")}</select></label>`;
  const input = (name, title, value = "", attrs = "") =>
    `<label>${h(title)}<input name="${name}" value="${h(value)}" ${attrs}></label>`;
  const area = (name, title, values, hint = "") =>
    `<label>${h(title)}<textarea name="${name}" rows="2" placeholder="${h(hint)}">${h(values.join("\n"))}</textarea></label>`;
  const submit = title => `<button type="submit" class="primary">${h(title)}</button>`;
  const form = (name, body, title) =>
    `<form data-task="${name}">${body}<div class="actions dir-submit">${submit(title)}</div></form>`;
  const metric = (name, value, action, target) =>
    `<button type="button" data-do="${action}" data-value="${h(target)}" class="dir-metric">${h(name)}<strong>${h(value)}</strong></button>`;
  const tabs = (entries, selected, action) =>
    '<div class="dir-tabs" role="group">' + entries.map(([id, name]) =>
      `<button type="button" data-do="${action}" data-value="${id}" aria-pressed="${id === selected}">${h(name)}</button>`).join("") + '</div>';
  const warn = text => `<div class="notice warn">${h(text)}</div>`;
  const levels = [["repository","Repositories"],["team","Teams"],["service","Services"],["unresolved","Unresolved"]];
  const clean = name => name.replace(/^team:/,"");
  const pageSize = 25;
  const pager = (action, offset, total, size = pageSize) => total > size ?
    `<div class="actions dir-pager">${offset ? button(action,"Previous",Math.max(0,offset-size)) : ""}
    <small>${offset+1}–${Math.min(offset+size,total)} of ${total}</small>
    ${total > offset+size ? button(action,"Next",offset+size) : ""}</div>` : "";

  function diagram(pairs, total) {
    if (!pairs?.length) return "";
    const edges = pairs;
    const column = field => [...new Set(edges.map(e => e[field]))];
    const left = column("source"), right = column("target");
    const heaviest = Math.max(...edges.map(e => e.count));
    const node = (name, group) => {
      const count = edges.filter(e => e[group] === name).reduce((n, e) => n + e.count, 0);
      return `<button type="button" data-do="focus" data-value="${h(name)}" title="${h(name)}">
        <strong>${h(clean(name)).replaceAll("/", "/<wbr>")}</strong><span>${count} ${count === 1 ? "link" : "links"}</span></button>`;
    };
    const point = (nodes, name) => (nodes.indexOf(name) + 0.5) * 100 / nodes.length;
    const paths = edges.map(({source, target, count}) => {
      const a = point(left, source), b = point(right, target);
      return `<path d="M0 ${a} C44 ${a} 56 ${b} 100 ${b}" stroke-width="${(1 + 3 * count / heaviest).toFixed(1)}" vector-effect="non-scaling-stroke"><title>${h(clean(source))} → ${h(clean(target))} · ${count}</title></path>`;
    }).join("");
    return `<div class="dir-legend"><span>Consumers</span><span>Depend on →</span><span>Providers</span></div>
      <div class="dir-network">
        <div>${left.map(n => node(n, "source")).join("")}</div>
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${paths}</svg>
        <div>${right.map(n => node(n, "target")).join("")}</div>
      </div><small>Consumer → provider · Line weight is the number of links · Select a node to focus the map.${total > edges.length ? " Showing the " + edges.length + " busiest of " + total + " pairs." : ""}</small>`;
  }

  function healthDetails(analysis) {
    if (!analysis) return "<small>Analysis unknown · no parser report</small>";
    if (analysis.status === "ok" && analysis.coverage === "contract_only") return "<small>Contract only · no supported implementation files</small>";
    if (analysis.status === "ok") return `<small>${countLabel(analysis.files,"visible file")} · no reported parse errors</small>`;
    if (analysis.status === "unknown") return `<p>Analysis unknown · ${h(analysis.reason)}</p>`;
    const sites = (analysis.examples || []).map(f=>`<li><code>${h(f.path)}${f.line ? ":"+f.line : ""}</code></li>`).join("");
    return `<details class="analysis-issue"><summary>${status("Degraded")} ${countLabel(analysis.parse_errors,"parse error")}</summary>
      <p>Missing links may be caused by an unparsed file. Repair the input and publish the corrected revision.</p>
      ${sites ? "<ul>"+sites+"</ul>" : ""}${analysis.truncated ? "<p>Showing the first eight files.</p>" : ""}
      ${analysis.reason ? "<p>"+h(analysis.reason)+"</p>" : ""}</details>`;
  }

  function coverage(counts) {
    if (!counts) return "";
    const issues = counts.issues || [];
    return `<div class="analysis-coverage"><p>${counts.indexed} indexed · ${counts.missing} missing · ${counts.stale} stale or pending · ${counts.degraded} degraded · ${counts.unknown} analysis unknown</p>
      ${issues.map(r=>`<div class="list"><strong>${h(r.name)}</strong> · ${h(r.status)}
        ${r.revision ? "<code>"+h(r.revision.slice(0,12))+"</code>" : ""}
        ${healthDetails(r.analysis)}</div>`).join("")}
      ${counts.truncated ? "<p>Showing the first 50 repositories needing attention.</p>" : ""}</div>`;
  }

  function mapView(data, options, cite) {
    const {level, focus, direction, depth, kind, offset} = options;
    const picker = tabs(levels,level,"level");
    if (level === "unresolved") {
      const names = data.missing_names.map(r => `<div class="list row"><b>${h(r.name)}</b>${status(r.calls+" calls")}</div>`);
      return picker + group("Unresolved targets", `<p>${h(data.scope)}</p>` +
        (data.items.map(r => `<div class="list"><strong>${h(r.target)}</strong><p>${h(r.service)} · ${cite(r)}</p></div>`).join("") ||
          "<p>No unresolved edges recorded. Dynamic calls and unindexed code can still be missing.</p>") +
        pager("map-page", offset, data.total), status(data.total)) +
        group("Service names without an indexed provider", names.join("") || "<p>No missing service names recorded.</p>",
          data.names_truncated ? status("First 100 names") : "");
    }
    const placeholder = level === "team" ? "team:shop/orders" : "orders";
    const filters = `<form class="dir-filters" data-task="map">
      <label>Focus on a ${h(level)}<input name="focus" list="dir-nodes" value="${h(focus)}" placeholder="All · e.g. ${placeholder}" autocomplete="off"></label>
      <datalist id="dir-nodes">${data.nodes.map(n => `<option value="${h(n)}"></option>`).join("")}</datalist>
      ${select("direction", "Direction", [["both","Both"],["dependencies","Depends on"],["dependents","Used by"]],direction)}
      ${select("depth","Service depth",[[1,"Direct"],[2,"2 hops"],[4,"4 hops"],[8,"8 hops"]],depth)}
      ${select("kind","Relationship", [["","All types"],["api","API"],["event","Event"],["grpc","gRPC"],["database","Database"],["artifact","File exchange"],["package","Package"],["code","Code"]],kind)}
      ${submit("Trace")}${button("level","Reset",level)}</form>`;
    const hints = [
      data.nodes_truncated && "Suggestions show the first 200 names. Enter any exact visible name.",
      data.truncated && "Analysis reached the link limit. Counts may be incomplete.",
      data.counts.parse_errors && data.counts.parse_errors+" files have parse errors.",
      level === "team" && data.counts.unowned_services && data.counts.unowned_services+" services have files without owners.",
    ].filter(Boolean);
    const evidence = data.items.map(row => {
      const names = values => values.map(clean).join(", ") || "Unassigned";
      const owners = names(row.consumer.owners)+" → "+names(row.provider.owners);
      const teams = names(row.consumer.teams)+" → "+names(row.provider.teams);
      const paths = row.evidence.map(e => `<span>${cite(e)} · ${h(e.relation)} · ${h(e.quality)}</span>`).join("");
      return `<div class="dir-edge list"><div class="row"><b>${h(clean(row.source))} → ${h(clean(row.target))}</b>
          <div>${status(row.kind)} ${status(row.hops === 1 ? "Direct" : row.hops+" hops")}</div></div>
        <code>${h(row.contract)}</code><p>${h(row.consumer.service)} → ${h(row.provider.service)}</p>
        ${row.evidence.some(e=>e.ambiguous_implementation)?warn("Multiple implementations match this operation. Check the handler."):""}
        ${level!=="team" ? "<p>Teams · "+h(teams)+"</p>" : ""}
        ${owners!==teams ? "<p>File owners · "+h(owners)+"</p>" : ""}
        ${row.provider_candidates>1?warn(row.provider_candidates+" visible providers match this contract. Verify the intended handler."):""}
        <div class="dir-proof">${paths}</div></div>`;
    }).join("");
    const isolated = !data.items.length ? `<p>No matching connections. Check the direction, indexed repositories and ownership.</p>` : "";
    return picker + group(focus ? "Links for " + clean(focus) : "Consumer and provider map",
      filters + coverage(data.counts.coverage) +
      (data.counts.metadata_only?.length ? warn("Metadata only · " + data.counts.metadata_only.join(", ")) : "") + (data.counts.api_evidence ? `<p>${h(data.counts.api_evidence)}</p>` : "") + (hints.length ? warn(hints.join(" ")) : "") + diagram(data.pairs, data.pairs_total) + isolated +
      `<p class="dir-foot">${h(data.scope)}</p>`, status(data.total + (data.total===1 ? " link" : " links"))) +
      (evidence ? group("Relationship evidence", evidence + pager("map-page",offset,data.total)) : "");
  }

  function settingsForm(data) {
    const s = data.settings || {interval:3600,stale_after:86400,administrators:[]};
    return group(data.settings ? "Organization settings" : "1 · Create your organization",
      `<p>Choose the organization name and freshness policy. Enter seconds or 0 to disable a timer.</p>` +
      form("configure",
        input("name","Organization name",s.name,'required maxlength="120" placeholder="Commerce"') +
        `<div class="dir-fields">${input("interval","Refresh managed repositories every",s.interval,'required type="number" min="0" max="31536000"')}
        ${input("stale_after","Flag snapshots older than",s.stale_after,'required type="number" min="0" max="31536000"')}</div>` +
        area("administrators","Organization administrators · gateway caller IDs",s.administrators,"One 64-character ID per line") +
        '<p>Remote administration also requires the contextvoyage:admin scope and full repository grants. The local operator retains access.</p>' +
        `<label class="dir-check"><input type="checkbox" name="enforce_access" ${s.enforce_access?"checked":""}>Require explicit team access in addition to gateway grants</label>
        <p>Grant repository access and assign members before enabling this. Empty access lists deny all gateway readers.</p>`,
        data.settings ? "Save settings" : "Create organization"));
  }

  const deleteTeam = id => button("remove-team","Delete team",id,"workspace-danger");
  const deleteRegistration = name => button("remove-repository","Delete registration",name,"workspace-danger");

  function teamForm(team = {}) {
    return group(team.id ? "Edit team" : "Add a team",
      form("teams", `<div class="dir-fields">${input("id","Team ID",team.id,team.id ? "readonly" : 'required placeholder="shop/orders"')}
        ${input("name","Display name",team.name,'required placeholder="Order management"')}</div>` +
        area("owners","Team owners · gateway caller IDs",team.owners || [],"One ID per line") +
        area("members","Members · gateway caller IDs",team.members || [],"One ID per line") +
        '<p>Owners with contextvoyage:manage can schedule jobs for their primary repositories. Membership alone does not grant access.</p>',
        team.id ? "Save team" : "Create team"),
      team.id ? deleteTeam(team.id) : "");
  }

  const teamChoices = data => [["","Unassigned"],...data.teams.map(t=>[t.id,t.name+" · "+t.id])];
  function repoForm(data, repo, operator) {
    const source = repo.registered ? `<p>Source · ${h(repo.provider ? repo.provider+" / "+repo.project : "Signed CI publication")}</p>` :
      (data.providers.length ? `<div class="dir-fields">${select("provider","Indexing source",[["","Signed CI publication"],...data.providers.map(p=>[p,p])])}
         ${input("project","Provider project","","placeholder=\"Repository name by default\"")}</div>` : '<p>Expected from a signed CI publisher. Set up a Git integration to use managed indexing.</p>');
    const overrides = Object.entries(repo.paths || {}).map(([p,t]) => p+" = "+t);
    return group(repo.registered ? "Edit repository" : "Register a repository",
      form("repositories", `<div class="dir-fields">${input("name","Repository name",repo.name,repo.name ? "readonly" : 'required placeholder="order-service"')}
      ${select("primary","Primary team",teamChoices(data),repo.primary)}</div>` + source +
      area("contributors","Contributing teams · team IDs",repo.contributors || [],"shop/platform") +
      area("paths","Ownership overrides · one relative file or folder per line",overrides,"packages/payments = shop/payments") +
      area("access","Teams allowed to read · team IDs",repo.access || [],"Fill before enforcing team access") +
      '<p>Separate IDs with commas or new lines. The map uses assigned teams. File reviews retain indexed owners. Path assignments override both.</p>' +
      (repo.managed ? `<label class="dir-check"><input type="checkbox" name="enabled" ${repo.enabled?"checked":""}>Enable managed indexing</label>` : ""),
      repo.registered ? "Save repository" : "Register repository"),
      operator && repo.registered ? deleteRegistration(repo.name) : "");
  }

  function discovery(data, kind, selection, primary="") {
    if (!data.admin) return "";
    const teams = kind==="teams";
    if (!data.providers.length) return group("Git integrations",
      "<p>Configure an approved GitHub, GitLab or catalog provider on the operator host to discover "+kind+". CLI imports also accept reviewed JSON.</p>");
    const picker = `<form data-task="discover" class="dir-filters">${select("provider","Git provider",data.providers.map(p=>[p,p]),selection?.provider)}
      ${submit("Discover "+kind)}</form>`;
    if (!selection) return group("Git integrations",picker);
    const existing = new Set(teams ? data.teams.map(t=>t.id) : data.repositories.filter(r=>r.registered).map(r=>r.name));
    const items = selection.items.map((r,i) => {
      const key = teams ? r.id : r.name;
      return `<label class="dir-check"><input type="checkbox" name="picked" value="${i}" ${existing.has(key)?"disabled":""}>
        ${h(key)} · ${h(teams?r.name:r.project)} ${existing.has(key)?"(registered)":""}</label>`;
    });
    const review = items.length ? form("import",
      `<div class="actions">${button("toggle","Select all available")}${button("clear","Clear selection")}</div>
       <div class="dir-import">${items.join("")}</div>` +
       (teams?"":select("primary","Assign selected projects to",teamChoices(data),primary)),"Import selected "+kind) :
       "<p>No visible matches from this provider.</p>";
    return group("Git integrations",picker+`<div class="dir-discovered">
      <p>${h(selection.provider)} · ${items.length} found</p>${review}</div>`);
  }

  function roster(data, {offset,query}, connections) {
    const matches=data.teams.filter(t=>(t.name+" "+t.id).toLowerCase().includes(query.toLowerCase()));
    const filter=data.teams.length ? `<form data-task="find-team" class="dir-filters">
      ${input("query","Team name or ID",query)}${submit("Find team")}${button("tab","Clear","teams")}</form>` : "";
    const items = matches.slice(offset,offset + pageSize).map(t=>{
      const repos = data.repositories.filter(r=>r.primary===t.id || r.contributors.includes(t.id) || Object.values(r.paths).includes(t.id));
      const controls = (data.admin ? button("team","Edit team",t.id) : "") +
        (repos.some(r=>r.revision) ? button("team-map","Team map","team:"+t.id) +
          (connections ? button("team-links","Connections","team:"+t.id) : "") : "");
      return `<div class="list"><div class="row"><b>${h(t.name)}</b>${status(t.id)}</div>
        <p>${countLabel(repos.length,"repository","repositories")}${data.admin ? " · "+countLabel(t.owners.length,"owner")+" · "+countLabel(t.members.length,"member") : ""}</p>
        <div class="actions">${button("team-filter","View repositories",t.id)}${controls}${data.admin ? deleteTeam(t.id) : ""}</div></div>`;
    });
    const empty = query ? "No matching teams." : "Add the teams that maintain your software before registering repositories.";
    return group("Team directory", filter + (items.join("") || "<p>"+empty+"</p>"),
      status(countLabel(matches.length,"team")))+pager("list-page",offset,matches.length);
  }

  // These predicates mirror organization.inventory. A snapshot is counted only
  // for registered repositories, even if the graph still holds older publications.
  const repositoryFilters = [
    ["", "All repositories", () => true],
    ["registered", "Registered", r=>r.registered],
    ["indexed", "With snapshots", r=>r.registered && r.revision],
    ["unassigned", "Unassigned", r=>!r.primary],
    ["unregistered", "Unregistered", r=>!r.registered],
    ["attention", "Needs attention", r=>r.status!=="indexed" || r.analysis?.status!=="ok" ||
      !r.registered || !r.primary || ["failed","retry","paused","cancelled"].includes(r.job?.phase)],
    ["missing", "Missing snapshot", r=>r.status==="missing"],
    ["stale", "Stale, pending or rejected", r=>["stale","pending","rejected"].includes(r.status)],
    ["degraded", "Degraded analysis", r=>r.analysis?.status==="degraded"],
    ["unknown", "Unknown analysis", r=>r.revision && (!r.analysis || r.analysis.status==="unknown")],
    ["active", "Running, queued or retrying", r=>["running","queued","retry"].includes(r.job?.phase)],
    ["failed", "Failed jobs", r=>r.job?.phase==="failed"],
    ["paused", "Paused or cancelled", r=>["paused","cancelled"].includes(r.job?.phase)],
    ["managed", "Managed Git", r=>r.managed],
    ["ci", "CI publishers", r=>r.registered && !r.managed],
  ];
  function matchingRepositories(data, {filter,query}) {
    const match = filter.startsWith("team:")
      ? r=>[r.primary,...r.contributors,...Object.values(r.paths)].includes(filter.slice(5))
      : repositoryFilters.find(([id])=>id===filter)[2];
    const term = query.toLowerCase();
    return data.repositories.filter(r=>match(r) && r.name.toLowerCase().includes(term));
  }
  const canQueue = r=>r.operate && r.job && !["queued","running","paused"].includes(r.job.phase);
  const clampPage = (offset,total)=>Math.min(offset, Math.max(0,Math.floor((total-1)/pageSize)*pageSize));

  function repositoryList(data, state, operator) {
    const {filter,query,tab} = state;
    const jobs = tab === "jobs";
    const filters = [...repositoryFilters, ...data.teams.map(t=>["team:"+t.id,t.name])];
    if (!filters.some(([id])=>id===filter)) filters.push([filter,"Unavailable team · "+clean(filter)]);
    const filtered = matchingRepositories(data,state);
    state.offset = clampPage(state.offset,filtered.length);
    const offset = state.offset;
    const fields = `<form data-task="filter" class="dir-filters">
      ${input("query","Repository name",query)}${select("filter","Show",filters,filter)}
      ${submit("Filter")}${button("tab","Clear",tab)}</form>`;
    const entries = filtered.slice(offset,offset+pageSize).map(r=>{
      const job = r.job;
      const controls = [];
      if (r.revision) controls.push(button("repo-map","Trace links",r.name));
      if (!jobs && data.admin && data.teams.length) controls.push(button("repo",r.registered?"Edit repository":"Register",r.name));
      if (!jobs && operator && filter.startsWith("team:") && [r.primary,...r.contributors].includes(filter.slice(5)))
        controls.push(button("detach","Remove from team",r.name));
      if (!jobs && operator && data.admin && r.registered) controls.push(deleteRegistration(r.name));
      if (jobs && job && r.operate && !["running","paused"].includes(job.phase)) {
        if (["queued","retry"].includes(job.phase)) controls.push(button("cancel","Cancel job",r.name));
        if (job.phase!=="queued") controls.push(button("queue",["failed","retry"].includes(job.phase)?"Retry now":"Index now",r.name));
      }
      const name = !jobs && data.admin && data.teams.length ?
        `<label class="dir-check"><input type="checkbox" value="${h(r.name)}" name="chosen">${h(r.name)}</label>` :
        `<strong>${h(r.name)}</strong>`;
      const details = [];
      if (r.contributors.length) details.push("Contributors · "+r.contributors.join(", "));
      if (r.access?.length) details.push("Team access · "+r.access.join(", "));
      if (r.project) details.push("Git project · "+r.provider+" / "+r.project);
      for (const [path,team] of Object.entries(r.paths)) details.push(path+" → "+team);
      const jobText = job ? `<p>Attempt ${job.attempts} · ${job.phase==="running" ? "Started "+when(job.started) :
        job.due && !["cancelled","paused"].includes(job.phase) ? "Next check "+when(job.due) : "No scheduled check"}</p>` +
        (job.error ? warn(job.error) : "") : "";
      return `<div class="list dir-repo"><div class="row">${name}<div>${status(r.status)} ${job && job.phase!==r.status ?status(job.phase):""}</div></div>
        <p>${h(r.primary || "Unassigned")} · ${r.registered ? r.managed?"Managed Git":"CI publication" : "Unregistered"}</p>
        <p><code>${h(r.revision?.slice(0,12)||"No applied commit")}</code> · ${r.checked ? "Last checked " : ""}${h(when(r.checked))}</p>
        ${r.revision ? healthDetails(r.analysis) : ""}
        ${r.uncertain ? warn("Branch head uncertain. Verify the upstream ref and reconcile the hub.") : ""}
        ${r.target && !r.uncertain && r.target!==r.revision ? "<p>Awaiting revision <code>"+h(r.target.slice(0,12))+"</code></p>" : ""}
        ${jobs ? jobText : details.length ? "<details><summary>Ownership and source</summary>" + details.map(line=>"<p>"+h(line)+"</p>").join("")+"</details>" : ""}
        <div class="actions">${controls.join("")}</div></div>`;
    });
    const eligible = jobs ? filtered.filter(canQueue) : [];
    const controls = eligible.length ? button("queue-all","Queue matching ("+eligible.length+")") : "";
    const review = eligible.length>8 ?
      `<details class="queue-preview"><summary>Review all ${eligible.length} queue targets</summary>
        <p>${eligible.map(r=>h(r.name)).join(", ")}</p></details>` : "";
    const bulk = !jobs && data.admin && data.teams.length && entries.length ?
      `<div class="dir-filters">${button("all","Select page")}
      ${select("primary","Primary team for selection",teamChoices(data))}${button("assign","Assign selected")}</div>` +
      (filtered.some(r=>!r.registered) ? "<p>Assigning unregistered publications also registers them as CI repositories.</p>" : "") : "";
    const managed = jobs && data.repositories.some(r=>r.managed);
    const workerHelp = operator && managed && !data.worker ?
      warn("This dashboard has no Git worker. Queued jobs wait for a worker for this organization." +
        (data.repositories.some(r=>r.provider==="local") ?
          " For local checkouts, run contextvoyage init from the original checkout parent and enable Git discovery and indexing, or start the existing worker." :
          " Start the worker with the organization’s original provider settings.")) : "";
    const help = jobs ? workerHelp +
      (eligible.length ? "<p>Queue matching includes eligible managed repositories on all filtered pages. Already queued, running and paused jobs are excluded.</p>" : "") +
      `<p>${data.worker ? h(data.worker) + " " : ""}CI publishers run independently.
        Published jobs still need synchronization on the query host.</p>` : "";
    return group(jobs?"Indexing jobs":"Repository inventory",
      help + fields + review + bulk + (entries.join("") || (filter || query ?
        "<p>No matching repositories. Clear the filters to view the full list.</p>" : "<p>No repositories in this directory yet.</p>")) +
      pager("list-page",offset,filtered.length),
      `<div class="actions">${status(countLabel(filtered.length,"match","matches")+" of "+data.repositories.length)}${controls}${button("reload","Refresh")}</div>`);
  }

  const healthFilters = [
    ["failed","failed jobs"], ["missing","missing"], ["stale","stale, pending or rejected"],
    ["degraded","degraded"], ["unknown","analysis unknown"], ["active","active or queued"],
    ["unregistered","unregistered publications"], ["unassigned","unassigned"]
  ];
  const healthTab = filter=>["active","failed","indexed"].includes(filter) ? "jobs" : "repositories";
  function healthLinks(counts, home=false) {
    const links = healthFilters.map(([id,name])=>{
      if (!counts[id] || (id==="unassigned" && !home)) return "";
      const label = counts[id]+" "+(counts[id]===1 ? name.replace(/s$/,"") : name);
      return home
        ? `<button data-page="directory" data-directory-tab="${healthTab(id)}" data-directory-filter="${id}">${h(label)}</button>`
        : button("inventory",label,id);
    }).join("");
    return links ? '<div class="actions analysis-health">'+links+'</div>' : "";
  }

  const overview = data => {
    const c = data.counts;
    const stages = [
      [true, "Organization", "settings"],[c.teams, "Teams", "teams"],
      [c.registered && !c.unassigned,"Repositories","repositories"],
      [c.indexed && c.indexed===c.registered && !c.stale && !c.active && !c.failed && !c.degraded && !c.unknown, "Indexing", "jobs"],
    ];
    return `<div class="dir-stats">${metric("Teams",c.teams,"tab","teams")}${metric("Registered",c.registered,"inventory","registered")}
      ${metric("With snapshots",c.indexed,"inventory","indexed")}${metric("Unassigned",c.unassigned,"inventory","unassigned")}</div>` +
      (data.admin ? group("Onboarding", '<div class="dir-stages">' + stages.map(([complete,label,tab], i)=>
        button("tab",(complete?"✓ ":i+1+" · ")+label,tab,complete?"dir-done":"")).join("")+"</div>" +
        "<p>Connect teams to repositories, then check their publications or managed Git jobs.</p>") : "") +
      group("Index health",healthLinks(c) + `
        <progress aria-label="Repository snapshots" max="${c.registered||1}" value="${c.indexed}"></progress>
        <p>${c.registered ? c.indexed+" of "+c.registered+" registered repositories have an applied revision. Older evidence may remain while updates are pending." : "No repositories registered yet."}</p>
        <div class="actions">${button("tab","Check jobs","jobs")}${button("open-map","Repository map","repository")}${button("open-map","Team map","team")}</div>`,
        button("reload","Refresh"));
  };

  function mount(root, config) {
    const {request,cite} = config;
    let data, selection, editing, message="", generation, serial=0, timer, activeButton=null;
    const state = {tab:config.tab || "overview",offset:0,filter:"",query:"",before:null,...config.listState};
    const map = {level:config.level||"repository", focus:config.focus||"",direction:"both",depth:1,kind:"",offset:0,...config.mapState};
    root.classList.add("dir-ui");
    root.innerHTML='<div class="dir-error" role="alert"></div><div class="dir-body">Reading inventory…</div>';
    const body = root.querySelector(".dir-body");
    const error = root.querySelector(".dir-error");
    const active = () => root.isConnected && body.isConnected;
    const set = html => {
      if (!active()) return;
      body.innerHTML = html;
      config.onView?.(state.tab==="map" ? {mapState:{...map}} : {listState:{...state}});
      error.textContent = "";
    };
    const reset = tab => {
      selection = editing = null;
      Object.assign(state,{tab,offset:0,query:"",filter:"",before:null});
    };
    const mapArgs = () => {
      if (map.level==="unresolved") return {section:"unresolved",offset:map.offset,limit:pageSize};
      const args = {level:map.level,offset:map.offset,limit:pageSize};
      if (map.focus) Object.assign(args,{focus:map.focus,direction:map.direction,depth:map.depth});
      if (map.kind) args.kind=map.kind;
      return args;
    };
    function filterChanged() {
      const controls = body.querySelector('form[data-task="filter"]')?.elements;
      return controls && (controls.query.value!==state.query || controls.filter.value!==state.filter);
    }
    let pollDelay=3000;
    const draw = async (reload=false) => {
      clearTimeout(timer);
      const token = ++serial;
      if (state.tab==="map") {
        const args=mapArgs();
        if (map.offset && generation) args.expected_generation=generation;
        let result;
        try {
          result = await request("dependency_map",args);
        } catch(err) {
          if (active() && serial===token && map.focus && !body.querySelector("form[data-task=map]")) {
            set(group("No map for " + clean(map.focus), "<p>Check the indexed names and team assignments. A path assignment can cover every file in a repository.</p>" +
              button("level","Show all",map.level) + (config.standalone ? button("tab","Directory","overview") : "")));
          }
          throw err;
        }
        if (!active() || serial!==token) return;
        generation=result.snapshot_info?.generation;
        set((config.standalone ? button("tab","← Directory","overview","link") : "") +
          mapView(result,map,cite));
        return;
      }
      if (config.team) {
        const result=await request("dependency_map",{section:"nodes",offset:state.offset,limit:pageSize});
        if (!active() || serial!==token) return;
        const items=result.items.map(r=>`<div class="list row"><b>${h(r.name==="."?"Workspace root":r.name)}</b>
          <div class="actions">${status(countLabel(r.services,"service"))}${button("repo-map","Trace links",r.name)}${config.repoAction?.(r.name) || ""}</div></div>`).join("");
        set(group(config.enterprise ? "Indexed repositories" : "My team",
          (config.enterprise ? "<p>Use web --organization to manage team assignments on the operator host.</p>" :
          "<p>One workspace connects your selected checkouts. File and service owner labels remain available for review.</p>") +
          (config.teamActions || "") + items + pager("list-page",state.offset,result.total),
          button("open-map","Repository map","repository")));
        return;
      }
      const refreshDirectory = !data || reload;
      let fresh = data;
      if (refreshDirectory) {
        try {
          fresh=await request("directory",{});
        } catch (err) {
          if (reload!=="poll") throw err;
          if (!active() || serial!==token) return;
          pollDelay=Math.min(30000,pollDelay*2);
          error.textContent=err.message+" Showing the previous job list. Retrying in "+pollDelay/1000+" seconds.";
          timer=setTimeout(poll,pollDelay);
          return;
        }
      }
      if (!active() || serial!==token) return;
      // A poll may finish while the user starts editing or submits another action.
      if (reload==="poll" && pausePoll()) {
        timer=setTimeout(poll,3000);
        return;
      }
      data=fresh;
      pollDelay=3000;
      if (refreshDirectory) config.onDirectory?.(data.settings?.name);
      if (!data.settings) {
        set(settingsForm(data));
        return;
      }
      const c=data.counts;
      let html = "";
      const entries = [["overview","Overview"],["teams","Teams"],["repositories","Repositories"],["jobs","Indexing"]];
      if (data.admin) entries.push(["settings","Access & settings"],["audit","Audit log"]);
      if (config.standalone) entries.push(["map","Dependency map"]);
      if (state.tab==="overview") html=overview(data);
      if (state.tab==="teams") {
        if (data.admin) html+=(editing || !c.teams ? teamForm(editing||{}) : button("team","Add team","","primary"))+
          discovery(data,"teams",selection);
        html+=roster(data,state,config.openConnections);
      }
      if (state.tab==="repositories" || state.tab==="jobs") {
        if (state.tab==="repositories" && data.admin) {
          if (!c.teams) html=group("Start with teams",button("tab","Onboard teams","teams","primary"));
          else {
            const primary=state.filter.startsWith("team:") ? state.filter.slice(5) : "";
            if (primary) html+=`<p>Managing repositories for <strong>${h(primary)}</strong></p>`;
            html+=(editing || !c.registered ? repoForm(data,{primary,...editing},config.operator) :
              button("repo","Add repository","","primary")) + discovery(data,"repositories",selection,primary);
          }
        }
        html+=repositoryList(data,state,config.operator);
      }
      if (state.tab==="settings" && data.admin) html = settingsForm(data) +
        group("Git providers", `<p>${h(data.providers.join(", ") || "No providers exposed here.")}</p>
          <p>Configure credentials and approved sources in the private integrations file. Import team and project names from their respective tabs.</p>`);
      if (state.tab==="audit" && data.admin) {
        const {items}=await request("audit",{before:state.before,limit:pageSize});
        if (!active() || serial!==token) return;
        html=group("Administration and indexing events",items.map(row=>
          `<div class="list"><div class="row"><b>${h(row.target)}</b>${status(row.action)}</div>
            <small>${h(when(row.at))} · ${h(row.actor)} · Directory version ${row.version}</small></div>`).join("") +
            (items.length===pageSize?button("older","Older events",items.at(-1).serial):"") +
            (state.before?button("tab","Latest events","audit"):""));
      }
      set(`<div class="row dir-heading"><h2>${h(data.settings.name)}</h2>${status(data.admin?"Administrator":"Granted repositories")}</div>` +
        tabs(entries,state.tab,"tab") + (message?`<p role="status" class="dir-success">${h(message)}</p>`:"") + html);
      message="";
      // Refresh only the live job list. Leave an active filter or action alone.
      function pausePoll() {
        return activeButton || document.hidden || filterChanged() ||
          body.querySelector(".dir-filters:focus-within, details[open], [data-do=queue-all]:focus");
      }
      async function poll() {
        if (!active() || serial!==token) return;
        if (pausePoll()) {
          timer=setTimeout(poll,3000);
          return;
        }
        try { await draw("poll"); }
        catch (err) { if (active()) error.textContent=err.message; }
      }
      if (!config.preview && state.tab==="jobs" && c.active) timer=setTimeout(poll,3000);
    };

    async function save(method,params,tab) {
      if (config.preview) throw Error("The Commerce sample is read-only.");
      // The form data has been collected. Keep navigation and edits visibly
      // disabled through both the write and the subsequent directory refresh.
      const controls = body.querySelectorAll("button:enabled, input:enabled, textarea:enabled, select:enabled");
      const label = activeButton.textContent;
      body.setAttribute("aria-busy","true");
      controls.forEach(control=>control.disabled=true);
      activeButton.textContent="Saving…";
      try {
        await persist(method,params,tab);
      } finally {
        body.removeAttribute("aria-busy");
        controls.forEach(control=>control.disabled=false);
        activeButton.textContent=label;
      }
    }

    async function persist(method,params,tab) {
      if (data?.admin || !data) params.version = data?.version ?? 0;
      // Keep individual requests below the gateway's 64 KiB body limit.
      // Each batch applies to exactly the version returned by the previous one.
      const key = ["teams","repositories"].includes(method) ? method : method==="queue" ? "names" : null;
      const batches=[];
      if (key && params[key].length>1) {
        let bytes=0, rows=[];
        const encoder=new TextEncoder();
        for (const row of params[key]) {
          const size=encoder.encode(JSON.stringify(row)).length+1;
          if (size>56000) throw Error("Use the operator CLI to import this large record.");
          if (bytes+size>56000) {
            batches.push(rows);
            rows=[];
            bytes=0;
          }
          rows.push(row);
          bytes+=size;
        }
        batches.push(rows);
      }
      if (batches.length>1 && !confirm("Import in "+batches.length+" batches? Completed batches will be kept if a later request fails. Use the CLI for one atomic import.")) return;
      const changed=[];
      try {
        for (const rows of batches.length ? batches : [null]) {
          if (rows) params[key]=rows;
          const result=await request(method,params);
          changed.push(...result.changed);
          if (data?.admin) params.version=result.version;
          if (!active()) return;
        }
      } catch(err) {
        if (!changed.length) throw err;
        reset(tab);
        await draw(true);
        throw Error(changed.length+" updates saved before the next batch failed. "+err.message);
      }
      if (!active()) return;
      message=changed.length+" updated · "+changed.slice(0,4).join(", ")+(changed.length>4 ? "…" : "");
      if (!["queue","cancel"].includes(method)) reset(tab);
      await draw(true);
    }

    const openMap = (level,focus="") => {
      if (config.openMap) return config.openMap(level,focus);
      reset("map");
      Object.assign(map,{level,focus,depth:1,kind:"",direction:"both",offset:0});
      return draw();
    };
    async function action(name,value) {
      const {tab}=state;
      if (filterChanged() && ["queue-all","assign","all","list-page","reload"].includes(name))
        throw Error("Apply or clear the changed filters first.");
      if(name==="tab") reset(value);
      if(name==="list-page") state.offset=Number(value);
      if(name==="map-page") map.offset=Number(value);
      if(name==="level") Object.assign(map,{level:value,focus:"",depth:1,kind:"",direction:"both",offset:0});
      if(name==="focus") Object.assign(map,{focus:value,offset:0});
      if(name==="open-map") return openMap(value);
      if(name==="repo-map") return openMap("repository",value);
      if(name==="team-map") return openMap("team",value);
      if(name==="team-links" && config.openConnections) return config.openConnections(value);
      if(name==="inventory" || name==="team-filter") {
        reset(name==="inventory" ? healthTab(value) : "repositories");
        state.filter=name==="inventory" ? value : "team:"+value;
      }
      if(name==="older") state.before=Number(value);
      if(name==="team") editing=data.teams.find(t=>t.id===value)||{};
      if(name==="repo") editing=data.repositories.find(r=>r.name===value)||{};
      if(config.operator && name==="remove-repository") {
        const confirmation=window.prompt(`Delete the registration for ${value} for all teams? This removes assignments, directory access rules and the indexing job. Git files, graph facts, caches and gateway grants remain. Type ${value} to confirm.`);
        if (confirmation===null) return;
        if (confirmation!==value) throw Error("Enter the exact repository name to delete its registration.");
        return save("remove_repository",{name:value,confirmation},"repositories");
      }
      if(config.operator && name==="detach" && state.filter.startsWith("team:")) {
        const team=state.filter.slice(5), repo=data.repositories.find(r=>r.name===value);
        if (!repo || ![repo.primary,...repo.contributors].includes(team)) throw Error("Reload the directory.");
        if (!confirm(`Remove ${team} ownership of ${value}? Keep access rules, path overrides and other teams.`)) return;
        const edit=repo.primary===team ? {primary:null} : {contributors:repo.contributors.filter(t=>t!==team)};
        return save("repositories",{repositories:[{name:value,...edit}]},"repositories");
      }
      if(name==="remove-team") {
        const linked=data.repositories.filter(r=>r.primary===value || r.contributors.includes(value) ||
          Object.values(r.paths).includes(value) || r.access?.includes(value));
        if (linked.length) throw Error(`Before deleting ${value}, clear its ownership, path and access assignments in Repositories (${linked.map(r=>r.name).slice(0,5).join(", ")}${linked.length>5?"…":""}).`);
        if (data.teams.length===1 && data.counts.registered)
          throw Error("Keep at least one team while repositories are registered. Add another team first.");
        if (confirm(`Delete team ${value} and its membership list from the directory?`)) return save("remove_team",{id:value},"teams");
        return;
      }
      if(["all","toggle","clear"].includes(name)) {
        const boxes=[...root.querySelectorAll(`input[name="${name==="all"?"chosen":"picked"}"]:enabled`)];
        const checked=name==="toggle" || (name==="all" && boxes.some(box=>!box.checked));
        boxes.forEach(box=>box.checked=checked);
        return;
      }
      if(name==="assign") {
        const names=[...root.querySelectorAll("input[name=chosen]:checked")].map(el=>el.value);
        if(!names.length) throw Error("Select repositories to assign.");
        const primary=root.querySelector(".dir-repo")?.closest("section").querySelector("select[name=primary]").value||null;
        const added=data.repositories.filter(r=>!r.registered && names.includes(r.name));
        if (added.length) {
          if (!confirm("Register "+added.length+" CI publications and update the selected assignments?")) return;
          return save("repositories",{repositories:names.map(name=>({name,primary}))},tab);
        }
        if (!primary && !confirm("Clear the primary assignment for "+names.length+" repositories?")) return;
        return save("assign",{names,primary},tab);
      }
      if(name==="queue-all") {
        const names=matchingRepositories(data,state).filter(canQueue).map(r=>r.name);
        if (!names.length) throw Error("No eligible managed repositories.");
        const sample=names.slice(0,8).join(", ")+(names.length>8 ? " and "+(names.length-8)+" more" : "");
        if (confirm("Queue "+countLabel(names.length,"matching managed repository","matching managed repositories")+
          " for indexing across all filtered pages?\n\n"+sample)) return save("queue",{names},tab);
        return;
      }
      if(name==="queue" || name==="cancel") return save(name,{names:[value]},tab);
      await draw(name==="reload");
    }

    async function submitForm(task,fields) {
      const a=Object.fromEntries(fields);
      if (task==="map") {
        if (!a.focus.trim() && (a.direction!=="both" || a.depth!=="1")) throw Error("Enter an exact focus for direction or depth.");
        let focus=a.focus.trim();
        if (map.level==="team" && focus && !focus.startsWith("team:")) focus="team:"+focus;
        Object.assign(map,{...a,focus,depth:Number(a.depth),offset:0});
      }
      if (task==="configure") {
        if(a.enforce_access && !data?.settings?.enforce_access &&
           !confirm("Require membership and explicit repository access on top of gateway grants? Readers without matching teams will lose access.")) return;
        return save(task,{name:a.name,interval:Number(a.interval),stale_after:Number(a.stale_after),
          administrators:list(a.administrators),enforce_access:Boolean(a.enforce_access)},data?.settings?"settings":"teams");
      }
      if(task==="teams") return save(task,{teams:[{...a,owners:list(a.owners),members:list(a.members)}]},"teams");
      if(task==="repositories") {
        const paths=Object.create(null);
        for (const line of a.paths.split("\n").filter(s=>s.trim())) {
          const pair=line.split("=").map(v=>v.trim());
          if (pair.length!==2 || !pair[0] || !pair[1] || Object.hasOwn(paths,pair[0])) throw Error("Use a unique path = team on each line.");
          paths[pair[0]]=pair[1];
        }
        const repo={name:a.name,primary:a.primary||null,contributors:list(a.contributors),paths,access:list(a.access)};
        if(a.provider) Object.assign(repo,{provider:a.provider,project:a.project||a.name});
        if(editing?.managed) repo.enabled=Boolean(a.enabled);
        return save(task,{repositories:[repo]},"repositories");
      }
      if(task==="filter") Object.assign(state,{offset:0,filter:a.filter,query:a.query.trim()});
      if(task==="find-team") Object.assign(state,{offset:0,query:a.query.trim()});
      if(task==="discover") {
        clearDiscovery();
        const provider=body.querySelector('[data-task=discover] [name=provider]');
        provider.disabled=true;
        try {
          const response=await request("discover",{provider:a.provider,kind:state.tab});
          selection={provider:a.provider,items:response.items};
        } finally {
          provider.disabled=false;
        }
      }
      if(task==="import") {
        const kind=state.tab;
        if (!selection || body.querySelector('[data-task=discover] [name=provider]').value!==selection.provider)
          throw Error("Discover records for the selected provider first.");
        const rows=fields.getAll("picked").map(i=>({...selection.items[Number(i)]}));
        if (!rows.length) throw Error("Select new records to import.");
        if(kind==="repositories") rows.forEach(r=>r.primary=a.primary||null);
        return save(kind,{[kind]:rows},kind);
      }
      await draw();
    }
    const run = async (target,task) => {
      if(activeButton) return;
      const tabAction=target.closest(".dir-tabs") && target.dataset.do;
      activeButton=target;
      target.disabled=true;
      error.textContent="";
      try {
        await task();
        if(active() && !target.isConnected) {
          // Replacing the list also replaces the focused tab. Keep Tab and
          // Shift+Tab moving from the section the user just opened.
          if (tabAction && document.activeElement===document.body)
            body.querySelector(`.dir-tabs [data-do="${tabAction}"][aria-pressed=true]`)?.focus({preventScroll:true});
          root.scrollIntoView({block:"start"});
        }
      } catch(err) {
        if (active()) {
          error.textContent=err.message;
          error.scrollIntoView({block:"nearest"});
        }
      } finally {
        target.disabled=false;
        activeButton=null;
      }
    };
    root.onclick = event => {
      const b=event.target.closest("button[data-do]");
      if (!b) return;
      event.stopPropagation();
      run(b,()=>action(b.dataset.do,b.dataset.value));
    };
    function clearDiscovery() {
      selection=null;
      body.querySelector(".dir-discovered")?.remove();
    }
    root.onchange = event => {
      if (event.target.matches('[data-task=discover] [name=provider]')) clearDiscovery();
    };
    root.onsubmit = event => {
      event.preventDefault();
      event.stopPropagation();
      const f=event.target;
      run(f.querySelector("[type=submit]"),()=>submitForm(f.dataset.task,new FormData(f)));
    };
    return draw();
  }
  return {mount,coverage,healthLinks,healthDetails};
})();
