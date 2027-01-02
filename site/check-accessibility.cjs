// Optional, local-only accessibility audit. Run against the generated preview.
const {chromium} = require("playwright-core");
const fs = require("node:fs");
const assert = require("node:assert/strict");
// Load axe only for the optional checks on disposable Commerce data.
const audit = async (page,file) => {
  if (!process.env.AUDIT_COMMERCE && require.main !== module) return;
  const axe = require("axe-core");
  const {width} = page.viewportSize();
  await page.evaluate(() => document.fonts.ready);
  if (!await page.evaluate(() => Boolean(window.axe))) await page.evaluate(axe.source);
  const results = await page.evaluate(async () => {
    const report = await window.axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}});
    return {passes:report.passes.length,manual:report.incomplete.length,
      review:report.incomplete.map(v=>({
        rule:v.id,n:v.nodes.length,examples:v.nodes.slice(0,3).map(n=>({target:n.target,reason:n.failureSummary}))
      })),
      violations:report.violations.map(v=>({
      rule:v.id,impact:v.impact,n:v.nodes.length,examples:v.nodes.slice(0,3).map(n=>({target:n.target,reason:n.failureSummary}))}))};
  });
  console.log(JSON.stringify({file,width,checker:axe.version,...results}));
  if (results.violations.length) process.exitCode = 1;
};
module.exports = audit;

if (require.main === module) (async () => {
  const base = new URL(process.argv[2] || "http://127.0.0.1:8000/");
  assert.equal(base.protocol, "http:");
  assert.ok(["localhost","127.0.0.1"].includes(base.hostname));
  const browser = await chromium.launch({channel:"chrome", headless:true});
  try {
    const page = await browser.newPage({reducedMotion:"reduce"});
    await page.route("**/*", route => {
      const req = route.request();
      if (new URL(req.url()).origin !== base.origin || req.method() !== "GET") return route.abort();
      return route.continue();
    });
    let pages = fs.readdirSync(__dirname + "/dist").filter(n => n.endsWith(".html"));
    if (process.argv.length>3) pages = process.argv.slice(3);
    for (const file of pages) {
      assert.match(file,/^[a-z0-9-]+\.html(?:#[a-z0-9-]+)?$/);
      for (const width of [1366,360]) {
        await page.setViewportSize({width,height:850});
        await page.goto("about:blank");
        const response = await page.goto(new URL(file,base).href);
        assert.equal(response.status(),200);
        await page.evaluate(() => document.fonts.ready);
        if (await page.locator(".diagram").count())
          await page.waitForFunction(() => [...document.querySelectorAll(".diagram")].every(el=>el.querySelector("svg")));
        await audit(page,file);
      }
    }
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
