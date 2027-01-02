// From the repository root, run node reviews/end-to-end/render.mjs after installing site dependencies.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { marked } from "../../site/node_modules/marked/lib/marked.esm.js";
import GithubSlugger from "../../site/node_modules/github-slugger/index.js";

const root = path.dirname(fileURLToPath(import.meta.url));
const files = fs.readdirSync(root).filter(x => /^\d\d-.*\.md$/.test(x)).sort()
  .concat(["README.md", "evidence/README.md", "evidence/commands.md",
    "implementation/README.md", "implementation/roadmap.md", "implementation/results.md", "implementation/pilot.md"]);
const names = ["Decision brief", "Product", "Website & docs", "Onboarding", "CLI & MCP", "Dashboard & clients",
  "Languages", "Accuracy", "Coding agents", "Storage & speed", "Team fit", "Hybrid indexing", "Access & privacy",
  "Engineering", "Competitors", "Original scorecard", "Original roadmap", "Journey coverage", "Reproduction", "Command index",
  "New assessment", "Roadmap status", "Measured results", "Field checklist"];
if(files.length!==names.length) throw Error("Check reader titles");
const id = i => "s" + String(i).padStart(2, "0");
const order = [20,21,22,23,...Array.from({length:20},(_,i)=>i)];
// Slugs use heading text, while marked emits escaped punctuation in HTML.
function headingText(label){
  return label.replace(/<[^>]+>/g,'').replaceAll("&#39;","'").replaceAll("&quot;",'"')
    .replaceAll("&gt;",">").replaceAll("&lt;","<").replaceAll("&amp;","&");
}
const html = files.map((file,i) => {
  const slugger = new GithubSlugger();
  const md = fs.readFileSync(path.join(root, file), "utf8");
  const article = marked.parse(md)
    .replace(/(src|srcset)="(evidence\/published-(?:desktop|mobile)\.png)"/g, (_, attr, name) => {
      const bytes=fs.readFileSync(path.join(root,"implementation",name));
      return attr+'="data:image/png;base64,'+bytes.toString("base64")+'"';
    })
    .replace(/href="([^"]+)"/g, (_,link) => {
      if (/^https?:/.test(link)) return 'href="'+link+'"';
      const [target,anchor] = link.split("#");
      const local = target ? path.posix.normalize(path.posix.join(path.posix.dirname(file),target)) : file;
      if(local==="review.html" && anchor)return 'href="#'+anchor+'"';
      const j = files.indexOf(local);
      return 'href="'+(j===-1?local+(anchor?"#"+anchor:""):"#"+id(j)+(anchor?"-"+anchor:""))+'"';
    })
    .replace(/<h([23])>(.*?)<\/h\1>/g,(_,level,label) => '<h'+level+' id="'+id(i)+'-'+slugger.slug(headingText(label))+'">'+label+'</h'+level+'>')
    .replaceAll("<table>",'<div class="table" tabindex="0"><table>').replaceAll("</table>","</table></div>");
  return '<article id="'+id(i)+'"'+(i===order[0]?'':' hidden')+'><div class="eyebrow">'+(i>=20?'CANDIDATE':'BASELINE')+' &nbsp; / &nbsp; '+names[i].toUpperCase()+'</div>'+article+
    '<footer><a href="'+file+'">Markdown source ↗</a><a href="#'+id((i+1)%files.length)+'">'+names[(i+1)%files.length]+' →</a></footer></article>';
}).join("\n");
const nav = order.map(i=>'<a href="#'+id(i)+'"><span'+(i<17?'':' aria-hidden="true"')+'>'+ (i<17?String(i).padStart(2,'0'):i>=20?'→':'·') +'</span>'+names[i]+'</a>').join("");
const measurements=["capacity.json","capacity-repeat.json"].flatMap(name=>
  JSON.parse(fs.readFileSync(path.join(root,"implementation","evidence",name),"utf8")));
function bytes(size){
  if(!Number.isSafeInteger(size)||size<=0) throw Error('Check database sizes');
  return size;
}
const storage=measurements.map(({private:locals,releases})=>({
  privateBytes:locals.map(r=>bytes(r.bytes)),
  shared:releases.map(r=>({
    hub:bytes(r.hub.bytes),policy:bytes(r.policy),publisher:Object.values(r.publisher).map(bytes).reduce((a,b)=>a+b,0),
    replicas:r.replicas.map(replica=>bytes(replica.bytes))
  }))
}));
// Copy only the evidence needed for the thirteen recorded Commerce examples.
const records=name=>JSON.parse(fs.readFileSync(path.join(root,"implementation","evidence",name+".json"),"utf8"));
const examples=records("published").rows.map(({action,mode,local,prior,status,summary,relevant_gap})=>
  ({action,mode,local,prior,status,summary,gap:relevant_gap}));
for(const person of records("developers").developers){
  for(const row of person.after){
    examples.push({action:person.developer,mode:row.mode,prior:row.published,previous:row.private_previous,
      local:row.private_current,status:row.status,summary:row.summary,gap:row.gaps[0]??null});
  }
}
if(examples.length!==13)throw Error("Verify the recorded release comparisons");
// Only the recorded choices and measurements used in the paired view belong in the reader.
const museum=records("museum");
const menus=["coding","labeled"].map(run=>{
  const log=fs.readFileSync(path.join(root,"implementation","evidence",run+".jsonl"),"utf8");
  const tasks=Object.fromEntries(Object.keys(museum).map(k=>[k,{}]));
  for(const line of log.trim().split("\n")){
    const {task,arm,passed,tokens,total_s,sites,response,patch_passed,choice,follow,retrieval,truncated}=JSON.parse(line);
    if(!Object.hasOwn(tasks,task)||Object.hasOwn(tasks[task],arm))throw Error("Check Museum trials");
    tasks[task][arm]={passed,tokens,total_s,sites,response,patch_passed,choice,follow,retrieval,truncated};
  }
  if(Object.keys(tasks).length!==24||Object.values(tasks).some(t=>Object.keys(t).length!==8||!t.native))
    throw Error("Incomplete Museum trial set");
  return tasks;
});
const template=fs.readFileSync(path.join(root,'reader.template'),'utf8')
  .replace('/*MUSEUM*/{}',()=>JSON.stringify({museum,menus}).replaceAll("<","\\u003c"))
  .replace('/*RELEASE_EXAMPLES*/[]',()=>JSON.stringify(examples).replaceAll("<","\\u003c"))
  .replace('/*SIZE_DATA*/[]',()=>JSON.stringify(storage));
fs.writeFileSync(path.join(root,'review.html'),template.replace('<!--NAV-->',()=>nav).replace('<!--BODY-->',()=>html));
