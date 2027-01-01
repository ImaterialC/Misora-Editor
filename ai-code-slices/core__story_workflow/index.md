# `core/story_workflow.py` — 1807L | 96.2 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:c367200eaaa8
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [1-4]

## Context
- **Imports:** `__future__`, `argparse`, `hashlib`, `json`, `os`, `re`, `secrets`, `shutil`, `sqlite3`, `stat`, `subprocess`, `sys`, `tempfile`, `time`, `zipfile`, `zlib`, `collections`, `contextlib`, `dataclasses`, `itertools`, `pathlib`, `typing`, `.`, `.bundle_io`, `.glossary_v4`, `.lipsync_others`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`, `.story_dispatch`, `.story_web`, `.story_launcher`
- **Classes:** `Library` L157-1548 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-496.py.txt`](01_L1-496.py.txt) | 1-496 | 24.4 | module: `_safe_dir_files`..`scan` (12) |
| 2 | [`02_L497-977.py.txt`](02_L497-977.py.txt) | 497-977 | 25.0 | Library: `inspect`..`prepare` (17) |
| 3 | [`03_L978-1433.py.txt`](03_L978-1433.py.txt) | 978-1433 | 25.2 | Library: `review`..`web` (9) |
| 4 | [`04_L1434-1807.py.txt`](04_L1434-1807.py.txt) | 1434-1807 | 21.6 | Library: `retry_isolated`..`main` (12) |

## Symbols

### `module`
- `_safe_dir_files` 99-116 [1]
- `_fast_inspect_receipt` 119-154 [1]
- `sum_counts` 1551-1555 [4]
- `main` 1558-1798 [4]

### `class Library` (157-1548) [1-4]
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
- `_apply_prepared` 1146-1415 [3]
  - `report_movie` 1362-1366 [3]
  - `occupied` 1371-1373 [3]
- `web` 1417-1432 [3]
- `retry_isolated` 1434-1439 [4]
- `_retry_seed` 1441-1442 [4]
- `verify_holds` 1444-1486 [4]
- `send` 1488-1494 [4]
- `_publish_packets` 1496-1498 [4]
- `publish_web` 1500-1501 [4]
- `_web_results` 1503-1504 [4]
- `_import_reply` 1506-1507 [4]
- `collect` 1509-1510 [4]
- `remove` 1512-1548 [4]
