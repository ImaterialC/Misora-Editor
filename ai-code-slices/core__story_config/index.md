# `core/story_config.py` — 1190L | 49.4 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:1a004dadaab6
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `stat`, `sys`, `collections`, `contextlib`, `dataclasses`, `pathlib`, `typing`, `.`, `.boot_guard`, `.story_family`, `.story_files`; 8 deferred
- **Classes (2):**
  - `WorkflowPaths` L66-93 [1]
  - `InstalledBundle` L420-428 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-419.py.txt`](01_L1-419.py.txt) | 1-419 | 17.0 | module: `__post_init__`..`resolve_workflow_paths` (13) |
| 2 | [`02_L420-819.py.txt`](02_L420-819.py.txt) | 420-819 | 14.8 | module: `_latest_manifest`..`lock` (16) |
| 3 | [`03_L820-1190.py.txt`](03_L820-1190.py.txt) | 820-1190 | 17.6 | module: `checked`..`_workflow_module` (10) |

## Symbols

### `module`
- `validate_agent_batch_tokens` 96-101 [1]
- `validate_batch_tokens` 104-107 [1]
- `validate_output_subdir` 110-126 [1]
- `normalize_workflow_config` 129-154 [1]
- `load_misora_config` 157-170 [1]
- `save_workflow_config` 173-223 [1]
- `_is_translation_root` 226-232 [1]
- `_is_cdn_root` 235-245 [1]
- `_safe_child_dirs` 248-254 [1]
- `_regular_db` 257-262 [1]
- `discover_workflow_paths` 265-334 [1]
  - `cdn_candidate` 288-290 [1]
  - `first_hint` 292-302 [1]
- `resolve_workflow_paths` 337-417 [1]
  - `hint` 360-362 [1]
- `_latest_manifest` 430-453 [2]
- `_has_disk_manifest` 456-461 [2]
- `_read` 464-475 [2]
- `_classify_resource_path` 478-512 [2]
- `_raise_scan_error` 515-516 [2]
- `iter_resource_bundles` 519-559 [2]
- `_scan_redirected_resources_all` 562-618 [2]
- `_scan_redirected_resources` 621-631 [2]
- `is_path_within` 634-641 [2]
- `_paths_overlap_resolved` 644-647 [2]
- `_resolve_config_path` 650-656 [2]
- `select_targets` 659-691 [2]
- `manifest_rows` 694-709 [2]
- `_read_lock_owner` 712-728 [2]
- `_win32_lock_fd` 731-763 [2]
  - cls `_OVERLAPPED` 735-742 [2]
- `lock` 766-817 [2]
- `checked` 820-821 [3]
- `_read_kyouka_inventory` 824-833 [3]
- `_load_kyouka_inventory` 836-864 [3]
- `_save_kyouka_inventory` 867-881 [3]
- `_snapshot_path` 884-886 [3]
- `_source_path` 889-899 [3]
- `_local_status` 902-912 [3]
- `_sync_ids` 915-942 [3]
- `sync_cdn` 945-1181 [3]
  - `_check_one` 1004-1009 [3]
  - `_consume_parsed` 1062-1072 [3]
- `_workflow_module` 1184-1190 [3]

### `class WorkflowPaths` (66-93) [1]
- `__post_init__` 88-93 [1]

### `class InstalledBundle` (420-428) [2]
