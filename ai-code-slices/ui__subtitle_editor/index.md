# `ui/subtitle_editor.py` — 821L | 38.4 KB | `python_ast` (valid) | Base: `e09b84d` | sha256-lf:232680282cb4
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SubtitleWorkspaceController` [1-2]

## Context
- **Imports:** `__future__`, `json`, `tkinter`, `itertools`, `pathlib`, `core`; 1 deferred
- **Classes:** `SubtitleWorkspaceController` L47-821 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-381.py.txt`](01_L1-381.py.txt) | 1-381 | 17.7 | module: `_time`..`clear_filter` (24) |
| 2 | [`02_L382-821.py.txt`](02_L382-821.py.txt) | 382-821 | 20.7 | SubtitleWorkspaceController: `go`..`export_script` (23) |

## Symbols

### `module`
- `_time` 14-15 [1]
- `_line` 18-19 [1]
- `_button` 22-26 [1]
- `_readonly` 29-33 [1]
- `_scroll_text` 36-44 [1]

### `class SubtitleWorkspaceController` (47-821) [1-2]
- `__init__` 48-148 [1]
- `apply_theme` 150-161 [1]
- `columns` 163-165 [1]
- `movie_menus` 167-188 [1]
- `show` 190-207 [1]
- `hide` 209-227 [1]
- `destroy` 229-232 [1]
- `discover` 234-253 [1]
- `dismiss_tip` 255-263 [1]
- prop `row` 265-267 [1]
- `cancel_refresh` 269-272 [1]
- `refresh` 274-280 [1]
- `populate` 282-309 [1]
- `highlight` 311-317 [1]
- `update_metrics` 319-329 [1]
- `inspect` 331-361 [1]
- `reset_times` 363-366 [1]
- `filter_rows` 368-375 [1]
- `clear_filter` 377-380 [1]
- `go` 382-389 [2]
- `select` 391-394 [2]
- `move` 396-404 [2]
- `focus_text` 406-408 [2]
- `advance` 410-412 [2]
- `newline` 414-419 [2]
- `clipboard_edit` 421-422 [2]
- `edited` 424-428 [2]
- `publish` 430-445 [2]
- `commit_text` 447-464 [2]
- `flush_pending_edits` 466-485 [2]
- `toggle_lock` 487-490 [2]
- `toggle_timing` 492-496 [2]
- `restore_original` 498-507 [2]
- `apply_repeats` 509-523 [2]
- `structure` 525-571 [2]
- `jump` 573-586 [2]
- `search_key` 588-590 [2]
- `replace` 592-642 [2]
- `raw_tree` 644-652 [2]
- `import_script` 654-682 [2]
- `preview` 684-779 [2]
  - `confirm` 724-726 [2]
  - `render` 734-763 [2]
- `export_script` 781-821 [2]
