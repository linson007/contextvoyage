// Local verification only. Requires npm ci --prefix site and a test browser.
const { chromium, webkit } = require("../../site/node_modules/playwright-core");
const { pathToFileURL } = require("node:url");
const { join } = require("node:path");
const assert = require("node:assert/strict");
const fs = require("node:fs");

(async () => {
  const engine=process.env.REVIEW_BROWSER||"chrome";
  assert.ok(["chrome","webkit"].includes(engine));
  const browser = engine==="webkit" ? await webkit.launch() : await chromium.launch({ channel: "chrome", headless: true });
  const tab=engine==="webkit" && process.platform==="darwin" ? "Alt+Tab" : "Tab";
  const audit=process.env.AUDIT_COMMERCE ? require("../../site/check-accessibility.cjs") : null;
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("request", r => {
      if (!r.url().startsWith("file:")) errors.push(r.url());
    });
    const base = pathToFileURL(join(__dirname, "review.html")).href;
    await page.goto(base);
    assert.equal(await page.locator("article:visible").getAttribute("id"), "s20");
    const sections = await page.locator("article").count();
    let taskChecks=0;
    assert.equal(sections, 24);
    assert.equal(await page.locator("nav a").count(),sections);
    assert.equal(await page.locator("main > select option").count(),sections);
    // Exercise hover, including the decorative arrows left for manual review by axe.
    const linkContrast = async () => {
      const pairs = await page.locator("nav span").evaluateAll(labels => {
        const lightness = rgb => {
          const [r,g,b]=rgb.match(/[\d.]+/g).map(Number).map(n=>n/255)
            .map(c=>c<=.04045?c/12.92:((c+.055)/1.055)**2.4);
          return .2126*r+.7152*g+.0722*b;
        };
        return labels.map(el => {
          let bg = el;
          while (getComputedStyle(bg).backgroundColor === "rgba(0, 0, 0, 0)") bg=bg.parentElement;
          const high=lightness(getComputedStyle(bg).backgroundColor);
          const low=lightness(getComputedStyle(el).color);
          return (high+.05)/(low+.05);
        });
      });
      assert.ok(pairs.length===sections && pairs.every(r=>r>=4.5), JSON.stringify(pairs));
      return Math.min(...pairs);
    };
    const plain=await linkContrast();
    await page.locator("nav a:not([aria-current])").first().hover();
    const hover=await linkContrast();
    await page.locator("nav a[aria-current]").hover();
    const selected=await linkContrast();
    console.log("Minimum navigation contrast", {plain,hover,selected});
    await page.mouse.move(0,0);
    const previous=await page.locator("#comparison .series.previous strong").innerText();
    const candidate=await page.locator("#comparison .series.candidate strong").innerText();
    assert.equal(previous,"69.6");
    assert.ok((await page.locator("#s20 > p").first().innerText()).includes(candidate+"/100"));
    for (const href of await page.locator("a").evaluateAll(links => links.map(a => a.getAttribute("href")))) {
      if (href.startsWith("#")) assert.equal(await page.locator(href).count(), 1, href);
      else if (!href.startsWith("https:")) assert.ok(fs.existsSync(join(__dirname, href.split("#")[0])), href);
    }
    async function keyboard(panel,min=8) {
      const controls=panel.locator("button:visible, select:visible, input:visible");
      const n=await controls.count();
      assert.ok(n>=min);
      await controls.first().focus();
      const verify=async i=>{
        const box=controls.nth(i);
        const result=await box.evaluate(el=>{
          const r=el.getBoundingClientRect();
          const top=document.querySelector("header").getBoundingClientRect().bottom;
          const picker=document.querySelector("main>select");
          const edge=getComputedStyle(picker).position==="sticky"?Math.max(top,picker.getBoundingClientRect().bottom):top;
          const mid=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
          return [document.activeElement===el,mid===el, r.top>=edge-1 && r.bottom<=innerHeight+1,Math.round(r.top),Math.round(edge)];
        });
        assert.deepEqual(result.slice(0,3),[true,true,true],JSON.stringify({width:page.viewportSize().width,i,result}));
      };
      for(let i=1;i<n;i++) {
        await page.keyboard.press(tab);
        await verify(i);
      }
      // Move the focused field to the top of the page, then tab backwards.
      await controls.last().evaluate(el=>el.scrollIntoView({block:"start"}));
      for(let i=n-2;i>=0;i--) {
        await page.keyboard.press('Shift+'+tab);
        await verify(i);
      }
    }
    async function capture(panel,width,file) {
      if(!process.env.REVIEW_PREVIEWS)return;
      const height=Math.ceil((await panel.boundingBox()).height);
      await page.setViewportSize({width,height:Math.max(860,height+320)});
      await panel.evaluate(el=>el.scrollIntoView({block:"center"}));
      await panel.screenshot({path:join(process.env.REVIEW_PREVIEWS,file+width+".png")});
      await page.setViewportSize({width,height:860});
    }
    for (const width of [1366, 390, 320]) {
      await page.setViewportSize({ width, height: 860 });
      // Open the exact destinations linked from the assessment and the workflow guide.
      for(const section of ["compare-a-private-branch","eight-menus-on-museum","storage-by-team-size","engineering-verification"]){
        const target="#s22-"+section;
        await page.goto(base+"#s22");
        await page.locator('#s22 a[href="'+target+'"]').first().click();
        await page.waitForFunction(id=>{
          const heading=document.querySelector(id);
          const nav=document.querySelector("nav a[aria-current]");
          const picker=document.querySelector("main>select");
          const header=document.querySelector("header").getBoundingClientRect().bottom;
          const offset=Math.max(header,picker.getBoundingClientRect().bottom);
          const box=heading.getBoundingClientRect();
          return location.hash===id && nav.hash==="#s22" && picker.value==="#s22" &&
            box.top>=offset-1 && box.bottom<innerHeight;
        },target,{timeout:3000});
      }
      for (let i = 0; i < sections; i++) {
        const id = "s" + String(i).padStart(2, "0");
        await page.goto(base + "#" + id);
        await page.locator("#" + id).waitFor({ state: "visible", timeout: 3000 });
        await page.waitForFunction(() =>
          document.querySelector("article:not([hidden]) h1").getBoundingClientRect().top >=
          document.querySelector("header").getBoundingClientRect().bottom, null, { timeout: 3000 });
        assert.equal(await page.locator("article:visible").count(), 1);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), id);
        await page.waitForFunction(() => [...document.querySelectorAll("article:not([hidden]) pre, article:not([hidden]) .table")]
          .every(el=>el.clientWidth>0 && el.scrollWidth>el.clientWidth+1
            ? el.tabIndex===0 && el.getAttribute("aria-label") && el.getAttribute("role")==="group"
            : !el.hasAttribute("tabindex")),null,{timeout:3000});
        if(i===18 && width<400){
          const block=page.locator("#s18 pre[tabindex='0']").first();
          await block.focus();
          await page.keyboard.press("ArrowRight");
          await page.waitForFunction(()=>document.activeElement.matches("pre")&&document.activeElement.scrollLeft>0,null,{timeout:2000});
          await page.keyboard.press("ArrowLeft");
          await page.waitForFunction(()=>document.activeElement.matches("pre")&&document.activeElement.scrollLeft===0,null,{timeout:2000});
        }
        if(audit)await audit(page,id);
        if (process.env.REVIEW_PREVIEWS && [0, 15, 16, 20, 21, 22, 23].includes(i)) {
          await page.screenshot({ path: join(process.env.REVIEW_PREVIEWS, "reader"+width+"-"+i+".png") });
        }
        if (i === 16 || i === 21) {
          const filters = i===16 ? [["P0",1], ["P1",12], ["P2",7]] :
            [["Delivered",11], ["Field",6], ["Lab",3]];
          for (const [label, count] of [...filters, ["All",20]]) {
            await page.getByRole("button", { name: label, exact: true }).click();
            assert.equal(await page.locator(".tickets tbody tr:visible").count(), count);
          }
        }
        if (i===22) {
          await page.waitForFunction(() => {
            const image=document.querySelector("#s22 picture img");
            return image?.complete && image.naturalWidth>0 && (image.naturalWidth<560)===(window.innerWidth<=560);
          },null,{timeout:3000});
          const journey=page.locator("#release-examples");
          const selection=journey.getByLabel("Recorded example");
          const evidence=name=>JSON.parse(fs.readFileSync(join(__dirname,"implementation","evidence",name+".json"),"utf8"));
          const after=evidence("developers").developers.flatMap(d=>d.after);
          const cases=[...evidence("published").rows,...after];
          const visible=names=>names.length ? names.map(n=>n[0].toUpperCase()+n.slice(1)).join(", ") : "None visible";
          assert.equal(await selection.locator("option").count(),cases.length);
          await selection.selectOption("0");
          for(const [n,row] of cases.entries()){
            assert.equal(await selection.inputValue(),String(n));
            const values=await journey.locator("strong").allInnerTexts();
            const current=row.private_current?visible(row.private_current):row.local===null?"Unknown":"None visible";
            assert.deepEqual(values,[visible(row.prior??row.published),current]);
            assert.match(await journey.locator(".sides b").last().innerText(),new RegExp(row.mode));
            assert.equal(await journey.locator(".explain b").innerText(),row.summary);
            const legend=await journey.locator(".legend").innerText();
            assert.ok(legend.includes(row.status==="matched_base"?"base matches":"base differs"));
            const gap=row.relevant_gap??row.gaps?.[0];
            if(gap)assert.ok(legend.includes(gap.replaceAll("_"," ")));
            assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
            await journey.getByRole("button",{name:"Next"}).click();
          }
          assert.equal(await selection.inputValue(),"0");
          await journey.getByRole("button",{name:"Previous"}).click();
          assert.equal(await selection.inputValue(),"12");
          await selection.selectOption("4");
          assert.equal(await journey.locator("strong").last().innerText(),"Unknown");
          await keyboard(journey,3);
          await selection.selectOption("0");
          await capture(journey,width,"journey");
        }
        if(i===22){
          const panel=page.locator("#task-study");
          const dir=join(__dirname,"implementation","evidence");
          const answerKey=JSON.parse(fs.readFileSync(join(dir,"museum.json"),"utf8"));
          const inputs=["coding","labeled"].map(key=>fs.readFileSync(join(dir,key+".jsonl"),"utf8").trim().split("\n").map(line=>JSON.parse(line)));
          // Exercise every recorded pair and every group. Compare to disk outside the renderer.
          const inspected=await panel.evaluate(zone=>{
            const get=name=>zone.querySelector('[name="'+name+'"]');
            const choose=(name,value)=>{
              get(name).value=value;
              get(name).dispatchEvent(new Event("change"));
            };
            const values=name=>[...get(name).options].map(o=>o.value);
            const records=[];
            for(const run of values("run")){
              choose("run",run);
              for(const arm of values("arm")){
                choose("arm",arm);
                for(const kind of values("kind")){
                  choose("kind",kind);
                  const names=values("task");
                  const group={run,arm,kind,names,label:get("arm").selectedOptions[0].textContent,
                     summary:zone.querySelector("output").textContent,views:[]};
                  if(kind==="all")for(const name of names){
                    choose("task",name);
                    group.views.push({name,question:zone.querySelector(".question").textContent,
                      label:get("task").selectedOptions[0].textContent,expected:zone.querySelector(".expected").textContent,
                      pair:Array.from(zone.querySelectorAll(".pair>div"),el=>({
                        status:el.querySelector("em").textContent,answer:el.querySelector("div").textContent,
                        cost:el.querySelector("small").textContent,action:el.querySelector("div + span").textContent,
                        patch:el.querySelector("small + small").textContent
                      })),overflow:document.documentElement.scrollWidth>innerWidth});
                  }
                  records.push(group);
                }
              }
            }
            return records;
          });
          const fmt=n=>n.toLocaleString("en-US");
          assert.equal(inspected.length,inputs.length*7*4);
          for(const {run,arm,kind,names,label,summary,views} of inspected){
            const base=new Map(inputs[run].filter(row=>row.arm==="native").map(r=>[r.task,r]));
            const candidate=new Map(inputs[run].filter(row=>row.arm===arm).map(r=>[r.task,r]));
            const subset=Object.keys(answerKey).filter(k=>kind==="all"||
              (kind==="edit"?answerKey[k].edit:kind==="negative"?!answerKey[k].expected.length:
                answerKey[k].expected.length&&!answerKey[k].edit));
            assert.deepEqual(names,subset);
            assert.equal(names.length,({all:24,negative:5,edit:6,positive:13})[kind]);
            const hits=map=>names.filter(k=>map.get(k).passed).length;
            const median=map=>{
              const a=names.map(k=>map.get(k).tokens).sort((x,y)=>x-y),n=Math.floor(a.length/2);
              return fmt(a.length%2?a[n]:(a[n-1]+a[n])/2);
            };
            const gain=names.filter(k=>!base.get(k).passed&&candidate.get(k).passed).length;
            const lost=names.filter(k=>base.get(k).passed&&!candidate.get(k).passed).length;
            assert.equal(summary,'Correct out of '+names.length+' · Native '+hits(base)+' · '+label+' '+hits(candidate)+
              ' · Gained '+gain+', lost '+lost+'. Median tokens per task · '+median(base)+' → '+median(candidate)+'.');
            assert.equal(views.length,kind==="all"?24:0);
            for(const view of views){
              const target=answerKey[view.name],a=base.get(view.name),b=candidate.get(view.name);
              assert.equal(view.overflow,false);
              assert.equal(view.question,target.question);
              assert.ok(!view.label.includes("undefined"));
              assert.ok(view.label.endsWith(a.passed?(b.passed?'Both correct':'Loss'):(b.passed?'Gain':'Both missed')));
              assert.ok(view.expected.endsWith(target.expected.join(", ")||target.status.replaceAll("_"," ")));
              for(const [j,r] of [a,b].entries()){
                const tx=view.pair[j];
                assert.equal(tx.status,r.passed?"Correct":"Miss");
                assert.equal(tx.answer,[(r.response||"No answer").replaceAll("_"," "),r.sites.join(", ")].filter(Boolean).join(" · "));
                assert.equal(tx.cost,fmt(r.tokens)+" tokens · "+r.total_s.toFixed(2)+" s");
                assert.ok(tx.action.startsWith(r.choice));
                if(r.patch_passed!==null&&r.retrieval==="ok")assert.equal(tx.patch,r.patch_passed?"Edit passed":"Edit failed");
              }
              taskChecks++;
            }
          }
          await panel.locator('[name="run"]').selectOption("0");
          await panel.locator('[name="arm"]').selectOption("cli");
          await panel.locator('[name="kind"]').selectOption("edit");
          await panel.locator('[name="task"]').selectOption("rename");
          await keyboard(panel,4);
          await capture(panel,width,"task");
          await panel.locator('[name="kind"]').selectOption("all");
          await panel.locator('[name="task"]').selectOption("feature");
        }
        if(i===22){
          const meter=page.locator("#storage");
          const measurements=["capacity.json","capacity-repeat.json"].flatMap(name=>
            JSON.parse(fs.readFileSync(join(__dirname,"implementation","evidence",name),"utf8")));
          const values=async(row,projects,people,reps,index,builders)=>{
            const c=measurements[row],r=c.releases[index];
            const infra=r.hub.bytes+r.policy+(builders?Object.values(r.publisher).reduce((a,b)=>a+b,0):0)
              +r.replicas.slice(0,reps).reduce((s,t)=>s+t.bytes,0);
            const expected=[c.private[2].bytes*people,infra,infra+c.private[projects-1].bytes*people];
            const format=bytes=>(bytes/1048576).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2})+" MiB";
            assert.deepEqual(await meter.locator("strong").allInnerTexts(),expected.map(format));
            const change=expected[2]-expected[0];
            const description=await meter.locator("output").innerText();
            assert.ok(description.includes(change?format(Math.abs(change))+(change<0?" less":" more"):"same space"));
            if(projects===3)assert.ok(description.includes("full cost"));
            else assert.ok(description.includes(Math.floor(infra/(c.private[2].bytes-c.private[projects-1].bytes))+1+" developers"));
          };
          const select=async(k,v)=>meter.locator('select[name="'+k+'"]').selectOption(String(v));
          const people=meter.getByLabel("Developers");
          await values(1,1,5,1,4,true);
          await select("replicas",2);
          await select("scope",2);
          await people.fill("500");
          await values(1,2,500,2,4,true);
          await people.fill("1");
          await select("size",0);
          await select("release",0);
          await values(0,2,1,2,0,true);
          await select("replicas",1);
          await select("release",4);
          await people.fill("5");
          await values(0,2,5,1,4,true);
          await select("run",2);
          await values(2,2,5,1,4,true);
          await select("publisher",0);
          await select("scope",3);
          await values(2,3,5,1,4,false);
          for(const invalid of ["","0","-1","1.3","10001"]){
            await people.fill(invalid);
            assert.ok(await meter.locator(".estimates").isHidden());
            assert.match(await meter.locator("output").innerText(),/Enter a whole number/);
          }
          await meter.getByRole("button",{name:"Reset inputs"}).click();
          await values(1,1,5,1,4,true);
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
          await keyboard(meter);
          await capture(meter,width,"storage");
        }
        if (i===20) {
          const controls=page.locator("#comparison");
          const scenario=controls.locator("output");
          await controls.locator("summary").click();
          assert.equal(await controls.locator("select").count(),11);
          if(audit)await audit(page,"s20-grades");
          assert.ok((await scenario.innerText()).includes(candidate+"/100"));
          await controls.getByRole("button",{name:"Use baseline"}).click();
          assert.ok((await scenario.innerText()).includes(previous+"/100 · Below target"));
          await controls.getByLabel("Code intelligence grade").selectOption("4");
          assert.ok((await scenario.innerText()).includes("71.4/100"));
          await controls.getByRole("button",{name:"Cap grades at 4.5"}).click();
          assert.ok(!(await scenario.innerText()).includes("Above target"));
          for (const select of await controls.locator("select").all()) await select.selectOption("4.5");
          assert.ok((await scenario.innerText()).includes("90.0/100 · At 90"));
          await controls.getByLabel("Engineering grade").selectOption("5");
          assert.ok((await scenario.innerText()).includes("90.5/100 · Above target"));
          await controls.getByRole("button",{name:"Reset"}).click();
          assert.ok((await scenario.innerText()).includes(candidate+"/100"));
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), id);
          await keyboard(controls);
          await capture(controls,width,"scores");
          await controls.locator("summary").click();
        }
      }
    }
    assert.deepEqual(errors, []);
    console.log(taskChecks,"paired task views checked against the recorded runs.");
    console.log("Local links, 72 section layouts, 24 filters, 3 rating scenarios, 39 shared and private comparisons and 36 storage checks passed.");
  } finally {
    await browser.close();
  }
})();
