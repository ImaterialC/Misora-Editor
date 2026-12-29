# `core/mtl_engine.py` — 749L | 31.2 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:2c85437fa3b1
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `inspect`, `ipaddress`, `json`, `queue`, `re`, `ssl`, `sys`, `threading`, `urllib`, `dataclasses`, `pathlib`, `typing`, `core`; 2 deferred
- **Classes (3):**
  - `_SafeRedirectHandler(urllib.request.HTTPRedirectHandler)` L83-112 [1]
  - `MTLConfig` L211-357 [1]
  - `MTLEngine` L360-684 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-359.py.txt`](01_L1-359.py.txt) | 1-359 | 14.8 | module: `_engine_ids`..`from_dict` (13) |
| 2 | [`02_L360-749.py.txt`](02_L360-749.py.txt) | 360-749 | 16.3 | module: `__init__`..`translate_async` (9) |

## Symbols

### `module`
- `_engine_ids` 50-53 [1]
- `normalize_display_names` 56-64 [1]
- `_url_origin` 72-80 [1]
- `_open_url_safe` 115-129 [1]
- `_call_with_supported_kwargs` 132-141 [1]
- `_get_app_version` 144-156 [1]
- `_get_shared_ssl_context` 165-172 [1]
- `_validate_llm_endpoint_url` 175-200 [1]
- `translate_async` 687-749 [2]
  - `_emit_cancelled` 701-705 [2]
  - `worker` 707-745 [2]

### `class _SafeRedirectHandler` (83-112) [1]
- `__init__` 86-88 [1]
- `redirect_request` 90-112 [1]

### `class MTLConfig` (211-357) [1]
- `__setattr__` 249-254 [1]
- `to_dict` 256-305 [1]
- `from_dict` 307-357 [1]

### `class MTLEngine` (360-684) [2]
- `__init__` 366-375 [2]
- `translate` 377-455 [2]
- `_translate_google` 457-495 [2]
  - `_validate_google_redirect` 478-480 [2]
- `_translate_deepl` 497-534 [2]
  - `_validate_deepl_redirect` 520-522 [2]
- `_translate_local` 536-545 [2]
- `_translate_llm` 547-587 [2]
  - `_validate_llm_redirect` 573-574 [2]
- `_test_deepl_usage` 589-615 [2]
  - `_validate_deepl_usage_redirect` 602-604 [2]
- `test_connection` 617-684 [2]
