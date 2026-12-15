// Pure logic of the song pages; no DOM, so the tests can run it in JavaScriptCore.
(function () {
  const WORD = { fa: "متن آهنگ", de: "Songtext", en: "lyrics" };
  const LIST_KEYS = {
    a: "add", A: "add", ArrowUp: "up", ArrowDown: "down", Enter: "open",
    t: "fix", T: "fix", w: "warm", W: "warm",
  };

  function listKey(key, mods) {
    if (mods.metaKey || mods.ctrlKey || mods.altKey) return null;
    return Object.prototype.hasOwnProperty.call(LIST_KEYS, key) ? LIST_KEYS[key] : null;
  }

  function formKey(page, key, mods) {
    if (key === "Escape") return "back";
    if (page === "lyrics" && key === "Enter" && (mods.metaKey || mods.ctrlKey)) return "confirm";
    return null;
  }

  // Shown on every page. A native entry is a key the browser handles by itself.
  const ESC = [{ key: "Escape" }];
  const KEY_HELP = {
    list: [
      { keys: "A", text: "Add a song", events: [{ key: "a" }, { key: "A" }] },
      { keys: "↑ ↓", text: "Choose a song", events: [{ key: "ArrowUp" }, { key: "ArrowDown" }] },
      { keys: "Enter", text: "Main button of the chosen song (Play, Find, Retry)", events: [{ key: "Enter" }] },
      { keys: "T", text: "Fix timing of the chosen song", events: [{ key: "t" }, { key: "T" }] },
      { keys: "W", text: "Warm up the cloud", events: [{ key: "w" }, { key: "W" }] },
    ],
    add: [
      { keys: "⌘V", text: "Paste a link", native: true },
      { keys: "Enter", text: "Add the link", native: true },
      { keys: "Esc", text: "Back to the songs", events: ESC },
      { keys: "Drop", text: "Drop an audio file anywhere on this page", native: true },
    ],
    lyrics: [
      {
        keys: "⌘ Enter (or Ctrl Enter)", text: "Looks right – make karaoke",
        events: [{ key: "Enter", metaKey: true }, { key: "Enter", ctrlKey: true }],
      },
      { keys: "Esc", text: "Back to the songs (asks first if there are unsaved changes)", events: ESC },
    ],
  };

  function move(index, count, step) {
    if (count <= 0) return -1;
    return Math.min(count - 1, Math.max(0, index + step));
  }

  function searchHref(base, title, artist, lang) {
    return base + encodeURIComponent([title, artist, WORD[lang]].filter(Boolean).join(" "));
  }

  function lineCount(text) {
    return text.split("\n").filter((line) => line.trim()).length;
  }

  function mainAction(row) {
    return (row && row.actions[0]) || null;
  }

  // editorSongs is the answer of the timing editor, or null when there is no editor.
  function withFixLinks(rows, editorSongs) {
    const editable = new Set(
      ((editorSongs && editorSongs.songs) || []).filter((s) => s.editable).map((s) => s.id));
    return rows.map((row) => {
      if (!editable.has(row.id)) return row;
      const fix = { kind: "fix", label: "Fix timing", href: "/editor/" + row.id };
      return Object.assign({}, row, { actions: row.actions.concat([fix]) });
    });
  }

  async function postJSON(url, body) {
    const options = { method: "POST" };
    if (body instanceof globalThis.FormData) {
      options.body = body;
    } else if (body !== undefined) {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options);
    let data = null;
    try { data = await response.json(); } catch (error) { data = null; }
    if (!response.ok) throw new Error((data && data.error) || "The server answered " + response.status);
    return data;
  }

  function renderKeys(list, page) {
    for (const entry of KEY_HELP[page]) {
      list.append(globalThis.KaraokeCommon.el("dt", {}, [entry.keys]),
                  globalThis.KaraokeCommon.el("dd", {}, [entry.text]));
    }
  }

  globalThis.KaraokeSongs = {
    listKey, formKey, KEY_HELP, move, searchHref, lineCount, mainAction, withFixLinks, postJSON, renderKeys,
  };
})();
