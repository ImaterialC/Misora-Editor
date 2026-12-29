# `core/story_workflow.py` — 1351L | 70.9 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:4d72b1150aa3
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [1-3]

## Context
- **Imports:** `__future__`, `argparse`, `hashlib`, `json`, `os`, `re`, `secrets`, `shutil`, `sqlite3`, `stat`, `subprocess`, `sys`, `tempfile`, `time`, `zipfile`, `zlib`, `collections`, `contextlib`, `dataclasses`, `itertools`, `pathlib`, `typing`, `.`, `.bundle_io`, `.glossary_v4`, `.lipsync_others`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`, `.story_dispatch`, `.story_web`, `.story_launcher`
- **Classes:** `Library` L127-1136 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-529.py.txt`](01_L1-529.py.txt) | 1-529 | 25.6 | module: `_fast_inspect_receipt`..`show` (15) |
| 2 | [`02_L530-1006.py.txt`](02_L530-1006.py.txt) | 530-1006 | 25.9 | Library: `exchange`..`_apply_prepared` (20) |
| 3 | [`03_L1007-1351.py.txt`](03_L1007-1351.py.txt) | 1007-1351 | 19.3 | Library: `web`..`main` (13) |

## Symbols

### `module`
- `_fast_inspect_receipt` 89-124 [1]
- `sum_counts` 1139-1143 [3]
- `main` 1146-1342 [3]

### `class Library` (127-1136) [1-3]
- `__init__` 128-155 [1]
- `source` 157-158 [1]
- `sync_cdn` 160-163 [1]
- `read_run` 165-166 [1]
- `_warn` 168-169 [1]
- `_load_lipsync_cache` 171-181 [1]
- `_save_lipsync_cache` 183-189 [1]
- `_save_glossary_snapshot` 191-199 [1]
- `_load_run_glossary` 201-220 [1]
- `scan` 222-420 [1]
- `inspect` 422-488 [1]
- `snapshot` 490-492 [1]
- `status` 494-516 [1]
- `show` 518-528 [1]
- `exchange` 530-536 [2]
- `result` 538-543 [2]
- `_returned` 545-556 [2]
- `_reply` 558-568 [2]
- `receipt` 570-571 [2]
- `eligible` 573-586 [2]
- `dispatch_db` 588-594 [2]
- `create` 596-615 [2]
- `persist` 617-620 [2]
- `current` 622-626 [2]
- `dispatch` 628-703 [2]
  - `stage_episode` 642-661 [2]
- `replay` 705-737 [2]
- `prepare` 739-788 [2]
- `review` 790-793 [2]
- `episodes` 795-796 [2]
- `handoff` 798-799 [2]
- `_resolve_case` 801-804 [2]
- `_quarantine` 806-827 [2]
- `apply` 829-832 [2]
- `_apply_prepared` 834-1005 [2]
  - `report_movie` 964-968 [2]
  - `occupied` 973-975 [2]
- `web` 1007-1022 [3]
- `retry_isolated` 1024-1029 [3]
- `_retry_seed` 1031-1032 [3]
- `verify_holds` 1034-1076 [3]
- `send` 1078-1084 [3]
- `_publish_packets` 1086-1088 [3]
- `publish_web` 1090-1091 [3]
- `_web_results` 1093-1094 [3]
- `_import_reply` 1096-1097 [3]
- `collect` 1099-1100 [3]
- `remove` 1102-1136 [3]
