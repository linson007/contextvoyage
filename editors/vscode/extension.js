"use strict";

const {execFile} = require("node:child_process");
const {createHash} = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const {isDeepStrictEqual, promisify} = require("node:util");
const run = promisify(execFile);

function reviewArgs(root, file) {
  const args = ["review", "--workspace", root, "--mode", "compare", "--explain"];
  if (!file) return [...args, "--staged"];
  const relative = path.relative(root, file);
  if (!relative || relative === ".." || relative.startsWith(".." + path.sep) || path.isAbsolute(relative)) {
    throw new Error("Select a file in the indexed workspace.");
  }
  return [...args, "--file=" + relative.split(path.sep).join("/")];
}

function citations(report) {
  const seen = new Set(), picks = [];
  for (const group of report.impact?.groups || []) {
    for (const site of group.evidence || []) {
      const {path:file,line,digest} = site;
      if (typeof file !== "string" || /[\u0000-\u001f]/.test(file) ||
          !Number.isSafeInteger(line) || line < 1 || !/^[a-f0-9]{64}$/.test(digest)) continue;
      const key = JSON.stringify([file,line,digest]);
      if (seen.has(key)) continue;
      seen.add(key);
      picks.push({label:file + ":" + line, description:site.relation, file, line, digest});
    }
  }
  return picks;
}

const roles = [
  {label:"Callers", role:"callers", description:"Symbol or declaration at file:line"},
  {label:"Subscribers", role:"consumers", description:"Exact topic"},
  {label:"Publishers", role:"publishers", description:"Exact topic"},
  {label:"Readers", role:"readers", description:"Table.column or storage ID"},
  {label:"Writers", role:"writers", description:"Table.column or storage ID"},
];

function relationshipSites(answer, role) {
  const info = answer?.snapshot_info;
  if (answer?.intent !== role || answer.status !== "matched" || answer.truncated !== false ||
      answer.budget_limited || answer.source !== "omitted" || !Array.isArray(answer.evidence) ||
      !info?.generation || !info.coverage || info.working_tree !== "cited_files_checked" ||
      !Array.isArray(answer.gaps) || answer.gaps.some(gap=>["working_tree_changed","stale_repositories",
        "uncertain_repositories","budget_limited"].includes(gap)) ||
      !Array.isArray(answer.sites) || answer.sites.length > 8) return [];
  const result = [], used = new Set(), seen = new Set();
  for (const site of answer.sites) {
    if (site?.id !== result.length+1 || !Array.isArray(site.evidence) || !site.evidence.length ||
        typeof site.test_hint !== "boolean" || seen.has(site.at)) return [];
    seen.add(site.at);
    for (const index of site.evidence) {
      if (!Number.isSafeInteger(index) || index < 0 || !answer.evidence[index] || used.has(index)) return [];
      used.add(index);
    }
    const evidence = site.evidence.map(i=>answer.evidence[i]);
    const picks = citations({impact:{groups:[{evidence}]}});
    if (picks.length !== 1 || picks[0].label !== site.at ||
        !evidence.every(e=>e.digest === picks[0].digest && e.path === picks[0].file && e.line === picks[0].line)) return [];
    result.push({...picks[0], description:role + (site.test_hint ? " · possible test" : "")});
  }
  return used.size === answer.evidence.length ? result : [];
}

function comparisonData(answer) {
  const {analyzed_at, ...snapshot_info} = answer.snapshot_info;
  return {...answer, snapshot_info};
}

function citationSummary(report, items) {
  const info = report.snapshot_info || {}, coverage = info.coverage || {};
  const gaps = [...new Set([...(report.gaps || []), ...(info.limitations || [])])];
  return [
    "Current review · " + (report.summary?.state || "UNKNOWN"),
    "Scope · " + (coverage.scope || "unknown") + " · inventory " + (coverage.inventory || "unknown"),
    "Indexed · " + (info.indexed_at || "unknown") + " · working files " + (info.working_tree || "unchecked"),
    "Only selected files are checked. New callers can be missing.",
    "Limitations · " + (gaps.join(", ") || "none reported"),
    "Current external citations shown · " + items.length,
    ...items.map(item => "  " + item.label),
    "Run ContextVoyage: Review Active File to check previous callers, owners and tests."
  ].join("\n") + "\n";
}

async function openCitation(vscode, root, pick) {
  // Never open an arbitrary URI from the report or a path outside this workspace.
  if (path.isAbsolute(pick.file) || pick.file.includes("\\") || pick.file.split("/").some(p => !p || p === ".." || p === ".")) {
    throw Error("Invalid citation");
  }
  const folder = await fs.realpath(root);
  const target = path.join(folder, pick.file);
  if (await fs.realpath(target) !== target || !(await fs.stat(target)).isFile()) {
    throw Error("Citation moved");
  }
  const bytes = await fs.readFile(target);
  if (createHash("sha256").update(bytes).digest("hex") !== pick.digest) throw Error("Stale citation");
  const document = await vscode.workspace.openTextDocument(vscode.Uri.file(path.join(root,pick.file)));
  if (document.isDirty || document.lineCount < pick.line ||
      document.getText() !== bytes.toString("utf8").replace(/^\uFEFF/,"")) throw Error("Editor contents differ");
  return vscode.window.showTextDocument(document, {selection:document.lineAt(pick.line-1).range});
}

function register(context, vscode, execute = run) {
  const {workspace, window} = vscode;
  const channel = window.createOutputChannel("ContextVoyage");
  context.subscriptions.push(channel);

  async function findSites() {
    if (!workspace.isTrusted) return void window.showWarningMessage("Choose a trusted workspace.");
    const editor = window.activeTextEditor, doc = editor?.document;
    const folder = doc?.uri.scheme === "file" && workspace.getWorkspaceFolder(doc.uri);
    if (folder?.uri?.scheme !== "file" || doc.isDirty) {
      return void window.showWarningMessage("Open and save a file in a local indexed folder.");
    }
    const version = doc.version, root = folder.uri.fsPath;
    const ready = () => workspace.isTrusted && !doc.isClosed && !doc.isDirty &&
      doc.version === version && workspace.getWorkspaceFolder(doc.uri)?.uri.fsPath === root;
    const selection = editor.selection;
    const value = !selection.isEmpty && selection.isSingleLine ? doc.getText(selection).trim() : "";
    const invalid = text => !text.trim() || text.startsWith("-") || text.length>512 ||
      /[\u0000-\u001f]/.test(text) ? "Enter one literal target, up to 512 characters." : undefined;
    const kind = await window.showQuickPick(roles,{title:"Which relationship do you want to inspect?"});
    if (!kind) return;
    const query = await window.showInputBox({title:kind.description, value:invalid(value) ? "" : value,
      prompt:"Check the target before sending it to your local CLI.", validateInput:invalid});
    if (!query || invalid(query) || !ready()) return;
    const executable = workspace.getConfiguration("contextvoyage").get("executable", "contextvoyage");
    if (executable !== "contextvoyage" && !path.isAbsolute(executable)) {
      return void window.showErrorMessage("Set contextvoyage.executable to an absolute path.");
    }
    const args = ["explore", query, "--sites", kind.role, "--workspace", root, "--limit", "8",
      "--source", "none", "--max_bytes", "32768"];
    const read = async extra => JSON.parse((await execute(executable, [...args, ...extra], {
      cwd:root, shell:false, windowsHide:true, timeout:30000, maxBuffer:131072
    })).stdout);
    try {
      const report = await read([]);
      if (!ready()) throw Error("Changed workspace");
      const items = relationshipSites(report,kind.role), info = report.snapshot_info;
      channel.replace([
        kind.label + " · " + report.status,
        "Scope · " + info.coverage.scope + " · " + info.working_tree,
        "Indexed · " + (info.indexed_at || "unknown"),
        "Limitations · " + [...new Set([...(report.gaps || []), ...(info.limitations || [])])].join(", "),
        report.next_step || "Only visible indexed sites are checked. Verify new files and runtime behavior separately.",
        ...items.map(item=>"  " + item.label + " · " + item.description)
      ].join("\n") + "\n");
      if (!items.length) {
        channel.show(true);
        return void window.showWarningMessage("No verified lines to open. Check the status and coverage in Output.");
      }
      const pick = await window.showQuickPick(items,{title:kind.label + " in the visible index",
        placeHolder:"Check scope and limitations in ContextVoyage Output"});
      if (!pick) return;
      if (!ready()) throw Error("Changed input");
      const latest = await read(["--expected_generation",info.generation]);
      const current = relationshipSites(latest,kind.role);
      if (!ready() || latest.snapshot_info?.generation !== info.generation ||
          !isDeepStrictEqual(comparisonData(latest),comparisonData(report)) ||
          !isDeepStrictEqual(current,items)) throw Error("Changed selection");
      return await openCitation(vscode, root, pick);
    } catch (error) {
      channel.clear();
      window.showWarningMessage(error.code === "ENOENT"
        ? "ContextVoyage CLI missing. Set contextvoyage.executable to the absolute installed CLI path."
        : "Cannot verify these sites. Check the CLI version, save edits and refresh the indexed workspace.");
    }
  }

  async function review(staged, open = false) {
    if (!workspace.isTrusted) return void window.showWarningMessage("Review requires a trusted workspace.");
    const doc = window.activeTextEditor?.document;
    if (!staged && (doc?.uri.scheme !== "file" || doc.isDirty)) {
      return void window.showWarningMessage("Open and save a local file before reviewing it.");
    }
    const folders = workspace.workspaceFolders || [];
    const folder = staged
      ? (folders.length === 1 ? folders[0] : await window.showWorkspaceFolderPick())
      : workspace.getWorkspaceFolder(doc.uri);
    if (!folder || folder.uri.scheme !== "file") {
      return void window.showWarningMessage("Select a local folder registered with ContextVoyage.");
    }
    const executable = workspace.getConfiguration("contextvoyage").get("executable", "contextvoyage");
    if (executable !== "contextvoyage" && !path.isAbsolute(executable)) {
      return void window.showErrorMessage("Set contextvoyage.executable to an absolute path.");
    }
    try {
      const version = doc?.version;
      const args = reviewArgs(folder.uri.fsPath, staged ? null : doc.uri.fsPath);
      if (open) args.push("--json");
      const {stdout} = await execute(executable, args, {
        cwd: folder.uri.fsPath, shell: false, windowsHide: true, timeout: 120000, maxBuffer: 8388608
      });
      if (open) {
        const report = JSON.parse(stdout), items = citations(report);
        channel.replace(citationSummary(report, items));
        if (!items.length) {
          channel.show(true);
          window.showWarningMessage("No current external citations in this selection. Review scope and coverage in the output channel.");
          return;
        }
        const pick = await window.showQuickPick(items, {
          title:"Current callers in the selected workspace",
          placeHolder:"Visible index only · " + (report.summary?.state || "UNKNOWN") + " · check coverage in Output"
        });
        if (!pick) return;
        if (!workspace.isTrusted || workspace.getWorkspaceFolder(doc.uri)?.uri.fsPath !== folder.uri.fsPath ||
            doc.isDirty || doc.isClosed || doc.version !== version) {
          window.showWarningMessage("The selected file or workspace changed. Save the file and repeat the review.");
          return;
        }
        try {
          return await openCitation(vscode,folder.uri.fsPath,pick);
        } catch {
          window.showWarningMessage("Citation unavailable or changed. Save edits, refresh the workspace and repeat the review.");
          return;
        }
      }
      channel.replace(stdout);
      channel.show(true);
    } catch (error) {
      channel.clear();
      window.showErrorMessage(error.code === "ENOENT"
        ? "ContextVoyage CLI missing. Set contextvoyage.executable to the absolute installed CLI path."
        : "Review failed. Check the CLI path and run contextvoyage review in the indexed folder for details.");
    }
  }

  for (const [command, staged] of [["reviewFile",false], ["reviewStaged",true]]) {
    context.subscriptions.push(vscode.commands.registerCommand("contextvoyage." + command, () => review(staged)));
  }
  context.subscriptions.push(vscode.commands.registerCommand("contextvoyage.openCitation", () => review(false, true)));
  context.subscriptions.push(vscode.commands.registerCommand("contextvoyage.findSites", findSites));
}

function activate(context) {
  register(context, require("vscode"));
}

module.exports = {activate, reviewArgs, citations, openCitation, relationshipSites, register};
