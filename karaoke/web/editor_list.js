// The editor's song list: a "Fix timing" link for every song that can be edited.
(function () {
  const { getJSON, el } = globalThis.KaraokeCommon;

  function row(song) {
    const link = song.editable ? [el("a", { class: "button", href: "/editor/" + song.id }, ["Fix timing"])] : [];
    return el("tr", {}, [
      el("td", { dir: "auto" }, [song.title]),
      el("td", { dir: "auto" }, [song.artist]),
      el("td", {}, [song.label]),
      el("td", {}, link),
    ]);
  }

  async function load() {
    const message = document.getElementById("message");
    try {
      const { songs } = await getJSON("/api/editor/songs");
      if (!songs.length) {
        message.textContent = "No songs yet.";
        return;
      }
      const table = document.getElementById("songs");
      table.querySelector("tbody").replaceChildren(...songs.map(row));
      table.hidden = false;
      message.hidden = true;
    } catch (error) {
      message.textContent = "The song list could not be loaded. " + error.message;
    }
  }

  load();
})();
