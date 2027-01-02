"use strict";

// Review forms, draft editing and migration evidence for the shared dashboard UI.
function draftForm() {
  if (!info.enterprise) {
    const local = !preview && key in info.repos;
    const paths = `<label for="review-paths">${preview ? "Sample changed files" : local ? "Additional paths" : "Changed files"}</label>
      <textarea id="review-paths" name="paths" rows="2" spellcheck="false"
        aria-describedby="${preview ? "draft-error" : "draft-hint draft-error"}">${key === "demo" ? "orders/api.py" : ""}</textarea>
      ${preview ? "" : '<p id="draft-hint">Paste workspace-relative paths, one per line, or find indexed files below.</p>'}`;
    const fields = local ? `<div class="review-git-header row">
        <p id="review-selection" role="status"></p><button id="reloadChanges" type="button">Reload Git status</button>
      </div><label>Search all changes <input type="search" id="review-filter" placeholder="Repository, path or Git code"></label>
      <label>Review mode <select id="review-mode"><option value="">Indexed draft</option>
        <option value="before">Before change · HEAD</option><option value="proposed">Proposed change · working files</option>
        <option value="compare">Compare changes · HEAD to working files</option>
        <option value="staged">Compare changes · HEAD to staged files</option></select></label>
      <details id="published-input" hidden>
        <summary>Compare with published callers <span id="published-selection">(optional)</span></summary>
        <p>Choose the registered paths below and the scoped JSON from the review portal. Paste the SHA-256 shown separately in the portal. Only use an approved download.</p>
        <label>Published evidence <input type="file" id="published-file" accept=".json" autocomplete="off"></label>
        <label>Portal SHA-256 <input id="published-checksum" spellcheck="false" autocapitalize="off" autocomplete="off"></label>
        <p>The local dashboard reads up to 32 KiB in memory. For larger files use <code>ctxv review --published-evidence</code>. The comparison never contacts the portal. Published caller details stay out of the draft.</p>
        <button type="button" id="published-clear">Remove download from review</button>
      </details>
      <label><input type="checkbox" id="snapshot-details"> Include indexed branches, commits and file digests in Markdown</label>
      <p id="review-git-status" role="status"></p><div id="review-git-files"></div><div id="review-git-pages" class="row"></div>
      <details id="review-extra-paths"><summary>Add paths manually</summary>${paths}</details>` : paths;
    return (preview ? scenarioReview() : "") +
      panel(local ? "Local Changes" : preview ? "Review another sample file" : "Choose changed files", (local ?
      "<p>Select files from your active Git checkouts. Compare working edits directly or refresh before building an indexed draft.</p>" : "") +
      (preview ? "<p>This separate Commerce snapshot also includes a Shipping API call to Orders. Select files to inspect current callers and tests.</p>" :
        "<p>ContextVoyage builds the draft from indexed dependencies, owners and test candidates without an LLM.</p>") +
      form("draft", fields + (preview ? "" : `<details id="review-policy"><summary>Check a partner policy (optional)</summary>
        <p>Specify the proposed action. Select the exact capability when wording could match several rules.</p>
        <label for="review-requirement">Business requirement</label>
        <input id="review-requirement" name="requirement" maxlength="512" placeholder="Allow partial order cancellation">
        ${capabilityField("review-capability")}
        <label for="review-conditions">Conditions (comma-separated)</label>
        <input id="review-conditions" name="conditions" placeholder="paid, before_dispatch"></details>`), "Build review draft") + '<p id="draft-error" role="alert"></p>' +
      (preview ? "" : `<details class="review-file-picker">
        <summary>Find indexed files</summary>
        ${form("review-file-search", '<label>File name or path <input type="search" name="query" required></label>', "Find files")}
        <p id="review-file-status" role="status"></p><ul id="review-file-matches"></ul>
      </details>`) + '<p id="draft-status" role="status"></p>') + historyPanel();
  }

  const fields = `<label>${preview ? "Commerce sample" : "Indexed paths · one per line"}
    <textarea name="paths" rows="2" required placeholder="orders/api.py">${key === "demo" ? "orders/api.py" : ""}</textarea></label>` +
    (preview ? "<p>Using the sample staging release and its expected revisions.</p>" : `<label>Expected revisions · JSON
      <textarea name="manifest" required rows="5" spellcheck="false"
        placeholder='{"environment":"","max_sync_age_seconds":3600,"repositories":{"orders":"…"}}'></textarea></label>
      <label>Load a release plan <input type="file" id="planFile" accept=".json"></label>
      <p>Paste or load an independent release plan. The report includes every repository on this host.</p>`);
  return panel("Check a release plan", form("draft", fields, "Check coverage") + '<p id="release-status" role="status"></p>',
    jump("freshness", "Inspect publications"));
}

// A matching commit can still have missing or incomplete analysis.
function publicationIssue(row) {
  return row.status!=="matched" || !!row.parse_errors || row.analysis?.status!=="ok";
}

function publicationPanel(p, coverage) {
  const issues = p.repositories.filter(publicationIssue);
  const unlisted = p.repositories.filter(r=>r.status==="unlisted").length;
  const unmatched = p.repositories.filter(r=>r.status!=="matched" && r.status!=="unlisted").length;
  const summary = [
    unlisted && (unlisted===1 ? "1 repository is" : unlisted+" repositories are")+" in the graph but absent from the plan.",
    unmatched && (unmatched===1 ? "1 expected revision needs verification." : unmatched+" expected revisions need verification."),
    issues.length>unlisted+unmatched && "Some matching revisions need analysis checks."
  ].filter(Boolean).join(" ");
  const rows = p.repositories.map(r =>
    `<details class="list" data-issue="${publicationIssue(r)}">
      <summary>${badge(r.status.replaceAll("_", " "), publicationIssue(r) ? "warn" : "good")} ${esc(r.repository)}
        · ${counted(r.files, "file")} · ${counted(r.parse_errors, "parse error")}${r.analysis?.status!=="ok" ? " · Analysis "+esc(r.analysis?.status || "unknown") : ""}</summary>
      <p>Publication · ${esc(r.publication_status)} · Analysis · ${esc(r.analysis?.status || "unknown")}</p>
      <p>Expected · <code>${esc(r.expected || "Unlisted")}</code></p>
      <p>Indexed · <code>${esc(r.actual || "Missing")}</code></p></details>`).join("");
  return panel("Repository coverage",
    `<p>${esc(p.environment || "Default environment")} · Sequence ${esc(p.sequence)} · Sync ${esc(p.sync_status)} · ${localTime(p.synced)} · Limit ${p.max_sync_age_seconds}s</p>
    ${coverage ? "<h3>Graph health</h3>"+DirectoryUI.coverage(coverage) : ""}
    <h3>Release plan</h3>
    <p>${esc(summary || (p.repositories.length ? "All listed revisions match and have analysis coverage." : "No repositories to compare."))}</p>
    <label><input id="issuesOnly" type="checkbox"> Show only repositories needing attention</label>
    <p id="coverage-empty" role="status" hidden>No repositories need attention in this report.</p>
    <div class="publication-list">${rows}</div>`,
    badge(issues.length + " of " + p.repositories.length + " need attention", issues.length ? "warn" : "good"));
}

const stages = ["To review", "In progress", "Blocked", "Verified"];
function tracker(groups) {
  return panel("Consumer migrations",
    "<p>Record the owner's decision and test evidence. Save notes before leaving or rerunning this review. Status is self-reported.</p>" +
    groups.map(g => `<div class="migration list">
      <div><b>${esc(g.service)}</b><small>${owners(g)}</small></div>
      <select aria-label="Status for ${esc(g.service)}">${stages.map(s => "<option>" + s + "</option>").join("")}</select>
      <input maxlength="1000" aria-label="Evidence for ${esc(g.service)}" placeholder="Owner decision or test reference">
      </div>`).join("") +
    `<div class="row"><button id="saveNotes">Save notes</button>
    <label>Restore notes <input type="file" accept=".json" id="loadNotes"></label></div>
    <p id="notesStatus" role="status"></p>`, '<span id="progress" class="badge"></span>');
}

function download(filename, content) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], {type:"application/octet-stream"}));
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function wireTracker(report) {
  const rows = [...document.querySelectorAll(".migration")].map(row =>
    [row.querySelector("select"), row.querySelector("input")]);
  const snapshot = JSON.stringify([report.paths, report.publication.environment, report.publication.sequence,
    report.publication.max_sync_age_seconds, report.publication.repositories, report.impact.groups.map(g => [g.root, g.service, g.owners])]);
  const status = $("#notesStatus");
  const values = () => rows.map(([s, input]) => [s.value, input.value]);
  let baseline = JSON.stringify(values());
  status.hasEdits = () => JSON.stringify(values()) !== baseline;
  const update = () => {
    const verified = rows.filter(([s, input]) => s.value === "Verified" && input.value.trim()).length;
    $("#progress").textContent = verified + " of " + rows.length + " verified with evidence";
  };
  update();
  for (const pair of rows) for (const field of pair) field.oninput = () => {
    status.textContent = status.hasEdits() ? "Unsaved notes" : "";
    update();
  };
  $("#saveNotes").onclick = () => {
    const notes = values();
    download("migration-notes.json", JSON.stringify({snapshot, notes}));
    baseline = JSON.stringify(notes);
    status.textContent = "Download requested. Keep this file private.";
  };
  $("#loadNotes").onchange = async e => {
    const file = e.target.files[0];
    if (!file) return;
    e.target.value = "";
    try {
      if (file.size > 8000000) throw Error();
      const saved = JSON.parse(await file.text());
      if (!status.isConnected) return;
      if (saved.snapshot !== snapshot || !Array.isArray(saved.notes) || saved.notes.length !== rows.length ||
          !saved.notes.every(pair => Array.isArray(pair) && stages.includes(pair[0]) &&
            typeof pair[1] === "string" && pair[1].length <= 1000)) throw Error();
      if (rows.some(([s, input]) => s.selectedIndex || input.value) && !confirm("Replace the current notes?")) return;
      rows.forEach(([s, input], i) => [s.value, input.value] = saved.notes[i]);
      update();
      baseline = JSON.stringify(values());
      status.textContent = "Notes restored. Verify each reference before relying on it.";
    } catch {
      status.textContent = "Cannot restore notes. Choose a valid file for this change and snapshot.";
    }
  };
}

function showEnterpriseDraft({report, markdown, choices}) {
  const r = report.impact, p = report.publication;
  const metrics = [[report.paths.length,"Paths"], [r.totals.services,"Other services"],
    [r.totals.teams,"Teams"], [r.tests?.candidates.length || 0,"Suggested tests"]];
  const track = !preview && p && r.groups.length;
  $("#results").innerHTML =
    '<div class="review-counts">' + metrics.map(([n,label]) => `<div><strong>${n}</strong>${label}</div>`).join("") + "</div>" +
    (report.gaps.length ? note("Check before proceeding · " + report.gaps.map(g => g==="check_publications" ? "Compare repository revisions with the release plan" : g.replaceAll("_"," ")).join(" · "), "warn") : "") +
    (r.unknown_paths.length ? note("Unknown paths · " + r.unknown_paths.join(", "), "warn") : "") +
    (p ? publicationPanel(p,report.repository_coverage) : "") +
    panel("Review evidence", `<p>Changed services · ${esc(r.changed_services.join(", ") || "Unknown")}</p>
      <p>Owners · ${esc(r.changed_owners.join(", ") || "None recorded")}</p>${impactBody(r)}` +
      (r.next_offset != null ? note("Showing the first 200 services. Continue in Impact analysis for additional consumers.", "warn") : ""),
      badge("Advisory")) +
    (track ? tracker(r.groups) : "") +
    panel("Markdown draft", (preview ? "<pre>" + esc(markdown) + "</pre>" :
      '<p>Check the audience before sharing. Edits stay here until you download the draft.</p><textarea id="markdown" aria-label="Markdown draft" rows="12"></textarea>'),
      preview ? "" : '<button id="saveReview">Download Markdown</button>');
  if (!preview) wireDraftEditor(markdown, choices);
  if (p) $("#issuesOnly").onchange = e => {
    for (const row of document.querySelectorAll('[data-issue="false"]')) row.hidden = e.target.checked;
    $("#coverage-empty").hidden = !e.target.checked || !!$('[data-issue="true"]');
  };
  if (track) wireTracker(report);
  $(".review-counts").scrollIntoView({block:"nearest"});
}

function wireDraftEditor(markdown, entries = []) {
  const lines = markdown.split("\n");
  const citations = entries.map(({line, kind}) =>
    `<label><input type="checkbox" data-cite="${line}" checked> ${kind === "test" ? "Test" : "Source"} · ${esc(lines[line].slice(2))}</label>`);
  const editor = $("#markdown");
  if (citations.length) {
    editor.insertAdjacentHTML("beforebegin", `<details class="draft-choices">
      <summary>Choose citations and tests</summary>${citations.join("")}
      <button id="applyDraft">Regenerate from selection</button>
      <button id="undoDraft" disabled>Undo regeneration</button>
      <p role="status" id="draft-omitted"></p></details>`);
    let previous = markdown, saved, omissions = new Set();
    const restore = $("#undoDraft"), feedback = $("#draft-omitted");
    const boxes = [...document.querySelectorAll("[data-cite]")];
    restore.onclick = () => {
      if (editor.value !== previous && !confirm("Replace manual edits with the previous draft?")) return;
      editor.value = saved.value;
      previous = saved.previous;
      omissions = saved.omissions;
      for (const box of boxes) box.checked = !omissions.has(Number(box.dataset.cite));
      restore.disabled = true;
      feedback.textContent = "Previous draft restored.";
    };
    $("#applyDraft").onclick = () => {
      if (editor.value !== previous && !confirm("Replace manual edits with the selected evidence?")) return;
      const omitted = new Set(boxes.filter(box => !box.checked).map(box => Number(box.dataset.cite)));
      saved = {value:editor.value, previous, omissions};
      omissions = omitted;
      restore.disabled = false;
      feedback.textContent = counted(omitted.size, "item") + " omitted. Check the revised draft.";
      previous = lines.filter((line,i) => !omitted.has(i)).join("\n") +
        (omitted.size ? "\n\nSome citations or test suggestions were omitted by the reviewer." : "");
      editor.value = previous;
    };
  }
  if ($("#copy-review")) {
    const presets = {
      ...projectAdvice,
      "HTTP API":"Check request and response compatibility with callers and verify routing and timeout settings.",
      "Library":"Run downstream builds and check public signatures and dynamic imports.",
      "Dependency upgrade":"Inspect the lockfile and release notes, then run affected builds and integration tests.",
      "Data pipeline":"Check schema compatibility, retries, backfills and downstream consumers.",
    };
    editor.insertAdjacentHTML("beforebegin",`<div class="row">${choices("preset","Verification checklist",Object.keys(presets),{preset:projectProfiles.get(key)})}
      <button id="append-check">Append verification</button></div>
      <div class="row"><input id="owner-question" aria-label="Question for owners" placeholder="Question for owners"><button id="append-question">Append question</button></div>`);
    $("#append-check").onclick=()=>{
      const check=presets[$("#team-markdown [name=preset]").value];
      if (check) editor.value+="\n- [ ] "+check+"\n";
    };
    $("#append-question").onclick=()=>{
      const field=$("#owner-question");
      if (field.value.trim()) editor.value+="\n- [ ] Ask owners · "+field.value.trim()+"\n";
      field.value="";
    };
  }
  editor.defaultValue = editor.value = markdown;
  $("#saveReview").onclick = () => {
    download("change-review.md", editor.value);
    editor.defaultValue = editor.value;
  };
}

function previousContracts(r, compact = false) {
  if (!r.removed_contracts?.length) return "";
  if (compact) return `<section class="notice warn previous-contracts">
    <h3>Check for a move or removal</h3>${r.removed_contracts.map(item=>
    `<p><strong>${esc(item.target)}</strong> · Base · <code>${esc(item.path)}:${item.line}</code></p>`).join("")}</section>`;
  return `<section class="notice warn previous-contracts"><h3>Check previous callers</h3>
    <p>These contracts disappeared from the selected files. Check for moves before assuming a removal.
    Previous callers are excluded from current totals unless still linked.</p>
    ${r.removed_contracts.map(item => `<div class="list"><strong>${esc(item.target)}</strong>
      <p>Previously in <code>${esc(item.path)}:${item.line}</code> · ${esc(item.indexed_at)}</p>
      ${item.callers.length ? `<ul>${item.callers.map(site =>
        `<li>${esc(site.service)} · <code>${esc(site.path)}:${site.line}</code> · ${owners(site)}</li>`).join("")}</ul>` :
        "<p>No linked caller was recorded. Check the earlier revision.</p>"}</div>`).join("")}
    ${r.analysis.warnings.includes("prior_evidence_truncated") ? "<p>Previous evidence is truncated.</p>" : ""}</section>`;
}

function consumerCounts(comparison) {
  if (!comparison) return "";
  const label = (value, name) => value == null ? name[0].toUpperCase() + name.slice(1) + " consumers unavailable"
    : consumerTotal(comparison, name, name+" consumer");
  return `<p class="consumer-counts"><strong><span>${label(comparison.previous_count,"previous")}</span> · <span>${label(comparison.current_count,"current")}</span></strong>
    ${comparison.partial ? badge("Partial evidence","warn") : "<small>Visible index only</small>"}</p>`;
}

function reviewDetails(changes, comparison, source=revisionCitation) {
  const details = [];
  for (const item of changes || []) {
    if (item.schema_note) {
      const previous = item.before_type ?? item.before_value;
      const types = previous ? " · "+esc(previous)+" → "+esc(item.after_type ?? item.after_value) :
        item.migration_action ? " · "+esc(item.migration_action) : "";
      const sites = item.column_sites;
      const uses = (items,title) => (items||[]).map(hit=>
        `<div>${title} · ${esc(pretty(hit.relation))} ${source(hit)}</div>`).join("");
      details.push(`<div class="notice warn"><strong>Schema change · <code>${esc(item.field)}</code>${types}</strong>
        ${source(item)}<p>${esc(item.schema_note)}</p>
        ${uses(sites?.locations,"Named reference")}${uses(sites?.possible_locations,"Possible use")}
        ${sites?.truncated ? "<p>Additional sites omitted. Check Database for the full list.</p>" : ""}</div>`);
    }
    if (item.category !== "changed_event_payload") continue;
    const keys = (label, values) => values.length ? `<p>${label} · <code>${esc(values.join(", "))}</code></p>` : "";
    details.push(`<div class="notice warn"><strong>Event payload changed · ${esc(item.target)}</strong>
      ${source(item)}
      ${keys("Removed keys",item.removed_keys)}${keys("Added keys",item.added_keys)}
      ${keys("Removed nested fields",item.removed_paths || [])}${keys("Added nested fields",item.added_paths || [])}
      ${(item.changed_types || []).map(change=>`<p>Literal type · <code>${esc(change.path)}</code> · ${esc(change.before)} → ${esc(change.after)}</p>`).join("")}
      ${(item.consumer_reads || []).map(hit=>`<div>Possible read of <code>${esc(hit.key)}</code> ${source(hit)}</div>`).join("")}
      ${item.consumer_reads_truncated ? "<p>Additional reads omitted. Check the remaining handlers.</p>" : ""}
      <p>Payload compatibility unverified. Check each subscriber contract.</p></div>`);
  }
  for (const [side,title] of [["previous","Previous"],["current","Current"]]) {
    const items = comparison?.selected_consumers?.[side];
    if (items?.length) details.push(`<div class="notice"><strong>${title} consumers already in the change · ${items.length}</strong>
      ${items.map(item=>`<p>${esc(item.service)} · ${source(item.evidence[0])}</p>`).join("")}</div>`);
  }
  return details.join("");
}

function revisionCitation(fact) {
  return fact.side === "base" && !fact.matches_current
    ? `<code>${esc(fact.path)}:${fact.line}</code>` : citation(fact);
}

function comparedConsumers(comparison, source=revisionCitation) {
  if (!comparison) return "";
  const names = {stale:"Stale citation", prior_only:"Previous only", retained:"Retained", new:"New", previous:"Previous", current:"Current"};
  function side(data, title) {
    if (!data) return "";
    const contacts = source===revisionCitation ? owners(data) : "File reviewer · "+esc(data.owners.map(o=>o.replace(/^team:/,"@")).join(", ") || "unknown");
    const latest = data.latest_owners;
    return `<div class="consumer-revision">
      <span>${title}</span><div><strong>${contacts}</strong>
        ${latest && latest.join() !== data.owners.join() ? `<p>Now · ${owners({owners:latest})}</p>` : ""}
        ${data.evidence.map(item=>source===revisionCitation ? `<p>${source(item)} · ${esc(relation(item.relation))}</p>` : source(item)).join("")}
      </div></div>`;
  }
  return comparison.rows.map(row=>`<article class="consumer-row">
    <div class="consumer-heading"><span>${row.accountable ? "Accountable team · " : ""}<strong>${esc(row.accountable || row.service)}</strong></span>${badge(names[row.status] || "Verify",["prior_only","stale"].includes(row.status) ? "warn":"")}</div>
    ${row.accountable ? "" : `<code>${esc(row.contract || row.root)}</code>`}
    ${side(row.previous, "Base")}${side(row.current, "Current")}
    </article>`).join("");
}

const reviewExamples = {
  orders: ["Orders only","Only the publisher was indexed. Zero visible consumers leaves Shipping and Warehouse unchecked."],
  shipping: ["With Shipping","Shipping subscribes to the event. Warehouse is still outside the selection."],
  both: ["With Warehouse","Both subscribers are now in scope. Open their citations and verify the file reviewers."],
  removed: ["Publisher removed","Orders stopped publishing the event. Shipping and Warehouse still subscribe. Verify both migrations before rollout."],
  payload: ["Payload key renamed","Both subscribers remain linked. Check the order ID, the new parcel field and the change in weight from a number to a string."],
  unreadable: ["Publisher parse error","Orders could not be parsed. The two previous subscribers are still worth contacting. Repair the publisher before deciding whether the event was removed."],
  degraded: ["Shipping parse error","The publisher is present. A syntax error hid the Shipping subscription. Repair the listener and reindex before relying on the count."],
};

function scenarioReview() {
  return `<details class="sample-walkthrough panel" open>
    <summary>Who depends on <code>order.cancelled</code>?</summary>
    <p>Counts cover only the selected repositories. A missing link can mean a repository is outside the selection. Switching examples leaves your workspace unchanged.</p>
    <div class="sample-steps" role="group" aria-label="Commerce review example">
      ${Object.entries(reviewExamples).map(([id,[name]])=>`<button type="button" data-example="${id}" aria-pressed="false">${name}</button>`).join("")}
    </div>
    <section id="sample-result" aria-live="polite" aria-atomic="true"></section>
  </details>`;
}

function setupReviewExamples() {
  const buttons = [...view.querySelectorAll("[data-example]")];
  function show(id) {
    const state = preview.scenarios[id], comparison = state.comparison;
    for (const button of buttons) button.setAttribute("aria-pressed",String(button.dataset.example===id));
    const source = ({path,line}) => `<details class="sample-source"><summary>${esc(path)}:${line}</summary>
      ${numberedLines(state.sources[path],1,line)}</details>`;
    $("#sample-result").innerHTML = `
      <div class="sample-scope">
        ${comparison.previous_count==null && !comparison.partial ? `<strong>${counted(comparison.current_count,"current consumer")}</strong> <small>Visible index only</small>` : consumerCounts(comparison)}
        <span>Selected repositories · ${esc(state.repositories.join(", "))}</span>
      </div>
      <p>${esc(reviewExamples[id][1])}</p>
      ${reviewDetails(state.changes,comparison,source)}
      ${id==="unreadable" ? `<div class="sample-error"><strong>Orders · 1 parse error</strong>${source({path:"orders/api.py",line:1})}</div>` : ""}
      ${state.parse_errors ? `<div class="sample-error"><strong>Shipping · 1 parse error</strong>${source({path:"shipping/listener.py",line:2})}</div>` : ""}
      <div class="sample-consumers">${comparedConsumers(comparison,source)}</div>
      <div class="sample-next"><strong>Suggested test · not run</strong>${comparison.tests.map(source).join("")}
        <p>Run the Orders test, then verify the event payload independently with subscriber contract tests.</p></div>`;
  }
  for (const [i,button] of buttons.entries()) {
    button.onclick = () => {
      // Keep the selected example ready for arrow key navigation after a click.
      button.focus({preventScroll:true});
      show(button.dataset.example);
    };
    button.onkeydown = e => {
      const index = {ArrowLeft:(i+buttons.length-1)%buttons.length,ArrowRight:(i+1)%buttons.length,Home:0,End:buttons.length-1}[e.key];
      if (!Number.isInteger(index)) return;
      e.preventDefault();
      buttons[index].focus();
      buttons[index].click();
    };
  }
  show("removed");
}

function effectiveRoutes(report) {
  if (!report.effective_routes?.length) return "";
  const view = (route, label, base) => {
    const ref = item => base || report.analysis_mode ? `<code>${esc(item.path)}:${item.line}</code>` : citation(item);
    return `<div><h4>${label}</h4><code>${esc(route.target)}</code>
      <p>Configuration · ${route.configuration.map(ref).join(", ") || "No prefix"}</p>
      <p>Handler · ${ref(route)}</p></div>`;
  };
  return report.effective_routes.map(row=>`<section class="effective-route">
    <h3>Effective route changed · ${esc(row.module || "Project root")}</h3>
    <p>${esc(row.reason)} changed the public path. Verify callers of the previous route.</p>
    <div class="review-findings">${view(row.base,"Before",true)}${view(row.head,"After",false)}</div></section>`).join("");
}

function proposalReview(report) {
  const policy = report.policy;
  if (!policy) return "";
  return `<section class="proposal-review"><h3>Partner policy · ${esc(pretty(policy.assessment))}</h3>
    <p>${esc(policy.requirement)}</p>${policyIntent(policy.intent)}
    <p>Conditions checked · ${esc(policy.conditions.join(", ") || "None supplied")}</p>
    ${policy.checks.map(item=>`<div class="list">
      <strong>${esc(impactNode(item.endpoint))}</strong> ${badge(pretty(item.status), ["blocked","conflict"].includes(item.status) ? "bad" : "")}
      <p>${esc(item.owners?.map(impactNode).join(", ") || "Owner unknown")}</p>${policyReason(item)}
      ${(item.rules || []).map(rule=>policyRule(rule,null,!!report.analysis_mode)).join("")}
    </div>`).join("")}
    <ul>${policy.actions.map(action=>`<li>${esc(action)}</li>`).join("")}</ul></section>`;
}

// Never persist this download in the editable draft, navigation or local history.
async function publishedInput() {
  const section = $("#published-input");
  if (!section || section.hidden) return {};
  const file = $("#published-file").files[0], sha256 = $("#published-checksum").value.trim();
  if (!file && !sha256) return {};
  if (!file || !/^[0-9a-f]{64}$/.test(sha256) || !file.size || file.size > 32768) {
    section.open = true;
    throw Error("Choose a portal file up to 32 KiB and paste the separate 64-character SHA-256. Use the CLI for larger files.");
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  return {published:{body:btoa(String.fromCharCode(...bytes)), sha256}};
}

function publishedCallers(snapshot, comparison) {
  if (!snapshot) return "";
  const {published, status, local_proposal:local} = snapshot;
  if (!published) return note("Published evidence expired. Download a fresh copy. This review shows local evidence only.", "warn");
  const timestamp = value => {
    const parsed = Date.parse(value);
    return Number.isFinite(parsed) ? new Date(parsed).toISOString().slice(0,19).replace("T"," ") + " UTC" : "unknown";
  };
  const warnings = [
    ...(status !== "matched_base" ? ["Git base could not be matched. Check the checkout and revision."] : []),
    ...(local.additional_paths.length ? ["The proposal includes additional paths. Verify those separately."] : []),
    ...(local.partial ? ["Current caller evidence is incomplete."] : []),
    ...published.gaps.map(pretty),
  ];
  const sites = published.groups.map(g => `<div class="list"><strong>${esc(g.service)}</strong>
    <small>${esc(g.owners.join(", ") || "Owner unknown")}</small>
    ${g.citations.map(c => `<p><code>${esc(c.path)}:${c.line}</code> · ${esc(pretty(c.relation))}</p>`).join("")}</div>`).join("");
  const proposal = (comparison?.rows || []).filter(row=>row.current);
  return `<section id="published-callers" aria-label="Published callers and local proposal">
    <p><strong>Offline comparison</strong> · ${status === "matched_base" ? "Registered files match the Git base" : esc(pretty(status))} · Expires ${timestamp(published.expires)}</p>
    ${warnings.length ? note(warnings.join(" · "), "warn") : ""}
    <div class="review-findings">
      <div><h3>Published callers</h3><p>${counted(published.groups.length,"service")} shown within the grant</p>
      ${sites || "<p>No services visible here. Wider coverage is unknown.</p>"}</div>
      <div><h3>Local proposal · ${local.mode === "staged" ? "staged" : "working files"}</h3>
      <p>${local.current_consumers == null ? "Current consumers unavailable" : consumerTotal(comparison,"current","current consumer")}</p>
      ${proposal.map(row=>`<div class="list"><strong>${esc(row.service)}</strong>
        ${row.current.evidence.map(c=>`<p><code>${esc(c.path)}:${c.line}</code></p>`).join("")}</div>`).join("")}
      <p>Only selected Git files were overlaid on the private index. Missing links cannot rule out callers.</p></div>
    </div>
    <details><summary>Published revisions and scope</summary>
      <p>${esc(published.issuer)} · ${esc(published.environment || "default")} · policy ${published.version}</p>
      <p>Captured ${timestamp(published.captured)} · generation <code>${esc(published.generation)}</code></p>
      <p>Registered paths · ${esc(Object.keys(published.paths).join(", "))}</p>
      ${Object.entries(published.repositories).map(([name, r])=>`<p>${esc(name)} · <code>${esc(r.revision)}</code></p>`).join("")}
      <h3>Private Git base</h3>
      <p>Selected paths · ${esc(local.paths.join(", "))}</p>
      ${Object.entries(local.base_revisions).map(([name, rev])=>`<p>${esc(name)} · <code>${esc(rev || "unknown")}</code></p>`).join("")}
    </details>
    <p>Keep the two lists separate. Recheck access in the portal. The draft and the counts below cover local changes only.</p>
  </section>`;
}

let publishedExpiry;
// A page restored from the browser's back/forward cache may have missed its timer.
window.addEventListener("pagehide", () => clearPublished("Rebuild this review to check the published snapshot again."));
function clearPublished(message) {
  clearTimeout(publishedExpiry);
  const panel = $("#published-callers");
  if (panel) {
    if (message) panel.textContent = message;
    else panel.remove();
  }
}

function showTeamDraft({report, markdown, choices, published_comparison:offline}) {
  const r = report.impact;
  const comparison = report.consumer_comparison;
  const comparing = comparison?.previous_count != null || comparison?.rows.some(row=>row.status === "stale");
  const known = report.paths.filter(path => !r.unknown_paths.includes(path));
  const gapLabels = {
    depth_limit: "The dependency search reached its depth limit.",
    edge_limit: "The dependency search reached its link limit.",
    stale_callers: "Some cited callers differ from the index. Refresh the workspace before relying on them.",
    caller_check_limit: "Only 200 cited files were checked. Refresh and verify the remaining callers.",
    unresolved_batch: "Verify dynamic file locations and unresolved batch components before counting readers.",
    base_unresolved_batch: "Check the previous batch configuration for missing readers or writers.",
    unresolved_events: "A dynamic event topic may hide callers. Verify the publisher and subscriptions.",
    base_unresolved_events: "Check unresolved event topics in the previous revision.",
    stale_repository: "A repository snapshot is stale. Check Hub & freshness.",
    parse_errors: "Some files in the affected services could not be parsed.",
    base_parse_errors: "The previous revision could not be parsed. Verify the base before interpreting new links.",
    metadata_only_repositories: "Check for unsupported or missing code in the metadata-only repositories.",
    other_parse_errors: outsideErrors(r),
    compiler_gaps: compilerWarning(r),
    unresolved_calls: counted(r.unresolved_calls.total, "call") + " could not be linked across the index.",
    missing_owners: "Some affected services have no recorded owner.",
    more_services: "Showing up to 200 affected services. Use Impact analysis for the rest.",
    baseline_unavailable: "Prior evidence is unavailable. Compare pinned Git revisions or establish a fresh baseline before editing.",
    unresolved_route_context: "Resolve conflicting or dynamic servlet prefixes and reindex both revisions.",
  };
  const gaps = report.gaps.filter(gap => !["unknown_start","working_tree_changed","removed_contract","prior_evidence_truncated"].includes(gap)).map(gap => gapLabels[gap] || gap.replaceAll("_", " "));
  const compiler = compilerWarning(r);
  if (compiler && !report.gaps.includes("compiler_gaps")) gaps.push(compiler);
  const unknown = r.unknown_paths.length ? `<p>Missing from this index and omitted from the analysis</p>
    <ul>${r.unknown_paths.map(path => `<li><code>${esc(path)}</code></li>`).join("")}</ul>
    <button type="button" class="link" id="fixReviewPaths">Edit changed files</button>` : "";
  const snapshot = report.snapshot;
  const indexed = report.snapshot_info?.indexed_at || snapshot?.indexed;
  const scope = pretty(report.snapshot_info?.coverage?.scope || "visible_index");
  const stale = snapshot?.files.filter(f=>f.state!=="unchanged") || [];
  if (stale.length) gaps.unshift("The index differs from the working tree or could not be verified. Citations refer to indexed content.");
  const suggested = {...r.tests, candidates:comparison?.tests ?? r.tests?.candidates ?? []};
  const metrics = [[comparison?.union_count ?? r.totals.services, comparing ? "Distinct consumers" : "Other services"], [r.own_service_evidence.length,"Local citations"],
    [suggested.candidates.length,"Suggested tests"], [report.gaps.length,"Review flags"]];
  const source = report.mode === "staged" ? "Staged Git files only · unstaged edits excluded · other files use the saved index" :
    report.analysis_mode ? "Selected Git files · other files use the saved index" : preview ? "Commerce sample · fixed snapshot" :
    !snapshot ? "Indexed files · working tree unchecked" : stale.length ? "Working files differ or could not be checked" :
    snapshot.files.length ? "Selected files match the index at draft time" : "No working files verified";
  const next = stale.length ? "Before reindexing, compare your Git edits with HEAD using contextvoyage review --explain." :
    unknown ? "Check the missing paths and workspace selection before relying on this review." :
    comparison?.partial ? "Verify incomplete evidence before interpreting missing callers." :
    comparison?.rows.some(row=>row.status === "prior_only") || r.removed_contracts?.length ? "Confirm that former consumers have migrated before removing the contract." :
    gaps.length ? "Resolve the coverage issues below before sharing." :
    r.groups.length ? "Verify the cited callers with their owners, then run the relevant tests." :
    r.own_service_evidence.length ? "Check the local citations below and confirm other repositories are in scope." :
    "Confirm repository coverage and look for unlinked callers before drawing conclusions.";
  const coverage = unknown || gaps.length ? `<section class="notice warn review-coverage">
    <h3>Check coverage before sharing</h3>${unknown}
    ${stale.map(f=>`<p>${badge(f.state,"bad")} ${fileButton(f,f.path)}</p>`).join("")}
    ${(comparison?.caller_check?.changed || []).map(f=>`<p>${badge(f.state,"bad")} <code>${esc(f.path)}</code></p>`).join("")}
    ${stale.length ? '<button id="refresh-review" type="button">Reindex and rebuild draft</button>' : ""}
    ${gaps.length ? `<ul>${gaps.map(gap => `<li>${esc(gap)}</li>`).join("")}</ul>` : ""}</section>` : "";
  const links = evidence => evidence.map(e => `<li>${citation(e)} <small>${
    e.relation === "consumes" && e.target.startsWith("topic:") ? "Subscribes to " + esc(e.target.slice(6)) :
      esc(e.relation.replaceAll("_", " "))}</small></li>`).join("");
  const groups = comparing ? comparedConsumers(comparison) : r.groups.map(g => `<div class="list"><strong>${esc(g.service)}</strong>
    <small>${owners(g)}</small>${sampling(g.citations)}
    <details><summary>Dependency chain · ${g.hops} hops</summary>${g.evidence.map(e=>`<p>${esc(e.chain.join(" → "))} · ${esc(e.relation)} · ${esc(e.quality)}</p>`).join("")}</details>
    ${g.evidence.length ? `<ul>${links(g.evidence)}</ul>` : ""}</div>`).join("");
  const actions = `<div class="review-actions">
    <button id="openReviewDraft" type="button" class="${preview ? "primary" : ""}">${preview ? "Preview draft" : "Edit draft"}</button>
    ${preview ? "" : '<button id="saveReview" type="button" class="primary">Download Markdown</button> <button id="copy-review" type="button">Copy Markdown</button>'}</div>`;
  $("#results").innerHTML = `<div id="team-review-output">${panel("Change review summary", `
    ${publishedCallers(offline,comparison)}
    <p><strong>${esc(r.changed_services.join(", ") || "Unknown service")}</strong> · ${esc(r.changed_owners.join(", ") || "No owner recorded")}
    · ${counted(known.length, "indexed file")}</p>
    ${consumerCounts(comparison)}
    ${reviewDetails(report.changes,comparison)}
    <div class="review-counts">${metrics.map(([n,label]) => `<div><strong>${n}</strong>${label}</div>`).join("")}</div>
    <div class="review-guidance"><strong>${source}</strong>
      ${!preview && indexed && !report.workspace_coverage?.refreshed_at ? `<p>Indexed <time datetime="${esc(indexed)}">${esc(indexed.slice(0,19).replace("T"," "))} UTC</time></p>` : ""}
      <p>Traversal of the ${esc(scope)} is ${r.complete ? "complete" : "partial"}. No full working-tree scan. New callers may be missing.</p>
      <p>${next}</p></div>
    ${workspaceCoverage(report.workspace_coverage)}
    ${proposalReview(report)}
    ${DirectoryUI.coverage(report.repository_coverage)}
    ${effectiveRoutes(report)}
    <p id="previousReview" class="notice warn" hidden></p>${coverage}${previousContracts(r, comparing)}
    <div class="review-findings"><div><h3>Who to involve</h3>
    ${groups ? '<p>Ask these owners to verify compatibility at the cited lines.</p>' + groups :
      comparison && Object.values(comparison.selected_consumers || {}).some(items=>items.length) ?
      '<p>Check the consumers listed above. No additional external links found.</p>' :
      '<p>No linked callers in this selection. Check known callers and related repositories.</p>'}</div>
    <div>${testList(suggested)}<p class="policy-state">${report.policy ? esc(pretty(report.policy.assessment)) : "Policy not checked"}</p></div></div>
    <details><summary>Index coverage and exclusions</summary>
      ${report.workspace_coverage ? "" : "<p>Compilers · "+esc(r.analysis?.enabled_compilers?.join(", ") || "None recorded")+"</p>"}
      ${report.skipped ? skippedInputs(report.skipped) : "Skipped inputs unavailable"}</details>
    ${snapshot ? `<details><summary>Indexed file versions</summary>${snapshot.files.map(f=>`<p>${fileButton(f,f.path)} · ${esc(f.state)}
      <small>${esc([f.indexed,f.branch,f.commit,f.digest].filter(Boolean).join(" · "))}</small></p>`).join("")}</details>` : ""}
    ${reviewExtras(report)}
    <details class="review-scope" ${r.groups.length ? "" : "open"}><summary>Reviewed files and same-service evidence</summary>
    ${sampling(r.own_citations)}<ul>${known.map(path => `<li>${report.analysis_mode ? esc(path) : fileButton({path}, path)}</li>`).join("")}${links(r.own_service_evidence)}</ul>
    </details><p>${report.analysis_mode ? "Verify Git citations on the selected side. Other files come from the saved index." : comparing ? "Historical evidence comes from the last managed refresh. A service may use multiple contracts." : "Totals use the current index. Compare revisions to check for removed contracts."}</p>`, actions)}
    <details id="team-markdown" class="panel"><summary>Markdown draft</summary>
    ${preview ? `<pre>${esc(markdown)}</pre>` : `<p>Check citations and remove private details before sharing.</p>
    <textarea id="markdown" aria-label="Markdown draft" rows="12"></textarea>`}</details></div>`;
  if (!preview) wireDraftEditor(markdown, choices);
  if (!preview) saveDraft(reviewRecord(report));
  if (offline?.published) {
    const remaining = Date.parse(offline.published.expires) - Date.now();
    const expire = () => clearPublished("Published evidence expired. Only the local review remains. Download a fresh copy.");
    if (remaining > 0) publishedExpiry = setTimeout(expire,remaining);
    else expire();
  }
  $("#openReviewDraft").onclick = () => {
    const draft = $("#team-markdown");
    draft.open = true;
    ($("#markdown") || draft.querySelector("summary")).focus();
  };
  if ($("#copy-review")) $("#copy-review").onclick = async e => {
    const button = e.currentTarget;
    try { await navigator.clipboard.writeText($("#markdown").value); button.textContent="Copied"; }
    catch { $("#team-markdown").open=true; $("#markdown").select(); }
  };
  if ($("#refresh-review")) $("#refresh-review").onclick = async e => {
    const button = e.currentTarget;
    button.disabled = true;
    if (await watchJob(key,null,{}) && button.isConnected) {
      $("#reloadChanges")?.click();
      $("#draft").requestSubmit();
    }
    button.disabled = false;
  };
  if (unknown) $("#fixReviewPaths").onclick = () => focusReviewPaths(r.unknown_paths);
  return $("#team-review-output h2");
}

const changedPaths = value => [...new Set(value.split(/\r?\n/).filter(path => path.trim()))];
function focusReviewPaths(missing = []) {
  const match = [...document.querySelectorAll("#review-git-files input")].find(input => missing.includes(input.value));
  if (match) {
    match.focus();
    return;
  }
  const additional = $("#review-extra-paths");
  if (additional) additional.open = true;
  $("#review-paths").focus();
}

function editedReview() {
  const editor = $("#markdown");
  return (editor && editor.value !== editor.defaultValue) || $("#notesStatus")?.hasEdits?.();
}

function allowReplacement() {
  if (!editedReview()) return true;
  const target = info.enterprise ? "Enterprise review" : "Team review";
  return confirm("Discard unsaved " + target + " edits? Cancel to keep your work and download it first.");
}

function editedTeamDraft() {
  const editor = $("#team-review-output #markdown");
  return editor && editor.value !== editor.defaultValue;
}

function setupTeamReview() {
  if (preview) setupReviewExamples();
  const form = $("#draft"), field = form.elements.paths, button = form.querySelector(".primary");
  const status = $("#draft-status"), error = $("#draft-error");
  const selected = new Set();
  const paths = () => [...new Set([...selected, ...changedPaths(field.value)])].sort();
  const intent = () => {
    const requirement = $("#review-requirement")?.value.trim(), capability = $("#review-capability")?.value.trim();
    const conditions = ($("#review-conditions")?.value || "").split(",").map(value=>value.trim()).filter(Boolean);
    return { ...(requirement ? {requirement} : {}), ...(capability ? {capability} : {}), ...(conditions.length ? {conditions} : {}) };
  };
  let downloadRevision = 0;
  const selection = () => JSON.stringify([paths(), $("#snapshot-details")?.checked,$("#review-mode")?.value,intent(),downloadRevision]);
  const count = $("#review-selection");
  const updateCount = () => {
    if (!count) return;
    const chosen = new Set(paths());
    count.textContent = counted(chosen.size, "file") + " selected";
    for (const box of document.querySelectorAll("#review-git-files input")) box.checked = chosen.has(box.value);
  };
  let reviewed;
  const changed = () => {
    updateCount();
    error.textContent = "";
    field.removeAttribute("aria-invalid");
    const stale = reviewed !== undefined && selection() !== reviewed;
    if (stale) clearPublished();
    const previous = $("#previousReview");
    if (previous) {
      previous.hidden = !stale;
      previous.textContent = stale ? "File selection changed. This draft still covers the previous selection." : "";
    }
    status.textContent = stale ? "File selection changed. Build a new draft when ready." : "";
  };
  field.oninput = changed;
  for (const input of form.querySelectorAll("#review-policy input")) input.oninput=changed;
  if ($("#snapshot-details")) $("#snapshot-details").onchange=changed;
  if ($("#review-mode")) {
    const section = $("#published-input"), file = $("#published-file"), hash = $("#published-checksum");
    const update = () => {
      downloadRevision++;
      $("#published-selection").textContent = file.files.length || hash.value.trim() ? "· selected" : "(optional)";
      changed();
    };
    const remove = () => {
      file.value = hash.value = "";
      update();
    };
    $("#review-mode").onchange = event => {
      section.hidden = !["compare","staged"].includes(event.target.value);
      if (section.hidden) remove();
      else changed();
    };
    file.onchange = hash.oninput = update;
    $("#published-clear").onclick = remove;
  }
  form.onreset = () => selected.clear();
  form.onsubmit = async e => {
    e.preventDefault();
    e.stopPropagation();
    if (button.disabled) return;
    const files = paths(), submitted = selection();
    const proposal = intent();
    if ((proposal.capability || proposal.conditions) && !proposal.requirement) {
      $("#review-policy").open = true;
      error.textContent = "Enter a business requirement to check a capability or conditions.";
      $("#review-requirement").focus();
      return;
    }
    if (!files.length || files.length > 100) {
      error.textContent = "Select or enter 1 to 100 file paths.";
      const first = $("#review-git-files input");
      if (first) first.focus();
      else focusReviewPaths();
      return;
    }
    button.disabled = true;
    error.textContent = "";
    status.textContent = "Building review draft…";
    const current = () => field.isConnected && selection() === submitted;
    try {
      clearPublished();
      const mode = $("#review-mode")?.value;
      const release = await publishedInput();
      if (!current()) return;
      const git = mode === "staged" ? {analysis_mode:"compare",staged:true} : {analysis_mode:mode};
      const result = await api("change_review", {paths:files,...proposal,...git,...release, provenance:$("#snapshot-details")?.checked});
      if (!current()) return;
      if (!result.report.analysis_mode && !result.report.removed_contracts?.length && result.report.impact.unknown_paths.length === result.report.paths.length) {
        error.textContent = "No files matched this index. Refresh the workspace or choose indexed files.";
        const first = $("#review-git-files input:checked");
        if (first) first.focus();
        else {
          field.setAttribute("aria-invalid", "true");
          focusReviewPaths();
        }
        status.textContent = "";
        return;
      }
      if (editedTeamDraft() && !confirm("Replace the current draft and discard your edits?")) {
        status.textContent = "Kept the current draft.";
        button.disabled = false;
        button.focus();
        return;
      }
      if (preview) $(".sample-walkthrough").open = false;
      const heading = showTeamDraft(result);
      reviewed = submitted;
      status.textContent = "Review draft ready.";
      heading.tabIndex = -1;
      heading.focus({preventScroll: true});
      heading.closest(".panel").scrollIntoView({block: "start"});
    } catch (err) {
      if (!current()) return;
      error.textContent = err.message;
      status.textContent = "";
      button.disabled = false;
      button.focus();
    } finally {
      button.disabled = false;
    }
  };
  if (count) {
    updateCount();
    setupReviewChanges(field, selected, updateCount, changed);
  }
  if (!preview) setupReviewFileSearch(field);
}

function setupReviewChanges(field, selected, updateCount, changed) {
  const status = $("#review-git-status"), files = $("#review-git-files"), reload = $("#reloadChanges");
  const pages = $("#review-git-pages");
  const labels = {A:"Added", M:"Modified", D:"Deleted", R:"Renamed", C:"Copied", T:"Type changed"};
  const conflicts = new Set(["DD", "AU", "UD", "UA", "DU", "AA", "UU"]);
  const describe = code => {
    if (code === "??") return ["Untracked"];
    if (conflicts.has(code)) return ["Merge conflict"];
    return [...code].flatMap((type, i) => type === " " ? [] :
      [(labels[type] || "Changed") + (i ? " · Unstaged" : " · Staged")]);
  };
  const row = (path, status, previous) => `<label class="review-git-file">
    <input type="checkbox"><span><code>${esc(path)}</code>
    ${previous ? `<small>Previously ${esc(previous)}</small>` : ""}<small>${esc(status)}</small></span></label>`;
  const filter=$("#review-filter");
  let pending=false, delay;
  filter.oninput=()=>{clearTimeout(delay); delay=setTimeout(()=>reload.disabled ? pending=true : load(),180);};
  const load = async (offset = 0) => {
    if (reload.disabled) return;
    const restoreFocus = pages.contains(document.activeElement);
    reload.disabled = true;
    status.textContent = "Reading Git status…";
    try {
      const {repositories, total, next_offset, previous_offset} = await api("local_changes", {offset,check:true,query:filter.value.trim()});
      if (!files.isConnected) return;
      const hasErrors = repositories.some(repo => repo.error);
      const visible = repositories.flatMap(repo => repo.changes.map(file => file.path));
      status.textContent = visible.length && total > visible.length ?
        `Showing ${offset + 1}–${offset + visible.length} of ${total} changed files.` :
        total ? counted(total, "changed file") : !repositories.length ? "No active Git checkouts in this workspace." :
          hasErrors ? "Git status is unavailable for one or more checkouts." : "No local changes in the active checkouts.";
      const listed = new Set(visible);
      const retained = [...selected].filter(path => !listed.has(path));
      files.innerHTML = repositories.filter(repo => repo.error || repo.changes.length).map(repo => `
        <fieldset><legend>${esc(repo.name)}</legend>
        ${repo.error ? `<p>${esc(repo.error)}</p>` : ""}
        ${repo.changes.map(file => row(file.path,
          describe(file.code).join(" / ") + (file.indexed ? " · "+(file.state==="unchanged" ? "Matches index" : file.state+" since indexing") : " · Outside the current index"), file.previous)).join("")}
        </fieldset>`).join("") + (retained.length ? `<fieldset><legend>Still selected</legend>
          ${retained.map(path => row(path, "Outside the displayed Git changes")).join("")}</fieldset>` : "");
      const choices = [...visible, ...retained];
      files.querySelectorAll("input").forEach((box, index) => { box.value = choices[index]; });
      const shown=listed;
      const pageButton = (label, next) => next == null ? "" :
        `<button type="button" data-git-page="${next}">${label}</button>`;
      pages.innerHTML = pageButton("Previous files", previous_offset) + pageButton("Next files", next_offset) +
        (visible.length ? '<button type="button" data-bulk="all">Select page</button> <button type="button" data-bulk="indexed">Select indexed on page</button> <button type="button" data-bulk="none">Clear page</button>' : "");
      const indexed = new Set(repositories.flatMap(repo=>repo.changes.filter(f=>f.indexed).map(f=>f.path)));
      for (const button of pages.querySelectorAll("[data-bulk]")) button.onclick = () => {
        for (const path of shown) {
          if (button.dataset.bulk==="none") selected.delete(path);
          else if (button.dataset.bulk==="all" || indexed.has(path)) selected.add(path);
        }
        if (button.dataset.bulk==="none") field.value=changedPaths(field.value).filter(path=>!shown.has(path)).join("\n");
        changed();
      };
      updateCount();
      if (document.activeElement === document.body && restoreFocus) {
        const first = files.querySelector("input") || pages.querySelector("button");
        first?.focus();
      }
    } catch (err) {
      if (files.isConnected) status.textContent = err.message;
    } finally {
      reload.disabled = false;
      if (pending && files.isConnected) {pending=false; load();}
    }
  };
  files.onchange = e => {
    const box = e.target;
    if (box.checked) selected.add(box.value);
    else {
      selected.delete(box.value);
      field.value = changedPaths(field.value).filter(path => path !== box.value).join("\n");
    }
    changed();
  };
  pages.onclick = e => {
    const target = e.target.closest("[data-git-page]");
    if (target) load(Number(target.dataset.gitPage));
  };
  reload.onclick = () => load();
  load();
}

function setupReviewFileSearch(field) {
  const form = $("#review-file-search"), query = form.elements.query;
  const status = $("#review-file-status"), matches = $("#review-file-matches");
  query.oninput = () => {
    matches.replaceChildren();
    status.textContent = "";
  };
  form.onsubmit = async e => {
    e.preventDefault();
    e.stopPropagation();
    const button = form.querySelector("button"), term = query.value.trim(), limit = 8;
    if (button.disabled || !term) return;
    const current = () => query.isConnected && query.value.trim() === term;
    button.disabled = true;
    matches.replaceChildren();
    status.textContent = "Finding indexed files…";
    try {
      const {files, total} = await api("list_files", {query: term, limit});
      if (!current()) return;
      status.textContent = total === 0 ? "No indexed files match. Try a shorter file name." :
        total > limit ? `Showing ${limit} of ${total} matches. Narrow the search for more specific results.` : counted(total, "matching file");
      matches.innerHTML = files.map(file => `<li><button type="button" class="link" data-add-path="${esc(file.path)}">
        Add <code>${esc(file.path)}</code></button></li>`).join("");
    } catch (err) {
      if (current()) status.textContent = err.message;
    } finally {
      button.disabled = false;
    }
  };
  matches.onclick = e => {
    const path = e.target.closest("[data-add-path]")?.dataset.addPath;
    if (!path) return;
    const paths = changedPaths(field.value);
    if (paths.includes(path)) {
      status.textContent = `${path} is already in Changed files.`;
      return;
    }
    field.value = [...paths, path].join("\n");
    field.dispatchEvent(new Event("input", {bubbles: true}));
    status.textContent = `Added ${path} to Changed files.`;
  };
}
