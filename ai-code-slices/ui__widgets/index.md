# `ui/widgets.py` — 1124L | 40.1 KB | `python_ast` (valid) | Base: `cd673f1` | sha256-lf:3dc20859e599
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `NguiColorPickerPopup` [1-2]

## Context
- **Imports:** `__future__`, `colorsys`, `ctypes`, `queue`, `sys`, `threading`, `tkinter`, `dataclasses`, `pathlib`, `typing`, `PIL`, `ui`; 1 deferred
- **Classes (4):**
  - `ToolTip` L71-216 [1]
  - `NguiColorPickerPopup(tk.Toplevel)` L225-838 [1-2]
  - `_ProgressTask` L843-850 [2]
  - `_ProgressTaskManager` L853-1124 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-548.py.txt`](01_L1-548.py.txt) | 1-548 | 17.9 | module: `_load_app_version`..`_render_hue_bar` (16) |
| 2 | [`02_L549-1124.py.txt`](02_L549-1124.py.txt) | 549-1124 | 22.2 | NguiColorPickerPopup: `_render_sv_map`..`shutdown` (30) |

## Symbols

### `module`
- `_load_app_version` 29-42 [1]
- `_resolve_work_area` 62-69 [1]
- `create_tooltip` 219-221 [1]

### `class ToolTip` (71-216) [1]
- `__init__` 74-95 [1]
- `set_text` 97-105 [1]
- `on_enter` 107-114 [1]
- `on_leave` 116-118 [1]
- `on_destroy` 120-137 [1]
- `cancel_timer` 139-145 [1]
- `widget_exists` 147-151 [1]
- `show_tip` 153-206 [1]
- `hide_tip` 208-216 [1]

### `class NguiColorPickerPopup` (225-838) [1-2]
- `__init__` 233-290 [1]
- `_build_ui` 292-504 [1]
- `_select_stop` 506-514 [1]
- `_render_hue_bar` 516-547 [1]
- `_render_sv_map` 549-585 [2]
- `_render_gradient_preview` 587-623 [2]
- `_sync_ui_from_hsv` 625-661 [2]
- `_on_sv_drag` 663-668 [2]
- `_on_hue_drag` 670-674 [2]
- `_set_color_hex` 676-688 [2]
- `_on_hex_entry_commit` 690-697 [2]
- `_toggle_eyedropper` 699-716 [2]
- `_poll_eyedropper` 718-778 [2]
- `_stop_eyedropper` 780-795 [2]
- `_commit_single_color` 797-801 [2]
- `_commit_gradient_color` 803-808 [2]
- `_on_escape` 810-814 [2]
- `_on_close` 816-838 [2]

### `class _ProgressTask` (843-850) [2]

### `class _ProgressTaskManager` (853-1124) [2]
- `__init__` 870-880 [2]
- `post_start` 885-892 [2]
- `post_progress` 894-906 [2]
- `post_complete` 908-909 [2]
- `post_fail` 911-912 [2]
- `post_cancel` 914-915 [2]
- `start` 920-929 [2]
- `update` 931-940 [2]
- `complete` 942-945 [2]
- `fail` 947-950 [2]
- `cancel` 952-955 [2]
- `_ensure_polling` 957-966 [2]
- `_poll` 968-974 [2]
- `drain_now` 976-1044 [2]
- `_refresh_display` 1046-1093 [2]
- `shutdown` 1095-1124 [2]
