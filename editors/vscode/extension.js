"use strict";

const {execFile} = require("node:child_process");
const {createHash} = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const {promisify} = require("node:util");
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
  if (path.isAbsolute(pick.file) || pick.file.split("/").some(p => !p || p === ".." || p === ".")) {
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
}

function activate(context) {
  register(context, require("vscode"));
}

module.exports = {activate, reviewArgs, citations, openCitation, register};
