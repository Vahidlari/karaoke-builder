// Add a song: a link, or a dropped or chosen file. Then on to its lyrics.
(function () {
  const S = globalThis.KaraokeSongs;
  const byId = (id) => document.getElementById(id);
  let busy = false;

  function showError(text) {
    byId("error").textContent = text;
    byId("error").hidden = !text;
  }

  function setBusy(text) {
    busy = Boolean(text);
    byId("status").textContent = text;
    for (const id of ["link", "add", "file"]) byId(id).disabled = busy;
  }

  async function send(url, body, text) {
    if (busy) return;
    showError("");
    setBusy(text);
    try {
      const song = await S.postJSON(url, body);
      if (song.warnings && song.warnings.length) {
        sessionStorage.setItem("warnings:" + song.id, JSON.stringify(song.warnings));
      }
      globalThis.location.assign("/songs/" + song.id + "/lyrics?find=1");
    } catch (error) {
      setBusy("");
      showError(error.message);
    }
  }

  function sendFile(file) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    send("/api/songs/upload", form, "Copying…");
  }

  byId("link-form").addEventListener("submit", (event) => {
    event.preventDefault();
    send("/api/songs", { url: byId("link").value }, "Downloading… (can take a minute)");
  });
  byId("file").addEventListener("change", () => sendFile(byId("file").files[0]));

  // The whole window takes a drop, so a miss does not open the file in the browser.
  document.addEventListener("dragover", (event) => {
    event.preventDefault();
    byId("drop").classList.add("active");
  });
  document.addEventListener("dragleave", (event) => {
    if (!event.relatedTarget) byId("drop").classList.remove("active");
  });
  document.addEventListener("drop", (event) => {
    event.preventDefault();
    byId("drop").classList.remove("active");
    sendFile(event.dataTransfer.files[0]);
  });
  document.addEventListener("keydown", (event) => {
    if (S.formKey("add", event.key, event) === "back") globalThis.location.assign("/songs");
  });
  globalThis.addEventListener("pageshow", () => setBusy(""));
  S.renderKeys(byId("keys"), "add");
})();
