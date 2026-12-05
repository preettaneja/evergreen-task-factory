"""Prompt builders. Replay mode ignores prompt text but records its digest, so prompt drift is visible."""

from __future__ import annotations

from .models import CATEGORIES, Proposal

SYSTEM = """You are a senior maintainer of an open-source library designing benchmark tasks for AI coding agents.
A task is a realistic NEW FEATURE (never a bug fix) that does not exist in the repository, with a reference
solution and hidden tests. Quality bar: the instruction fully specifies every behaviour the tests check
(names, signatures, error text, edge cases) without pasting the implementation; tests are hermetic,
deterministic and fail before the change; the change is non-trivial but fits one focused patch."""

PROPOSE_FORMAT = """Reply ONLY with blocks in this exact format, best candidates first:

### PROPOSAL
slug: <kebab-case id starting with the repo name>
title: <short title>
category: <one of: {categories}>
target_files: <comma separated repo paths the patch would touch>
symbols: <comma separated NEW public identifiers the feature introduces>
summary: <one sentence of observable behaviour>
"""

GENERATE_FORMAT = """Reply ONLY in this exact format.

### META
title: <title>
summary: <one sentence>
### INSTRUCTION
<markdown the agent will read: purpose, exact API, every rule and edge case, exact error messages>
### EDIT <repo path, never tests/>
<<<<<<< SEARCH
<existing lines, must match the baseline file exactly once>
=======
<replacement lines>
>>>>>>> REPLACE
### TEST tests/<new_file>.py
<complete pytest file; every test must FAIL before the change and pass after; no network, sleeping or clock>
"""


def propose_prompt(repo_name: str, tag: str, repo_map: str, n: int, extra: int = 4) -> tuple[str, str]:
    user = (f"Repository: {repo_name} at release {tag}.\nPublic API map:\n{repo_map}\n\n"
            f"Propose {n + extra} candidate features. They must be genuinely absent from the project, differ "
            f"in subsystem and in kind of behaviour (not rewordings), and be testable offline.\n\n"
            + PROPOSE_FORMAT.format(categories=", ".join(CATEGORIES)))
    return SYSTEM, user


def generate_prompt(p: Proposal, repo_map: str, excerpts: dict[str, str]) -> tuple[str, str]:
    code = "\n\n".join(f"--- {name} ---\n{text}" for name, text in excerpts.items())
    user = (f"Feature to implement: {p.title}\nCategory: {p.category}\nSummary: {p.summary}\n"
            f"Planned files: {', '.join(p.target_files)}\nNew symbols: {', '.join(p.symbols)}\n\n"
            f"API map:\n{repo_map}\n\nRelevant baseline source:\n{code}\n\n" + GENERATE_FORMAT)
    return SYSTEM, user


def repair_prompt(p: Proposal, previous: str, report: str, round_no: int) -> tuple[str, str]:
    user = (f"Your previous answer for `{p.slug}` failed validation (repair round {round_no}).\n\n"
            f"Validation report:\n{report}\n\nPrevious answer:\n{previous}\n\n"
            "Fix every reported problem and answer again in the full original format.\n\n" + GENERATE_FORMAT)
    return SYSTEM, user
