// The song list: every song with its state and buttons, and the cloud bar.
(function () {
  const { getJSON, el } = globalThis.KaraokeCommon;
  const S = globalThis.KaraokeSongs;
  const byId = (id) => document.getElementById(id);
  const STATES = {
    not_started: "not started", warming: "warming up… If Terminal asks you to sign in to Google, do it there.",
    busy: "working", ready: "ready", stopped: "stopped", unavailable: "unavailable",
  };
  let rows = [], selected = null, shown = "", timer = null, latest = 0;

  function showError(error) {
    byId("error").textContent = error ? error.message : "";
    byId("error").hidden = !error;
  }

  async function post(url) {
    try {
      showError(null);
      await S.postJSON(url);
    } catch (error) {
      showError(error);
    }
    refresh();
  }

  function run(action) {
    if (!action) return;
    if (action.href) globalThis.location.assign(action.href);
    else post(action.post);
  }

  function button(action) {
    if (action.href) return el("a", { class: "button", href: action.href }, [action.label]);
    const node = el("button", { type: "button" }, [action.label]);
    node.addEventListener("click", () => post(action.post));
    return node;
  }

  function mark() {
    for (const tr of byId("songs").querySelectorAll("tbody tr")) {
      tr.setAttribute("aria-selected", String(tr.dataset.id === selected));
    }
  }

  function renderRows() {
    const body = byId("songs").querySelector("tbody");
    body.replaceChildren(...rows.map((row) => {
      const tr = el("tr", { "data-id": row.id }, [
        el("td", { dir: "auto" }, [row.title]),
        el("td", { dir: "auto" }, [row.artist]),
        el("td", {}, [row.label]),
        el("td", { dir: "auto", class: "detail" }, [row.detail]),
        el("td", { class: "actions" }, row.actions.map(button)),
      ]);
      tr.addEventListener("click", () => { selected = row.id; mark(); });
      return tr;
    }));
    byId("songs").hidden = rows.length === 0;
    byId("message").textContent = rows.length ? "" : "No songs yet. Press A to add one.";
    mark();
  }

  function renderCloud(cloud) {
    let text = STATES[cloud.state] || cloud.state;
    if (cloud.state === "ready" && cloud.gpu) text += " (" + cloud.gpu + ")";
    if (cloud.message) text += ": " + cloud.message;
    byId("cloud-text").textContent = "Cloud (" + cloud.runner + "): " + text;
    byId("warm").disabled = cloud.state === "warming" || cloud.state === "busy";
    byId("stop").disabled = cloud.state === "warming" || cloud.state === "busy";
  }

  async function refresh() {
    clearTimeout(timer);
    const mine = ++latest;
    let delay = 10000;
    try {
      const data = await getJSON("/api/songs");
      let editor = null;
      try { editor = await getJSON("/api/editor/songs"); } catch (error) { editor = null; }
      if (mine !== latest) return;
      rows = S.withFixLinks(data.songs, editor);
      if (!rows.some((row) => row.id === selected)) selected = null;
      const now = JSON.stringify(rows);
      if (now !== shown) { shown = now; renderRows(); }
      renderCloud(data.cloud);
      const active = rows.some((row) => row.status === "queued" || row.status === "processing")
        || data.cloud.state === "warming" || data.cloud.state === "busy";
      if (active) delay = 2000;
    } catch (error) {
      if (mine !== latest) return;
      byId("message").textContent = "Karaoke does not answer: " + error.message;
      shown = "";
    }
    timer = setTimeout(refresh, delay);
  }

  function choose(step) {
    const index = S.move(rows.findIndex((row) => row.id === selected), rows.length, step);
    if (index < 0) return;
    selected = rows[index].id;
    mark();
    byId("songs").querySelectorAll("tbody tr")[index].scrollIntoView({ block: "nearest" });
  }

  document.addEventListener("keydown", (event) => {
    const action = S.listKey(event.key, event);
    const target = event.target;
    if (!action || target.matches("input, textarea, select")) return;
    if (action === "open" && target.matches("a, button")) return; // the browser presses it
    event.preventDefault();
    if (action === "up") return choose(-1);
    if (action === "down") return choose(1);
    if (event.repeat) return;
    const row = rows.find((r) => r.id === selected);
    if (action === "add") globalThis.location.assign("/songs/add");
    else if (action === "warm") post("/api/cloud/warmup");
    else if (action === "open") run(S.mainAction(row));
    else if (action === "fix" && row) run(row.actions.find((a) => a.kind === "fix"));
  });

  byId("warm").addEventListener("click", () => post("/api/cloud/warmup"));
  byId("stop").addEventListener("click", () => post("/api/cloud/stop"));
  S.renderKeys(byId("keys"), "list");
  refresh();
})();
