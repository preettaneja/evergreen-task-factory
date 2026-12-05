"""Diversity gate: tasks must differ in behaviour, rules or interactions, not just wording.

Two independent signals, both deterministic and dependency-free:
* TF-IDF cosine similarity over title + summary + symbols (semantic overlap), and
* footprint overlap (Jaccard of touched files) *within the same behavioural category*.
After generation the same idea is re-measured on the real patches, not the proposals.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from .models import Proposal

_STOP = set("the a an and or of to in for with that this is are be as by on it its from at when "
            "if not no new any each into so than then which can may should must will you your "
            "click option options command commands value values".split())


def tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9_]{2,}", text.lower()) if w not in _STOP]


def tfidf(docs: list[list[str]]) -> list[dict[str, float]]:
    df = Counter(t for d in docs for t in set(d))
    n = len(docs)
    vectors = []
    for d in docs:
        tf = Counter(d)
        vectors.append({t: (c / max(len(d), 1)) * (math.log((1 + n) / (1 + df[t])) + 1) for t, c in tf.items()})
    return vectors


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def jaccard(a, b) -> float:
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def text_of(p: Proposal) -> str:
    return " ".join([p.title, p.summary, " ".join(p.symbols)])


def similarity_matrix(texts: list[str]) -> list[list[float]]:
    vectors = tfidf([tokens(t) for t in texts])
    return [[round(cosine(a, b), 3) for b in vectors] for a in vectors]


def select(proposals: list[Proposal], n: int, max_sim: float) -> list[Proposal]:
    """Greedy selection in model-ranked order. Mutates status/reasons on every proposal."""
    live = [p for p in proposals if p.status != "rejected"]
    vectors = dict(zip((p.slug for p in live), tfidf([tokens(text_of(p)) for p in live])))
    accepted: list[Proposal] = []
    for p in live:
        if len(accepted) >= n:
            p.status, p.reasons = "rejected", [f"not needed: {n} distinct tasks already selected"]
            continue
        clash = None
        for q in accepted:
            sim = cosine(vectors[p.slug], vectors[q.slug])
            overlap = jaccard(p.target_files, q.target_files)
            if sim >= max_sim:
                clash = f"too similar to `{q.slug}` (text similarity {sim:.2f} >= {max_sim})"
            elif p.category == q.category and overlap >= 0.5:
                clash = (f"same category `{p.category}` and {overlap:.0%} file overlap with "
                         f"`{q.slug}`; would not be a substantively different task")
            if clash:
                break
        if clash:
            p.status, p.reasons = "rejected", [clash]
        else:
            p.status = "accepted"
            accepted.append(p)
    return accepted


def patch_footprint(patch: str) -> set[str]:
    """Identifiers and files introduced by a reference solution (post-generation measure)."""
    added = set()
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            added.add("file:" + line[6:])
        elif line.startswith("+") and not line.startswith("+++"):
            added.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", line))
    return added


def patch_distinctness(patches: dict[str, str]) -> dict[str, dict[str, float]]:
    prints = {k: patch_footprint(v) for k, v in patches.items()}
    return {a: {b: round(jaccard(prints[a], prints[b]), 3) for b in prints} for a in prints}
