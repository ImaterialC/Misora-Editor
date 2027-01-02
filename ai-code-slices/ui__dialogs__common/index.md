# `ui/dialogs/common.py` — 1180L | 42.9 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:d5edee96403c
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SupportMeDialog` [1-2]

## Context
- **Imports:** `__future__`, `sys`, `tkinter`, `webbrowser`, `pathlib`, `typing`, `PIL`, `assets`, `core`, `ui`
- **Classes (4):**
  - `ProjectDiffDialog(tk.Toplevel)` L178-290 [1]
  - `SupportMeDialog(tk.Toplevel)` L295-542 [1-2]
  - `ScriptPastePreviewDialog(tk.Toplevel)` L547-853 [2]
  - `AutoWordWrapDialog(tk.Toplevel)` L858-1180 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-430.py.txt`](01_L1-430.py.txt) | 1-430 | 14.4 | module: `_resolve_show_paypal_button`..`_init_gif_player` (8) |
| 2 | [`02_L431-857.py.txt`](02_L431-857.py.txt) | 431-857 | 16.8 | SupportMeDialog: `_render_static_fallback`..`on_cancel` (12) |
| 3 | [`03_L858-1180.py.txt`](03_L858-1180.py.txt) | 858-1180 | 11.8 | AutoWordWrapDialog: `__init__`..`_on_close` (5) |

## Symbols

### `module`
- `_resolve_show_paypal_button` 38-41 [1]
- `safe_grab_release` 46-53 [1]
- `ask_workspace_bundle_drop_action` 56-173 [1]
  - `_finish` 84-91 [1]

### `class ProjectDiffDialog` (178-290) [1]
- `__init__` 181-290 [1]
  - `_finish` 253-260 [1]

### `class SupportMeDialog` (295-542) [1-2]
- `__init__` 298-400 [1]
- `_hex_to_rgb` 402-410 [1]
- `_open_external_url` 412-414 [1]
- `_init_gif_player` 416-429 [1]
- `_render_static_fallback` 431-449 [2]
- `_render_gif_frame` 451-490 [2]
- `_advance_gif_frame` 492-502 [2]
- `_close_gif_handle` 504-516 [2]
- `_cleanup_resources` 518-530 [2]
- `close` 532-538 [2]
- `destroy` 540-542 [2]

### `class ScriptPastePreviewDialog` (547-853) [2]
- `__init__` 550-617 [2]
- `_build_ui` 619-778 [2]
- `_populate_tree` 780-840 [2]
- `on_apply` 842-848 [2]
- `on_cancel` 850-853 [2]

### `class AutoWordWrapDialog` (858-1180) [3]
- `__init__` 861-914 [3]
- `_build_ui` 916-1131 [3]
- `_sync_action_state` 1133-1146 [3]
- `_on_apply` 1148-1173 [3]
- `_on_close` 1175-1180 [3]
