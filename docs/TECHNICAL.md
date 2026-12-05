# Technical explanation

## Problem and approach

Agent benchmarks go stale: tasks leak into training data and stop discriminating. Evergreen makes task creation a repeatable, auditable pipeline, so a benchmark can be refreshed against a new commit instead of rewritten by hand, and every shipped task carries evidence that it is valid.

## Architecture

| Stage | Module | Role |
|---|---|---|
| Map | `cartographer.py`, `runner.py` | AST index of public symbols; baseline suite run twice to drop flaky tests |
| Propose | `propose.py`, `novelty.py`, `diversity.py` | Model proposals filtered by novelty (baseline, upstream HEAD, changelog) and diversity (TF-IDF cosine, same-category file Jaccard) |
| Generate | `generate.py`, `dsl.py`, `llm.py` | Patch and tests from a text DSL, ten-gate ladder, self-repair loop (up to 3 rounds) |
| Validate | `runner.py`, `mutate.py`, `audit.py`, `difficulty.py` | nop/oracle, diff-aware AST mutation, alignment/leakage/hermeticity auditors, difficulty estimate |
| Package | `packager.py`, `assets/verify.py` | Harbor 0.25 task directories, history-sealed Dockerfile, anti-tamper verifier |
| Seal | `provenance.py`, `drift.py` | Content-hash Merkle manifest, drift detector |
| Report | `report.py`, `web/` | `REPORT.md` and the static console in `docs/` |
| Harbor | `harbor_runner.py` | `harbor run -a nop` and `-a oracle` per task in CI |

## Key decisions

- **Text DSL instead of JSON** for model output: source code needs no escaping, and a recorded cassette is readable in a pull request.
- **Cassettes** make runs reproducible and keep CI free of model spend. The provider interface has replay, Anthropic and OpenAI backends, a call and token budget, and a recording wrapper.
- **Gates are deterministic and model-free.** The model proposes; code decides.
- **Diff-aware mutation testing** mutates only lines the reference patch changed, so the score measures whether the new tests constrain the new behaviour. Gate: at least 60% killed.
- **Alignment audit** extracts strings and new names the tests assert and checks the instruction states them, so an agent is not failed for unspecified behaviour. Gate: at least 90%.
- **Leakage audit** rejects instructions that copy lines of the reference solution.
- **History-sealed baseline**: the Dockerfile fetches the pinned commit at depth 1 and re-initialises git with a single commit, so an agent cannot read later upstream history.
- **Anti-tamper verifier**: deletes stale reward files, restores tests and config from the baseline commit, then applies only the shipped overlay before running pytest.
- **Reward**: any regression failure gives 0.0, otherwise the fraction of feature tests passing.

## Assumptions

- The repository has a pytest suite that passes at the pinned commit and Python 3.12 is acceptable.
- Features are small enough to specify in one instruction document and test hermetically.
- Upstream HEAD and its changelog are a sufficient proxy for "does not exist upstream".

## Reused components

Harbor (task format, `nop`/`oracle` agents, `harbor lint`), `pallets/click` and its test suite, pytest, and the Python standard library (`ast`, `tomllib`, `subprocess`). The web console has no dependencies.

## Models and tools declared

- Claude Sonnet 5.5 (`claude-sonnet-5-5`) authored the proposal and generation cassettes during development and the first version of the code, working in Claude Code.
- Runtime providers: replay (default), Anthropic Messages API, OpenAI Chat Completions. No other model is called.
- Tools: Python 3.12, git, Docker, Harbor 0.25.x, GitHub Actions, GitHub Pages.

## Variation strategy

Proposals are tagged with one of five categories (parameter type, cross-parameter rule, command dispatch, interactive I/O, help rendering). Selection prefers different categories and rejects same-category proposals that touch the same files. Post-generation, reference patches are compared by identifier overlap and the matrix is shown in the console.

## Limits and manual fixes

- Cassettes were written by the model in-session, not recorded from API calls. The live-provider path is untested without keys.
- During development, the `Duration` task failed a baseline test about lazy imports because `decimal` was imported at module load; the cassette was corrected to import it inside the function. Auditors were also tuned after false positives (strings defined by the tests themselves, changelog prose versus code mentions). The corrected versions are what is committed.
- Difficulty is heuristic. Calibrating it against agent pass rates would need paid model runs.
- Mutation operators are a small, fast set (comparison, arithmetic, boolean, constants, string, condition negation), not a full mutation framework.
- `harbor lint` reports one finding on every task, `shared-verifier`: the verifier runs in the agent's sandbox. That is deliberate, because the verifier must execute pytest against the agent's edited checkout. The anti-tamper steps in `verify.py` are the mitigation.
