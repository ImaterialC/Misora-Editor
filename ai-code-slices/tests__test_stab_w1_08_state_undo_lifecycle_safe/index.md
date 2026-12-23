# `tests/test_stab_w1_08_state_undo_lifecycle_safety.py` — 658L | 29.7 KB | `python_ast` (valid) | Base: `eeebbbf` | sha256-lf:21e61bb66748
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestStabW108UndoStateAndCloseLogic` [1-2]

## Context
- **Imports:** `gc`, `hashlib`, `os`, `shutil`, `stat`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `types`, `misora`, `core`
- **Classes (2):**
  - `TestStabW108UndoStateAndCloseLogic(unittest.TestCase)` L123-493 [1-2]
  - `TestStabW108PrefsExitAndDialogTeardown(unittest.TestCase)` L496-654 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-333.py.txt`](01_L1-333.py.txt) | 1-333 | 15.1 | module: `_make_story_doc`..`test_03_map014_map032_delta_target_switch_and_abort_guards` (7) |
| 2 | [`02_L334-658.py.txt`](02_L334-658.py.txt) | 334-658 | 14.6 | TestStabW108UndoStateAndCloseLogic: `test_04_map014_open_file_returns_strict_bool`..`test_11_map019_xuat_cleanup_dialog_teardown_and_ref_clearing` (13) |

## Symbols

### `module`
- `_make_story_doc` 59-65 [1]
- `_make_lightweight_app` 68-120 [1]

### `class TestStabW108UndoStateAndCloseLogic` (123-493) [1-2]
- `setUp` 126-137 [1]
- `tearDown` 139-145 [1]
- `test_01_map012_bulk_delta_v2_parse_failure_never_falls_back_clean` 147-192 [1]
- `test_02_map013_bulk_rollback_reload_failure_dec21_and_stack_integrity` 194-275 [1]
  - `fail_second_write` 236-239 [1]
- `test_03_map014_map032_delta_target_switch_and_abort_guards` 277-332 [1]
- `test_04_map014_open_file_returns_strict_bool` 334-358 [2]
- `test_05_map015_checkpoint_failure_logs_invalidates_and_avoids_false_dirty` 360-405 [2]
- `test_06_map039_close_file_and_close_all_missing_disk_multi_tab` 407-451 [2]
- `test_07_map012_bulk_delta_v2_and_bundle_metadata_remap_success` 453-493 [2]

### `class TestStabW108PrefsExitAndDialogTeardown` (496-654) [2]
- `setUpClass` 501-504 [2]
- `tearDownClass` 506-516 [2]
- `setUp` 518-521 [2]
- `tearDown` 523-525 [2]
- `_make_prefs_app` 527-554 [2]
- `test_08_map061_on_app_exit_flush_failure_preserves_abort_control_flow` 556-568 [2]
- `test_09_map018_exit_prefs_failure_logs_and_guards_destroyed_widgets` 570-592 [2]
- `test_10_stab_extra_02_config_tmp_orphan_cleanup_and_permission_error` 594-620 [2]
- `test_11_map019_xuat_cleanup_dialog_teardown_and_ref_clearing` 622-654 [2]
