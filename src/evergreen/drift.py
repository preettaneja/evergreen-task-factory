"""Drift detector: keeps a benchmark honest after it ships.

For every task it re-checks, against the *newest* upstream revision:
  stale     a feature symbol has since landed upstream (the task would now measure memorisation)
  conflicts the reference patch no longer applies to upstream HEAD (needs regeneration on a new commit)
  current   neither of the above
and reports how far the pinned baseline is behind upstream. A scheduled CI job runs this weekly, which is
what makes the factory "evergreen": it tells you when to regenerate instead of letting tasks rot.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import tomllib
from pathlib import Path

from . import gitutil
from .config import Config


def run(cfg: Config) -> int:
    clone = gitutil.ensure_clone(cfg.repo.url, cfg.cache_dir / "upstream")
    head_ref = "origin/HEAD"
    if gitutil.run(["git", "rev-parse", "--verify", "-q", head_ref], cwd=clone, check=False).returncode != 0:
        head_ref = "origin/main"
    head = gitutil.resolve(clone, head_ref)
    behind = int(gitutil.run(["git", "rev-list", "--count", f"{cfg.repo.commit}..{head}"], cwd=clone).stdout.strip())
    tags = gitutil.run(["git", "tag", "--sort=-creatordate"], cwd=clone).stdout.split()
    newest_tag = next((t for t in tags if re.fullmatch(r"\d+\.\d+(\.\d+)?", t)), cfg.repo.tag)
    tree = gitutil.export_tree(clone, head, Path(tempfile.mkdtemp(prefix="evg-drift-")) / "head")
    scratch_git = gitutil.export_baseline(clone, head, tree.parent / "head-git")
    report = {"baseline": cfg.repo.commit, "upstream_head": head, "commits_behind": behind,
              "newest_release": newest_tag, "pinned_release": cfg.repo.tag, "tasks": {}}
    stale = 0
    for task in sorted(p for p in cfg.tasks_dir.iterdir() if (p / "task.toml").exists()):
        meta = tomllib.loads((task / "task.toml").read_text())["metadata"]
        landed = [s for s in meta.get("feature_symbols", [])
                  if any(re.search(rf"\b{re.escape(s)}\b", f.read_text(errors="ignore"))
                         for f in (tree / cfg.repo.src_dir).rglob("*.py"))]
        applies = gitutil.run(["git", "apply", "--check", "--whitespace=nowarn", str(task / "solution" / "solution.patch")],
                              cwd=scratch_git, check=False).returncode == 0
        status = "stale" if landed else ("current" if applies else "conflicts")
        stale += status == "stale"
        report["tasks"][task.name] = {"status": status, "landed_symbols": landed, "patch_applies_to_head": applies}
        print(f"{task.name:34} {status}" + (f"  (landed upstream: {', '.join(landed)})" if landed else ""))
    print(f"baseline is {behind} commits behind upstream HEAD; newest release {newest_tag} (pinned {cfg.repo.tag})")
    cfg.reports_dir.mkdir(exist_ok=True)
    (cfg.reports_dir / "drift.json").write_text(json.dumps(report, indent=2))
    shutil.rmtree(tree.parent, ignore_errors=True)
    return 1 if stale else 0
