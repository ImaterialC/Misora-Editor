# `ui/xuat_cache.py` — 1280L | 51.4 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:1d26dc329517
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `html`, `queue`, `re`, `threading`, `tkinter`, `assets`, `core`, `ui`; 3 deferred
- **Classes (2):**
  - `ScanReportDialog(tk.Toplevel)` L751-880 [2]
  - `Review(tk.Toplevel)` L930-1052 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-472.py.txt`](01_L1-472.py.txt) | 1-472 | 17.7 | module: `_pill_colors`..`invalidate_external` (26) |
| 2 | [`02_L473-882.py.txt`](02_L473-882.py.txt) | 473-882 | 16.4 | module: `invalidate_engines`..`destroy` (12) |
| 3 | [`03_L883-1280.py.txt`](03_L883-1280.py.txt) | 883-1280 | 17.3 | module: `open_scan_report`..`_publish_choices` (13) |

## Symbols

### `module`
- `_pill_colors` 35-39 [1]
- `refresh_card_colors` 42-57 [1]
- `_scrub_card_secrets` 69-74 [1]
- `sanitize_card_error_text` 77-90 [1]
- `update_err_bar_wrap` 93-121 [1]
- `sync_err_bar` 124-171 [1]
- `set_card_status` 174-204 [1]
- `_uid` 207-209 [1]
- `_fallback_hash_source` 212-213 [1]
- `_hash_source` 216-217 [1]
- `_safe_current_doc` 220-225 [1]
- `make_manual_override_provenance` 228-233 [1]
- `is_manual_override_provenance` 236-241 [1]
- `lookup` 244-246 [1]
- `_describe` 249-251 [1]
- `_selection` 254-262 [1]
- `usable` 265-272 [1]
- `valid` 275-276 [1]
- `external_gated` 279-285 [1]
- `external_miss_decision` 288-296 [1]
- `record_external_cache` 299-312 [1]
- `cached_external` 315-340 [1]
- `record_all_result` 343-351 [1]
- `all_result_valid` 354-380 [1]
- `external_card_valid` 383-397 [1]
- `invalidate_external` 400-470 [1]
- `invalidate_engines` 473-551 [2]
- `_set_warn_banner` 554-580 [2]
- `_snapshot_warn_count` 583-589 [2]
- `_snapshot_warn_tooltip` 592-599 [2]
- `sync_card` 602-671 [2]
- `card_valid` 674-680 [2]
- `_open_file` 683-719 [2]
  - `read` 695-699 [2]
  - `display` 701-714 [2]
- `_style_window` 722-726 [2]
- `_viewer` 729-748 [2]
- `open_scan_report` 883-891 [3]
- `build_header` 894-927 [3]
- `review_matches` 1055-1073 [3]
- `_set_external_cards_status` 1076-1109 [3]
- `refresh_engines` 1112-1158 [3]
  - `ready` 1121-1156 [3]
- `refresh_dialogue` 1161-1163 [3]
- `refresh` 1166-1263 [3]
  - `finish` 1173-1181 [3]
  - `superseded` 1183-1184 [3]
  - `resolve` 1186-1248 [3]
    - `current` 1198-1206 [3]
  - `ready` 1250-1256 [3]
- `_publish_choices` 1266-1280 [3]

### `class ScanReportDialog` (751-880) [2]
- `__init__` 754-856 [2]
- `_on_refresh` 858-862 [2]
- `destroy` 864-880 [2]

### `class Review` (930-1052) [3]
- `__init__` 934-994 [3]
- `move` 996-1019 [3]
- `preview` 1021-1042 [3]
- `pick` 1044-1048 [3]
- `finish` 1050-1052 [3]
