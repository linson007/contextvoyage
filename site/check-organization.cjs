/* End-to-end onboarding against a fresh registry and disposable Commerce Git remotes. */
const {spawn,execFileSync} = require("node:child_process");
const {once} = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const {chooseConnection} = require("./check-connections.cjs");

async function check(browser) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),"contextvoyage-org-"));
  const root=path.dirname(__dirname);
  const python=process.env.PYTHON || "python3";
  const state=path.join(home,"commerce.sqlite");
  const config=path.join(home,"catalog.json");
  const work=path.join(home,"shop");
  execFileSync(python,["-m","scripts.organization_demo",home],{cwd:root});
  const proc=spawn(python,["-m","contextvoyage","web","--home",home,"--organization",state,"--integrations",config,
    "--worker-seconds","1","--allow-local","--port","0","--no-browser"],{cwd:root,stdio:["ignore","pipe","inherit"]});
  const exit=once(proc,"exit");
  const page=await browser.newPage({viewport:{width:1350,height:940}});
  const errors=[];
  page.on("pageerror",err=>errors.push(err.message));
  page.setDefaultTimeout(8000);
  try {
    const data=await Promise.race([once(proc.stdout,"data"),exit.then(()=>{throw Error("Dashboard closed");})]);
    await page.goto(data[0].toString().split("\n")[1]);
    const btn=async name=>page.getByRole("button",{name,exact:true}).first().click();
    const click=async selector=>page.locator(selector).first().click();
    const tab=async value=>click(`[data-do="tab"][data-value="${value}"]`);
    const submit=async task=>click(`[data-task="${task}"] [type=submit]`);
    const fits=async()=>assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
    const shot=async name=>{
      if (process.env.ORG_SHOTS) await page.screenshot({path:path.join(os.tmpdir(),"dv-org-"+name+".png"),fullPage:true});
    };
    await btn("Start setup");
    assert.equal(await page.innerText("header .primary"),"Manage teams");
    await page.fill('[data-task=configure] input[name=name]',"Commerce");
    await submit("configure");
    await page.fill('[data-task=teams] input[name=id]',"shop/orders");
    await page.fill('[data-task=teams] input[name=name]',"Orders");
    await submit("teams");
    await page.getByText("Orders",{exact:true}).waitFor();
    await submit("discover");
    await btn("Select all available");
    await submit("import");
    await page.getByText("3 teams",{exact:true}).waitFor();
    await tab("repositories");
    await submit("discover");
    await btn("Select all available");
    await submit("import");
    await page.waitForSelector('input[name=chosen]');
    assert.equal(await page.locator(".dir-repo").count(),3);
    for(const name of ["orders","shipping","warehouse"]) {
      await page.check(`input[name=chosen][value="${name}"]`);
      await page.selectOption('.dir-filters select[name=primary]',"shop/"+name);
      await btn("Assign selected");
      await page.locator(".dir-repo").filter({hasText:name}).getByText(new RegExp("shop/"+name+" · Managed")).waitFor();
    }
    await click('[data-do=repo][data-value=orders]');
    await page.fill("textarea[name=paths]","tests = shop/unknown");
    await btn("Save repository");
    await page.locator(".dir-error").getByText(/Create each referenced team first/).waitFor();
    assert(await page.locator('[data-do=tab][data-value=jobs]').isEnabled());
    assert(await page.locator("textarea[name=paths]").isEnabled());
    assert.equal(await page.inputValue("textarea[name=paths]"),"tests = shop/unknown");
    await page.fill("textarea[name=paths]","tests = shop/shipping");
    // Hold just this save until the pending UI has been inspected. The edit
    // button and the old status badges also exist before the write completes.
    let releaseSave;
    const pendingSave = new Promise(resolve=>{releaseSave=resolve;});
    const holdSave = async route=>{
      if (route.request().postDataJSON()?.args?.method==="repositories") await pendingSave;
      await route.continue();
    };
    await page.route("**/api",holdSave);
    try {
      await btn("Save repository");
      await page.getByRole("button",{name:"Saving…",exact:true}).waitFor();
      assert(await page.locator('[data-do=tab][data-value=jobs]').isDisabled());
      assert(await page.locator("textarea[name=paths]").isDisabled());
    } finally {
      releaseSave();
    }
    await page.getByText("tests → shop/shipping",{exact:true}).waitFor({state:"attached"});
    await page.unroute("**/api",holdSave);
    await tab("jobs");
    await page.getByRole("heading",{name:"Indexing jobs",exact:true}).waitFor();
    await page.locator(".dir-repo").filter({hasText:"indexed"}).nth(2).waitFor({timeout:15000});
    assert.equal(await page.locator(".dir-repo").filter({hasText:"indexed"}).count(),3);
    await shot("jobs");
    // An unapplied filter must never queue the previous result set.
    await page.fill('[data-task=filter] [name=query]',"shipping");
    await click('[data-do="queue-all"]');
    await page.locator(".dir-error").getByText(/Apply or clear/).waitFor();
    await submit("filter");
    const queued=page.waitForRequest(req=>req.url().endsWith("/api") && req.postDataJSON()?.args?.method==="queue");
    let confirmation;
    page.once("dialog",d=>{confirmation=d.message();return d.accept();});
    await btn("Queue matching (1)");
    assert.deepEqual((await queued).postDataJSON().args.params.names,["shipping"]);
    assert.match(confirmation,/shipping/);
    await page.locator(".dir-success").getByText(/1 updated .* shipping/).waitFor();
    assert.equal(await page.inputValue('[data-task=filter] [name=query]'),"shipping");
    await page.locator('[data-do=queue][data-value=shipping]').waitFor({timeout:15000});
    await tab("jobs");
    // H1. An indexed commit can still lose a link to a failed listener.
    const listener = path.join(work,"shipping","listener.py");
    const previous = fs.readFileSync(listener,"utf8");
    const publishShipping = async (body, label, target=listener)=>{
      fs.writeFileSync(target,body);
      execFileSync("git",["-C",path.dirname(listener),"-c","user.name=Commerce","-c","user.email=demo@example.org",
        "-c","commit.gpgsign=false","commit","-qam",label]);
      const id=execFileSync("git",["-C",path.dirname(listener),"rev-parse","HEAD"],{encoding:"utf8"}).trim().slice(0,12);
      await click('[data-do="queue"][data-value="shipping"]');
      await page.locator(".dir-repo code").getByText(id,{exact:true}).waitFor({timeout:15000});
    };
    await publishShipping("def broken(:\n","Break synthetic listener");
    await click(".analysis-issue summary");
    await page.locator(".analysis-issue").getByText(/shipping\/listener.py/).waitFor();
    await tab("overview");
    await page.locator(".analysis-health").getByText(/1 degraded/).click();
    assert.equal(await page.locator(".dir-repo").count(),1);
    assert.match(await page.innerText(".dir-repo"),/shipping/);
    await tab("overview");
    await btn("Team map");
    await page.locator(".analysis-coverage").getByText(/3 indexed .* 1 degraded/).waitFor();
    await click(".analysis-issue summary");
    await page.locator(".analysis-issue").getByText(/shipping\/listener.py/).waitFor();
    assert.equal(await page.locator(".dir-edge").count(),1);
    await page.setViewportSize({width:360,height:800});
    await fits();
    await page.selectOption("#sections","directory");
    await tab("repositories");
    await page.selectOption(".dir-filters [name=filter]","degraded");
    await submit("filter");
    await page.waitForFunction(()=>document.querySelectorAll(".dir-repo").length===1);
    await fits();
    await tab("jobs");
    const unsupported = path.join(work,"shipping","listener.swift");
    const rename = (from,to)=>execFileSync("git",["-C",path.dirname(listener),"mv",from,to]);
    rename(listener,unsupported);
    await publishShipping("func subscribe() {}\n","Keep only ownership metadata",unsupported);
    await page.locator(".dir-repo").getByText(/Analysis unknown .* Metadata only/).waitFor();
    await fits();
    rename(unsupported,listener);
    await publishShipping(previous,"Restore synthetic listener");
    assert.doesNotMatch(await page.innerText("body"), /Metadata only/);
    assert.equal(await page.locator(".analysis-issue").count(),0);
    await page.setViewportSize({width:1350,height:940});

    await tab("audit");
    await page.getByText("worker",{exact:false}).first().waitFor();
    await tab("settings");
    assert.equal(await page.inputValue('input[name=interval]'),"3600");
    await tab("overview");
    await shot("overview");
    await btn("Team map");
    await page.waitForSelector(".dir-network");
    assert.equal(await page.locator(".dir-edge").count(),2);
    await shot("map");
    if (process.env.DEPENDENCY_PREVIEW) {
      const height=await page.evaluate(()=>document.documentElement.scrollHeight);
      await page.setViewportSize({width:1350,height});
      await page.mouse.move(1340,10);
      await page.screenshot({path:process.env.DEPENDENCY_PREVIEW,animations:"disabled"});
    }
    await click('[data-do=focus][data-value="team:shop/orders"]');
    await page.getByRole("heading",{name:"Links for shop/orders"}).waitFor();
    await page.selectOption('select[name=direction]',"dependents");
    await page.selectOption('select[name=depth]',"2");
    await submit("map");
    await click('.dir-proof [data-file="orders/api.py"]');
    await page.locator("dialog h2").getByText("orders/api.py").waitFor();
    await click("#close");
    await page.setViewportSize({width:360,height:800});
    await fits();
    assert.equal(await page.inputValue("select[name=direction]"),"dependents");
    assert.equal(await page.inputValue("select[name=depth]"),"2");
    await shot("mobile");
    await page.selectOption("#sections","files");
    await page.locator("#files").waitFor();
    await page.goBack();
    await page.getByRole("heading",{name:"Links for shop/orders"}).waitFor();
    assert.equal(await page.inputValue("select[name=direction]"),"dependents");
    assert.equal(await page.inputValue("select[name=depth]"),"2");
    await page.selectOption("#sections","directory");
    await tab("teams");
    await click('[data-do=team-links][data-value="team:shop/orders"]');
    await page.waitForSelector('[data-peer="team:shop/shipping"]');
    assert.equal(await page.inputValue("#connection-filter [name=first]"),"team:shop/orders");
    assert.equal(await page.locator(".connection-pair").count(),2);
    await click('[data-peer="team:shop/shipping"] summary');
    await page.locator(".connection-pair[open] .pair-event code").getByText("order.cancelled",{exact:true}).waitFor();
    await fits();
    await page.selectOption("#sections","directory");
    await tab("teams");
    await btn("Edit team");
    await page.waitForSelector('input[name=id]');
    await fits();
    await tab("repositories");
    await fits();
    await tab("jobs");
    await fits();
    // M2. A contributor on both ends may depend on and be used by different teams.
    await tab("teams");
    await btn("Add team");
    await page.fill('[data-task=teams] input[name=id]',"common");
    await page.fill('[data-task=teams] input[name=name]',"Shared Platform and Reliability Engineering");
    await submit("teams");
    await page.getByText("4 teams",{exact:true}).waitFor();
    await tab("repositories");
    for (const name of ["orders","shipping"]) {
      await click(`[data-do=repo][data-value=${name}]`);
      await page.fill('textarea[name=contributors]',"common");
      await btn("Save repository");
      await page.locator("textarea[name=contributors]").waitFor({state:"detached"});
    }
    await tab("teams");
    await click('[data-do=team-map][data-value="team:common"]');
    await page.getByRole("heading",{name:"Links for common"}).waitFor();
    for (const [dir,labels] of [["dependencies",["common → shop/orders"]],
        ["dependents",["shop/shipping → common","shop/warehouse → common"]],
        ["both",["common → shop/orders","shop/shipping → common","shop/warehouse → common"]]]) {
      await page.selectOption('.dir-filters select[name=direction]',dir);
      await submit("map");
      await page.waitForFunction(n=>document.querySelectorAll(".dir-edge").length===n,labels.length);
      assert.deepEqual((await page.locator(".dir-edge .row b").allTextContents()).sort(),labels);
    }
    await page.selectOption("#sections","connections");
    await chooseConnection(page,"first","team:common");
    await page.locator(".pair-end strong").getByText(/Shared Platform/).first().waitFor();
    await fits();
    await page.selectOption("#sections","directory");
    await tab("repositories");
    for (const name of ["orders","shipping"]) {
      await click(`[data-do=repo][data-value=${name}]`);
      await page.selectOption('[data-task=repositories] [name=primary]',"common");
      await page.fill('textarea[name=contributors]',"");
      if (name==="orders") await page.fill('textarea[name=paths]',"");
      await btn("Save repository");
      await page.locator("textarea[name=contributors]").waitFor({state:"detached"});
    }
    await tab("teams");
    await click('[data-do=team-links][data-value="team:common"]');
    const orderPeer=page.locator('[data-peer="service:orders/"]');
    await orderPeer.locator(".pair-flow").getByText("Depends on").waitFor();
    await orderPeer.locator("summary").click();
    await orderPeer.getByText("File owners · shop/shipping",{exact:true}).first().waitFor();
    await fits();
    await chooseConnection(page,"first","team:shop/orders");
    await page.locator(".pair-empty").getByText(/Orders has no indexed files assigned/).waitFor();
    assert.equal(await page.locator(".connection-pair").count(),0);
    await page.selectOption("#sections","repos");
    // These changes stay in the operator's disposable local files, outside the published revisions.
    fs.writeFileSync(path.join(work,"contextvoyage.services.json"),JSON.stringify({services:[],defaults:{kafka_cluster:"commerce"}}));
    fs.appendFileSync(path.join(work,"orders","api.py"),'\ndef track(): return requests.get("http://shipping/status")\n');
    fs.appendFileSync(path.join(work,"shipping","listener.py"),'\n@app.get("/status")\ndef status(): pass\n');
    for (const name of ["orders","shipping","warehouse"]) {
      const docs=path.join(work,name,"docs");
      fs.mkdirSync(docs);
      fs.writeFileSync(path.join(docs,"example.py"),"def excluded(): pass\n");
    }
    execFileSync(python,["-m","contextvoyage","init",work,"--home",home,"--yes","--client","none","--exclude","docs"],{cwd:root});
    await page.fill("#add input",work);
    await page.selectOption("#add select","pick");
    await click("#add button");
    await page.check('#pick-checkouts input[value="orders"]');
    await page.check('#pick-checkouts input[value="shipping"]');
    await page.uncheck('#pick-checkouts input[value="warehouse"]');
    page.once("dialog",async d=>d.accept());
    await click("#add button");
    await page.waitForFunction(()=>document.querySelector("#project")?.selectedOptions[0]?.textContent==="shop");
    await page.selectOption("#sections","connections");
    await page.locator(".pair-flow").getByText("Both ways",{exact:true}).waitFor();
    await click(".connection-pair summary");
    await page.locator(".pair-kafka code").getByText("order.cancelled",{exact:true}).waitFor();
    await page.locator(".pair-kafka .badge").getByText("Cluster · commerce",{exact:true}).waitFor();
    await fits();
    await shot("kafka");
    await click('[data-link-kind="kafka"]');
    await page.waitForSelector('[data-link-kind=kafka][aria-pressed=true]');
    assert.equal(await page.locator(".pair-api").count(),0);
    await click(".connection-pair summary");
    await click('.pair-kafka [data-file="orders/api.py"]');
    await page.locator(".file-review mark").getByText(/broker.publish/).waitFor();
    await click("#close");
    await page.selectOption("#sections","directory");
    await page.getByText("My team",{exact:true}).waitFor();
    assert.equal(await page.innerText("header .primary"),"Manage workspaces");
    assert.equal(await page.locator('[data-do="repo-map"]').count(),2);
    assert.doesNotMatch(await page.innerText(".dir-body"),/warehouse/);
    await fits();
    const localId=await page.inputValue("#project");
    const index=path.join(home,localId+".sqlite");
    const orderSource=path.join(work,"orders","api.py");
    const original=fs.readFileSync(orderSource,"utf8");
    const excluded = path.join(work,"docs");
    fs.mkdirSync(excluded);
    execFileSync("git", ["-C",excluded,"init","-q"]);
    const editor=page.locator("#workspace-editor");
    const saved=()=>page.locator("#jobs .job").waitFor({state:"detached"});
    await btn("Add repositories");
    await editor.waitFor();
    assert.equal(await editor.locator("input:checked").count(),2);
    assert.match(await editor.innerText(),/Excluded directory names · docs/);
    assert.match(await editor.innerText(),/Git checkouts blocked by those exclusions · docs/);
    assert.equal(await editor.locator('input[value="docs"]').count(),0);
    assert.ok(await editor.locator("[type=submit]").isDisabled());
    await page.check('#workspace-editor input[value="warehouse"]');
    await page.uncheck('#workspace-editor input[value="shipping"]');
    await btn("Review changes");
    await editor.getByText(/Repositories after reindexing/).waitFor();
    assert.match(await editor.innerText(),/Added · warehouse/);
    assert.match(await editor.innerText(),/Removed from the index · shipping/);
    await fits();
    await shot("workspace");
    await btn("Save & reindex");
    await page.waitForSelector('[data-do=repo-map][data-value=warehouse]');
    await saved();
    assert.equal(await page.locator('[data-do=repo-map][data-value=shipping]').count(),0);

    // A newly cloned sibling must be discoverable without re-entering the parent path.
    const cloned=path.join(work,"payments");
    fs.mkdirSync(cloned);
    execFileSync("git",["-C",cloned,"init","-q"]);
    fs.writeFileSync(path.join(cloned,"billing.py"),"def charge(): pass\n");
    await btn("Add repositories");
    assert.equal(await page.isChecked('#workspace-editor input[value="payments"]'),false);
    await page.check('#workspace-editor input[value="payments"]');
    await btn("Review changes");
    await editor.getByText(/Repositories after reindexing/).waitFor();
    // A changed checkout list invalidates this pending preview. Keep the checked input.
    const changed=path.join(work,"extra");
    fs.mkdirSync(changed);
    execFileSync("git",["-C",changed,"init","-q"]);
    await btn("Save & reindex");
    await editor.locator('[role=alert]').getByText(/checkout list changed/).waitFor();
    assert.equal(await page.isChecked('#workspace-editor input[value="payments"]'),true);
    await btn("Cancel");
    await btn("Add repositories");
    assert.equal(await page.isChecked('#workspace-editor input[value="extra"]'),false);
    await page.check('#workspace-editor input[value="payments"]');
    await btn("Review changes");
    await btn("Save & reindex");
    await page.waitForSelector('[data-do=repo-map][data-value=payments]');
    await saved();
    await btn("Remove payments from workspace");
    await editor.getByText(/Repositories after reindexing/).waitFor();
    await btn("Cancel");
    await click("header .primary");
    await page.waitForSelector('[data-omit=payments]');
    assert.match(await page.innerText("#view"),/ContextVoyage v\d+\.\d+\.\d+/);
    assert.equal(await page.locator("#view [data-delete-workspace]").first().getAttribute("data-delete-workspace"),localId);
    assert.equal(await page.locator(".current-workspace [data-edit-repos]:not([data-omit])").count(),1);
    assert.equal(await page.locator(".current-workspace [data-omit=payments]").count(),1);
    await shot("workspaces-small");
    await fits();
    await btn("Remove payments from workspace");
    await btn("Remove & reindex");
    await page.waitForSelector('[data-omit=payments]',{state:"detached"});
    await page.waitForSelector('[data-omit=orders]');
    await saved();
    assert.ok(fs.existsSync(path.join(cloned,"billing.py")));
    await page.setViewportSize({width:1350,height:940});
    await shot("workspaces-list");
    if (process.env.WORKSPACE_PREVIEW) {
      // The fixture uses an OS-specific temporary directory. Show a portable sample path.
      const confirmed=await page.locator(".current-workspace").evaluate((card,root)=>{
        const walker=document.createTreeWalker(card,NodeFilter.SHOW_TEXT);
        const replacements=[root,root.replace(/^\/private\//,"/")];
        while(walker.nextNode()) {
          const node=walker.currentNode;
          for (const prefix of replacements) node.nodeValue=node.nodeValue.split(prefix).join("/tmp/commerce");
        }
        return card.innerText;
      },fs.realpathSync(home));
      assert.match(confirmed,/\/tmp\/commerce\/shop/);
      assert.doesNotMatch(await page.innerText("body"),/contextvoyage-org-|\/var\/folders|\/Users\//);
      await page.evaluate(()=>window.scrollTo(0,0));
      await page.screenshot({path:process.env.WORKSPACE_PREVIEW,animations:"disabled"});
    }
    await btn("Delete workspace");
    await editor.waitFor();
    assert.match(await editor.innerText(),/Git checkouts/);
    await btn("Cancel");
    assert.ok(fs.existsSync(index));
    await page.evaluate(id=>localStorage.setItem("searches:"+id,'["cart"]'),localId);
    await btn("Delete workspace");
    await editor.getByRole("button",{name:"Delete workspace",exact:true}).click();
    await page.waitForFunction(()=>document.querySelector("#project")?.value==="demo" && document.querySelector("#add"));
    assert.equal(await page.locator("[data-delete-workspace]").count(),0);
    assert.equal(await page.innerText("header .primary"),"＋ Add workspace");
    assert.equal(await page.evaluate(id=>localStorage.getItem("searches:"+id),localId),null);
    assert.ok(!fs.existsSync(index) && !fs.existsSync(path.join(home,localId+".job")));
    assert.equal(fs.readFileSync(orderSource,"utf8"),original);
    assert.ok(fs.existsSync(path.join(work,"orders",".git")));
    await fits();
    assert.deepEqual(errors,[]);
    console.log("Organization onboarding, indexing and team browser checks passed");
  } catch (err) {
    console.error(errors, await page.locator("#error, .dir-error").allTextContents(),
      (await page.locator("h1, #directory-panel h2").allTextContents()).slice(0,8));
    throw err;
  } finally {
    await page.close();
    proc.kill("SIGINT");
    await exit;
    fs.rmSync(home,{recursive:true,force:true});
  }
}
module.exports=check;
if(require.main===module) (async()=>{
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try {await check(browser);} finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
