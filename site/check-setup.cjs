/* Private browser onboarding against disposable Commerce checkouts. */
const {spawn,execFileSync} = require("node:child_process");
const {once} = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const assert = require("node:assert/strict");

async function check(browser) {
  const root=path.dirname(__dirname), python=process.env.PYTHON || "python3";
  const lab=fs.mkdtempSync(path.join(os.tmpdir(),"depvoyage-init-"));
  const work=path.join(lab,"shop"), home=path.join(lab,"private");
  const state=path.join(home,"organization.sqlite");
  const inventory=()=>JSON.parse(execFileSync(python,["-m","depvoyage","org","--state",state,"show"],{cwd:root}));
  const session=async task=>{
    const proc=spawn(python,["-m","depvoyage","init","--web","--home",home,work],
      {cwd:root,stdio:["ignore","pipe","inherit"]});
    const exit=once(proc,"exit");
    const page=await browser.newPage({viewport:{width:1280,height:860}});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.setDefaultTimeout(8000);
    try {
      const data=await Promise.race([once(proc.stdout,"data"),exit.then(()=>{throw Error("Setup exited early")})]);
      const url=data[0].toString().split("\n")[1];
      assert.equal((await fetch(new URL("/api",url),{method:"POST",body:"{}"})).status,403);
      await page.goto(url);
      await page.locator("[data-deployment=teams]").waitFor();
      assert.equal(new URL(page.url()).hash,"");
      await task(page);
      assert.deepEqual(errors,[]);
      assert.equal(await page.innerText("#error"),"");
    } finally {
      await page.close();
      proc.kill("SIGINT");
      await exit;
    }
  };
  try {
    execFileSync(python,["-m","scripts.organization_demo",lab],{cwd:root});
    await session(async page=>{
      assert(!fs.existsSync(home));
      // The private server uses random locations. Only display synthetic paths in documentation.
      if (process.env.SETUP_PREVIEW || process.env.SETUP_SHOTS) {
        await page.locator(".setup-detail > code").evaluateAll(([root,state])=>{
          root.textContent="~/shop";
          state.textContent="~/.depvoyage/dashboard/organization.sqlite";
        });
      }
      if (process.env.SETUP_PREVIEW) await page.screenshot({path:process.env.SETUP_PREVIEW});
      for (const width of [1280,390,320]) {
        await page.setViewportSize({width,height:860});
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
        if (process.env.SETUP_SHOTS) {
          await page.setViewportSize({width,height:1200});
          await page.locator("#content").screenshot({path:path.join(os.tmpdir(),"dv-setup-"+width+".png")});
        }
      }
      await page.reload();
      await page.click("[data-deployment=teams]");
      await page.waitForSelector("#pick-checkouts input");
      assert.equal(await page.inputValue("#add [name=path]"),fs.realpathSync(work));
      assert.equal(await page.locator("#pick-checkouts input:checked").count(),0);
      await page.check('#pick-checkouts [value="shipping"]');
      page.once("dialog",d=>d.accept());
      await page.click("#add button");
      await page.waitForSelector("[data-refresh]:enabled");
      assert(!fs.existsSync(state));
      assert(fs.existsSync(path.join(home,"repos.json")));
    });
    await session(async page=>{
      const submit=task=>page.click('[data-task="'+task+'"] [type=submit]');
      const name=task=>'[data-task="'+task+'"] [name=name]';
      const action=(id,value)=>page.click('[data-do="'+id+'"][data-value="'+value+'"]');
      await page.check("#local-worker");
      await page.click("[data-deployment=enterprise]");
      await page.fill(name("configure"),"Commerce");
      await submit("configure");
      await page.fill("[data-task=teams] [name=id]","orders");
      await page.fill(name("teams"),"Orders");
      await submit("teams");
      await action("team","orders");
      await page.fill(name("teams"),"Order desk");
      await submit("teams");
      await page.getByText("Order desk",{exact:true}).waitFor();
      await action("team-filter","orders");
      assert.equal(await page.inputValue("[data-task=repositories] [name=primary]"),"orders");
      await page.selectOption("[data-task=discover] [name=provider]","local");
      await submit("discover");
      const choices=page.locator(".dir-import input[name=picked]");
      await choices.first().waitFor();
      assert.equal(await choices.count(),3);
      for (const width of [1280,390,320]) {
        await page.setViewportSize({width,height:860});
        const boxes=await choices.evaluateAll(inputs=>inputs.map(input=>{
          const box=input.getBoundingClientRect();
          return {offset:box.left-input.parentElement.getBoundingClientRect().left,width:box.width};
        }));
        for (const box of boxes) {
          assert.deepEqual(box,{offset:0,width:16},`Repository checkbox at ${width}px`);
        }
        assert(await page.locator(".dir-import").evaluate(list=>list.scrollWidth<=list.clientWidth));
        if (process.env.SETUP_SHOTS) {
          await page.locator(".dir-import").screenshot({path:path.join(os.tmpdir(),"dv-local-git-"+width+".png")});
        }
      }
      await page.setViewportSize({width:1280,height:860});
      await page.check('[name=picked][value="0"]');
      assert.equal(await page.inputValue("[data-task=import] [name=primary]"),"orders");
      await submit("import");
      await action("tab","jobs");
      await page.locator(".dir-repo").filter({hasText:"indexed"}).waitFor({timeout:18000});
      assert.equal(inventory().repositories[0].primary,"orders");
      await action("tab","teams");
      await action("team-filter","orders");
      page.once("dialog",d=>d.accept());
      await action("detach","orders");
      await page.locator(".dir-repo").getByText(/Unassigned/).waitFor();
      await action("repo","orders");
      await page.selectOption("[data-task=repositories] [name=primary]","orders");
      await submit("repositories");
      await page.locator(".dir-repo").getByText(/orders · Managed/).waitFor();
      await action("repo","orders");
      page.once("dialog",d=>d.accept("wrong"));
      await action("remove-repository","orders");
      await page.locator(".dir-error").getByText(/exact repository name/).waitFor();
      assert.equal(inventory().counts.registered,1);
      page.once("dialog",d=>d.accept("orders"));
      await action("remove-repository","orders");
      await page.locator(".dir-repo").getByText(/Unregistered/).waitFor();
      assert.equal(inventory().counts.registered,0);
      assert(fs.existsSync(path.join(work,"orders","api.py")));
      await action("tab","teams");
      await action("team","orders");
      page.once("dialog",d=>d.accept());
      await action("remove-team","orders");
      await page.locator("[data-task=teams] [name=id]:not([readonly])").waitFor();
      assert.equal(inventory().counts.teams,0);
    });
    await session(async page=>{
      assert.equal(await page.isChecked("#local-worker"),false);
      await page.getByRole("button",{name:"Manage Enterprise"}).click();
      await page.locator(".dir-heading").getByText("Commerce").waitFor();
    });
    console.log("Teams and Enterprise browser setup passed");
  } finally {
    fs.rmSync(lab,{recursive:true,force:true});
  }
}

module.exports=check;
if (require.main===module) (async()=>{
  const browser=await require("playwright-core").chromium.launch({channel:"chrome",headless:true});
  try { await check(browser); } finally { await browser.close(); }
})().catch(e=>{ console.error(e); process.exitCode=1; });
