# `ui/dialogs/common.py` — 1188L | 42.8 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:0aa6dd72f710
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SupportMeDialog` [1-2]

## Context
- **Imports:** `__future__`, `sys`, `tkinter`, `webbrowser`, `pathlib`, `typing`, `PIL`, `assets`, `core`, `ui`
- **Classes (4):**
  - `ProjectDiffDialog(tk.Toplevel)` L180-295 [1]
  - `SupportMeDialog(tk.Toplevel)` L300-550 [1-2]
  - `ScriptPastePreviewDialog(tk.Toplevel)` L555-864 [2]
  - `AutoWordWrapDialog(tk.Toplevel)` L869-1188 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-438.py.txt`](01_L1-438.py.txt) | 1-438 | 14.5 | module: `_resolve_show_paypal_button`..`_init_gif_player` (8) |
| 2 | [`02_L439-868.py.txt`](02_L439-868.py.txt) | 439-868 | 16.9 | SupportMeDialog: `_render_static_fallback`..`on_cancel` (12) |
| 3 | [`03_L869-1188.py.txt`](03_L869-1188.py.txt) | 869-1188 | 11.5 | AutoWordWrapDialog: `__init__`..`_on_close` (5) |

## Symbols

### `module`
- `_resolve_show_paypal_button` 37-40 [1]
- `safe_grab_release` 45-52 [1]
- `ask_workspace_bundle_drop_action` 55-175 [1]
  - `_finish` 83-90 [1]

### `class ProjectDiffDialog` (180-295) [1]
- `__init__` 183-295 [1]
  - `_finish` 255-262 [1]

### `class SupportMeDialog` (300-550) [1-2]
- `__init__` 303-408 [1]
- `_hex_to_rgb` 410-418 [1]
- `_open_external_url` 420-422 [1]
- `_init_gif_player` 424-437 [1]
- `_render_static_fallback` 439-457 [2]
- `_render_gif_frame` 459-498 [2]
- `_advance_gif_frame` 500-510 [2]
- `_close_gif_handle` 512-524 [2]
- `_cleanup_resources` 526-538 [2]
- `close` 540-546 [2]
- `destroy` 548-550 [2]

### `class ScriptPastePreviewDialog` (555-864) [2]
- `__init__` 558-628 [2]
- `_build_ui` 630-789 [2]
- `_populate_tree` 791-851 [2]
- `on_apply` 853-859 [2]
- `on_cancel` 861-864 [2]

### `class AutoWordWrapDialog` (869-1188) [3]
- `__init__` 872-927 [3]
- `_build_ui` 929-1144 [3]
- `_sync_action_state` 1146-1158 [3]
- `_on_apply` 1160-1181 [3]
- `_on_close` 1183-1188 [3]
