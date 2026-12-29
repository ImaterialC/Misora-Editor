# `ui/subtitle_editor.py` — 848L | 39.4 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:692e65cc1971
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SubtitleWorkspaceController` [1-2]

## Context
- **Imports:** `__future__`, `json`, `tkinter`, `itertools`, `pathlib`, `core`; 3 deferred
- **Classes:** `SubtitleWorkspaceController` L47-848 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-409.py.txt`](01_L1-409.py.txt) | 1-409 | 18.7 | module: `_time`..`move` (27) |
| 2 | [`02_L410-848.py.txt`](02_L410-848.py.txt) | 410-848 | 20.7 | SubtitleWorkspaceController: `focus_text`..`export_script` (21) |

## Symbols

### `module`
- `_time` 14-15 [1]
- `_line` 18-19 [1]
- `_button` 22-26 [1]
- `_readonly` 29-33 [1]
- `_scroll_text` 36-44 [1]

### `class SubtitleWorkspaceController` (47-848) [1-2]
- `__init__` 48-148 [1]
- `apply_theme` 150-165 [1]
- `columns` 167-169 [1]
- `movie_menus` 171-192 [1]
- `show` 194-211 [1]
- `hide` 213-231 [1]
- `destroy` 233-236 [1]
- `discover` 238-257 [1]
- `dismiss_tip` 259-267 [1]
- prop `row` 269-271 [1]
- `cancel_refresh` 273-276 [1]
- `refresh` 278-284 [1]
- `populate` 286-313 [1]
- `highlight` 315-321 [1]
- `update_metrics` 323-333 [1]
- `inspect` 335-365 [1]
- `reset_times` 367-370 [1]
- `filter_rows` 372-379 [1]
- `clear_filter` 381-384 [1]
- `go` 386-393 [1]
- `select` 395-398 [1]
- `move` 400-408 [1]
- `focus_text` 410-412 [2]
- `advance` 414-416 [2]
- `newline` 418-423 [2]
- `clipboard_edit` 425-426 [2]
- `edited` 428-432 [2]
- `publish` 434-449 [2]
- `commit_text` 451-468 [2]
- `flush_pending_edits` 470-489 [2]
- `toggle_lock` 491-494 [2]
- `toggle_timing` 496-500 [2]
- `restore_original` 502-511 [2]
- `apply_repeats` 513-527 [2]
- `structure` 529-575 [2]
- `jump` 577-590 [2]
- `search_key` 592-594 [2]
- `replace` 596-650 [2]
- `raw_tree` 652-660 [2]
- `import_cues` 662-688 [2]
- `import_script` 690-707 [2]
- `preview` 709-804 [2]
  - `confirm` 749-751 [2]
  - `render` 759-788 [2]
- `export_script` 806-848 [2]
