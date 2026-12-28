// Honest visit counts for the public twin site.
// Counted: one visit per browser per day, time on screen per tab, chat modes tried, and coarse
// source, device and country (the country comes from the host, on the server).
// Never sent: names, IP addresses, cookies, chat text, or anything that identifies a person.
// Nothing is sent until a trusted press, move, key, touch or wheel event, and nothing at all
// is sent to an automated browser (navigator.webdriver).
(function () {
  "use strict";

  var DAY_KEY = "twin-visit-day";
  var MINE_KEY = "twin-mine";
  var TAB_KEY = "twin-visit-tab";
  var LOCAL_KEY = "twin-visit-local";
  var IDLE_MS = 5 * 60 * 1000; // no trusted event for this long stops the clock
  var MIN_SECONDS = 3;
  var REPORT_EVERY = 60; // seconds between time reports
  var MODES = ["text", "voice", "avatar"];
  var TRUSTED = ["pointerdown", "pointermove", "keydown", "touchstart", "wheel"];

  function today() {
    return new Date().toISOString().slice(0, 10); // the server counts days in UTC too
  }

  // Source is read once, when the page loads: a ?from=name tag, else the referrer's host.
  function sourceFrom(search, referrer, ownHost) {
    var tag = new URLSearchParams(search).get("from") || "";
    if (/^[a-z0-9-]{1,30}$/i.test(tag)) return tag.toLowerCase();
    try {
      var host = new URL(referrer).hostname;
      return host && host !== ownHost ? host : "";
    } catch (e) {
      return "";
    }
  }

  function readJson(storage, key) {
    try {
      return JSON.parse(storage.getItem(key) || "null");
    } catch (e) {
      return null;
    }
  }

  // env: search, referrer, host, webdriver, storage, session, uuid(), now(), visible(), send(body)
  function createTracker(env) {
    var storage = env.storage;
    var session = env.session;
    var automated = env.webdriver === true;
    var armed = false; // becomes true on the first trusted event
    var lastActive = 0;
    var lastReportKey = "";

    // ?me=1 marks this browser as mine, ?me=0 removes the mark. Read here, once, at page load.
    // Reading the address again later would let an old tab with ?me=1 undo a later ?me=0.
    var me = new URLSearchParams(env.search).get("me");
    try {
      var wasMine = storage.getItem(MINE_KEY) === "1";
      if (me === "1") storage.setItem(MINE_KEY, "1");
      else if (me === "0") storage.removeItem(MINE_KEY);
      // A changed mark sends a fresh daily visit with the new status, not the one already counted today.
      if (wasMine !== (storage.getItem(MINE_KEY) === "1")) storage.removeItem(DAY_KEY);
    } catch (e) {
      // storage blocked: this browser cannot be marked
    }

    var source = sourceFrom(env.search, env.referrer, env.host); // saved at load, not at the first action

    function isMine() {
      try {
        return storage.getItem(MINE_KEY) === "1";
      } catch (e) {
        return false;
      }
    }

    function freshTab() {
      return { id: env.uuid(), seconds: 0, modes: [], source: source, mine: isMine() };
    }

    var saved = readJson(session, TAB_KEY);
    var tab = saved && saved.id && saved.mine === isMine() ? saved : freshTab();

    function save() {
      try {
        session.setItem(TAB_KEY, JSON.stringify(tab));
      } catch (e) {
        // storage blocked: the count still goes out from this page
      }
    }

    // A tab that was open before ?me changed starts a new visit, so its time is not
    // counted under the old status.
    function checkMark() {
      if (tab.mine !== isMine()) {
        tab = freshTab();
        lastReportKey = "";
        save();
      }
    }

    function sendDailyVisit() {
      try {
        if (storage.getItem(DAY_KEY) === today()) return;
        storage.setItem(DAY_KEY, today());
      } catch (e) {
        return; // storage blocked: skip the daily count rather than repeat it
      }
      env.send({ kind: "visit", source: source, mine: isMine() });
    }

    function report() {
      checkMark();
      if (!armed || tab.seconds < MIN_SECONDS) return;
      var key = tab.seconds + ":" + tab.modes.join(",");
      if (key === lastReportKey) return;
      lastReportKey = key;
      env.send({
        kind: "time",
        visit_id: tab.id,
        seconds: tab.seconds,
        modes: tab.modes.slice(),
        source: tab.source,
        mine: tab.mine,
      });
    }

    function tick() {
      if (!armed || automated || !env.visible()) return;
      if (env.now() - lastActive > IDLE_MS) return;
      checkMark();
      tab.seconds += 1;
      save();
      if (tab.seconds % REPORT_EVERY === 0) report();
    }

    function onTrusted(event) {
      if (automated || !event || event.isTrusted !== true) return;
      lastActive = env.now();
      if (armed) return;
      armed = true;
      sendDailyVisit();
    }

    // Chat modes tried in this tab. Recorded only after a real action, sent with the next report.
    function mode(name) {
      if (!armed || automated || MODES.indexOf(name) < 0) return;
      checkMark();
      if (tab.modes.indexOf(name) >= 0) return;
      tab.modes.push(name);
      save();
    }

    save();
    return { onTrusted: onTrusted, tick: tick, report: report, mode: mode };
  }

  var api = { createTracker: createTracker, sourceFrom: sourceFrom };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
    return;
  }

  // Browser wiring.
  window.twinVisit = { mode: function () {} };
  var API = window.API_BASE || "";
  var LOCAL = ["localhost", "127.0.0.1", ""].indexOf(location.hostname) >= 0;
  if (!API) return;
  // On a local run nothing is sent unless the tester opts in with localStorage twin-visit-local=1.
  try {
    if (LOCAL && localStorage.getItem(LOCAL_KEY) !== "1") return;
  } catch (e) {
    return;
  }

  var tracker = createTracker({
    search: location.search,
    referrer: document.referrer,
    host: location.hostname,
    webdriver: navigator.webdriver === true,
    storage: localStorage,
    session: sessionStorage,
    uuid: function () {
      if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
      return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
        var r = (Math.random() * 16) | 0;
        return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
      });
    },
    now: function () {
      return Date.now();
    },
    visible: function () {
      return document.visibilityState === "visible";
    },
    send: function (body) {
      fetch(API + "/visit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        keepalive: true,
      }).catch(function () {});
    },
  });

  TRUSTED.forEach(function (name) {
    window.addEventListener(name, tracker.onTrusted, { capture: true, passive: true });
  });
  setInterval(tracker.tick, 1000);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") tracker.report();
  });
  window.addEventListener("pagehide", tracker.report);
  window.twinVisit = { mode: tracker.mode };
})();
