# `core/story_workflow.py` — 1857L | 98.8 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:49c68fd677cd
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [1-4]

## Context
- **Imports:** `__future__`, `argparse`, `hashlib`, `json`, `os`, `re`, `secrets`, `shutil`, `sqlite3`, `stat`, `subprocess`, `sys`, `tempfile`, `time`, `zipfile`, `zlib`, `collections`, `contextlib`, `dataclasses`, `itertools`, `pathlib`, `typing`, `.`, `.bundle_io`, `.glossary_v4`, `.lipsync_others`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`, `.story_dispatch`, `.story_web`, `.story_launcher`; 1 deferred
- **Classes:** `Library` L157-1598 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-499.py.txt`](01_L1-499.py.txt) | 1-499 | 24.7 | module: `_safe_dir_files`..`scan` (12) |
| 2 | [`02_L500-1027.py.txt`](02_L500-1027.py.txt) | 500-1027 | 27.3 | Library: `inspect`..`prepare` (18) |
| 3 | [`03_L1028-1483.py.txt`](03_L1028-1483.py.txt) | 1028-1483 | 25.2 | Library: `review`..`web` (9) |
| 4 | [`04_L1484-1857.py.txt`](04_L1484-1857.py.txt) | 1484-1857 | 21.6 | Library: `retry_isolated`..`main` (12) |

## Symbols

### `module`
- `_safe_dir_files` 99-116 [1]
- `_fast_inspect_receipt` 119-154 [1]
- `sum_counts` 1601-1605 [4]
- `main` 1608-1848 [4]

### `class Library` (157-1598) [1-4]
- `__init__` 158-190 [1]
- `source` 192-193 [1]
- `sync_cdn` 195-198 [1]
- `read_run` 200-201 [1]
- `_warn` 203-204 [1]
- `_load_lipsync_cache` 206-216 [1]
- `_save_lipsync_cache` 218-224 [1]
- `_save_glossary_snapshot` 226-234 [1]
- `_load_run_glossary` 236-255 [1]
- `scan` 257-498 [1]
  - `_dir_files` 382-385 [1]
- `inspect` 500-581 [2]
  - `_inspect_fallback` 532-535 [2]
  - `_on_timeout` 537-539 [2]
- `snapshot` 583-585 [2]
- `status` 587-611 [2]
- `show` 613-623 [2]
- `exchange` 625-631 [2]
- `result` 633-638 [2]
- `_returned` 640-651 [2]
- `_reply` 653-663 [2]
- `receipt` 665-666 [2]
- `eligible` 668-681 [2]
- `dispatch_db` 683-689 [2]
- `create` 691-710 [2]
- `persist` 712-715 [2]
- `current` 717-721 [2]
- `dispatch` 723-869 [2]
  - `stage_episode` 739-758 [2]
  - `_finalize_one` 840-852 [2]
- `_arc_index` 871-876 [2]
- `replay` 878-914 [2]
- `prepare` 916-1026 [2]
- `review` 1028-1047 [3]
- `verify_run` 1049-1129 [3]
- `episodes` 1131-1132 [3]
- `handoff` 1134-1135 [3]
- `_resolve_case` 1137-1140 [3]
- `_quarantine` 1142-1184 [3]
- `apply` 1186-1194 [3]
- `_apply_prepared` 1196-1465 [3]
  - `report_movie` 1412-1416 [3]
  - `occupied` 1421-1423 [3]
- `web` 1467-1482 [3]
- `retry_isolated` 1484-1489 [4]
- `_retry_seed` 1491-1492 [4]
- `verify_holds` 1494-1536 [4]
- `send` 1538-1544 [4]
- `_publish_packets` 1546-1548 [4]
- `publish_web` 1550-1551 [4]
- `_web_results` 1553-1554 [4]
- `_import_reply` 1556-1557 [4]
- `collect` 1559-1560 [4]
- `remove` 1562-1598 [4]
