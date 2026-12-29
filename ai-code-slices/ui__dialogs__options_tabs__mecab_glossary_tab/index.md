# `ui/dialogs/options_tabs/mecab_glossary_tab.py` — 716L | 26.3 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:35731ac89757
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `queue`, `sys`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 1 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-359.py.txt`](01_L1-359.py.txt) | 1-359 | 13.5 | module: `_run_mecab_test_worker`..`_build_mecab_candidate_config` (8) |
| 2 | [`02_L360-716.py.txt`](02_L360-716.py.txt) | 360-716 | 12.8 | module: `_mecab_draft_matches_committed`..`_save_glossary_settings` (13) |

## Symbols

### `module`
- `_run_mecab_test_worker` 35-48 [1]
- `_committed_mecab_config` 51-53 [1]
- `_committed_glossary_config` 56-61 [1]
- `_build_mecab_section` 64-274 [1]
- `_set_mecab_spawn_hold` 277-296 [1]
- `_refresh_mecab_surfaces_after_hold_release` 299-318 [1]
- `_set_mecab_status` 321-331 [1]
- `_build_mecab_candidate_config` 334-357 [1]
- `_mecab_draft_matches_committed` 360-365 [2]
- `_sync_mecab_controls_state` 368-397 [2]
- `_on_mecab_path_draft_edited` 400-430 [2]
- `_on_mecab_option_draft_changed` 433-442 [2]
- `_on_browse_mecab_exe` 445-460 [2]
- `_on_browse_mecab_dic` 463-477 [2]
- `_cancel_mecab_test` 480-496 [2]
- `_save_mecab_settings` 499-529 [2]
- `_test_mecab_settings` 532-585 [2]
  - `_poll_result` 563-579 [2]
- `_build_glossary_section` 588-650 [2]
- `_on_browse_glossary_dir` 653-668 [2]
- `refresh_glossary_status` 671-694 [2]
- `_save_glossary_settings` 697-716 [2]
