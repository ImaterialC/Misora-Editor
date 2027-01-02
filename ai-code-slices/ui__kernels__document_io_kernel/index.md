# `ui/kernels/document_io_kernel.py` — 2718L | 118.1 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:7582ccc81e51
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `pathlib`, `typing`, `ui`; 15 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-644.py.txt`](01_L1-644.py.txt) | 1-644 | 28.6 | module: `on_force_open_file`..`open_file` (13) |
| 2 | [`02_L645-1134.py.txt`](02_L645-1134.py.txt) | 645-1134 | 22.5 | module: `_update_views`..`_build_doc_structural_signatures` (6) |
| 3 | [`03_L1135-1667.py.txt`](03_L1135-1667.py.txt) | 1135-1667 | 23.0 | module: `_snapshot_and_remap_doc_metadata`..`_prompt_external_bundle_conflict` (5) |
| 4 | [`04_L1668-2213.py.txt`](04_L1668-2213.py.txt) | 1668-2213 | 23.3 | module: `_check_external_bundle_conflict_before_save`..`on_inject` (6) |
| 5 | [`05_L2214-2718.py.txt`](05_L2214-2718.py.txt) | 2214-2718 | 20.8 | module: `on_inject_all`..`on_import_from_unity3d` (10) |

## Symbols

### `module`
- `on_force_open_file` 11-19 [1]
- `_process_opened_folder` 22-134 [1]
- `search_scope_path` 137-150 [1]
- `_set_project_folder` 153-161 [1]
- `_resolve_xuat_text_root` 164-179 [1]
- `_norm_meta_path_key` 182-189 [1]
- `_extract_or_compute_bundle_fingerprint` 192-209 [1]
- `_is_lipsync_doc` 212-217 [1]
- `_lipsync_context_tag` 220-227 [1]
- `_load_supported_bundle` 230-248 [1]
- `_sync_speaker_controls_for_doc` 251-268 [1]
- `_reject_unsupported_structural_op` 271-281 [1]
- `open_file` 284-642 [1]
- `_update_views` 645-954 [2]
- `_update_raw_view` 957-1006 [2]
- `_sync_raw_edit_buttons` 1009-1033 [2]
- `_sync_clean_view_to_current_box` 1036-1097 [2]
- `_box_structural_signature` 1100-1117 [2]
- `_build_doc_structural_signatures` 1120-1132 [2]
- `_snapshot_and_remap_doc_metadata` 1135-1243 [3]
- `_reload_diverged_entry_from_disk` 1246-1453 [3]
- `_prompt_external_text_conflict` 1456-1520 [3]
- `_check_external_text_conflict_before_save` 1523-1598 [3]
- `_prompt_external_bundle_conflict` 1601-1665 [3]
- `_check_external_bundle_conflict_before_save` 1668-1727 [4]
- `_handle_stale_disk_diverged_before_save` 1730-1774 [4]
- `_resolve_inject_destination_info` 1777-1787 [4]
- `_collect_open_doc_descriptors` 1790-1880 [4]
- `_inject_document_entry` 1883-2086 [4]
- `on_inject` 2089-2211 [4]
- `on_inject_all` 2214-2216 [5]
- `_find_open_doc_key` 2219-2234 [5]
- `on_open_file` 2237-2277 [5]
- `on_open_folder` 2280-2287 [5]
- `on_open_project` 2290-2306 [5]
- `open_project` 2309-2463 [5]
- `on_import_script` 2466-2509 [5]
- `_is_point_in_editor_workspace` 2512-2583 [5]
- `_handle_workspace_unity3d_drop` 2586-2626 [5]
- `on_import_from_unity3d` 2629-2718 [5]

## Warnings
- Part 1 keeps a complete structural span at 644 lines (44 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
