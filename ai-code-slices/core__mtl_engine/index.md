# `core/mtl_engine.py` — 771L | 32.1 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:1cb3d58801be
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `inspect`, `ipaddress`, `json`, `queue`, `re`, `ssl`, `sys`, `threading`, `urllib`, `dataclasses`, `pathlib`, `typing`, `core`; 2 deferred
- **Classes (3):**
  - `_SafeRedirectHandler(urllib.request.HTTPRedirectHandler)` L85-114 [1]
  - `MTLConfig` L224-373 [1]
  - `MTLEngine` L376-706 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-375.py.txt`](01_L1-375.py.txt) | 1-375 | 15.5 | module: `_engine_ids`..`from_dict` (14) |
| 2 | [`02_L376-771.py.txt`](02_L376-771.py.txt) | 376-771 | 16.6 | module: `__init__`..`translate_async` (9) |

## Symbols

### `module`
- `_engine_ids` 52-55 [1]
- `normalize_display_names` 58-66 [1]
- `_url_origin` 74-82 [1]
- `_open_url_safe` 117-131 [1]
- `_call_with_supported_kwargs` 134-143 [1]
- `_get_app_version` 146-158 [1]
- `_get_shared_ssl_context` 167-174 [1]
- `_require_resolved` 177-179 [1]
- `_validate_llm_endpoint_url` 182-213 [1]
- `translate_async` 709-771 [2]
  - `_emit_cancelled` 723-727 [2]
  - `worker` 729-767 [2]

### `class _SafeRedirectHandler` (85-114) [1]
- `__init__` 88-90 [1]
- `redirect_request` 92-114 [1]

### `class MTLConfig` (224-373) [1]
- `__setattr__` 262-267 [1]
- `to_dict` 269-318 [1]
- `from_dict` 320-373 [1]

### `class MTLEngine` (376-706) [2]
- `__init__` 382-391 [2]
- `translate` 393-474 [2]
- `_translate_google` 476-514 [2]
  - `_validate_google_redirect` 497-499 [2]
- `_translate_deepl` 516-554 [2]
  - `_validate_deepl_redirect` 540-542 [2]
- `_translate_local` 556-565 [2]
- `_translate_llm` 567-607 [2]
  - `_validate_llm_redirect` 593-594 [2]
- `_test_deepl_usage` 609-637 [2]
  - `_validate_deepl_usage_redirect` 624-626 [2]
- `test_connection` 639-706 [2]
