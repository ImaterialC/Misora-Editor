# `core/story_config.py` — 1206L | 50.4 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:d39d13bdce06
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `stat`, `sys`, `collections`, `contextlib`, `dataclasses`, `pathlib`, `typing`, `.`, `.boot_guard`, `.story_family`, `.story_files`; 9 deferred
- **Classes (2):**
  - `WorkflowPaths` L66-93 [1]
  - `InstalledBundle` L432-440 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-431.py.txt`](01_L1-431.py.txt) | 1-431 | 17.8 | module: `__post_init__`..`resolve_workflow_paths` (13) |
| 2 | [`02_L432-831.py.txt`](02_L432-831.py.txt) | 432-831 | 14.8 | module: `_latest_manifest`..`lock` (16) |
| 3 | [`03_L832-1206.py.txt`](03_L832-1206.py.txt) | 832-1206 | 17.8 | module: `checked`..`_workflow_module` (10) |

## Symbols

### `module`
- `validate_agent_batch_tokens` 96-101 [1]
- `validate_batch_tokens` 104-107 [1]
- `validate_output_subdir` 110-126 [1]
- `normalize_workflow_config` 129-154 [1]
- `load_misora_config` 157-170 [1]
- `save_workflow_config` 173-235 [1]
- `_is_translation_root` 238-244 [1]
- `_is_cdn_root` 247-257 [1]
- `_safe_child_dirs` 260-266 [1]
- `_regular_db` 269-274 [1]
- `discover_workflow_paths` 277-346 [1]
  - `cdn_candidate` 300-302 [1]
  - `first_hint` 304-314 [1]
- `resolve_workflow_paths` 349-429 [1]
  - `hint` 372-374 [1]
- `_latest_manifest` 442-465 [2]
- `_has_disk_manifest` 468-473 [2]
- `_read` 476-487 [2]
- `_classify_resource_path` 490-524 [2]
- `_raise_scan_error` 527-528 [2]
- `iter_resource_bundles` 531-571 [2]
- `_scan_redirected_resources_all` 574-630 [2]
- `_scan_redirected_resources` 633-643 [2]
- `is_path_within` 646-653 [2]
- `_paths_overlap_resolved` 656-659 [2]
- `_resolve_config_path` 662-668 [2]
- `select_targets` 671-703 [2]
- `manifest_rows` 706-721 [2]
- `_read_lock_owner` 724-740 [2]
- `_win32_lock_fd` 743-775 [2]
  - cls `_OVERLAPPED` 747-754 [2]
- `lock` 778-829 [2]
- `checked` 832-833 [3]
- `_read_kyouka_inventory` 836-845 [3]
- `_load_kyouka_inventory` 848-876 [3]
- `_save_kyouka_inventory` 879-893 [3]
- `_snapshot_path` 896-898 [3]
- `_source_path` 901-911 [3]
- `_local_status` 914-924 [3]
- `_sync_ids` 927-954 [3]
- `sync_cdn` 957-1197 [3]
  - `_check_one` 1020-1025 [3]
  - `_consume_parsed` 1078-1088 [3]
- `_workflow_module` 1200-1206 [3]

### `class WorkflowPaths` (66-93) [1]
- `__post_init__` 88-93 [1]

### `class InstalledBundle` (432-440) [2]
