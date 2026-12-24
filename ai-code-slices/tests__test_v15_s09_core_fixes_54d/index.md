# `tests/test_v15_s09_core_fixes_54d.py` — 746L | 35.8 KB | `python_ast` (valid) | Base: `9ced273` | sha256-lf:6128b86ffd69
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV15S09CoreFixes54d` [1-2]

## Context
- **Imports:** `__future__`, `json`, `shutil`, `sys`, `tempfile`, `tkinter`, `types`, `unittest`, `pathlib`, `misora`, `core`; 1 deferred
- **Classes:** `TestV15S09CoreFixes54d(unittest.TestCase)` L28-742 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-379.py.txt`](01_L1-379.py.txt) | 1-379 | 17.1 | TestV15S09CoreFixes54d: `setUp`..`test_probe_3_speaker_autocomplete_withdrawn_and_positioned_never_zero_zero` (7) |
| 2 | [`02_L380-746.py.txt`](02_L380-746.py.txt) | 380-746 | 18.8 | TestV15S09CoreFixes54d: `test_probe_3b_speaker_autocomplete_full_list_and_editing`..`test_guard_4_post_autocomplete_select_focus_restoration` (10) |

## Symbols

### `class TestV15S09CoreFixes54d` (28-742) [1-2]
- `setUp` 31-53 [1]
- `tearDown` 55-65 [1]
- `_attach_doc` 67-88 [1]
- `_make_sample_doc` 90-98 [1]
- `test_probe_1_paste_replace_uses_selected_boxes_and_insert_box0` 103-188 [1]
- `test_probe_2_pin_speaker_captured_identity_and_no_wrap_boundaries` 193-299 [1]
- `test_probe_3_speaker_autocomplete_withdrawn_and_positioned_never_zero_zero` 304-375 [1]
  - `_spy_withdraw` 322-324 [1]
  - `_spy_deiconify` 326-328 [1]
  - `_spy_geometry` 330-333 [1]
- `test_probe_3b_speaker_autocomplete_full_list_and_editing` 380-432 [2]
- `test_probe_4_shared_54d_reference_pixel_contract_and_box0_immunity` 437-478 [2]
- `test_probe_5_dialogue_preview_pink_arrow_unclipped_and_continuous_border` 483-510 [2]
- `test_probe_5b_dialogue_preview_pink_actor_nameplate` 515-549 [2]
- `test_probe_6_console_toggle_completely_removed_and_legacy_config_tolerated` 554-584 [2]
- `test_probe_7_mtl_apply_button_left_of_engine_name` 589-606 [2]
- `test_guard_1_dialogue_preview_remains_readonly_and_excluded_from_save` 611-619 [2]
- `test_guard_2_adjacent_narration_separation_and_cmd_35_32_preserved` 624-638 [2]
- `test_guard_3_translation_lock_cut_box_and_clear_skeleton` 643-667 [2]
- `test_guard_4_post_autocomplete_select_focus_restoration` 672-742 [2]
