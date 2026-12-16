# `ui/xuat_cache.py` — 719L | 29.9 KB | `python_ast` (valid) | Base: `0e7d520` | sha256-lf:f45089a57eb7
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `queue`, `threading`, `tkinter`, `assets`, `core`, `ui`; 1 deferred
- **Classes:** `Review(tk.Toplevel)` L462-561 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-364.py.txt`](01_L1-364.py.txt) | 1-364 | 14.6 | module: `_uid`..`sync_card` (16) |
| 2 | [`02_L365-719.py.txt`](02_L365-719.py.txt) | 365-719 | 15.4 | module: `card_valid`..`_publish_choices` (15) |

## Symbols

### `module`
- `_uid` 25-27 [1]
- `lookup` 30-32 [1]
- `_describe` 35-37 [1]
- `_selection` 40-48 [1]
- `usable` 51-58 [1]
- `valid` 61-62 [1]
- `external_gated` 65-71 [1]
- `external_miss_decision` 74-82 [1]
- `record_external_cache` 85-98 [1]
- `cached_external` 101-123 [1]
- `record_all_result` 126-134 [1]
- `all_result_valid` 137-154 [1]
- `external_card_valid` 157-169 [1]
- `invalidate_external` 172-238 [1]
- `invalidate_engines` 241-320 [1]
- `sync_card` 323-362 [1]
- `card_valid` 365-371 [2]
- `_open_file` 374-410 [2]
  - `read` 386-390 [2]
  - `display` 392-405 [2]
- `_style_window` 413-417 [2]
- `_viewer` 420-438 [2]
- `build_header` 441-459 [2]
- `review_matches` 564-582 [2]
- `refresh_engines` 585-607 [2]
  - `ready` 594-605 [2]
- `refresh_dialogue` 610-612 [2]
- `refresh` 615-702 [2]
  - `finish` 622-630 [2]
  - `superseded` 632-633 [2]
  - `resolve` 635-687 [2]
    - `current` 647-655 [2]
  - `ready` 689-695 [2]
- `_publish_choices` 705-719 [2]

### `class Review` (462-561) [2]
- `__init__` 466-512 [2]
- `move` 514-532 [2]
- `preview` 534-551 [2]
- `pick` 553-557 [2]
- `finish` 559-561 [2]
