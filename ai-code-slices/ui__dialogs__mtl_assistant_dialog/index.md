# `ui/dialogs/mtl_assistant_dialog.py` — 1006L | 41.6 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:ae33d9c113e5
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `queue`, `sys`, `threading`, `tkinter`, `dataclasses`, `pathlib`, `typing`, `assets`, `core`, `ui`, `misora`; 1 deferred
- **Classes (2):**
  - `_DialogSource` L338-358 [1]
  - `TranslatorAssistantDialog(tk.Toplevel)` L420-1006 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-419.py.txt`](01_L1-419.py.txt) | 1-419 | 15.9 | module: `_resolve_legacy_callable`..`_prepare_sources` (18) |
| 2 | [`02_L420-1006.py.txt`](02_L420-1006.py.txt) | 420-1006 | 25.7 | TranslatorAssistantDialog: `__init__`..`_on_copy` (17) |

## Symbols

### `module`
- `_resolve_legacy_callable` 38-40 [1]
- `_fallback_get_box_uid` 43-52 [1]
- `_fallback_hash_mtl_source` 55-57 [1]
- `_fallback_put_queue_cancellable` 60-79 [1]
- `_safe_inst_get` 82-88 [1]
- `_resolve_translate_async` 91-92 [1]
- `_resolve_get_box_uid` 95-96 [1]
- `_resolve_hash_mtl_source` 99-100 [1]
- `_resolve_put_queue_cancellable` 103-104 [1]
- `_fallback_norm_meta_path_key` 107-114 [1]
- `_resolve_mtl_engine` 117-118 [1]
- `_resolve_norm_meta_path_key` 121-134 [1]
- `_diff_affected_engines` 137-190 [1]
- `_sync_drawer_cards_readiness` 193-223 [1]
- `commit_mtl_config_transaction` 226-335 [1]
- `_prepare_sources` 361-417 [1]
  - `complete` 381-415 [1]

### `class _DialogSource` (338-358) [1]
- `current` 348-354 [1]
- prop `cue` 356-358 [1]

### `class TranslatorAssistantDialog` (420-1006) [2]
- `__init__` 425-561 [2]
- `_toggle_pin_top` 563-568 [2]
- `_schedule_poll` 570-578 [2]
- `_poll_worker_queue` 580-644 [2]
- `_cancel_active_requests` 646-653 [2]
- `_on_close` 655-669 [2]
- `_request_current` 671-687 [2]
- `_on_engine_change` 689-693 [2]
- `refresh_box` 695-733 [2]
- `_on_prev` 735-737 [2]
- `_on_next` 739-741 [2]
- `_on_translate` 743-809 [2]
  - `proceed` 770-807 [2]
    - `on_success` 777-778 [2]
    - `on_error` 780-781 [2]
    - `on_cancel` 783-784 [2]
- `_on_fetch_all` 811-933 [2]
  - `proceed` 828-931 [2]
    - `_is_offline_trusted` 853-860 [2]
    - `worker` 904-928 [2]
- `_use_comp_text` 935-942 [2]
- `_on_apply` 944-995 [2]
- `_on_apply_and_next` 997-999 [2]
- `_on_copy` 1001-1006 [2]
