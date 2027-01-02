const one = (selector) => document.querySelector(selector);
const all = (selector) => document.querySelectorAll(selector);

for (const toggle of all("button[aria-controls]:not([data-metric])")) {
  const menu = document.getElementById(toggle.getAttribute("aria-controls"));
  const setOpen = (open) => {
    menu.classList.toggle("open", open);
    toggle.setAttribute("aria-expanded", String(open));
  };
  toggle.onclick = () => setOpen(!menu.classList.contains("open"));
  menu.addEventListener("click", (event) => {
    if (event.target.closest("a")) setOpen(false);
  });
  if (menu.id !== "primary") continue;
  document.addEventListener("click", (event) => {
    if (!menu.contains(event.target) && !toggle.contains(event.target)) setOpen(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !one("dialog").open && menu.classList.contains("open")) {
      setOpen(false);
      toggle.focus();
    }
  });
}
for (const block of all("pre:has(> code)")) {
  const button = document.createElement("button");
  button.textContent = "Copy";
  button.className = "copy";
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(block.querySelector("code").textContent);
      button.textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(block.querySelector("code"));
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.textContent = "Selected";
    }
    setTimeout(() => (button.textContent = "Copy"), 1800);
  };
  block.prepend(button);
}
const dialog = one("dialog");
const input = one("dialog input");
const results = one(".results");
const searchButton = one(".search");
const searchStatus = one(".search-status");
const searchable = text => text.toLowerCase().replace(/[_\s-]+/g, " ").trim();
function matches(rawQuery) {
  const flagPattern = /(?:^|\s)--[\w-]+/g;
  const flags = (rawQuery.match(flagPattern) ?? []).map(searchable);
  const query = searchable(rawQuery.replace(flagPattern, " "));
  if (!query && !flags.length) return [];
  // Keep an explicitly named MCP tool ahead of CLI examples when a field is added.
  const literalWords = new Set(rawQuery.toLowerCase().split(/\s+/));
  const words = query ? query.split(" ") : [];
  const ranked = [];
  for (const entry of window.siteSearch.entries) {
    const [title, group, , fields = ""] = entry;
    // Explicit flags and arguments match from the start of an indexed field.
    const keys = flags.length ? fields.split(/\s+/).map(searchable) : [];
    if (!flags.every(flag => keys.some(key => key.startsWith(flag)))) continue;
    const name = searchable(title);
    const category = searchable(group);
    const includesWords = text => words.every(word => text.includes(word));
    if (!includesWords(`${name} ${category} ${searchable(fields)}`)) continue;
    const namedTool = entry[2] === "tools.html#" + title && literalWords.has(title);
    const preferred = namedTool || entry[4]?.includes(rawQuery.toLowerCase());
    if (query === "ci" && !/(^|\W)ci(\W|$)/i.test([title, group, fields].join(" "))) continue;
    const rank = preferred ? 5 : !query ? 0
      : name === query ? 4
      : name.includes(query) ? 3
      : includesWords(name) ? 2
      : includesWords(category) ? 1 : 0;
    const exactFlags = flags.filter(flag => keys.includes(flag)).length;
    ranked.push({ entry, rank: rank - Number(entry[2].startsWith("changelog.html")), exactFlags });
  }
  const seen = new Set();
  return ranked.sort((a, b) => b.rank - a.rank || b.exactFlags - a.exactFlags)
    .map(result => result.entry)
    .filter(([, , url]) => {
      if (seen.has(url)) return false;
      seen.add(url);
      return true;
    });
}
function filter() {
  const query = input.value.trim();
  const entries = query ? matches(query) : window.siteSearch.suggested;
  results.replaceChildren();
  for (const [title, group, url] of entries) {
    const link = document.createElement("a");
    link.href = url;
    link.textContent = title;
    const subtitle = document.createElement("small");
    subtitle.textContent = group;
    link.append(subtitle);
    link.onclick = () => dialog.close();
    results.append(link);
  }
  const count = entries.length;
  searchStatus.textContent = !query ? "Popular destinations"
    : count ? `${count} ${count === 1 ? "result" : "results"}`
    : "No matches. Try a guide title, tool name or flag.";
  results.scrollTop = 0;
}
searchButton.onclick = () => {
  input.value = "";
  filter();
  dialog.showModal();
  input.focus();
};
document.addEventListener("keydown", (event) => {
  if (event.key === "/" && !dialog.open && !event.metaKey && !event.ctrlKey && !event.altKey &&
      !event.target.closest("input, textarea, select, [contenteditable]")) {
    event.preventDefault();
    searchButton.click();
  }
});
one(".close-search").onclick = () => dialog.close();
input.oninput = filter;
input.onkeydown = (event) => {
  if (event.key === "Enter" || event.key === "ArrowDown") {
    event.preventDefault();
    if (event.key === "Enter") results.firstElementChild?.click();
    else results.firstElementChild?.focus();
  }
};
results.onkeydown = (event) => {
  const targets = {
    ArrowDown: event.target.nextElementSibling,
    ArrowUp: event.target.previousElementSibling ?? input,
    Home: results.firstElementChild,
    End: results.lastElementChild,
  };
  if (!Object.hasOwn(targets, event.key)) return;
  event.preventDefault();
  targets[event.key]?.focus();
};
dialog.onclick = (event) => {
  if (event.target === dialog) dialog.close();
};
one(".compact-toc")?.addEventListener("click", (event) => {
  if (event.target.closest("a")) event.currentTarget.open = false;
});
const profile = one("#tool-profile");
function filterTools() {
  let count = 0;
  for (const tool of all(".tool-entry")) {
    tool.hidden = !tool.dataset.profiles.split(" ").includes(profile.value);
    if (!tool.hidden) count++;
    for (const link of all(`a[href="#${tool.querySelector("h2").id}"]`)) {
      if (link.closest(".toc, .compact-toc")) link.hidden = tool.hidden;
    }
  }
  one("#tool-count").textContent = count + (count === 1 ? " tool" : " tools");
}
if (profile) profile.onchange = filterTools;

const workflowSection = one("#contextvoyage .guide-workflows");
function markWorkflow(chapter) {
  const id = chapter?.querySelector("summary h2")?.id;
  const overview = one('#directory a[href="docs.html"]');
  const selected = id && one(`#directory a[href="docs.html#${id}"]`);
  one("#directory a[aria-current]")?.removeAttribute("aria-current");
  if (selected) selected.setAttribute("aria-current", "location");
  else overview.setAttribute("aria-current", "page");
}
workflowSection?.addEventListener("toggle", event => {
  if (event.target.parentElement === workflowSection) {
    markWorkflow(workflowSection.querySelector("details[open]"));
  }
}, true);

function reveal() {
  let id;
  try {
    id = decodeURIComponent(location.hash.slice(1));
  } catch {
    return;
  }
  const heading = document.getElementById(id);
  if (workflowSection) {
    const chapter = heading?.closest(".guide-workflows > details");
    markWorkflow(chapter);
  }
  if (!heading) {
    // Preserve links to sections moved out of the original system guide.
    if (one("article#from-source-snapshots-to-agent-answers")) {
      const moved = new Map([
        ["four-index-layers-served-to-agents-as-tools", "system.html#five-capabilities-served-to-agents-through-cli-and-mcp"],
        ["batch-workflows-and-file-exchanges", "batches.html#how-the-index-connects-batch-jobs"],
        ["spring-injection-evidence", "spring.html#how-the-index-stores-spring-decisions"],
        ["framework-injection-links", "injection.html#how-the-index-rebuilds-framework-links"],
        ["why-an-index-is-useful", "developer.html#sqlite-tables"],
        ...["the-two-paths-through-contextvoyage", "method-retrieval-for-agents", "team-and-organization-boundaries",
          "managed-workspaces-and-shared-graphs", "one-query-step-by-step", "when-to-use-provider-evidence",
          "failure-and-trust-boundaries", "review-evidence-and-dashboard-reads", "code-map"]
          .map(anchor => [anchor, "developer.html#" + anchor]),
      ]);
      if (moved.has(id)) location.replace(moved.get(id));
    }
    return;
  }
  let changed = false;
  if (heading.closest(".tool-entry[hidden]")) {
    profile.value = "Full";
    filterTools();
    changed = true;
  }
  for (let parent = heading.parentElement; parent; parent = parent.parentElement) {
    if (parent.matches("details:not([open])")) {
      parent.open = true;
      changed = true;
    }
  }
  if (changed || heading.closest(".guide-workflows")) heading.scrollIntoView();
}
// A link to the current fragment does not fire hashchange.
document.addEventListener("click", event => {
  if (location.hash && event.target.closest("a")?.href === location.href) reveal();
});
window.addEventListener("hashchange", reveal);
reveal();
// Let a keyboard user scroll wide content, without extra stops when it fits.
// Remeasure once per frame after a guide changes size or exposes a hidden
// section. Observing both a scroller and its child can cycle during reflow.
const overflowChecks = [];
let overflowFrame = null;
function checkOverflow() {
  if (overflowFrame !== null) return;
  overflowFrame = requestAnimationFrame(() => {
    overflowFrame = null;
    for (const update of overflowChecks) update();
  });
}
// WebKit can deliver both arrow events to a focused, resized diagram without
// moving it. Leave shortcuts, descendants and movement at the edges native.
function panOverflow(event) {
  const box = event.currentTarget;
  if (event.target !== box || event.defaultPrevented || event.isComposing ||
      event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const {key} = event;
  const horizontal = key === "ArrowLeft" || key === "ArrowRight";
  if (!horizontal && key !== "ArrowUp" && key !== "ArrowDown") return;
  const position = horizontal ? "scrollLeft" : "scrollTop";
  const before = box[position];
  box[position] += key === "ArrowLeft" || key === "ArrowUp" ? -40 : 40;
  if (box[position] !== before) event.preventDefault();
}
function watchOverflow(box, label) {
  let active;
  const indicator = () => {
    box.toggleAttribute("data-more-right", box.scrollLeft + box.clientWidth + 1 < box.scrollWidth);
  };
  const update = () => {
    if (!box.isConnected) return;
    indicator();
    const scrolls = box.scrollWidth > box.clientWidth + 1 || box.scrollHeight > box.clientHeight + 1;
    if (active === scrolls) return;
    active = scrolls;
    if (scrolls) {
      box.tabIndex = 0;
      box.setAttribute("role", "group");
      box.setAttribute("aria-label", label);
      box.addEventListener("keydown", panOverflow);
    } else {
      box.removeAttribute("tabindex");
      box.removeAttribute("role");
      box.removeAttribute("aria-label");
      box.removeEventListener("keydown", panOverflow);
    }
  };
  update();
  box.addEventListener("scroll", indicator, {passive:true});
  overflowChecks.push(update);
  if (overflowChecks.length === 1) {
    window.addEventListener("resize", checkOverflow);
    document.fonts.ready.then(checkOverflow);
    document.fonts.addEventListener("loadingdone", checkOverflow);
    new MutationObserver(checkOverflow).observe(document.body, {
      subtree:true, attributes:true, attributeFilter:["open", "hidden", "class"],
    });
  }
}
for (const box of all(".table:not([tabindex])")) {
  const table = box.querySelector("table");
  if (!table) continue;
  const title = table.getAttribute("aria-label") ||
    [...table.querySelectorAll("thead th")].slice(0, 3).map(cell => cell.textContent.trim()).join(", ");
  watchOverflow(box, title ? "Scrollable table · " + title : "Scrollable table");
}
for (const code of all("article pre > code")) {
  watchOverflow(code.parentElement, "Scrollable code example");
}
const toc = [...all('.toc a[href^="#"]')].map(link => ({
  link, heading: document.getElementById(decodeURIComponent(link.hash.slice(1))),
}));
if (toc.length) {
  const markCurrent = () => {
    let active;
    for (const entry of toc) {
      const heading = entry.heading;
      if (heading?.getClientRects().length && heading.getBoundingClientRect().top <= 140) active = entry;
    }
    for (const entry of toc) {
      if (entry === active) entry.link.setAttribute("aria-current", "location");
      else entry.link.removeAttribute("aria-current");
    }
  };
  window.addEventListener("scroll", markCurrent, { passive: true });
  window.addEventListener("resize", markCurrent);
  markCurrent();
}
if (window.mermaid) {
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: "strict",
    theme: "base",
    themeVariables: {
      fontFamily: "Manrope, sans-serif",
      primaryColor: "#efedff",
      primaryTextColor: "#232443",
      primaryBorderColor: "#9383ee",
      lineColor: "#7163bf",
      secondaryColor: "#dbf6ee",
      tertiaryColor: "#f3f3f7",
    },
  });
  document.fonts.ready.then(async () => {
    await mermaid.run({ querySelector: ".mermaid" });
    for (const diagram of all(".diagram")) {
      const svg = diagram.querySelector("svg");
      if (svg) watchOverflow(diagram, svg.querySelector("title")?.textContent || "Scrollable diagram");
      const zoom = document.createElement("button");
      zoom.className = "zoom";
      zoom.textContent = "Enlarge diagram";
      zoom.setAttribute("aria-pressed", "false");
      zoom.onclick = () => {
        const large = diagram.classList.toggle("large");
        zoom.textContent = large ? "Fit diagram" : "Enlarge diagram";
        zoom.setAttribute("aria-pressed", String(large));
      };
      diagram.before(zoom);
    }
  }).catch(() => {
    for (const diagram of all(".diagram:not(:has(svg g))")) {
      const fallback = document.createElement("p");
      fallback.textContent = "This diagram could not be rendered.";
      diagram.replaceChildren(fallback);
    }
  });
}

for (const button of all(".lab-controls button")) {
  button.onclick = () => {
    for (const item of all(".lab-controls button"))
      item.setAttribute("aria-pressed", String(item === button));
    for (const result of all("[data-result]"))
      result.hidden = result.dataset.result !== button.dataset.input;
    const result = one("[data-result]:not([hidden])");
    one("#comparison-status").textContent = result?.dataset.summary ?? "";
  };
}

for (const button of all("[data-metric]")) {
  button.onclick = () => {
    for (const item of all("[data-metric]")) item.setAttribute("aria-pressed", String(item === button));
    for (const panel of all("[data-scores]")) panel.hidden = panel.dataset.scores !== button.dataset.metric;
  };
}

const movie = one(".tour video");
if (movie) {
  const buttons = [...all("[data-seek]")];
  const sync = () => {
    const current = buttons.filter(button => Number(button.dataset.seek) <= movie.currentTime).at(-1);
    for (const button of buttons) button.setAttribute("aria-current", String(button === current));
  };
  // Simple static preview servers may omit HTTP range support. A local
  // object URL makes even the first chapter jump seekable on those hosts.
  let localMovie;
  for (const button of buttons) {
    button.onclick = async () => {
      const start = Number(button.dataset.seek);
      if (!movie.seekable.length || movie.seekable.end(0) < start) {
        localMovie ??= fetch(movie.src).then(response => {
          if (!response.ok) throw Error("Video unavailable");
          return response.blob();
        }).then(blob => { movie.src = URL.createObjectURL(blob); });
        try {
          await localMovie;
        } catch {
          localMovie = null; // Fall back to the native player.
        }
      }
      movie.currentTime = start;
      movie.play().catch(() => movie.focus());
      movie.scrollIntoView({ block: "nearest" });
    };
  }
  one(".chapters").hidden = false;
  movie.addEventListener("timeupdate", sync);
  sync();
}

const warehouse = one(".scope-demo input");
if (warehouse) {
  warehouse.parentElement.hidden = false;
  const [full, limited] = all(".scope-demo [aria-live] > div");
  warehouse.onchange = () => {
    full.hidden = !warehouse.checked;
    limited.hidden = warehouse.checked;
  };
  warehouse.onchange();
}
