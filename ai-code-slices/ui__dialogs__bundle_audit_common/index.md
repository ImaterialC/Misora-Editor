# `ui/dialogs/bundle_audit_common.py` — 778L | 36.1 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:df0753fb6ad2
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `BundleAuditDialog` [1-2]

## Context
- **Imports:** `__future__`, `queue`, `re`, `threading`, `tkinter`, `contextlib`, `datetime`, `assets`, `core`, `ui`
- **Classes:** `BundleAuditDialog` L125-778 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-409.py.txt`](01_L1-409.py.txt) | 1-409 | 18.9 | module: `_execute`..`_selected` (17) |
| 2 | [`02_L410-778.py.txt`](02_L410-778.py.txt) | 410-778 | 17.2 | BundleAuditDialog: `_backups`..`close` (12) |

## Symbols

### `module`
- `_execute` 35-94 [1]
- `_worker` 97-114 [1]
  - `progress` 101-108 [1]
- `_backup_label` 117-122 [1]

### `class BundleAuditDialog` (125-778) [1-2]
- `__init__` 128-156 [1]
- `_build` 158-246 [1]
  - `bar` 159-162 [1]
  - `combo` 164-169 [1]
  - `button` 171-174 [1]
- `apply_theme` 248-262 [1]
- `show` 264-280 [1]
- `_browse` 282-287 [1]
- `_scope_changed` 289-291 [1]
- `_resolve` 293-308 [1]
- `_cross` 310-317 [1]
- `invalidate` 319-328 [1]
- `_filter` 330-340 [1]
- `_page` 342-356 [1]
- `_selected_rows` 358-359 [1]
- `_row` 361-363 [1]
- `_selected` 365-408 [1]
- `_backups` 410-411 [2]
- `_controls` 413-459 [2]
- `_open` 461-466 [2]
- `_scan_or_cancel` 468-478 [2]
- `_clear` 480-488 [2]
- `_request` 490-552 [2]
- `_confirm` 554-569 [2]
- `_start` 571-621 [2]
- `_poll` 623-643 [2]
- `_complete` 645-733 [2]
- `_destroyed` 735-737 [2]
- `close` 739-778 [2]
  - `release_when_done` 759-766 [2]
