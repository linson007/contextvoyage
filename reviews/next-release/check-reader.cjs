// Run from a checkout with site dependencies installed. The page itself stays offline.
const assert = require("node:assert/strict");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium, webkit} = require("../../site/node_modules/playwright-core");
const audit = require("../../site/check-accessibility.cjs");

(async () => {
  const url = pathToFileURL(path.join(__dirname, "review.html")).href;
  const engine = process.env.REVIEW_BROWSER || "chrome";
  assert.ok(["chrome","webkit"].includes(engine));
  const browser = engine === "webkit" ? await webkit.launch() :
    await chromium.launch({channel:"chrome", headless:true});
  const tab = engine === "webkit" && process.platform === "darwin" ? "Alt+Tab" : "Tab";
  try {
    const page = await browser.newPage({reducedMotion:"reduce", offline:true});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.on("request", r => {
      if (r.url() !== url || r.method() !== "GET") errors.push("Unexpected request");
    });
    const value = id => page.locator("#"+id).innerText();
    const set = name => page.locator('button[data-set="'+name+'"]').click();
    await page.goto(url);
    const external = await page.locator("a[href]").evaluateAll(list =>
      list.map(a=>new URL(a.href).protocol).filter(p=>p!=="file:"));
    assert.deepEqual(external,[]);
    const rows = JSON.parse(await page.locator("#criteria-data").textContent());
    const examples = JSON.parse(await page.locator("#examples-data").textContent());
    const change = page.locator("#change");
    const layouts = JSON.parse(await page.locator("#replicas-data").textContent());
    const trials = JSON.parse(await page.locator("#decisions-data").textContent());
    const traces = JSON.parse(await page.locator("#gateway-data").textContent());
    assert.equal(Object.keys(traces).length,6);
    assert.deepEqual(trials.map(t=>t.study), ["discovery","repeat","choices","forms","scope","editor","selection","paths"]);
    assert.deepEqual(trials.map(t=>t.pairs.length),[8,8,3,1,3,3,6,9]);
    assert.equal(layouts.length,6);
    assert.equal(examples.length,11);
    const grades = page.locator("#rows select");
    const headings = page.locator("#rows summary");
    assert.equal(await grades.count(),11);
    assert.equal(await headings.count(),11);
    assert.equal(rows.reduce((n,r) => n+r.weight,0),100);
    const expected = choose =>
      (rows.reduce((n,r) => n+r.weight*choose(r),0)/5).toFixed(1);
    const verify = async points => {
      assert.equal(await value("points"),points);
      assert.equal(await value("total"),"Score "+points+" / 100");
      assert.equal(await value("original"),expected(r=>r.grade));
    };
    const layout = async () => {
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      for (const s of await grades.all()) {
        const box = await s.boundingBox();
        assert.ok(box.width >= 44 && box.height >= 44);
      }
    };
    for (const width of [320,390,600,601,845,846,1366]) {
      await page.setViewportSize({width,height:860});
      await page.reload();
      await verify(expected(r=>r.grade));
      await layout();
      if ([320,1366].includes(width)) {
        await audit(page,"review.html");
        await headings.first().focus();
        await page.keyboard.press("Enter");
        await page.keyboard.press(tab);
        assert.equal(await page.evaluate(() => document.activeElement.tagName),"A");
        await page.keyboard.press(tab);
        assert.ok(await grades.first().evaluate(el => document.activeElement === el));
        await page.keyboard.press("Shift+"+tab);
        await page.keyboard.press("Shift+"+tab);
        await page.keyboard.press("Space");
        assert.equal(await page.locator("details[open]").count(),0);
      }
      for (const heading of await headings.all()) await heading.click();
      assert.equal(await page.locator("details[open] a[href]").count(),11);
      await layout();
      if ([320,1366].includes(width)) await audit(page,"review.html (expanded)");
      await set("prior");
      await verify("90.1");
      await set("agents");
      await verify(expected(r=>r.name==="Coding agents" ? r.previous : r.grade));
      await set("cap");
      await verify(expected(r=>Math.min(r.grade,4.5)));
      for (const score of ["0","5"]) {
        for (const s of await grades.all()) await s.selectOption(score);
        await verify(score === "0" ? "0.0" : "100.0");
        assert.equal(await page.locator("button[aria-pressed=true]").count(),0);
      }
      for (const selector of ["change","replica","grant","query","study","comparison-menu","wave","run","slowest"]) {
        const target = await page.locator("#"+selector).boundingBox();
        assert.ok(target.width >= 44 && target.height >= 44, `${selector} at ${width}px measured ${target.width} × ${target.height}`);
      }
      for (const record of trials) {
        await page.selectOption("#study",record.study);
        const menu = page.locator("#comparison-menu");
        assert.equal(await menu.isDisabled(),record.pairs.length===1);
        assert.equal(await menu.locator("option").count(),record.pairs.length);
        for (const [index,pair] of record.pairs.entries()) {
          if (index && width!==320 && width!==1366) continue;
          if (index) await menu.selectOption({index});
          assert.equal(await page.locator("#outcomes h3").count(),2);
          const den = pair.count/3;
          for (const [i,side] of [pair.left,pair.right].entries()) {
            const box = page.locator("#outcomes > div").nth(i);
            assert.ok((await box.locator("h3").innerText()).length>0);
            assert.equal(await box.locator("strong").innerText(),(100*side.passed/pair.count).toFixed(1)+"%");
            const expectedFacts = [
              side.edits_supported+" / "+2*den,
              (side.passed-side.controls_passed)+" / "+2*den,
              side.controls_passed+" / "+den,
              side.median_tokens.toLocaleString("en-US"),side.total_tokens.toLocaleString("en-US")
            ];
            if (side.model_calls !== undefined) expectedFacts.push(String(side.model_calls));
            assert.deepEqual(await box.locator("dd").allTextContents(),expectedFacts);
          }
          assert.ok((await value("paired")).includes("passed "+pair.gained+" task"));
          assert.ok((await value("paired")).includes("missed "+pair.lost+" that"));
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        }
      }
      for (let i=0;i<layouts.length;i++) {
        const row = layouts[i];
        await page.selectOption("#replica",String(i));
        const current = await page.locator("#figures strong").allTextContents();
        assert.deepEqual(current.slice(0,2),row.bytes.map(n=>(n/1048576).toFixed(2)+" MiB"));
        assert.deepEqual(current.slice(2,4),row.ms.map(n=>(n/1000).toFixed(2)+" s"));
        if (width!==320 && width!==1366) continue;
        for (const [grant,queries] of Object.entries(row.scopes)) {
          await page.selectOption("#grant",grant);
          for (const [q,times] of Object.entries(queries)) {
            await page.selectOption("#query",q);
            const labels = await page.locator("#figures strong").allTextContents();
            assert.deepEqual(labels.slice(-2),times.map(n=>(n/1000).toFixed(3)+" ms"));
            assert.equal((await value("session")).includes("over 10%"),times[1]>times[0]*1.1);
            assert.equal((await value("session")).includes("30 new connections"),q==="first");
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
          }
        }
      }
      const wave = page.locator("#wave");
      for(const [name,{p95,audit:log}] of Object.entries(traces)){
        await page.selectOption("#run",name);
        const checkWave = async i => {
          assert.equal(await wave.inputValue(),String(i+1));
          const label = await value("observed");
          assert.equal(label,await wave.getAttribute("aria-valuetext"));
          assert.ok(label.includes(p95[i].toFixed(2)+" ms"));
          assert.equal(label.includes("missed limit"),p95[i]>=2000);
        };
        await checkWave(0);
        const summary = await value("volume");
        assert.ok(summary.startsWith(p95.filter(n=>n<2000).length+" of "+p95.length+" "));
        assert.equal(summary.includes("socket timed out"),!log);
        if (log) assert.ok(summary.includes(log.verified_requests.toLocaleString("en-US")));
        if (width===320 || width===1366) {
          await wave.focus();
          await page.keyboard.press("ArrowRight");
          await checkWave(1);
          await page.keyboard.press("End");
          await checkWave(p95.length-1);
        }
        await page.locator("#slowest").click();
        await checkWave(p95.indexOf(Math.max(...p95)));
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      }
      const selectBox = await change.boundingBox();
      assert.ok(selectBox.width >= 44 && selectBox.height >= 44);
      for (const example of examples) {
        await change.selectOption(example.key);
        assert.equal(await page.locator("#checkouts li").count(),example.grant);
        assert.equal(await page.getByText("On this laptop",{exact:true}).count(),example.local);
        assert.equal(await value("before"),String(example.previous));
        assert.equal(await value("after"),String(example.linked));
        assert.equal(await value("observation"),example.note);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      }
      await verify("100.0");
      await set("review");
      await verify(expected(r=>r.grade));
    }
    assert.deepEqual(errors,[]);
    console.log("Offline assessment, 7 widths, 11 grades, 11 private cases, 41 agent pairs, 72 storage comparisons, 6 gateway runs, 4 presets and keyboard checks passed");
  } finally {
    await browser.close();
  }
})().catch(e => {console.error(e);process.exitCode=1;});
