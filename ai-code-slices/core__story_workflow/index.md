# `core/story_workflow.py` — 962L | 49.4 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:a6cdf73129cd
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [1-2]

## Context
- **Imports:** `__future__`, `argparse`, `hashlib`, `json`, `os`, `re`, `secrets`, `shutil`, `sqlite3`, `stat`, `subprocess`, `sys`, `tempfile`, `time`, `zipfile`, `zlib`, `collections`, `contextlib`, `dataclasses`, `itertools`, `pathlib`, `typing`, `.`, `.bundle_io`, `.glossary_v4`, `.lipsync_others`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`, `.story_dispatch`, `.story_web`, `.story_launcher`
- **Classes:** `Library` L82-772 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-512.py.txt`](01_L1-512.py.txt) | 1-512 | 24.8 | Library: `__init__`..`_resolve_case` (26) |
| 2 | [`02_L513-962.py.txt`](02_L513-962.py.txt) | 513-962 | 24.6 | Library: `_quarantine`..`main` (15) |

## Symbols

### `module`
- `sum_counts` 775-779 [2]
- `main` 782-953 [2]

### `class Library` (82-772) [1-2]
- `__init__` 83-104 [1]
- `source` 106-107 [1]
- `sync_cdn` 109-112 [1]
- `read_run` 114-115 [1]
- `scan` 117-222 [1]
- `inspect` 224-236 [1]
- `snapshot` 238-240 [1]
- `status` 242-262 [1]
- `show` 264-274 [1]
- `exchange` 276-282 [1]
- `result` 284-289 [1]
- `_returned` 291-302 [1]
- `_reply` 304-306 [1]
- `receipt` 308-309 [1]
- `eligible` 311-324 [1]
- `dispatch_db` 326-332 [1]
- `create` 334-353 [1]
- `persist` 355-358 [1]
- `current` 360-364 [1]
- `dispatch` 366-415 [1]
- `replay` 417-449 [1]
- `prepare` 451-495 [1]
- `review` 497-500 [1]
- `episodes` 502-503 [1]
- `handoff` 505-506 [1]
- `_resolve_case` 508-511 [1]
- `_quarantine` 513-534 [2]
- `apply` 536-539 [2]
- `_apply_prepared` 541-690 [2]
  - `report_movie` 649-653 [2]
  - `occupied` 658-660 [2]
- `web` 692-707 [2]
- `retry_isolated` 709-714 [2]
- `_retry_seed` 716-717 [2]
- `send` 719-723 [2]
- `_publish_packets` 725-727 [2]
- `publish_web` 729-730 [2]
- `_web_results` 732-733 [2]
- `_import_reply` 735-736 [2]
- `collect` 738-739 [2]
- `remove` 741-772 [2]
