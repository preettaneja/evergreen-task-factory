"""`evergreen` command line interface."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__, provenance
from .config import load_config


def _cfg(args):
    cfg = load_config(args.root, args.config)
    if getattr(args, "provider", None):
        cfg.llm.provider = args.provider
    if getattr(args, "model", None):
        cfg.llm.model = args.model
    return cfg


def cmd_doctor(args) -> int:
    ok = True
    checks = [("python >= 3.11", sys.version_info >= (3, 11), sys.version.split()[0]),
              ("git", shutil.which("git") is not None, shutil.which("git") or "missing"),
              ("pytest importable", subprocess.run([sys.executable, "-m", "pytest", "--version"],
                                                   capture_output=True).returncode == 0, "needed for local validation"),
              ("docker (optional, Harbor runs)", shutil.which("docker") is not None, shutil.which("docker") or "missing"),
              ("harbor 0.25.x (optional)", shutil.which("harbor") is not None, shutil.which("harbor") or "missing")]
    for name, good, detail in checks:
        optional = "optional" in name
        print(f"{'ok ' if good else ('-- ' if optional else 'ERR')} {name}: {detail}")
        ok &= good or optional
    return 0 if ok else 1


def cmd_run(args) -> int:
    from . import pipeline, report
    cfg = _cfg(args)
    run = pipeline.run_all(cfg, record=args.record)
    report.write_all(cfg, run)
    print(f"\n{'PASS' if run['ok'] else 'FAIL'}: {len(run['tasks'])} tasks, root {run['manifest']['merkle_root'][:16]}")
    return 0 if run["ok"] else 1


def cmd_validate(args) -> int:
    """Re-run nop/oracle on the tasks already on disk with the local runner."""
    from . import pipeline, runner
    cfg = _cfg(args)
    env = pipeline.prepare(cfg)
    bad = 0
    for task in sorted(p for p in cfg.tasks_dir.iterdir() if (p / "task.toml").exists()):
        res = runner.validate_both(task, env["baseline"])
        print(f"{task.name}: nop={res['nop'].get('reward')} oracle={res['oracle'].get('reward')} "
              f"{'ok' if res['ok'] else 'FAILED'}")
        bad += not res["ok"]
    return 1 if bad else 0


def cmd_harbor(args) -> int:
    from . import harbor_runner
    cfg = _cfg(args)
    return harbor_runner.check_all(cfg, only=args.task)


def cmd_verify_manifest(args) -> int:
    problems = provenance.verify(_cfg(args))
    print("manifest OK" if not problems else "\n".join(problems))
    return 1 if problems else 0


def cmd_drift(args) -> int:
    from . import drift
    return drift.run(_cfg(args))


def cmd_report(args) -> int:
    from . import report
    cfg = _cfg(args)
    report.write_all(cfg, json.loads((cfg.reports_dir / "run.json").read_text()))
    print("wrote reports/REPORT.md and docs/")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="evergreen", description=__doc__)
    ap.add_argument("--version", action="version", version=f"evergreen {__version__}")
    ap.add_argument("--root", default=".")
    ap.add_argument("--config", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="check the local environment").set_defaults(fn=cmd_doctor)
    r = sub.add_parser("run", help="full pipeline: propose, generate, validate, report")
    r.add_argument("--provider", choices=["replay", "anthropic", "openai"])
    r.add_argument("--model")
    r.add_argument("--record", action="store_true", help="write live model output to cassettes/")
    r.set_defaults(fn=cmd_run)
    sub.add_parser("validate", help="nop/oracle on tasks/ with the local runner").set_defaults(fn=cmd_validate)
    h = sub.add_parser("harbor", help="nop/oracle through Harbor in Docker")
    h.add_argument("--task", action="append")
    h.set_defaults(fn=cmd_harbor)
    sub.add_parser("verify-manifest", help="verify tasks/MANIFEST.json").set_defaults(fn=cmd_verify_manifest)
    sub.add_parser("drift", help="detect stale tasks against newest upstream").set_defaults(fn=cmd_drift)
    sub.add_parser("report", help="rebuild REPORT.md and the web console").set_defaults(fn=cmd_report)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
