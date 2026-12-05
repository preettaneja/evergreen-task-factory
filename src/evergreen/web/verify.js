/* Live provenance verifier: recomputes every task digest in the browser from the files on GitHub. */
(function () {
  "use strict";
  var D = window.EVERGREEN || {}, site = D.site || {};
  var $ = function (s) { return document.querySelector(s); };
  var out = $("#v-out"), sum = $("#v-sum"), go = $("#v-run"), bad = $("#v-tamper");
  var m = /github\.com\/([^\/]+)\/([^\/#?]+)/.exec(site.repo_url || "");
  if (!out || !m || !go) return;
  var owner = m[1], repo = m[2].replace(/\.git$/, ""), enc = new TextEncoder();
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  function hex(b) { return Array.prototype.map.call(new Uint8Array(b), function (x) { return ("0" + x.toString(16)).slice(-2); }).join(""); }
  function sha(u8) { return crypto.subtle.digest("SHA-256", u8).then(hex); }
  function cat(parts) { var n = 0, i = 0; parts.forEach(function (p) { n += p.length; }); var o = new Uint8Array(n); parts.forEach(function (p) { o.set(p, i); i += p.length; }); return o; }
  function cmp(a, b) { var x = a.split("/"), y = b.split("/"), k = Math.min(x.length, y.length); for (var i = 0; i < k; i++) if (x[i] !== y[i]) return x[i] < y[i] ? -1 : 1; return x.length - y.length; }
  function api(p) { return fetch("https://api.github.com/repos/" + owner + "/" + repo + p).then(function (r) { if (!r.ok) throw new Error("GitHub API " + r.status + " (rate limit or network)"); return r.json(); }); }
  function say(html, cls) { sum.className = "v-sum " + (cls || ""); sum.innerHTML = html; }
  var busy = false;
  async function run(tamper) {
    if (busy) return; busy = true; go.disabled = bad.disabled = true; out.innerHTML = "";
    var t0 = performance.now();
    try {
      say("Resolving the current commit on GitHub…");
      var ref = (await api("/commits/main")).sha;
      var tree = await api("/git/trees/" + ref + "?recursive=1");
      if (tree.truncated) throw new Error("Repository tree too large for the browser verifier.");
      var raw = function (p) { return "https://raw.githubusercontent.com/" + owner + "/" + repo + "/" + ref + "/" + p.split("/").map(encodeURIComponent).join("/"); };
      var man = await (await fetch(raw("tasks/MANIFEST.json"))).json();
      var slugs = Object.keys(man.tasks).sort(), computed = {}, nFiles = 0, hit = null, rows = [];
      for (var s = 0; s < slugs.length; s++) {
        var slug = slugs[s], pre = "tasks/" + slug + "/";
        var files = tree.tree.filter(function (e) { return e.type === "blob" && e.path.indexOf(pre) === 0; }).map(function (e) { return e.path.slice(pre.length); }).sort(cmp);
        say("Hashing <b>" + esc(slug) + "</b> (" + files.length + " files) &middot; " + (s + 1) + "/" + slugs.length);
        var blobs = await Promise.all(files.map(function (f) { return fetch(raw(pre + f)).then(function (r) { return r.arrayBuffer(); }); }));
        var parts = [];
        files.forEach(function (f, i) {
          var b = new Uint8Array(blobs[i]);
          if (tamper && !hit && /^tests\//.test(f) && b.length) { b = b.slice(); b[0] ^= 1; hit = slug + "/" + f; }
          parts.push(enc.encode(f + "\0"), b, new Uint8Array([0]));
        });
        nFiles += files.length; computed[slug] = await sha(cat(parts));
        var ok = computed[slug] === man.tasks[slug];
        rows.push('<tr class="' + (ok ? "" : "v-bad") + '"><td class="mono">' + esc(slug) + "</td><td>" + files.length + '</td><td class="mono">' + computed[slug].slice(0, 20) + '…</td><td class="mono">' + man.tasks[slug].slice(0, 20) + '…</td><td><span class="chip ' + (ok ? "ok" : "bad") + '">' + (ok ? "match" : "MISMATCH") + "</span></td></tr>");
        out.innerHTML = '<table class="data"><thead><tr><th>Task</th><th>Files</th><th>Recomputed</th><th>Recorded</th><th>Result</th></tr></thead><tbody>' + rows.join("") + "</tbody></table>";
      }
      var root = await sha(enc.encode(slugs.map(function (k) { return k + ":" + computed[k] + "\n"; }).join("")));
      var all = slugs.every(function (k) { return computed[k] === man.tasks[k]; }), rootOk = root === man.merkle_root;
      var secs = ((performance.now() - t0) / 1000).toFixed(1);
      if (all && rootOk) say("<b>Verified.</b> " + slugs.length + " tasks, " + nFiles + " files, root <span class=\"mono\">" + root.slice(0, 24) + "…</span> matches tasks/MANIFEST.json at commit <span class=\"mono\">" + ref.slice(0, 8) + "</span> (" + secs + "s, hashed in your browser).", "ok");
      else say("<b>Tamper detected.</b> " + (hit ? "One byte of <span class=\"mono\">" + esc(hit) + "</span> was flipped in memory before hashing; the task digest and Merkle root no longer match the manifest. " : "Digests differ from the manifest. ") + "Recomputed root <span class=\"mono\">" + root.slice(0, 24) + "…</span> vs recorded <span class=\"mono\">" + String(man.merkle_root).slice(0, 24) + "…</span>.", "bad");
    } catch (e) { say("Could not complete verification: " + esc(e.message || e), "bad"); }
    busy = false; go.disabled = bad.disabled = false;
  }
  go.addEventListener("click", function () { run(false); });
  bad.addEventListener("click", function () { run(true); });
})();
