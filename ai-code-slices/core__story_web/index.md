# `core/story_web.py` — 1531L | 68.3 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:5eb99330a8f4
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `GitHubBoard` [1-2]

## Context
- **Imports:** `__future__`, `ctypes`, `json`, `os`, `re`, `secrets`, `shutil`, `subprocess`, `tempfile`, `time`, `base64`, `concurrent`, `pathlib`, `urllib`, `.`, `.story_config`, `.story_dispatch`, `.story_files`
- **Classes (3):**
  - `_GitHubAPIError(ValueError)` L48-52 [1]
  - `_NoRedirect(HTTPRedirectHandler)` L55-57 [1]
  - `GitHubBoard` L411-725 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-504.py.txt`](01_L1-504.py.txt) | 1-504 | 21.0 | module: `__init__`..`head_sha` (21) |
| 2 | [`02_L505-1010.py.txt`](02_L505-1010.py.txt) | 505-1010 | 22.8 | GitHubBoard: `commit_tree_sha`..`_plan_web_shards` (27) |
| 3 | [`03_L1011-1531.py.txt`](03_L1011-1531.py.txt) | 1011-1531 | 24.5 | module: `_publish_packets`..`prune_remote_misora_runs` (8) |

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
- `_git_push_with_progress` 257-315 [1]
- `_publish_managed_git` 318-408 [1]
  - `staged` 359-363 [1]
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
- `repair_board` 931-935 [2]
- `repair_publication` 938-986 [2]
- `_plan_web_shards` 989-1008 [2]
- `_publish_packets` 1011-1150 [3]
- `publish_web` 1153-1176 [3]
- `_collect_git_results` 1179-1218 [3]
- `_web_results` 1221-1353 [3]
  - `_fetch_one` 1300-1313 [3]
- `_git_run_trees` 1356-1364 [3]
- `list_remote_misora_runs` 1367-1370 [3]
- `inspect_remote_misora_runs` 1373-1407 [3]
- `prune_remote_misora_runs` 1410-1531 [3]

### `class _GitHubAPIError` (48-52) [1]
- `__init__` 49-52 [1]

### `class _NoRedirect` (55-57) [1]
- `redirect_request` 56-57 [1]

### `class GitHubBoard` (411-725) [1-2]
- `__init__` 414-420 [1]
- `request` 422-484 [1]
- `verify_access` 486-497 [1]
- `head_sha` 499-503 [1]
- `commit_tree_sha` 505-509 [2]
- `_create_tree_chunks` 511-551 [2]
  - `_flush` 518-530 [2]
- `publish_files` 553-578 [2]
- `_tree_rows` 580-582 [2]
- `_resolve_subtree` 584-592 [2]
- `_walk_subtree_blobs` 594-615 [2]
- `misora_run_trees` 617-630 [2]
- `list_misora_runs` 632-633 [2]
- `delete_misora_runs` 635-678 [2]
- `list_tree_blobs` 680-701 [2]
- `read_blob` 703-710 [2]
- `worker_branch_refs` 712-725 [2]

## Warnings
- Potential secret-like literals detected (1 pattern matches). Output duplicates source content; review before sharing or committing.
