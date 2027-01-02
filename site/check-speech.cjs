// Optional simulated screen-reader check against the generated, offline Commerce replay.
// Use the browser build installed in a temporary directory. Never load it on the public site.
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const pkg = require("@guidepup/virtual-screen-reader/package.json");
const driver = fs.readFileSync(require.resolve("@guidepup/virtual-screen-reader/browser.js"));

async function inspect(page, id, index, result, citations, first) {
  const current = page.locator("#" + id);
  await current.locator(".response:visible").waitFor();
  const picker = current.locator(".variant select");
  if (await picker.count()) await picker.selectOption({index});
  const jump = page.getByRole("button", {name: /Jump to first citation/});
  await jump.focus();
  await page.keyboard.press("Enter");
  const target = current.locator(".evidence a:visible").first();
  assert.ok(await target.evaluate(a => document.activeElement === a));
  const log = await page.evaluate(async () => {
    const screen = window.screenSimulator;
    await screen.start({container:document.body});
    try {
      for (let i=0; i<500; i++) {
        if (await screen.lastSpokenPhrase() === "end of document") return await screen.spokenPhraseLog();
        await screen.next();
      }
      throw Error("Reader traversal did not finish");
    } finally {
      await screen.stop();
    }
  });
  const links = log.filter(label => label.startsWith("link, ") && label.includes("on GitHub, opens in a new tab"));
  assert.equal(links.length, citations, links.join("\n"));
  assert.ok(links[0].includes(first), links[0]);
  assert.ok(links.every(s => s.endsWith("opens in a new tab") && !s.includes("↗")));
  assert.ok(!log.includes("on GitHub, opens in a new tab"));
  const excerpt = await target.locator("samp").innerText();
  assert.ok(log.some(s => s.includes(excerpt)), "The excerpt should be available to read separately");
  assert.ok(log.some(s => s.includes("Jump to first citation") && s.includes("button")));
  assert.ok(log.join(" ").includes(result), log.slice(-26).join("\n"));
  return {id, index, result, citations, first};
}

(async () => {
  const base = new URL(process.argv[2] || "http://127.0.0.1:8000/");
  assert.equal(base.protocol, "http:");
  assert.ok(["localhost","127.0.0.1"].includes(base.hostname));
  const browser = await chromium.launch({channel:"chrome", headless:true});
  try {
    const page = await browser.newPage({reducedMotion:"reduce", viewport:{width:360,height:740}});
    await page.route("**/*", route => {
      const req = route.request();
      if (new URL(req.url()).origin !== base.origin || req.method() !== "GET") return route.abort();
      return route.continue();
    });
    const rows = [];
    for (const [id, states] of [
      ["caller", [["calls", 2, "orders/tests/test_cancel.py:4"]]],
      ["event", [["0 current consumers", 4, "orders/api.py:3"], ["unknown current consumers", 4, "orders/api.py:3"]]],
      ["subscribers", [["2 visible subscribers", 2, "shipping/listener.py:1"], ["1 visible subscriber", 1, "shipping/listener.py:1"]]]
    ]) {
      await page.goto("about:blank");
      await page.goto(new URL("playground.html#" + id, base).href);
      await page.evaluate(async url => {
        window.screenSimulator = (await import(url)).virtual;
      }, "data:text/javascript;base64," + driver.toString("base64"));
      for (const [index, state] of states.entries()) rows.push(await inspect(page, id, index, ...state));
    }
    console.log(JSON.stringify({simulator:pkg.name, version:pkg.version, width:360, rows}));
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode=1;});
