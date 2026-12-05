"""Diff-aware AST mutation testing.

Proves that the new tests actually detect broken implementations (the brief strongly recommends
this). Mutants are generated only on lines the reference solution added or changed, so the score
measures exactly the code the task is about. Operators are classic: relational/boolean/arithmetic
swaps, constant tweaks, return-value removal, raise removal, call-statement deletion, branch negation.
"""

from __future__ import annotations

import ast
import random
import shutil
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from . import gitutil, runner

_CMP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE,
        ast.LtE: ast.Gt, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
_BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult,
        ast.Mod: ast.Mult}


@dataclass
class Mutant:
    file: str
    line: int
    op: str
    status: str = "pending"  # killed | survived | invalid


class _Mutator(ast.NodeTransformer):
    """Counts mutation sites; applies the one whose index equals `target` (or only counts)."""

    def __init__(self, lines: set[int], target: int | None):
        self.lines, self.target, self.n = lines, target, -1
        self.applied: tuple[int, str] | None = None

    def _hit(self, node, op: str) -> bool:
        if getattr(node, "lineno", None) not in self.lines:
            return False
        self.n += 1
        if self.target == self.n:
            self.applied = (node.lineno, op)
            return True
        return False

    # annotations and docstrings are not behaviour
    def visit_arg(self, node):
        return node

    def visit_FunctionDef(self, node):
        returns, node.returns = node.returns, None
        self.generic_visit(node)
        node.returns = returns
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_AnnAssign(self, node):
        if node.value is not None:
            node.value = self.visit(node.value)
        return node

    def visit_Expr(self, node):
        if isinstance(node.value, ast.Constant):
            return node  # docstring
        node = self.generic_visit(node)
        if isinstance(node.value, ast.Call) and self._hit(node, "delete call statement"):
            return ast.copy_location(ast.Pass(), node)
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        op = type(node.ops[0])
        if op in _CMP and self._hit(node, f"{op.__name__} -> {_CMP[op].__name__}"):
            node.ops[0] = _CMP[op]()
        return node

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        if self._hit(node, "and <-> or"):
            node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Not) and self._hit(node, "remove `not`"):
            return node.operand
        return node

    def visit_BinOp(self, node):
        self.generic_visit(node)
        op = type(node.op)
        if op in _BIN and self._hit(node, f"{op.__name__} -> {_BIN[op].__name__}"):
            node.op = _BIN[op]()
        return node

    def visit_Constant(self, node):
        v = node.value
        if isinstance(v, bool):
            return ast.copy_location(ast.Constant(not v), node) if self._hit(node, "flip bool") else node
        if isinstance(v, int) and self._hit(node, f"{v} -> {v + 1}"):
            return ast.copy_location(ast.Constant(v + 1), node)
        if isinstance(v, str) and len(v) > 1 and self._hit(node, "alter string"):
            return ast.copy_location(ast.Constant("XX" + v), node)
        return node

    def visit_Return(self, node):
        self.generic_visit(node)
        if node.value is not None and not (isinstance(node.value, ast.Constant) and node.value.value is None):
            if self._hit(node, "return None"):
                return ast.copy_location(ast.Return(ast.Constant(None)), node)
        return node

    def visit_Raise(self, node):
        self.generic_visit(node)
        if self._hit(node, "remove raise"):
            return ast.copy_location(ast.Pass(), node)
        return node

    def visit_If(self, node):
        self.generic_visit(node)
        if not isinstance(node.test, (ast.Compare, ast.BoolOp, ast.UnaryOp)) and self._hit(node, "negate condition"):
            node.test = ast.copy_location(ast.UnaryOp(ast.Not(), node.test), node)
        return node


def enumerate_sites(source: str, lines: set[int]) -> list[tuple[int, str]]:
    """List (line, operator) for every mutation site, in deterministic order."""
    sites = []
    probe = _Mutator(lines, None)
    probe.visit(ast.parse(source))
    for k in range(probe.n + 1):
        m = _Mutator(lines, k)
        m.visit(ast.parse(source))
        if m.applied:
            sites.append((k, *m.applied))
    return [(k, line, op) for k, line, op in sites]


def mutate_source(source: str, lines: set[int], index: int) -> tuple[str, tuple[int, str]] | None:
    m = _Mutator(lines, index)
    tree = m.visit(ast.parse(source))
    if not m.applied:
        return None
    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n", m.applied


def run_mutation(baseline: Path, patch: str, tests: dict[str, str], cap: int, seed: int,
                 python: str, per_run_timeout: int = 90) -> dict:
    """Apply patch + feature tests to a scratch copy, then mutate the solution's changed lines."""
    work = Path(tempfile.mkdtemp(prefix="evg-mut-"))
    try:
        repo = gitutil.copy_tree(baseline, work / "repo")
        (work / "p.patch").write_text(patch)
        gitutil.run(["git", "apply", "--whitespace=nowarn", str(work / "p.patch")], cwd=repo)
        for path, content in tests.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(content)
        targets = sorted(tests)
        base_ok = runner.run_suite(repo, python, per_run_timeout, targets, ["-x"])[2] == 0
        if not base_ok:
            return {"score": 0.0, "total": 0, "killed": 0, "survivors": [],
                    "error": "feature tests do not pass on the unmutated solution"}
        changed = {f: l for f, l in gitutil.changed_lines(patch).items() if f.endswith(".py") and l}
        all_sites = []
        for file, lines in changed.items():
            src = (repo / file).read_text()
            all_sites += [(file, k, line, op) for k, line, op in enumerate_sites(src, lines)]
        rng = random.Random(seed)
        chosen = sorted(rng.sample(all_sites, cap)) if len(all_sites) > cap else all_sites
        mutants: list[Mutant] = []
        for file, k, line, op in chosen:
            original = (repo / file).read_text()
            res = mutate_source(original, changed[file], k)
            mutant = Mutant(file, line, op)
            if res is None or res[0] == original:
                mutant.status = "invalid"
                mutants.append(mutant)
                continue
            try:
                compile(res[0], file, "exec")
                (repo / file).write_text(res[0])
                code = runner.run_suite(repo, python, per_run_timeout, targets, ["-x"])[2]
                mutant.status = "survived" if code == 0 else "killed"
            except SyntaxError:
                mutant.status = "invalid"
            finally:
                (repo / file).write_text(original)
            mutants.append(mutant)
        valid = [m for m in mutants if m.status != "invalid"]
        killed = sum(m.status == "killed" for m in valid)
        return {"score": round(killed / len(valid), 3) if valid else 0.0, "total": len(valid),
                "killed": killed, "sites_available": len(all_sites),
                "survivors": [asdict(m) for m in valid if m.status == "survived"],
                "mutants": [asdict(m) for m in mutants]}
    finally:
        shutil.rmtree(work, ignore_errors=True)
