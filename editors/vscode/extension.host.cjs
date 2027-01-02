"use strict";

// Run only in the disposable multi-root development host described in README.md.
const assert = require("node:assert/strict");
const path = require("node:path");
const {execFileSync} = require("node:child_process");
const vscode = require("vscode");
const {register, openCitation} = require("./extension");

async function within(step, operation, ms = 45000) {
  let timer;
  try {
    return await Promise.race([operation, new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error("VS Code host timed out while " + step)), ms);
    })]);
  } finally {
    clearTimeout(timer);
  }
}

exports.run = async function () {
  const ext = vscode.extensions.getExtension("contextvoyage.contextvoyage");
  assert(ext);
  await within("activating ContextVoyage", ext.activate());
  const commands = await within("listing commands", vscode.commands.getCommands(true));
  assert(commands.includes("contextvoyage.openCitation"));
  assert(commands.includes("contextvoyage.findSites"));
  const roots = vscode.workspace.workspaceFolders;
  assert.equal(roots.length, 2);
  assert(vscode.workspace.isTrusted);
  const root = roots[1].uri.fsPath;
  assert.equal(path.basename(root), "my shop");
  const api = path.join(root, "orders/api.py");
  const input = await within("loading orders/api.py", vscode.workspace.openTextDocument(vscode.Uri.file(api)));
  await within("showing orders/api.py", vscode.window.showTextDocument(input));
  // The CLI itself permits 120 seconds for each review.
  await within("reviewing the active file", vscode.commands.executeCommand("contextvoyage.reviewFile"), 130000);
  const cli = vscode.workspace.getConfiguration("contextvoyage").get("executable");
  const selected = {};
  const messages = [], handlers = {};
  let executable = cli, output;
  // Only supply the two picker choices and collect the output. Use the host's real
  // documents, workspace folders, CLI subprocess, filesystem and selection API.
  const proxy = {
    commands:{registerCommand:(id, handler) => {handlers[id] = handler;}},
    Uri:vscode.Uri,
    workspace:{
      isTrusted:vscode.workspace.isTrusted, workspaceFolders:roots,
      openTextDocument:uri=>vscode.workspace.openTextDocument(uri),
      getWorkspaceFolder:uri=>vscode.workspace.getWorkspaceFolder(uri),
      getConfiguration:()=>({get:()=>executable}),
    },
    window:{
      get activeTextEditor() {return vscode.window.activeTextEditor;},
      createOutputChannel:()=>({replace:text=>output=text, clear:()=>output="", show:()=>{}}),
      showErrorMessage:msg=>messages.push(msg), showWarningMessage:msg=>messages.push(msg),
      showWorkspaceFolderPick:async()=>roots[1],
      showInputBox:async()=> "order.cancelled",
      showQuickPick:async(items)=>{
        if (items.some(item=>item.role)) return items.find(item=>item.role==="consumers");
        selected.pick = items.find(item=>item.label==="shipping/listener.py:1");
        return selected.pick;
      },
      showTextDocument:(doc, opts)=>vscode.window.showTextDocument(doc, opts),
    },
  };
  register({subscriptions:[]}, proxy);
  const editor = await within("opening the Shipping citation", handlers["contextvoyage.openCitation"](), 130000);
  const {pick} = selected;
  assert(pick && editor, "Missing Shipping citation");
  assert.match(output,/Current review · (REVIEW|UNKNOWN)/);
  assert.match(output,/Scope · (visible_index|saved_selection) · inventory unknown/);
  assert.match(output,/shipping\/listener.py:1/);
  assert.equal(editor.document.uri.fsPath, path.join(root, pick.file));
  assert.equal(editor.selection.start.line, 0);
  assert.match(editor.document.getText(editor.selection), /order\.cancelled/);
  const saved = editor.document.getText();
  assert(!editor.document.isDirty);
  assert(await within("making an unsaved change", editor.edit(change=>change.insert(new vscode.Position(0,0),"# unsaved check\n"))));
  try {
    assert(editor.document.isDirty);
    await within("checking an unsaved change", assert.rejects(openCitation(vscode,root,pick), /Editor contents differ/));
  } finally {
    await within("undoing the change", vscode.commands.executeCommand("undo"));
  }
  assert.equal(editor.document.getText(),saved);
  assert(!editor.document.isDirty);
  await assert.rejects(openCitation(vscode,root,{...pick,digest:"0".repeat(64)}));
  await assert.rejects(openCitation(vscode,root,{...pick,file:"../other/test.py"}));
  assert.match(execFileSync("git", ["-C",path.join(root,"orders"),"show",":api.py"],{encoding:"utf8"}),/order\.staged/);
  await within("reviewing the staged rename", handlers["contextvoyage.reviewStaged"](), 130000);
  assert.equal(messages.length,0);
  assert.match(output,/Input · compare · staged files/);
  assert.match(output,/orders\/api\.py/);
  assert.match(output,/order\.staged/);
  const site = await within("checking a relationship site", handlers["contextvoyage.findSites"](), 80000);
  assert(site, "No current site: " + messages.join(" "));
  assert.match(output,/Subscribers · matched/);
  assert.match(output,/cited_files_checked/);
  assert.equal(site.document.uri.fsPath, path.join(root,"shipping/listener.py"));
  assert.match(site.document.getText(site.selection), /order\.cancelled/);
  executable = path.join(root, "missing-cli", "contextvoyage");
  await within("handling a missing CLI", handlers["contextvoyage.reviewStaged"]());
  assert.equal(output,"");
  assert.match(messages.pop(),/CLI missing/);
  console.log("ContextVoyage host verified", vscode.version, pick.label, "scope, unsaved, staged multi-root, exact subscriber and missing CLI");
};
