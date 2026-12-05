/* Evergreen console: renders window.EVERGREEN (see report.py). No dependencies. */
(function () {
  "use strict";
  var D = window.EVERGREEN;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var set = function (id, html) { var el = document.getElementById(id); if (el) el.innerHTML = html; return el; };
  var reduced = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var short = function (h, n) { return h ? h.slice(0, n || 12) : ""; };
  var pct = function (x) { return Math.round(x * 100) + "%"; };

  /* ---- theme ---- */
  var root = document.documentElement;
  try { var saved = localStorage.getItem("evg-theme"); if (saved) root.setAttribute("data-theme", saved); } catch (e) {}
  var themeBtn = $("#theme");
  var sun = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  var moon = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg>';
  function paintTheme() { if (themeBtn) themeBtn.innerHTML = root.getAttribute("data-theme") === "light" ? moon : sun; }
  paintTheme();
  if (themeBtn) themeBtn.addEventListener("click", function () {
    var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
    root.setAttribute("data-theme", next); try { localStorage.setItem("evg-theme", next); } catch (e) {} paintTheme();
  });

  /* ---- nav ---- */
  var nav = $("#nav");
  function onScroll() { if (nav) nav.classList.toggle("scrolled", window.scrollY > 6); }
  window.addEventListener("scroll", onScroll, { passive: true }); onScroll();
  var menu = $("#menu"), links = $("#links");
  if (menu && links) {
    menu.addEventListener("click", function () { var o = links.classList.toggle("open"); menu.setAttribute("aria-expanded", o ? "true" : "false"); });
    links.addEventListener("click", function (e) { if (e.target.tagName === "A") { links.classList.remove("open"); menu.setAttribute("aria-expanded", "false"); } });
  }
  if (!D) { var m = $("#main"); if (m) m.insertAdjacentHTML("afterbegin", '<p class="wrap muted" style="padding:60px 0">Run data is missing. Run <code>evergreen run</code> to generate it.</p>'); return; }

  var run = D, meta = D.meta || {}, site = D.site || {}, tasks = D.tasks || [], harbor = D.harbor || null;
  var repoUrl = site.repo_url || "#";

  /* ---- links ---- */
  function href(id, url) { var a = document.getElementById(id); if (a && url) a.href = url; }
  href("nav-repo", repoUrl); href("f-repo", repoUrl);
  href("f-readme", repoUrl + "/blob/main/README.md"); href("f-tech", repoUrl + "/blob/main/docs/TECHNICAL.md");
  href("f-actions", repoUrl + "/actions"); href("f-license", repoUrl + "/blob/main/LICENSE");
  href("f-base", "https://github.com/" + (meta.repo || "pallets/click") + "/tree/" + (meta.tag || ""));
  set("nav-version", "v" + esc(meta.version));
  set("foot-meta", "Evergreen v" + esc(meta.version) + " &middot; generated " + esc((meta.generated_at || "").slice(0, 10)) + " &middot; root " + esc(short(run.manifest && run.manifest.merkle_root, 12)));

  /* ---- hero ---- */
  var nAcc = tasks.length, nProp = (run.proposals || []).length, nRej = nProp - (run.proposals || []).filter(function (p) { return p.status === "accepted"; }).length;
  set("hero-pill", "Track 1 &middot; Coding Task Factory");
  set("hero-fine", "Source repository: " + esc(meta.repo) + " @ " + esc(meta.tag) + " (" + esc(short(meta.commit, 8)) + ")");
  var allOk = run.ok && tasks.every(function (t) { return t.validation && t.validation.ok; });
  var st = $("#hc-status"); if (st) { st.textContent = allOk ? "All gates passed" : "Needs attention"; st.className = "tag " + (allOk ? "ok" : "bad"); }
  var kv = [["Repository", meta.repo], ["Pinned tag", meta.tag], ["Upstream HEAD", short(meta.upstream_head, 8)], ["Tasks packaged", nAcc], ["Baseline tests", (run.baseline && run.baseline.stable_passing) + " stable"], ["LLM backend", meta.provider + " / " + meta.model], ["Merkle root", short(run.manifest && run.manifest.merkle_root, 16)]];
  set("hc-kv", kv.map(function (r) { return "<dt>" + esc(r[0]) + "</dt><dd>" + esc(r[1]) + "</dd>"; }).join(""));

  var feat = tasks.reduce(function (a, t) { return a + (t.feature_tests || 0); }, 0);
  var mut = tasks.length ? tasks.reduce(function (a, t) { return a + ((t.mutation && t.mutation.score) || 0); }, 0) / tasks.length : 0;
  var stats = [[nAcc, "validated tasks", 0], [feat, "feature tests written", 0], [Math.round(mut * 100), "mean mutation score (%)", 0], [(run.baseline && run.baseline.stable_passing) || 0, "regression tests guarded per task", 0]];
  set("stats", stats.map(function (s) { return '<div class="stat reveal"><b data-count="' + s[0] + '">' + (reduced ? s[0] : 0) + "</b><span>" + esc(s[1]) + "</span></div>"; }).join(""));

  var fs = $("#foot-status"); if (fs) { fs.textContent = allOk ? "all gates passing" : "needs attention"; }
  var ex = [["Pipeline", "pipeline.html", "How a pinned commit becomes a sealed Harbor package, stage by stage."], ["Tasks", "tasks.html", "The instruction, patch and hidden tests of every generated task."],
    ["Arena", "arena.html", "Run a patch against the hidden tests in your browser, then try to break it with mutants."], ["Evidence", "evidence.html", "Gate matrix, mutation scores, diversity and container validation."], ["Provenance", "provenance.html", "Merkle root, digests and model usage, re-verifiable with one command."]];
  set("explore-cards", ex.map(function (x, i) { return '<a class="reveal" href="' + x[1] + '"><span class="n">0' + (i + 1) + "</span><h3>" + x[0] + "</h3><p>" + esc(x[2]) + "</p><i>&rarr;</i></a>"; }).join(""));

  /* ---- why ---- */
  var why = [
    ["i.", "Static benchmarks decay", "Public tasks leak into training data. Evergreen anchors every task to a pinned commit, checks it against upstream HEAD and the changelog, and rejects anything that already exists."],
    ["ii.", "Validity is proven, not assumed", "Each task ships with a Harbor nop run (reward 0) and an oracle run (reward 1), plus mutation testing to show the tests really constrain the behaviour."],
    ["iii.", "Trust is verifiable", "Every file is content-hashed into a Merkle root. Anyone can re-derive it with one command and detect silent edits to a task."]
  ];
  set("why-cards", why.map(function (w) { return '<article class="card reveal"><div class="ico">' + w[0] + "</div><h3>" + esc(w[1]) + "</h3><p>" + esc(w[2]) + "</p></article>"; }).join(""));

  /* ---- pipeline ---- */
  var accepted = (run.proposals || []).filter(function (p) { return p.status === "accepted"; }).length;
  var stages = [
    ["Map", "AST cartographer indexes every public symbol, signature and test of the pinned commit.", (run.baseline && run.baseline.stable_passing) + " tests stable"],
    ["Propose", "A model suggests features. Deterministic guards remove duplicates and near-copies.", nProp + " proposed, " + accepted + " kept"],
    ["Generate", "Patch plus tests are drafted, then climbed through a ten-gate ladder with self-repair.", tasks.length + " tasks built"],
    ["Seal", "Harbor package, anti-tamper verifier and Merkle manifest are written.", "root " + short(run.manifest && run.manifest.merkle_root, 8)]
  ];
  set("stages", stages.map(function (s) { return '<li class="stage reveal"><h3>' + esc(s[0]) + "</h3><p>" + esc(s[1]) + '</p><div class="metric">' + esc(s[2]) + "</div></li>"; }).join(""));
  var fun = [["Proposed", nProp, false], ["Rejected by novelty / diversity", nRej, true], ["Passed all gates", tasks.length, false]];
  set("funnel", fun.map(function (f) { return '<div class="f-row' + (f[2] ? " rej" : "") + '"><span>' + esc(f[0]) + '</span><div class="f-bar"><i data-w="' + (nProp ? (f[1] / nProp) * 100 : 0) + '"></i></div><b>' + f[1] + "</b></div>"; }).join(""));

  /* ---- small markdown ---- */
  function inline(s) { return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>"); }
  function md(src) {
    var lines = String(src || "").replace(/<!--[\s\S]*?-->/g, "").split("\n"), out = [], list = false, para = [], code = false, buf = [];
    function flushP() { if (para.length) { out.push("<p>" + inline(para.join(" ")) + "</p>"); para = []; } }
    function flushL() { if (list) { out.push("</ul>"); list = false; } }
    lines.forEach(function (ln) {
      if (/^```/.test(ln)) { if (code) { out.push('<pre class="code">' + esc(buf.join("\n")) + "</pre>"); buf = []; code = false; } else { flushP(); flushL(); code = true; } return; }
      if (code) { buf.push(ln); return; }
      var h = /^(#{1,3})\s+(.*)/.exec(ln);
      if (h) { flushP(); flushL(); out.push("<h" + h[1].length + ">" + inline(h[2]) + "</h" + h[1].length + ">"); return; }
      var li = /^\s*[-*]\s+(.*)/.exec(ln);
      if (li) { flushP(); if (!list) { out.push("<ul>"); list = true; } out.push("<li>" + inline(li[1]) + "</li>"); return; }
      if (!ln.trim()) { flushP(); flushL(); return; }
      para.push(ln.trim());
    });
    flushP(); flushL(); return out.join("");
  }
  function diff(src) {
    return esc(src).split("\n").map(function (l) {
      var c = /^(\+\+\+|---|diff |index )/.test(l) ? "file" : /^@@/.test(l) ? "hunk" : /^\+/.test(l) ? "add" : /^-/.test(l) ? "del" : "";
      return c ? '<span class="' + c + '">' + l + "</span>" : l + "\n";
    }).join("").replace(/<\/span>\n?/g, "</span>");
  }

  /* ---- task explorer ---- */
  var cur = 0, tab = "instruction";
  var TABS = [["instruction", "Instruction"], ["patch", "Reference patch"], ["tests", "Feature tests"], ["validation", "Validation"], ["mutation", "Mutation"], ["files", "Package"]];
  var list = $("#task-list"), panel = $("#task-panel");
  function copyBtn(txt) { return '<button class="btn ghost sm copy" type="button" data-copy="' + esc(txt) + '">Copy</button>'; }
  function renderList() {
    list.innerHTML = tasks.map(function (t, i) {
      return '<button class="task-item" role="tab" type="button" data-i="' + i + '" aria-selected="' + (i === cur) + '"><b>' + esc(t.slug) + '</b><div class="row"><span class="chip">' + esc(t.category) + '</span><span class="chip ok">' + (t.validation && t.validation.ok ? "oracle 1.0" : "check") + '</span><span class="chip">' + esc((t.difficulty || {}).difficulty || "") + "</span></div></button>";
    }).join("");
  }
  function validationHTML(t) {
    var v = t.validation || {}, lastAttempt = (t.attempts || []).slice(-1)[0] || { gates: [] };
    function side(name, o) {
      if (!o) return "";
      var f = o.fail_to_pass || {}, p = o.pass_to_pass || {};
      return '<div class="card"><h3>' + name + ' agent <span class="chip ' + (o.reward === 1 ? "ok" : "warn") + '">reward ' + Number(o.reward).toFixed(1) + '</span></h3><div class="mini"><div><b>' + f.passed + "/" + f.total + "</b><span>feature tests passing</span></div><div><b>" + (p.total - (p.failed_count || 0)) + "/" + p.total + "</b><span>regression tests passing</span></div><div><b>" + ((f.failed || []).length) + "</b><span>failing feature tests</span></div></div></div>";
    }
    var gates = lastAttempt.gates.map(function (g) {
      return '<div class="gate"><span class="cell ' + (g.ok ? "ok" : "bad") + '">' + (g.ok ? "&#10003;" : "&#10007;") + '</span><span class="g-name">' + esc(g.name) + '</span><span class="g-detail">' + esc(g.detail) + "</span></div>";
    }).join("");
    return '<div class="cols2">' + side("nop", v.nop) + side("oracle", v.oracle) + '</div><div class="card"><h3>Gate ladder (attempt ' + ((lastAttempt.number || 0) + 1) + ")</h3>" + gates + "</div>";
  }
  function mutationHTML(t) {
    var m = t.mutation || {}, al = t.alignment || {}, d = t.difficulty || {};
    var rows = (m.survivors || []).map(function (s) { return "<tr><td class=\"mono\">" + esc(s.file) + ":" + s.line + "</td><td>" + esc(s.op) + "</td></tr>"; }).join("");
    return '<div class="mini"><div><b>' + pct(m.score || 0) + "</b><span>mutants killed (" + m.killed + "/" + m.total + ")</span></div><div><b>" + pct(al.score || 0) + "</b><span>instruction alignment</span></div><div><b>" + esc(d.difficulty) + "</b><span>difficulty (score " + d.difficulty_score + ")</span></div></div>" +
      '<p class="muted small">Mutations are applied only to lines the reference patch changed. A survivor is a mutant the tests failed to detect.</p>' +
      (rows ? '<table class="data"><thead><tr><th>Surviving mutant location</th><th>Operator</th></tr></thead><tbody>' + rows + "</tbody></table>" : '<p class="chip ok">No surviving mutants</p>');
  }
  function renderPanel() {
    var t = tasks[cur]; if (!t) { panel.innerHTML = ""; return; }
    var body = "";
    if (tab === "instruction") body = '<div class="md">' + md(t.instruction) + "</div>";
    else if (tab === "patch") body = copyBtn(t.patch) + '<pre class="code"><code>' + diff(t.patch) + "</code></pre>";
    else if (tab === "tests") body = Object.keys(t.tests || {}).map(function (f) { return '<div class="small mono muted">' + esc(f) + '</div><pre class="code"><code>' + esc(t.tests[f]) + "</code></pre>"; }).join("");
    else if (tab === "validation") body = validationHTML(t);
    else if (tab === "mutation") body = mutationHTML(t);
    else body = '<pre class="code"><code>' + esc((t.files || []).join("\n")) + '</code></pre><p class="small muted">Task digest <span class="mono">' + esc(t.digest) + "</span></p>";
    panel.innerHTML = '<div class="tp-head"><h3>' + inline(t.title) + "</h3><p>" + inline(t.summary) + '</p></div><div class="tabs" role="tablist">' +
      TABS.map(function (x) { return '<button class="tab" role="tab" type="button" data-tab="' + x[0] + '" aria-selected="' + (tab === x[0]) + '">' + x[1] + "</button>"; }).join("") + '</div><div class="tp-body">' + body + "</div>";
  }
  if (list && panel) {
    renderList(); renderPanel();
    list.addEventListener("click", function (e) { var b = e.target.closest("[data-i]"); if (b) { cur = +b.getAttribute("data-i"); renderList(); renderPanel(); try { history.replaceState(null, "", "#tasks/" + tasks[cur].slug); } catch (x) {} } });
    panel.addEventListener("click", function (e) {
      var b = e.target.closest("[data-tab]"); if (b) { tab = b.getAttribute("data-tab"); renderPanel(); return; }
      var c = e.target.closest("[data-copy]"); if (c) copyText(c.getAttribute("data-copy"), c);
    });
  }
  function copyText(txt, btn) {
    var done = function () { var o = btn.textContent; btn.textContent = "Copied"; setTimeout(function () { btn.textContent = o; }, 1400); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done, function () {});
    else { var ta = document.createElement("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); done(); } catch (e) {} ta.remove(); }
  }

  /* ---- evidence ---- */
  var gateNames = []; tasks.forEach(function (t) { var a = (t.attempts || []).slice(-1)[0]; (a ? a.gates : []).forEach(function (g) { if (gateNames.indexOf(g.name) < 0) gateNames.push(g.name); }); });
  set("gate-matrix", '<table class="data"><thead><tr><th>Task</th>' + gateNames.map(function (g) { return '<th title="' + esc(g) + '">' + esc(g.replace(/-/g, " ")) + "</th>"; }).join("") + "</tr></thead><tbody>" +
    tasks.map(function (t) {
      var a = (t.attempts || []).slice(-1)[0] || { gates: [] };
      return "<tr><td class=\"mono\">" + esc(t.slug) + "</td>" + gateNames.map(function (n) {
        var g = a.gates.filter(function (x) { return x.name === n; })[0];
        return "<td>" + (g ? '<span class="cell ' + (g.ok ? "ok" : "bad") + '" title="' + esc(g.detail) + '">' + (g.ok ? "&#10003;" : "&#10007;") + "</span>" : '<span class="cell na">-</span>') + "</td>";
      }).join("") + "</tr>";
    }).join("") + "</tbody></table>");
  set("mutation", tasks.map(function (t) { var s = (t.mutation && t.mutation.score) || 0; return '<div class="mbar"><span class="mono small">' + esc(t.slug.replace("click-", "")) + '</span><div class="track"><i data-w="' + s * 100 + '"></i></div><b>' + pct(s) + "</b></div>"; }).join("") +
    '<p class="fine">Gate threshold: ' + pct((meta.thresholds || {}).mutation_score || 0) + " mutants killed.</p>");
  var dv = run.diversity || {}, labels = dv.labels || [], pm = dv.patch || {};
  function heat(v, self) { if (self) return '<span class="heat" style="background:var(--surface-2);color:var(--faint)">self</span>'; var a = Math.min(1, v / 0.45); return '<span class="heat" style="background:color-mix(in srgb,var(--warn) ' + Math.round(a * 70) + '%,var(--surface-2))">' + v.toFixed(2) + "</span>"; }
  set("diversity", '<table class="data"><thead><tr><th></th>' + labels.map(function (l) { return '<th class="mono" title="' + esc(l) + '">' + esc(l.replace("click-", "").slice(0, 12)) + "</th>"; }).join("") + "</tr></thead><tbody>" +
    labels.map(function (a) { return "<tr><td class=\"mono small\">" + esc(a.replace("click-", "")) + "</td>" + labels.map(function (b) { return "<td>" + heat((pm[a] || {})[b] || 0, a === b) + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table>" +
    '<p class="fine">Pairs above ' + ((meta.thresholds || {}).max_text_similarity || 0.45) + " are rejected.</p>");

  var hv = harbor && harbor.tasks ? harbor.tasks : null;
  if (hv && Object.keys(hv).length) {
    set("harbor", '<p class="muted small">Executed in containers by Harbor ' + esc(harbor.version || meta.harbor) + " in CI (" + esc(harbor.run_url ? "run linked below" : "see CI") + ').</p><table class="data"><thead><tr><th>Task</th><th>nop</th><th>oracle</th></tr></thead><tbody>' +
      Object.keys(hv).map(function (k) { var r = hv[k] || {}; return "<tr><td class=\"mono\">" + esc(k) + "</td><td>" + (r.nop == null ? "-" : '<span class="chip ' + (r.nop === 0 ? "ok" : "bad") + '">' + Number(r.nop).toFixed(1) + "</span>") + "</td><td>" + (r.oracle == null ? "-" : '<span class="chip ' + (r.oracle === 1 ? "ok" : "bad") + '">' + Number(r.oracle).toFixed(1) + "</span>") + "</td></tr>"; }).join("") + "</tbody></table>" +
      (harbor.run_url ? '<p class="fine"><a class="mono" href="' + esc(harbor.run_url) + '" target="_blank" rel="noopener">CI run</a></p>' : ""));
  } else {
    set("harbor", '<p class="muted">Container results are produced by the <code>factory</code> workflow and appear here after its first run. Until then, nop / oracle were verified with the packaged verifier in a local runner that mirrors Harbor: every task scored <b>0.0</b> with no change and <b>1.0</b> with the reference patch.</p>');
  }
  set("proposals", '<table class="data"><thead><tr><th>Proposal</th><th>Category</th><th>Decision</th><th>Reason</th></tr></thead><tbody>' + (run.proposals || []).map(function (p) {
    var ok = p.status === "accepted";
    return "<tr><td class=\"mono\">" + esc(p.slug) + "</td><td>" + esc(p.category) + '</td><td><span class="chip ' + (ok ? "ok" : "bad") + '">' + esc(p.status) + "</span></td><td class=\"muted\">" + (ok ? "Passed novelty and diversity checks" : esc(p.gate ? p.gate + ": " : "") + inline((p.reasons || []).join("; "))) + "</td></tr>";
  }).join("") + "</tbody></table>");

  /* ---- provenance ---- */
  var man = run.manifest || {};
  set("root", esc(man.merkle_root || ""));
  var rt = $("#root"); if (rt) { rt.insertAdjacentHTML("beforeend", ' <button class="btn ghost sm copy" type="button" data-copy="' + esc(man.merkle_root || "") + '">Copy</button>'); rt.addEventListener("click", function (e) { var c = e.target.closest("[data-copy]"); if (c) copyText(c.getAttribute("data-copy"), c); }); }
  set("digests", '<table class="data"><thead><tr><th>Task</th><th>SHA-256</th></tr></thead><tbody>' + Object.keys(man.tasks || {}).map(function (k) { return "<tr><td class=\"mono\">" + esc(k) + "</td><td class=\"mono small\">" + esc(man.tasks[k]) + "</td></tr>"; }).join("") + "</tbody></table>");
  var llm = run.llm || {};
  set("llm", '<table class="data"><thead><tr><th>Call</th><th>Provider</th><th>Model</th><th>Tokens in/out</th><th>Source</th></tr></thead><tbody>' + (llm.log || []).map(function (c) { return "<tr><td class=\"mono\">" + esc(c.key) + "</td><td>" + esc(c.provider) + "</td><td>" + esc(c.model) + "</td><td>" + c.in + " / " + c.out + "</td><td>" + (c.replayed ? "recorded cassette" : "live") + "</td></tr>"; }).join("") + "</tbody></table>" +
    '<p class="fine">Cassettes are plain-text recordings of model output, so a run is bit-for-bit reproducible. Switch <code>llm.provider</code> to <code>anthropic</code> or <code>openai</code> to generate fresh tasks.</p>');

  /* ---- motion ---- */
  function count(el) {
    var to = +el.getAttribute("data-count"), t0 = null;
    function step(ts) { if (t0 === null) t0 = ts; var p = Math.min(1, (ts - t0) / 1100), e = 1 - Math.pow(1 - p, 3); el.textContent = Math.round(to * e).toLocaleString(); if (p < 1) requestAnimationFrame(step); }
    requestAnimationFrame(step);
  }
  function reveal(el) {
    el.classList.add("in");
    $$("[data-count]", el).concat(el.hasAttribute("data-count") ? [el] : []).forEach(function (c) { if (!reduced && !c.__done) { c.__done = 1; count(c); } });
    $$("[data-w]", el).forEach(function (b) { b.style.width = b.getAttribute("data-w") + "%"; });
  }
  var targets = $$(".reveal");
  if ("IntersectionObserver" in window && !reduced) {
    var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { reveal(e.target); io.unobserve(e.target); } }); }, { threshold: 0.12 });
    targets.forEach(function (t) { io.observe(t); });
  } else { targets.forEach(reveal); }
  if (reduced) $$("[data-w]").forEach(function (b) { b.style.width = b.getAttribute("data-w") + "%"; });

  /* ---- deep link: #tasks/<slug> ---- */
  var m2 = /^#(?:tasks\/)?(.+)$/.exec(location.hash);
  if (m2 && list && panel) { tasks.forEach(function (t, i) { if (t.slug === m2[1]) { cur = i; renderList(); renderPanel(); } }); }
})();
