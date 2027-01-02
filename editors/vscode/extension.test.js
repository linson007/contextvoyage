"use strict";

const assert = require("node:assert/strict");
const path = require("node:path");
const test = require("node:test");
const {reviewArgs} = require("./extension");

test("active files are a single literal argument and cannot escape the workspace", () => {
  const root = path.resolve("store");
  const file = "-orders $state; example.py";
  assert.deepEqual(reviewArgs(root,path.join(root,file)), [
    "review", "--workspace", root, "--mode", "compare", "--explain", "--file=" + file
  ]);
  assert.throws(() => reviewArgs(root,path.resolve("store-other",file)));
});

test("staged command has no file override", () => {
  assert.deepEqual(reviewArgs("/shop",null), [
    "review", "--workspace", "/shop", "--mode", "compare", "--explain", "--staged"
  ]);
});

const {register, citations, openCitation} = require("./extension");
const fs = require("node:fs/promises");
const crypto = require("node:crypto");
const os = require("node:os");

test("only current, distinct external sites are selectable", () => {
  const site={path:"cart/main.py",line:2,digest:"1".repeat(64),relation:"consumes"};
  const impact={groups:[{evidence:[site,site,{...site,line:0},{...site,digest:null}]}]};
  const result=citations({impact,before:{groups:[{evidence:[{...site,path:"old.py"}]}]}});
  assert.deepEqual(result.map(p=>p.label),["cart/main.py:2"]);
});

test("empty results replace the previous review and a workspace change cancels navigation", async () => {
  const folder={uri:{scheme:"file",fsPath:"/shop"}};
  const doc={isDirty:false,uri:{scheme:"file",fsPath:"/shop/orders/api.py"}};
  const commands={}, messages=[];
  let output="Previous report", shown=false;
  const workspace={isTrusted:true,workspaceFolders:[folder],getConfiguration:()=>({get:()=>"/bin/ctxv"}),
    getWorkspaceFolder:()=>folder};
  const window={activeTextEditor:{document:doc},
    createOutputChannel:()=>({replace:s=>output=s,show:()=>shown=true,clear:()=>output=""}),
    showWarningMessage:m=>messages.push(m),
    showQuickPick:async items=>{ workspace.getWorkspaceFolder=()=>undefined; return items[0]; }};
  const report={summary:{state:"UNKNOWN"},impact:{groups:[]},gaps:["parse_errors"],
    snapshot_info:{coverage:{scope:"saved_selection",inventory:"unknown"},limitations:["visible_index_only"]}};
  register({subscriptions:[]},{workspace,window,commands:{registerCommand:(key,fn)=>commands[key]=fn}},
    async()=>({stdout:JSON.stringify(report)}));
  await commands["contextvoyage.openCitation"]();
  assert(shown);
  assert.doesNotMatch(output,/Previous report/);
  assert.match(output,/saved_selection · inventory unknown/);
  assert.match(output,/parse_errors, visible_index_only/);
  assert.match(output,/shown · 0/);
  assert.match(messages.pop(),/No current/);
  report.impact.groups=[{evidence:[{path:"shipping/a.py",line:2,digest:"1".repeat(64)}]}];
  await commands["contextvoyage.openCitation"]();
  assert.match(output,/shipping\/a.py:2/);
  assert.match(messages.pop(),/workspace changed/);
});

test("a citation must match disk, the editor and the selected folder", async t => {
  const folder=await fs.mkdtemp(path.join(os.tmpdir(),"editor-"));
  t.after(()=>fs.rm(folder,{recursive:true,force:true}));
  const root=path.join(folder,"my shop");
  await fs.mkdir(root);
  const file="price file.py", text="def cost():\n    return 1\n";
  await fs.writeFile(path.join(root,file),text);
  await fs.writeFile(path.join(folder,"outer.py"),text);
  await fs.symlink(path.join(folder,"outer.py"),path.join(root,"inner.py"));
  const pick={file,line:2,digest:crypto.createHash("sha256").update(text).digest("hex")};
  const document={lineCount:3,getText:()=>text,lineAt:n=>({range:n})};
  const vscode={workspace:{openTextDocument:async()=>document},Uri:{file:name=>name},
    window:{showTextDocument:(_,args)=>args.selection}};
  assert.equal(await openCitation(vscode,root,pick),1);
  for (const escape of ["../outer.py","inner.py",path.resolve(root,file)]) {
    await assert.rejects(openCitation(vscode,root,{...pick,file:escape}));
  }
  document.isDirty=true;
  await assert.rejects(openCitation(vscode,root,pick));
  document.isDirty=false;
  await fs.writeFile(path.join(root,file),text+"# changed");
  await assert.rejects(openCitation(vscode,root,pick));
});

test("staged multi-root selection, CLI errors and trust use the active host", async () => {
  const folder={uri:{scheme:"file",fsPath:"/workspace with spaces"}};
  const commands={}, messages=[], invocations=[];
  const workspace={isTrusted:true,workspaceFolders:[{},folder],getConfiguration:()=>({get:()=>"/missing/ctxv"})};
  const window={createOutputChannel:()=>({clear(){}}),showWorkspaceFolderPick:async()=>folder,
    showErrorMessage:m=>messages.push(m),showWarningMessage:m=>messages.push(m)};
  register({subscriptions:[]},{workspace,window,commands:{registerCommand:(key,fn)=>commands[key]=fn}},
    async (...args)=>{invocations.push(args);throw Object.assign(new Error(),{code:"ENOENT"});});
  await commands["contextvoyage.reviewStaged"]();
  assert.deepEqual(invocations[0][1],reviewArgs(folder.uri.fsPath));
  assert.equal(invocations[0][2].shell,false);
  assert.match(messages.pop(),/CLI missing/);
  workspace.isTrusted=false;
  await commands["contextvoyage.reviewStaged"]();
  assert.equal(invocations.length,1);
  assert.match(messages.pop(),/trusted/);
});
