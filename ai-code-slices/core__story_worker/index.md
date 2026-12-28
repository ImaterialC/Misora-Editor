# `core/story_worker.py` — 698L | 27.4 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:3eb959afa172
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `hashlib`, `json`, `os`, `re`, `stat`, `sys`, `tempfile`, `collections`, `itertools`, `pathlib`

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-364.py.txt`](01_L1-364.py.txt) | 1-364 | 13.1 | module: `encode`..`audit_partial` (27) |
| 2 | [`02_L365-698.py.txt`](02_L365-698.py.txt) | 365-698 | 14.3 | module: `audit`..`main` (14) |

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
- `_parse_slots` 81-103 [1]
- `_check_hold` 106-108 [1]
- `parse_direct_block_reply` 111-122 [1]
- `decode_episode_reply` 125-130 [1]
- `decode_reply` 133-138 [1]
- `read_reply` 141-142 [1]
- `fsync_directory_best_effort` 146-157 [1]
- `save` 160-175 [1]
- `auto_fix` 178-183 [1]
- `check_line` 186-203 [1]
- `check_ruby` 210-220 [1]
- `protect_equals` 239-242 [1]
- `expose_equals` 245-246 [1]
- `_validate_value` 249-265 [1]
- `_avoid` 268-280 [1]
- `_preview` 283-309 [1]
  - `restore` 298-299 [1]
- `_collapse` 312-322 [1]
- `_audit_line` 325-336 [1]
- `audit_partial` 339-362 [1]
- `audit` 365-383 [2]
- `_ordinary` 394-398 [2]
- `check_job_hygiene` 401-451 [2]
- `_checkpoint_parts` 454-467 [2]
- `checkpoint_details` 470-476 [2]
- `checkpoint_progress` 479-483 [2]
- `checkpoint_status` 486-488 [2]
- `_emit` 491-492 [2]
- `_print_window` 495-525 [2]
- `_window` 528-536 [2]
- `_translate` 539-566 [2]
  - `isolate` 552-554 [2]
- `_resume_checkpoint` 569-594 [2]
- `run_worker` 597-673 [2]
- `main` 676-690 [2]
