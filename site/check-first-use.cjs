// Compare copy output, then optionally test a trusted local wheel. The runner
// uses fixed argv values. It never interprets page content as shell commands.
const assert = require("node:assert/strict");
const {execFileSync} = require("node:child_process");
const path = require("node:path");

module.exports = async function checkFirstUse(page) {
  const section = page.locator("details.chapter:has(> summary > #review-two-repositories)");
  assert.equal(await section.getAttribute("open") !== null, true);
  const snippets = section.locator(":scope > pre");
  assert.equal(await snippets.count(), 2);
  // Intercept this page's writes only, keeping the host clipboard untouched.
  await page.evaluate(() => {
    const texts = [];
    Object.defineProperty(navigator, "clipboard", {
      value: {writeText:async text=>texts.push(text), readText:async()=>texts.at(-1)}
    });
  });
  const copies = [];
  for (const block of await snippets.all()) {
    await block.getByRole("button",{name:"Copy", exact:true}).click();
    await block.getByRole("button",{name:"Copied", exact:true}).waitFor();
    const text = await page.evaluate(()=>navigator.clipboard.readText());
    assert.equal(text, await block.locator("code").textContent());
    copies.push(text);
  }
  assert.match(await section.innerText(), /A connected agent can read every selected file/);
  const argv = ["-m","benchmarks.benchmark_onboarding","--copied"];
  if (process.env.FIRST_USE_WHEEL) argv.push("--wheel",path.resolve(process.env.FIRST_USE_WHEEL));
  const out = execFileSync(process.env.PYTHON || "python3", argv, {
    cwd: path.join(__dirname,".."), encoding:"utf8",input:JSON.stringify(copies),timeout:180000
  });
  if (process.env.FIRST_USE_WHEEL) {
    const result = JSON.parse(out);
    assert.equal(result.verified_copy,true);
    assert.deepEqual(result.visible_consumers,[1,2,0,null]);
    console.log(JSON.stringify({first_use:result}));
  }
};
