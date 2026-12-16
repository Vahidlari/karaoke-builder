// The TV page: DOM and browser wiring. The logic is in player_core.js.
(function () {
  const core = globalThis.KaraokeCore;
  const { getJSON } = globalThis.KaraokeCommon;
  const DELAY_KEY = "karaoke.lyricsDelayMs";
  const IDLE_MS = 3000;
  const $ = (id) => document.getElementById(id);

  const songId = location.pathname.split("/").filter(Boolean).pop();
  const lyrics = $("lyrics");
  const lineElements = [lyrics.querySelector(".current"), lyrics.querySelector(".next")];
  const slider = $("voice");

  let song, ctx, mixer, mode;
  let delay = readDelay();
  let started = false;
  let shown = "";
  let counted = 0; // the number in the countdown ring
  let spans = [[], []];
  let painted = [[], []];
  let activity = performance.now();

  function readDelay() {
    try {
      return Number(localStorage.getItem(DELAY_KEY)) || 0;
    } catch {
      return 0; // storage is switched off
    }
  }

  function changeDelay(step) {
    delay += step;
    try {
      localStorage.setItem(DELAY_KEY, String(delay));
    } catch {
      // storage is switched off: the delay lasts until the page is closed
    }
    showDelay();
  }

  function showDelay() {
    $("delay").textContent = "Lyrics delay " + delay + " ms (− / +)";
  }

  function showMode() {
    $("mode").textContent = mode === "words" ? "Word by word" : "Line by line";
  }

  async function load() {
    try {
      song = await getJSON("/api/player/songs/" + songId);
      $("title").textContent = song.title;
      document.title = "Karaoke: " + song.title;
      if (!song.playable) {
        $("status").textContent = song.label;
        $("go").hidden = true;
        return;
      }
      core.applyDirection(lyrics, song.language, song.dir);
      mode = core.defaultMode(song, new URLSearchParams(location.search).get("mode"));
      const Context = window.AudioContext || window.webkitAudioContext;
      ctx = new Context(); // stays suspended until the viewer presses play
      const names = Object.keys(song.audio);
      const decoded = await Promise.all(names.map(async (name) => {
        const response = await fetch(song.audio[name]);
        if (!response.ok) throw new Error("The server answered " + response.status + " for the audio.");
        const data = await response.arrayBuffer();
        try {
          return await ctx.decodeAudioData(data);
        } catch (error) {
          throw new Error("This browser cannot play the song files (" + error.name + "). Try Chrome.");
        }
      }));
      mixer = core.createMixer(ctx, Object.fromEntries(names.map((name, i) => [name, decoded[i]])));
      core.bindVoice(slider, mixer);
      $("voice-label").hidden = !mixer.hasVoice;
      showMode();
      showDelay();
      draw();
      $("status").textContent = "";
      $("go").disabled = false;
      $("go").focus();
    } catch (error) {
      $("status").textContent = error.message;
    }
  }

  function requestFull() {
    const root = document.documentElement;
    const request = root.requestFullscreen || root.webkitRequestFullscreen;
    if (!request) return;
    const result = request.call(root);
    if (result) result.catch(() => {}); // a refusal is fine
  }

  function toggleFull() {
    if (document.fullscreenElement || document.webkitFullscreenElement) {
      (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    } else {
      requestFull();
    }
  }

  async function start() {
    if (!mixer || started) return;
    started = true;
    $("help").hidden = true;
    const resumed = ctx.resume();
    requestFull(); // must happen while the click or key press still counts
    await resumed;
    $("start").hidden = true;
    $("controls").hidden = false;
    activity = performance.now();
    mixer.play();
    requestAnimationFrame(frame);
  }

  function togglePlay() {
    if (mixer.playing) {
      mixer.pause();
    } else {
      ctx.resume();
      mixer.play();
    }
    activity = performance.now();
  }

  function drawCountdown(t) {
    const ring = $("countdown");
    const count = core.countdown(song.lines, t);
    ring.classList.toggle("on", Boolean(count));
    const number = count ? count.number : 0;
    if (count) ring.style.setProperty("--left", count.left);
    if (number === counted) return;
    counted = number;
    // A new element restarts the pulse.
    const label = document.createElement("span");
    label.textContent = number || "";
    ring.replaceChildren(label);
  }

  // Show the two lines for the current time and fill their words.
  function draw() {
    const t = core.lyricsTime(mixer.position(), delay);
    const view = core.lineView(song.lines, t);
    drawCountdown(t);
    const indexes = [view.current, view.next];
    const key = indexes.join();
    if (key !== shown) {
      shown = key;
      spans = indexes.map((index, i) => core.renderLine(document, lineElements[i], song.lines[index]));
      painted = [[], []];
    }
    indexes.forEach((index, i) => {
      if (index < 0) return;
      core.fills(song.lines[index], t, mode).forEach((fill, j) => {
        if (painted[i][j] === fill) return;
        painted[i][j] = fill;
        spans[i][j].style.setProperty("--p", fill);
      });
    });
  }

  function frame(now) {
    if (mixer.playing && mixer.position() >= mixer.duration - 0.01) {
      mixer.pause();
      mixer.seek(mixer.duration); // so that Play starts the song again
    }
    draw();
    const position = mixer.position();
    const ended = !mixer.playing && position >= mixer.duration - 0.01;
    $("done").hidden = !ended;
    $("play").textContent = mixer.playing ? "Pause" : "Play";
    $("progress-done").style.setProperty("--done", (100 * position) / mixer.duration + "%");
    $("clock").textContent = core.formatClock(position) + " / " + core.formatClock(mixer.duration);
    document.body.classList.toggle("idle", mixer.playing && now - activity > IDLE_MS);
    requestAnimationFrame(frame);
  }

  function toggleMode() {
    mode = mode === "words" ? "lines" : "words";
    showMode();
    draw();
  }

  function stepVoice(dir) {
    mixer.setVoice(core.stepVoice(mixer.voice(), dir));
    core.syncVoice(slider, mixer);
  }

  function toggleHelp() {
    $("help").hidden = !$("help").hidden;
    activity = performance.now();
  }

  const ACTIONS = {
    help: toggleHelp,
    voiceUp: () => stepVoice(1),
    voiceDown: () => stepVoice(-1),
    togglePlay,
    toggleMode,
    fullscreen: toggleFull,
    delayDown: () => changeDelay(-50),
    delayUp: () => changeDelay(50),
    back: () => location.assign("/"),
  };

  document.addEventListener("keydown", (event) => {
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    activity = performance.now();
    const action = core.keyAction(event.key);
    if (action === "help") {
      event.preventDefault();
      return toggleHelp();
    }
    if (action === "back") return $("help").hidden ? ACTIONS.back() : toggleHelp();
    if (!mixer) return;
    if (!started) {
      // A focused button or link handles Enter itself.
      const own = event.key === "Enter" && ["BUTTON", "A"].includes(event.target.tagName);
      if (!own && (event.key === " " || event.key === "Enter")) {
        event.preventDefault();
        start();
      }
      return;
    }
    if (!action) return;
    // The focused slider moves itself with the arrows; doing it here too would be a double step.
    if (event.target === slider && (action === "voiceUp" || action === "voiceDown")) return;
    event.preventDefault();
    if (action === "togglePlay" && event.repeat) return;
    ACTIONS[action]();
  });
  for (const type of ["mousemove", "mousedown", "touchstart"]) {
    document.addEventListener(type, () => { activity = performance.now(); });
  }

  for (const button of document.querySelectorAll(".help-button")) {
    button.addEventListener("click", toggleHelp);
  }
  $("help-close").addEventListener("click", toggleHelp);
  $("go").addEventListener("click", start);
  $("play").addEventListener("click", togglePlay);
  $("mode").addEventListener("click", toggleMode);
  $("full").addEventListener("click", toggleFull);
  $("progress").addEventListener("click", (event) => {
    const box = $("progress").getBoundingClientRect();
    mixer.seek(((event.clientX - box.left) / box.width) * mixer.duration);
  });

  window.addEventListener("pagehide", () => {
    if (mixer) mixer.pause();
    if (ctx) ctx.close();
  });
  // A page brought back by the Back button has a closed audio context: load it afresh.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) location.reload();
  });

  load();
})();
