// The lyrics screen: look them up, search, paste or draft them, then "Looks right".
(function () {
  const { getJSON, el } = globalThis.KaraokeCommon;
  const S = globalThis.KaraokeSongs;
  const byId = (id) => document.getElementById(id);
  const songId = globalThis.location.pathname.split("/")[2];
  const api = "/api/songs/" + songId;
  const FIELDS = ["title", "artist", "language", "lyrics"];
  let song = null, saved = "", lrclibId = null, source = "typed", languageTouched = false;
  let leaving = false, timer = null;

  const values = () => JSON.stringify(FIELDS.map((id) => byId(id).value));
  const dirty = () => Boolean(song) && values() !== saved;

  function showError(text) {
    byId("error").textContent = text;
    byId("error").hidden = !text;
  }

  function update() {
    byId("count").textContent = S.lineCount(byId("lyrics").value);
    byId("lyrics").lang = byId("language").value;
    if (song) {
      byId("search").href = S.searchHref(song.search_base, byId("title").value, byId("artist").value,
                                         byId("language").value);
    }
  }

  function setLyrics(text, from, id) {
    byId("lyrics").value = text;
    source = from;
    lrclibId = id;
    update();
  }

  // Everything that follows the song's state; it never touches what was typed.
  function showState() {
    const locked = !song.editable;
    for (const id of ["title", "artist", "lyrics"]) byId(id).readOnly = locked;
    for (const id of ["language", "find", "confirm"]) byId(id).disabled = locked;
    const canDraft = song.editable && !song.drafting
      && (song.status === "needs_lyrics" || (song.status === "failed" && !song.lyrics));
    byId("draft").disabled = !canDraft;
    const minutes = song.estimate_s.draft ? " (about " + Math.ceil(song.estimate_s.draft / 60) + " min)" : "";
    byId("draft").textContent = "Make a draft from the singing" + minutes;
    byId("use-draft").hidden = byId("draft-note").hidden = !(song.draft && song.editable);
    const parts = [];
    if (song.detail) parts.push(song.detail);
    else if (locked) parts.push("This song is being made or is already fixed.");
    if (song.timeline.minutes_add_to_ready !== null) {
      parts.push("Added to ready: " + song.timeline.minutes_add_to_ready + " min.");
    }
    byId("state").textContent = parts.join(" ");
  }

  async function poll() {
    try {
      const now = await getJSON(api);
      const untouched = !dirty();
      song = now;
      if (untouched && now.lyrics && byId("lyrics").value !== now.lyrics) {
        byId("lyrics").value = now.lyrics;
        saved = values();
        update();
      }
      showState();
    } catch (error) {
      showError(error.message);
    }
    wait();
  }

  function wait() {
    clearTimeout(timer);
    if (song.drafting || song.status === "processing" || song.status === "queued") {
      timer = setTimeout(poll, 3000);
    }
  }

  function use(match) {
    setLyrics(match.text, "lrclib", match.id);
    if (!languageTouched) byId("language").value = match.language;
    update();
  }

  function clock(seconds) {
    if (!seconds) return "?";
    const whole = Math.round(seconds);
    return Math.floor(whole / 60) + ":" + String(whole % 60).padStart(2, "0");
  }

  async function find(fill) {
    byId("lookup").textContent = "Looking for lyrics…";
    byId("matches").replaceChildren();
    const query = new URLSearchParams({ title: byId("title").value, artist: byId("artist").value });
    try {
      const data = await getJSON(api + "/lrclib?" + query);
      if (data.error) { byId("lookup").textContent = data.error; return; }
      byId("lookup").textContent = data.results.length
        ? "" : "Nothing found. Search the web and paste, or make a draft.";
      byId("matches").replaceChildren(...data.results.map((match) => {
        const button = el("button", { type: "button" }, ["Use"]);
        button.addEventListener("click", () => use(match));
        const times = match.synced ? ", with line times" : "";
        const text = match.track + " – " + match.artist + " (" + clock(match.duration) + ")" + times;
        return el("li", {}, [button, el("span", { dir: "auto" }, [" " + text])]);
      }));
      if (fill && data.results.length && !byId("lyrics").value.trim()) use(data.results[0]);
    } catch (error) {
      byId("lookup").textContent = error.message + " You can still paste the lyrics.";
    }
  }

  async function confirmLyrics() {
    if (!song || byId("confirm").disabled) return;
    showError("");
    byId("confirm").disabled = true;
    try {
      await S.postJSON(api + "/confirm", {
        title: byId("title").value, artist: byId("artist").value, language: byId("language").value,
        lyrics: byId("lyrics").value, lrclib_id: lrclibId, source,
      });
      leaving = true;
      globalThis.location.assign("/songs");
    } catch (error) {
      byId("confirm").disabled = false;
      showError(error.message);
    }
  }

  function back() {
    if (dirty() && !globalThis.confirm("Throw away the changes on this page?")) return;
    leaving = true;
    globalThis.location.assign("/songs");
  }

  async function load() {
    try {
      song = await getJSON(api);
    } catch (error) {
      byId("state").textContent = error.message;
      return;
    }
    byId("title").value = song.title;
    byId("artist").value = song.artist;
    byId("language").value = song.language || "en";
    byId("lyrics").value = song.lyrics;
    saved = values();
    update();
    showState();
    wait();
    const warnings = JSON.parse(sessionStorage.getItem("warnings:" + songId) || "[]");
    byId("warnings").replaceChildren(...warnings.map((text) => el("li", {}, [text])));
    byId("warnings").hidden = !warnings.length;
    const wanted = new URLSearchParams(globalThis.location.search).get("find") === "1";
    if (wanted && song.editable && !song.lyrics) find(true);
  }

  for (const id of ["title", "artist"]) byId(id).addEventListener("input", update);
  byId("language").addEventListener("change", () => { languageTouched = true; update(); });
  byId("lyrics").addEventListener("input", () => {
    if (!byId("lyrics").value.trim()) { source = "typed"; lrclibId = null; }
    update();
  });
  byId("find").addEventListener("click", () => find(false));
  byId("use-draft").addEventListener("click", () => {
    if (byId("lyrics").value.trim() && !globalThis.confirm("Replace the lyrics with the draft?")) return;
    setLyrics(song.draft.trim(), "draft", null);
  });
  byId("draft").addEventListener("click", async () => {
    showError("");
    byId("draft").disabled = true;
    try {
      await S.postJSON(api + "/draft");
    } catch (error) {
      showError(error.message);
    }
    poll();
  });
  byId("confirm").addEventListener("click", confirmLyrics);
  byId("back").addEventListener("click", (event) => { event.preventDefault(); back(); });
  document.addEventListener("keydown", (event) => {
    const action = S.formKey("lyrics", event.key, event);
    if (!action || event.repeat) return;
    event.preventDefault();
    if (action === "back") back();
    else confirmLyrics();
  });
  globalThis.addEventListener("beforeunload", (event) => {
    if (!leaving && dirty()) event.preventDefault();
  });
  S.renderKeys(byId("keys"), "lyrics");
  load();
})();
