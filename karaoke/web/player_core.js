// Player logic without DOM or audio access at load, so tests can run it in JavaScriptCore.
(function () {
  const HOLD = 0.3; // seconds a sung line stays up; a display choice, not a measurement
  const GAP = 5; // a pause this long gets a countdown unless the line says otherwise
  const COUNT = 3; // seconds counted down
  const LEAD = 0.05; // seconds between asking for playback and the common start of the stems
  const KEYS = new Map([
    ["ArrowUp", "voiceUp"], ["ArrowRight", "voiceUp"], ["ArrowDown", "voiceDown"],
    ["ArrowLeft", "voiceDown"], [" ", "togglePlay"], ["l", "toggleMode"], ["L", "toggleMode"],
    ["f", "fullscreen"], ["F", "fullscreen"], ["-", "delayDown"], ["_", "delayDown"], ["+", "delayUp"],
    ["=", "delayUp"], ["q", "phones"], ["Q", "phones"], ["?", "help"], ["h", "help"], ["H", "help"], ["Escape", "back"],
  ]);

  const clamp = (v, low, high) => Math.min(high, Math.max(low, v));

  function wordFill(word, t) {
    if (t < word.start) return 0;
    if (t >= word.end) return 1;
    return (t - word.start) / (word.end - word.start);
  }

  function wordState(word, t) {
    if (t < word.start) return "upcoming";
    return t >= word.end ? "done" : "active";
  }

  function lineView(lines, t) {
    if (!lines.length) return { current: -1, next: -1 };
    let current = lines.findIndex((line, i) => {
      const after = i + 1 < lines.length ? lines[i + 1].start : Infinity;
      return t < Math.min(line.end + HOLD, after);
    });
    if (current < 0) current = lines.length - 1;
    return { current, next: current + 1 < lines.length ? current + 1 : -1 };
  }

  // The countdown to show at t: { line, number, left (1 to 0 of the ring) }, or null.
  function countdown(lines, t) {
    const i = lineView(lines, t).current;
    if (i < 0 || t >= lines[i].start) return null;
    const line = lines[i];
    const prevEnd = i > 0 ? lines[i - 1].end : 0;
    if (!(line.countdown ?? line.start - prevEnd >= GAP)) return null;
    // Never while the line before is still up.
    if (t < Math.max(line.start - COUNT, i > 0 ? prevEnd + HOLD : 0)) return null;
    const seconds = line.start - t;
    return { line: i, number: Math.ceil(seconds - 1e-6), left: seconds / COUNT };
  }

  function fills(line, t, mode) {
    return line.words.map((word) => (mode === "lines" ? Number(t >= line.start) : wordFill(word, t)));
  }

  const direction = (lang) => (lang === "fa" ? "rtl" : "ltr");
  const fillSide = (lang) => (direction(lang) === "rtl" ? "to left" : "to right");

  function defaultMode(song, query) {
    if (query === "words" || query === "lines") return query;
    return song.reviewed ? "words" : "lines";
  }

  const clampVoice = (v) => clamp(v, 0, 1);
  const stepVoice = (v, dir) => Math.round(clampVoice(v + 0.1 * dir) * 100) / 100;
  const keyAction = (key) => KEYS.get(key) || null;
  const lyricsTime = (audioPos, delayMs) => audioPos - delayMs / 1000;

  function formatClock(seconds) {
    const whole = Math.floor(seconds);
    return Math.floor(whole / 60) + ":" + String(whole % 60).padStart(2, "0");
  }

  // The context time of the sound that is leaving the speakers now.
  function outputTime(ctx, nowMs) {
    const stamp = ctx.getOutputTimestamp ? ctx.getOutputTimestamp() : null;
    if (stamp && stamp.contextTime > 0 && stamp.performanceTime > 0) {
      return stamp.contextTime + (nowMs - stamp.performanceTime) / 1000;
    }
    return ctx.currentTime - (ctx.outputLatency || 0);
  }

  const nowMs = () => (globalThis.performance ? globalThis.performance.now() : Date.now());

  // buffers is {vocals, instrumental}, or {source} for a song without stems.
  function createMixer(ctx, buffers) {
    const names = Object.keys(buffers);
    const hasVoice = names.includes("vocals");
    const duration = Math.max(...names.map((name) => buffers[name].duration));
    const music = ctx.createGain();
    music.connect(ctx.destination);
    let voiceGain = null;
    if (hasVoice) {
      voiceGain = ctx.createGain();
      voiceGain.gain.value = 0; // the singer is off before anything can start
      voiceGain.connect(ctx.destination);
    }
    let voice = 0;
    let playing = false;
    let offset = 0;
    let startedAt = 0;
    let sources = [];

    function start() {
      startedAt = ctx.currentTime + LEAD;
      sources = names.map((name) => {
        const node = ctx.createBufferSource();
        node.buffer = buffers[name];
        node.connect(name === "vocals" ? voiceGain : music);
        node.start(startedAt, offset);
        return node;
      });
      playing = true;
    }

    function halt() {
      for (const node of sources) {
        node.stop();
        node.disconnect();
      }
      sources = [];
      playing = false;
    }

    function position() {
      if (!playing) return offset;
      return clamp(offset + outputTime(ctx, nowMs()) - startedAt, offset, duration);
    }

    return {
      hasVoice,
      duration,
      get playing() { return playing; },
      position,
      voice: () => voice,
      play() {
        if (playing) return;
        if (offset >= duration) offset = 0;
        start();
      },
      pause() {
        if (!playing) return;
        offset = position();
        halt();
      },
      seek(t) {
        const resume = playing;
        if (resume) halt();
        offset = clamp(t, 0, duration);
        if (resume) start();
      },
      setVoice(v) {
        if (!hasVoice) return;
        voice = clampVoice(v);
        voiceGain.gain.setTargetAtTime(voice, ctx.currentTime, 0.02);
      },
    };
  }

  function syncVoice(slider, mixer) {
    slider.value = String(mixer.voice());
  }

  function bindVoice(slider, mixer) {
    syncVoice(slider, mixer); // overrides a value the browser restored
    slider.addEventListener("input", () => mixer.setVoice(Number(slider.value)));
  }

  function applyDirection(el, lang, dir = direction(lang)) {
    el.setAttribute("dir", dir);
    el.setAttribute("lang", lang);
  }

  // One span per word; the word text is not split, so Persian letters keep joining.
  function renderLine(doc, el, line) {
    el.textContent = "";
    if (!line) return [];
    return line.words.map((word, i) => {
      if (i > 0) el.appendChild(doc.createTextNode(" "));
      const span = doc.createElement("span");
      span.className = "word";
      span.textContent = word.text;
      el.appendChild(span);
      return span;
    });
  }

  // The two lines, their fill and the countdown: the same drawing on the TV and on phones.
  function createDisplay(doc, lyrics, ring) {
    const elements = [lyrics.querySelector(".current"), lyrics.querySelector(".next")];
    let shown = "", spans = [[], []], painted = [[], []], counted = 0;

    function drawCountdown(lines, t) {
      const count = countdown(lines, t);
      ring.classList.toggle("on", Boolean(count));
      const number = count ? count.number : 0;
      if (count) ring.style.setProperty("--left", count.left);
      if (number === counted) return;
      counted = number;
      // A new element restarts the pulse.
      const label = doc.createElement("span");
      label.textContent = number || "";
      ring.replaceChildren(label);
    }

    return {
      reset() { shown = ""; }, // other lines: build them again
      draw(lines, t, mode) {
        const view = lineView(lines, t);
        drawCountdown(lines, t);
        const indexes = [view.current, view.next];
        const key = indexes.join();
        if (key !== shown) {
          shown = key;
          spans = indexes.map((index, i) => renderLine(doc, elements[i], lines[index]));
          painted = [[], []];
        }
        indexes.forEach((index, i) => {
          if (index < 0) return;
          fills(lines[index], t, mode).forEach((fill, j) => {
            if (painted[i][j] === fill) return;
            painted[i][j] = fill;
            spans[i][j].style.setProperty("--p", fill);
          });
        });
      },
    };
  }

  // Where the TV is now, from what it last reported: { position, playing, at } with `at` in milliseconds.
  const livePosition = (live, now) => live.position + (live.playing ? Math.max(0, now - live.at) / 1000 : 0);

  globalThis.KaraokeCore = {
    createDisplay, livePosition,
    wordFill, wordState, lineView, countdown, fills, direction, fillSide, defaultMode, clampVoice, stepVoice,
    keyAction, lyricsTime, formatClock, outputTime, createMixer, bindVoice, syncVoice, applyDirection,
    renderLine,
  };
})();
