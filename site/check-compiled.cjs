/* Exercise compiler-backed citations on a real published replica when language extras are available. */
const assert = require("node:assert/strict");
const {execFileSync,spawn} = require("node:child_process");
const {once} = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {chooseConnection} = require("./check-connections.cjs");
const root = path.dirname(__dirname);
const python = process.env.PYTHON || "python3";

async function checkCompiled(browser) {
  function run(...args) {
    return execFileSync(python,args,{cwd:root,encoding:"utf8"});
  }
  const available = run("-c",`
import importlib.util as u
from tests.support import INSTALLED
print(int(bool(INSTALLED and u.find_spec('tree_sitter_java') and u.find_spec('yaml'))))
`).trim();
  if (available!=="1") {
    console.log("Skipping compiled dashboard fixture. Install the language extra and TypeScript helper.");
    return;
  }
  const home=fs.mkdtempSync(path.join(os.tmpdir(),"contextvoyage-api-"));
  const source=path.join(home,"shop");
  const index=path.join(home,"analysis.sqlite");
  const replica=path.join(home,"api.sqlite");
  let proc, exit, page;
  try {
    run("-c",`
import sys
from pathlib import Path
from tests.test_contracts import SPEC
from tests.test_hub import commit
root = Path(sys.argv[1])
for repo in ("web","server"):
    (root/repo).mkdir(parents=True)
(root/"server/openapi.yml").write_text(SPEC)
(root/"server/Handler.java").write_text("""
class Handler implements InventoryApi {
  @Override public Item getItem() { return null; }
}
""")
(root/"web/items.ts").write_text("""
class Inventory {
  base = 'https://warehouse.example/api/items/';
  read(id: number) { return this.http.get(this.base + id); }
  change(id: number) { return this.http.put(this.base + id); }
}
""")
for repo in ("web","server"):
    commit(root/repo,1700000000)
`,source);
    const cmd=["-m","contextvoyage","--db",index];
    assert.deepEqual(JSON.parse(run(...cmd,"index",source,"--git","--typescript","--code")).errors,[]);
    const api=JSON.parse(run(...cmd,"dependency_map","--kind","api","--focus","web"));
    assert.equal(api.total,1);
    assert.equal(JSON.parse(run(...cmd,"impact_summary","--path","server/openapi.yml")).groups[0].root,"web/");
    run("-m","contextvoyage.publish_index","--strict","--output",replica,index);
    proc=spawn(python,["-m","contextvoyage","web","--home",path.join(home,"local"),"--graph",replica,
      "--no-browser","--port","0"],{cwd:root,stdio:["ignore","pipe","inherit"]});
    exit=once(proc,"exit");
    const [output]=await Promise.race([once(proc.stdout,"data"),exit.then(()=>{throw Error("Dashboard closed");})]);
    const issues=[];
    page=await browser.newPage({viewport:{width:1350,height:880}});
    page.on("pageerror",e=>issues.push(e.message));
    page.setDefaultTimeout(7000);
    await page.goto(output.toString().split("\n")[1]);
    await page.locator("nav [data-page=connections]").click();
    const first=page.locator("#connection-filter [name=first]");
    if ((await first.inputValue())!=="service:web/") await chooseConnection(page,"first","service:web/");
    const pair=page.locator('[data-peer="service:server/"]');
    await pair.locator("summary").focus();
    await page.keyboard.press("Enter");
    await pair.getByText("OpenAPI specification",{exact:true}).waitFor();
    await pair.getByText("Inferred handler",{exact:true}).waitFor();
    assert.match(await pair.innerText(),/Compiler-resolved.*Declared.*Inferred/);
    assert.doesNotMatch(await pair.innerText(),/\bPUT\b/);
    for (const width of [1350,320]) {
      await page.setViewportSize({width,height:880});
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
      for (const [p,line] of [["web/items.ts",/this.http.get/],["server/openapi.yml",/operationId: getItem/],
          ["server/Handler.java",/Override public Item getItem/]]) {
        await pair.locator(`[data-file="${p}"]`).click();
        await page.locator(".file-review mark").getByText(line).waitFor();
        await page.keyboard.press("Escape");
      }
    }
    assert.deepEqual(issues,[]);
    console.log("Compiled GET and all three replica citations passed in Chrome");
  } finally {
    if (page) await page.close();
    if (proc) {proc.kill(); await exit;}
    fs.rmSync(home,{recursive:true,force:true});
  }
}

module.exports=checkCompiled;
if (require.main===module) {
  (async()=>{
    const browser=await require("playwright-core").chromium.launch({channel:"chrome",headless:true});
    try {await checkCompiled(browser);} finally {await browser.close();}
  })().catch(error=>{console.error(error);process.exitCode=1;});
}
