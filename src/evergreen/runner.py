"""Local validation runner: the same nop/oracle semantics as Harbor, without Docker.

It executes the *shipped* ``tests/verify.py`` and ``solution/solve.sh`` of a task package against a
fresh copy of the baseline checkout, so a green local run exercises the exact verifier code Harbor
will run in the container. Harbor itself (real containers) is exercised in CI.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import gitutil


def _env(repo: Path) -> dict:
    return {"PYTHONPATH": str(repo / "src"), "REPO_DIR": str(repo), "PYTHONDONTWRITEBYTECODE": "1"}


def run_suite(repo: Path, python: str = sys.executable, timeout: int = 900,
              targets: list[str] | None = None, extra: list[str] | None = None,
              bare_path: bool = False) -> tuple[set[str], str, int]:
    """Run pytest; return (passed ids, raw output, exit code)."""
    cmd = [python, "-m", "pytest", "-p", "no:cacheprovider", "-rA", "-q", "--no-header",
           "--continue-on-collection-errors", *(extra or []), *(targets or [])]
    env = {**os.environ, **_env(repo)}
    if bare_path:  # container parity: only the interpreter's own directory, no host tools (less, vi, ...)
        env["PATH"] = str(Path(python).resolve().parent)
    try:
        proc = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return set(), "TIMEOUT", -9
    out = proc.stdout + "\n" + proc.stderr
    passed = {ln[7:].strip() for ln in out.splitlines() if ln.startswith("PASSED ")}
    return passed, out, proc.returncode


def scan_baseline(repo: Path, python: str = sys.executable, rounds: int = 2) -> dict:
    """Run the existing suite repeatedly; tests that pass every round form the regression set."""
    runs = [run_suite(repo, python) for _ in range(rounds)]
    stable = set.intersection(*(r[0] for r in runs)) if runs else set()
    union = set.union(*(r[0] for r in runs)) if runs else set()
    # Container-parity round: a test that passes on the host but fails with a bare PATH depends on
    # host tooling a slim task image will not have, so it cannot be a trustworthy regression test.
    bare = run_suite(repo, python, bare_path=True)[0]
    env_sensitive = stable - bare
    return {"passed": sorted(stable - env_sensitive), "flaky": sorted(union - stable), "rounds": rounds,
            "env_sensitive": sorted(env_sensitive), "pytest_exit_codes": [r[2] for r in runs]}


def _exec_agent(kind: str, task_dir: Path, repo: Path) -> None:
    if kind == "oracle":
        solve = task_dir / "solution" / "solve.sh"
        proc = subprocess.run(["bash", str(solve)], capture_output=True, text=True,
                              env={**os.environ, "REPO_DIR": str(repo),
                                   "SOLUTION_DIR": str(task_dir / "solution")})
        if proc.returncode != 0:
            raise RuntimeError(f"solve.sh failed: {proc.stderr.strip()[:500]}")
    # "nop" does nothing by definition


def validate(task_dir: Path, baseline: Path, kind: str, python: str = sys.executable,
             keep: Path | None = None) -> dict:
    """Run the nop or oracle check and return reward + verifier report."""
    tmp = Path(tempfile.mkdtemp(prefix=f"evg-{kind}-"))
    try:
        repo = gitutil.copy_tree(baseline, tmp / "repo")
        _exec_agent(kind, task_dir, repo)
        reward_file, report_file = tmp / "reward.txt", tmp / "report.json"
        proc = subprocess.run(
            [python, str(task_dir / "tests" / "verify.py"), "--repo", str(repo),
             "--tests-dir", str(task_dir / "tests"), "--reward", str(reward_file),
             "--report", str(report_file)],
            capture_output=True, text=True, env={**os.environ, **_env(repo)})
        if not reward_file.exists():
            return {"kind": kind, "reward": None, "error": (proc.stderr or proc.stdout)[-800:]}
        report = json.loads(report_file.read_text())
        report.update(kind=kind, reward=float(reward_file.read_text().strip()))
        if keep:
            keep.mkdir(parents=True, exist_ok=True)
            (keep / f"{kind}.log").write_text(proc.stdout)
        return report
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def validate_both(task_dir: Path, baseline: Path, python: str = sys.executable) -> dict:
    nop = validate(task_dir, baseline, "nop", python)
    oracle = validate(task_dir, baseline, "oracle", python)
    ok = nop.get("reward") == 0.0 and oracle.get("reward") == 1.0
    return {"ok": ok, "nop": nop, "oracle": oracle}
