/* Run with the identity extra. All requests stay inside the synthetic ASGI fixture. */
const {chromium} = require("playwright-core");
const {spawn} = require("node:child_process");
const {createInterface} = require("node:readline");
const {once} = require("node:events");
const assert = require("node:assert/strict");
const fs = require("node:fs");
async function check() {
  const proc = spawn(process.env.PYTHON || "python3", ["-m", "scripts.portal_demo"], {
    cwd:require("node:path").dirname(__dirname),stdio:["pipe","pipe","inherit"]
  });
  const exit = once(proc,"exit");
  const lines = createInterface({input:proc.stdout})[Symbol.asyncIterator]();
  const read = async () => JSON.parse((await lines.next()).value);
  let browser;
  try {
    const tokens = await read();
    browser = await chromium.launch({channel:"chrome",headless:true});
    const page = await browser.newPage({viewport:{width:1250,height:850}});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.setDefaultTimeout(6000);
    await page.route("**/*",async route => {
      const r = route.request(), url = new URL(r.url());
      if (url.origin !== "https://graph.example") return route.abort();
      proc.stdin.write(JSON.stringify({headers:{...r.headers(),host:url.host},path:url.pathname,
        method:r.method(),body:r.postData() || ""})+"\n");
      const response=await read();
      await route.fulfill({...response,body:Buffer.from(response.body,"base64")});
    });
    await page.goto("https://graph.example/review");
    const login = async name => {
      await page.fill("#token",tokens[name]);
      await page.click("#login button");
      await page.waitForSelector("#screen h2");
      assert.equal(await page.inputValue("#token"),"");
    };
    await login("shipping");
    await page.locator(".analysis-health").getByText(/1 indexed .* 0 degraded/).waitFor();
    assert(!((await page.innerText("#screen")).includes("partners/invalid.py")));
    assert.equal(await page.locator("#screen h2").count(),1);
    await page.selectOption("#screen select","verified");
    await page.fill("#screen form input","Validated in build 7");
    await page.click("#screen form button");
    await page.getByText(/Migration history · verified/).waitFor();
    await page.click("#timeline");
    await page.getByText(/dispatch-v2/).waitFor();
    await page.fill("input[type=datetime-local]","2026-01-01T02:00");
    await page.getByText("No visible matches.").waitFor();
    await page.fill("input[type=datetime-local]","2026-01-01T01:30");
    await page.getByText(/dispatch-v2/).waitFor();
    await page.click("#logout");
    await login("lead");
    await page.locator(".analysis-health").getByText(/4 indexed .* 1 degraded/).waitFor();
    await page.locator(".analysis-issue summary").click();
    await page.locator(".analysis-issue").getByText("partners/invalid.py:1").waitFor();
    assert.equal(await page.locator("#screen h2").count(),4);
    assert.equal(await page.locator("#screen select").count(),0);
    await page.getByText(/Migration history · verified/).click();
    await page.getByText("Validated in build 7").waitFor();
    if (process.env.REVIEW_SHOTS) await page.screenshot({path:"/tmp/contextvoyage-portal.png"});
    await page.click("#impact");
    await page.click("#screen form button");
    await page.locator("button").filter({hasText:"warehouse/release.py"}).first().click();
    await page.locator("dialog pre").getByText(/release/).waitFor();
    await page.click("#close");
    const download = async text => {
      const [d] = await Promise.all([page.waitForEvent("download"),page.getByText(text).click()]);
      return fs.readFileSync(await d.path(),"utf8");
    };
    assert.match(await download("Export scoped draft"),/warehouse\/release.py/);
    await page.click("#logout");
    await page.setViewportSize({width:360,height:800});
    await login("orders");
    assert.doesNotMatch(await page.innerText("body"),/shipping|warehouse/);
    const baseline=JSON.parse(await download("Download scoped baseline"));
    assert.deepEqual(Object.keys(baseline.repositories),["orders"]);
    assert(await page.evaluate(()=>document.body.scrollWidth<=document.body.clientWidth+1));
    if (process.env.REVIEW_SHOTS) await page.screenshot({path:"/tmp/contextvoyage-portal-mobile.png"});
    await page.click("#search");
    await page.fill("#screen input","cancel");
    await page.click("#screen form button");
    await page.locator("#screen section button").first().click();
    await page.waitForSelector("dialog pre");
    await page.click("#close");
    await page.click("#logout");
    assert.equal(await page.locator("#screen *").count(),0);
    await page.goto("https://graph.example/organization");
    const enter = async name => {
      await page.fill("#token",tokens[name]);
      await page.click("#login button");
      await page.locator(".dir-stats").waitFor();
      assert.equal(await page.inputValue("#token"),"");
    };
    await enter("orders");
    await page.click('[data-do=tab][data-value=repositories]');
    await page.waitForSelector(".dir-repo");
    assert.equal(await page.locator(".dir-repo").count(),1);
    assert.doesNotMatch(await page.innerText("body"),/shipping|warehouse/);
    assert.equal(await page.locator('[data-do=repo],[data-value=settings],[data-value=audit]').count(),0);
    assert(await page.evaluate(()=>document.body.scrollWidth<=document.body.clientWidth+1));
    await page.click("#logout");
    await page.setViewportSize({width:1250,height:850});
    await enter("admin");
    await page.click('[data-do=tab][data-value=repositories]');
    await page.click('[data-do=repo][data-value=orders]');
    await page.locator('[data-task=repositories]').waitFor();
    assert.equal(await page.locator('[data-do=remove-repository],[data-do=detach]').count(),0);
    await page.click('[data-do=tab][data-value=teams]');
    await page.click('[data-do=team][data-value=orders]');
    await page.fill('[data-task=teams] input[name=name]',"Order management");
    await page.click('[data-task=teams] [type=submit]');
    await page.getByText("Order management",{exact:true}).waitFor();
    await page.click('[data-do=tab][data-value=audit]');
    await page.getByText(/Directory version 4/).first().waitFor();
    await page.click('[data-do=tab][data-value=map]');
    await page.waitForSelector(".dir-network");
    await page.getByText("Teams · shipping → orders",{exact:true}).waitFor();
    await page.getByText("File owners · shop/shipping → shop/orders",{exact:true}).waitFor();
    await page.click('[data-do=level][data-value=team]');
    await page.locator('.dir-network [data-value="team:orders"]').waitFor();
    await page.locator('[data-inspect=source][data-path="orders/api.py"]').first().click();
    await page.locator("#details pre").getByText(/publish/).waitFor();
    await page.click("#close");
    await page.locator('[data-inspect=impact][data-path="orders/api.py"]').first().click();
    await page.getByText(/2 other services/).waitFor();
    await page.click("#close");
    await page.click("#logout");
    assert.equal(await page.locator("#directory *").count(),0);
    assert.deepEqual(errors,[]);
    console.log("Shared portal browser checks passed");
  } finally {
    if (browser) await browser.close();
    proc.stdin.end();
    await exit;
  }
}
check().catch(e=>{console.error(e);process.exitCode=1;});
