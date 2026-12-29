# `core/story_config.py` — 1008L | 40.8 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:5f2e589964ab
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `stat`, `sys`, `collections`, `contextlib`, `dataclasses`, `pathlib`, `typing`, `.`, `.boot_guard`, `.story_family`, `.story_files`; 6 deferred
- **Classes (2):**
  - `WorkflowPaths` L60-80 [1]
  - `InstalledBundle` L363-371 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-504.py.txt`](01_L1-504.py.txt) | 1-504 | 19.2 | module: `__post_init__`..`iter_resource_bundles` (18) |
| 2 | [`02_L505-1008.py.txt`](02_L505-1008.py.txt) | 505-1008 | 21.6 | module: `_scan_redirected_resources_all`..`_workflow_module` (19) |

## Symbols

### `module`
- `validate_batch_tokens` 83-86 [1]
- `validate_output_subdir` 89-103 [1]
- `normalize_workflow_config` 106-123 [1]
- `load_misora_config` 126-139 [1]
- `save_workflow_config` 142-183 [1]
- `_is_translation_root` 186-192 [1]
- `_is_cdn_root` 195-205 [1]
- `_safe_child_dirs` 208-214 [1]
- `_regular_db` 217-222 [1]
- `discover_workflow_paths` 225-288 [1]
  - `cdn_candidate` 248-250 [1]
- `resolve_workflow_paths` 291-360 [1]
  - `hint` 314-316 [1]
- `_latest_manifest` 373-396 [1]
- `_has_disk_manifest` 399-404 [1]
- `_read` 407-418 [1]
- `_classify_resource_path` 421-455 [1]
- `_raise_scan_error` 458-459 [1]
- `iter_resource_bundles` 462-502 [1]
- `_scan_redirected_resources_all` 505-561 [2]
- `_scan_redirected_resources` 564-574 [2]
- `_paths_overlap_resolved` 577-580 [2]
- `_resolve_config_path` 583-589 [2]
- `select_targets` 592-624 [2]
- `manifest_rows` 627-642 [2]
- `_read_lock_owner` 645-661 [2]
- `_win32_lock_fd` 664-696 [2]
  - cls `_OVERLAPPED` 668-675 [2]
- `lock` 699-750 [2]
- `checked` 753-754 [2]
- `_read_kyouka_inventory` 757-766 [2]
- `_load_kyouka_inventory` 769-797 [2]
- `_save_kyouka_inventory` 800-814 [2]
- `_snapshot_path` 817-819 [2]
- `_source_path` 822-832 [2]
- `_local_status` 835-845 [2]
- `_sync_ids` 848-875 [2]
- `sync_cdn` 878-999 [2]
- `_workflow_module` 1002-1008 [2]

### `class WorkflowPaths` (60-80) [1]
- `__post_init__` 78-80 [1]

### `class InstalledBundle` (363-371) [1]
