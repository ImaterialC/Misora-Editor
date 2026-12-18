# `core/glossary_plugin/session.py` — 732L | 27.5 KB | `python_ast` (valid) | Base: `54e2ac4` | sha256-lf:dc51de864922
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `dataclasses`, `hashlib`, `re`, `secrets`, `typing`, `.engine`, `.guardrails`, `.models`, `.spans`
- **Classes (7):**
  - `ParsedSparseBlock` L132-139 [1]
  - `ExportTarget` L230-263 [1]
  - `ExportGeneration` L266-304 [1]
  - `GlossarySessionStore` L364-457 [2]
  - `LiveTargetSnapshot` L460-471 [2]
  - `RestoredTargetCandidate` L474-486 [2]
  - `ResponseVerificationResult` L489-501 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-363.py.txt`](01_L1-363.py.txt) | 1-363 | 13.3 | module: `generate_session_nonce`..`build_export_generation` (9) |
| 2 | [`02_L364-732.py.txt`](02_L364-732.py.txt) | 364-732 | 14.1 | module: `__init__`..`verify_and_restore_response` (14) |

## Symbols

### `module`
- `generate_session_nonce` 55-57 [1]
- `compute_text_sha256` 60-62 [1]
- `_strip_optional_outer_fence` 65-78 [1]
- `has_glossary_envelope` 81-99 [1]
- `extract_glossary_envelope` 102-129 [1]
- `parse_canonical_sparse_csif` 142-227 [1]
  - `_flush` 156-175 [1]
- `build_export_generation` 307-361 [1]
- `verify_and_restore_response` 504-732 [2]

### `class ParsedSparseBlock` (132-139) [1]

### `class ExportTarget` (230-263) [1]
- `estimate_bytes` 252-263 [1]

### `class ExportGeneration` (266-304) [1]
- `with_consumed_uids` 285-304 [1]

### `class GlossarySessionStore` (364-457) [2]
- `__init__` 367-371 [2]
- prop `configuration_epoch` 373-375 [2]
- prop `last_catalogue` 377-379 [2]
- `set_last_catalogue` 381-382 [2]
- `bump_configuration_epoch` 384-386 [2]
- `get_generation` 388-389 [2]
- `active_document_ids` 391-392 [2]
- `has_outstanding_sessions` 394-395 [2]
- `total_retained_bytes` 397-419 [2]
- `publish_generation` 421-436 [2]
- `consume_targets` 438-450 [2]
- `invalidate_document` 452-453 [2]
- `clear_all` 455-457 [2]

### `class LiveTargetSnapshot` (460-471) [2]

### `class RestoredTargetCandidate` (474-486) [2]

### `class ResponseVerificationResult` (489-501) [2]
