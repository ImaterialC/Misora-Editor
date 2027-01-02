# `core/story_workflow.py` — 1816L | 96.9 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:ec5ea3db7639
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [1-4]

## Context
- **Imports:** `__future__`, `argparse`, `hashlib`, `json`, `os`, `re`, `secrets`, `shutil`, `sqlite3`, `stat`, `subprocess`, `sys`, `tempfile`, `time`, `zipfile`, `zlib`, `collections`, `contextlib`, `dataclasses`, `itertools`, `pathlib`, `typing`, `.`, `.bundle_io`, `.glossary_v4`, `.lipsync_others`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`, `.story_dispatch`, `.story_web`, `.story_launcher`; 1 deferred
- **Classes:** `Library` L157-1557 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-499.py.txt`](01_L1-499.py.txt) | 1-499 | 24.7 | module: `_safe_dir_files`..`scan` (12) |
| 2 | [`02_L500-986.py.txt`](02_L500-986.py.txt) | 500-986 | 25.4 | Library: `inspect`..`prepare` (17) |
| 3 | [`03_L987-1442.py.txt`](03_L987-1442.py.txt) | 987-1442 | 25.2 | Library: `review`..`web` (9) |
| 4 | [`04_L1443-1816.py.txt`](04_L1443-1816.py.txt) | 1443-1816 | 21.6 | Library: `retry_isolated`..`main` (12) |

## Symbols

### `module`
- `_safe_dir_files` 99-116 [1]
- `_fast_inspect_receipt` 119-154 [1]
- `sum_counts` 1560-1564 [4]
- `main` 1567-1807 [4]

### `class Library` (157-1557) [1-4]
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
- `replay` 871-904 [2]
- `prepare` 906-985 [2]
- `review` 987-1006 [3]
- `verify_run` 1008-1088 [3]
- `episodes` 1090-1091 [3]
- `handoff` 1093-1094 [3]
- `_resolve_case` 1096-1099 [3]
- `_quarantine` 1101-1143 [3]
- `apply` 1145-1153 [3]
- `_apply_prepared` 1155-1424 [3]
  - `report_movie` 1371-1375 [3]
  - `occupied` 1380-1382 [3]
- `web` 1426-1441 [3]
- `retry_isolated` 1443-1448 [4]
- `_retry_seed` 1450-1451 [4]
- `verify_holds` 1453-1495 [4]
- `send` 1497-1503 [4]
- `_publish_packets` 1505-1507 [4]
- `publish_web` 1509-1510 [4]
- `_web_results` 1512-1513 [4]
- `_import_reply` 1515-1516 [4]
- `collect` 1518-1519 [4]
- `remove` 1521-1557 [4]
