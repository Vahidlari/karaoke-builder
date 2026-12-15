// Cases for songs_core.js, run by tests/test_songs_js.py in JavaScriptCore. Made-up text only.
// Each case starts a line with test("name", ...); the Python side reads the names from those lines.
const CASES = [];
function test(name, body) { CASES.push([name, body]); }
const K = () => globalThis.KaraokeSongs;

function eq(got, want) {
  const a = JSON.stringify(got), b = JSON.stringify(want);
  if (a !== b) throw new Error("got " + a + ", want " + b);
}
function listKeys(pairs) {
  for (const [key, want] of pairs) {
    eq(K().listKey(key, {}), want);
    eq(K().listKey(key, { shiftKey: true }), want);
  }
}

test("list add key", () => listKeys([["a", "add"], ["A", "add"]]));
test("list arrow keys", () => listKeys([["ArrowUp", "up"], ["ArrowDown", "down"]]));
test("list enter key", () => listKeys([["Enter", "open"]]));
test("list fix and warm keys", () => listKeys([["t", "fix"], ["T", "fix"], ["w", "warm"], ["W", "warm"]]));
test("list ignores modifiers", () => {
  for (const mods of [{ metaKey: true }, { ctrlKey: true }, { altKey: true }]) eq(K().listKey("a", mods), null);
});
test("list ignores other keys", () => eq([K().listKey("x", {}), K().listKey("Escape", {})], [null, null]));
test("add page escape", () => eq(K().formKey("add", "Escape", {}), "back"));
test("lyrics page escape", () => eq(K().formKey("lyrics", "Escape", {}), "back"));
test("command enter confirms", () => eq(K().formKey("lyrics", "Enter", { metaKey: true }), "confirm"));
test("control enter confirms", () => eq(K().formKey("lyrics", "Enter", { ctrlKey: true }), "confirm"));
test("plain enter does not confirm", () => {
  eq([K().formKey("lyrics", "Enter", {}), K().formKey("add", "Enter", { metaKey: true })], [null, null]);
});

function helpMatches(page, keyFunction, actions) {
  const shown = new Set();
  for (const entry of K().KEY_HELP[page]) {
    if (!entry.keys || !entry.text) throw new Error("entry without words");
    if (entry.native) { eq(entry.events, undefined); continue; }
    for (const event of entry.events) {
      const action = keyFunction(event.key, event);
      if (!action) throw new Error("dead key in the help: " + event.key);
      shown.add(action);
    }
  }
  eq([...shown].sort(), actions);
}
test("list help shows every key", () =>
  helpMatches("list", (k, m) => K().listKey(k, m), ["add", "down", "fix", "open", "up", "warm"]));
test("add help shows every key", () => helpMatches("add", (k, m) => K().formKey("add", k, m), ["back"]));
test("lyrics help shows every key", () =>
  helpMatches("lyrics", (k, m) => K().formKey("lyrics", k, m), ["back", "confirm"]));

test("move from nothing goes to the top", () => eq(K().move(-1, 3, 1), 0));
test("move stops at the ends", () => eq([K().move(2, 3, 1), K().move(0, 3, -1)], [2, 0]));
test("move in an empty list", () => eq(K().move(-1, 0, 1), -1));

test("search for persian words", () =>
  eq(K().searchHref("base?q=", "ترانه", "خواننده", "fa"),
     "base?q=" + encodeURIComponent("ترانه خواننده متن آهنگ")));
test("search for german and english", () => {
  eq(K().searchHref("b=", "Lied", "Wer", "de"), "b=Lied%20Wer%20Songtext");
  eq(K().searchHref("b=", "Song", "Who", "en"), "b=Song%20Who%20lyrics");
});
test("search without artist", () => eq(K().searchHref("b=", "Song", "", "en"), "b=Song%20lyrics"));

test("line count skips blank lines", () => eq([K().lineCount("a\n\n  \nb\n"), K().lineCount("")], [2, 0]));
test("main action is the first", () => {
  eq(K().mainAction({ actions: [{ kind: "find" }, { kind: "paste" }] }), { kind: "find" });
  eq(K().mainAction({ actions: [] }), null);
});

const ROWS = [{ id: "one", actions: [{ kind: "play" }] }, { id: "two", actions: [] }];
test("fix link for an editable song", () => {
  const out = K().withFixLinks(ROWS, { songs: [{ id: "one", editable: true }] });
  eq(out[0].actions, [{ kind: "play" }, { kind: "fix", label: "Fix timing", href: "/editor/one" }]);
  eq(out[1].actions, []);
  eq(ROWS[0].actions.length, 1);
});
test("no fix link when not editable or missing", () =>
  eq(K().withFixLinks(ROWS, { songs: [{ id: "one", editable: false }] }), ROWS));
test("no fix link without the editor", () => eq(K().withFixLinks(ROWS, null), ROWS));

function run() {
  const out = {};
  for (const [name, body] of CASES) {
    try { body(); out[name] = "ok"; } catch (error) { out[name] = String(error && error.message || error); }
  }
  return JSON.stringify(out);
}
