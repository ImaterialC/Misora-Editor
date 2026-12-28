"""Compatibility exports for the MTL and AI dialogs.

Keep the shared Tk and threading modules visible to callers patching their members.
"""

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.mtl_engine import (
    DEFAULT_LLM_PROMPT, MTLConfig, MTLEngine, MTL_ENGINES,
    _call_with_supported_kwargs, translate_async as _core_translate_async,
)
from ui import xuat_cache
from ui.dialogs.common import safe_grab_release

from .mtl_assistant_dialog import (
    TranslatorAssistantDialog,
    _DialogSource,
    _diff_affected_engines,
    _fallback_get_box_uid,
    _fallback_hash_mtl_source,
    _fallback_norm_meta_path_key,
    _fallback_put_queue_cancellable,
    _prepare_sources,
    _resolve_get_box_uid,
    _resolve_hash_mtl_source,
    _resolve_legacy_callable,
    _resolve_mtl_engine,
    _resolve_norm_meta_path_key,
    _resolve_put_queue_cancellable,
    _resolve_translate_async,
    _safe_inst_get,
    _sync_drawer_cards_readiness,
    commit_mtl_config_transaction,
)
from .mtl_batch_dialog import BatchTranslateDialog
from .mtl_settings_dialog import (
    AIPromptSettingsDialog,
    MTLSettingsDialog,
    run_atlas_detect_worker,
)
