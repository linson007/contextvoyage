const { chromium, firefox, webkit } = require("playwright-core"),
  fs = require("node:fs"),
  assert = require("node:assert/strict");
(async () => {
  const base = process.argv[2] || "http://127.0.0.1:8000/";
  const engine = process.env.SITE_BROWSER || "chrome";
  assert.ok(["chrome","webkit","firefox"].includes(engine), "Choose chrome, webkit or firefox");
  // Keep scripted navigation below WebKit's 100 history updates per 10 seconds.
  const browser = engine === "webkit" ? await webkit.launch({headless:true, slowMo:110}) :
    engine === "firefox" ? await firefox.launch({headless:true}) :
    await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage();
    const problems = [];
    page.on("pageerror", (e) => problems.push([page.url(), e.message.slice(0, 160)]));
    page.on("request", r => {
      if (new URL(r.url()).pathname.endsWith("/api") || r.method() !== "GET") problems.push(["unexpected API call", r.url()]);
    });
    page.on("response", (r) => {
      if (r.status() >= 400) problems.push([r.status(), r.url()]);
    });
    const pages = fs.readdirSync(__dirname + "/dist").filter((x) => x.endsWith(".html"));
    assert.doesNotMatch(fs.readFileSync(__dirname + "/dist/commerce.js", "utf8"), /"(?:mcp|explore_mcp)"\s*:/,
      "The public sample must exclude local MCP launch settings");
    const unlisted = "sourcegraphcomparision.html";
    assert.ok(pages.includes(unlisted));
    assert.ok(!fs.readFileSync(__dirname + "/dist/search.js", "utf8").includes(unlisted));
    let diagrams = 0;
    for (let file of pages) {
      await page.setViewportSize({ width: 1350, height: 875 });
      await page.goto(base + file);
      await page.evaluate(() => document.fonts.ready);
      assert.equal(await page.locator(`a[href*="${unlisted}"]`).count(), 0, file);
      if (file === unlisted) {
        assert.equal(await page.locator('meta[name="robots"]').getAttribute("content"), "noindex");
        assert.equal(await page.innerText("h1"), "ContextVoyage vs Sourcegraph");
      }
      if (file.startsWith("commerce")) {
        assert.equal(await page.locator('meta[name="robots"]').getAttribute("content"), "noindex");
        const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute("content");
        assert.match(policy, /connect-src 'none'/);
        if (file === "commerce-portal.html") assert.match(policy, /form-action 'none'/);
      } else {
        assert.deepEqual(await page.locator("#primary a").allTextContents(),
          ["Docs", "Live demo", "Architecture", "Deployments"], file);
        const canonical = file === "index.html" ? "" : file;
        assert.equal(await page.locator('link[rel="canonical"]').getAttribute("href"),
          "https://linson007.github.io/contextvoyage/" + canonical);
        const description = await page.locator('meta[name="description"]').getAttribute("content");
        assert.ok(description.length > 40, file);
        assert.doesNotMatch(description, /documentation for developers and coding agents/);
        assert.equal(await page.locator('article a[href*="/contextvoyage/blob/main/benchmarks/"]').count(), 0, file);
        assert.equal(await page.locator('meta[property="og:description"]').getAttribute("content"), description);
        assert.equal(await page.locator('meta[name="twitter:title"]').getAttribute("content"),
          await page.locator('meta[property="og:title"]').getAttribute("content"));
      }
      if (await page.locator(".diagram").count()) {
        await page
          .waitForFunction(
            () => [...document.querySelectorAll(".diagram")].every((el) => el.querySelector("svg")),
            null,
            { timeout: 15000 },
          )
          .catch(() => problems.push([file, "diagram"]));
        diagrams += await page.locator(".diagram svg").count();
        const invalid = await page
          .locator(".diagram")
          .evaluateAll((items) =>
            items.some((el) => el.innerText.includes("Syntax error") || !el.querySelector("svg g") ||
              !el.querySelector("svg > title")?.textContent.trim() ||
              !el.querySelector("svg > desc")?.textContent.trim()),
          );
        if (invalid) problems.push([file, "missing nodes or accessible diagram description"]);
      }
      for (const width of [1350, 930, 380, 320]) {
        await page.setViewportSize({ width, height: 800 });
        const errors = await page.evaluate(() => {
          let errors = [];
          if (document.documentElement.scrollWidth > window.innerWidth + 1)
            errors.push("overflow " + document.documentElement.scrollWidth);
          if (document.querySelectorAll("h1").length !== 1) errors.push("h1");
          if ([...document.images].some((img) => !img.naturalWidth)) errors.push("image");
          if (
            [...document.querySelectorAll('a[href^="#"]')].some(
              (a) => !document.getElementById(a.hash.slice(1)),
            )
          )
            errors.push("anchor");
          return errors;
        });
        if (errors.length) problems.push([file, width, errors]);
      }
    }
    const sitemap = await page.request.get(base + "sitemap.xml");
    assert.ok(sitemap.ok());
    assert.match(await sitemap.text(), /\/products\.html<\/loc>/);
    for (const guide of ["vscode", "setup", "regressions", "deployments"]) {
      assert.ok((await sitemap.text()).includes("/" + guide + ".html</loc>"));
    }
    assert.doesNotMatch(await sitemap.text(), /commerce[-.]|\/teams\.html/);
    assert.ok(!(await sitemap.text()).includes(unlisted));
    assert.ok(!pages.includes("teams.html"));
    const robots = await page.request.get(base + "robots.txt");
    assert.match(await robots.text(), /^Sitemap: https:\/\/linson007\.github\.io\/contextvoyage\/sitemap\.xml$/m);
    await page.goto(base + "changelog.html");
    const archived = await page.locator(".chapter h2").first().getAttribute("id");
    await page.goto(base + "changelog.html#" + archived);
    await page.locator("#" + archived).waitFor();
    await page.goto(base + "docs.html");
    assert.deepEqual(await page.locator("#contextvoyage > ul:first-of-type a").allTextContents(),
      ["Try the sample", "Use my repositories", "Connect my agent"]);
    assert.deepEqual(await page.locator("#quick-start + p + ul a").allTextContents(),
      ["Find code", "Trace dependencies", "Review changes", "Investigate incidents"]);
    for (const width of [1350, 390]) {
      await page.setViewportSize({width, height: 820});
      await page.goto(base + "docs.html");
      await page.evaluate(() => window.workflowNavigation = true);
      for (const [label, id] of [["Find code", "find-code"], ["Trace dependencies", "map-dependencies-across-repositories"], ["Plan a change", "plan-a-change-from-a-ticket"]]) {
        if (width === 390) await page.locator(".sidebar button").click();
        await page.locator("#directory").getByText(label, {exact:true}).click();
        await page.waitForURL("**/docs.html#" + id);
        await page.locator(".guide-workflows details[open] > summary > #" + id).waitFor();
        assert.ok(await page.evaluate(() => window.workflowNavigation), label);
        await page.waitForFunction(() => {
          const heading = document.querySelector(location.hash).getBoundingClientRect();
          const header = document.querySelector("header").getBoundingClientRect();
          return heading.top >= header.bottom && heading.bottom < innerHeight / 3;
        }, null, {timeout:3000});
        assert.equal(await page.locator("#directory a[aria-current]").textContent(), label);
        assert.equal(await page.locator(".guide-workflows details[open]").count(), 1);
        assert.equal(await page.locator("#directory.open").count(), 0);
      }
      await page.goBack();
      await page.locator(".guide-workflows details[open] #map-dependencies-across-repositories").waitFor();
      assert.equal(await page.locator("#directory a[aria-current]").textContent(), "Trace dependencies");
    }
    await page.setViewportSize({width:1350, height:820});
    await page.goto(base + "docs.html");
    await page.getByRole("link", {name:"Use my repositories", exact:true}).click();
    await page.getByText("Install ContextVoyage from PyPI", {exact:false}).first().waitFor();
    await page.getByRole("link", {name:"Connect my agent", exact:true}).click();
    await page.waitForURL("**/setup.html#choose-a-profile");
    const skill = page.locator(".agent-choices details").filter({hasText:"CLI + Skills"});
    await skill.locator("summary").click();
    assert.match(await skill.locator("pre code").innerText(), /--skill/);
    assert.ok(await skill.locator(".copy").isVisible());
    let explorePrompt;
    for (const [name, flag, tool] of [["Explore","use --explore","contextvoyage_explore"],
      ["Review","use --review-tools","get_evidence"],
      ["Compact","use --compact","locate_code"], ["Full","omit all profile flags","references"]]) {
      const card = page.locator(".agent-choices details").filter({hasText:name + " ·"});
      await card.locator("summary").click();
      assert.ok((await card.locator("pre code").innerText()).includes(flag));
      assert.ok((await card.locator("p").innerText()).includes(tool));
      if (name === "Explore") {
        explorePrompt = await card.locator("pre code").textContent();
        assert.match(explorePrompt, /Preserve existing entries/);
        assert.match(await card.locator("summary").innerText(), /Explore · 1 tool$/);
        assert.doesNotMatch(await card.innerText(), /index_status/);
      }
      assert.ok(await card.locator(".copy").isVisible());
    }
    await page.goto(base + "docs.html#what-the-five-repository-demo-measured");
    await page.locator("#what-the-five-repository-demo-measured").waitFor();
    await page.goto(base);
    if (process.env.DEMO_SHOTS) {
      const previous = page.viewportSize();
      for (const width of [1350, 390, 320]) {
        await page.setViewportSize({width, height:850});
        await page.locator(".hero").screenshot({path:`/tmp/contextvoyage-hero-${width}.png`});
      }
      await page.setViewportSize(previous);
    }
    assert.equal(await page.innerText(".hero h1"), "A context engine for your codebase.");
    assert.match(await page.innerText(".change-example"),/Shipping and Warehouse.*one former subscriber/s);
    assert.equal(await page.locator(".change-example a").getAttribute("href"), "playground.html#event");
    assert.match(await page.innerText(".pitch p"), /coding agent/);
    assert.equal(await page.locator('video, a[href*="how-it-works.html"], a[href*="tour.mp4"]').count(), 0);
    assert.deepEqual(await page.locator(".hero .actions a").evaluateAll(links =>
      links.map(a => [a.className, a.textContent.trim(), a.getAttribute("href")])), [
        ["cta", "Try the agent demo", "playground.html"],
        ["secondary", "Get started", "docs.html#quick-start"],
      ]);
    assert.deepEqual(await page.locator(".workflows a").evaluateAll(links => links.map(a => a.getAttribute("href"))),
      ["caller", "subscribers", "event", "timeout"].map(id => "playground.html#" + id));
    assert.equal(await page.locator("#setup pre code").textContent(), explorePrompt);
    assert.ok(explorePrompt.includes("https://linson007.github.io/contextvoyage/setup.md"));
    assert.ok(fs.readFileSync(__dirname + "/../README.md", "utf8").includes(explorePrompt));
    assert.equal(await page.locator("#setup .terminalbar").textContent(), "Agent setup · Explore");
    const exploreLink = page.locator('#setup a[href="agent-context.html"]');
    assert.ok(await exploreLink.isVisible());
    assert.equal(await exploreLink.textContent(), "contextvoyage_explore");
    await exploreLink.click();
    await page.waitForURL("**/agent-context.html");
    await page.goto(base);
    await page.locator(".engine-link").click();
    await page.waitForURL("**/system.html");
    await page.locator(".context-stack").waitFor();
    assert.match(await page.innerText(".stack-agents"), /contextvoyage_explore/);
    await page.locator('article a[href="agent-context.html"]').first().click();
    await page.waitForURL("**/agent-context.html");
    await page.goto(base);
    assert.equal(await page.locator(".hero .network, .hero [data-phase]").count(), 0);
    await page.locator(".hero .secondary").click();
    await page.waitForURL("**/docs.html#quick-start");
    await page.locator("#quick-start").waitFor();
    // The standalone walkthrough and its original chapter links still work.
    await page.goto(base + "how-it-works.html#ask-an-agent");
    await page.locator("#ask-an-agent .caller-example").waitFor();
    const video = page.locator(".tour video");
    assert.ok((await sitemap.text()).includes("/how-it-works.html</loc>"));
    const tourLinks = ["system.html", "context.html#retrieve-method-context", "dashboard.html?view=connections",
      "dashboard.html?view=review", "dashboard.html?view=traces", "agent-context.html#connect-a-client"];
    assert.deepEqual(await page.locator("#steps section > a:not(.replay-link)").evaluateAll(links => links.map(a => a.getAttribute("href"))), tourLinks);
    assert.equal(await page.locator(".chapters button").count(), tourLinks.length);
    assert.deepEqual(await page.locator("#steps .replay-link").evaluateAll(links => links.map(a => a.getAttribute("href"))),
      ["index","route","subscribers","event","timeout","caller","column","batch","rename"].map(id => "playground.html#" + id));
    assert.match(await page.innerText("#steps"), /HTTP 504/);
    assert.match(await page.innerText("#steps"), /shipping\/listener.py:1/);
    assert.match(await page.innerText("#steps"), /warehouse\/release.py:1/);
    const warehouse = page.getByRole("checkbox", {name: "Include Warehouse in the index"});
    await warehouse.uncheck();
    assert.match(await page.innerText(".scope-demo"), /1 visible subscriber/);
    assert.doesNotMatch(await page.innerText(".scope-demo"), /warehouse\/release.py/);
    await warehouse.check();
    assert.match(await page.innerText(".scope-demo"), /2 visible subscribers/);
    assert.match(await page.innerText(".scope-demo"), /warehouse\/release.py:1/);
    const commit = (await page.locator("footer .rev").getAttribute("href")).split("/").at(-1);
    const sources = await page.locator("#steps small a").evaluateAll(links => links.map(a => a.href));
    assert.equal(sources.length, 8);
    assert.ok(sources.some(href => href.includes("/contextvoyage/agent_context.py#L")));
    for (const href of sources) {
      assert.ok(href.includes("/blob/" + commit + "/contextvoyage/"));
      assert.match(href, /\.py#L[1-9]\d*$/);
    }
    for (const [id, name, args] of [
      ["review-request", "review_change", {paths:["orders/api.py"]}],
      ["explore-request", "contextvoyage_explore", {query:"Who calls cancel_order?"}],
    ]) {
      await page.locator("#" + id + " summary").click();
      const request = JSON.parse(await page.locator("#" + id + " pre code").textContent());
      assert.equal(request.method, "tools/call");
      assert.deepEqual(request.params, {name, arguments:args});
    }
    assert.equal(await page.locator(".caller-example figcaption").textContent(), "Who calls cancel_order?");
    assert.deepEqual(await page.locator(".caller-example code").allTextContents(),
      ["orders/tests/test_cancel.py:4", 'await cancel_order("123")']);
    const citedLine = new URL(await page.locator(".caller-example a").getAttribute("href"));
    assert.equal(citedLine.pathname, `/linson007/contextvoyage/blob/${commit}/contextvoyage/web.py`);
    const sampleLines = fs.readFileSync(__dirname + "/../contextvoyage/web.py", "utf8").split("\n");
    assert.equal(sampleLines[Number(citedLine.hash.slice(2)) - 1].trim(), 'await cancel_order("123")');
    assert.match(await page.innerText("#run-locally ~ pre"), /contextvoyage explore 'Who calls cancel_order\?' --workspace "\$PWD"/);
    for (const width of [1350, 390, 320]) {
      await page.setViewportSize({ width, height: 850 });
      await page.goto(base + "how-it-works.html");
      await page.evaluate(() => scrollTo(0, 0));
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.TOUR_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-tour-${width}.png`, fullPage:true});
      for (const start of [32, 0, 8, 16, 24, 40]) {
        await page.locator(`[data-seek="${start}"]`).click();
        await page.waitForFunction(t => {
          const movie = document.querySelector("video");
          return movie.readyState >= 2 && !movie.paused && movie.currentTime > t && movie.currentTime < t + 8 &&
            document.querySelector("[data-seek][aria-current=true]").dataset.seek === String(t);
        }, start, {timeout: 6000});
        await video.evaluate(el => el.pause());
      }
      assert.equal(await video.evaluate(el => el.duration), 48);
      await page.goto(base);
      await page.evaluate(() => document.fonts.ready);
      assert.ok(await page.locator(".actions a").evaluateAll(links => {
        const [demo, start] = links.map(link => link.getBoundingClientRect());
        return demo.height >= 44 && demo.height === start.height && demo.top === start.top && demo.right < start.left;
      }), "Homepage buttons at " + width);
      if (process.env.TOUR_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-start-${width}.png`, fullPage:true});
      assert.ok(await exploreLink.isVisible());
      await page.locator(width === 390 ? ".workflows a:first-child" : ".sample-answer").click();
      await page.waitForURL("**/playground.html#caller");
      const target = page.locator("#caller h2");
      await target.waitFor();
      assert.ok(await target.evaluate(el =>
        el.getBoundingClientRect().top >= document.querySelector("header").getBoundingClientRect().bottom &&
        el.getBoundingClientRect().bottom < innerHeight));
    }
    await page.goto(base);
    await page.locator(".hero .cta").click();
    await page.waitForURL("**/playground.html");
    await checkPlayground(page, base);
    await require("./check-touch.cjs")(browser, base);
    await page.goto(base);
    await page.locator('#setup a[href="docs.html#review-two-repositories"]').click();
    await page.waitForURL("**/docs.html#review-two-repositories");
    await page.locator("#review-two-repositories").waitFor();
    await require("./check-first-use.cjs")(page);
    await page.goto(base);
    if (engine !== "chrome") {
      // Only grant the native clipboard permissions in Chromium.
      // Verify the text supplied by the copy control in this document only.
      await page.evaluate(() => {
        let copy;
        Object.defineProperty(navigator, "clipboard", {
          value:{writeText:async text=>{copy=text;},readText:async()=>copy}
        });
      });
    } else {
      await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    }
    await page.locator("#setup .copy").click();
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), await page.locator("#setup pre code").textContent());
    await page.goto(base);
    assert.equal(await page.locator('#setup a[href="context.html#retrieve-method-context"]').count(), 1);
    assert.equal(await page.locator('#setup a[href="agent-context.html"]').count(), 1);
    const update = page.locator(".news a");
    assert.doesNotMatch(await update.innerText(), /Unreleased/);
    await update.click();
    await page.waitForURL("**/changelog.html#*");
    const headingId = new URL(page.url()).hash.slice(1);
    assert.equal(await page.locator('h2[id^="v"]').first().getAttribute("id"), headingId);
    await page.goBack();
    for (const url of ["context.html", "agent-context.html", "codegraph.html", "docs.html#run-a-first-review", "shadow.html", "spring.html", "injection.html"]) {
      assert.equal(await page.locator(`.resource-list a[href="${url}"]`).count(), 1);
    }
    await page.getByText("Guides and comparisons", {exact:true}).click();
    await page.click('.resource-list a[href="docs.html#run-a-first-review"]');
    assert.match(await page.locator("details:has(> summary > #run-a-first-review) > pre code").first().innerText(), /contextvoyage review --explain/);
    await page.goto(base);
    await page.locator(".toggle").focus();
    await page.keyboard.press("Enter");
    // On macOS the WebKit port uses Option-Tab to include links in the tab order.
    await page.keyboard.press(engine === "webkit" && process.platform === "darwin" ? "Alt+Tab" : "Tab");
    assert.ok(await page.locator('#primary a[href="docs.html"]').evaluate(el => el === document.activeElement),
      await page.evaluate(() => document.activeElement.outerHTML.slice(0, 120)));
    await page.keyboard.press("Escape");
    assert.equal(await page.locator(".toggle").getAttribute("aria-expanded"), "false");
    assert.ok(await page.locator(".toggle").evaluate(el => el === document.activeElement));
    await page.click(".toggle");
    assert.equal(await page.locator('#primary a[href="system.html"]').innerText(), "Architecture");
    assert.equal(await page.locator('#primary a[href="docs.html#install-it-yourself"]').count(), 0);
    await page.click('#primary a[href="system.html"]');
    await page.waitForURL("**/system.html");
    assert.deepEqual(await page.locator("#primary :is([aria-current], .section-current)").allTextContents(), ["Architecture"]);
    await page.goto(base);
    await page.click('#setup a[href="docs.html#install-it-yourself"]');
    await page.locator("#install-it-yourself").waitFor();
    await page.click(".toggle");
    await page.click('#primary a[href="products.html"]');
    await page.waitForURL("**/products.html");
    await checkProducts(page, base);
    await page.click(".search");
    await page.fill("dialog input", "teams vs enterprise");
    await page.locator('.results a[href="products.html#teams-vs-enterprise"]').click();
    await page.waitForURL("**/products.html#teams-vs-enterprise");
    await page.click(".toggle");
    assert.equal(await page.locator('#primary a[href="playground.html"]').innerText(), "Live demo");
    await page.click('#primary a[href="playground.html"]');
    await page.waitForURL("**/playground.html");
    await page.click('.demo-bar a[href="dashboard.html"]');
    await page.waitForURL("**/dashboard.html");
    await checkDemo(page);
    await checkEnterprise(page, base);
    await page.goto(base);
    for (const [view, title] of [["review","Team review"], ["planner","Change Planner"], ["map", "Dependency map"], ["files", "Files"], ["api", "API & events"], ["batches", "Batch & exports"], ["database", "Database"], ["connections", "Connections"]]) {
      await page.goto(base);
      await page.getByText("More demos", {exact:true}).click();
      await page.click(`#review a[href="dashboard.html?view=${view}"]`);
      await page.waitForURL(`**/dashboard.html?view=${view}`);
      const frame = page.frameLocator(".demo-page iframe");
      await frame.getByRole("heading", {name:title, exact:true, level:1}).waitFor();
    }
    await page.goto(base);
    await page.click(".search");
    await page.fill("dialog input", "outbound calls");
    await page.locator('.results a[href="dashboard.html?view=api"]').waitFor();
    await page.locator('.results a[href="enterprise-dashboard.html?view=api"]').waitFor();
    assert.equal(await page.locator('.results a[href="review-portal.html?view=api"]').count(), 0);
    await page.locator('.results a[href="dashboard.html?view=api"]').click();
    await page.waitForURL("**/dashboard.html?view=api");
    await page.goto(base);
    await page.getByText("More demos", {exact:true}).click();
    await page.click('#dashboard a[href="docs.html#open-the-local-dashboard"]');
    await page.waitForURL("**/docs.html#open-the-local-dashboard");
    assert.equal(await page.title(), "Get started with ContextVoyage");
    assert.equal(await page.locator("details:has(> summary > #open-the-local-dashboard) > pre code").first().textContent().then((text) => text.trim()), "contextvoyage web");
    assert.equal(await page.locator('article img[src="dashboard.png"]').count(), 1);
    await page.goto(base);
    assert.deepEqual(await page.locator("#setup p code").allTextContents(), ["contextvoyage init", "ctxv connect codex --skill", "contextvoyage_explore"]);
    assert.match(await page.locator("#setup pre code").textContent(), /contextvoyage\/setup\.md/);
    const guide = await page.request.get(base + "setup.md");
    assert.equal(guide.status(), 200);
    assert.equal(await guide.text(), fs.readFileSync(__dirname + "/../setup.md", "utf8"));
    assert.match(await guide.text(), /contextvoyage init --yes --client codex --review-tools/);
    assert.match(await guide.text(), /--repos-only/);
    assert.match(await guide.text(), /contextvoyage worktrees list/);
    const openSetupOptions = () => page.locator(".setup-options summary").click();
    await openSetupOptions();
    await page.click('#setup a[href="deployments.html#docker-compose-on-a-laptop"]');
    await page.waitForURL("**/deployments.html#docker-compose-on-a-laptop");
    assert.match(await page.locator("article").textContent(), /docker compose up -d --wait/);
    assert.ok((await page.locator("article .byline a").getAttribute("href")).endsWith("/blob/"+commit+"/architecture/DEPLOYMENTS.md"));
    await page.goto(base);
    await openSetupOptions();
    await page.click('#setup a[href="organization.html#interactive-enterprise-setup"]');
    await page.waitForURL("**/organization.html#interactive-enterprise-setup");
    assert.match(await page.locator("details:has(> summary > #interactive-enterprise-setup) > pre code").first().innerText(), /contextvoyage init ~\/shop/);
    assert.equal(await page.locator('article img[src="browser-setup.png"]').count(), 1);
    assert.match(await page.locator("#manage-an-organization-in-the-terminal ~ pre code").first().innerText(), /init --enterprise[\s\S]+--organization/);
    await page.goto(base);
    await openSetupOptions();
    await page.click('#setup a[href="docs.html#choose-an-active-worktree"]');
    await page.waitForURL("**/docs.html#choose-an-active-worktree");
    assert.match(await page.locator("details:has(> summary > #choose-an-active-worktree) > pre code").first().innerText(), /worktrees select api/);
    await page.goto(base);
    assert.match(await guide.text(), /contextvoyage refresh --repo api/);
    assert.match(await guide.text(), /contextvoyage workspaces list/);
    await openSetupOptions();
    await page.click('#setup a[href="docs.html#manage-repositories-and-delete-a-workspace"]');
    await page.waitForURL("**/docs.html#manage-repositories-and-delete-a-workspace");
    const operations = await page.locator("details:has(> summary > #manage-repositories-and-delete-a-workspace) > .table table").first().innerText();
    for (const name of ["Add repositories","Remove from workspace","Delete workspace","Remove from list only"]) assert.ok(operations.includes(name));
    await page.goto(base);
    await openSetupOptions();
    await page.click('#setup a[href="docs.html#select-a-workspace"]');
    await page.waitForURL("**/docs.html#select-a-workspace");
    const examples = page.locator("details:has(> summary > #select-a-workspace) > pre code");
    assert.ok((await examples.first().innerText()).includes("contextvoyage refresh ~/projects/shop --repo api"));
    assert.match(await examples.nth(1).innerText(), /contextvoyage refresh --workspace shop --repo api/);
    await page.goto(base + "docs.html#refresh-individual-repositories");
    assert.match(await page.locator("details:has(> summary > #refresh-individual-repositories) > pre code").first().innerText(), /--parallel 4/);
    await page.goto(base);
    await openSetupOptions();
    await page.click('#setup a[href="docs.html#run-a-first-review"]');
    await page.waitForURL("**/docs.html#run-a-first-review");
    assert.match(await page.locator("details:has(> summary > #run-a-first-review) > pre code").first().innerText(), /review --staged/);
    await page.goto(base);
    await openSetupOptions();
    await page.click('#setup a[href="readiness.html#compatibility-in-1x"]');
    await page.waitForURL("**/readiness.html#compatibility-in-1x");
    await page.locator("#upgrade-and-rollback").waitFor();
    await page.goto(base);
    await openSetupOptions();
    await page.click('#setup a[href="docs.html#upgrade-contextvoyage"]');
    await page.waitForURL("**/docs.html#upgrade-contextvoyage");
    assert.match(await page.locator("details:has(> summary > #upgrade-contextvoyage) > pre code").first().innerText(), /contextvoyage upgrade/);
    await page.goto(base);
    await openSetupOptions();
    await page.click('#setup a[href="docs.html#choose-what-to-index"]');
    await page.waitForURL("**/docs.html#choose-what-to-index");
    assert.match(await page.locator("#change-a-saved-selection ~ .table table").first().innerText(), /--reconfigure/);
    await page.goto(base);
    await openSetupOptions();
    await page.click('#setup a[href="setup.html"]');
    await page.waitForURL("**/setup.html");
    assert.equal(await page.locator('article a[href="enterprise.html#check-cucumber-steps"]').count(), 1);
    for (const guide of ["vscode", "setup", "regressions", "organization", "spring", "batches", "injection"]) {
      assert.equal(await page.locator(`#directory a[href="${guide}.html"]`).count(), 1);
    }
    await page.goto(base);
    await page.getByText("Guides and comparisons", {exact:true}).click();
    await page.click('.resource-list a[href="tools.html"]');
    await page.locator('article p a[href="#compact-mode"]').click();
    await page.waitForURL("**/tools.html#compact-mode");
    const build = await page.locator("footer .rev").getAttribute("href");
    const source = await page.locator(".byline a").getAttribute("href");
    assert.match(source, /\/blob\/[0-9a-f]{40}\/contextvoyage\/graph\.py$/);
    assert.equal(source.split("/").at(-3), build.split("/").at(-1));
    assert.equal(await page.locator("#review-tools + p + p a").count(),8);
    for (const [name, size] of [["Review",8], ["Compact",12], ["Explore",1], ["Full",45]]) {
      await page.selectOption("#tool-profile", name);
      assert.equal(await page.locator(".tool-entry:visible").count(), size);
      assert.equal(await page.locator("#list_batches").isVisible(),name==="Full");
      assert.equal(await page.locator("#database_schema").isVisible(),name==="Full");
      assert.equal(await page.locator("#get_evidence").isVisible(), ["Review","Full"].includes(name));
      assert.equal(await page.locator("#locate_code").isVisible(), ["Compact","Full"].includes(name));
      assert.equal(await page.locator("#contextvoyage_explore").isVisible(), ["Explore","Full"].includes(name));
      assert.equal(await page.innerText("#tool-count"), size === 1 ? "1 tool" : size+" tools");
    }
    assert.match(await page.innerText("#contextvoyage_explore + p + ul"), /max_bytes · integer · 2,048–65,536/);
    assert.match(await page.innerText("#contextvoyage_explore + p + ul"), /source · string · auto, none/);
    assert.match(await page.innerText("#contextvoyage_explore + p + ul"), /sites · string · callers, consumers, publishers, readers, writers/);
    const batchArgs = await page.locator("#list_batches + p + ul").innerText();
    assert.match(batchArgs, /section · string · jobs, schedules, steps, exports, imports, files, runs/);
    assert.match(batchArgs, /trigger · string · Scheduled, HTTP, Message, Startup, Launcher, Unknown/);
    assert.match(batchArgs, /limit · integer · 1–25/);
    await page.selectOption("#tool-profile", "Compact");
    await page.click('article p a[href="#get_evidence"]');
    await page.locator("#get_evidence").waitFor();
    assert.equal(await page.inputValue("#tool-profile"), "Full");
    const reviewArgs = await page.locator("#review_change + p + ul").innerText();
    assert.match(reviewArgs, /paths · array of strings · 1–100 items · each string · 1–512 characters/);
    assert.match(reviewArgs, /conditions · array of strings · up to 16 items · each string · 1–100 characters/);
    await page.locator('article p a[href="#impact_summary"]').click();
    await page.waitForURL("**/tools.html#impact_summary");
    assert.match(await page.locator("#impact_summary + p + ul").innerText(), /paths · array of strings · 1–100 items/);
    for (const target of ["products.html#where-to-run-enterprise", "small-team.html#draft-a-team-review", "vscode.html",
      "small-team.html#change-a-saved-workspace", "enterprise-dashboard.html?view=connections",
      "enterprise.html#choose-pr-gate-checks", "review-portal.html", "dashboard.html?view=review",
      "organization.html", "enterprise-dashboard.html?view=directory", "enterprise-dashboard.html?view=map", "dashboard.html?view=directory"]) {
      await page.goto(base + target);
      if (target.includes("#")) await page.locator("#" + target.split("#")[1]).waitFor();
      if (target === "vscode.html") {
        const extension = require("../editors/vscode/package.json");
        const guide = await page.locator("article").innerText();
        for (const command of extension.contributes.commands) assert.ok(guide.includes(command.title));
      }
      if (target.includes("?")) {
        const titles = {"dashboard.html?view=review":"Team review", "dashboard.html?view=directory":"Team workspace",
          "enterprise-dashboard.html?view=connections":"Connections",
          "enterprise-dashboard.html?view=directory":"Teams & repositories", "enterprise-dashboard.html?view=map":"Dependency map"};
        assert.equal(await page.frameLocator(".demo-page iframe").locator("h1").innerText(), titles[target]);
      }
      if (target === "organization.html") {
        await page.goto(base + "organization.html#try-the-commerce-pilot");
        await page.locator('article img[src*="dependency-map.png"]').scrollIntoViewIfNeeded();
        await page.waitForFunction(() => document.querySelector('article img[src*="dependency-map.png"]')?.naturalWidth > 0);
        await page.goto(base + "organization.html#remove-ownership-or-delete-a-registration");
        for (const name of ["delete-team","delete-registration"]) {
          const image=page.locator(`article img[src*="${name}.png"]`);
          await image.scrollIntoViewIfNeeded();
          await image.evaluate(img=>img.decode());
          assert(await image.evaluate(img=>img.naturalWidth>0 && img.getBoundingClientRect().right<=innerWidth+1));
        }
        await page.goto(base + "organization.html#resume-queued-indexing");
        await page.locator("#resume-queued-indexing").waitFor();
        assert.equal(await page.locator("#resume-queued-indexing").innerText(), "Resume queued indexing");
        assert.match(await page.locator(".byline a").getAttribute("href"), /\/architecture\/ORGANIZATION\.md$/);
      }
    }
    await page.goto(base + "enterprise.html");
    assert.equal(await page.locator("h1").textContent(), "One service graph for many teams");
    await page.goto(base);
    await page.getByText("Guides and comparisons", {exact:true}).click();
    await page.click('.resource-list a[href="compare.html"]');
    await page.waitForURL("**/compare.html");
    assert.equal(await page.locator("#scenarios h3").count(), 8);
    assert.equal(await page.locator('a[href="codegraph.html#museum-first-answers"]').count(), 1);
    assert.equal(await page.locator('a[href="codegraph.html#direct-names-in-eight-languages"]').count(), 1);
    assert.equal(await page.locator(".score-summary tbody tr").count(), 3);
    assert.deepEqual(await page.locator(".score-summary tbody th").allTextContents(),
      ["ContextVoyage · folder-isolated", "ContextVoyage · repository-wide", "Repowise · fast"]);
    const raw = require("../benchmarks/scip_followup_results.json");
    const original = require("../benchmarks/scip_public_results.json");
    for (const metric of ["precision", "recall", "f1"]) {
      await page.click(`[data-metric="${metric}"]`);
      const grid = page.locator("[data-scores]:visible");
      assert.equal(await grid.getAttribute("data-scores"),metric);
      assert.equal(await page.locator("[data-metric][aria-pressed=true]").getAttribute("data-metric"),metric);
      const expected = Object.keys(original.projects).flatMap(key =>
        [raw.root.projects[key].contextvoyage, raw.checkout.projects[key].contextvoyage, original.projects[key].repowise]
          .map(row => (row[metric]*100).toFixed(2)+"%"));
      assert.deepEqual(await grid.locator("td span").allTextContents(),expected);
    }
    assert.equal(await page.locator("#other-studies tbody tr").count(),4);
    assert.equal(await page.title(), "ContextVoyage vs Graphify vs Repowise · ContextVoyage");
    await page.locator('.compare-jumps a[href="#demo"]').click();
    await page.waitForURL("**/compare.html#demo");
    assert.equal(await page.locator("fieldset legend").textContent(), "Evidence sources");
    assert.equal(await page.locator('[data-result]:visible').getAttribute("data-result"), "compiler");
    assert.equal(await page.locator('.lab-controls [aria-pressed=true]').getAttribute("data-input"), "compiler");
    assert.match(await page.locator('[data-result="compiler"] .plan-count').textContent(), /19 relationships · 19 citations/);
    assert.match(await page.locator('[data-result="combined"] .plan-count').textContent(), /19 relationships · 26 citations/);
    assert.deepEqual(await page.locator('[data-result="compiler"] .found small').allTextContents(),
      Array(6).fill("ContextVoyage"));
    for (const [mode, hits, endpoints] of [
      ["graphify", 2, 0], ["repowise", 3, 0], ["native", 5, 3],
      ["native+graphify", 6, 4], ["native+repowise", 5, 3], ["combined", 6, 4], ["compiler", 6, 4],
    ]) {
      await page.click(`[data-input="${mode}"]`);
      const result = page.locator("[data-result]:visible");
      assert.equal(await result.getAttribute("data-result"), mode);
      assert.equal(await result.locator(".found").count(), hits);
      assert.equal(await result.locator(".lab-title strong").textContent(), `${hits}/6 links · ${endpoints} endpoints`);
      assert.match(await page.locator("#comparison-status").textContent(), new RegExp(`${hits} of 6 links, ${endpoints} endpoints`));
    }
    assert.deepEqual(await page.locator("#standalone td:nth-child(2)").allTextContents(), ["2/2", "3/4", "6/6", "5/6"]);
    await page.click(".toggle");
    await page.click('#primary a[href="docs.html"]');
    await page.waitForURL("**/docs.html");
    const outline = page.locator(".compact-toc");
    await outline.locator("summary").click();
    await outline.locator('a[href="#connect-a-coding-agent"]').click();
    await page.waitForURL("**/docs.html#connect-a-coding-agent");
    assert.equal(await outline.getAttribute("open"), null);
    assert.ok(await page.locator("#connect-a-coding-agent").evaluate(el => {
      return el.getBoundingClientRect().top >= document.querySelector("header").getBoundingClientRect().bottom;
    }));
    await page.goto(base + "docs.html");
    await page.click(".sidebar button");
    await page.locator('#directory a[href="tools.html"]').click();
    await page.waitForLoadState("load");
    await page.waitForFunction(() => Boolean(document.querySelector(".search").onclick));
    await page.keyboard.press("/");
    assert.equal(await page.locator(".search-status").textContent(), "Popular destinations");
    assert.equal(await page.locator(".results a").count(), 8);
    assert.deepEqual(await page.locator(".results a").evaluateAll(links =>
      links.slice(0, 2).map(a => a.getAttribute("href"))), ["playground.html", "docs.html#quick-start"]);
    assert.equal(await page.locator('.results a[href^="how-it-works.html"]').count(), 0);
    assert.equal(await page.locator('.results a[href="agent-context.html"]').count(), 1);
    for (const [query, href] of [
      ["live demo","playground.html"], ["agent playground","playground.html"],
      ["find code","docs.html#find-code"], ["find a method","context.html#retrieve-method-context"],
      ["get started","docs.html#quick-start"], ["connect an agent","docs.html#connect-a-coding-agent"],
      ["trace dependencies","docs.html#map-dependencies-across-repositories"], ["plan a change","docs.html#plan-a-change-from-a-ticket"], ["review changes","docs.html#run-a-first-review"],
      ["investigate incidents","dashboard.html?view=traces"], ["BM25","system.html#lexical-search"],
      ["AST","system.html#symbol-graph"], ["SCIP","context.html#java-and-contract-evidence"],
      ["hybrid search","system.html#semantic-search"], ["hybrid RAG","system.html#semantic-search"],
      ["which tools","tools.html"], ["source retention","security.html#what-stays-on-disk"],
      ["compare tools","compare.html#scenarios"], ["stale index","docs.html#keep-the-index-current"],
      ["my branch with central index","enterprise.html#compare-a-private-proposal-with-published-callers"],
      ["missing consumer","docs.html#review-two-repositories"],
      ["wrong workspace","docs.html#select-a-workspace"],
      ["Kotlin callers","agent-context.html#language-coverage"],
      ["relationship sites","agent-context.html#check-exact-relationship-lines"],
      ["--sites","agent-context.html#check-exact-relationship-lines"],
      ["numbered choices","agent-context.html#let-an-editor-offer-numbered-choices"],
      ["relationship form","agent-context.html#let-the-model-choose-a-relationship"],
      ["kotlinc","compiler.html#kotlin-jvm-calls"],
      ["compact replica","operations.html#compact-a-read-only-replica"],
      ["private topic changes","enterprise.html#compare-live-topics-with-private-changes"],
      ["call_path_unverified","agent-context.html#inspect-an-unverified-caller"],
      ["missing caller","agent-context.html#inspect-an-unverified-caller"],
      ["git grep","codegraph.html#direct-names-in-eight-languages"],
      ["how indexing works", "system.html#how-indexing-works"], ["product tour", "how-it-works.html"], ["MCP internals", "how-it-works.html"],
      ["Spring Batch","batches.html#batch-jobs-and-file-exchanges"], ["list_batches","tools.html#list_batches"],
      ["stock.job-name","batches.html#check-a-configured-job-name"], ["XML parent bean","batches.html#coverage-and-limits"],
      ["search_path","database.html#sql-coverage"],
      ["Batch & exports","dashboard.html?view=batches"],
      ["quickstart","docs.html#quick-start"], ["Codex","docs.html#connect-a-coding-agent"],
      ["--review-tools","tools.html#review-tools"], ["--compact","tools.html#compact-mode"],
      ["--explore","tools.html#explore-mode"], ["CodeGraph","codegraph.html#contextvoyage-and-codegraph"],
      ["contextvoyage_explore","tools.html#contextvoyage_explore"],
      ["contextvoyage_explore source","tools.html#contextvoyage_explore"],
      ["Explore","agent-context.html#explore-for-coding-agents"],
      ["contextvoyage explore","agent-context.html#try-the-commerce-example"],
      ["Who calls cancel_order?", "playground.html#caller"],
      ["Where is total_amount used?", "playground.html#column"],
      ["Who writes stock.csv and who reads it?", "playground.html#batch"],
      ["--watch-interval","agent-context.html#refresh-during-an-edit"],
      ["CLI skill","agent-context.html#install-the-cli-skill"],
      ["MCP profiles","setup.html#choose-a-profile"], ["privacy","security.html#security-policy"],
      ["MyBatis","database.html#mybatis-coverage"], ["SQLAlchemy","database.html#orm-coverage"],
      ["pricing","products.html#teams-vs-enterprise"], ["who calls","agent-context.html#ask-and-verify"],
      ["enterprise hosting","products.html#where-to-run-enterprise"],
      ["docker compose","deployments.html#docker-compose-on-a-laptop"],
      ["kubernetes","deployments.html#kubernetes-with-helm"],
      ["migrate organization","deployments.html#move-an-enterprise-installation"],
      ["blast radius","docs.html#run-a-first-review"], ["order.cancelled","dashboard.html?view=review"],
      ["CI","enterprise.html#choose-pr-gate-checks"], ["troubleshooting","operations.html#troubleshoot-a-busy-local-workspace"],
    ]) {
      await page.fill("dialog input", query);
      assert.equal(await page.locator(".results a").first().getAttribute("href"), href, query);
    }
    await page.fill("dialog input", "release");
    assert.match(await page.locator(".search-status").textContent(), /^\d+ results$/);
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("End");
    assert.ok(await page.locator(".results a:last-child").evaluate(el => el === document.activeElement));
    await page.keyboard.press("Home");
    assert.ok(await page.locator(".results a:first-child").evaluate(el => el === document.activeElement));
    for (const [query, target] of [
      ["Choose by task", "compare.html#scenarios"],
      ["Compare call accuracy", "compare.html#accuracy"],
      ["Paired agent outcomes", "shadow.html#compare-agent-outcomes"],
      ["clause_ids", "context.html#plan-a-multi-part-lookup"],
      ["Planner replay", "shadow.html#evaluate-planned-lookup"],
      ["route_hint", "context.html#find-write-handlers-from-a-question"],
      ["SQLite tables", "developer.html#sqlite-tables"],
      ["context engine", "system.html#five-capabilities-served-to-agents-through-cli-and-mcp"],
      ["code RAG", "context.html#retrieve-method-context"],
      ["VS Code extension", "vscode.html#contextvoyage-for-visual-studio-code"],
      ["compare saved reviews", "small-team.html#compare-saved-reviews"],
      ["FastAPI dependencies", "injection.html#fastapi-dependencies"],
      ["useClass", "injection.html#nestjs-providers"],
      ["AddDotnetProject", "injection.html#typed-httpclient-and-aspire"],
      ["JobLauncher", "batches.html#trace-a-spring-boot-launcher"],
      ["observed_run", "batches.html#supply-external-evidence"],
      ["--spring-closed-world", "spring.html#spring-closed-world"],
      ["queues_event", "injection.html#transaction-saves-and-sql"],
      ["cs_calls", "injection.html#c-sharp-static-calls"],
      ["hawkBit", "accuracy.html#public-scip-replay"],
      ["FluentValidation", "accuracy.html#fluentvalidation-call-comparison"],
      ["Serilog", "accuracy.html#cross-file-call-comparison"],
      ["--spring-factories", "spring.html#spring-factory-inventory"],
      ["AddSubscription", "injection.html#typed-events-and-table-mappings"],
      ["full-stack-fastapi-template", "accuracy.html#fastapi-call-comparison"],
      ["Spring factory inventory replay", "accuracy.html#spring-factory-inventory-replay"],
      ["MapGet", "injection.html#aspnet-core-routes"],
      ["EndpointDataSource", "accuracy.html#aspnet-route-validation"],
      ["AddScoped", "injection.html#net-service-registration"],
      ["Spring runtime validation", "accuracy.html#spring-runtime-validation"],
      ["Data Flow Config Server", "accuracy.html#application-container-validation"],
      ["composed property conditions", "spring.html#composed-property-conditions"],
      ["@EnableConfigurationProperties", "spring.html#configuration-properties"],
      ["@Qualifier", "spring.html#how-resolution-works"],
      ["--spring-properties", "spring.html#select-runtime-conditions"],
      ["Spring injection validation", "accuracy.html#spring-injection-validation"],
      ["--gate-on", "enterprise.html#choose-pr-gate-checks"],
      ["--enterprise", "organization.html#manage-an-organization-in-the-terminal"],
      ["interactive enterprise setup", "organization.html#interactive-enterprise-setup"],
      ["impact_summary --expected_generation", "tools.html#impact_summary"],
      ["--analysis_mode", "tools.html#review_change"],
      ["partial cancellation", "dashboard.html?view=impact"],
      ["delete a workspace", "docs.html#manage-repositories-and-delete-a-workspace"],
      ["compare team connections", "enterprise-dashboard.html?view=connections"],
      ["compare service connections", "dashboard.html?view=connections"],
      ["dependency_map --direction", "tools.html#dependency_map"],
      ["trace repository dependencies", "dashboard.html?view=map"],
      ["explore team ownership", "enterprise-dashboard.html?view=directory"],
      ["trace cross-team dependencies", "enterprise-dashboard.html?view=map"],
      ["--worker-seconds", "organization.html#try-the-commerce-pilot"],
    ]) {
      await page.fill("dialog input", query);
      assert.equal(await page.locator(`.results a[href="${target}"]`).count(), 1, query);
    }
    await page.fill("dialog input", "--gate-o");
    assert.equal(await page.locator('.results a[href="enterprise.html#choose-pr-gate-checks"]').count(), 1);
    await page.fill("dialog input", "partial cancellation");
    assert.equal(await page.locator(".results a").first().getAttribute("href"), "dashboard.html?view=impact");
    await page.fill("dialog input", "impact_summary --expected_generation");
    assert.equal(await page.locator(".results a").first().getAttribute("href"), "tools.html#impact_summary");
    await page.locator(".close-search").click();
    assert.ok(await page.locator("dialog").isHidden());
    await page.keyboard.press("/");
    await page.fill("dialog input", "python_impact");
    await page.keyboard.press("Enter");
    await page.waitForURL("**/tools.html#python_impact", { timeout: 5000 });
    await page.waitForFunction(() => Boolean(document.querySelector(".search").onclick));
    await page.keyboard.press("/");
    await page.fill("dialog input", "locate_code");
    await page.keyboard.press("Enter");
    await page.waitForURL("**/tools.html#locate_code", { timeout: 5000 });
    await page.goto(base + "system.html");
    const layers = page.locator(".stack-layers a");
    assert.deepEqual(await page.locator(".stack-access b").allTextContents(), ["CLI", "MCP"]);
    assert.match(await page.locator(".stack-base").innerText(), /SQLite.*PostgreSQL/s);
    assert.equal(await layers.count(), 5);
    assert.deepEqual(await layers.evaluateAll(items => items.map(a => a.hash.slice(1))),
      await page.locator(".layer-notes h3").evaluateAll(items => items.map(h => h.id)));
    for (const width of [1350, 320]) {
      await page.setViewportSize({ width, height: 850 });
      assert.ok(await page.locator(".context-stack").evaluate(a => a.scrollWidth <= a.clientWidth));
      assert.ok(await layers.evaluateAll(items => items.every(a => a.scrollWidth <= a.clientWidth)));
      const widths = await page.locator(".layer-notes > div").evaluateAll(cards => cards.map(c => c.offsetWidth));
      assert.equal(new Set(widths).size, 1, "All five explanations should have the same width");
    }
    const notes = page.locator(".layer-notes details");
    assert.equal(await notes.count(), 5);
    for (const note of await notes.all()) {
      await note.locator("summary").click();
      assert.ok(await note.locator("p").first().isVisible());
      assert.ok(await note.evaluate(el => el.scrollWidth <= el.clientWidth));
    }
    await layers.last().click();
    await page.waitForURL("**/system.html#specialized-analysis");
    await page.locator("h3#specialized-analysis").waitFor();
    await layers.nth(3).click();
    await page.waitForURL("**/system.html#semantic-search");
    assert.equal(await page.locator("article h2").count(), 7);
    await page.locator('article a[href="developer.html#sqlite-tables"]').click();
    await page.waitForURL("**/developer.html#sqlite-tables");
    await page.locator("#sqlite-tables + p + .table").waitFor();
    for (const [old, target] of [
      ["four-index-layers-served-to-agents-as-tools", "system.html#five-capabilities-served-to-agents-through-cli-and-mcp"],
      ["batch-workflows-and-file-exchanges", "batches.html#how-the-index-connects-batch-jobs"],
      ["spring-injection-evidence", "spring.html#how-the-index-stores-spring-decisions"],
      ["framework-injection-links", "injection.html#how-the-index-rebuilds-framework-links"],
      ["code-map", "developer.html#code-map"],
    ]) {
      await page.goto(base + "system.html#" + old);
      await page.waitForURL("**/" + target, { timeout: 5000 });
      await page.locator("#" + target.split("#")[1]).waitFor();
    }
    await page.waitForSelector(".diagram svg");
    await page.locator(".zoom").first().click({ timeout: 5000 });
    assert.equal(await page.locator(".zoom").first().getAttribute("aria-pressed"), "true");
    await page.setViewportSize({width:360,height:800});
    const large = page.locator(".diagram.large");
    await page.waitForFunction(() => document.querySelector(".diagram.large")?.tabIndex === 0);
    await large.focus();
    await page.keyboard.press("ArrowRight");
    await page.waitForFunction(() => document.querySelector(".diagram.large").scrollLeft > 0);
    await page.keyboard.press("ArrowLeft");
    await page.waitForFunction(() => document.querySelector(".diagram.large").scrollLeft === 0);
    await large.evaluate(box => {
      // Unhandled key events are left to the browser. A link, a modifier and
      // the left boundary all need their native keyboard behavior.
      const key = (target, key, extra) => target.dispatchEvent(
        new KeyboardEvent("keydown", {key, ...extra, bubbles:true, cancelable:true})
      );
      const child = document.createElement("a");
      child.href = "#code-map";
      box.append(child);
      try {
        return [
          key(box, "ArrowLeft"), key(child, "ArrowRight"), key(box, "Escape"),
          ...["altKey","shiftKey","ctrlKey","metaKey"].map(m => key(box, "ArrowRight", {[m]:true})),
          box.scrollLeft === 0,
        ];
      } finally {
        child.remove();
      }
    }).then(decisions => assert.ok(decisions.every(Boolean), "Preserve browser and link keys"));
    if (await large.evaluate(box => box.scrollHeight > box.clientHeight + 1)) {
      await page.keyboard.press("ArrowDown");
      await page.waitForFunction(() => document.querySelector(".diagram.large").scrollTop > 0);
      await page.keyboard.press("ArrowUp");
      await page.waitForFunction(() => document.querySelector(".diagram.large").scrollTop === 0);
    }
    // Reflow the same real guide in both directions. A wide table or diagram
    // needs one keyboard stop. When all the content fits, it needs none.
    await page.goto(base + "identity.html");
    await page.waitForSelector(".diagram svg");
    await page.evaluate(() => document.fonts.ready);
    for (const width of [1350, 380, 930, 320, 1350]) {
      await page.setViewportSize({width,height:800});
      await page.waitForFunction(() => {
        const boxes = [...document.querySelectorAll(".table, .diagram, article pre:not(.mermaid)")];
        return boxes.length >= 2 && boxes.every(box => {
          const overflows = box.scrollWidth > box.clientWidth + 1 || box.scrollHeight > box.clientHeight + 1;
          return overflows
            ? box.tabIndex === 0 && box.getAttribute("role") === "group" && box.getAttribute("aria-label")
            : !box.hasAttribute("tabindex") && !box.hasAttribute("aria-label");
        });
      });
      if (width === 320) assert.ok(await page.locator(".table[tabindex='0']").count());
    }
    await page.setViewportSize({width:360,height:800});
    await page.goto(base + "codegraph.html#museum-first-answers");
    const table = page.locator(".table[tabindex='0']").first();
    await table.focus();
    await page.keyboard.press("ArrowRight");
    await page.waitForFunction(() => document.activeElement.matches(".table") && document.activeElement.scrollLeft > 0);
    await page.keyboard.press("ArrowLeft");
    await page.waitForFunction(() => document.activeElement.matches(".table") && document.activeElement.scrollLeft === 0);
    console.log(
      "pages",
      pages.length,
      "diagrams",
      diagrams,
      "problems",
      JSON.stringify(problems).slice(0, 1200),
    );
    assert.equal(problems.length, 0);
  } finally {
    await browser.close();
  }
})();

async function checkPlayground(page, base) {
  const playback = page.locator(".playback");
  const current = page.locator(".session:visible");
  const tabs = page.locator(".demo-bar nav a");
  assert.deepEqual(await tabs.allTextContents(), ["Agent playground", "Teams", "Enterprise", "Review portal"]);
  assert.equal(await tabs.first().getAttribute("aria-current"), "page");
  assert.equal(await page.locator("iframe, main form, main input").count(), 0);
  assert.match(await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute("content"), /connect-src 'none'/);
  assert.equal(await page.locator(".questions a").count(), 9);
  const requests = [];
  // Chrome may revalidate the site icon on fragment changes.
  const record = r => {
    if (r.url() !== new URL("mark.svg", base).href) requests.push(r.url());
  };
  page.on("request", record);
  await page.getByRole("button", {name:"Replay"}).waitFor({timeout:6000});
  await playback.click();
  await page.waitForFunction(() => {
    const text = document.querySelector("#caller .question").textContent;
    return text.length > 1 && text.length < "Who calls cancel_order?".length;
  }, null, {timeout:3000});
  assert.ok(await current.locator(".response").isHidden());
  await playback.click();
  assert.equal(await current.locator(".question").innerText(), "Who calls cancel_order?");
  assert.match(await current.locator(".response").innerText(), /test_cancel/);
  await page.locator('.questions a[href="#event"]').click();
  await page.locator('#event[data-stage="typing"]').waitFor({timeout:3000});
  await page.locator('.questions a[href="#column"]').click();
  await page.emulateMedia({reducedMotion:"reduce"});
  await playback.waitFor({state:"hidden"});
  const commit = (await page.locator("footer .rev").getAttribute("href")).split("/").at(-1);
  const variants = {
    event: [/2 previous consumers → 0 current/, /2 previous consumers → unknown current/],
    subscribers: [/2 visible subscribers/, /1 visible subscriber/],
    column: [/1 read, 1 write and 1 possible read/, /2 mapped fields/],
  };
  for (const [id, name, args, count, view] of [
    ["caller","contextvoyage_explore",{query:"Who calls cancel_order?"},2,"files"],
    ["index","index_status",{},3,"directory"],
    ["route","locate_code",{query:"POST /v1/orders/cancel",kind:"implementations"},3,"api"],
    ["subscribers","references",{node:"topic:order.cancelled",kind:"consumers"},2,"connections"],
    ["event","review_change",{paths:["orders/api.py"]},4,"review"],
    ["batch","list_batches",{section:"files",query:"stock.csv"},4,"batches"],
    ["rename","simulate_proposal",{operation:"rename_event",node:"topic:order.cancelled",replacement:"topic:order.revoked"},3,"planner"],
    ["column","database_schema",{table:"table:~orders/sales.orders",column:"total_amount"},3,"database"],
    ["timeout","diagnose_incident",{trace:"a".repeat(32),environment:"staging"},3,"traces"],
  ]) {
    await page.locator(`.questions a[href="#${id}"]`).click();
    await page.locator(`#${id} .response:visible`).waitFor({timeout:3000});
    assert.equal(await current.getAttribute("id"), id);
    assert.equal(await current.getAttribute("data-stage"), null);
    assert.equal(await page.locator(".questions a[aria-current]").getAttribute("href"), "#" + id);
    assert.equal(await current.locator(".follow-up a").last().getAttribute("href"), "dashboard.html?view=" + view);
    if (variants[id]) {
      const scope = current.locator(".variant select");
      const result = current.locator(".evidence:visible");
      assert.match(await result.innerText(), variants[id][0]);
      await scope.selectOption({index:1});
      assert.match(await result.innerText(), variants[id][1]);
      if (id === "subscribers") assert.doesNotMatch(await result.innerText(), /warehouse\/release/);
      if (id === "column") {
        assert.match(await result.innerText(), /orders\/OrderMapper.xml:4/);
        assert.match(await result.innerText(), /orders\/model.py:4/);
        assert.match(await current.locator(".response:visible").innerText(), /OrderSummary.totalAmount.*Order.total/);
      }
      await scope.selectOption({index:0});
    }
    assert.equal(await current.locator(".evidence a:visible").count(), count);
    const links = await current.locator(".evidence a").evaluateAll(nodes =>
      nodes.map(a => [a.href, a.querySelector("samp").textContent]));
    for (const [href, excerpt] of links) {
      const {pathname, hash} = new URL(href);
      const file = pathname.split("/").at(-1);
      assert.ok(["web.py","sample.incident.jsonl"].includes(file));
      assert.equal(pathname, `/linson007/contextvoyage/blob/${commit}/contextvoyage/${file}`);
      const line = fs.readFileSync(__dirname + "/../contextvoyage/" + file,"utf8").split("\n")[Number(hash.slice(2))-1];
      if (file === "web.py") assert.ok(line.includes(excerpt), href);
      else assert.equal(JSON.parse(line).service, "warehouse");
    }
    for (const mode of ["cli","mcp"]) {
      await page.locator(`[data-mode=${mode}]`).click();
      const code = await current.locator("pre:visible code").textContent();
      if (mode === "cli" && id === "index") assert.match(code, /ctxv index commerce --exclude partners --code\nctxv index_status$/);
      else if (mode === "cli") {
        const db = ["timeout","batch","column"].includes(id) ? "--db extended.sqlite " : "";
        assert.ok(code.startsWith("ctxv " + db + (id === "caller" ? "explore" : name) + " "));
      }
      else assert.deepEqual(JSON.parse(code), {jsonrpc:"2.0",id:1,method:"tools/call",params:{name,arguments:args}});
      assert.ok(await current.locator("pre:visible").evaluate(pre => {
        const copy = pre.querySelector(".copy").getBoundingClientRect();
        const title = document.createRange();
        title.selectNodeContents(pre.previousElementSibling);
        return pre.scrollWidth <= pre.clientWidth + 1 &&
          [...title.getClientRects()].every(rect => rect.bottom <= copy.top || rect.right < copy.left);
      }), id + " · " + mode);
    }
  }
  page.off("request", record);
  assert.deepEqual(requests, [], "A replay must only use embedded evidence");
  await page.goBack();
  await page.locator("#column .response:visible").waitFor();
  await page.goto(base + "playground.html#event");
  await page.locator("#event .response:visible").waitFor();
  assert.ok(await playback.isHidden());
  const viewport = page.viewportSize();
  await page.setViewportSize({width:360,height:720});
  const jump = page.getByRole("button",{name:/Jump to first citation/});
  await jump.focus();
  await page.keyboard.press("Enter");
  const first = page.locator("#event .evidence a:visible").first();
  assert.ok(await first.evaluate(a => document.activeElement===a && a.getBoundingClientRect().top > 0 && a.getBoundingClientRect().bottom < innerHeight));
  assert.match(await first.getAttribute("href"), /\/contextvoyage\/web\.py#L\d+$/);
  assert.match(await first.ariaSnapshot(), /link "orders\/api.py:3 on GitHub, opens in a new tab/);
  // Preserve the outbound link, but intercept it locally. Never send a browser test to GitHub.
  const href = await first.getAttribute("href");
  const source = href.split("#")[0];
  const intercept = route => route.fulfill({status:200, contentType:"text/plain", body:"Commerce citation"});
  await page.context().route(source, intercept);
  try {
    const [citation] = await Promise.all([page.waitForEvent("popup", {timeout:5000}),page.keyboard.press("Enter")]);
    await citation.waitForLoadState();
    assert.equal(citation.url(),href);
    assert.equal(await citation.locator("body").innerText(),"Commerce citation");
    await citation.close();
  } finally {
    await page.context().unroute(source, intercept);
  }
  await page.setViewportSize({width:640,height:900});
  await page.evaluate(() => { document.documentElement.style.zoom="2"; });
  await jump.focus();
  await page.keyboard.press("Space");
  assert.ok(await first.evaluate(a => {
    const box = a.getBoundingClientRect();
    return document.activeElement === a && box.left >= 0 && box.right <= innerWidth &&
      box.top > 0 && box.bottom < innerHeight && getComputedStyle(a).outlineStyle !== "none";
  }),"The focused citation should fit at 200% zoom");
  await page.evaluate(() => { document.documentElement.style.zoom=""; });
  await page.setViewportSize(viewport);
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.locator("#event .follow-up a").last().click();
  await page.waitForURL("**/dashboard.html?view=review");
  await page.frameLocator(".demo-page iframe").locator("#sample-result .consumer-row").first().waitFor();
  await page.click('.demo-bar a[href="playground.html"]');
  await page.waitForURL("**/playground.html");
}

async function checkProducts(page, base) {
  assert.equal(await page.locator(".deployments h1").innerText(), "Teams vs Enterprise");
  assert.equal(await page.title(), "Teams vs Enterprise · ContextVoyage");
  assert.match(await page.locator('meta[name="description"]').getAttribute("content"), /Docker Compose.*Kubernetes/);
  assert.match(await page.locator(".deployments h1 + p").innerText(), /free and open source.*locally.*cloud/i);
  assert.deepEqual(await page.locator(".product-options li strong").allTextContents(), ["Teams", "Enterprise"]);
  assert.deepEqual(await page.locator(".product-options a + a").evaluateAll(links => links.map(a => a.getAttribute("href"))),
    ["dashboard.html?view=review", "enterprise-dashboard.html"]);
  assert.equal(await page.locator('.deployments a[href$="/LICENSE"]').count(), 1);
  assert.deepEqual(await page.locator(".comparison-table thead th").allTextContents(), ["Capability", "Teams", "Enterprise"]);
  assert.deepEqual(await page.locator(".deployment-choices li strong").allTextContents(), ["Native", "Docker Compose", "Kubernetes"]);
  assert.equal(await page.locator(".product-guides details[open]").count(), 0);
  await page.evaluate(() => document.fonts.ready);
  for (const width of [1350, 820, 661, 660, 390, 320]) {
    await page.setViewportSize({ width, height: 800 });
    const cards = await page.locator(".product-options li").evaluateAll(items => items.map(item => item.getBoundingClientRect().top));
    assert.equal(cards[0] === cards[1], width > 800, "Product layout at " + width);
    assert.ok(await page.locator(".product-options a").evaluateAll(links =>
      links.every(link => link.getBoundingClientRect().bottom <= innerHeight)), "Setup actions at " + width);
    assert.ok(await page.locator(".comparison-table .table").evaluate(table => table.scrollWidth <= table.clientWidth + 1));
    const capability = page.locator(".comparison-table tbody tr").first();
    assert.equal(await capability.evaluate(row => row.querySelector("th").offsetWidth > row.querySelector("td").offsetWidth), width <= 660);
  }
  for (const id of ["native-enterprise", "docker-compose-on-a-laptop", "kubernetes-with-helm", "publish-from-local-git"]) {
    await page.click(`.deployment-choices a[href="deployments.html#${id}"]`);
    await page.waitForURL(`**/deployments.html#${id}`);
    await page.locator("#" + id).waitFor();
    await page.goto(base + "products.html");
  }
  await page.click('.comparison-table a[href="#enterprise-pilot-limits"]');
  await page.locator('details[open] #enterprise-pilot-limits').waitFor();
  assert.equal(await page.locator('details:has(#enterprise-pilot-limits) li').count(), 4);
  await page.goto(base + "products.html#follow-one-commerce-release");
  await page.reload();
  await page.locator('details[open] #follow-one-commerce-release').waitFor();
  for (const section of ["review-a-change-with-teams", "coordinate-a-release-with-enterprise"]) {
    await page.click(`.product-options a[href="#${section}"]`);
    await page.waitForURL(`**/products.html#${section}`);
    const examples = page.locator(`details[open]:has(#${section}) pre`);
    await examples.first().waitFor();
    assert.ok(await examples.evaluateAll(blocks => blocks.every(block => block.scrollWidth <= block.clientWidth + 1)), section);
  }
  await page.click('.deployments a[href="enterprise.html#start-the-shared-portal"]');
  await page.waitForURL("**/enterprise.html#start-the-shared-portal");
}

// The Commerce fixture uses Python. Java compiler retries and failures require
// an indexed JDK workspace and are exercised by benchmarks/check-enterprise.cjs.
async function checkDemo(page) {
  page.setDefaultTimeout(6000);
  assert.match(await page.locator(".demo-bar h1").innerText(), /^Interactive dashboard demo/);
  const demo = page.frameLocator(".demo-page iframe");
  const click = selector => demo.locator(selector).first().click();
  const visited = new Set();
  const route = async id => {
    visited.add(id);
    const menu = demo.locator("#sections");
    await menu.waitFor({state:"attached"});
    if (await menu.isVisible()) await menu.selectOption(id);
    else await click(`nav [data-page="${id}"]`);
    assert.equal(await demo.locator("#error").textContent(), "");
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1), id);
  };
  // Every local view must be covered by the demo or have an explicit reason for exclusion.
  // The Enterprise demo adds hub freshness. Authentication and writes stay in check-portal.cjs.
  // The private init picker shows operator paths and can write a directory. Its Compose and Helm options stay there.
  assert.equal(await demo.locator("[data-deployment], #enterprise-location, #server-command, [data-do=remove-repository], [data-do=detach]").count(), 0);
  // The offline file picker and staged Git controls need private checkouts and
  // approved offline evidence. Never put them in the public review form.
  const localOnly = {
    repos: "Lists the operator's active graph and saved workspaces, with private workspace and repository management links",
    tools: "MCP profiles, including Explore, copy local launch paths. Provider imports write to a private workspace.",
    compare: "Requires local Git branches",
    packages: "The Commerce sample has no package manifests",
  };
  // The static nav exists before the iframe's deferred scripts populate the registry.
  await demo.locator("#review-order").waitFor({state:"attached"});
  const {local, visible} = await demo.locator("nav").evaluate(nav => ({
    local: Object.keys(pages),
    visible: [...nav.querySelectorAll("button")].map(button => button.dataset.page),
  }));
  assert.deepEqual([...visible, "freshness", ...Object.keys(localOnly)].sort(), local.sort(),
    "Add new dashboard views to the sample or explain why they are local-only");
  for (const width of [1280, 1024, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 720 });
    await route("home");
    assert.equal(await demo.getByLabel("Dashboard section").isVisible(), width <= 800);
    const bounds = await demo.locator(".canvas").boundingBox();
    await require("./check-map-contrast.cjs")(demo.locator(".canvas"));
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/dv-home-${width}.png`});
    const topic = await demo.locator('[data-node="topic:order.cancelled"]').boundingBox();
    assert.ok(bounds.width > Math.min(width - 40, 500), "Dashboard fills available space");
    if (width > 600) assert.ok(bounds.y + bounds.height <= 720, "Map visible on laptop");
    else assert.ok(topic.width > 120 && topic.height > 48, "Readable mobile nodes");
  }
  for (const width of [1350, 320]) {
    await page.setViewportSize({width, height: 880});
    await route("home");
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-preview-${width}.png`});
    if (width > 800) {
      await click("#review-order");
      await demo.locator(".file-review").waitFor();
      await click("#close");
    }
    await click('[data-node="topic:order.cancelled"]');
    await demo.locator("dialog .confidence-note").first().waitFor();
    assert(await demo.locator("dialog").evaluate(d => d.scrollWidth <= d.clientWidth + 1));
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-confidence-${width}.png`});
    await require("./check-receivers.cjs")(demo.locator("dialog:visible").first());
    assert.match(await demo.locator("dialog .confidence-note").first().innerText(), /Evidence [0-4]\/4/);
    await click('dialog [data-file="orders/api.py"]');
    assert.match(await demo.locator(".file-review").innerText(), /2 other services/);
    await click("#close");
    await demo.locator("[name=project-type]").selectOption("Frontend");
    assert.match(await demo.locator("#project-advice").innerText(),/component usage/);
    assert.equal(await demo.locator("#project-advice [data-page]").getAttribute("data-page"),"api");
    await route("runtime");
    await click("#runtime-check button");
    await demo.locator("#results").getByText("unseen",{exact:true}).first().waitFor();
    assert.equal(await demo.locator("#history, #keep-draft").count(),0);
    await route("files");
    await demo.locator("#files [name=query]").fill("api.py");
    if (width===320) {
      const language=demo.locator("#files [name=language]");
      await language.waitFor();
      assert((await language.boundingBox()).width>=140,"Show the entire language filter label");
    }
    await click("#files button");
    assert.equal(await demo.locator(".file-row").count(), 1);
    await click(".file-row");
    await click('dialog [data-file="orders/tests/test_cancel.py"]');
    await click("[data-back]");
    await click("#close");
    await route("health");
    await click('.tile[data-status="tests"]');
    await demo.locator('.file-row[data-file="orders/tests/test_cancel.py"] .test-file').waitFor();
    assert.equal(await demo.locator(".file-row").count(), 1);
    await click(".file-row");
    await demo.locator(".file-review .test-details").getByText("Test file").waitFor();
    await click("#close");
    await route("health");
    await click('[data-section="debt"]');
    await route("symbols");
    await demo.locator("#filter [name=query]").fill("cancelOrder");
    await click("#filter button");
    await click('[data-node-impact="python:orders/api.py.cancel_order"]');
    await demo.locator("dialog h2").getByText(/Impact/).waitFor();
    await click("#close");
    await click('[data-node="python:orders/api.py.cancel_order"]');
    await click("#close");
    await route("architecture");
    await click('[data-section="architecture"]');
    await click('.lanes [data-unit="shipping/"]');
    assert.equal(await demo.locator(".focus-unit strong").innerText(), "shipping");
    await click(".focus-unit [data-folder]");
    await demo.locator('.file-row[data-file="shipping/listener.py"]').waitFor();
    await route("services");
    if (await demo.locator(".service-map").count()) await click("[data-list]");
    await click('[data-service="orders/"]');
    await demo.locator(".service-map").waitFor();
    await click("#view [data-folder]");
    await demo.locator('.file-row[data-file="orders/api.py"]').waitFor();
    await route("directory");
    await demo.getByText("My team",{exact:true}).waitFor();
    assert.equal(await demo.locator("[data-edit-repos],[data-delete-workspace],[data-remove],script[src*='web.workspaces']").count(),0);
    const localGuide = demo.getByRole("link",{name:/How to add or remove repositories/});
    assert.equal(await localGuide.getAttribute("href"),"small-team.html#change-a-saved-workspace");
    assert.equal(await localGuide.getAttribute("target"),"_top");
    await click('[data-do=repo-map][data-value=orders]');
    await demo.getByRole("heading",{name:"Links for orders"}).waitFor();
    assert.equal(await demo.locator(".dir-edge").count(),3);
    assert.equal(await demo.locator(".dir-edge").filter({hasText:"service-http:POST orders/v1/orders/cancel"}).count(),1);
    await route("map");
    await click('[data-do=level][data-value=team]');
    await click('[data-do=focus][data-value="team:shop/shipping"]');
    await demo.getByRole("heading",{name:"Links for shop/shipping"}).waitFor();
    await demo.locator(".dir-filters [name=kind]").selectOption("event");
    await demo.locator(".dir-filters [name=depth]").selectOption("2");
    await demo.locator(".dir-filters [name=direction]").selectOption("dependencies");
    await click(".dir-filters [type=submit]");
    assert.equal(await demo.locator(".dir-edge").count(),1);
    assert.equal(await demo.locator(".dir-network path").count(),1);
    assert.equal(await demo.locator(".dir-network path").getAttribute("stroke-width"),"4.0");
    await click('.dir-proof [data-file="orders/api.py"]');
    await demo.locator(".file-review mark").getByText(/broker.publish/).waitFor();
    await click("#close");
    await click('[data-do=level][data-value=service]');
    await demo.locator(".dir-network").waitFor();
    await click('[data-do=level][data-value=unresolved]');
    await demo.getByText("Unresolved targets",{exact:true}).waitFor();
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1));
    await route("connections");
    await require("./check-connections.cjs")(demo,async()=>{
      if (process.env.DEMO_SHOTS) {
        await demo.locator("body").evaluate(b=>b.ownerDocument.defaultView.scrollTo(0,0));
        await page.screenshot({path:`/tmp/dv-connections-${width}.png`});
        await demo.locator("#connection-view").screenshot({path:`/tmp/dv-pairs-${width}.png`});
      }
    },page);
    assert.equal(await demo.locator("[data-pick], [data-export-page], [data-refresh]").count(), 0);
    await route("links");
    await demo.locator("#filter [name=relation]").selectOption("consumes");
    await click("#filter button");
    await demo.locator(".legend").getByText(/Showing 2 of 2/).waitFor();
    assert.equal(await demo.locator("[data-pick], [data-export-page], [data-refresh]").count(),0);
    await click('[data-zoom="0.75"]');
    await route("database");
    await require("./check-database.cjs")(demo,async()=>{
      if (process.env.DEMO_SHOTS) await page.screenshot({path:`/tmp/dv-database-${width}.png`});
    });
    await route("batches");
    await require("./check-batches.cjs")(demo);
    await route("api");
    await demo.locator("#catalog-title").getByText("Exposed APIs").waitFor();
    await click('.catalog-operation[data-method="POST"] summary');
    await click('.catalog-operation[open] [data-file="orders/api.py"]');
    await demo.locator(".file-review mark").getByText(/@app.post/).waitFor();
    await click("#close");
    await click('[data-catalog-section="outbound"]');
    await demo.locator(".catalog-operation summary").getByText("https://wms.example/release").waitFor();
    assert.equal(await demo.locator(".catalog-operation").count(), 3);
    await demo.locator(".catalog-operation summary").getByText("http://orders/v1/orders/cancel",{exact:true}).waitFor();
    await demo.locator('#catalog-filter [name=unresolved]').check();
    await demo.locator(".catalog-status").getByText("No matches", {exact:true}).waitFor();
    await click("[data-catalog-reset]");
    await demo.locator(".catalog-operation").first().waitFor();
    await demo.locator('#catalog-filter [name=method]').selectOption("GET");
    await demo.locator(".catalog-status").getByText("No matches", {exact:true}).waitFor();
    await click("[data-catalog-reset]");
    await click('[data-catalog-section="topics"]');
    await demo.locator("#catalog-filter input[type=search]").fill("order.cancelled");
    await click("#catalog-filter button.primary");
    await demo.locator(".catalog-count").getByText("3 sources", {exact:true}).waitFor();
    await click(".catalog-operation summary");
    assert.deepEqual(await demo.locator(".catalog-evidence-role").allTextContents(), ["Publisher", "Consumer", "Consumer"]);
    await demo.locator('#catalog-filter [name=role]').selectOption("Consumer");
    await demo.locator(".catalog-count").getByText("2 sources", {exact:true}).waitFor();
    await demo.locator('#catalog-filter [name=scope]').selectOption("@warehouse");
    await demo.locator(".catalog-count").getByText("1 source", {exact:true}).waitFor();
    await click(".catalog-operation summary");
    await click('.catalog-operation [data-file="warehouse/release.py"]');
    await demo.locator(".file-review mark").getByText(/@broker.subscriber/).waitFor();
    await click("#close");
    await demo.getByLabel("Include test code").check();
    await demo.locator(".catalog-count").getByText("1 source", {exact:true}).waitFor();
    assert.equal(await demo.getByLabel("Include test code").isChecked(), true);
    await click("[data-catalog-reset]");
    await demo.locator('#catalog-filter [name=role]').selectOption("Observed publisher");
    const observedTopic=demo.locator(".catalog-operation").filter({hasText:"commerce/shipment.dispatched"});
    await observedTopic.locator("summary").click();
    assert.deepEqual(await observedTopic.locator(".catalog-evidence-role").allTextContents(), ["Observed publisher"]);
    await observedTopic.locator('[data-file="partners/rules.contextvoyage.jsonl"]').click();
    await demo.locator(".file-review mark").filter({hasText:/observed_publish/}).waitFor();
    assert.doesNotMatch(await demo.locator(".file-review mark").innerText(), /observed_consume/);
    await click("#close");
    await click("[data-catalog-reset]");
    for (const [id, title] of [["rpc", "gRPC"], ["schemas", "Schemas"]]) {
      await click(`[data-catalog-section="${id}"]`);
      await demo.getByRole("heading", {name: title, exact:true}).waitFor();
      await demo.locator(".catalog-status").getByText("No matches", {exact:true}).waitFor();
    }
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1));
    await route("review");
    assert.equal(await demo.locator("#published-input, #published-callers, #review-mode, #published-file").count(),0,
      "Private downloads and staged reviews require the local Git dashboard");
    const example = demo.locator("#sample-result"), steps = demo.locator(".sample-steps");
    await example.getByText(/2 previous consumers/).waitFor();
    assert.equal(await example.locator(".consumer-row").count(), 2);
    assert.match(await example.innerText(), /0 current consumers/);
    await example.getByText("Visible index only", {exact:true}).waitFor();
    for (const [name, path] of [["shipping", "shipping/listener.py"],["warehouse","warehouse/release.py"]]) {
      const consumer = example.locator(".consumer-row").filter({hasText:path});
      assert.match(await consumer.innerText(), new RegExp("Accountable team · "+name, "i"));
      assert.match(await consumer.innerText(), new RegExp("File reviewer · @shop/"+name));
      await consumer.locator("summary").click();
      await consumer.locator("mark").getByText(/subscriber.*order.cancelled/).waitFor();
      await consumer.locator("summary").click();
    }
    await example.locator(".sample-next summary").click();
    await example.locator(".sample-next mark").getByText(/cancel_order/).waitFor();
    assert.ok(await demo.locator("body").evaluate(b=>b.scrollWidth<=b.clientWidth+1), "event review fits");
    if (process.env.DEMO_SHOTS) await page.screenshot({path:`/tmp/contextvoyage-event-review-${width}.png`});
    await steps.getByText("Orders only").click();
    assert.ok(await steps.getByText("Orders only").evaluate(b=>b===b.ownerDocument.activeElement));
    await example.getByText("0 current consumers", {exact:true}).waitFor();
    await example.getByText("Visible index only", {exact:true}).waitFor();
    assert.equal(await example.locator(".consumer-row").count(), 0);
    await page.keyboard.press("ArrowRight");
    await example.getByText("1 current consumer", {exact:true}).waitFor();
    await steps.getByText("With Warehouse").click();
    assert.ok(await steps.getByText("With Warehouse").evaluate(b=>b===b.ownerDocument.activeElement));
    await example.getByText("2 current consumers", {exact:true}).waitFor();
    await page.keyboard.press("End");
    await example.getByText(/1 parse error/).waitFor();
    await example.getByText("at least 1 current consumer").waitFor();
    assert.equal(await example.locator(".consumer-row").count(),1);
    await example.locator(".sample-error summary").press("Enter");
    await example.locator(".sample-error mark").getByText(/def cancel_shipment/).waitFor();
    await steps.getByText("Publisher parse error").click();
    await example.getByText("Current consumers unavailable").waitFor();
    await example.getByText("Partial evidence").waitFor();
    assert.equal(await example.locator(".consumer-row").count(),2);
    assert.doesNotMatch(await example.innerText(), /Previous only|0 current consumers/);
    await example.locator(".sample-error summary").click();
    await example.locator(".sample-error mark").getByText(/def broken/).waitFor();
    await steps.getByText("Payload key renamed").click();
    await example.getByText("2 current consumers", {exact:true}).waitFor();
    await example.getByText("Removed keys · order_id").waitFor();
    await example.getByText("Added keys · id").waitFor();
    await example.getByText("Removed nested fields · parcel.zone").waitFor();
    await example.getByText("Added nested fields · parcel.region").waitFor();
    await example.getByText("Literal type · parcel.weight · number → string").waitFor();
    const publisher = example.locator(".notice details").filter({hasText:"orders/api.py:"});
    const subscriber = example.locator(".notice details").filter({hasText:"shipping/listener.py:"});
    await publisher.locator("summary").click();
    await publisher.locator("mark").filter({hasText:/broker.publish.*"id".*order_id/}).waitFor();
    await example.getByText(/Possible read of order_id/).waitFor();
    await subscriber.locator("summary").click();
    await subscriber.locator("mark").filter({hasText:/event\["order_id"\]/}).waitFor();
    if (process.env.DEMO_SHOTS) {
      const viewport = page.viewportSize();
      if (width < 600) await page.setViewportSize({width, height:1500});
      const notice = example.locator(".notice");
      await notice.evaluate(node => node.scrollIntoView({block:"center"}));
      await notice.screenshot({path:`/tmp/contextvoyage-payload-${width}.png`});
      await page.setViewportSize(viewport);
    }
    assert.ok(await demo.locator("body").evaluate(b=>b.scrollWidth<=b.clientWidth+1), "payload review fits");
    await steps.getByText("Publisher removed").click();
    await example.getByText(/2 previous consumers/).waitFor();
    await demo.getByRole("button", {name:"Build review draft", exact:true}).click();
    const summary = demo.getByRole("heading", {name:"Change review summary", exact:true});
    await summary.waitFor();
    assert.equal(await summary.evaluate(h => h === document.activeElement), true);
    await demo.getByRole("heading", {name:"Who to involve", exact:true}).waitFor();
    await demo.locator(".review-findings").getByText(/^shop\/warehouse · CODEOWNERS/).waitFor();
    await demo.getByText(/Totals use the current index/).waitFor();
    assert.match(await demo.locator(".review-guidance").innerText(), /Commerce sample/);
    assert.match(await demo.locator(".review-guidance").innerText(), /No full working-tree scan\. New callers may be missing/);
    assert.deepEqual(await demo.locator("#team-review-output .review-counts strong").allTextContents(), ["2", "2", "1", "0"]);
    await demo.locator("#team-review-output").getByText(/Confirm before_dispatch, paid/).first().waitFor();
    const mapping = demo.locator("#team-review-output summary").filter({hasText:"Check capability mapping · topic:order.cancelled"});
    await mapping.click();
    await demo.locator("#team-review-output pre").getByText(/capability:REPLACE_ME/).first().waitFor();
    await mapping.click();
    // Saved reviews contain private evidence. Editor links depend on local paths and handlers.
    assert.equal(await demo.locator('#history, a[href^="cursor:"], a[href^="vscode:"]').count(),0);
    // Regeneration and undo require a private editable draft.
    assert.equal(await demo.locator("#applyDraft, #undoDraft").count(), 0);
    // This file picker uses a current snapshot. Separate read-only cases above model former subscribers.
    // An arbitrary Git selection or workspace mutation needs a private index. Policy inputs use the Impact examples.
    assert.equal(await demo.locator(".previous-contracts").count(), 0);
    // The sample offers precomputed file sets. Live Git status and indexed-file search require a private workspace.
    assert.equal(await demo.locator("#saveReview, #markdown, #review-git-files, #review-file-search, #loadNotes, #draft [name=manifest]").count(), 0);
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1));
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-review-${width}.png`});
    await demo.getByRole("button", {name:"Preview draft", exact:true}).click();
    await demo.locator("#team-markdown pre").getByText(/Team change review/).waitFor();
    await click('#results [data-file="warehouse/release.py"]');
    await demo.locator(".file-review mark").first().waitFor();
    await click("dialog [data-draft-path]");
    await demo.locator("#team-review-output > .panel > p").getByText("warehouse", {exact:true}).waitFor();
    const paths = demo.getByLabel("Sample changed files", {exact:true});
    assert.equal(await paths.inputValue(), "warehouse/release.py");
    assert.ok(await demo.locator(".review-scope").evaluate(el => el.open));
    await paths.selectOption({label:"orders/api.py + shipping/listener.py"});
    await demo.locator("#previousReview").getByText(/File selection changed/).waitFor();
    await click("#draft button");
    await demo.locator("#team-review-output").getByText("orders, shipping", {exact:true}).waitFor();
    await route("planner");
    assert.ok(await demo.locator("#ticket-text").evaluate(e=>e.readOnly));
    await demo.locator(".planner-side").getByText("topic:order.revoked").waitFor();
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1));
    if (process.env.DEMO_SHOTS) {
      await demo.locator("#planner-output").evaluate(el=>el.scrollIntoView({block:"start"}));
      await page.screenshot({path: `/tmp/contextvoyage-planner-${width}.png`});
    }
    await click("#planner-status button");
    await demo.locator("#planner-review").getByText("Blocked",{exact:true}).first().waitFor();
    await click('[data-stage="simulation"]');
    await click('.planner-target [data-file="shipping/listener.py"]');
    await demo.locator(".file-review mark").first().waitFor();
    await click("#close");
    await click('[data-stage="analysis"]');
    await click('#planner-analysis [data-node="topic:order.cancelled"]');
    await demo.locator("dialog[open]").waitFor();
    await click("#close");
    await click('[data-stage="review"]');
    await demo.locator("#planner-review").getByText("Blocked",{exact:true}).first().waitFor();
    assert.equal(await demo.locator("[data-ticket-export]").count(),3);
    await demo.locator("#simulation").selectOption("remove");
    await click("#planner .primary");
    await demo.locator("#planner-simulation .removal-impact").waitFor();
    await demo.locator("#simulation").selectOption("none");
    await click("#planner .primary");
    await demo.locator("#planner-analysis").getByText(/Suggested tests/).first().waitFor();
    await route("impact");
    const proposal = demo.locator("#impact-proposal");
    const files = demo.locator("#impact-files");
    assert.equal(await files.isVisible(), false);
    await proposal.getByRole("button", {name:"Analyze proposal"}).click();
    await demo.locator("#results").getByText("Blocked", {exact:true}).last().waitFor();
    await demo.getByText("Blocking policy · partners/rules.contextvoyage.jsonl:2", {exact:true}).click();
    await demo.locator(".impact-policy pre").getByText(/Fictional warehouse policy 42/).waitFor();
    await click(".impact-policy [data-file]");
    await demo.locator(".file-review h2").getByText("partners/rules.contextvoyage.jsonl").waitFor();
    await click("#close");
    const capability = proposal.getByLabel("Capability (optional)");
    await demo.locator("#impact-requirement").selectOption("Can a paid order be partially cancelled?");
    await proposal.getByRole("button", {name:"Analyze proposal"}).click();
    await demo.locator("#results").getByText(/These matches are suggestions/).waitFor();
    assert.equal(await demo.locator("#results .bad").count(), 0);
    await capability.selectOption("capability:partial order cancellation");
    await proposal.getByRole("button", {name:"Analyze proposal"}).click();
    await demo.locator("#results").getByText("Blocked", {exact:true}).last().waitFor();
    await demo.locator("#results").getByText(/No matching rule/).waitFor();
    await demo.locator("#impact-requirement").selectOption("Do not allow partial order cancellation");
    await proposal.getByRole("button", {name:"Analyze proposal"}).click();
    await demo.locator("#results").getByText(/wording appears negative/).waitFor();
    assert.equal(await demo.locator("#results .bad").count(), 0);
    await capability.selectOption("");
    await demo.locator("#impact-requirement").selectOption("Allow partial order cancellation");
    await demo.getByLabel("Order conditions").selectOption("paid");
    assert.equal(await demo.locator("#results h2").count(), 0);
    await proposal.getByRole("button", {name:"Analyze proposal"}).click();
    await demo.locator("#results").getByText("Needs confirmation", {exact:true}).first().waitFor();
    assert.equal(await demo.locator("#results .bad").count(), 0);
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1), "proposal impact");
    await demo.locator("#results").getByText(/Missing conditions/).waitFor();
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-proposal-${width}.png`});
    const removal = proposal.getByLabel("Proposed removal (optional)");
    await removal.selectOption("topic:order.cancelled");
    await proposal.getByRole("button", {name:"Analyze proposal"}).click();
    await demo.locator(".removal-impact").getByText(/2 other services/).waitFor();
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1), "removal impact");
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-removal-${width}.png`});
    await click('.removal-impact [data-file="shipping/listener.py"]');
    await demo.locator(".file-review mark").first().waitFor();
    await click("#close");
    await removal.selectOption("route:POST /v1/orders/cancel");
    await proposal.getByRole("button", {name:"Analyze proposal"}).click();
    await demo.locator(".removal-impact").getByText(/1 other service/).waitFor();
    await click('.removal-impact [data-file="shipping/listener.py"]');
    await demo.locator(".file-review mark").getByText(/requests.post.*orders\/cancel/).waitFor();
    await click("#close");
    await removal.selectOption("");
    await demo.locator("#impact-requirement").selectOption("Audit cancellation endpoint");
    await proposal.getByRole("button", {name:"Analyze proposal"}).click();
    await demo.getByText("Review a suggested route mapping").first().click();
    assert.match(await demo.locator("#results details pre").first().innerText(), /implements/);
    await demo.getByRole("button", {name:"Check changed files"}).click();
    assert.equal(await proposal.isVisible(), false);
    assert.equal(await demo.locator("#results h2").count(), 0);
    assert.equal(await files.locator("textarea, input").count(), 0);
    await demo.getByLabel("Sample changed files").selectOption({label:"orders/api.py + shipping/listener.py"});
    await files.getByRole("button", {name:"Analyze files"}).click();
    assert.match(await demo.locator("#results").innerText(), /Changed services .*orders, shipping/);
    await demo.locator("#results").getByText(/1 other service/).waitFor();
    await demo.locator('#results .impact-citations [data-file="warehouse/release.py"]').click();
    await demo.locator(".file-review mark").getByText(/@broker.subscriber/).waitFor();
    await click("#close");
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1), "file impact");
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-file-impact-${width}.png`});
    await demo.getByRole("button", {name:"Describe a change"}).click();
    assert.equal(await demo.getByLabel("Order conditions").inputValue(), "paid");
    await route("traces");
    await demo.getByText(/order cancellation hit a warehouse timeout in staging/).waitFor();
    await demo.locator("#trace-filter").fill("staging");
    await demo.getByRole("button", {name: /Inspect trace/}).click();
    await demo.locator(".trace-finding").getByText("Deployment unknown").waitFor();
    await demo.getByRole("heading", {name: "Likely failure"}).waitFor();
    await demo.getByRole("heading", {name: "Recorded evidence"}).waitFor();
    await demo.getByRole("heading", {name: "Possible callers in source"}).waitFor();
    await demo.getByText("Caller unverified", {exact: true}).waitFor();
    await demo.getByText("POST https://wms.example/release", {exact: true}).waitFor();
    assert.match(await demo.locator(".trace-events").innerText(), /HTTP 504.*Nearby context/s);
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1), "trace results");
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-incidents-${width}.png`});
    await click('#results [data-file="warehouse/release.py"]');
    assert.match(await demo.locator(".file-review mark").innerText(), /requests.post/);
    await click("#close");
    await route("search");
    // Regular expressions use the optional local RE2 engine. The public demo has no server.
    assert.equal(await demo.locator('#search [name=mode] option[value="regex"]').count(), 0);
    await demo.locator("#search [name=language]").selectOption("Python");
    await demo.locator("#search textarea").fill("CANCEL_ORDER");
    await demo.locator("#search [name=whole_words]").check();
    await demo.locator("#search [name=folder]").fill("orders");
    await demo.locator("#search [name=masks]").fill("*.py,!test_*.py");
    await click("#search button");
    await demo.locator("#results mark").getByText("cancel_order", {exact:true}).waitFor();
    assert.equal(await demo.locator("#results .search-file").count(), 1);
    await demo.locator("#search [name=match_case]").check();
    await click("#search button");
    await demo.getByText("No matches in retained source for this scope.").waitFor();
    await demo.locator("#search [name=match_case]").uncheck();
    await demo.locator("#search textarea").fill('async def cancel_order(order_id):\n    await');
    await click("#search button");
    await demo.locator("#results mark").getByText("await", {exact:true}).waitFor();
    assert.ok(await demo.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1), "search results");
    assert.equal(await demo.locator("#results [data-copy]").getAttribute("data-copy"), "orders/api.py:2");
    if (process.env.DEMO_SHOTS) await page.screenshot({path: `/tmp/contextvoyage-search-${width}.png`});
    await click("#results [data-file]");
    await demo.locator(".file-review mark").getByText(/cancel_order/).waitFor();
    await click("#close");
    await demo.locator("#search [name=mode]").selectOption("keywords");
    await demo.locator("#search textarea").fill("cancel_order");
    await click("#search button");
    await demo.getByRole("heading", {name:"Ranked results"}).waitFor();
    await demo.locator("#results mark").first().waitFor();
    const recent = demo.locator("#search [name=recent]");
    await recent.selectOption(await recent.locator("option").filter({hasText:"CANCEL_ORDER"}).last().getAttribute("value"));
    await demo.locator("#results mark").getByText("cancel_order", {exact:true}).waitFor();
  }
  assert.deepEqual([...visited].sort(), visible.sort(), "Exercise every public dashboard view");
  page.setDefaultTimeout(30000);
}

async function checkEnterprise(page, base) {
  page.setDefaultTimeout(6000);
  const frame = page.frameLocator(".demo-page iframe");
  const click = selector => frame.locator(selector).first().click();
  const fits = async () => assert.ok(await frame.locator("body").evaluate(b => b.scrollWidth <= b.clientWidth + 1));
  for (const width of [1280, 320]) {
    await page.setViewportSize({width, height:850});
    await page.goto(base);
    assert.equal(await page.getByText("Teams and Enterprise", {exact:true}).count(), 0);
    if (await page.locator(".toggle").isVisible()) await page.click(".toggle");
    await page.getByRole("link", {name:"Deployments", exact:true}).click();
    await page.waitForURL("**/products.html");
    await page.click('.product-options a[href="enterprise-dashboard.html"]');
    await frame.getByRole("heading", {name:"Organization", exact:true}).waitFor();
    assert.equal(await frame.locator("progress").getAttribute("value"), "2");
    assert.match(await frame.locator("#view").innerText(), /Deployment · staging/);
    await fits();
    await click('[data-directory-filter="stale"]');
    await frame.locator('.dir-repo').getByText("warehouse",{exact:true}).waitFor();
    assert.equal(await frame.locator(".dir-repo").count(),1);
    assert.equal(await frame.locator("[data-task=filter] select").inputValue(),"stale");
    await click('[data-do=repo-map]');
    await frame.getByRole("heading",{name:"Links for warehouse"}).waitFor();
    await page.goBack();
    await frame.locator('[data-task=filter]').waitFor();
    assert.equal(await frame.locator("[data-task=filter] select").inputValue(),"stale");
    assert.equal(await frame.locator(".dir-repo").count(),1);
    await fits();
    await page.goBack();
    await frame.locator('[data-directory-filter="stale"]').waitFor();
    await click('.metrics [data-page="freshness"]');
    await frame.getByText("Hub synchronization").waitFor();
    await page.waitForURL("**/enterprise-dashboard.html?view=freshness");
    assert.match(await page.title(), /Commerce demo/);
    assert.match(await frame.locator("#view").innerText(), /Waiting for 333/);
    await fits();
    await click('[data-page="services"]:visible');
    await frame.locator('[data-service="orders/"]').waitFor();
    await page.goto(base + "enterprise-dashboard.html?view=directory");
    await frame.getByText("Index health",{exact:true}).first().waitFor();
    const guide=frame.locator("#workspace-guide");
    assert.equal(await guide.getAttribute("href"),"organization.html#remove-ownership-or-delete-a-registration");
    assert.equal(await guide.getAttribute("target"),"_top");
    await click('[data-do=tab][data-value=teams]');
    assert.equal(await frame.locator("[data-deployment], [data-do=remove-repository], [data-do=detach], [data-do=remove-team]").count(),0);
    await click('[data-do=tab][data-value=repositories]');
    await frame.locator(".dir-repo").first().waitFor();
    assert.equal(await frame.locator("[data-do=remove-repository], [data-do=detach]").count(),0);
    await click('[data-do=tab][data-value=teams]');
    await frame.getByText("Team directory",{exact:true}).waitFor();
    await click('[data-do=team-links][data-value="team:shop/shipping"]');
    await frame.locator('[data-peer="team:shop/orders"]').waitFor();
    assert.equal(await frame.locator('#connection-filter [name=first]').inputValue(),"team:shop/shipping");
    await click(".connection-pair summary");
    assert.equal(await frame.locator(".pair-link").count(),2);
    await fits();
    await require("./check-connections.cjs").chooseConnection(frame,"first","team:shop/partners");
    await frame.locator('[data-peer="team:shop/warehouse"] summary').click();
    await frame.locator(".pair-artifact .pair-contract").getByText("s3://commerce-reports/stock.csv").waitFor();
    await click('[data-link-kind="artifact"]');
    await frame.locator('[data-link-kind="artifact"][aria-pressed=true]').waitFor();
    assert.equal(await frame.locator(".connection-pair").count(),1);
    await require("./check-connections.cjs").chooseConnection(frame,"second","team:shop/shipping");
    await frame.getByRole("heading",{name:"No direct connections found"}).waitFor();
    assert.equal(await frame.locator(".connection-pair").count(),0);
    await fits();
    await page.goto(base + "enterprise-dashboard.html?view=directory");
    await click('[data-do=tab][data-value=teams]');
    await frame.locator('[data-task=find-team] input[name=query]').fill("PARTN");
    await click('[data-task=find-team] button[type=submit]');
    await frame.getByText("1 team",{exact:true}).waitFor();
    assert.equal(await frame.locator("[data-do=team-filter]").count(),1);
    await click('[data-do=team-map][data-value="team:shop/partners"]');
    await frame.getByRole("heading",{name:"Links for shop/partners"}).waitFor();
    await frame.locator(".dir-edge").filter({hasText:"artifact:s3://commerce-reports/stock.csv"}).waitFor();
    await frame.locator('[data-task=map] [name=kind]').selectOption("api");
    await click('[data-task=map] button[type=submit]');
    await frame.getByText(/No matching connections/).waitFor();
    await page.goto(base + "enterprise-dashboard.html?view=directory");
    await frame.getByText("Index health",{exact:true}).first().waitFor();
    await click('[data-do=tab][data-value=teams]');
    await click('[data-do=team-filter][data-value="shop/orders"]');
    assert.equal(await frame.locator(".dir-repo").count(),1);
    await click('[data-do=tab][data-value=jobs]');
    await frame.getByText("Indexing jobs",{exact:true}).waitFor();
    await frame.getByText(/CI publishers run independently/).waitFor();
    assert.equal(await frame.locator(".dir-repo").count(),4);
    assert.equal(await frame.locator("[data-do=queue],[data-do=queue-all],[data-do=cancel],[data-do=repo],[data-do=assign],input[type=password]").count(),0);
    await fits();
    await click('[data-do=tab][data-value=overview]');
    await click('[data-do=open-map][data-value=team]');
    await frame.locator('.dir-network [data-value="team:shop/orders"]').waitFor();
    await fits();
    await page.goto(base + "enterprise-dashboard.html?view=health");
    await frame.getByRole("heading", {name:"Review queue",exact:true}).waitFor();
    await frame.locator("#view summary").filter({hasText:/^By service/}).click();
    await frame.locator('[data-area="orders"]').getByText(/code .* tests .* errors/).waitFor();
    await click('[data-section="debt"]');
    await frame.getByRole("heading", {name:"Technical debt",exact:true}).waitFor();
    await fits();
    await page.goto(base + "enterprise-dashboard.html?view=batches");
    await frame.locator(".batch-operation summary").getByText("nightlyStock",{exact:true}).waitFor();
    await frame.getByLabel("Team",{exact:true}).selectOption("team:shop/partners");
    await frame.locator(".catalog-status").getByText("No matches",{exact:true}).waitFor();
    await click('[data-catalog-section="files"]');
    await frame.locator(".catalog-count").getByText("1 source",{exact:true}).waitFor();
    await fits();
    await page.goto(base + "enterprise-dashboard.html?view=api");
    await frame.getByRole("heading", {name:"Exposed APIs", exact:true}).waitFor();
    await click('[data-catalog-section="topics"]');
    await frame.locator(".catalog-count").getByText("3 sources", {exact:true}).waitFor();
    const team = frame.getByLabel("Team",{exact:true});
    await team.selectOption("team:shop/shipping");
    await frame.locator(".catalog-count").getByText("1 source",{exact:true}).waitFor();
    if (width>800) await click('nav [data-page="files"]');
    else await frame.locator("#sections").selectOption("files");
    await frame.locator('.file-row[data-file="shipping/listener.py"]').waitFor();
    assert.equal(await team.inputValue(),"team:shop/shipping");
    assert.equal(await frame.locator('.file-row[data-file^="orders/"]').count(),0);
    await fits();
    await require("./check-enterprise-filters.cjs")(frame,true,page);
    await page.goto(base + "enterprise-dashboard.html?view=review");
    assert.match(await frame.locator(".publication-list").innerText(), /Expected 333333333333 · Indexed aaaaaaaaaaaa/);
    await click("#onlyPending");
    assert.equal(await frame.locator('[data-pending]:visible').count(), 2);
    await click("#draft button");
    await frame.getByText("Repository coverage", {exact:true}).waitFor();
    await click("#issuesOnly");
    assert.equal(await frame.locator('[data-issue]:visible').count(), 1);
    await click('[data-issue="true"] summary');
    assert.match(await frame.locator("[data-issue=true]").innerText(), /Indexed · aaa/);
    assert.equal(await frame.locator('input[type=file], #saveNotes, #saveReview, .migration').count(), 0);
    await fits();
    await click('#results [data-file="shipping/listener.py"]');
    await click('[data-draft-path="shipping/listener.py"]');
    await frame.getByRole("heading",{name:"Review evidence",exact:true}).waitFor();
    assert.equal(await frame.locator('#draft [name="paths"]').inputValue(),"shipping/listener.py");
    await page.click('.demo-bar a[href="review-portal.html"]');
    await frame.locator("#screen > input").fill("blocked");
    assert.equal(await frame.locator("#screen section").count(), 1);
    await click("#screen details summary");
    assert.match(await frame.locator("#screen").innerText(), /Partial reservations/);
    assert.equal(await frame.locator('#login, #logout, input[type=password], #screen form').count(), 0);
    await fits();
    await click("#timeline");
    await page.waitForURL("**/review-portal.html?view=timeline");
    await page.reload();
    const filter = frame.getByRole("textbox", { name: "Filter by artifact, repository or reference" });
    await filter.fill("no-such-commerce-artifact");
    await frame.getByText("No visible matches.").waitFor();
    await filter.clear();
    const time = frame.locator("input[type=datetime-local]");
    await time.fill("2026-09-21T16:00");
    await frame.getByText("No visible matches.").waitFor();
    await frame.getByRole("button", {name:/Use sample incident/}).click();
    assert.equal(await time.inputValue(), "2026-09-21T14:13");
    assert.equal(await frame.locator("#screen .panel").count(), 4);
    await fits();
    await click("#impact");
    await click("#screen form button");
    await click('#screen button:has-text("warehouse/release.py")');
    await frame.locator("dialog[open]").waitFor();
    await click("#close");
    await click("#search");
    await frame.locator("#screen input").fill("cancel_order");
    await click("#screen form button");
    await click('#screen button:has-text("orders/api.py")');
    assert.match(await frame.locator("dialog pre").innerText(), /cancel_order/);
    await click("#close");
    await click("#registry");
    await frame.locator("#screen details").first().waitFor();
    await page.click('.demo-bar a[href="dashboard.html"]');
    await frame.locator("#review-order").waitFor({state:"attached"});
  }
  page.setDefaultTimeout(30000);
}
