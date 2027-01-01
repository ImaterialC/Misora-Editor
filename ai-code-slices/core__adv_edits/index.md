# `core/adv_edits.py` — 704L | 30.8 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:bc3f71a1d49f
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `copy`, `dataclasses`, `.adv_commands`, `.continuation_box`, `.story_ast`
- **Classes (4):**
  - `AdvEditTarget` L22-48 [1]
  - `LocalAdvTarget` L51-74 [1]
  - `AdvEditAvailability` L77-85 [1]
  - `AdvEditProposal` L88-94 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-344.py.txt`](01_L1-344.py.txt) | 1-344 | 14.0 | module: `_values`..`_validate_records` (22) |
| 2 | [`02_L345-704.py.txt`](02_L345-704.py.txt) | 345-704 | 16.9 | module: `_local_gaps`..`local_result_matches` (17) |

## Symbols

### `module`
- `_values` 16-19 [1]
- `_valid` 97-99 [1]
- `snapshot` 102-104 [1]
- `saved_sources` 107-118 [1]
- `command_only` 121-129 [1]
  - `remainder` 123-126 [1]
- `effective_value` 132-139 [1]
- `saved_box_effective_values` 142-145 [1]
- `_shape` 148-151 [1]
- `_ownership` 154-186 [1]
  - `active_record` 165-173 [1]
- `_simulate` 189-206 [1]
- `assess_existing_adv_edit` 209-280 [1]
- `replay_matches` 283-309 [1]
- `plan_existing_adv_edit` 312-322 [1]
- `_continuation_near` 328-330 [1]
- `_validate_records` 333-342 [1]
- `_local_gaps` 345-403 [2]
  - `visible` 372-373 [2]
  - `gap` 375-381 [2]
- `_override_specs` 406-422 [2]
- `_splice` 425-429 [2]
- `_detached` 432-437 [2]
- `_semantic` 440-446 [2]
- `_prove_override` 449-474 [2]
  - `shifted` 454-456 [2]
- `_simulate_local_override` 477-480 [2]
- `_local_candidate` 483-528 [2]
- `assess_local_adv_override` 531-539 [2]
- `plan_local_adv_override` 542-552 [2]
- `assess_adv_scopes` 555-574 [2]
- `prepare_local_override` 577-587 [2]
- `valid_native_payload` 590-638 [2]
- `_same_structure` 641-656 [2]
- `replay_local_override_matches` 659-685 [2]
- `local_override_records` 688-697 [2]
- `local_result_matches` 700-704 [2]

### `class AdvEditTarget` (22-48) [1]
- prop `first` 34-36 [1]
- prop `last` 38-40 [1]
- prop `count` 42-44 [1]
- prop `shared` 46-48 [1]

### `class LocalAdvTarget` (51-74) [1]
- prop `shared` 64-66 [1]
- prop `insert_before_idx` 68-70 [1]
- prop `restore_before_idx` 72-74 [1]

### `class AdvEditAvailability` (77-85) [1]

### `class AdvEditProposal` (88-94) [1]
