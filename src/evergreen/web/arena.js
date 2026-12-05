/* Evergreen Arena: grades a patch against a task's hidden tests, in the browser (Pyodide + real click 8.5.1 + pytest). */
(function () {
  "use strict";
  var D = window.EVERGREEN || {}, tasks = D.tasks || [];
  var $ = function (s) { return document.querySelector(s); };
  var sel = $("#a-task"); if (!sel) return;
  var ta = $("#a-patch"), runB = $("#a-run"), refB = $("#a-ref"), clrB = $("#a-clear"), mutB = $("#a-mut"), eng = $("#a-engine"), out = $("#a-out"), info = $("#a-info");
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  tasks.forEach(function (t, i) { var o = document.createElement("option"); o.value = i; o.textContent = t.slug; sel.appendChild(o); });
  var task = function () { return tasks[sel.selectedIndex] || tasks[0]; };
  var f2p = function (t) { return ((t.validation && t.validation.nop && t.validation.nop.fail_to_pass) || {}).failed || []; };
  function show() {
    var t = task(); if (!t) return;
    info.innerHTML = "<h3>" + esc(t.title) + "</h3><p>" + esc(t.summary) + '</p><p class="fine">' + f2p(t).length + " hidden feature tests &middot; category " + esc(t.category) + " &middot; difficulty " + esc((t.difficulty || {}).difficulty) + "</p>";
    out.innerHTML = ""; ta.value = "";
  }
  sel.addEventListener("change", show); show();

  var py = null, loading = null;
  function load() {
    if (loading) return loading;
    loading = (async function () {
      eng.className = "a-engine"; eng.textContent = "Loading the Python runtime (Pyodide)…";
      await new Promise(function (res, rej) { var s = document.createElement("script"); s.src = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js"; s.onload = res; s.onerror = function () { rej(new Error("Could not load Pyodide from the CDN")); }; document.head.appendChild(s); });
      var p = await loadPyodide();
      eng.textContent = "Installing pytest…"; await p.loadPackage(["micropip", "pytest"]);
      eng.textContent = "Installing click 8.5.1 from PyPI…"; await p.runPythonAsync("import micropip\nawait micropip.install('click==8.5.1')");
      var code = await (await fetch("assets/arena_runner.py")).text();
      p.FS.writeFile("/home/pyodide/arena_runner.py", code);
      p.runPython("import sys\nsys.path.insert(0,'/home/pyodide')\nimport arena_runner");
      eng.className = "a-engine ok"; eng.textContent = "Engine ready: Python " + p.runPython("import sys; '.'.join(map(str, sys.version_info[:3]))") + " with click 8.5.1 and pytest, running in your browser";
      py = p; return p;
    })();
    loading.catch(function (e) { loading = null; eng.className = "a-engine bad"; eng.textContent = "Engine failed to load: " + (e.message || e); });
    return loading;
  }
  load();

  async function grade(patch) {
    var p = await load(), t = task();
    p.globals.set("A_PATCH", patch); p.globals.set("A_TESTS", JSON.stringify(t.tests)); p.globals.set("A_F2P", JSON.stringify(f2p(t)));
    return JSON.parse(p.runPython("arena_runner.run(A_PATCH, A_TESTS, A_F2P)"));
  }
  var tick = function () { return new Promise(function (r) { setTimeout(r, 30); }); };
  function busy(b) { runB.disabled = refB.disabled = clrB.disabled = mutB.disabled = sel.disabled = b; }
  function tally(res) { var ids = f2p(task()), ok = ids.filter(function (i) { return res.results[i] && res.results[i].ok; }); return { ok: ok.length, total: ids.length, ids: ids }; }

  function render(res) {
    var t = tally(res), full = t.ok === t.total && t.total > 0, pct = t.total ? Math.round(100 * t.ok / t.total) : 0;
    var h = '<div class="a-score ' + (full ? "ok" : t.ok ? "mid" : "bad") + '"><div class="a-big">' + t.ok + "<small>/" + t.total + '</small></div><div><b>Reward ' + (full ? "1.0" : "0.0") + "</b><span>" + (full ? "All hidden tests pass: this patch solves the task." : t.ok ? "Partial: the verifier needs every test to pass." : "No hidden test passes yet.") + '</span><i class="a-track"><u style="width:' + pct + '%"></u></i></div></div>';
    if (res.error) h += '<p class="a-note bad">Patch error: ' + esc(res.error) + "</p>";
    if (res.applied.length) h += '<p class="a-note">Applied to <span class="mono">' + res.applied.map(esc).join(", ") + "</span></p>";
    if (res.skipped.length) h += '<p class="a-note">Ignored (not part of the click package): <span class="mono">' + res.skipped.map(esc).join(", ") + "</span></p>";
    h += '<details class="a-tests"' + (full ? "" : " open") + "><summary>Hidden tests (" + t.total + ")</summary>" + t.ids.map(function (id) { var r = res.results[id] || {}; return '<div class="a-t ' + (r.ok ? "ok" : "bad") + '"><span>' + (r.ok ? "&#10003;" : "&#10007;") + '</span><code>' + esc(id.replace("tests/", "")) + "</code>" + (r.ok ? "" : '<em>' + esc(r.msg || "") + "</em>") + "</div>"; }).join("") + "</details>";
    out.innerHTML = h;
  }
  async function runPatch() {
    busy(true); out.innerHTML = '<p class="a-note">Running the hidden tests…</p>'; await tick();
    try { render(await grade(ta.value)); } catch (e) { out.innerHTML = '<p class="a-note bad">' + esc(e.message || e) + "</p>"; }
    busy(false);
  }
  runB.addEventListener("click", runPatch);
  refB.addEventListener("click", function () { ta.value = task().patch || ""; runPatch(); });
  clrB.addEventListener("click", function () { ta.value = ""; runPatch(); });

  /* mutation lab: sabotage the patch and see whether the hidden tests notice */
  var OPS = [[" == ", " != "], [" != ", " == "], [" < ", " >= "], [" > ", " <= "], [" <= ", " > "], [" >= ", " < "], [" and ", " or "], [" or ", " and "], [" + ", " - "], [" - ", " + "], ["True", "False"], ["False", "True"], [" not ", " "], ["return None", "return 0"]];
  function candidates(patch) {
    var lines = patch.split("\n"), c = [];
    lines.forEach(function (l, i) {
      if (l[0] !== "+" || l.slice(0, 3) === "+++") return;
      var b = l.slice(1), bare = b.replace(/(["'])(?:\\.|(?!\1).)*\1/g, '""');
      if (/^\s*(#|from\b|import\b|"""|'''|@)/.test(b)) return;
      OPS.forEach(function (op) { if (bare.indexOf(op[0]) >= 0) c.push({ i: i, op: op }); });
    });
    return { lines: lines, c: c };
  }
  mutB.addEventListener("click", async function () {
    if (!ta.value.trim()) ta.value = task().patch || "";
    var m = candidates(ta.value);
    if (!m.c.length) { out.innerHTML = '<p class="a-note bad">No mutable lines found in the added code.</p>'; return; }
    for (var k = m.c.length - 1; k > 0; k--) { var j = Math.floor(Math.random() * (k + 1)), tmp = m.c[k]; m.c[k] = m.c[j]; m.c[j] = tmp; }
    var pick = m.c.slice(0, 8), rows = [], killed = 0, valid = 0;
    busy(true);
    for (var n = 0; n < pick.length; n++) {
      out.innerHTML = '<p class="a-note">Mutation lab: running mutant ' + (n + 1) + " of " + pick.length + "…</p>" + table(rows, killed, valid); await tick();
      var lines = m.lines.slice(), cand = pick[n], orig = lines[cand.i];
      lines[cand.i] = orig.replace(cand.op[0], cand.op[1]);
      try {
        var res = await grade(lines.join("\n")), t = tally(res);
        var invalid = !!res.error || t.ids.every(function (id) { return /not collected/.test((res.results[id] || {}).msg || ""); });
        if (!invalid) { valid++; if (t.ok < t.total) killed++; }
        rows.push({ was: orig.slice(1).trim(), now: lines[cand.i].slice(1).trim(), v: invalid ? "invalid" : t.ok < t.total ? "killed" : "survived", note: invalid ? "does not import" : (t.total - t.ok) + " tests fail" });
      } catch (e) { rows.push({ was: orig.slice(1).trim(), now: "", v: "invalid", note: String(e.message || e) }); }
    }
    out.innerHTML = '<p class="a-note">Mutation lab finished. A killed mutant means the hidden tests notice that the solution was sabotaged.</p>' + table(rows, killed, valid);
    busy(false);
  });
  function table(rows, killed, valid) {
    if (!rows.length) return "";
    return '<div class="a-score ' + (valid && killed === valid ? "ok" : "mid") + '"><div class="a-big">' + killed + "<small>/" + valid + '</small></div><div><b>Mutants killed</b><span>' + (valid ? Math.round(100 * killed / valid) : 0) + '% mutation score on this run</span></div></div><div class="scroll"><table class="data"><thead><tr><th>Original line</th><th>Mutated line</th><th>Verdict</th></tr></thead><tbody>' + rows.map(function (r) { return '<tr><td class="mono">' + esc(r.was) + '</td><td class="mono">' + esc(r.now) + '</td><td><span class="chip ' + (r.v === "killed" ? "ok" : r.v === "survived" ? "bad" : "") + '">' + r.v + "</span> <span class=\"muted small\">" + esc(r.note) + "</span></td></tr>"; }).join("") + "</tbody></table></div>";
  }
})();
