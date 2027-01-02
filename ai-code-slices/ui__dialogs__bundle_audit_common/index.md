# `ui/dialogs/bundle_audit_common.py` — 1232L | 58.1 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:5258e726c716
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `BundleAuditDialog` [1-3]

## Context
- **Imports:** `__future__`, `queue`, `re`, `threading`, `tkinter`, `contextlib`, `datetime`, `pathlib`, `assets`, `core`, `ui`; 7 deferred
- **Classes:** `BundleAuditDialog` L200-1232 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-363.py.txt`](01_L1-363.py.txt) | 1-363 | 16.9 | module: `_clone_session_for_worker`..`apply_theme` (7) |
| 2 | [`02_L364-780.py.txt`](02_L364-780.py.txt) | 364-780 | 19.6 | BundleAuditDialog: `show`..`_resolve_duplicates` (19) |
| 3 | [`03_L781-1232.py.txt`](03_L781-1232.py.txt) | 781-1232 | 21.6 | BundleAuditDialog: `_global_repair`..`close` (10) |

## Symbols

### `module`
- `_clone_session_for_worker` 44-60 [1]
- `_execute` 63-169 [1]
- `_worker` 172-189 [1]
  - `progress` 176-183 [1]
- `_backup_label` 192-197 [1]

### `class BundleAuditDialog` (200-1232) [1-3]
- `__init__` 203-231 [1]
- `_build` 233-346 [1]
  - `bar` 234-237 [1]
  - `combo` 239-244 [1]
  - `button` 246-249 [1]
- `apply_theme` 348-362 [1]
- `show` 364-380 [2]
- `_browse` 382-387 [2]
- `_scope_changed` 389-391 [2]
- `_resolve` 393-408 [2]
- `_cross` 410-417 [2]
- `invalidate` 419-429 [2]
- `_filter` 431-486 [2]
  - `_bucket_of` 438-440 [2]
- `_page` 488-502 [2]
- `_selected_rows` 504-505 [2]
- `_row` 507-509 [2]
- `_selected` 511-554 [2]
- `_backups` 556-557 [2]
- `_controls` 559-629 [2]
- `_open` 631-636 [2]
- `_scan_or_cancel` 638-648 [2]
- `_clear` 650-658 [2]
- `_open_html_report` 660-666 [2]
- `_style_child_modal` 668-678 [2]
- `_resolve_duplicates` 680-779 [2]
  - `select_all` 733-734 [2]
  - `apply_dups` 736-773 [2]
- `_global_repair` 781-869 [3]
  - `open_report` 798-801 [3]
  - `selection` 824-826 [3]
  - `update` 828-831 [3]
  - `populate` 833-839 [3]
  - `select_all` 841-843 [3]
  - `apply` 845-858 [3]
- `_request` 871-933 [3]
- `_confirm` 935-950 [3]
- `_undo_merge` 952-956 [3]
- `_review_merge` 958-996 [3]
  - `submit` 975-977 [3]
  - `load_review` 979-982 [3]
  - `install` 984-988 [3]
- `_start` 998-1054 [3]
- `_poll` 1056-1076 [3]
- `_complete` 1078-1187 [3]
- `_destroyed` 1189-1191 [3]
- `close` 1193-1232 [3]
  - `release_when_done` 1213-1220 [3]
