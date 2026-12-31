# `core/story_web.py` — 1450L | 63.8 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:d5cdc2121058
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `ctypes`, `json`, `os`, `re`, `secrets`, `shutil`, `subprocess`, `tempfile`, `time`, `base64`, `concurrent`, `pathlib`, `urllib`, `.`, `.story_config`, `.story_dispatch`, `.story_files`
- **Classes (3):**
  - `_GitHubAPIError(ValueError)` L48-52 [1]
  - `_NoRedirect(HTTPRedirectHandler)` L55-57 [1]
  - `GitHubBoard` L409-725 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-408.py.txt`](01_L1-408.py.txt) | 1-408 | 16.2 | module: `__init__`..`_publish_managed_git` (17) |
| 2 | [`02_L409-930.py.txt`](02_L409-930.py.txt) | 409-930 | 24.0 | module: `__init__`..`_select_transport` (27) |
| 3 | [`03_L931-1450.py.txt`](03_L931-1450.py.txt) | 931-1450 | 23.6 | module: `_plan_web_shards`..`prune_remote_misora_runs` (8) |

## Symbols

### `module`
- `_redact_auth` 60-61 [1]
- `has_git_cli` 64-66 [1]
- `_windows_github_credential` 69-98 [1]
  - cls `_Credential` 73-81 [1]
- `_auth_helper_output` 101-111 [1]
- `_env_github_token` 114-119 [1]
- `resolve_github_token` 122-145 [1]
- `probe_github_auth` 148-160 [1]
- `detect_git_remote_slug` 163-182 [1]
- `_git_extra_auth_args` 185-191 [1]
- `preflight_git_board` 194-225 [1]
- `_managed_cache_dir` 228-232 [1]
- `_managed_remote_url` 235-236 [1]
- `_ensure_managed_bare_repo` 239-254 [1]
- `_git_push_with_progress` 257-313 [1]
- `_publish_managed_git` 316-406 [1]
  - `staged` 357-361 [1]
- `_git_process` 728-750 [2]
- `_git_bytes` 753-754 [2]
- `_git` 757-758 [2]
- `_infer_web_repo` 761-766 [2]
- `_validate_web_repo` 769-808 [2]
- `_sync_web_repo` 811-816 [2]
- `_publish_web` 819-845 [2]
  - `staged` 825-827 [2]
- `_fetch_web_refs` 848-873 [2]
- `_web_entries` 876-892 [2]
- `_web_blob` 895-908 [2]
- `_web_preference` 911-916 [2]
- `_select_transport` 919-928 [2]
- `_plan_web_shards` 931-950 [3]
- `_publish_packets` 953-1088 [3]
- `publish_web` 1091-1114 [3]
- `_collect_git_results` 1117-1156 [3]
- `_web_results` 1159-1276 [3]
  - `_fetch_one` 1244-1257 [3]
- `_git_list_misora_runs` 1279-1293 [3]
- `list_remote_misora_runs` 1296-1331 [3]
- `prune_remote_misora_runs` 1334-1450 [3]

### `class _GitHubAPIError` (48-52) [1]
- `__init__` 49-52 [1]

### `class _NoRedirect` (55-57) [1]
- `redirect_request` 56-57 [1]

### `class GitHubBoard` (409-725) [2]
- `__init__` 412-418 [2]
- `request` 420-480 [2]
- `verify_access` 482-493 [2]
- `head_sha` 495-499 [2]
- `commit_tree_sha` 501-505 [2]
- `_create_tree_chunks` 507-547 [2]
  - `_flush` 514-526 [2]
- `publish_files` 549-574 [2]
- `_tree_rows` 576-578 [2]
- `_resolve_subtree` 580-588 [2]
- `_walk_subtree_blobs` 590-611 [2]
- `list_misora_runs` 613-624 [2]
- `delete_misora_runs` 626-678 [2]
- `list_tree_blobs` 680-701 [2]
- `read_blob` 703-710 [2]
- `worker_branch_refs` 712-725 [2]

## Warnings
- Potential secret-like literals detected (1 pattern matches). Output duplicates source content; review before sharing or committing.
