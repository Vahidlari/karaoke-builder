// Cases for editor_core.js, run by tests/test_editor_js.py in JavaScriptCore. Made-up text, synthetic audio.
// Each case starts a line with test("name", ...); the Python side reads the names from those lines.
const CASES = [];
function test(name, body) { CASES.push([name, body]); }
const E = () => globalThis.KaraokeEditor;

function eq(got, want) {
  const a = JSON.stringify(got), b = JSON.stringify(want);
  if (a !== b) throw new Error("got " + a + ", want " + b);
}
function near(got, want) {
  if (!(Math.abs(got - want) < 1e-6)) throw new Error("got " + got + ", want " + want);
}
function ok(value, what) {
  if (!value) throw new Error(what || "expected true");
}

const RATE = 8000;
// Silence with 440 Hz bursts, each [from, to, amplitude].
function audio(seconds, bursts) {
  const out = new Float32Array(Math.round(seconds * RATE));
  for (const [from, to, amp] of bursts) {
    for (let i = Math.round(from * RATE); i < Math.round(to * RATE); i++) {
      out[i] = (amp === undefined ? 0.3 : amp) * Math.sin((2 * Math.PI * 440 * i) / RATE);
    }
  }
  return out;
}
function onsetsOf(seconds, bursts) {
  const f = E().frames([audio(seconds, bursts)], RATE, E().HOP);
  return E().onsets(f.db, f.hop);
}

// Lines from [[start, end], ...] per line.
function make(spec, flagged) {
  return spec.map((words, i) => ({
    text: words.map((w, j) => "w" + i + j).join(" "),
    flagged: Boolean(flagged),
    words: words.map(([start, end], j) => ({ text: "w" + i + j, start, end })),
  }));
}
const song = () => make([[[1, 1.5], [1.6, 2]], [[3, 3.4], [3.4, 4]], [[6, 6.5], [7, 8]]], true);
const times = (lines) => lines.map((l) => l.words.map((w) => [w.start, w.end]));
const snapshot = (lines) => JSON.stringify(lines);

test("frames: hop and length", () => {
  const f = E().frames([new Float32Array(RATE)], RATE, 0.01);
  eq([f.hop, f.hopSamples, f.rate, f.peak.length, f.db.length], [0.01, 80, RATE, 100, 100]);
});
test("frames: peak of a tone", () => {
  const tone = audio(0.1, [[0, 0.1, 0.5]]);
  const f = E().frames([tone, tone], RATE, 0.01);
  ok(Math.abs(f.peak[3] - 0.5) < 0.01, "peak " + f.peak[3]);
  ok(Math.abs(f.db[3] - 10 * Math.log10(0.125)) < 0.1, "db " + f.db[3]);
});
test("onsets: silence gives none", () => eq(onsetsOf(2, []), []));
test("onsets: bursts at 1.0 and 2.0", () => eq(onsetsOf(3, [[1, 1.4], [2, 2.4]]), [1, 2]));
test("onsets: a quiet burst below the range is ignored", () => {
  eq(onsetsOf(3, [[1, 1.4, 0.001], [2, 2.4, 0.5]]), [2]);
});
test("onsets: a jump in loudness without silence counts", () => {
  eq(onsetsOf(2, [[0, 1, 0.05], [1, 1.5, 0.5]]), [0, 1]);
});
test("onsets: two rises within 0.1 s give one onset", () => {
  eq(onsetsOf(2, [[1, 1.03], [1.06, 1.3]]), [1]);
});
test("onsets: a tone from time 0 gives an onset at 0", () => eq(onsetsOf(1, [[0, 1]]), [0]));

test("snap: a late tap near an onset moves to it", () => eq(E().snap(1.08, [1.0]), 1.0));
test("snap: an early tap near an onset moves to it", () => eq(E().snap(0.92, [1.0]), 1.0));
test("snap: a tap far from any onset stays", () => eq(E().snap(1.5, [1.0, 2.0]), 1.5));
test("snap: just outside the window stays", () => eq(E().snap(1.16, [1.0]), 1.16));
test("snap: no onsets keeps the tap", () => eq(E().snap(1.23, []), 1.23));
test("snap: picks the nearer of two onsets", () => {
  eq([E().snap(1.09, [1.0, 1.2]), E().snap(1.11, [1.0, 1.2]), E().snap(1.125, [1.0, 1.25], 0.2)], [1.0, 1.2, 1.0]);
});
function tapped(tap) {
  const t = E().createTapper(make([[[1.3, 2]]]), { first: 0, last: 0, onsets: onsetsOf(3, [[1, 1.4]]) });
  t.down(tap);
  t.up(2.5);
  return t.result()[0].words[0].start;
}
test("tap: late tap over synthetic audio moves to the onset", () => eq(tapped(1.08), 1));
test("tap: far tap over synthetic audio stays", () => eq(tapped(1.5), 1.5));

test("tapTime: subtracts the handler delay scaled by the rate", () => near(E().tapTime(10, 1050, 1000, 0.75), 9.9625));
test("tapTime: an event after now changes nothing", () => eq(E().tapTime(10, 1000, 1050, 1), 10));

const tapper = (lines, first, last, onsets) => E().createTapper(lines, { first, last, onsets: onsets || [] });

test("tapper: taps set starts, the next start ends a word, the release ends the line", () => {
  const t = tapper(song(), 1, 1);
  eq(t.next(), { line: 1, word: 0 });
  ok(t.down(3.1));
  eq(t.next(), { line: 1, word: 1 });
  ok(t.down(3.6));
  eq([t.next(), t.done], [{ line: 1, word: 1 }, false]);
  t.up(4.2);
  eq([t.next(), t.done], [null, true]);
  eq(times(t.result())[1], [[3.1, 3.6], [3.6, 4.2]]);
  eq(times(t.working())[1], [[3.1, 3.6], [3.6, 4.2]]);
});
test("tapper: re-tapping a line leaves other lines unchanged", () => {
  const before = song();
  const kept = snapshot(before);
  const t = tapper(before, 1, 1);
  t.down(2.5);
  t.down(3.6);
  t.up(5);
  const after = t.result();
  eq([after[0], after[2]], [before[0], before[2]]);
  eq(snapshot(before), kept);
  eq(times(after)[1], [[2.5, 3.6], [3.6, 5]]);
});
test("tapper: one line tapped into its neighbours shortens them", () => {
  const t = tapper(song(), 1, 1);
  t.down(1.7);
  t.down(3.6);
  t.up(6.3);
  eq(t.error, null);
  eq(times(t.result()), [[[1, 1.5], [1.6, 1.7]], [[1.7, 3.6], [3.6, 6.3]], [[6.3, 6.5], [7, 8]]]);
  eq(E().problems(t.result(), 10), []);
});
test("tapper: a line that covers a neighbouring word is not kept", () => {
  const t = tapper(song(), 1, 1);
  t.down(1.2);
  t.down(3.6);
  t.up(4);
  ok(t.done);
  eq(t.error, "No room: move line 1 first.");
  eq(times(t.result()), times(song()));
});
test("tapper: a release on a middle word is ignored", () => {
  const t = tapper(song(), 1, 1);
  t.down(3.1);
  t.up(3.2);
  eq([t.next(), t.done], [{ line: 1, word: 1 }, false]);
  eq(t.result(), song());
});
test("tapper: snapping never goes back past the previous tap", () => {
  const t = tapper(song(), 1, 1, [3.0]);
  t.down(3.05);
  t.down(3.1);
  t.up(3.5);
  eq(times(t.result())[1], [[3.0, 3.1], [3.1, 3.5]]);
});
test("tapper: a tap at or before the previous tap is ignored", () => {
  const t = tapper(song(), 1, 1);
  t.down(3.2);
  eq([t.down(3.2), t.down(3.0)], [false, false]);
  eq(t.next(), { line: 1, word: 1 });
});
test("tapper: cancel keeps the line as it was", () => {
  const t = tapper(song(), 1, 1);
  t.down(3.1);
  eq(t.result(), song());
  ok(snapshot(t.working()) !== snapshot(song()), "working shows the tap");
});
test("tapper: whole song goes line to line and is done after the last release", () => {
  const t = tapper(song(), 0, 2);
  for (const [a, b, c] of [[0.5, 1, 1.5], [2, 2.5, 3], [4, 4.5, 5]]) {
    eq(t.done, false);
    t.down(a);
    t.down(b);
    t.up(c);
  }
  eq([t.done, t.next(), t.down(9)], [true, null, false]);
  eq(times(t.result()), [[[0.5, 1], [1, 1.5]], [[2, 2.5], [2.5, 3]], [[4, 4.5], [4.5, 5]]]);
});
test("tapper: cancel in the whole song keeps the finished lines only", () => {
  const t = tapper(song(), 0, 2);
  t.down(0.5);
  t.down(1);
  t.up(1.5);
  t.down(2);
  const after = t.result();
  eq(times(after)[0], [[0.5, 1], [1, 1.5]]);
  eq([after[1], after[2]], [song()[1], song()[2]]);
});
test("tapper: a finished line is no longer flagged", () => {
  const t = tapper(song(), 1, 1);
  t.down(3.1);
  t.down(3.6);
  t.up(4);
  eq(t.result().map((l) => l.flagged), [true, false, true]);
});

const long = () => make([[[1, 2]], [[20, 21]], [[40, 41]]]);
test("tapFrom: two seconds before the line", () => eq([E().tapFrom(song(), 2), E().tapFrom(long(), 0)], [3.5, 0]));
test("tapFrom: before the end of the line before when the line may be late", () => {
  eq(E().tapFrom(song(), 1), 1);
  eq(E().tapFrom(make([[[1, 5]], [[6, 7]]]), 1), 4);
});
test("tapFrom: waits at most ten seconds", () => eq([E().tapFrom(long(), 1), E().tapFrom(long(), 2)], [10, 30]));

test("nudge: moves a word by 10 ms", () => {
  const out = E().nudge(song(), 0, 0, E().NUDGE);
  near(out[0].words[0].start, 1.01);
  near(out[0].words[0].end, 1.51);
});
test("nudge: stops at the neighbour", () => {
  eq(times(E().nudge(song(), 0, 0, 0.5))[0][0], [1.1, 1.6]);
  eq(times(E().nudge(song(), 1, 1, -0.5)), times(song()));
});
test("nudge: never below zero", () => eq(times(E().nudge(make([[[0.005, 1]]]), 0, 0, -0.01))[0][0], [0, 0.995]));
test("drag: start edge stays between the previous end and its own end", () => {
  eq(E().drag(song(), 1, 0, "start", -5, 10)[1].words[0].start, 2);
  eq(E().drag(song(), 1, 0, "start", 5, 10)[1].words[0].start, 3.4);
});
test("drag: end edge stops at the next start and at the duration", () => {
  eq(E().drag(song(), 0, 1, "end", 5, 10)[0].words[1].end, 3);
  eq(E().drag(song(), 2, 1, "end", 5, 9)[2].words[1].end, 9);
  eq(E().drag(song(), 2, 1, "end", -5, 9)[2].words[1].end, 7);
});
test("drag: move keeps the length and the order", () => {
  eq(times(E().drag(song(), 2, 0, "move", 5, 10))[2], [[6.5, 7], [7, 8]]);
  eq(times(E().drag(song(), 2, 0, "move", -5, 10))[2][0], [4, 4.5]);
});
test("shiftAll: moves every word", () => {
  const out = E().shiftAll(song(), 0.5);
  eq(times(out), [[[1.5, 2], [2.1, 2.5]], [[3.5, 3.9], [3.9, 4.5]], [[6.5, 7], [7.5, 8.5]]]);
});
test("shiftAll: stops at zero", () => {
  const out = E().shiftAll(song(), -3);
  eq([out[0].words[0].start, out[0].words[0].end, out[2].words[1].end], [0, 0.5, 7]);
});

test("problems: untimed, overlap, order and past the end", () => {
  const lines = make([[[0, 0]], [[2, 1]], [[0.5, 3]], [[4, 12]], [[13, 14]]]);
  eq(E().problems(lines, 13.99).map((p) => [p.line, p.kind]),
     [[0, "untimed"], [1, "order"], [2, "overlap"]]);
  eq(E().problems(lines, 10).map((p) => [p.line, p.kind]),
     [[0, "untimed"], [1, "order"], [2, "overlap"], [3, "late"], [4, "late"]]);
  eq(E().problems(make([[[1, 2], [1.5, 3], [0, 0]]]), undefined).length, 1);
  ok(E().problems(lines, 10).every((p) => typeof p.text === "string" && p.text));
});

function mulberry32(seed) {
  return function () {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
test("edits keep order: seeded random edits never create a problem", () => {
  const random = mulberry32(4);
  const pick = (n) => Math.floor(random() * n);
  let lines = song();
  eq(E().problems(lines, 1e6), []);
  let passes = 0;
  for (let i = 0; i < 300; i++) {
    const li = pick(lines.length), wi = pick(lines[li].words.length);
    const dt = (random() - 0.5) * 4;
    const kind = pick(5);
    if (kind === 0) lines = E().nudge(lines, li, wi, dt);
    else if (kind === 1) lines = E().drag(lines, li, wi, ["start", "end", "move"][pick(3)], dt, 1e6);
    else if (kind === 2) lines = E().shiftAll(lines, dt);
    else if (kind === 3) lines = E().toggleFlag(lines, li);
    else {
      const from = E().neighbours(lines, li, 0).prevEnd;
      const last = lines[li].words.length - 1;
      const to = Math.min(E().neighbours(lines, li, last).nextStart, from + 5);
      if (to - from < 0.01) continue;
      const t = E().createTapper(lines, { first: li, last: li, onsets: [] });
      let at = from;
      for (let j = 0; j <= last; j++) {
        at += random() * ((to - at) / 2);
        t.down(at);
      }
      t.up(at + random() * (to - at));
      lines = t.result();
      passes += 1;
    }
    eq([i, E().problems(lines, 1e6)], [i, []]);
    const words = E().toSave(lines).lines.flatMap((l) => l.words);
    words.forEach((w, k) => {
      ok(w.start >= 0 && w.start <= w.end, "start and end at step " + i);
      ok(k === 0 || words[k - 1].end <= w.start, "order at step " + i);
    });
  }
  ok(passes > 20, "tap passes ran: " + passes);
});

test("toSave: words in order with text, start, end and flags only", () => {
  const lines = make([[[1, 2], [2, 3]]], true);
  lines[0].words[0].score = 0.5;
  eq(E().toSave(lines), { lines: [{ flagged: true, words: [
    { text: "w00", start: 1, end: 2 }, { text: "w01", start: 2, end: 3 }] }] });
});
test("toSave: untouched numbers are passed through exactly", () => {
  const value = 0.1 + 0.2;
  eq(E().toSave(make([[[value, 1 / 1.5]]])).lines[0].words[0], { text: "w00", start: value, end: 1 / 1.5 });
});
test("fromSong: edits never change the song data", () => {
  const detail = { lines: song() };
  const kept = snapshot(detail);
  const lines = E().fromSong(detail);
  lines[0].words[0].start = 99;
  lines[0].flagged = false;
  E().shiftAll(E().fromSong(detail), 1);
  eq(snapshot(detail), kept);
});
test("nextWrong: next flagged or problem line, wrapping", () => {
  const lines = make([[[1, 2]], [[3, 4]], [[5, 6]], [[7, 8]]]);
  lines[2].flagged = true;
  const found = [{ line: 0, word: 0, kind: "overlap" }];
  eq([E().nextWrong(lines, -1, found), E().nextWrong(lines, 0, found), E().nextWrong(lines, 2, found)], [0, 2, 0]);
  eq(E().nextWrong(make([[[1, 2]]]), 0, []), -1);
});
test("history: undo restores the previous lines and keeps the limit", () => {
  const h = E().createHistory(2);
  eq(h.undo(), null);
  const lines = make([[[1, 2]]]);
  for (const start of [1, 1.1, 1.2]) {
    lines[0].words[0].start = start;
    h.push(lines);
  }
  lines[0].words[0].start = 9;
  eq([h.undo()[0].words[0].start, h.undo()[0].words[0].start, h.undo()], [1.2, 1.1, null]);
});

const action = (key, code, mods) => E().keyAction(Object.assign({ key, code: code || "" }, mods));
const TABLE = [
  [" ", "space"], ["t", "tapLine"], ["T", "tapLine"], ["Enter", "playLine"], ["ArrowUp", "prevLine"],
  ["ArrowDown", "nextLine"], ["ArrowLeft", "prevWord"], ["ArrowRight", "nextWord"], ["n", "nextWrong"],
  ["o", "toggleOk"], ["+", "nudgeLater"], ["=", "nudgeLater"], ["-", "nudgeEarlier"], ["_", "nudgeEarlier"],
  [">", "shiftLater"], [".", "shiftLater"], ["<", "shiftEarlier"], [",", "shiftEarlier"], ["s", "slow"],
  ["u", "undo"], ["?", "help"], ["؟", "help"], ["h", "help"], ["H", "help"], ["Escape", "escape"],
];
test("keys: each mapped key", () => {
  for (const [key, want] of TABLE) eq([key, action(key)], [key, want]);
  eq([action("x", "KeyX"), action("Tab", "Tab")], [null, null]);
});
test("keys: letters by physical key on a Persian layout", () => {
  eq([action("ف", "KeyT"), action("د", "KeyN"), action("خ", "KeyO"), action("س", "KeyS")],
     ["tapLine", "nextWrong", "toggleOk", "slow"]);
  eq(action("س", "KeyS", { metaKey: true }), "save");
});
test("keys: Cmd or Ctrl with S saves and with Z undoes, other combinations are left alone", () => {
  for (const mods of [{ metaKey: true }, { ctrlKey: true }]) {
    eq([action("s", "KeyS", mods), action("z", "KeyZ", mods)], ["save", "undo"]);
    eq([action("t", "KeyT", mods), action("r", "KeyR", mods), action(" ", "Space", mods)], [null, null, null]);
  }
  eq([action("z", "KeyZ", { metaKey: true, shiftKey: true }), action("t", "KeyT", { altKey: true })], [null, null]);
});
test("keys: no bracket keys", () => {
  for (const key of ["[", "]", "{", "}"]) eq(action(key, key === "[" ? "BracketLeft" : "BracketRight"), null);
  ok(E().HELP.every((row) => !/[\[\]{}]/.test(row.keys + row.text + (row.short || ""))));
});
test("help: every action has a help line and every help line an action", () => {
  const mapped = new Set(TABLE.map((row) => row[1]).concat("save"));
  const helped = new Set(E().HELP.flatMap((row) => row.actions));
  eq([...helped].sort(), [...mapped].sort());
  ok(E().HELP.every((row) => row.keys && row.text && row.actions.length > 0));
});
test("help: the short strip names play, tap, nudge, save and help", () => {
  const shown = E().HELP.filter((row) => row.short).flatMap((row) => row.actions);
  for (const name of ["space", "tapLine", "playLine", "nextWrong", "nudgeLater", "slow", "save", "help"]) {
    ok(shown.includes(name), name);
  }
});

test("formatTime: minutes, seconds and tenths", () => {
  eq([E().formatTime(0), E().formatTime(65.44), E().formatTime(59.96), E().formatTime(605)],
     ["0:00.0", "1:05.4", "1:00.0", "10:05.0"]);
});
test("view: lineWindow, follow and toX", () => {
  eq(E().lineWindow(song(), 1), { start: 2, span: 8 });
  eq(E().lineWindow(make([[[0.5, 20]]]), 0), { start: 0, span: 21.5 });
  const view = { start: 10, span: 10 };
  eq(E().follow(view, 15), view);
  eq(E().follow(view, 19), { start: 17.5, span: 10 });
  eq(E().follow(view, 1), { start: 0, span: 10 });
  eq([E().toX(10, view), E().toX(15, view)], [0, 50]);
});

const texts = (lines) => lines.map((l) => l.text);

test("text: unchanged words keep their times, a replaced word takes its slot", () => {
  const got = E().setLineText(make([[[1, 2], [2, 3], [3, 4]]]), 0, "w00 new w02", 10).lines[0];
  eq([got.text, got.flagged], ["w00 new w02", true]);
  eq(times([got]), [[[1, 2], [2, 3], [3, 4]]]);
});
test("text: the same words change nothing", () => {
  eq(E().setLineText(song(), 1, " w10  w11 ", 10).lines[1].flagged, true);
  const plain = make([[[1, 2]]]);
  eq(E().setLineText(plain, 0, "w00", 10).lines, plain);
});
test("text: an added word uses the gap", () => {
  const got = E().setLineText(make([[[1, 2], [3, 4]]]), 0, "w00 mid w01", 10).lines;
  eq(times(got), [[[1, 2], [2, 2.5], [3, 4]]]);
});
test("text: with no gap an added word shares its neighbour's time", () => {
  const before = make([[[0, 2], [2, 3]]]);
  for (const text of ["w00 abc w01", "abc w00 w01"]) {
    const got = E().setLineText(before, 0, text, 3).lines;
    eq(E().problems(got, 3), []);
    ok(got[0].words.every((w) => w.end - w.start >= 0.05), text);
    eq([got[0].words[0].start, got[0].words[2].end], [0, 3]);
  }
});
test("text: a removed word leaves its time empty, no words is refused", () => {
  eq(times(E().setLineText(make([[[1, 2], [2, 3], [3, 4]]]), 0, "w00 w02", 10).lines), [[[1, 2], [3, 4]]]);
  ok(E().setLineText(song(), 0, "  ", 10).error);
});

test("add line: in a gap, before the first and after the last", () => {
  const middle = E().insertLine(song(), 1, "abc", 20);
  eq([middle.line, texts(middle.lines)[1], times(middle.lines)[1]], [1, "abc", [[2, 2.5]]]);
  eq(times(E().insertLine(song(), 0, "abc", 20).lines)[0], [[0.5, 1]]);
  eq(times(E().insertLine(song(), 3, "abc", 20).lines)[3], [[8, 8.5]]);
  eq(E().problems(middle.lines, 20), []);
});
test("add line: with no gap it borrows from the word before", () => {
  const got = E().insertLine(make([[[1, 2]], [[2, 3]]]), 1, "abc", 10);
  eq(times(got.lines), [[[1, 1.5]], [[1.5, 2]], [[2, 3]]]);
});
test("add line: no room at all is refused", () => {
  eq(E().insertLine(make([[[1, 1.06]], [[1.06, 2]]]), 1, "abc def", 10).error,
     "No room for a new line here. Move line 1 first.");
});
test("delete line: removes it, never the last one", () => {
  eq(texts(E().removeLine(song(), 1).lines), ["w00 w01", "w20 w21"]);
  ok(E().removeLine(make([[[1, 2]]]), 0).error);
});
test("line length: words stretch in proportion and stop at the neighbours", () => {
  eq(times(E().resizeLine(song(), 1, "end", 1, 20))[1], [[3, 3.8], [3.8, 5]]);
  const earlier = E().resizeLine(song(), 1, "start", -0.5, 20)[1].words;
  near(earlier[0].start, 2.5);
  near(earlier[0].end, 3.1);
  eq([earlier[1].start, earlier[1].end], [earlier[0].end, 4]);
  eq(E().resizeLine(song(), 1, "end", 100, 20)[1].words[1].end, 6);
  eq(E().resizeLine(song(), 1, "start", -100, 20)[1].words[0].start, 2);
  near(E().resizeLine(song(), 1, "end", -100, 20)[1].words[1].end, 3.1);
});
test("duplicate: a range keeps its word timing at the new place", () => {
  const got = E().duplicateLines(song(), song().slice(0, 2), 10, 20);
  eq(got.line, 3);
  eq(texts(got.lines).slice(3), ["w00 w01", "w10 w11"]);
  eq(times(got.lines).slice(3), [[[10, 10.5], [10.6, 11]], [[12, 12.4], [12.4, 13]]]);
  eq(E().problems(got.lines, 20), []);
});
test("duplicate: neighbours are shortened, a covered word or the song's end is refused", () => {
  const before = make([[[1, 2]], [[2, 6]]]);
  eq(times(E().duplicateLines(before, [before[0]], 3, 20).lines), [[[1, 2]], [[2, 3]], [[3, 4]]]);
  ok(E().duplicateLines(song(), [song()[0]], 3, 20).error);
  ok(E().duplicateLines(song(), [song()[0]], 19.5, 20).error);
});
test("line edits: seeded random edits never create a problem", () => {
  const random = mulberry32(7);
  const pick = (n) => Math.floor(random() * n);
  let lines = song();
  let applied = 0;
  for (let i = 0; i < 400; i++) {
    const li = pick(lines.length), kind = pick(5);
    const text = ["a", "bb ccc", "d e f g", lines[li].text + " z", "y " + lines[li].text][pick(5)];
    let got;
    if (kind === 0) got = E().setLineText(lines, li, text, 200);
    else if (kind === 1) got = E().insertLine(lines, pick(lines.length + 1), text, 200);
    else if (kind === 2) got = E().removeLine(lines, li);
    else if (kind === 3) got = { lines: E().resizeLine(lines, li, ["start", "end"][pick(2)], (random() - 0.5) * 4, 200) };
    else got = E().duplicateLines(lines, lines.slice(li, li + 1 + pick(2)), random() * 190, 200);
    if (got.error) continue;
    lines = got.lines;
    applied += 1;
    eq([i, E().problems(lines, 200)], [i, []]);
    ok(lines.every((l) => l.words.length && l.text === l.words.map((w) => w.text).join(" ")), "text at " + i);
  }
  ok(applied > 100, "edits applied: " + applied);
});

test("countdown: automatic after a long pause, then the choice", () => {
  const lines = make([[[8, 10]], [[12, 14]], [[20, 22]]]);
  eq([0, 1, 2].map((i) => E().hasCountdown(lines, i)), [true, false, true]);
  const on = E().cycleCountdown(lines, 1);
  const off = E().cycleCountdown(on, 1);
  eq([on[1].countdown, off[1].countdown, "countdown" in E().cycleCountdown(off, 1)[1]], [true, false, false]);
  eq([E().hasCountdown(on, 1), E().hasCountdown(off, 1)], [true, false]);
  eq(E().hasCountdown(E().cycleCountdown(make([[[1, 2]], [[2, 3]]]), 1), 1), false);
});
test("countdown: the choice survives editing words and is saved", () => {
  const on = E().cycleCountdown(song(), 1);
  const edited = E().setLineText(on, 1, "new words", 20).lines;
  eq([edited[1].countdown, E().toSave(edited).lines[1].countdown], [true, true]);
  ok(!("countdown" in E().toSave(edited).lines[0]));
});
test("scroll: stops at both ends of the song", () => {
  const view = { start: 10, span: 8 };
  eq([E().scrollView(view, 2, 60).start, E().scrollView(view, -50, 60).start, E().scrollView(view, 500, 60).start],
     [12, 0, 52]);
  eq(E().scrollView({ start: 55, span: 8 }, 3, 60).start, 55);
});

function run() {
  const out = {};
  for (const [name, body] of CASES) {
    try { body(); out[name] = "ok"; } catch (error) { out[name] = String(error && error.message || error); }
  }
  return JSON.stringify(out);
}
