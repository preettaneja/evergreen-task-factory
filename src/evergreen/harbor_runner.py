"""Run the official Harbor validation matrix (real containers) and assert the expected rewards.

    nop    harbor run -p <task> -a nop    -k 1 -o <out> --no-delete -y   -> reward 0.0
    oracle harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y   -> reward 1.0

Requires Docker and `pip install "harbor==0.25.*"`. This is what the CI matrix executes.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .config import Config

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def _rewards(out_dir: Path) -> list[float]:
    values = []
    for f in sorted(out_dir.rglob("reward.txt")):
        try:
            values.append(float(f.read_text().strip()))
        except ValueError:
            pass
    return values


def run_one(task: Path, kind: str, out_root: Path) -> dict:
    out = out_root / task.name / kind
    shutil.rmtree(out, ignore_errors=True)
    cmd = ["harbor", "run", "-p", str(task), "-a", kind, "-k", "1", "-o", str(out), "--no-delete", "-y"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    rewards = _rewards(out)
    ok = proc.returncode == 0 and rewards == [EXPECTED[kind]]
    return {"task": task.name, "kind": kind, "ok": ok, "rewards": rewards, "returncode": proc.returncode,
            "tail": (proc.stdout + proc.stderr)[-1200:]}


def check_all(cfg: Config, only: list[str] | None = None) -> int:
    if shutil.which("harbor") is None or shutil.which("docker") is None:
        print("harbor and docker are required: pip install 'harbor==0.25.*' and start Docker")
        return 2
    out_root = cfg.reports_dir / "harbor"
    results = []
    for task in sorted(p for p in cfg.tasks_dir.iterdir() if (p / "task.toml").exists()):
        if only and task.name not in only:
            continue
        for kind in ("nop", "oracle"):
            res = run_one(task, kind, out_root)
            results.append(res)
            print(f"{task.name:34} {kind:6} reward={res['rewards']} {'ok' if res['ok'] else 'FAILED'}")
            if not res["ok"]:
                print(res["tail"])
    cfg.reports_dir.mkdir(exist_ok=True)
    name = "harbor-" + ("-".join(only) if only else "all") + ".json"
    (cfg.reports_dir / name).write_text(json.dumps(results, indent=2))
    return 0 if results and all(r["ok"] for r in results) else 1
