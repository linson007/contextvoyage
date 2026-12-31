/* Deterministic checks for provider changes, large inventories and live worker updates. */
const assert = require("node:assert/strict");
const path = require("node:path");

module.exports = async function checkDirectory(browser) {
  const page=await browser.newPage({viewport:{width:320,height:800}});
  page.setDefaultTimeout(4500);
  try {
    await page.clock.install();
    await page.addStyleTag({path:path.join(__dirname,"../contextvoyage/web.css")});
    await page.addScriptTag({path:path.join(__dirname,"../contextvoyage/web.organization.js")});
    await page.evaluate(async()=>{
      const repositories=Array.from({length:28},(_,i)=>({
        name:"shop"+i,revision:"abc",registered:true,primary:"sales",contributors:[],paths:{},managed:true,
        status:"indexed",operate:i!==2,analysis:{status:"ok",files:1},
        job:{attempts:1,phase:i===0?"queued":i===1?"running":"indexed"}
      }));
      const data={settings:{name:"Lab"},admin:true,providers:["east","west"],version:1,
        teams:[{id:"sales",name:"Sales",owners:[],members:[]}],repositories,
        counts:{teams:1,registered:28,indexed:28,unassigned:0,missing:0,stale:0,failed:0,active:2,unregistered:0,degraded:0,unknown:0}};
      window.writes=[];
      window.reads=0;
      const request=async(method,params)=>{
        if (method==="discover") return {items:[{name:"cart",project:params.provider+"/cart",provider:params.provider}]};
        if (method==="directory") {
          window.reads++;
          if (window.offline) throw Error("Temporary disconnect");
          return {...data,repositories:window.shrink ? repositories.slice(0,4) : repositories};
        }
        window.writes.push({method,params});
        return {changed:params.names || ["cart"],version:++data.version};
      };
      await DirectoryUI.mount(document.body.appendChild(document.createElement("main")),{request,tab:"repositories"});
    });
    const click=selector=>page.locator(selector).first().click();
    const submit=task=>click(`[data-task=${task}] [type=submit]`);
    const tabs=page.locator(".dir-tabs");
    await tabs.locator('[data-value=teams]').press("Enter");
    assert.equal(await page.evaluate(()=>document.activeElement.dataset.value),"teams");
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(()=>document.activeElement.dataset.value),"repositories");
    await page.keyboard.press("Enter");
    await submit("discover");
    await page.check('[name=picked]');
    await page.selectOption('[data-task=discover] [name=provider]',"west");
    assert.equal(await page.locator("[data-task=import]").count(),0,"Old provider choices must expire");
    await submit("discover");
    await page.locator(".dir-import").getByText(/west\/cart/).waitFor();
    await page.check('[name=picked]');
    await submit("import");
    assert.deepEqual(await page.evaluate(()=>window.writes[0].params.repositories),
      [{name:"cart",project:"west/cart",provider:"west",primary:null}]);
    await click("[data-do=tab][data-value=jobs]");
    assert.equal(await page.locator(".dir-repo").count(),25);
    const reads=await page.evaluate(()=>window.reads);
    const query=page.locator("[data-task=filter] [name=query]");
    await query.fill("shop");
    await query.blur();
    await page.clock.fastForward(3300);
    assert.equal(await page.evaluate(()=>window.reads),reads);
    assert.equal(await query.inputValue(),"shop");
    await submit("filter");
    assert.equal(await page.innerText("[data-do=queue-all]"),"Queue matching (25)");
    page.once("dialog",d=>d.accept());
    await click("[data-do=queue-all]");
    assert.deepEqual(await page.evaluate(()=>window.writes[1].params.names),Array.from({length:25},(_,i)=>"shop"+(i+3)));
    await click("[data-do=list-page]");
    assert.equal(await page.locator(".dir-repo").count(),3);
    await page.evaluate(()=>window.shrink=true);
    await page.clock.fastForward(3300);
    await page.locator(".dir-repo").nth(3).waitFor();
    assert.equal(await page.locator(".dir-pager").count(),0);
    // Polling may fail mid-job. Keep the last list, identify stale results and
    // recover on a subsequent read without sending a second queue request.
    await page.evaluate(()=>window.offline=true);
    await page.clock.fastForward(3300);
    await page.locator(".dir-error").getByText(/Temporary disconnect/).waitFor();
    assert.equal(await page.locator(".dir-repo").count(),4);
    await page.evaluate(()=>{window.offline=false; window.shrink=false;});
    await page.clock.fastForward(12000);
    assert.equal(await page.locator(".dir-repo").count(),25);
    assert.equal(await page.innerText(".dir-error"),"");
    assert.equal(await page.evaluate(()=>window.writes.length),2);
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1));
    console.log("Directory provider and job list checks passed");
  } finally {
    await page.close();
  }
};
