"""Stage 1: ask the model for candidate features, then filter them with deterministic gates."""

from __future__ import annotations

from pathlib import Path

from . import cartographer, diversity, dsl, novelty, prompts
from .config import Config
from .llm import LLMRequest, Provider
from .models import Proposal


def run(cfg: Config, provider: Provider, budget, baseline: Path, upstream_head: Path | None,
        repo_map: dict) -> list[Proposal]:
    system, user = prompts.propose_prompt(cfg.repo.name, cfg.repo.tag,
                                          cartographer.render_for_prompt(repo_map), cfg.factory.tasks)
    resp = provider.complete(LLMRequest("propose", system, user, cfg.llm.max_tokens))
    budget.charge(resp, "propose")
    proposals = dsl.parse_proposals(resp.text)

    for p in proposals:  # gate 1: novelty against baseline, upstream HEAD and the changelog
        ok, reasons, evidence = novelty.check(p, baseline, upstream_head, cfg.repo.src_dir)
        if not ok:
            p.status, p.reasons, p.evidence = "rejected", reasons, evidence
    # gate 2: diversity, greedy in the model's ranking order
    diversity.select(proposals, cfg.factory.tasks, cfg.thresholds.max_text_similarity)
    return proposals
