"""Tiny line-oriented format that models emit and cassettes store.

Chosen over JSON because source code needs no escaping, so model output stays diffable
and a recorded cassette is readable in a pull request.

    ### PROPOSAL            key: value lines (slug, title, category, target_files, symbols, summary)
    ### META                 title / summary lines
    ### INSTRUCTION         markdown shown to the agent being evaluated
    ### EDIT <path>          one or more SEARCH/REPLACE blocks against the baseline commit
    ### TEST <path>          a complete test file
"""

from __future__ import annotations

import re

from .models import CATEGORIES, Edit, Proposal, TaskSpec


class SpecError(ValueError):
    """Raised when model output does not follow the format. The message is fed back for repair."""


_HEADER = re.compile(r"^### (PROPOSAL|META|INSTRUCTION|EDIT .+|TEST .+)$", re.M)
_BLOCK = re.compile(r"<<<<<<< SEARCH\n(.*?)\n?=======\n(.*?)\n?>>>>>>> REPLACE", re.S)


def strip_cassette_header(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if not ln.startswith("#!")).strip("\n") + "\n"


def _sections(text: str) -> list[tuple[str, str]]:
    text = strip_cassette_header(text)
    marks = list(_HEADER.finditer(text))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((m.group(1), text[m.end() : end].strip("\n")))
    return out


def _kv(body: str) -> dict[str, str]:
    data = {}
    for line in body.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            data[key.strip().lower()] = value.strip()
    return data


def _csv(value: str) -> list[str]:
    return [p.strip() for p in value.split(",") if p.strip()]


def parse_proposals(text: str) -> list[Proposal]:
    proposals = []
    for head, body in _sections(text):
        if head != "PROPOSAL":
            continue
        kv = _kv(body)
        missing = [k for k in ("slug", "title", "category", "summary") if not kv.get(k)]
        if missing:
            raise SpecError(f"PROPOSAL block is missing fields: {', '.join(missing)}")
        if kv["category"] not in CATEGORIES:
            raise SpecError(f"category {kv['category']!r} is not one of {', '.join(CATEGORIES)}")
        proposals.append(
            Proposal(
                slug=kv["slug"],
                title=kv["title"],
                category=kv["category"],
                summary=kv["summary"],
                target_files=_csv(kv.get("target_files", "")),
                symbols=_csv(kv.get("symbols", "")),
            )
        )
    if not proposals:
        raise SpecError("no ### PROPOSAL blocks found")
    return proposals


def parse_edit_blocks(path: str, body: str) -> list[Edit]:
    blocks = _BLOCK.findall(body)
    if not blocks:
        raise SpecError(f"EDIT {path}: no <<<<<<< SEARCH / ======= / >>>>>>> REPLACE block found")
    return [Edit(path, s, r) for s, r in blocks]


def parse_spec(text: str, slug: str) -> TaskSpec:
    meta, instruction, edits, tests = {}, "", [], {}
    for head, body in _sections(text):
        if head == "META":
            meta = _kv(body)
        elif head == "INSTRUCTION":
            instruction = body.strip() + "\n"
        elif head.startswith("EDIT "):
            edits += parse_edit_blocks(head[5:].strip(), body)
        elif head.startswith("TEST "):
            tests[head[5:].strip()] = body.strip("\n") + "\n"
    problems = []
    if not instruction.strip():
        problems.append("missing ### INSTRUCTION section")
    if not edits:
        problems.append("missing ### EDIT section(s)")
    if not tests:
        problems.append("missing ### TEST section(s)")
    for path in tests:
        if not path.startswith("tests/") or not path.endswith(".py"):
            problems.append(f"TEST path {path!r} must be tests/<name>.py")
    for edit in edits:
        if edit.file.startswith("tests/"):
            problems.append(f"EDIT {edit.file}: the reference solution must not touch tests/")
    if problems:
        raise SpecError("; ".join(problems))
    return TaskSpec(
        slug=slug,
        title=meta.get("title", slug),
        summary=meta.get("summary", ""),
        instruction=instruction,
        edits=edits,
        tests=tests,
        raw=text,
    )
