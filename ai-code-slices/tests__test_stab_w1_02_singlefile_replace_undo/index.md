# `tests/test_stab_w1_02_singlefile_replace_undo.py` — 671L | 27.8 KB | `python_ast` (valid) | Base: `62dec78` | sha256-lf:c23cfd9ea054
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestStabW102SinglefileReplaceUndo` [1-2]

## Context
- **Imports:** `gc`, `shutil`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `types`, `typing`, `misora`, `core`
- **Classes:** `TestStabW102SinglefileReplaceUndo(unittest.TestCase)` L66-667 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-355.py.txt`](01_L1-355.py.txt) | 1-355 | 14.5 | module: `_get_box_uid`..`test_03_multi_segment_replace_undo_redo_and_modified_uids` (11) |
| 2 | [`02_L356-671.py.txt`](02_L356-671.py.txt) | 356-671 | 13.2 | TestStabW102SinglefileReplaceUndo: `test_04_cross_segment_skip_locked_and_noop_guard`..`test_07_plain_text_single_file_replace_all_parity` (4) |

## Symbols

### `module`
- `_get_box_uid` 38-42 [1]
- `_make_doc` 45-55 [1]
- `_make_multiseg_doc` 58-63 [1]

### `class TestStabW102SinglefileReplaceUndo` (66-667) [1-2]
- `setUpClass` 73-91 [1]
- `tearDownClass` 93-109 [1]
- `_reset_app_state` 111-149 [1]
- `setUp` 151-156 [1]
- `tearDown` 158-165 [1]
- `test_01_mid_loop_inject_box_error_closes_batch_and_syncs_partial_ui` 170-207 [1]
  - `inject_side_effect` 184-188 [1]
- `test_02_journal_record_error_rolls_back_box_and_closes_batch` 212-254 [1]
  - `record_side_effect` 236-240 [1]
- `test_03_multi_segment_replace_undo_redo_and_modified_uids` 259-354 [1]
- `test_04_cross_segment_skip_locked_and_noop_guard` 359-481 [2]
- `test_05_snapshot_remap_catches_expected_doc_mismatch_on_dirty_unlocked_diff_count` 486-506 [2]
- `test_06_failed_diverged_reload_preserves_existing_caches` 511-621 [2]
- `test_07_plain_text_single_file_replace_all_parity` 626-667 [2]
