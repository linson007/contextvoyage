"use strict";

function plannerForm() {
  const sample = key === "demo";
  return panel("1 · Describe the change", `
    <form id="planner" class="impact-form">
      <label for="ticket-text">${preview ? "Commerce ticket" : "Ticket or requirement"}</label>
      <textarea id="ticket-text" name="text" maxlength="16384" rows="3" required ${preview ? "readonly" : ""}
        placeholder="Paste a ticket summary and description">${sample ? "Allow partial order cancellation" : ""}</textarea>
      ${preview ? "<small>Paid order · Before dispatch · Read-only Commerce example</small>" : `
        <details id="planner-scope"><summary>Confirm files, capability and conditions</summary>
          <label>Implementation paths · one per line<textarea name="paths" rows="2" placeholder="orders/api.py"></textarea></label>
          ${capabilityField("ticket-capability")}
          <label>Conditions · comma separated<input name="conditions" value="${sample ? "paid, before_dispatch" : ""}"></label>
          <label class="planner-check"><input type="checkbox" name="rules" checked> Inspect candidate Python guards</label>
          <small>Uses retained source. Reports can contain sensitive literals.</small>
        </details>`}
      <label for="simulation">Simulation</label>
      <select id="simulation" name="scenario">
        <option value="none">Analyze current dependencies</option>
        <option value="rename" ${sample ? "selected" : ""}>Rename an event topic</option>
        <option value="remove">Remove a contract</option>
        ${preview ? "" : '<option value="field">Change a field type</option>'}
      </select>
      <div class="planner-fields" ${preview ? "hidden" : ""}>
        <label><span>Current topic</span><input name="original" maxlength="512" ${preview ? "readonly" : ""}></label>
        <label><span>New topic</span><input name="replacement" maxlength="512" ${preview ? "readonly" : ""}></label>
      </div>
      <div class="actions"><button class="primary">Analyze ticket</button>
        ${preview ? "" : "<small>Uses the saved index. No files or subscriptions change.</small>"}</div>
      <div role="status" id="planner-status"></div>
    </form>`);
}

function plannerFlow(delta) {
  const column = (side, topic, rows) => `<div class="planner-side">
    <div class="row"><strong>${side}</strong>${badge(counted(rows.length,"subscription site"), rows.length ? "" : "warn")}</div>
    <div class="planner-source">${delta.publishers.map(citation).join(" · ")}</div>
    <div class="planner-topic">${esc(topic)}</div>
    <div class="planner-targets">${rows.map(row => `<div class="planner-target">${citation(row)}<small>${esc(relation(row.relation))}</small></div>`).join("") ||
      '<div class="planner-target">No visible subscriptions. Verify delivery with owners.</div>'}</div>
    </div>`;
  return `<p>All visible publishers move together. Select a source location to inspect it. Subscriptions keep their original names.</p>
    <div class="planner-flow impact-citations">${column("Before",delta.old,delta.before)}${column("After",delta.new,delta.after)}</div>
    ${delta.existing_publishers.length ? note("The destination already has publishers. Check for collisions.","warn") + impactCitations(delta.existing_publishers) : ""}
    ${delta.truncated ? note("Showing up to 100 sites per list. Check the remaining links.","warn") : ""}
    <p>Verify broker aliases, payloads and delivery before moving publishers.</p>`;
}

function plannerOutput(data) {
  const {plan, review, rename, rules, rule_gaps, aliases, leads, excerpt} = data;
  const r = review?.impact;
  const edit = preview ? '<button class="link" data-edit-ticket>Change simulation</button>' : '<button class="link" data-edit-ticket>Edit ticket</button>';
  const suggest = (value, label, name) => preview ? "" :
    `<button data-confirm-${name}="${esc(value)}">${label}</button>`;
  const matches = aliases.map(a => `<div class="list">${esc(a.key)} · ${esc(a.capability)}
    ${citation(a)} ${suggest(a.capability,"Choose capability","capability")}</div>`).join("") +
    leads.map(f => `<div class="list">${citation(f)} ${suggest(f.path,"Use file","path")}</div>`).join("");
  const visibleLinks = plan.evidence.filter(e=>/^(handles|consumes|publishes|calls_)/.test(e.relation));
  const findings = (excerpt ? note("Only the opening excerpt entered policy analysis. Shorten the ticket to confirm a capability.","warn") : "") +
    (r ? `<p><strong>Selected files</strong> · ${esc(review.paths.join(", "))}</p>
      <p>Owners · ${esc(r.changed_owners.join(", ") || "Unknown")}</p>
      ${review.gaps.length ? note(review.gaps.map(pretty).join(" · "), "warn") : ""}
      ${r.unknown_paths.length ? note("Unknown paths · " + r.unknown_paths.join(", "), "warn") : ""}
      ${impactBody(r)}` : note("Confirm an implementation file or a declared capability to see owners and tests.", "warn")) +
    (visibleLinks.length ? `<h3>Current dependency graph</h3>${graph(visibleLinks)}` : "") +
    (matches ? `<details ${r ? "" : "open"}><summary>Possible matches · verify before use</summary>${matches}</details>` : "");
  const sim = plan.field_simulation;
  let simulation = "";
  if (rename) simulation = plannerFlow(rename);
  else if (sim) simulation = `<p>${esc(sim.requested_field)} → ${esc(sim.proposed_type)}</p>
    ${badge(counted(sim.conflict_count,"potential conflict"), sim.conflict_count ? "bad" : "")}
    ${sim.potential_conflicts.map(f=>`<p>${esc(f.target)} · ${citation(f)}</p>`).join("")}
    ${!sim.matches.length || !sim.type_requirements_found || sim.truncated ? note("Incomplete field evidence. Verify compatibility with owners.","warn") : ""}`;
  else if (plan.removal) simulation = removalImpact(plan.removal);
  else simulation = "<p>Current dependencies only. Edit the ticket to preview a contract change.</p>";
  const guards = rules ? `<h3>Candidate Python guards</h3>
    ${rules.map(g=>`<div class="list"><code>${esc(g.condition)}</code> → ${esc(g.action)} ${esc(g.target)} · ${citation(g)}</div>`).join("") ||
      "<p>No supported guards found in available source.</p>"}
    ${rule_gaps.length ? note(rule_gaps.map(pretty).join(" · "), "warn") : ""}
    <p>Verify these code patterns with an owner. They never determine policy.</p>` : "";
  return `<div id="planner-output">
    <div class="planner-nav" role="group" aria-label="Planner results">
      <button data-stage="analysis">2 · Analyze</button><button data-stage="simulation">3 · Simulate</button>
      <button data-stage="review">4 · Review</button>
    </div>
    <div id="planner-analysis">${panel("Affected services and tests",findings,edit)}</div>
    <div id="planner-simulation">${panel("Contract simulation",simulation,edit)}</div>
    <div id="planner-review">${panel("Review and export",guards +
      '<p>Check the evidence and recipients before sharing this snapshot.</p><div class="actions">' +
      ["md","html","json"].map(ext=>`<button data-ticket-export="${ext}">Download ${ext==="md"?"Markdown":ext.toUpperCase()}</button>`).join("") + "</div>")}
      ${proposalImpact(plan,edit)}</div></div>`;
}

function setupPlanner() {
  const form = $("#planner"), fields = form.elements, results = $("#results");
  const status = $("#planner-status"), submit = form.querySelector(".primary");
  const token = serial;
  let version = 0, bundle;
  function reset() {
    version++;
    bundle = null;
    results.replaceChildren();
    status.textContent = "";
    submit.disabled = false;
  }
  function configure() {
    const mode = fields.scenario.value, field = mode === "field";
    const labels = field ? ["Field identifier","New type"] :
      [mode==="remove" ? "Route, topic or field identifier" : "Current topic","New topic"];
    const examples = field ? ["field:Order.units","string"] : ["topic:order.cancelled","topic:order.revoked"];
    [fields.original,fields.replacement].forEach((input,i)=>{
      input.closest("label").hidden = mode==="none" || (mode==="remove" && i===1);
      input.required = !input.closest("label").hidden;
      input.previousElementSibling.textContent = labels[i];
      input.placeholder = examples[i];
      input.value = key==="demo" && !field ? examples[i] : "";
    });
  }
  function stage(name) {
    results.querySelectorAll("[data-stage]").forEach(b=>{
      const current = b.dataset.stage===name;
      b.setAttribute("aria-pressed",String(current));
      $("#planner-"+b.dataset.stage).hidden = !current;
    });
  }
  async function analyze(auto=false) {
    reset();
    const pending = version;
    const current = () => token===serial && version===pending;
    const args = {text:fields.text.value.trim(), rules:preview || fields.rules.checked};
    if (!preview) {
      args.path = changedPaths(fields.paths.value);
      args.conditions = fields.conditions.value.split(",").map(v=>v.trim()).filter(Boolean);
      if (fields.capability.value.trim()) args.capability = fields.capability.value.trim();
    } else args.conditions = ["paid","before_dispatch"];
    const original = fields.original.value.trim(), replacement = fields.replacement.value.trim();
    const mode = fields.scenario.value;
    if (mode==="rename") args.rename_topic=[original,replacement];
    if (mode==="remove") args.remove=original;
    if (mode==="field") Object.assign(args,{field:original,new_type:replacement});
    submit.disabled=true;
    status.textContent="Checking the saved index…";
    try {
      const response = await api("ticket",args);
      if (!current()) return;
      bundle=response;
      results.innerHTML=plannerOutput(bundle.result);
      wireGraph(results);
      stage(mode==="none" ? "analysis" : "simulation");
      const plan = bundle.result.plan;
      status.textContent = plan.blockers.length
        ? "Policy review needed · " + plan.blockers.map(b=>pretty(b.status)+" at "+impactNode(b.endpoint)).join(", ")
        : "Assessment · " + pretty(plan.assessment);
      if (plan.blockers.length) {
        const why = document.createElement("button");
        why.type="button";
        why.className="link";
        why.textContent="Inspect policy →";
        why.onclick=()=>{
          stage("review");
          const policy=results.querySelector(".impact-policy") || $("#planner-review");
          policy.scrollIntoView({block:"center"});
        };
        status.append(" ", why);
      }
      if (!auto) {
        results.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
        results.scrollIntoView({block:"start"});
      }
    } catch (err) {
      if (current()) status.textContent=err.message;
    } finally {
      if (current()) submit.disabled=false;
    }
  }
  configure();
  form.oninput=reset;
  fields.scenario.onchange=()=>{ reset(); configure(); };
  form.onsubmit=e=>{e.preventDefault(); e.stopPropagation(); analyze();};
  results.addEventListener("click",e=>{
    const button=e.target.closest("button");
    if (!button || !bundle) return;
    const d=button.dataset;
    if (d.stage) stage(d.stage);
    if (d.ticketExport) {
      const ext=d.ticketExport;
      download("ticket-review."+ext,ext==="json" ? JSON.stringify(bundle.result,null,2) :
        ext==="md" ? bundle.markdown : bundle.html);
    }
    if ("editTicket" in d) (preview ? fields.scenario : fields.text).focus();
    if (d.confirmPath || d.confirmCapability) {
      $("#planner-scope").open=true;
      const field=d.confirmPath ? fields.paths : fields.capability;
      field.value=d.confirmPath ? changedPaths(field.value+"\n"+d.confirmPath).join("\n") : d.confirmCapability;
      reset();
      field.focus();
    }
  });
  if (preview) analyze(true);
}
