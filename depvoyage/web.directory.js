"use strict";

(() => {
  const $ = selector => document.querySelector(selector);
  let session = 0, token = "", rights;
  const clear = () => {
    ++session;
    token = "";
    rights = null;
    $("#login").reset();
    $("#login").hidden = false;
    $("#logout").hidden = true;
    $("#directory").replaceChildren();
    $("dialog").close();
    $("#details").replaceChildren();
    $("#message").textContent = "";
  };
  const request = async (method, params) => {
    const current = session;
    const response = await fetch("/organization/api",{
      method:"POST",credentials:"omit",redirect:"error",cache:"no-store",
      headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},
      body:JSON.stringify({jsonrpc:"2.0",method,params}),
    });
    const data = await response.json();
    if(current!==session) throw Error("Session ended.");
    if(!response.ok) throw Error(response.status===403 ? "Access denied. Check token scope and repository grants." :
      "Operation unavailable. Reload the directory and check your entries.");
    if (method==="directory") rights = {source:data.source,impact:data.impact};
    return data;
  };
  const esc = text => String(text).replace(/[&<>"']/g,c=>({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[c]);
  const cite = e => {
    const title=esc(e.path)+":"+Number(e.line);
    const link=(key,label)=>`<button class="link" data-inspect="${key}" data-path="${esc(e.path)}" data-line="${Number(e.line)}" data-digest="${esc(e.digest)}">${label}</button>`;
    return (rights?.source && e.digest ? link("source",title):title) + (rights?.impact ? " "+link("impact","Team impact"):"");
  };
  $("#login").onsubmit=async event=>{
    event.preventDefault();
    token=$("#token").value;
    $("#token").value="";
    $("#login").hidden=true;
    $("#logout").hidden=false;
    $("#message").textContent="";
    const current=++session;
    try {
      await DirectoryUI.mount($("#directory"),{standalone:true,request,cite});
    } catch(e) {
      if(current===session) {
        clear();
        $("#message").textContent=e.message;
      }
    }
  };
  $("#logout").onclick=clear;
  $("#close").onclick=()=>$("dialog").close();
  document.addEventListener("click", async event=>{
    const item=event.target.closest("[data-inspect]");
    if(!item) return;
    const current=session;
    const {path,line,digest,inspect}=item.dataset;
    const target=$("#details");
    target.textContent="Reading the visible graph…";
    $("dialog").showModal();
    try {
      if(inspect==="source"){
        const file = await request("file_at",{path,revision_id:digest,line:Number(line),count:20});
        target.innerHTML=`<h2>${esc(path)} · ${Number(line)}</h2><pre>${esc(file.untrusted_lines.join("\n"))}</pre>`;
      } else {
        const r=await request("impact_summary",{paths:[path],group_by:"team"});
        target.innerHTML=`<h2>Potential impact · ${esc(path)}</h2>
          <p>${r.totals.services} other services · ${r.totals.teams} teams · visible files only</p>`+
          r.groups.map(g=>`<div class="list"><strong>${esc(g.team)}</strong><p>${esc(g.services.join(", "))}</p></div>`).join("")+
          (r.next_offset ? "<p>More groups available through impact_summary.</p>" : "")+
          `<p>${esc(r.scope)} ${esc(r.analysis.warnings.join(", "))}</p>`;
      }
    } catch(e) {
      if(current===session) target.textContent=inspect==="source" ? "Source unavailable or changed. Verify the pointer in its repository." : e.message;
    }
  });
  window.addEventListener("pagehide",clear);
})();
