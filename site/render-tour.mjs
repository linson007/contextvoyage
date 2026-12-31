// Optional maintainer command. Pages serves the checked-in movie and poster.
import { chromium } from "playwright-core";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { readFileSync, writeFileSync } from "node:fs";
import { tourChapters, seconds } from "./tour.mjs";

process.chdir(import.meta.dirname);
const chapters = tourChapters(JSON.parse(execFileSync("python3", ["-m", "scripts.site_tour"], { cwd: ".." })));
const font = name => readFileSync(`node_modules/@fontsource-variable/${name}/files/${name}-latin-wght-normal.woff2`).toString("base64");
const browser = await chromium.launch({ channel: "chrome" });
const fps = 20;
let encoder;
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.setContent(`<style>
    @font-face{font-family:Manrope;src:url(data:font/woff2;base64,${font("manrope")});font-weight:200 800}
    @font-face{font-family:Newsreader;src:url(data:font/woff2;base64,${font("newsreader")});font-weight:200 800}
    body{margin:0;padding:50px 68px;color:white;background:radial-gradient(ellipse at top right,#392f72,#181830 70%);height:720px;box-sizing:border-box;font:650 32px Manrope}
    header,section,div{display:flex;align-items:center}
    header{gap:16px;font-size:27px}small{margin-left:auto;color:#bbadff;font-size:25px}
    h1{font:500 64px Newsreader;letter-spacing:-1.6px;margin:44px 0 24px;white-space:nowrap}
    section{height:96px;position:relative;gap:32px}
    i{width:24px;height:24px;background:#9ceec5;border-radius:50%;box-shadow:0 0 0 9px #a2ffd51c}
    section+section:before{content:"";width:3px;height:70px;position:absolute;left:11px;bottom:60px;background:#9ceec588}
    section div{flex:1;background:#ffffff0d;border:1px solid #ffffff24;border-radius:16px;padding:16px 26px}
    b{width:340px;font-weight:650}code{color:#9ceec5;font:31px monospace;white-space:pre}
    .list{display:block}
    .tree{position:relative;display:block;height:288px}
    .tree section{position:absolute;width:48%;height:116px;bottom:0}
    .tree section:first-of-type{left:26%;top:0}
    .tree section:last-child{right:0}
    .tree section:before,.tree i,.table section:before,.table i{display:none}
    .tree div{flex-direction:column;padding:12px;background:#2b2850}
    .tree b{text-align:center}
    .tree svg{position:absolute;width:100%;height:100%}
    .table div{border-radius:0;border-width:0 0 2px;background:#262546}
    .table b{font:31px monospace}
    .table section{height:88px}
    .table{padding-top:18px;display:block}
    p{margin:32px 0;font:550 32px/1.4 Manrope;color:#e4dffb;text-wrap:balance}
  </style><header>${readFileSync("mark.svg","utf8").replace("<svg ", '<svg width="44" height="44" ')}ContextVoyage<small></small></header><main></main>`);
  encoder = spawn("ffmpeg", ["-loglevel","error","-y","-f","image2pipe","-framerate",String(fps),"-i","-",
    "-c:v","libx264","-crf","17","-pix_fmt","yuv420p","-movflags","+faststart","tour.mp4"], {stdio:["pipe","inherit","inherit"]});
  const done = once(encoder, "close");
  for (const [index, chapter] of chapters.entries()) {
    await page.evaluate(async ({chapter, index, total}) => {
      document.querySelector("small").textContent = `${index+1} / ${total}    ·    ${chapter.name}`;
      const tree = chapter.layout === "tree";
      const diagram = tree ? `<svg viewBox="0 0 1144 288" fill="none" stroke="#ac97ff" stroke-width="4"><path d="M572 112V144H275V180 M572 144H869V180"/></svg>` : "";
      document.querySelector("main").innerHTML = `<h1>${chapter.title}</h1><div class="${tree ? "tree" : chapter.layout ?? "list"}">${diagram}` +
        chapter.rows.map(([key,value]) => `<section><i></i><div><b>${key}</b><code>${value}</code></div></section>`).join("") +
        `</div><p>${chapter.caption}</p>`;
      await document.fonts.ready;
      if (document.querySelector("p").getBoundingClientRect().bottom > 700 ||
          [...document.querySelectorAll("h1,div")].some(el => el.scrollWidth > el.clientWidth)) throw Error(chapter.name);
    }, {chapter,index,total:chapters.length});
    let image;
    for (let frame = 0; frame < seconds * fps; frame++) {
      // Hold each reveal long enough to read. Reuse identical frames.
      if (frame < 2 * fps + 11 && (frame % fps <= 10 || chapter.layout === "tree")) {
        await page.evaluate(time => {
          const lines = document.querySelector(".tree path");
          if (lines) {
            lines.style.strokeDasharray = "730";
            lines.style.strokeDashoffset = 730 * Math.max(0, 1 - time / 2);
          }
          document.querySelectorAll("section").forEach((row, i) => {
            const amount = 1 - (1 - Math.min(1, Math.max(0, (time - i) * 2))) ** 3;
            row.style.opacity = amount;
            row.style.transform = `translateX(${(1-amount)*48}px)`;
          });
        }, frame / fps);
        image = await page.screenshot();
        if (!index && frame === 2 * fps + 10) writeFileSync("tour.png", image);
      }
      if (!encoder.stdin.write(image)) await once(encoder.stdin, "drain");
    }
  }
  encoder.stdin.end();
  if ((await done)[0]) throw Error("Failed to encode the tour");
} finally {
  if (encoder && !encoder.stdin.writableEnded) encoder.stdin.end();
  await browser.close();
}
