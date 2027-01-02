# `ui/dialogs/options_tabs/mtl_xuat_tab.py` — 1345L | 58.1 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:faeac552cffa
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `queue`, `sys`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-388.py.txt`](01_L1-388.py.txt) | 1-388 | 15.0 | module: `_safe_opt_get`..`_build_engine_order` (9) |
| 2 | [`02_L389-850.py.txt`](02_L389-850.py.txt) | 389-850 | 23.0 | module: `_build_mtl_providers_section` |
| 3 | [`03_L851-1345.py.txt`](03_L851-1345.py.txt) | 851-1345 | 20.1 | module: `_on_mtl_tab_changed`..`_on_mtl_save_or_test` (14) |

## Symbols

### `module`
- `_safe_opt_get` 48-54 [1]
- `_run_mtl_test_worker` 57-82 [1]
- `_run_mtl_atlas_detect_worker` 85-98 [1]
- `_cancel_mtl_background_tasks` 101-122 [1]
- `_reset_mtl_page_refs` 125-146 [1]
- `select_mtl_engine` 149-178 [1]
- `_current_mtl_tab_engine_id` 181-194 [1]
- `_build_mtl_xuat` 197-340 [1]
  - `changed` 273-276 [1]
- `_build_engine_order` 343-386 [1]
  - `move` 352-356 [1]
  - `redraw` 358-369 [1]
- `_build_mtl_providers_section` 389-848 [2]
  - `_split_dpapi` 403-407 [2]
  - `_clear_custom_dpapi` 579-584 [2]
  - `cli_edit` 701-702 [2]
  - `browse_cli` 704-707 [2]
  - `_on_local_edit` 786-794 [2]
  - `_on_custom_edit` 796-804 [2]
  - `_on_custom_tok` 806-811 [2]
  - `_on_atlas_edit` 813-825 [2]
- `_on_mtl_tab_changed` 851-863 [3]
- `_on_edit_mtl_llm_prompt` 866-877 [3]
  - `_apply_draft` 869-872 [3]
- `_on_mtl_browse_atlas_py` 880-891 [3]
- `_on_mtl_browse_atlas_dir` 894-904 [3]
- `_schedule_mtl_atlas_validation` 907-924 [3]
- `_normalize_and_validate_mtl_atlas` 927-955 [3]
- `_on_mtl_atlas_auto_detect` 958-1042 [3]
  - `_poll` 985-1037 [3]
- `_build_mtl_draft_config` 1045-1107 [3]
- `_mtl_has_unsaved_edits` 1110-1117 [3]
- `_mtl_tab_test_gate_reason` 1120-1164 [3]
- `_set_mtl_status` 1167-1177 [3]
- `_sync_mtl_action_bar` 1180-1208 [3]
- `_save_mtl_settings` 1211-1261 [3]
  - `_sync_dpapi` 1240-1242 [3]
- `_on_mtl_save_or_test` 1264-1345 [3]
  - `_poll` 1321-1339 [3]
