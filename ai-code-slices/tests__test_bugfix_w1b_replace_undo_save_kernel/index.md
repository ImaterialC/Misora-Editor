# `tests/test_bugfix_w1b_replace_undo_save_kernel.py` — 1773L | 92.8 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:23e89729d02f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestBugfixW1BReplaceUndoSaveKernel` [1-3], `TestV154NativeAdvEditing` [3-4]

## Context
- **Imports:** `__future__`, `queue`, `tempfile`, `unittest`, `pathlib`, `types`, `misora`, `core`; 29 deferred
- **Classes (5):**
  - `_Value` L39-47 [1]
  - `_Text` L50-58 [1]
  - `TestBugfixW1BReplaceUndoSaveKernel(unittest.TestCase)` L61-1021 [1-3]
  - `TestV154NativeAdvEditing(unittest.TestCase)` L1024-1527 [3-4]
  - `TestV155LocalAdvHostKernel(TestV154NativeAdvEditing)` L1530-1769 [4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-439.py.txt`](01_L1-439.py.txt) | 1-439 | 23.5 | module: `__init__`..`test_11_xu003_guard_blocks_destination_before_writer` (17) |
| 2 | [`02_L440-865.py.txt`](02_L440-865.py.txt) | 440-865 | 23.0 | TestBugfixW1BReplaceUndoSaveKernel: `test_01_replace_all_project_scope_uses_resolved_roots_and_skips_plugins_config`..`test_14_aud09_auto_word_wrap_unconditional_rollback_when_auto_insert_false` (11) |
| 3 | [`03_L866-1328.py.txt`](03_L866-1328.py.txt) | 866-1328 | 23.2 | TestBugfixW1BReplaceUndoSaveKernel: `test_15_aud10_apply_delta_box_structural_and_records_atomicity`..`test_05_history_trim_at_cap_and_redo_cleared` (14) |
| 4 | [`04_L1329-1773.py.txt`](04_L1329-1773.py.txt) | 1329-1773 | 23.1 | TestV154NativeAdvEditing: `test_06_apply_delta_native_guards_path_batch_raw_and_lifetime`..`test_05_eof_plus_one_save_inactive_inject_and_write_failure` (10) |

## Symbols

### `class _Value` (39-47) [1]
- `__init__` 40-41 [1]
- `get` 43-44 [1]
- `set` 46-47 [1]

### `class _Text` (50-58) [1]
- `__init__` 51-52 [1]
- `get` 54-55 [1]
- `winfo_exists` 57-58 [1]

### `class TestBugfixW1BReplaceUndoSaveKernel` (61-1021) [1-3]
- `_make_app` 64-130 [1]
- `_replace_all_dialogs` 132-137 [1]
- `test_bundle_paste_targets_zero_preserves_locks_segments_and_single_history_step` 139-172 [1]
- `test_bundle_paste_short_source_flattening_and_placeholder_guard` 174-209 [1]
- `test_import_rejects_cross_kind_before_apply` 211-230 [1]
- `test_bundle_import_projection_preserves_literal_headers_and_segments` 232-244 [1]
- `test_bundle_import_disposes_env_for_each_kind_on_success_and_failure` 246-281 [1]
  - cls `Loaded` 250-254 [1]
    - `__enter__` 253-253 [1]
    - `__exit__` 254-254 [1]
- `test_08_redirected_resources_resolution_layouts_priority_and_validation` 283-322 [1]
- `test_09_inject_plan_scope_defaults_collisions_and_text_safeguard` 324-354 [1]
- `test_10_destination_inject_preserves_source_and_tracks_destination_backup_and_hash` 356-415 [1]
- `test_11_xu003_guard_blocks_destination_before_writer` 417-437 [1]
- `test_01_replace_all_project_scope_uses_resolved_roots_and_skips_plugins_config` 440-479 [2]
- `test_02_replace_all_open_v2_script_reparses_doc_and_preserves_dirty_on_parse_failure` 481-533 [2]
- `test_03_replace_next_guards_box0_active_without_mutating_dialogue_box` 535-546 [2]
- `test_04_replace_next_preserves_multisegment_boundaries_and_records_uid` 548-578 [2]
- `_make_atomic_undo_app` 580-597 [2]
- `test_05_on_undo_and_on_redo_rollback_atomic_on_mid_batch_false_or_exception` 599-656 [2]
  - `apply` 609-616 [2]
  - `apply_with_failed_rollback` 636-643 [2]
- `test_06_on_save_uses_canonical_matched_key_for_case_variant_open_documents` 658-689 [2]
- `test_07_modified_box_uids_updated_on_mtl_apply_and_undo_box_edit_delta` 691-758 [2]
- `test_12_aud06_undo_batch_single_file_ownership_and_exception_discard` 760-786 [2]
- `test_13_aud08_inject_reserved_names_and_post_mkdir_reparse_toctou` 788-819 [2]
- `test_14_aud09_auto_word_wrap_unconditional_rollback_when_auto_insert_false` 821-864 [2]
  - `fail_on_second` 853-857 [2]
- `test_15_aud10_apply_delta_box_structural_and_records_atomicity` 866-921 [3]
  - `fail_second_insert` 890-894 [3]
  - `fail_first_rebuild` 911-915 [3]
- `test_16_aud19bc_bundle_io_rollback_and_textasset_disambiguation` 923-970 [3]
  - cls `_FakeData` 952-957 [3]
    - `save` 956-957 [3]
- `test_17_aud03_selection_uid_remap_and_subtitle_structural_guards` 972-1007 [3]
- `test_18_aud23d_teardown_cancels_pending_dnd_after_job` 1009-1021 [3]

### `class TestV154NativeAdvEditing` (1024-1527) [3-4]
- `_print` 1033-1035 [3]
- `_size` 1037-1039 [3]
- `_window` 1041-1043 [3]
- `_adv_app` 1045-1119 [3]
- `test_01_apply_commits_one_native_delta_with_exact_rollback_state` 1121-1164 [3]
- `test_02_denied_stale_reentrant_and_unconfirmed_calls_have_no_side_effects` 1166-1201 [3]
- `test_03_undo_redo_native_restores_exact_token_and_saved_baseline` 1203-1241 [3]
- `test_04_journal_failure_restores_args_dirty_and_stacks` 1243-1264 [3]
- `test_04b_checkpoint_failure_restores_args_dirty_and_stacks` 1266-1297 [3]
- `test_05_history_trim_at_cap_and_redo_cleared` 1299-1327 [3]
- `test_06_apply_delta_native_guards_path_batch_raw_and_lifetime` 1329-1365 [4]
- `test_07_on_undo_redo_raw_mode_guard_preserves_native_op` 1367-1384 [4]
- `test_08_command_only_save_skips_xuat_but_mixed_and_retry_do_not` 1386-1433 [4]
- `test_09_uncertain_baseline_withholds_speculative_fallback` 1435-1464 [4]
- `test_10_stale_uid_cache_is_dropped_and_mixed_edit_syncs` 1466-1527 [4]

### `class TestV155LocalAdvHostKernel` (1530-1769) [4]
- `test_01_local_preview_stable_apply_undo_redo_and_baselines` 1531-1583 [4]
- `test_02_dedicated_and_shared_consent_routing` 1585-1606 [4]
- `test_03_rollback_on_rebuild_publish_checkpoint_and_undo_redo_failures` 1608-1677 [4]
- `test_04_tampered_delta_tombstone_and_lifetime_rejected` 1679-1709 [4]
- `test_05_eof_plus_one_save_inactive_inject_and_write_failure` 1711-1769 [4]
