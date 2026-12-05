"""Git plumbing: cached clone, history-sealed baseline export, edit application, diffs."""

from __future__ import annotations

import difflib
import os
import shutil
import subprocess
import tarfile
import io
from pathlib import Path

from .models import Edit

GIT_ID = ["-c", "user.name=evergreen", "-c", "user.email=evergreen@example.invalid",
          "-c", "commit.gpgsign=false"]


class EditError(RuntimeError):
    """A SEARCH/REPLACE block could not be applied. The message is fed back for repair."""


def run(cmd: list[str], cwd: Path | str | None = None, check: bool = True,
        env: dict | None = None, timeout: int | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, **(env or {})})
    if check and proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed ({proc.returncode}): {proc.stderr.strip()[:800]}")
    return proc


def ensure_clone(url: str, dest: Path) -> Path:
    """Full clone (tags + history are needed for drift detection); refreshed on reuse."""
    if (dest / ".git").exists():
        run(["git", "fetch", "-q", "--tags", "--force", "origin"], cwd=dest, check=False)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "-q", url, str(dest)])
    return dest


def resolve(clone: Path, rev: str) -> str:
    return run(["git", "rev-parse", f"{rev}^{{commit}}"], cwd=clone).stdout.strip()


def export_tree(clone: Path, rev: str, dest: Path) -> Path:
    """Export the files at `rev` (no history) into `dest`."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    raw = subprocess.run(["git", "archive", "--format=tar", rev], cwd=clone,
                         capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        tf.extractall(dest, filter="data")
    return dest


def export_baseline(clone: Path, commit: str, dest: Path) -> Path:
    """Export the tree at `commit` into a *fresh* git repo with a single commit.

    The agent therefore sees no upstream history, so it cannot read future upstream
    commits that may already contain the feature it is asked to build.
    """
    export_tree(clone, commit, dest)
    run(["git", "init", "-q"], cwd=dest)
    run(["git", "add", "-A"], cwd=dest)
    run(["git", *GIT_ID, "commit", "-q", "-m", f"baseline {commit}"], cwd=dest)
    return dest


def copy_tree(src: Path, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, symlinks=True)
    return dest


def apply_edits(root: Path, edits: list[Edit]) -> None:
    """Apply SEARCH/REPLACE edits in order. Each SEARCH must match exactly once."""
    for edit in edits:
        target = root / edit.file
        if edit.search.strip() == "" and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(edit.replace.rstrip("\n") + "\n")
            continue
        if not target.exists():
            raise EditError(f"{edit.file}: file does not exist at the baseline commit")
        text = target.read_text()
        count = text.count(edit.search)
        if count != 1:
            hint = ""
            if count == 0:
                first = edit.search.strip().splitlines()[0] if edit.search.strip() else ""
                close = difflib.get_close_matches(first.strip(), [x.strip() for x in text.splitlines()], 1, 0.6)
                hint = f" Closest existing line: {close[0]!r}." if close else ""
            raise EditError(f"{edit.file}: SEARCH block matched {count} times (need exactly 1).{hint}")
        target.write_text(text.replace(edit.search, edit.replace, 1))


def diff(root: Path) -> str:
    """Unified diff of the working tree against the baseline commit (new files included)."""
    run(["git", "add", "-A"], cwd=root)
    out = run(["git", "diff", "--cached", "--no-color", "--no-ext-diff", "HEAD"], cwd=root).stdout
    run(["git", "reset", "-q"], cwd=root)
    return out


def changed_lines(patch: str) -> dict[str, set[int]]:
    """Map file -> set of *new-side* line numbers added or modified by a unified diff."""
    result: dict[str, set[int]] = {}
    current, line_no = None, 0
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            result.setdefault(current, set())
        elif line.startswith("@@"):
            line_no = int(line.split("+")[1].split(",")[0].split(" ")[0]) - 1
        elif current and line.startswith("+") and not line.startswith("+++"):
            line_no += 1
            result[current].add(line_no)
        elif current and line.startswith(" "):
            line_no += 1
    return result
