# `ui/mixins/shell_integration.py` — 1096L | 51.5 KB | `python_ast` (valid) | Base: `ef3f434` | sha256-lf:a41daad02937
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ShellIntegrationMixin` [1-2]

## Context
- **Imports:** `__future__`, `ctypes`, `os`, `subprocess`, `sys`, `pathlib`, `tkinter`, `typing`, `winreg`, `core`, `ui`; 1 deferred
- **Classes:** `ShellIntegrationMixin` L28-1096 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-555.py.txt`](01_L1-555.py.txt) | 1-555 | 26.2 | ShellIntegrationMixin: `_init_drag_and_drop`..`_launch_editor_on_file` (11) |
| 2 | [`02_L556-1096.py.txt`](02_L556-1096.py.txt) | 556-1096 | 25.3 | ShellIntegrationMixin: `_choose_app_and_open`..`on_register_unity3d_association` (16) |

## Symbols

### `class ShellIntegrationMixin` (28-1096) [1-2]
- `_init_drag_and_drop` 35-146 [1]
  - `_make_wndproc` 106-135 [1]
    - `_wndproc` 107-133 [1]
- `_cleanup_drag_and_drop` 148-169 [1]
- `_check_batch_safety` 171-210 [1]
- `_on_dnd_settings_dialog` 212-302 [1]
  - `_safe_close` 273-275 [1]
  - `_save` 277-297 [1]
- `_handle_dropped_paths` 304-413 [1]
- `_on_open_debug_log_file` 419-430 [1]
- `_on_results_right_click` 436-452 [1]
- `_on_opened_files_right_click` 454-461 [1]
- `_show_file_context_menu` 463-516 [1]
- `_open_containing_folder` 518-526 [1]
- `_launch_editor_on_file` 528-554 [1]
- `_choose_app_and_open` 556-560 [2]
- `_copy_to_clipboard` 562-586 [2]
- `on_set_external_editor` 588-597 [2]
- `on_clear_external_editor` 599-602 [2]
- `on_launch_datamine` 608-678 [2]
  - `_cancel` 641-644 [2]
  - `_ok` 646-652 [2]
- `on_select_datamine_exe` 680-694 [2]
- `on_open_datamine_folder` 696-700 [2]
- `on_open_backups_folder` 702-704 [2]
- `on_open_project_folder` 706-717 [2]
- `on_open_bepinex_folder` 719-721 [2]
- `on_open_program_folder` 723-725 [2]
- `on_open_xuat_text_folder` 727-756 [2]
- `on_open_redirected_resources_folder` 758-779 [2]
- `on_open_selected_search_folder` 781-786 [2]
- `on_open_paths_dialog` 788-995 [2]
  - `make_row` 815-828 [2]
  - `_browse_bak` 831-836 [2]
  - `_open_bak_folder` 838-842 [2]
  - `_browse_project` 862-867 [2]
  - `_open_project_folder_ui` 869-874 [2]
  - `_browse_datamine` 890-897 [2]
  - `_browse_npp` 904-911 [2]
  - `_browse_editor` 918-925 [2]
  - `_safe_close` 949-952 [2]
  - `_save_and_close` 954-989 [2]
- `on_register_unity3d_association` 1001-1096 [2]
