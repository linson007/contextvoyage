/* Private, loopback-only check against one disposable indexed workspace. */
const {chromium} = require("../site/node_modules/playwright-core");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {createHash} = require("node:crypto");
const {createInterface} = require("node:readline");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function check({home, key, file, line, digest, expected, attribution}) {
  const proc = spawn(process.env.PYTHON || "python3", ["-m","contextvoyage","web",
    "--home",home,"--workspace", key,"--port","0","--no-browser"],
    {cwd:path.dirname(__dirname),stdio:["ignore","pipe","inherit"]});
  const exit = once(proc,"exit");
  let browser;
  let phase = "launch";
  const step = name => {
    phase = name;
    if (process.env.DV_BENCH_TRACE) console.error(phase);
  };
  try {
    let url;
    for await (const row of createInterface({input:proc.stdout})) {
      if (row.startsWith("http://127.0.0.1:")) { url = row; break; }
    }
    assert.ok(url, "Dashboard did not start");
    browser = await chromium.launch({channel:"chrome",headless:true});
    const checked = [];
    for (const width of [1350,390]) {
      const page = await browser.newPage({viewport:{width,height:890}});
      const errors = [];
      // Allow extra time for large cold workspace reads on busy hosts.
      // Keep the same layout, error, file identity and citation assertions.
      page.setDefaultTimeout(process.env.DV_BENCH_SLOW_HOST === "1" ? 120000 : 30000);
      page.on("pageerror", () => errors.push("browser exception"));
      page.on("response", r => {
        if (r.status() >= 400) errors.push(r.status());
        if (process.env.DV_BENCH_TRACE && r.request().method() === "POST") {
          console.error(r.request().postDataJSON().action, r.status());
        }
      });
      await page.route("**/*", r => new URL(r.request().url()).origin === new URL(url).origin
        ? r.continue() : r.abort());
      const fits = async () => assert.ok(await page.evaluate(() =>
        document.body.scrollWidth <= innerWidth+1 && document.documentElement.scrollWidth <= innerWidth+1),
        "Page overflows at " + width);
      const go = async id => {
        if (await page.locator("#sections").isVisible()) await page.selectOption("#sections", id);
        else await page.locator("nav [data-page="+id+"]").first().click();
      };
      step(width + " home");
      await page.goto(url);
      await page.locator(".canvas").first().waitFor();
      assert.equal(await page.inputValue("#project"),key);
      if (attribution?.retry) {
        await page.getByText(`Java compiler retry · ${attribution.retry.casts} receiver casts`).waitFor();
      }
      if (attribution?.calls) {
        await page.getByText(`Java compiler analysis failed for ${attribution.calls} calls in ${attribution.files} files`).waitFor();
      }
      await fits();
      if (attribution?.spring || attribution?.injection) {
        const s = attribution.spring || attribution.injection;
        step(width+" injection path");
        const heading = s.framework ? s.framework+" injections" : "Spring injection sites";
        await page.getByText(heading,{exact:false}).first().waitFor();
        await go("links");
        await page.fill('#path [name=node]',s.start);
        await page.fill('#path [name=end]',s.end);
        await page.selectOption('#path [name=direction]',"forward");
        await page.locator("#path button").last().click();
        const detail=page.locator("#pathResult details").filter({has:page.locator(".spring-note")}).first();
        await detail.locator(":scope > summary").click();
        const note=detail.locator(".spring-note");
        if (s.conditional) {
          assert.ok((await note.innerText()).includes("A condition needs runtime configuration."));
          assert.equal(await note.locator("strong").count(),0);
          assert.equal(await note.locator("[data-file]").count(),1);
        } else {
          assert.equal(await note.locator("strong").innerText(),s.framework || s.bean);
          if (s.framework) {
            assert.ok((await note.innerText()).includes(s.kind));
            if (s.registration) {
              const origin = note.locator("[data-file]").last();
              assert.equal(await origin.getAttribute("data-file"),s.registration.path);
              assert.equal(await origin.getAttribute("data-digest"),s.registration.digest);
              assert.equal(Number(await origin.getAttribute("data-line")),s.registration.line);
            }
          } else {
            assert.equal((await note.innerText()).includes("at runtime"),s.dynamic);
            assert.equal((await note.innerText()).includes("factory inventory"),Boolean(s.inventory));
            assert.equal((await note.innerText()).includes("closed-world model"),Boolean(s.closed));
          }
        }
        await fits();
        step(width + (s.conditional ? " conditional injection" : " provider"));
        // Spring can inject and register the provider at different lines in the same file.
        const link=note.locator('[data-file="'+s.path+'"][data-line="'+s.line+'"]').first();
        assert.equal(await link.getAttribute("data-digest"),s.digest);
        assert.equal(Number(await link.getAttribute("data-line")),s.line);
        await link.click();
        await page.locator(".file-review pre mark").first().waitFor();
        assert.equal(await page.locator(".file-review h2").textContent(),s.path);
        assert.equal(Number.parseInt(await page.locator(".file-review pre mark").first().textContent(),10),s.line);
        await fits();
        await page.click("#close");
      }
      if (attribution?.outbox) {
        const edge = attribution.outbox;
        const save = edge.outbox_save;
        step(width + " transaction path");
        await go("links");
        await page.fill('#path [name=node]',edge.source);
        await page.fill('#path [name=end]',edge.target);
        await page.selectOption('#path [name=direction]',"forward");
        await page.locator("#path button").last().click();
        const proof = page.locator("#pathResult details").filter({hasText:"Delivery is unverified."}).first();
        await proof.locator(":scope > summary").click();
        const link = proof.locator('.confidence-note [data-file]').first();
        assert.equal(await link.getAttribute("data-file"),save.path);
        assert.equal(Number(await link.getAttribute("data-line")),save.line);
        assert.equal(await link.getAttribute("data-digest"),save.digest);
        await fits();
      }
      if (attribution?.routes) {
        step(width + " exposed APIs");
        await go("api");
        await page.locator("#catalog-title").getByText("Exposed APIs").waitFor();
        const verifyCatalog = async rows => {
          const pending = new Map(rows.map(row => [row.route,row]));
          assert.equal(pending.size,rows.length);
          const operations = page.locator(".catalog-operation");
          let offset = 0;
          while (true) {
            const count = await operations.count();
            assert.ok(count > 0);
            for (let i = 0; i < count; i++) {
              const operation = operations.nth(i);
              const verb = await operation.getAttribute("data-method");
              const route = verb + " " + await operation.locator("summary code").textContent();
              step(width + " " + route);
              assert.ok(pending.has(route), "Unexpected or repeated route");
              const {path:source,line:n,digest:sha} = pending.get(route);
              pending.delete(route);
              await operation.locator("summary").click();
              const link = operation.locator('[data-file="'+source+'"][data-line="'+n+'"]').first();
              assert.equal(await link.getAttribute("data-digest"),sha);
              await fits();
              await link.click();
              await page.locator(".file-review pre mark").first().waitFor();
              assert.equal(await page.locator(".file-review h2").textContent(),source);
              assert.equal(Number.parseInt(await page.locator(".file-review pre mark").first().textContent(),10),n);
              await fits();
              await page.click("#close");
            }
            offset += count;
            const next = page.locator('.catalog [data-offset="'+offset+'"]');
            if (!await next.count()) break;
            await next.click();
            await page.locator(".catalog-status").filter({hasText:"Showing " + (offset + 1) + "–"}).waitFor();
          }
          assert.equal(pending.size,0);
        };
        await verifyCatalog(attribution.routes);
        if (attribution.outbound) {
          step(width + " outbound");
          await page.click('[data-catalog-section="outbound"]');
          await page.locator("#catalog-title").getByText("Outbound calls").waitFor();
          await verifyCatalog(attribution.outbound);
        }
      }
      step(width + " health");
      await go("health");
      await page.locator('.tile[data-status="tests"]').first().waitFor();
      await fits();
      step(width + " files");
      await go("files");
      await page.fill('#files [name=query]',path.basename(file));
      await page.locator('#files button[type=submit], #files button:not([type])').first().click();
      const item = page.locator('.file-row[data-file="'+file+'"]');
      step(width + " path filter");
      await item.waitFor();
      assert.equal(await item.getAttribute("data-digest"),digest);
      await fits();
      step(width + " file impact");
      await item.click();
      await page.locator(".file-review").getByRole("heading",{name:"Change impact",exact:true}).waitFor();
      assert.equal(await page.locator(".file-review h2").textContent(),file);
      step(width + " line citation");
      await page.fill("#jump-line input",String(line));
      await page.click("#jump-line button");
      await page.waitForFunction(n => {
        const mark = document.querySelector(".file-review pre mark");
        return mark && Number.parseInt(mark.textContent,10)===n;
      },line);
      const marked = await page.locator(".file-review pre mark").first().textContent();
      assert.equal(createHash("sha256").update(marked.replace(/^\s*\d+  /,"")).digest("hex"),expected);
      await fits();
      assert.deepEqual(errors,[]);
      checked.push(width);
      await page.close();
    }
    return checked;
  } catch (error) {
    throw new Error(phase + " · " + error.message.split("\n")[0]);
  } finally {
    proc.kill();
    if (browser) await browser.close();
    await exit;
  }
}

check(JSON.parse(fs.readFileSync(0,"utf8"))).then(result => console.log(JSON.stringify(result)))
  .catch(err => { console.error(err.message.split("\n")[0]); process.exitCode=1; });
