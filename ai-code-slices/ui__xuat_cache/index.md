# `ui/xuat_cache.py` — 1235L | 49.4 KB | `python_ast` (valid) | Base: `62dec78` | sha256-lf:fbc24a1c3418
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `html`, `queue`, `re`, `threading`, `tkinter`, `assets`, `core`, `ui`; 2 deferred
- **Classes (2):**
  - `ScanReportDialog(tk.Toplevel)` L707-836 [2]
  - `Review(tk.Toplevel)` L885-1007 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-432.py.txt`](01_L1-432.py.txt) | 1-432 | 16.0 | module: `_scrub_card_secrets`..`invalidate_external` (24) |
| 2 | [`02_L433-838.py.txt`](02_L433-838.py.txt) | 433-838 | 16.2 | module: `invalidate_engines`..`destroy` (12) |
| 3 | [`03_L839-1235.py.txt`](03_L839-1235.py.txt) | 839-1235 | 17.2 | module: `open_scan_report`..`_publish_choices` (13) |

## Symbols

### `module`
- `_scrub_card_secrets` 35-40 [1]
- `sanitize_card_error_text` 43-56 [1]
- `update_err_bar_wrap` 59-87 [1]
- `sync_err_bar` 90-137 [1]
- `set_card_status` 140-170 [1]
- `_uid` 173-175 [1]
- `_fallback_hash_source` 178-179 [1]
- `_hash_source` 182-183 [1]
- `_safe_current_doc` 186-191 [1]
- `make_manual_override_provenance` 194-199 [1]
- `is_manual_override_provenance` 202-207 [1]
- `lookup` 210-212 [1]
- `_describe` 215-217 [1]
- `_selection` 220-228 [1]
- `usable` 231-238 [1]
- `valid` 241-242 [1]
- `external_gated` 245-251 [1]
- `external_miss_decision` 254-262 [1]
- `record_external_cache` 265-278 [1]
- `cached_external` 281-303 [1]
- `record_all_result` 306-314 [1]
- `all_result_valid` 317-343 [1]
- `external_card_valid` 346-360 [1]
- `invalidate_external` 363-430 [1]
- `invalidate_engines` 433-511 [2]
- `_set_warn_banner` 514-540 [2]
- `_snapshot_warn_count` 543-549 [2]
- `_snapshot_warn_tooltip` 552-559 [2]
- `sync_card` 562-628 [2]
- `card_valid` 631-637 [2]
- `_open_file` 640-676 [2]
  - `read` 652-656 [2]
  - `display` 658-671 [2]
- `_style_window` 679-683 [2]
- `_viewer` 686-704 [2]
- `open_scan_report` 839-847 [3]
- `build_header` 850-882 [3]
- `review_matches` 1010-1028 [3]
- `_set_external_cards_status` 1031-1064 [3]
- `refresh_engines` 1067-1113 [3]
  - `ready` 1076-1111 [3]
- `refresh_dialogue` 1116-1118 [3]
- `refresh` 1121-1218 [3]
  - `finish` 1128-1136 [3]
  - `superseded` 1138-1139 [3]
  - `resolve` 1141-1203 [3]
    - `current` 1153-1161 [3]
  - `ready` 1205-1211 [3]
- `_publish_choices` 1221-1235 [3]

### `class ScanReportDialog` (707-836) [2]
- `__init__` 710-812 [2]
- `_on_refresh` 814-818 [2]
- `destroy` 820-836 [2]

### `class Review` (885-1007) [3]
- `__init__` 889-949 [3]
- `move` 951-974 [3]
- `preview` 976-997 [3]
- `pick` 999-1003 [3]
- `finish` 1005-1007 [3]
