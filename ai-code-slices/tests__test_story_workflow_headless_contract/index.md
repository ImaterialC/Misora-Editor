# `tests/test_story_workflow_headless_contract.py` — 535L | 27.6 KB | `python_ast` (valid) | Base: `62dec78` | sha256-lf:d8ef8e690408
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `contextlib`, `hashlib`, `json`, `os`, `pathlib`, `sqlite3`, `struct`, `subprocess`, `sys`, `tempfile`, `types`, `unittest`, `zipfile`, `core`
- **Classes (3):**
  - `StoryFilesAndBundleSafetyTests(unittest.TestCase)` L112-179 [1]
  - `StoryPacketAndWorkerV4Tests(unittest.TestCase)` L182-249 [1]
  - `StoryWorkflowLifecycleAndRoutesTests(unittest.TestCase)` L252-531 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-251.py.txt`](01_L1-251.py.txt) | 1-251 | 11.5 | module: `_sha256`..`test_fresh_worker_import_has_no_tk_or_unitypy` (12) |
| 2 | [`02_L252-535.py.txt`](02_L252-535.py.txt) | 252-535 | 16.1 | StoryWorkflowLifecycleAndRoutesTests: `_setup_workspace`..`test_agent_zip_web_routes_offline_apply_drift_and_receipt_undo` (6) |

## Symbols

### `module`
- `_sha256` 28-29 [1]
- `_write_minimal_v4_glossary` 32-77 [1]
- `_make_doc` 80-84 [1]
- `_fake_loaded` 87-97 [1]
- `_git` 100-109 [1]

### `class StoryFilesAndBundleSafetyTests` (112-179) [1]
- `test_relative_path_rejects_traversal_and_reserved_names` 113-118 [1]
- `test_reparse_guard_rejects_symlink_or_reparse_attribute` 120-127 [1]
- `test_atomic_publish_protects_existing_destination` 129-140 [1]
- `test_open_bundle_story_rejects_ambiguous_or_unreadable_text_assets` 142-179 [1]
  - cls `_Type` 143-145 [1]
    - `__init__` 144-145 [1]
  - cls `_Obj` 147-157 [1]
    - `__init__` 148-152 [1]
    - `read` 154-157 [1]
  - cls `_Env` 159-161 [1]
    - `__init__` 160-161 [1]

### `class StoryPacketAndWorkerV4Tests` (182-249) [1]
- `test_choices_cmd11_and_location_cmd100_extraction_and_legacy_cmd91_ignored` 183-203 [1]
- `test_worker_json_bounds_duplicates_and_v4_mask_ruby_variable_checks` 205-241 [1]
- `test_fresh_worker_import_has_no_tk_or_unitypy` 243-249 [1]

### `class StoryWorkflowLifecycleAndRoutesTests` (252-531) [2]
- `_setup_workspace` 253-280 [2]
- `_fake_opened_ctx` 282-289 [2]
  - `_cm` 283-288 [2]
- `_valid_reply` 291-298 [2]
- `_setup_typed_workspace` 300-337 [2]
- `test_lipsync_movie_cli_lifecycles_infer_family_and_preserve_data` 339-426 [2]
  - `_typed_open` 346-359 [2]
  - `_install` 361-374 [2]
- `test_agent_zip_web_routes_offline_apply_drift_and_receipt_undo` 428-531 [2]
  - `_fake_install` 439-444 [2]
