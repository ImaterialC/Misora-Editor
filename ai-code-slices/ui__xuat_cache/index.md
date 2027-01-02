# `ui/xuat_cache.py` — 1345L | 53.8 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:71e766985ea4
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `html`, `queue`, `re`, `threading`, `tkinter`, `assets`, `core`, `ui`; 3 deferred
- **Classes (2):**
  - `ScanReportDialog(tk.Toplevel)` L816-945 [2]
  - `Review(tk.Toplevel)` L995-1117 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-461.py.txt`](01_L1-461.py.txt) | 1-461 | 16.6 | module: `_pill_colors`..`external_card_valid` (31) |
| 2 | [`02_L462-947.py.txt`](02_L462-947.py.txt) | 462-947 | 19.9 | module: `invalidate_external`..`destroy` (13) |
| 3 | [`03_L948-1345.py.txt`](03_L948-1345.py.txt) | 948-1345 | 17.3 | module: `open_scan_report`..`_publish_choices` (13) |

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
- `draft_key` 228-231 [1]
- `capture_draft` 234-245 [1]
- `all_pad` 248-251 [1]
- `all_draft` 254-255 [1]
- `display_result` 258-272 [1]
- `clear_provider` 275-287 [1]
- `make_manual_override_provenance` 290-295 [1]
- `is_manual_override_provenance` 298-303 [1]
- `lookup` 306-308 [1]
- `_describe` 311-313 [1]
- `_selection` 316-324 [1]
- `usable` 327-334 [1]
- `valid` 337-338 [1]
- `external_gated` 341-347 [1]
- `external_miss_decision` 350-358 [1]
- `record_external_cache` 361-374 [1]
- `cached_external` 377-402 [1]
- `record_all_result` 405-413 [1]
- `all_result_valid` 416-442 [1]
- `external_card_valid` 445-459 [1]
- `invalidate_external` 462-530 [2]
- `invalidate_engines` 533-612 [2]
- `_set_warn_banner` 615-641 [2]
- `_snapshot_warn_count` 644-650 [2]
- `_snapshot_warn_tooltip` 653-660 [2]
- `sync_card` 663-736 [2]
- `card_valid` 739-745 [2]
- `_open_file` 748-784 [2]
  - `read` 760-764 [2]
  - `display` 766-779 [2]
- `_style_window` 787-791 [2]
- `_viewer` 794-813 [2]
- `open_scan_report` 948-956 [3]
- `build_header` 959-992 [3]
- `review_matches` 1120-1138 [3]
- `_set_external_cards_status` 1141-1174 [3]
- `refresh_engines` 1177-1223 [3]
  - `ready` 1186-1221 [3]
- `refresh_dialogue` 1226-1228 [3]
- `refresh` 1231-1328 [3]
  - `finish` 1238-1246 [3]
  - `superseded` 1248-1249 [3]
  - `resolve` 1251-1313 [3]
    - `current` 1263-1271 [3]
  - `ready` 1315-1321 [3]
- `_publish_choices` 1331-1345 [3]

### `class ScanReportDialog` (816-945) [2]
- `__init__` 819-921 [2]
- `_on_refresh` 923-927 [2]
- `destroy` 929-945 [2]

### `class Review` (995-1117) [3]
- `__init__` 999-1059 [3]
- `move` 1061-1084 [3]
- `preview` 1086-1107 [3]
- `pick` 1109-1113 [3]
- `finish` 1115-1117 [3]
