"""HTML, CSS and JavaScript for the admin page. Served by admin.py at the secret path."""

PAGE_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>Twin admin</title>
  <style>
    :root {
      color-scheme: dark light;
      --bg: #0b0d12; --panel: #141821; --panel2: #1a1f2b; --line: #262d3b;
      --ink: #e6e9f0; --muted: #8a93a6; --accent: #6ea8fe; --accent-ink: #0b0d12;
      --ok: #3ddc97; --warn: #f5b53b; --bad: #ff6b6b;
      --radius: 14px;
    }
    @media (prefers-color-scheme: light) {
      :root {
        --bg: #f4f6fb; --panel: #ffffff; --panel2: #f0f3f9; --line: #e1e6ef;
        --ink: #1b2130; --muted: #66708a; --accent: #2f6fed; --accent-ink: #ffffff;
        --ok: #0f9d62; --warn: #b7791f; --bad: #d64545;
      }
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
      background: radial-gradient(1200px 600px at 10% -10%, rgba(110,168,254,.12), transparent 60%), var(--bg);
      color: var(--ink); min-height: 100vh;
    }
    .hidden { display: none !important; }
    .muted { color: var(--muted); font-size: .9rem; }
    .topbar {
      position: sticky; top: 0; z-index: 5; display: flex; align-items: center; gap: 16px;
      padding: 12px 20px; background: color-mix(in srgb, var(--bg) 85%, transparent);
      backdrop-filter: blur(10px); border-bottom: 1px solid var(--line); flex-wrap: wrap;
    }
    .brand { display: flex; align-items: center; gap: 10px; }
    .logo {
      width: 32px; height: 32px; border-radius: 9px; display: grid; place-items: center; font-weight: 700;
      background: linear-gradient(135deg, var(--accent), #a78bfa); color: var(--accent-ink);
    }
    .brand strong { display: block; line-height: 1.1; }
    .brand .muted { font-size: .78rem; }
    nav.tabs { display: flex; flex-wrap: wrap; gap: 4px; margin-left: 12px; }
    nav.tabs a {
      color: var(--muted); text-decoration: none; padding: 8px 14px; border-radius: 999px; white-space: nowrap;
    }
    nav.tabs a:hover { color: var(--ink); background: var(--panel2); }
    nav.tabs a.active { color: var(--ink); background: var(--panel2); box-shadow: inset 0 0 0 1px var(--line); }
    main { max-width: 1120px; margin: 0 auto; padding: 24px 20px 48px; display: flex; flex-direction: column; gap: 20px; }
    .panel {
      background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 20px;
      box-shadow: 0 1px 0 rgba(255,255,255,.02), 0 8px 30px rgba(0,0,0,.12);
    }
    .panel h2 { font-size: 1.05rem; margin: 0 0 6px; }
    .page-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
    .page-head h1 { font-size: 1.5rem; margin: 0; letter-spacing: -.01em; }
    .page-head p { margin: 4px 0 0; }
    .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .field { display: flex; flex-direction: column; gap: 8px; }
    label { font-size: .9rem; color: var(--muted); }
    input[type=text], input[type=email], input[type=password], input[type=search], input[name=question], input[type=number], textarea, select {
      width: 100%; padding: 11px 12px; font: inherit; color: var(--ink); background: var(--panel2);
      border: 1px solid var(--line); border-radius: 10px; outline: none;
    }
    input:focus, textarea:focus, select:focus { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(110,168,254,.2); }
    select { width: auto; }
    textarea { min-height: 240px; resize: vertical; }
    button {
      font: inherit; padding: 10px 16px; border-radius: 10px; border: 1px solid var(--accent);
      background: var(--accent); color: var(--accent-ink); cursor: pointer; font-weight: 600;
    }
    button:hover { filter: brightness(1.06); }
    button.secondary { background: var(--panel2); color: var(--ink); border-color: var(--line); font-weight: 500; }
    button.ghost { background: transparent; color: var(--muted); border-color: var(--line); font-weight: 500; }
    button.danger { background: transparent; color: var(--bad); border-color: var(--bad); font-weight: 500; }
    button:disabled { opacity: .5; cursor: default; filter: none; }
    .pill {
      font-size: .78rem; padding: 3px 10px; border-radius: 999px; border: 1px solid var(--line);
      color: var(--muted); white-space: nowrap; font-weight: 500;
    }
    .pill.on, .pill.ok { color: var(--ok); border-color: color-mix(in srgb, var(--ok) 45%, transparent); background: color-mix(in srgb, var(--ok) 12%, transparent); }
    .pill.warn { color: var(--warn); border-color: color-mix(in srgb, var(--warn) 45%, transparent); background: color-mix(in srgb, var(--warn) 12%, transparent); }
    .pill.bad { color: var(--bad); border-color: color-mix(in srgb, var(--bad) 45%, transparent); background: color-mix(in srgb, var(--bad) 12%, transparent); }
    .pill.off { color: var(--muted); }
    .status { min-height: 1.3em; margin: 8px 0 0; font-size: .9rem; color: var(--muted); }
    .status.error { color: var(--bad); }
    .status.ok { color: var(--ok); }
    .answer { white-space: pre-wrap; border-left: 3px solid var(--accent); padding: 4px 0 4px 12px; margin-top: 14px; }
    .section-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; margin-top: 14px; }
    .card {
      border: 1px solid var(--line); border-radius: 12px; padding: 16px; background: var(--panel2);
      display: flex; flex-direction: column; gap: 10px; min-width: 0;
    }
    .card-head { display: flex; justify-content: space-between; gap: 8px; align-items: center; flex-wrap: wrap; }
    .card-head strong { font-size: 1rem; }
    .preview { white-space: pre-wrap; overflow: hidden; max-height: 5.5em; color: var(--muted); font-size: .92rem; }
    .card .row { justify-content: space-between; }
    .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; }
    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 20px; }
    .stat { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 16px 18px; }
    .stat-label { color: var(--muted); font-size: .82rem; text-transform: uppercase; letter-spacing: .06em; }
    .stat-value { font-size: 1.7rem; font-weight: 700; margin-top: 4px; letter-spacing: -.02em; }
    .stat-sub { color: var(--muted); font-size: .85rem; margin-top: 2px; }
    .table-wrap { overflow-x: auto; margin: 0 -8px; }
    table { width: 100%; border-collapse: collapse; font-size: .93rem; }
    th {
      text-align: left; font-weight: 600; font-size: .78rem; text-transform: uppercase; letter-spacing: .06em;
      color: var(--muted); padding: 10px 12px; border-bottom: 1px solid var(--line); white-space: nowrap;
    }
    td { padding: 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
    tr.clickable { cursor: pointer; }
    tr.clickable:hover td { background: var(--panel2); }
    td.truncate { max-width: 360px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    td.empty { text-align: center; color: var(--muted); padding: 28px; }
    tr.weak td { color: var(--ink); }
    .bar { height: 8px; border-radius: 999px; background: var(--panel2); overflow: hidden; min-width: 90px; }
    .bar > span { display: block; height: 100%; background: linear-gradient(90deg, var(--accent), var(--ok)); }
    .turns { display: flex; flex-direction: column; gap: 12px; }
    .turn { border-left: 3px solid var(--line); padding: 4px 0 4px 14px; }
    .turn.answered { border-left-color: var(--ok); }
    .turn.unknown { border-left-color: var(--warn); }
    .turn.refused, .turn.error { border-left-color: var(--bad); }
    .turn-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    .turn-q { font-weight: 600; }
    .turn-a { white-space: pre-wrap; color: var(--muted); margin-top: 4px; }
    .chart { display: flex; align-items: flex-end; gap: 8px; height: 200px; padding-top: 12px; overflow-x: auto; }
    .chart-col { flex: 1 0 28px; display: flex; flex-direction: column; justify-content: flex-end; height: 100%; align-items: center; gap: 6px; min-width: 28px; }
    .chart-stack { width: 100%; max-width: 44px; display: flex; flex-direction: column; border-radius: 8px 8px 4px 4px; overflow: hidden; background: var(--panel2); }
    .chart-stack > span { display: block; }
    .chart-day { font-size: .72rem; color: var(--muted); white-space: nowrap; }
    .legend { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 10px; font-size: .88rem; color: var(--muted); }
    .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
    .section-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .confirm { margin-top: 14px; padding: 14px; border: 1px solid var(--bad); border-radius: 10px; }
    .version { border-top: 1px solid var(--line); padding-top: 10px; display: flex; flex-direction: column; gap: 6px; }
    .login { max-width: 420px; margin: 40px auto; }
    .login .lead { margin: 0 0 16px; }
    .toolbar { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
    @media (max-width: 640px) {
      .topbar { padding: 10px 14px; }
      main { padding: 16px 14px 40px; }
      .panel { padding: 16px; }
      .stat-value { font-size: 1.4rem; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <span class="logo">T</span>
      <div><strong>Twin</strong><span class="muted">Admin</span></div>
    </div>
    <nav id="nav" class="tabs hidden" aria-label="Admin sections">
      <a href="#knowledge" data-view="knowledge">Knowledge</a>
      <a href="#visitors" data-view="visitors">Visitors</a>
      <a href="#questions" data-view="questions">Questions</a>
      <a href="#usage" data-view="usage">Usage</a>
      <a href="#numbers" data-view="numbers">Numbers</a>
      <a href="#password" data-view="password">Password</a>
      <a href="#access" data-view="access" id="nav-access" class="hidden">Access</a>
    </nav>
    <button id="logout" class="ghost hidden" type="button" style="margin-left:auto">Log out</button>
  </header>

  <main>
    <section id="login-view" class="panel login hidden">
      <h2>Log in</h2>
      <p class="muted lead">Two steps: your email and password, then a six-digit code emailed to you.</p>
      <form id="login-form" class="field">
        <label for="email">Email</label>
        <input id="email" type="email" autocomplete="username" required>
        <label for="password">Password</label>
        <input id="password" type="password" autocomplete="current-password" required>
        <div class="row">
          <button type="submit">Continue</button>
        </div>
      </form>
      <form id="code-form" class="field hidden">
        <p class="muted">We emailed a 6-digit code to the admin address. It expires in 10 minutes.</p>
        <label for="code">Code from email</label>
        <input id="code" type="text" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required>
        <div class="row">
          <button type="submit">Confirm</button>
          <button type="button" class="secondary" id="code-back">Start again</button>
        </div>
      </form>
      <p id="login-status" class="status error" role="alert"></p>
    </section>

    <div id="editor-view" class="hidden" style="display:flex;flex-direction:column;gap:20px">

      <!-- Knowledge: the bot's sections, a test box, and history -->
      <div id="view-knowledge" class="view">
        <div class="page-head">
          <div><h1>Knowledge</h1><p class="muted">What the bot knows about you. Changes are live as soon as you save.</p></div>
        </div>

        <section class="panel" style="margin-top:20px">
          <h2>Test a question</h2>
          <p class="muted">Ask the bot as a visitor would. Nothing from this box is saved to visitor records.</p>
          <form id="test-form" class="field" style="margin-top:12px">
            <input name="question" type="text" maxlength="1000" placeholder="For example: What did you build at your last job?" required>
            <div class="row"><button type="submit" id="test-button">Ask</button></div>
          </form>
          <div id="test-result" class="answer hidden"></div>
        </section>

        <section class="panel" id="list-panel" style="margin-top:20px">
          <div class="section-head">
            <div>
              <h2>Sections</h2>
              <p class="muted" style="margin:0">Each section is one part of what the bot knows. Hidden sections are kept but not used.</p>
            </div>
            <button id="add" type="button">Add section</button>
          </div>
          <div id="list" class="section-list"></div>
          <p id="list-status" class="status"></p>
        </section>

        <section class="panel hidden" id="form-panel" style="margin-top:20px">
          <h2 id="form-title">New section</h2>
          <form id="section-form" class="field" style="margin-top:12px">
            <label for="f-title">Section name</label>
            <input id="f-title" type="text" maxlength="120" required>
            <label for="f-body">Description (what the bot may say)</label>
            <textarea id="f-body" maxlength="4000" required></textarea>
            <label class="row" style="color:var(--ink)"><input id="f-enabled" type="checkbox" checked style="width:auto"> Use this section in replies</label>
            <div class="row">
              <button type="submit" id="save">Save</button>
              <button type="button" class="secondary" id="cancel">Cancel</button>
              <button type="button" class="secondary hidden" id="history-toggle">Show history</button>
              <button type="button" class="danger hidden" id="delete" style="margin-left:auto">Delete</button>
            </div>
          </form>
          <p id="form-status" class="status"></p>
          <div id="confirm-delete" class="confirm hidden" role="alertdialog" aria-labelledby="confirm-text">
            <p id="confirm-text" style="margin-top:0">Delete this section? Its history is deleted too. This cannot be undone.</p>
            <div class="row">
              <button type="button" class="danger" id="confirm-yes">Yes, delete it</button>
              <button type="button" class="secondary" id="confirm-no">Keep it</button>
            </div>
          </div>
          <div id="history" class="hidden" style="margin-top:14px"></div>
        </section>
      </div>

      <!-- Visitors: each visit, who came, and the conversation -->
      <div id="view-visitors" class="view hidden">
        <div class="page-head">
          <div><h1>Visitors</h1><p class="muted">Every visit, who came, and what they asked. Select a row to read the conversation.</p></div>
        </div>
        <section class="panel" style="margin-top:20px">
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>When</th><th>Visitor</th><th>Hiring for</th><th>Questions</th><th>Last question</th></tr>
              </thead>
              <tbody id="visits-body"></tbody>
            </table>
          </div>
          <div class="row" style="justify-content:space-between;margin-top:14px">
            <button type="button" class="secondary" id="visits-prev">Previous</button>
            <span id="visits-range" class="muted"></span>
            <button type="button" class="secondary" id="visits-next">Next</button>
          </div>
          <p id="visits-status" class="status"></p>
        </section>
      </div>

      <!-- Password: any signed-in admin, optional -->
      <div id="view-password" class="view hidden">
        <div class="page-head">
          <div><h1>Password</h1><p class="muted">Change your password whenever you like. Your current password is needed. The temporary password from your invite email keeps working until you change it.</p></div>
        </div>
        <section class="panel" style="margin-top:20px">
          <form id="change-password-form" class="field">
            <label for="current-password">Current password</label>
            <input id="current-password" type="password" autocomplete="current-password" required>
            <label for="new-password">New password (at least 12 characters)</label>
            <input id="new-password" type="password" autocomplete="new-password" minlength="12" maxlength="200" required>
            <label for="repeat-password">Repeat new password</label>
            <input id="repeat-password" type="password" autocomplete="new-password" minlength="12" maxlength="200" required>
            <div class="row"><button type="submit" id="change-password-button">Change password</button></div>
          </form>
          <p id="password-status" class="status" role="status"></p>
        </section>
      </div>

      <!-- Access: owner only. Invite admins, revoke, restore, delete -->
      <div id="view-access" class="view hidden">
        <div class="page-head">
          <div><h1>Access</h1><p class="muted">Invited admins get a temporary password by email. They can change it on the Password tab whenever they like. Revoked admins cannot log in until restored.</p></div>
        </div>
        <section class="panel" style="margin-top:20px">
          <h2>Invite an admin</h2>
          <form id="invite-form" class="field" style="margin-top:12px">
            <label for="invite-email">Email</label>
            <input id="invite-email" type="email" required>
            <div class="row"><button type="submit" id="invite-button">Send invite</button></div>
          </form>
          <p id="invite-status" class="status" role="status"></p>
        </section>
        <section class="panel" style="margin-top:20px">
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>Email</th><th>Status</th><th>Invite sent</th><th>Password set</th><th>First sign-in</th><th>Last sign-in</th><th></th></tr>
              </thead>
              <tbody id="access-body"></tbody>
            </table>
          </div>
          <p id="access-status" class="status"></p>
        </section>
      </div>

      <!-- Questions: what was answered and what was not, per question -->
      <div id="view-questions" class="view hidden">
        <div class="page-head">
          <div><h1>Questions</h1><p class="muted">How the bot handled each question. "Not answered" means it said UNKNOWN, blocked the question, or hit an error.</p></div>
          <div class="toolbar">
            <label for="questions-days">Period</label>
            <select id="questions-days">
              <option value="7">Last 7 days</option>
              <option value="30" selected>Last 30 days</option>
              <option value="90">Last 90 days</option>
              <option value="365">Last year</option>
            </select>
          </div>
        </div>
        <div id="questions-stats" class="stats" style="margin-top:20px"></div>
        <section class="panel" style="margin-top:20px">
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>Question</th><th>Asked</th><th>Answer rate</th><th>Unknown</th><th>Blocked</th><th>Errors</th><th>Avg time</th></tr>
              </thead>
              <tbody id="questions-body"></tbody>
            </table>
          </div>
          <p id="questions-status" class="status"></p>
        </section>
      </div>

      <!-- Usage: requests and tokens per provider, from this app's own log -->
      <div id="view-usage" class="view hidden">
        <div class="page-head">
          <div><h1>Usage</h1><p class="muted">Requests and tokens sent to Groq and Gemini, counted from this app's log.</p></div>
          <div class="toolbar">
            <label for="usage-days">Period</label>
            <select id="usage-days">
              <option value="7">Last 7 days</option>
              <option value="30" selected>Last 30 days</option>
              <option value="90">Last 90 days</option>
              <option value="365">Last year</option>
            </select>
          </div>
        </div>
        <div id="usage-stats" class="stats" style="margin-top:20px"></div>
        <section class="panel" style="margin-top:20px">
          <h2>Requests per day</h2>
          <div id="usage-chart" class="chart"></div>
          <div id="usage-legend" class="legend"></div>
        </section>
        <section class="panel" style="margin-top:20px">
          <h2>By provider</h2>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>Provider</th><th>Requests</th><th>Tokens</th><th>Errors</th><th>Used as fallback</th><th>Share</th></tr>
              </thead>
              <tbody id="usage-body"></tbody>
            </table>
          </div>
          <p class="muted" style="margin-top:14px">Your provider quotas and billing are only shown in the Groq and Google AI Studio dashboards. This page shows what this app sent.</p>
          <p id="usage-status" class="status"></p>
        </section>
      </div>

      <!-- Numbers: visits to the public site. Visitors and my own visits are listed separately. -->
      <div id="view-numbers" class="view hidden">
        <div class="page-head">
          <div><h1>Numbers</h1><p class="muted">Visits to the public site. Each browser counts once a day. Your own visits are kept apart and never add to the visitor figures.</p></div>
          <div class="toolbar" role="group" aria-label="Which visits to show">
            <button id="numbers-visitors" type="button" aria-pressed="true">Visitors</button>
            <button id="numbers-mine" type="button" class="ghost" aria-pressed="false">Mine</button>
          </div>
        </div>
        <div id="numbers-stats" class="stats" style="margin-top:20px"></div>
        <div class="grid-2" style="margin-top:20px">
          <section class="panel">
            <h2>Sources</h2>
            <div class="table-wrap"><table><thead><tr><th>Source</th><th>Visits</th></tr></thead><tbody id="numbers-sources-body"></tbody></table></div>
          </section>
          <section class="panel">
            <h2>Devices</h2>
            <div class="table-wrap"><table><thead><tr><th>Device</th><th>Visits</th></tr></thead><tbody id="numbers-devices-body"></tbody></table></div>
          </section>
          <section class="panel">
            <h2>Countries</h2>
            <div class="table-wrap"><table><thead><tr><th>Country</th><th>Visits</th></tr></thead><tbody id="numbers-countries-body"></tbody></table></div>
          </section>
          <section class="panel">
            <h2>Chat modes tried</h2>
            <div class="table-wrap"><table><thead><tr><th>Mode</th><th>Tabs</th></tr></thead><tbody id="numbers-modes-body"></tbody></table></div>
          </section>
        </div>
        <p id="numbers-status" class="status"></p>
      </div>
    </div>
  </main>
  <script src="app.js"></script>
</body>
</html>
"""

PAGE_JS = r"""(function () {
  "use strict";

  var VIEWS = ["knowledge", "visitors", "questions", "usage", "numbers", "password", "access"];
  var VISIT_LIMIT = 25;
  var PROVIDER_COLORS = ["#6ea8fe", "#f5b53b", "#3ddc97", "#c084fc", "#ff8a8a"];
  var OUTCOMES = {
    answered: ["Answered", "ok"],
    unknown: ["Did not know", "warn"],
    refused: ["Blocked", "bad"],
    error: ["Error", "bad"]
  };

  var sections = [];
  var editingId = null;
  var historyOpen = false;
  var visitOffset = 0;
  var isOwner = false;
  var admins = [];

  function $(id) { return document.getElementById(id); }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function setStatus(node, text, kind) {
    node.textContent = text || "";
    node.className = "status" + (kind ? " " + kind : "");
  }

  function errorText(data, fallback) {
    if (data && typeof data.detail === "string") return data.detail;
    if (data && Array.isArray(data.detail) && data.detail[0] && data.detail[0].msg) return "Check the form: " + data.detail[0].msg;
    return fallback;
  }

  function call(method, path, body) {
    var options = { method: method, credentials: "same-origin", headers: {} };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(path, options).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) {
          var err = new Error(errorText(data, "Something went wrong (" + res.status + ")."));
          err.status = res.status;
          throw err;
        }
        return data;
      });
    });
  }

  // Returns true (and shows the login) when the session has expired.
  function expired(err) {
    if (err && err.status === 401) { showLogin(); return true; }
    return false;
  }

  function fmtNum(n) { return (n || 0).toLocaleString(); }
  function fmtMs(ms) { return ms === null || ms === undefined ? "-" : (ms / 1000).toFixed(2) + " s"; }
  function fmtDate(s) { return new Date(s).toLocaleString(); }
  function pct(part, whole) { return whole ? Math.round((100 * part) / whole) : 0; }

  function outcomePill(outcome) {
    var o = OUTCOMES[outcome] || [outcome, ""];
    return el("span", "pill " + o[1], o[0]);
  }

  function setCards(id, items) {
    var box = $(id);
    box.textContent = "";
    items.forEach(function (item) {
      var card = el("div", "stat");
      card.appendChild(el("div", "stat-label", item[0]));
      card.appendChild(el("div", "stat-value", item[1]));
      card.appendChild(el("div", "stat-sub", item[2]));
      box.appendChild(card);
    });
  }

  // ----- navigation -----

  function currentView() {
    var name = window.location.hash.replace("#", "");
    return VIEWS.indexOf(name) >= 0 ? name : "knowledge";
  }

  function showView() {
    var active = currentView();
    if (active === "access" && !isOwner) {
      window.location.hash = "knowledge";
      return;
    }
    VIEWS.forEach(function (name) {
      $("view-" + name).classList.toggle("hidden", name !== active);
    });
    document.querySelectorAll("nav.tabs a").forEach(function (link) {
      link.classList.toggle("active", link.getAttribute("data-view") === active);
    });
    if (active === "visitors") loadVisits();
    if (active === "questions") loadQuestions();
    if (active === "usage") loadUsage();
    if (active === "numbers") loadNumbers();
    if (active === "access") loadAccess();
  }

  function showLogin() {
    isOwner = false;
    $("editor-view").classList.add("hidden");
    $("logout").classList.add("hidden");
    $("nav").classList.add("hidden");
    $("login-view").classList.remove("hidden");
    showPasswordStep();
  }

  function showEditor() {
    $("login-view").classList.add("hidden");
    $("editor-view").classList.remove("hidden");
    $("logout").classList.remove("hidden");
    $("nav").classList.remove("hidden");
    $("nav-access").classList.toggle("hidden", !isOwner);
    showView();
    loadSections();
  }

  // Reads who is signed in (and whether they are the owner), then opens the editor.
  function openEditor() {
    return call("GET", "api/me").then(function (me) {
      isOwner = !!me.owner;
      showEditor();
    });
  }

  // ----- knowledge -----

  function loadSections() {
    setStatus($("list-status"), "Loading...");
    return call("GET", "api/sections").then(function (data) {
      sections = data.sections;
      renderList();
      setStatus($("list-status"), "");
    }).catch(function (err) {
      if (!expired(err)) setStatus($("list-status"), err.message, "error");
    });
  }

  function preview(text) {
    var clean = text.replace(/\s+/g, " ").trim();
    return clean.length > 220 ? clean.slice(0, 220) + "..." : clean;
  }

  function renderList() {
    var list = $("list");
    list.textContent = "";
    if (!sections.length) {
      list.appendChild(el("p", "muted", "No sections yet. Add one to get started."));
      return;
    }
    sections.forEach(function (s) {
      var card = el("div", "card");
      var head = el("div", "card-head");
      head.appendChild(el("strong", null, s.title));
      head.appendChild(el("span", "pill " + (s.enabled ? "on" : "off"), s.enabled ? "In use" : "Hidden"));

      var body = el("div", "preview", preview(s.body));

      var foot = el("div", "row");
      foot.appendChild(el("span", "muted", "Updated " + fmtDate(s.updated_at)));
      var edit = el("button", "secondary", "Edit");
      edit.type = "button";
      edit.addEventListener("click", function () { openForm(s.id); });
      foot.appendChild(edit);

      card.appendChild(head);
      card.appendChild(body);
      card.appendChild(foot);
      list.appendChild(card);
    });
  }

  function openForm(id) {
    var section = id ? sections.find(function (s) { return s.id === id; }) : null;
    editingId = section ? section.id : null;
    historyOpen = false;
    $("form-title").textContent = section ? "Edit section" : "New section";
    $("f-title").value = section ? section.title : "";
    $("f-body").value = section ? section.body : "";
    $("f-enabled").checked = section ? section.enabled : true;
    $("delete").classList.toggle("hidden", !section);
    $("confirm-delete").classList.add("hidden");
    $("history-toggle").classList.toggle("hidden", !section);
    $("history").classList.add("hidden");
    $("history").textContent = "";
    $("history-toggle").textContent = "Show history";
    setStatus($("form-status"), "");
    $("form-panel").classList.remove("hidden");
    $("form-panel").scrollIntoView({ behavior: "smooth", block: "start" });
    $("f-title").focus();
  }

  function closeForm() {
    editingId = null;
    $("form-panel").classList.add("hidden");
  }

  function saveForm(event) {
    event.preventDefault();
    var payload = {
      title: $("f-title").value.trim(),
      body: $("f-body").value.trim(),
      enabled: $("f-enabled").checked
    };
    var request = editingId
      ? call("PUT", "api/sections/" + editingId, payload)
      : call("POST", "api/sections", payload);
    $("save").disabled = true;
    setStatus($("form-status"), "Saving...");
    request.then(function () {
      setStatus($("list-status"), "Saved. The bot uses this now.", "ok");
      closeForm();
      return loadSections();
    }).catch(function (err) {
      if (!expired(err)) setStatus($("form-status"), err.message, "error");
    }).then(function () { $("save").disabled = false; });
  }

  function askDelete() {
    if (!editingId) return;
    $("confirm-delete").classList.remove("hidden");
    $("confirm-yes").focus();
  }

  function deleteSection() {
    if (!editingId) return;
    $("confirm-delete").classList.add("hidden");
    call("DELETE", "api/sections/" + editingId).then(function () {
      closeForm();
      setStatus($("list-status"), "Section deleted.", "ok");
      return loadSections();
    }).catch(function (err) {
      if (!expired(err)) setStatus($("form-status"), err.message, "error");
    });
  }

  function toggleHistory() {
    if (!editingId) return;
    historyOpen = !historyOpen;
    $("history-toggle").textContent = historyOpen ? "Hide history" : "Show history";
    $("history").classList.toggle("hidden", !historyOpen);
    if (historyOpen) loadHistory();
  }

  function loadHistory() {
    var box = $("history");
    box.textContent = "Loading...";
    call("GET", "api/sections/" + editingId + "/history").then(function (data) {
      box.textContent = "";
      if (!data.versions.length) {
        box.appendChild(el("p", "muted", "No earlier versions yet."));
        return;
      }
      data.versions.forEach(function (v) {
        var row = el("div", "version");
        row.appendChild(el("span", "muted", fmtDate(v.saved_at) + " - " + v.title));
        row.appendChild(el("div", "preview", preview(v.body)));
        var restore = el("button", "secondary", "Restore this version");
        restore.type = "button";
        restore.addEventListener("click", function () { restoreVersion(v.id); });
        row.appendChild(restore);
        box.appendChild(row);
      });
    }).catch(function (err) {
      if (!expired(err)) box.textContent = err.message;
    });
  }

  function restoreVersion(historyId) {
    if (!window.confirm("Restore this version? The current text is kept in history.")) return;
    call("POST", "api/sections/" + editingId + "/restore/" + historyId).then(function () {
      closeForm();
      setStatus($("list-status"), "Version restored. The bot uses it now.", "ok");
      return loadSections();
    }).catch(function (err) {
      if (!expired(err)) setStatus($("form-status"), err.message, "error");
    });
  }

  function runTest(event) {
    event.preventDefault();
    var question = event.target.question.value.trim();
    if (!question) return;
    var button = $("test-button");
    var result = $("test-result");
    button.disabled = true;
    result.classList.remove("hidden");
    result.textContent = "Thinking...";
    call("POST", "api/test", { question: question }).then(function (data) {
      var labels = { answered: "Answer", unknown: "Does not know", refused: "Blocked", error: "Error" };
      result.textContent = (labels[data.outcome] || data.outcome) + (data.provider ? " (" + data.provider + ")" : "") + "\n\n" + data.reply;
    }).catch(function (err) {
      if (!expired(err)) result.textContent = err.message;
    }).then(function () { button.disabled = false; });
  }

  // ----- visitors -----

  function cell(text, cls) { return el("td", cls || null, text); }

  function visitorCell(s) {
    var td = el("td");
    if (!s.name) {
      td.appendChild(el("span", "muted", "Anonymous visitor"));
      return td;
    }
    td.appendChild(el("strong", null, s.name));
    var where = [s.company, s.role].filter(Boolean).join(" · ");
    if (where) td.appendChild(el("div", "muted", where));
    if (s.email) {
      var mail = el("a", null, s.email);
      mail.href = "mailto:" + s.email;
      td.appendChild(mail);
    }
    if (s.linkedin_url && /^https:\/\//.test(s.linkedin_url)) {
      td.appendChild(el("div"));
      var li = el("a", null, "LinkedIn");
      li.href = s.linkedin_url;
      li.target = "_blank";
      li.rel = "noopener noreferrer";
      td.appendChild(li);
    }
    return td;
  }

  function loadVisits() {
    setStatus($("visits-status"), "Loading...");
    return call("GET", "api/visitors?limit=" + VISIT_LIMIT + "&offset=" + visitOffset).then(function (data) {
      renderVisits(data);
      setStatus($("visits-status"), "");
    }).catch(function (err) {
      if (!expired(err)) setStatus($("visits-status"), err.message, "error");
    });
  }

  function renderVisits(data) {
    var body = $("visits-body");
    body.textContent = "";
    var last = Math.min(visitOffset + VISIT_LIMIT, data.total);
    $("visits-range").textContent = data.total
      ? (visitOffset + 1) + " to " + last + " of " + fmtNum(data.total)
      : "No visits yet";
    $("visits-prev").disabled = visitOffset === 0;
    $("visits-next").disabled = visitOffset + VISIT_LIMIT >= data.total;

    if (!data.sessions.length) {
      var empty = el("td", "empty", "Nothing here yet. Visits appear once someone chats with the bot.");
      empty.colSpan = 5;
      var row = el("tr");
      row.appendChild(empty);
      body.appendChild(row);
      return;
    }
    data.sessions.forEach(function (s) {
      var tr = el("tr", "clickable");
      tr.appendChild(cell(fmtDate(s.started_at)));
      tr.appendChild(visitorCell(s));
      tr.appendChild(cell(s.hiring_for || "-"));
      tr.appendChild(cell(String(s.message_count)));
      tr.appendChild(cell(s.last_question || "-", "truncate"));
      tr.addEventListener("click", function () { toggleVisit(s.id, tr); });
      body.appendChild(tr);
    });
  }

  // Reasons are stored as too_long, leaked_rules, unlisted_link:<host> or unlisted_email.
  function refusalLabel(reason) {
    if (reason === "too_long") return "too long";
    if (reason === "leaked_rules") return "leaked rules";
    if (reason === "unlisted_email") return "unlisted email";
    if (reason.indexOf("unlisted_link") === 0) {
      var host = reason.split(":")[1];
      return host ? "link to " + host : "unlisted link";
    }
    return reason;
  }

  function toggleVisit(id, row) {
    var next = row.nextElementSibling;
    if (next && next.getAttribute("data-detail") === id) {
      next.remove();
      return;
    }
    var detail = el("tr");
    detail.setAttribute("data-detail", id);
    var td = el("td");
    td.colSpan = 5;
    td.appendChild(el("p", "muted", "Loading the conversation..."));
    detail.appendChild(td);
    row.parentNode.insertBefore(detail, row.nextSibling);

    call("GET", "api/visitors/" + id + "/messages").then(function (data) {
      td.textContent = "";
      if (!data.messages.length) {
        td.appendChild(el("p", "muted", "No messages in this visit."));
        return;
      }
      var turns = el("div", "turns");
      data.messages.forEach(function (m) {
        var turn = el("div", "turn " + m.outcome);
        var head = el("div", "turn-head");
        head.appendChild(el("span", "muted", fmtDate(m.created_at)));
        head.appendChild(outcomePill(m.outcome));
        if (m.error_type && m.error_type.indexOf("unsafe:") === 0) {
          head.appendChild(el("span", "pill bad", "Reason: " + refusalLabel(m.error_type.slice(7))));
        }
        if (m.provider) head.appendChild(el("span", "pill off", m.provider + (m.fallback_used ? " (fallback)" : "")));
        if (m.total_ms !== null && m.total_ms !== undefined) head.appendChild(el("span", "muted", fmtMs(m.total_ms)));
        turn.appendChild(head);
        turn.appendChild(el("div", "turn-q", m.question));
        turn.appendChild(el("div", "turn-a", m.reply || ""));
        turns.appendChild(turn);
      });
      td.appendChild(turns);
    }).catch(function (err) {
      if (expired(err)) return;
      td.textContent = "";
      td.appendChild(el("p", "status error", err.message));
    });
  }

  // ----- questions -----

  function loadQuestions() {
    setStatus($("questions-status"), "Loading...");
    return call("GET", "api/metrics?days=" + $("questions-days").value).then(function (data) {
      renderQuestions(data);
      setStatus($("questions-status"), "");
    }).catch(function (err) {
      if (!expired(err)) setStatus($("questions-status"), err.message, "error");
    });
  }

  function renderQuestions(data) {
    var t = data.totals;
    var notAnswered = t.unknown + t.refused + t.errors;
    setCards("questions-stats", [
      ["Questions asked", fmtNum(t.questions), "in the last " + data.days + " days"],
      ["Answered", pct(t.answered, t.questions) + "%", fmtNum(t.answered) + " answered"],
      ["Not answered", fmtNum(notAnswered), fmtNum(t.unknown) + " unknown, " + fmtNum(t.refused) + " blocked, " + fmtNum(t.errors) + " errors"],
      ["Avg response, answered", fmtMs(t.answered_avg_ms), "median " + fmtMs(t.answered_median_ms) + ", answered questions only"],
      ["First words, answered", fmtMs(t.answered_first_byte_ms), "time until the first part of the reply left the server"],
      ["Unresolved unknowns", fmtNum(t.open_unknown_questions), "questions the bot could not answer"]
    ]);

    var body = $("questions-body");
    body.textContent = "";
    if (!data.questions.length) {
      var empty = el("td", "empty", "No questions in this period yet.");
      empty.colSpan = 7;
      var row = el("tr");
      row.appendChild(empty);
      body.appendChild(row);
      return;
    }
    data.questions.forEach(function (q) {
      var rate = pct(q.answered, q.asked);
      var tr = el("tr", rate < 50 ? "weak" : null);
      tr.appendChild(cell(q.question, "truncate"));
      tr.appendChild(cell(fmtNum(q.asked)));
      var rateCell = el("td");
      rateCell.appendChild(el("div", "muted", rate + "%"));
      var bar = el("div", "bar");
      var fill = el("span");
      fill.style.width = rate + "%";
      bar.appendChild(fill);
      rateCell.appendChild(bar);
      tr.appendChild(rateCell);
      tr.appendChild(cell(fmtNum(q.unknown)));
      tr.appendChild(cell(fmtNum(q.refused)));
      tr.appendChild(cell(fmtNum(q.errors)));
      tr.appendChild(cell(fmtMs(q.avg_ms)));
      body.appendChild(tr);
    });
  }

  // ----- numbers -----
  var numbersData = null;
  var numbersGroup = "visitors";

  function loadNumbers() {
    setStatus($("numbers-status"), "Loading...");
    return call("GET", "api/visits").then(function (data) {
      numbersData = data;
      renderNumbers();
      setStatus($("numbers-status"), "");
    }).catch(function (err) {
      if (!expired(err)) setStatus($("numbers-status"), err.message, "error");
    });
  }

  function fmtDuration(seconds) {
    var m = Math.floor(seconds / 60);
    var s = seconds % 60;
    return m + "m " + (s < 10 ? "0" : "") + s + "s";
  }

  function renderNumbers() {
    var d = numbersData[numbersGroup];
    var mine = numbersGroup === "mine";
    setCards("numbers-stats", [
      ["Total", fmtNum(d.total), mine ? "my own visits" : "one per browser per day"],
      ["Today", fmtNum(d.today), "UTC day"],
      ["Last 7 days", fmtNum(d.last_7_days), ""],
      ["Average time", d.timed ? fmtDuration(d.average_seconds) : "no data", d.timed ? fmtNum(d.timed) + (d.timed === 1 ? " tab" : " tabs") + " with time" : ""]
    ]);
    fillNumbers("numbers-sources-body", d.sources);
    fillNumbers("numbers-devices-body", d.devices);
    fillNumbers("numbers-countries-body", d.countries);
    fillNumbers("numbers-modes-body", d.modes);
  }

  function fillNumbers(id, rows) {
    var body = $(id);
    body.textContent = "";
    if (!rows.length) {
      var tr0 = el("tr");
      var empty = el("td", "empty", "Nothing yet.");
      empty.colSpan = 2;
      tr0.appendChild(empty);
      body.appendChild(tr0);
      return;
    }
    rows.forEach(function (r) {
      var tr = el("tr");
      tr.appendChild(el("td", null, r.name));
      tr.appendChild(el("td", null, fmtNum(r.count)));
      body.appendChild(tr);
    });
  }

  function setNumbersGroup(group) {
    numbersGroup = group;
    $("numbers-visitors").setAttribute("aria-pressed", String(group === "visitors"));
    $("numbers-mine").setAttribute("aria-pressed", String(group === "mine"));
    $("numbers-visitors").className = group === "visitors" ? "" : "ghost";
    $("numbers-mine").className = group === "mine" ? "" : "ghost";
    if (numbersData) renderNumbers();
  }

  // ----- usage -----

  function loadUsage() {
    setStatus($("usage-status"), "Loading...");
    return call("GET", "api/usage?days=" + $("usage-days").value).then(function (data) {
      renderUsage(data);
      setStatus($("usage-status"), "");
    }).catch(function (err) {
      if (!expired(err)) setStatus($("usage-status"), err.message, "error");
    });
  }

  function renderUsage(data) {
    var providers = data.by_provider.map(function (p) { return p.provider; });
    var colorOf = {};
    providers.forEach(function (name, i) { colorOf[name] = PROVIDER_COLORS[i % PROVIDER_COLORS.length]; });

    var sum = function (key) {
      return data.by_provider.reduce(function (acc, p) { return acc + p[key]; }, 0);
    };
    var fallbacks = sum("fallbacks");
    var requests = sum("requests");
    setCards("usage-stats", [
      ["Requests", fmtNum(requests), "in the last " + data.days + " days"],
      ["Tokens", fmtNum(sum("tokens")), "prompt plus completion"],
      ["Errors", fmtNum(sum("errors")), pct(sum("errors"), requests) + "% of requests"],
      ["Fallback answers", fmtNum(fallbacks), pct(fallbacks, requests) + "% answered after the primary model failed"]
    ]);

    // Requests per day, one column per day, stacked by provider.
    var days = {};
    data.daily.forEach(function (row) {
      var day = days[row.day] || (days[row.day] = { total: 0, parts: {} });
      day.total += row.requests;
      day.parts[row.provider] = (day.parts[row.provider] || 0) + row.requests;
    });
    var dayNames = Object.keys(days).sort();
    var max = dayNames.reduce(function (m, d) { return Math.max(m, days[d].total); }, 0);
    var chart = $("usage-chart");
    chart.textContent = "";
    if (!dayNames.length) {
      chart.appendChild(el("p", "muted", "No requests in this period yet."));
    }
    dayNames.forEach(function (name) {
      var day = days[name];
      var col = el("div", "chart-col");
      col.title = name + ": " + fmtNum(day.total) + " requests";
      var stack = el("div", "chart-stack");
      stack.style.height = (max ? Math.max(4, (100 * day.total) / max) : 0) + "%";
      providers.forEach(function (provider) {
        var count = day.parts[provider] || 0;
        if (!count) return;
        var seg = el("span");
        seg.style.background = colorOf[provider];
        seg.style.flexGrow = String(count);
        seg.style.minHeight = "3px";
        stack.appendChild(seg);
      });
      col.appendChild(stack);
      col.appendChild(el("span", "chart-day", name.slice(5)));
      chart.appendChild(col);
    });

    var legend = $("usage-legend");
    legend.textContent = "";
    providers.forEach(function (provider) {
      var item = el("span");
      var dot = el("i");
      dot.style.background = colorOf[provider];
      item.appendChild(dot);
      item.appendChild(document.createTextNode(provider));
      legend.appendChild(item);
    });

    var body = $("usage-body");
    body.textContent = "";
    if (!data.by_provider.length) {
      var empty = el("td", "empty", "Nothing sent in this period yet.");
      empty.colSpan = 6;
      var row = el("tr");
      row.appendChild(empty);
      body.appendChild(row);
      return;
    }
    data.by_provider.forEach(function (p) {
      var tr = el("tr");
      var name = el("td");
      var dot = el("i");
      dot.style.display = "inline-block";
      dot.style.width = "10px";
      dot.style.height = "10px";
      dot.style.borderRadius = "3px";
      dot.style.marginRight = "8px";
      dot.style.background = colorOf[p.provider];
      name.appendChild(dot);
      name.appendChild(document.createTextNode(p.provider));
      tr.appendChild(name);
      tr.appendChild(cell(fmtNum(p.requests)));
      tr.appendChild(cell(fmtNum(p.tokens)));
      tr.appendChild(cell(fmtNum(p.errors)));
      tr.appendChild(cell(fmtNum(p.fallbacks)));
      tr.appendChild(cell(pct(p.requests, requests) + "%"));
      body.appendChild(tr);
    });
  }

  // ----- login -----

  function showCodeStep() {
    $("login-form").classList.add("hidden");
    $("code-form").classList.remove("hidden");
    $("code").value = "";
    $("code").focus();
  }

  function showPasswordStep() {
    $("code-form").classList.add("hidden");
    $("login-form").classList.remove("hidden");
    $("email").focus();
  }

  function login(event) {
    event.preventDefault();
    var status = $("login-status");
    setStatus(status, "Checking...");
    call("POST", "api/login", { email: $("email").value.trim(), password: $("password").value }).then(function () {
      $("password").value = "";
      setStatus(status, "Code sent to your email.", "ok");
      showCodeStep();
    }).catch(function (err) {
      setStatus(status, err.message, "error");
    });
  }

  function changePassword(event) {
    event.preventDefault();
    var status = $("password-status");
    if ($("new-password").value !== $("repeat-password").value) {
      setStatus(status, "The two new passwords do not match.", "error");
      return;
    }
    setStatus(status, "Saving...");
    $("change-password-button").disabled = true;
    call("POST", "api/password", {
      current_password: $("current-password").value,
      new_password: $("new-password").value
    }).then(function () {
      $("current-password").value = "";
      $("new-password").value = "";
      $("repeat-password").value = "";
      setStatus(status, "Password changed. Use the new one the next time you sign in.", "ok");
    }).catch(function (err) {
      if (!expired(err)) setStatus(status, err.message, "error");
    }).then(function () { $("change-password-button").disabled = false; });
  }

  function confirmCode(event) {
    event.preventDefault();
    var status = $("login-status");
    setStatus(status, "Checking...");
    call("POST", "api/login/code", { code: $("code").value.trim() }).then(function () {
      setStatus(status, "");
      return openEditor();
    }).catch(function (err) {
      setStatus(status, err.message, "error");
      if (err.status === 401 && /expired|Log in/.test(err.message)) showPasswordStep();
    });
  }

  function logout() {
    call("POST", "api/logout").catch(function () {}).then(function () {
      sections = [];
      closeForm();
      showLogin();
    });
  }

  // ----- access (owner only) -----

  function loadAccess() {
    setStatus($("access-status"), "Loading...");
    return call("GET", "api/access").then(function (data) {
      admins = data.admins;
      renderAccess();
      setStatus($("access-status"), "");
    }).catch(function (err) {
      if (!expired(err)) setStatus($("access-status"), err.message, "error");
    });
  }

  function accessState(a) {
    if (a.revoked) return ["Revoked", "bad"];
    if (!a.has_password) return ["Waiting for password", "warn"];
    return ["Active", "ok"];
  }

  function dateOrDash(s) { return s ? fmtDate(s) : "-"; }

  function changeAccess(path, email, doneText) {
    setStatus($("access-status"), "Saving...");
    call("POST", "api/access/" + path, { email: email }).then(function () {
      setStatus($("access-status"), doneText, "ok");
      return loadAccess();
    }).catch(function (err) {
      if (!expired(err)) setStatus($("access-status"), err.message, "error");
    });
  }

  function accessActions(a) {
    var holder = el("td");
    var actions = el("div", "row");
    if (a.revoked) {
      var restore = el("button", "secondary", "Restore");
      restore.addEventListener("click", function () { changeAccess("restore", a.email, "Access restored for " + a.email + "."); });
      actions.appendChild(restore);
    } else {
      var revoke = el("button", "secondary", "Revoke");
      revoke.addEventListener("click", function () { changeAccess("revoke", a.email, "Access revoked for " + a.email + "."); });
      actions.appendChild(revoke);
    }
    var remove = el("button", "danger", "Delete");
    remove.addEventListener("click", function () {
      if (window.confirm("Delete " + a.email + "? They will no longer be able to log in. The record is kept.")) {
        changeAccess("delete", a.email, "Deleted " + a.email + ".");
      }
    });
    actions.appendChild(remove);
    holder.appendChild(actions);
    return holder;
  }

  function renderAccess() {
    var body = $("access-body");
    body.textContent = "";
    if (!admins.length) {
      var empty = el("tr");
      empty.appendChild(el("td", "muted", "No other admins yet. Invite someone above."));
      body.appendChild(empty);
      return;
    }
    admins.forEach(function (a) {
      var tr = el("tr");
      tr.appendChild(cell(a.email));
      var state = accessState(a);
      var stateCell = el("td");
      stateCell.appendChild(el("span", "pill " + state[1], state[0]));
      tr.appendChild(stateCell);
      tr.appendChild(cell(dateOrDash(a.invited_at)));
      tr.appendChild(cell(dateOrDash(a.password_set_at)));
      tr.appendChild(cell(dateOrDash(a.first_login_at)));
      tr.appendChild(cell(dateOrDash(a.last_login_at)));
      tr.appendChild(accessActions(a));
      body.appendChild(tr);
    });
  }

  function inviteAdmin(event) {
    event.preventDefault();
    var status = $("invite-status");
    var email = $("invite-email").value.trim().toLowerCase();
    var already = admins.some(function (a) { return a.email === email; });
    if (already) {
      setStatus(status, email + " is already an admin.", "error");
      return;
    }
    setStatus(status, "Sending invite...");
    $("invite-button").disabled = true;
    call("POST", "api/access", { email: email }).then(function () {
      $("invite-email").value = "";
      setStatus(status, "Invite sent to " + email + ".", "ok");
      return loadAccess();
    }).catch(function (err) {
      if (!expired(err)) setStatus(status, err.message, "error");
    }).then(function () { $("invite-button").disabled = false; });
  }

  // ----- wiring -----

  $("login-form").addEventListener("submit", login);
  $("code-form").addEventListener("submit", confirmCode);
  $("code-back").addEventListener("click", function () { setStatus($("login-status"), ""); showPasswordStep(); });
  $("change-password-form").addEventListener("submit", changePassword);
  $("invite-form").addEventListener("submit", inviteAdmin);
  $("logout").addEventListener("click", logout);
  $("add").addEventListener("click", function () { openForm(null); });
  $("cancel").addEventListener("click", closeForm);
  $("section-form").addEventListener("submit", saveForm);
  $("delete").addEventListener("click", askDelete);
  $("confirm-yes").addEventListener("click", deleteSection);
  $("confirm-no").addEventListener("click", function () {
    $("confirm-delete").classList.add("hidden");
    $("delete").focus();
  });
  $("history-toggle").addEventListener("click", toggleHistory);
  $("test-form").addEventListener("submit", runTest);
  $("visits-prev").addEventListener("click", function () { visitOffset = Math.max(0, visitOffset - VISIT_LIMIT); loadVisits(); });
  $("visits-next").addEventListener("click", function () { visitOffset += VISIT_LIMIT; loadVisits(); });
  $("questions-days").addEventListener("change", loadQuestions);
  $("usage-days").addEventListener("change", loadUsage);
  $("numbers-visitors").addEventListener("click", function () { setNumbersGroup("visitors"); });
  $("numbers-mine").addEventListener("click", function () { setNumbersGroup("mine"); });
  window.addEventListener("hashchange", function () {
    if (!$("editor-view").classList.contains("hidden")) showView();
  });

  openEditor().catch(showLogin);
})();
"""
