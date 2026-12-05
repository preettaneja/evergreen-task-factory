"""Static audits of a candidate task.

* alignment   every fact the tests assert (error text, new public names) must be specified in
              instruction.md. This removes the classic failure of agentic benchmarks: tests that
              demand behaviour the instruction never mentioned.
* leakage     the instruction must not paste the reference implementation.
* hermeticity tests must not depend on network, sleeping, wall-clock time or subprocesses.
"""

from __future__ import annotations

import ast
import re

_HERMETIC_BAD = re.compile(r"\b(socket|urllib\.request|requests|http\.client|time\.sleep|time\.time|"
                           r"datetime\.now|datetime\.utcnow|subprocess|random\.)\b")
# Python-stdlib / pytest / test-harness names that are never part of the feature under test
_IGNORED_NAMES = {"invoke", "input", "output", "exit_code", "match", "args", "obj", "catch_exceptions",
                  "standalone_mode", "prog_name", "env", "color", "monkeypatch", "capsys", "runner"}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _shape(s: str) -> str:
    """Quoted values replaced by a placeholder, so one documented message template covers its instances."""
    return re.sub(r"'[^']*'", "'_'", _norm(s))


def _keep(text: str) -> bool:
    text = text.strip()
    return len(text) >= 4 and bool(re.search(r"[A-Za-z]", text)) and "\n" not in text


def _direct_strings(node: ast.AST) -> list[str]:
    """String literals that are the *expected value* itself: a bare constant, the literal parts of an
    f-string, or the elements of a literal collection. Call arguments (test inputs) are not included."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        found = [node.value]
    elif isinstance(node, ast.JoinedStr):
        found = [v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)]
    elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        found = [s for e in node.elts for s in _direct_strings(e)]
    else:
        found = []
    return [s.strip() for s in found if _keep(s)]


def _asserted_strings(tree: ast.AST) -> list[str]:
    """Expected outputs the tests compare against: operands of ==, in, ... and endswith/count args."""
    frags = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            for sub in ast.walk(node.test):
                if isinstance(sub, ast.Compare):
                    # A negative assertion can only fail if the agent *emits* the text, so the instruction
                    # does not need to specify it.
                    if any(isinstance(op, (ast.NotIn, ast.IsNot, ast.NotEq)) for op in sub.ops):
                        continue
                    for operand in [sub.left, *sub.comparators]:
                        frags += _direct_strings(operand)
                elif (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute)
                      and sub.func.attr in {"endswith", "startswith", "count"}):
                    for arg in sub.args:
                        frags += _direct_strings(arg)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "raises":
            for kw in node.keywords:
                if kw.arg == "match":
                    frags += _direct_strings(kw.value)
    return frags


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3}


def _defined_words(tree: ast.AST) -> set[str]:
    """Vocabulary the test file defines itself (its own commands, options and echoed output),
    gathered outside assert statements and ignoring test function names."""
    words: set[str] = set()

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.Assert):
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in node.body + node.decorator_list:
                visit(child)
            words.update(_words(node.name) if not node.name.startswith("test") else set())
            return
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                words.update(_words(node.value))
            elif isinstance(node.value, (bool, type(None))):
                words.add(str(node.value).lower())
        elif isinstance(node, ast.Name):
            words.update(_words(node.id))
        elif isinstance(node, ast.Attribute):
            words.update(_words(node.attr))
        elif isinstance(node, (ast.arg, ast.keyword)):
            words.update(_words(getattr(node, "arg", None) or ""))
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(tree)
    return words


def _new_names(tree: ast.AST, known: set[str], known_callables: set[str]) -> set[str]:
    """Names that look like new public Click API used by the tests."""
    local = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            local.add(node.name)
        elif isinstance(node, ast.arg):
            local.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            local.add(node.id)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "click":
            names.add(node.attr)
        if isinstance(node, ast.Call):
            callee = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if callee in known_callables:
                names.update(kw.arg for kw in node.keywords if kw.arg)
    return {n for n in names if n not in known and n not in local and n not in _IGNORED_NAMES}


def alignment(instruction: str, tests: dict[str, str], known_identifiers: set[str],
              known_callables: set[str]) -> dict:
    text = _norm(instruction)
    facts: list[tuple[str, str]] = []
    for source in tests.values():
        tree = ast.parse(source)
        defined = _defined_words(tree)
        facts += [("asserted text", s) for s in _asserted_strings(tree)
                  if not _words(s) <= defined]
        facts += [("new name", n) for n in sorted(_new_names(tree, known_identifiers, known_callables))]
    seen, uncovered, total = set(), [], 0
    for kind, fact in facts:
        if (kind, fact) in seen:
            continue
        seen.add((kind, fact))
        total += 1
        if _norm(fact) not in text and _shape(fact) not in _shape(text):
            uncovered.append({"kind": kind, "fact": fact})
    covered = total - len(uncovered)
    return {"score": round(covered / total, 3) if total else 1.0, "total": total,
            "uncovered": uncovered}


def leakage(instruction: str, patch: str, min_chars: int = 35) -> list[str]:
    text = _norm(instruction)
    leaks = []
    for line in patch.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            code = line[1:].strip()
            if len(code) >= min_chars and not code.startswith(("#", '"""')) and _norm(code) in text:
                leaks.append(code[:100])
    return leaks


def hermeticity(tests: dict[str, str]) -> list[str]:
    problems = []
    for path, source in tests.items():
        for number, line in enumerate(source.splitlines(), 1):
            m = _HERMETIC_BAD.search(line)
            if m:
                problems.append(f"{path}:{number}: `{m.group(1)}` makes the test non-hermetic")
    return problems
