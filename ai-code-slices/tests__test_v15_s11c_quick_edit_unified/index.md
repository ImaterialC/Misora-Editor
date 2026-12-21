# `tests/test_v15_s11c_quick_edit_unified.py` — 598L | 31.2 KB | `python_ast` (valid) | Base: `a71f197` | sha256-lf:8eec1c16ded8
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV15S11cQuickEditUnified` [1-2]

## Context
- **Imports:** `__future__`, `gc`, `shutil`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `misora`, `core`
- **Classes:** `TestV15S11cQuickEditUnified(unittest.TestCase)` L43-594 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-319.py.txt`](01_L1-319.py.txt) | 1-319 | 16.6 | TestV15S11cQuickEditUnified: `setUp`..`test_probe_3_pre_mutation_snapshot_undo_restores_exact_4_segments_and_binary_roundtrip` (8) |
| 2 | [`02_L320-598.py.txt`](02_L320-598.py.txt) | 320-598 | 14.5 | TestV15S11cQuickEditUnified: `test_probe_4_s09b_lock_parity_and_view_aware_sync_preserved`..`test_guard_3_quick_edit_pack_geometry_idempotent_across_box_switches` (6) |

## Symbols

### `class TestV15S11cQuickEditUnified` (43-594) [1-2]
- `setUp` 46-67 [1]
- `tearDown` 69-85 [1]
- `_make_4seg_records` 87-105 [1]
- `_open_records` 107-113 [1]
- `_find_visible_card` 115-119 [1]
- `test_probe_1_quick_edit_uses_single_unified_textbox_with_box_clean_text` 124-154 [1]
- `test_probe_2_manual_dialogue_vs_quick_edit_ast_and_binary_parity` 156-221 [1]
- `test_probe_3_pre_mutation_snapshot_undo_restores_exact_4_segments_and_binary_roundtrip` 223-318 [1]
  - `_assert_uid_caches_migrated` 282-292 [1]
- `test_probe_4_s09b_lock_parity_and_view_aware_sync_preserved` 320-406 [2]
- `test_probe_5_external_mutation_flushes_without_sync_from_widget_overwrite` 408-442 [2]
- `test_probe_6_dialogue_edit_while_quick_edit_dirty_flushes_cleanly` 444-499 [2]
- `test_guard_1_raw_commands_tab_name_and_box0_quick_edit_safety` 504-524 [2]
- `test_guard_2_s08_stress_quick_edit_benchmark_compatibility` 526-550 [2]
- `test_guard_3_quick_edit_pack_geometry_idempotent_across_box_switches` 552-594 [2]
