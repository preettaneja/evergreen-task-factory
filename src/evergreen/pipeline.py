"""End-to-end orchestration: prepare -> scan -> propose -> generate -> package -> validate -> report."""

from __future__ import annotations

import json
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, cartographer, diversity, gitutil, packager, propose, provenance, runner
from .config import Config
from .generate import generate_task
from .llm import Budget, make_provider


def prepare(cfg: Config, log=print) -> dict:
    log(f"[prepare] cloning {cfg.repo.name} and pinning {cfg.repo.tag}")
    clone = gitutil.ensure_clone(cfg.repo.url, cfg.cache_dir / "upstream")
    resolved = gitutil.resolve(clone, cfg.repo.tag)
    if resolved != cfg.repo.commit:
        raise SystemExit(f"tag {cfg.repo.tag} resolves to {resolved}, but evergreen.toml pins {cfg.repo.commit}")
    baseline = gitutil.export_baseline(clone, cfg.repo.commit, cfg.cache_dir / "baseline")
    head = "origin/HEAD"
    if gitutil.run(["git", "rev-parse", "--verify", "-q", head], cwd=clone, check=False).returncode != 0:
        head = "origin/main"
    upstream = gitutil.export_tree(clone, head, cfg.cache_dir / "upstream-head")
    return {"clone": clone, "baseline": baseline, "upstream_head": upstream,
            "upstream_head_commit": gitutil.resolve(clone, head)}


def scan(cfg: Config, baseline: Path, python: str, log=print) -> tuple[dict, dict]:
    repo_map = cartographer.build_map(baseline, cfg.repo.src_dir, cfg.repo.tests_dir)
    cartographer.save(repo_map, cfg.reports_dir / "repo_map.json")
    cache = cfg.cache_dir / f"baseline-tests-{cfg.repo.commit[:12]}.json"
    if cache.exists():
        base = json.loads(cache.read_text())
    else:
        log("[scan] running the existing test suite twice to establish the stable regression set")
        base = runner.scan_baseline(baseline, python)
        cache.write_text(json.dumps(base))
    if not base["passed"]:
        raise SystemExit("the baseline commit has no passing tests; cannot build regression sets")
    log(f"[scan] {len(base['passed'])} stable passing tests, {len(base['flaky'])} flaky and {len(base.get('env_sensitive', []))} host-dependent excluded")
    return repo_map, base


def run_all(cfg: Config, python: str = sys.executable, record: bool = False, log=print) -> dict:
    cfg.reports_dir.mkdir(exist_ok=True)
    env = prepare(cfg, log)
    repo_map, base = scan(cfg, env["baseline"], python, log)
    provider = make_provider(cfg.llm.provider, cfg.llm.model, cfg.cassette_dir, record)
    budget = Budget(max_calls=cfg.llm.max_calls)

    log(f"[propose] provider={provider.name}")
    proposals = propose.run(cfg, provider, budget, env["baseline"], env["upstream_head"], repo_map)
    accepted = [p for p in proposals if p.status == "accepted"]
    for p in proposals:
        log(f"  {p.status:9} {p.slug}" + (f"  <- {p.reasons[0]}" if p.reasons else ""))
    if len(accepted) < cfg.factory.tasks:
        raise SystemExit(f"only {len(accepted)} proposals survived the gates; {cfg.factory.tasks} required")

    if cfg.tasks_dir.exists():
        shutil.rmtree(cfg.tasks_dir)
    cfg.tasks_dir.mkdir()
    results, tasks = [], []
    for p in accepted:
        log(f"[generate] {p.slug}")
        res = generate_task(cfg, p, provider, budget, env["baseline"], repo_map, base["passed"], python, log)
        results.append(res)
        if not res.ok:
            log(f"  !! {p.slug} failed all {len(res.attempts)} attempts")
            continue
        meta = {"category": p.category, "feature_symbols": p.symbols,
                "mutation_score": res.mutation["score"], "alignment_score": res.alignment["score"],
                "generator": f"evergreen-factory {__version__}",
                "llm_model": provider.model if provider.name != "replay" else "cassette (replay)",
                **res.difficulty}
        task_dir = packager.package(cfg, res.spec, res.patch, res.f2p, base["passed"], meta, cfg.tasks_dir)
        log(f"[validate] {p.slug}: nop + oracle on the packaged task")
        validation = runner.validate_both(task_dir, env["baseline"], python)
        tasks.append(_task_record(res, task_dir, validation, len(base["passed"])))
        log(f"  nop={validation['nop'].get('reward')} oracle={validation['oracle'].get('reward')}")

    patches = {t["slug"]: t["patch"] for t in tasks}
    div = {"labels": [t["slug"] for t in tasks], "patch": diversity.patch_distinctness(patches),
           "proposal_text": diversity.similarity_matrix([f"{t['title']} {t['summary']}" for t in tasks])}
    manifest = provenance.write(cfg, {"llm_calls": budget.log})
    run = {
        "meta": {"version": __version__, "repo": cfg.repo.name, "tag": cfg.repo.tag,
                 "commit": cfg.repo.commit, "upstream_head": env["upstream_head_commit"],
                 "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "provider": provider.name, "model": cfg.llm.model,
                 "python": platform.python_version(), "harbor": "0.25.x",
                 "thresholds": vars(cfg.thresholds)},
        "baseline": {"stable_passing": len(base["passed"]), "flaky": len(base["flaky"]),
                     "env_sensitive": len(base.get("env_sensitive", []))},
        "proposals": [p.to_dict() for p in proposals],
        "tasks": tasks, "diversity": div,
        "llm": {"calls": budget.calls, "log": budget.log},
        "manifest": {"merkle_root": manifest["merkle_root"], "tasks": manifest["tasks"]},
        "ok": len(tasks) == cfg.factory.tasks and all(t["validation"]["ok"] for t in tasks),
    }
    (cfg.reports_dir / "run.json").write_text(json.dumps(run, indent=2))
    return run


def _task_record(res, task_dir: Path, validation: dict, p2p_n: int) -> dict:
    spec = res.spec
    return {
        "slug": spec.slug, "title": spec.title, "summary": spec.summary,
        "category": res.proposal.category, "symbols": res.proposal.symbols,
        "difficulty": res.difficulty, "feature_tests": len(res.f2p), "regression_tests": p2p_n,
        "attempts": [a.to_dict() for a in res.attempts],
        "mutation": {k: v for k, v in res.mutation.items() if k != "mutants"},
        "alignment": res.alignment,
        "validation": {"ok": validation["ok"],
                       "nop": {k: validation["nop"].get(k) for k in ("reward", "fail_to_pass", "pass_to_pass")},
                       "oracle": {k: validation["oracle"].get(k) for k in ("reward", "fail_to_pass", "pass_to_pass")}},
        "digest": packager.digest_dir(task_dir),
        "instruction": spec.instruction, "patch": res.patch,
        "tests": spec.tests, "files": sorted(str(p.relative_to(task_dir)) for p in task_dir.rglob("*") if p.is_file()),
    }
