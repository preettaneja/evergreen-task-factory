# Evergreen Task Factory

[![ci](https://github.com/preettaneja/evergreen-task-factory/actions/workflows/ci.yml/badge.svg)](https://github.com/preettaneja/evergreen-task-factory/actions/workflows/ci.yml)

A pipeline that reads a real open-source repository and manufactures **feature-development tasks for AI coding agents** in the [Harbor](https://docs.harborframework.com/tasks/overview) task format. Each task is novelty-checked against upstream, proven with Harbor's `nop` and `oracle` agents, stress-tested with mutation testing, and sealed in a tamper-evident manifest.

Built for the Innodata AI Hackathon, **Track 1: Coding Task Factory**.

Live console: <https://preettaneja.github.io/evergreen-task-factory/>

## What it produces

Five tasks against [`pallets/click`](https://github.com/pallets/click) 8.5.1 (commit `cf19179e`):

| Task | Category | Feature tests | Mutants killed |
|---|---|---|---|
| `click-duration-type` | parameter-type | 31 | 37/40 |
| `click-option-exclusive-with` | cross-parameter-rule | 13 | 22/23 |
| `click-group-aliases` | command-dispatch | 17 | 35/36 |
| `click-prompt-max-attempts` | interactive-io | 13 | 13/14 |
| `click-option-help-group` | help-rendering | 9 | 11/11 |

Each task directory is a complete Harbor package: `instruction.md`, `environment/Dockerfile`, `solution/` (reference patch), `tests/` (verifier, fail-to-pass and pass-to-pass lists, test overlay) and `task.toml`.

## How a task is made

1. **Map** - an AST cartographer indexes the pinned commit; the existing suite is run twice to find the stable regression set (2,406 tests, 0 flaky).
2. **Propose** - a model proposes features. Deterministic guards then reject anything that already exists at the baseline commit, has landed in upstream HEAD, or appears as code in the upstream changelog, and anything too similar (TF-IDF cosine, same-category file overlap) to a task already chosen. In the committed run, 3 of 8 proposals were rejected this way.
3. **Generate** - the model writes a patch (SEARCH/REPLACE edits) and tests. A ten-gate ladder checks them, and failures are fed back for self-repair: edits apply, tests compile and are hermetic, `nop` fails, `oracle` passes, enough tests, deterministic, instruction/test alignment, no solution leakage, full regression suite, mutation score.
4. **Package and seal** - Harbor package, history-sealed Docker baseline, anti-tamper verifier and a content-hash Merkle manifest.

Reward: `0.0` if any regression test breaks; otherwise the fraction of feature tests that pass. `nop` scores 0.0 and `oracle` 1.0.

## Run it

```bash
pip install -e '.[dev]'
python -m pytest          # unit tests
evergreen doctor          # environment check
evergreen run             # propose -> generate -> validate -> report (replay backend by default)
evergreen verify-manifest # recompute digests and compare with tasks/MANIFEST.json
evergreen harbor          # nop/oracle through Harbor in Docker (needs Docker)
evergreen drift           # have tasks gone stale against upstream?
```

To generate with a live model: `evergreen run --provider anthropic --record` (set `ANTHROPIC_API_KEY`), or `--provider openai`. `--record` stores the model output as a cassette so the run is reproducible afterwards.

The `factory` GitHub Actions workflow runs the whole thing, validates every task in real Harbor containers (one matrix job per task and agent), publishes the console to `docs/`, and runs a weekly drift check.

## Honest limits

- The committed run uses the **replay** backend. The cassettes in `cassettes/` were authored by Claude Sonnet 5.5 during development and checked into the repo; the gates, validation and mutation testing are real and run on every `evergreen run`, but the model was not called live. The live provider code path needs an API key to exercise.
- Local validation uses a runner that mirrors Harbor's nop/oracle semantics. Container results from Harbor itself come from the CI workflow and show up in the console once it has run.
- Difficulty is a transparent heuristic, not calibrated against real agent pass rates.

See [docs/TECHNICAL.md](docs/TECHNICAL.md) for design decisions, assumptions, reused components and declared models and tools.

## Licence

MIT for this repository. Task content is derived from `pallets/click` (BSD-3-Clause).
