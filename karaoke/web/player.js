// The TV page: DOM and browser wiring. The logic is in player_core.js.
(function () {
  const core = globalThis.KaraokeCore;
  const { getJSON } = globalThis.KaraokeCommon;
  const DELAY_KEY = "karaoke.lyricsDelayMs";
  const IDLE_MS = 3000;
  const $ = (id) => document.getElementById(id);

  const songId = location.pathname.split("/").filter(Boolean).pop();
  const lyrics = $("lyrics");
  const display = core.createDisplay(document, lyrics, $("countdown"));
  const slider = $("voice");

  let song, ctx, mixer, mode;
  let delay = readDelay();
  let started = false;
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
    publish();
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
      showPhones();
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
    $("phones").hidden = true; // Q brings it back
    publish();
    setInterval(publish, 1000);
    requestAnimationFrame(frame);
  }

  function togglePlay() {
    if (mixer.playing) {
      mixer.pause();
    } else {
      ctx.resume();
      mixer.play();
    }
    publish();
    activity = performance.now();
  }

  function draw() {
    display.draw(song.lines, core.lyricsTime(mixer.position(), delay), mode);
  }

  // Tell the Mac what is on screen, for the phones. A failure only means they wait.
  function publish(gone = false) {
    if (!started) return;
    const state = gone ? { song_id: null } : {
      song_id: songId, position: core.lyricsTime(mixer.position(), delay), playing: mixer.playing, mode,
    };
    fetch("/api/phone/state", {
      method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state),
    }).catch(() => {});
  }

  async function showPhones() {
    try {
      const { url } = await getJSON("/api/phone/info");
      if (!url) return; // no network
      $("qr").src = "/api/phone/qr.svg";
      $("phone-url").textContent = url;
      $("phones").hidden = false;
    } catch {
      // no phone page: the TV works without it
    }
  }

  function frame(now) {
    if (mixer.playing && mixer.position() >= mixer.duration - 0.01) {
      mixer.pause();
      mixer.seek(mixer.duration); // so that Play starts the song again
      publish();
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
    publish();
  }

  function stepVoice(dir) {
    mixer.setVoice(core.stepVoice(mixer.voice(), dir));
    core.syncVoice(slider, mixer);
  }

  function togglePhones() {
    if ($("phones").hidden) showPhones();
    else $("phones").hidden = true;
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
    phones: togglePhones,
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
    if (action === "phones") return togglePhones();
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
  $("phones-button").addEventListener("click", togglePhones);
  $("progress").addEventListener("click", (event) => {
    const box = $("progress").getBoundingClientRect();
    mixer.seek(((event.clientX - box.left) / box.width) * mixer.duration);
    publish();
  });

  window.addEventListener("pagehide", () => {
    publish(true);
    if (mixer) mixer.pause();
    if (ctx) ctx.close();
  });
  // A page brought back by the Back button has a closed audio context: load it afresh.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) location.reload();
  });

  load();
})();
