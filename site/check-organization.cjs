/* End-to-end onboarding against a fresh registry and disposable Commerce Git remotes. */
const {spawn,execFileSync} = require("node:child_process");
const {once} = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");

async function check(browser) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),"depvoyage-org-"));
  const root=path.dirname(__dirname);
  const python=process.env.PYTHON || "python3";
  const state=path.join(home,"commerce.sqlite");
  const config=path.join(home,"catalog.json");
  const work=path.join(home,"shop");
  execFileSync(python,["-m","scripts.organization_demo",home],{cwd:root});
  const proc=spawn(python,["-m","depvoyage","web","--home",home,"--organization",state,"--integrations",config,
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
    await page.selectOption("#sections","directory");
    await tab("teams");
    await btn("Edit team");
    await page.waitForSelector('input[name=id]');
    await fits();
    await tab("repositories");
    await fits();
    await tab("jobs");
    await fits();
    await page.selectOption("#sections","repos");
    await page.fill("#add input",work);
    await page.selectOption("#add select","pick");
    await click("#add button");
    await page.check('#pick-checkouts input[value="orders"]');
    await page.check('#pick-checkouts input[value="shipping"]');
    page.once("dialog",async d=>d.accept());
    await click("#add button");
    await page.waitForFunction(()=>document.querySelector("#project")?.selectedOptions[0]?.textContent==="shop");
    await page.selectOption("#sections","directory");
    await page.getByText("My team",{exact:true}).waitFor();
    assert.equal(await page.innerText("header .primary"),"＋ Add workspace");
    assert.equal(await page.locator('[data-do="repo-map"]').count(),2);
    assert.doesNotMatch(await page.innerText(".dir-body"),/warehouse/);
    await fits();
    await btn("Edit repositories");
    await page.waitForSelector('#pick-checkouts input[value="warehouse"]');
    assert.equal(await page.locator("#pick-checkouts input:checked").count(),2);
    await page.check('#pick-checkouts input[value="warehouse"]');
    await page.uncheck('#pick-checkouts input[value="shipping"]');
    let scopeText;
    page.once("dialog",async d=>{scopeText=d.message(); await d.accept();});
    await click("#add button");
    await page.locator("#add").waitFor({state:"detached"});
    assert.match(scopeText,/Added · warehouse/);
    assert.match(scopeText,/Removed from the index · shipping/);
    await page.selectOption("#sections","directory");
    await page.waitForSelector('[data-do=repo-map][data-value=warehouse]');
    assert.equal(await page.locator('[data-do=repo-map][data-value=shipping]').count(),0);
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
