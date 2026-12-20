# `tests/test_v15_s07_xuat_cleanup_archive.py` — 747L | 35.3 KB | `python_ast` (valid) | Base: `11d765b` | sha256-lf:7409b47884cc
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV15S07XuatCleanupArchive` [1-2]

## Context
- **Imports:** `__future__`, `json`, `shutil`, `subprocess`, `sys`, `tempfile`, `unittest`, `pathlib`, `misora`, `core`; 10 deferred
- **Classes (2):**
  - `S07TestBase(unittest.TestCase)` L38-84 [1]
  - `TestV15S07XuatCleanupArchive(S07TestBase)` L87-743 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-360.py.txt`](01_L1-360.py.txt) | 1-360 | 17.2 | module: `setUp`..`test_probe_3_mandatory_archive_encoding_contracts_and_irreversible_optout` (7) |
| 2 | [`02_L361-747.py.txt`](02_L361-747.py.txt) | 361-747 | 18.1 | TestV15S07XuatCleanupArchive: `test_probe_4_archive_first_and_partial_batch_failure_report`..`test_guard_2_strict_decode_rejects_corrupt_bytes_without_rewriting` (6) |

## Symbols

### `class S07TestBase` (38-84) [1]
- `setUp` 39-58 [1]
- `_wait_for_cleanup_scan` 60-69 [1]
- `tearDown` 71-84 [1]

### `class TestV15S07XuatCleanupArchive` (87-743) [1-2]
- `_make_xuat_tree` 90-94 [1]
- `test_probe_1_transactional_cleanup_preserves_bom_crlf_comments_and_linebreak_modes` 96-184 [1]
- `test_probe_2_stale_source_sha256_aborts_before_modifying_disk` 186-218 [1]
- `test_probe_3_mandatory_archive_encoding_contracts_and_irreversible_optout` 220-359 [1]
- `test_probe_4_archive_first_and_partial_batch_failure_report` 361-412 [2]
  - `fail_second` 385-387 [2]
- `test_probe_5_duplicate_scope_and_conservative_uncertain_classification` 414-515 [2]
- `test_probe_6_empty_file_detection_and_debug_safety_toggle` 517-662 [2]
  - `_capture_yesno` 580-582 [2]
  - `_confirm_del` 608-610 [2]
- `test_probe_7_pure_core_boundary_no_tkinter_or_misora_import` 664-709 [2]
  - `custom_bak` 693-697 [2]
- `test_guard_1_import_cancel_never_opens_cleanup_or_modifies_xuat` 711-728 [2]
- `test_guard_2_strict_decode_rejects_corrupt_bytes_without_rewriting` 730-743 [2]
