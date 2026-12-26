# `core/mtl_engine.py` — 697L | 28.6 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:5aa73a2ebb6a
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `inspect`, `ipaddress`, `json`, `queue`, `re`, `ssl`, `sys`, `threading`, `urllib`, `dataclasses`, `pathlib`, `typing`, `core`; 1 deferred
- **Classes (3):**
  - `_SafeRedirectHandler(urllib.request.HTTPRedirectHandler)` L62-91 [1]
  - `MTLConfig` L196-305 [1]
  - `MTLEngine` L308-632 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-307.py.txt`](01_L1-307.py.txt) | 1-307 | 12.2 | module: `_url_origin`..`from_dict` (10) |
| 2 | [`02_L308-697.py.txt`](02_L308-697.py.txt) | 308-697 | 16.3 | module: `__init__`..`translate_async` (9) |

## Symbols

### `module`
- `_url_origin` 51-59 [1]
- `_open_url_safe` 94-108 [1]
- `_call_with_supported_kwargs` 111-120 [1]
- `_get_app_version` 123-135 [1]
- `_get_shared_ssl_context` 144-151 [1]
- `_validate_llm_endpoint_url` 154-185 [1]
- `translate_async` 635-697 [2]
  - `_emit_cancelled` 649-653 [2]
  - `worker` 655-693 [2]

### `class _SafeRedirectHandler` (62-91) [1]
- `__init__` 65-67 [1]
- `redirect_request` 69-91 [1]

### `class MTLConfig` (196-305) [1]
- `to_dict` 225-265 [1]
- `from_dict` 267-305 [1]

### `class MTLEngine` (308-632) [2]
- `__init__` 314-323 [2]
- `translate` 325-403 [2]
- `_translate_google` 405-443 [2]
  - `_validate_google_redirect` 426-428 [2]
- `_translate_deepl` 445-482 [2]
  - `_validate_deepl_redirect` 468-470 [2]
- `_translate_local` 484-493 [2]
- `_translate_llm` 495-535 [2]
  - `_validate_llm_redirect` 521-522 [2]
- `_test_deepl_usage` 537-563 [2]
  - `_validate_deepl_usage_redirect` 550-552 [2]
- `test_connection` 565-632 [2]
