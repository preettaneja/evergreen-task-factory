"""Tamper-evident provenance: a content-addressed manifest over every emitted task.

Each task folder is hashed (path + bytes); the per-task digests roll up into a Merkle-style root.
`verify` recomputes everything, so any edited test, patch or instruction is detected. CI additionally
attests the manifest with GitHub's build-provenance action so the root is signed by the workflow run.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import Config
from .packager import digest_dir


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def root_of(tasks: dict[str, str]) -> str:
    h = hashlib.sha256()
    for slug in sorted(tasks):
        h.update(f"{slug}:{tasks[slug]}\n".encode())
    return h.hexdigest()


def build(cfg: Config, extra: dict | None = None) -> dict:
    tasks = {d.name: digest_dir(d) for d in sorted(cfg.tasks_dir.iterdir())
             if d.is_dir() and (d / "task.toml").exists()}
    cassettes = {str(p.relative_to(cfg.cassette_dir)): _sha(p)
                 for p in sorted(cfg.cassette_dir.rglob("*.txt"))}
    manifest = {
        "schema": 1,
        "generator": {"name": "evergreen-factory", "version": __version__},
        "repository": {"url": cfg.repo.url, "tag": cfg.repo.tag, "base_commit": cfg.repo.commit},
        "harbor": "0.25.x",
        "tasks": tasks,
        "cassettes": cassettes,
        "merkle_root": root_of(tasks),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **(extra or {}),
    }
    return manifest


def write(cfg: Config, extra: dict | None = None) -> dict:
    manifest = build(cfg, extra)
    (cfg.tasks_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def verify(cfg: Config) -> list[str]:
    path = cfg.tasks_dir / "MANIFEST.json"
    if not path.exists():
        return ["tasks/MANIFEST.json is missing"]
    recorded = json.loads(path.read_text())
    problems = []
    for slug, digest in recorded["tasks"].items():
        d = cfg.tasks_dir / slug
        if not d.exists():
            problems.append(f"{slug}: folder is missing")
        elif digest_dir(d) != digest:
            problems.append(f"{slug}: content digest mismatch (task was modified after generation)")
    if root_of(recorded["tasks"]) != recorded["merkle_root"]:
        problems.append("merkle_root does not match the recorded task digests")
    return problems
