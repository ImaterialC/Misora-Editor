# `ui/subtitle_editor.py` — 844L | 39.2 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:72e26bf53f9b
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SubtitleWorkspaceController` [1-2]

## Context
- **Imports:** `__future__`, `json`, `tkinter`, `itertools`, `pathlib`, `core`; 2 deferred
- **Classes:** `SubtitleWorkspaceController` L47-844 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-405.py.txt`](01_L1-405.py.txt) | 1-405 | 18.5 | module: `_time`..`move` (27) |
| 2 | [`02_L406-844.py.txt`](02_L406-844.py.txt) | 406-844 | 20.7 | SubtitleWorkspaceController: `focus_text`..`export_script` (21) |

## Symbols

### `module`
- `_time` 14-15 [1]
- `_line` 18-19 [1]
- `_button` 22-26 [1]
- `_readonly` 29-33 [1]
- `_scroll_text` 36-44 [1]

### `class SubtitleWorkspaceController` (47-844) [1-2]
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
- `go` 382-389 [1]
- `select` 391-394 [1]
- `move` 396-404 [1]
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
- `replace` 592-646 [2]
- `raw_tree` 648-656 [2]
- `import_cues` 658-684 [2]
- `import_script` 686-703 [2]
- `preview` 705-800 [2]
  - `confirm` 745-747 [2]
  - `render` 755-784 [2]
- `export_script` 802-844 [2]
