# `core/story_dispatch.py` — 742L | 33.9 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:dc78fa7ce89e
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `re`, `secrets`, `shutil`, `stat`, `tempfile`, `zipfile`, `zlib`, `collections`, `contextlib`, `itertools`, `pathlib`, `typing`, `.`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-373.py.txt`](01_L1-373.py.txt) | 1-373 | 16.5 | module: `_web_prompt`..`_same_reply` (24) |
| 2 | [`02_L374-742.py.txt`](02_L374-742.py.txt) | 374-742 | 17.4 | module: `_read_zip`..`collect` (7) |

## Symbols

### `module`
- `_web_prompt` 68-73 [1]
- `_batch_prompts` 76-92 [1]
- `render_agents_md` 98-118 [1]
- `_check_batch_size` 121-123 [1]
- `_group_key` 126-129 [1]
- `partition_episodes` 132-149 [1]
- `estimate_episode_tokens` 152-161 [1]
- `partition_episodes_by_tokens` 164-188 [1]
  - `flush` 169-173 [1]
- `_dispatch_options` 191-195 [1]
- `_validate_dispatch` 198-212 [1]
- `_transport` 215-217 [1]
- `read_record` 220-226 [1]
- `_read_isolation_ledger` 229-246 [1]
- `_save_isolation_ledger` 249-250 [1]
- `record_isolation` 253-261 [1]
- `resolve_isolation` 264-272 [1]
- `open_isolations` 275-277 [1]
- `_job_files` 280-305 [1]
- `_write_job` 308-311 [1]
- `_write_zip` 314-319 [1]
- `_prune_backups` 322-333 [1]
- `_publish_dispatch` 336-359 [1]
- `_reply_name` 362-365 [1]
- `_same_reply` 368-371 [1]
- `_read_zip` 374-410 [2]
- `_archive_return` 413-417 [2]
- `retry_isolated` 420-460 [2]
- `_retry_seed` 463-482 [2]
- `send` 485-620 [2]
- `_import_reply` 623-674 [2]
- `collect` 677-742 [2]
