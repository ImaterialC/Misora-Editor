# `ui/kernels/adv_host_kernel.py` — 1860L | 77.5 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:97a8710542c6
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 7 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-498.py.txt`](01_L1-498.py.txt) | 1-498 | 21.1 | module: `_commit_adv_change`..`_rebuild_quick_edit_widgets` (15) |
| 2 | [`02_L499-969.py.txt`](02_L499-969.py.txt) | 499-969 | 19.3 | module: `_refresh_quick_edit_pane`..`on_next_box` (11) |
| 3 | [`03_L970-1410.py.txt`](03_L970-1410.py.txt) | 970-1410 | 20.3 | module: `record_saved_baseline`..`_update_char_overflow_indicator` (15) |
| 4 | [`04_L1411-1860.py.txt`](04_L1411-1860.py.txt) | 1411-1860 | 16.8 | module: `_raise_dialogue_tags`..`on_insert_playername` (12) |

## Symbols

### `module`
- `_commit_adv_change` 10-61 [1]
- `_assign_speaker_to_current_box` 64-68 [1]
- `_append_speaker_attribute` 71-76 [1]
- `_prompt_append_speaker_attribute` 79-115 [1]
  - `_safe_close` 101-103 [1]
  - `_commit` 105-109 [1]
- `_on_card_focus_in` 118-129 [1]
- `_sync_header_controls_for_card` 132-188 [1]
- `_copy_single_card_dialogue` 191-197 [1]
- `_card_shortcut_wrap` 200-210 [1]
- `_reset_speaker_pin` 213-230 [1]
- `_on_toggle_pin_speaker` 233-261 [1]
- `_on_size_dropdown_clicked` 264-282 [1]
- `on_insert_font_size` 285-321 [1]
- `on_clear_search_highlights` 324-366 [1]
- `_highlight_dialogue_matches` 369-417 [1]
- `_rebuild_quick_edit_widgets` 420-496 [1]
- `_refresh_quick_edit_pane` 499-593 [2]
- `_on_quick_edit_focus_out` 596-611 [2]
  - `_deferred` 598-607 [2]
- `_on_quick_edit_changed` 614-715 [2]
- `_flush_quick_edit_session` 718-789 [2]
- `_refresh_continuous_box_header` 792-805 [2]
- `_on_dialogue_key_up` 808-819 [2]
- `_on_dialogue_key_down` 822-833 [2]
- `_update_box0_char_counter` 836-844 [2]
- `_navigate_pinned_speaker` 847-884 [2]
- `on_prev_box` 887-927 [2]
- `on_next_box` 930-967 [2]
- `record_saved_baseline` 970-990 [3]
- `_adv_settings` 993-996 [3]
- `_adv_facts` 999-1013 [3]
- `_adv_availability` 1016-1022 [3]
- `_adv_flush` 1025-1055 [3]
- `_adv_propose` 1058-1077 [3]
- `_adv_forecast` 1080-1088 [3]
- `_refresh_native_adv` 1091-1104 [3]
- `_apply_native_adv` 1107-1148 [3]
- `_current_adv_state` 1151-1164 [3]
- `_clear_dialogue_estimate` 1167-1180 [3]
- `_measure_dialogue_metrics` 1183-1186 [3]
- `_measure_clean_dialogue` 1189-1218 [3]
- `_measure_dialogue_lines` 1221-1315 [3]
- `_update_char_overflow_indicator` 1318-1408 [3]
- `_raise_dialogue_tags` 1411-1418 [4]
- `_apply_overflow_highlights` 1421-1452 [4]
- `_apply_gutter_overflow_tag` 1455-1478 [4]
- `_cancel_ruler_retry` 1485-1492 [4]
- `_schedule_ruler_retry` 1495-1525 [4]
  - `_retry` 1510-1520 [4]
- `_ensure_ruler_map_hook` 1528-1543 [4]
  - `_on_map` 1536-1538 [4]
- `ensure_clean_editor_and_ruler_packed` 1546-1605 [4]
- `_draw_single_pixel_ruler` 1608-1773 [4]
  - `_try_label` 1707-1722 [4]
- `_schedule_pixel_ruler_redraw` 1776-1809 [4]
  - `_run` 1795-1804 [4]
- `_redraw_pixel_rulers` 1812-1851 [4]
- `on_revert_box` 1854-1856 [4]
- `on_insert_playername` 1859-1860 [4]
