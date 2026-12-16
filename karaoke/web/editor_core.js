// Timing editor logic without DOM or audio access at load, so tests can run it in JavaScriptCore.
(function () {
  // Unmeasured defaults, in seconds unless the name says otherwise. Tune them after trying the editor.
  const HOP = 0.01;
  const SNAP = 0.15;
  const RISE_DB = 10;
  const RISE_FRAMES = 5;
  const RANGE_DB = 40;
  const MIN_GAP = 0.1;
  const PREROLL = 2;
  const MAX_WAIT = 10;
  const NUDGE = 0.01;
  const SHIFT = 0.1;
  const SLOW = 0.75;
  const SPAN = 8;
  const UNDO_LIMIT = 100;
  const GAP = 5; // as in player_core.js: a pause this long gets a countdown
  const HOLD = 0.3; // as in player_core.js: a countdown waits until the line before is gone
  const MIN_WORD = 0.05; // no edit squeezes a word below this
  const WORD = 0.5; // the length a new word gets when there is room

  const clamp = (v, low, high) => Math.max(low, Math.min(high, v));

  // Waveform and "where the voice starts".
  function frames(channels, rate, hop) {
    const h = Math.round(rate * hop);
    const length = channels[0].length;
    const count = Math.ceil(length / h);
    const peak = new Float32Array(count);
    const db = new Float32Array(count);
    for (let k = 0; k < count; k++) {
      const from = k * h, to = Math.min(length, from + h);
      let top = 0, sum = 0;
      for (let i = from; i < to; i++) {
        let value = 0;
        for (const channel of channels) value += channel[i];
        value /= channels.length;
        top = Math.max(top, Math.abs(value));
        sum += value * value;
      }
      peak[k] = top;
      db[k] = 10 * Math.log10(sum / (to - from) + 1e-12);
    }
    return { hop: h / rate, hopSamples: h, rate, peak, db };
  }

  function onsets(db, hop) {
    let max = -120;
    for (const value of db) max = Math.max(max, value);
    const out = [];
    let rising = false;
    for (let k = 0; k < db.length; k++) {
      let low = k === 0 ? -120 : Infinity;
      for (let i = Math.max(0, k - RISE_FRAMES); i < k; i++) low = Math.min(low, db[i]);
      // Only the first frame of a rise counts; the frames after it still see the quiet ones before.
      const rise = db[k] >= max - RANGE_DB && db[k] - low >= RISE_DB;
      const t = Math.round(k * hop * 1e6) / 1e6;
      if (rise && !rising && (!out.length || t - out[out.length - 1] >= MIN_GAP - 1e-9)) out.push(t);
      rising = rise;
    }
    return out;
  }

  function snap(t, list, window = SNAP) {
    let low = 0, high = list.length;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (list[middle] < t) low = middle + 1;
      else high = middle;
    }
    let best = t, distance = Infinity;
    for (const onset of [list[low - 1], list[low]]) {
      if (onset === undefined) continue;
      const d = Math.abs(onset - t);
      if (d <= window + 1e-9 && d < distance - 1e-9) {
        best = onset;
        distance = d;
      }
    }
    return best;
  }

  // The audio position when the key was pressed, not when the handler ran.
  const tapTime = (audioTime, nowMs, eventMs, rate) => audioTime - (Math.max(0, nowMs - eventMs) / 1000) * rate;

  // Lines and words.
  // A line's countdown choice; absent means automatic.
  const choice = (line) => (typeof line.countdown === "boolean" ? { countdown: line.countdown } : {});
  const copy = (lines) => lines.map((line) => ({
    text: line.text,
    flagged: line.flagged,
    words: line.words.map((w) => ({ text: w.text, start: w.start, end: w.end })),
    ...choice(line),
  }));
  const fromSong = (detail) => copy(detail.lines);

  function neighbours(lines, li, wi) {
    let prevEnd = 0, nextStart = Infinity;
    for (let i = li; i >= 0; i--) {
      const words = lines[i].words;
      const at = (i === li ? wi : words.length) - 1;
      if (at >= 0) {
        prevEnd = words[at].end;
        break;
      }
    }
    for (let i = li; i < lines.length; i++) {
      const word = lines[i].words[i === li ? wi + 1 : 0];
      if (word) {
        nextStart = word.start;
        break;
      }
    }
    return { prevEnd, nextStart };
  }

  // Move one word, keeping its length. It never jumps against the direction asked for.
  function moveWord(lines, li, wi, dt) {
    const out = copy(lines);
    const word = out[li].words[wi];
    const { prevEnd, nextStart } = neighbours(lines, li, wi);
    const length = word.end - word.start;
    if (dt > 0) {
      const end = Math.min(word.end + dt, Math.max(word.end, nextStart));
      word.start = Math.max(word.start, Math.min(word.start + dt, end - length));
      word.end = end;
    } else if (dt < 0) {
      const start = Math.max(word.start + dt, Math.min(word.start, prevEnd));
      word.end = Math.min(word.end, start + length);
      word.start = start;
    }
    return out;
  }

  const nudge = (lines, li, wi, dt) => moveWord(lines, li, wi, dt);

  // part is "start", "end" or "move".
  function drag(lines, li, wi, part, dt, duration) {
    if (part === "move") {
      const moved = moveWord(lines, li, wi, dt);
      const word = moved[li].words[wi];
      if (dt > 0 && duration > 0 && word.end > duration) {
        return moveWord(lines, li, wi, Math.max(0, duration - lines[li].words[wi].end));
      }
      return moved;
    }
    const out = copy(lines);
    const word = out[li].words[wi];
    const { prevEnd, nextStart } = neighbours(lines, li, wi);
    if (part === "start") {
      const low = dt < 0 ? Math.min(word.start, prevEnd) : prevEnd;
      word.start = clamp(word.start + dt, low, word.end);
    } else {
      let high = Math.min(nextStart, duration > 0 ? duration : Infinity);
      if (dt > 0) high = Math.max(high, word.end);
      word.end = clamp(word.end + dt, word.start, Math.max(word.start, high));
    }
    return out;
  }

  function shiftAll(lines, dt) {
    let first = Infinity;
    for (const line of lines) for (const w of line.words) first = Math.min(first, w.start);
    const d = Math.max(dt, -first);
    const out = copy(lines);
    for (const line of out) {
      for (const w of line.words) {
        w.start += d;
        w.end += d;
      }
    }
    return out;
  }

  function toggleFlag(lines, li) {
    const out = copy(lines);
    out[li].flagged = !out[li].flagged;
    return out;
  }

  // Editing lines. These return { lines, line } (the line to select) or { error }.
  const makeLine = (words, flagged) => ({ text: words.map((w) => w.text).join(" "), flagged, words });
  const split = (text) => text.split(/\s+/).filter(Boolean);

  // Share from..to among the texts, longer words getting more.
  function spread(texts, from, to) {
    const total = texts.reduce((sum, text) => sum + text.length, 0);
    let done = 0, start = from;
    return texts.map((text, i) => {
      done += text.length;
      const end = i === texts.length - 1 ? to : from + ((to - from) * done) / total;
      const word = { text, start, end };
      start = end;
      return word;
    });
  }

  // For each new text, the index of the old word it keeps, else -1 (longest common subsequence).
  function matchWords(old, texts) {
    const table = Array.from({ length: old.length + 1 }, () => new Array(texts.length + 1).fill(0));
    for (let i = old.length - 1; i >= 0; i--) {
      for (let j = texts.length - 1; j >= 0; j--) {
        table[i][j] = old[i] === texts[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
      }
    }
    const kept = new Array(texts.length).fill(-1);
    for (let i = 0, j = 0; i < old.length && j < texts.length;) {
      if (old[i] === texts[j]) kept[j++] = i++;
      else if (table[i + 1][j] >= table[i][j + 1]) i += 1;
      else j += 1;
    }
    return kept;
  }

  function setLineText(lines, li, text, duration) {
    const texts = split(text);
    if (!texts.length) return { error: "A line needs words. Use Delete line to remove it." };
    const out = copy(lines);
    const old = out[li].words;
    if (texts.join(" ") === old.map((w) => w.text).join(" ")) return { lines: out, line: li };
    if (old.some((w) => w.end <= 0)) {
      out[li] = { ...makeLine(texts.map((t) => ({ text: t, start: 0, end: 0 })), true), ...choice(out[li]) };
      return { lines: out, line: li };
    }
    const kept = matchWords(old.map((w) => w.text), texts);
    const { prevEnd } = neighbours(lines, li, 0);
    const { nextStart } = neighbours(lines, li, old.length - 1);
    const words = [];
    let used = 0; // old words before this index are dealt with
    for (let j = 0; j < texts.length;) {
      if (kept[j] >= 0) {
        words.push(old[kept[j]]);
        used = kept[j] + 1;
        j += 1;
        continue;
      }
      let k = j;
      while (k < texts.length && kept[k] < 0) k += 1;
      let added = texts.slice(j, k);
      let upto = k < texts.length ? kept[k] : old.length; // old words used..upto are replaced
      let from, to;
      if (upto > used) {
        from = old[used].start;
        to = old[upto - 1].end;
      } else if (used === 0) {
        to = old[0].start;
        from = Math.max(Math.min(prevEnd, to), to - added.length * WORD);
      } else {
        from = old[used - 1].end;
        const limit = used < old.length ? old[used].start : Math.min(nextStart, duration > 0 ? duration : Infinity);
        to = Math.max(from, Math.min(limit, from + added.length * WORD));
      }
      // Too little room: share the time of the word before, or of the one after.
      if (to - from < added.length * MIN_WORD) {
        if (words.length) {
          const before = words.pop();
          added = [before.text, ...added];
          from = before.start;
          to = Math.max(to, before.end);
        } else if (upto < old.length) {
          added = [...added, old[upto].text];
          to = old[upto].end;
          upto += 1;
          k += 1;
        }
      }
      words.push(...spread(added, from, to));
      used = upto;
      j = k;
    }
    out[li] = { ...makeLine(words, true), ...choice(out[li]) };
    return { lines: out, line: li };
  }

  // `at` is the index the new line gets.
  function insertLine(lines, at, text, duration) {
    const texts = split(text);
    if (!texts.length) return { error: "Type the words of the new line." };
    const out = copy(lines);
    const before = at > 0 ? out[at - 1].words[out[at - 1].words.length - 1] : null;
    const after = at < out.length ? out[at].words[0] : null;
    let from = 0, to = 0;
    if (!(before && before.end <= 0) && !(after && after.end <= 0)) {
      const low = before ? before.end : 0;
      const high = after ? after.start : duration > 0 ? duration : Infinity;
      const want = texts.length * WORD;
      if (high - low >= texts.length * MIN_WORD) {
        to = before ? Math.min(high, low + want) : high;
        from = before ? low : Math.max(low, high - want);
      } else if (before) {
        from = (before.start + before.end) / 2;
        to = Math.max(before.end, high);
        before.end = from;
      } else if (after) {
        from = low;
        to = (after.start + after.end) / 2;
        after.start = to;
      }
      if (to - from < texts.length * MIN_WORD) {
        return { error: "No room for a new line here. Move line " + (before ? at : at + 1) + " first." };
      }
    }
    const words = to > 0 ? spread(texts, from, to) : texts.map((t) => ({ text: t, start: 0, end: 0 }));
    out.splice(at, 0, makeLine(words, true));
    return { lines: out, line: at };
  }

  function removeLine(lines, li) {
    if (lines.length === 1) return { error: "The last line cannot be deleted." };
    const out = copy(lines);
    out.splice(li, 1);
    return { lines: out, line: Math.min(li, out.length - 1) };
  }

  // Move the start or end of a line; its words stretch in proportion. It stops at the neighbouring lines.
  function resizeLine(lines, li, edge, dt, duration) {
    const out = copy(lines);
    const words = out[li].words;
    const start = words[0].start, end = words[words.length - 1].end;
    if (end <= start) return out;
    const shortest = words.length * MIN_WORD;
    let from = start, to = end;
    if (edge === "end") {
      const { nextStart } = neighbours(lines, li, words.length - 1);
      const high = Math.max(end, Math.min(nextStart, duration > 0 ? duration : Infinity));
      to = clamp(end + dt, Math.min(end, start + shortest), high);
    } else {
      const { prevEnd } = neighbours(lines, li, 0);
      from = clamp(start + dt, Math.min(start, prevEnd), Math.max(start, end - shortest));
    }
    const scale = (t) => (edge === "end"
      ? clamp(from + ((t - start) * (to - from)) / (end - start), from, to)
      : clamp(to - ((end - t) * (to - from)) / (end - start), from, to));
    for (const word of words) {
      word.start = scale(word.start);
      word.end = scale(word.end);
    }
    return out;
  }

  // Lines first..last keep their times; the words around them are shortened so that nothing overlaps.
  function fit(lines, first, last) {
    const out = copy(lines);
    const head = out[first].words, tail = out[last].words;
    const from = head[0].start, to = tail[tail.length - 1].end;
    for (let li = 0; li < out.length; li++) {
      if (li >= first && li <= last) continue;
      for (const word of out[li].words) {
        if (word.end <= 0) continue; // not timed yet
        if (li < first && word.end > from) {
          if (from - word.start < MIN_WORD) return { error: "No room: move line " + (li + 1) + " first." };
          word.end = from;
        } else if (li > last && word.start < to) {
          if (word.end - to < MIN_WORD) return { error: "No room: move line " + (li + 1) + " first." };
          word.start = to;
        }
      }
    }
    return { lines: out, line: first };
  }

  // Put a copy of the lines `source` at `at` seconds, with the same word timing.
  function duplicateLines(lines, source, at, duration) {
    const block = copy(source);
    const words = block.flatMap((line) => line.words);
    if (words.some((w) => w.end <= 0)) return { error: "Time the line before duplicating it." };
    const offset = at - words[0].start;
    if (duration > 0 && words[words.length - 1].end + offset > duration) {
      return { error: "The copy would end after the song. Move the play position earlier." };
    }
    for (const word of words) {
      word.start += offset;
      word.end += offset;
    }
    const out = copy(lines);
    const found = out.findIndex((line) => line.words[0].start >= at);
    const index = found < 0 ? out.length : found;
    out.splice(index, 0, ...block);
    return fit(out, index, index + block.length - 1);
  }

  // Will the player count down to this line?
  function hasCountdown(lines, li) {
    const words = lines[li].words;
    if (words[words.length - 1].end <= 0) return false; // not timed yet
    const before = li > 0 ? lines[li - 1].words : null;
    const pause = words[0].start - (before ? before[before.length - 1].end : 0);
    return (lines[li].countdown ?? pause >= GAP) && pause > (before ? HOLD : 0);
  }

  // auto → on → off → auto
  function cycleCountdown(lines, li) {
    const out = copy(lines);
    const line = out[li];
    if (line.countdown === undefined) line.countdown = true;
    else if (line.countdown) line.countdown = false;
    else delete line.countdown;
    return out;
  }

  // The view moved by dt seconds, kept inside the song.
  function scrollView(view, dt, duration) {
    const high = duration > 0 ? Math.max(view.start, duration - view.span, 0) : Infinity;
    return { start: clamp(view.start + dt, 0, high), span: view.span };
  }

  // Where playback starts for tapping one line again.
  function tapFrom(lines, li) {
    const start = lines[li].words[0].start;
    const { prevEnd } = neighbours(lines, li, 0);
    const before = li > 0 ? prevEnd - 0.5 : Infinity;
    return Math.max(0, Math.min(start - PREROLL, before), start - MAX_WAIT);
  }

  // Taps set word starts; holding the key on the last word of a line sets its end.
  function createTapper(lines, { first, last, onsets: list = [], window = SNAP }) {
    const done = copy(lines); // lines that were finished
    const live = copy(lines); // also the line in progress
    let li = first, wi = 0, previous = null, held = false, error = null;
    const skipEmpty = () => {
      while (li <= last && !live[li].words.length) li += 1;
    };
    skipEmpty();

    return {
      get done() { return li > last; },
      get error() { return error; }, // why a tapped line was not kept
      next: () => (li > last ? null : { line: li, word: wi }),
      down(t) {
        if (li > last || held || (previous !== null && t <= previous)) return false;
        let s = snap(t, list, window);
        if (previous !== null && s <= previous) s = t;
        const words = live[li].words;
        words[wi].start = s;
        words[wi].end = Math.max(s, words[wi].end);
        if (wi > 0) words[wi - 1].end = s;
        previous = s;
        if (wi === words.length - 1) {
          words[wi].end = s;
          held = true;
        } else {
          wi += 1;
        }
        return true;
      },
      up(t) {
        if (!held) return false;
        const word = live[li].words[wi];
        word.end = Math.max(t, word.start);
        live[li].flagged = false;
        // One line tapped again may push into its neighbours; the whole song is tapped in order.
        const fitted = first === last ? fit(live, li, li) : null;
        if (!fitted) done[li] = copy([live[li]])[0];
        else if (fitted.error) error = fitted.error;
        else done.splice(0, done.length, ...fitted.lines);
        held = false;
        li += 1;
        wi = 0;
        skipEmpty();
        return true;
      },
      working: () => copy(live),
      result: () => copy(done),
    };
  }

  const PROBLEM_TEXT = {
    untimed: "not timed yet",
    order: "a word starts after it ends",
    overlap: "a word overlaps the one before",
    late: "ends after the song",
  };

  // At most one problem per line, in order.
  function problems(lines, duration) {
    const out = [];
    let previousEnd = 0;
    lines.forEach((line, li) => {
      let found = false;
      line.words.forEach((w, wi) => {
        let kind = null;
        if (w.end <= 0) kind = "untimed";
        else if (w.start > w.end) kind = "order";
        else if (w.start < previousEnd) kind = "overlap";
        else if (duration > 0 && w.end > duration + 0.05) kind = "late";
        previousEnd = w.end;
        if (!kind || found) return;
        found = true;
        const text = kind === "overlap" && wi === 0 ? "overlaps the line before" : PROBLEM_TEXT[kind];
        out.push({ line: li, word: wi, kind, text });
      });
    });
    return out;
  }

  function nextWrong(lines, li, found) {
    const bad = new Set(found.map((p) => p.line));
    for (let step = 1; step <= lines.length; step++) {
      const i = (li + step) % lines.length;
      if (lines[i].flagged || bad.has(i)) return i;
    }
    return -1;
  }

  const toSave = (lines) => ({
    lines: lines.map((line) => ({
      flagged: line.flagged,
      words: line.words.map((w) => ({ text: w.text, start: w.start, end: w.end })),
      ...choice(line),
    })),
  });

  function createHistory(limit = UNDO_LIMIT) {
    const stack = [];
    return {
      push(lines) {
        stack.push(copy(lines));
        if (stack.length > limit) stack.shift();
      },
      undo: () => stack.pop() || null,
    };
  }

  // Keys. Each help row lists the actions it explains; rows with `short` form the strip at the bottom.
  const KEYS = new Map([
    [" ", "space"], ["t", "tapLine"], ["Enter", "playLine"], ["ArrowUp", "prevLine"],
    ["ArrowDown", "nextLine"], ["ArrowLeft", "prevWord"], ["ArrowRight", "nextWord"], ["n", "nextWrong"],
    ["o", "toggleOk"], ["+", "nudgeLater"], ["=", "nudgeLater"], ["-", "nudgeEarlier"],
    ["_", "nudgeEarlier"], [">", "shiftLater"], [".", "shiftLater"], ["<", "shiftEarlier"],
    [",", "shiftEarlier"], ["s", "slow"], ["u", "undo"], ["?", "help"], ["؟", "help"], ["h", "help"],
    ["Escape", "escape"],
  ]);
  const HELP = [
    { keys: "Space", actions: ["space"], short: "Space play",
      text: "Play / pause. While tapping: press as each word starts; hold on the last word of a line" },
    { keys: "T", actions: ["tapLine"], short: "T tap line", text: "Tap the selected line again" },
    { keys: "Enter", actions: ["playLine"], short: "Enter play line", text: "Play the selected line" },
    { keys: "↑ / ↓", actions: ["prevLine", "nextLine"], text: "Previous / next line" },
    { keys: "← / →", actions: ["prevWord", "nextWord"], text: "Previous / next word" },
    { keys: "N", actions: ["nextWrong"], short: "N next wrong line", text: "Next line that looks wrong" },
    { keys: "O", actions: ["toggleOk"], text: "Mark the line ok (or back to \"looks wrong\")" },
    { keys: "+ / −", actions: ["nudgeLater", "nudgeEarlier"], short: "+/− nudge",
      text: "Selected word 10 ms later / earlier" },
    { keys: "> / <", actions: ["shiftLater", "shiftEarlier"], text: "Everything 100 ms later / earlier" },
    { keys: "S", actions: ["slow"], short: "S slow", text: "Slow (0.75×) on / off" },
    { keys: "U, ⌘Z or Ctrl+Z", actions: ["undo"], text: "Undo" },
    { keys: "⌘S or Ctrl+S", actions: ["save"], short: "⌘S save", text: "Save (marks the song fixed)" },
    { keys: "? or H", actions: ["help"], short: "? all keys", text: "Show / hide this help" },
    { keys: "Esc", actions: ["escape"],
      text: "Stop tapping (the line keeps its old times), close the help, or pause" },
  ];

  function keyAction(e) {
    const key = e.key || "";
    let letter = /^[a-z]$/i.test(key) ? key.toLowerCase() : null;
    // Another keyboard layout (Persian): go by the physical key.
    if (!letter && key.length === 1 && !KEYS.has(key) && /^Key[A-Z]$/.test(e.code || "")) {
      letter = e.code[3].toLowerCase();
    }
    if (e.altKey) return null;
    if (e.metaKey || e.ctrlKey) {
      if (letter === "s") return "save";
      return letter === "z" && !e.shiftKey ? "undo" : null;
    }
    return KEYS.get(letter || key) || null;
  }

  // Display helpers.
  function formatTime(seconds) {
    const tenths = Math.round(seconds * 10);
    const rest = ((tenths % 600) / 10).toFixed(1).padStart(4, "0");
    return Math.floor(tenths / 600) + ":" + rest;
  }

  function lineWindow(lines, li) {
    const words = lines[li].words;
    const from = words[0].start, to = words[words.length - 1].end;
    return { start: Math.max(0, from - 1), span: Math.max(SPAN, to - from + 2) };
  }

  function follow(view, t) {
    const at = (t - view.start) / view.span;
    if (at >= 0.15 && at <= 0.85) return view;
    return { start: Math.max(0, t - 0.15 * view.span), span: view.span };
  }

  const toX = (t, view) => ((t - view.start) / view.span) * 100;

  globalThis.KaraokeEditor = {
    HOP, SNAP, NUDGE, SHIFT, SLOW, SPAN, HELP, frames, onsets, snap, tapTime, fromSong, neighbours, nudge,
    drag, shiftAll, toggleFlag, setLineText,
    insertLine, removeLine, resizeLine, duplicateLines,
    hasCountdown, cycleCountdown, scrollView, tapFrom, createTapper, problems, nextWrong, toSave, createHistory,
    keyAction, formatTime, lineWindow, follow, toX,
  };
})();
