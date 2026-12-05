"""Plain data objects shared by every pipeline stage."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

CATEGORIES = (
    "parameter-type",
    "cross-parameter-rule",
    "command-dispatch",
    "interactive-io",
    "help-rendering",
)


@dataclass
class Proposal:
    slug: str
    title: str
    category: str
    summary: str
    target_files: list[str] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)
    status: str = "pending"  # pending | accepted | rejected
    reasons: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Edit:
    file: str
    search: str
    replace: str


@dataclass
class TaskSpec:
    slug: str
    title: str
    summary: str
    instruction: str
    edits: list[Edit]
    tests: dict[str, str]  # repo-relative test path -> file content
    raw: str = ""


@dataclass
class Gate:
    name: str
    ok: bool
    detail: str = ""
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Attempt:
    number: int
    gates: list[Gate] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(g.ok for g in self.gates)

    @property
    def first_failure(self) -> Gate | None:
        return next((g for g in self.gates if not g.ok), None)

    def to_dict(self) -> dict:
        return {"number": self.number, "ok": self.ok, "gates": [g.to_dict() for g in self.gates]}
