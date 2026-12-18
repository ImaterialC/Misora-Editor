# `ui/xuat_cache.py` — 831L | 34.6 KB | `python_ast` (valid) | Base: `7cdce41` | sha256-lf:8b87f8f5f20c
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `queue`, `threading`, `tkinter`, `assets`, `core`, `ui`; 1 deferred
- **Classes:** `Review(tk.Toplevel)` L508-623 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-419.py.txt`](01_L1-419.py.txt) | 1-419 | 16.6 | module: `_uid`..`card_valid` (22) |
| 2 | [`02_L420-831.py.txt`](02_L420-831.py.txt) | 420-831 | 18.0 | module: `_open_file`..`_publish_choices` (15) |

## Symbols

### `module`
- `_uid` 26-28 [1]
- `_fallback_hash_source` 31-32 [1]
- `_hash_source` 35-36 [1]
- `_safe_current_doc` 39-44 [1]
- `make_manual_override_provenance` 47-52 [1]
- `is_manual_override_provenance` 55-60 [1]
- `lookup` 63-65 [1]
- `_describe` 68-70 [1]
- `_selection` 73-81 [1]
- `usable` 84-91 [1]
- `valid` 94-95 [1]
- `external_gated` 98-104 [1]
- `external_miss_decision` 107-115 [1]
- `record_external_cache` 118-131 [1]
- `cached_external` 134-156 [1]
- `record_all_result` 159-167 [1]
- `all_result_valid` 170-196 [1]
- `external_card_valid` 199-213 [1]
- `invalidate_external` 216-282 [1]
- `invalidate_engines` 285-364 [1]
- `sync_card` 367-408 [1]
- `card_valid` 411-417 [1]
- `_open_file` 420-456 [2]
  - `read` 432-436 [2]
  - `display` 438-451 [2]
- `_style_window` 459-463 [2]
- `_viewer` 466-484 [2]
- `build_header` 487-505 [2]
- `review_matches` 626-644 [2]
- `_set_external_cards_status` 647-669 [2]
- `refresh_engines` 672-714 [2]
  - `ready` 681-712 [2]
- `refresh_dialogue` 717-719 [2]
- `refresh` 722-814 [2]
  - `finish` 729-737 [2]
  - `superseded` 739-740 [2]
  - `resolve` 742-799 [2]
    - `current` 754-762 [2]
  - `ready` 801-807 [2]
- `_publish_choices` 817-831 [2]

### `class Review` (508-623) [2]
- `__init__` 512-565 [2]
- `move` 567-590 [2]
- `preview` 592-613 [2]
- `pick` 615-619 [2]
- `finish` 621-623 [2]
