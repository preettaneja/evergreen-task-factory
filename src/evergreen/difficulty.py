"""Transparent, reproducible difficulty estimate (no model in the loop).

score = 0.05*added_lines + 1.5*files + 1.0*hunks + 0.25*tests + 0.002*instruction_chars
        + 0.10*branch_tokens(added code)
tiers: easy < 7, medium < 12, hard otherwise. Empirical calibration against real agents is
available through `evergreen calibrate` (Harbor, needs a model key) and recorded separately.
"""

from __future__ import annotations

import re

_BRANCH = re.compile(r"\b(if|elif|for|while|try|except|raise|and|or|not|return)\b")


def estimate(patch: str, n_tests: int, instruction: str) -> dict:
    added = [ln[1:] for ln in patch.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    code = [ln for ln in added if ln.strip() and not ln.strip().startswith(("#", '"""', ":param", "..", "``"))]
    files = len({ln for ln in patch.splitlines() if ln.startswith("+++ b/")})
    hunks = sum(1 for ln in patch.splitlines() if ln.startswith("@@"))
    branches = sum(len(_BRANCH.findall(ln)) for ln in code)
    score = (0.05 * len(code) + 1.5 * files + 1.0 * hunks + 0.25 * n_tests
             + 0.002 * len(instruction) + 0.10 * branches)
    tier = "easy" if score < 7 else "medium" if score < 12 else "hard"
    return {"difficulty": tier, "difficulty_score": round(score, 2), "solution_added_lines": len(code),
            "solution_files": files, "solution_hunks": hunks, "feature_tests": n_tests}
