# `core/story_worker.py` — 791L | 31.5 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:b7645bfb23bb
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `hashlib`, `json`, `os`, `re`, `stat`, `sys`, `tempfile`, `collections`, `itertools`, `pathlib`

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-395.py.txt`](01_L1-395.py.txt) | 1-395 | 14.4 | module: `encode`..`audit` (28) |
| 2 | [`02_L396-791.py.txt`](02_L396-791.py.txt) | 396-791 | 17.1 | module: `_ordinary`..`main` (15) |

## Symbols

### `module`
- `encode` 23-24 [1]
- `digest` 27-28 [1]
- `unique` 31-35 [1]
- `decode` 38-49 [1]
- `_read_bytes` 52-56 [1]
- `read` 59-60 [1]
- `_block_rows` 63-69 [1]
- `parse_block_reply` 72-78 [1]
- `_parse_slots` 81-106 [1]
- `_check_hold` 109-111 [1]
- `parse_direct_block_reply` 114-125 [1]
- `decode_episode_reply` 128-133 [1]
- `decode_reply` 136-141 [1]
- `read_reply` 144-145 [1]
- `fsync_directory_best_effort` 149-160 [1]
- `save` 163-178 [1]
- `auto_fix` 181-186 [1]
- `check_line` 189-206 [1]
- `check_ruby` 213-223 [1]
- `protect_equals` 242-245 [1]
- `expose_equals` 248-249 [1]
- `_validate_value` 252-268 [1]
- `_avoid` 271-283 [1]
- `_preview` 286-312 [1]
  - `restore` 301-302 [1]
- `_collapse` 315-332 [1]
- `_audit_line` 335-346 [1]
- `audit_partial` 349-372 [1]
- `audit` 375-393 [1]
- `_ordinary` 407-411 [2]
- `check_job_hygiene` 414-468 [2]
- `_checkpoint_parts` 471-484 [2]
- `checkpoint_details` 487-493 [2]
- `checkpoint_progress` 496-500 [2]
- `checkpoint_status` 503-505 [2]
- `_emit` 508-509 [2]
- `_load_seen` 512-529 [2]
- `_save_seen` 532-536 [2]
- `_print_window` 539-587 [2]
- `_window` 590-598 [2]
- `_translate` 601-628 [2]
  - `isolate` 614-616 [2]
- `_resume_checkpoint` 631-656 [2]
- `run_worker` 659-764 [2]
- `main` 767-783 [2]
