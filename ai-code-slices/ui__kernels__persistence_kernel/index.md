# `ui/kernels/persistence_kernel.py` — 1655L | 73.1 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:19962d9573c6
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `re`, `typing`, `ui`; 9 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-544.py.txt`](01_L1-544.py.txt) | 1-544 | 21.7 | module: `_saved_text`..`on_save` (22) |
| 2 | [`02_L545-1089.py.txt`](02_L545-1089.py.txt) | 545-1089 | 25.5 | module: `_save_active_document_state`..`_sync_active_xuat` (6) |
| 3 | [`03_L1090-1655.py.txt`](03_L1090-1655.py.txt) | 1090-1655 | 25.8 | module: `_sync_entry_xuat`..`on_export_script` (10) |

## Symbols

### `module`
- `_saved_text` 11-13 [1]
- `_invalidate_search_cache_path` 16-26 [1]
- `_get_backup_dir` 29-37 [1]
- `_clear_hidden_box0_widgets` 40-92 [1]
- `_expected_widget_owner` 95-126 [1]
- `_stamp_widget_owner` 129-140 [1]
- `_clear_widget_owners` 143-155 [1]
- `_widget_owner_matches` 158-175 [1]
- `_flush_active_widget` 178-283 [1]
- `_doc_checkpoint_content` 286-294 [1]
- `_save_bundle_for_doc` 297-327 [1]
- `_refresh_entry_source_fingerprint` 330-348 [1]
- `_get_artificial_box_registry_path` 351-353 [1]
- `_get_file_sha256_safe` 356-369 [1]
- `_mark_document_dirty` 372-384 [1]
- `_dirty_state_changed` 387-409 [1]
- `_track_modified_box_uid` 412-424 [1]
- `_sync_modified_uids_from_indices` 427-437 [1]
- `_clearable_xuat_sets` 440-459 [1]
- `_sync_active_doc_from_widgets` 462-484 [1]
- `_resolve_dirty_raw_mode_before_save` 487-520 [1]
- `on_save` 523-542 [1]
- `_save_active_document_state` 545-588 [2]
- `_save_document_entry` 591-607 [2]
- `_persist_document_core` 610-975 [2]
  - `refuse_save` 617-620 [2]
  - `write_bundle` 751-760 [2]
  - `_write_text` 803-815 [2]
- `_active_plain_text` 978-984 [2]
- `_save_box_registry` 987-1007 [2]
- `_sync_active_xuat` 1010-1087 [2]
- `_sync_entry_xuat` 1090-1117 [3]
- `_has_pending_reload_edits` 1120-1169 [3]
- `on_reload` 1172-1190 [3]
- `_restore_bundle_atomic` 1193-1240 [3]
- `_sync_open_bundle_after_disk_restore` 1243-1401 [3]
- `_sync_open_text_after_disk_restore` 1404-1488 [3]
- `on_save_project` 1491-1519 [3]
- `workspace_session` 1522-1572 [3]
- `save_project` 1575-1608 [3]
- `on_export_script` 1611-1655 [3]
