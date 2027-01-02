/* Run through python3 -m benchmarks.benchmark_published_review --browser.
 * stdout is the test bridge. Never log launch URLs, downloads or credentials. */
const {chromium} = require("playwright-core");
const {createInterface} = require("node:readline");
const {createHash} = require("node:crypto");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const input = createInterface({input:process.stdin});
const lines = input[Symbol.asyncIterator]();
const receive = async () => JSON.parse((await lines.next()).value);
const send = row => process.stdout.write(JSON.stringify(row)+"\n");
const portal = "https://graph.example";

async function run() {
  const {url,token} = await receive();
  const local = new URL(url).origin;
  assert.match(local,/^http:\/\/127\.0\.0\.1:\d+$/);
  const browser = await chromium.launch({channel:"chrome",headless:true});
  const completed = [];
  const errors = [];
  try {
    for (const scope of [3,2,1]) {
      send({scope});
      assert.equal((await receive()).scoped, scope);
      const context = await browser.newContext({viewport:{width:scope===2 ? 390 : 1350,height:900}});
      try {
        const page = await context.newPage();
        page.setDefaultTimeout(10000);
        page.on("pageerror", ()=>errors.push("page"));
        let privateMode = false;
        await context.route("**/*",async route => {
          const req = route.request(), address = new URL(req.url());
          if (privateMode && address.origin===local) return route.continue();
          if (privateMode || address.origin!==portal) {
            errors.push("unexpected request");
            return route.abort();
          }
          send({path:address.pathname,method:req.method(),headers:{...req.headers(),host:address.host},body:req.postData()||""});
          const reply = await receive();
          await route.fulfill({...reply,body:Buffer.from(reply.body,"base64")});
        });
        await page.goto(portal+"/review");
        await page.fill("#token",token);
        await page.click("#login button");
        const transfer = page.waitForEvent("download");
        await page.getByRole("button",{name:"Download published evidence"}).click();
        const file = await transfer;
        const buffer = await fs.readFile(await file.path());
        const evidence = JSON.parse(buffer.toString());
        const hash = await page.getByText(/^[0-9a-f]{64}$/).innerText();
        assert.equal(hash, createHash("sha256").update(buffer).digest("hex"));
        assert.equal(evidence.groups.length,scope-1);
        assert.deepEqual(Object.keys(evidence.repositories).sort(),["orders","shipping","warehouse"].slice(0,scope));
        assert(!buffer.includes("checkout.unpublished"));
        await page.click("#logout");
        privateMode = true;
        await page.goto(url);
        await page.waitForSelector(".canvas");
        if (await page.locator("#sections").isVisible()) await page.selectOption("#sections","review");
        else await page.click('nav [data-page="review"]');
        await page.locator('#review-git-files input[value="orders/api.py"]').check();
        await page.selectOption("#review-mode","compare");
        await page.click("#published-input summary");
        await page.setInputFiles("#published-file",{name:file.suggestedFilename(),mimeType:"application/json",buffer});
        await page.fill("#published-checksum",hash);
        await page.getByRole("button",{name:"Build review draft",exact:true}).click();
        const panel = page.locator("#published-callers");
        await panel.getByText(/Registered files match the Git base/).waitFor();
        const report = await panel.innerText();
        assert.match(report,/0 current consumers/);
        assert.equal(report.includes("shipping/listener.py:1"),scope>=2);
        assert.equal(report.includes("warehouse/release.py:1"),scope>=3);
        const expected = scope-1;
        assert(report.includes(expected+(expected===1 ? " service" : " services")+" shown within the grant"));
        assert.doesNotMatch(await page.inputValue("#markdown"),/shipping\/listener.py|warehouse\/release.py/);
        assert.doesNotMatch(await page.evaluate(()=>JSON.stringify(localStorage)),/shipping\/listener.py|warehouse\/release.py/);
        await page.evaluate(()=>window.dispatchEvent(new Event("pagehide")));
        assert.doesNotMatch(await panel.innerText(),/shipping\/listener.py|warehouse\/release.py/);
        assert.match(await panel.innerText(),/Rebuild this review/);
        assert.deepEqual(errors,[]);
        completed.push(expected);
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
  send({completed});
}

const timeout = setTimeout(()=>process.exit(2),120000);
timeout.unref();
run().catch(e=>{
  const where = (e.stack||"").match(/check-handoff\.cjs:\d+/);
  console.error("Portal handoff failed",e.name,where?.[0]);
  process.exitCode=1;
}).finally(()=>input.close());
