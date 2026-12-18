# `ui/dialogs/mtl.py` — 2372L | 104.9 KB | `python_ast` (valid) | Base: `7cdce41` | sha256-lf:f1fb9242cbd9
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MTLSettingsDialog` [2-3], `TranslatorAssistantDialog` [4-5], `BatchTranslateDialog` [5-6]

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `queue`, `re`, `sys`, `threading`, `tkinter`, `dataclasses`, `pathlib`, `typing`, `assets`, `core`, `ui`, `misora`; 1 deferred
- **Classes (5):**
  - `MTLSettingsDialog(tk.Toplevel)` L194-1033 [2-3]
  - `AIPromptSettingsDialog(tk.Toplevel)` L1038-1167 [4]
  - `_DialogSource` L1172-1192 [4]
  - `TranslatorAssistantDialog(tk.Toplevel)` L1254-1840 [4-5]
  - `BatchTranslateDialog(tk.Toplevel)` L1845-2372 [5-6]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-193.py.txt`](01_L1-193.py.txt) | 1-193 | 7.3 | module: `_resolve_legacy_callable`..`_diff_affected_engines` (13) |
| 2 | [`02_L194-618.py.txt`](02_L194-618.py.txt) | 194-618 | 22.5 | MTLSettingsDialog: `__init__` |
| 3 | [`03_L619-1037.py.txt`](03_L619-1037.py.txt) | 619-1037 | 17.1 | MTLSettingsDialog: `_bind_scoped_mousewheel`..`_on_save` (18) |
| 4 | [`04_L1038-1504.py.txt`](04_L1038-1504.py.txt) | 1038-1504 | 18.9 | module: `__init__`..`_on_close` (15) |
| 5 | [`05_L1505-1934.py.txt`](05_L1505-1934.py.txt) | 1505-1934 | 19.5 | TranslatorAssistantDialog: `_request_current`..`_end_undo_batch` (13) |
| 6 | [`06_L1935-2372.py.txt`](06_L1935-2372.py.txt) | 1935-2372 | 19.6 | BatchTranslateDialog: `_is_target_doc_active`..`_poll_worker_queue` (7) |

## Symbols

### `module`
- `_resolve_legacy_callable` 39-43 [1]
- `_fallback_get_box_uid` 46-55 [1]
- `_fallback_hash_mtl_source` 58-60 [1]
- `_fallback_put_queue_cancellable` 63-82 [1]
- `_safe_inst_get` 85-91 [1]
- `_resolve_translate_async` 94-95 [1]
- `_resolve_get_box_uid` 98-99 [1]
- `_resolve_hash_mtl_source` 102-103 [1]
- `_resolve_put_queue_cancellable` 106-107 [1]
- `_fallback_norm_meta_path_key` 110-117 [1]
- `_resolve_mtl_engine` 120-121 [1]
- `_resolve_norm_meta_path_key` 124-138 [1]
- `_diff_affected_engines` 143-191 [1]
- `_prepare_sources` 1195-1251 [4]
  - `complete` 1215-1249 [4]

### `class MTLSettingsDialog` (194-1033) [2-3]
- `__init__` 196-617 [2]
  - `_split_dpapi` 228-232 [2]
  - `_toggle_key` 340-341 [2]
  - `_toggle_custom_tok` 405-406 [2]
  - `_clear_dpapi_custom` 411-416 [2]
  - `_track` 562-564 [2]
  - `_on_local_url_edit` 566-574 [2]
  - `_on_custom_url_edit` 576-584 [2]
  - `_on_atlas_path_edit` 586-594 [2]
  - `_on_custom_tok_edit` 596-601 [2]
- `_bind_scoped_mousewheel` 619-644 [3]
  - `_on_wheel` 621-629 [3]
  - `_ignore_wheel` 631-632 [3]
  - `_walk` 634-641 [3]
- `_browse_atlas_python` 646-653 [3]
- `_browse_atlas_dir` 655-661 [3]
- `_cancel_in_flight_test` 663-680 [3]
- `_cleanup_and_close` 682-711 [3]
- `_on_cancel` 713-714 [3]
- `_open_ai_prompt` 716-718 [3]
- `_get_draft_config` 720-763 [3]
- `_has_unsaved_edits` 765-769 [3]
- `_test_gate_reason` 771-783 [3]
- `_sync_test_button_state` 785-801 [3]
- `_on_test_connection` 803-845 [3]
  - `worker` 828-842 [3]
- `_schedule_poll` 847-855 [3]
- `_poll_worker_queue` 857-876 [3]
- `_on_close` 878-879 [3]
- `_commit_save` 881-1027 [3]
  - `_sync_dpapi_state` 924-928 [3]
- `_on_apply` 1029-1030 [3]
- `_on_save` 1032-1033 [3]

### `class AIPromptSettingsDialog` (1038-1167) [4]
- `__init__` 1040-1138 [4]
- `_on_cancel` 1140-1142 [4]
- `_reset_default` 1144-1146 [4]
- `_copy_prompt_now` 1148-1150 [4]
- `_apply_settings_to_app` 1152-1156 [4]
- `_save_and_close` 1158-1167 [4]

### `class _DialogSource` (1172-1192) [4]
- `current` 1182-1188 [4]
- prop `cue` 1190-1192 [4]

### `class TranslatorAssistantDialog` (1254-1840) [4-5]
- `__init__` 1259-1395 [4]
- `_toggle_pin_top` 1397-1402 [4]
- `_schedule_poll` 1404-1412 [4]
- `_poll_worker_queue` 1414-1478 [4]
- `_cancel_active_requests` 1480-1487 [4]
- `_on_close` 1489-1503 [4]
- `_request_current` 1505-1521 [5]
- `_on_engine_change` 1523-1527 [5]
- `refresh_box` 1529-1567 [5]
- `_on_prev` 1569-1571 [5]
- `_on_next` 1573-1575 [5]
- `_on_translate` 1577-1643 [5]
  - `proceed` 1604-1641 [5]
    - `on_success` 1611-1612 [5]
    - `on_error` 1614-1615 [5]
    - `on_cancel` 1617-1618 [5]
- `_on_fetch_all` 1645-1767 [5]
  - `proceed` 1662-1765 [5]
    - `_is_offline_trusted` 1687-1694 [5]
    - `worker` 1738-1762 [5]
- `_use_comp_text` 1769-1776 [5]
- `_on_apply` 1778-1829 [5]
- `_on_apply_and_next` 1831-1833 [5]
- `_on_copy` 1835-1840 [5]

### `class BatchTranslateDialog` (1845-2372) [5-6]
- `__init__` 1847-1924 [5]
- `_end_undo_batch` 1926-1933 [5]
- `_is_target_doc_active` 1935-1950 [6]
- `_schedule_poll` 1952-1960 [6]
- `_on_close` 1962-1983 [6]
- `destroy` 1985-2004 [6]
- `_start_batch` 2006-2043 [6]
- `_begin_batch` 2045-2167 [6]
  - `worker` 2120-2164 [6]
- `_poll_worker_queue` 2169-2372 [6]
