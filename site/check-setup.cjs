/* Private browser onboarding against disposable Commerce checkouts. */
const {spawn,execFileSync} = require("node:child_process");
const {once} = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const assert = require("node:assert/strict");

async function check(browser) {
  const root=path.dirname(__dirname), python=process.env.PYTHON || "python3";
  const lab=fs.mkdtempSync(path.join(os.tmpdir(),"contextvoyage-init-"));
  const work=path.join(lab,"shop"), home=path.join(lab,"private");
  const state=path.join(home,"organization.sqlite");
  const inventory=()=>JSON.parse(execFileSync(python,["-m","contextvoyage","org","--state",state,"show"],{cwd:root}));
  const session=async (task,{reopen=false}={})=>{
    const args=reopen ? ["web","--no-browser","--port","0"] : ["init","--web",work];
    const proc=spawn(python,["-m","contextvoyage",...args,"--home",home],{cwd:root,stdio:["ignore","pipe","inherit"]});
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
      if (!reopen) await page.locator("[data-deployment=teams]").waitFor();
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
    fs.writeFileSync(path.join(work,"shipping","requirements.txt"),"commerce-sdk==2\n");
    await session(async page=>{
      assert(!fs.existsSync(home));
      // The private server uses random locations. Only display synthetic paths in documentation.
      if (process.env.SETUP_PREVIEW || process.env.SETUP_SHOTS) {
        await page.locator(".setup-detail > code").evaluateAll(([root,state])=>{
          root.textContent="~/shop";
          state.textContent="~/.contextvoyage/dashboard/organization.sqlite";
        });
      }
      if (process.env.SETUP_PREVIEW) await page.screenshot({path:process.env.SETUP_PREVIEW});
      // Exercise the copy action without writing to the operator's clipboard.
      await page.evaluate(()=>Object.defineProperty(navigator,"clipboard",{
        value:{writeText:async text=>{window.copiedCommand=text;}}
      }));
      for (const width of [1280,390,320]) {
        await page.setViewportSize({width,height:860});
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
        assert.equal(await page.inputValue("#enterprise-location"),"native");
        for (const mode of ["compose","helm"]) {
          await page.selectOption("#enterprise-location",mode);
          assert(!await page.locator("[data-deployment=enterprise]").isVisible());
          assert(!await page.locator("#local-worker").isVisible());
          await page.click("#server-command");
          await page.getByRole("button",{name:"Copied",exact:true}).waitFor();
          assert.equal(await page.evaluate(()=>window.copiedCommand),
            "contextvoyage init --enterprise --deployment "+mode);
          assert.match(await page.innerText("#server-location"),mode==="compose" ? /PostgreSQL/ : /Helm/);
          assert.match(await page.locator("#server-location a").getAttribute("href"),/deployments\.html#/);
          assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
          assert(!fs.existsSync(home));
        }
        await page.selectOption("#enterprise-location","native");
        assert(await page.locator("[data-deployment=enterprise]").isVisible());
        assert(!await page.locator("#server-command").isVisible());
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
      await page.fill('#add [name="team_name"]',"Commerce developers");
      page.once("dialog",d=>d.accept());
      await page.click("#add button");
      await page.waitForSelector("[data-refresh]:enabled");
      const sections = await page.locator("#sections option").evaluateAll(items=>items.map(item=>[item.value,item.textContent]));
      for (const [id,title] of sections) {
        await page.selectOption("#sections",id);
        await page.locator("#view").getByRole("heading",{name:title,level:1,exact:true}).waitFor();
        if (id==="directory" || id==="map") await page.locator(".dir-body > *").first().waitFor();
        assert.equal(await page.locator('.dashboard-team option:checked').innerText(),"Commerce developers");
        assert(await page.getByLabel("Team",{exact:true}).isDisabled());
        assert.equal(await page.innerText("#error"),"",title);
        assert.deepEqual((await page.locator(".dir-error").allTextContents()).filter(Boolean),[],title);
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1),title);
        if (id==="packages") await page.locator('[data-package="pypi:commerce-sdk"]').waitFor();
      }
      assert(!fs.existsSync(state));
      assert(fs.existsSync(path.join(home,"repos.json")));
    });
    // Cross the dashboard's detailed summary threshold using committed local files.
    const orders=path.join(work,"orders");
    const modules=path.join(orders,"modules");
    fs.mkdirSync(modules);
    for (let i=0;i<5000;i++) fs.writeFileSync(path.join(modules,`module_${i}.py`),`VALUE = ${i}\n`);
    fs.writeFileSync(path.join(modules,"broken.py"),"def broken(:\n");
    fs.writeFileSync(path.join(orders,"requirements.txt"),"commerce-sdk==1\n");
    const git=["-C",orders,"-c","user.name=Commerce","-c","user.email=demo@example.org","-c","commit.gpgsign=false"];
    execFileSync("git",[...git,"add","modules","requirements.txt"]);
    execFileSync("git",[...git,"commit","-qm","Expand synthetic index"]);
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
      await page.locator(".dir-repo").filter({hasText:"indexed"}).waitFor({timeout:30000});
      assert.equal(inventory().repositories[0].primary,"orders");
      assert.equal(await page.inputValue("#project"),"shared");
      assert.equal(await page.locator("#project option:checked").innerText(),"Commerce");
      for (const width of [1280,390]) {
        await page.setViewportSize({width,height:860});
        if (width===1280) await page.click('nav [data-page="repos"]');
        else await page.selectOption("#sections","repos");
        await page.getByRole("heading",{name:"Current workspace",exact:true}).waitFor();
        const current=page.locator(".current-workspace");
        await current.getByText("Commerce",{exact:true}).waitFor();
        await current.getByText("orders",{exact:true}).waitFor();
        await current.getByText("indexed",{exact:true}).waitFor();
        assert.equal(await current.locator("[data-delete-workspace], [data-edit-repos]").count(),0);
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
        if (process.env.SETUP_SHOTS) {
          await current.screenshot({path:path.join(os.tmpdir(),`dv-enterprise-workspace-${width}.png`)});
        }
        await current.getByRole("button",{name:"Manage repositories",exact:true}).click();
        await page.getByRole("heading",{name:"Repository inventory",exact:true}).waitFor();
      }
      await page.setViewportSize({width:1280,height:860});
      await page.click('nav [data-page="health"]');
      const queue=page.getByRole("heading",{name:"Review queue",exact:true});
      await queue.or(page.locator("#error").filter({hasText:/\S/})).waitFor();
      assert.equal(await page.innerText("#error"),"");
      const codeTotal=page.locator(".tile").filter({hasText:"Code incl. tests"}).locator("strong");
      const codeCount=Number(await codeTotal.innerText());
      assert(codeCount>5000);
      await page.locator("#view summary").filter({hasText:/^By service/}).click();
      await page.locator('[data-area="orders"]').getByText(`${codeCount} code · 0 unowned · 1 tests · 1 errors`,{exact:true}).waitFor();
      await page.selectOption('#filter [name="status"]',"errors");
      await page.locator("#filter").getByRole("button",{name:"Filter",exact:true}).click();
      await page.getByText("Showing 1–1 of 1",{exact:true}).waitFor();
      await page.locator('[data-file="orders/modules/broken.py"]').waitFor();
      assert.equal(Number(await codeTotal.innerText()),codeCount);
      await page.setViewportSize({width:390,height:860});
      for (const [section,title] of [["debt","Technical debt"],["changes","Git activity"]]) {
        await page.click(`[data-section="${section}"][aria-pressed="false"]`);
        await page.getByRole("heading",{name:title,exact:true}).waitFor();
        assert.equal(Number(await codeTotal.innerText()),codeCount);
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
      }
      const sections = await page.locator("#sections option").evaluateAll(items=>items.map(item=>[item.value,item.textContent]));
      for (const [id,title] of sections) {
        await page.selectOption("#sections",id);
        const view = page.locator("#view");
        await view.getByRole("heading",{name:title,level:1,exact:true}).waitFor();
        if (id==="directory" || id==="map") await view.locator(".dir-body > *").first().waitFor();
        assert.equal(await page.innerText("#error"),"",title);
        assert.deepEqual((await view.locator(".dir-error").allTextContents()).filter(Boolean),[],title);
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1),title);
        if (id==="symbols") {
          await view.getByText(/no published declarations/).waitFor();
          assert.equal(await view.getByRole("button",{name:/Browse indexed files/}).getAttribute("data-page"),"files");
        }
        if (id==="compare") await view.getByText(/Branch comparison reads a Git checkout in a local workspace/).waitFor();
      }
      await page.setViewportSize({width:1280,height:860});
      await page.click('nav [data-page="search"]');
      const enableSearch=page.getByRole("button",{name:"Enable private code search",exact:true});
      page.once("dialog",d=>d.dismiss());
      await enableSearch.click();
      await enableSearch.waitFor();
      page.once("dialog",d=>d.accept());
      await enableSearch.click();
      await enableSearch.waitFor({state:"detached"});
      await page.click('nav [data-page="directory"]');
      await action("tab","jobs");
      // Enabling search rebuilds 5,000 committed files. Keep the ordinary
      // interaction timeout separate from the worker's completion window.
      await page.getByRole("button",{name:"Index now",exact:true}).waitFor({timeout:90000});
      await page.click('nav [data-page="search"]');
      await page.locator('#search [name="query"]').fill("cancel_order");
      await page.locator("#search button.primary").click();
      await page.locator("#results").getByText("orders/api.py",{exact:true}).waitFor();
      await page.click('nav [data-page="directory"]');
      await action("tab","teams");
      await page.setViewportSize({width:390,height:840});
      await action("remove-team","orders");
      await page.locator(".dir-error").getByText(/Before deleting orders/).waitFor();
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
      await action("team-filter","orders");
      page.once("dialog",d=>d.accept());
      await action("detach","orders");
      await page.locator(".dir-repo").getByText(/Unassigned/).waitFor();
      await action("repo","orders");
      await page.selectOption("[data-task=repositories] [name=primary]","orders");
      await submit("repositories");
      await page.locator(".dir-repo").getByText(/orders · Managed/).waitFor();
      await page.locator(".dir-repo [data-do=remove-repository]").waitFor();
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
      page.once("dialog",d=>d.accept("wrong"));
      await action("remove-repository","orders");
      await page.locator(".dir-error").getByText(/exact repository name/).waitFor();
      assert.equal(inventory().counts.registered,1);
      page.once("dialog",d=>d.accept("orders"));
      await action("remove-repository","orders");
      await page.locator(".dir-repo").getByText(/Unregistered/).waitFor();
      assert.equal(inventory().counts.registered,0);
      assert(fs.existsSync(path.join(work,"orders","api.py")));
      assert.equal(await page.locator("[data-do=remove-repository]").count(),0);
      await action("tab","teams");
      page.once("dialog",d=>d.dismiss());
      await action("remove-team","orders");
      assert.equal(inventory().counts.teams,1);
      page.once("dialog",d=>d.accept());
      await action("remove-team","orders");
      await page.locator("[data-task=teams] [name=id]:not([readonly])").waitFor();
      assert.equal(inventory().counts.teams,0);
    });
    const org=["-m","contextvoyage","org","--state",state];
    execFileSync(python,[...org,"team","fulfillment","Fulfillment"],{cwd:root});
    execFileSync(python,[...org,"repo","shipping","--primary","fulfillment"],{cwd:root});
    execFileSync(python,[...org,"repo","warehouse","--provider","local","--primary","fulfillment"],{cwd:root});
    execFileSync(python,[...org,"cancel","--repo","warehouse"],{cwd:root});
    await session(async page=>{
      assert.equal(await page.isChecked("#local-worker"),false);
      await page.getByRole("button",{name:"Manage Enterprise"}).click();
      await page.locator(".dir-heading").getByText("Commerce").waitFor();
      if (process.env.DIRECTORY_PREVIEW) {
        const capture=async (action,file)=>{
          const row=page.locator(".list").filter({has:page.locator(action)});
          await row.screenshot({path:path.join(process.env.DIRECTORY_PREVIEW,file)});
        };
        await page.click('[data-do=tab][data-value=teams]');
        await capture('[data-do=remove-team][data-value=fulfillment]',"delete-team.png");
        await page.click('[data-do=team-filter][data-value=fulfillment]');
        await capture('[data-do=remove-repository][data-value=shipping]',"delete-registration.png");
        await page.click('[data-do=tab][data-value=overview]');
      }
      // Orders is published but no longer registered. The two registered
      // repositories have no applied revision, even though the graph has one.
      for (const [filter,count] of [["registered",2],["indexed",0],["unregistered",1],["missing",2]]) {
        const metric=page.locator(`[data-do=inventory][data-value="${filter}"]`);
        await metric.click();
        assert.equal(await page.inputValue("[data-task=filter] select"),filter);
        assert.equal(await page.locator(".dir-repo").count(),count);
        await page.click('[data-do=tab][data-value=overview]');
      }
      await page.click('nav [data-page="home"]');
      await page.click('[data-directory-filter="missing"]');
      assert.equal(await page.inputValue("[data-task=filter] select"),"missing");
      assert.equal(await page.locator(".dir-repo").count(),2);
      await page.click('[data-do=tab][data-value=jobs]');
      await page.getByText(/This dashboard has no Git worker/).waitFor();
      const warehouse = page.locator(".dir-repo").filter({hasText:"warehouse"});
      await warehouse.getByRole("button",{name:"Index now",exact:true}).click();
      await warehouse.getByText("queued",{exact:true}).waitFor();
      await page.click('nav [data-page="repos"]');
      const repositories=page.locator(".current-workspace .checkouts .row");
      await repositories.filter({hasText:"shipping"}).getByText("missing",{exact:true}).waitFor();
      await repositories.filter({hasText:"shipping"}).getByText("Fulfillment",{exact:true}).waitFor();
      await repositories.filter({hasText:"orders"}).getByText(/Unregistered/).waitFor();
      await page.locator(".current-workspace").getByText("3 repositories",{exact:true}).waitFor();
      await page.click('nav [data-page="packages"]');
      const team = page.getByLabel("Team",{exact:true});
      await page.locator('[data-package="pypi:commerce-sdk"]').waitFor();
      assert.equal(await team.inputValue(),"");
      await team.selectOption("team:fulfillment");
      await page.getByText(/No supported manifests indexed/).waitFor();
      await page.click('nav [data-page="files"]');
      await page.getByText(/No indexed files in this scope/).waitFor();
      assert.equal(await team.inputValue(),"team:fulfillment");
      await team.selectOption("");
      await page.locator('.file-row[data-file="orders/api.py"]').waitFor();
    });
    await session(async page=>{
      await page.locator("#project option:checked").filter({hasText:/^Commerce$/}).waitFor({state:"attached"});
      await page.click('nav [data-page="directory"]');
      await page.click('[data-do=tab][data-value=jobs]');
      const warehouse = page.locator(".dir-repo").filter({hasText:"warehouse"});
      const revision = execFileSync("git",["-C",path.join(work,"warehouse"),"rev-parse","--short=12","HEAD"],{encoding:"utf8"}).trim();
      await warehouse.getByText(revision,{exact:true}).waitFor({timeout:30000});
      await warehouse.getByText("indexed",{exact:true}).waitFor();
      assert.doesNotMatch(await page.locator(".dir-body").innerText(),/This dashboard has no Git worker/);
      for (const width of [1280,390]) {
        await page.setViewportSize({width,height:860});
        if (width===1280) await page.click('nav [data-page="repos"]');
        else await page.selectOption("#sections","repos");
        const current=page.locator(".current-workspace");
        await current.locator(".checkouts .row").filter({hasText:"shipping"})
          .getByText("Fulfillment",{exact:true}).waitFor();
        assert.equal(await page.inputValue("#project"),"shared");
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
      }
      await page.selectOption("#sections","directory");
      await page.click('[data-do=tab][data-value=jobs]');
      await warehouse.getByText("indexed",{exact:true}).waitFor();
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
    },{reopen:true});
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
