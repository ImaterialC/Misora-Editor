# `tests/test_bugfix_w1b_replace_undo_save_kernel.py` — 2107L | 110.3 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:cf146c15f6b4
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestBugfixW1BReplaceUndoSaveKernel` [1-3], `TestV154NativeAdvEditing` [3-4]

## Context
- **Imports:** `__future__`, `ntpath`, `queue`, `tempfile`, `unittest`, `pathlib`, `types`, `misora`, `core`; 35 deferred
- **Classes (6):**
  - `_Value` L40-48 [1]
  - `_Text` L51-59 [1]
  - `TestBugfixW1BReplaceUndoSaveKernel(unittest.TestCase)` L62-1023 [1-3]
  - `TestV154NativeAdvEditing(unittest.TestCase)` L1026-1529 [3-4]
  - `TestV155LocalAdvHostKernel(TestV154NativeAdvEditing)` L1532-1771 [4]
  - `TestWave4DesktopCoreKernels(unittest.TestCase)` L1774-2103 [5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-440.py.txt`](01_L1-440.py.txt) | 1-440 | 23.5 | module: `__init__`..`test_11_xu003_guard_blocks_destination_before_writer` (17) |
| 2 | [`02_L441-867.py.txt`](02_L441-867.py.txt) | 441-867 | 23.1 | TestBugfixW1BReplaceUndoSaveKernel: `test_01_replace_all_project_scope_uses_resolved_roots_and_skips_plugins_config`..`test_14_aud09_auto_word_wrap_unconditional_rollback_when_auto_insert_false` (11) |
| 3 | [`03_L868-1330.py.txt`](03_L868-1330.py.txt) | 868-1330 | 23.2 | TestBugfixW1BReplaceUndoSaveKernel: `test_15_aud10_apply_delta_box_structural_and_records_atomicity`..`test_05_history_trim_at_cap_and_redo_cleared` (14) |
| 4 | [`04_L1331-1773.py.txt`](04_L1331-1773.py.txt) | 1331-1773 | 23.1 | TestV154NativeAdvEditing: `test_06_apply_delta_native_guards_path_batch_raw_and_lifetime`..`test_05_eof_plus_one_save_inactive_inject_and_write_failure` (10) |
| 5 | [`05_L1774-2107.py.txt`](05_L1774-2107.py.txt) | 1774-2107 | 17.4 | TestWave4DesktopCoreKernels: `_make_base_app`..`test_w4e_prescan_base_exception_and_grab_failure_cleanup` (6) |

## Symbols

### `class _Value` (40-48) [1]
- `__init__` 41-42 [1]
- `get` 44-45 [1]
- `set` 47-48 [1]

### `class _Text` (51-59) [1]
- `__init__` 52-53 [1]
- `get` 55-56 [1]
- `winfo_exists` 58-59 [1]

### `class TestBugfixW1BReplaceUndoSaveKernel` (62-1023) [1-3]
- `_make_app` 65-131 [1]
- `_replace_all_dialogs` 133-138 [1]
- `test_bundle_paste_targets_zero_preserves_locks_segments_and_single_history_step` 140-173 [1]
- `test_bundle_paste_short_source_flattening_and_placeholder_guard` 175-210 [1]
- `test_import_rejects_cross_kind_before_apply` 212-231 [1]
- `test_bundle_import_projection_preserves_literal_headers_and_segments` 233-245 [1]
- `test_bundle_import_disposes_env_for_each_kind_on_success_and_failure` 247-282 [1]
  - cls `Loaded` 251-255 [1]
    - `__enter__` 254-254 [1]
    - `__exit__` 255-255 [1]
- `test_08_redirected_resources_resolution_layouts_priority_and_validation` 284-323 [1]
- `test_09_inject_plan_scope_defaults_collisions_and_text_safeguard` 325-355 [1]
- `test_10_destination_inject_preserves_source_and_tracks_destination_backup_and_hash` 357-416 [1]
- `test_11_xu003_guard_blocks_destination_before_writer` 418-438 [1]
- `test_01_replace_all_project_scope_uses_resolved_roots_and_skips_plugins_config` 441-480 [2]
- `test_02_replace_all_open_v2_script_reparses_doc_and_preserves_dirty_on_parse_failure` 482-534 [2]
- `test_03_replace_next_guards_box0_active_without_mutating_dialogue_box` 536-547 [2]
- `test_04_replace_next_preserves_multisegment_boundaries_and_records_uid` 549-579 [2]
- `_make_atomic_undo_app` 581-598 [2]
- `test_05_on_undo_and_on_redo_rollback_atomic_on_mid_batch_false_or_exception` 600-658 [2]
  - `apply` 610-617 [2]
  - `apply_with_failed_rollback` 637-644 [2]
- `test_06_on_save_uses_canonical_matched_key_for_case_variant_open_documents` 660-691 [2]
- `test_07_modified_box_uids_updated_on_mtl_apply_and_undo_box_edit_delta` 693-760 [2]
- `test_12_aud06_undo_batch_single_file_ownership_and_exception_discard` 762-788 [2]
- `test_13_aud08_inject_reserved_names_and_post_mkdir_reparse_toctou` 790-821 [2]
- `test_14_aud09_auto_word_wrap_unconditional_rollback_when_auto_insert_false` 823-866 [2]
  - `fail_on_second` 855-859 [2]
- `test_15_aud10_apply_delta_box_structural_and_records_atomicity` 868-923 [3]
  - `fail_second_insert` 892-896 [3]
  - `fail_first_rebuild` 913-917 [3]
- `test_16_aud19bc_bundle_io_rollback_and_textasset_disambiguation` 925-972 [3]
  - cls `_FakeData` 954-959 [3]
    - `save` 958-959 [3]
- `test_17_aud03_selection_uid_remap_and_subtitle_structural_guards` 974-1009 [3]
- `test_18_aud23d_teardown_cancels_pending_dnd_after_job` 1011-1023 [3]

### `class TestV154NativeAdvEditing` (1026-1529) [3-4]
- `_print` 1035-1037 [3]
- `_size` 1039-1041 [3]
- `_window` 1043-1045 [3]
- `_adv_app` 1047-1121 [3]
- `test_01_apply_commits_one_native_delta_with_exact_rollback_state` 1123-1166 [3]
- `test_02_denied_stale_reentrant_and_unconfirmed_calls_have_no_side_effects` 1168-1203 [3]
- `test_03_undo_redo_native_restores_exact_token_and_saved_baseline` 1205-1243 [3]
- `test_04_journal_failure_restores_args_dirty_and_stacks` 1245-1266 [3]
- `test_04b_checkpoint_failure_restores_args_dirty_and_stacks` 1268-1299 [3]
- `test_05_history_trim_at_cap_and_redo_cleared` 1301-1329 [3]
- `test_06_apply_delta_native_guards_path_batch_raw_and_lifetime` 1331-1367 [4]
- `test_07_on_undo_redo_raw_mode_guard_preserves_native_op` 1369-1386 [4]
- `test_08_command_only_save_skips_xuat_but_mixed_and_retry_do_not` 1388-1435 [4]
- `test_09_uncertain_baseline_withholds_speculative_fallback` 1437-1466 [4]
- `test_10_stale_uid_cache_is_dropped_and_mixed_edit_syncs` 1468-1529 [4]

### `class TestV155LocalAdvHostKernel` (1532-1771) [4]
- `test_01_local_preview_stable_apply_undo_redo_and_baselines` 1533-1585 [4]
- `test_02_dedicated_and_shared_consent_routing` 1587-1608 [4]
- `test_03_rollback_on_rebuild_publish_checkpoint_and_undo_redo_failures` 1610-1679 [4]
- `test_04_tampered_delta_tombstone_and_lifetime_rejected` 1681-1711 [4]
- `test_05_eof_plus_one_save_inactive_inject_and_write_failure` 1713-1771 [4]

### `class TestWave4DesktopCoreKernels` (1774-2103) [5]
- `_make_base_app` 1777-1792 [5]
- `test_w4a_bulk_text_undo_redo_conflict_compensation_and_legacy_refusal` 1794-1870 [5]
  - `_fail_second_and_race_first` 1847-1853 [5]
- `test_w4b_flush_gate_structural_snapshot_rollback_and_prune_mixed_bulk` 1872-1917 [5]
- `test_w4c_render_ownership_continuous_speaker_folder_and_case_aliases` 1919-1988 [5]
  - cls `_ModText` 1934-1936 [5]
    - `edit_modified` 1935-1936 [5]
- `test_w4d_text_conflict_cache_miss_bookkeeping_raw_and_cut` 1990-2069 [5]
- `test_w4e_prescan_base_exception_and_grab_failure_cleanup` 2071-2103 [5]
  - cls `_CustomBase` 2076-2077 [5]
