# `tests/test_stab_w1_03_speaker_paste_undo.py` — 596L | 26.6 KB | `python_ast` (valid) | Base: `54e2ac4` | sha256-lf:bfa419e78f82
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestStabW103SpeakerPasteUndo` [1-2]

## Context
- **Imports:** `gc`, `shutil`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `typing`, `misora`, `core`
- **Classes:** `TestStabW103SpeakerPasteUndo(unittest.TestCase)` L49-592 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-315.py.txt`](01_L1-315.py.txt) | 1-315 | 13.7 | module: `_get_box_uid`..`test_02_real_widget_pure_rename_vs_pre_rename_text_edit_and_pin_safety` (9) |
| 2 | [`02_L316-596.py.txt`](02_L316-596.py.txt) | 316-596 | 12.9 | TestStabW103SpeakerPasteUndo: `test_03_map065_permanent_post_patch_probe`..`test_06_multiseg_paste_script_and_adjacent_same_speaker_merge` (4) |

## Symbols

### `module`
- `_get_box_uid` 34-38 [1]
- `_make_multiseg_doc` 41-46 [1]

### `class TestStabW103SpeakerPasteUndo` (49-592) [1-2]
- `setUpClass` 56-74 [1]
- `tearDownClass` 76-92 [1]
- `_reset_app_state` 94-142 [1]
- `setUp` 144-149 [1]
- `tearDown` 151-158 [1]
- `test_01_multiseg_speaker_rename_apply_undo_redo_save_reload_and_noop_focusout` 163-233 [1]
- `test_02_real_widget_pure_rename_vs_pre_rename_text_edit_and_pin_safety` 238-314 [1]
- `test_03_map065_permanent_post_patch_probe` 319-365 [2]
  - `spy_inject` 335-337 [2]
- `test_04_pure_narration_paste_and_partial_metadata_only_paste` 370-427 [2]
- `test_05_paste_partial_apply_and_mid_batch_journal_rollback` 432-506 [2]
  - `fail_second_inject` 458-462 [2]
  - `fail_second_record` 485-489 [2]
- `test_06_multiseg_paste_script_and_adjacent_same_speaker_merge` 511-592 [2]
