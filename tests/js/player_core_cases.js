// Cases for player_core.js, run by tests/test_player_js.py in JavaScriptCore. Made-up text only.
// Each case starts a line with test("name", ...); the Python side reads the names from those lines.
const CASES = [];
function test(name, body) { CASES.push([name, body]); }
const K = () => globalThis.KaraokeCore;

function eq(got, want) {
  const a = JSON.stringify(got), b = JSON.stringify(want);
  if (a !== b) throw new Error("got " + a + ", want " + b);
}
function near(got, want) {
  if (!(Math.abs(got - want) < 1e-6)) throw new Error("got " + got + ", want " + want);
}

const WORD = { text: "a", start: 2.0, end: 3.0 };
function wordAt(t, fill, state) {
  near(K().wordFill(WORD, t), fill);
  eq(K().wordState(WORD, t), state);
}
test("word before its start", () => wordAt(1.9, 0, "upcoming"));
test("word at its start", () => wordAt(2.0, 0, "active"));
test("word in the middle", () => wordAt(2.5, 0.5, "active"));
test("word just before its end", () => wordAt(2.999, 0.999, "active"));
test("word at its end", () => wordAt(3.0, 1, "done"));
test("word after its end", () => wordAt(4.0, 1, "done"));
test("zero length word", () => {
  const w = { start: 2, end: 2 };
  eq([K().wordFill(w, 1.99), K().wordFill(w, 2)], [0, 1]);
});

const LINES = [{ start: 1, end: 3 }, { start: 3.2, end: 5 }, { start: 10, end: 12 }];
function view(t, current, next) { eq(K().lineView(LINES, t), { current, next }); }
test("lines before the first", () => view(0, 0, 1));
test("lines held after the end", () => view(3.1, 0, 1));
test("lines switch at the next start", () => view(3.2, 1, 2));
test("lines just before the hold ends", () => view(5.29, 1, 2));
test("lines switch after the hold", () => view(5.3, 2, -1));
test("lines after the last", () => view(100, 2, -1));
test("lines with no lines", () => eq(K().lineView([], 1), { current: -1, next: -1 }));

const LINE = { start: 1, words: [{ start: 1, end: 2 }, { start: 2, end: 3 }] };
test("fills word by word", () => eq(K().fills(LINE, 2.5, "words"), [1, 0.5]));
test("fills line by line before the line", () => eq(K().fills(LINE, 0.99, "lines"), [0, 0]));
test("fills line by line from the start", () => eq(K().fills(LINE, 1, "lines"), [1, 1]));

test("direction per language", () => eq(["fa", "de", "en"].map(K().direction), ["rtl", "ltr", "ltr"]));
test("a song's own direction wins over its language", () => {
  const set = {};
  const el = { setAttribute: (name, value) => { set[name] = value; } };
  K().applyDirection(el, "fa", "ltr");
  eq(set, { dir: "ltr", lang: "fa" });
});
test("phones: the position runs on while the TV plays and stands still when paused", () => {
  near(K().livePosition({ position: 10, playing: true, at: 1000 }, 1500), 10.5);
  near(K().livePosition({ position: 10, playing: false, at: 1000 }, 9000), 10);
  near(K().livePosition({ position: 10, playing: true, at: 1000 }, 900), 10);
});
test("fill side per language", () => eq(["fa", "en"].map(K().fillSide), ["to left", "to right"]));

function fakeElement(tag) {
  const node = { tag, children: [], attrs: {}, className: "", text: "" };
  node.appendChild = (child) => { node.children.push(child); return child; };
  node.setAttribute = (name, value) => { node.attrs[name] = value; };
  Object.defineProperty(node, "textContent", {
    get: () => node.text + node.children.map((c) => c.textContent).join(""),
    set: (value) => { node.text = value; node.children = []; },
  });
  return node;
}
const DOC = {
  createElement: fakeElement,
  createTextNode: (text) => { const n = fakeElement("#text"); n.textContent = text; return n; },
};
const FA_LINE = { words: [{ text: "می‌خوام" }, { text: "بخونم" }] };
function rendered(lang) {
  const el = fakeElement("p");
  el.textContent = "old";
  K().applyDirection(el, lang);
  const spans = K().renderLine(DOC, el, FA_LINE);
  return { el, spans };
}
test("persian container is right to left", () => eq(rendered("fa").el.attrs, { dir: "rtl", lang: "fa" }));
test("english container is left to right", () => eq(rendered("en").el.attrs, { dir: "ltr", lang: "en" }));
test("one span per word in text order", () => {
  const { el, spans } = rendered("fa");
  eq(el.children.map((c) => c.tag), ["span", "#text", "span"]);
  eq(spans.map((s) => s.className), ["word", "word"]);
  eq(el.textContent, "می‌خوام بخونم");
});
test("a word with a zero width non joiner stays whole", () => {
  eq(rendered("fa").spans[0].textContent, "می‌خوام");
});
test("rendering no line clears the element", () => {
  const el = fakeElement("p");
  el.textContent = "old";
  eq(K().renderLine(DOC, el, null), []);
  eq(el.textContent, "");
});

test("default mode follows reviewed", () => {
  eq([K().defaultMode({ reviewed: true }, null), K().defaultMode({ reviewed: false }, null)], ["words", "lines"]);
});
test("mode in the address wins", () => {
  eq([K().defaultMode({ reviewed: false }, "words"), K().defaultMode({ reviewed: true }, "lines")], ["words", "lines"]);
});
test("unknown mode is ignored", () => eq(K().defaultMode({ reviewed: true }, "x"), "words"));

test("voice is limited", () => eq([-0.5, 0.3, 1.7].map(K().clampVoice), [0, 0.3, 1]));
test("voice steps by a tenth", () => eq(K().stepVoice(0.2, 1), 0.3));
test("voice steps stop at the ends", () => eq([K().stepVoice(0, -1), K().stepVoice(1, 1)], [0, 1]));
test("keys", () => {
  const keys = ["ArrowUp", "ArrowRight", "ArrowDown", "ArrowLeft", " ", "l", "L", "f", "F", "-", "_", "+", "=", "?", "h", "H", "Escape", "[", "constructor"];
  eq(keys.map(K().keyAction), ["voiceUp", "voiceUp", "voiceDown", "voiceDown", "togglePlay", "toggleMode",
    "toggleMode", "fullscreen", "fullscreen", "delayDown", "delayDown", "delayUp", "delayUp", "help", "help", "help",
    "back", null, null]);
});
test("lyrics delay", () => near(K().lyricsTime(10, 150), 9.85));
test("clock", () => eq([K().formatClock(75.4), K().formatClock(0), K().formatClock(600)], ["1:15", "0:00", "10:00"]));
test("output time without a timestamp", () => near(K().outputTime({ currentTime: 5, outputLatency: 0.1 }, 0), 4.9));
test("output time with a timestamp", () => {
  const ctx = { currentTime: 9, getOutputTimestamp: () => ({ contextTime: 2, performanceTime: 1000 }) };
  near(K().outputTime(ctx, 1500), 2.5);
});
test("output time with an empty timestamp", () => {
  const ctx = { currentTime: 5, getOutputTimestamp: () => ({ contextTime: 0, performanceTime: 0 }) };
  near(K().outputTime(ctx, 1500), 5);
});

function fakeContext() {
  const ctx = { currentTime: 1, destination: {}, sources: [], gains: [] };
  ctx.createGain = () => {
    const gain = { value: 1, setTargetAtTime(v) { this.value = v; } };
    const node = { gain, connect(to) { this.to = to; }, disconnect() {} };
    ctx.gains.push(node);
    return node;
  };
  ctx.createBufferSource = () => {
    const source = {
      started: null, stopped: false,
      connect(to) { this.to = to; }, disconnect() {},
      start(when, offset) { this.started = { when, offset }; },
      stop() { this.stopped = true; },
    };
    ctx.sources.push(source);
    return source;
  };
  return ctx;
}
const BUFFERS = () => ({ vocals: { name: "v", duration: 20 }, instrumental: { name: "i", duration: 20 } });
function mixed() {
  const ctx = fakeContext();
  return { ctx, mixer: K().createMixer(ctx, BUFFERS()) };
}
const running = (ctx) => ctx.sources.filter((s) => !s.stopped);
const source = (ctx, name) => running(ctx).find((s) => s.buffer.name === name);
const voiceGain = (ctx) => source(ctx, "v").to.gain.value;

test("voice is off when the mixer is made", () => {
  const { ctx, mixer } = mixed();
  eq([mixer.voice(), ctx.sources.length, mixer.playing, mixer.hasVoice, mixer.duration], [0, 0, false, true, 20]);
  eq(ctx.gains.map((g) => g.gain.value).sort(), [0, 1]);
});
test("play starts both stems together with the voice off", () => {
  const { ctx, mixer } = mixed();
  mixer.play();
  mixer.play();
  eq(ctx.sources.length, 2);
  eq(source(ctx, "v").started, source(ctx, "i").started);
  eq(source(ctx, "v").started, { when: 1.05, offset: 0 });
  eq([voiceGain(ctx), source(ctx, "i").to.gain.value, mixer.playing], [0, 1, true]);
  eq(source(ctx, "v").to.to === ctx.destination && source(ctx, "i").to.to === ctx.destination, true);
});
test("voice follows setVoice within limits", () => {
  const { ctx, mixer } = mixed();
  mixer.play();
  const got = [0.6, 2, -1].map((v) => { mixer.setVoice(v); return [voiceGain(ctx), mixer.voice()]; });
  eq(got, [[0.6, 0.6], [1, 1], [0, 0]]);
});
test("position pause and resume", () => {
  const { ctx, mixer } = mixed();
  mixer.play();
  near(mixer.position(), 0);
  ctx.currentTime = 1.05 + 2.5;
  near(mixer.position(), 2.5);
  mixer.pause();
  eq([ctx.sources.every((s) => s.stopped), mixer.playing], [true, false]);
  ctx.currentTime += 4;
  near(mixer.position(), 2.5);
  mixer.play();
  const [v, i] = [source(ctx, "v").started, source(ctx, "i").started];
  eq(v, i);
  near(v.offset, 2.5);
});
test("seek restarts both stems", () => {
  const { ctx, mixer } = mixed();
  mixer.play();
  const got = [7, -3, 99].map((t) => {
    mixer.seek(t);
    eq(running(ctx).length, 2);
    eq(source(ctx, "v").started, source(ctx, "i").started);
    return [source(ctx, "v").started.offset, mixer.position()];
  });
  eq(got, [[7, 7], [0, 0], [20, 20]]);
});
test("seek while paused starts nothing", () => {
  const { ctx, mixer } = mixed();
  mixer.seek(7);
  eq([ctx.sources.length, mixer.position()], [0, 7]);
});
test("play after the end starts again", () => {
  const { ctx, mixer } = mixed();
  mixer.seek(20);
  mixer.play();
  eq(source(ctx, "v").started.offset, 0);
});
test("a song without stems has no voice", () => {
  const ctx = fakeContext();
  const mixer = K().createMixer(ctx, { source: { name: "s", duration: 9 } });
  mixer.play();
  mixer.setVoice(0.8);
  eq([mixer.hasVoice, ctx.sources.length, ctx.gains.length, ctx.gains[0].gain.value, mixer.voice()], [false, 1, 1, 1, 0]);
});

function fakeSlider(value) {
  const listeners = {};
  return { value, listeners, addEventListener(type, fn) { listeners[type] = fn; } };
}
test("slider is reset to the mixer voice and then followed", () => {
  const { mixer } = mixed();
  const slider = fakeSlider("0.7");
  K().bindVoice(slider, mixer);
  eq([slider.value, mixer.voice()], ["0", 0]);
  slider.value = "0.4";
  slider.listeners.input();
  eq(mixer.voice(), 0.4);
});
test("slider shows a voice set by the keys", () => {
  const { mixer } = mixed();
  const slider = fakeSlider("0");
  mixer.setVoice(K().stepVoice(mixer.voice(), 1));
  K().syncVoice(slider, mixer);
  eq(slider.value, "0.1");
});

const at = (lines, t) => {
  const c = K().countdown(lines, t);
  return c && [c.line, c.number];
};
const PAUSED = [{ start: 8, end: 10 }, { start: 12, end: 14 }, { start: 20, end: 22 }];
test("countdown: intro and a long pause count 3 2 1, a short pause does not", () => {
  eq([4.9, 5, 6.5, 7.5, 8].map((t) => at(PAUSED, t)), [null, [0, 3], [0, 2], [0, 1], null]);
  eq([at(PAUSED, 11), at(PAUSED, 17.5), at(PAUSED, 19.9)], [null, [2, 3], [2, 1]]);
  near(K().countdown(PAUSED, 18.5).left, 0.5);
});
test("countdown: the line's own choice wins", () => {
  const lines = [{ start: 8, end: 10, countdown: false }, { start: 12, end: 14, countdown: true }];
  eq([at(lines, 6), at(lines, 10.1), at(lines, 10.4), at(lines, 11.5)], [null, null, [1, 2], [1, 1]]);
});
test("countdown: forced with no pause shows nothing", () => {
  const lines = [{ start: 1, end: 3 }, { start: 3, end: 5, countdown: true }];
  eq([2, 2.9, 3, 3.1].map((t) => at(lines, t)), [null, null, null, null]);
});

function run() {
  const out = {};
  for (const [name, body] of CASES) {
    try { body(); out[name] = "ok"; } catch (error) { out[name] = String(error && error.message || error); }
  }
  return JSON.stringify(out);
}
