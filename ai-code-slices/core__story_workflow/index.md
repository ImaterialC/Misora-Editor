# `core/story_workflow.py` — 1113L | 46.4 KB | `python_ast` (valid) | Base: `eeebbbf` | sha256-lf:2b2f6489f807
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `argparse`, `collections`, `dataclasses`, `contextlib`, `secrets`, `time`, `json`, `os`, `pathlib`, `re`, `stat`, `subprocess`, `sys`, `typing`, `zipfile`, `.`, `.story_packet`, `.story_batch`; 2 deferred
- **Classes (3):**
  - `WorkflowPaths` L68-76 [1]
  - `InstalledBundle` L298-306 [1]
  - `Library` L602-1008 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-570.py.txt`](01_L1-570.py.txt) | 1-570 | 21.3 | module: `validate_output_subdir`..`_resolve_config_path` (20) |
| 2 | [`02_L571-1113.py.txt`](02_L571-1113.py.txt) | 571-1113 | 25.1 | module: `manifest_rows`..`main` (22) |

## Symbols

### `module`
- `validate_output_subdir` 79-93 [1]
- `normalize_workflow_config` 96-108 [1]
- `load_misora_config` 111-123 [1]
- `save_workflow_config` 126-158 [1]
- `_is_translation_root` 161-165 [1]
- `_is_cdn_root` 168-172 [1]
- `_safe_child_dirs` 175-181 [1]
- `discover_workflow_paths` 184-237 [1]
- `resolve_workflow_paths` 240-295 [1]
- `_latest_manifest` 308-326 [1]
- `_read` 329-335 [1]
- `_classify_resource_path` 338-372 [1]
- `_raise_scan_error` 375-376 [1]
- `_scan_redirected_resources` 379-458 [1]
- `_paths_overlap_resolved` 460-463 [1]
- `_git` 466-487 [1]
- `_infer_web_repo` 490-495 [1]
- `_validate_web_repo` 498-536 [1]
- `_sync_web_repo` 539-541 [1]
- `_resolve_config_path` 543-549 [1]
- `manifest_rows` 571-582 [2]
- `lock` 585-595 [2]
- `checked` 598-599 [2]
- `sum_counts` 1011-1015 [2]
- `choose` 1018-1026 [2]
- `main` 1029-1106 [2]

### `class WorkflowPaths` (68-76) [1]

### `class InstalledBundle` (298-306) [1]

### `class Library` (602-1008) [2]
- `__init__` 603-618 [2]
- `source` 620-621 [2]
- `scan` 623-682 [2]
- `snapshot` 684-686 [2]
- `status` 688-704 [2]
- `show` 706-715 [2]
- `result` 717-718 [2]
- `receipt` 720-721 [2]
- `create` 723-784 [2]
- `assignment` 786-792 [2]
- `packet` 794-798 [2]
- `apply` 800-834 [2]
  - `occupied` 824-826 [2]
- `web` 837-849 [2]
- `send` 851-931 [2]
- `collect` 933-981 [2]
- `remove` 983-1008 [2]
