// Anonymous visit counts for the twin site. Sends one ping a day per browser, time on screen per tab,
// and the chat modes tried. Nothing about the person is sent: no name, no chat text, and no IP address
// (the server reads only the country code).
(function () {
  const API = window.API_BASE || "";
  const LOCAL = ["", "localhost", "127.0.0.1"].includes(location.hostname);
  const DAY_KEY = "twin-visit-day";
  const TAB_KEY = "twin-visit-tab";
  const IDLE_MS = 5 * 60 * 1000; // a screen left untouched this long stops counting
  const MIN_SECONDS = 3;

  window.twinVisit = { mode: function () {} };
  if (!API || LOCAL) return;

  // The server counts days in UTC, so the browser does too.
  const today = () => new Date().toISOString().slice(0, 10);

  // A link shared as ?from=linkedin says where it was posted, which apps often hide.
  function sourceHere() {
    const tag = new URLSearchParams(location.search).get("from") || "";
    if (/^[a-z0-9-]{1,30}$/i.test(tag)) return tag.toLowerCase();
    try {
      const host = new URL(document.referrer).hostname;
      return host && host !== location.hostname ? host : "";
    } catch (e) {
      return "";
    }
  }

  function send(body) {
    fetch(API + "/visit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      keepalive: true,
    }).catch(function () {});
  }

  // Once a day from each browser.
  try {
    if (localStorage.getItem(DAY_KEY) !== today()) {
      localStorage.setItem(DAY_KEY, today());
      send({ kind: "visit", source: sourceHere() });
    }
  } catch (e) {
    // storage is blocked: skip the daily count
  }

  function newId() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
      const r = (Math.random() * 16) | 0;
      return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
    });
  }

  // One tab is one visit: kept in the tab's own storage and forgotten when it closes.
  function loadTab() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(TAB_KEY) || "null");
      if (saved && saved.id) return saved;
    } catch (e) {
      // start again
    }
    return { id: newId(), seconds: 0, modes: [], source: sourceHere() };
  }

  let tab = loadTab();
  let active = Date.now();
  let lastSent = "";

  function save() {
    try {
      sessionStorage.setItem(TAB_KEY, JSON.stringify(tab));
    } catch (e) {
      // storage is blocked: the count still goes out on this page
    }
  }

  // Sent every minute, and when the tab is hidden or closed, because a phone can close a tab without warning.
  function report() {
    const key = tab.seconds + ":" + tab.modes.join(",");
    if (tab.seconds < MIN_SECONDS || key === lastSent) return;
    lastSent = key;
    send({ kind: "time", visit_id: tab.id, seconds: tab.seconds, modes: tab.modes, source: tab.source || "" });
  }

  function tick() {
    if (document.visibilityState !== "visible" || Date.now() - active > IDLE_MS) return;
    tab.seconds += 1;
    save();
    if (tab.seconds % 60 === 0) report();
  }

  ["pointerdown", "pointermove", "keydown", "scroll", "touchstart"].forEach(function (name) {
    window.addEventListener(name, function () { active = Date.now(); }, { capture: true, passive: true });
  });
  setInterval(tick, 1000);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") report();
    else active = Date.now();
  });
  window.addEventListener("pagehide", report);
  save();

  // Chat modes tried in this tab (text, voice, avatar). Sent with the next report.
  window.twinVisit.mode = function (mode) {
    if (!["text", "voice", "avatar"].includes(mode) || tab.modes.includes(mode)) return;
    tab.modes.push(mode);
    save();
  };
})();
