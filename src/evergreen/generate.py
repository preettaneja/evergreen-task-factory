"""Task generation with a closed validation loop and automatic self-repair.

For every accepted proposal: ask the model for a spec, apply it to a scratch baseline, run the gate
ladder (cheap -> expensive), and on any failure send a structured report back to the model.
Every attempt and every gate result is logged, so repairs are evidence, not folklore.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import audit, cartographer, difficulty, dsl, gitutil, mutate, prompts, runner
from .config import Config
from .llm import LLMError, LLMRequest, Provider
from .models import Attempt, Gate, Proposal, TaskSpec


@dataclass
class Result:
    proposal: Proposal
    ok: bool
    spec: TaskSpec | None = None
    patch: str = ""
    f2p: list[str] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)
    mutation: dict = field(default_factory=dict)
    alignment: dict = field(default_factory=dict)
    difficulty: dict = field(default_factory=dict)


def _excerpts(baseline: Path, proposal: Proposal, limit: int = 9000) -> dict[str, str]:
    out = {}
    for rel in proposal.target_files:
        path = baseline / rel
        if path.exists() and path.suffix == ".py":
            text = path.read_text()
            out[rel] = text if len(text) <= limit else text[:limit] + "\n# ...[truncated]"
    return out


def _report(attempt: Attempt) -> str:
    lines = []
    for gate in attempt.gates:
        lines.append(f"[{'PASS' if gate.ok else 'FAIL'}] {gate.name}: {gate.detail}")
    return "\n".join(lines)


def evaluate(cfg: Config, spec: TaskSpec, baseline: Path, repo_map: dict, p2p: list[str],
             python: str, work: Path, mutate_cap: int | None = None) -> tuple[Attempt, dict]:
    """Run the gate ladder on one candidate spec. Returns (attempt, artifacts)."""
    attempt, art = Attempt(0), {}
    th = cfg.thresholds

    def gate(name, ok, detail="", **data):
        attempt.gates.append(Gate(name, ok, detail, data))
        return ok

    # 1. edits apply cleanly to the baseline
    sandbox = gitutil.copy_tree(baseline, work / "solution-tree")
    try:
        gitutil.apply_edits(sandbox, spec.edits)
    except gitutil.EditError as err:
        gate("edits-apply", False, str(err))
        return attempt, art
    patch = gitutil.diff(sandbox)
    if not patch.strip():
        gate("edits-apply", False, "edits produced an empty patch")
        return attempt, art
    gate("edits-apply", True, f"{patch.count(chr(10))} patch lines")
    art["patch"] = patch

    # 2. every test file parses; the tests are hermetic
    try:
        for source in spec.tests.values():
            compile(source, "<test>", "exec")
    except SyntaxError as err:
        gate("tests-compile", False, f"syntax error in tests: {err}")
        return attempt, art
    problems = audit.hermeticity(spec.tests)
    if not gate("hermetic", not problems, "; ".join(problems) or "no network/sleep/clock/subprocess use"):
        return attempt, art

    # 3. nop: tests present, solution absent -> every feature test must fail, nothing regresses
    nop_repo = gitutil.copy_tree(baseline, work / "nop-tree")
    for path, content in spec.tests.items():
        (nop_repo / path).parent.mkdir(parents=True, exist_ok=True)
        (nop_repo / path).write_text(content)
    targets = sorted(spec.tests)
    nop_passed, nop_out, _ = runner.run_suite(nop_repo, python, 300, targets)
    leaked = sorted(i for i in nop_passed if i.split("::")[0] in spec.tests)
    if not gate("nop-fails", not leaked,
                f"{len(leaked)} new test(s) already pass without the solution: {leaked[:3]}" if leaked
                else "all new tests fail (or cannot import) on the baseline"):
        return attempt, art

    # 4. oracle on the new tests only: they must all pass with the reference solution
    oracle_repo = gitutil.copy_tree(sandbox, work / "oracle-tree")
    for path, content in spec.tests.items():
        (oracle_repo / path).write_text(content)
    passed, out, code = runner.run_suite(oracle_repo, python, 300, targets)
    f2p = sorted(i for i in passed if i.split("::")[0] in spec.tests)
    tail = "\n".join(out.strip().splitlines()[-25:])
    if not gate("oracle-passes", code == 0 and len(f2p) > 0,
                f"{len(f2p)} feature tests pass" if code == 0 else f"feature tests fail with the solution:\n{tail}"):
        return attempt, art
    if not gate("enough-tests", len(f2p) >= th.min_feature_tests,
                f"{len(f2p)} feature tests (need >= {th.min_feature_tests})"):
        return attempt, art
    art["f2p"] = f2p

    # 5. determinism: the feature tests give the same result twice
    again = runner.run_suite(oracle_repo, python, 300, targets)[0]
    if not gate("deterministic", {i for i in again if i.split("::")[0] in spec.tests} == set(f2p),
                "feature tests are stable across repeated runs"):
        return attempt, art

    # 6. alignment: instruction specifies everything the tests assert
    known = set(repo_map["identifiers"])
    callables = {n for m in repo_map["modules"].values() for n in
                 [s.split("(")[0] for s in m["functions"]] + [s.split("(")[0] for c in m["classes"].values() for s in c]}
    al = audit.alignment(spec.instruction, spec.tests, known, callables)
    art["alignment"] = al
    detail = f"{al['score']:.0%} of {al['total']} asserted facts are specified"
    if al["uncovered"]:
        detail += "; not specified in instruction.md: " + json.dumps(al["uncovered"][:8])
    if not gate("alignment", al["score"] >= th.alignment, detail):
        return attempt, art
    leaks = audit.leakage(spec.instruction, patch)
    if not gate("no-solution-leak", not leaks, f"instruction copies solution lines: {leaks[:2]}" if leaks
                else "instruction does not paste the implementation"):
        return attempt, art

    # 7. full regression: oracle must not break any existing test (the pass_to_pass set)
    full_passed, _, _ = runner.run_suite(oracle_repo, python, 900)
    broken = [t for t in p2p if t not in full_passed]
    if not gate("regression", not broken, f"{len(broken)} existing tests broke: {broken[:3]}" if broken
                else f"all {len(p2p)} existing tests still pass"):
        return attempt, art

    # 8. mutation testing: do the tests detect a deliberately broken solution?
    mut = mutate.run_mutation(baseline, patch, spec.tests, mutate_cap or cfg.factory.mutation_cap,
                              cfg.factory.mutation_seed, python)
    art["mutation"] = mut
    survivors = "; ".join(f"{s['file']}:{s['line']} ({s['op']})" for s in mut["survivors"][:6])
    gate("mutation", mut["score"] >= th.mutation_score,
         f"mutation score {mut['score']:.0%} ({mut['killed']}/{mut['total']} mutants killed)"
         + (f"; surviving mutants: {survivors}" if survivors else ""))
    return attempt, art


def generate_task(cfg: Config, proposal: Proposal, provider: Provider, budget, baseline: Path,
                  repo_map: dict, p2p: list[str], python: str, log=print) -> Result:
    work = cfg.work_dir / proposal.slug
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    map_text = cartographer.render_for_prompt(repo_map)
    system, user = prompts.generate_prompt(proposal, map_text, _excerpts(baseline, proposal))
    key, previous = f"generate/{proposal.slug}", ""
    result = Result(proposal, False)
    for round_no in range(cfg.factory.max_repair_rounds + 1):
        try:
            resp = provider.complete(LLMRequest(key, system, user, cfg.llm.max_tokens))
        except LLMError as err:
            result.attempts.append(Attempt(round_no, [Gate("model-unavailable", False, str(err))]))
            log(f"  attempt {round_no}: no model response ({err})")
            break
        budget.charge(resp, key)
        previous = resp.text
        try:
            spec = dsl.parse_spec(resp.text, proposal.slug)
        except dsl.SpecError as err:
            attempt = Attempt(round_no, [Gate("format", False, str(err))])
            spec = None
        else:
            attempt, art = evaluate(cfg, spec, baseline, repo_map, p2p, python, work)
            attempt.number = round_no
            if attempt.ok:
                result.spec, result.patch, result.f2p = spec, art["patch"], art["f2p"]
                result.mutation, result.alignment = art["mutation"], art["alignment"]
                result.difficulty = difficulty.estimate(art["patch"], len(art["f2p"]), spec.instruction)
        result.attempts.append(attempt)
        log(f"  attempt {round_no}: " + ("OK" if attempt.ok else f"FAIL at {attempt.first_failure.name}"))
        if attempt.ok:
            result.ok = True
            break
        system, user = prompts.repair_prompt(proposal, previous, _report(attempt), round_no + 1)
        key = f"generate/{proposal.slug}.repair{round_no + 1}"
    return result
