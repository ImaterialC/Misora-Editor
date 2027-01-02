# `ui/dialogs/mtl_assistant_dialog.py` — 1026L | 42.7 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:18f2c13b165b
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TranslatorAssistantDialog` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `queue`, `sys`, `threading`, `tkinter`, `dataclasses`, `pathlib`, `ui`, `typing`, `assets`, `core`, `misora`; 1 deferred
- **Classes (2):**
  - `_DialogSource` L339-359 [1]
  - `TranslatorAssistantDialog(tk.Toplevel)` L421-1026 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-565.py.txt`](01_L1-565.py.txt) | 1-565 | 22.0 | module: `_resolve_legacy_callable`..`__init__` (19) |
| 2 | [`02_L566-1026.py.txt`](02_L566-1026.py.txt) | 566-1026 | 20.7 | TranslatorAssistantDialog: `_toggle_pin_top`..`_on_copy` (17) |

## Symbols

### `module`
- `_resolve_legacy_callable` 39-41 [1]
- `_fallback_get_box_uid` 44-53 [1]
- `_fallback_hash_mtl_source` 56-58 [1]
- `_fallback_put_queue_cancellable` 61-80 [1]
- `_safe_inst_get` 83-89 [1]
- `_resolve_translate_async` 92-93 [1]
- `_resolve_get_box_uid` 96-97 [1]
- `_resolve_hash_mtl_source` 100-101 [1]
- `_resolve_put_queue_cancellable` 104-105 [1]
- `_fallback_norm_meta_path_key` 108-115 [1]
- `_resolve_mtl_engine` 118-119 [1]
- `_resolve_norm_meta_path_key` 122-135 [1]
- `_diff_affected_engines` 138-191 [1]
- `_sync_drawer_cards_readiness` 194-224 [1]
- `commit_mtl_config_transaction` 227-336 [1]
- `_prepare_sources` 362-418 [1]
  - `complete` 382-416 [1]

### `class _DialogSource` (339-359) [1]
- `current` 349-355 [1]
- prop `cue` 357-359 [1]

### `class TranslatorAssistantDialog` (421-1026) [1-2]
- `__init__` 426-564 [1]
- `_toggle_pin_top` 566-571 [2]
- `_schedule_poll` 573-581 [2]
- `_poll_worker_queue` 583-647 [2]
- `_cancel_active_requests` 649-656 [2]
- `_on_close` 658-672 [2]
- `_request_current` 674-690 [2]
- `_on_engine_change` 692-695 [2]
- `_commit_engine` 697-703 [2]
- `refresh_box` 705-743 [2]
- `_on_prev` 745-747 [2]
- `_on_next` 749-751 [2]
- `_on_translate` 753-819 [2]
  - `proceed` 780-817 [2]
    - `on_success` 787-788 [2]
    - `on_error` 790-791 [2]
    - `on_cancel` 793-794 [2]
- `_on_fetch_all` 821-950 [2]
  - `proceed` 845-948 [2]
    - `_is_offline_trusted` 870-877 [2]
    - `worker` 921-945 [2]
- `_use_comp_text` 952-959 [2]
- `_on_apply` 961-1015 [2]
- `_on_apply_and_next` 1017-1019 [2]
- `_on_copy` 1021-1026 [2]
