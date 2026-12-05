"""Typed configuration loaded from evergreen.toml."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RepoCfg:
    name: str = "pallets/click"
    url: str = "https://github.com/pallets/click.git"
    tag: str = "8.5.1"
    commit: str = ""
    package: str = "click"
    src_dir: str = "src/click"
    tests_dir: str = "tests"
    license: str = "BSD-3-Clause"
    python_image: str = "python:3.12-slim-bookworm"
    pytest_version: str = "9.2.0"


@dataclass
class FactoryCfg:
    tasks: int = 5
    max_repair_rounds: int = 3
    mutation_cap: int = 40
    mutation_seed: int = 1337


@dataclass
class Thresholds:
    mutation_score: float = 0.60
    alignment: float = 0.90
    max_text_similarity: float = 0.45
    min_feature_tests: int = 4


@dataclass
class LLMCfg:
    provider: str = "replay"
    model: str = "claude-sonnet-5-5"
    max_tokens: int = 8000
    max_calls: int = 40


@dataclass
class SiteCfg:
    github: str = ""
    title: str = "Evergreen Task Factory"

    @property
    def repo_url(self) -> str:
        return f"https://github.com/{self.github}" if self.github else ""


@dataclass
class Config:
    root: Path = field(default_factory=Path.cwd)
    repo: RepoCfg = field(default_factory=RepoCfg)
    factory: FactoryCfg = field(default_factory=FactoryCfg)
    thresholds: Thresholds = field(default_factory=Thresholds)
    llm: LLMCfg = field(default_factory=LLMCfg)
    site: SiteCfg = field(default_factory=SiteCfg)

    @property
    def cache_dir(self) -> Path:
        return self.root / ".cache"

    @property
    def work_dir(self) -> Path:
        return self.root / "work"

    @property
    def tasks_dir(self) -> Path:
        return self.root / "tasks"

    @property
    def reports_dir(self) -> Path:
        return self.root / "reports"

    @property
    def cassette_dir(self) -> Path:
        return self.root / "cassettes"


def _fill(obj, data: dict):
    for key, value in data.items():
        if hasattr(obj, key):
            setattr(obj, key, value)
    return obj


def load_config(root: Path | str = ".", path: str | None = None) -> Config:
    root = Path(root).resolve()
    cfg = Config(root=root)
    toml_path = Path(path) if path else root / "evergreen.toml"
    if toml_path.exists():
        data = tomllib.loads(toml_path.read_text())
        _fill(cfg.repo, data.get("repo", {}))
        _fill(cfg.factory, data.get("factory", {}))
        _fill(cfg.thresholds, data.get("thresholds", {}))
        _fill(cfg.llm, data.get("llm", {}))
        _fill(cfg.site, data.get("site", {}))
    return cfg
