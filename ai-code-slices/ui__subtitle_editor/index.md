# `ui/subtitle_editor.py` — 862L | 39.9 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:b2f6f06030c0
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SubtitleWorkspaceController` [1-2]

## Context
- **Imports:** `__future__`, `json`, `tkinter`, `itertools`, `pathlib`, `core`; 3 deferred
- **Classes:** `SubtitleWorkspaceController` L48-862 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-419.py.txt`](01_L1-419.py.txt) | 1-419 | 19.1 | module: `_time`..`move` (27) |
| 2 | [`02_L420-862.py.txt`](02_L420-862.py.txt) | 420-862 | 20.9 | SubtitleWorkspaceController: `focus_text`..`export_script` (21) |

## Symbols

### `module`
- `_time` 14-15 [1]
- `_line` 18-19 [1]
- `_button` 22-26 [1]
- `_readonly` 29-33 [1]
- `_scroll_text` 36-45 [1]

### `class SubtitleWorkspaceController` (48-862) [1-2]
- `__init__` 49-149 [1]
- `apply_theme` 151-175 [1]
- `columns` 177-179 [1]
- `movie_menus` 181-202 [1]
- `show` 204-221 [1]
- `hide` 223-241 [1]
- `destroy` 243-246 [1]
- `discover` 248-267 [1]
- `dismiss_tip` 269-277 [1]
- prop `row` 279-281 [1]
- `cancel_refresh` 283-286 [1]
- `refresh` 288-294 [1]
- `populate` 296-323 [1]
- `highlight` 325-331 [1]
- `update_metrics` 333-343 [1]
- `inspect` 345-375 [1]
- `reset_times` 377-380 [1]
- `filter_rows` 382-389 [1]
- `clear_filter` 391-394 [1]
- `go` 396-403 [1]
- `select` 405-408 [1]
- `move` 410-418 [1]
- `focus_text` 420-422 [2]
- `advance` 424-426 [2]
- `newline` 428-433 [2]
- `clipboard_edit` 435-436 [2]
- `edited` 438-442 [2]
- `publish` 444-459 [2]
- `commit_text` 461-478 [2]
- `flush_pending_edits` 480-499 [2]
- `toggle_lock` 501-504 [2]
- `toggle_timing` 506-510 [2]
- `restore_original` 512-523 [2]
- `apply_repeats` 525-539 [2]
- `structure` 541-587 [2]
- `jump` 589-604 [2]
- `search_key` 606-608 [2]
- `replace` 610-664 [2]
- `raw_tree` 666-674 [2]
- `import_cues` 676-702 [2]
- `import_script` 704-721 [2]
- `preview` 723-818 [2]
  - `confirm` 763-765 [2]
  - `render` 773-802 [2]
- `export_script` 820-862 [2]
