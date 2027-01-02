# `tests/test_pa01_layout_helpers.py` — 889L | 40.3 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:0b069f33e52e
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestPA01LayoutHelpers` [1-2]

## Context
- **Imports:** `__future__`, `unittest`, `types`, `ui`; 20 deferred
- **Classes (6):**
  - `FakeWidget` L40-76 [1]
  - `FakeCanvas(FakeWidget)` L79-85 [1]
  - `FakeMenu` L88-98 [1]
  - `FakeTooltip` L101-108 [1]
  - `TestPA01LayoutHelpers(unittest.TestCase)` L111-705 [1-2]
  - `TestV153DialogueResize(unittest.TestCase)` L708-885 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-435.py.txt`](01_L1-435.py.txt) | 1-435 | 18.5 | module: `__init__`..`test_manual_close_cancels_snap_restore_even_when_pinned` (27) |
| 2 | [`02_L436-889.py.txt`](02_L436-889.py.txt) | 436-889 | 21.7 | TestPA01LayoutHelpers: `test_right_rail_stays_visible_when_drawer_closed_across_wide_and_narrow`..`test_adv_inspector_describe_and_help_text` (18) |

## Symbols

### `class FakeWidget` (40-76) [1]
- `__init__` 41-48 [1]
- `winfo_exists` 50-51 [1]
- `winfo_manager` 53-54 [1]
- `winfo_class` 56-57 [1]
- `cget` 59-60 [1]
- `configure` 62-64 [1]
- `pack` 68-70 [1]
- `pack_forget` 72-73 [1]
- `grid_columnconfigure` 75-76 [1]

### `class FakeCanvas` (79-85) [1]
- `__init__` 80-82 [1]
- `itemconfigure` 84-85 [1]

### `class FakeMenu` (88-98) [1]
- `__init__` 89-91 [1]
- `entrycget` 93-94 [1]
- `entryconfigure` 96-98 [1]

### `class FakeTooltip` (101-108) [1]
- `__init__` 102-104 [1]
- `set_text` 106-108 [1]

### `class TestPA01LayoutHelpers` (111-705) [1-2]
- `test_delete_artificial_action_state_and_sync_box_actions` 112-140 [1]
- `test_empirical_tier_matrix_palette_and_tolerance_wrap` 142-159 [1]
- `test_box_action_state_covers_document_and_selection_reasons` 161-187 [1]
- `test_box_action_sync_updates_live_controls_independently_and_idempotently` 189-235 [1]
- `test_select_box_gutter_and_fallback_placements_are_deterministic` 237-276 [1]
- `test_adaptive_controls_compact_then_restore_with_pixel_safe_image_widths` 278-323 [1]
- `test_header_grid_uses_balanced_tracks_wide_and_relaxed_tracks_narrow` 325-337 [1]
- `test_snap_mode_collapses_and_restores_only_previously_visible_panels` 339-365 [1]
- `test_session_pin_keeps_drawer_until_editor_would_drop_below_420` 367-394 [1]
- `test_widened_drawer_does_not_reopen_on_repeated_configure` 396-410 [1]
- `test_manual_close_cancels_snap_restore_even_when_pinned` 412-434 [1]
  - cls `Drawer` 413-419 [1]
    - `_open_side_drawer` 414-415 [1]
    - `_close_side_drawer` 417-419 [1]
- `test_right_rail_stays_visible_when_drawer_closed_across_wide_and_narrow` 436-473 [2]
- `test_collapse_left_panel_if_narrow_only_collapses_below_threshold` 475-509 [2]
- `test_text_select_all_targets_active_editor_and_preserves_widget_api` 511-536 [2]
  - cls `TextWidget` 512-529 [2]
    - `__init__` 513-514 [2]
    - `winfo_exists` 516-517 [2]
    - `focus_set` 519-520 [2]
    - `tag_add` 522-523 [2]
    - `mark_set` 525-526 [2]
    - `see` 528-529 [2]
- `test_voice_cue_is_ellipsized_but_tooltip_keeps_full_source` 538-554 [2]
  - cls `Tooltip` 539-540 [2]
- `test_segmented_view_mode_uses_readable_selected_and_unselected_colors` 556-575 [2]
- `test_nav_counter_format_and_three_mode_select_toggle_helpers` 577-651 [2]
- `test_box0_summary_57d_5l_measurement_and_tooltip_helper` 653-670 [2]
- `test_summary_preserves_spaces_and_mixed_palette_contrast` 672-682 [2]
- `test_box_cluster_palette_is_theme_aware_and_wcag_accessible` 684-692 [2]
- `test_unrealized_sentinel_width_does_not_trigger_compact_or_narrow_mode` 694-705 [2]

### `class TestV153DialogueResize` (708-885) [2]
- `_widths` 711-715 [2]
- `test_measure_resize_widths_and_invalid_measure` 717-738 [2]
- `test_profile_validation` 740-756 [2]
- `test_horizontal_boundaries_exact_and_pm1` 758-774 [2]
- `test_vertical_boundaries_and_selected_step` 776-794 [2]
- `test_confidence_gates` 796-828 [2]
- `test_unavailable_inputs_and_legacy_adapter` 830-853 [2]
- `test_adv_inspector_describe_and_help_text` 855-885 [2]
