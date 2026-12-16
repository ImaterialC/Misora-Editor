# `tests/test_v15_s11b2_xuat_batch_sync.py` — 709L | 32.3 KB | `python_ast` (valid) | Base: `4213799` | sha256-lf:fb9489766f4e
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV15S11b2XuatBatchSync` [1-2]

## Context
- **Imports:** `io`, `os`, `shutil`, `subprocess`, `sys`, `tempfile`, `time`, `unittest`, `pathlib`, `misora`, `core`; 2 deferred
- **Classes:** `TestV15S11b2XuatBatchSync(unittest.TestCase)` L39-705 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-379.py.txt`](01_L1-379.py.txt) | 1-379 | 16.9 | TestV15S11b2XuatBatchSync: `setUp`..`test_probe_2_single_pass_batched_sync_structural_counts_and_20box_benchmark` (7) |
| 2 | [`02_L380-709.py.txt`](02_L380-709.py.txt) | 380-709 | 15.5 | TestV15S11b2XuatBatchSync: `test_probe_3_norm_search_parity_same_jp_conflict_freshness_and_partial_failure`..`test_guard_2_s10_immutable_jp_conflict_gate_and_s2_secondary_failure_tolerance` (3) |

## Symbols

### `class TestV15S11b2XuatBatchSync` (39-705) [1-2]
- `setUp` 40-50 [1]
- `tearDown` 52-60 [1]
- `_init_app` 62-70 [1]
- `_norm` 72-74 [1]
- `_make_doc` 76-83 [1]
- `test_probe_1_strict_en_text_boundary_and_case_insensitive_exclusions` 89-226 [1]
  - `_tracked_read_bytes` 179-183 [1]
  - `_tracked_copy2` 185-192 [1]
- `test_probe_2_single_pass_batched_sync_structural_counts_and_20box_benchmark` 228-378 [1]
  - `_counted_walk` 297-300 [1]
  - `_counted_read_bytes` 302-306 [1]
  - `_counted_copy2` 308-317 [1]
  - `_counted_write_atomic` 319-323 [1]
  - `_capture_info` 328-330 [1]
- `test_probe_3_norm_search_parity_same_jp_conflict_freshness_and_partial_failure` 380-645 [2]
  - `_cap_warn` 479-481 [2]
  - `_batched_askyesno` 483-487 [2]
  - `_fail_file_b` 547-550 [2]
  - cls `_DummyBox` 623-627 [2]
    - `__init__` 624-627 [2]
- `test_guard_1_pure_core_and_zero_circular_import_both_orders` 651-670 [2]
- `test_guard_2_s10_immutable_jp_conflict_gate_and_s2_secondary_failure_tolerance` 672-705 [2]
