# `tests/test_misora_ui_integration.py` — 727L | 32.1 KB | `python_ast` (valid) | Base: `7cdce41` | sha256-lf:de2cec927173
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestMisoraUIIntegration` [1-2]

## Context
- **Imports:** `json`, `shutil`, `sys`, `tempfile`, `unittest`, `pathlib`, `importlib`, `core`; 1 deferred
- **Classes:** `TestMisoraUIIntegration(unittest.TestCase)` L31-723 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-361.py.txt`](01_L1-361.py.txt) | 1-361 | 16.1 | TestMisoraUIIntegration: `setUp`..`test_16_box0_continuous_view_rendering` (18) |
| 2 | [`02_L362-727.py.txt`](02_L362-727.py.txt) | 362-727 | 15.9 | TestMisoraUIIntegration: `test_17_search_finds_metadata_and_jumps_to_box0`..`test_27_box0_speaker_disabled_and_protected` (11) |

## Symbols

### `class TestMisoraUIIntegration` (31-723) [1-2]
- `setUp` 33-39 [1]
- `tearDown` 41-47 [1]
- `test_01_two_way_project_folder_linking` 49-66 [1]
- `test_02_scope_switch_preserves_project_and_folder_paths` 68-93 [1]
- `test_03_config_backward_compatibility` 95-111 [1]
- `test_04_framework_agnostic_folder_resolution` 113-145 [1]
- `test_05_dnd_folder_scope_actions` 147-160 [1]
- `test_06_process_opened_folder_empty` 162-170 [1]
- `test_07_process_opened_folder_single_file` 172-181 [1]
- `test_08_line_numbers_and_ruler_toggles` 183-207 [1]
- `test_09_undo_redo_shortcuts_and_dialogue_binding` 209-214 [1]
- `test_10_options_modal_theme_swatches_and_apply` 216-228 [1]
- `test_11_ribbon_compact_buttons_and_undo_redo` 230-245 [1]
- `test_12_inject_box_no_trailing_spaces` 247-261 [1]
- `test_13_editor_clean_one_pixel_borders` 263-268 [1]
- `test_14_box0_metadata_navigation_and_ui` 270-297 [1]
- `test_15_box0_metadata_editing_and_undo_redo` 299-334 [1]
- `test_16_box0_continuous_view_rendering` 336-360 [1]
- `test_17_search_finds_metadata_and_jumps_to_box0` 362-383 [2]
- `test_18_custom_theme_apply` 385-398 [2]
- `test_19_opened_files_context_menu_close_others_and_all` 400-438 [2]
- `test_20_seamless_cursor_and_box_sync` 440-466 [2]
- `test_21_plain_text_editing_and_save_continuous_and_page` 468-519 [2]
- `test_22_single_root_splash_speaker_and_continuous_binding` 521-547 [2]
- `test_23_paste_cross_box_smart_plain_text` 549-592 [2]
- `test_24_paste_cross_box_delimited` 594-622 [2]
- `test_25_continuous_card_stream_edit_sync_and_retention` 625-658 [2]
- `test_26_paste_script_triple_enter` 660-699 [2]
- `test_27_box0_speaker_disabled_and_protected` 701-723 [2]
