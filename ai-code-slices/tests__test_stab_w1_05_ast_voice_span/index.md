# `tests/test_stab_w1_05_ast_voice_span.py` — 1272L | 62.2 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:d9b4b6a9a96b
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV154AdvEdits` [2-3]

## Context
- **Imports:** `sys`, `unittest`, `pathlib`, `core`; 30 deferred
- **Classes (5):**
  - `TestStabW105AstVoiceSpan(unittest.TestCase)` L25-319 [1]
  - `TestV153AdvCommandProjection(unittest.TestCase)` L322-573 [2]
  - `TestV154AdvEdits(unittest.TestCase)` L576-953 [2-3]
  - `TestV155LocalAdvOverrides(unittest.TestCase)` L956-1231 [3]
  - `WaveOneVoiceAndUndo(unittest.TestCase)` L1234-1268 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-321.py.txt`](01_L1-321.py.txt) | 1-321 | 17.7 | TestStabW105AstVoiceSpan: `test_01_delete_box0_with_intervening_face_preserves_face_no_orphan_and_undo`..`test_07_multisegment_intervening_command_and_binary_v2_roundtrip_35_32` (7) |
| 2 | [`02_L322-797.py.txt`](02_L322-797.py.txt) | 322-797 | 21.5 | module: `_print`..`test_branch_barriers_before_within_and_after_last_print` (24) |
| 3 | [`03_L798-1272.py.txt`](03_L798-1272.py.txt) | 798-1272 | 23.0 | TestV154AdvEdits: `test_coverage_gaps_repeats_eof_and_removed_setters`..`test_last_edit_can_discard_segment_payload` (16) |

## Symbols

### `class TestStabW105AstVoiceSpan` (25-319) [1]
- `test_01_delete_box0_with_intervening_face_preserves_face_no_orphan_and_undo` 28-67 [1]
- `test_02_delete_box1_and_insert_before_box1_keeps_vo_b_attached` 69-102 [1]
- `test_03_multiple_voice_cues_and_box0_metadata_interaction` 104-167 [1]
- `test_04_move_box_forward_and_backward_preserves_staging_and_voice` 169-210 [1]
  - `_build` 171-178 [1]
- `test_05_replace_box_preserves_staging_no_stranded_voice_and_qwb01` 212-245 [1]
- `test_06_set_box_kind_preserves_voice_and_staging_across_breakers` 247-274 [1]
- `test_07_multisegment_intervening_command_and_binary_v2_roundtrip_35_32` 276-319 [1]
  - `_build_multi` 278-286 [1]

### `class TestV153AdvCommandProjection` (322-573) [2]
- `_print` 325-327 [2]
- `_size` 329-331 [2]
- `_window` 333-335 [2]
- `_cmd` 337-339 [2]
- `test_official_labels_cover_all_129_ids` 341-350 [2]
- `test_default_state_is_assumption_only_and_never_writes` 352-378 [2]
- `test_script_then_inherited_and_explicit_23` 380-404 [2]
- `test_invalid_size_is_labelled_not_substituted` 406-418 [2]
- `test_window_values_names_and_invalid` 420-448 [2]
- `test_mixed_segments_and_branch_uncertainty` 450-478 [2]
- `test_unresolved_duplicate_uid_is_unknown` 480-494 [2]
- `test_independent_36_and_85_reach` 496-516 [2]
- `test_spacing_y_and_unmodelled_commands_suppress_fit` 518-538 [2]
- `test_removed_setter_is_inactive` 540-558 [2]
- `test_projection_is_per_uid_for_repeated_display_ids` 560-573 [2]

### `class TestV154AdvEdits` (576-953) [2-3]
- `_print` 585-587 [2]
- `_size` 589-591 [2]
- `_window` 593-595 [2]
- `_cmd` 597-599 [2]
- `test_assess_ok_lists_full_domain_choices_without_mutation` 601-641 [2]
- `test_size_boundaries_off_preset_and_invalid_destinations` 643-672 [2]
- `test_window_domain_validation` 674-689 [2]
- `test_malformed_unknown_and_missing_sources_stay_view_only` 691-741 [2]
- `test_branch_barriers_before_within_and_after_last_print` 743-796 [2]
- `test_coverage_gaps_repeats_eof_and_removed_setters` 798-840 [3]
- `test_stale_replan_and_command_only_classification` 842-874 [3]
- `test_binary_and_v2_roundtrip_keep_command_only_classification` 876-895 [3]
- `test_replay_matches_requires_lifetime_structure_and_ownership` 897-953 [3]

### `class TestV155LocalAdvOverrides` (956-1231) [3]
- `_cmd` 957-959 [3]
- `_size` 961-962 [3]
- `_win` 964-965 [3]
- `_vo` 967-968 [3]
- `_print` 970-971 [3]
- `_apply_local` 973-981 [3]
- `test_both_commands_default_restore_and_raw_tokens` 983-1038 [3]
- `test_portable_jp_layouts_vo_multiple_prints_visibility_and_taps` 1040-1128 [3]
- `test_eof_reset_shadowing_removed_and_rejection_cases` 1130-1191 [3]
- `test_command_only_generalized_classifier` 1193-1231 [3]

### `class WaveOneVoiceAndUndo` (1234-1268) [3]
- `test_preceding_and_mid_box_voice_order_and_flags` 1235-1255 [3]
- `test_last_edit_can_discard_segment_payload` 1257-1268 [3]
