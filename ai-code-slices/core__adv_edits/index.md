# `core/adv_edits.py` — 700L | 30.5 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:bcda6eba1dbf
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
| 1 | [`01_L1-342.py.txt`](01_L1-342.py.txt) | 1-342 | 13.8 | module: `_values`..`_validate_records` (22) |
| 2 | [`02_L343-700.py.txt`](02_L343-700.py.txt) | 343-700 | 16.7 | module: `_local_gaps`..`local_result_matches` (17) |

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
- `assess_existing_adv_edit` 209-278 [1]
- `replay_matches` 281-307 [1]
- `plan_existing_adv_edit` 310-320 [1]
- `_continuation_near` 326-328 [1]
- `_validate_records` 331-340 [1]
- `_local_gaps` 343-401 [2]
  - `visible` 370-371 [2]
  - `gap` 373-379 [2]
- `_override_specs` 404-420 [2]
- `_splice` 423-427 [2]
- `_detached` 430-435 [2]
- `_semantic` 438-444 [2]
- `_prove_override` 447-472 [2]
  - `shifted` 452-454 [2]
- `_simulate_local_override` 475-478 [2]
- `_local_candidate` 481-524 [2]
- `assess_local_adv_override` 527-535 [2]
- `plan_local_adv_override` 538-548 [2]
- `assess_adv_scopes` 551-570 [2]
- `prepare_local_override` 573-583 [2]
- `valid_native_payload` 586-634 [2]
- `_same_structure` 637-652 [2]
- `replay_local_override_matches` 655-681 [2]
- `local_override_records` 684-693 [2]
- `local_result_matches` 696-700 [2]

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
