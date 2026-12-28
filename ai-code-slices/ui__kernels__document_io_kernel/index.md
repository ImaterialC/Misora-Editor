# `ui/kernels/document_io_kernel.py` — 2384L | 103.2 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:72361f06ae39
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `pathlib`, `typing`, `ui`; 7 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-625.py.txt`](01_L1-625.py.txt) | 1-625 | 27.7 | module: `on_force_open_file`..`open_file` (13) |
| 2 | [`02_L626-1029.py.txt`](02_L626-1029.py.txt) | 626-1029 | 18.3 | module: `_update_views`..`_build_doc_structural_signatures` (6) |
| 3 | [`03_L1030-1459.py.txt`](03_L1030-1459.py.txt) | 1030-1459 | 18.0 | module: `_snapshot_and_remap_doc_metadata`..`_resolve_inject_destination_info` (6) |
| 4 | [`04_L1460-1902.py.txt`](04_L1460-1902.py.txt) | 1460-1902 | 19.4 | module: `_collect_open_doc_descriptors`..`_find_open_doc_key` (5) |
| 5 | [`05_L1903-2384.py.txt`](05_L1903-2384.py.txt) | 1903-2384 | 19.9 | module: `on_open_file`..`on_import_from_unity3d` (8) |

## Symbols

### `module`
- `on_force_open_file` 11-19 [1]
- `_process_opened_folder` 22-120 [1]
- `search_scope_path` 123-136 [1]
- `_set_project_folder` 139-147 [1]
- `_resolve_xuat_text_root` 150-165 [1]
- `_norm_meta_path_key` 168-175 [1]
- `_extract_or_compute_bundle_fingerprint` 178-195 [1]
- `_is_lipsync_doc` 198-203 [1]
- `_lipsync_context_tag` 206-213 [1]
- `_load_supported_bundle` 216-234 [1]
- `_sync_speaker_controls_for_doc` 237-254 [1]
- `_reject_unsupported_structural_op` 257-267 [1]
- `open_file` 270-623 [1]
- `_update_views` 626-871 [2]
- `_update_raw_view` 874-923 [2]
- `_sync_raw_edit_buttons` 926-950 [2]
- `_sync_clean_view_to_current_box` 953-992 [2]
- `_box_structural_signature` 995-1012 [2]
- `_build_doc_structural_signatures` 1015-1027 [2]
- `_snapshot_and_remap_doc_metadata` 1030-1138 [3]
- `_reload_diverged_entry_from_disk` 1141-1268 [3]
- `_prompt_external_bundle_conflict` 1271-1335 [3]
- `_check_external_bundle_conflict_before_save` 1338-1397 [3]
- `_handle_stale_disk_diverged_before_save` 1400-1444 [3]
- `_resolve_inject_destination_info` 1447-1457 [3]
- `_collect_open_doc_descriptors` 1460-1550 [4]
- `_inject_document_entry` 1553-1753 [4]
- `on_inject` 1756-1877 [4]
- `on_inject_all` 1880-1882 [4]
- `_find_open_doc_key` 1885-1900 [4]
- `on_open_file` 1903-1943 [5]
- `on_open_folder` 1946-1953 [5]
- `on_open_project` 1956-1972 [5]
- `open_project` 1975-2129 [5]
- `on_import_script` 2132-2175 [5]
- `_is_point_in_editor_workspace` 2178-2249 [5]
- `_handle_workspace_unity3d_drop` 2252-2292 [5]
- `on_import_from_unity3d` 2295-2384 [5]

## Warnings
- Part 1 keeps a complete structural span at 625 lines (25 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
