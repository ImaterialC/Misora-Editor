# `tests/test_bugfix_w1b_replace_undo_save_kernel.py` — 1020L | 54.3 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:4d65401d4891
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestBugfixW1BReplaceUndoSaveKernel` [1-2]

## Context
- **Imports:** `__future__`, `queue`, `tempfile`, `unittest`, `pathlib`, `types`, `misora`, `core`; 8 deferred
- **Classes (3):**
  - `_Value` L39-47 [1]
  - `_Text` L50-58 [1]
  - `TestBugfixW1BReplaceUndoSaveKernel(unittest.TestCase)` L61-1016 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-529.py.txt`](01_L1-529.py.txt) | 1-529 | 28.6 | module: `__init__`..`test_02_replace_all_open_v2_script_reparses_doc_and_preserves_dirty_on_parse_failure` (19) |
| 2 | [`02_L530-1020.py.txt`](02_L530-1020.py.txt) | 530-1020 | 25.8 | TestBugfixW1BReplaceUndoSaveKernel: `test_03_replace_next_guards_box0_active_without_mutating_dialogue_box`..`test_18_aud23d_teardown_cancels_pending_dnd_after_job` (13) |

## Symbols

### `class _Value` (39-47) [1]
- `__init__` 40-41 [1]
- `get` 43-44 [1]
- `set` 46-47 [1]

### `class _Text` (50-58) [1]
- `__init__` 51-52 [1]
- `get` 54-55 [1]
- `winfo_exists` 57-58 [1]

### `class TestBugfixW1BReplaceUndoSaveKernel` (61-1016) [1-2]
- `_make_app` 64-126 [1]
- `_replace_all_dialogs` 128-133 [1]
- `test_bundle_paste_targets_zero_preserves_locks_segments_and_single_history_step` 135-168 [1]
- `test_bundle_paste_short_source_flattening_and_placeholder_guard` 170-205 [1]
- `test_import_rejects_cross_kind_before_apply` 207-226 [1]
- `test_bundle_import_projection_preserves_literal_headers_and_segments` 228-240 [1]
- `test_bundle_import_disposes_env_for_each_kind_on_success_and_failure` 242-277 [1]
  - cls `Loaded` 246-250 [1]
    - `__enter__` 249-249 [1]
    - `__exit__` 250-250 [1]
- `test_08_redirected_resources_resolution_layouts_priority_and_validation` 279-318 [1]
- `test_09_inject_plan_scope_defaults_collisions_and_text_safeguard` 320-350 [1]
- `test_10_destination_inject_preserves_source_and_tracks_destination_backup_and_hash` 352-410 [1]
- `test_11_xu003_guard_blocks_destination_before_writer` 412-432 [1]
- `test_01_replace_all_project_scope_uses_resolved_roots_and_skips_plugins_config` 435-474 [1]
- `test_02_replace_all_open_v2_script_reparses_doc_and_preserves_dirty_on_parse_failure` 476-528 [1]
- `test_03_replace_next_guards_box0_active_without_mutating_dialogue_box` 530-541 [2]
- `test_04_replace_next_preserves_multisegment_boundaries_and_records_uid` 543-573 [2]
- `_make_atomic_undo_app` 575-592 [2]
- `test_05_on_undo_and_on_redo_rollback_atomic_on_mid_batch_false_or_exception` 594-651 [2]
  - `apply` 604-611 [2]
  - `apply_with_failed_rollback` 631-638 [2]
- `test_06_on_save_uses_canonical_matched_key_for_case_variant_open_documents` 653-684 [2]
- `test_07_modified_box_uids_updated_on_mtl_apply_and_undo_box_edit_delta` 686-753 [2]
- `test_12_aud06_undo_batch_single_file_ownership_and_exception_discard` 755-781 [2]
- `test_13_aud08_inject_reserved_names_and_post_mkdir_reparse_toctou` 783-814 [2]
- `test_14_aud09_auto_word_wrap_unconditional_rollback_when_auto_insert_false` 816-859 [2]
  - `fail_on_second` 848-852 [2]
- `test_15_aud10_apply_delta_box_structural_and_records_atomicity` 861-916 [2]
  - `fail_second_insert` 885-889 [2]
  - `fail_first_rebuild` 906-910 [2]
- `test_16_aud19bc_bundle_io_rollback_and_textasset_disambiguation` 918-965 [2]
  - cls `_FakeData` 947-952 [2]
    - `save` 951-952 [2]
- `test_17_aud03_selection_uid_remap_and_subtitle_structural_guards` 967-1002 [2]
- `test_18_aud23d_teardown_cancels_pending_dnd_after_job` 1004-1016 [2]
