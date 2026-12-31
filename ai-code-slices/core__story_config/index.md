# `core/story_config.py` — 1188L | 49.3 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:11d4a788126a
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `stat`, `sys`, `collections`, `contextlib`, `dataclasses`, `pathlib`, `typing`, `.`, `.boot_guard`, `.story_family`, `.story_files`; 8 deferred
- **Classes (2):**
  - `WorkflowPaths` L66-93 [1]
  - `InstalledBundle` L418-426 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-417.py.txt`](01_L1-417.py.txt) | 1-417 | 16.9 | module: `__post_init__`..`resolve_workflow_paths` (13) |
| 2 | [`02_L418-817.py.txt`](02_L418-817.py.txt) | 418-817 | 14.8 | module: `_latest_manifest`..`lock` (16) |
| 3 | [`03_L818-1188.py.txt`](03_L818-1188.py.txt) | 818-1188 | 17.6 | module: `checked`..`_workflow_module` (10) |

## Symbols

### `module`
- `validate_agent_batch_tokens` 96-101 [1]
- `validate_batch_tokens` 104-107 [1]
- `validate_output_subdir` 110-124 [1]
- `normalize_workflow_config` 127-152 [1]
- `load_misora_config` 155-168 [1]
- `save_workflow_config` 171-221 [1]
- `_is_translation_root` 224-230 [1]
- `_is_cdn_root` 233-243 [1]
- `_safe_child_dirs` 246-252 [1]
- `_regular_db` 255-260 [1]
- `discover_workflow_paths` 263-332 [1]
  - `cdn_candidate` 286-288 [1]
  - `first_hint` 290-300 [1]
- `resolve_workflow_paths` 335-415 [1]
  - `hint` 358-360 [1]
- `_latest_manifest` 428-451 [2]
- `_has_disk_manifest` 454-459 [2]
- `_read` 462-473 [2]
- `_classify_resource_path` 476-510 [2]
- `_raise_scan_error` 513-514 [2]
- `iter_resource_bundles` 517-557 [2]
- `_scan_redirected_resources_all` 560-616 [2]
- `_scan_redirected_resources` 619-629 [2]
- `is_path_within` 632-639 [2]
- `_paths_overlap_resolved` 642-645 [2]
- `_resolve_config_path` 648-654 [2]
- `select_targets` 657-689 [2]
- `manifest_rows` 692-707 [2]
- `_read_lock_owner` 710-726 [2]
- `_win32_lock_fd` 729-761 [2]
  - cls `_OVERLAPPED` 733-740 [2]
- `lock` 764-815 [2]
- `checked` 818-819 [3]
- `_read_kyouka_inventory` 822-831 [3]
- `_load_kyouka_inventory` 834-862 [3]
- `_save_kyouka_inventory` 865-879 [3]
- `_snapshot_path` 882-884 [3]
- `_source_path` 887-897 [3]
- `_local_status` 900-910 [3]
- `_sync_ids` 913-940 [3]
- `sync_cdn` 943-1179 [3]
  - `_check_one` 1002-1007 [3]
  - `_consume_parsed` 1060-1070 [3]
- `_workflow_module` 1182-1188 [3]

### `class WorkflowPaths` (66-93) [1]
- `__post_init__` 88-93 [1]

### `class InstalledBundle` (418-426) [2]
