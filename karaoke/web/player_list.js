// The song list: play only.
(function () {
  const { getJSON, el } = globalThis.KaraokeCommon;
  const PLAY = { words: "Play", lines: "Play line by line" };

  function row(song) {
    const link = song.action
      ? [el("a", { class: "button", href: "/player/" + song.id + "?mode=" + song.action }, [PLAY[song.action]])]
      : [];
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
      const { songs } = await getJSON("/api/player/songs");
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
