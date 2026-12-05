"""Render a run into reports/REPORT.md and the static console in docs/ (GitHub Pages)."""

from __future__ import annotations

import json
import shutil
from importlib import resources
from pathlib import Path

from .config import Config


def _gate_of(reasons: list[str]) -> str:
    text = " ".join(reasons).lower()
    if "already exists" in text or "changelog" in text or "upstream" in text:
        return "novelty"
    if "overlap" in text or "similar" in text or "substantively" in text:
        return "diversity"
    return "other"


def _harbor(cfg: Config) -> dict | None:
    """Merge reports/harbor-*.json (written by CI) into {tasks: {slug: {nop, oracle}}}."""
    merged: dict[str, dict] = {}
    for f in sorted(cfg.reports_dir.glob("harbor-*.json")):
        if f.name == "harbor-meta.json":
            continue
        try:
            rows = json.loads(f.read_text())
        except ValueError:
            continue
        if not isinstance(rows, list):
            continue
        for r in rows:
            if not isinstance(r, dict) or "task" not in r:
                continue
            vals = r.get("rewards") or []
            merged.setdefault(r["task"], {})[r["kind"]] = vals[0] if len(vals) == 1 else None
    if not merged:
        return None
    meta = cfg.reports_dir / "harbor-meta.json"
    extra = json.loads(meta.read_text()) if meta.exists() else {}
    return {"tasks": merged, "version": extra.get("version"), "run_url": extra.get("run_url")}


def build_payload(cfg: Config, run: dict) -> dict:
    payload = json.loads(json.dumps(run))
    for p in payload.get("proposals", []):
        if p.get("status") != "accepted":
            p["gate"] = _gate_of(p.get("reasons", []))
    payload["site"] = {"repo_url": cfg.site.repo_url, "title": cfg.site.title}
    payload["harbor"] = _harbor(cfg)
    return payload


def markdown(payload: dict) -> str:
    m, tasks = payload["meta"], payload["tasks"]
    out = [f"# Evergreen run report", "",
           f"- Source: `{m['repo']}` @ `{m['tag']}` (`{m['commit'][:10]}`); upstream HEAD `{m['upstream_head'][:10]}`",
           f"- Generated: {m['generated_at']} with `{m['provider']}` / `{m['model']}`",
           f"- Baseline: {payload['baseline']['stable_passing']} stable passing tests, {payload['baseline']['flaky']} flaky, {payload['baseline'].get('env_sensitive', 0)} host-dependent (excluded)",
           f"- Merkle root: `{payload['manifest']['merkle_root']}`", "", "## Tasks", "",
           "| Task | Category | Difficulty | Feature tests | nop | oracle | Mutation | Alignment |",
           "|---|---|---|---|---|---|---|---|"]
    for t in tasks:
        v = t["validation"]
        out.append(f"| `{t['slug']}` | {t['category']} | {t['difficulty']['difficulty']} | {t['feature_tests']} | "
                   f"{v['nop']['reward']:.1f} | {v['oracle']['reward']:.1f} | {t['mutation']['score']:.0%} | {t['alignment']['score']:.0%} |")
    out += ["", "## Proposal triage", "", "| Proposal | Decision | Reason |", "|---|---|---|"]
    for p in payload["proposals"]:
        reason = "passed novelty and diversity gates" if p["status"] == "accepted" else "; ".join(p["reasons"])
        out.append(f"| `{p['slug']}` | {p['status']} | {reason} |")
    h = payload.get("harbor")
    out += ["", "## Harbor container validation", ""]
    if h:
        out += ["| Task | nop | oracle |", "|---|---|---|"]
        out += [f"| `{k}` | {v.get('nop')} | {v.get('oracle')} |" for k, v in h["tasks"].items()]
    else:
        out.append("Not yet executed in this checkout; the `factory` workflow produces it.")
    return "\n".join(out) + "\n"


PAGES = [
    ("index", "Evergreen | Verified, contamination-resistant coding tasks for Harbor", "Evergreen turns a real repository into validated Harbor task packages: novelty-checked, mutation-tested, reproducible and tamper-evident."),
    ("pipeline", "Pipeline | Evergreen", "How Evergreen turns a pinned commit into a sealed Harbor task package in eight stages."),
    ("tasks", "Tasks | Evergreen", "Browse every generated Harbor task: instruction, reference patch, hidden tests and validation trail."),
    ("arena", "Arena | Evergreen", "Run a patch against a task's hidden tests in your browser with real click 8.5.1 and pytest, then sabotage it with the mutation lab."),
    ("evidence", "Evidence | Evergreen", "Gate matrix, mutation scores, task diversity and Harbor container validation for the latest run."),
    ("provenance", "Provenance | Evergreen", "Merkle root, per-task digests and model usage that make the run tamper-evident."),
    ("verify", "Verify | Evergreen", "Recompute every task digest and the Merkle root in your browser straight from GitHub."),
]


def write_all(cfg: Config, run: dict) -> None:
    payload = build_payload(cfg, run)
    cfg.reports_dir.mkdir(exist_ok=True)
    (cfg.reports_dir / "REPORT.md").write_text(markdown(payload))

    docs = cfg.root / "docs"
    web = resources.files("evergreen") / "web"
    (docs / "assets").mkdir(parents=True, exist_ok=True)
    for stale in docs.glob("*.html"):
        stale.unlink()
    shell = (web / "_shell.html").read_text()
    keys = [p[0] for p in PAGES]
    for i, (key, title, desc) in enumerate(PAGES):
        html = shell.replace("{{CONTENT}}", (web / f"p_{key}.html").read_text())
        pager = ""
        if key != "index" and i + 1 < len(PAGES):
            nxt = PAGES[i + 1]
            pager = ('    <section class="pager"><div class="wrap"><a class="pager-link" href="%s.html"><span>Next</span><b>%s</b>'
                     '<i aria-hidden="true">&rarr;</i></a></div></section>' % (nxt[0], nxt[1].split(" | ")[0]))
        html = html.replace("{{PAGER}}", pager)
        html = html.replace("{{TITLE}}", title).replace("{{DESC}}", desc).replace("{{PAGE}}", key).replace("{{FILE}}", f"{key}.html")
        for k in keys:
            html = html.replace("{{A_%s}}" % k, ' class="active" aria-current="page"' if k == key else "")
        (docs / f"{key}.html").write_text(html)
    for name in ("app.css", "app.js", "verify.js", "arena.js", "arena_runner.py"):
        shutil.copyfile(str(web / name), docs / "assets" / name)
    (docs / "data.js").write_text("window.EVERGREEN = " + json.dumps(payload, separators=(",", ":")).replace("</", "<\\/") + ";\n")
    (docs / ".nojekyll").write_text("")
