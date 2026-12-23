# `core/glossary_plugin/session.py` — 975L | 37.2 KB | `python_ast` (valid) | Base: `bd9856d` | sha256-lf:9f2fdc69155a
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `dataclasses`, `hashlib`, `re`, `secrets`, `typing`, `.engine`, `.guardrails`, `.models`, `.spans`
- **Classes (8):**
  - `ParsedSparseBlock` L168-175 [1]
  - `ParsedSparseDocument` L178-184 [1]
  - `ExportTarget` L369-402 [1]
  - `ExportGeneration` L405-443 [1]
  - `GlossarySessionStore` L503-596 [2]
  - `LiveTargetSnapshot` L599-610 [2]
  - `RestoredTargetCandidate` L613-625 [2]
  - `ResponseVerificationResult` L628-641 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-502.py.txt`](01_L1-502.py.txt) | 1-502 | 19.1 | module: `generate_session_nonce`..`build_export_generation` (11) |
| 2 | [`02_L503-975.py.txt`](02_L503-975.py.txt) | 503-975 | 18.1 | module: `__init__`..`verify_and_restore_response` (15) |

## Symbols

### `module`
- `generate_session_nonce` 62-64 [1]
- `compute_text_sha256` 67-69 [1]
- `_try_unwrap_fence_lines` 72-100 [1]
- `_strip_optional_outer_fence` 103-114 [1]
- `has_glossary_envelope` 117-135 [1]
- `extract_glossary_envelope` 138-165 [1]
- `parse_canonical_sparse_csif_with_metadata` 187-357 [1]
  - `_flush` 228-257 [1]
- `parse_canonical_sparse_csif` 360-366 [1]
- `build_export_generation` 446-500 [1]
- `verify_and_restore_sparse_blocks` 644-912 [2]
- `verify_and_restore_response` 915-975 [2]

### `class ParsedSparseBlock` (168-175) [1]

### `class ParsedSparseDocument` (178-184) [1]

### `class ExportTarget` (369-402) [1]
- `estimate_bytes` 391-402 [1]

### `class ExportGeneration` (405-443) [1]
- `with_consumed_uids` 424-443 [1]

### `class GlossarySessionStore` (503-596) [2]
- `__init__` 506-510 [2]
- prop `configuration_epoch` 512-514 [2]
- prop `last_catalogue` 516-518 [2]
- `set_last_catalogue` 520-521 [2]
- `bump_configuration_epoch` 523-525 [2]
- `get_generation` 527-528 [2]
- `active_document_ids` 530-531 [2]
- `has_outstanding_sessions` 533-534 [2]
- `total_retained_bytes` 536-558 [2]
- `publish_generation` 560-575 [2]
- `consume_targets` 577-589 [2]
- `invalidate_document` 591-592 [2]
- `clear_all` 594-596 [2]

### `class LiveTargetSnapshot` (599-610) [2]

### `class RestoredTargetCandidate` (613-625) [2]

### `class ResponseVerificationResult` (628-641) [2]
