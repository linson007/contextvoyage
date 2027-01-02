"use strict";

// Both the private API and the offline Commerce snapshot provide endpoint-level evidence.
const ConnectionUI = (() => {
  const labels={api:"APIs",kafka:"Kafka",event:"Events",grpc:"gRPC",database:"Database",artifact:"File exchange",package:"Packages",code:"Code"};
  const icons={
    api:"m8 6-6 6 6 6M16 6l6 6-6 6M14 4l-4 16",
    event:"M3 5h18v14H3zM3 6l9 7 9-7",
    kafka:"M3 12h18M6 5h12M6 19h12M9 2v6M15 9v6M10 16v6",
    database:"M4 6c0-5 16-5 16 0s-16 5-16 0v12c0 5 16 5 16 0V6M4 12c0 5 16 5 16 0",
    artifact:pagesIcon("files"),grpc:"M3 8h16l-4-4m6 12H5l4 4",package:pagesIcon("packages"),code:pagesIcon("symbols"),
    swap:"M4 7h16l-4-4m4 14H4l4 4",expand:"m6 9 6 6 6-6",
  };
  // This script loads before web.js. Shared icons become available at render time.
  function pagesIcon(id) { return ()=>pages[id][1]; }
  const glyph=id=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${typeof icons[id]==="function"?icons[id]():icons[id]}"/></svg>`;
  const isTeam=id=>id.startsWith("team:");
  const serviceId=node=>"service:"+(node.service==="."?"":node.service+"/");
  const includes=(node,target)=>isTeam(target)?node.teams.includes(target):serviceId(node)===target;
  const option=(id,text,value)=>`<option value="${esc(id)}" ${id===value?"selected":""}>${esc(text)}</option>`;
  const titleCase=name=>name.replace(/[-_]+/g," ").replace(/(^|\s)\S/g,s=>s.toUpperCase());
  const targetLabels={first:"Team or service",second:"Compare with"};

  function subjects(data) {
    const list=new Map();
    for (const id of data.teams) {
      const full=id.slice(5);
      const title=data.team_names?.[id] || titleCase(full.split("/").at(-1)) || full;
      list.set(id,{title,caption:full});
    }
    for (const service of data.services) {
      list.set("service:"+service.root,{title:service.name,caption:service.root || "Project root"});
    }
    return list;
  }

  function controls(list,f) {
    function target(name) {
      const id=f[name], {title,caption}=list.get(id) || {title:"All connections"};
      const text=caption && caption!==title ? `${title} · ${caption}` : title;
      return `<div class="connection-target"><span id="connection-${name}-label">${targetLabels[name]}</span>
        <button type="button" data-connection-target="${name}" aria-haspopup="dialog"
          aria-labelledby="connection-${name}-label connection-${name}-value">
          <span id="connection-${name}-value" title="${esc(text)}">${esc(text)}</span>${glyph("expand")}</button>
        <input type="hidden" name="${name}" value="${esc(id)}"></div>`;
    }
    const directions=[["both","Both directions"],["calls","Depends on"],["called_by","Used by"]];
    return `<form id="connection-filter" class="connection-filter">
      ${target("first")}
      <button type="button" data-swap-pair title="Swap sides" aria-label="Swap sides" ${f.second?"":"disabled"}>${glyph("swap")}</button>
      ${target("second")}
      <label>Direction<select name="direction">${directions.map(([id,text])=>option(id,text,f.direction)).join("")}</select></label>
      <input type="hidden" name="kind" value="${esc(f.kind)}">
    </form>`;
  }

  function chooseTarget(list,name,f,select) {
    const groups={"":[],Teams:[],Services:[]};
    for (const [id,{title,caption}] of list) {
      if (name==="second" && id===f.first) continue;
      groups[isTeam(id)?"Teams":"Services"].push({id,title,caption,search:`${title} ${caption}`.toLowerCase()});
    }
    if (name==="second") groups[""].push({id:"",title:"All connections",search:"all connections"});
    showDetail(`<section id="connection-choices">
      <h2 id="connection-choice-title">${targetLabels[name]}</h2>
      <label for="connection-query">Search teams and services</label>
      <input id="connection-query" type="search" autocomplete="off">
      <div class="connection-options"></div><p class="connection-option-status" role="status"></p></section>`);
    dialog.setAttribute("aria-labelledby","connection-choice-title");
    dialog.addEventListener("close",()=>{
      if (!dialog.open) dialog.removeAttribute("aria-labelledby");
    },{once:true});
    const search=$("#connection-query"), results=$(".connection-options"), status=$(".connection-option-status");
    function filter() {
      const terms=search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      let count=0;
      results.innerHTML=Object.entries(groups).map(([label,options])=>{
        const matches=options.filter(row=>terms.every(term=>row.search.includes(term)));
        if (!matches.length) return "";
        count+=matches.length;
        const heading=label ? `<h3>${label}</h3>` : "";
        return heading+matches.map(({id,title,caption})=>
          `<button type="button" data-connection-choice="${esc(id)}" ${id===f[name]?'aria-current="true"':""}>
            ${esc(title)}${caption && caption!==title ? `<small>${esc(caption)}</small>` : ""}</button>`).join("");
      }).join("");
      results.hidden=!count;
      results.scrollTop=0;
      status.textContent=count ? `${count} ${count===1 ? "match" : "matches"}` : "No matching teams or services.";
    }
    results.onclick=e=>{
      const option=e.target.closest("[data-connection-choice]");
      if (option) select(option.dataset.connectionChoice);
    };
    search.oninput=filter;
    search.onkeydown=e=>{
      if (e.isComposing || !["ArrowDown","Enter","Escape"].includes(e.key)) return;
      e.preventDefault();
      if (e.key==="Escape") return dialog.close();
      const first=results.querySelector("button");
      if (e.key==="Enter") first?.click();
      else first?.focus();
    };
    results.onkeydown=e=>{
      if (!["ArrowUp","ArrowDown"].includes(e.key)) return;
      const options=[...results.querySelectorAll("button")];
      const index=options.indexOf(e.target);
      e.preventDefault();
      (options[index+(e.key==="ArrowUp" ? -1 : 1)] || (e.key==="ArrowUp" ? search : e.target)).focus();
    };
    filter();
    search.focus();
  }

  // A service may have multiple assigned teams. Group only at the cited endpoints,
  // retaining unassigned services as peers and both directions in the same card.
  function pairs(links,f) {
    const groups=new Map(), counts={};
    for (const link of links) {
      const peers=new Map();
      function add(left,right,direction) {
        if (!includes(left,f.first) || (f.direction!=="both" && f.direction!==direction)) return;
        const otherTeams=isTeam(f.first) ? right.teams.filter(team=>team!==f.first) : [];
        const ids=f.second ? (includes(right,f.second)?[f.second]:[]) : otherTeams.length ? otherTeams :
          isTeam(f.first) && right.teams.length && left.service===right.service ? [] : [serviceId(right)];
        for (const id of ids) if (id!==f.first) {
          if(!peers.has(id)) peers.set(id,new Set());
          peers.get(id).add(direction);
        }
      }
      add(link.consumer,link.provider,"calls");
      add(link.provider,link.consumer,"called_by");
      if (!peers.size) continue;
      counts[link.kind]=(counts[link.kind]||0)+1;
      if (f.kind && f.kind!==link.kind) continue;
      for(const [peer,directions] of peers) {
        if(!groups.has(peer)) groups.set(peer,{peer,links:[],directions:new Set()});
        const pair=groups.get(peer);
        pair.links.push(link);
        directions.forEach(d=>pair.directions.add(d));
      }
    }
    return {counts,items:[...groups.values()].sort((a,b)=>b.links.length-a.links.length || a.peer.localeCompare(b.peer))};
  }

  function endpoint(id,list) {
    const {title,caption}=list.get(id);
    const initials=title.trim().split(/\s+/).slice(0,2).map(w=>w[0]).join("").toUpperCase();
    return `<span class="pair-end"><span class="pair-avatar" aria-hidden="true">${esc(initials)}</span>
      <span><strong>${esc(title)}</strong><small>${esc(caption)}</small></span></span>`;
  }

  function contract(link) {
    const [prefix,...parts]=link.contract.split(":");
    const value=parts.join(":");
    const http=link.kind==="api" && value.match(/^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|TRACE|CONNECT|ANY)\s+(.+)$/);
    if (http) {
      // The provider's own route names its variables. Use it only when every citation agrees.
      const handlers=(link.evidence||[]).filter(e=>e.relation==="http_handler");
      const routes=new Set(handlers.map(e=>e.route?.replace(/^\S+\s+/,"")));
      const named=routes.size===1 && handlers[0].route?.replace(/^\S+\s+/,"");
      const path=named || (prefix==="service-http" ? http[2].replace(/^[^/]+(?=\/)/,"") : http[2]);
      return `<span class="pair-method">${esc(http[1])}</span><code>${esc(path)}</code>`;
    }
    if (link.cluster) return `<code>${esc(value.slice(link.cluster.length+1))}</code>${badge("Cluster · "+link.cluster)}`;
    if (["package","code"].includes(link.kind)) return `<code>${esc(link.contract)}</code>`;
    return `<code>${esc(value||link.contract)}</code>`;
  }

  function evidence(link,list,focus) {
    const roles={
      api:["Caller","Handler"],grpc:["Client","Server"],event:["Subscriber","Publisher"],
      kafka:["Subscriber","Publisher"],database:["Reader","Writer or schema"],artifact:["Importer","Exporter"],
      package:["Consumer","Package source"],code:["Reference","Definition"],
    };
    const sides=[link.consumer,link.provider].map((node,i)=>{
      const id=serviceId(node);
      const site=link.evidence[i];
      const spec=site?.relation==="defines_operation";
      const implementation=spec && link.evidence.find(e=>e.relation==="implemented_by");
      const reviewers=node.owners.filter(o=>!node.teams.includes(o));
      return `<div class="pair-source">
        <div><span>${spec?"OpenAPI specification":roles[link.kind][i]}</span>
          <button class="link" data-service="${esc(id.slice(8))}" title="Open service">${esc(list.get(id).title)}</button></div>
        ${site ? citation(site) : "<small>No separate target citation</small>"}
        ${implementation ? `<small>Inferred handler</small>${citation(implementation)}` : spec ? `<small>${site.ambiguous_implementation?"Multiple possible implementations":"No unique handler in scope"}</small>` : ""}
        ${reviewers.length ? `<small>File owners · ${esc(reviewers.map(o=>o.replace(/^team:/,"")).join(", "))}</small>`:""}
        </div>`;
    });
    if (includes(link.provider,focus) && !includes(link.consumer,focus)) sides.reverse();
    const quality=[...new Set(link.evidence.map(e=>e.quality))].join(" / ");
    return `<article class="pair-link">
      <div class="pair-contract" title="${esc(link.contract)}">${contract(link)}<small>${esc(quality)}</small></div>
      ${link.candidates>1 ? note(counted(link.candidates,"possible provider")+" for this contract. Check routing before relying on this link.","warn") : ""}
      ${link.evidence[0]?.relation==="ts_http_template" ? "<p>Inferred from a literal request matching an OpenAPI path parameter. Verify the handler.</p>" : ""}
      ${link.evidence[0]?.relation==="ts_http" ? "<p>The compiled request and declared operation share the same HTTP method and URL.</p>" : ""}
      <div class="pair-evidence">${sides.join("")}</div></article>`;
  }

  function card(pair,f,list) {
    const direction=pair.directions.size>1 ? "both" : [...pair.directions][0];
    const legend={calls:"Depends on",called_by:"Used by",both:"Both ways"}[direction];
    const groups=Object.keys(labels).map(kind=>[kind,pair.links.filter(l=>l.kind===kind)]).filter(([,rows])=>rows.length);
    const chips=groups.map(([k,rows])=>`<span class="pair-chip pair-${k}">${glyph(k)}${labels[k]} · ${rows.length}</span>`).join("");
    const detail=groups.map(([k,rows])=>`<section class="pair-group pair-${k}"><h3>${glyph(k)}${labels[k]} <span>${rows.length}</span></h3>
      ${rows.map(link=>evidence(link,list,f.first)).join("")}</section>`).join("");
    return `<details class="connection-pair" data-peer="${esc(pair.peer)}" ${f.second?"open":""}>
      <summary>${endpoint(f.first,list)}
        <span class="pair-flow flow-${direction}">${legend}<i></i></span>
        ${endpoint(pair.peer,list)}
        <span class="pair-chips">${chips}</span><span class="pair-expand">${glyph("expand")}</span>
      </summary><div class="pair-details">${detail}</div></details>`;
  }

  function page(data,filter,offset) {
    const list=subjects(data);
    if (!list.size) return panel("No indexed services","<p>Index repositories with source files to explore their connections.</p>");
    const initial=data.default?.startsWith("team:") ? data.default : "service:"+(data.default||"");
    const first=list.has(filter.first) ? filter.first : initial;
    const f={first,second:list.has(filter.second) && filter.second!==first ? filter.second:"",
      direction:filter.direction||"both",kind:filter.kind||""};
    const {items,counts}=pairs(data.links,f);
    const kinds=preview ? counts : data.kinds;
    const total=Object.values(kinds).reduce((a,b)=>a+b,0);
    const type=(id,name,count)=>`<button type="button" data-link-kind="${id}" aria-pressed="${f.kind===id}">
      ${id ? glyph(id):""}${name}<span>${count}</span></button>`;
    const filters=type("","All links",total)+Object.entries(labels).map(([id,name])=>
      kinds[id] || f.kind===id ? type(id,name,kinds[id]||0) : "").join("");
    const missing=[f.first,f.second].find(id=>isTeam(id) && data.indexed_teams && !data.indexed_teams.includes(id));
    const hint=missing ? `${esc(list.get(missing).title)} has no indexed files assigned to it. Check repository assignments and indexing in Teams &amp; repositories.` :
      "Try another direction, select a service or check repository coverage. Missing evidence can hide a dependency.";
    const empty=`<div class="pair-empty"><h2>No direct connections found</h2>
      <p>${hint}</p>
      <button type="button" data-pair-reset>Reset filters</button></div>`;
    const paged=offset || data.next_offset!=null;
    return `<section id="connection-view">
      ${controls(list,f)}
      <div class="pair-tools"><div class="pair-types" role="group" aria-label="Connection type">${filters}</div>
        <span role="status">${counted(items.length,"pair")}${paged?" on this page":""}</span></div>
      ${DirectoryUI.coverage(data.counts.coverage)}
      ${data.counts.api_evidence ? `<p>${esc(data.counts.api_evidence)}</p>` : ""}
      ${data.counts.truncated ? note("The index has more candidate links than the map can show. This list is partial.","warn") : ""}
      ${paged ? `<p>Showing links ${offset+1}–${offset+data.links.length} of ${data.total}. A pair may continue on another page.</p>` : ""}
      ${items.map(pair=>card(pair,f,list)).join("") || empty}
      ${paged ? pager(offset,data.next_offset,250) : ""}
      <p class="pair-foot">Consumer → provider · Direct links from indexed evidence.
        <button class="link" type="button" data-connection-map>Map all peers of ${esc(list.get(first).title)} →</button>
        ${f.kind==="kafka" ? "The map groups Kafka with other events." : ""}</p></section>`;
  }

  function mount(data) {
    const picker=$("#connection-filter");
    if (!picker) return;
    const selection=()=>Object.fromEntries(new FormData(picker));
    async function update(filters,focus) {
      try {
        await render("connections",filters);
        if (focus) $(focus)?.focus({preventScroll:true});
      } catch(error) { fail(error); }
    }
    picker.onsubmit=e=>{e.preventDefault();e.stopPropagation();};
    picker.onchange=e=>update(selection(),`#connection-filter [name=${e.target.name}]`);
    $("#connection-view").onclick=e=>{
      const b=e.target.closest("button");
      if(!b) return;
      const f=selection();
      if(b.dataset.connectionTarget) {
        const name=b.dataset.connectionTarget;
        // WebKit does not focus buttons on pointer clicks. Give showModal a
        // return target so Escape also brings keyboard users back to the picker.
        b.focus({preventScroll:true});
        return chooseTarget(subjects(data),name,f,id=>{
          f[name]=id;
          if(f.first===f.second) f.second="";
          dialog.close();
          update({...f,kind:""},`[data-connection-target=${name}]`);
        });
      }
      if(b.hasAttribute("data-connection-map")) {
        const level=isTeam(f.first) ? "team" : "service";
        const focus=level==="team" ? f.first : f.first.slice(8).replace(/[/]$/,"") || ".";
        const direction={both:"both",calls:"dependencies",called_by:"dependents"}[f.direction];
        const kind=f.kind==="kafka" ? "event" : f.kind;
        render("map",{mapState:{level,focus,direction,kind}}).catch(fail);
      }
      if(b.hasAttribute("data-swap-pair")) update({...f,first:f.second,second:f.first},"[data-swap-pair]");
      if(b.hasAttribute("data-pair-reset")) update({},"[data-connection-target=first]");
      if(b.hasAttribute("data-link-kind")) update({...f,kind:b.dataset.linkKind},"[data-link-kind][aria-pressed=true]");
    };
  }
  return {page,mount};
})();
