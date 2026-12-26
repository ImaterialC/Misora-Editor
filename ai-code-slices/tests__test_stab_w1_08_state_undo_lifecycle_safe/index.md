# `tests/test_stab_w1_08_state_undo_lifecycle_safety.py` — 667L | 30.0 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:4dce3ef7a82f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestStabW108UndoStateAndCloseLogic` [1-2]

## Context
- **Imports:** `gc`, `hashlib`, `os`, `shutil`, `stat`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `types`, `misora`, `core`; 1 deferred
- **Classes (2):**
  - `TestStabW108UndoStateAndCloseLogic(unittest.TestCase)` L123-502 [1-2]
  - `TestStabW108PrefsExitAndDialogTeardown(unittest.TestCase)` L505-663 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-342.py.txt`](01_L1-342.py.txt) | 1-342 | 15.4 | module: `_make_story_doc`..`test_03_map014_map032_delta_target_switch_and_abort_guards` (7) |
| 2 | [`02_L343-667.py.txt`](02_L343-667.py.txt) | 343-667 | 14.6 | TestStabW108UndoStateAndCloseLogic: `test_04_map014_open_file_returns_strict_bool`..`test_11_map019_xuat_cleanup_dialog_teardown_and_ref_clearing` (13) |

## Symbols

### `module`
- `_make_story_doc` 59-65 [1]
- `_make_lightweight_app` 68-120 [1]

### `class TestStabW108UndoStateAndCloseLogic` (123-502) [1-2]
- `setUp` 126-137 [1]
- `tearDown` 139-145 [1]
- `test_01_map012_bulk_delta_v2_parse_failure_never_falls_back_clean` 147-192 [1]
- `test_02_map013_bulk_rollback_reload_failure_dec21_and_stack_integrity` 194-275 [1]
  - `fail_second_write` 236-239 [1]
- `test_03_map014_map032_delta_target_switch_and_abort_guards` 277-341 [1]
- `test_04_map014_open_file_returns_strict_bool` 343-367 [2]
- `test_05_map015_checkpoint_failure_logs_invalidates_and_avoids_false_dirty` 369-414 [2]
- `test_06_map039_close_file_and_close_all_missing_disk_multi_tab` 416-460 [2]
- `test_07_map012_bulk_delta_v2_and_bundle_metadata_remap_success` 462-502 [2]

### `class TestStabW108PrefsExitAndDialogTeardown` (505-663) [2]
- `setUpClass` 510-513 [2]
- `tearDownClass` 515-525 [2]
- `setUp` 527-530 [2]
- `tearDown` 532-534 [2]
- `_make_prefs_app` 536-563 [2]
- `test_08_map061_on_app_exit_flush_failure_preserves_abort_control_flow` 565-577 [2]
- `test_09_map018_exit_prefs_failure_logs_and_guards_destroyed_widgets` 579-601 [2]
- `test_10_stab_extra_02_config_tmp_orphan_cleanup_and_permission_error` 603-629 [2]
- `test_11_map019_xuat_cleanup_dialog_teardown_and_ref_clearing` 631-663 [2]
