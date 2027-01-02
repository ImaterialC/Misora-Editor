# `core/repair_session.py` — 1165L | 54.4 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:da9dbf6da496
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Session` [1-3]

## Context
- **Imports:** `__future__`, `collections`, `dataclasses`, `datetime`, `html`, `json`, `os`, `pathlib`, `secrets`, `webbrowser`, `.`, `.repair_plan`, `.story_family`, `.story_files`, `.story_workflow`
- **Classes (2):**
  - `TriageEntry` L137-150 [1]
  - `Session` L368-950 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-438.py.txt`](01_L1-438.py.txt) | 1-438 | 18.5 | module: `_norm_path`..`_rebuild_indices` (11) |
| 2 | [`02_L439-841.py.txt`](02_L439-841.py.txt) | 439-841 | 20.0 | Session: `_reload_journals`..`render` (13) |
| 3 | [`03_L842-1165.py.txt`](03_L842-1165.py.txt) | 842-1165 | 15.9 | Session: `_one`..`manage_active_jobs_cli` (6) |

## Symbols

### `module`
- `_norm_path` 112-113 [1]
- `counts` 116-125 [1]
- `_json_script_payload` 128-130 [1]
- `_pre` 133-134 [1]
- `classify_triage_entry` 153-207 [1]
- `_compact_metrics_table` 210-233 [1]
- `_prompt_transport` 953-975 [3]
- `_pick_keys` 978-1000 [3]
- `manage_active_jobs_cli` 1003-1165 [3]

### `class TriageEntry` (137-150) [1]
- prop `is_actionable` 148-150 [1]

### `class Session` (368-950) [1-3]
- `__init__` 369-398 [1]
- `open` 400-406 [1]
- `_assess_row` 408-420 [1]
- `_rebuild_indices` 422-437 [1]
- `_reload_journals` 439-453 [2]
- `refresh` 455-477 [2]
  - `inspect` 459-461 [2]
- `refresh_metadata` 479-498 [2]
- `refresh_sids` 500-531 [2]
- `_review` 533-536 [2]
- `_review_exists` 538-543 [2]
- `groups` 545-581 [2]
- `parts` 583-587 [2]
- `describe` 589-591 [2]
- `target_paths_for_keys` 593-609 [2]
- `bucket_entries` 611-612 [2]
- `actionable_count` 614-615 [2]
- `render` 617-840 [2]
- `_one` 842-883 [3]
- `_apply` 885-916 [3]
- `run` 918-950 [3]
