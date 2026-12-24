# `tests/test_story_workflow_headless_contract.py` — 599L | 30.4 KB | `python_ast` (valid) | Base: `9ced273` | sha256-lf:99b81d6c841f
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `sqlite3`, `struct`, `subprocess`, `sys`, `tempfile`, `unittest`, `zipfile`, `contextlib`, `pathlib`, `types`, `core`
- **Classes (3):**
  - `StoryFilesAndBundleSafetyTests(unittest.TestCase)` L132-197 [1]
  - `StoryPacketAndWorkerV4Tests(unittest.TestCase)` L200-286 [1]
  - `StoryWorkflowLifecycleAndRoutesTests(unittest.TestCase)` L289-595 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-288.py.txt`](01_L1-288.py.txt) | 1-288 | 13.0 | module: `_sha256`..`test_fresh_worker_import_has_no_tk_or_unitypy` (14) |
| 2 | [`02_L289-599.py.txt`](02_L289-599.py.txt) | 289-599 | 17.4 | StoryWorkflowLifecycleAndRoutesTests: `_setup_workspace`..`test_agent_zip_web_routes_offline_apply_drift_and_receipt_undo` (6) |

## Symbols

### `module`
- `_sha256` 37-38 [1]
- `_write_minimal_v4_glossary` 41-86 [1]
- `_make_doc` 89-93 [1]
- `_fake_loaded` 96-106 [1]
- `_run_ids` 109-110 [1]
- `_git` 113-129 [1]

### `class StoryFilesAndBundleSafetyTests` (132-197) [1]
- `test_relative_path_rejects_traversal_and_reserved_names` 133-137 [1]
- `test_reparse_guard_rejects_symlink_or_reparse_attribute` 139-148 [1]
- `test_atomic_publish_protects_existing_destination` 150-161 [1]
- `test_open_bundle_story_rejects_ambiguous_or_unreadable_text_assets` 163-197 [1]
  - cls `_Type` 164-166 [1]
    - `__init__` 165-166 [1]
  - cls `_Obj` 168-178 [1]
    - `__init__` 169-173 [1]
    - `read` 175-178 [1]
  - cls `_Env` 180-182 [1]
    - `__init__` 181-182 [1]

### `class StoryPacketAndWorkerV4Tests` (200-286) [1]
- `test_choices_cmd11_and_location_cmd100_extraction_and_legacy_cmd91_ignored` 201-225 [1]
- `test_dashboard_escapes_snapshot_and_rule22_imports` 227-240 [1]
- `test_worker_json_bounds_duplicates_and_v4_mask_ruby_variable_checks` 242-278 [1]
- `test_fresh_worker_import_has_no_tk_or_unitypy` 280-286 [1]

### `class StoryWorkflowLifecycleAndRoutesTests` (289-595) [2]
- `_setup_workspace` 290-322 [2]
- `_fake_opened_ctx` 324-331 [2]
  - `_cm` 325-330 [2]
- `_valid_reply` 333-340 [2]
- `_setup_typed_workspace` 342-379 [2]
- `test_lipsync_movie_cli_lifecycles_infer_family_and_preserve_data` 381-470 [2]
  - `_typed_open` 388-401 [2]
  - `_install` 403-416 [2]
- `test_agent_zip_web_routes_offline_apply_drift_and_receipt_undo` 472-595 [2]
  - `_fake_install` 483-488 [2]
