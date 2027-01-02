// Emulate a high-density touch phone. A citation is the only permitted external
// navigation and is fulfilled locally with the exact checked-in sample line.
const assert = require("node:assert/strict");
const fs = require("node:fs");

module.exports = async function checkTouch(browser, base) {
  const context = await browser.newContext({
    // Firefox exposes touch and a narrow viewport without the mobile meta-viewport option.
    viewport: {width:390, height:844}, isMobile:browser.browserType().name()!=="firefox",
    hasTouch:true, deviceScaleFactor:3,
    reducedMotion:"reduce", serviceWorkers:"block",
  });
  try {
    const site = new URL(base).origin;
    const unexpected = [];
    let source, line, hits = 0;
    await context.route("**/*", route => {
      const request = route.request();
      const url = new URL(request.url());
      if (request.method() === "GET") {
        if (url.origin === site && !url.pathname.endsWith("/api")) return route.continue();
        if (source && url.href.split("#")[0] === source) {
          hits++;
          return route.fulfill({status:200, contentType:"text/plain", body:line});
        }
      }
      unexpected.push([request.method(), url.origin, url.pathname]);
      return route.abort();
    });
    const page = await context.newPage();
    page.on("pageerror", error=>unexpected.push(error.message));
    await page.goto(base);
    // Desktop WebKit can report zero maxTouchPoints with touch emulation enabled.
    // Require the emulated viewport and a real touchstart on the intended button.
    assert.ok(await page.evaluate(()=>innerWidth === 390 && "ontouchstart" in window));
    await page.locator(".workflows a:first-child").tap();
    await page.waitForURL("**/playground.html#caller");
    await page.locator("#caller .response:visible").waitFor();
    const jump = page.getByRole("button",{name:/Jump to first citation/});
    await jump.evaluate(el=>el.addEventListener("touchstart",event=>{
      if (event.isTrusted && event.touches.length === 1) el.dataset.tapped="yes";
    },{once:true,passive:true}));
    await jump.tap();
    assert.equal(await jump.getAttribute("data-tapped"),"yes");
    const first = page.locator("#caller .evidence a:visible").first();
    assert.match(await first.innerText(), /orders\/tests\/test_cancel\.py:4/);
    const href = await first.getAttribute("href");
    const commit = (await page.locator("footer .rev").getAttribute("href")).split("/").at(-1);
    const url = new URL(href);
    assert.equal(url.origin, "https://github.com");
    assert.equal(url.pathname, "/linson007/contextvoyage/blob/"+commit+"/contextvoyage/web.py");
    assert.match(url.hash, /^#L[1-9]\d*$/);
    source = url.href.split("#")[0];
    line = fs.readFileSync(__dirname+"/../contextvoyage/web.py", "utf8").split("\n")[Number(url.hash.slice(2))-1];
    assert.ok(line.includes(await first.locator("samp").textContent()));
    assert.ok(await first.evaluate(a=>{
      const box = a.getBoundingClientRect();
      const hit = document.elementFromPoint(box.left+box.width/2, box.top+box.height/2);
      return document.activeElement === a && box.top >= 0 && box.bottom <= innerHeight &&
        box.left >= 0 && box.right <= innerWidth && box.height >= 44 && hit && a.contains(hit);
    }), "The complete source link should be tappable after jumping to a caller");
    if (process.env.TOUCH_PREVIEW) await page.screenshot({path:process.env.TOUCH_PREVIEW, scale:"css"});
    const [citation] = await Promise.all([page.waitForEvent("popup", {timeout:8000}), first.tap()]);
    await citation.waitForLoadState();
    assert.equal(citation.url(), href);
    assert.equal((await citation.locator("body").innerText()).trim(), line.trim());
    await citation.close();
    assert.equal(hits,1);
    assert.deepEqual(unexpected,[]);
    assert.equal(await page.locator("#caller .evidence a:visible").first().getAttribute("href"),href);
    await page.goto(new URL("dashboard.html",base).href);
    const sample = page.frameLocator(".demo-page iframe");
    const map = sample.locator(".canvas");
    await map.waitFor();
    const targets = await map.locator("[data-zoom]").evaluateAll(buttons => buttons.map(el => {
      const {width,height} = el.getBoundingClientRect();
      return {width,height};
    }));
    assert.equal(targets.length, 3);
    assert.ok(targets.every(t => t.width >= 44 && t.height >= 44),
      "Mobile graph controls need a 44px touch target: " + JSON.stringify(targets));
    const width = () => map.locator("svg").evaluate(svg => svg.viewBox.baseVal.width);
    const initial = await width();
    await map.getByRole("button",{name:"Zoom in"}).tap();
    assert.ok(await width() < initial);
    await map.locator('[data-zoom="0"]').tap();
    assert.equal(await width(),initial);
    await map.getByRole("button",{name:"Zoom out"}).tap();
    assert.ok(await width() > initial);
    await map.locator('[data-zoom="0"]').tap();
    assert.equal(await width(),initial);
    await map.locator('[data-node="topic:order.cancelled"]').tap();
    await sample.locator("dialog .confidence-note").first().waitFor({timeout:8000});
    await sample.locator('dialog [data-file="orders/api.py"]').first().tap();
    await sample.locator(".file-review").getByText(/2 other services/).first().waitFor({timeout:8000});
    assert.deepEqual(unexpected,[]);
  } finally {
    await context.close();
  }
};
