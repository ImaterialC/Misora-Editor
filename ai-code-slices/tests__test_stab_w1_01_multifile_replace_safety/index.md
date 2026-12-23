# `tests/test_stab_w1_01_multifile_replace_safety.py` — 676L | 31.4 KB | `python_ast` (valid) | Base: `1aedc4c` | sha256-lf:525f479b56bf
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestStabW101MultifileReplaceSafety` [1-2]

## Context
- **Imports:** `gc`, `shutil`, `sys`, `tempfile`, `unittest`, `pathlib`, `misora`, `core`
- **Classes:** `TestStabW101MultifileReplaceSafety(unittest.TestCase)` L57-672 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-316.py.txt`](01_L1-316.py.txt) | 1-316 | 13.9 | module: `_make_two_box_doc`..`test_03b_duplicate_content_unchanged_sequence_tiebreaks_cleanly` (9) |
| 2 | [`02_L317-676.py.txt`](02_L317-676.py.txt) | 317-676 | 17.5 | TestStabW101MultifileReplaceSafety: `test_04_multi_segment_preserved_and_cross_segment_skipped`..`test_07_refresh_failure_sets_stale_disk_diverged_and_triggers_dec21_guard` (4) |

## Symbols

### `module`
- `_make_two_box_doc` 39-44 [1]
- `_make_three_box_doc` 47-54 [1]

### `class TestStabW101MultifileReplaceSafety` (57-672) [1-2]
- `setUp` 60-66 [1]
- `tearDown` 68-77 [1]
- `_create_app` 79-89 [1]
- `test_01_clean_active_bundle_lock_and_jp_key_survive_reload` 91-174 [1]
- `test_02_two_box_swap_aborts_without_migrating_lock` 176-222 [1]
- `test_03a_duplicate_content_reordered_or_ambiguous_aborts` 224-269 [1]
- `test_03b_duplicate_content_unchanged_sequence_tiebreaks_cleanly` 271-315 [1]
- `test_04_multi_segment_preserved_and_cross_segment_skipped` 317-381 [2]
  - `_make_multiseg_doc` 324-328 [2]
- `test_05_dirty_open_bundle_respects_bug24_guard` 383-452 [2]
- `test_06_corrupt_scan_error_logged_and_reported_in_no_matches_and_summary` 454-498 [2]
  - `_selective_load` 480-483 [2]
- `test_07_refresh_failure_sets_stale_disk_diverged_and_triggers_dec21_guard` 500-672 [2]
  - `_fail_third_load` 542-552 [2]
