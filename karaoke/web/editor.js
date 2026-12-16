// Wires the timing editor page to editor_core.js. Times live here until Save.
(function () {
  const { getJSON, el } = globalThis.KaraokeCommon;
  const E = globalThis.KaraokeEditor;
  const EDGE = 10; // pixels at each end of a block that change its start or end
  const $ = (id) => document.getElementById(id);
  const audio = $("audio");
  const id = decodeURIComponent(location.pathname.split("/").pop());
  const api = "/api/editor/songs/" + encodeURIComponent(id);

  let song = null;
  let lines = [];
  let version = null;
  let wave = null; // peaks per frame, when the browser can decode the file
  let onsets = [];
  let duration = 0;
  let sel = { line: 0, word: 0 };
  let view = { start: 0, span: E.SPAN };
  let tapper = null;
  let stopAt = null; // "play line" pauses here
  let grab = null; // the word being dragged
  let dirty = false;
  let problems = [];
  let rangeEnd = null; // the other end of a Shift-clicked range of lines
  let clipboard = null; // copied lines
  let form = null; // what the text field is for
  let free = false; // scrolled by hand: the view stops following playback
  let pan = null; // the waveform being dragged
  let rows = [];
  let marked = [];
  const history = E.createHistory();

  const shown = () => (tapper ? tapper.working() : lines);
  const say = (text) => { $("message").textContent = text; };

  function select(line, word) {
    const li = Math.max(0, Math.min(lines.length - 1, line));
    sel = { line: li, word: Math.max(0, Math.min(lines[li].words.length - 1, word || 0)) };
  }

  // Show the selected line in the strip.
  function frameLine() {
    if (lines[sel.line].words.length) view = E.lineWindow(lines, sel.line);
  }

  function goToLine(li, seek) {
    closeForm();
    rangeEnd = null;
    select(li, 0);
    stopAt = null;
    free = false;
    frameLine();
    const first = lines[sel.line].words[0];
    if (seek && first) audio.currentTime = first.start;
    render();
  }

  // Every change to the times goes through here.
  function apply(next, before = lines) {
    if (JSON.stringify(next) === JSON.stringify(before)) return;
    closeForm();
    rangeEnd = null;
    history.push(before);
    lines = next;
    dirty = true;
    $("play-song").hidden = true;
    say("Not saved yet.");
    render();
  }

  function render() {
    const current = shown();
    const next = tapper ? tapper.next() : null;
    problems = E.problems(lines, duration);
    const list = $("lines");
    rows = current.map((line, li) => {
      const words = line.words.map((word, wi) => {
        const span = el("span", {}, [word.text]);
        span.classList.toggle("selected", li === sel.line && wi === sel.word);
        span.classList.toggle("next-tap", Boolean(next && next.line === li && next.word === wi));
        span.addEventListener("click", (event) => {
          if (tapper) return;
          if (event.shiftKey) return selectRange(li);
          goToLine(li, true);
          sel.word = wi;
          render();
        });
        return span;
      });
      const state = el("button", { type: "button", class: "state", title: "Key O" },
                       [line.flagged ? "looks wrong" : "ok"]);
      state.classList.toggle("wrong", line.flagged);
      state.addEventListener("click", (event) => {
        event.stopPropagation();
        if (!tapper) apply(E.toggleFlag(lines, li));
      });
      const again = el("button", { type: "button", title: "Key T" }, ["Tap it again"]);
      again.addEventListener("click", (event) => {
        event.stopPropagation();
        if (tapper) return;
        select(li, 0);
        startTapping(li, li);
      });
      const problem = tapper ? null : problems.find((p) => p.line === li);
      const item = el("li", {}, [
        el("span", { class: "time" }, [line.words.length ? E.formatTime(line.words[0].start) : ""]),
        el("span", { class: "words", lang: song.language }, words.flatMap((span, i) => (i ? [" ", span] : [span]))),
        state,
        el("span", { class: "problem" }, [problem ? problem.text : ""]),
        el("span", { class: "count", title: "Countdown before this line" },
           [E.hasCountdown(current, li) ? "3·2·1" : ""]),
        again,
      ]);
      item.classList.toggle("selected", li === sel.line);
      const [first, last] = range();
      item.classList.toggle("in-range", li >= first && li <= last);
      // Shift-click picks a range of lines, not text.
      item.addEventListener("mousedown", (event) => { if (event.shiftKey) event.preventDefault(); });
      item.addEventListener("click", (event) => {
        if (tapper || event.target.closest("button, .words span")) return;
        if (event.shiftKey) selectRange(li);
        else goToLine(li, true);
      });
      return { item, words };
    });
    list.replaceChildren(...rows.map((row) => row.item));
    const set = current[sel.line].countdown;
    $("line-countdown").textContent = "Countdown: " + (set === undefined ? "auto" : set ? "on" : "off");
    rows[sel.line].item.scrollIntoView({ block: "nearest" });
    renderStrip();
  }

  // The word blocks and the waveform of the part in view.
  function renderStrip() {
    const current = shown();
    const next = tapper ? tapper.next() : null;
    const blocks = [];
    marked = [];
    current.forEach((line, li) => {
      line.words.forEach((word, wi) => {
        if (word.end <= 0 || word.end < view.start || word.start > view.start + view.span) return;
        const block = el("div", { class: "block", dir: textDirection() || "auto", lang: song.language }, [word.text]);
        block.style.setProperty("--x", E.toX(word.start, view) + "%");
        block.style.setProperty("--w", ((word.end - word.start) / view.span) * 100 + "%");
        block.classList.toggle("selected", li === sel.line && wi === sel.word);
        block.classList.toggle("next-tap", Boolean(next && next.line === li && next.word === wi));
        block.addEventListener("pointerdown", (event) => startDrag(event, block, li, wi));
        marked.push({ block, li, wi });
        blocks.push(block);
      });
    });
    $("blocks").replaceChildren(...blocks);
    renderLineBar(current);
    drawWave();
  }

  function renderLineBar(current) {
    const words = current[sel.line].words;
    const start = words[0].start, end = words[words.length - 1].end;
    if (tapper || end <= 0) {
      $("linebar").replaceChildren();
      return;
    }
    const bar = el("div", { class: "block line" }, ["line " + (sel.line + 1)]);
    bar.style.setProperty("--x", E.toX(start, view) + "%");
    bar.style.setProperty("--w", ((end - start) / view.span) * 100 + "%");
    bar.addEventListener("pointerdown", (event) => startDrag(event, bar, sel.line, null));
    $("linebar").replaceChildren(bar);
  }

  function drawWave() {
    const canvas = $("wave");
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (!width) return;
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!wave) return;
    const middle = height * 0.38;
    const top = wave.peak.reduce((a, b) => Math.max(a, b), 0) || 1;
    context.fillStyle = "#5a6478";
    for (let x = 0; x < width; x++) {
      const from = Math.floor((view.start + (x / width) * view.span) / wave.hop);
      const to = Math.floor((view.start + ((x + 1) / width) * view.span) / wave.hop);
      let peak = 0;
      for (let k = from; k <= to && k < wave.peak.length; k++) peak = Math.max(peak, wave.peak[k]);
      const size = (peak / top) * middle;
      context.fillRect(x, middle - size, 1, Math.max(1, 2 * size));
    }
    context.fillStyle = "#ffcf3f";
    for (const onset of onsets) {
      if (onset >= view.start && onset <= view.start + view.span) {
        context.fillRect((E.toX(onset, view) / 100) * width, 0, 1, 10);
      }
    }
  }

  // Each animation frame: playhead, scrolling, the word being sung, "play line".
  function tick() {
    const t = audio.currentTime;
    if (!audio.paused) {
      if (stopAt !== null && t >= stopAt) {
        audio.pause();
        stopAt = null;
      }
      const next = E.follow(view, t);
      if (next !== view && !grab && !free) {
        view = next;
        renderStrip();
      }
    }
    $("playhead").style.setProperty("--x", E.toX(t, view) + "%");
    const current = shown();
    const sung = (li, wi) => {
      const word = current[li].words[wi];
      return t >= word.start && t < word.end;
    };
    for (const { block, li, wi } of marked) block.classList.toggle("active", sung(li, wi));
    rows.forEach((row, li) => row.words.forEach((span, wi) => span.classList.toggle("active", sung(li, wi))));
    requestAnimationFrame(tick);
  }

  function play() {
    audio.play().catch((error) => say("The song cannot be played: " + error.message));
  }

  function togglePlay() {
    stopAt = null;
    free = false;
    if (audio.paused) play();
    else audio.pause();
  }

  function playLine() {
    const words = lines[sel.line].words;
    if (!words.length) return;
    audio.currentTime = words[0].start;
    stopAt = words[words.length - 1].end + 0.5;
    free = false;
    frameLine();
    renderStrip();
    play();
  }

  function banner() {
    const next = tapper && tapper.next();
    $("tapping").hidden = !next;
    if (next) {
      $("tapping").textContent = "Tapping line " + (next.line + 1) + ": press Space as each word starts. " +
        "On the last word of the line, hold Space until the word ends. Esc stops.";
    }
  }

  function startTapping(first, last) {
    if (document.activeElement) document.activeElement.blur(); // Space must not also click a button
    stopAt = null;
    closeForm();
    rangeEnd = null;
    free = false;
    tapper = E.createTapper(lines, { first, last, onsets: $("snap").checked ? onsets : [] });
    if (tapper.done) {
      tapper = null;
      return;
    }
    audio.currentTime = first === last ? E.tapFrom(lines, first) : 0;
    select(tapper.next().line, 0);
    view = { start: Math.max(0, audio.currentTime - 1), span: E.SPAN };
    banner();
    render();
    play();
  }

  // Finished lines are kept; an unfinished line keeps its old times.
  function stopTapping() {
    const result = tapper.result();
    const error = tapper.error;
    tapper = null;
    audio.pause();
    banner();
    apply(result);
    render();
    if (error) say(error);
  }

  function tap(event, down) {
    const time = E.tapTime(audio.currentTime, performance.now(), event.timeStamp, audio.playbackRate);
    if (!(down ? tapper.down(time) : tapper.up(time))) return;
    if (tapper.done) {
      stopTapping();
      return;
    }
    select(tapper.next().line, tapper.next().word);
    banner();
    render();
  }

  function startDrag(event, block, li, wi) {
    if (tapper || event.button !== 0) return;
    event.preventDefault();
    const box = block.getBoundingClientRect();
    const edge = Math.min(EDGE, box.width / 3); // a narrow block can still be moved
    let part = "move";
    if (event.clientX - box.left <= edge) part = "start";
    else if (box.right - event.clientX <= edge) part = "end";
    if (wi === null && part === "move") return; // the line bar only changes the line's length
    grab = { li, wi, part, x: event.clientX, before: lines, moved: false };
    if (wi !== null) select(li, wi);
    // The strip keeps the pointer, because the blocks are redrawn while dragging.
    $("strip").setPointerCapture(event.pointerId);
    render();
  }

  $("strip").addEventListener("pointermove", (event) => {
    if (!grab) return;
    const dx = event.clientX - grab.x;
    if (!grab.moved && Math.abs(dx) < 2) return;
    grab.moved = true;
    const seconds = (dx / $("strip").clientWidth) * view.span;
    lines = grab.wi === null
      ? E.resizeLine(grab.before, grab.li, grab.part, seconds, duration)
      : E.drag(grab.before, grab.li, grab.wi, grab.part, seconds, duration);
    renderStrip();
  });

  function endDrag() {
    if (!grab) return;
    const { before, moved } = grab;
    const after = lines;
    grab = null;
    lines = before;
    if (moved) apply(after, before);
    render();
  }
  $("strip").addEventListener("pointerup", endDrag);
  $("strip").addEventListener("pointercancel", endDrag);

  function scroll(from, seconds) {
    view = E.scrollView(from, seconds, duration);
    free = true;
    renderStrip();
  }

  // Wheel or swipe, in either direction.
  $("strip").addEventListener("wheel", (event) => {
    event.preventDefault(); // a sideways swipe must not leave the page
    if (tapper || grab) return;
    const raw = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY;
    const pixels = event.deltaMode === 1 ? raw * 16 : raw; // some mice report lines
    scroll(view, (pixels / $("strip").clientWidth) * view.span);
  }, { passive: false });

  // Dragging the waveform pans it; a click without a drag sets the play position.
  $("wave").addEventListener("pointerdown", (event) => {
    if (tapper || event.button !== 0) return;
    event.preventDefault();
    pan = { x: event.clientX, from: view, moved: false };
    $("wave").setPointerCapture(event.pointerId);
  });
  $("wave").addEventListener("pointermove", (event) => {
    if (!pan) return;
    const dx = event.clientX - pan.x;
    if (!pan.moved && Math.abs(dx) < 4) return;
    pan.moved = true;
    scroll(pan.from, (-dx / $("wave").clientWidth) * pan.from.span);
  });
  $("wave").addEventListener("pointerup", (event) => {
    if (!pan) return;
    const { moved } = pan;
    pan = null;
    if (moved || tapper) return;
    const box = $("wave").getBoundingClientRect();
    stopAt = null;
    free = false;
    audio.currentTime = view.start + ((event.clientX - box.left) / box.width) * view.span;
  });
  $("wave").addEventListener("pointercancel", () => { pan = null; });

  function undo() {
    const previous = history.undo();
    if (!previous) {
      say("Nothing to undo.");
      return;
    }
    closeForm();
    rangeEnd = null;
    lines = previous;
    select(sel.line, sel.word);
    dirty = true;
    $("play-song").hidden = true;
    say("Undone. Not saved yet.");
    render();
  }

  function slow() {
    const on = audio.playbackRate === 1;
    audio.defaultPlaybackRate = audio.playbackRate = on ? E.SLOW : 1;
    $("slow").setAttribute("aria-pressed", String(on));
  }

  function range() {
    const other = rangeEnd === null ? sel.line : rangeEnd;
    return [Math.min(sel.line, other), Math.max(sel.line, other)];
  }

  function selectRange(li) {
    closeForm();
    rangeEnd = li;
    render();
  }

  // Show what an edit of the lines gave: the new lines, or why it was refused.
  function edit(result) {
    if (result.error) {
      say(result.error);
      return false;
    }
    sel = { line: result.line, word: 0 };
    apply(result.lines);
    frameLine();
    render();
    return true;
  }

  function openForm(mode) {
    const at = mode === "after" ? sel.line + 1 : sel.line;
    form = { mode, at };
    $("line-label").textContent = mode === "edit" ? "Words of line " + (at + 1) : "Words of the new line";
    $("line-text").value = mode === "edit" ? lines[at].words.map((w) => w.text).join(" ") : "";
    $("line-text").setAttribute("lang", song.language);
    $("line-form").hidden = false;
    $("line-text").focus();
  }

  function closeForm() {
    if (!form) return;
    form = null;
    $("line-form").hidden = true;
    $("line-text").blur();
  }

  function submitForm(event) {
    event.preventDefault();
    if (!form) return;
    const { mode, at } = form;
    const text = $("line-text").value;
    const done = edit(mode === "edit" ? E.setLineText(lines, at, text, duration)
      : E.insertLine(lines, at, text, duration));
    if (!done) return;
    closeForm();
    if (mode !== "edit") say("Line added. Press T to tap it. Not saved yet.");
  }

  function copyLines() {
    const [first, last] = range();
    clipboard = JSON.parse(JSON.stringify(lines.slice(first, last + 1)));
    $("line-paste").disabled = false;
    say((last > first ? (last - first + 1) + " lines" : "Line") + " copied. Move the play position, then Paste.");
  }

  function pasteLines() {
    if (clipboard) edit(E.duplicateLines(lines, clipboard, audio.currentTime, duration));
  }

  function toggleCountdown() {
    const next = E.cycleCountdown(lines, sel.line);
    apply(next);
    if (next[sel.line].countdown && !E.hasCountdown(next, sel.line)) {
      say("No pause before this line, so no countdown will show. Not saved yet.");
    }
  }

  // "" is automatic: the list follows the language, a word or the text field its own letters.
  const textDirection = () => $("text-direction").value;

  function showDirection() {
    $("lines").setAttribute("dir", textDirection() || (song.language === "fa" ? "rtl" : "ltr"));
    $("line-text").setAttribute("dir", textDirection() || "auto");
  }

  function changeDirection() {
    $("text-direction").blur(); // the arrow keys and Space are shortcuts again
    showDirection();
    dirty = true;
    $("play-song").hidden = true;
    say("Not saved yet.");
    render();
  }

  async function save() {
    if (tapper) return;
    problems = E.problems(lines, duration);
    if (problems.length) {
      goToLine(problems[0].line, false);
      say("Not saved. Line " + (problems[0].line + 1) + ": " + problems[0].text + ".");
      return;
    }
    const sent = lines;
    const direction = textDirection();
    say("Saving…");
    try {
      const response = await fetch(api, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ version, direction: direction || null, ...E.toSave(sent) }),
      });
      const answer = await response.json();
      if (!response.ok) {
        say("Not saved. " + answer.detail);
        return;
      }
      version = answer.version;
      dirty = lines !== sent || textDirection() !== direction;
      if (!dirty) {
        // The server normalizes the words; show what it stored.
        lines.forEach((line, li) => {
          line.words.forEach((word, wi) => { word.text = answer.words[li][wi]; });
          line.text = answer.words[li].join(" ");
        });
        render();
      }
      say(dirty ? "Saved. Changes made since are not saved yet." : "Saved. The song is marked fixed.");
      $("play-song").hidden = false;
    } catch (error) {
      say("Not saved. " + error.message);
    }
  }

  function help(show) {
    $("help").hidden = show === undefined ? !$("help").hidden : !show;
  }

  function nudge(dt) {
    if (lines[sel.line].words.length) apply(E.nudge(lines, sel.line, sel.word, dt));
  }

  function moveWordSelection(step) {
    select(sel.line, sel.word + step);
    render();
  }

  const ACTIONS = {
    space: togglePlay,
    tapLine: () => startTapping(sel.line, sel.line),
    playLine,
    prevLine: () => goToLine(sel.line - 1, true),
    nextLine: () => goToLine(sel.line + 1, true),
    prevWord: () => moveWordSelection(-1),
    nextWord: () => moveWordSelection(1),
    nextWrong: () => {
      const li = E.nextWrong(lines, sel.line, E.problems(lines, duration));
      if (li < 0) say("No line looks wrong.");
      else goToLine(li, true);
    },
    toggleOk: () => apply(E.toggleFlag(lines, sel.line)),
    nudgeLater: () => nudge(E.NUDGE),
    nudgeEarlier: () => nudge(-E.NUDGE),
    shiftLater: () => apply(E.shiftAll(lines, E.SHIFT)),
    shiftEarlier: () => apply(E.shiftAll(lines, -E.SHIFT)),
    slow,
    undo,
    save,
    help: () => help(),
    escape: () => {
      if (!$("help").hidden) help(false);
      else audio.pause();
    },
  };

  function onKeyDown(event) {
    // Typing the words of a line is not a shortcut.
    if (event.target.id === "line-text") {
      if (event.key === "Escape") closeForm();
      return;
    }
    const action = E.keyAction(event);
    if (!action || !song) return;
    // Enter on a focused button or link does what that control does.
    if (action === "playLine" && !tapper && event.target.closest("button, a")) return;
    event.preventDefault();
    if (tapper) {
      if (action === "space") {
        if (!event.repeat) tap(event, true);
      } else if (action === "escape") {
        stopTapping();
      } else if (action === "slow") {
        slow();
      }
      return;
    }
    if (event.repeat && (action === "space" || action === "tapLine")) return;
    // With the help open, only the keys that close it work.
    if (!$("help").hidden && action !== "help" && action !== "escape") return;
    if (!grab) ACTIONS[action]();
  }

  function onKeyUp(event) {
    if (event.key !== " " || event.target.id === "line-text") return;
    event.preventDefault();
    if (tapper) tap(event, false);
  }

  // A button click must not keep the focus, or Space would press it again.
  function button(ident, action) {
    $(ident).addEventListener("click", () => {
      $(ident).blur();
      if (!tapper) action();
    });
  }

  function helpRows() {
    $("help-list").replaceChildren(...E.HELP.flatMap((row) => [el("dt", {}, [row.keys]), el("dd", {}, [row.text])]));
    $("keys").textContent = E.HELP.filter((row) => row.short).map((row) => row.short).join(" · ");
  }

  async function loadWave(url) {
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error("the server answered " + response.status);
      // An offline context needs no click and plays nothing.
      const context = new OfflineAudioContext(1, 1, 22050);
      const buffer = await context.decodeAudioData(await response.arrayBuffer());
      const channels = Array.from({ length: buffer.numberOfChannels }, (_, i) => buffer.getChannelData(i));
      wave = E.frames(channels, buffer.sampleRate, E.HOP);
      if (song.audio.kind === "voice") onsets = E.onsets(wave.db, wave.hop);
      say("");
    } catch (error) {
      say("No waveform: this browser cannot read the song file (" + error.name + "). Taps are not snapped.");
    }
    $("snap").checked = onsets.length > 0;
    $("snap").disabled = onsets.length === 0;
    renderStrip();
  }

  async function load() {
    helpRows();
    $("help-close").addEventListener("click", () => help(false));
    document.querySelector(".help-button").addEventListener("click", (event) => {
      event.currentTarget.blur();
      help(true);
    });
    try {
      song = await getJSON(api);
    } catch (error) {
      say("The song could not be loaded. " + error.message);
      return;
    }
    $("title").textContent = song.title;
    document.title = "Fix timing: " + song.title;
    if (!song.editable) {
      say(song.reason);
      song = null;
      return;
    }
    lines = E.fromSong(song);
    version = song.version;
    $("text-direction").value = song.direction || "";
    showDirection();
    $("play-song").setAttribute("href", "/player/" + encodeURIComponent(id) + "?mode=words");
    $("tools").hidden = false;
    $("line-tools").hidden = false;
    $("strip").hidden = false;
    $("play-song").hidden = !song.reviewed;

    audio.preload = "auto";
    audio.preservesPitch = true;
    audio.addEventListener("loadedmetadata", () => {
      duration = Number.isFinite(audio.duration) ? audio.duration : 0;
      render();
    });
    audio.addEventListener("error", () => say("The song file cannot be played in this browser."));
    audio.addEventListener("play", () => { $("play").textContent = "❚❚"; $("play").setAttribute("aria-label", "Pause"); });
    audio.addEventListener("pause", () => { $("play").textContent = "▶"; $("play").setAttribute("aria-label", "Play"); });
    audio.addEventListener("ended", () => { if (tapper) stopTapping(); });
    audio.src = song.audio.url;

    button("play", togglePlay);
    button("slow", slow);
    button("tap-all", () => startTapping(0, lines.length - 1));
    button("shift-down", ACTIONS.shiftEarlier);
    button("shift-up", ACTIONS.shiftLater);
    button("undo", undo);
    button("save", save);
    button("line-edit", () => openForm("edit"));
    button("line-before", () => openForm("before"));
    button("line-after", () => openForm("after"));
    button("line-copy", copyLines);
    button("line-paste", pasteLines);
    button("line-delete", () => edit(E.removeLine(lines, sel.line)));
    button("line-countdown", toggleCountdown);
    button("line-cancel", closeForm);
    $("line-form").addEventListener("submit", submitForm);
    $("snap").addEventListener("change", () => $("snap").blur());
    $("text-direction").addEventListener("change", changeDirection);

    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("keyup", onKeyUp);
    window.addEventListener("blur", () => { if (tapper) stopTapping(); });
    window.addEventListener("resize", drawWave);
    window.addEventListener("beforeunload", (event) => {
      if (!dirty) return;
      event.preventDefault();
      event.returnValue = "";
    });

    goToLine(Math.max(0, lines.findIndex((line) => line.flagged && line.words.length)), false);
    requestAnimationFrame(tick);
    say("Reading the waveform…");
    await loadWave(song.audio.url);
  }

  load();
})();
