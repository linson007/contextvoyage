"use strict";

// Local dashboard only. The static Commerce site has no workspace editor.
function worktreeRows(id, name, group) {
  if (!group) return "";
  const entries = Object.entries(group.members);
  return `<div class="worktrees">${entries.map(([path, item]) => {
    const current = path === group.active;
    const branch = item.branch || (item.commit ? "Detached HEAD" : "Branch unavailable");
    const revision = item.commit ? ` · <code title="${esc(item.commit)}">${esc(item.commit.slice(0, 10))}</code>` : "";
    const pathLabel = entries.length > 1 || path !== name ? `<strong>${esc(path)}</strong> · ` : "";
    const action = current
      ? (entries.length > 1 ? badge("Active", "good") : "")
      : `${badge("Excluded")} <button data-refresh="${id}" data-group="${esc(name)}" data-tree="${esc(path)}">Use this worktree</button>`;
    return `<div class="row"><span>${pathLabel}${esc(branch)}${revision}</span><span>${action}</span></div>`;
  }).join("")}</div>`;
}

function checkoutList(id) {
  const { unavailable, repositories, indexed, times, worktrees } = info.workspaces[id];
  if (unavailable) return note("Index unavailable. Try reindexing this workspace.", "warn");
  if (!repositories) return "<p>Reindex this workspace to see its Git repositories.</p>";
  const entries = Object.entries(repositories);
  const groups = new Map(Object.entries(worktrees || {}).map(([name, group]) => [group.active, [name, group]]));
  const stamp = indexed ? "<p>Last full refresh " + esc(new Date(indexed).toLocaleString()) + "</p>" : "";
  if (!entries.length) return stamp + "<p>No Git checkouts in the indexed selection. See Overview for indexed folders.</p>";
  const guide = !groups.size
    ? "<p>Reindex all to group linked worktrees.</p>"
    : [...groups.values()].some(([, group]) => Object.keys(group.members).length > 1)
      ? "<p>Only the active worktree contributes to the graph. Switching refreshes the whole workspace and leaves Git files unchanged.</p>" : "";
  return stamp + guide + `<details open><summary>${entries.length} Git ${entries.length === 1 ? "repository" : "repositories"}</summary>
    <div class="checkouts">${entries.map(([path, { files, errors }]) => {
      const [name, group] = groups.get(path) || [path];
      const status = errors
        ? badge(errors + (errors === 1 ? " error" : " errors"), "bad")
        : files ? badge("Indexed", "good") : badge("No supported files");
      return `<div class="row list"><div><b>${esc(name === "." ? label(id) + " (root)" : name)}</b>
        ${times?.[path] ? `<p>Last indexed ${esc(new Date(times[path]).toLocaleString())}</p>` : ""}</div>
        <span>${esc(files)} ${files === 1 ? "file" : "files"}　${status}
          <button data-refresh="${id}" data-repo="${esc(path)}" aria-label="Reindex ${esc(path)}">Reindex</button> ${worktrees?.["."]?"":removeRepositoryButton(id, path)}</span>${worktreeRows(id, name, group)}</div>`;
    }).join("")}</div></details>`;
}
function savedWorkspace(id) {
  const {index, bytes} = info.workspaces[id];
  return `<div class="list"><div class="row">
    <div><b>${esc(label(id))}</b><p>${esc(info.repos[id])}</p>
    ${index ? `<small>Private index · ${esc(index)} · ${(bytes/1048576).toFixed(1)} MiB excluding journal</small>` : ""}
    </div><div><button data-open="${esc(id)}">Open</button>
      ${["files","compare","review","tools"].map(view=>`<button class="link" data-workspace="${esc(id)}" data-view="${view}">${esc(pages[view][0])}</button>`).join("")}
      <button data-refresh="${esc(id)}">Reindex all</button></div>
    </div>${workspaceActions(id)}${checkoutList(id)}
    <details class="keep-index"><summary>Keep the private index on disk</summary><p>Remove the shortcut and keep the index for existing clients. You’ll need to manage the file separately.</p>
      <button data-remove="${esc(id)}">Remove from list only</button></details></div>`;
}

function sharedWorkspace(data) {
  const teams = new Map((data.teams || []).map(t=>[t.id,t.name]));
  const repositories = data.repositories.map(repo=>{
    const owner = teams.get(repo.primary) || repo.primary;
    const job = repo.job?.phase;
    const state = repo.status === "indexed" ? "good" : repo.status === "missing" ? "" : "warn";
    return `<div class="list row"><div><b>${esc(repo.name)}</b>
      ${info.directory ? `<small>${esc(owner || "Unassigned")}${repo.registered ? "" : " · Unregistered"}</small>` : ""}</div>
      <div>${badge(repo.status,state)} ${job && job!==repo.status && job!=="indexed" ? badge(job) : ""}</div></div>`;
  }).join("");
  const action = info.directory
    ? `<button class="primary" data-page="directory" data-directory-tab="repositories">${data.settings ? "Manage repositories" : "Set up Enterprise"}</button>`
    : jump("freshness","Publication details");
  const total = data.repositories.length;
  return `<div class="list"><div class="row"><h3>${esc(label(key))}</h3>${action}</div>
    ${total ? `<details open><summary>${total} ${total===1 ? "repository" : "repositories"}</summary>
      <div class="checkouts">${repositories}</div></details>` : "<p>No repositories in this graph yet.</p>"}</div>`;
}

function workspaces(shared) {
  const current = shared ? sharedWorkspace(shared) : key in info.repos ? savedWorkspace(key) : "";
  const others = Object.keys(info.repos).filter(id=>id!==key);
  return (
    (current ? panel("Current workspace", `<div class="current-workspace">${current}</div>`) : "") +
    panel(
      "Add a local workspace",
      "<p>Choose a trusted project folder or a parent of several checkouts. Each workspace stores its own private, searchable index.</p>" +
        "<p>Git checkouts only discovers new repositories on full refreshes. Choose repositories saves a fixed list.</p>" +
        form("add", prompt("path", "~/projects/my-service") +
          '<input name="team_name" aria-label="Team name (optional)" maxlength="120" placeholder="Team name (optional)">' +
          '<select name="scope" aria-label="Index scope"><option value="saved">Saved scope or all supported files</option><option value="git">Git checkouts only</option><option value="pick">Choose repositories</option></select>', "Add & index") +
        '<div id="pick-checkouts"></div>',
    ) +
    (others.length ? panel(current ? "Other workspaces" : "Your workspaces", others.map(savedWorkspace).join("")) : "") +
    panel(
      "Setup guide",
      "<p>For pipx, run <code>pipx inject contextvoyage 'contextvoyage[languages]'</code>. In a virtual environment use <code>python -m pip install 'contextvoyage[languages]'</code>. Restart the dashboard and refresh.</p><p>1. Add a folder, then check Index health for parser errors.</p><p>2. Select a node on the graph to see the source of a connection.</p><p>3. Reindex after edits. The dashboard reads the latest saved index for each query.</p><p>For Java, Kotlin, C#, JavaScript, TypeScript, Go and YAML, install the language extra. Stop the old dashboard first and run these commands in your project.</p><pre>uv tool install --force --python 3.13 'contextvoyage[languages]'\ncontextvoyage refresh\ncontextvoyage web</pre>",
    )
  );
}

function workspaceActions(id) {
  return `<div class="actions workspace-actions">
    <button class="primary" data-edit-repos="${esc(id)}">Add repositories</button>
    <button class="workspace-danger" data-delete-workspace="${esc(id)}">Delete workspace</button>
  </div>`;
}
function removeRepositoryButton(id, path) {
  if (path==="." || path.includes("/")) return "";
  return `<button class="workspace-danger" data-edit-repos="${esc(id)}" data-omit="${esc(path)}"
    aria-label="Remove ${esc(path)} from workspace">Remove from workspace</button>`;
}

// Keep the modal open on a failed scan, an active writer, or a stale selection.
function workspaceDialog(title, content, submitLabel, action, destructive=false) {
  showDetail(`<form id="workspace-editor">
    <h2 id="workspace-title">${esc(title)}</h2>${content}
    <p role="alert"></p>
    <div class="actions"><button type="button" data-dismiss>Cancel</button>
      <button class="${destructive?"workspace-danger confirm":"primary"}" type="submit">${esc(submitLabel)}</button></div>
  </form>`);
  const editor=$("#workspace-editor");
  dialog.setAttribute("aria-labelledby","workspace-title");
  dialog.addEventListener("close",()=>dialog.removeAttribute("aria-labelledby"),{once:true});
  const dismiss=editor.querySelector("[data-dismiss]");
  dismiss.onclick=()=>dialog.close();
  dismiss.focus();
  editor.onsubmit=async event=>{
    event.preventDefault();
    event.stopPropagation();
    if (editor.ariaBusy==="true") return;
    const submit=editor.querySelector("[type=submit]");
    const error=editor.querySelector('[role="alert"]');
    const controls=[...editor.querySelectorAll(":enabled"), $("#close")];
    const cancel=e=>e.preventDefault();
    dialog.addEventListener("cancel",cancel);
    controls.forEach(c=>c.disabled=true);
    editor.ariaBusy="true";
    error.textContent="";
    const text=submit.textContent;
    submit.textContent="Working…";
    try {
      await action(editor,submit);
    } catch(err) {
      if (dialog.open && editor.isConnected) error.textContent=err.message;
      else fail(err);
    } finally {
      dialog.removeEventListener("cancel",cancel);
      controls.forEach(c=>c.disabled=false);
      editor.ariaBusy="false";
      if (submit.textContent==="Working…") submit.textContent=text;
    }
  };
  return editor;
}

async function confirmWorkspaceDeletion(id, token) {
  const plan=await api("deletion_preview",{}, "", id);
  if (serial!==token || dialog.open) return;
  workspaceDialog(`Delete ${label(id)}?`, `<p class="workspace-path">${esc(plan.root)}</p>
    <p>This permanently removes the workspace from the dashboard, its indexing history and any saved reviews and searches for it in this browser.</p>
    ${plan.index ? `<p><strong>Private index to delete</strong> · ${(plan.bytes/1048576).toFixed(1)} MiB before journals</p><code>${esc(plan.index)}</code>` : "<p>The index file is already missing.</p>"}
    <p>Git checkouts, original exports and external client settings stay on disk. Stop readers and watchers first. Clients pointing at this index will need a new path.</p>`,
    "Delete workspace", async ()=>{
      await api("delete_workspace",{confirmation:plan.confirmation},"",id);
      dialog.close();
      for (const name of ["guide:"+id,"searches:"+id,historyKey(id)]) localStorage.removeItem(name);
      for (const cache of [searchHistory, baskets, projectProfiles]) cache.delete(id);
      for (const cache of [positions,listPositions]) {
        for (const name of cache.keys()) if (name.startsWith(id+":")) cache.delete(name);
      }
      await render("repos","",0,false,id===key ? "demo" : key);
    },true);
}

async function editRepositories(id, omit, token) {
  const choices=await api("workspace_checkouts",{}, "",id);
  if (serial!==token || dialog.open) return;
  const {root,names,checked,preserved,missing,hosts,sibling,linked}=choices;
  const current=new Set(checked);
  const chosen=new Set(checked);
  if (omit) {
    if (sibling || (!current.has(omit) && !missing.includes(omit))) throw Error("Repository list changed. Reload this workspace.");
    chosen.delete(omit);
    for (const group of linked) if (group.includes(omit)) group.forEach(path=>chosen.delete(path));
  }
  if (sibling) chosen.add(sibling);
  const title=omit ? `Remove ${omit} from workspace?` : sibling ? "Index sibling repositories" : "Add repositories";
  const options=names.slice().sort((a,b)=>Number(current.has(a))-Number(current.has(b)));
  const siblingNote=sibling ? `<p>${esc(sibling)} is a standalone checkout. ${choices.existing?"Update the existing":"Create a separate"} parent workspace to connect it with its siblings. Include this checkout and at least one sibling. Your standalone index stays unchanged.</p>` : "";
  const editor=workspaceDialog(title, `${siblingNote}<p class="workspace-path">${esc(root)}</p>
    ${omit ? "" : `<p>Choose Git checkouts directly under this folder. To add another, clone it there and reopen this list.</p>
      ${names.length ? `${names.length>6?'<input type="search" placeholder="Find a checkout" aria-label="Find a checkout">':""}
      <div class="workspace-options">${options.map(n=>`<label><input type="checkbox" value="${esc(n)}" ${chosen.has(n)?"checked":""}>
        <strong>${esc(n)}</strong>${current.has(n)?badge("In workspace"):badge("Available","good")}</label>`).join("")}</div>` : "<p>No immediate Git checkouts found.</p>"}`}
    <div class="workspace-changes" role="status"></div>
    ${choices.excluded.length?`<p>Excluded directory names · ${esc(choices.excluded.join(", "))}. Use contextvoyage init to change exclusions.</p>`:""}
    ${choices.excluded_checkouts.length?`<p>Git checkouts blocked by those exclusions · ${esc(choices.excluded_checkouts.join(", "))}. To select one, first revise the recursive rules with <code>contextvoyage init --exclude</code>.</p>`:""}
    ${preserved.length?`<p>Other folders and root files kept in scope · ${esc(preserved.join(", "))}</p>`:""}
    <p>Reindexing saves a fixed selection, updates searchable source and rebuilds connections. Your Git files stay on disk.</p>
    <div class="workspace-preview"></div>`,
    "Review changes", async (_,submit)=>{
      if (!reviewed) {
        await review();
        submit.textContent=applyText;
        return;
      }
      const result=await api("start_add",reviewed,root);
      dialog.close();
      await watchJob(result.key,sibling ? token : null);
    },Boolean(omit));
  let reviewed=null;
  const applyText=omit?"Remove & reindex":"Save & reindex";
  const submit=editor.querySelector("[type=submit]");
  const previewBox=editor.querySelector(".workspace-preview");
  const changes=editor.querySelector(".workspace-changes");
  const dropHosts=()=>Object.keys(hosts).filter(host=>!chosen.has(hosts[host])).sort();
  function update() {
    reviewed=null;
    previewBox.replaceChildren();
    editor.querySelector('[role="alert"]').textContent="";
    submit.textContent="Review changes";
    const added=[...chosen].filter(n=>!current.has(n));
    const removed=[...checked.filter(n=>!chosen.has(n)),...missing];
    const dropped=dropHosts();
    const absent=(choices.expected || []).filter(name=>!chosen.has(name));
    changes.innerHTML=`<strong>${chosen.size} selected</strong>
      ${added.length ? `<p>Added · ${esc(added.join(", "))}</p>` : ""}
      ${removed.length ? `<p>Removed from the index · ${esc(removed.join(", "))}</p>` : ""}
      ${dropped.length ? `<p>Host aliases removed from this index · ${esc(dropped.join(", "))}. Your team configuration file stays unchanged.</p>` : ""}
      ${missing.length ? `<p>Missing checkouts · ${esc(missing.join(", "))}</p>` : ""}
      ${absent.length ? `<p>Outside this index but listed in your team configuration · ${esc(absent.join(", "))}</p>` : ""}
      ${!chosen.size && choices.existing ? "<p>No Git checkouts will remain. You can add repositories again later.</p>" : ""}`;
    submit.disabled=!(added.length || removed.length) || (!chosen.size && !choices.existing) ||
      Boolean(sibling && (chosen.size<2 || !chosen.has(sibling)));
  }
  async function review() {
    const scope={only:[...chosen],selection_id:choices.selection_id,drop_hosts:dropHosts()};
    const scan=await api("preview_scope",scope,root);
    if (!editor.isConnected || !dialog.open) return;
    reviewed=scope;
    previewBox.innerHTML=`<strong>${counted(scan.count,"supported file")} to index</strong>
      <p>Repositories after reindexing · ${esc(scan.repositories.join(", ") || "None")}</p>
      ${scan.examples.length ? `<details><summary>Preview indexed paths</summary><pre>${esc(scan.examples.join("\n"))}</pre></details>` : ""}`;
    previewBox.scrollIntoView({block:"nearest"});
  }
  const inputs=[...editor.querySelectorAll("[type=checkbox]")];
  for (const input of inputs) input.onchange=()=>{
    const group=linked.find(paths=>paths.includes(input.value)) || [input.value];
    for (const box of inputs) if (group.includes(box.value)) {
      box.checked=input.checked;
      if (box.checked) chosen.add(box.value);
      else chosen.delete(box.value);
    }
    update();
  };
  const find=editor.querySelector("[type=search]");
  if (find) find.oninput=()=>{
    for (const input of inputs) input.parentElement.hidden=!input.value.toLowerCase().includes(find.value.trim().toLowerCase());
  };
  update();
  if (omit) editor.requestSubmit();
}

// Served only by the private init session. Keep paths out of local storage and the public demo.
async function deploymentSetup() {
  document.body.classList.add("deployment-setup");
  document.title = "Set up ContextVoyage";
  const open = async target => {
    await render(target.page, "", 0, false, target.key);
    if (target.page === "repos") {
      const add = $("#add");
      add.elements.path.value = target.root;
      add.elements.scope.value = target.pick ? "pick" : "saved";
      add.oninput();
      if (target.pick) add.requestSubmit();
    }
    document.body.classList.remove("deployment-setup");
    document.title = "ContextVoyage • Workspace";
    const title = $("#view h1");
    title.tabIndex = -1;
    title.focus();
  };
  const data = await api("setup");
  if (data.page) return open(data);
  const glyph = paths => `<svg viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor"
    stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">${paths}</svg>`;
  const team = glyph('<circle cx="12" cy="10" r="5"/><path d="M3 27v-3a9 7 0 0 1 18 0v3M21 6a5 5 0 0 1 0 9m3 3q5 1 5 7v2"/>');
  const enterprise = glyph('<rect x="10" y="3" width="12" height="8" rx="2"/><path d="M16 11v5M8 21v-5h16v5"/><rect x="2" y="21" width="12" height="8" rx="2"/><rect x="18" y="21" width="12" height="8" rx="2"/>');
  view.innerHTML = `<div class="setup-heading"><div class="brand">${$(".brand").innerHTML}</div>
    <span>Private setup</span></div>
    <h1>How will you use ContextVoyage?</h1>
    <p>Both options run locally. Enterprise also supports shared servers and cloud deployments.</p>
    <div class="deployment-options">
      <section class="panel">${team}<h2>Teams</h2>
        <p>Review changes across local repositories and connect a coding agent to your workspace.</p>
        <div class="setup-detail"><strong>Starting folder</strong><code>${esc(data.root)}</code>
          <p>Review the folder and files before indexing.</p></div>
        <button class="primary" data-deployment="teams">Set up Teams</button>
      </section>
      <section class="panel">${enterprise}<h2>Enterprise</h2>
        <p>Manage multiple teams, assign repositories and track dependencies across your organization.</p>
        <div class="setup-location">
          <label for="enterprise-location">Run Enterprise on</label>
          <select id="enterprise-location">
            <option value="native">This computer without Docker</option>
            ${Object.entries(data.deployments).map(([id, option]) =>
              `<option value="${esc(id)}">${esc(option.label)}</option>`).join("")}
          </select>
        </div>
        <div class="setup-detail" id="native-location"><strong>${data.existing ? "Existing" : "New"} organization directory</strong>
          <code>${esc(data.directory)}</code>
          ${data.local ? `<label><input type="checkbox" id="local-worker"> Enable Git discovery and indexing in the starting folder</label>
            <small>Use the original trusted folder. This saves it privately so <code>contextvoyage web</code> can resume indexing.</small>` :
            '<p>For Git discovery, run <code>contextvoyage init</code> from the parent of your checkouts. You can register CI repositories here.</p>'}
        </div>
        <button class="primary" data-deployment="enterprise">${data.existing ? "Manage Enterprise" : "Set up Enterprise"}</button>
        <div class="setup-detail" id="server-location" aria-live="polite" hidden></div>
        <button class="primary" id="server-command" hidden>Copy setup command</button>
      </section>
    </div><p class="setup-foot">Keep this link private. Press Ctrl+C in your terminal to stop the dashboard.</p>`;
  const buttons = [...view.querySelectorAll("[data-deployment]")];
  const location = $("#enterprise-location"), details = $("#server-location"), copy = $("#server-command");
  location.onchange = () => {
    const option = data.deployments[location.value];
    $("#native-location").hidden = $("[data-deployment=enterprise]").hidden = Boolean(option);
    details.hidden = copy.hidden = !option;
    $("#error").textContent = "";
    if (!option) return;
    details.innerHTML = `<p>${esc(option.description)}</p>
      <strong>Print setup steps in your terminal</strong><code>${esc(option.command)}</code>
      <a href="${esc(option.guide)}" rel="noreferrer" target="_blank">Read the deployment guide ↗</a>`;
    copy.dataset.copy = option.command;
    copy.textContent = "Copy setup command";
  };
  for (const button of buttons) button.onclick = async event => {
    event.stopPropagation();
    const deployment = button.dataset.deployment;
    const local = deployment === "enterprise" && Boolean($("#local-worker")?.checked);
    const label = button.textContent;
    location.disabled = true;
    buttons.forEach(b => b.disabled = true);
    $("#error").textContent = "";
    button.textContent = "Opening…";
    try {
      await open(await api("choose", {deployment, local}));
    } catch (err) {
      location.disabled = false;
      buttons.forEach(b => b.disabled = false);
      button.textContent = label;
      fail(err);
    }
  };
}
