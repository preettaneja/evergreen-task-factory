# Evergreen run report

- Source: `pallets/click` @ `8.5.1` (`cf19179e8e`); upstream HEAD `08b803cf32`
- Generated: 2026-12-07T13:45:02+00:00 with `replay` / `claude-sonnet-5-5`
- Baseline: 2341 stable passing tests, 0 flaky, 65 host-dependent (excluded)
- Merkle root: `a7157522b881a4c60a2d51e877f4929f600a546098fd956a4568e8b408538392`

## Tasks

| Task | Category | Difficulty | Feature tests | nop | oracle | Mutation | Alignment |
|---|---|---|---|---|---|---|---|
| `click-duration-type` | parameter-type | hard | 31 | 0.0 | 1.0 | 92% | 100% |
| `click-option-exclusive-with` | cross-parameter-rule | hard | 13 | 0.0 | 1.0 | 96% | 100% |
| `click-group-aliases` | command-dispatch | hard | 17 | 0.0 | 1.0 | 97% | 100% |
| `click-prompt-max-attempts` | interactive-io | hard | 13 | 0.0 | 1.0 | 93% | 100% |
| `click-option-help-group` | help-rendering | medium | 9 | 0.0 | 1.0 | 100% | 100% |

## Proposal triage

| Proposal | Decision | Reason |
|---|---|---|
| `click-duration-type` | accepted | passed novelty and diversity gates |
| `click-deprecated-options` | rejected | `deprecated` already exists at the baseline commit |
| `click-option-exclusive-with` | accepted | passed novelty and diversity gates |
| `click-bytesize-type` | rejected | same category `parameter-type` and 100% file overlap with `click-duration-type`; would not be a substantively different task |
| `click-group-aliases` | accepted | passed novelty and diversity gates |
| `click-choice-enum` | rejected | `get_invalid_choice_message` already exists at the baseline commit |
| `click-prompt-max-attempts` | accepted | passed novelty and diversity gates |
| `click-option-help-group` | accepted | passed novelty and diversity gates |

## Harbor container validation

| Task | nop | oracle |
|---|---|---|
| `click-duration-type` | 0.0 | 1.0 |
| `click-group-aliases` | 0.0 | 1.0 |
| `click-option-exclusive-with` | 0.0 | 1.0 |
| `click-option-help-group` | 0.0 | 1.0 |
| `click-prompt-max-attempts` | 0.0 | 1.0 |
