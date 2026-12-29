# `ui/kernels/persistence_kernel.py` — 1287L | 56.9 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:d215a56612f3
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `re`, `typing`, `ui`; 4 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-419.py.txt`](01_L1-419.py.txt) | 1-419 | 16.3 | module: `_saved_text`..`_sync_active_doc_from_widgets` (20) |
| 2 | [`02_L420-854.py.txt`](02_L420-854.py.txt) | 420-854 | 20.8 | module: `on_save`..`_sync_entry_xuat` (8) |
| 3 | [`03_L855-1287.py.txt`](03_L855-1287.py.txt) | 855-1287 | 19.8 | module: `_has_pending_reload_edits`..`on_export_script` (9) |

## Symbols

### `module`
- `_saved_text` 11-13 [1]
- `_invalidate_search_cache_path` 16-26 [1]
- `_get_backup_dir` 29-37 [1]
- `_clear_hidden_box0_widgets` 40-92 [1]
- `_expected_widget_owner` 95-120 [1]
- `_stamp_widget_owner` 123-129 [1]
- `_clear_widget_owners` 132-139 [1]
- `_widget_owner_matches` 142-164 [1]
- `_flush_active_widget` 167-216 [1]
- `_doc_checkpoint_content` 219-227 [1]
- `_save_bundle_for_doc` 230-260 [1]
- `_refresh_entry_source_fingerprint` 263-281 [1]
- `_get_artificial_box_registry_path` 284-286 [1]
- `_get_file_sha256_safe` 289-302 [1]
- `_mark_document_dirty` 305-317 [1]
- `_dirty_state_changed` 320-342 [1]
- `_track_modified_box_uid` 345-357 [1]
- `_sync_modified_uids_from_indices` 360-370 [1]
- `_clearable_xuat_sets` 373-392 [1]
- `_sync_active_doc_from_widgets` 395-417 [1]
- `on_save` 420-437 [2]
- `_save_active_document_state` 440-478 [2]
- `_save_document_entry` 481-497 [2]
- `_persist_document_core` 500-710 [2]
  - `refuse_save` 519-522 [2]
  - `write_bundle` 584-593 [2]
- `_active_plain_text` 713-719 [2]
- `_save_box_registry` 722-742 [2]
- `_sync_active_xuat` 745-822 [2]
- `_sync_entry_xuat` 825-852 [2]
- `_has_pending_reload_edits` 855-904 [3]
- `on_reload` 907-925 [3]
- `_restore_bundle_atomic` 928-956 [3]
- `_sync_open_bundle_after_disk_restore` 959-1046 [3]
- `_sync_open_text_after_disk_restore` 1049-1131 [3]
- `on_save_project` 1134-1162 [3]
- `workspace_session` 1165-1205 [3]
- `save_project` 1208-1240 [3]
- `on_export_script` 1243-1287 [3]
