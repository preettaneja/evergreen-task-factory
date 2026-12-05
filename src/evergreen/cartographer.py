"""Repo cartographer: an AST map of the public API and the test layout.

The map serves three purposes: it grounds the proposer prompt, it provides the identifier
universe the novelty guard checks against, and it tells the auditor which names already
exist (so only *new* names must be specified in an instruction).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path


def _sig(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = [a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs]
    if fn.args.vararg:
        args.append("*" + fn.args.vararg.arg)
    if fn.args.kwarg:
        args.append("**" + fn.args.kwarg.arg)
    return f"{fn.name}({', '.join(a for a in args if a not in ('self', 'cls'))})"


def build_map(root: Path, src_dir: str, tests_dir: str) -> dict:
    modules, identifiers = {}, set()
    for path in sorted((root / src_dir).rglob("*.py")):
        tree = ast.parse(path.read_text())
        info = {"classes": {}, "functions": []}
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = [_sig(n) for n in node.body
                           if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                           and (not n.name.startswith("_") or n.name == "__init__")]
                info["classes"][node.name] = methods
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                info["functions"].append(_sig(node))
        modules[str(path.relative_to(root))] = info
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                identifiers.add(node.name)
            if isinstance(node, ast.arg):
                identifiers.add(node.arg)
            if isinstance(node, ast.Attribute):
                identifiers.add(node.attr)
            if isinstance(node, ast.Name):
                identifiers.add(node.id)
    tests = {}
    for path in sorted((root / tests_dir).rglob("test_*.py")):
        tree = ast.parse(path.read_text())
        tests[str(path.relative_to(root))] = sum(
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")
            for n in ast.walk(tree))
    return {"modules": modules, "tests": tests, "identifiers": sorted(identifiers)}


def render_for_prompt(repo_map: dict, limit: int = 9000) -> str:
    lines = []
    for module, info in repo_map["modules"].items():
        lines.append(f"# {module}")
        for cls, methods in info["classes"].items():
            lines.append(f"class {cls}: {', '.join(methods[:14])}")
        if info["functions"]:
            lines.append("functions: " + ", ".join(info["functions"][:20]))
    text = "\n".join(lines)
    return text if len(text) <= limit else text[:limit] + "\n...[truncated]"


def save(repo_map: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    slim = {k: v for k, v in repo_map.items() if k != "identifiers"}
    slim["identifier_count"] = len(repo_map["identifiers"])
    path.write_text(json.dumps(slim, indent=2))
