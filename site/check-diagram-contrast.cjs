// Resolve SVG text that axe marks for review. Only visit a disposable local preview.
const {chromium}=require("playwright-core");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");

async function sample(region) {
  // Expand the scrollport only. Preserve the rendered size and styles of its SVG.
  const labels=await region.evaluate(box=>{
    const svg=box.querySelector("svg");
    if(svg) {
      const {width,height}=svg.getBoundingClientRect();
      svg.style.setProperty("width",width+"px","important");
      svg.style.setProperty("height",height+"px","important");
      box.style.width=Math.ceil(width+4)+"px";
      box.style.maxWidth="none";
      box.style.maxHeight="none";
      box.style.overflow="visible";
    }
    const base=box.getBoundingClientRect(), labels=[];
    const walker=document.createTreeWalker(box,NodeFilter.SHOW_TEXT);
    for(let node=walker.nextNode();node;node=walker.nextNode()) {
      if(!node.nodeValue.trim()) continue;
      const el=node.parentElement;
      if(!el.closest("text,foreignObject,.session h2 [aria-hidden]")) continue;
      const css=getComputedStyle(el), glyph=el instanceof SVGElement;
      if(css.visibility!=="visible") continue;
      const ink=glyph?css.fill:css.color;
      const srgb=ink.startsWith("color(srgb ");
      if(!srgb && !/^rgba?\(/.test(ink)) throw Error("Unexpected text fill: "+ink);
      const [r,g,b,alpha=1]=ink.match(/[\d.]+/g).map(Number);
      let opacity=alpha*(glyph?Number(css.fillOpacity):1);
      for(let ancestor=el;ancestor;ancestor=ancestor.parentElement)
        opacity*=Number(getComputedStyle(ancestor).opacity);
      const range=document.createRange();
      range.selectNodeContents(node);
      for(const rect of range.getClientRects()) {
        if(!rect.width||!rect.height) continue;
        labels.push({x:rect.x-base.x,y:rect.y-base.y,w:rect.width,h:rect.height,
          opacity,ink:[r,g,b].map(c=>srgb?Math.round(255*c):c)});
      }
      el.setAttribute("data-measure-ink","");
    }
    return labels;
  });
  assert(labels.length,"Expected visible diagram labels");
  // Capture the whole region in document coordinates, including over-wide
  // diagrams. Scrolling a large SVG into a phone viewport can hide its edges.
  const clip=await region.evaluate(el=>{
    const {x,y,width,height}=el.getBoundingClientRect();
    return {x:x+scrollX,y:y+scrollY,width,height};
  });
  const capture=async()=> (await region.page().screenshot({
    clip,fullPage:true,animations:"disabled",scale:"css"
  })).toString("base64");
  const visible=await capture();
  await region.locator("[data-measure-ink]").evaluateAll(
    nodes=>nodes.forEach(el=>el.style.setProperty("visibility","hidden","important")));
  const hidden=await capture();
  return region.evaluate(async (_,data)=>{
    async function image(encoded) {
      const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
      const bitmap=await createImageBitmap(new Blob([bytes],{type:"image/png"}));
      const {width,height}=bitmap, ctx=new OffscreenCanvas(width,height).getContext("2d");
      ctx.drawImage(bitmap,0,0);
      bitmap.close();
      return {width,height,pixels:ctx.getImageData(0,0,width,height).data};
    }
    const a=await image(data.visible), b=await image(data.hidden);
    if(a.width!==b.width || a.height!==b.height) throw Error("Layout shifted during capture");
    function luminance(rgb) {
      const [r,g,b]=rgb.map(c=>c<=10.31475?c/3294.6:((c/255+0.055)/1.055)**2.4);
      return 0.2126*r+0.7152*g+0.0722*b;
    }
    let lowest=Infinity,pixels=0,missing=0;
    for(const {x,y,w,h,ink,opacity} of data.labels) {
      let covered=false;
      for(let row=Math.max(0,Math.floor(y));row<Math.min(a.height,y+h);row++) {
        for(let col=Math.max(0,Math.floor(x));col<Math.min(a.width,x+w);col++) {
          const i=4*(row*a.width+col);
          if(![0,1,2].some(k=>Math.abs(a.pixels[i+k]-b.pixels[i+k])>=12)) continue;
          const bg=[b.pixels[i],b.pixels[i+1],b.pixels[i+2]];
          const fg=ink.map((c,k)=>opacity*c+(1-opacity)*bg[k]);
          const first=luminance(fg),second=luminance(bg);
          lowest=Math.min(lowest,(Math.max(first,second)+0.05)/(Math.min(first,second)+0.05));
          covered=true;
          pixels++;
        }
      }
      if(!covered) missing++;
    }
    return {labels:data.labels.length,missing,pixels,minimum:Math.floor(lowest*1000)/1000};
  },{visible,hidden,labels});
}

(async()=>{
  const base=new URL(process.argv[2]||"http://127.0.0.1:8000/");
  assert.equal(base.protocol,"http:");
  assert(["localhost","127.0.0.1"].includes(base.hostname));
  const directory=path.join(__dirname,"dist");
  const pages=fs.readdirSync(directory).filter(name=>name.endsWith(".html") &&
    (name==="playground.html" || fs.readFileSync(path.join(directory,name),"utf8").includes('class="diagram"')));
  assert(pages.length>1);
  const browser=await chromium.launch({channel:"chrome",headless:true,args:["--disable-gpu"]});
  try {
    const page=await browser.newPage({reducedMotion:"reduce",deviceScaleFactor:1});
    page.setDefaultTimeout(30000);
    await page.route("**/*",route=>{
      const req=route.request();
      return new URL(req.url()).origin===base.origin && req.method()==="GET" ? route.continue():route.abort();
    });
    for(const file of pages) for(const width of [1366,360]) {
      await page.goto("about:blank");
      await page.setViewportSize({width,height:850});
      const response=await page.goto(new URL(file,base).href);
      assert.equal(response.status(),200);
      await page.waitForFunction(()=>[...document.querySelectorAll(".diagram")].every(el=>el.querySelector("svg")));
      await page.locator("details:has(.diagram)").evaluateAll(nodes=>nodes.forEach(el=>el.open=true));
      // The sticky header and sidebars must not overlay an expanded scrollport.
      await page.addStyleTag({content:"header, .sidebar, .toc {position: static !important;}"});
      await page.evaluate(()=>document.fonts.ready);
      const regions=page.locator('.diagram, #caller h2');
      assert(await regions.count());
      for(let n=0;n<await regions.count();n++) {
        const region=regions.nth(n);
        assert(await region.isVisible(),file+" "+width+" "+n);
        const result=await sample(region);
        console.log(JSON.stringify({file,width,n,...result}));
        if(result.missing || !result.pixels || result.minimum<4.5) process.exitCode=1;
      }
    }
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
