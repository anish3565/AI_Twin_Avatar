"""HTML and JavaScript for the admin page. Served by admin.py at the secret path."""

PAGE_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>Knowledge admin</title>
  <style>
    :root { --ink: #111; --muted: #666; --line: #ccc; --panel: #fff; --bg: #f5f5f5; --accent: #111; --warn: #a00; --ok: #0a6; }
    @media (prefers-color-scheme: dark) {
      :root { --ink: #eee; --muted: #aaa; --line: #444; --panel: #1b1b1d; --bg: #111; --accent: #eee; --warn: #f66; --ok: #5d9; }
    }
    * { box-sizing: border-box; }
    body { margin: 0; font: 16px/1.45 system-ui, sans-serif; background: var(--bg); color: var(--ink); }
    main { max-width: 760px; margin: 0 auto; padding: 16px; display: flex; flex-direction: column; gap: 16px; }
    header { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    h1 { font-size: 1.25rem; margin: 0; }
    h2 { font-size: 1.05rem; margin: 0 0 8px; }
    .panel { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 16px; }
    .muted { color: var(--muted); font-size: 0.9rem; }
    .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    input[type=text], input[type=password], textarea, input[name=question] {
      width: 100%; padding: 10px; font: inherit; color: var(--ink); background: var(--panel);
      border: 1px solid var(--line); border-radius: 6px;
    }
    textarea { min-height: 220px; resize: vertical; }
    button { font: inherit; padding: 10px 14px; border-radius: 6px; border: 1px solid var(--accent); background: var(--accent); color: var(--bg); cursor: pointer; }
    button.secondary { background: transparent; color: var(--ink); border-color: var(--line); }
    button.danger { background: transparent; color: var(--warn); border-color: var(--warn); }
    button:disabled { opacity: 0.5; cursor: default; }
    .card { border: 1px solid var(--line); border-radius: 8px; padding: 12px; display: flex; flex-direction: column; gap: 6px; }
    .card-head { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; flex-wrap: wrap; }
    .pill { font-size: 0.8rem; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--line); }
    .pill.on { color: var(--ok); border-color: var(--ok); }
    .pill.off { color: var(--muted); }
    .preview { white-space: pre-wrap; overflow: hidden; max-height: 4.5em; color: var(--muted); font-size: 0.92rem; }
    .list { display: flex; flex-direction: column; gap: 10px; }
    .hidden { display: none !important; }
    .confirm { margin-top: 12px; padding: 12px; border: 1px solid var(--warn); border-radius: 6px; }
    .field { display: flex; flex-direction: column; gap: 6px; }
    .answer { white-space: pre-wrap; border-left: 3px solid var(--line); padding-left: 10px; }
    .status { min-height: 1.4em; }
    .status.error { color: var(--warn); }
    .status.ok { color: var(--ok); }
    .version { border-top: 1px solid var(--line); padding-top: 8px; display: flex; flex-direction: column; gap: 4px; }
  </style>
</head>
<body>
  <main>
    <header>
      <h1>Knowledge admin</h1>
      <button id="logout" class="secondary hidden" type="button">Log out</button>
    </header>

    <section id="login-view" class="panel hidden">
      <h2>Log in</h2>
      <form id="login-form" class="field">
        <label for="password">Admin password</label>
        <input id="password" type="password" autocomplete="current-password" required>
        <div class="row"><button type="submit">Log in</button></div>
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

    <div id="editor-view" class="hidden" style="display:flex;flex-direction:column;gap:16px">
      <section class="panel">
        <h2>Test a question</h2>
        <p class="muted">Ask the bot as a visitor would. Nothing from this box is saved to visitor records.</p>
        <form id="test-form" class="field">
          <input name="question" type="text" maxlength="1000" placeholder="For example: What did you build at STPI?" required>
          <div class="row"><button type="submit" id="test-button">Ask</button></div>
        </form>
        <div id="test-result" class="answer hidden" style="margin-top:12px"></div>
      </section>

      <section class="panel" id="list-panel">
        <div class="row" style="justify-content:space-between">
          <h2 style="margin:0">Sections</h2>
          <button id="add" type="button">Add section</button>
        </div>
        <p class="muted">Each section is one part of what the bot knows. Hidden sections are kept but not used.</p>
        <div id="list" class="list"></div>
        <p id="list-status" class="status"></p>
      </section>

      <section class="panel hidden" id="form-panel">
        <h2 id="form-title">New section</h2>
        <form id="section-form" class="field">
          <label for="f-title">Section name</label>
          <input id="f-title" type="text" maxlength="120" required>
          <label for="f-body">Description (what the bot may say)</label>
          <textarea id="f-body" maxlength="4000" required></textarea>
          <label class="row"><input id="f-enabled" type="checkbox" checked> Use this section in replies</label>
          <div class="row">
            <button type="submit" id="save">Save</button>
            <button type="button" class="secondary" id="cancel">Cancel</button>
            <button type="button" class="danger hidden" id="delete" style="margin-left:auto">Delete</button>
            <button type="button" class="secondary hidden" id="history-toggle">Show history</button>
          </div>
        </form>
        <p id="form-status" class="status"></p>
        <div id="confirm-delete" class="confirm hidden" role="alertdialog" aria-labelledby="confirm-text">
          <p id="confirm-text">Delete this section? Its history is deleted too. This cannot be undone.</p>
          <div class="row">
            <button type="button" class="danger" id="confirm-yes">Yes, delete it</button>
            <button type="button" class="secondary" id="confirm-no">Keep it</button>
          </div>
        </div>
        <div id="history" class="hidden" style="margin-top:12px"></div>
      </section>
    </div>
  </main>
  <script src="app.js"></script>
</body>
</html>
"""

PAGE_JS = r"""(function () {
  "use strict";

  var sections = [];
  var editingId = null;      // null while adding a new section
  var formOpen = false;
  var historyOpen = false;

  function $(id) { return document.getElementById(id); }

  function setStatus(el, text, kind) {
    el.textContent = text || "";
    el.className = "status" + (kind ? " " + kind : "");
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

  function showLogin() {
    $("editor-view").classList.add("hidden");
    $("logout").classList.add("hidden");
    $("login-view").classList.remove("hidden");
    showPasswordStep();
  }

  function showEditor() {
    $("login-view").classList.add("hidden");
    $("editor-view").classList.remove("hidden");
    $("logout").classList.remove("hidden");
    loadSections();
  }

  function loadSections() {
    setStatus($("list-status"), "Loading...");
    return call("GET", "api/sections").then(function (data) {
      sections = data.sections;
      renderList();
      setStatus($("list-status"), "");
    }).catch(function (err) {
      if (err.status === 401) return showLogin();
      setStatus($("list-status"), err.message, "error");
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
      var empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "No sections yet. Add one to get started.";
      list.appendChild(empty);
      return;
    }
    sections.forEach(function (s) {
      var card = document.createElement("div");
      card.className = "card";

      var head = document.createElement("div");
      head.className = "card-head";
      var title = document.createElement("strong");
      title.textContent = s.title;
      var pill = document.createElement("span");
      pill.className = "pill " + (s.enabled ? "on" : "off");
      pill.textContent = s.enabled ? "In use" : "Hidden";
      head.appendChild(title);
      head.appendChild(pill);

      var body = document.createElement("div");
      body.className = "preview";
      body.textContent = preview(s.body);

      var foot = document.createElement("div");
      foot.className = "row";
      var when = document.createElement("span");
      when.className = "muted";
      when.textContent = "Updated " + new Date(s.updated_at).toLocaleString();
      var edit = document.createElement("button");
      edit.type = "button";
      edit.className = "secondary";
      edit.textContent = "Edit";
      edit.addEventListener("click", function () { openForm(s.id); });
      foot.appendChild(when);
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
    formOpen = true;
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
    formOpen = false;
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
      if (err.status === 401) return showLogin();
      setStatus($("form-status"), err.message, "error");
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
      if (err.status === 401) return showLogin();
      setStatus($("form-status"), err.message, "error");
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
        var none = document.createElement("p");
        none.className = "muted";
        none.textContent = "No earlier versions yet.";
        box.appendChild(none);
        return;
      }
      data.versions.forEach(function (v) {
        var row = document.createElement("div");
        row.className = "version";
        var when = document.createElement("span");
        when.className = "muted";
        when.textContent = new Date(v.saved_at).toLocaleString() + " - " + v.title;
        var text = document.createElement("div");
        text.className = "preview";
        text.textContent = preview(v.body);
        var restore = document.createElement("button");
        restore.type = "button";
        restore.className = "secondary";
        restore.textContent = "Restore this version";
        restore.addEventListener("click", function () { restoreVersion(v.id); });
        row.appendChild(when);
        row.appendChild(text);
        row.appendChild(restore);
        box.appendChild(row);
      });
    }).catch(function (err) {
      if (err.status === 401) return showLogin();
      box.textContent = err.message;
    });
  }

  function restoreVersion(historyId) {
    if (!window.confirm("Restore this version? The current text is kept in history.")) return;
    call("POST", "api/sections/" + editingId + "/restore/" + historyId).then(function () {
      closeForm();
      setStatus($("list-status"), "Version restored. The bot uses it now.", "ok");
      return loadSections();
    }).catch(function (err) {
      if (err.status === 401) return showLogin();
      setStatus($("form-status"), err.message, "error");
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
      if (err.status === 401) return showLogin();
      result.textContent = err.message;
    }).then(function () { button.disabled = false; });
  }

  function showCodeStep() {
    $("login-form").classList.add("hidden");
    $("code-form").classList.remove("hidden");
    $("code").value = "";
    $("code").focus();
  }

  function showPasswordStep() {
    $("code-form").classList.add("hidden");
    $("login-form").classList.remove("hidden");
    $("password").focus();
  }

  function login(event) {
    event.preventDefault();
    var status = $("login-status");
    setStatus(status, "Checking...");
    call("POST", "api/login", { password: $("password").value }).then(function () {
      $("password").value = "";
      setStatus(status, "Code sent to your email.", "ok");
      showCodeStep();
    }).catch(function (err) {
      setStatus(status, err.message, "error");
    });
  }

  function confirmCode(event) {
    event.preventDefault();
    var status = $("login-status");
    setStatus(status, "Checking...");
    call("POST", "api/login/code", { code: $("code").value.trim() }).then(function () {
      setStatus(status, "");
      showEditor();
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

  $("login-form").addEventListener("submit", login);
  $("code-form").addEventListener("submit", confirmCode);
  $("code-back").addEventListener("click", function () { setStatus($("login-status"), ""); showPasswordStep(); });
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

  call("GET", "api/me").then(showEditor).catch(showLogin);
})();
"""
