/* Run from a checkout with Chrome and the site's dev dependencies installed. */
const { chromium } = require("playwright-core");
const { spawn, execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const assert = require("node:assert/strict");
const { once } = require("node:events");
const { createHash } = require("node:crypto");
const { pathToFileURL } = require("node:url");
const root = path.dirname(__dirname);
const python = process.env.PYTHON || "python3";
const audit = require("./check-accessibility.cjs");

async function checkPublishedCallers(page, store, buildDraft) {
  const sha = bytes => createHash("sha256").update(bytes).digest("hex");
  const base = file => execFileSync("git", ["-C", path.join(store, file.split("/")[0]), "show", "HEAD:"+file.split("/")[1]]);
  const repositories = {};
  for (const name of ["orders","shipping","warehouse"]) {
    const revision = execFileSync("git", ["-C", path.join(store, name), "rev-parse","HEAD"], {encoding:"utf8"}).trim();
    repositories[name] = {revision, publication:sha(name)};
  }
  const paths = {"orders/api.py":sha(base("orders/api.py"))};
  const now = new Date().toISOString();
  const release = {
    format:"contextvoyage-published-v1", issuer:"https://registry.example", version:3,
    environment:"test", generation:"verified-commerce", synced:now, captured:now,
    expires:new Date(Date.now()+600000).toISOString(), repositories, paths, gaps:[],
    groups:["shipping/listener.py","warehouse/release.py"].map(file=>({
      service:file.split("/")[0], owners:["release-reviewer"],
      citations:[{path:file,line:1,digest:sha(base(file)),relation:"consumes"}],
    })),
  };
  const section = page.locator("#published-input");
  const panel = page.locator("#published-callers");
  const setFile = async (data, checksum) => {
    const buffer = Buffer.from(JSON.stringify(data));
    await page.setInputFiles("#published-file", {name:"published.json", mimeType:"application/json",buffer});
    await page.fill("#published-checksum", checksum || sha(buffer));
    await buildDraft();
  };
  await section.locator("summary").click();
  await setFile(release,"0".repeat(64));
  await page.locator("#draft-error").getByText(/checksum mismatch/).waitFor();
  assert.equal(await panel.count(),0);
  await setFile(release);
  await panel.getByText(/2 services shown within the grant/).waitFor();
  assert.match(await panel.innerText(), /Registered files match the Git base/);
  assert.match(await panel.innerText(), /Expires \d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC/);
  assert.match(await panel.innerText(), /0 current consumers/);
  assert.match(await panel.innerText(), /warehouse\/release.py:1/);
  assert.match(await panel.innerText(), /shipping\/listener.py:1/);
  assert.doesNotMatch(await page.inputValue("#markdown"),/registry\.example|release-reviewer|verified-commerce/);
  await page.click("#openReviewDraft");
  await page.click("#keep-draft");
  assert.doesNotMatch(await page.evaluate(()=>JSON.stringify(localStorage)),/registry\.example|release-reviewer|verified-commerce/);
  await panel.locator("summary").click();
  assert.match(await panel.innerText(), /registry\.example/);
  assert.match(await panel.innerText(), /Selected paths · orders\/api.py/);
  assert.equal((await panel.innerText()).split(repositories.orders.revision).length,3);
  for(const width of [1350,390]) {
    await page.setViewportSize({width,height:900});
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth+1),"Offline comparison must fit the screen");
    await audit(page, "dashboard-published-callers");
    if(process.env.PUBLISHED_PREVIEW) await panel.screenshot({path:process.env.PUBLISHED_PREVIEW+"-"+width+".png"});
  }
  await page.setViewportSize({width:1350,height:890});
  await page.selectOption("#review-mode","staged");
  assert.equal(await panel.count(),0);
  await buildDraft();
  await panel.getByText(/2 current consumers/).waitFor();
  assert.match(await panel.innerText(), /Local proposal · staged/);
  assert.match(await page.innerText(".review-guidance"), /unstaged edits excluded/);
  await page.selectOption("#review-mode","compare");
  await setFile({...release,groups:release.groups.slice(0,1), repositories:{orders:repositories.orders,shipping:repositories.shipping}});
  await panel.getByText(/1 service shown within the grant/).waitFor();
  assert.doesNotMatch(await panel.innerText(), /warehouse/i);
  await page.evaluate(()=>window.dispatchEvent(new Event("pagehide")));
  assert.doesNotMatch(await panel.innerText(), /release-reviewer|listener\.py/);
  assert.match(await panel.innerText(), /Rebuild this review/);
  await setFile({...release,paths:{"orders/api.py":"0".repeat(64)}});
  await panel.getByText(/Git base could not be matched/).waitFor();
  await setFile({...release,expires:new Date(Date.now()+5500).toISOString()});
  await panel.getByText(/2 services shown/).waitFor();
  await panel.getByText(/Published evidence expired/).waitFor({timeout:10000});
  assert.doesNotMatch(await panel.innerText(), /release-reviewer/);
  await page.click("#published-clear");
  assert.equal(await panel.count(),0);
  assert.equal(await page.inputValue("#published-checksum"),"");
  assert.equal(await page.inputValue("#published-file"),"");
  await section.locator("summary").click();
  await page.setViewportSize({width:390,height:840});
}

async function checkConnectionRefresh(page,route) {
  let finishRefresh, finished=false;
  const pending=new Promise(resolve=>{ finishRefresh=resolve; });
  const services=Array.from({length:80},(_,i)=>({root:`example${i}/`,name:`Example service ${i}`,owners:[]}));
  const handler=async request=>{
    const {action,key}=request.request().postDataJSON();
    if (key!=="demo") return request.continue();
    if (action==="job") {
      await pending;
      finished=true;
      return request.fulfill({json:{state:"completed"}});
    }
    if ((action==="summary" && !finished) || action==="connections") {
      const response=await request.fetch(), data=await response.json();
      if (action==="summary") data.job={state:"running"};
      else data.services.unshift(...services);
      return request.fulfill({response,json:data});
    }
    return request.continue();
  };
  await page.route("**/api",handler);
  try {
    await page.setViewportSize({width:390,height:840});
    await route("connections");
    await page.locator("#jobs .job").waitFor({state:"attached"});
    await page.locator('[data-connection-target="first"]').click();
    const results=page.locator(".connection-options"), search=page.locator("#connection-query");
    assert(await results.evaluate(el=>el.scrollHeight>el.clientHeight && el.scrollWidth<=el.clientWidth+1));
    await search.fill("shipping/");
    finishRefresh();
    await page.getByText(/Refresh finished. Choose a connection target/).waitFor();
    assert.equal(await search.inputValue(),"shipping/");
    assert.equal(await results.locator("button").count(),1);
    await search.press("Enter");
    await page.locator('[data-peer="service:orders/"]').waitFor();
    assert.equal(await page.inputValue('#connection-filter [name=first]'),"service:shipping/");
  } finally {
    finishRefresh();
    await page.unroute("**/api",handler);
    await page.setViewportSize({width:1350,height:890});
  }
}

async function captureChangeReview(browser, home, graph, output) {
  const html = path.join(home, "change-review.html");
  execFileSync(python, ["-m", "contextvoyage.dashboard", "--db", graph, "Allow partial order cancellation",
    "--conditions", "paid", "--conditions", "before_dispatch", html], {cwd: root});
  const page = await browser.newPage({viewport: {width: 1350, height: 890}});
  try {
    await page.goto(pathToFileURL(html).href);
    await page.selectOption("#mode", "native");
    await page.getByRole("button", {name: "Inspect policy"}).first().waitFor();
    await page.screenshot({path: output});
    await page.setViewportSize({width: 390, height: 840});
    assert(await page.evaluate(() => document.body.scrollWidth <= window.innerWidth));
  } finally {
    await page.close();
  }
}

async function check() {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "contextvoyage-web-"));
  const graph = path.join(home, "graph.sqlite");
  execFileSync(python, ["-c", `
import sys
from pathlib import Path
from tests.test_governance import fixture
graph, state, plan = fixture(Path(sys.argv[1]).parent)
`, graph], {cwd:root});
  const proc = spawn(
    python,
    ["-m", "contextvoyage", "web", "--home", home, "--graph", graph, "--review-state", path.join(home,"governance.sqlite"), "--port", "0", "--no-browser"],
    { cwd: root, stdio: ["ignore", "pipe", "inherit"] },
  );
  const exit = once(proc, "exit");
  let browser;
  try {
    const data = await Promise.race([
      once(proc.stdout, "data"),
      exit.then(() => {
        throw Error("Dashboard closed");
      }),
    ]);
    const url = data[0].toString().split("\n")[1];
    assert.equal(
      (await fetch(new URL("/api", url), { method: "POST", body: "{}" }))
        .status,
      403,
    );
    browser = await chromium.launch({ channel: "chrome", headless: true });
    if (process.env.CHANGE_PREVIEW) await captureChangeReview(browser, home, graph, process.env.CHANGE_PREVIEW);
    const page = await browser.newPage({
      viewport: { width: 1350, height: 890 },
    });
    page.setDefaultTimeout(7000);
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    const click = (s) => page.locator(s).first().click();
    const route = async (id) => {
      if (await page.locator("#sections").isVisible()) await page.selectOption("#sections", id);
      else await click("nav [data-page=" + id + "]");
      await page.waitForSelector("h1");
    };
    await page.goto(url);
    await page.waitForSelector(".canvas");
    assert.equal(new URL(page.url()).hash, "");
    await page.selectOption("#project", "demo");
    await click("#firstReview summary");
    assert.match(await page.innerText("#firstReview"), /shipping\/listener.py:1/);
    await click("#guide");
    await page.getByText("Suggested questions").waitFor();
    async function captureDashboard(output, height) {
      if (!output) return;
      const viewport = page.viewportSize();
      await page.setViewportSize({...viewport, height});
      await page.mouse.move(viewport.width - 2, 2);
      await page.locator("aside").evaluate(element => element.scrollTop=0);
      await page.screenshot({path:output, animations:"disabled"});
      await page.setViewportSize(viewport);
    }
    await captureDashboard(process.env.PREVIEW, 1180);
    await require("./check-map-contrast.cjs")(page.locator(".canvas"));
    await audit(page, "dashboard-home");
    await page.setViewportSize({width:390, height:844});
    await route("home");
    const graphPreview = page.locator(".canvas");
    const viewWidth = () => graphPreview.locator("svg").evaluate(el => el.viewBox.baseVal.width);
    const originalWidth = await viewWidth();
    assert.ok(await graphPreview.locator("[data-zoom]").evaluateAll(items => items.length === 3 &&
      items.every(el => el.offsetWidth >= 44 && el.offsetHeight >= 44)));
    await graphPreview.getByRole("button", {name:"Zoom in"}).press("Enter");
    assert.ok(await viewWidth() < originalWidth);
    await graphPreview.locator('[data-zoom="0"]').press("Space");
    assert.equal(await viewWidth(), originalWidth);
    await page.setViewportSize({width:1350, height:890});
    await route("home");
    await page.selectOption(".map-choice select","orders");
    await click("[data-map=orders]");
    assert.equal(await page.inputValue("#filter [name=service]"),"orders");
    await route("home");
    await page.keyboard.press("Control+k");
    await page.fill("#finder input","cancelOrder");
    await click("#finder button");
    await click('#found [data-file="orders/api.py"]');
    await page.locator(".file-review").getByText("orders/CODEOWNERS:1").waitFor();
    await page.fill("#jump-line input","3");
    await click("#jump-line button");
    await page.locator(".file-review mark").getByText(/broker.publish/).waitFor();
    await audit(page, "dashboard-citation");
    await click("#close");
    await click("[data-filter]");
    await page.waitForSelector("#filter");
    await route("home");
    await click("[data-node]");
    await click("#close");
    await route("health");
    await click('.tile[data-status="tests"]');
    await page.locator('.file-row[data-file="orders/tests/test_cancel.py"] .test-file').waitFor();
    assert.equal(await page.locator(".file-row").count(), 1);
    await click(".file-row");
    await page.locator(".file-review .test-details").getByText("Test file").waitFor();
    await click("#close");
    await route("health");
    await page.getByText("Review queue").first().waitFor();
    await click('[data-section="debt"]');
    await page.getByText(/Check functions/).waitFor();
    await route("symbols");
    await page.selectOption("#filter [name=tests]","exclude");
    await page.fill("#filter input","cancelOrder");
    await click("#filter button");
    await page.waitForSelector('[data-node="python:orders/api.py.cancel_order"]');
    await click('[data-node-impact="python:orders/api.py.cancel_order"]');
    await page.locator("dialog h2").getByText(/Impact/).waitFor();
    await click("#close");
    await click('[data-pick="orders/api.py"]');
    await click('[data-node="python:orders/api.py.cancel_order"]');
    await page.getByText("Callers & incoming links").waitFor();
    await require("./check-receivers.cjs")(page.locator("dialog:visible").first());
    assert.match(await page.locator("dialog .confidence-note").first().innerText(), /Evidence [0-4]\/4/);
    await click('dialog [data-file="orders/tests/test_cancel.py"]');
    await page.locator(".file-review h2").getByText("orders/tests/test_cancel.py").waitFor();
    await click("dialog [data-back]");
    await page.getByText("Callers & incoming links").waitFor();
    await click("#close");
    await route("architecture");
    await page.waitForSelector(".lanes");
    await captureDashboard(process.env.MAP_PREVIEW, 1080);
    await audit(page, "dashboard-map");
    await click('.lanes [data-unit="shipping/"]');
    await page.locator(".focus-unit strong").getByText("shipping").waitFor();
    await click(".focus-unit [data-folder]");
    await page.waitForSelector('.file-row[data-file="shipping/listener.py"]');
    await route("architecture");
    await page.setViewportSize({width:390, height:840});
    assert.equal(await page.getByRole("combobox",{name:/^workspace$/i}).getAttribute("id"),"project");
    await audit(page, "dashboard-map");
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    await page.setViewportSize({width:1350, height:890});
    await click('[data-section="guide"]');
    await page.waitForSelector("[data-copy]");
    assert.match(await page.locator("[data-copy]").first().getAttribute("data-copy"), /order.cancelled/);
    await route("connections");
    await require("./check-connections.cjs")(page, async()=>{
      await page.mouse.move(1340,10);
      if (process.env.CONNECTIONS_PREVIEW) {
        await page.evaluate(()=>{document.activeElement.blur();window.scrollTo(0,0);});
        await captureDashboard(process.env.CONNECTIONS_PREVIEW,1110);
      }
      await page.setViewportSize({width:390,height:840});
      await audit(page, "dashboard-connections");
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      await page.setViewportSize({width:1350,height:890});
    });
    await checkConnectionRefresh(page,route);
    await route("tools");
    await page.waitForSelector("[data-copy]");
    assert.match(await page.locator("[data-copy]").first().getAttribute("data-copy"), /--compact/);
    assert.match(await page.locator("#view").textContent(), /Compact mode offers 12 common tools/);
    assert.match(await page.locator("#view details").filter({hasText:"Compact tools"}).textContent(), /locate_code/);
    assert.equal(await page.locator('[data-copy*="--explore"]').count(), 0);
    await route("files");
    assert.equal(await page.inputValue("#files [name=folder]"), "shipping/");
    await click('#view [data-page="files"]');
    await page.fill('#files [name=query]', "api.py");
    await click("#files button");
    await page.waitForSelector('.file-row[data-file="orders/api.py"]');
    assert.equal(await page.locator(".file-row").count(), 1);
    await click(".file-row");
    await page.locator(".file-review pre").first().getByText(/cancel_order/).waitFor();
    await page.locator(".file-review").getByText("2 other services").waitFor();
    await page.locator(".file-review").getByText("2 teams").waitFor();
    await page.locator('.file-review [data-file="orders/tests/test_cancel.py"]').first().waitFor();
    await page.getByText(/Suggested tests · 1/).waitFor();
    await captureDashboard(process.env.FILE_PREVIEW, 1310);
    assert.match(await page.locator(".file-review [data-copy*='impact_summary --path']").first().getAttribute("data-copy"), /impact_summary --path=orders\/api.py/);
    await click('.file-review [data-file="warehouse/release.py"]');
    await page.locator(".file-review h2").getByText("warehouse/release.py").waitFor();
    await page.setViewportSize({width:390, height:840});
    await audit(page, "dashboard-file");
    assert(await page.evaluate(() => document.querySelector("dialog").scrollWidth <= document.querySelector("dialog").clientWidth));
    await click("#close");
    await page.setViewportSize({width:1350, height:890});
    await route("services");
    await click('[data-service="orders/"]');
    await page.waitForSelector(".service-map");
    assert.equal(await page.locator(".service-map [data-service]").count(), 2);
    await click('.service-map [data-service="shipping/"]');
    await page.waitForSelector('.service-map [data-service="orders/"]');
    await click("#view [data-folder]");
    await page.waitForSelector('.file-row[data-file="shipping/listener.py"]');
    await click('[data-pick="shipping/listener.py"]');
    await click("[data-basket]");
    assert.equal(await page.inputValue("#review-paths"),"orders/api.py\nshipping/listener.py");
    await click("[data-clear-basket]");
    await route("review");
    await click(".review-file-picker summary");
    await page.getByLabel("File name or path").fill("listener.py");
    await click("#review-file-search button");
    await click('[data-add-path="shipping/listener.py"]');
    assert.equal(await page.getByLabel("Changed files", {exact:true}).inputValue(), "orders/api.py\nshipping/listener.py");
    await click('[data-add-path="shipping/listener.py"]');
    await page.locator("#review-file-status").getByText(/already in Changed files/).waitFor();
    await click(".review-file-picker summary");
    const paths = page.getByLabel("Changed files", {exact:true});
    const buildDraft = async () => {
      // Consecutive drafts can show the same counts. Wait for this submission
      // to finish before changing the fixture or interacting with the editor.
      const submit = page.getByRole("button", {name:"Build review draft", exact:true, disabled:false});
      await submit.click();
      await submit.waitFor();
    };
    await paths.fill("missing.py");
    await buildDraft();
    await page.locator("#draft-error").getByText(/No files matched this index/).waitFor();
    assert.equal(await page.locator("#saveReview").count(), 0);
    await paths.fill("orders/api.py");
    await buildDraft();
    const summary = page.getByRole("heading", {name:"Change review summary", exact:true});
    await summary.waitFor();
    assert.equal(await summary.evaluate(h => h === document.activeElement), true);
    await page.locator(".review-findings").getByText(/^shop\/shipping · CODEOWNERS/).waitFor();
    await page.locator(".review-findings").getByText("Subscribes to order.cancelled", {exact:true}).first().waitFor();
    assert.match(await page.locator(".review-guidance").innerText(), /working tree unchecked/);
    assert.match(await page.locator(".review-counts").innerText(), /Local citations/);
    if (process.env.REVIEW_SHOTS) await page.screenshot({path:"/tmp/contextvoyage-team-review-desktop.png"});
    await click("#openReviewDraft");
    assert.equal(await page.locator("#markdown").evaluate(field => field === document.activeElement), true);
    assert.match(await page.inputValue("#markdown"), /warehouse\/release.py/);
    await click(".draft-choices summary");
    await page.locator(".draft-choices label").filter({hasText:"warehouse/release.py"}).first().click();
    await click("#applyDraft");
    assert.doesNotMatch(await page.inputValue("#markdown"), /warehouse\/release.py/);
    assert.match(await page.inputValue("#markdown"), /test_cancel/);
    assert.match(await page.innerText("#draft-omitted"), /1 item omitted/);
    await click("#undoDraft");
    assert.match(await page.inputValue("#markdown"), /warehouse\/release.py/);
    assert.ok(await page.isDisabled("#undoDraft"));
    assert.equal(await page.locator("[data-cite]:not(:checked)").count(), 0);
    await page.selectOption("#team-markdown [name=preset]","HTTP API");
    await click("#append-check");
    assert.match(await page.inputValue("#markdown"),/response compatibility/);
    for (const text of ["Earlier <img src=x>","Middle save"]) {
      await page.fill("#markdown",text);
      await click("#keep-draft");
    }
    await page.fill("#markdown", "A reviewed draft");
    await click("#keep-draft");
    await page.locator("#save-state").getByText("Saved in this browser.").waitFor();
    await click("#history > summary");
    await page.selectOption("[name=from-review]","2");
    await click("#diff-history");
    assert.match(await page.textContent("#history-diff"),/Earlier <img src=x>/);
    assert.match(await page.textContent("#history-diff"),/Citations/);
    assert.equal(await page.locator("#history-diff img").count(),0);
    await page.selectOption("[name=from-review]","0");
    await click("#diff-history");
    assert.match(await page.textContent("#history-diff"),/two different/);
    await click("#history > summary");
    const download = async (button) => {
      const [file] = await Promise.all([page.waitForEvent("download"), click(button)]);
      return fs.readFileSync(await file.path());
    };
    assert.equal((await download("#saveReview")).toString(), "A reviewed draft");
    await click("#openReviewDraft");
    await page.fill("#markdown", "Keep these unsaved edits");
    await paths.fill("missing.py");
    await page.locator("#previousReview").getByText(/File selection changed/).waitFor();
    await buildDraft();
    await page.locator("#draft-error").getByText(/No files matched this index/).waitFor();
    assert.equal(await paths.getAttribute("aria-invalid"), "true");
    assert.equal(await page.inputValue("#markdown"), "Keep these unsaved edits");
    await paths.fill("orders/api.py\nmissing.py");
    const failBuild = route => route.fulfill({status:503, json:{error:"Index temporarily unavailable"}});
    await page.route("**/api", failBuild, {times:1});
    await buildDraft();
    await page.locator("#draft-error").getByText("Index temporarily unavailable").waitFor();
    assert.equal(await page.inputValue("#markdown"), "Keep these unsaved edits");
    page.once("dialog", dialog => dialog.dismiss());
    await buildDraft();
    await page.locator("#draft-status").getByText("Kept the current draft.").waitFor();
    assert.equal(await page.inputValue("#markdown"), "Keep these unsaved edits");
    page.once("dialog", dialog => dialog.dismiss());
    await page.selectOption("#project", "shared");
    assert.equal(await page.inputValue("#project"), "demo");
    assert.equal(await page.inputValue("#markdown"), "Keep these unsaved edits");
    page.once("dialog", dialog => dialog.accept());
    await buildDraft();
    await page.locator(".review-coverage").getByText("missing.py", {exact:true}).waitFor();
    await page.setViewportSize({width:390, height:840});
    await audit(page, "dashboard-partial-review");
    assert(await page.evaluate(() => document.body.scrollWidth <= document.body.clientWidth + 1));
    if (process.env.REVIEW_SHOTS) {
      await summary.scrollIntoViewIfNeeded();
      await page.screenshot({path:"/tmp/contextvoyage-team-review-mobile.png"});
    }
    await click("#fixReviewPaths");
    assert.equal(await paths.evaluate(field => field === document.activeElement), true);
    await page.setViewportSize({width:1350, height:890});
    await page.selectOption("#project", "shared");
    await page.getByRole("heading", {name:"Organization", exact:true}).waitFor();
    await page.getByText("Release readiness · Policy 1").waitFor();
    assert.equal(await page.locator("progress").getAttribute("max"), "4");
    await require("./check-enterprise-filters.cjs")(page,false);
    // Unavailable sources must not masquerade as zero results or hide other panels.
    const unavailable = request => ["freshness","inventory"].includes(request.request().postDataJSON().action)
      ? request.fulfill({status:503,json:{error:"Offline"}}) : request.continue();
    await page.route("**/api",unavailable);
    try {
      await route("home");
      await page.getByText(/Publication status unavailable/).waitFor();
      assert.equal(await page.locator(".tile[data-subset=issues]").count(),0);
      await page.locator(".tile[data-subset=pending]").waitFor();
      await click("[data-find]");
      await page.fill("#finder input","shipping");
      await click("#finder button");
      await page.locator("#found").getByText(/Unavailable sources · Packages/).waitFor();
      await page.locator('#found [data-file="shipping/listener.py"]').first().waitFor();
      await click("#close");
    } finally {
      await page.unroute("**/api",unavailable);
    }
    await route("repos");
    const currentGraph = page.locator(".current-workspace");
    await currentGraph.getByRole("heading",{name:"Shared graph",exact:true}).waitFor();
    assert.deepEqual(await currentGraph.locator(".checkouts b").allTextContents(),["orders","partners","shipping","warehouse"]);
    await currentGraph.getByRole("button",{name:"Publication details",exact:false}).click();
    await page.getByRole("heading",{name:"Hub synchronization",exact:true}).waitFor();
    await page.getByRole("button", {name: "Enterprise review", exact: true}).first().click();
    await page.fill("#draft [name=paths]", "orders/api.py");
    await page.getByText("Active release · Policy 1").waitFor();
    await page.getByText("HOLD",{exact:true}).waitFor();
    await click("#onlyPending");
    assert.equal(await page.locator("[data-pending]:visible").count(),4);
    const policy = {environment:"prod", max_sync_age_seconds:3600, repositories:{orders:"1".repeat(40)}};
    await page.setInputFiles("#planFile", {name:"plan.json", mimeType:"application/json",
      buffer:Buffer.from(JSON.stringify(policy))});
    await page.waitForFunction(value=>document.querySelector('#draft [name="manifest"]').value===value,JSON.stringify(policy));
    await page.setInputFiles("#planFile", {name:"oversized.json", mimeType:"application/json",buffer:Buffer.alloc(65537,32)});
    await page.locator("#error").getByText(/large manifests/).waitFor();
    assert.equal(await page.inputValue('#draft [name="manifest"]'),JSON.stringify(policy));
    await click("#draft button");
    await page.waitForSelector(".migration");
    assert.equal(await page.locator(".migration").count(), 2);
    await click("#issuesOnly");
    assert.equal(await page.locator("[data-issue]:visible").count(), 3);
    await page.getByText("3 repositories are in the graph but absent from the plan.",{exact:true}).waitFor();
    await click("[data-issue]:visible summary");
    const first = page.locator(".migration").first();
    await first.locator("select").selectOption("Verified");
    await first.locator("input").fill("CI run 15");
    assert.match(await page.innerText("#progress"), /1 of 2/);
    const editor = page.locator("#markdown");
    await editor.fill("Handwritten notes");
    // Loading a live policy is independent of the separate draft, even on failure.
    const offlinePolicy=request=>request.request().postDataJSON().action==="governance_status"
      ? request.fulfill({status:503,json:{error:"Offline"}}) : request.continue();
    await page.route("**/api",offlinePolicy);
    try {
      await click("#reload-policy");
      await page.getByText("Active release unavailable",{exact:true}).waitFor();
      assert.equal(await page.inputValue('#draft [name="manifest"]'),JSON.stringify(policy));
      assert.equal(await editor.inputValue(),"Handwritten notes");
    } finally {
      await page.unroute("**/api",offlinePolicy);
    }
    await click("#reload-policy");
    await page.getByText("Active release · Policy 1").waitFor();
    assert(await page.isChecked("#onlyPending"));
    assert.equal(await first.locator("input").inputValue(),"CI run 15");
    assert.equal(await editor.inputValue(),"Handwritten notes");
    assert.equal(await page.inputValue('#draft [name="paths"]'),"orders/api.py");
    assert.equal(await page.inputValue('#draft [name="manifest"]'),JSON.stringify(policy));
    await page.fill("#draft [name=manifest]", "{}");
    await click("#draft button");
    await page.locator("#error").filter({hasText:/./}).waitFor();
    assert.equal(await editor.inputValue(), "Handwritten notes");
    assert.equal(await first.locator("input").inputValue(), "CI run 15");
    await page.fill("#draft [name=manifest]", JSON.stringify(policy));
    page.once("dialog", dialog => dialog.dismiss());
    await click("#draft button");
    await page.getByRole("button",{name:"Check coverage",exact:true}).waitFor();
    assert.equal(await editor.inputValue(),"Handwritten notes");
    assert.equal(await first.locator("input").inputValue(),"CI run 15");
    page.once("dialog", dialog => dialog.dismiss());
    await click("nav [data-page=home]");
    assert.equal(await first.locator("input").inputValue(),"CI run 15");
    const notes = await download("#saveNotes");
    await download("#saveReview");
    const previousEditor = await editor.elementHandle();
    await click("#draft button");
    await previousEditor.waitForElementState("hidden");
    await page.waitForSelector("#loadNotes");
    const restore = buffer => page.setInputFiles("#loadNotes", {name:"notes.json", mimeType:"application/json", buffer});
    await restore(notes);
    await page.getByText(/Notes restored/).waitFor();
    assert.equal(await first.locator("input").inputValue(), "CI run 15");
    await restore(Buffer.from(JSON.stringify({...JSON.parse(notes), snapshot:"other"})));
    await page.getByText(/Cannot restore/).waitFor();
    await page.setViewportSize({width:390,height:840});
    assert(await page.evaluate(() => document.body.scrollWidth <= document.body.clientWidth + 1));
    if (process.env.REVIEW_SHOTS) await page.screenshot({path:"/tmp/contextvoyage-enterprise.png",fullPage:true});
    await page.setViewportSize({width:1350,height:890});
    await click('#results [data-file="shipping/listener.py"]');
    await click('[data-draft-path="shipping/listener.py"]');
    await page.getByText("Inputs changed. The displayed review covers the previous plan.",{exact:true}).waitFor();
    assert.equal(await page.inputValue('#draft [name="paths"]'),"shipping/listener.py");
    assert.equal(await page.inputValue('#draft [name="manifest"]'),JSON.stringify(policy));
    // A matching revision without implementation coverage must remain visible.
    const unknownAnalysis=async request=>{
      if (request.request().postDataJSON().action!=="change_review") return request.continue();
      const response=await request.fetch(), data=await response.json();
      const orders=data.report.publication.repositories.find(r=>r.repository==="orders");
      orders.analysis={status:"unknown",reason:"Metadata only"};
      return request.fulfill({response,json:data});
    };
    await page.route("**/api",unknownAnalysis);
    try {
      await click("#draft button");
      await page.locator("[data-issue=true] summary").filter({hasText:"Analysis unknown"}).waitFor();
      await click("#issuesOnly");
      assert.equal(await page.locator("[data-issue]:visible").count(),4);
    } finally {
      await page.unroute("**/api",unknownAnalysis);
    }
    await route("api");
    await page.getByLabel("Repository", {exact:true}).selectOption("@warehouse");
    await page.locator(".catalog-status").getByText("No matches", {exact:true}).waitFor();
    await click('[data-catalog-section="topics"]');
    await page.locator(".catalog-count").getByText("1 source", {exact:true}).waitFor();
    await route("impact");
    await page.getByRole("button", {name:"Check changed files"}).click();
    await page.getByLabel("Changed file paths").fill("orders/api.py");
    await page.getByRole("button", {name:"Analyze files"}).click();
    await page.locator("#results").getByText("1 indexed file checked", {exact:true}).waitFor();
    assert.equal(await page.getByRole("button", {name:/Compare committed changes/}).count(), 0);
    await page.selectOption("#project", "demo");
    await page.waitForSelector("#guide");
    await route("planner");
    await click("#planner .primary");
    await page.locator('.planner-target [data-file="shipping/listener.py"]').waitFor();
    await click('[data-stage="analysis"]');
    await page.locator('#planner-analysis [data-file="orders/tests/test_cancel.py"]').first().waitFor();
    await click('[data-stage="review"]');
    await page.locator("#planner-review").getByText("Blocked", {exact:true}).first().waitFor();
    for (const format of ["md","html","json"]) {
      const pending=page.waitForEvent("download");
      await click('[data-ticket-export="'+format+'"]');
      const file=await pending;
      assert.equal(file.suggestedFilename(),"ticket-review."+format);
      assert.match(fs.readFileSync(await file.path(),"utf8"), /order.revoked/);
    }
    await page.fill("#ticket-text","Investigate cancellation");
    assert.equal(await page.locator("#planner-output").count(),0);
    await page.selectOption("#simulation","none");
    await click("#planner .primary");
    await click('[data-confirm-path="orders/api.py"]');
    assert.equal(await page.inputValue('#planner [name=paths]'),"orders/api.py");
    await page.selectOption("#simulation","field");
    await page.fill('#planner [name=original]',"field:Order.price");
    await page.fill('#planner [name=replacement]',"integer");
    await click("#planner .primary");
    await page.locator("#planner-simulation").getByText(/Incomplete field evidence/).waitFor();
    await route("impact");
    const proposalMode = page.getByRole("button", {name:"Describe a change"});
    const filesMode = page.getByRole("button", {name:"Check changed files"});
    const proposalForm = page.locator("#impact-proposal");
    const fileForm = page.locator("#impact-files");
    const requirement = page.getByLabel("Business requirement");
    const impactPaths = page.getByLabel("Changed file paths");
    const results = page.locator("#results");
    assert.equal(await proposalMode.getAttribute("aria-pressed"), "true");
    assert.equal(await fileForm.isVisible(), false);
    if (process.env.IMPACT_PREVIEW) await page.screenshot({path: process.env.IMPACT_PREVIEW + "-entry.png", fullPage: true});
    await proposalForm.getByRole("button", {name:"Analyze proposal"}).click();
    await results.getByRole("heading", {name:"Proposal impact"}).waitFor();
    assert.equal(await results.locator("h2").evaluate(el => el === document.activeElement), true);
    await results.getByText("Blocked", {exact:true}).last().waitFor();
    await results.getByText("Needs confirmation", {exact:true}).waitFor();
    assert.equal(await fileForm.isVisible(), false);
    await results.getByText("Blocking policy · partners/rules.contextvoyage.jsonl:2", {exact:true}).click();
    await results.locator(".impact-policy pre").getByText(/Fictional warehouse policy 42/).waitFor();
    if (process.env.IMPACT_PREVIEW) await page.screenshot({path: process.env.IMPACT_PREVIEW + "-proposal.png", fullPage: true});

    await results.getByRole("button", {name:"Edit proposal"}).click();
    assert.equal(await requirement.evaluate(el => el === document.activeElement), true);

    await requirement.fill("Can a paid order be partially cancelled?");
    await proposalForm.getByRole("button", {name:"Analyze proposal"}).click();
    await results.getByText(/These matches are suggestions/).waitFor();
    const capability = proposalForm.getByLabel("Capability (optional)");
    await capability.fill("capability:partial order cancellation");
    await proposalForm.getByRole("button", {name:"Analyze proposal"}).click();
    await results.getByText("Blocked", {exact:true}).last().waitFor();
    await results.getByText(/No matching rule/).waitFor();
    await capability.fill("");
    await requirement.fill("Allow partial order cancellation");
    const removal = proposalForm.getByLabel("Proposed removal (optional)");
    await removal.fill("topic:order.cancelled");
    await proposalForm.getByRole("button", {name:"Analyze proposal"}).click();
    await results.locator(".removal-impact").getByText(/2 other services/).waitFor();
    await click('.removal-impact [data-file="shipping/listener.py"]');
    await page.locator(".file-review mark").first().waitFor();
    await click("#close");
    await removal.fill("topic:missing");
    await proposalForm.getByRole("button", {name:"Analyze proposal"}).click();
    await results.locator(".removal-impact").getByText(/no visible declaration/).waitFor();
    await removal.fill("");

    // A late proposal response must be ignored after switching to the file workflow.
    let releaseProposal;
    const holdProposal = new Promise(resolve => { releaseProposal = resolve; });
    const delay = async route => {
      if (route.request().postDataJSON().action === "plan_business_change") await holdProposal;
      await route.continue();
    };
    await page.route("**/api", delay);
    await requirement.fill("Unmapped proposal");
    assert.equal(await results.locator("h2").count(), 0);
    await proposalForm.getByRole("button", {name:"Analyze proposal"}).click();
    await page.getByRole("status").getByText("Analyzing impact…").waitFor();
    await filesMode.click();
    assert.equal(await filesMode.getAttribute("aria-pressed"), "true");
    assert.equal(await proposalForm.isVisible(), false);
    await impactPaths.fill("orders/api.py\norders/api.py\nmissing.py");
    await fileForm.getByRole("button", {name:"Analyze files"}).click();
    await results.getByText("Incomplete analysis", {exact:true}).waitFor();
    const late = page.waitForResponse(res => res.request().postDataJSON()?.action === "plan_business_change");
    releaseProposal();
    await (await late).finished();
    await page.unroute("**/api", delay);
    await results.getByText("missing.py", {exact:true}).waitFor();
    await results.getByText("1 indexed file checked", {exact:true}).waitFor();
    await results.getByText("2 other services · 2 downstream teams", {exact:true}).waitFor();
    await results.getByText("Suggested tests · 1", {exact:true}).waitFor();
    await results.getByRole("button", {name:"Edit changed files"}).click();
    assert.equal(await impactPaths.evaluate(el => el === document.activeElement), true);
    await impactPaths.fill("missing.py");
    await fileForm.getByRole("button", {name:"Analyze files"}).click();
    await results.getByText("No files matched", {exact:true}).waitFor();
    assert.equal(await results.getByRole("heading", {name:"Downstream impact"}).count(), 0);
    await impactPaths.fill(Array.from({length:101}, (_, i) => `missing-${i}.py`).join("\n"));
    await fileForm.getByRole("button", {name:"Analyze files"}).click();
    await page.locator("#impact-error").getByText(/Enter 1 to 100/).waitFor();
    await impactPaths.fill("orders/api.py");
    await proposalMode.click();
    assert.equal(await requirement.inputValue(), "Unmapped proposal");
    await proposalForm.getByRole("button", {name:"Analyze proposal"}).click();
    await results.getByText("No matching capability", {exact:true}).waitFor();
    await filesMode.click();
    assert.equal(await impactPaths.inputValue(), "orders/api.py");
    await page.setViewportSize({width:390,height:840});
    await fileForm.getByRole("button", {name:"Analyze files"}).click();
    await results.getByRole("heading", {name:"Downstream impact"}).waitFor();
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth), "file impact fits on mobile");
    if (process.env.IMPACT_PREVIEW) await page.screenshot({path: process.env.IMPACT_PREVIEW + "-files-mobile.png", fullPage: true});
    await page.setViewportSize({width:1350,height:890});
    await route("database");
    await require("./check-database.cjs")(page, async()=>{
      await captureDashboard(process.env.DATABASE_PREVIEW,1380);
      await page.setViewportSize({width:390,height:840});
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      if (process.env.DATABASE_MOBILE_PREVIEW) await page.screenshot({path:process.env.DATABASE_MOBILE_PREVIEW});
      await page.setViewportSize({width:1350,height:890});
    });
    await route("batches");
    await require("./check-batches.cjs")(page,async()=>{
      if (process.env.BATCH_PREVIEW) await page.screenshot({path:process.env.BATCH_PREVIEW,fullPage:true});
      await page.setViewportSize({width:390,height:840});
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      if (process.env.BATCH_MOBILE_PREVIEW) {
        await page.locator(".batch-operation").evaluate(el=>el.scrollIntoView({block:"start"}));
        await page.screenshot({path:process.env.BATCH_MOBILE_PREVIEW});
      }
      await page.setViewportSize({width:1350,height:890});
    });
    await route("api");
    await page.locator("#catalog-title").getByText("Exposed APIs").waitFor();
    await click('.catalog-operation[data-method="POST"] summary');
    await click('.catalog-operation[open] [data-file="orders/api.py"]');
    await page.locator(".file-review mark").getByText(/@app.post/).waitFor();
    await click("#close");
    await click('[data-catalog-section="outbound"]');
    await page.locator(".catalog-operation summary").getByText("https://wms.example/release").waitFor();
    assert.equal(await page.locator('.catalog-operation summary').getByText("/v1/orders/cancel", {exact:true}).count(), 0);
    await page.locator('#catalog-filter [name=method]').selectOption("GET");
    await page.locator(".catalog-status").getByText("No matches", {exact:true}).waitFor();
    await click("[data-catalog-reset]");
    await click('[data-catalog-section="topics"]');
    const topic = page.locator(".catalog-operation").filter({hasText: "order.cancelled"});
    await topic.locator("summary").click();
    assert.deepEqual(await topic.locator(".catalog-evidence-role").allTextContents(), ["Publisher", "Consumer", "Consumer"]);
    await topic.locator('[data-file="warehouse/release.py"]').click();
    await page.locator(".file-review mark").getByText(/@broker.subscriber/).waitFor();
    await click("#close");
    if (process.env.API_PREVIEW) await page.screenshot({path: process.env.API_PREVIEW});
    await page.setViewportSize({width:390,height:840});
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    if (process.env.API_MOBILE_PREVIEW) await page.screenshot({path: process.env.API_MOBILE_PREVIEW});
    await page.locator('#catalog-filter [name=scope]').selectOption("@shipping");
    await page.locator(".catalog-count").getByText("1 source", {exact:true}).waitFor();
    await topic.locator("summary").click();
    assert.deepEqual(await topic.locator(".catalog-evidence [data-file]").allTextContents(), ["shipping/listener.py:1"]);
    await click("[data-catalog-reset]");
    await page.locator('#catalog-filter [name=role]').selectOption("Observed consumer");
    const observedTopic=page.locator(".catalog-operation").filter({hasText:"commerce/shipment.dispatched"});
    await observedTopic.locator("summary").click();
    assert.deepEqual(await observedTopic.locator(".catalog-evidence-role").allTextContents(), ["Observed consumer"]);
    await observedTopic.locator('[data-file="partners/rules.contextvoyage.jsonl"]').click();
    await page.locator(".file-review mark").filter({hasText:/observed_consume/}).waitFor();
    assert.doesNotMatch(await page.locator(".file-review mark").innerText(), /observed_publish/);
    await click("#close");
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    await page.setViewportSize({width:1350,height:890});
    await route("traces");
    await page.getByText(/Investigate a recorded request using imported telemetry/).waitFor();
    const trace = page.getByRole("button", {name: /Inspect trace/});
    await trace.press("Enter");
    const diagnosis = page.getByRole("heading", {name: "Trace investigation"});
    await diagnosis.waitFor();
    assert(await diagnosis.evaluate(el => document.activeElement === el));
    assert.equal(await trace.getAttribute("aria-pressed"), "true");
    await page.getByRole("heading", {name: "Likely failure"}).waitFor();
    await page.getByText("warehouse · timeout", {exact: true}).waitFor();
    assert.match(await page.locator(".trace-finding").innerText(), /What to check next\s+Compare caller deadlines/);
    await page.getByText("Caller unverified", {exact: true}).waitFor();
    await page.getByText("POST https://wms.example/release", {exact: true}).waitFor();
    const events = page.locator(".trace-events li");
    assert.match(await events.nth(1).innerText(), /HTTP 504/);
    assert.match(await events.nth(2).innerText(), /Log.*timeout/s);
    assert.match(await events.nth(3).innerText(), /Kubernetes warning.*Nearby context.*BackOff/s);
    const times = await events.locator("time").evaluateAll(items => items.map(item => item.dateTime));
    assert.deepEqual(times, [...times].sort());
    if (process.env.INCIDENT_PREVIEW) {
      await captureDashboard(process.env.INCIDENT_PREVIEW + "-desktop.png", await page.evaluate(() => document.body.scrollHeight));
    }
    await page.setViewportSize({width: 390, height: 840});
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    const uncertainCaller = page.getByText("Caller unverified", {exact: true});
    await uncertainCaller.scrollIntoViewIfNeeded();
    assert(await uncertainCaller.evaluate(el => {
      const rect = el.getBoundingClientRect();
      return rect.left >= 0 && rect.right <= innerWidth && rect.top >= 0 && rect.bottom <= innerHeight;
    }));
    if (process.env.INCIDENT_PREVIEW) {
      await page.screenshot({path: process.env.INCIDENT_PREVIEW + "-caller-mobile.png"});
      await captureDashboard(process.env.INCIDENT_PREVIEW + "-mobile.png", await page.evaluate(() => document.body.scrollHeight));
    }
    await page.setViewportSize({width: 1350, height: 890});
    await click('#results [data-file="warehouse/release.py"]');
    await page.locator(".file-review mark").getByText(/requests.post/).waitFor();
    await click("#close");
    await route("links");
    await click('#view [data-page="links"]');
    // The sample includes more edges than the graph's 20-link canvas.
    await page.fill("#filter input","order.cancelled");
    await click("#filter button");
    await click('[data-node="topic:order.cancelled"]');
    await click('[data-endpoint="node"]');
    await page.fill("#filter input", "wms.example");
    await click("#filter button");
    await click('[data-node="url:https://wms.example/release"]');
    await click('[data-endpoint="end"]');
    assert.equal(await page.inputValue("[name=node]"), "topic:order.cancelled");
    assert.equal(await page.inputValue("[name=end]"), "url:https://wms.example/release");
    await click("#path button");
    await page.waitForSelector("#pathResult details");
    assert.match(await page.locator("#pathResult").innerText(), /Weakest evidence on this path · [0-4]\/4/);
    await page.selectOption("#path select", "backward");
    assert.equal(await page.locator("#pathResult details").count(), 0);
    await route("tools");
    await page.waitForSelector("#copy");
    await route("home");
    await page.locator("header").getByRole("button", {name: /^Code search/}).waitFor();
    await page.keyboard.press("Control+Shift+F");
    const query = page.locator("#search textarea");
    await query.waitFor();
    assert(await query.evaluate(el => document.activeElement === el));
    await query.fill("CANCEL_ORDER");
    await page.locator("#search [name=whole_words]").check();
    await page.fill("#search [name=folder]", "orders");
    await page.fill("#search [name=masks]", "*.py,!test_*.py");
    await query.press("Enter");
    await page.locator("#results mark").getByText("cancel_order", {exact:true}).waitFor();
    assert.equal(await page.locator("#results .search-file").count(), 1);
    await page.locator("#search [name=match_case]").check();
    await click("#search button");
    await page.getByText("No matches in retained source for this scope.").waitFor();
    await page.locator("#search [name=match_case]").uncheck();
    await query.fill('async def cancel_order(order_id):');
    await query.press("Shift+Enter");
    await query.press("Space");
    assert.match(await query.inputValue(), /:\n $/);
    await query.fill('async def cancel_order(order_id):\n    await');
    await click("#search button");
    await page.locator("#results mark").getByText("await", {exact:true}).waitFor();
    await click("#results [data-file]");
    await page.locator(".file-review mark").getByText(/cancel_order/).waitFor();
    await click("#close");
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    await click('#results button[data-copy="orders/api.py:2"]');
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), "orders/api.py:2");
    await page.setViewportSize({width:390, height:840});
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    if (process.env.SEARCH_PREVIEW) await page.screenshot({path:process.env.SEARCH_PREVIEW + "-mobile.png", fullPage:true});
    await page.setViewportSize({width:1350, height:890});
    if (process.env.SEARCH_PREVIEW) await page.screenshot({path:process.env.SEARCH_PREVIEW + "-desktop.png"});
    const hasRe2 = execFileSync(python, ["-c", "import importlib.util; print(bool(importlib.util.find_spec('re2')))"], {cwd:root}).toString().trim() === "True";
    if (hasRe2) {
      await page.selectOption("#search [name=mode]", "regex");
      assert(await page.locator("#search [name=whole_words]").isDisabled());
      await query.fill("^async def cancel_.*");
      await click("#search button");
      await page.locator("#results mark").getByText(/async def cancel_order/).waitFor();
      await query.fill("[");
      await click("#search button");
      await page.locator("#error").getByText(/Invalid or unsupported RE2/).waitFor();
    } else {
      assert(await page.locator('#search option[value="regex"]').isDisabled());
      await page.locator("#search").getByText(/Install the regex extra/).waitFor();
    }
    await page.selectOption("#search [name=mode]", "keywords");
    assert(await page.locator("#search fieldset").isVisible());
    await page.selectOption("#search [name=language]", "Python");
    await page.check("#remember-search");
    await query.fill("release");
    await click("#search button");
    await page.locator("#results").getByRole("heading", {name:"Ranked results"}).waitFor();
    const recent = page.locator("#search [name=recent]");
    await recent.selectOption(await recent.locator("option").filter({hasText:"CANCEL_ORDER"}).last().getAttribute("value"));
    await page.locator("#results mark").getByText("cancel_order", {exact:true}).waitFor();
    await page.reload();
    await page.waitForSelector(".canvas");
    await route("search");
    await page.locator("#search [name=recent]").waitFor();
    assert(await page.isChecked("#remember-search"));
    await page.uncheck("#remember-search");
    assert.equal(await page.locator("#search [name=recent]").isVisible(),false);
    await route("repos");
    const workspace = path.join(home, "contextvoyage_testing");
    const repos = ["api", "batch", "consumer"];
    const gitRepo = (repo, ...args) => execFileSync("git", ["-C", path.join(workspace, repo),
      "-c", "user.name=Example", "-c", "user.email=example@example.org", "-c", "commit.gpgsign=false", ...args]);
    for (const repo of repos) {
      fs.mkdirSync(path.join(workspace, repo), { recursive: true });
      fs.writeFileSync(path.join(workspace, repo, "main.py"), "pass");
      gitRepo(repo, "init", "-q");
      gitRepo(repo, "add", "main.py");
      gitRepo(repo, "commit", "-qm", "Initial checkout");
    }
    const git = (...args) => gitRepo("api", ...args);
    git("worktree", "add", "-qb", "feature/orders", "../api-feature");
    fs.writeFileSync(path.join(workspace, "api", "main.py"), '@app.get("/order")\ndef order(): pass\n');
    git("commit", "-qam", "Add route");
    fs.cpSync(path.join(root, "example"), path.join(workspace, "examples"), { recursive: true });
    fs.writeFileSync(path.join(workspace, "examples", "package.json"),
      JSON.stringify({dependencies: {"@shop/sdk": "^2.1.0"}}));
    fs.writeFileSync(path.join(workspace, "examples", "orders", "package.json"),
      JSON.stringify({dependencies: {"@shop/sdk": "3.0.0"}}));
    // Exercise automatic process-pool parsing in a background dashboard job.
    for (let i = 0; i < 128; i++) {
      fs.writeFileSync(path.join(workspace, "examples", "fixture" + i + ".py"), "pass");
    }
    fs.writeFileSync(path.join(workspace, "examples", "long.py"),
      Array.from({length:30}, (_, i) => "def helper_" + i + "(): pass").join("\n"));
    const observed = {kind: "span", environment: "staging", service: "api", at: 1790000000100000000,
      trace: "b".repeat(32), span: "1".repeat(16), error: false};
    const incomplete = {...observed, trace: "c".repeat(32), parent: "2".repeat(16), error: true};
    fs.writeFileSync(path.join(workspace, "examples", "requests.incident.jsonl"),
      [observed, incomplete].map(row => JSON.stringify(row)).join("\n") + "\n");
    page.once("dialog", async dialog=>{
      assert.match(dialog.message(), /supported files/);
      await dialog.accept();
    });
    await page.fill("form input", workspace);
    await click("form button");
    await click("[data-refresh]");
    await page.waitForSelector("[data-refresh]:enabled");
    await page.waitForSelector(".canvas");
    await route("tools");
    const explore = page.getByRole("button", {name:"Copy Explore configuration"});
    const config = JSON.parse(await explore.getAttribute("data-copy")).mcpServers.contextvoyage;
    assert.equal(config.args.at(-1), "--explore");
    assert(config.args.includes("--workspace") && config.args.includes("--home"));
    assert(!config.args.includes("--db"));
    await page.setViewportSize({width:390,height:840});
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    await page.setViewportSize({width:1350,height:890});
    await route("traces");
    await page.getByRole("button", {name: new RegExp(observed.trace)}).click();
    await page.getByRole("heading", {name: "No failure recorded"}).waitFor();
    await page.getByRole("button", {name: new RegExp(incomplete.trace)}).click();
    await page.getByRole("heading", {name: "Diagnosis inconclusive"}).waitFor();
    await page.getByText("Some parent operations are missing from the trace.").waitFor();
    await route("search");
    await page.fill("#search textarea", "def helper_");
    await page.fill("#search [name=masks]", "long.py");
    await click("#search button");
    await page.getByText("25 matching lines in 1 file on this page").waitFor();
    await click('[data-search-page="next"]');
    await page.getByText("5 matching lines in 1 file on this page").waitFor();
    await page.locator('#results [data-file][data-line="26"]').waitFor();
    await click('[data-search-page="previous"]');
    await page.locator('#results [data-file][data-line="1"]').waitFor();
    await route("files");
    await page.fill("#files [name=query]", "long.py");
    await click("#files button");
    await click('.file-row[data-file="examples/long.py"]');
    for (const scheme of ["vscode","cursor"]) {
      const link = page.locator(`.file-review a[href^="${scheme}://file"]`).first();
      assert.match(await link.getAttribute("href"),/examples\/long\.py:1$/);
    }
    await click(".source-pages [data-line='25']");
    await page.locator(".file-review mark").getByText(/25 +def helper_24/).waitFor();
    await click(".source-pages [data-line='1']");
    await page.locator(".file-review mark").getByText(/1 +def helper_0/).waitFor();
    await click("[data-symbols]");
    await click('[data-offset="25"]');
    await page.waitForSelector('[data-offset="0"]');
    assert.equal(await page.locator('#view [data-file="examples/long.py"]').count(), 5);
    assert.equal(await page.locator('#view [data-file]').count(), 5);
    await route("health");
    await click('[data-section="changes"]');
    await page.getByText(/2 commits/).waitFor();
    await route("compare");
    await page.locator('#branches option[value="feature/orders"]').waitFor({state:"attached"});
    await page.fill("#compare [name=base]", "feature/orders");
    await click("#compare button");
    await page.locator("#compare button:enabled").waitFor();
    assert.equal(await page.locator("#error").textContent(), "");
    assert.match(await page.locator("#results").innerText(), /1 changed indexed file/);
    await click("#results [data-pinned]");
    await page.locator("dialog").getByText(/Commit /).waitFor();
    await click("#close");
    await click("#swap");
    assert.equal(await page.inputValue("#compare [name=head]"), "feature/orders");
    assert.equal(await page.innerText("#results"), "");
    await route("packages");
    await page.fill("#filter input", "sdk");
    await click("#filter button");
    const sdk = page.locator('[data-package="npm:@shop/sdk"]');
    await sdk.waitFor();
    for (const sample of [
      {lockfileVersion:3,packages:{"node_modules/@shop/sdk":{version:"3.0.1"}}},
      {bomFormat:"CycloneDX",components:[{name:"@shop/sdk",version:"3.0.1"}]},
      {id:"example",affected:[{package:{name:"@shop/sdk",ecosystem:"npm"}}]},
    ]) {
      await page.setInputFiles("#compare-inventory",{name:"sample.json",mimeType:"application/json",
        buffer:Buffer.from(JSON.stringify(sample))});
      await page.locator('[data-dependency="@shop/sdk"]').waitFor();
    }
    await page.selectOption("#filter [name=status]","multiple");
    await click("#filter button");
    await sdk.waitFor();
    assert.deepEqual(await sdk.locator(".badge").allTextContents(), ["3.0.0", "^2.1.0"]);
    await page.setViewportSize({width: 390, height: 840});
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    await page.setViewportSize({width: 1350, height: 890});
    await click('[data-package="npm:@shop/sdk"]');
    await page.getByText("^2.1.0", {exact:true}).first().waitFor();
    await click('[data-file="examples/package.json"]');
    await page.locator(".file-review h2").getByText("examples/package.json").waitFor();
    await click("#close");
    await click("[data-list]");
    await sdk.waitFor();
    assert.equal(await page.inputValue("#filter input"), "sdk");
    await route("freshness");
    await page.getByText("3 repositories", {exact:true}).waitFor();
    await page.getByText("Snapshot only", {exact:true}).waitFor();
    await route("repos");
    await page.locator('[data-repo="api"]:enabled').waitFor();
    assert.deepEqual(await page.locator(".checkouts b").allTextContents(), repos);
    fs.writeFileSync(path.join(workspace, "api", "extra.py"), "pass");
    fs.writeFileSync(path.join(workspace, "batch", "extra.py"), "pass");
    await click('[data-repo="api"]');
    await page.locator(".checkouts").getByText(/2 files/).waitFor();
    assert.equal(await page.locator(".checkouts").getByText(/1 file/).count(), 2);
    await click("[data-refresh]:not([data-repo])");
    await page.locator(".checkouts").getByText(/2 files/).nth(1).waitFor();
    await page.locator(".worktrees").getByText(/feature\/orders/).waitFor();
    page.once("dialog", dialog => dialog.accept());
    await click('[data-tree="api-feature"]');
    await page.locator('[data-repo="api-feature"]:enabled').waitFor();
    assert.equal(await page.locator('[data-tree="api"]').count(), 1);
    assert.deepEqual(await page.locator(".checkouts b").allTextContents(), repos);
    fs.mkdirSync(path.join(workspace, "api-feature", "tests"));
    fs.writeFileSync(path.join(workspace, "api-feature", "main.py"),
      '@app.get("/active-api")\ndef order(): pass\n');
    fs.writeFileSync(path.join(workspace, "api-feature", "tests", "test_probe.py"),
      '@app.get("/test-only")\ndef probe(): pass\n');
    await click('[data-repo="api-feature"]');
    await page.locator('[data-repo="api-feature"]:enabled').waitFor();
    const active = path.join(workspace, "api-feature");
    execFileSync("git", ["-C", active, "add", "main.py"]);
    fs.appendFileSync(path.join(active, "main.py"), "# unstaged\n");
    fs.writeFileSync(path.join(active, "new file.py"), "pass\n");
    await route("files");
    await click('#view [data-page="files"]');
    await page.selectOption("#files [name=status]","changed");
    await click("#files button");
    await page.locator('.file-row[data-file="api-feature/main.py"]').waitFor();
    assert.equal(await page.locator('.file-row[data-file="api-feature/new file.py"]').count(),0);
    await route("review");
    await page.getByRole("heading", {name:"Local Changes", exact:true}).waitFor();
    const file = page.getByRole("checkbox", {name:/api-feature\/main.py.*Staged.*Unstaged/s});
    const untracked = page.getByRole("checkbox", {name:/api-feature\/new file.py.*Untracked.*Outside the current index/s});
    await file.check();
    await page.selectOption("#review-mode","compare");
    await buildDraft();
    await page.locator("#team-review-output").getByText("Before",{exact:true}).waitFor();
    await page.selectOption("#review-mode","");
    assert.equal(await page.locator('#review-git-files input[value^="api/"]').count(), 0);
    assert.equal(await page.locator("#review-paths").isVisible(), false);
    await untracked.check();
    await page.locator("#review-selection").getByText("2 files selected").waitFor();
    await click("#reloadChanges");
    await page.locator("#reloadChanges:enabled").waitFor();
    assert.equal(await file.isChecked(), true);
    assert.equal(await untracked.isChecked(), true);
    await page.setViewportSize({width:390, height:840});
    assert(await page.evaluate(() => document.body.scrollWidth <= document.body.clientWidth + 1));
    assert.ok((await file.boundingBox()).width < 24);
    if (process.env.REVIEW_SHOTS) await page.screenshot({path:"/tmp/contextvoyage-local-changes-mobile.png"});
    await page.setViewportSize({width:1350, height:890});
    if (process.env.REVIEW_SHOTS) await page.screenshot({path:"/tmp/contextvoyage-local-changes-desktop.png"});
    await buildDraft();
    await page.locator(".review-coverage").getByText("api-feature/new file.py", {exact:true}).waitFor();
    await click("#fixReviewPaths");
    assert.equal(await untracked.evaluate(box => box === document.activeElement), true);
    await untracked.uncheck();
    await page.locator("#previousReview").getByText(/File selection changed/).waitFor();
    await buildDraft();
    await page.locator(".review-coverage").getByText("modified", {exact:true}).waitFor();
    assert.match(await page.inputValue("#markdown"), /WARNING · modified/);
    assert.match(await page.innerText(".review-guidance"), /contextvoyage review --explain/);
    await page.check("#snapshot-details");
    await click("#refresh-review");
    await page.locator("#refresh-review").waitFor({state:"detached"});
    assert.match(await page.inputValue("#markdown"), /feature\/orders/);
    assert.doesNotMatch(await page.inputValue("#markdown"), /WARNING · modified/);
    fs.writeFileSync(path.join(active, "main.py"), "def order(): pass\n");
    await buildDraft();
    await click("#refresh-review");
    await page.locator(".previous-contracts").getByText(/GET \/active-api/).waitFor();
    assert.match(await page.inputValue("#markdown"), /Previously indexed contracts/);
    assert.equal(await page.locator(".draft-choices label").filter({hasText:"GET /active-api"}).count(), 0);
    fs.writeFileSync(path.join(active, "main.py"), '@app.get("/active-api")\ndef order(): pass\n');
    await buildDraft();
    await click("#refresh-review");
    await page.locator(".previous-contracts").waitFor({state:"detached"});
    await route("api");
    await page.locator('#catalog-filter [name=scope]').selectOption({label: "api"});
    await page.locator(".catalog-operation summary").getByText("/active-api", {exact:true}).waitFor();
    assert.equal(await page.locator(".catalog-operation").count(), 1);
    assert.equal(await page.locator('#catalog-filter [name=scope]').inputValue(), "@api-feature");
    await page.getByLabel("Include test code").check();
    await page.locator(".catalog-operation summary").getByText("/test-only", {exact:true}).waitFor();
    await page.locator('.catalog-operation summary').filter({hasText:"/test-only"}).click();
    await page.locator(".catalog-operation[open] .badge").getByText("Test", {exact:true}).waitFor();
    await route("repos");
    await page.setViewportSize({ width: 390, height: 840 });
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    page.on("dialog", (d) => d.accept());
    await click(".keep-index summary");
    await click("[data-remove]");
    await page.waitForSelector(".canvas");
    await page.setViewportSize({ width: 390, height: 840 });
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    // Real Git change, saved baseline and offline Markdown must name both former subscribers.
    const store = path.join(home, "commerce-review");
    execFileSync(python, ["-m", "contextvoyage", "sample", store], {cwd:root});
    const ordersApi = path.join(store,"orders/api.py");
    const schemaFile = path.join(store,"orders/cart.proto");
    const schemaText = "message Cart { string id = 1; }\nservice Store { rpc Read(Cart) returns (Cart); }\n";
    const ddlFile = path.join(store,"orders/schema.sql");
    const ddlText = "CREATE TABLE sales.orders (id bigint, total_amount decimal(12,2));\n";
    fs.writeFileSync(ddlFile,ddlText);
    fs.writeFileSync(path.join(store,"orders/OrderMapper.xml"), `<mapper namespace="OrderMapper">
      <select id="read">SELECT total_amount FROM sales.orders</select>
      <select id="export">SELECT * FROM sales.orders</select>
    </mapper>`);
    fs.writeFileSync(schemaFile, schemaText);
    const contracts = ["cart.proto","schema.sql","OrderMapper.xml"];
    execFileSync("git",["-C",path.join(store,"orders"),"add",...contracts]);
    fs.writeFileSync(ordersApi,fs.readFileSync(ordersApi,"utf8").replace('{"order_id": order_id}', '{"order_id": order_id, "parcel": {"zone": "west", "weight": 1}}'));
    execFileSync("git",["-C",path.join(store,"orders"),"-c","user.name=Example","-c","user.email=demo@example.org","-c","commit.gpgsign=false","commit","-qm","Include parcel details and database mappings","--","api.py",...contracts]);
    await route("repos");
    await page.fill("#add input", store);
    await click("#add button");
    await page.waitForSelector("[data-refresh]:enabled");
    await route("home");
    await page.locator(".workspace-coverage").getByText("Selected repositories (4)").waitFor();
    assert.match(await page.innerText(".workspace-coverage"), /Wider coverage unknown/);
    await route("review");
    await click("#review-policy summary");
    await page.fill("#review-capability","capability:partial order cancellation");
    await page.fill("#review-conditions","paid, before_dispatch");
    await buildDraft();
    await page.getByText(/Enter a business requirement to check/).waitFor();
    await page.fill("#review-requirement","Can a paid order be partially cancelled?");
    await click("#review-extra-paths summary");
    await page.fill("#review-paths","orders/api.py");
    await page.selectOption("#review-mode","before");
    await buildDraft();
    await page.locator(".proposal-review").getByText(/Partner policy · blocked/).waitFor();
    await page.locator(".proposal-review").getByText(/No matching rule/).waitFor();
    await click(".proposal-review summary");
    await page.locator(".proposal-review").getByText(/Fictional warehouse policy 42/).waitFor();
    assert.match(await page.inputValue("#markdown"), /Fictional warehouse policy 42/);
    await page.fill("#review-conditions","paid");
    await page.locator("#previousReview").getByText(/selection changed/).waitFor();
    await page.selectOption("#review-mode","");
    await buildDraft();
    await page.locator(".proposal-review").getByText(/Missing conditions/).waitFor();
    await click(".proposal-review summary");
    await click(".proposal-review [data-file]");
    await page.locator(".file-review mark").getByText(/Fictional warehouse policy 42/).waitFor();
    await click("#close");
    await route("home");
    const publisher = path.join(store,"orders/api.py");
    const originalPublisher = fs.readFileSync(publisher,"utf8");
    fs.writeFileSync(publisher, originalPublisher.split("    await")[0] + "    pass\n");
    await route("review");
    await page.locator('#review-git-files input[value="orders/api.py"]').check();
    await page.selectOption("#review-mode","compare");
    const removedPublisher = fs.readFileSync(publisher,"utf8");
    fs.writeFileSync(publisher, originalPublisher.replace('"order_id":','"id":').replace('"zone":','"region":').replace('"weight": 1','"weight": "1"'));
    const listener = path.join(store,"shipping/listener.py");
    const originalListener = fs.readFileSync(listener,"utf8");
    fs.writeFileSync(listener, originalListener.replace("json=event",'json={"id": event["order_id"]}'));
    await click("#review-extra-paths summary");
    await page.fill("#review-paths","shipping/listener.py");
    await buildDraft();
    await page.locator("#team-review-output").getByText("Removed keys · order_id").waitFor();
    await page.locator("#team-review-output").getByText("Added keys · id").waitFor();
    await page.locator("#team-review-output").getByText("Removed nested fields · parcel.zone").waitFor();
    await page.locator("#team-review-output").getByText("Literal type · parcel.weight · number → string").waitFor();
    assert.match(await page.inputValue("#markdown"), /parcel.region/);
    assert.match(await page.inputValue("#markdown"), /Payload compatibility unverified/);
    assert.match(await page.innerText("#team-review-output"), /Possible read of order_id/);
    assert.match(await page.inputValue("#markdown"), /shipping\/listener.py:3/);
    fs.writeFileSync(listener,originalListener);
    fs.writeFileSync(schemaFile,schemaText.replace("id = 1","id = 7").replace("Read(Cart)","Read(stream Cart)"));
    await page.fill("#review-paths","orders/cart.proto");
    await buildDraft();
    await page.locator("#team-review-output .notice").filter({hasText:"Cart.id"}).getByText(/1 → 7/).first().waitFor();
    assert.match(await page.innerText("#team-review-output"),/stream Cart -> Cart/);
    assert.match(await page.inputValue("#markdown"), /both Protobuf field numbers/);
    fs.writeFileSync(schemaFile,schemaText);
    fs.writeFileSync(ddlFile,ddlText.replace("decimal(12,2)","bigint"));
    await page.fill("#review-paths","orders/schema.sql");
    await buildDraft();
    const migration = page.locator("#team-review-output .notice").filter({hasText:"total_amount"});
    await migration.getByText(/decimal\(12,2\) → bigint/).first().waitFor();
    assert.match(await migration.first().innerText(),/Named reference · reads column/);
    assert.match(await migration.first().innerText(),/Possible use · reads all columns/);
    assert.match(await page.inputValue("#markdown"),/orders\/OrderMapper.xml:2/);
    assert.match(await page.inputValue("#markdown"),/orders\/OrderMapper.xml:3/);
    fs.writeFileSync(ddlFile,ddlText);
    await page.fill("#review-paths","");
    await click("#review-extra-paths summary");
    fs.writeFileSync(publisher, originalPublisher.replace('topic="order.cancelled"','topic=get_topic()'));
    await buildDraft();
    await page.locator("#team-review-output").getByText(/A dynamic event topic/).waitFor();
    assert.doesNotMatch(await page.innerText("#team-review-output"), /Previous only|0 current consumers/);
    fs.writeFileSync(publisher, "def broken(:\n");
    await buildDraft();
    await page.locator(".consumer-counts").getByText("Current consumers unavailable").waitFor();
    assert.equal(await page.locator(".consumer-row").count(),2);
    assert.doesNotMatch(await page.innerText("#team-review-output"), /Previous only|0 current consumers/);
    fs.writeFileSync(publisher, removedPublisher);
    await checkPublishedCallers(page,store,buildDraft);
    await buildDraft();
    const countLine = "2 previous consumers · 0 current consumers";
    async function checkDraft() {
      await page.getByRole("button", {name:"Build review draft",exact:true}).and(page.locator(":enabled")).waitFor();
      await page.locator(".consumer-counts strong").getByText(countLine,{exact:true}).waitFor();
      await page.locator(".consumer-counts").getByText("Visible index only", {exact:true}).waitFor();
      assert.equal(await page.locator(".consumer-row").count(),2);
      assert.match(await page.innerText("#team-review-output .workspace-coverage"), /orders, partners, shipping, warehouse/);
      const text = await page.innerText("#team-review-output");
      assert.match(text, /Traversal of the .* is (complete|partial)\. No full working-tree scan\. New callers may be missing\./);
      assert.match(text, /Last refresh · \d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC/);
      await audit(page, "dashboard-consumer-review");
      const output = (await download("#saveReview")).toString();
      for (const item of [countLine, "shipping/listener.py:1", "warehouse/release.py:1", "shop/shipping",
        "shop/warehouse", "orders/tests/test_cancel.py", "Policy not checked"]) {
        assert(text.includes(item), item);
        assert(output.includes(item), item);
      }
      assert.doesNotMatch(text, /No other services found/);
      await click("#openReviewDraft");
      await click("#keep-draft");
      await page.locator("#save-state").getByText("Saved in this browser.").waitFor();
    }
    await checkDraft();
    await click('.consumer-row [data-file="shipping/listener.py"]');
    await page.locator(".file-review mark").getByText(/@broker.subscriber/).waitFor();
    await click("#close");
    await page.selectOption("#review-mode","");
    await buildDraft();
    await click("#refresh-review");
    await page.locator("#refresh-review").waitFor({state:"detached"});
    await checkDraft();
    await click("#history > summary");
    await click("#diff-history");
    await page.locator("#history-diff").getByText(/Consumer counts · 0 added · 0 removed/).waitFor();
    assert.match(await page.textContent("#history-diff"), /shop\/warehouse/);
    await click("#history > summary");
    await click("#team-markdown > summary");
    for (const width of [1350, 390]) {
      await page.setViewportSize({width,height:width===1350 ? 1090 : 890});
      await page.locator("#team-review-output").evaluate(el=>el.scrollIntoView());
      assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
      if (width===1350) {
        const bottom=await page.locator(".consumer-row").last().evaluate(el=>el.getBoundingClientRect().bottom);
        assert(bottom<=page.viewportSize().height, "Show both former subscribers in the review screenshot");
      }
      if (process.env.CONSUMER_PREVIEW) await page.screenshot({path:
        width===1350 ? process.env.CONSUMER_PREVIEW : path.join(os.tmpdir(),"contextvoyage-consumers-mobile.png")});
    }
    await click("#history > summary");
    await click("#history > details:first-of-type > summary");
    await click("[data-restore-review='0']");
    assert((await download("#saveReview")).toString().includes(countLine));
    // A configured inventory must survive a local deletion without changing the team file.
    const inventory = path.join(home, "commerce-team.json");
    const declared = {repositories:["orders","shipping","warehouse"],hosts:{"shipping.example":"shipping"}};
    fs.writeFileSync(inventory,JSON.stringify(declared));
    execFileSync(python, ["-m","contextvoyage","init",store,"--team-config",inventory,"--home",home,
      "--yes","--client","none","--parsers","skip"],{cwd:root});
    await route("repos");
    await click(".current-workspace [data-omit=shipping]");
    const scopeEditor = page.locator("#workspace-editor");
    await scopeEditor.getByText(/Outside this index but listed in your team configuration · shipping/).waitFor();
    await scopeEditor.getByText(/Host aliases removed from this index · shipping.example/).waitFor();
    await scopeEditor.getByRole("button",{name:"Remove & reindex"}).click();
    await page.locator("#jobs .job").waitFor({state:"detached"});
    await page.locator(".current-workspace [data-omit=shipping]").waitFor({state:"detached"});
    await route("home");
    await page.locator(".workspace-coverage").getByText(/Configured checkouts outside this index · shipping/).waitFor();
    assert.deepEqual(JSON.parse(fs.readFileSync(inventory,"utf8")),declared);
    assert(fs.existsSync(path.join(store,"shipping","listener.py")));
    // One Spring checkout. Name discovery works even in CI without optional grammars.
    await route("repos");
    const spring = path.join(home, "spring-shop");
    const java = path.join(spring, "src/test/java/shop");
    fs.mkdirSync(java, {recursive:true});
    execFileSync("git", ["-C", spring, "init", "-q"]);
    fs.writeFileSync(path.join(java, "OrderServiceIT.java"),
      "class OrderServiceIT {\n  @Test void placesOrder() {}\n}");
    fs.writeFileSync(path.join(java, "TestConfig.java"), "class TestConfig {}");
    await page.fill("#add input", spring);
    await click("#add button");
    await page.locator("#project option:checked").filter({hasText:"spring-shop"}).waitFor({state:"attached"});
    await page.waitForSelector("[data-refresh]:enabled");
    await route("traces");
    await page.getByRole("heading", {name: "No request traces in this workspace"}).waitFor();
    await page.getByText(/add normalized .incident.jsonl telemetry/).waitFor();
    await route("health");
    await click('[data-status="test_support"]');
    await page.waitForSelector('.file-row[data-file$="TestConfig.java"]');
    assert.equal(await page.locator(".file-row").count(), 1);
    await page.selectOption("#files [name=status]", "tests");
    await click("#files button");
    await click('.file-row[data-file$="OrderServiceIT.java"]');
    await page.locator(".test-details .test-file").waitFor();
    if (execFileSync(process.env.PYTHON || "python3", ["-c",
      "import importlib.util as u; print(int(all(u.find_spec(m) for m in ('tree_sitter','tree_sitter_java'))))"
    ]).toString().trim() === "1") {
      await page.locator(".test-details").getByText("placesOrder() · line 2").click();
      await page.locator(".file-review pre").first().getByText(/2 +@Test void placesOrder/).waitFor();
    }
    assert(await page.evaluate(() => document.querySelector("dialog").scrollWidth <= document.querySelector("dialog").clientWidth));
    assert.deepEqual(errors, []);
    await require("./check-compiled.cjs")(browser);
    await require("./check-directory.cjs")(browser);
    await require("./check-organization.cjs")(browser);
    await require("./check-setup.cjs")(browser);
    console.log("Dashboard browser checks passed");
  } finally {
    if (browser) await browser.close();
    proc.kill();
    await exit;
    fs.rmSync(home, { recursive: true, force: true });
  }
}
check().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
