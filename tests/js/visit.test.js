// Run with: node --test tests/js
const test = require("node:test");
const assert = require("node:assert/strict");
const { createTracker, sourceFrom } = require("../../frontend/js/visit.js");

function memory() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => void m.set(k, String(v)),
    removeItem: (k) => void m.delete(k),
  };
}

// A tracker with a fake clock, fake storage and a list of what would be sent.
function rig(opts = {}) {
  const sent = [];
  const state = { clock: 1_000_000, visible: true, n: 0 };
  const env = {
    search: opts.search || "",
    referrer: opts.referrer || "",
    host: "twin.example",
    webdriver: !!opts.webdriver,
    storage: opts.storage || memory(),
    session: opts.session || memory(),
    uuid: () => "id-" + ++state.n,
    now: () => state.clock,
    visible: () => state.visible,
    send: (body) => sent.push(body),
  };
  const t = createTracker(env);
  return {
    t,
    sent,
    env,
    storage: env.storage,
    advance: (ms) => void (state.clock += ms),
    second: () => {
      state.clock += 1000;
      t.tick();
    },
    setVisible: (v) => void (state.visible = v),
  };
}

const TRUSTED = { isTrusted: true, type: "pointerdown" };

test("nothing is sent before a real action", () => {
  const r = rig();
  for (let i = 0; i < 200; i++) r.second();
  r.t.report();
  assert.deepEqual(r.sent, []);
});

test("script-made events are ignored", () => {
  const r = rig();
  r.t.onTrusted({ isTrusted: false, type: "pointerdown" });
  r.t.onTrusted({ type: "keydown" });
  for (let i = 0; i < 100; i++) r.second();
  assert.deepEqual(r.sent, []);
});

test("an automated browser sends nothing, even after real-looking events", () => {
  const r = rig({ webdriver: true });
  r.t.onTrusted(TRUSTED);
  r.t.mode("text");
  for (let i = 0; i < 120; i++) r.second();
  r.t.report();
  assert.deepEqual(r.sent, []);
});

test("the daily visit goes out once, on the first real action", () => {
  const r = rig();
  r.t.onTrusted(TRUSTED);
  r.t.onTrusted(TRUSTED);
  const visits = r.sent.filter((b) => b.kind === "visit");
  assert.equal(visits.length, 1);
  assert.equal(visits[0].mine, false);
});

test("time is reported once a minute with the modes tried", () => {
  const r = rig();
  r.t.onTrusted(TRUSTED);
  r.t.mode("text");
  r.t.mode("voice");
  r.t.mode("shopping"); // not a mode the site has
  for (let i = 0; i < 60; i++) r.second();
  const times = r.sent.filter((b) => b.kind === "time");
  assert.equal(times.length, 1);
  assert.equal(times[0].seconds, 60);
  assert.deepEqual(times[0].modes, ["text", "voice"]);
});

test("modes are not recorded before a real action", () => {
  const r = rig();
  r.t.mode("voice");
  r.t.onTrusted(TRUSTED);
  for (let i = 0; i < 60; i++) r.second();
  assert.deepEqual(r.sent.find((b) => b.kind === "time").modes, []);
});

test("the clock stops when the page is hidden or idle", () => {
  const r = rig();
  r.t.onTrusted(TRUSTED);
  r.setVisible(false);
  for (let i = 0; i < 30; i++) r.second();
  r.setVisible(true);
  for (let i = 0; i < 400; i++) r.second(); // idle after 5 minutes
  r.t.report();
  const last = r.sent.filter((b) => b.kind === "time").pop();
  assert.ok(last.seconds <= 300, "time stops after five idle minutes");
});

test("?me=1 marks the browser as mine and ?me=0 removes the mark", () => {
  const storage = memory();
  const mine = rig({ search: "?me=1", storage });
  assert.equal(storage.getItem("twin-mine"), "1");
  mine.t.onTrusted(TRUSTED);
  assert.equal(mine.sent.find((b) => b.kind === "visit").mine, true);

  // Removing the mark counts the browser again, as a visitor, with a fresh daily visit.
  const other = rig({ search: "?me=0", storage });
  assert.equal(storage.getItem("twin-mine"), null);
  other.t.onTrusted(TRUSTED);
  assert.equal(other.sent.filter((b) => b.kind === "visit")[0].mine, false);
});

test("marking a browser that was already counted today sends a fresh visit as mine", () => {
  const storage = memory();
  const before = rig({ storage });
  before.t.onTrusted(TRUSTED);
  assert.equal(before.sent.filter((b) => b.kind === "visit")[0].mine, false);
  const after = rig({ search: "?me=1", storage });
  after.t.onTrusted(TRUSTED);
  const visits = after.sent.filter((b) => b.kind === "visit");
  assert.equal(visits.length, 1);
  assert.equal(visits[0].mine, true);
});

test("trap: an old tab showing ?me=1 does not undo a later ?me=0", () => {
  const storage = memory();
  const old = rig({ search: "?me=1", storage });
  old.t.onTrusted(TRUSTED);
  // Later, another tab opens with ?me=0 and removes the mark.
  rig({ search: "?me=0", storage });
  assert.equal(storage.getItem("twin-mine"), null);
  // The old tab keeps running and must not set the mark again from its old address.
  for (let i = 0; i < 120; i++) old.second();
  old.t.report();
  assert.equal(storage.getItem("twin-mine"), null);
});

test("trap: a tab open before ?me=1 starts a new visit, so its time is not a visitor's", () => {
  const storage = memory();
  const visitorTab = rig({ storage });
  visitorTab.t.onTrusted(TRUSTED);
  for (let i = 0; i < 60; i++) visitorTab.second();
  const before = visitorTab.sent.filter((b) => b.kind === "time");
  assert.equal(before.length, 1);
  const visitorId = before[0].visit_id;

  // Marking happens in another tab; this tab's next tick must notice.
  rig({ search: "?me=1", storage });
  for (let i = 0; i < 60; i++) visitorTab.second();
  const after = visitorTab.sent.filter((b) => b.kind === "time");
  const last = after[after.length - 1];
  assert.notEqual(last.visit_id, visitorId, "a new visit id after marking");
  assert.equal(last.mine, true);
  assert.equal(last.seconds, 60, "the count restarts at zero");
});

test("trap: the source is saved at page load, not at the first action", () => {
  const r = rig({ referrer: "https://www.linkedin.com/feed/" });
  r.env.referrer = "https://other.example/"; // changes after load
  r.t.onTrusted(TRUSTED);
  assert.equal(r.sent.find((b) => b.kind === "visit").source, "www.linkedin.com");
});

test("sourceFrom: a ?from tag wins, a same-site referrer is ignored", () => {
  assert.equal(sourceFrom("?from=LinkedIn", "https://x.example/", "twin.example"), "linkedin");
  assert.equal(sourceFrom("?from=bad%20tag!", "", "twin.example"), "");
  assert.equal(sourceFrom("", "https://twin.example/other", "twin.example"), "");
  assert.equal(sourceFrom("", "https://news.example/a", "twin.example"), "news.example");
  assert.equal(sourceFrom("", "not a url", "twin.example"), "");
});
