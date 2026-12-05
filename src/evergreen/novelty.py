"""Novelty guard: a proposed feature must not already exist anywhere upstream.

The brief requires that generated features "must not exist upstream". We enforce that three ways:
the symbol is absent at the baseline commit, absent at the newest upstream revision (so the
feature has not landed since), and the upstream changelog does not mention it.
"""

from __future__ import annotations

import re
from pathlib import Path

from .models import Proposal


def _grep(root: Path, pattern: re.Pattern, subdir: str, suffixes=(".py",)) -> list[dict]:
    hits = []
    base = root / subdir
    for path in sorted(base.rglob("*")):
        if path.suffix not in suffixes or not path.is_file():
            continue
        for number, line in enumerate(path.read_text(errors="ignore").splitlines(), 1):
            if pattern.search(line):
                hits.append({"file": str(path.relative_to(root)), "line": number,
                             "text": line.strip()[:120]})
                if len(hits) >= 3:
                    return hits
    return hits


def check(proposal: Proposal, baseline: Path, upstream_head: Path | None, src_dir: str) -> tuple[bool, list[str], dict]:
    reasons, evidence = [], {}
    for symbol in proposal.symbols:
        pattern = re.compile(rf"\b{re.escape(symbol)}\b")
        at_base = _grep(baseline, pattern, src_dir)
        if at_base:
            reasons.append(f"`{symbol}` already exists at the baseline commit")
            evidence[symbol] = {"where": "baseline", "hits": at_base}
            continue
        if upstream_head is not None:
            at_head = _grep(upstream_head, pattern, src_dir)
            if at_head:
                reasons.append(f"`{symbol}` has landed upstream since the baseline (contamination risk)")
                evidence[symbol] = {"where": "upstream-head", "hits": at_head}
                continue
            changelog = upstream_head / "CHANGES.md"
            code_mention = re.compile(rf"`[^`\n]*\b{re.escape(symbol)}\b[^`\n]*`")
            if changelog.exists() and code_mention.search(changelog.read_text(errors="ignore")):
                reasons.append(f"`{symbol}` appears as code in the upstream changelog")
                evidence[symbol] = {"where": "changelog"}
    return (not reasons), reasons, evidence
