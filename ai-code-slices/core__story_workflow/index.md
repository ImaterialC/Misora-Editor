# `core/story_workflow.py` — 1839L | 97.9 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:d3380305d6c3
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [1-4]

## Context
- **Imports:** `__future__`, `argparse`, `hashlib`, `json`, `os`, `re`, `secrets`, `shutil`, `sqlite3`, `stat`, `subprocess`, `sys`, `tempfile`, `time`, `zipfile`, `zlib`, `collections`, `contextlib`, `dataclasses`, `itertools`, `pathlib`, `typing`, `.`, `.bundle_io`, `.glossary_v4`, `.lipsync_others`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`, `.story_dispatch`, `.story_web`, `.story_launcher`; 1 deferred
- **Classes:** `Library` L157-1556 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-496.py.txt`](01_L1-496.py.txt) | 1-496 | 24.4 | module: `_safe_dir_files`..`scan` (12) |
| 2 | [`02_L497-977.py.txt`](02_L497-977.py.txt) | 497-977 | 25.0 | Library: `inspect`..`prepare` (17) |
| 3 | [`03_L978-1451.py.txt`](03_L978-1451.py.txt) | 978-1451 | 26.4 | Library: `review`..`_retry_seed` (11) |
| 4 | [`04_L1452-1839.py.txt`](04_L1452-1839.py.txt) | 1452-1839 | 22.1 | Library: `verify_holds`..`main` (11) |

## Symbols

### `module`
- `_safe_dir_files` 99-116 [1]
- `_fast_inspect_receipt` 119-154 [1]
- `_merge_temp_pa04_registry` 1559-1580 [4]
- `sum_counts` 1583-1587 [4]
- `main` 1590-1830 [4]

### `class Library` (157-1556) [1-4]
- `__init__` 158-190 [1]
- `source` 192-193 [1]
- `sync_cdn` 195-198 [1]
- `read_run` 200-201 [1]
- `_warn` 203-204 [1]
- `_load_lipsync_cache` 206-216 [1]
- `_save_lipsync_cache` 218-224 [1]
- `_save_glossary_snapshot` 226-234 [1]
- `_load_run_glossary` 236-255 [1]
- `scan` 257-495 [1]
  - `_dir_files` 382-385 [1]
- `inspect` 497-578 [2]
  - `_inspect_fallback` 529-532 [2]
  - `_on_timeout` 534-536 [2]
- `snapshot` 580-582 [2]
- `status` 584-606 [2]
- `show` 608-618 [2]
- `exchange` 620-626 [2]
- `result` 628-633 [2]
- `_returned` 635-646 [2]
- `_reply` 648-658 [2]
- `receipt` 660-661 [2]
- `eligible` 663-676 [2]
- `dispatch_db` 678-684 [2]
- `create` 686-705 [2]
- `persist` 707-710 [2]
- `current` 712-716 [2]
- `dispatch` 718-864 [2]
  - `stage_episode` 734-753 [2]
  - `_finalize_one` 835-847 [2]
- `replay` 866-899 [2]
- `prepare` 901-976 [2]
- `review` 978-997 [3]
- `verify_run` 999-1079 [3]
- `episodes` 1081-1082 [3]
- `handoff` 1084-1085 [3]
- `_resolve_case` 1087-1090 [3]
- `_quarantine` 1092-1134 [3]
- `apply` 1136-1144 [3]
- `_apply_prepared` 1146-1423 [3]
  - `report_movie` 1370-1374 [3]
  - `occupied` 1379-1381 [3]
- `web` 1425-1440 [3]
- `retry_isolated` 1442-1447 [3]
- `_retry_seed` 1449-1450 [3]
- `verify_holds` 1452-1494 [4]
- `send` 1496-1502 [4]
- `_publish_packets` 1504-1506 [4]
- `publish_web` 1508-1509 [4]
- `_web_results` 1511-1512 [4]
- `_import_reply` 1514-1515 [4]
- `collect` 1517-1518 [4]
- `remove` 1520-1556 [4]
