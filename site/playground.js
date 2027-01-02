// Replay static Commerce evidence. No shell, model or network request is involved.
{
  const sessions = [...document.querySelectorAll(".session")];
  const choices = [...document.querySelectorAll(".questions a")];
  const formats = document.querySelectorAll("[data-mode]");
  const playback = document.querySelector(".playback");
  const status = document.querySelector(".console [role=status]");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let active, timer;

  function setFormat(mode) {
    for (const button of formats) button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
    for (const block of document.querySelectorAll("[data-format]")) block.hidden = block.dataset.format !== mode;
  }
  for (const button of formats) button.onclick = () => setFormat(button.dataset.mode);
  formats[0].parentElement.hidden = false;
  setFormat("cli");

  for (const picker of document.querySelectorAll(".variant select")) {
    const variants = picker.closest(".session").querySelectorAll(".outcome");
    const update = () => variants.forEach((block, i) => { block.hidden = i !== picker.selectedIndex; });
    picker.parentElement.hidden = false;
    picker.onchange = () => {
      update();
      finish();
    };
    update();
  }

  function finish() {
    clearTimeout(timer);
    timer = undefined;
    active.querySelector(".question").textContent = active.getAttribute("aria-label");
    active.removeAttribute("data-stage");
    playback.textContent = "Replay";
    playback.hidden = reduced.matches;
    status.textContent = active.querySelector(".outcome:not([hidden]) .response p").textContent;
  }

  function play() {
    clearTimeout(timer);
    if (reduced.matches) return finish();
    status.textContent = "";
    playback.hidden = false;
    playback.textContent = "Skip";
    const prompt = active.querySelector(".question");
    const text = active.getAttribute("aria-label");
    active.dataset.stage = "typing";
    let i = 0;
    function showEvidence() {
      active.dataset.stage = "evidence";
      timer = setTimeout(finish, 650);
    }
    function showRequest() {
      active.dataset.stage = "request";
      timer = setTimeout(showEvidence, 500);
    }
    function type() {
      prompt.textContent = text.slice(0, ++i);
      timer = i < text.length
        ? setTimeout(type, text[i - 1] === " " ? 90 : 43)
        : setTimeout(showRequest, 220);
    }
    type();
  }

  function select() {
    if (active && location.hash === "#main") return;
    active = sessions.find(panel => "#" + panel.id === location.hash) ?? sessions[0];
    for (const panel of sessions) panel.hidden = panel !== active;
    for (const link of choices) {
      if (link.hash === "#" + active.id) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
    play();
  }
  playback.onclick = () => timer === undefined ? play() : finish();
  const jump = document.querySelector(".first-citation");
  jump.hidden = false;
  jump.onclick = () => {
    finish();
    const link = active.querySelector(".outcome:not([hidden]) .evidence a");
    if (link) {
      link.focus({preventScroll:true});
      link.scrollIntoView({block:"center"});
    }
  };
  reduced.onchange = finish;
  window.addEventListener("hashchange", select);
  select();
}
