// The phone page: asks the Mac what the TV shows and draws the same lines. Read-only.
(function () {
  const core = globalThis.KaraokeCore;
  const POLL_MS = 500;
  const $ = (id) => document.getElementById(id);
  const token = new URLSearchParams(location.search).get("t") || "";
  const lyrics = $("lyrics");
  const display = core.createDisplay(document, lyrics, $("countdown"));

  let key = ""; // which lyrics are held
  let song = null;
  let live = null; // what the TV last reported, and when

  function show(message) {
    $("status").textContent = message;
    lyrics.hidden = Boolean(message);
  }

  async function poll() {
    try {
      const asked = performance.now();
      const query = new URLSearchParams({ t: token, have: key });
      const response = await fetch("/phone/api/state?" + query, { signal: AbortSignal.timeout(5000) });
      if (response.status === 403) {
        live = null;
        show("Scan the QR code on the TV again.");
        return; // the old code will never work again
      }
      if (!response.ok) throw new Error("status " + response.status);
      const state = await response.json();
      if (!state.song) {
        live = null;
        $("title").textContent = "";
        show("Waiting for the next song…");
      } else {
        if (state.lyrics) {
          key = state.song;
          song = state.lyrics;
          core.applyDirection(lyrics, song.language, song.dir);
          display.reset();
        }
        // The answer is about half a round trip old when it arrives.
        const now = performance.now();
        live = { ...state, at: now - (now - asked) / 2 };
        $("title").textContent = song.title;
        show("");
      }
    } catch {
      live = null;
      show("No connection to the Mac. Is this phone on the same Wi-Fi?");
    }
    setTimeout(poll, POLL_MS);
  }

  function frame() {
    if (live && song) display.draw(song.lines, core.livePosition(live, performance.now()), live.mode);
    requestAnimationFrame(frame);
  }

  poll();
  requestAnimationFrame(frame);
})();
