#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Misora: Story Editor
====================
A specialized GUI text editor for inspecting, searching, and in-place patching
of Princess Connect! Re:Dive Unity3D story bundles (.unity3d) and XUAT translation files.
"""
from __future__ import annotations

# DEC-05: install the stdlib-only pythonw guard before importing Tk or application modules.
import sys as _boot_sys
import importlib.util as _boot_importlib_util
from pathlib import Path as _BootPath
_boot_guard_path = _BootPath(__file__).resolve().parent / "core" / "boot_guard.py"
_boot_guard_spec = _boot_importlib_util.spec_from_file_location("_misora_early_boot_guard", _boot_guard_path)
if _boot_guard_spec is None or _boot_guard_spec.loader is None:
    raise RuntimeError("Misora early-boot guard could not be loaded")
_boot_guard_module = _boot_importlib_util.module_from_spec(_boot_guard_spec)
_boot_guard_spec.loader.exec_module(_boot_guard_module)
BOOT_GUARD_CONSOLE = _boot_guard_module.install_boot_guard(_BootPath(__file__).resolve().parent, _boot_sys.argv)

import collections
import colorsys
import concurrent.futures
import copy
import ctypes
import gc
import hashlib
import itertools
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.parse
import webbrowser
import weakref
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tkinter import colorchooser, filedialog, font as tkfont, messagebox, ttk
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set, Tuple, Union

try:
    from PIL import Image, ImageGrab, ImageTk
except ImportError:
    Image = None  # type: ignore
    ImageTk = None  # type: ignore
    ImageGrab = None  # type: ignore

if sys.platform == "win32":
    import winreg
    from ctypes import wintypes

# Ensure both Misora root and toolkit parent are in sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(SCRIPT_DIR.parent) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR.parent))

# MOD-01 compatibility facade: preserve the historical module-level symbols.
from ui.geometry import (
    _get_work_area,
    init_process_dpi_awareness,
    _parse_tk_geometry,
    _resolve_persistable_window_geometry,
    sanitize_window_geometry,
)
from ui.theme_utils import (
    HEX_COLOR_RE,
    SEARCH_HIT_PALETTE,
    THEME_PRESETS,
    wcag_relative_luminance,
    wcag_contrast_ratio,
    best_contrast_fg,
    contrast_safe_accent_fg,
    _ensure_wcag_fg,
    _wcag_muted_fg,
    get_search_hit_palette,
)
from ui.widgets import (
    ToolTip,
    create_tooltip,
    NguiColorPickerPopup,
    _ProgressTask,
    _ProgressTaskManager,
    PRICONNE_SWATCHES,
)

try:
    from misora.assets.icon import THEME, apply_window_icon, get_icon, prune_icon_cache
    from misora.assets.preview_frames import (
        get_dialogue_capsule_image,
        get_dialogue_nameplate_image,
        get_dialogue_triangle_image,
        prune_preview_cache,
    )
    from misora.assets.splash import MisoraSplashScreen
    from misora.core import (
        ALWAYS_ON_CATEGORY, LOG_CATEGORIES, LOG_LEVELS, Box, BoxSnapshot, BundleIOError,
        ExternalBundleModifiedError, FileFingerprint, compute_file_fingerprint,
        BoxEditDelta, BoxSnapshotReplaceDelta, BoxStructuralDelta, BulkFileDelta, DocumentRecordsDelta, MetadataDelta, LogEntry, MasterUndoJournal, MisoraLogger,
        PlainTextDelta, ProjectSearchEngine, Record, SearchOptions, SearchResult,
        StoryDocument, UndoOperation, XUnitySyncManager, load_bundle_story,
        save_bundle_story, dispose_unity_env,
        NoTextAssetBundleError, LipSyncOthersDocument, UnsupportedLipSyncBundleError,
        load_bundle_lipsync_with_fingerprint, save_bundle_lipsync,
        load_bundle_subtitle_with_fingerprint, save_bundle_subtitle, SubtitleEditDelta, SubtitleRowsDelta,
        MTLConfig, MTLEngine, TagMasker, translate_async, MTL_ENGINES, DEFAULT_LLM_PROMPT,
        serialize, parse, sniff_format, apply_to_document, sanitize_speaker,
        DialogueBlock, MetadataBlock, ParseResult,
        adv_edits, BoxAdvState, TEXT_SIZE, resolve_document_adv_state, format_official_command_label,
        PROFILE_CALIBRATED_S23_NORMAL, evaluate_dialogue_resize, measure_resize_widths,
        NGUI_TAG_RE, NGUI_TOKEN_RE, RUBY_RE, SIZE_RE, PLACEHOLDER_RE, normalize_gradient_syntax, strip_tags, get_rendered_length, measure_line_lengths,
        protect_secret, unprotect_secret, redact_secret,
        DecodedText, detect_encoding_and_decode, encode_with_metadata,
        read_text_file_strictly, write_atomic_encoded,
        WORKSPACE_SCHEMA_VERSION, MISORA_WORKSPACE_EXT, WorkspaceError,
        LockedKeyEntry, WorkspaceFileEntry, WorkspaceDiffEntry, WorkspaceSession,
        safe_relpath, resolve_workspace_file_path, match_active_file,
        compute_workspace_diff, save_workspace, load_workspace,
        XuatIndex, build_xuat_index, build_xuat_index_async, resolve_xuat_text_roots,
        analyze_story_matches, normalize_xuat_key,
        DEFAULT_ARCHIVE_EXT, VALID_ARCHIVE_STRATEGIES, VALID_LINEBREAK_POLICIES, VALID_DUPLICATE_SCOPES,
        StaleSourceError, ArchiveTargetError, AppliedXuatRecord, CleanupCandidate,
        CleanupAnalysis, ArchiveTargetValidation, EmptyFileInfo, CleanupReport,
        default_archive_dir, validate_archive_target, apply_duplicate_scope,
        classify_cleanup_candidates, execute_cleanup, delete_empty_xuat_files,
        FontManager, PRESET_GLOBAL, PRESET_JP, BUILTIN_FONT_PRESETS,
        TIER_BOUNDARY_DIGITS, compute_dialogue_tier, compute_tier_reference_widths, get_tier_palette,
        game_to_xuat, WrapResult, split_wrapped_lines_into_boxes, wrap_text,
    )
    from misora.core.ai_prompt_presets import (
        DEFAULT_QUICK_LAUNCH_TARGETS,
        compose_ai_prompt_payload,
        default_preset_store,
        get_active_preset_text,
        load_ai_prompt_presets,
        load_quick_launch_urls,
    )
    from misora.core.continuation_box import (
        delete_artificial_box,
        insert_continuation_box,
        is_artificial_box,
        is_continuation_record,
        restore_artificial_box_tags,
        save_artificial_box_registry_entry,
        scan_continuation_hazards,
    )
    from misora.core.glossary_v4.desktop import (
        GlossaryConfig, GlossarySessionStore, ResponseVerificationResult,
        has_glossary_envelope, load_directory, prepare_story_glossary_export,
        verify_and_restore_response,
    )
    from misora.core.glossary_v4.desktop_story import (
        MULTISEGMENT_POLICY_FLAT_FIRST, LiveTargetSnapshot, build_live_target_snapshots,
        format_xu003_summary, scan_story_doc_xu003, scan_xuat_batch_targets_xu003,
        scan_xu003_text, stage_glossary_candidates,
    )
    from misora.core.inject_workflow import (
        InjectDestinationInfo,
        InjectPlan,
        InjectTarget,
        OpenDocDescriptor,
        build_inject_plan,
        canonical_path_key,
        is_path_inside_redirected_resources,
        resolve_default_inject_scope,
        resolve_redirected_resources_dir,
        validate_inject_destination_dir,
    )
    from misora.core.bundle_import import bundle_kind_label, extract_bundle_import_payload
    from misora.core.setup_wizard import (
        SetupWizardResult,
        should_run_first_run_wizard,
        validate_cdn_folder,
    )
    from misora.core.story_files import (
        StoryError as _StoryPathError,
        assert_no_reparse_in_path as _assert_no_reparse_in_path,
        ensure_safe_directory as _ensure_safe_directory,
    )
    from misora.core.story_workflow import normalize_workflow_config
    from misora.core.mtl_engine import _call_with_supported_kwargs
    from misora.core.mecab import MecabConfig, MecabRuntime
    from misora.core.subtitle_session import SubtitleSession
    from misora.core.monobehaviour_io import MonoBehaviourNotFoundError
    from misora.core.mtl_plugins import OfflinePluginRuntime
    from misora.core.mtl_plugins.atlas_supervisor import RequestCancelledError
    from misora.core.story_ast import _INV_CMD_MAP as _AST_INV_CMD_MAP, PLAYER_PLACEHOLDER_RE, norm_search, unescape_arg as _ast_unescape_arg
    from misora.core.win_chrome import apply_windows_dark_title_bar_to_tk
    from misora.core.win_clipboard import win32_clipboard_get, win32_clipboard_set
    from misora.core.xuat_index import _is_excluded_xuat_file, CacheSnapshot, CacheSources, CacheState
    from misora.core.xunity_sync import BatchConflictItem, BatchSyncResult, BatchSyncTarget
except ImportError:
    from assets.icon import THEME, apply_window_icon, get_icon, prune_icon_cache
    from assets.preview_frames import (
        get_dialogue_capsule_image,
        get_dialogue_nameplate_image,
        get_dialogue_triangle_image,
        prune_preview_cache,
    )
    from assets.splash import MisoraSplashScreen
    from core import (
        ALWAYS_ON_CATEGORY, LOG_CATEGORIES, LOG_LEVELS, Box, BoxSnapshot, BundleIOError,
        ExternalBundleModifiedError, FileFingerprint, compute_file_fingerprint,
        BoxEditDelta, BoxSnapshotReplaceDelta, BoxStructuralDelta, BulkFileDelta, DocumentRecordsDelta, MetadataDelta, LogEntry, MasterUndoJournal, MisoraLogger,
        PlainTextDelta, ProjectSearchEngine, Record, SearchOptions, SearchResult,
        StoryDocument, UndoOperation, XUnitySyncManager, load_bundle_story,
        save_bundle_story, dispose_unity_env,
        NoTextAssetBundleError, LipSyncOthersDocument, UnsupportedLipSyncBundleError,
        load_bundle_lipsync_with_fingerprint, save_bundle_lipsync,
        load_bundle_subtitle_with_fingerprint, save_bundle_subtitle, SubtitleEditDelta, SubtitleRowsDelta,
        MTLConfig, MTLEngine, TagMasker, translate_async, MTL_ENGINES, DEFAULT_LLM_PROMPT,
        serialize, parse, sniff_format, apply_to_document, sanitize_speaker,
        DialogueBlock, MetadataBlock, ParseResult,
        adv_edits, BoxAdvState, TEXT_SIZE, resolve_document_adv_state, format_official_command_label,
        PROFILE_CALIBRATED_S23_NORMAL, evaluate_dialogue_resize, measure_resize_widths,
        NGUI_TAG_RE, NGUI_TOKEN_RE, RUBY_RE, SIZE_RE, PLACEHOLDER_RE, normalize_gradient_syntax, strip_tags, get_rendered_length, measure_line_lengths,
        protect_secret, unprotect_secret, redact_secret,
        DecodedText, detect_encoding_and_decode, encode_with_metadata,
        read_text_file_strictly, write_atomic_encoded,
        WORKSPACE_SCHEMA_VERSION, MISORA_WORKSPACE_EXT, WorkspaceError,
        LockedKeyEntry, WorkspaceFileEntry, WorkspaceDiffEntry, WorkspaceSession,
        safe_relpath, resolve_workspace_file_path, match_active_file,
        compute_workspace_diff, save_workspace, load_workspace,
        XuatIndex, build_xuat_index, build_xuat_index_async, resolve_xuat_text_roots,
        analyze_story_matches, normalize_xuat_key,
        DEFAULT_ARCHIVE_EXT, VALID_ARCHIVE_STRATEGIES, VALID_LINEBREAK_POLICIES, VALID_DUPLICATE_SCOPES,
        StaleSourceError, ArchiveTargetError, AppliedXuatRecord, CleanupCandidate,
        CleanupAnalysis, ArchiveTargetValidation, EmptyFileInfo, CleanupReport,
        default_archive_dir, validate_archive_target, apply_duplicate_scope,
        classify_cleanup_candidates, execute_cleanup, delete_empty_xuat_files,
        FontManager, PRESET_GLOBAL, PRESET_JP, BUILTIN_FONT_PRESETS,
        TIER_BOUNDARY_DIGITS, compute_dialogue_tier, compute_tier_reference_widths, get_tier_palette,
        game_to_xuat, WrapResult, split_wrapped_lines_into_boxes, wrap_text,
    )
    from core.ai_prompt_presets import (
        DEFAULT_QUICK_LAUNCH_TARGETS,
        compose_ai_prompt_payload,
        default_preset_store,
        get_active_preset_text,
        load_ai_prompt_presets,
        load_quick_launch_urls,
    )
    from core.mtl_engine import _call_with_supported_kwargs
    from core.mecab import MecabConfig, MecabRuntime
    from core.subtitle_session import SubtitleSession
    from core.monobehaviour_io import MonoBehaviourNotFoundError
    from core.mtl_plugins import OfflinePluginRuntime
    from core.mtl_plugins.atlas_supervisor import RequestCancelledError
    from core.continuation_box import (
        delete_artificial_box,
        insert_continuation_box,
        is_artificial_box,
        is_continuation_record,
        restore_artificial_box_tags,
        save_artificial_box_registry_entry,
        scan_continuation_hazards,
    )
    from core.glossary_v4.desktop import (
        GlossaryConfig, GlossarySessionStore, ResponseVerificationResult,
        has_glossary_envelope, load_directory, prepare_story_glossary_export,
        verify_and_restore_response,
    )
    from core.glossary_v4.desktop_story import (
        MULTISEGMENT_POLICY_FLAT_FIRST, LiveTargetSnapshot, build_live_target_snapshots,
        format_xu003_summary, scan_story_doc_xu003, scan_xuat_batch_targets_xu003,
        scan_xu003_text, stage_glossary_candidates,
    )
    from core.inject_workflow import (
        InjectDestinationInfo,
        InjectPlan,
        InjectTarget,
        OpenDocDescriptor,
        build_inject_plan,
        canonical_path_key,
        is_path_inside_redirected_resources,
        resolve_default_inject_scope,
        resolve_redirected_resources_dir,
        validate_inject_destination_dir,
    )
    from core.bundle_import import bundle_kind_label, extract_bundle_import_payload
    from core.setup_wizard import (
        SetupWizardResult,
        should_run_first_run_wizard,
        validate_cdn_folder,
    )
    from core.story_files import (
        StoryError as _StoryPathError,
        assert_no_reparse_in_path as _assert_no_reparse_in_path,
        ensure_safe_directory as _ensure_safe_directory,
    )
    from core.story_workflow import normalize_workflow_config
    from core.story_ast import _INV_CMD_MAP as _AST_INV_CMD_MAP, PLAYER_PLACEHOLDER_RE, norm_search, unescape_arg as _ast_unescape_arg
    from core.win_chrome import apply_windows_dark_title_bar_to_tk
    from core.win_clipboard import win32_clipboard_get, win32_clipboard_set
    from core.xuat_index import _is_excluded_xuat_file, CacheSnapshot, CacheSources, CacheState
    from core.xunity_sync import BatchConflictItem, BatchSyncResult, BatchSyncTarget, escape_xuat_value

try:
    from misora.core.security import DPAPISecurityError
except ImportError:
    from core.security import DPAPISecurityError

from ui.dialogs.common import (
    safe_grab_release,
    ask_workspace_bundle_drop_action,
    ProjectDiffDialog,
    SupportMeDialog,
    ScriptPastePreviewDialog,
    AutoWordWrapDialog,
    DIALOGUE_MAX_DIGITS,
    DIALOGUE_MAX_LINES,
    SUPPORT_URL_KOFI,
    SUPPORT_URL_PATREON,
    SUPPORT_URL_PAYPAL,
    SUPPORT_CAPTION_EN,
    SUPPORT_CAPTION_ID,
)
from ui.dialogs.setup_wizard import FirstRunSetupWizard

from ui.dialogs.mtl import (
    MTLSettingsDialog,
    AIPromptSettingsDialog,
    TranslatorAssistantDialog,
    BatchTranslateDialog,
)

from ui.dialogs.xuat import (
    ImportFromXUATDialog,
    XuatCleanupSettingsDialog,
    XuatCleanupDialog,
    _XuatBoxSnapshot,
    _XuatDocSnapshot,
)

from ui.dialogs.continuation_warning import (
    ContinuationWarningDialog,
    ask_continuation_box_confirmation,
)

from ui.dialogs.inject_dialog import (
    InjectDialog,
    ask_inject_plan,
)

from ui.dialogs.glossary_preview import (
    GlossaryResponsePreviewDialog,
    ask_glossary_or_ordinary_route,
)

from ui.mixins.chrome import ChromeMixin, _ReplaceRowProxy
from ui.mixins.panels import PanelsMixin
from ui.mixins.bottom_dock import BottomDockMixin
from ui.mixins.side_drawer import SideDrawerMixin, NGUI_GLOSSARY_ITEMS
from ui.mixins.speaker_autocomplete import SpeakerAutocompleteMixin
from ui.mixins.all_script_view import (
    AllScriptViewMixin,
    _AllScriptBox0Card,
    _AllScriptPoolCard,
    _compute_as_selectable_order,
    _compute_as_shift_selection,
)
from ui.mixins.shell_integration import ShellIntegrationMixin
from ui.mixins.mtl_drawer import MtlDrawerMixin
from ui.mixins.search_replace import SearchReplaceMixin
from ui.adv_inspector import ruler_help
from ui.dialogue_ruler import draw_calibrated_ruler
from ui.pa01_layout import (
    set_tooltip_text,
    BOX0_SUMMARY_MAX_DIGITS,
    BOX0_SUMMARY_MAX_LINES,
    box_action_state,
    get_pa01_box_cluster_palette,
    load_pa01_icon,
    measure_box0_summary_metrics,
    refresh_pa01_theme_icons,
    sync_box_actions,
    sync_edit_ribbon_visibility,
    sync_pa01_nav_capsule,
    sync_pa01_preview_button,
    sync_pa01_view_segments,
    sync_select_box_placement,
    update_voice_cue_badge,
)

_ORIG_TRANSLATE_ASYNC = translate_async
_ORIG_TK_CLIPBOARD_GET = tk.Misc.clipboard_get
_ORIG_TK_CLIPBOARD_CLEAR = tk.Misc.clipboard_clear
_ORIG_TK_CLIPBOARD_APPEND = tk.Misc.clipboard_append

CONFIG_PATH = SCRIPT_DIR / "misora_config.json"
DEBUG_LOG_PATH = SCRIPT_DIR / "misora_debug.log"

# Support the Creator Dialog configuration (U05 / Q-14)
SHOW_PAYPAL_BUTTON: bool = True



def _put_queue_cancellable(
    q: queue.Queue,
    item: Any,
    cancel_event: Optional[threading.Event] = None,
    legacy_flag_getter: Optional[Callable[[], bool]] = None,
) -> bool:
    """Put item into a bounded queue with cooperative cancellation on queue.Full (BUG-01)."""
    while True:
        cancelled = (cancel_event is not None and cancel_event.is_set()) or (
            legacy_flag_getter is not None and legacy_flag_getter()
        )
        try:
            q.put(item, timeout=0.05)
            return True
        except queue.Full:
            cancelled = (cancel_event is not None and cancel_event.is_set()) or (
                legacy_flag_getter is not None and legacy_flag_getter()
            )
            if cancelled:
                return False


def _get_app_version() -> str:
    """Retrieve application version string from root __init__.py as single source of truth (Rule 21)."""
    try:
        import __init__ as _root_init
        if hasattr(_root_init, "__version__"):
            return _root_init.__version__
    except Exception:
        pass
    try:
        init_file = SCRIPT_DIR / "__init__.py"
        if init_file.is_file():
            for line in init_file.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("__version__"):
                    parts = line.split("=")
                    if len(parts) == 2:
                        return parts[1].strip().strip('"\'')
    except Exception:
        pass
    return "0.0.0-unknown"

__version__ = _get_app_version()



DEFAULT_PREFS: Dict[str, Any] = {
    "dialogue_font_family": PRESET_GLOBAL,
    "dialogue_font_size": 11,
    "raw_font_size": 9,
    "ui_font_size": 9,
    "theme": dict(THEME_PRESETS["Misora Purple & White"]),
    "debug": {
        "log_to_file": False,
        "level": "Info",
        "categories": {cat: True for cat in LOG_CATEGORIES},
    },
}


def write_atomic_utf8(
    path: Union[str, Path],
    content: str,
    encoding: str = "utf-8",
    has_bom: bool = False,
    newline: Optional[str] = None,
) -> None:
    """Write text content atomically: delegates to write_atomic_encoded (S3 / S8b-3)."""
    write_atomic_encoded(path, content, encoding=encoding, has_bom=has_bom, newline=newline)


def make_collision_resistant_backup_path(
    source_path: Union[str, Path],
    backup_dir: Union[str, Path],
    tag: str = "bak",
) -> Path:
    """Generate a unique, collision-resistant backup path for a source file (BUG-20 / QW-B17 + Grok-N03).

    Format: <stem>.<tag>_<timestamp_microseconds>_<sha256_path_prefix><suffix>
    Guarantees that same-stem files in different folders saved within the same second
    or microsecond never overwrite each other, disambiguating if the target already exists.
    """
    src_p = Path(source_path)
    b_dir = Path(backup_dir)
    b_dir.mkdir(parents=True, exist_ok=True)

    try:
        norm_str = os.path.normcase(str(src_p.resolve()))
    except Exception:
        norm_str = os.path.normcase(str(src_p))

    path_hash = hashlib.sha256(norm_str.encode("utf-8")).hexdigest()[:8]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    candidate = b_dir / f"{src_p.stem}.{tag}_{ts}_{path_hash}{src_p.suffix}"
    counter = 1
    while candidate.exists():
        candidate = b_dir / f"{src_p.stem}.{tag}_{ts}_{path_hash}_{counter}{src_p.suffix}"
        counter += 1
    return candidate


def _commit_adv_change(app, delta, *, label=None, reverse=False):
    """Commit a checked proposal, or replay an already popped local operation."""
    path = Path(delta.file_path).resolve()
    doc = app.current_doc
    entry = app.open_documents[path]
    journal = app.undo_journal
    local = delta.native_adv_override
    dirty = app.is_dirty, entry.get("dirty")
    had_dirty = "dirty" in entry
    if local is not None:
        records, boxes, breaks = doc.records[:], doc.boxes, doc.break_char
        removed = doc.removed_records.copy()
        original_shape = adv_edits._shape(doc)
    else:
        _, target, argument = delta.native_adv
    if label is not None:
        # Publication may evict an old op and clear redo before a checkpoint fails.
        with journal._lock:
            state = journal._get_state(path)
            history = state.undo_stack[:], state.redo_stack[:], state.revision, journal._last_active_file
    try:
        if local is not None:
            doc.records[:] = adv_edits.local_override_records(doc, local[2], reverse)
            doc._rebuild_boxes()
            if not adv_edits.local_result_matches(doc, delta, reverse, original_shape):
                raise ValueError("Live override differs from the verified projection")
        else:
            doc.records[target.row].args[0] = argument
        app._mark_document_dirty(path)
        if label is not None:
            journal.record_native_adv(delta, label)
        if local is not None or str(path) in app._saved_state_checkpoints:
            app._evaluate_checkpoints_for_op(UndoOperation(label or "Local ADV", 0, [delta]))
    except Exception:
        if local is not None:
            doc.records[:] = records
            doc.boxes, doc.break_char = boxes, breaks
            doc.removed_records.clear()
            doc.removed_records.update(removed)
        else:
            doc.records[target.row].args[0] = target.args[0]
        app.is_dirty, entry["dirty"] = dirty
        if not had_dirty:
            entry.pop("dirty")
        if label is not None:
            with journal._lock:
                state.undo_stack, state.redo_stack, state.revision, journal._last_active_file = history
        # History replay leaves the failed pop to the caller's normal restoration.
        raise
    finally:
        app._adv_projection = app._clean_metrics = None
    doc._adv_outstanding = True


def _get_box_uid(box: Any) -> Optional[int]:
    """Get runtime UID from a Box, falling back to its primary segment record UID (S06 / BUG-12)."""
    if box is None:
        return None
    uid = getattr(box, "uid", None)
    if uid is not None and uid != 0:
        return uid
    if hasattr(box, "segs") and box.segs and getattr(box.segs[0], "record", None):
        return getattr(box.segs[0].record, "uid", None)
    return uid


def _safe_host_attr(obj: Any, name: str, default: Any = None) -> Any:
    """Read a host attribute without triggering uninitialized tk.Misc.__getattr__ recursion."""
    if isinstance(obj, tk.Misc):
        try:
            inst_dict = object.__getattribute__(obj, "__dict__")
        except AttributeError:
            inst_dict = None
        if not (isinstance(inst_dict, dict) and "tk" in inst_dict):
            try:
                return object.__getattribute__(obj, name)
            except AttributeError:
                return default
    return getattr(obj, name, default)


def _resolve_edited_box_index(boxes: List[Any], uid: Optional[int], fallback: int) -> Optional[int]:
    """Re-resolve after inject_box rebuilds the list, even if the box moved."""
    if uid is not None and uid != 0:
        for index, box in enumerate(boxes):
            if _get_box_uid(box) == uid:
                return index
    return fallback if 0 <= fallback < len(boxes) and boxes[fallback] is not None else None


@contextmanager
def _document_edit_checkpoint(app: Any):
    """Keep paste and history replay atomic through journal recording or view refresh."""
    state = vars(app)
    doc = app.current_doc
    lipsync = MisoraApp._is_lipsync_doc(doc)
    if lipsync:
        prev_state = doc.snapshot_state()
    else:
        prev_records = copy.deepcopy(doc.records)
        prev_removed = set(doc.removed_records)
    prev_orig_jp = dict(state.get("_original_jp_by_uid") or {})
    prev_mod_boxes = set(state.get("_modified_boxes") or ())
    prev_mod_uids = set(state.get("_modified_box_uids") or ())
    prev_locked = set(state.get("_locked_box_uids") or ())
    prev_box_idx = state.get("current_box_idx", 0)
    prev_box0 = state.get("is_box0_active", False)
    prev_dirty = state.get("is_dirty", False)
    path = state.get("current_file_path")
    entry = state.get("open_documents", {}).get(Path(path).resolve()) if path else None
    missing = object()
    entry_dirty = entry.get("dirty", missing) if entry is not None else missing
    try:
        yield
    except Exception:
        if lipsync:
            doc.restore_state(prev_state)
        else:
            doc.records = prev_records
            doc.removed_records = prev_removed
            doc._rebuild_boxes()
        app._original_jp_by_uid = prev_orig_jp
        app._modified_box_uids = prev_mod_uids
        app._locked_box_uids = prev_locked
        app.current_box_idx = prev_box_idx
        app.is_box0_active = prev_box0
        app.is_dirty = prev_dirty
        if entry is not None:
            if entry_dirty is missing:
                entry.pop("dirty", None)
            else:
                entry["dirty"] = entry_dirty
        app._resync_box_indices_from_uids()
        # Index-only modifications may not yet have been lifted to UIDs.
        app._modified_boxes = prev_mod_boxes
        raise


def _hash_mtl_source(text: str) -> str:
    """Canonical SHA-256 hash helper for MTL source text identity matching (BUG-27)."""
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


def compute_stable_lock_key(box_ordinal: int, original_jp_text: str) -> Tuple[int, str]:
    """Compute stable lock identity (box_ordinal, sha256(original_jp_text)) (S06 / BUG-12 / Invariant 6)."""
    return (box_ordinal, hashlib.sha256(original_jp_text.encode("utf-8")).hexdigest())


def get_document_stable_locks(
    doc: Any,
    locked_uids: Set[int],
    original_jp_by_uid: Dict[int, str],
) -> List[Tuple[int, str]]:
    """Extract list of stable lock keys (box_ordinal, sha256(jp)) for locked boxes in doc."""
    if not doc or not getattr(doc, "boxes", None):
        return []
    stable_locks: List[Tuple[int, str]] = []
    for i, box in enumerate(doc.boxes):
        b_uid = _get_box_uid(box)
        if b_uid is not None and b_uid in locked_uids:
            jp_text = original_jp_by_uid.get(b_uid, box.clean_text)
            stable_locks.append(compute_stable_lock_key(i, jp_text))
    return stable_locks


def restore_stable_locks(
    doc: Any,
    stable_locks: Iterable[Tuple[int, str]],
    original_jp_by_uid: Optional[Dict[int, str]] = None,
) -> Tuple[Set[int], List[Tuple[int, str]]]:
    """Restore stable lock keys against doc.boxes, returning (matched_uids, unresolved_locks) (S06 / BUG-12)."""
    matched_uids: Set[int] = set()
    unresolved: List[Tuple[int, str]] = []
    if not doc or not getattr(doc, "boxes", None):
        return matched_uids, list(stable_locks)

    orig_map = original_jp_by_uid or {}
    for ordinal, expected_hash in stable_locks:
        if 0 <= ordinal < len(doc.boxes):
            box = doc.boxes[ordinal]
            b_uid = _get_box_uid(box)
            jp_text = orig_map.get(b_uid, box.clean_text)
            actual_hash = hashlib.sha256(jp_text.encode("utf-8")).hexdigest()
            if actual_hash == expected_hash:
                if b_uid is not None:
                    matched_uids.add(b_uid)
                continue
        unresolved.append((ordinal, expected_hash))
    return matched_uids, unresolved











class MisoraApp(ChromeMixin, PanelsMixin, BottomDockMixin, SideDrawerMixin, SpeakerAutocompleteMixin, AllScriptViewMixin, ShellIntegrationMixin, MtlDrawerMixin, SearchReplaceMixin, tk.Tk):
    """Main Application Window for Misora: Story Editor."""

    def __init__(
        self,
        initial_path: Optional[str] = None,
        show_splash: bool = True,
        _progress_callback=None,
        restore_session: bool = True,
        allow_first_run_wizard: bool = False,
    ):
        super().__init__()
        self._startup_init_complete: bool = False
        self._caller_withdrew: bool = False
        self._splash: Optional[MisoraSplashScreen] = None
        self._allow_first_run_wizard: bool = bool(allow_first_run_wizard)
        self._setup_wizard_completed: bool = False
        self._first_run_wizard_needed: bool = False
        self._loaded_raw_config: Dict[str, Any] = {}

        self.title(f"Misora: Story Editor v{__version__}")
        self.geometry("1280x820")
        self.minsize(620, 560)
        # Use super().withdraw() internally so initial splash hiding never flips _caller_withdrew (Q-05)
        super().withdraw()

        splash: Optional[MisoraSplashScreen] = None
        if show_splash and _progress_callback is None:
            try:
                splash = MisoraSplashScreen(parent=self)
                self._splash = splash
                splash.process_events()
            except Exception:
                splash = None
                self._splash = None

        def _rpt(val: float, msg: str = ""):
            sp = getattr(self, "_splash", None)
            if sp is not None:
                try:
                    sp.set_progress(val, msg)
                    sp.process_events()
                except Exception:
                    pass
            elif _progress_callback:
                try:
                    _progress_callback(val, msg)
                except Exception:
                    pass

        _rpt(0.10, "Loading core modules…")
        # Central Logger initialized early so startup & config load are recorded
        self.logger = MisoraLogger(DEBUG_LOG_PATH)
        self._install_exception_hooks()

        # Path config & persistent workspace states (initialized before _load_user_prefs)
        self.backup_folder: Optional[Path] = None
        self.project_folder: Optional[Path] = None
        self.bepinex_project_folder: Optional[Path] = None  # Backward-compatible alias
        self.inject_destination_dir: Optional[Path] = None
        self.inject_mode: str = "destination"
        self.last_project_dir: Optional[Path] = None
        self.datamine_exe: Optional[Path] = None
        self.external_editor_path: Optional[Path] = None
        self.notepadpp_path: Optional[Path] = None
        self._datamine_confirm_skip: bool = False
        self.subtitle_session = None
        self._subtitle_workspace = None
        self._subtitle_tip_hidden = False
        self._subtitle_tip_seen = False
        self._pa04_skip_warning_session: bool = False
        self._last_ruler_tier_state: Tuple[int, int] = (1, 1)
        self._clean_metrics = None
        self._adv_projection = None
        self._ww_allow_tier2_tolerance: bool = False
        self._ww_auto_insert_boxes: bool = False
        self._widget_owners: Dict[str, Optional[Tuple[Any, Any, str]]] = {
            "dialogue": None,
            "box0": None,
            "subtitle": None,
            "quick_edit": None,
            "speaker": None,
        }
        self._left_dock_tab: str = "search"
        self._left_dock_width: int = 340
        self._dock_collapsed: bool = False
        self.show_line_numbers: bool = True
        self.show_column_ruler: bool = False
        self.mtl_config: MTLConfig = MTLConfig()
        self._mtl_plugin_runtime: OfflinePluginRuntime = OfflinePluginRuntime()
        self.mecab_config: MecabConfig = MecabConfig()
        self._mecab_runtime: Optional[MecabRuntime] = MecabRuntime()
        self.glossary_config: GlossaryConfig = GlossaryConfig()
        self._glossary_store: GlossarySessionStore = GlossarySessionStore()
        self._glossary_last_load_status: str = "unchecked"
        self._glossary_last_error: str = ""
        self._doc_lifetime_seq = itertools.count(1)
        self._active_doc_lifetime_id: str = ""
        self._glossary_test_hook: Optional[Callable[..., None]] = None
        self._mecab_poll_job: Optional[str] = None
        self._mecab_raw_text_gen: int = 0
        self._mecab_raw_text_inflight: Optional[Any] = None
        self._mecab_transform_trace_id: Optional[str] = None
        self._mecab_last_surfaced_error: Optional[str] = None
        self._mtl_provider_rev: int = 0
        self._mtl_box_cancel_event: Optional[threading.Event] = None
        self._mtl_box_req_revs: Dict[int, int] = {}
        self._mtl_drawer_cancel_events: Dict[str, threading.Event] = {}
        self._mtl_drawer_min_seq: Dict[str, int] = {}
        self._mtl_drawer_req_revs: Dict[int, int] = {}
        self._mtl_all_box_cancel_events: Dict[Tuple[Any, str], threading.Event] = {}
        self._ai_prompt_presets: Dict[str, Any] = default_preset_store()
        self._ai_quick_launch_urls: Dict[str, str] = dict(DEFAULT_QUICK_LAUNCH_TARGETS)
        self._ai_prompt_panel: Optional[Any] = None
        self._translator_dialog: Optional[Any] = None
        self._side_drawer_pinned: bool = False
        self.dnd_batch_threshold: int = 10
        self.dnd_size_threshold_mb: float = 25.0
        self.dnd_filter_binary: bool = True
        self.xuat_cache_enabled = {"active": True, "backup": True, "archive": True}
        self.xuat_safety_backup_enabled: bool = True
        self.xuat_archive_dir: Optional[Path] = None
        self.xuat_archive_ext: str = DEFAULT_ARCHIVE_EXT
        self.xuat_archive_strategy: str = "combined"

        _rpt(0.25, "Loading saved preferences…")
        self.font_manager = FontManager(SCRIPT_DIR / "assets" / "fonts", logger=self.logger)
        self._font_migration_notice: Optional[str] = None
        # Load persistent user preferences (fonts, theme colors, paths, mtl settings)
        self.adv_command_editing = False
        self._adv_baselines = {}
        self._adv_saved_sources = {}
        self._adv_saved_effective = {}
        self._adv_pending = None
        self._adv_epoch = 0
        self.prefs: Dict[str, Any] = self._load_user_prefs()
        self.theme: Dict[str, str] = dict(self.prefs["theme"])
        THEME.update(self.theme)

        dbg_cfg = self.prefs.get("debug", {})
        self.logger.configure(
            level_name=dbg_cfg.get("level", "Info"),
            log_to_file=bool(dbg_cfg.get("log_to_file", False)),
            categories=dbg_cfg.get("categories"),
            log_file_path=DEBUG_LOG_PATH,
        )

        self.configure(bg=self.theme["bg_dark"])
        apply_window_icon(self)

        # State Variables
        self.current_file_path: Optional[Path] = None
        self._current_project_path: Optional[Path] = None
        self.current_doc: Optional[StoryDocument] = None
        self.current_unity_env: Any = None
        self.current_text_obj: Any = None
        self.current_box_idx: int = 0
        self.is_box0_active: bool = False
        self.var_box0_title: tk.StringVar = tk.StringVar(master=self, value="")
        self.var_box0_subtitle: tk.StringVar = tk.StringVar(master=self, value="")
        self.is_bundle_file: bool = False
        self.is_dirty: bool = False
        self._plain_text_content: str = ""
        self.xuat_search_roots: List[Path] = []
        self.xuat_index: Optional[XuatIndex] = None
        self.xuat_entries: Optional[CacheSnapshot] = None
        self._xuat_state = CacheState.UNINITIALIZED
        self._xuat_revision = 0
        self._xuat_choices = {}
        self._xuat_loading = False
        self._xuat_index_queue: queue.Queue = queue.Queue()
        self._xuat_index_poll_id: Optional[str] = None
        self._xuat_index_seq: int = 0
        self._xuat_index_cancel: Optional[threading.Event] = None
        self._xuat_index_thread: Optional[threading.Thread] = None
        self._xuat_index_callbacks: List[Tuple[int, Callable[[Optional[XuatIndex], Optional[str]], None]]] = []
        self._xuat_global_choice_overrides: Dict[str, str] = {}
        self._import_xuat_dialog: Optional[Any] = None
        self._xuat_cleanup_dialog: Optional[Any] = None
        self._xuat_cleanup_settings_dialog: Optional[Any] = None
        self._progress_mgr: _ProgressTaskManager = _ProgressTaskManager(self)
        self._ui_ready: bool = False
        self._exit_in_progress: bool = False
        self.selected_search_folder: Optional[Path] = None

        # Steps 3-4: Undo journal & opened-files cache
        self.undo_journal: MasterUndoJournal = MasterUndoJournal()
        self.open_documents: Dict[Path, Any] = {}   # path -> open doc info dict

        # Active NGUI Ribbon color state
        self._active_ngui_color: str = "#7b42bc"
        self._active_ngui_grad_end: str = "#ff7da7"
        self._color_picker_win: Optional[NguiColorPickerPopup] = None

        # Multi-box edit tracking for Continuous View & XUAT sync
        self._original_box_texts: Dict[int, str] = {}
        self._modified_boxes: Set[int] = set()
        # S2: Per-document saved-state checkpoint map (SHA-256 fingerprints keyed by resolved str(path))
        self._saved_state_checkpoints: Dict[str, str] = {}
        self._cont_header_spans: Dict[int, Tuple[str, str]] = {}
        self._suppress_continuous_events: bool = False
        self._card_widgets: Dict[int, Dict[str, Any]] = {}
        self._all_script_block_ranges: Dict[int, Tuple[int, int]] = {}
        self._all_script_line_to_box: Dict[int, int] = {}
        self._all_script_sel_ranges: Dict[int, Tuple[str, str]] = {}
        self._all_script_lock_ranges: Dict[int, Tuple[str, str]] = {}
        self._all_script_body_starts: Dict[int, str] = {}
        self._all_script_render_images: List[Any] = []
        # S10 Virtualized All Script Card Pool & Quick Edit state
        self._as_card_pool: List[_AllScriptPoolCard] = []
        self._as_visible_cards: Dict[int, _AllScriptPoolCard] = {}
        self._as_box0_card: Optional[_AllScriptBox0Card] = None
        self._as_slots: List[Dict[str, Any]] = []
        self._as_slot_offsets: List[int] = []
        self._as_slot_heights: List[int] = []
        self._as_total_height: int = 0
        self._as_scroll_y: float = 0.0
        self._as_card_slot_h: int = 120
        self._as_body_w: int = 480
        self._as_body_h: int = 68
        self._as_pool_overscan: int = 3
        self._as_highlighted_idx: Optional[int] = None
        self._bottom_tab: str = "raw"
        self._qe_session: Optional[Dict[str, Any]] = None
        self._qe_seg_widgets: List[tk.Text] = []
        self._qe_stale: bool = False
        self._suppress_qe_events: bool = False
        self._idx_view_preview: Optional[int] = None
        self._dialogue_preview_images: List[Any] = []
        self.var_select_box_mode: tk.BooleanVar = tk.BooleanVar(master=self, value=False)
        self._selected_boxes: Set[int] = set()
        self._as_selection_anchor: Optional[int] = None
        self._as_shift_range: Optional[Set[int]] = None
        self._as_shift_cursor: Optional[int] = None
        self._locked_boxes: Set[int] = set()
        self._locked_box_uids: Set[int] = set()
        self._modified_box_uids: Set[int] = set()
        self._original_jp_by_uid: Dict[int, str] = {}
        self._original_metadata_by_path: Dict[str, Dict[str, str]] = {}
        self._box_clipboard: List[Any] = []
        self._box_clipboard_jp_keys: Optional[List[Optional[str]]] = None
        self._is_speaker_pinned: bool = False
        self._pinned_speaker_name: Optional[str] = None
        self._icon_cache: dict = {}
        self._cont_resize_job: Optional[str] = None
        self._pixel_ruler_redraw_job: Optional[str] = None

        # S8b-1: Toast & Status Notification Manager state
        self._toast_queue: collections.deque = collections.deque()
        self._toast_active: bool = False
        self._toast_after_id: Optional[str] = None
        self._status_after_id: Optional[str] = None
        self._default_status_text: str = "Ready. Drag & Drop or open a .unity3d bundle or folder to begin."
        self._toast_widget: Optional[tk.Label] = None

        # Side Drawer (MTL, AI Prompt, & NGUI Glossary) state
        self._side_drawer_visible: bool = False
        self._side_drawer_tab: str = "mtl"
        self._options_modal = None
        if not isinstance(getattr(self, "_story_workflow_config", None), dict):
            self._story_workflow_config: Dict[str, Any] = {}
        self._dual_view_controller = None
        self._glossary_line_map: Dict[int, int] = {}
        self._selected_glossary_idx: int = 0
        self._filtered_glossary_items: List[Dict[str, str]] = list(NGUI_GLOSSARY_ITEMS)
        self._mtl_drawer_queue: queue.Queue = queue.Queue()
        self._mtl_drawer_poll_id: Optional[str] = None
        self._mtl_single_pending: int = 0
        self._mtl_batch_pending: Dict[int, int] = {}
        self._mtl_drawer_req_seq: int = 0
        self._mtl_drawer_latest_seq: Dict[str, int] = {}
        self._mtl_drawer_cache: "collections.OrderedDict[Tuple[str, str], str]" = collections.OrderedDict()
        self._mtl_drawer_cache_provenance: Dict[Tuple[str, str], Any] = {}
        self._mtl_drawer_mode: str = "dialogue"
        self._mtl_drawer_cards: Dict[str, Dict[str, Any]] = {}
        if not hasattr(self, "_mtl_drawer_enabled_engines") or not isinstance(self._mtl_drawer_enabled_engines, dict):
            self._mtl_drawer_enabled_engines: Dict[str, bool] = {
                eng: (eng in ("XUAT Cache", "Google"))
                for eng in self._MTL_DRAWER_ENGINE_ORDER
            }
        self._mtl_drawer_engine_vars: Dict[str, tk.BooleanVar] = {}
        for eng in self._MTL_DRAWER_ENGINE_ORDER:
            enabled = bool(self._mtl_drawer_enabled_engines.get(eng, eng in ("XUAT Cache", "Google")))
            self._mtl_drawer_enabled_engines[eng] = enabled
            self._mtl_drawer_engine_vars[eng] = tk.BooleanVar(master=self, value=enabled)
        self._mtl_drawer_active_context: Optional[Tuple[str, int, Any, str]] = None
        self._mtl_all_req_seqs: Dict[Tuple[Any, str], int] = {}
        self._mtl_all_results: Dict[Tuple[str, int, Any, str], str] = {}
        self._mtl_all_provenance: Dict[Tuple[str, int, Any, str], Any] = {}
        self._mtl_all_statuses: Dict[Tuple[str, int, Any, str], str] = {}
        self._mtl_all_errors: Dict[Tuple[str, int, Any, str], str] = {}
        self._mtl_all_selected_uid: Any = None
        self._mtl_all_block_ranges: List[Tuple[int, int, Any]] = []
        self._mtl_all_last_ctx: Optional[Tuple[str, int, Any, str]] = None
        self._mtl_all_batch_cancel: Optional[threading.Event] = None
        self._mtl_all_batch_gen: int = 0
        self._mtl_all_executor: Optional[concurrent.futures.ThreadPoolExecutor] = None

        # Native Win32 Drag & Drop references (kept alive to prevent GC)
        self._wndprocs: Dict[int, Tuple[Any, Any]] = {}
        self._drop_hwnd: Any = None
        self._dnd_in_progress: bool = False

        # Debug logging & safety state
        self.var_log_to_file = tk.BooleanVar(master=self, value=bool(dbg_cfg.get("log_to_file", False)))
        self.var_xuat_safety_backup = tk.BooleanVar(master=self, value=bool(self.xuat_safety_backup_enabled))

        # Speaker autocomplete popup state (U-3 / U-4)
        self._speaker_popup: Optional[tk.Toplevel] = None
        self._speaker_listbox: Optional[tk.Listbox] = None
        self._speaker_popup_items: List[Tuple[str, str]] = []
        self._speaker_focus_out_after_id: Optional[str] = None
        self._suppress_speaker_popup: bool = False
        self._speaker_popup_navigated: bool = False
        self._speaker_ac_user_typed: bool = False
        self._speaker_ac_initial_text: str = ""
        self._about_dialog: Optional[tk.Toplevel] = None
        self._support_me_dialog: Optional[tk.Toplevel] = None
        self.var_log_level = tk.StringVar(master=self, value=str(dbg_cfg.get("level", "Info")))
        self.var_console_autoscroll = tk.BooleanVar(master=self, value=True)
        self.var_log_categories: Dict[str, tk.BooleanVar] = {}
        saved_cats = dbg_cfg.get("categories", {}) if isinstance(dbg_cfg.get("categories"), dict) else {}
        for cat in LOG_CATEGORIES:
            enabled = True if cat == ALWAYS_ON_CATEGORY else bool(saved_cats.get(cat, True))
            self.var_log_categories[cat] = tk.BooleanVar(master=self, value=enabled)

        # Background search worker & highlighting state
        self.search_engine = ProjectSearchEngine()
        self.sync_manager = XUnitySyncManager()
        self.search_queue: queue.Queue = queue.Queue(maxsize=2048)
        self._search_cancel_event: threading.Event = threading.Event()
        self.search_cancel_flag: bool = False
        self._is_searching: bool = False
        self._search_poll_job: Optional[str] = None
        self.active_search_results: List[SearchResult] = []
        self.active_search_options: Optional[SearchOptions] = None
        self.search_file_groups: List[Dict[str, Any]] = []
        self._file_group_lookup: Dict[str, Dict[str, Any]] = {}
        self._result_line_map: Dict[int, Tuple[str, Any]] = {}
        self._result_idx_to_line: Dict[int, int] = {}
        self._selected_result_idx: Optional[int] = None
        self._search_highlights_active: bool = True

        # Background MTL worker queue and request sequencing (Rule 15 / BUG-27)
        self._mtl_queue: queue.Queue = queue.Queue()
        self._mtl_request_seq: int = 0
        self._mtl_min_request_seq: int = 0
        self._mtl_pending: int = 0
        self._latest_applied_mtl_seq: Dict[Any, int] = {}
        self._mtl_poll_job: Optional[str] = None
        self._hash_mtl_source = _hash_mtl_source
        self._get_box_uid = _get_box_uid

        # Auto-detect project paths
        self._detect_environment()

        try:
            _rpt(0.55, "Building UI layout…")
            # Build UI
            self.var_show_edit_ribbon = tk.BooleanVar(
                master=self,
                value=getattr(self, "_saved_show_edit_ribbon", True),
            )
            self._apply_styles()
            self._build_menu()
            self._build_search_bar()

            _rpt(0.70, "Initializing editor panels…")
            self._build_main_panels()
            self._build_side_drawer()
            self._build_status_bar()
            self._bind_shortcuts()

            _rpt(0.85, "Applying theme and fonts…")
            # Sync initial widget fonts & colors with saved preferences
            self._apply_theme_and_fonts_live(save=False)
            self._update_empty_state_visibility()

            # Flush config on exit and unhook Win32 WNDPROC cleanly
            self.protocol("WM_DELETE_WINDOW", self._on_app_exit)
            self.bind("<Destroy>", self._on_root_destroy)

            _rpt(0.88, "Enabling drag & drop…")
            # Enable native OS Drag & Drop safely on the outer frame HWND
            self._init_drag_and_drop()

            # Background polling starts on-demand when work is dispatched (BONUS-03)
            self._search_poll_job = None
            self._mtl_poll_job = None

            # Restore saved window geometry and view toggles (Bug #2 / S9c / MAP-042)
            if hasattr(self, "_saved_geometry") and self._saved_geometry:
                try:
                    sw = int(self.winfo_screenwidth() or 1920)
                    sh = int(self.winfo_screenheight() or 1080)
                    safe_geom = sanitize_window_geometry(
                        self._saved_geometry, sw, sh, work_area_fn=self._get_monitor_work_area
                    )
                    if safe_geom:
                        self.geometry(safe_geom)
                except tk.TclError as exc:
                    self.logger.warning("UI / Theme / Config", f"Failed to apply saved window geometry: {exc}")
                except Exception as exc:
                    self.logger.warning("UI / Theme / Config", f"Unexpected error restoring saved window geometry: {exc}")
            if hasattr(self, "_saved_continuous_view") and hasattr(self, "var_continuous_view"):
                if self._saved_continuous_view:
                    self.var_continuous_view.set(True)
                    self._on_toggle_continuous_view()
                else:
                    self.var_continuous_view.set(False)
            if hasattr(self, "_saved_sync_xuat") and hasattr(self, "var_sync_xuat"):
                self.var_sync_xuat.set(self._saved_sync_xuat)

            self.logger.info("UI / Theme / Config", f"Misora initialized. Config path: {CONFIG_PATH}")
        except Exception:
            if self._splash is not None:
                try:
                    self._splash.close()
                except Exception:
                    pass
                self._splash = None
            raise

        self._startup_init_complete = True
        self._ui_ready = True
        splash_owns_reveal = self._splash is not None
        if not splash_owns_reveal:
            _rpt(1.00, "Ready!")
            self._rpt_done = True
            self.deiconify()
        else:
            self._rpt_done = False

        # Defer session file restoration to idle loop so startup stays non-blocking while splash remains open (Q-05 / BUG-35)
        def _deferred_restore() -> None:
            if not self.winfo_exists() or getattr(self, "_destroyed", False):
                self._close_splash_safely()
                return
            try:
                if splash_owns_reveal:
                    _rpt(0.95, "Restoring session files…")
                if restore_session and self.xuat_index is None:
                    self._refresh_xuat_index_async(show_progress=False)
                if initial_path and os.path.exists(initial_path):
                    init_p = Path(initial_path)
                    if init_p.is_dir():
                        try:
                            self._process_opened_folder(init_p, source_label="Initial Path")
                        except Exception as exc:
                            self.logger.error("File I/O", f"Failed opening initial folder '{initial_path}': {exc}")
                    else:
                        try:
                            self.open_file(init_p)
                        except Exception as exc:
                            self.logger.error("File I/O", f"Failed opening initial file '{initial_path}': {exc}")
                    if splash_owns_reveal:
                        _rpt(0.98, "Loading initial workspace…")
                elif restore_session and hasattr(self, "_saved_opened_files") and self._saved_opened_files:
                    restored_paths = [
                        fp for fp in self._saved_opened_files
                        if (isinstance(fp, (str, Path)) and Path(fp).exists())
                    ]
                    total_fp = max(1, len(restored_paths))
                    successfully_restored: List[Path] = []
                    for idx_fp, fp in enumerate(restored_paths, start=1):
                        if not self.winfo_exists() or getattr(self, "_destroyed", False):
                            return
                        try:
                            if self.open_file(fp, refresh_ui=False):
                                successfully_restored.append(Path(fp))
                        except Exception as exc:
                            self.logger.error("File I/O", f"Failed restoring session file '{fp}': {exc}")
                        if splash_owns_reveal:
                            _rpt(0.95 + (0.04 * (idx_fp / total_fp)), f"Restoring file {idx_fp}/{total_fp}…")

                    # Select the saved active tab (or the last successfully restored tab)
                    # with one full UI refresh after all documents have been staged.
                    active_target = None
                    saved_active = getattr(self, "_saved_active_file", None)
                    act_exists = (
                        Path(saved_active).exists()
                        if isinstance(saved_active, (str, Path)) else False
                    )
                    if act_exists:
                        try:
                            if self.open_file(saved_active, refresh_ui=True):
                                active_target = Path(saved_active)
                        except Exception as exc:
                            self.logger.error("File I/O", f"Failed activating session file '{saved_active}': {exc}")
                    if active_target is None and successfully_restored:
                        fallback_active = successfully_restored[-1]
                        try:
                            self.open_file(fallback_active, refresh_ui=True)
                        except Exception as exc:
                            self.logger.error("File I/O", f"Failed activating last restored session file '{fallback_active}': {exc}")
                if hasattr(self, "_start_debug_console"):
                    self._start_debug_console()
                if splash_owns_reveal:
                    _rpt(1.00, "Ready!")
                    self._rpt_done = True
            finally:
                self._close_splash_safely()
                if (
                    splash_owns_reveal
                    and self.winfo_exists()
                    and not getattr(self, "_destroyed", False)
                    and not getattr(self, "_caller_withdrew", False)
                ):
                    self.deiconify()
                self._clamp_window_to_work_area()
                if (
                    getattr(self, "_allow_first_run_wizard", False)
                    and getattr(self, "_first_run_wizard_needed", False)
                    and self.winfo_exists()
                    and not getattr(self, "_destroyed", False)
                ):
                    self.after(50, self._maybe_open_first_run_wizard)

        self.after_idle(_deferred_restore)

    def _close_splash_safely(self) -> None:
        sp = getattr(self, "_splash", None)
        if sp is not None:
            self._splash = None
            try:
                sp.close()
            except Exception:
                pass

    def withdraw(self) -> None:  # type: ignore[override]
        """Track external withdraw() calls after __init__ so _deferred_restore never overrides them."""
        if getattr(self, "_startup_init_complete", False):
            self._caller_withdrew = True
        super().withdraw()

    def deiconify(self) -> None:  # type: ignore[override]
        self._caller_withdrew = False
        super().deiconify()
        self._apply_windows_title_bar_theme(self)

    def _apply_windows_title_bar_theme(self, window: Any = None) -> None:
        """Apply native Windows DWM dark/light title bar to `window` (default: root)."""
        target = self if window is None else window
        try:
            apply_windows_dark_title_bar_to_tk(target, not self._is_light_theme())
        except Exception:
            pass

    def _on_toplevel_map_win_chrome(self, event: Any) -> None:
        """Apply Windows DWM dark/light title bar whenever any child Toplevel maps."""
        if getattr(self, "_destroyed", False):
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        widget = getattr(event, "widget", None)
        if isinstance(widget, tk.Toplevel):
            self._apply_windows_title_bar_theme(widget)

    def _clamp_window_to_work_area(self) -> None:
        """Clamp a revealed normal main window strictly inside its monitor work area (MAP-042)."""
        try:
            if (
                not self.winfo_exists()
                or getattr(self, "_destroyed", False)
                or getattr(self, "_caller_withdrew", False)
            ):
                return
            if self.state() != "normal":
                return
            self.update_idletasks()
            cur_geom = self.geometry()
            parsed = _parse_tk_geometry(cur_geom)
            if parsed is None or parsed[0] <= 1 or parsed[1] <= 1:
                return
            sw = int(self.winfo_screenwidth() or 1920)
            sh = int(self.winfo_screenheight() or 1080)
            safe_geom = sanitize_window_geometry(
                cur_geom, sw, sh, work_area_fn=self._get_monitor_work_area
            )
            if safe_geom and safe_geom != cur_geom:
                self.geometry(safe_geom)
        except Exception as exc:
            try:
                if hasattr(self, "logger") and self.logger:
                    self.logger.warning("UI / Theme / Config", f"Post-reveal geometry clamp skipped: {exc}")
            except Exception:
                pass

    def get_icon(self, name: str, size: Tuple[int, int] = (20, 20), dpi_aware: bool = False) -> Optional[tk.PhotoImage]:
        """Retrieve an illustrated icon PhotoImage bound to this MisoraApp Tk instance."""
        return get_icon(name, size, master=self, dpi_aware=dpi_aware)

    def _is_tk_clipboard_method_patched(self, *names: str) -> bool:
        """Return True when tests/callers monkey-patch any named Tk clipboard method."""
        orig_map = {
            "clipboard_get": _ORIG_TK_CLIPBOARD_GET,
            "clipboard_clear": _ORIG_TK_CLIPBOARD_CLEAR,
            "clipboard_append": _ORIG_TK_CLIPBOARD_APPEND,
        }
        inst_vars = vars(self)
        cls = type(self)
        for name in names:
            if name in inst_vars:
                return True
            if getattr(cls, name, None) is not orig_map.get(name):
                return True
        return False

    def safe_clipboard_get(self) -> str:
        """Read text from OS clipboard eagerly on Windows with Tk retry fallback and LF normalization."""
        if sys.platform == "win32" and not self._is_tk_clipboard_method_patched("clipboard_get"):
            try:
                hwnd = int(self.winfo_id())
            except Exception:
                hwnd = 0
            w32_val = win32_clipboard_get(hwnd=hwnd)
            if w32_val is not None:
                return w32_val
        for _ in range(5):
            try:
                val = self.clipboard_get()
                return val.replace("\r\n", "\n").replace("\r", "\n")
            except tk.TclError:
                time.sleep(0.05)
            except Exception:
                break
        return ""

    def safe_clipboard_set(self, text: str) -> bool:
        """Write text eagerly to OS clipboard on Windows with Tk retry fallback."""
        if sys.platform == "win32" and not self._is_tk_clipboard_method_patched("clipboard_clear", "clipboard_append"):
            try:
                # Drop Tk's local CLIPBOARD ownership synchronously without re-entering update().
                self.tk.call("selection", "clear", "-selection", "CLIPBOARD")
            except tk.TclError:
                pass
            except Exception:
                pass
            try:
                self.update_idletasks()
                hwnd = int(self.winfo_id())
            except Exception:
                hwnd = 0
            if win32_clipboard_set(text, hwnd=hwnd):
                return True
            if getattr(self, "logger", None):
                self.logger.warning("Clipboard", "safe_clipboard_set failed via Win32 CF_UNICODETEXT")
            return False
        last_exc: Optional[BaseException] = None
        for _ in range(5):
            try:
                self.clipboard_clear()
                self.clipboard_append(text)
                self.update_idletasks()
                return True
            except tk.TclError as exc:
                last_exc = exc
                time.sleep(0.05)
            except Exception as exc:
                last_exc = exc
                break
        if getattr(self, "logger", None):
            self.logger.warning("Clipboard", f"safe_clipboard_set failed after retries: {last_exc}")
        return False

    # -------------------------------------------------------------------------
    # Global Exception Hooks & Exit Lifecycle
    # -------------------------------------------------------------------------
    def _install_exception_hooks(self) -> None:
        self._prev_excepthook = sys.excepthook
        app_ref = weakref.ref(self)

        def _sys_excepthook(exc_type, exc_value, exc_tb):
            if issubclass(exc_type, KeyboardInterrupt):
                sys.__excepthook__(exc_type, exc_value, exc_tb)
                return
            app = app_ref()
            if app is not None and hasattr(app, "logger") and app.logger:
                app.logger.exception("Unhandled Python exception:", exc_value)
            else:
                sys.__excepthook__(exc_type, exc_value, exc_tb)

        sys.excepthook = _sys_excepthook
        self._installed_excepthook = _sys_excepthook

    def report_callback_exception(self, exc, val, tb) -> None:  # type: ignore[override]
        self.logger.exception("Unhandled Tkinter callback exception:", val)
        try:
            err_msg = f"Error: {val}"
            self.set_status(err_msg, is_error=True)
            self.show_toast(err_msg, duration_ms=4000, is_accent=False, is_error=True, status_bar=False)
        except Exception:
            pass

    def _on_app_exit(self) -> None:
        """Save configuration cleanly on window close and exit (S3).

        Prompts Save/Discard/Cancel per dirty document.
        Aborts exit if Cancel is chosen or if any save fails.
        """
        if getattr(self, "_exit_in_progress", False):
            return
        self._exit_in_progress = True
        completed_destroy = False
        try:
            if not self._flush_active_widget():
                if getattr(self, "logger", None):
                    self.logger.warning("UI / Theme / Config", "Exit aborted: failed to flush active editor widget.")
                self.set_status("Exit aborted: could not commit active editor widget.", is_error=True)
                return

            dirty_paths = [
                p for p, d in list(self.open_documents.items())
                if (p == self.current_file_path and self.is_dirty) or d.get("dirty")
            ]
            if self.current_file_path and self.is_dirty:
                cur_p = Path(self.current_file_path).resolve()
                if cur_p not in [p.resolve() for p in dirty_paths]:
                    dirty_paths.append(cur_p)

            for p in dirty_paths:
                ans = messagebox.askyesnocancel(
                    "Unsaved Changes",
                    f"'{p.name}' has unsaved changes.\nSave before exiting?",
                    parent=self,
                )
                if ans is None:
                    return
                if ans:
                    if not self._save_document_entry(p):
                        return

            # Sweep pending after jobs first (BUG-32)
            try:
                for job_id in self.tk.call("after", "info"):
                    try:
                        self.after_cancel(job_id)
                    except Exception:
                        pass
            except Exception:
                pass

            ai_panel = getattr(self, "_ai_prompt_panel", None)
            if ai_panel is not None:
                try:
                    ai_panel.flush_edits(save=False)
                except Exception:
                    pass

            self.logger.info("UI / Theme / Config", "Saving configuration on exit...")
            if not self._save_user_prefs(silent=True):
                if getattr(self, "logger", None):
                    self.logger.warning(
                        "UI / Theme / Config",
                        f"Preferences could not be saved on exit ('{CONFIG_PATH}'); continuing exit.",
                    )
                try:
                    if hasattr(self, "winfo_exists") and self.winfo_exists():
                        if hasattr(self, "set_status"):
                            self.set_status("Warning: Failed to save preferences on exit.", is_error=True)
                        elif hasattr(self, "lbl_status") and self.lbl_status is not None and self.lbl_status.winfo_exists():
                            self.lbl_status.config(text="Warning: Failed to save preferences on exit.")
                except tk.TclError:
                    pass
            self._cleanup_drag_and_drop()
            completed_destroy = True
            self.destroy()
        finally:
            if not completed_destroy:
                self._exit_in_progress = False

    _TK_VAR_ATTRS = (
        "var_log_to_file", "var_xuat_safety_backup", "var_log_level",
        "var_console_autoscroll", "var_continuous_view", "var_preview_compiled",
        "var_show_edit_ribbon", "var_show_ngui_ribbon", "var_show_left_panel", "var_show_line_numbers",
        "var_show_column_ruler", "var_case", "var_regex", "var_ignore_ws",
        "var_inc_bundles", "var_inc_text", "folder_path_var",
        "var_dialogue_box_sel",
        "var_glossary_filter", "var_sync_xuat", "var_mtl_all_engine",
        "var_box0_title", "var_box0_subtitle", "var_select_box_mode",
        "search_var", "replace_var", "scope_var", "speaker_var",
    )

    def _teardown_app_resources(self) -> None:
        """Idempotent teardown of Tk resources, workers, child dialogs, and hooks (MAP-007/008/009)."""
        if getattr(self, "_teardown_done", False):
            return
        self._teardown_done = True
        self._destroyed = True
        if vars(self).get("_subtitle_workspace") is not None:
            with suppress(Exception):
                self._subtitle_workspace.destroy()
        modal = getattr(self, "_options_modal", None)
        if modal is not None:
            try:
                modal.close(from_app=True)
            except Exception:
                pass
            self._options_modal = None
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None:
            try:
                dual.destroy()
            except Exception:
                pass
            self._dual_view_controller = None
        ai_panel = getattr(self, "_ai_prompt_panel", None)
        if ai_panel is not None:
            try:
                ai_panel.destroy()
            except Exception:
                pass
            self._ai_prompt_panel = None

        if hasattr(self, "_shutdown_debug_console"):
            try:
                self._shutdown_debug_console()
            except Exception:
                pass

        if hasattr(self, "_close_splash_safely"):
            try:
                self._close_splash_safely()
            except Exception:
                pass

        # Restore sys.excepthook only if still pointing to our installed hook (MAP-008)
        prev = getattr(self, "_prev_excepthook", None)
        installed = getattr(self, "_installed_excepthook", None)
        if prev is not None and installed is not None and sys.excepthook is installed:
            sys.excepthook = prev

        # Signal worker cancellations
        self.search_cancel_flag = True
        if hasattr(self, "_search_cancel_event") and self._search_cancel_event is not None:
            try:
                self._search_cancel_event.set()
            except Exception:
                pass
        if hasattr(self, "_cancel_mtl_box_requests"):
            try:
                self._cancel_mtl_box_requests()
            except Exception:
                pass
        if hasattr(self, "_cancel_mtl_all_batch"):
            try:
                self._cancel_mtl_all_batch()
            except Exception:
                pass
        runtime = vars(self).get("_mtl_plugin_runtime") if hasattr(self, "__dict__") else None
        if runtime is not None:
            try:
                runtime.shutdown()
            except Exception:
                pass
        # Tear down render-only MeCab transform trace, RubyCanvasView, and runtime (DEC-26)
        mecab_trace_id = vars(self).get("_mecab_transform_trace_id") if hasattr(self, "__dict__") else None
        raw_transform_var = vars(self).get("var_raw_text_transform") if hasattr(self, "__dict__") else None
        if mecab_trace_id is not None and raw_transform_var is not None:
            try:
                raw_transform_var.trace_remove("write", mecab_trace_id)
            except Exception:
                pass
        if hasattr(self, "_mecab_transform_trace_id"):
            self._mecab_transform_trace_id = None
        raw_ruby = vars(self).get("raw_text_ruby_view") if hasattr(self, "__dict__") else None
        if raw_ruby is not None:
            try:
                raw_ruby.destroy()
            except Exception:
                pass
            self.raw_text_ruby_view = None
        mecab_rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
        if mecab_rt is not None:
            try:
                mecab_rt.shutdown()
            except Exception:
                pass
            self._mecab_runtime = None
        glossary_store = vars(self).get("_glossary_store") if hasattr(self, "__dict__") else None
        if glossary_store is not None:
            try:
                glossary_store.clear_all()
            except Exception:
                pass

        # Sweep all pending Tk after jobs first (BUG-32)
        try:
            for job_id in self.tk.call("after", "info"):
                try:
                    self.after_cancel(job_id)
                except Exception:
                    pass
        except Exception:
            pass

        for job_attr in (
            "_search_poll_job",
            "_mtl_poll_job",
            "_mtl_drawer_poll_id",
            "_mecab_poll_job",
            "_xuat_index_poll_id",
            "_xuat_view_poll",
            "_toast_after_id",
            "_status_after_id",
            "_speaker_focus_out_after_id",
            "_cont_resize_job",
            "_pixel_ruler_redraw_job",
            "_eyedropper_after_id",
            "_dnd_after_job",
        ):
            if hasattr(self, job_attr):
                job_id = getattr(self, job_attr)
                if job_id:
                    try:
                        self.after_cancel(job_id)
                    except Exception:
                        pass
                    setattr(self, job_attr, None)

        # Cancel & bounded-join XUAT index worker (queue-only, deadlock-free)
        if hasattr(self, "_xuat_index_callbacks"):
            with suppress(Exception):
                self._xuat_index_callbacks.clear()
            cancelled = vars(self).pop("_xuat_on_superseded", None)
            if cancelled:
                with suppress(Exception):
                    cancelled()
        if hasattr(self, "_xuat_index_cancel") and self._xuat_index_cancel is not None:
            try:
                self._xuat_index_cancel.set()
            except Exception:
                pass
            self._xuat_index_cancel = None
        if hasattr(self, "_xuat_index_thread") and self._xuat_index_thread is not None:
            try:
                if self._xuat_index_thread.is_alive():
                    self._xuat_index_thread.join(timeout=1.0)
            except Exception:
                pass
            self._xuat_index_thread = None

        if hasattr(self, "_progress_mgr") and self._progress_mgr is not None:
            try:
                self._progress_mgr.shutdown()
            except Exception:
                pass

        if hasattr(self, "_close_speaker_autocomplete"):
            try:
                self._close_speaker_autocomplete()
            except Exception:
                pass

        if hasattr(self, "_toast_queue"):
            with suppress(Exception):
                self._toast_queue.clear()
        if hasattr(self, "_toast_widget") and self._toast_widget:
            try:
                self._toast_widget.destroy()
            except Exception:
                pass
            self._toast_widget = None
        self._toast_active = False

        # Non-interactive child Toplevel sweep (MAP-009)
        import inspect
        _tk_or_img_types: Tuple[type, ...] = (
            (tk.Variable, tk.Image, tkfont.Font, ImageTk.PhotoImage)
            if ImageTk is not None
            else (tk.Variable, tk.Image, tkfont.Font)
        )
        try:
            for child in list(self.winfo_children()):
                if isinstance(child, tk.Toplevel):
                    try:
                        if hasattr(child, "_on_close"):
                            sig = inspect.signature(child._on_close)
                            if "interactive" in sig.parameters:
                                child._on_close(interactive=False)
                            else:
                                child._on_close()
                        elif hasattr(child, "close"):
                            child.close()
                        else:
                            safe_grab_release(child)
                            if child.winfo_exists():
                                child.destroy()
                        for c_attr, c_val in list(child.__dict__.items()):
                            if isinstance(c_val, _tk_or_img_types):
                                setattr(child, c_attr, None)
                    except tk.TclError:
                        pass
                    except Exception:
                        pass
        except Exception:
            pass

        for dlg_attr in (
            "_xuat_cleanup_dialog",
            "_xuat_cleanup_settings_dialog",
            "_import_xuat_dialog",
            "_about_dialog",
            "_translator_dialog",
            "_color_picker_win",
            "_support_me_dialog",
        ):
            if hasattr(self, dlg_attr):
                with suppress(Exception):
                    setattr(self, dlg_attr, None)

        # Detach Tk Variable, Tk Image, and PIL ImageTk.PhotoImage references on self before super().destroy() (MAP-007)
        for attr in self._TK_VAR_ATTRS:
            if hasattr(self, attr):
                with suppress(Exception):
                    setattr(self, attr, None)
        for container in ("var_log_categories", "_mtl_drawer_engine_vars"):
            c = getattr(self, container, None)
            if isinstance(c, dict):
                with suppress(Exception):
                    c.clear()
        for attr, val in list(self.__dict__.items()):
            if isinstance(val, _tk_or_img_types):
                with suppress(Exception):
                    setattr(self, attr, None)

        with suppress(Exception):
            self._cleanup_drag_and_drop()

    def _on_root_destroy(self, event: tk.Event) -> None:
        if event.widget is self:
            self._teardown_app_resources()

    def destroy(self) -> None:
        _dead_widgets: List[Any] = []
        try:
            try:
                with suppress(Exception):
                    self._teardown_app_resources()

                # Dispose each environment independently before releasing Tk.
                for entry in list(getattr(self, "open_documents", {}).values()):
                    with suppress(Exception):
                        if isinstance(entry, dict) and entry.get("env"):
                            dispose_unity_env(entry["env"])
                if getattr(self, "current_unity_env", None):
                    with suppress(Exception):
                        dispose_unity_env(self.current_unity_env)
                    self.current_unity_env = None
                with suppress(Exception):
                    prune_icon_cache(self)
                with suppress(Exception):
                    prune_preview_cache(self)
                for attr in ("_all_script_render_images", "_dialogue_preview_images"):
                    with suppress(Exception):
                        getattr(self, attr).clear()
                with suppress(Exception):
                    self._clear_card_registry()
                with suppress(Exception):
                    self._as_card_pool.clear()
                self._as_box0_card = None
                with suppress(Exception):
                    self._qe_seg_widgets.clear()
                self._qe_session = None
                if getattr(self, "font_manager", None):
                    with suppress(Exception):
                        self.font_manager.dispose()

                # Collect descendant widget refs before super().destroy() clears children dicts
                _w_stack = list(getattr(self, "children", {}).values())
                while _w_stack:
                    _w = _w_stack.pop()
                    _dead_widgets.append(_w)
                    _ch = getattr(_w, "children", None)
                    if isinstance(_ch, dict) and _ch:
                        _w_stack.extend(_ch.values())

                # Collect detached Tk variables/images/fonts on the live Tcl main thread before super().destroy()
                gc.collect()
            finally:
                with suppress(tk.TclError):
                    super().destroy()
        finally:
            # Break remaining widget/helper cycles so self.app = None frees _tkinter.tkapp synchronously on main thread
            self._progress_mgr = None
            if hasattr(self, "_all_menus") and isinstance(self._all_menus, list):
                self._all_menus.clear()
            for _w in _dead_widgets:
                _ch = getattr(_w, "children", None)
                if isinstance(_ch, dict):
                    _ch.clear()
                _tip = getattr(_w, "_tooltip", None)
                if _tip is not None:
                    try:
                        _tip.cancel_timer()
                        _tip.hide_tip()
                    except Exception:
                        pass
                    _tip.widget = None
                    _tip._label = None
                    _tip.tip_window = None
                    try:
                        _w._tooltip = None
                    except Exception:
                        pass
                if hasattr(_w, "_pa01_icon_ref"):
                    try:
                        _w._pa01_icon_ref = None
                    except Exception:
                        pass
                if hasattr(_w, "master"):
                    _w.master = None
                if hasattr(_w, "_tclCommands"):
                    _w._tclCommands = None
                if hasattr(_w, "tk"):
                    _w.tk = None
            _dead_widgets.clear()
            if hasattr(self, "children") and isinstance(self.children, dict):
                self.children.clear()
            for attr, val in list(self.__dict__.items()):
                if val is not self and (
                    isinstance(val, tk.Misc)
                    or type(val).__name__ in ("_ProgressTaskManager", "_ReplaceRowProxy", "ToolTip", "DebugConsoleController", "AIPromptPanel")
                ):
                    setattr(self, attr, None)
            gc.collect()
            # Terminate background logger last inside safe try/except (BUG-32)
            if hasattr(self, "logger") and self.logger:
                try:
                    self.logger.close()
                except Exception:
                    pass

    # -------------------------------------------------------------------------
    # Persistent Preferences & Contrast-Safe Theme Helpers (#2 & #13)
    # -------------------------------------------------------------------------
    def _cleanup_config_tmp_file(self, tmp_path: Path) -> bool:
        """Remove an orphaned config .tmp file safely, clearing read-only bits on Windows (STAB-EXTRA-02)."""
        try:
            if not tmp_path.exists():
                return True
        except OSError as exc:
            if getattr(self, "logger", None):
                self.logger.warning("UI / Theme / Config", f"Could not stat config temp file '{tmp_path}': {exc}")
            return False
        try:
            tmp_path.unlink(missing_ok=True)
            return True
        except PermissionError as first_err:
            try:
                os.chmod(tmp_path, 0o666)
                tmp_path.unlink(missing_ok=True)
                return True
            except Exception as exc:
                if getattr(self, "logger", None):
                    self.logger.warning(
                        "UI / Theme / Config",
                        f"Failed removing orphan config temp file '{tmp_path}': {exc or first_err}",
                    )
                return False
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.warning("UI / Theme / Config", f"Failed removing orphan config temp file '{tmp_path}': {exc}")
            return False

    def _load_user_prefs(self) -> Dict[str, Any]:
        """Load saved font, theme & debug settings from misora_config.json."""
        orphan_tmp = CONFIG_PATH.with_suffix(".json.tmp")
        try:
            if orphan_tmp.exists():
                if self._cleanup_config_tmp_file(orphan_tmp) and getattr(self, "logger", None):
                    self.logger.info("UI / Theme / Config", f"Removed orphaned config temp file '{orphan_tmp}'")
        except OSError:
            pass
        merged_theme = dict(DEFAULT_PREFS["theme"])
        merged_debug: Dict[str, Any] = {
            "log_to_file": False,
            "level": "Info",
            "categories": {cat: True for cat in LOG_CATEGORIES},
        }
        prefs: Dict[str, Any] = {
            "dialogue_font_family": DEFAULT_PREFS["dialogue_font_family"],
            "dialogue_font_size": DEFAULT_PREFS["dialogue_font_size"],
            "raw_font_size": DEFAULT_PREFS["raw_font_size"],
            "ui_font_size": DEFAULT_PREFS["ui_font_size"],
            "theme": merged_theme,
            "debug": merged_debug,
        }
        config_existed = CONFIG_PATH.is_file()
        loaded_raw: Dict[str, Any] = {}
        if config_existed:
            try:
                raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    loaded_raw = raw
                    self._setup_wizard_completed = raw.get("setup_wizard_completed") is True
                    if isinstance(raw.get("dialogue_font_family"), str) and raw["dialogue_font_family"].strip():
                        raw_fam = raw["dialogue_font_family"].strip()
                        if hasattr(self, "font_manager"):
                            migrated_fam, was_migrated = self.font_manager.migrate_legacy_font(raw_fam)
                            prefs["dialogue_font_family"] = migrated_fam
                            if was_migrated:
                                self._font_migration_notice = (
                                    f"Migrated legacy font '{raw_fam}' to '{migrated_fam}'."
                                )
                                self.logger.info("UI / Theme / Config", self._font_migration_notice)
                        else:
                            prefs["dialogue_font_family"] = raw_fam
                    for k, lo, hi in (
                        ("dialogue_font_size", 8, 28),
                        ("raw_font_size", 7, 22),
                        ("ui_font_size", 8, 16),
                    ):
                        val = raw.get(k)
                        if isinstance(val, int) and not isinstance(val, bool) and lo <= val <= hi:
                            prefs[k] = val
                    self.adv_command_editing = raw.get("adv_command_editing") is True
                    saved_theme = raw.get("theme")
                    if isinstance(saved_theme, dict):
                        for tk_key in merged_theme:
                            hv = saved_theme.get(tk_key)
                            if isinstance(hv, str) and HEX_COLOR_RE.match(hv.strip()):
                                merged_theme[tk_key] = hv.strip().lower()
                    saved_dbg = raw.get("debug")
                    if isinstance(saved_dbg, dict):
                        # Legacy console_visible key is tolerated and silently ignored (RM-01)
                        if isinstance(saved_dbg.get("log_to_file"), bool):
                            merged_debug["log_to_file"] = saved_dbg["log_to_file"]
                        if saved_dbg.get("level") in LOG_LEVELS:
                            merged_debug["level"] = saved_dbg["level"]
                        scats = saved_dbg.get("categories")
                        if isinstance(scats, dict):
                            for cat in LOG_CATEGORIES:
                                if cat == ALWAYS_ON_CATEGORY:
                                    merged_debug["categories"][cat] = True
                                elif isinstance(scats.get(cat), bool):
                                    merged_debug["categories"][cat] = scats[cat]
                self.logger.debug("UI / Theme / Config", f"Loaded config from {CONFIG_PATH}")
                # Load Step 3-4 path/dock config (additive; no version bump needed)
                def _load_path(key: str) -> Optional[Path]:
                    v = raw.get(key)
                    return Path(v) if isinstance(v, str) and v else None
                self.backup_folder = _load_path("backup_folder")
                self.project_folder = _load_path("project_folder") or _load_path("bepinex_project_folder")
                self.bepinex_project_folder = self.project_folder
                self.datamine_exe = _load_path("datamine_exe")
                self.external_editor_path = _load_path("external_editor_path")
                self.notepadpp_path = _load_path("notepadpp_path")
                self.last_opened_dir = _load_path("last_opened_dir")
                self.last_project_dir = _load_path("last_project_dir")
                self.inject_destination_dir = _load_path("inject_destination_dir")
                raw_inject_mode = raw.get("inject_mode")
                if isinstance(raw_inject_mode, str) and raw_inject_mode in ("destination", "in_place"):
                    self.inject_mode = raw_inject_mode
                self.selected_search_folder = _load_path("selected_search_folder")
                if isinstance(raw.get("saved_opened_files"), list):
                    self._saved_opened_files = [Path(p) for p in raw["saved_opened_files"] if isinstance(p, str) and p and Path(p).exists()]
                else:
                    self._saved_opened_files = []
                self._saved_active_file = _load_path("saved_active_file")
                if isinstance(raw.get("recent_files"), list):
                    self.recent_files = [Path(p) for p in raw["recent_files"] if isinstance(p, str) and p and Path(p).exists()]
                else:
                    self.recent_files = []
                if isinstance(raw.get("left_dock_tab"), str):
                    self._left_dock_tab = raw["left_dock_tab"]
                if isinstance(raw.get("left_dock_width"), int):
                    self._left_dock_width = max(140, min(600, raw["left_dock_width"]))
                self._subtitle_tip_hidden = raw.get("subtitle_tip_hidden") is True
                if isinstance(raw.get("datamine_confirm_skip"), bool):
                    self._datamine_confirm_skip = raw["datamine_confirm_skip"]
                if isinstance(raw.get("show_line_numbers"), bool):
                    self.show_line_numbers = raw["show_line_numbers"]
                if isinstance(raw.get("show_column_ruler"), bool):
                    self.show_column_ruler = raw["show_column_ruler"]
                if isinstance(raw.get("mtl"), dict):
                    mtl_raw = dict(raw["mtl"])
                    raw_local_url = mtl_raw.get("local_mtl_url")
                    if isinstance(raw_local_url, str) and raw_local_url.strip():
                        migrated_url = self._migrate_legacy_localhost_url(raw_local_url.strip())
                        if migrated_url != raw_local_url:
                            mtl_raw["local_mtl_url"] = migrated_url
                            mtl_raw["local_mtl_trusted"] = False
                            mtl_raw["local_mtl_trusted_url"] = ""
                            self.logger.info(
                                "MTL",
                                f"Migrated legacy local_mtl_url '{raw_local_url}' to '{migrated_url}' (S1 consent reset).",
                            )
                    self.mtl_config = MTLConfig.from_dict(mtl_raw)
                    _rt = vars(self).get("_mtl_plugin_runtime") if hasattr(self, "__dict__") else None
                    if _rt is not None:
                        _rt.sync_from_config(self.mtl_config)
                self.mecab_config = MecabConfig.from_dict(raw.get("mecab"))
                self.glossary_config = GlossaryConfig.from_dict(raw.get("glossary"))
                workflow = raw.get("story_workflow")
                self._story_workflow_config = dict(workflow) if isinstance(workflow, dict) else {}
                _mecab_rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
                if _mecab_rt is not None:
                    _mecab_rt.sync_from_config(self.mecab_config)
                self._ai_prompt_presets = load_ai_prompt_presets(
                    raw,
                    legacy_mtl=raw.get("mtl") if isinstance(raw.get("mtl"), dict) else None,
                    default_llm_prompt=DEFAULT_LLM_PROMPT,
                )
                self._ai_quick_launch_urls = load_quick_launch_urls(raw)
                if isinstance(raw.get("dnd_batch_threshold"), int):
                    self.dnd_batch_threshold = max(0, raw["dnd_batch_threshold"])
                if isinstance(raw.get("dnd_size_threshold_mb"), (int, float)):
                    self.dnd_size_threshold_mb = max(0.0, float(raw["dnd_size_threshold_mb"]))
                if isinstance(raw.get("dnd_filter_binary"), bool):
                    self.dnd_filter_binary = raw["dnd_filter_binary"]
                if isinstance(raw.get("window_geometry"), str) and raw["window_geometry"].strip():
                    self._saved_geometry = raw["window_geometry"].strip()
                if isinstance(raw.get("continuous_view"), bool):
                    self._saved_continuous_view = raw["continuous_view"]
                if isinstance(raw.get("sync_xuat"), bool):
                    self._saved_sync_xuat = raw["sync_xuat"]
                if isinstance(raw.get("show_edit_ribbon"), bool):
                    self._saved_show_edit_ribbon = raw["show_edit_ribbon"]
                if isinstance(raw.get("show_ngui_ribbon"), bool):
                    self._saved_show_ngui_ribbon = raw["show_ngui_ribbon"]
                if isinstance(raw.get("mtl_drawer_enabled_engines"), dict):
                    defaults = {
                        eng: (eng in ("XUAT Cache", "Google"))
                        for eng in self._MTL_DRAWER_ENGINE_ORDER
                    }
                    for eng_name in defaults:
                        val = raw["mtl_drawer_enabled_engines"].get(eng_name)
                        if isinstance(val, bool):
                            defaults[eng_name] = val
                    self._mtl_drawer_enabled_engines = defaults
                sources = raw.get("xuat_cache_enabled")
                if isinstance(sources, dict):
                    for key in self.xuat_cache_enabled:
                        if isinstance(sources.get(key), bool):
                            self.xuat_cache_enabled[key] = sources[key]
                raw_xc = raw.get("xuat_cleanup")
                if isinstance(raw_xc, dict):
                    if isinstance(raw_xc.get("safety_backup_enabled"), bool):
                        self.xuat_safety_backup_enabled = raw_xc["safety_backup_enabled"]
                    arch_dir_str = raw_xc.get("archive_dir")
                    if isinstance(arch_dir_str, str) and arch_dir_str.strip():
                        self.xuat_archive_dir = Path(arch_dir_str.strip())
                    arch_ext_str = raw_xc.get("archive_ext")
                    if isinstance(arch_ext_str, str) and arch_ext_str.strip():
                        ext_clean = arch_ext_str.strip()
                        self.xuat_archive_ext = ext_clean if ext_clean.startswith(".") else "." + ext_clean
                    arch_strat = raw_xc.get("archive_strategy")
                    if isinstance(arch_strat, str) and arch_strat in VALID_ARCHIVE_STRATEGIES:
                        self.xuat_archive_strategy = arch_strat
            except Exception as exc:
                self.logger.warning("UI / Theme / Config", f"Failed to parse {CONFIG_PATH}: {exc}")
                try:
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    bak_path = CONFIG_PATH.parent / f"misora_config.bak_{ts}.json"
                    shutil.copy2(CONFIG_PATH, bak_path)
                    self.logger.info("UI / Theme / Config", f"Preserved corrupt config as {bak_path}")
                except Exception as bak_err:
                    self.logger.error("UI / Theme / Config", f"Failed to preserve corrupt config: {bak_err}")
        self._loaded_raw_config = dict(loaded_raw)
        self._first_run_wizard_needed = should_run_first_run_wizard(
            loaded_raw, config_existed=config_existed
        )
        return prefs

    @staticmethod
    def _migrate_legacy_localhost_url(raw_url: str) -> str:
        """Perform one-time persisted localhost -> 127.0.0.1 migration without touching MTLConfig.from_dict."""
        try:
            parsed = urllib.parse.urlsplit(raw_url)
        except Exception:
            return raw_url
        host = (parsed.hostname or "").lower()
        if host != "localhost":
            return raw_url
        scheme = (parsed.scheme or "").lower()
        if scheme not in {"http", "https"}:
            return raw_url
        netloc = "127.0.0.1"
        try:
            port = parsed.port
        except ValueError:
            return raw_url
        if port is not None:
            netloc = f"127.0.0.1:{port}"
        if parsed.username is not None or parsed.password is not None:
            return raw_url
        return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))

    def _cancel_mtl_box_requests(self) -> None:
        """Cancel in-flight single-box F8 and Dialogue drawer translation events."""
        self_vars = vars(self) if hasattr(self, "__dict__") else {}
        ev = self_vars.get("_mtl_box_cancel_event")
        if ev is not None:
            try:
                ev.set()
            except Exception:
                pass
            self._mtl_box_cancel_event = None
        for ev_map_attr in ("_mtl_drawer_cancel_events", "_mtl_all_box_cancel_events"):
            ev_map = self_vars.get(ev_map_attr)
            if isinstance(ev_map, dict):
                for item_ev in list(ev_map.values()):
                    try:
                        item_ev.set()
                    except Exception:
                        pass
                ev_map.clear()

    def _schedule_mecab_poll(self) -> None:
        """Arm the single on-demand MeCab completion poll chain only while work is pending."""
        if getattr(self, "_destroyed", False):
            return
        if getattr(self, "_mecab_poll_job", None) is not None:
            return
        rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
        if rt is None or not rt.has_pending_work():
            return
        try:
            if hasattr(self, "winfo_exists") and self.winfo_exists():
                self._mecab_poll_job = self.after(15, self._poll_mecab_queue)
        except Exception:
            self._mecab_poll_job = None

    def _poll_mecab_queue(self) -> None:
        """Drain completed render-only MeCab callbacks on the Tk UI thread."""
        self._mecab_poll_job = None
        if getattr(self, "_destroyed", False):
            return
        rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
        if rt is None:
            return
        for callback, result in rt.drain_completed():
            err = getattr(result, "error", None)
            if err:
                err_str = str(err)
                if err_str != getattr(self, "_mecab_last_surfaced_error", None):
                    self._mecab_last_surfaced_error = err_str
                    if callable(getattr(self, "show_toast", None)):
                        try:
                            self.show_toast(f"MeCab: {err_str}", is_error=True)
                        except Exception:
                            pass
                    if callable(getattr(self, "set_status", None)):
                        try:
                            self.set_status(f"MeCab: {err_str}", is_error=True)
                        except Exception:
                            pass
            else:
                self._mecab_last_surfaced_error = None
            try:
                callback(result)
            except Exception as exc:
                if vars(self).get("logger"):
                    self.logger.warning("MeCab", f"Render callback failed: {exc}")
        if rt.has_pending_work():
            self._schedule_mecab_poll()

    def _on_mecab_config_committed(self) -> None:
        """Sync runtime and refresh all render-only MeCab surfaces after a committed config save."""
        self._mecab_last_surfaced_error = None
        rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
        if rt is not None:
            rt.sync_from_config(self.mecab_config)
        refresh_raw = getattr(self, "_refresh_raw_text_panel", None)
        if callable(refresh_raw):
            try:
                refresh_raw()
            except Exception:
                pass
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None and not getattr(dual, "destroyed", False):
            all_script = bool(getattr(getattr(self, "var_continuous_view", None), "get", lambda: False)())
            if getattr(dual, "active", False) and all_script and hasattr(dual, "_sync_pool_cards"):
                try:
                    dual._sync_pool_cards()
                except Exception:
                    pass

    def _save_user_prefs(
        self,
        silent: bool = False,
        *,
        mtl_config_override: Optional[MTLConfig] = None,
        mecab_config_override: Optional[MecabConfig] = None,
        glossary_config_override: Optional[GlossaryConfig] = None,
        adv_command_editing_override: Optional[bool] = None,
        story_workflow_updates: Optional[Mapping[str, Any]] = None,
    ) -> bool:
        """Atomically persist current font, theme, path & MTL preferences to misora_config.json."""
        tmp_path: Optional[Path] = None
        try:
            permission = adv_command_editing_override
            if permission is None:
                permission = vars(self).get("adv_command_editing") is True
            if type(permission) is not bool:
                return False
            dbg_snapshot = self.logger.get_config_snapshot()
            self.prefs["debug"] = dbg_snapshot

            # The CLI owns this section and may have saved settings since the editor opened.
            workflow = dict(getattr(self, "_story_workflow_config", {}) or {})
            if CONFIG_PATH.is_file():
                try:
                    current = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
                    if isinstance(current, dict) and isinstance(current.get("story_workflow"), dict):
                        workflow = dict(current["story_workflow"])
                except (OSError, UnicodeError, json.JSONDecodeError):
                    pass
            if story_workflow_updates is not None:
                workflow = normalize_workflow_config(workflow)
                for wf_key, wf_val in story_workflow_updates.items():
                    if wf_val is None or not str(wf_val).strip():
                        workflow.pop(wf_key, None)
                    else:
                        workflow[wf_key] = str(wf_val).strip()
            payload = {
                "config_version": 4,
                "adv_command_editing": permission,
                "setup_wizard_completed": bool(getattr(self, "_setup_wizard_completed", False)),
                "dialogue_font_family": str(self.prefs["dialogue_font_family"]),
                "dialogue_font_size": int(self.prefs["dialogue_font_size"]),
                "raw_font_size": int(self.prefs["raw_font_size"]),
                "ui_font_size": int(self.prefs["ui_font_size"]),
                "theme": dict(self.theme),
                "debug": dbg_snapshot,
                # Path & dock state
                "backup_folder": str(self.backup_folder) if self.backup_folder else "",
                "project_folder": str(self.project_folder) if getattr(self, "project_folder", None) else (str(self.bepinex_project_folder) if getattr(self, "bepinex_project_folder", None) else ""),
                "bepinex_project_folder": str(self.bepinex_project_folder) if getattr(self, "bepinex_project_folder", None) else (str(self.project_folder) if getattr(self, "project_folder", None) else ""),
                "datamine_exe": str(self.datamine_exe) if self.datamine_exe else "",
                "external_editor_path": str(self.external_editor_path) if self.external_editor_path else "",
                "notepadpp_path": str(self.notepadpp_path) if self.notepadpp_path else "",
                "last_opened_dir": str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) else "",
                "last_project_dir": str(self.last_project_dir) if getattr(self, "last_project_dir", None) else "",
                "inject_destination_dir": str(self.inject_destination_dir) if getattr(self, "inject_destination_dir", None) else "",
                "inject_mode": (
                    getattr(self, "inject_mode", "destination")
                    if getattr(self, "inject_mode", "destination") in ("destination", "in_place")
                    else "destination"
                ),
                "selected_search_folder": str(self.selected_search_folder) if getattr(self, "selected_search_folder", None) else "",
                "saved_opened_files": [str(p) for p in getattr(self, "open_documents", {}).keys() if p.exists()],
                "saved_active_file": str(self.current_file_path) if getattr(self, "current_file_path", None) and self.current_file_path.exists() else "",
                "recent_files": [str(p) for p in getattr(self, "recent_files", [])[:15] if isinstance(p, Path) and p.exists()],
                "left_dock_tab": self._left_dock_tab if hasattr(self, "_left_dock_tab") else "search",
                "left_dock_width": self._left_dock_width if hasattr(self, "_left_dock_width") else 340,
                "subtitle_tip_hidden": vars(self).get("_subtitle_tip_hidden", False),
                "datamine_confirm_skip": self._datamine_confirm_skip if hasattr(self, "_datamine_confirm_skip") else False,
                # Line numbers & rulers
                "show_line_numbers": bool(self.var_show_line_numbers.get()) if hasattr(self, "var_show_line_numbers") else self.show_line_numbers,
                "show_column_ruler": bool(self.var_show_column_ruler.get()) if hasattr(self, "var_show_column_ruler") else self.show_column_ruler,
                # MTL translation configuration (Rule 17: DPAPI encrypted secrets on disk)
                "mtl": (
                    mtl_config_override.to_dict(secure=True)
                    if mtl_config_override is not None
                    else (self.mtl_config.to_dict(secure=True) if hasattr(self, "mtl_config") else {})
                ),
                # Render-only MeCab furigana configuration (DEC-26; strictly isolated from "mtl")
                "mecab": (
                    mecab_config_override.to_dict()
                    if mecab_config_override is not None
                    else (self.mecab_config.to_dict() if hasattr(self, "mecab_config") else MecabConfig().to_dict())
                ),
                # Canonical Glossary v4 configuration (strictly separate from MTL/MeCab/AI presets)
                "glossary": (
                    glossary_config_override.to_dict()
                    if glossary_config_override is not None
                    else MisoraApp._get_glossary_config(self).to_dict()
                ),
                "story_workflow": workflow,
                # PA-03 AI Prompt presets & Quick Launch URLs (strictly separate from MTLConfig.llm_system_prompt)
                "ai_prompt_presets": copy.deepcopy(getattr(self, "_ai_prompt_presets", default_preset_store())),
                "ai_quick_launch_urls": dict(getattr(self, "_ai_quick_launch_urls", DEFAULT_QUICK_LAUNCH_TARGETS)),
                # Drag & Drop safety configuration
                "dnd_batch_threshold": getattr(self, "dnd_batch_threshold", 10),
                "dnd_size_threshold_mb": getattr(self, "dnd_size_threshold_mb", 25.0),
                "dnd_filter_binary": getattr(self, "dnd_filter_binary", True),
                # Window geometry & view toggles (Bug #2 / MAP-042)
                "window_geometry": _resolve_persistable_window_geometry(self),
                "continuous_view": bool(self.var_continuous_view.get()) if hasattr(self, "var_continuous_view") else False,
                "sync_xuat": bool(self.var_sync_xuat.get()) if hasattr(self, "var_sync_xuat") else True,
                "show_edit_ribbon": bool(self.var_show_edit_ribbon.get()) if hasattr(self, "var_show_edit_ribbon") else getattr(self, "_saved_show_edit_ribbon", True),
                "show_ngui_ribbon": bool(self.var_show_ngui_ribbon.get()) if hasattr(self, "var_show_ngui_ribbon") else getattr(self, "_saved_show_ngui_ribbon", False),
                "xuat_cache_enabled": dict(getattr(self, "xuat_cache_enabled", {}) or {}),
                "mtl_drawer_enabled_engines": dict(getattr(self, "_mtl_drawer_enabled_engines", {})),
                "xuat_cleanup": {
                    "safety_backup_enabled": bool(
                        self.var_xuat_safety_backup.get()
                        if hasattr(self, "var_xuat_safety_backup")
                        else getattr(self, "xuat_safety_backup_enabled", True)
                    ),
                    "archive_dir": str(self.xuat_archive_dir) if getattr(self, "xuat_archive_dir", None) else "",
                    "archive_ext": str(getattr(self, "xuat_archive_ext", DEFAULT_ARCHIVE_EXT) or DEFAULT_ARCHIVE_EXT),
                    "archive_strategy": (
                        self.xuat_archive_strategy
                        if getattr(self, "xuat_archive_strategy", "combined") in VALID_ARCHIVE_STRATEGIES
                        else "combined"
                    ),
                },
            }
            # In-memory serialization before file write ensures DPAPISecurityError never truncates config (BUG-33)
            encoded_payload = json.dumps(payload, indent=2, ensure_ascii=False)
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = CONFIG_PATH.with_suffix(".json.tmp")
            self._cleanup_config_tmp_file(tmp_path)
            tmp_path.write_text(encoded_payload, encoding="utf-8")
            os.replace(tmp_path, CONFIG_PATH)
            self._story_workflow_config = dict(workflow)
            if not silent:
                self.logger.debug("UI / Theme / Config", f"Saved config to {CONFIG_PATH}")
            return True
        except DPAPISecurityError as sec_err:
            self.logger.error("UI / Theme / Config", f"DPAPI security failure: {sec_err}. Preferences save aborted to prevent secret leakage.")
            if not silent:
                try:
                    if hasattr(self, "winfo_exists") and self.winfo_exists():
                        self.show_toast("Security Error: Failed to encrypt credentials. Save aborted.", is_error=True)
                except (tk.TclError, Exception):
                    pass
            return False
        except Exception as e:
            self.logger.error("UI / Theme / Config", f"Failed to save config '{CONFIG_PATH}': {e}")
            if not silent:
                try:
                    if hasattr(self, "winfo_exists") and self.winfo_exists():
                        self.show_toast(f"Failed to save preferences: {e}", is_error=True)
                except (tk.TclError, Exception):
                    pass
            return False
        finally:
            if tmp_path is not None:
                self._cleanup_config_tmp_file(tmp_path)

    # -------------------------------------------------------------------------
    # First-Run Setup Wizard & Unified CDN Folder (WISH-04)
    # -------------------------------------------------------------------------
    def get_cdn_folder(self) -> Optional[Path]:
        """Return story_workflow.cdn_root, reading fresh disk config when available."""
        workflow = getattr(self, "_story_workflow_config", None)
        raw_cdn = workflow.get("cdn_root") if isinstance(workflow, dict) else ""
        if CONFIG_PATH.is_file():
            try:
                disk = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
                if isinstance(disk, dict) and isinstance(disk.get("story_workflow"), dict):
                    self._story_workflow_config = dict(disk["story_workflow"])
                    raw_cdn = disk["story_workflow"].get("cdn_root", "")
            except (OSError, UnicodeError, json.JSONDecodeError):
                pass
        if isinstance(raw_cdn, str) and raw_cdn.strip():
            return Path(raw_cdn.strip())
        return None

    def set_cdn_folder(self, folder: Optional[Union[str, Path]]) -> Tuple[bool, str]:
        """Validate and atomically merge story_workflow.cdn_root into misora_config.json."""
        res = validate_cdn_folder(folder)
        if not res.ok:
            return False, res.error
        val = str(res.path) if res.path is not None else None
        ok = self._save_user_prefs(silent=True, story_workflow_updates={"cdn_root": val})
        if not ok:
            return False, "Failed to save CDN folder to misora_config.json."
        return True, res.status or "CDN folder cleared."

    def _maybe_open_first_run_wizard(self) -> bool:
        """Open the First-Run Setup Wizard safely once startup reveal finishes."""
        if (
            not getattr(self, "_allow_first_run_wizard", False)
            or not getattr(self, "_first_run_wizard_needed", False)
            or getattr(self, "_destroyed", False)
            or getattr(self, "_caller_withdrew", False)
            or getattr(self, "_test_bypass_dialogs", False)
        ):
            return False
        if not self.winfo_exists():
            return False
        try:
            if self.grab_current() is not None:
                return False
        except Exception:
            pass
        self._first_run_wizard_needed = False
        self.on_open_setup_wizard(first_run=True, from_options=False)
        return True

    def on_open_setup_wizard(
        self,
        *,
        first_run: bool = False,
        from_options: bool = False,
    ) -> Optional[SetupWizardResult]:
        """Display the 2-step Setup Wizard and apply the returned SetupWizardResult."""
        if getattr(self, "_destroyed", False) or not self.winfo_exists():
            return None
        raw_cfg = dict(getattr(self, "_loaded_raw_config", {}) or {})
        if first_run:
            raw_game = raw_cfg.get("project_folder") or raw_cfg.get("bepinex_project_folder")
            init_game = Path(raw_game) if isinstance(raw_game, str) and raw_game.strip() else None
        else:
            init_game = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
        init_cdn = self.get_cdn_folder()
        gloss_cfg = self._get_glossary_config()

        dlg = FirstRunSetupWizard(
            self,
            initial_game_folder=init_game,
            initial_cdn_folder=init_cdn,
            initial_glossary_dir=gloss_cfg.glossary_dir,
            initial_glossary_enabled=gloss_cfg.enabled,
            repo_root=SCRIPT_DIR,
            raw_config=raw_cfg,
            first_run=first_run,
        )
        self.wait_window(dlg)
        res = getattr(dlg, "result", None)
        self._apply_setup_wizard_result(res, from_options=from_options)
        return res

    def _apply_setup_wizard_result(
        self,
        res: Optional[SetupWizardResult],
        *,
        from_options: bool = False,
    ) -> bool:
        """Persist core folder selections returned by FirstRunSetupWizard."""
        self._setup_wizard_completed = True
        self._first_run_wizard_needed = False
        if res is None or res.action == "skip":
            self._save_user_prefs(silent=True)
            return False

        if res.game_folder is not None:
            self._set_project_folder(res.game_folder)
        else:
            self.project_folder = None
            self.bepinex_project_folder = None
            self.xuat_search_roots = []
            if getattr(self, "_ui_ready", False) and hasattr(self, "_refresh_xuat_index_async"):
                self._refresh_xuat_index_async(show_progress=False)

        gloss_dir = str(res.glossary_dir or "").strip()
        gloss_cand = GlossaryConfig(
            enabled=bool(res.glossary_enabled and gloss_dir),
            glossary_dir=gloss_dir,
        )
        if gloss_cand != self._get_glossary_config():
            self._commit_glossary_config(gloss_cand, parent=self)

        cdn_val = str(res.cdn_folder) if res.cdn_folder is not None else None
        ok = self._save_user_prefs(
            silent=True,
            story_workflow_updates={"cdn_root": cdn_val},
        )
        self._loaded_raw_config["setup_wizard_completed"] = True
        self._loaded_raw_config["project_folder"] = str(res.game_folder) if res.game_folder else ""

        modal = getattr(self, "_options_modal", None)
        if modal is not None and getattr(modal, "window", None) is not None:
            try:
                if modal.window.winfo_exists():
                    for sync_name in ("_sync_cdn_folder_row", "_sync_inject_dest_row", "refresh_glossary_status"):
                        fn = getattr(modal, sync_name, None)
                        if callable(fn):
                            fn()
            except Exception:
                pass

        if ok and hasattr(self, "show_toast"):
            self.show_toast("Setup complete — core folders saved.")
        if res.action == "more_settings" and not from_options and hasattr(self, "_open_options_dialog"):
            self._open_options_dialog("appearance")
        return ok

    def _detect_active_preset_name(self) -> str:
        """Return matching preset name if current theme equals a preset, else 'Custom'."""
        for name, preset in THEME_PRESETS.items():
            if all(self.theme.get(k, "").lower() == v.lower() for k, v in preset.items()):
                return name
        return "Custom"

    @staticmethod
    def _is_dark_color(hex_color: str) -> bool:
        """Return True if a #RRGGBB color has low WCAG relative luminance."""
        return wcag_relative_luminance(hex_color) < 0.179

    def _is_light_theme(self) -> bool:
        """Return True if current active theme panel background is light."""
        return not self._is_dark_color(self.theme.get("bg_panel", "#ffffff"))

    @staticmethod
    def _shift_hex(hex_color: str, delta: int) -> str:
        """Lighten or darken a #RRGGBB color by `delta` per channel."""
        if not HEX_COLOR_RE.match(hex_color):
            return hex_color
        r = max(0, min(255, int(hex_color[1:3], 16) + delta))
        g = max(0, min(255, int(hex_color[3:5], 16) + delta))
        b = max(0, min(255, int(hex_color[5:7], 16) + delta))
        return f"#{r:02x}{g:02x}{b:02x}"

    def _tag_role(self, widget: tk.Widget, role: str) -> tk.Widget:
        """Attach a semantic theme role to a Tk widget for live re-theming."""
        setattr(widget, "_misora_role", role)
        return widget

    @property
    def dialogue_font_family(self) -> str:
        """Resolved active Tk font family backed by self.prefs."""
        return self._resolve_active_dialogue_font_parts()[0]

    @dialogue_font_family.setter
    def dialogue_font_family(self, value: str) -> None:
        val = str(value).strip() or PRESET_GLOBAL
        self.prefs["dialogue_font_family"] = val

    @property
    def dialogue_font_size(self) -> int:
        """Active dialogue font size (pt) backed by self.prefs."""
        return int(self.prefs.get("dialogue_font_size", 11))

    @dialogue_font_size.setter
    def dialogue_font_size(self, value: int) -> None:
        sz = max(8, min(28, int(value)))
        self.prefs["dialogue_font_size"] = sz

    def _get_available_font_families(self) -> Tuple[str, ...]:
        try:
            return tuple(tkfont.families(root=self))
        except Exception:
            return ()

    def _resolve_active_dialogue_font_parts(self) -> Tuple[str, Optional[str]]:
        sel = self.prefs.get("dialogue_font_family", PRESET_GLOBAL)
        if hasattr(self, "font_manager"):
            return self.font_manager.resolve_font_parts(sel, available_families=self._get_available_font_families())
        return (str(sel or "Segoe UI"), None)

    def _get_dialogue_font_tuple(self, size: Optional[int] = None, *styles: str) -> Tuple[Any, ...]:
        fam, weight = self._resolve_active_dialogue_font_parts()
        sz = int(size if size is not None else self.dialogue_font_size)
        style_list: List[str] = []
        if weight and weight not in styles:
            style_list.append(weight)
        for st in styles:
            if st and st not in style_list:
                style_list.append(st)
        if style_list:
            return (fam, sz, *style_list)
        return (fam, sz)

    def _apply_theme_and_fonts_live(self, save: bool = True) -> None:
        """Re-apply current theme colors (with WCAG contrast) and font sizes across all active widgets."""
        THEME.update(self.theme)
        self._apply_styles()

        t = self.theme
        d_fam = self.dialogue_font_family
        d_sz = self.dialogue_font_size
        d_font_tuple = self._get_dialogue_font_tuple(d_sz)
        r_sz = int(self.prefs["raw_font_size"])
        u_sz = int(self.prefs["ui_font_size"])

        accent_fg = best_contrast_fg(t["misora_pink"])
        panel_fg = _ensure_wcag_fg(t["fg_text"], t["bg_panel"], "#14141a", "#ffffff", min_ratio=4.5)
        editor_fg = _ensure_wcag_fg(t["fg_text"], t["bg_editor"], "#14141a", "#ffffff", min_ratio=4.5)
        hl_fg = _ensure_wcag_fg(t["fg_text"], t["highlight_bg"], "#14141a", "#ffffff", min_ratio=4.5)

        self.configure(bg=t["bg_dark"])

        for menu_obj in getattr(self, "_all_menus", []):
            try:
                menu_obj.configure(
                    bg=t["bg_panel"],
                    fg=panel_fg,
                    activebackground=t["misora_pink"],
                    activeforeground=accent_fg,
                )
            except Exception:
                pass

        def walk(w: tk.Widget) -> None:
            role = getattr(w, "_misora_role", None)
            try:
                if role == "dark":
                    w.configure(bg=t["bg_dark"])
                elif role in ("panel", "actions_toolbar"):
                    w.configure(bg=t["bg_panel"])
                elif role == "ribbon":
                    w.configure(bg=t["bg_editor"], highlightbackground=t["border"])
                elif role == "box_cluster":
                    box_pal = get_pa01_box_cluster_palette(t, self._is_light_theme())
                    w.configure(bg=box_pal["cluster_bg"], highlightbackground=box_pal["cluster_border"])
                elif role == "panel_box":
                    w.configure(bg=t["bg_panel"], highlightbackground=t["border"])
                elif role == "editor_box":
                    w.configure(bg=t["bg_editor"])
                elif role == "sash":
                    w.configure(bg=t["border"])
                elif role == "label_panel":
                    w.configure(bg=t["bg_panel"], fg=panel_fg, font=("Segoe UI", u_sz))
                elif role == "label_muted":
                    w.configure(bg=t["bg_panel"], fg=t["fg_muted"], font=("Segoe UI", max(8, u_sz - 1)))
                elif role == "label_ribbon":
                    w.configure(bg=t["bg_editor"], fg=t["fg_muted"], font=("Segoe UI", max(8, u_sz - 1), "bold"))
                elif role == "label_accent":
                    w.configure(bg=t["bg_panel"], fg=t["misora_pink"], font=("Segoe UI", u_sz, "bold"))
                elif role == "label_replace":
                    w.configure(bg=t["bg_panel"], fg=contrast_safe_accent_fg(t["accent_blue"], t["bg_panel"]),
                                font=("Segoe UI", u_sz, "bold"))
                elif role == "label_voice":
                    w.configure(bg=t["bg_panel"], fg=t["accent_blue"], font=("Segoe UI", max(8, u_sz - 1)))
                elif role == "label_sep":
                    w.configure(bg=t["bg_panel"], fg=t["border"])
                elif role == "label_ribbon_sep":
                    w.configure(bg=t["bg_editor"], fg=t["border"])
                elif role == "ribbon_primary_btn":
                    w.configure(
                        bg=t["misora_pink"],
                        fg=accent_fg,
                        activebackground=t["misora_pink_hover"],
                        activeforeground=accent_fg,
                    )
                elif role == "ribbon_btn":
                    dark_p = self._is_dark_color(t["bg_panel"])
                    r_btn_bg = self._shift_hex(t["bg_panel"], 10 if dark_p else -8)
                    r_btn_h = self._shift_hex(t["bg_panel"], 22 if dark_p else -16)
                    r_btn_fg = _ensure_wcag_fg(t["fg_text"], r_btn_bg, "#14141a", "#ffffff", min_ratio=4.5)
                    w.configure(
                        bg=r_btn_bg,
                        fg=r_btn_fg,
                        activebackground=r_btn_h,
                        activeforeground=r_btn_fg,
                    )
                elif role == "ribbon_box_btn":
                    box_pal = get_pa01_box_cluster_palette(t, self._is_light_theme())
                    if w is vars(self).get("btn_box_insert"):
                        w.configure(disabledforeground=_wcag_muted_fg(
                            t["fg_muted"], box_pal["btn_bg"], box_pal["btn_fg"]
                        ))
                    w.configure(
                        bg=box_pal["btn_bg"],
                        fg=box_pal["btn_fg"],
                        activebackground=box_pal["btn_hover"],
                        activeforeground=box_pal["btn_fg"],
                    )
                elif role in ("ribbon_undo_btn", "ribbon_redo_btn"):
                    dark_p = self._is_dark_color(t["bg_panel"])
                    r_btn_bg = self._shift_hex(t["bg_panel"], 10 if dark_p else -8)
                    r_btn_h = self._shift_hex(t["bg_panel"], 22 if dark_p else -16)
                    grn = t.get("accent_green", "#2e7d32")
                    w.configure(
                        bg=r_btn_bg,
                        fg=grn,
                        activebackground=r_btn_h,
                        activeforeground=grn,
                    )
                elif role == "check_panel":
                    panel_dis_fg = _wcag_muted_fg(t["fg_muted"], t["bg_panel"], panel_fg)
                    panel_chk_fg = _ensure_wcag_fg(panel_fg, t["bg_dark"], "#14141a", "#ffffff")
                    w.configure(
                        bg=t["bg_panel"],
                        fg=panel_chk_fg,
                        selectcolor=t["bg_dark"],
                        activebackground=t["bg_panel"],
                        activeforeground=panel_chk_fg,
                        disabledforeground=panel_dis_fg,
                        font=("Segoe UI", u_sz),
                    )
                elif role == "check_accent":
                    panel_dis_fg = _wcag_muted_fg(t["fg_muted"], t["bg_panel"], panel_fg)
                    panel_chk_fg = _ensure_wcag_fg(panel_fg, t["bg_dark"], "#14141a", "#ffffff")
                    accent_chk_fg = _ensure_wcag_fg(t["misora_pink"], t["bg_panel"], "#14141a", "#ffffff")
                    w.configure(
                        bg=t["bg_panel"],
                        fg=panel_chk_fg,
                        selectcolor=t["bg_dark"],
                        activebackground=t["bg_panel"],
                        activeforeground=accent_chk_fg,
                        disabledforeground=panel_dis_fg,
                        font=("Segoe UI", max(8, u_sz - 1), "bold"),
                    )
                elif role == "check_ribbon":
                    editor_dis_fg = _wcag_muted_fg(t["fg_muted"], t["bg_editor"], editor_fg)
                    editor_chk_fg = _ensure_wcag_fg(editor_fg, t["bg_panel"], "#14141a", "#ffffff")
                    ribbon_act_fg = _ensure_wcag_fg(t["misora_pink"], t["bg_editor"], "#14141a", "#ffffff")
                    w.configure(
                        bg=t["bg_editor"],
                        fg=editor_chk_fg,
                        selectcolor=t["bg_panel"],
                        activebackground=t["bg_editor"],
                        activeforeground=ribbon_act_fg,
                        disabledforeground=editor_dis_fg,
                        font=("Segoe UI", max(8, u_sz - 1), "bold"),
                    )
                elif role == "entry_editor":
                    w.configure(
                        bg=t["bg_editor"],
                        fg=editor_fg,
                        insertbackground=t["misora_pink"],
                        highlightbackground=t["border"],
                        highlightcolor=t["misora_pink"],
                    )
                elif role == "entry_speaker":
                    w.configure(
                        bg=t["bg_editor"],
                        fg=editor_fg,
                        insertbackground=t["misora_pink"],
                        selectbackground=t["highlight_bg"],
                        selectforeground=hl_fg,
                        font=(d_fam, max(9, d_sz - 1), "bold"),
                    )
            except Exception:
                pass

            for child in w.winfo_children():
                walk(child)

        walk(self)
        self._apply_windows_title_bar_theme(self)

        # Also re-theme any currently-open child (and nested) Toplevel windows
        def _walk_toplevels(parent_win: tk.Misc) -> None:
            for child_win in parent_win.winfo_children():
                if isinstance(child_win, tk.Toplevel) and child_win.winfo_exists():
                    try:
                        child_win.configure(bg=t["bg_panel"])
                    except Exception:
                        pass
                    walk(child_win)
                    self._apply_windows_title_bar_theme(child_win)
                    _walk_toplevels(child_win)

        _walk_toplevels(self)

        self.txt_results.configure(
            bg=t["bg_editor"],
            fg=editor_fg,
            font=("Segoe UI", u_sz),
        )
        self.txt_results.tag_configure("file_header", font=("Segoe UI", u_sz, "bold"), foreground=t["misora_pink"])
        self.txt_results.tag_configure(
            "box_badge", font=("Consolas", max(8, u_sz - 1), "bold"),
            foreground=contrast_safe_accent_fg(t["accent_blue"], t["bg_editor"]),
        )
        self.txt_results.tag_configure("speaker_tag", font=("Segoe UI", u_sz, "bold"), foreground=editor_fg)
        self.txt_results.tag_configure("selected_row", background=t["highlight_bg"], foreground=hl_fg)
        self.txt_results.tag_configure(
            "match_hl",
            background=t["misora_pink"],
            foreground=accent_fg,
            font=("Segoe UI", u_sz, "bold"),
        )

        if hasattr(self, "txt_opened_files"):
            self.txt_opened_files.configure(
                bg=t["bg_editor"],
                fg=editor_fg,
                font=("Segoe UI", u_sz),
            )
            self.txt_opened_files.tag_configure("file_active", font=("Segoe UI", u_sz, "bold"), foreground=t["misora_pink"], background=t["highlight_bg"])
            self.txt_opened_files.tag_configure("file_dirty", font=("Segoe UI", u_sz, "bold"), foreground=t["accent_yellow"])
            self.txt_opened_files.tag_configure("file_normal", font=("Segoe UI", u_sz), foreground=editor_fg)
            self.txt_opened_files.tag_configure("file_dim", font=("Segoe UI", max(8, u_sz - 1)), foreground=t["fg_muted"])

        gutter_bg = "#e8e8e8" if self._is_light_theme() else "#2d2d30"
        gutter_fg = "#707070" if self._is_light_theme() else "#858585"
        if hasattr(self, "gutter_clean"):
            self.gutter_clean.configure(
                bg=gutter_bg,
                fg=gutter_fg,
                font=d_font_tuple,
                pady=8,
                spacing1=3,
                spacing3=3,
            )
            self._apply_gutter_overflow_tag(self.gutter_clean)
        if hasattr(self, "gutter_cont"):
            self.gutter_cont.configure(bg=gutter_bg, fg=gutter_fg)
        if hasattr(self, "ruler_clean"):
            self.ruler_clean.configure(bg=gutter_bg)
        if hasattr(self, "ruler_cont"):
            self.ruler_cont.configure(bg=gutter_bg)

        self.txt_dialogue.configure(
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            selectbackground=t["highlight_bg"],
            selectforeground=hl_fg,
            highlightthickness=0,
            bd=1,
            relief="solid",
        )
        self._configure_editor_rich_tags(self.txt_dialogue, d_fam, d_sz)
        self._apply_overflow_highlights(self.txt_dialogue)
        self._redraw_pixel_rulers()
        self._schedule_pixel_ruler_redraw()
        self._update_char_overflow_indicator()

        self.txt_continuous.configure(
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            selectbackground=t["highlight_bg"],
            selectforeground=hl_fg,
            highlightthickness=0,
            bd=1,
            relief="solid",
        )
        if hasattr(self, "cont_canvas") and self.cont_canvas.winfo_exists():
            self.cont_canvas.configure(bg=t["bg_panel"])
        if hasattr(self, "txt_all_script"):
            self.txt_all_script.configure(
                font=d_font_tuple,
                bg=t["bg_panel"],
                fg=editor_fg,
                selectbackground=t["highlight_bg"],
                selectforeground=hl_fg,
            )
            self._configure_editor_rich_tags(self.txt_all_script, d_fam, d_sz)
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get() and self.current_doc:
            self._render_continuous_view()
        elif hasattr(self, "_compute_as_card_metrics"):
            self._compute_as_card_metrics()
        if (
            getattr(self, "var_preview_compiled", None)
            and self.var_preview_compiled.get()
            and not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
            and not getattr(self, "is_box0_active", False)
            and self.current_doc
            and self.current_doc.boxes
            and 0 <= self.current_box_idx < len(self.current_doc.boxes)
        ):
            cur_box = self.current_doc.boxes[self.current_box_idx]
            self._render_dialogue_preview_frame(cur_box.speaker, cur_box.clean_text)
        if hasattr(self, "_update_bottom_tab_styles"):
            self._update_bottom_tab_styles()
        if hasattr(self, "qe_body_wrap") and self.qe_body_wrap.winfo_exists():
            self.qe_body_wrap.configure(bg=t["bg_panel"])
        if hasattr(self, "lbl_qe_segs_badge") and self.lbl_qe_segs_badge.winfo_exists():
            self.lbl_qe_segs_badge.configure(
                font=("Segoe UI", max(8, u_sz - 1), "bold"),
                fg=t["fg_muted"],
                bg=t["bg_panel"],
            )
        if hasattr(self, "lbl_qe_placeholder") and self.lbl_qe_placeholder.winfo_exists():
            self.lbl_qe_placeholder.configure(
                font=("Segoe UI", u_sz),
                fg=t["fg_muted"],
                bg=t["bg_panel"],
            )
        if hasattr(self, "txt_quick_edit") and self.txt_quick_edit.winfo_exists():
            self.txt_quick_edit.configure(
                font=d_font_tuple,
                bg=t["bg_editor"],
                fg=editor_fg,
                insertbackground=t["misora_pink"],
                selectbackground=t["highlight_bg"],
                selectforeground=hl_fg,
            )
        if hasattr(self, "_qe_seg_widgets"):
            for qw in self._qe_seg_widgets:
                try:
                    if qw is not getattr(self, "txt_quick_edit", None) and qw.winfo_exists():
                        qw.configure(
                            font=d_font_tuple,
                            bg=t["bg_editor"],
                            fg=editor_fg,
                            insertbackground=t["misora_pink"],
                            selectbackground=t["highlight_bg"],
                            selectforeground=hl_fg,
                        )
                except Exception:
                    pass
        if hasattr(self, "txt_box0_summary"):
            self.txt_box0_summary.configure(
                font=d_font_tuple,
                bg=t["bg_editor"],
                fg=editor_fg,
                insertbackground=t["misora_pink"],
                selectbackground=t["highlight_bg"],
                selectforeground=hl_fg,
                highlightthickness=0,
                bd=1,
                relief="solid",
            )
            self._configure_editor_rich_tags(self.txt_box0_summary, d_fam, d_sz)
        if hasattr(self, "entry_box0_title"):
            self.entry_box0_title.configure(
                font=d_font_tuple,
                bg=t["bg_editor"],
                fg=editor_fg,
                insertbackground=t["misora_pink"],
            )
        if hasattr(self, "entry_box0_subtitle"):
            self.entry_box0_subtitle.configure(
                font=d_font_tuple,
                bg=t["bg_editor"],
                fg=editor_fg,
                insertbackground=t["misora_pink"],
            )

        if hasattr(self, "txt_raw"):
            self.txt_raw.configure(
                highlightthickness=0,
                bd=1,
                relief="solid",
            )
        self.txt_continuous.tag_configure("cont_divider", foreground=t["misora_pink"], font=("Consolas", max(8, d_sz - 1), "bold"), spacing1=4, spacing3=2)
        self.txt_continuous.tag_configure("cont_badge", foreground=t["misora_pink"], font=("Consolas", max(8, d_sz - 2), "bold"))
        self.txt_continuous.tag_configure("cont_speaker", foreground=editor_fg, font=(d_fam, max(9, d_sz - 1), "bold"))
        self.txt_continuous.tag_configure("cont_narrator", foreground=t["fg_muted"], font=(d_fam, max(8, d_sz - 2), "italic"))
        self.txt_continuous.tag_configure("cont_voice", foreground=t["accent_blue"], font=("Segoe UI", max(8, d_sz - 3)))
        self.txt_continuous.tag_configure("cont_active_header", background=t["highlight_bg"])
        self.txt_continuous.tag_configure("cont_body", foreground=editor_fg, font=(d_fam, d_sz))
        self._configure_editor_rich_tags(self.txt_continuous, d_fam, d_sz)

        raw_bg = self._shift_hex(t["bg_editor"], -6)
        self.txt_raw.configure(
            font=("Consolas", r_sz),
            bg=raw_bg,
            fg=t["fg_muted"],
            insertbackground=t["misora_pink"],
        )

        if hasattr(self, "txt_console"):
            self._apply_console_theme()

        if hasattr(self, "txt_glossary"):
            self.txt_glossary.configure(bg=t["bg_editor"], fg=editor_fg, font=("Segoe UI", u_sz))
            self.txt_glossary.tag_configure("gl_tag", font=("Consolas", u_sz, "bold"), foreground=t["misora_pink"])
            self.txt_glossary.tag_configure("gl_title", font=("Segoe UI", u_sz, "bold"), foreground=editor_fg)
            self.txt_glossary.tag_configure(
                "gl_syntax", font=("Consolas", max(8, u_sz - 1)),
                foreground=contrast_safe_accent_fg(t["accent_blue"], t["bg_editor"]),
            )
            self.txt_glossary.tag_configure("gl_desc", font=("Segoe UI", max(8, u_sz - 1)), foreground=t["fg_muted"])
            self.txt_glossary.tag_configure("gl_selected", background=t["highlight_bg"], foreground=hl_fg)
            self._render_glossary_list()

        if hasattr(self, "_apply_mtl_all_script_theme_tags"):
            self._apply_mtl_all_script_theme_tags()

        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None:
            dual.apply_theme()

        ai_panel = getattr(self, "_ai_prompt_panel", None)
        if ai_panel is not None:
            ai_panel.apply_theme()

        refresh_pa01_theme_icons(self)
        if vars(self).get("_subtitle_workspace"):
            self._subtitle_workspace.apply_theme()
        sync_pa01_nav_capsule(self)

        if not vars(self).get("subtitle_session") and self.var_preview_compiled.get():
            self._update_views()
        else:
            self._highlight_ngui_tags()
            self._auto_resize_dialogue_box()

        if save:
            self._save_user_prefs()

    def _apply_theme_preset(self, preset_name: str) -> None:
        """Apply a named theme preset (or current custom colors) live across the app."""
        if preset_name == "Custom":
            self._apply_theme_and_fonts_live(save=True)
            self.lbl_status.config(text="Applied custom theme colors.")
            self.logger.info("UI / Theme / Config", "Applied custom theme colors.")
            return
        preset = THEME_PRESETS.get(preset_name)
        if not preset:
            return
        self.theme.update(preset)
        self._apply_theme_and_fonts_live(save=True)
        self.lbl_status.config(text=f"Applied theme preset: {preset_name}")
        self.logger.info("UI / Theme / Config", f"Applied theme preset '{preset_name}'")






    def _sweep_cstyle_tags(self, widget: Optional[tk.Text]) -> None:
        """Delete all cached compiled NGUI style tags (`cstyle_*`) from `widget` (GEM-E03)."""
        if not widget or not widget.winfo_exists():
            return
        for tag_name in list(widget.tag_names()):
            if tag_name.startswith("cstyle_"):
                widget.tag_delete(tag_name)

    def _configure_editor_rich_tags(self, widget: tk.Text, d_fam: str, d_sz: int) -> None:
        """Configure syntax highlight & compiled NGUI preview tags on a dialogue text widget."""
        t = self.theme
        hl_fg = best_contrast_fg(t["highlight_bg"], t["misora_pink"], "#ffffff")
        widget.tag_configure(
            "secret_whitespace",
            background="",
        )
        widget.tag_configure(
            "ngui_tag",
            foreground=t["accent_yellow"],
            font=("Consolas", max(8, d_sz - 1)),
        )
        widget.tag_configure(
            "compiled_ruby",
            foreground=hl_fg,
            background=t["highlight_bg"],
            font=(d_fam, max(7, d_sz - 3), "bold"),
            offset=5,
        )
        widget.tag_configure(
            "compiled_player",
            foreground=best_contrast_fg(t["highlight_bg"], t["accent_blue"], "#ffffff"),
            background=t["highlight_bg"],
            font=(d_fam, d_sz, "bold"),
        )
        tier_pal = get_tier_palette(self._is_light_theme())
        t2_pal = tier_pal[2]
        t5_pal = tier_pal[5]
        widget.tag_configure(
            "line_overflow",
            background=t5_pal["hl_bg"],
            foreground=t5_pal["hl_fg"],
            underline=True,
        )
        widget.tag_configure(
            "line_overflow_tier2",
            background=t2_pal["hl_bg"],
            foreground=t2_pal["hl_fg"],
            underline=True,
        )
        sh = get_search_hit_palette(t)
        widget.tag_configure(
            "search_hit",
            background=sh["bg"],
            foreground=sh["fg"],
            underline=True,
        )
        self._sweep_cstyle_tags(widget)
        if widget is getattr(self, "txt_dialogue", None):
            widget.tag_configure("line_overflow", underline="")
            widget.tag_configure("line_overflow_tier2", underline="")
            widget.tag_configure("line_overflow_vertical", underline=True)
            backgrounds = (t["bg_editor"], t2_pal["hl_bg"], t5_pal["hl_bg"])
            candidates = (t["accent_yellow"], t2_pal["hl_fg"], "#000000", "#ffffff")
            for color in candidates:
                if all(wcag_contrast_ratio(bg, color) >= 4.5 for bg in backgrounds):
                    widget.tag_configure("ngui_tag", foreground=color)
                    break
            self._raise_dialogue_tags(widget)
            return
        widget.tag_raise("line_overflow")
        widget.tag_raise("line_overflow_tier2")
        widget.tag_raise("ngui_tag")
        widget.tag_raise("search_hit")
        try:
            widget.tag_raise("sel")
        except tk.TclError:
            pass

    # -------------------------------------------------------------------------
    # Native Windows Drag & Drop — Crash-Safe Single-HWND Subclassing (#1)
    # -------------------------------------------------------------------------
    def on_force_open_file(self) -> None:
        """Prompt user to open ANY file (bypassing format/extension guards) as raw/plain text."""
        p = filedialog.askopenfilename(
            title="Force Open Any File (Raw / Plain Text)",
            filetypes=[("All Files (*.*)", "*.*")],
            initialdir=str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) else None,
        )
        if p:
            self.open_file(Path(p))

    def _process_opened_folder(self, folder: Path, source_label: str = "Folder") -> None:
        """Handle opening a folder with consistent multi-file prompt, batch safety, and scope assignment."""
        folder = Path(folder).resolve()
        try:
            story_files = (
                sorted(folder.glob("*.unity3d")) +
                sorted(folder.glob("*.asset")) +
                sorted(folder.glob("*.txt"))
            )
        except (OSError, PermissionError) as scan_err:
            self.logger.error(source_label, f"Error scanning folder '{folder}': {scan_err}")
            messagebox.showerror("Folder Access Error", f"Could not access folder '{folder.name}':\n{scan_err}", parent=self)
            return

        if not story_files:
            if source_label == "Drag & Drop":
                self.lbl_status.config(
                    text=f"Dropped folder '{folder.name}' contains no story files (.unity3d/.asset/.txt). Scope unchanged."
                )
                self.show_toast(f"No story files in: {folder.name}")
                messagebox.showwarning(
                    "No Story Files Found",
                    f"Folder '{folder.name}' contains no Princess Connect story files (.unity3d, .asset, .txt).\n\n"
                    f"Search and project scopes were left completely unchanged.",
                    parent=self
                )
                return

            ans = True
            if source_label not in ("Test", "unittest"):
                ans = messagebox.askyesno(
                    "Set Search Scope",
                    f"No story files (.unity3d, .asset, .txt) were found in '{folder.name}'.\n\n"
                    f"Do you want to set your search scope to this folder anyway?",
                    parent=self,
                    default=messagebox.NO
                )
            if ans:
                self.selected_search_folder = folder
                self.last_opened_dir = folder
                self.folder_path_var.set(str(folder))
                self.scope_var.set("folder")
                self._sync_scope_widgets()
                self._save_user_prefs(silent=True)
                self.lbl_status.config(text=f"Search scope set to folder: '{folder.name}' (no story files found to open)")
                self.show_toast(f"Search folder set to: {folder.name}")
            return

        self.last_opened_dir = folder
        if len(story_files) == 1:
            try:
                self.open_file(story_files[0])
                self.scope_var.set("current")
                self._sync_scope_widgets()
                self._save_user_prefs(silent=True)
                self.lbl_status.config(
                    text=f"Opened \"{story_files[0].name}\" from folder. Search scope set to Current File(s)."
                )
            except Exception as exc:  # noqa: BLE001
                self.logger.error(source_label, f"Could not open {story_files[0].name}: {exc}")
        else:
            ans = messagebox.askyesnocancel(
                "Open Folder Story Files",
                f"Found {len(story_files)} story file(s) in folder '{folder.name}'.\n\n"
                f"  Yes    – Open all {len(story_files)} files as editor tabs\n"
                f"  No     – Set search scope to this folder only (open nothing)\n"
                f"  Cancel – Abort: do nothing, keep current state",
                default=messagebox.YES,
            )
            if ans is True:
                if self._check_batch_safety(story_files):
                    opened = 0
                    for sf in story_files:
                        try:
                            self.open_file(sf)
                            opened += 1
                        except Exception as exc:  # noqa: BLE001
                            self.logger.error(source_label, f"Could not open {sf.name}: {exc}")
                    # When all files are opened into tabs, switch scope to Current File(s)
                    self.scope_var.set("current")
                    self._sync_scope_widgets()
                    self._save_user_prefs(silent=True)
                    self.lbl_status.config(
                        text=f"Opened {opened} file(s) into tabs. Search scope set to Current File(s)."
                    )
                else:
                    self.lbl_status.config(text=f"{source_label} cancelled by user.")
            elif ans is False:
                # "No" = Set search scope to this folder only (open nothing)
                self.selected_search_folder = folder
                self.folder_path_var.set(str(folder))
                self.scope_var.set("folder")
                self._sync_scope_widgets()
                self._save_user_prefs(silent=True)
                self.lbl_status.config(
                    text=f"Search scope set to folder: '{folder.name}' ({len(story_files)} story file(s) found). No files opened."
                )
                self.show_toast(f"Search folder set to: {folder.name}")
            else:
                # "Cancel" = Abort: do nothing, touch nothing!
                self.lbl_status.config(text=f"{source_label} cancelled. No changes made.")

    # -------------------------------------------------------------------------
    # Environment & WCAG Contrast-Safe ttk Styling (#13, #4, #7)
    # -------------------------------------------------------------------------
    def _set_project_folder(self, folder: Union[str, Path]) -> None:
        """Central setter for project_folder; replaces XUAT search roots cleanly (Rule 1)."""
        p = Path(folder)
        self.project_folder = p
        self.bepinex_project_folder = p
        xuat_dir = self._resolve_xuat_text_root(p)
        self.xuat_search_roots = [xuat_dir] if (xuat_dir and xuat_dir.exists()) else []
        if getattr(self, "_ui_ready", False) and hasattr(self, "_refresh_xuat_index_async"):
            self._refresh_xuat_index_async()

    def _resolve_xuat_text_root(self, proj_dir: Optional[Path]) -> Optional[Path]:
        """Resolve XUAT text root strictly to Translation\\en\\Text (or Text)."""
        if not proj_dir:
            return None
        candidates = [
            proj_dir / "src" / "BepInEx" / "Translation" / "en" / "Text",
            proj_dir / "BepInEx" / "Translation" / "en" / "Text",
            proj_dir / "Translation" / "en" / "Text",
            proj_dir / "Text",
        ]
        for c in candidates:
            if c.is_dir():
                return c
        return proj_dir if proj_dir.is_dir() else None


    def _detect_environment(self) -> None:
        """Auto-detect Priconne mod/translation project roots (BepInEx, MelonLoader, XUAT) and Notepad++."""
        candidates = [
            Path(r"C:\[Gacha]\PriconneRe-TL\src\BepInEx\Translation\en"),
            Path(r"C:\[Gacha]\PriconneRe-TL\src\BepInEx"),
        ]
        active_proj = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
        if active_proj and active_proj.exists():
            candidates.insert(0, active_proj)

        found_proj = None
        for c in candidates:
            if c.exists():
                found_proj = c
                break

        # If user has not explicitly configured project_folder, adopt the detected mod root
        if not getattr(self, "project_folder", None) and found_proj:
            self._set_project_folder(found_proj)
        elif getattr(self, "project_folder", None):
            self._set_project_folder(self.project_folder)

        # Auto-detect Notepad++ if not already set
        if not self.notepadpp_path or not Path(self.notepadpp_path).exists():
            for npp_dir in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
                candidate = Path(npp_dir) / "Notepad++" / "notepad++.exe"
                if candidate.is_file():
                    self.notepadpp_path = candidate
                    break

    def _get_backup_dir(self) -> Path:
        """Return user-configured backup folder, defaulting to SCRIPT_DIR / 'backups'."""
        if self.backup_folder:
            p = Path(self.backup_folder)
            p.mkdir(parents=True, exist_ok=True)
            return p
        default_bak = SCRIPT_DIR / "backups"
        default_bak.mkdir(parents=True, exist_ok=True)
        return default_bak

    def _apply_styles(self) -> None:
        """Apply WCAG contrast-safe theme colors & UI font sizing to all ttk widgets."""
        t = self.theme
        u_sz = int(self.prefs["ui_font_size"])
        dark_panel = self._is_dark_color(t["bg_panel"])

        # Compute WCAG optimal foregrounds for every surface & interactive state
        fg_on_dark = best_contrast_fg(t["bg_dark"], t["fg_text"], "#ffffff")
        fg_on_panel = best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
        fg_on_editor = best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")

        accent_bg = t["misora_pink"]
        accent_hover = t["misora_pink_hover"]
        accent_press = t["misora_pink_active"]
        fg_accent = best_contrast_fg(accent_bg)
        fg_accent_hover = best_contrast_fg(accent_hover)
        fg_accent_press = best_contrast_fg(accent_press)

        btn_bg = self._shift_hex(t["bg_panel"], 10 if dark_panel else -8)
        btn_hover = self._shift_hex(t["bg_panel"], 22 if dark_panel else -16)
        btn_press = self._shift_hex(t["bg_panel"], -6 if dark_panel else -24)
        fg_btn = best_contrast_fg(btn_bg, t["fg_text"], "#ffffff")
        fg_btn_hover = best_contrast_fg(btn_hover, t["fg_text"], "#ffffff")
        fg_btn_press = best_contrast_fg(btn_press, t["fg_text"], "#ffffff")

        small_bg = t["bg_editor"]
        fg_small = best_contrast_fg(small_bg, t["fg_text"], "#ffffff")

        hl_bg = t["highlight_bg"]
        fg_hl = best_contrast_fg(hl_bg, t["misora_pink"], "#ffffff")

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(".", background=t["bg_dark"], foreground=fg_on_dark, borderwidth=0)
        style.configure("TFrame", background=t["bg_dark"])
        style.configure("Panel.TFrame", background=t["bg_panel"])

        style.configure("TLabel", background=t["bg_dark"], foreground=fg_on_dark, font=("Segoe UI", u_sz))
        style.configure("Panel.TLabel", background=t["bg_panel"], foreground=fg_on_panel, font=("Segoe UI", u_sz))
        style.configure("Header.TLabel", font=("Segoe UI", u_sz + 1, "bold"), foreground=t["misora_pink"])
        style.configure("Muted.TLabel", foreground=t["fg_muted"], font=("Segoe UI", max(8, u_sz - 1)))

        # WCAG-safe Checkbox & Radiobutton clarity across Light & Dark themes (U21)
        ind_bg_unsel = t["bg_editor"]
        ind_fg_unsel = best_contrast_fg(ind_bg_unsel, t["fg_text"], "#ffffff")
        ind_bg_sel = t["misora_pink"]
        ind_fg_sel = best_contrast_fg(ind_bg_sel)
        ind_bg_dis = self._shift_hex(t["bg_panel"], 18 if dark_panel else -18)
        ind_fg_dis = _wcag_muted_fg(t["fg_muted"], ind_bg_dis, best_contrast_fg(ind_bg_dis, t["fg_text"], "#ffffff"))

        def _configure_toggle_style(
            style_name: str,
            surface_bg: str,
            fg_norm: str,
            fg_act: str,
            font_spec: Tuple[Any, ...],
        ) -> None:
            fg_dis = _wcag_muted_fg(t["fg_muted"], surface_bg, fg_norm)
            style.configure(
                style_name,
                background=surface_bg,
                foreground=fg_norm,
                font=font_spec,
                focuscolor=t["misora_pink"],
                indicatorsize=14,
                indicatormargin=(2, 2, 6, 2),
                indicatorrelief="flat",
                indicatorbackground=ind_bg_unsel,
                indicatorforeground=ind_fg_unsel,
                upperbordercolor=t["border"],
                lowerbordercolor=t["border"],
            )
            style.map(
                style_name,
                background=[("disabled", surface_bg), ("active", surface_bg), ("!active", surface_bg)],
                foreground=[("disabled", fg_dis), ("active", fg_act), ("focus", fg_act), ("!active", fg_norm)],
                indicatorbackground=[
                    ("disabled", ind_bg_dis),
                    ("selected", ind_bg_sel),
                    ("!selected", ind_bg_unsel),
                ],
                indicatorforeground=[
                    ("disabled", ind_fg_dis),
                    ("selected", ind_fg_sel),
                    ("!selected", ind_fg_unsel),
                ],
                upperbordercolor=[
                    ("selected", accent_press),
                    ("active", t["misora_pink"]),
                    ("!selected", t["border"]),
                ],
                lowerbordercolor=[
                    ("selected", accent_press),
                    ("active", t["misora_pink"]),
                    ("!selected", t["border"]),
                ],
            )

        accent_panel_fg = _ensure_contrast_fg = _ensure_wcag_fg(t["misora_pink"], t["bg_panel"], t["fg_text"], "#ffffff")
        accent_panel_hover = _ensure_wcag_fg(t["misora_pink_hover"], t["bg_panel"], t["fg_text"], "#ffffff")
        panel_hover_fg = _ensure_wcag_fg(t["misora_pink"], t["bg_panel"], t["fg_text"], "#ffffff")
        dark_hover_fg = _ensure_wcag_fg(t["misora_pink"], t["bg_dark"], t["fg_text"], "#ffffff")

        _configure_toggle_style("TCheckbutton", t["bg_dark"], fg_on_dark, dark_hover_fg, ("Segoe UI", u_sz))
        _configure_toggle_style("Panel.TCheckbutton", t["bg_panel"], fg_on_panel, panel_hover_fg, ("Segoe UI", u_sz))
        _configure_toggle_style("Accent.TCheckbutton", t["bg_panel"], accent_panel_fg, accent_panel_hover, ("Segoe UI", max(8, u_sz - 1), "bold"))
        _configure_toggle_style("TRadiobutton", t["bg_dark"], fg_on_dark, dark_hover_fg, ("Segoe UI", u_sz))
        _configure_toggle_style("Panel.TRadiobutton", t["bg_panel"], fg_on_panel, panel_hover_fg, ("Segoe UI", u_sz))

        # Primary Accent Action Button
        style.configure(
            "Pink.TButton",
            background=accent_bg,
            foreground=fg_accent,
            bordercolor=accent_press,
            darkcolor=accent_press,
            lightcolor=accent_hover,
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", u_sz, "bold"),
            padding=(10, 4),
        )
        style.map(
            "Pink.TButton",
            background=[
                ("disabled", btn_bg),
                ("pressed", accent_press),
                ("active", accent_hover),
            ],
            foreground=[
                ("disabled", t["fg_muted"]),
                ("pressed", fg_accent_press),
                ("active", fg_accent_hover),
            ],
        )

        # Distinct Box Navigation Buttons (< Prev / Next >) (#4 / U13 compact)
        style.configure(
            "Nav.TButton",
            background=btn_bg,
            foreground=fg_btn,
            bordercolor=t["misora_pink"],
            darkcolor=t["border"],
            lightcolor=t["misora_pink"],
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            padding=(5, 2),
        )
        style.map(
            "Nav.TButton",
            background=[
                ("disabled", t["bg_editor"]),
                ("pressed", accent_press),
                ("active", accent_bg),
            ],
            foreground=[
                ("disabled", t["fg_muted"]),
                ("pressed", fg_accent_press),
                ("active", fg_accent),
            ],
        )

        # Standard Button
        style.configure(
            "TButton",
            background=btn_bg,
            foreground=fg_btn,
            bordercolor=t["border"],
            darkcolor=t["border"],
            lightcolor=btn_hover,
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", u_sz),
            padding=(7, 3),
        )
        style.map(
            "TButton",
            background=[
                ("disabled", t["bg_editor"]),
                ("pressed", btn_press),
                ("active", btn_hover),
            ],
            foreground=[
                ("disabled", t["fg_muted"]),
                ("pressed", fg_btn_press),
                ("active", fg_btn_hover),
            ],
        )

        # Search Panel Action Buttons (BUG-38 parity: identical font & padding)
        style.configure(
            "Search.TButton",
            background=btn_bg,
            foreground=fg_btn,
            bordercolor=t["border"],
            darkcolor=t["border"],
            lightcolor=btn_hover,
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", u_sz),
            padding=(6, 2),
        )
        style.map(
            "Search.TButton",
            background=[
                ("disabled", t["bg_editor"]),
                ("pressed", btn_press),
                ("active", btn_hover),
            ],
            foreground=[
                ("disabled", t["fg_muted"]),
                ("active", fg_btn),
            ],
        )
        style.configure(
            "SearchPink.TButton",
            background=accent_bg,
            foreground=fg_accent,
            bordercolor=accent_press,
            darkcolor=accent_press,
            lightcolor=accent_hover,
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", u_sz),
            padding=(6, 2),
        )
        style.map(
            "SearchPink.TButton",
            background=[
                ("disabled", btn_bg),
                ("pressed", accent_press),
                ("active", accent_hover),
            ],
            foreground=[
                ("disabled", t["fg_muted"]),
                ("pressed", fg_accent_press),
                ("active", fg_accent_hover),
            ],
        )

        # Compact Utility Button
        style.configure(
            "Small.TButton",
            background=small_bg,
            foreground=fg_small,
            bordercolor=t["border"],
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", max(8, u_sz - 1)),
            padding=(6, 1),
        )
        style.map(
            "Small.TButton",
            background=[("active", btn_hover), ("pressed", btn_press)],
            foreground=[("active", fg_btn_hover), ("pressed", fg_btn_press)],
        )

        # NGUI Ribbon — Prominent Action Buttons (Color, Grad, Ruby) (#7)
        style.configure(
            "RibbonPrimary.TButton",
            background=accent_bg,
            foreground=fg_accent,
            bordercolor=accent_press,
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            padding=(3, 1),
        )
        style.map(
            "RibbonPrimary.TButton",
            background=[("active", accent_hover), ("pressed", accent_press)],
            foreground=[("active", fg_accent_hover), ("pressed", fg_accent_press)],
        )

        # NGUI Ribbon — Standard Secondary Button ([-], {player}) (#7)
        style.configure(
            "Ribbon.TButton",
            background=btn_bg,
            foreground=fg_btn,
            bordercolor=t["border"],
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            padding=(2, 1),
        )
        style.map(
            "Ribbon.TButton",
            background=[("active", hl_bg), ("pressed", btn_press)],
            foreground=[("active", fg_hl), ("pressed", fg_btn_press)],
        )

        # NGUI Ribbon — Tiny Mini-Buttons (B, I, U, S, Sub, Sup, Undo, Redo) (#7)
        style.configure(
            "RibbonMini.TButton",
            background=btn_bg,
            foreground=fg_btn,
            bordercolor=t["border"],
            borderwidth=1,
            relief="raised",
            font=("Segoe UI", max(7, u_sz - 2), "bold"),
            padding=(1, 0),
        )
        style.map(
            "RibbonMini.TButton",
            background=[("active", hl_bg), ("pressed", btn_press)],
            foreground=[("active", fg_hl), ("pressed", fg_btn_press)],
        )

        style.configure(
            "TEntry",
            fieldbackground=t["bg_editor"],
            foreground=fg_on_editor,
            insertcolor=t["misora_pink"],
            bordercolor=t["border"],
            lightcolor=t["border"],
            darkcolor=t["border"],
        )
        style.map(
            "TEntry",
            fieldbackground=[("disabled", t["bg_panel"]), ("readonly", t["bg_panel"])],
            foreground=[("disabled", t["fg_muted"]), ("readonly", fg_on_panel)],
        )

        style.configure(
            "TCombobox",
            fieldbackground=t["bg_editor"],
            background=btn_bg,
            foreground=fg_on_editor,
            arrowcolor=t["misora_pink"],
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", t["bg_editor"])],
            foreground=[("readonly", fg_on_editor)],
            selectbackground=[("readonly", t["bg_editor"])],
            selectforeground=[("readonly", fg_on_editor)],
        )

        # Treeview & Treeview.Heading Styling (BUG-31 / DEP-1 FIRST)
        tree_bg = t["bg_editor"]
        tree_fg = best_contrast_fg(tree_bg, t["fg_text"], "#ffffff")
        sel_bg = t["misora_pink"]
        sel_fg = best_contrast_fg(sel_bg)
        heading_bg = btn_bg
        heading_fg = best_contrast_fg(heading_bg, t["fg_text"], "#ffffff")
        heading_hover = btn_hover
        heading_fg_hover = best_contrast_fg(heading_hover, t["fg_text"], "#ffffff")

        style.configure(
            "Treeview",
            background=tree_bg,
            fieldbackground=tree_bg,
            foreground=tree_fg,
            font=("Segoe UI", u_sz),
            rowheight=max(20, u_sz * 2),
        )
        style.map(
            "Treeview",
            background=[("selected", sel_bg)],
            foreground=[("selected", sel_fg)],
        )

        style.configure(
            "Treeview.Heading",
            background=heading_bg,
            foreground=heading_fg,
            font=("Segoe UI", u_sz, "bold"),
            relief="raised",
            borderwidth=1,
        )
        style.map(
            "Treeview.Heading",
            background=[("active", heading_hover)],
            foreground=[("active", heading_fg_hover)],
        )

        # Dark/Light Flat Scrollbar Styling for clam ttk.Scrollbar (WISH-10)
        if dark_panel:
            sb_trough = self._shift_hex(t["bg_editor"], -4)
            sb_thumb = self._shift_hex(t["bg_panel"], 26)
            sb_thumb_hover = self._shift_hex(t["bg_panel"], 44)
            sb_dark = self._shift_hex(t["bg_panel"], 22)
            sb_light = self._shift_hex(t["bg_panel"], 32)
        else:
            sb_trough = self._shift_hex(t["bg_dark"], 4)
            sb_thumb = self._shift_hex(t["border"], -10)
            sb_thumb_hover = self._shift_hex(t["border"], -32)
            sb_dark = sb_thumb
            sb_light = sb_thumb
        sb_press = t["misora_pink_active"]
        sb_arrow_press = best_contrast_fg(sb_press)

        for sb_style in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
            style.configure(
                sb_style,
                troughcolor=sb_trough,
                background=sb_thumb,
                bordercolor=t["border"],
                darkcolor=sb_dark,
                lightcolor=sb_light,
                arrowcolor=t["fg_muted"],
                gripcount=0,
                relief="flat",
                borderwidth=1,
            )
            style.map(
                sb_style,
                background=[
                    ("disabled", sb_trough),
                    ("pressed", sb_press),
                    ("active", sb_thumb_hover),
                ],
                arrowcolor=[
                    ("disabled", t["border"]),
                    ("pressed", sb_arrow_press),
                    ("active", t["fg_text"]),
                ],
            )

    # -------------------------------------------------------------------------
    # Menu Bar (Includes NGUI Glossary Top-Level Menu #6 & Debug Menu #14)
    # -------------------------------------------------------------------------

    # -------------------------------------------------------------------------
    # Search & Replace Bar (Collapsible Notepad++ Style)
    # -------------------------------------------------------------------------



    # -------------------------------------------------------------------------
    # Main Workspace (#4 Distinct Nav Buttons, #5/#6 Clean Header, #7 Inline Ribbon)
    # -------------------------------------------------------------------------
    # -------------------------------------------------------------------------
    # Debug File Logging & Diagnostics (#14)
    # -------------------------------------------------------------------------
    def _on_debug_settings_changed(self) -> None:
        cats = {cat: (True if cat == ALWAYS_ON_CATEGORY else bool(var.get())) for cat, var in self.var_log_categories.items()}
        self.logger.configure(
            level_name=self.var_log_level.get(),
            log_to_file=bool(self.var_log_to_file.get()),
            categories=cats,
        )
        self._save_user_prefs(silent=True)
        self.logger.info(
            "UI / Theme / Config",
            f"Debug settings updated (level={self.var_log_level.get()}, log_to_file={self.var_log_to_file.get()})",
        )


    def _on_clear_debug_log_file(self) -> None:
        if self.logger.clear_log_file():
            self.logger.info("UI / Theme / Config", f"Cleared debug log file: {DEBUG_LOG_PATH}")
            self.show_toast("✓ Cleared debug log file")

    # -------------------------------------------------------------------------
    # Speaker Cyclic Jump & Focus-Safe Autocomplete (U-3, U-4)
    # -------------------------------------------------------------------------
    def _get_monitor_work_area(self, x: int, y: int) -> Tuple[int, int, int, int]:
        """Return (work_left, work_top, work_right, work_bottom) for the monitor containing (x, y) (MAP-044)."""
        try:
            return _get_work_area(int(x), int(y), fallback_widget=self)
        except Exception:
            try:
                sw = int(self.winfo_screenwidth() or 1920)
                sh = int(self.winfo_screenheight() or 1080)
            except Exception:
                sw, sh = 1920, 1080
            return (0, 0, sw, sh)

    def _assign_speaker_to_current_box(self, new_speaker: str) -> None:
        if getattr(self, "is_box0_active", False):
            return
        self.speaker_var.set(new_speaker)
        self._commit_speaker_edit(source="menu")

    def _append_speaker_attribute(self, attr_suffix: str) -> None:
        cur = self.speaker_var.get().strip()
        new_val = f"{cur}{attr_suffix}" if cur else attr_suffix
        self.speaker_var.set(new_val)
        self._on_speaker_edited()
        self.show_toast(f"Updated speaker: {new_val}")

    def _prompt_append_speaker_attribute(self) -> None:
        """Modal prompt to append a custom attribute/variant to current speaker."""
        t = self.theme
        dlg = tk.Toplevel(self)
        dlg.title("Append Speaker Attribute")
        dlg.geometry("380x150")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        dlg.configure(bg=t["bg_panel"])
        apply_window_icon(dlg)

        tk.Label(dlg, text="Enter Attribute (e.g. （サマー） or (Summer)):", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=best_contrast_fg(t["bg_panel"])).pack(padx=14, pady=(14, 6), anchor="w")
        var_attr = tk.StringVar(master=dlg, value="（サマー）")
        ent = tk.Entry(dlg, textvariable=var_attr, font=("Segoe UI", 10), bg=t["bg_editor"], fg=best_contrast_fg(t["bg_editor"]))
        ent.pack(fill="x", padx=14, pady=4)
        ent.focus_set()
        ent.select_range(0, tk.END)

        btn_row = tk.Frame(dlg, bg=t["bg_panel"])
        btn_row.pack(fill="x", padx=14, pady=10)

        def _safe_close(_e: Optional[tk.Event] = None):
            safe_grab_release(dlg)
            dlg.destroy()

        def _commit():
            val = var_attr.get().strip()
            if val:
                self._append_speaker_attribute(val)
            _safe_close()

        dlg.protocol("WM_DELETE_WINDOW", _safe_close)
        dlg.bind("<Escape>", _safe_close)
        ent.bind("<Return>", lambda e: _commit())
        ttk.Button(btn_row, text="Append", style="Pink.TButton", command=_commit).pack(side="right", padx=(4, 0))
        ttk.Button(btn_row, text="Cancel", style="TButton", command=_safe_close).pack(side="right")

    # -------------------------------------------------------------------------
    # Line Numbers Gutter & Column Ruler Synchronization (#12)
    # -------------------------------------------------------------------------
    @staticmethod
    def _is_widget_packed(w: tk.Widget) -> bool:
        try:
            return bool(w.pack_info())
        except Exception:
            return False

    def _on_toggle_edit_ribbon(self) -> None:
        """Toggle Row 3 (Edit Ribbon) via View > Toggle Edit Ribbon without altering PanelsMixin callables."""
        sync_edit_ribbon_visibility(self, save_prefs=True)

    def _on_toggle_line_numbers(self) -> None:
        """Toggle line number gutter visibility with safe layout anchoring."""
        visible = bool(self.var_show_line_numbers.get())
        self.show_line_numbers = visible

        # Clean View gutter
        if hasattr(self, "gutter_clean"):
            if visible:
                if hasattr(self, "txt_dialogue") and not self._is_widget_packed(self.gutter_clean):
                    try:
                        self.gutter_clean.pack(before=self.txt_dialogue, side="left", fill="y", padx=(0, 2))
                    except Exception:
                        self.gutter_clean.pack(side="left", fill="y", padx=(0, 2))
                self._update_gutter_clean()
            else:
                if self._is_widget_packed(self.gutter_clean):
                    self.gutter_clean.pack_forget()

        # Continuous View card gutters
        if hasattr(self, "_card_widgets"):
            for idx, cdata in self._card_widgets.items():
                gutter = cdata.get("gutter")
                txt = cdata.get("txt")
                if gutter and txt:
                    if visible:
                        if not self._is_widget_packed(gutter):
                            try:
                                gutter.pack(before=txt, side="left", fill="y", padx=(0, 2))
                            except Exception:
                                gutter.pack(side="left", fill="y", padx=(0, 2))
                    else:
                        if self._is_widget_packed(gutter):
                            gutter.pack_forget()

        # Plain text fallback gutter
        if hasattr(self, "gutter_cont") and hasattr(self, "txt_continuous"):
            if visible and self._is_widget_packed(self.txt_continuous) and not self._is_widget_packed(self.gutter_cont):
                try:
                    self.gutter_cont.pack(before=self.txt_continuous, side="left", fill="y", padx=(0, 2))
                except Exception:
                    self.gutter_cont.pack(side="left", fill="y", padx=(0, 2))
            elif not visible and self._is_widget_packed(self.gutter_cont):
                self.gutter_cont.pack_forget()

        if hasattr(self, "cont_canvas"):
            self.cont_canvas.configure(scrollregion=self.cont_canvas.bbox("all"))
        if hasattr(self, "gd_inner"):
            self.gd_inner.update_idletasks()
            self._sync_gd_scroll_bounds()
        self._redraw_pixel_rulers()
        self._schedule_pixel_ruler_redraw()
        sync_select_box_placement(self)
        self.show_toast(f"Line numbers {'enabled' if visible else 'hidden'}")
        self._save_user_prefs(silent=True)

    def _on_toggle_column_ruler(self) -> None:
        """Toggle column ruler visibility with safe layout anchoring."""
        visible = bool(self.var_show_column_ruler.get())
        self.show_column_ruler = visible
        if hasattr(self, "ruler_clean"):
            if visible:
                if hasattr(self, "clean_editor_row") and not self._is_widget_packed(self.ruler_clean):
                    try:
                        self.ruler_clean.pack(before=self.clean_editor_row, side="top", fill="x", pady=(0, 2))
                    except Exception:
                        self.ruler_clean.pack(side="top", fill="x", pady=(0, 2))
            else:
                if self._is_widget_packed(self.ruler_clean):
                    self.ruler_clean.pack_forget()
        if hasattr(self, "ruler_cont"):
            if visible:
                if hasattr(self, "cont_editor_row") and not self._is_widget_packed(self.ruler_cont):
                    try:
                        self.ruler_cont.pack(before=self.cont_editor_row, side="top", fill="x", padx=8, pady=(2, 2))
                    except Exception:
                        self.ruler_cont.pack(side="top", fill="x", padx=8, pady=(2, 2))
            else:
                if self._is_widget_packed(self.ruler_cont):
                    self.ruler_cont.pack_forget()
        if hasattr(self, "gd_inner"):
            self.gd_inner.update_idletasks()
            self._sync_gd_scroll_bounds()
        if visible:
            self._redraw_pixel_rulers()
            self._schedule_pixel_ruler_redraw()
        sync_select_box_placement(self)
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None and hasattr(dual, "_sync_source_ruler_alignment"):
            dual._sync_source_ruler_alignment()
        self.show_toast(f"Column ruler {'enabled' if visible else 'hidden'}")
        self._save_user_prefs(silent=True)

    def _update_gutter_clean(self) -> None:
        """Update line numbers in clean dialogue view gutter."""
        if not hasattr(self, "gutter_clean"):
            return
        try:
            total_lines = int(self.txt_dialogue.index("end-1c").split(".")[0])
            numbers = "\n".join(f"{i:>2} " for i in range(1, max(1, total_lines) + 1))
            self.gutter_clean.config(state="normal")
            self.gutter_clean.delete("1.0", tk.END)
            self.gutter_clean.insert("1.0", numbers)
            self._apply_gutter_overflow_tag(self.gutter_clean)
            self.gutter_clean.config(state="disabled")
        except Exception:
            pass



    def _highlight_secret_whitespace(self, text_widget: tk.Text) -> None:
        """Clear any residual whitespace highlighting to prevent visual artifacts."""
        try:
            text_widget.tag_remove("secret_whitespace", "1.0", tk.END)
        except Exception:
            pass

    # -------------------------------------------------------------------------
    # NGUI Attributes Ribbon Actions & Compiled Preview Compiler
    # -------------------------------------------------------------------------
    def _shortcut_wrap(self, open_tag: str, close_tag: str) -> str:
        self.apply_ngui_wrapper(open_tag, close_tag)
        return "break"

    def _shortcut_undo(self) -> str:
        self.on_undo()
        return "break"

    def _shortcut_redo(self) -> str:
        self.on_redo()
        return "break"

    def apply_ngui_wrapper(self, open_tag: str, close_tag: str, default_inner: str = "") -> None:
        """Ensure Raw Edit mode is active, then wrap selection or insert NGUI tags at caret."""
        if not getattr(self, "is_box0_active", False) and self.current_doc and self.is_box_locked(self.current_box_idx):
            self.show_toast(f"Dialogue Box #{self.current_box_idx + 1} is locked.")
            return

        if self.var_preview_compiled.get():
            self.var_preview_compiled.set(False)
            self._update_views()
        if self.var_continuous_view.get() and self.current_doc:
            self.var_continuous_view.set(False)
            self._on_toggle_continuous_view()
        if self.var_continuous_view.get() and self.current_doc:
            self.var_continuous_view.set(False)
            self._on_toggle_continuous_view()
        cur_target = self._get_active_text_widget()
        if cur_target not in getattr(self, "_qe_seg_widgets", ()):
            self._flush_quick_edit_session()
        self._insert_text_wrapper(open_tag, close_tag, default_inner=default_inner)
        target = self._get_active_text_widget()
        if target:
            self._commit_widget_edit(target)

    def _hide_dialogue_preview_and_restore_editor(self) -> None:
        """Hide Dialogue Preview canvas and restore ruler_clean above clean_editor_row in exact pack order."""
        if hasattr(self, "dialogue_preview_canvas") and self._is_widget_packed(self.dialogue_preview_canvas):
            self.dialogue_preview_canvas.pack_forget()
        if hasattr(self, "clean_editor_row") and not self._is_widget_packed(self.clean_editor_row):
            if self.show_column_ruler and hasattr(self, "ruler_clean"):
                if self._is_widget_packed(self.ruler_clean):
                    self.ruler_clean.pack_forget()
                self.ruler_clean.pack(side="top", fill="x", pady=(0, 2))
            self.clean_editor_row.pack(fill="both", expand=True)

    def _render_dialogue_preview_frame(self, speaker: str, raw_text: str) -> None:
        """Render clean-room Pillow Priconne-style dialogue frame on single Canvas + embedded read-only Text."""
        if not hasattr(self, "dialogue_preview_canvas") or not self.dialogue_preview_canvas.winfo_exists():
            return

        canvas = self.dialogue_preview_canvas
        txt_w = self.txt_dialogue_preview
        t = self.theme
        d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))

        canvas.configure(bg=t["bg_panel"])
        canvas.delete("preview_frame")
        canvas.delete("preview_nameplate")
        if hasattr(self, "_dialogue_preview_images"):
            self._dialogue_preview_images.clear()
        else:
            self._dialogue_preview_images = []

        metrics = self._measure_dialogue_metrics(raw_text)
        f = self._get_dialogue_measure_font()
        safe_w = metrics["safe_w"]
        line_h = max(16, int(f.metrics("linespace") or 18) + 4)
        safe_h = line_h * 3

        pad_x = 18
        pad_y = 12
        arrow_safe_zone = 28
        frame_x = 12
        frame_y = 26
        frame_w = safe_w + pad_x * 2 + arrow_safe_zone
        frame_h = safe_h + pad_y * 2

        cream_bg = "#F8F6F0"
        outer_gold = "#C8A86B"
        inner_rim = "#FFFFFF"
        plate_bg = "#C24270"
        plate_fg = best_contrast_fg(plate_bg, "#FFFFFF", "#1A1A1A")
        text_fg = best_contrast_fg(cream_bg, "#333333", "#1A1A1A")
        arrow_fg = "#FF6B9E"

        # Clean-room Pillow rounded capsule (zero AtlasAdv sprites; NO-02)
        cap_img = get_dialogue_capsule_image(
            frame_w, frame_h,
            fill_hex=cream_bg, border_hex=outer_gold, inner_rim_hex=inner_rim,
            radius=16, master=canvas,
        )
        if cap_img is not None:
            self._dialogue_preview_images.append(cap_img)
            canvas.create_image(frame_x, frame_y, image=cap_img, anchor="nw", tags=("preview_frame", "preview_capsule"))
        else:
            canvas.create_rectangle(
                frame_x, frame_y, frame_x + frame_w, frame_y + frame_h,
                fill=cream_bg, outline=outer_gold, width=2, tags=("preview_frame", "preview_capsule"),
            )

        # Subtle safe-area bottom guide inside capsule (ensures >=3 preview_frame items even for narration)
        canvas.create_line(
            frame_x + pad_x, frame_y + frame_h - 4,
            frame_x + frame_w - pad_x, frame_y + frame_h - 4,
            fill="#EAE4D7", width=1, tags="preview_frame",
        )

        # Name plate ONLY when speaker is non-empty (narration has NO nameplate)
        sp_clean = (speaker or "").strip()
        if sp_clean:
            plate_w = max(96, int(f.measure(sp_clean)) + 28)
            plate_h = 24
            plate_x1 = frame_x + 16
            plate_y1 = frame_y - 14
            plate_img = get_dialogue_nameplate_image(
                plate_w, plate_h, fill_hex=plate_bg, border_hex=outer_gold, radius=10, master=canvas,
            )
            if plate_img is not None:
                self._dialogue_preview_images.append(plate_img)
                canvas.create_image(
                    plate_x1, plate_y1, image=plate_img, anchor="nw",
                    tags=("preview_frame", "preview_nameplate"),
                )
            else:
                canvas.create_rectangle(
                    plate_x1, plate_y1, plate_x1 + plate_w, plate_y1 + plate_h,
                    fill=plate_bg, outline=outer_gold, width=1,
                    tags=("preview_frame", "preview_nameplate"),
                )
            canvas.create_text(
                plate_x1 + plate_w // 2, plate_y1 + plate_h // 2,
                text=sp_clean, fill=plate_fg, font=(d_fam, max(8, d_sz - 1), "bold"),
                tags=("preview_frame", "preview_nameplate"),
            )

        # Anti-aliased pink downward triangle with white outline at bottom-right safe corner
        tri_img = get_dialogue_triangle_image(size=16, fill_hex=arrow_fg, outline_hex="#FFFFFF", master=canvas)
        if tri_img is not None:
            self._dialogue_preview_images.append(tri_img)
            canvas.create_image(
                frame_x + frame_w - 18, frame_y + frame_h - 14,
                image=tri_img, anchor="center", tags=("preview_frame", "preview_arrow"),
            )
        else:
            canvas.create_text(
                frame_x + frame_w - 16, frame_y + frame_h - 12,
                text="▼", fill=arrow_fg, font=(d_fam, max(8, d_sz - 2), "bold"),
                tags=("preview_frame", "preview_arrow"),
            )

        # Keep embedded Text strictly inside inner safe zone so it never overlaps ▼ or right/bottom gold border (U-19)
        max_px = max(safe_w, max((ln["pixel_width"] for ln in metrics["lines"]), default=0))
        line_cnt = max(3, metrics["line_count"])
        max_inner_w = max(40, frame_w - pad_x - arrow_safe_zone - 6)
        win_w = min(max_px + 24, max_inner_w)
        max_inner_h = max(24, frame_h - pad_y * 2 - 2)
        txt_x = frame_x + pad_x
        txt_y = frame_y + pad_y

        txt_w.config(state="normal")
        txt_w.configure(
            wrap="none",
            height=min(line_cnt, max(3, max_inner_h // max(1, line_h))),
            font=self._get_dialogue_font_tuple(d_sz),
            bg=cream_bg,
            fg=text_fg,
            selectbackground=t["highlight_bg"],
            selectforeground=t["misora_pink"],
        )
        txt_w.delete("1.0", tk.END)
        self._configure_editor_rich_tags(txt_w, d_fam, d_sz)
        self._insert_compiled_ngui_text(txt_w, "1.0", raw_text)
        txt_w.config(state="disabled")

        canvas.coords(self._dialogue_preview_win, txt_x, txt_y)
        canvas.itemconfigure(self._dialogue_preview_win, width=win_w, height=max_inner_h)
        canvas.tag_raise(self._dialogue_preview_win)

        total_w = frame_x + frame_w + 16
        total_h = frame_y + frame_h + 16
        canvas.configure(width=total_w, height=total_h, scrollregion=(0, 0, total_w, total_h))

    def _on_toggle_preview_compiled(self) -> None:
        """Toggle between editable raw NGUI tags and compiled Dialogue Preview (disabled in All Script & Box 0)."""
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            if getattr(self, "var_preview_compiled", None):
                self.var_preview_compiled.set(False)
            self._sync_preview_toggle_availability()
            self._update_top_header_title()
            self.lbl_status.config(text="All Script presents one clean read-only view (Preview is for Dialogue mode).")
            return
        if getattr(self, "is_box0_active", False):
            if getattr(self, "var_preview_compiled", None):
                self.var_preview_compiled.set(False)
            self._sync_preview_toggle_availability()
            self._update_top_header_title()
            self.lbl_status.config(text="Meta (Box 0) does not have a compiled game preview.")
            return
        self._flush_quick_edit_session()
        if self.var_preview_compiled.get():
            if hasattr(self, "txt_dialogue") and self.txt_dialogue.winfo_exists():
                try:
                    caret = self.txt_dialogue.index("insert")
                except tk.TclError:
                    caret = "1.0"
                try:
                    sel_range = (
                        self.txt_dialogue.index("sel.first"),
                        self.txt_dialogue.index("sel.last"),
                    )
                except tk.TclError:
                    sel_range = None
                try:
                    y_top = float(self.txt_dialogue.yview()[0])
                except Exception:
                    y_top = 0.0
                self._preview_saved_editor_state = (
                    self.current_file_path,
                    self.current_box_idx,
                    getattr(self, "is_box0_active", False),
                    caret,
                    sel_range,
                    y_top,
                )
            self.lbl_status.config(
                text="Compiled Attribute Preview ON (read-only) — uncheck 'Compiled' to edit raw tags."
            )
        else:
            self.lbl_status.config(
                text="Raw NGUI Tag Edit Mode active."
            )
        self._update_top_header_title()
        self._update_views()

        if not self.var_preview_compiled.get():
            saved = getattr(self, "_preview_saved_editor_state", None)
            self._preview_saved_editor_state = None
            if (
                saved
                and hasattr(self, "txt_dialogue")
                and self.txt_dialogue.winfo_exists()
                and saved[0] == self.current_file_path
                and saved[1] == self.current_box_idx
                and saved[2] == getattr(self, "is_box0_active", False)
            ):
                _, _, _, caret, sel_range, y_top = saved
                try:
                    self.txt_dialogue.mark_set("insert", caret)
                    if sel_range:
                        self.txt_dialogue.tag_remove("sel", "1.0", tk.END)
                        self.txt_dialogue.tag_add("sel", sel_range[0], sel_range[1])
                    self.txt_dialogue.yview_moveto(y_top)
                except tk.TclError:
                    pass

    def _get_or_create_compiled_style_tag(
        self,
        widget: tk.Text,
        bold: bool,
        italic: bool,
        underline: bool,
        strike: bool,
        sub_mode: int,
        fg_color: Optional[str],
        font_scale: float = 1.0,
    ) -> str:
        """Return a cached Tkinter tag name configured with the requested compiled NGUI style."""
        d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
        eff_sz = max(7, d_sz - 2) if sub_mode != 0 else d_sz
        if font_scale != 1.0:
            eff_sz = max(7, int(round(eff_sz * font_scale)))
        eff_offset = -3 if sub_mode < 0 else (4 if sub_mode > 0 else 0)
        color_key = fg_color.lower() if fg_color else "default"
        tag_name = f"cstyle_{int(bold)}_{int(italic)}_{int(underline)}_{int(strike)}_{sub_mode}_{color_key}_{d_fam}_{eff_sz}"

        if tag_name not in widget.tag_names():
            weight = "bold" if bold else "normal"
            slant = "italic" if italic else "roman"
            font_tuple = (d_fam, eff_sz, weight, slant)
            cfg: Dict[str, Any] = {
                "font": font_tuple,
                "underline": underline,
                "overstrike": strike,
                "offset": eff_offset,
            }
            if fg_color:
                cfg["foreground"] = fg_color
            widget.tag_configure(tag_name, **cfg)
        return tag_name

    def _insert_compiled_ngui_text(
        self,
        widget: tk.Text,
        insert_pos: str,
        raw_text: str,
        base_tags: Tuple[str, ...] = (),
    ) -> None:
        """Parse NGUI/Priconne markup in `raw_text` and insert compiled rich text into `widget`."""
        mark_name = f"_compile_ins_{id(widget)}"
        widget.mark_set(mark_name, insert_pos)
        widget.mark_gravity(mark_name, tk.RIGHT)

        bold = False
        italic = False
        underline = False
        strike = False
        sub_mode = 0
        font_scale = 1.0
        color_stack: List[Tuple[str, Optional[str]]] = []

        def emit_styled_run(chunk: str) -> None:
            if not chunk:
                return
            chunk = chunk.replace("\\n", "\n")
            if not color_stack:
                st = self._get_or_create_compiled_style_tag(
                    widget, bold, italic, underline, strike, sub_mode, None, font_scale
                )
                widget.insert(mark_name, chunk, base_tags + (st,))
                return

            top_hex, bot_hex = color_stack[-1]
            if not bot_hex or len(chunk) <= 1:
                st = self._get_or_create_compiled_style_tag(
                    widget, bold, italic, underline, strike, sub_mode, top_hex, font_scale
                )
                widget.insert(mark_name, chunk, base_tags + (st,))
                return

            r1, g1, b1 = int(top_hex[1:3], 16), int(top_hex[3:5], 16), int(top_hex[5:7], 16)
            r2, g2, b2 = int(bot_hex[1:3], 16), int(bot_hex[3:5], 16), int(bot_hex[5:7], 16)
            denom = max(1, len(chunk) - 1)
            for idx, ch in enumerate(chunk):
                ratio = idx / denom
                ri = int(round(r1 + (r2 - r1) * ratio))
                gi = int(round(g1 + (g2 - g1) * ratio))
                bi = int(round(b1 + (b2 - b1) * ratio))
                step_hex = f"#{ri:02x}{gi:02x}{bi:02x}"
                st = self._get_or_create_compiled_style_tag(
                    widget, bold, italic, underline, strike, sub_mode, step_hex, font_scale
                )
                widget.insert(mark_name, ch, base_tags + (st,))

        last_idx = 0
        try:
            for m in NGUI_TOKEN_RE.finditer(raw_text):
                if m.start() > last_idx:
                    emit_styled_run(raw_text[last_idx:m.start()])

                tok = m.group(0)
                tok_low = tok.lower()

                if m.group(2) is not None:
                    ruby_txt = m.group(2).replace("\\n", "\n")
                    base_txt = m.group(3)
                    emit_styled_run(base_txt)
                    if ruby_txt:
                        widget.insert(mark_name, ruby_txt, base_tags + ("compiled_ruby",))
                elif tok_low == "[b]":
                    bold = True
                elif tok_low == "[/b]":
                    bold = False
                elif tok_low == "[i]":
                    italic = True
                elif tok_low == "[/i]":
                    italic = False
                elif tok_low == "[u]":
                    underline = True
                elif tok_low == "[/u]":
                    underline = False
                elif tok_low == "[s]":
                    strike = True
                elif tok_low == "[/s]":
                    strike = False
                elif tok_low == "[sub]":
                    sub_mode = -1
                elif tok_low == "[/sub]":
                    sub_mode = 0
                elif tok_low == "[sup]":
                    sub_mode = 1
                elif tok_low == "[/sup]":
                    sub_mode = 0
                elif tok_low.startswith("<size=") or tok_low.startswith("[size="):
                    try:
                        val = tok[6:-1].strip()
                        if val.endswith("%"):
                            font_scale = max(0.5, min(3.0, float(val[:-1]) / 100.0))
                        else:
                            base_d_sz = int(self.prefs.get("dialogue_font_size", 12))
                            font_scale = max(0.5, min(3.0, float(val) / base_d_sz))
                    except Exception:
                        font_scale = 1.0
                elif tok_low in ("</size>", "[/size]"):
                    font_scale = 1.0
                elif tok_low == "[/]":
                    bold = False
                    italic = False
                    underline = False
                    strike = False
                    sub_mode = 0
                    font_scale = 1.0
                elif tok_low in ("[c]", "[/c]", "[/url]") or tok_low.startswith("[url="):
                    pass
                elif tok == "[-]":
                    if color_stack:
                        color_stack.pop()
                elif m.group(4) is not None:
                    c1 = "#" + m.group(4).lower()[:6]
                    c2 = ("#" + m.group(5).lower()[:6]) if m.group(5) else None
                    color_stack.append((c1, c2))
                elif tok in ("{playername}", "{0}"):
                    widget.insert(mark_name, "{playername}", base_tags + ("compiled_player",))
                else:
                    emit_styled_run(tok)

                last_idx = m.end()

            if last_idx < len(raw_text):
                emit_styled_run(raw_text[last_idx:])
        finally:
            try:
                widget.mark_unset(mark_name)
            except Exception:
                pass

    def _insert_text_wrapper(self, open_tag: str, close_tag: str, default_inner: str = "") -> None:
        """Wrap the current selection (or insert at caret) in the active dialogue editor."""
        self._current_edit_source = "format"
        try:
            if self.is_box0_active and not self.var_continuous_view.get():
                target = self.txt_box0_summary
                try:
                    sel_first = target.index("sel.first")
                    sel_last = target.index("sel.last")
                    selected_txt = target.get(sel_first, sel_last)
                    target.delete(sel_first, sel_last)
                    target.insert(sel_first, f"{open_tag}{selected_txt}{close_tag}")
                except tk.TclError:
                    target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                self._on_box0_metadata_edited()
                target.focus_set()
                return

            if self.var_continuous_view.get():
                if hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
                    target = self._get_card_text_widget(self.current_box_idx)
                    try:
                        sel_first = target.index("sel.first")
                        sel_last = target.index("sel.last")
                        selected_txt = target.get(sel_first, sel_last)
                        target.delete(sel_first, sel_last)
                        target.insert(sel_first, f"{open_tag}{selected_txt}{close_tag}")
                    except tk.TclError:
                        target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                    target.focus_set()
                else:
                    target = self.txt_continuous
                    box_idx = self._find_continuous_box_at_index("insert")
                    if box_idx is None:
                        self._focus_continuous_box(self.current_box_idx, move_cursor=True)
                    try:
                        sel_first = target.index("sel.first")
                        sel_last = target.index("sel.last")
                        b1 = self._find_continuous_box_at_index(sel_first)
                        b2 = self._find_continuous_box_at_index(sel_last)
                        if b1 is not None and b1 == b2:
                            selected_txt = target.get(sel_first, sel_last)
                            target.delete(sel_first, sel_last)
                            target.insert(sel_first, f"{open_tag}{selected_txt}{close_tag}")
                        else:
                            target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                    except tk.TclError:
                        target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                    self._sync_continuous_box_from_widget()
                    target.focus_set()
            else:
                target = self.txt_dialogue
                try:
                    sel_first = target.index("sel.first")
                    sel_last = target.index("sel.last")
                    selected_txt = target.get(sel_first, sel_last)
                    target.delete(sel_first, sel_last)
                    target.insert(sel_first, f"{open_tag}{selected_txt}{close_tag}")
                except tk.TclError:
                    target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                target.focus_set()
        finally:
            self._current_edit_source = "keyboard"

    def on_insert_ruby(self) -> None:
        """Open a compact modal prompt to wrap base text with [rub:ruby]base[/rub]."""
        if not getattr(self, "is_box0_active", False) and self.current_doc and self.is_box_locked(self.current_box_idx):
            self.show_toast(f"Dialogue Box #{self.current_box_idx + 1} is locked.")
            return

        if self.var_preview_compiled.get():
            self.var_preview_compiled.set(False)
            self._update_views()
        if self.var_continuous_view.get() and self.current_doc:
            self.var_continuous_view.set(False)
            self._on_toggle_continuous_view()

        selected_base = ""
        if self.var_continuous_view.get():
            if hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
                target = self._get_card_text_widget(self.current_box_idx)
                try:
                    selected_base = target.get("sel.first", "sel.last")
                except tk.TclError:
                    pass
            else:
                target = self.txt_continuous
                try:
                    sel_first = target.index("sel.first")
                    sel_last = target.index("sel.last")
                    b1 = self._find_continuous_box_at_index(sel_first)
                    b2 = self._find_continuous_box_at_index(sel_last)
                    if b1 is not None and b1 == b2:
                        selected_base = target.get(sel_first, sel_last)
                except tk.TclError:
                    pass
        else:
            target = self.txt_dialogue
            try:
                selected_base = target.get("sel.first", "sel.last")
            except tk.TclError:
                pass

        t = self.theme
        panel_fg = best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
        editor_fg = best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")

        dlg = tk.Toplevel(self)
        dlg.title("Insert Ruby / Furigana ([rub:...]...[/rub])")
        dlg.configure(bg=t["bg_panel"])
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() // 2) - 190
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 105
        dlg.geometry(f"380x210+{max(20, x)}+{max(20, y)}")

        tk.Label(
            dlg,
            text="Priconne NGUI Ruby Text ([rub:ruby]base[/rub])",
            font=("Segoe UI", 9, "bold"),
            bg=t["bg_panel"],
            fg=t["misora_pink"],
        ).pack(anchor="w", padx=14, pady=(12, 8))

        row_base = tk.Frame(dlg, bg=t["bg_panel"])
        row_base.pack(fill="x", padx=14, pady=4)
        tk.Label(row_base, text="Base Text (Main):", width=16, anchor="w", bg=t["bg_panel"], fg=panel_fg).pack(side="left")
        var_base = tk.StringVar(master=dlg, value=selected_base)
        ent_base = tk.Entry(
            row_base,
            textvariable=var_base,
            font=("Segoe UI", 10),
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            bd=1,
            relief="solid",
            highlightthickness=0,
        )
        ent_base.pack(side="left", fill="x", expand=True)

        row_ruby = tk.Frame(dlg, bg=t["bg_panel"])
        row_ruby.pack(fill="x", padx=14, pady=4)
        tk.Label(row_ruby, text="Ruby Text (Top):", width=16, anchor="w", bg=t["bg_panel"], fg=panel_fg).pack(side="left")
        var_ruby = tk.StringVar(master=dlg)
        ent_ruby = tk.Entry(
            row_ruby,
            textvariable=var_ruby,
            font=("Segoe UI", 10),
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            bd=1,
            relief="solid",
            highlightthickness=0,
        )
        ent_ruby.pack(side="left", fill="x", expand=True)

        lbl_preview = tk.Label(
            dlg,
            text=f"Preview: [rub:]{selected_base}[/rub]",
            font=("Consolas", 9),
            bg=t["bg_panel"],
            fg=t["accent_blue"],
            anchor="w",
        )
        lbl_preview.pack(fill="x", padx=14, pady=(8, 10))

        def _update_preview(*_args: Any) -> None:
            lbl_preview.config(text=f"Preview: [rub:{var_ruby.get()}]{var_base.get()}[/rub]")

        var_base.trace_add("write", _update_preview)
        var_ruby.trace_add("write", _update_preview)

        def _safe_close(_event: Optional[tk.Event] = None) -> None:
            safe_grab_release(dlg)
            if dlg.winfo_exists():
                dlg.destroy()

        def _commit(_event: Optional[tk.Event] = None) -> None:
            r_txt = var_ruby.get().strip()
            b_txt = var_base.get()
            _safe_close()
            if not b_txt and not r_txt:
                return
            if selected_base:
                self._insert_text_wrapper(f"[rub:{r_txt}]", "[/rub]")
            else:
                self._insert_text_wrapper(f"[rub:{r_txt}]", "[/rub]", default_inner=b_txt)
            target = self._get_active_text_widget()
            if target:
                self._commit_widget_edit(target)

        btn_row = tk.Frame(dlg, bg=t["bg_panel"])
        btn_row.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(btn_row, text="Cancel", style="TButton", command=_safe_close).pack(side="right", padx=(6, 0))
        ttk.Button(btn_row, text="Insert Ruby Tag", style="Pink.TButton", command=_commit).pack(side="right")

        dlg.protocol("WM_DELETE_WINDOW", _safe_close)
        dlg.bind("<Return>", _commit)
        dlg.bind("<Escape>", _safe_close)
        (ent_ruby if selected_base else ent_base).focus_set()

    _prompt_insert_ruby = on_insert_ruby

    def _highlight_ngui_tags(self) -> None:
        """Apply non-destructive syntax coloring to NGUI & Priconne ruby tags."""
        if self.var_preview_compiled.get():
            return

        self.txt_dialogue.tag_remove("ngui_tag", "1.0", tk.END)
        text = self.txt_dialogue.get("1.0", "end-1c")
        for m in NGUI_TAG_RE.finditer(text):
            self.txt_dialogue.tag_add("ngui_tag", f"1.0 + {m.start()}c", f"1.0 + {m.end()}c")
        self._apply_overflow_highlights(self.txt_dialogue)
        self.txt_dialogue.tag_raise("search_hit")
        try:
            self.txt_dialogue.tag_raise("sel")
        except tk.TclError:
            pass

        self.txt_continuous.tag_remove("ngui_tag", "1.0", tk.END)
        if not self.current_doc or not self.current_doc.boxes:
            cont_tx = self.txt_continuous.get("1.0", "end-1c")
            for m in NGUI_TAG_RE.finditer(cont_tx):
                self.txt_continuous.tag_add("ngui_tag", f"1.0 + {m.start()}c", f"1.0 + {m.end()}c")
        else:
            marks = set(self.txt_continuous.mark_names())
            for i in range(len(self.current_doc.boxes)):
                s_mark = f"box_start_{i}"
                e_mark = f"box_end_{i}"
                if s_mark in marks and e_mark in marks:
                    box_tx = self.txt_continuous.get(s_mark, e_mark)
                    for m in NGUI_TAG_RE.finditer(box_tx):
                        self.txt_continuous.tag_add(
                            "ngui_tag",
                            f"{s_mark} + {m.start()}c",
                            f"{s_mark} + {m.end()}c",
                        )
        self.txt_continuous.tag_raise("ngui_tag")
        self.txt_continuous.tag_raise("search_hit")
        try:
            self.txt_continuous.tag_raise("sel")
        except tk.TclError:
            pass

    def _sync_gd_scroll_bounds(self, _event: Optional[tk.Event] = None) -> None:
        """Keep Game Display canvas width matched to viewport and clamp scrollregion."""
        canvas_w = max(240, self.gd_canvas.winfo_width())
        canvas_h = max(80, self.gd_canvas.winfo_height())
        self.gd_canvas.itemconfigure(self._gd_canvas_win, width=canvas_w)

        req_h = self.gd_inner.winfo_reqheight()
        bound_h = max(req_h, canvas_h)
        self.gd_canvas.configure(scrollregion=(0, 0, canvas_w, bound_h))

        if req_h <= canvas_h:
            self.gd_canvas.yview_moveto(0.0)

    def _on_gd_scrollbar(self, *args: Any) -> None:
        """Scrollbar callback clamped strictly within [0.0, 1.0]."""
        self.gd_canvas.yview(*args)
        top, _ = self.gd_canvas.yview()
        if top < 0.0:
            self.gd_canvas.yview_moveto(0.0)

    def _on_gd_mousewheel(self, event: tk.Event) -> Optional[str]:
        """Smoothly scroll Game Display canvas within bounded upper/lower limits."""
        canvas_h = self.gd_canvas.winfo_height()
        req_h = self.gd_inner.winfo_reqheight()
        if req_h <= canvas_h:
            self.gd_canvas.yview_moveto(0.0)
            return "break"

        delta = -1 if event.delta > 0 else 1
        top, bottom = self.gd_canvas.yview()
        if delta < 0 and top <= 0.0:
            self.gd_canvas.yview_moveto(0.0)
            return "break"
        if delta > 0 and bottom >= 1.0:
            return "break"

        self.gd_canvas.yview_scroll(delta * 2, "units")
        new_top, _ = self.gd_canvas.yview()
        if new_top < 0.0:
            self.gd_canvas.yview_moveto(0.0)
        return "break"

    def _auto_resize_dialogue_box(self) -> None:
        """Adjust dialogue editor line height to logical lines (horizontal scroll handles wide wrap='none' lines)."""
        content = self.txt_dialogue.get("1.0", "end-1c")
        lines = content.split("\n")
        target_lines = max(7, min(32, len(lines) + 1))
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None and getattr(dual, "active", False) and not getattr(self, "is_box0_active", False):
            src_widget = getattr(dual, "source_text", None)
            if src_widget is not None and src_widget.winfo_exists():
                src_lines = src_widget.get("1.0", "end-1c").split("\n")
                target_lines = max(target_lines, min(32, len(src_lines) + 1))
        self.txt_dialogue.configure(height=target_lines)
        if dual is not None and hasattr(dual, "_sync_geometry_parity"):
            dual._sync_geometry_parity()
        self.gd_inner.update_idletasks()
        self._sync_gd_scroll_bounds()


    # -------------------------------------------------------------------------
    # Status & Action Bar
    # -------------------------------------------------------------------------

    def _get_active_text_widget(self) -> Optional[tk.Text]:
        """Resolve the currently active or focused Text widget safely without aliasing (Rule 3)."""
        box0_summary = getattr(self, "txt_box0_summary", None)
        box0_visible = bool(
            getattr(self, "is_box0_active", False)
            and (not getattr(self, "var_continuous_view", None) or not self.var_continuous_view.get())
            and (not hasattr(self, "panel_box0_metadata") or self._is_widget_packed(self.panel_box0_metadata))
        )
        focused = self.focus_get()
        ai_panel = getattr(self, "_ai_prompt_panel", None)
        if focused is not None and ai_panel is not None:
            is_desc = getattr(ai_panel, "is_descendant_widget", None)
            if (callable(is_desc) and is_desc(focused)) or focused is getattr(ai_panel, "txt_ai_prompt", None):
                return None
        if isinstance(focused, tk.Text):
            if focused == box0_summary and not box0_visible:
                focused = None
            else:
                return focused
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            if getattr(self, "is_box0_active", False) and hasattr(self, "_card_widgets") and -1 in self._card_widgets:
                card_txt = self._card_widgets[-1].get("txt")
                if card_txt and card_txt.winfo_exists():
                    return card_txt
            if hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
                card_txt = self._card_widgets[self.current_box_idx].get("txt")
                if card_txt and card_txt.winfo_exists():
                    return card_txt
            if hasattr(self, "txt_continuous") and self.txt_continuous.winfo_exists():
                return self.txt_continuous
        if getattr(self, "is_box0_active", False) and hasattr(self, "txt_box0_summary") and self.txt_box0_summary.winfo_exists():
            return self.txt_box0_summary
        if hasattr(self, "txt_dialogue") and self.txt_dialogue.winfo_exists():
            return self.txt_dialogue
        return getattr(self, "txt_dialogue", None)

    def _get_card_text_widget(self, box_idx: int) -> "tk.Text":
        """Return the card Text widget for box_idx if it exists, else txt_dialogue fallback (S4).

        Guards with winfo_exists() before returning the card widget to avoid stale references
        (STALE-CARD-REGISTRY / Rule 3 widget aliasing guard).
        """
        if hasattr(self, "_card_widgets") and box_idx in self._card_widgets:
            w = self._card_widgets[box_idx].get("txt")
            if w is not None:
                try:
                    if w.winfo_exists():
                        return w
                except Exception:
                    pass
        return self.txt_dialogue

    def _install_shortcuts_bindtag(self, widget: tk.Widget) -> None:
        """Install MisoraShortcuts as the FIRST bindtag on an editor widget (Rule 12)."""
        try:
            current_tags = list(widget.bindtags())
            if "MisoraShortcuts" not in current_tags:
                widget.bindtags(("MisoraShortcuts",) + tuple(current_tags))
        except Exception:
            pass

    def _on_misora_shortcut(self, event: tk.Event) -> Optional[str]:
        """Central shortcut dispatcher on the MisoraShortcuts bindtag (Rule 12)."""
        # 1. Skip if modal grab is active (unless it's self)
        current_grab = self.grab_current()
        if current_grab is not None and current_grab != self:
            return None

        # 2. Skip IME composition / dead keys / empty keysyms
        keysym = getattr(event, "keysym", "")
        if not keysym or keysym.startswith("dead_") or keysym in ("Next_Virtual_Key", "VoidSymbol"):
            return None

        key_lower = keysym.lower()
        state = getattr(event, "state", 0)

        # Modifier bitmasks (Windows Tkinter standard):
        # Shift: 0x0001
        # CapsLock: 0x0002 (mask out)
        # Control: 0x0004
        # Alt: 0x0008 (Mod1) or 0x0020 (Mod3)
        # NumLock: 0x0100 (mask out)
        is_shift = bool(state & 0x0001)
        is_ctrl = bool(state & 0x0004)
        is_alt = bool((state & 0x0008) or (state & 0x0020))

        if vars(self).get("subtitle_session") and is_ctrl:
            if is_alt and not is_shift and key_lower == "s":
                self.on_save()
                return "break"
            if is_alt or (not is_shift and key_lower == "v"):
                return None
            if key_lower in (("c", "v", "t") if is_shift else ("n", "t", "r", "b", "i", "u", "p")):
                return "break"

        # 3. Handle explicit Ctrl+Alt application accelerators (X/C/V/A/S), protect all other keys for AltGr
        if is_ctrl and is_alt:
            if not is_shift:
                if key_lower == "x":
                    self.on_box_cut()
                    return "break"
                elif key_lower == "c":
                    self.on_box_copy()
                    return "break"
                elif key_lower == "v":
                    self.on_box_paste()
                    return "break"
                elif key_lower == "a":
                    self.on_select_whole_story()
                    return "break"
                elif key_lower == "s":
                    self.on_save()
                    return "break"
                elif key_lower == "backspace":
                    self.on_delete_artificial_box()
                    return "break"
            return None

        # 4. Standard Ctrl+C / Ctrl+X / Ctrl+A: let native widget handlers process them
        if is_ctrl and not is_shift and not is_alt:
            if key_lower in ("c", "x", "a"):
                return None

        # 5. Ctrl+V in editor widget: CSIF detection
        if is_ctrl and not is_shift and not is_alt and key_lower == "v":
            clip_text = self.safe_clipboard_get()
            if clip_text and sniff_format(clip_text) == "csif":
                w = event.widget if isinstance(event.widget, tk.Widget) else self._get_active_text_widget()
                self._handle_editor_csif_paste(w, clip_text)
                return "break"
            return None  # Let standard paste proceed

        # 6. Whitelisted Application Shortcuts (return "break" on match)
        if is_ctrl and not is_alt:
            if not is_shift:
                if key_lower == "h":
                    self.on_show_replace()
                    return "break"
                elif key_lower == "s":
                    self.on_save_project()
                    return "break"
                elif key_lower == "o":
                    self.on_open_file()
                    return "break"
                elif key_lower == "f":
                    self.on_show_find()
                    return "break"
                elif key_lower == "n":
                    self.on_box_new()
                    return "break"
                elif key_lower == "z":
                    self.on_undo()
                    return "break"
                elif key_lower == "y":
                    self.on_redo()
                    return "break"
                elif key_lower == "t":
                    self.on_open_translator_assistant()
                    return "break"
                elif key_lower == "r":
                    self.on_insert_ruby()
                    return "break"
                elif key_lower == "b":
                    self._shortcut_wrap("[b]", "[/b]")
                    return "break"
                elif key_lower == "i":
                    self._shortcut_wrap("[i]", "[/i]")
                    return "break"
                elif key_lower == "u":
                    self._shortcut_wrap("[u]", "[/u]")
                    return "break"
                elif key_lower == "p":
                    self.on_insert_playername()
                    return "break"
                elif key_lower == "l":
                    self.on_toggle_lock_current_box()
                    return "break"
            else:  # is_shift
                if key_lower == "s":
                    self.on_inject()
                    return "break"
                elif key_lower == "z":
                    self.on_redo()
                    return "break"
                elif key_lower == "c":
                    self.on_copy_script()
                    return "break"
                elif key_lower == "v":
                    self.on_paste_cross_box()
                    return "break"
                elif key_lower == "t":
                    self.on_copy_ai_prompt()
                    return "break"
                elif key_lower == "i":
                    self.on_import_script()
                    return "break"
                elif key_lower == "e":
                    self.on_export_script()
                    return "break"

        return None

    def _show_csif_paste_chooser(self, clip_text: str) -> Optional[str]:
        """Display modal 4-way chooser dialog when CSIF content is pasted into an editor (Part C.4)."""
        t = self.theme
        dlg = tk.Toplevel(self)
        dlg.title("CSIF Script Detected")
        dlg.transient(self)
        dlg.resizable(False, False)
        dlg.configure(bg=t["bg_panel"])

        choice: List[Optional[str]] = [None]

        def _choose(val: Optional[str]) -> None:
            choice[0] = val
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        parsed = parse(clip_text)
        block_count = len(parsed.blocks)
        first_sp = ", ".join(
            (b.speaker if b.speaker else "Narration") for b in parsed.blocks[:3]
        )
        if block_count > 3:
            first_sp += f", ... (+{block_count - 3} more)"

        frame = tk.Frame(dlg, bg=t["bg_panel"], padx=16, pady=14)
        frame.pack(fill="both", expand=True)

        lbl_hdr = tk.Label(
            frame,
            text="Misora CSIF Script Detected in Clipboard",
            font=("Segoe UI", 11, "bold"),
            fg=t["misora_pink"],
            bg=t["bg_panel"],
        )
        lbl_hdr.pack(anchor="w", pady=(0, 6))

        info_txt = (
            f"The clipboard contains {block_count} structured dialogue block(s).\n"
            f"Speakers: {first_sp}\n\n"
            f"Please choose how you would like to apply this clipboard content:"
        )
        lbl_info = tk.Label(
            frame,
            text=info_txt,
            font=("Segoe UI", 9),
            fg=t["fg_text"],
            bg=t["bg_panel"],
            justify="left",
        )
        lbl_info.pack(anchor="w", pady=(0, 12))

        btn_box = tk.Frame(frame, bg=t["bg_panel"])
        btn_box.pack(fill="x", pady=(4, 0))

        btn_ins = tk.Button(
            btn_box,
            text="📥 Insert as New Boxes",
            font=("Segoe UI", 9, "bold"),
            bg=t["highlight_bg"],
            fg=best_contrast_fg(t["highlight_bg"]),
            relief="raised",
            bd=1,
            padx=10,
            pady=4,
            cursor="hand2",
            command=lambda: _choose("insert"),
        )
        btn_ins.pack(fill="x", pady=2)

        btn_rep = tk.Button(
            btn_box,
            text="🔄 Paste Across Boxes (Replace)",
            font=("Segoe UI", 9),
            bg=t["bg_editor"],
            fg=t["fg_text"],
            relief="raised",
            bd=1,
            padx=10,
            pady=4,
            cursor="hand2",
            command=lambda: _choose("replace"),
        )
        btn_rep.pack(fill="x", pady=2)

        btn_txt = tk.Button(
            btn_box,
            text="📝 Paste as Plain Text",
            font=("Segoe UI", 9),
            bg=t["bg_editor"],
            fg=t["fg_text"],
            relief="raised",
            bd=1,
            padx=10,
            pady=4,
            cursor="hand2",
            command=lambda: _choose("text"),
        )
        btn_txt.pack(fill="x", pady=2)

        btn_cancel = tk.Button(
            btn_box,
            text="❌ Cancel",
            font=("Segoe UI", 9),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            relief="groove",
            bd=1,
            padx=10,
            pady=4,
            cursor="hand2",
            command=lambda: _choose(None),
        )
        btn_cancel.pack(fill="x", pady=(4, 0))

        dlg.bind("<Escape>", lambda e: _choose(None))
        dlg.protocol("WM_DELETE_WINDOW", lambda: _choose(None))

        dlg.update_idletasks()
        try:
            pw = self.winfo_width()
            ph = self.winfo_height()
            px = self.winfo_rootx()
            py = self.winfo_rooty()
            dw = dlg.winfo_width()
            dh = dlg.winfo_height()
            dlg.geometry(f"+{px + max(0, (pw - dw) // 2)}+{py + max(0, (ph - dh) // 2)}")
        except Exception:
            pass

        try:
            dlg.grab_set()
            dlg.focus_set()
            self.wait_window(dlg)
        except Exception:
            pass

        return choice[0]

    def _handle_editor_csif_paste(self, widget: tk.Widget, clip_text: str) -> None:
        """Show 4-way chooser dialog when CSIF content is pasted into an editor (Part C.4)."""
        if self._is_glossary_armed():
            if has_glossary_envelope(clip_text):
                self.on_paste_glossary_response(script_text=clip_text, source_label="Editor Clipboard")
                return
            xu_findings = scan_xu003_text(clip_text, location="Editor Clipboard")
            if xu_findings:
                summary = format_xu003_summary(xu_findings)
                messagebox.showerror(
                    "Placeholder Leak Blocked",
                    f"Cannot paste text containing glossary placeholder tokens:\n\n{summary}",
                    parent=self,
                )
                return
        res = self._show_csif_paste_chooser(clip_text)
        if res == "insert":
            self.on_box_paste(confirm=False)
        elif res == "replace":
            self.on_paste_cross_box()
        elif res == "text":
            if isinstance(widget, tk.Text) and widget.winfo_exists():
                try:
                    sel = widget.tag_ranges("sel")
                    if sel:
                        widget.delete(sel[0], sel[1])
                except Exception:
                    pass
                widget.insert(tk.INSERT, clip_text)
                self._commit_widget_edit(widget)

    @staticmethod
    def _clamp_text_selection_before_eof(widget: tk.Text) -> None:
        """Clamp any selection ending at Tk's synthetic EOF sentinel newline back to end-1c."""
        sel_ranges = widget.tag_ranges("sel")
        if not sel_ranges:
            return
        if widget.compare("sel.last", "==", tk.END):
            sel_first = widget.index("sel.first")
            widget.tag_remove("sel", "1.0", tk.END)
            if widget.compare(sel_first, "<", "end-1c"):
                widget.tag_add("sel", sel_first, "end-1c")

    def _on_text_select_all(self, event: tk.Event) -> Optional[str]:
        """Select full Text contents excluding Tk's trailing sentinel newline (BUG-NEW-03)."""
        w = getattr(event, "widget", None)
        if not isinstance(w, tk.Text):
            return None
        try:
            if not w.winfo_exists():
                return "break"
            w.tag_remove("sel", "1.0", tk.END)
            if w.compare("1.0", "<", "end-1c"):
                w.tag_add("sel", "1.0", "end-1c")
            if str(w.cget("state")) != "disabled":
                w.mark_set(tk.INSERT, "end-1c")
                w.see(tk.INSERT)
        except tk.TclError:
            pass
        return "break"

    def _on_text_copy(self, event: tk.Event) -> Optional[str]:
        """Clamp EOF sentinel selection and copy via eager safe_clipboard_set (BUG-NEW-03/04)."""
        w = getattr(event, "widget", None)
        if not isinstance(w, tk.Text):
            return None
        try:
            if not w.winfo_exists():
                return "break"
            self._clamp_text_selection_before_eof(w)
            sel_ranges = w.tag_ranges("sel")
            if not sel_ranges:
                return "break"
            selected = w.get(sel_ranges[0], sel_ranges[1])
            self.safe_clipboard_set(selected)
        except tk.TclError:
            pass
        return "break"

    def _on_text_cut(self, event: tk.Event) -> Optional[str]:
        """Clamp EOF sentinel selection and cut via eager safe_clipboard_set (BUG-NEW-03/04)."""
        w = getattr(event, "widget", None)
        if not isinstance(w, tk.Text):
            return None
        try:
            if not w.winfo_exists():
                return "break"
            if str(w.cget("state")) == "disabled":
                return "break"
            self._clamp_text_selection_before_eof(w)
            sel_ranges = w.tag_ranges("sel")
            if not sel_ranges:
                return "break"
            selected = w.get(sel_ranges[0], sel_ranges[1])
            if self.safe_clipboard_set(selected) is not False:
                w.delete(sel_ranges[0], sel_ranges[1])
                w.see(tk.INSERT)
        except tk.TclError:
            pass
        return "break"

    def _bind_shortcuts(self) -> None:
        self.bind_class("MisoraShortcuts", "<KeyPress>", self._on_misora_shortcut)
        self.bind_class("Text", "<<SelectAll>>", self._on_text_select_all)
        self.bind_class("Text", "<<Copy>>", self._on_text_copy)
        self.bind_class("Text", "<<Cut>>", self._on_text_cut)
        for w in (
            getattr(self, "txt_dialogue", None),
            getattr(self, "entry_speaker", None),
            getattr(self, "txt_continuous", None),
            getattr(self, "txt_box0_summary", None),
            getattr(self, "entry_box0_title", None),
            getattr(self, "entry_box0_subtitle", None),
        ):
            if w is not None:
                self._install_shortcuts_bindtag(w)

        self.bind("<Control-o>", lambda e: self.on_open_file())
        self.bind("<Control-O>", lambda e: self.on_open_folder())
        self.bind("<Control-s>", lambda e: self.on_save_project())
        self.bind("<Control-Shift-S>", lambda e: (self.on_inject(), "break")[1])
        self.bind("<Control-Shift-s>", lambda e: (self.on_inject(), "break")[1])
        self.bind("<Control-Alt-s>", lambda e: (self.on_save(), "break")[1])
        self.bind("<Control-Alt-S>", lambda e: (self.on_save(), "break")[1])
        self.bind("<Control-q>", lambda e: self._on_app_exit())
        self.bind("<Control-r>", lambda e: self.on_insert_ruby())
        self.bind("<Control-R>", lambda e: self.on_insert_ruby())
        self.bind("<Control-p>", lambda e: self.on_insert_playername())
        self.bind_all("<Control-f>", self._on_ctrl_f)
        self.bind_all("<Control-F>", self._on_ctrl_shift_f)
        self.bind_all("<Control-h>", self._on_ctrl_h)
        self.bind_all("<Control-H>", self._on_ctrl_h)
        self.bind("<Control-z>", lambda e: (self.on_undo(), "break")[1])
        self.bind("<Control-Z>", lambda e: (self.on_undo(), "break")[1])
        self.bind("<Control-y>", lambda e: (self.on_redo(), "break")[1])
        self.bind("<Control-Y>", lambda e: (self.on_redo(), "break")[1])
        self.bind("<Control-Shift-Z>", lambda e: (self.on_redo(), "break")[1])
        self.bind("<Control-Shift-z>", lambda e: (self.on_redo(), "break")[1])
        self.bind("<Control-comma>", lambda e: self._open_options_dialog("appearance"))
        self.bind("<F1>", lambda e: "break" if vars(self).get("subtitle_session") else self._toggle_side_drawer("glossary"))
        self.bind("<F5>", lambda e: self.on_reload())
        self.bind("<F9>", lambda e: self.on_launch_datamine())
        self.bind("<Alt-Left>", lambda e: self.on_prev_box())
        self.bind("<Alt-Right>", lambda e: self.on_next_box())
        self.bind("<Alt-Up>", lambda e: self.on_prev_box())
        self.bind("<Alt-Down>", lambda e: self.on_next_box())
        self.bind("<Control-t>", lambda e: self.on_open_translator_assistant())
        self.bind("<Control-Shift-T>", lambda e: self.on_copy_ai_prompt())
        self.bind("<Control-Shift-t>", lambda e: self.on_copy_ai_prompt())
        self.bind("<Control-Shift-C>", lambda e: self.on_copy_script())
        self.bind("<Control-Shift-c>", lambda e: self.on_copy_script())
        self.bind("<Control-Shift-V>", lambda e: self.on_paste_cross_box())
        self.bind("<Control-Shift-v>", lambda e: self.on_paste_cross_box())
        self.bind("<Control-Shift-I>", lambda e: self.on_import_script())
        self.bind("<Control-Shift-i>", lambda e: self.on_import_script())
        self.bind("<Control-Shift-E>", lambda e: self.on_export_script())
        self.bind("<Control-Shift-e>", lambda e: self.on_export_script())
        self.bind("<Control-l>", lambda e: self.on_toggle_lock_current_box())
        self.bind("<Control-L>", lambda e: self.on_toggle_lock_current_box())
        self.bind("<Control-Alt-x>", lambda e: self.on_box_cut())
        self.bind("<Control-Alt-X>", lambda e: self.on_box_cut())
        self.bind("<Control-Alt-c>", lambda e: self.on_box_copy())
        self.bind("<Control-Alt-C>", lambda e: self.on_box_copy())
        self.bind("<Control-Alt-v>", lambda e: self.on_box_paste())
        self.bind("<Control-Alt-V>", lambda e: self.on_box_paste())
        self.bind("<Control-Alt-a>", lambda e: self.on_select_whole_story())
        self.bind("<Control-Alt-A>", lambda e: self.on_select_whole_story())
        self.bind("<Control-Alt-BackSpace>", lambda e: (self.on_delete_artificial_box(), "break")[1])
        self.bind("<F8>", lambda e: "break" if vars(self).get("subtitle_session") else self.on_translate_current_box())
        self.bind_class("Toplevel", "<Map>", self._on_toplevel_map_win_chrome, add="+")


    def _on_ctrl_h(self, _e: Optional[tk.Event] = None) -> str:
        """Bind_all handler for Ctrl+H (Find & Replace bar) returning 'break' (HYG-07)."""
        self.on_show_replace()
        return "break"

    def _on_ctrl_f(self, _e: Optional[tk.Event] = None) -> str:
        """Bind_all handler for Ctrl+F (Find bar) returning 'break'."""
        self.on_show_find()
        return "break"

    def _on_ctrl_shift_f(self, _e: Optional[tk.Event] = None) -> str:
        """Bind_all handler for Ctrl+Shift+F (Find in files) returning 'break'."""
        self.on_show_find_in_files()
        return "break"

    # -------------------------------------------------------------------------
    # Document Loading & Box Display (Page Mode + Continuous Stream Mode)
    # -------------------------------------------------------------------------
    def _clear_hidden_box0_widgets(self) -> None:
        """Clear stale Box 0 widgets and move focus off them when Box 0 is hidden/inactive (T-15)."""
        self._clear_widget_owners("box0")
        if hasattr(self, "var_box0_title"):
            try:
                self.var_box0_title.set("")
            except Exception:
                pass
        if hasattr(self, "var_box0_subtitle"):
            try:
                self.var_box0_subtitle.set("")
            except Exception:
                pass
        txt_sum = getattr(self, "txt_box0_summary", None)
        if txt_sum is not None:
            try:
                if txt_sum.winfo_exists():
                    txt_sum.delete("1.0", tk.END)
            except Exception:
                pass
        try:
            self._update_box0_char_counter()
        except Exception:
            pass
        box0_widgets = tuple(
            w for w in (
                getattr(self, "entry_box0_title", None),
                getattr(self, "entry_box0_subtitle", None),
                txt_sum,
            )
            if w is not None
        )
        if box0_widgets:
            try:
                focused = self.focus_get()
            except Exception:
                focused = None
            if focused in box0_widgets:
                target_w = None
                if not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get()):
                    dlg_w = getattr(self, "txt_dialogue", None)
                    try:
                        if dlg_w is not None and dlg_w.winfo_exists() and str(dlg_w.cget("state")) != "disabled":
                            target_w = dlg_w
                    except Exception:
                        target_w = None
                try:
                    if target_w is not None:
                        target_w.focus_set()
                    else:
                        self.focus_set()
                except Exception:
                    pass

    def _expected_widget_owner(self, kind: str) -> Optional[Tuple[Any, Any, str]]:
        """Return canonical (doc_id, box_uid_or_marker, file_path) for the active target of `kind`."""
        fp_key = str(getattr(self, "current_file_path", None) or "")
        session = vars(self).get("subtitle_session")
        if session:
            if kind == "subtitle" and session.doc.rows:
                return (id(session.doc), session.doc.rows[session.index].uid, fp_key)
            return None
        doc = getattr(self, "current_doc", None)
        if kind == "box0":
            if doc is not None and doc.has_metadata() and getattr(self, "is_box0_active", False):
                return (id(doc), "BOX0", fp_key)
            return None
        if kind in ("dialogue", "quick_edit", "speaker"):
            if getattr(self, "is_box0_active", False):
                return None
            if doc is not None:
                boxes = getattr(doc, "boxes", None)
                idx = getattr(self, "current_box_idx", -1)
                if not boxes or not (0 <= idx < len(boxes)):
                    return None
                return (id(doc), _get_box_uid(boxes[idx]), fp_key)
            if kind == "dialogue" and fp_key:
                return (None, "PLAIN_TEXT", fp_key)
            return None
        return None

    def _stamp_widget_owner(self, kind: str, owner: Optional[Tuple[Any, Any, str]]) -> None:
        """Record which document/box currently owns an editor widget's contents."""
        owners = getattr(self, "_widget_owners", None)
        if not isinstance(owners, dict):
            owners = {"dialogue": None, "box0": None, "quick_edit": None, "speaker": None}
            self._widget_owners = owners
        owners[kind] = owner

    def _clear_widget_owners(self, *kinds: str) -> None:
        """Invalidate ownership markers for the given widget kinds (or all if omitted)."""
        owners = getattr(self, "_widget_owners", None)
        if not isinstance(owners, dict):
            owners = {"dialogue": None, "box0": None, "quick_edit": None, "speaker": None}
            self._widget_owners = owners
        for k in (kinds if kinds else ("dialogue", "box0", "quick_edit", "speaker", "subtitle")):
            owners[k] = None

    def _widget_owner_matches(self, kind: str) -> bool:
        """Return True iff the widget's populated owner matches the active document/box."""
        owners = getattr(self, "_widget_owners", None)
        if not isinstance(owners, dict):
            return False
        expected = self._expected_widget_owner(kind)
        actual = owners.get(kind)
        if expected is None or actual is None:
            return False
        if actual == expected:
            return True
        # Same-document compatibility: if a caller updated current_box_idx directly and
        # explicitly edited txt_dialogue or txt_quick_edit (edit_modified() == True) on the
        # SAME document, permit the commit while still rejecting cross-file or unrendered widgets.
        if kind in ("dialogue", "quick_edit") and actual[0] == expected[0] and actual[2] == expected[2]:
            w = getattr(self, "txt_dialogue" if kind == "dialogue" else "txt_quick_edit", None)
            if w is not None:
                try:
                    if w.winfo_exists() and bool(w.edit_modified()):
                        return True
                except Exception:
                    pass
        return False

    def _flush_active_widget(self) -> bool:
        """Explicitly resolve the active editor widget and commit any pending edits (S1/S3).

        Returns True if flushed cleanly or no active widget, False on commit failure.
        """
        if getattr(self, "current_file_path", None) is None:
            return True

        if vars(self).get("subtitle_session"):
            workspace = vars(self).get("_subtitle_workspace")
            return workspace is None or workspace.flush_pending_edits()

        self._flush_quick_edit_session()
        widget = None
        is_cont = bool(getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
        cards = getattr(self, "_card_widgets", {})

        if is_cont:
            if getattr(self, "current_doc", None) is None:
                candidate = getattr(self, "txt_continuous", None)
                if candidate is not None and candidate.winfo_exists():
                    widget = candidate
            # Technique A txt_all_script is read-only; still flush entry_speaker below if focused
        else:
            if getattr(self, "is_box0_active", False):
                candidate = getattr(self, "txt_box0_summary", None)
                if candidate is not None and candidate.winfo_exists() and self._widget_owner_matches("box0"):
                    widget = candidate
            else:
                candidate = getattr(self, "txt_dialogue", None)
                if candidate is not None and candidate.winfo_exists() and self._widget_owner_matches("dialogue"):
                    widget = candidate

        if widget is not None:
            try:
                self._commit_widget_edit(widget)
            except Exception as e:
                self.logger.exception("Failed to flush pending edit:", e)
                messagebox.showerror("Edit Commit Error", f"Could not preserve the current edit:\n{e}")
                return False

        try:
            focused = self.focus_get() if hasattr(self, "focus_get") else None
            if focused == getattr(self, "entry_speaker", None) or self._is_widget_in_speaker_popup(focused):
                self._close_speaker_autocomplete()
                if self._widget_owner_matches("speaker"):
                    self._commit_speaker_edit(source="flush")
        except Exception:
            pass
        return True

    @staticmethod
    def _norm_meta_path_key(fp: Optional[Union[str, Path]]) -> str:
        """Normalize file paths identically to ImportFromXUATDialog._norm_file_str."""
        if not fp:
            return ""
        try:
            return os.path.normcase(os.path.normpath(str(Path(fp).resolve())))
        except Exception:
            return os.path.normcase(os.path.abspath(str(fp)))

    def _extract_or_compute_bundle_fingerprint(
        self, doc: Any, file_path: Path
    ) -> Optional[FileFingerprint]:
        """Return stamped FileFingerprint from doc or safely compute from disk if available."""
        stamped = getattr(doc, "_source_fingerprint", None)
        if isinstance(stamped, FileFingerprint):
            return stamped
        try:
            p = Path(file_path)
            if p.is_file():
                return compute_file_fingerprint(p)
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.warning(
                    "File I/O",
                    f"Could not compute bundle fingerprint for '{file_path}': {exc}",
                )
        return None

    @staticmethod
    def _is_lipsync_doc(doc: Any) -> bool:
        """Return True when *doc* is a LipSyncOthersDocument (capability-based)."""
        return doc is not None and (
            isinstance(doc, LipSyncOthersDocument)
            or getattr(doc, "doc_kind", "") == "lipsync_others"
        )

    @classmethod
    def _lipsync_context_tag(cls, doc: Any) -> str:
        """Return read-only UI speaker context tag such as '[lipsync_love_1001]'."""
        meta = getattr(doc, "meta", None)
        asset_name = str(getattr(meta, "asset_name", "") or "").strip()
        if not asset_name:
            fn = str(getattr(meta, "filename", "") or "").strip()
            asset_name = Path(fn).stem if fn else "lipsync"
        return f"[{asset_name}]"

    @staticmethod
    def _snapshot_box(box: Any) -> BoxSnapshot:
        """Return a BoxSnapshot for either ADV Box or LipSyncBox."""
        snap_fn = getattr(box, "snapshot", None)
        if callable(snap_fn):
            return snap_fn()
        return BoxSnapshot.from_box(box)

    @staticmethod
    def _doc_checkpoint_content(doc: Any, plain_text: str = "") -> str:
        """Return deterministic checkpoint content string for StoryDocument, LipSyncOthersDocument, or plain text."""
        if doc is None:
            return plain_text
        if getattr(doc, "doc_kind", None) == "movie_subtitle":
            return doc.canonical_checkpoint_digest()
        if callable(getattr(doc, "to_checkpoint_text", None)):
            return doc.to_checkpoint_text()
        return doc.to_v2_text()

    @classmethod
    def _load_supported_bundle(
        cls, file_path: Path
    ) -> Tuple[Any, Any, Any, str, str]:
        """Load ADV StoryDocument first (preserving legacy load_bundle_story monkey-patches),
        falling back to MonoBehaviours ONLY on NoTextAssetBundleError.
        """
        try:
            doc, env, obj, asset_name = load_bundle_story(file_path)
            return doc, env, obj, asset_name, "story"
        except NoTextAssetBundleError:
            try:
                doc, env, obj, asset_name, _fp = load_bundle_lipsync_with_fingerprint(
                    file_path, require_japanese=False
                )
                return doc, env, obj, asset_name, "lipsync_others"
            except MonoBehaviourNotFoundError:
                doc, env, obj, asset_name, _fp = load_bundle_subtitle_with_fingerprint(file_path)
                return doc, env, obj, asset_name, "movie_subtitle"

    def _save_bundle_for_doc(
        self,
        env: Any,
        obj: Any,
        doc: Any,
        out_path: Union[str, Path],
        *,
        backup_dir: Optional[Path] = None,
        expected_source_sha256: Optional[str] = None,
    ) -> int:
        """Dispatch verified atomic bundle save by document kind."""
        if getattr(doc, "doc_kind", None) == "movie_subtitle":
            return save_bundle_subtitle(env, obj, doc, out_path, backup_dir=backup_dir,
                                        expected_source_sha256=expected_source_sha256)
        if self._is_lipsync_doc(doc):
            return save_bundle_lipsync(
                env,
                obj,
                doc,
                out_path,
                backup_dir=backup_dir,
                expected_source_sha256=expected_source_sha256,
            )
        return save_bundle_story(
            env,
            obj,
            doc,
            out_path,
            backup_dir=backup_dir,
            expected_source_sha256=expected_source_sha256,
        )

    def _sync_speaker_controls_for_doc(self, doc: Any, box: Any) -> None:
        """Set speaker entry/dropdown state and display text for the active document/box.

        For LipSyncOthersDocument, disables entry_speaker and shows read-only context tag
        (e.g. '[lipsync_love_1001]') while keeping box.speaker == '' in model/CSIF/XUAT.
        """
        is_ls = self._is_lipsync_doc(doc)
        sp_state = "disabled" if is_ls else "normal"
        if hasattr(self, "entry_speaker"):
            self.entry_speaker.config(state=sp_state)
        if hasattr(self, "btn_speaker_dropdown"):
            self.btn_speaker_dropdown.config(state=sp_state)
        if hasattr(self, "speaker_var"):
            self.speaker_var.set(self._lipsync_context_tag(doc) if is_ls else box.speaker)
            if not is_ls:
                self._stamp_widget_owner("speaker", self._expected_widget_owner("speaker"))
            else:
                self._clear_widget_owners("speaker")

    def _reject_unsupported_structural_op(self, op_label: str) -> bool:
        """Fail closed with user feedback when doc disables structural edits. Returns True if blocked."""
        doc = getattr(self, "current_doc", None)
        if doc is not None and not bool(getattr(doc, "supports_structural_edits", True)):
            msg = f"{op_label} is not supported for LipSyncOthers bundles."
            if hasattr(self, "show_toast"):
                self.show_toast(msg)
            if hasattr(self, "set_status"):
                self.set_status(msg, is_error=True)
            return True
        return False

    def _refresh_entry_source_fingerprint(
        self, entry: Optional[Dict[str, Any]], file_path: Path
    ) -> Optional[FileFingerprint]:
        """Refresh entry['source_fingerprint'] after bundle write/reload without failing save."""
        fp: Optional[FileFingerprint] = None
        try:
            p = Path(file_path)
            if p.is_file():
                fp = compute_file_fingerprint(p)
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.warning(
                    "File I/O",
                    f"Could not refresh bundle fingerprint for '{file_path}': {exc}",
                )
            fp = None
        if isinstance(entry, dict):
            entry["source_fingerprint"] = fp
        return fp

    def _get_artificial_box_registry_path(self) -> Path:
        """Return app-local SHA-256 artificial-box registry path alongside CONFIG_PATH."""
        return Path(CONFIG_PATH).parent / "misora_artificial_boxes.json"

    def _get_file_sha256_safe(self, file_path: Path, entry: Optional[Dict[str, Any]] = None) -> str:
        """Reuse entry source_fingerprint SHA-256 when present, else compute safely."""
        if isinstance(entry, dict):
            fp_obj = entry.get("source_fingerprint")
            sha = getattr(fp_obj, "sha256", None)
            if isinstance(sha, str) and sha:
                return sha
        try:
            p = Path(file_path)
            if p.is_file():
                return compute_file_fingerprint(p).sha256
        except Exception:
            pass
        return ""

    def open_file(self, file_path: Union[str, Path], reload_from_disk: bool = False, refresh_ui: bool = True) -> bool:
        """Open and display a .unity3d bundle or plain-text script file."""
        file_path = Path(file_path).resolve()
        if not file_path.is_file():
            self.logger.error("File I/O", f"Cannot find file: {file_path}")
            messagebox.showerror("File Error", f"Cannot find file: {file_path}")
            return False

        staged = None
        ext = file_path.suffix.lower()

        # Cache-hit switches do not need a disk load, but still flush the old
        # editor context after staging/target resolution succeeds.
        cache_k = (
            self._find_open_doc_key(file_path)
            if hasattr(self, "_find_open_doc_key")
            else (file_path if file_path in self.open_documents else None)
        )
        if not reload_from_disk and cache_k is not None and cache_k in self.open_documents:
            entry = self.open_documents[cache_k]
            staged = {
                "kind": "cache",
                "entry": entry,
                "doc": entry.get("doc"),
                "env": entry.get("env"),
                "obj": entry.get("obj"),
                "is_bundle": entry.get("is_bundle", False),
                "dirty": entry.get("dirty", False),
                "plain_text": entry.get("plain_text", ""),
                "status": f"Switched to {file_path.name}",
            }
        elif ext in (".unity3d", ".asset"):
            try:
                doc, env, obj, asset_name, bundle_kind = self._load_supported_bundle(file_path)
                fp = self._extract_or_compute_bundle_fingerprint(doc, file_path)
                sub = SubtitleSession(doc) if bundle_kind == "movie_subtitle" else None
                count = len(doc.rows) if sub else len(doc.boxes)
                unit_label = "subtitle cues" if sub else "editable rows" if bundle_kind == "lipsync_others" else "dialogue boxes"
                staged = {
                    "kind": "bundle",
                    "doc": None if sub else doc,
                    "env": env,
                    "obj": obj,
                    "asset_name": asset_name,
                    "is_bundle": True,
                    "dirty": False,
                    "plain_text": "",
                    "status": (
                        f"Loaded Bundle: {file_path.name} ({asset_name}) | "
                        f"Size: {file_path.stat().st_size / 1024:.1f} KB | "
                        f"{count} {unit_label}"
                    ),
                    "cache": {
                        "subtitle": sub,
                        "doc": None if sub else doc,
                        "env": env,
                        "obj": obj,
                        "is_bundle": True,
                        "dirty": False,
                        "plain_text": "",
                        "boxes_count": 0 if sub else count,
                        "source_fingerprint": fp,
                    },
                }
            except UnsupportedLipSyncBundleError as e:
                self.logger.warning("File I/O", f"Unsupported LipSyncOthers bundle '{file_path.name}': {e}")
                messagebox.showerror("Unsupported LipSyncOthers Bundle", f"Cannot open '{file_path.name}' for editing:\n{e}")
                return False
            except Exception as e:
                self.logger.exception(f"Failed to open bundle '{file_path.name}':", e)
                messagebox.showerror("Bundle Load Error", f"Failed to open '{file_path.name}':\n{e}")
                return False
        else:
            try:
                decoded = read_text_file_strictly(file_path)
                content = decoded.text
                if content.startswith("#!priconne-story"):
                    doc = StoryDocument.from_v2_text(content)
                    staged = {
                        "kind": "v2",
                        "doc": doc,
                        "env": None,
                        "obj": None,
                        "is_bundle": False,
                        "dirty": False,
                        "plain_text": "",
                        "status": f"Loaded Script: {file_path.name} | {len(doc.boxes)} dialogue boxes",
                        "cache": {
                            "doc": doc,
                            "env": None,
                            "obj": None,
                            "is_bundle": False,
                            "dirty": False,
                            "plain_text": "",
                            "boxes_count": len(doc.boxes),
                            "encoding": decoded.encoding,
                            "has_bom": decoded.has_bom,
                            "newline": decoded.newline,
                        },
                    }
                else:
                    staged = {
                        "kind": "text",
                        "doc": None,
                        "env": None,
                        "obj": None,
                        "is_bundle": False,
                        "dirty": False,
                        "plain_text": content,
                        "status": f"Opened Text File: {file_path.name}",
                        "cache": {
                            "doc": None,
                            "env": None,
                            "obj": None,
                            "is_bundle": False,
                            "dirty": False,
                            "plain_text": content,
                            "boxes_count": 0,
                            "encoding": decoded.encoding,
                            "has_bom": decoded.has_bom,
                            "newline": decoded.newline,
                        },
                    }
            except Exception as e:
                self.logger.exception(f"Failed to read '{file_path.name}':", e)
                messagebox.showerror("File Load Error", f"Failed to read '{file_path.name}':\n{e}")
                return False

        # Flush the previous context only after the target is ready. Resolve
        # the actual editor widget explicitly; focus must not decide this switch.
        if not self._flush_active_widget():
            if staged["kind"] == "bundle":
                dispose_unity_env(staged["env"])
            return False

        self._save_active_document_state()
        self._exit_raw_edit_mode(refresh=False)
        if hasattr(self, "_cancel_mtl_box_requests"):
            self._cancel_mtl_box_requests()
        if hasattr(self, "_cancel_mtl_all_batch"):
            self._cancel_mtl_all_batch()

        doc = staged["doc"]
        self.subtitle_session = (staged.get("entry") or staged.get("cache") or {}).get("subtitle")
        is_bundle = staged["is_bundle"]
        plain_text = staged["plain_text"]

        self.current_file_path = file_path
        self._clear_widget_owners()
        self._qe_session = None
        self._qe_stale = True
        self._speaker_ac_user_typed = False
        if hasattr(self, "_reset_speaker_pin"):
            self._reset_speaker_pin(notify=False)
        if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "set_active_file"):
            self.undo_journal.set_active_file(str(file_path))
        self.current_doc = doc
        self.current_unity_env = staged["env"]
        self.current_text_obj = staged["obj"]
        self.is_bundle_file = is_bundle
        self._plain_text_content = plain_text
        self._as_highlighted_idx = None

        if staged["kind"] == "cache":
            entry = staged["entry"]
            if not entry.get("glossary_lifetime_id"):
                entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
            self._active_doc_lifetime_id = str(entry["glossary_lifetime_id"])
            self.is_dirty = bool(entry.get("dirty", False))
            self.current_box_idx = int(entry.get("current_box_idx", 0))
            self.is_box0_active = bool(entry.get("is_box0_active", False))
            raw_sel = entry.get("selected_boxes", set())
            if isinstance(raw_sel, (set, list, tuple)):
                doc_len = len(doc.boxes) if (doc is not None and getattr(doc, "boxes", None)) else 0
                has_meta = bool(doc is not None and callable(getattr(doc, "has_metadata", None)) and doc.has_metadata())
                self._selected_boxes = {
                    int(i) for i in raw_sel
                    if isinstance(i, int) and ((i == -1 and has_meta) or (0 <= i < doc_len))
                }
            else:
                self._selected_boxes = set()
            self._reset_as_selection_anchor()
            self._locked_box_uids = set(entry.get("locked_box_uids", set()))
            self._modified_box_uids = set(entry.get("modified_box_uids", set()))
            self._original_jp_by_uid = dict(entry.get("original_jp_by_uid", {}))
            meta_key = self._norm_meta_path_key(file_path)
            if meta_key and meta_key not in self._original_metadata_by_path:
                orig_m = entry.get("original_metadata")
                if isinstance(orig_m, dict):
                    self._original_metadata_by_path[meta_key] = dict(orig_m)
        else:
            self.current_box_idx = 0
            self.is_box0_active = False
            self._selected_boxes = set()
            self._reset_as_selection_anchor()
            self.is_dirty = staged["dirty"]
            self._locked_box_uids = set()
            self._modified_box_uids = set()
            staged_cache = staged.get("cache")
            if isinstance(doc, StoryDocument) and doc.boxes:
                try:
                    open_sha = self._get_file_sha256_safe(file_path, staged_cache)
                    if open_sha:
                        restore_artificial_box_tags(
                            self._get_artificial_box_registry_path(),
                            open_sha,
                            doc,
                            is_bundle=is_bundle,
                        )
                        doc._adv_lifetime = object()
                except Exception as exc:
                    if getattr(self, "logger", None):
                        self.logger.warning(
                            "PA-04",
                            f"Could not restore artificial-box registry for '{file_path.name}': {exc}",
                        )
            self._original_jp_by_uid = (
                {
                    _get_box_uid(b): b.clean_text
                    for i, b in enumerate(doc.boxes)
                    if _get_box_uid(b) is not None and not is_artificial_box(doc, i)
                }
                if doc is not None and doc.boxes
                else {}
            )
            new_lifetime_id = self._new_doc_lifetime_id()
            self._active_doc_lifetime_id = new_lifetime_id
            if staged_cache is not None:
                staged_cache["glossary_lifetime_id"] = new_lifetime_id
                staged_cache["current_box_idx"] = 0
                staged_cache["is_box0_active"] = False
                staged_cache["selected_boxes"] = set()
                staged_cache["locked_box_uids"] = set()
                staged_cache["modified_box_uids"] = set()
                staged_cache["original_jp_by_uid"] = dict(self._original_jp_by_uid)
        if not self.is_box0_active and hasattr(self, "_clear_hidden_box0_widgets"):
            self._clear_hidden_box0_widgets()

        if staged["kind"] != "cache":
            # Dispose prior UnityPy environment and prune prior caches BEFORE registering new JP keys (MAP-028 / MAP-029)
            prior_k = (
                self._find_open_doc_key(file_path)
                if hasattr(self, "_find_open_doc_key")
                else (file_path if file_path in self.open_documents else None)
            )
            if reload_from_disk and prior_k is not None and prior_k in self.open_documents:
                prior_entry = self.open_documents.pop(prior_k)
                if self.subtitle_session or prior_entry.get("subtitle"):
                    self.undo_journal.prune_file(str(prior_k))
                if isinstance(prior_entry, dict):
                    self._invalidate_glossary_lifetime(prior_entry.get("glossary_lifetime_id"))
                    prior_doc = prior_entry.get("doc")
                    prior_jp_uids = (
                        list(prior_entry.get("original_jp_by_uid", {}).keys())
                        if isinstance(prior_entry.get("original_jp_by_uid"), dict)
                        else ()
                    )
                    if hasattr(self, "_prune_document_caches"):
                        self._prune_document_caches(prior_k, prior_doc, extra_uids=prior_jp_uids)
                    if prior_entry.get("env"):
                        dispose_unity_env(prior_entry["env"])
                    prior_entry.clear()

        if doc is not None and doc.boxes:
            self.current_box_idx = max(0, min(self.current_box_idx, len(doc.boxes) - 1))
            self._locked_boxes = {i for i, b in enumerate(doc.boxes) if _get_box_uid(b) in self._locked_box_uids}
            self._modified_boxes = {i for i, b in enumerate(doc.boxes) if _get_box_uid(b) in self._modified_box_uids}
            self._original_box_texts = {i: self._original_jp_by_uid.get(_get_box_uid(b), "") for i, b in enumerate(doc.boxes)}
            if staged["kind"] == "cache":
                # Never backfill missing UIDs from b.clean_text on cache-hit tab switch (MAP-029)
                if hasattr(self, "sync_manager") and self.sync_manager is not None:
                    for b in doc.boxes:
                        b_uid = _get_box_uid(b)
                        if b_uid is not None and b_uid in self._original_jp_by_uid:
                            jp_txt = self._original_jp_by_uid[b_uid]
                            if jp_txt:
                                self.sync_manager.register_jp_key(b_uid, jp_txt)
            else:
                for i, b in enumerate(doc.boxes):
                    if is_artificial_box(doc, i):
                        continue
                    b_uid = _get_box_uid(b)
                    if b_uid is not None:
                        if b_uid not in self._original_jp_by_uid:
                            self._original_jp_by_uid[b_uid] = b.clean_text
                        if hasattr(self, "sync_manager") and self.sync_manager is not None:
                            self.sync_manager.register_jp_key(b_uid, self._original_jp_by_uid[b_uid])
        else:
            self.current_box_idx = 0
            self._locked_boxes = set()
            self._modified_boxes = set()
            self._original_box_texts = {}

        if hasattr(self, "recent_files"):
            if file_path in self.recent_files:
                self.recent_files.remove(file_path)
        else:
            self.recent_files = []
        self.recent_files.insert(0, file_path)
        self.recent_files = self.recent_files[:15]
        self.last_opened_dir = file_path.parent
        self.title(self._build_window_title())

        if staged["kind"] == "cache":
            entry = staged["entry"]
            if not entry.get("glossary_lifetime_id"):
                entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
            self._active_doc_lifetime_id = str(entry["glossary_lifetime_id"])
            self.is_dirty = bool(entry.get("dirty", False))
        else:
            if doc is not None and isinstance(staged.get("cache"), dict):
                from core.raw_text_snapshot import capture_raw_text_snapshot
                staged["cache"]["raw_text_snapshot"] = capture_raw_text_snapshot(doc)
            self.open_documents[file_path] = staged["cache"]
            # Q-08: Record immutable original Box 0 metadata snapshot after cache pruning
            meta_key = self._norm_meta_path_key(file_path)
            if meta_key and isinstance(staged.get("cache"), dict):
                orig_m = (
                    dict(doc.get_metadata() or {})
                    if doc is not None and callable(getattr(doc, "get_metadata", None))
                    else {}
                )
                staged["cache"]["original_metadata"] = dict(orig_m)
                self._original_metadata_by_path[meta_key] = dict(orig_m)
            # Record a fresh saved-state checkpoint for newly loaded documents
            self._record_saved_checkpoint(file_path, self.subtitle_session.doc if self.subtitle_session else doc, plain_text)

        if refresh_ui:
            self._sync_preview_toggle_availability()
            self._update_views()
            self._dirty_state_changed()
            self._sync_edit_menu_states()
            self.lbl_status.config(text=staged["status"])

        if staged["kind"] == "bundle":
            self.logger.info(
                "File I/O",
                f"Opened bundle '{file_path}' (asset={staged['asset_name']}, rows={count})",
            )
        elif staged["kind"] == "v2":
            self.logger.info("File I/O", f"Opened v2 script '{file_path}' (boxes={len(doc.boxes)})")
        elif staged["kind"] == "text":
            self.logger.info("File I/O", f"Opened plain text file '{file_path}' ({len(plain_text)} chars)")
        return True

    def _update_views(self) -> None:
        """Update Game Display View (Page or Continuous, Raw or Compiled Preview) and Raw AST View."""
        if getattr(self, "_adv_projection", None) and self._adv_projection[0] is not self.current_doc:
            self._adv_projection = None
        if self._current_adv_state() is None:
            self._clear_dialogue_estimate()
        if vars(self).get("subtitle_session"):
            if vars(self).get("_subtitle_workspace") is None:
                from ui.subtitle_editor import SubtitleWorkspaceController
                self._subtitle_workspace = SubtitleWorkspaceController(self)
            self._subtitle_workspace.show(self.subtitle_session)
            sync_box_actions(self)
            return
        if vars(self).get("_subtitle_workspace"):
            self._subtitle_workspace.hide()
        self._update_empty_state_visibility()
        self._sync_preview_toggle_availability()
        self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        if hasattr(self, "_sync_raw_edit_buttons"):
            self._sync_raw_edit_buttons()
        compiled = self.var_preview_compiled.get()
        if hasattr(self, "_update_quick_edit_tab_visibility"):
            self._update_quick_edit_tab_visibility()
        if hasattr(self, "_refresh_raw_text_panel"):
            self._refresh_raw_text_panel()

        if not self.current_doc:
            if hasattr(self, "panel_box0_metadata") and self._is_widget_packed(self.panel_box0_metadata):
                self.panel_box0_metadata.pack_forget()
            self._clear_hidden_box0_widgets()
            self._hide_dialogue_preview_and_restore_editor()
            self._clear_card_registry()  # S4: prune stale card refs on plain-text / empty state
            self.speaker_var.set("")
            sync_pa01_nav_capsule(self, 0, 0, False)
            update_voice_cue_badge(self, "", 0)

            self.txt_dialogue.config(state="normal")
            self.txt_dialogue.delete("1.0", tk.END)
            self._clear_widget_owners("box0", "quick_edit", "speaker")
            if compiled:
                self._insert_compiled_ngui_text(self.txt_dialogue, "1.0", self._plain_text_content)
                self.txt_dialogue.config(state="disabled")
                self._clear_widget_owners("dialogue")
            else:
                self.txt_dialogue.insert("1.0", self._plain_text_content)
                self._highlight_ngui_tags()
                self._highlight_dialogue_matches()
                self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
            self._auto_resize_dialogue_box()

            self.txt_continuous.config(state="normal")
            self.txt_continuous.delete("1.0", tk.END)
            if compiled:
                self._insert_compiled_ngui_text(self.txt_continuous, "1.0", self._plain_text_content)
                self.txt_continuous.config(state="disabled")
            else:
                self.txt_continuous.insert("1.0", self._plain_text_content)
                self._highlight_ngui_tags()
                self._highlight_continuous_matches()

            try:
                self.txt_raw.config(state="normal")
                self.txt_raw.delete("1.0", tk.END)
                if self.current_file_path:
                    self.txt_raw.insert("1.0", f"(Plain text file: {self.current_file_path})")
            finally:
                self.txt_raw.config(state="disabled")
            self._refresh_mtl_drawer_box()
            if hasattr(self, "_refresh_quick_edit_pane"):
                self._refresh_quick_edit_pane()
            self._sync_edit_menu_states()
            return

        if not self.current_doc.boxes:
            self._clear_widget_owners()
            if hasattr(self, "panel_box0_metadata") and self._is_widget_packed(self.panel_box0_metadata):
                self.panel_box0_metadata.pack_forget()
            self._clear_hidden_box0_widgets()
            self._hide_dialogue_preview_and_restore_editor()
            self.speaker_var.set("")
            update_voice_cue_badge(self, "", 0)
            self.txt_dialogue.config(state="normal")
            self.txt_dialogue.delete("1.0", tk.END)
            self.txt_continuous.config(state="normal")
            self.txt_continuous.delete("1.0", tk.END)
            try:
                self.txt_raw.config(state="normal")
                self.txt_raw.delete("1.0", tk.END)
            finally:
                self.txt_raw.config(state="disabled")
            sync_pa01_nav_capsule(self, 0, 0, False)
            self._auto_resize_dialogue_box()
            self._refresh_mtl_drawer_box()
            if hasattr(self, "_refresh_quick_edit_pane"):
                self._refresh_quick_edit_pane()
            self._sync_edit_menu_states()
            return

        if self.is_box0_active:
            if not self.current_doc or not self.current_doc.has_metadata():
                self.is_box0_active = False
                self._sync_preview_toggle_availability()
                compiled = self.var_preview_compiled.get()
            else:
                self._update_top_header_title()
                total_boxes = len(self.current_doc.boxes)
                self.speaker_var.set("")
                if hasattr(self, "entry_speaker"):
                    self.entry_speaker.config(state="disabled")
                if hasattr(self, "btn_speaker_dropdown"):
                    self.btn_speaker_dropdown.config(state="disabled")
                sync_pa01_nav_capsule(self, 0, total_boxes, True)
                update_voice_cue_badge(self, "", 0)
                if hasattr(self, "btn_lock_box") and self.btn_lock_box.winfo_exists():
                    lock_bg = self.theme["bg_panel"]
                    lock_fg = best_contrast_fg(lock_bg, self.theme["fg_text"], "#ffffff")
                    ico_lock = load_pa01_icon(self, "lock_open", bg_hex=lock_bg, size=(18, 18))
                    lock_kw = {"text": "🔓", "bg": lock_bg, "fg": lock_fg, "bd": 0, "relief": "flat", "highlightthickness": 0}
                    if ico_lock is not None:
                        lock_kw["image"] = ico_lock
                        lock_kw["compound"] = "none"
                        self.btn_lock_box._pa01_icon_ref = ico_lock
                    self.btn_lock_box.config(**lock_kw)
                if hasattr(self, "btn_prev"):
                    self.btn_prev.config(state="disabled")
                if hasattr(self, "btn_next"):
                    self.btn_next.config(state="normal" if total_boxes > 0 else "disabled")

                if self.var_continuous_view.get():
                    self._clear_widget_owners()
                    self._render_continuous_view()
                    self._focus_continuous_box(-1, move_cursor=True)
                else:
                    self._clear_widget_owners("dialogue", "speaker", "quick_edit")
                    if hasattr(self, "dialogue_preview_canvas") and self._is_widget_packed(self.dialogue_preview_canvas):
                        self.dialogue_preview_canvas.pack_forget()
                    if hasattr(self, "clean_editor_row") and self._is_widget_packed(self.clean_editor_row):
                        self.clean_editor_row.pack_forget()
                    if hasattr(self, "ruler_clean") and self._is_widget_packed(self.ruler_clean):
                        self.ruler_clean.pack_forget()
                    if hasattr(self, "panel_box0_metadata") and not self._is_widget_packed(self.panel_box0_metadata):
                        self.panel_box0_metadata.pack(fill="both", expand=True)
                    sync_select_box_placement(self)

                    meta = self.current_doc.get_metadata()
                    self.var_box0_title.set(meta.get("title", ""))
                    self.var_box0_subtitle.set(meta.get("subtitle", ""))
                    self.txt_box0_summary.delete("1.0", tk.END)
                    self.txt_box0_summary.insert("1.0", meta.get("summary", ""))
                    self._stamp_widget_owner("box0", self._expected_widget_owner("box0"))
                    self._update_box0_char_counter()
                    self.gd_canvas.yview_moveto(0.0)
                    dual = getattr(self, "_dual_view_controller", None)
                    if dual is not None:
                        dual.refresh_source()

                self._update_raw_view()
                self._update_char_overflow_indicator()
                if hasattr(self, "_refresh_quick_edit_pane"):
                    self._refresh_quick_edit_pane()
                if hasattr(self, "_translator_dialog") and self._translator_dialog and self._translator_dialog.winfo_exists():
                    self._translator_dialog.refresh_box()
                if hasattr(self, "_refresh_raw_text_panel"):
                    self._refresh_raw_text_panel()
                self._sync_edit_menu_states()
                return

        if hasattr(self, "panel_box0_metadata") and self._is_widget_packed(self.panel_box0_metadata):
            self.panel_box0_metadata.pack_forget()
        self._clear_hidden_box0_widgets()
        if compiled and not self.var_continuous_view.get():
            if hasattr(self, "clean_editor_row") and self._is_widget_packed(self.clean_editor_row):
                self.clean_editor_row.pack_forget()
            if hasattr(self, "ruler_clean") and self._is_widget_packed(self.ruler_clean):
                self.ruler_clean.pack_forget()
            if hasattr(self, "dialogue_preview_canvas") and not self._is_widget_packed(self.dialogue_preview_canvas):
                self.dialogue_preview_canvas.pack(fill="both", expand=True)
        else:
            self._hide_dialogue_preview_and_restore_editor()

        total_boxes = len(self.current_doc.boxes)
        self.current_box_idx = max(0, min(self.current_box_idx, total_boxes - 1))
        box = self.current_doc.boxes[self.current_box_idx]

        self._sync_speaker_controls_for_doc(self.current_doc, box)
        self._speaker_ac_user_typed = False
        sync_pa01_nav_capsule(self, self.current_box_idx, total_boxes, False)
        if hasattr(self, "lbl_voice_cue"):
            update_voice_cue_badge(self, box.voice_cue, len(box.segs))
        if hasattr(self, "lbl_segs_badge"):
            self.lbl_segs_badge.config(text="")

        if hasattr(self, "btn_lock_box") and self.btn_lock_box.winfo_exists():
            is_locked = self.current_box_idx in self._locked_boxes
            lock_bg = self.theme["accent_yellow"] if is_locked else self.theme["bg_panel"]
            lock_fg = best_contrast_fg(lock_bg, self.theme["fg_text"], "#ffffff")
            ico_lock = load_pa01_icon(self, "lock_closed" if is_locked else "lock_open", bg_hex=lock_bg, size=(18, 18))
            lock_kw = {
                "text": "🔒" if is_locked else "🔓",
                "bg": lock_bg,
                "fg": lock_fg,
                "bd": 0,
                "relief": "flat",
                "highlightthickness": 0,
            }
            if ico_lock is not None:
                lock_kw["image"] = ico_lock
                lock_kw["compound"] = "none"
                self.btn_lock_box._pa01_icon_ref = ico_lock
            self.btn_lock_box.config(**lock_kw)

        if hasattr(self, "btn_prev"):
            can_prev = (self.current_box_idx > 0) or (self.current_doc and self.current_doc.has_metadata())
            self.btn_prev.config(state="normal" if can_prev else "disabled")
        if hasattr(self, "btn_next"):
            self.btn_next.config(state="normal" if self.current_box_idx < total_boxes - 1 else "disabled")

        if self.var_continuous_view.get():
            self._clear_widget_owners("dialogue")
            self._render_continuous_view()
            self._focus_continuous_box(self.current_box_idx, move_cursor=True)
            dual = getattr(self, "_dual_view_controller", None)
            if dual is not None and getattr(dual, "active", False):
                dual._sync_pool_cards()
        elif compiled:
            self._clear_widget_owners("dialogue")
            self._render_dialogue_preview_frame(box.speaker, box.clean_text)
            self.gd_canvas.yview_moveto(0.0)
            self.gd_inner.update_idletasks()
            self._sync_gd_scroll_bounds()
        else:
            self.txt_dialogue.config(state="normal")
            self.txt_dialogue.delete("1.0", tk.END)
            self.txt_dialogue.insert("1.0", box.clean_text)
            self.txt_dialogue.edit_modified(False)
            self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
            self._highlight_ngui_tags()
            self._highlight_dialogue_matches()
            self._highlight_secret_whitespace(self.txt_dialogue)
            self._update_gutter_clean()
            self.gd_canvas.yview_moveto(0.0)
            self._auto_resize_dialogue_box()

        if not self.var_continuous_view.get():
            sync_select_box_placement(self)
            dual = getattr(self, "_dual_view_controller", None)
            if dual is not None:
                dual.refresh_source()

        self._update_raw_view()
        self._update_char_overflow_indicator()
        self._refresh_mtl_drawer_box()
        if hasattr(self, "_refresh_quick_edit_pane"):
            self._refresh_quick_edit_pane()
        if hasattr(self, "_translator_dialog") and self._translator_dialog and self._translator_dialog.winfo_exists():
            self._translator_dialog.refresh_box()
        if hasattr(self, "_refresh_raw_text_panel"):
            self._refresh_raw_text_panel()
        self._sync_edit_menu_states()

    def _update_raw_view(self) -> None:
        """Render Raw AST View (or read-only LipSyncOthers inspector) and highlight active box/row."""
        if getattr(self, "_raw_edit_mode", False):
            return
        self.txt_raw.config(state="normal")
        try:
            self.txt_raw.delete("1.0", tk.END)
            if not self.current_doc:
                return

            if callable(getattr(self.current_doc, "render_raw_view_lines", None)):
                active_idx = (
                    None
                    if getattr(self, "is_box0_active", False)
                    else self.current_box_idx
                )
                raw_lines, active_line = self.current_doc.render_raw_view_lines(active_idx)
                self.txt_raw.insert("1.0", "\n".join(raw_lines))
                if active_line is not None:
                    self.txt_raw.see(f"{active_line}.0")
                return

            active_rec_indices = set()
            if getattr(self, "is_box0_active", False) and self.current_doc:
                for idx, r in enumerate(self.current_doc.records):
                    if (r.cmd_id == 0 and len(r.args) > 0 and r.args[0]) or \
                       (r.cmd_id == 32 and len(r.args) > 0 and r.args[0]) or \
                       (r.cmd_id == 1 and len(r.args) > 0 and r.args[0]):
                        active_rec_indices.add(idx)
            elif self.current_doc and self.current_doc.boxes and 0 <= self.current_box_idx < len(self.current_doc.boxes):
                active_box = self.current_doc.boxes[self.current_box_idx]
                active_uids = {s.record.uid for s in active_box.segs}
                active_rec_indices = {i for i, r in enumerate(self.current_doc.records) if r.uid in active_uids}

            raw_lines = []
            first_active_line = None
            for i, r in enumerate(self.current_doc.records):
                args_str = "  ".join(f"'{a}'" for a in r.args)
                is_active = i in active_rec_indices
                if is_active and first_active_line is None:
                    first_active_line = i + 1
                marker = " >> " if is_active else "    "
                official = format_official_command_label(r.cmd_id)
                raw_lines.append(f"{marker}[{i:03d}] {r.cmd_name:<14} {args_str} | {official}")

            self.txt_raw.insert("1.0", "\n".join(raw_lines))
            if first_active_line is not None:
                self.txt_raw.see(f"{first_active_line}.0")
        finally:
            self.txt_raw.config(state="disabled")

    def _sync_raw_edit_buttons(self) -> None:
        """Sync visibility and enabled state of Raw Commands edit/apply/cancel buttons."""
        in_edit = bool(getattr(self, "_raw_edit_mode", False))
        can_edit_raw = self.current_doc is not None and bool(
            getattr(self.current_doc, "supports_raw_commands_edit", True)
        )
        if hasattr(self, "btn_edit_raw") and self.btn_edit_raw.winfo_exists():
            if in_edit:
                self.btn_edit_raw.pack_forget()
            else:
                self.btn_edit_raw.config(state="normal" if can_edit_raw else "disabled")
                if not self.btn_edit_raw.winfo_manager():
                    self.btn_edit_raw.pack(side="right", padx=(4, 0))
        if hasattr(self, "btn_apply_raw") and self.btn_apply_raw.winfo_exists():
            if in_edit:
                if not self.btn_apply_raw.winfo_manager():
                    self.btn_apply_raw.pack(side="right", padx=(4, 0))
            else:
                self.btn_apply_raw.pack_forget()
        if hasattr(self, "btn_cancel_raw") and self.btn_cancel_raw.winfo_exists():
            if in_edit:
                if not self.btn_cancel_raw.winfo_manager():
                    self.btn_cancel_raw.pack(side="right", padx=(4, 0))
            else:
                self.btn_cancel_raw.pack_forget()

    def _exit_raw_edit_mode(self, refresh: bool = True) -> None:
        """Exit Raw Commands edit mode cleanly and restore read-only state (BUG-37)."""
        self._raw_edit_mode = False
        if hasattr(self, "txt_raw") and self.txt_raw.winfo_exists():
            self.txt_raw.config(state="disabled")
        if hasattr(self, "_sync_raw_edit_buttons"):
            self._sync_raw_edit_buttons()
        if refresh:
            self._update_raw_view()

    def on_enter_raw_edit_mode(self) -> None:
        """Enter whole-file lossless v2 editing mode in Raw Commands (FEAT-11)."""
        if not self.current_doc:
            self.show_toast("No story document loaded")
            return
        if not bool(getattr(self.current_doc, "supports_raw_commands_edit", True)):
            msg = "Raw Commands editing is not supported for LipSyncOthers bundles."
            self.show_toast(msg)
            self.set_status(msg, is_error=True)
            return
        self._flush_active_widget()
        self._raw_edit_mode = True
        if vars(self).get("adv_inspector"):
            self.adv_inspector.cancel_edit()
        self.txt_raw.config(state="normal")
        self.txt_raw.delete("1.0", tk.END)
        self.txt_raw.insert("1.0", self.current_doc.to_v2_text())
        self._sync_raw_edit_buttons()
        if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
            self.lbl_status.config(
                text="Raw Commands Edit Mode (v2) — click Apply Raw to commit or Revert / Cancel to discard."
            )

    def on_cancel_raw_edit_mode(self) -> None:
        """Discard Raw Commands v2 edits and return to read-only view."""
        self._exit_raw_edit_mode(refresh=True)
        if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
            self.lbl_status.config(text="Raw Commands edit cancelled.")

    @staticmethod
    def _parse_and_validate_raw_v2(v2_text: str) -> StoryDocument:
        """Parse and structurally validate lossless v2 text via binary round-trip (NO-07, DEF-02)."""
        if not isinstance(v2_text, str) or not v2_text.strip():
            raise ValueError("Raw Commands v2 text is empty.")

        lines = [l.rstrip("\r\n") for l in v2_text.splitlines()]
        if lines and lines[0].startswith("#!priconne-story"):
            lines.pop(0)

        from core.story_ast import DEFAULT_CATEGORIES  # local import to avoid top-level churn

        i = 0
        has_record_blocks = False
        while i < len(lines):
            while i < len(lines) and not lines[i].strip():
                i += 1
            if i >= len(lines):
                break
            has_record_blocks = True
            header = lines[i].strip()
            i += 1

            if "#" in header:
                _cmd_name, cid_str = header.split("#", 1)
                if not cid_str.isdigit():
                    raise ValueError(f"Invalid numeric command ID in header '{header}'.")
                cid = int(cid_str)
                if not (0 <= cid <= 65535):
                    raise ValueError(f"Command ID {cid} out of uint16 range (0..65535) in '{header}'.")
            elif header.startswith("cmd_"):
                cid_str = header[4:]
                if not cid_str.isdigit():
                    raise ValueError(f"Invalid numeric command header '{header}'.")
                cid = int(cid_str)
                if not (0 <= cid <= 65535):
                    raise ValueError(f"Command ID {cid} out of uint16 range (0..65535) in '{header}'.")
            else:
                if header not in _AST_INV_CMD_MAP:
                    raise ValueError(f"Unknown command name '{header}' without explicit #<id>.")

            while i < len(lines):
                l = lines[i]
                i += 1
                if not l.strip():
                    break
                if l in DEFAULT_CATEGORIES and not l.startswith("\\"):
                    break
                if l.startswith("\\b64:"):
                    _ast_unescape_arg(l)

        if not has_record_blocks:
            raise ValueError("Raw Commands v2 text contains no command records.")

        candidate = StoryDocument.from_v2_text(v2_text)
        if not candidate.records:
            raise ValueError("Parsed v2 document contains zero records.")

        for idx, rec in enumerate(candidate.records):
            if not (0 <= rec.cmd_id <= 65535):
                raise ValueError(f"Record {idx} ({rec.cmd_name}) has out-of-range cmd_id {rec.cmd_id}.")

        binary_bytes = candidate.to_binary()
        roundtrip = StoryDocument.from_binary(binary_bytes)
        if len(roundtrip.records) != len(candidate.records):
            raise ValueError(
                f"Binary round-trip record count mismatch ({len(roundtrip.records)} != {len(candidate.records)})."
            )
        for idx, (orig_r, rt_r) in enumerate(zip(candidate.records, roundtrip.records)):
            if orig_r.cmd_id != rt_r.cmd_id:
                raise ValueError(
                    f"Binary round-trip cmd_id mismatch at record {idx}: {rt_r.cmd_id} != {orig_r.cmd_id}."
                )
            expected_args = [a if a != "" else " " for a in orig_r.args]
            if rt_r.args != expected_args:
                raise ValueError(
                    f"Binary round-trip argument parity mismatch at record {idx} ({orig_r.cmd_name})."
                )
        return candidate

    def _remap_locks_and_jp_keys(
        self,
        stable_locks: List[Tuple[int, str]],
        old_jp_by_ordinal: Dict[int, Optional[str]],
        old_clean_by_ordinal: Dict[int, str],
        old_boxes: Optional[List[Any]] = None,
        old_locked_uids: Optional[Set[int]] = None,
    ) -> None:
        """Remap _original_jp_by_uid, _locked_box_uids, and _modified_box_uids via structural signature (MAP-026)."""
        new_jp_by_uid: Dict[int, str] = {}
        new_boxes = list(self.current_doc.boxes) if (self.current_doc and self.current_doc.boxes) else []
        prev_boxes = list(old_boxes) if old_boxes is not None else []
        verified_old_to_new: Dict[int, int] = {}

        if new_boxes:
            matched_old: Set[int] = set()
            handled_new: Set[int] = set()

            if prev_boxes:
                old_buckets: Dict[Tuple[Any, ...], List[int]] = {}
                for oi, ob in enumerate(prev_boxes):
                    sig = self._box_structural_signature(ob)
                    old_buckets.setdefault(sig, []).append(oi)

                new_buckets: Dict[Tuple[Any, ...], List[int]] = {}
                for ni, nb in enumerate(new_boxes):
                    sig = self._box_structural_signature(nb)
                    new_buckets.setdefault(sig, []).append(ni)

                # Pass 1: Exact structural signature across any position
                for sig, new_idxs in new_buckets.items():
                    old_idxs = old_buckets.get(sig, [])
                    if not old_idxs:
                        continue
                    if len(old_idxs) == 1 and len(new_idxs) == 1:
                        oi = old_idxs[0]
                        ni = new_idxs[0]
                        matched_old.add(oi)
                        handled_new.add(ni)
                        verified_old_to_new[oi] = ni
                        n_uid = _get_box_uid(new_boxes[ni])
                        jp_val = old_jp_by_ordinal.get(oi)
                        if n_uid is not None and jp_val is not None:
                            new_jp_by_uid[n_uid] = jp_val
                    else:
                        vo_old: Dict[str, List[int]] = {}
                        vo_new: Dict[str, List[int]] = {}
                        for oi in old_idxs:
                            vo_old.setdefault(str(getattr(prev_boxes[oi], "voice_cue", "") or ""), []).append(oi)
                        for ni in new_idxs:
                            vo_new.setdefault(str(getattr(new_boxes[ni], "voice_cue", "") or ""), []).append(ni)
                        rem_old: List[int] = []
                        rem_new: List[int] = []
                        for ni in new_idxs:
                            vc = str(getattr(new_boxes[ni], "voice_cue", "") or "")
                            o_cand = vo_old.get(vc, [])
                            n_cand = vo_new.get(vc, [])
                            if len(o_cand) == 1 and len(n_cand) == 1:
                                oi = o_cand[0]
                                matched_old.add(oi)
                                handled_new.add(ni)
                                verified_old_to_new[oi] = ni
                                n_uid = _get_box_uid(new_boxes[ni])
                                jp_val = old_jp_by_ordinal.get(oi)
                                if n_uid is not None and jp_val is not None:
                                    new_jp_by_uid[n_uid] = jp_val
                            else:
                                rem_new.append(ni)
                        for oi in old_idxs:
                            if oi not in matched_old:
                                rem_old.append(oi)
                        if rem_new and rem_old:
                            cand_jps = {old_jp_by_ordinal.get(oi) for oi in rem_old}
                            if len(cand_jps) == 1:
                                only_jp = next(iter(cand_jps))
                                for ni in rem_new:
                                    n_uid = _get_box_uid(new_boxes[ni])
                                    if n_uid is not None and only_jp is not None:
                                        new_jp_by_uid[n_uid] = only_jp
                            else:
                                if getattr(self, "logger", None):
                                    self.logger.warning(
                                        "Raw Commands",
                                        f"Left {len(rem_new)} ambiguous duplicate box(es) unregistered after Raw v2 remap.",
                                    )
                            matched_old.update(rem_old)
                            handled_new.update(rem_new)

                # Pass 2: In-place text-only edit with voice_cue swap-detection guard
                if len(new_boxes) == len(prev_boxes):
                    def _box_shell(b: Any) -> Tuple[str, str, int, Tuple[int, ...]]:
                        s = self._box_structural_signature(b)
                        return (s[0], s[1], s[2], s[4])

                    prev_voice_cues = {
                        str(getattr(b, "voice_cue", "") or "")
                        for b in prev_boxes
                        if getattr(b, "voice_cue", "")
                    }
                    for ni, nb in enumerate(new_boxes):
                        if ni in handled_new or ni in matched_old:
                            continue
                        ob = prev_boxes[ni]
                        if _box_shell(nb) == _box_shell(ob):
                            old_vc = str(getattr(ob, "voice_cue", "") or "")
                            new_vc = str(getattr(nb, "voice_cue", "") or "")
                            if old_vc and new_vc and old_vc != new_vc and new_vc in prev_voice_cues:
                                if getattr(self, "logger", None):
                                    self.logger.warning(
                                        "Raw Commands",
                                        f"Skipped Pass 2 remap for box #{ni + 1} due to swapped voice_cue '{new_vc}'.",
                                    )
                                continue
                            verified_old_to_new[ni] = ni
                            n_uid = _get_box_uid(nb)
                            jp_val = old_jp_by_ordinal.get(ni)
                            if n_uid is not None and jp_val is not None:
                                new_jp_by_uid[n_uid] = jp_val
            else:
                for i, box in enumerate(new_boxes):
                    n_uid = _get_box_uid(box)
                    if n_uid is None:
                        continue
                    if i in old_jp_by_ordinal and box.clean_text == old_clean_by_ordinal.get(i):
                        jp_val = old_jp_by_ordinal[i]
                        if jp_val is not None:
                            new_jp_by_uid[n_uid] = jp_val

        if prev_boxes and old_locked_uids is not None:
            new_locked_uids: Set[int] = set()
            for oi, ni in verified_old_to_new.items():
                o_uid = _get_box_uid(prev_boxes[oi])
                n_uid = _get_box_uid(new_boxes[ni])
                if o_uid is not None and n_uid is not None and o_uid in old_locked_uids:
                    new_locked_uids.add(n_uid)
            self._locked_box_uids = new_locked_uids
        else:
            matched_uids, _unresolved = restore_stable_locks(self.current_doc, stable_locks, new_jp_by_uid)
            self._locked_box_uids = set(matched_uids)
        self._original_jp_by_uid = new_jp_by_uid

        old_mod_uids = set(getattr(self, "_modified_box_uids", set()) or ())
        new_box_uids = {_get_box_uid(nb) for nb in new_boxes if _get_box_uid(nb) is not None}
        new_mod_uids = {u for u in old_mod_uids if u in new_box_uids}
        if prev_boxes:
            for oi, ni in verified_old_to_new.items():
                o_uid = _get_box_uid(prev_boxes[oi])
                n_uid = _get_box_uid(new_boxes[ni])
                if o_uid is not None and n_uid is not None and o_uid in old_mod_uids:
                    new_mod_uids.add(n_uid)
        self._modified_box_uids = new_mod_uids

        if hasattr(self, "sync_manager") and self.sync_manager is not None:
            for b_uid, jp_txt in new_jp_by_uid.items():
                if jp_txt:
                    self.sync_manager.register_jp_key(b_uid, jp_txt)

        if self.current_file_path:
            open_k = (
                self._find_open_doc_key(self.current_file_path)
                if hasattr(self, "_find_open_doc_key")
                else Path(self.current_file_path).resolve()
            )
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
                self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
        self._resync_box_indices_from_uids()

    def on_apply_raw_commands(self) -> None:
        """Confirm, validate, and atomically commit whole-file Raw Commands v2 edits (FEAT-11)."""
        if not self.current_doc:
            return
        self._flush_quick_edit_session()
        confirmed = messagebox.askyesno(
            "Apply Raw Commands",
            "Applying Raw Commands will replace all workspace records for the current document.\n\n"
            "Do you want to validate and apply these changes?",
            parent=self,
        )
        if not confirmed:
            return

        raw_text = self.txt_raw.get("1.0", "end-1c")
        try:
            candidate = self._parse_and_validate_raw_v2(raw_text)
        except Exception as exc:
            self._exit_raw_edit_mode(refresh=True)
            messagebox.showerror(
                "Raw Commands Validation Error",
                f"Failed to parse or validate Raw Commands v2 script:\n\n{exc}\n\n"
                "No changes were applied; Raw Commands has been reverted.",
                parent=self,
            )
            if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
                self.lbl_status.config(text=f"Raw Commands error: {exc}")
            return

        # Snapshot pre-edit state before mutating
        old_records = copy.deepcopy(self.current_doc.records)
        old_removed = set(self.current_doc.removed_records)
        old_box_idx = int(getattr(self, "current_box_idx", 0))
        old_is_box0 = bool(getattr(self, "is_box0_active", False))
        old_locked_uids = set(getattr(self, "_locked_box_uids", set()))
        old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))

        old_boxes_snap = list(self.current_doc.boxes)
        old_box_uids = {_get_box_uid(b) for b in old_boxes_snap if _get_box_uid(b) is not None}
        stable_locks = get_document_stable_locks(self.current_doc, old_locked_uids, old_jp_by_uid)
        old_jp_by_ordinal = {
            i: old_jp_by_uid.get(_get_box_uid(b))
            for i, b in enumerate(old_boxes_snap)
        }
        old_clean_by_ordinal = {i: b.clean_text for i, b in enumerate(old_boxes_snap)}

        # Mutate AST & rebuild Box projection
        self._adv_projection = None
        self.current_doc._adv_raw_replaced = True
        self.current_doc.records = copy.deepcopy(candidate.records)
        self.current_doc.removed_records = set()
        self.current_doc._rebuild_boxes()

        # Unregister outgoing UIDs and remap stable locks, modified UIDs & immutable JP keys
        new_box_uids = {_get_box_uid(b) for b in (self.current_doc.boxes or ()) if _get_box_uid(b) is not None}
        outgoing_uids = (old_box_uids | set(old_jp_by_uid.keys())) - new_box_uids
        if outgoing_uids and hasattr(self, "sync_manager") and self.sync_manager is not None:
            if hasattr(self.sync_manager, "unregister_jp_keys"):
                self.sync_manager.unregister_jp_keys(outgoing_uids)
        self._remap_locks_and_jp_keys(
            stable_locks,
            old_jp_by_ordinal,
            old_clean_by_ordinal,
            old_boxes=old_boxes_snap,
            old_locked_uids=old_locked_uids,
        )

        # Clamp cursor bounds safely
        if self.current_doc.boxes:
            self.current_box_idx = max(0, min(old_box_idx, len(self.current_doc.boxes) - 1))
        else:
            self.current_box_idx = 0
        self.is_box0_active = bool(old_is_box0 and self.current_doc.has_metadata())

        new_records = copy.deepcopy(self.current_doc.records)
        new_locked_uids = set(getattr(self, "_locked_box_uids", set()))
        new_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))

        # Record single atomic DocumentRecordsDelta
        self.undo_journal.record(
            DocumentRecordsDelta(
                file_path=str(self.current_file_path or ""),
                old_records=old_records,
                new_records=new_records,
                old_removed_records=old_removed,
                new_removed_records=set(),
                old_box_idx=old_box_idx,
                new_box_idx=self.current_box_idx,
                old_is_box0=old_is_box0,
                new_is_box0=self.is_box0_active,
                old_locked_uids=old_locked_uids,
                new_locked_uids=new_locked_uids,
                old_jp_by_uid=old_jp_by_uid,
                new_jp_by_uid=new_jp_by_uid,
            ),
            label="Edit Raw Commands",
        )

        self._mark_document_dirty(self.current_file_path)
        self._invalidate_doc_glossary_by_path(self.current_file_path, reassign_active=True)
        self._exit_raw_edit_mode(refresh=False)
        self._update_views()
        self._sync_clean_view_to_current_box()
        self._dirty_state_changed()
        if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
            self.lbl_status.config(text="Applied Raw Commands v2 changes.")
        self.logger.info("Edit", "Applied Raw Commands v2 edits.")

    # -------------------------------------------------------------------------
    # Continuous View: Box Card Stream Architecture & Two-Way Sync
    # -------------------------------------------------------------------------
    def _flush_continuous_card_edits(self) -> None:
        """Flush any uncommitted edits from active Box Cards or plain text back into model."""
        if not self.current_doc:
            if hasattr(self, "txt_continuous") and self.txt_continuous.winfo_exists():
                if not getattr(self, "var_preview_compiled", None) or not self.var_preview_compiled.get():
                    new_tx = self.txt_continuous.get("1.0", "end-1c")
                    if self._plain_text_content != new_tx:
                        old_tx = self._plain_text_content
                        self.undo_journal.record(
                            PlainTextDelta(
                                file_path=str(self.current_file_path or ""),
                                old_content=old_tx,
                                new_content=new_tx,
                            ),
                            label=f"Edit {self.current_file_path.name if self.current_file_path else 'text'}"
                        )
                        self._plain_text_content = new_tx
                        if self.current_file_path and self.current_file_path in self.open_documents:
                            self.open_documents[self.current_file_path]["plain_text"] = new_tx
                        self._mark_document_dirty(self.current_file_path)
            return

        self._flush_quick_edit_session()
        if not getattr(self, "_card_widgets", None):
            return

        for b_idx, card_info in list(self._card_widgets.items()):
            if b_idx == -1:
                continue
            if 0 <= b_idx < len(self.current_doc.boxes):
                txt_w = card_info.get("txt")
                if txt_w and txt_w.winfo_exists():
                    new_tx = txt_w.get("1.0", "end-1c")
                    box = self.current_doc.boxes[b_idx]
                    if box.clean_text != new_tx:
                        old_sp = box.speaker
                        old_tx = box.clean_text
                        box_uid = box.segs[0].record.uid if box.segs else None
                        old_segs = [s.text for s in box.segs] if len(box.segs) > 1 else None
                        try:
                            self.current_doc.inject_box(b_idx, None, new_tx)
                        except Exception as e:
                            self.logger.exception(f"Failed to flush card edit for box {b_idx}:", e)
                            self.set_status(f"Error flushing box #{b_idx + 1}: {e}", is_error=True)
                            continue

                        new_segs = None
                        if old_segs is not None:
                            refreshed_box = next((b for b in self.current_doc.boxes if b.segs and b.segs[0].record.uid == box_uid), None)
                            if refreshed_box:
                                new_segs = [s.text for s in refreshed_box.segs]

                        delta = BoxEditDelta(
                            box_index=b_idx,
                            old_speaker=old_sp,
                            new_speaker=old_sp,
                            old_text=old_tx,
                            new_text=new_tx,
                            file_path=str(self.current_file_path or ""),
                            box_uid=box_uid,
                            source=getattr(self, "_current_edit_source", "keyboard"),
                            old_seg_texts=old_segs,
                            new_seg_texts=new_segs,
                        )
                        self.undo_journal.record(delta, label=f"Edit box #{b_idx + 1}")
                        self._modified_boxes.add(b_idx)
                        self._track_modified_box_uid(b_idx)
                        self._mark_document_dirty(self.current_file_path)

    def _on_card_text_edited(self, box_idx: int, txt_w: tk.Text, gutter: Optional[tk.Text] = None) -> bool:
        """Handle inline typing inside a Box Card. Returns True if content was mutated (BUG-30)."""
        if getattr(self, "_suppress_continuous_events", False) or self.var_preview_compiled.get():
            return False
        if not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return False

        self._flush_quick_edit_session()
        new_tx = txt_w.get("1.0", "end-1c")
        box = self.current_doc.boxes[box_idx]
        mutated = False
        if box.clean_text != new_tx:
            old_sp = box.speaker
            old_tx = box.clean_text
            box_uid = box.segs[0].record.uid if box.segs else None
            old_segs = [s.text for s in box.segs] if len(box.segs) > 1 else None
            try:
                self.current_doc.inject_box(box_idx, None, new_tx)
            except Exception as e:
                self.logger.exception(f"Failed to inject box {box_idx}:", e)
                self.set_status(f"Error updating box #{box_idx + 1}: {e}", is_error=True)
                return False

            new_segs = None
            if old_segs is not None:
                refreshed_box = next((b for b in self.current_doc.boxes if b.segs and b.segs[0].record.uid == box_uid), None)
                if refreshed_box:
                    new_segs = [s.text for s in refreshed_box.segs]
            self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
            self._stamp_widget_owner("speaker", self._expected_widget_owner("speaker"))

            delta = BoxEditDelta(
                box_index=box_idx,
                old_speaker=old_sp,
                new_speaker=old_sp,
                old_text=old_tx,
                new_text=new_tx,
                file_path=str(self.current_file_path or ""),
                box_uid=box_uid,
                source=getattr(self, "_current_edit_source", "keyboard"),
                old_seg_texts=old_segs,
                new_seg_texts=new_segs,
            )
            self.undo_journal.record(delta, label=f"Edit box #{box_idx + 1}")
            self._modified_boxes.add(box_idx)
            self._track_modified_box_uid(box_idx)
            self._mark_document_dirty(self.current_file_path)
            try:
                self._update_raw_view()
            except Exception:
                pass
            mutated = True

        # Dynamically adjust text widget height to fit content (min 2, max 10)
        line_count = max(1, new_tx.count("\n") + 1)
        eff_height = max(2, min(10, line_count))
        try:
            if int(txt_w.cget("height")) != eff_height:
                txt_w.config(height=eff_height)
        except Exception:
            pass

        if gutter:
            try:
                gutter.config(state="normal", height=eff_height)
                gutter.delete("1.0", tk.END)
                gutter.insert("1.0", "\n".join(str(n) for n in range(1, line_count + 1)))
                self._apply_gutter_overflow_tag(gutter)
                gutter.config(state="disabled")
            except Exception:
                pass

        if hasattr(self, "cont_canvas"):
            self.cont_canvas.configure(scrollregion=self.cont_canvas.bbox("all"))

        self._highlight_ngui_tags_for_widget(txt_w)
        if mutated and box_idx == getattr(self, "current_box_idx", -1):
            self._refresh_quick_edit_pane()
        return mutated

    def _on_card_focus_in(self, box_idx: int) -> None:
        """Update active indicators and controls when a Box Card gains focus."""
        if getattr(self, "_suppress_continuous_events", False) or not self.current_doc:
            return

        self.is_box0_active = (box_idx == -1)
        if box_idx != -1 and 0 <= box_idx < len(self.current_doc.boxes):
            self.current_box_idx = box_idx

        self._highlight_active_card_header(box_idx)
        self._sync_header_controls_for_card(box_idx)
        self._update_raw_view()

    def _clear_card_registry(self) -> None:
        """Destroy/prune stale card refs and reset virtualized pool bindings (S4 / S10)."""
        for _b_idx, card_info in list(self._card_widgets.items()):
            card = card_info.get("card")
            try:
                if card is not None and card.winfo_exists():
                    card.destroy()
            except Exception:
                pass
        self._card_widgets.clear()
        if hasattr(self, "_as_visible_cards"):
            self._as_visible_cards.clear()
        self._as_highlighted_idx = None
        if hasattr(self, "_as_slots"):
            self._as_slots.clear()
        if hasattr(self, "_as_slot_offsets"):
            self._as_slot_offsets.clear()
        if hasattr(self, "_as_slot_heights"):
            self._as_slot_heights.clear()
        self._as_total_height = 0
        self._as_scroll_y = 0.0
        for card in getattr(self, "_as_card_pool", []):
            card.bound_box_idx = None
            card.bound_box_uid = None
            try:
                if card.win_id is not None and hasattr(self, "cont_canvas") and self.cont_canvas.winfo_exists():
                    self.cont_canvas.itemconfigure(card.win_id, state="hidden")
                if card.txt_body.winfo_exists():
                    card.txt_body.config(state="normal")
                    card.txt_body.delete("1.0", tk.END)
                    card.txt_body.config(state="disabled")
            except Exception:
                pass
        box0 = getattr(self, "_as_box0_card", None)
        if box0 is not None:
            try:
                if box0.win_id is not None and hasattr(self, "cont_canvas") and self.cont_canvas.winfo_exists():
                    self.cont_canvas.itemconfigure(box0.win_id, state="hidden")
                if box0.txt_summary.winfo_exists():
                    box0.txt_summary.config(state="normal")
                    box0.txt_summary.delete("1.0", tk.END)
                    box0.txt_summary.config(state="disabled")
            except Exception:
                pass
        self._qe_session = None

    def _highlight_active_card_header(self, active_idx: int) -> None:
        """Highlight the header background of the active card in Continuous View."""
        t = self.theme
        if not hasattr(self, "_card_widgets"):
            return
        for b_idx, card_info in self._card_widgets.items():
            hdr = card_info.get("hdr")
            if not hdr or not hdr.winfo_exists():
                continue
            is_active = (b_idx == active_idx)
            if b_idx == -1:
                bg_col = t["highlight_bg"] if is_active else ("#dfd1f5" if self._is_light_theme() else "#2d1d29")
            else:
                bg_col = t["highlight_bg"] if is_active else t["bg_panel"]
            try:
                hdr.configure(bg=bg_col)
                for child in hdr.winfo_children():
                    if isinstance(child, (tk.Label, tk.Frame)):
                        child.configure(bg=bg_col)
            except Exception:
                pass

    def _sync_header_controls_for_card(self, box_idx: int) -> None:
        """Sync top ribbon controls (speaker, voice cue, box counter) to active card."""
        sync_box_actions(self)
        if not self.current_doc:
            return
        total = len(self.current_doc.boxes) if self.current_doc.boxes else 0
        if box_idx == -1:
            self.speaker_var.set("")
            self._speaker_ac_user_typed = False
            if hasattr(self, "entry_speaker"):
                self.entry_speaker.config(state="disabled")
            if hasattr(self, "btn_speaker_dropdown"):
                self.btn_speaker_dropdown.config(state="disabled")
            sync_pa01_nav_capsule(self, 0, total, True)
            update_voice_cue_badge(self, "", 0)
            if hasattr(self, "btn_lock_box") and self.btn_lock_box.winfo_exists():
                lock_bg = self.theme["bg_panel"]
                lock_fg = best_contrast_fg(lock_bg, self.theme["fg_text"], "#ffffff")
                ico_lock = load_pa01_icon(self, "lock_open", bg_hex=lock_bg)
                lock_kw = {"text": "🔓", "bg": lock_bg, "fg": lock_fg, "bd": 0, "relief": "flat", "highlightthickness": 0}
                if ico_lock is not None:
                    lock_kw["image"] = ico_lock
                    lock_kw["compound"] = "none"
                    self.btn_lock_box._pa01_icon_ref = ico_lock
                self.btn_lock_box.config(**lock_kw)
            if hasattr(self, "btn_prev"):
                self.btn_prev.config(state="disabled")
            if hasattr(self, "btn_next"):
                self.btn_next.config(state="normal" if total > 0 else "disabled")
        elif 0 <= box_idx < total:
            box = self.current_doc.boxes[box_idx]
            self._sync_speaker_controls_for_doc(self.current_doc, box)
            self._speaker_ac_user_typed = False
            sync_pa01_nav_capsule(self, box_idx, total, False)
            if hasattr(self, "lbl_voice_cue"):
                update_voice_cue_badge(self, box.voice_cue, len(box.segs))
            if hasattr(self, "lbl_segs_badge"):
                self.lbl_segs_badge.config(text="")
            if hasattr(self, "btn_lock_box") and self.btn_lock_box.winfo_exists():
                is_locked = box_idx in self._locked_boxes
                lock_bg = self.theme["accent_yellow"] if is_locked else self.theme["bg_panel"]
                lock_fg = best_contrast_fg(lock_bg, self.theme["fg_text"], "#ffffff")
                ico_lock = load_pa01_icon(self, "lock_closed" if is_locked else "lock_open", bg_hex=lock_bg, size=(18, 18))
                lock_kw = {"text": "🔒" if is_locked else "🔓", "bg": lock_bg, "fg": lock_fg, "bd": 0, "relief": "flat", "highlightthickness": 0}
                if ico_lock is not None:
                    lock_kw["image"] = ico_lock
                    lock_kw["compound"] = "none"
                    self.btn_lock_box._pa01_icon_ref = ico_lock
                self.btn_lock_box.config(**lock_kw)
            if hasattr(self, "btn_prev"):
                can_prev = (box_idx > 0) or (self.current_doc and self.current_doc.has_metadata())
                self.btn_prev.config(state="normal" if can_prev else "disabled")
            if hasattr(self, "btn_next"):
                self.btn_next.config(state="normal" if box_idx < total - 1 else "disabled")

        if hasattr(self, "_refresh_raw_text_panel"):
            self._refresh_raw_text_panel()

    def _copy_single_card_dialogue(self, box_idx: int) -> None:
        """Copy dialogue from a single Box Card to clipboard."""
        if self.current_doc and 0 <= box_idx < len(self.current_doc.boxes):
            text = self.current_doc.boxes[box_idx].clean_text
            self.clipboard_clear()
            self.clipboard_append(text)
            self.show_toast(f"📋 Copied dialogue from Dialogue Box #{box_idx + 1}")

    def _card_shortcut_wrap(self, w: tk.Text, open_t: str, close_t: str) -> None:
        """Wrap selected text in card editor with NGUI tags."""
        try:
            sel_first = w.index("sel.first")
            sel_last = w.index("sel.last")
            txt = w.get(sel_first, sel_last)
            w.delete(sel_first, sel_last)
            w.insert(sel_first, f"{open_t}{txt}{close_t}")
        except tk.TclError:
            w.insert(tk.INSERT, f"{open_t}{close_t}")
        self._commit_widget_edit(w)

    def _highlight_ngui_tags_for_widget(self, w: tk.Text) -> None:
        """Syntax-color NGUI tags and pixel-calibrated overflow within a specific Text widget."""
        if not w.winfo_exists():
            return
        if self.var_preview_compiled.get():
            self._apply_overflow_highlights(w)
            return
        w.tag_remove("ngui_tag", "1.0", tk.END)
        tx = w.get("1.0", "end-1c")
        for m in NGUI_TAG_RE.finditer(tx):
            w.tag_add("ngui_tag", f"1.0 + {m.start()}c", f"1.0 + {m.end()}c")
        self._apply_overflow_highlights(w)
        if w is self.txt_dialogue:
            self._raise_dialogue_tags(w)
        else:
            w.tag_raise("ngui_tag")

    def on_copy_script(self) -> None:
        """Copy dialogue across all boxes using CSIF format (Part C.3)."""
        if not self.current_doc or not self.current_doc.boxes:
            self.show_toast("No story document loaded")
            return

        self._commit_widget_edit()
        csif_text = serialize(self.current_doc, scope="all", include_metadata="auto")
        if self.safe_clipboard_set(csif_text) is False:
            self.show_toast("Failed to copy script to clipboard", is_error=True)
            self.set_status("Failed to copy script to clipboard (OS clipboard busy).", is_error=True)
            return
        box_count = len(self.current_doc.boxes)
        self.show_toast(f"📋 Copied {box_count} dialogue boxes (CSIF format)")
        self.lbl_status.config(text=f"Copied script ({box_count} dialogue boxes in CSIF format) to clipboard")

    on_copy_script_triple_enter = on_copy_script









    def _reset_speaker_pin(self, notify: bool = False) -> None:
        """Clear pinned speaker state and restore button visual styling."""
        was_pinned = bool(getattr(self, "_is_speaker_pinned", False))
        self._is_speaker_pinned = False
        self._pinned_speaker_name = None
        if hasattr(self, "btn_pin_speaker") and self.btn_pin_speaker.winfo_exists():
            t = self.theme
            btn_bg = t.get("bg_panel", "#faf8fe")
            ico_pin = self.get_icon("pin", (16, 16), dpi_aware=True)
            pin_kw = {"bg": btn_bg, "relief": "flat"}
            if ico_pin is not None:
                pin_kw["image"] = ico_pin
                pin_kw["compound"] = "none"
                self.btn_pin_speaker._pa01_icon_ref = ico_pin
                self.ico_pin = ico_pin
            self.btn_pin_speaker.config(**pin_kw)
        if notify and was_pinned:
            self.show_toast("Speaker Unpinned")

    def _on_toggle_pin_speaker(self) -> None:
        """Toggle persistent speaker pinning (captures canonical speaker identity; U-02)."""
        if self._is_speaker_pinned:
            self._reset_speaker_pin(notify=True)
            return
        if not self.current_doc or not self.current_doc.boxes:
            self.show_toast("No story document loaded")
            return
        if getattr(self, "is_box0_active", False):
            captured = ""
        elif 0 <= self.current_box_idx < len(self.current_doc.boxes):
            captured = self.current_doc.boxes[self.current_box_idx].speaker
        else:
            captured = ""
        self._is_speaker_pinned = True
        self._pinned_speaker_name = captured
        t = self.theme
        if hasattr(self, "btn_pin_speaker") and self.btn_pin_speaker.winfo_exists():
            pin_bg = t["highlight_bg"]
            ico_pin = self.get_icon("pin", (16, 16), dpi_aware=True)
            pin_kw = {"bg": pin_bg, "relief": "sunken"}
            if ico_pin is not None:
                pin_kw["image"] = ico_pin
                pin_kw["compound"] = "none"
                self.btn_pin_speaker._pa01_icon_ref = ico_pin
                self.ico_pin = ico_pin
            self.btn_pin_speaker.config(**pin_kw)
        disp = captured if captured else "(Narration)"
        self.show_toast(f"📌 Speaker Pinned: '{disp}' locked for Next/Prev & New Dialogue Box")

    def on_select_whole_story(self) -> None:
        """Select whole story / all text across document."""
        if self.var_continuous_view.get():
            if self.current_doc:
                if not self.var_select_box_mode.get():
                    self.var_select_box_mode.set(True)
                self._selected_boxes = set(range(len(self.current_doc.boxes)))
                self._reset_as_selection_anchor()
                self._update_select_all_boxes_ui()
                if hasattr(self, "_refresh_as_visible_selection_slots"):
                    self._refresh_as_visible_selection_slots()
                self.show_toast(f"Selected all {len(self.current_doc.boxes)} dialogue boxes")
            elif hasattr(self, "txt_continuous") and self.txt_continuous.winfo_exists():
                self.txt_continuous.focus_set()
                self.txt_continuous.tag_add("sel", "1.0", "end-1c")
                self.show_toast("Selected active story")
        else:
            if hasattr(self, "txt_dialogue"):
                self.txt_dialogue.focus_set()
                self.txt_dialogue.tag_add("sel", "1.0", "end-1c")
                self.show_toast("Selected all text in current dialogue box")

    def on_text_cut(self) -> None:
        """Cut text in active editor to clipboard and commit immediately."""
        target = self._get_active_text_widget() or self.txt_dialogue
        if self.var_continuous_view.get() and hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
            target = self._get_card_text_widget(self.current_box_idx)
        self._current_edit_source = "cut"
        try:
            target.event_generate("<<Cut>>")
            self._commit_widget_edit(target)
        except Exception:
            pass
        finally:
            self._current_edit_source = "keyboard"

    def on_text_copy(self) -> None:
        """Copy text in active editor to clipboard."""
        target = self._get_active_text_widget() or self.txt_dialogue
        if self.var_continuous_view.get() and hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
            target = self._get_card_text_widget(self.current_box_idx)
        try:
            target.event_generate("<<Copy>>")
        except Exception:
            pass

    def on_text_paste(self) -> None:
        """Paste text in active editor with delimiter-awareness."""
        target = self._get_active_text_widget() or self.txt_dialogue
        idx = self.current_box_idx
        if self.var_continuous_view.get() and hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
            target = self._get_card_text_widget(self.current_box_idx)
        is_aux_editor = (
            target is getattr(self, "txt_box0_summary", None)
            or target in getattr(self, "_qe_seg_widgets", ())
        )
        res = "" if is_aux_editor else self._on_card_paste_caret(idx, target)
        if res != "break":
            try:
                target.event_generate("<<Paste>>")
            except Exception:
                pass

    def _push_undo(self, label: str = "Edit") -> None:
        """Fallback hook for callers expecting _push_undo; structural handlers record typed deltas."""
        pass

    # -------------------------------------------------------------------------
    # S2: Per-Document Dirty Contract Helpers
    # -------------------------------------------------------------------------

    def _mark_document_dirty(self, file_path: Optional[Union[str, Path]]) -> None:
        """Flag-only dirty marker — ZERO Tk calls, ZERO dock/title rebuilds (Rule 13 / S2).

        Mutates only open_documents[path]["dirty"] and self.is_dirty.
        Safe to call from worker threads (BatchTranslateDialog.worker) provided ZERO Tk ops follow.
        """
        if not file_path:
            return
        p = Path(file_path).resolve()
        if p in self.open_documents:
            self.open_documents[p]["dirty"] = True
        if self.current_file_path and Path(self.current_file_path).resolve() == p:
            self.is_dirty = True

    def _reset_as_selection_anchor(self) -> None:
        """Clear All Script Shift-selection anchor, range, and logical cursor state."""
        self._as_selection_anchor = None
        self._as_shift_range = None
        self._as_shift_cursor = None

    def _snapshot_selected_box_uids(self) -> Tuple[Set[int], bool]:
        """Lift valid `_selected_boxes` indices to surviving box UIDs plus Box 0 flag (AUD-03)."""
        raw_sel = getattr(self, "_selected_boxes", None)
        if not isinstance(raw_sel, set) or not raw_sel:
            return set(), False
        doc = getattr(self, "current_doc", None)
        boxes = getattr(doc, "boxes", None) or ()
        uids: Set[int] = set()
        for idx in raw_sel:
            if isinstance(idx, int) and 0 <= idx < len(boxes):
                b_uid = _get_box_uid(boxes[idx])
                if b_uid is not None:
                    uids.add(b_uid)
        return uids, (-1 in raw_sel)

    def _restore_selected_box_uids(self, selected_uids: Set[int], box0_selected: bool) -> None:
        """Rebuild `_selected_boxes` from surviving UIDs after structural box mutation (AUD-03)."""
        doc = getattr(self, "current_doc", None)
        remapped: Set[int] = set()
        if doc is not None:
            for idx, box in enumerate(getattr(doc, "boxes", None) or ()):
                b_uid = _get_box_uid(box)
                if b_uid is not None and b_uid in selected_uids:
                    remapped.add(idx)
            if box0_selected and callable(getattr(doc, "has_metadata", None)) and doc.has_metadata():
                remapped.add(-1)
        if hasattr(self, "_selected_boxes"):
            self._selected_boxes = remapped
        if hasattr(self, "_reset_as_selection_anchor"):
            self._reset_as_selection_anchor()
        var_sel = getattr(self, "var_select_box_mode", None)
        if var_sel is not None and hasattr(var_sel, "set"):
            try:
                var_sel.set(bool(remapped))
            except Exception:
                pass
        fp = getattr(self, "current_file_path", None)
        if fp and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(fp) if hasattr(self, "_find_open_doc_key") else Path(fp).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["selected_boxes"] = set(remapped)

    def _as_apply_shift_range(self, target_idx: int, *, move_pointer: bool) -> None:
        """Apply Excel-like Shift range selection to `target_idx` in All Script (WISH-09)."""
        doc = getattr(self, "current_doc", None)
        if not doc:
            return
        order = _compute_as_selectable_order(doc)
        if not order or target_idx not in order:
            return
        cur_ptr = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
        anchor = getattr(self, "_as_selection_anchor", None)
        if anchor is None or anchor not in order:
            anchor = cur_ptr if cur_ptr in order else target_idx
        prev_range = getattr(self, "_as_shift_range", None)
        new_sel, new_range, resolved_anchor = _compute_as_shift_selection(
            order,
            set(getattr(self, "_selected_boxes", set()) or ()),
            anchor,
            target_idx,
            prev_shift_range=prev_range,
        )
        self._selected_boxes = new_sel
        self._as_selection_anchor = resolved_anchor
        self._as_shift_range = new_range
        self._as_shift_cursor = target_idx
        if hasattr(self, "var_select_box_mode"):
            self.var_select_box_mode.set(bool(self._selected_boxes))
        if move_pointer:
            self._focus_continuous_box(target_idx, move_cursor=True)
        if hasattr(self, "_refresh_as_visible_selection_slots"):
            self._refresh_as_visible_selection_slots()
        if hasattr(self, "_update_dialogue_select_box_ui"):
            self._update_dialogue_select_box_ui()
        if hasattr(self, "_update_select_all_boxes_ui"):
            self._update_select_all_boxes_ui()
        count = len(self._selected_boxes)
        self.show_toast(f"Selected {count} dialogue box{'es' if count != 1 else ''}")

    def _on_as_shift_arrow(self, delta: int) -> str:
        """Handle Shift+Up / Shift+Down range selection in All Script, preserving focus across pool recycling."""
        if not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get()):
            return "break"
        doc = getattr(self, "current_doc", None)
        if not doc:
            return "break"
        order = _compute_as_selectable_order(doc)
        if not order:
            return "break"
        self._flush_quick_edit_session()
        cur_ptr = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
        active_range = getattr(self, "_as_shift_range", None)
        shift_cursor = getattr(self, "_as_shift_cursor", None)
        if active_range is not None and shift_cursor in order:
            cur_end = shift_cursor
        else:
            cur_end = cur_ptr
        cur_pos = order.index(cur_end) if cur_end in order else 0
        new_pos = max(0, min(len(order) - 1, cur_pos + (1 if delta > 0 else -1)))
        new_idx = order[new_pos]
        if getattr(self, "_as_selection_anchor", None) not in order:
            self._as_selection_anchor = order[cur_pos]
        self._as_apply_shift_range(new_idx, move_pointer=True)

        # Keep keyboard focus anchored on the newly active visible card so sustained
        # Shift+Arrow walks survive virtualized pool recycling.
        focus_target = None
        if new_idx == -1:
            box0 = getattr(self, "_as_box0_card", None)
            if box0 is not None and box0.winfo_exists() and hasattr(box0, "txt_summary"):
                focus_target = box0.txt_summary
        else:
            vis = getattr(self, "_as_visible_cards", {}) or {}
            card = vis.get(new_idx)
            if card is not None and card.winfo_exists() and hasattr(card, "txt_body"):
                focus_target = card.txt_body
        if focus_target is None:
            canvas = getattr(self, "cont_canvas", None)
            if canvas is not None and canvas.winfo_exists():
                focus_target = canvas
        if focus_target is not None:
            try:
                focus_target.focus_set()
            except Exception:
                pass
        return "break"

    def _on_as_escape_clear_selection(self) -> Optional[str]:
        """Clear All Script multi-box selection on Escape when cards/canvas have focus."""
        if not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get()):
            return None
        if not getattr(self, "_selected_boxes", None):
            return None
        self._on_deselect_all_boxes()
        return "break"

    def _build_window_title(self) -> str:
        """Build dynamic window title with dirty * prefix, filename, <=65-char Box 0 metadata (Q-12), and right-aligned version (WISH-11)."""
        app_suffix = f"Misora: Story Editor v{__version__}"
        if not self.current_file_path:
            return app_suffix
        dirty_marker = "*" if self.is_dirty else ""
        file_name = self.current_file_path.name
        parts = [f"{dirty_marker}{file_name}"]
        doc = getattr(self, "current_doc", None)
        if doc and callable(getattr(doc, "get_metadata", None)):
            try:
                meta = doc.get_metadata() or {}
            except Exception:
                meta = {}
            ep_title = " ".join(str(meta.get("title", "") or "").split())
            ep_sub = " ".join(str(meta.get("subtitle", "") or "").split())
            if ep_title or ep_sub:
                if ep_title and ep_sub:
                    meta_str = f"{ep_title} ({ep_sub})"
                elif ep_title:
                    meta_str = ep_title
                else:
                    meta_str = ep_sub
                if len(meta_str) > 65:
                    meta_str = meta_str[:64] + "…"
                parts.append(meta_str)
        parts.append(app_suffix)
        return " — ".join(parts)

    def _dirty_state_changed(self) -> None:
        """Pure UI synchronization: title *, Opened Files dock, undo/redo menu states (S2).

        Mirrors self.is_dirty from open_documents[path]["dirty"] when the active document is cached.
        When the active path is NOT in open_documents (e.g., test_34 synthetic tmp path), PRESERVES
        the current self.is_dirty value unchanged.
        Calls _refresh_opened_files_list() exactly once.
        NEVER derives dirty state from undo_journal.is_clean() — that was the cross-file clobber bug.
        """
        if self.current_file_path:
            p = Path(self.current_file_path).resolve()
            if p in self.open_documents:
                # Mirror from authoritative per-document entry
                self.is_dirty = bool(self.open_documents[p].get("dirty", False))
            # If NOT in open_documents: preserve self.is_dirty unchanged (do not reset to False)

        try:
            self.title(self._build_window_title())
        except Exception:
            pass

        self._refresh_opened_files_list()
        self._sync_edit_menu_states()

    def _record_saved_checkpoint(self, file_path: Optional[Union[str, Path]],
                                  doc: Optional[Any], plain_text: str = "") -> None:
        """Record saved-state fingerprint for a document (S2 / Rule 13).

        Story docs: SHA-256 of doc.to_v2_text(). Plain-text: SHA-256 of plain_text.
        Called at: open_file() fresh load, open_file() reload_from_disk=True, on_save() primary success.
        Never mutates dirty flags; purely stores a comparison baseline.
        """
        if not file_path:
            return
        key = str(Path(file_path).resolve())
        try:
            content = self._doc_checkpoint_content(doc, plain_text)
            self._saved_state_checkpoints[key] = hashlib.sha256(
                content.encode("utf-8", errors="replace")
            ).hexdigest()
        except Exception as exc:
            self._saved_state_checkpoints.pop(key, None)
            if getattr(self, "logger", None):
                self.logger.warning("Checkpoint", f"Failed recording saved checkpoint for '{key}': {exc}")

        baselines = vars(self).setdefault("_adv_baselines", {})
        baselines.pop(key, None)
        sources = vars(self).setdefault("_adv_saved_sources", {})
        sources.pop(key, None)
        effective = vars(self).setdefault("_adv_saved_effective", {})
        effective.pop(key, None)
        if key in self._saved_state_checkpoints and isinstance(doc, StoryDocument):
            try:
                baselines[key], sources[key], effective[key] = (
                    adv_edits.snapshot(doc), adv_edits.saved_sources(doc),
                    adv_edits.saved_box_effective_values(doc))
                doc._adv_outstanding = False
            except Exception as exc:
                self.logger.warning("ADV", f"Saved comparison unavailable: {exc}")
            try:
                if doc is vars(self).get("current_doc") and vars(self).get("adv_inspector"):
                    self.adv_inspector.cancel_edit()
                    self._update_char_overflow_indicator()
            except Exception as exc:
                self.logger.warning("ADV", f"Saved marker refresh failed: {exc}")

    def _evaluate_checkpoints_for_op(self, op: Any) -> None:
        """After undo/redo delta loop: compare live fingerprints to saved checkpoints (S2).

        For each path touched by the op:
        - If a checkpoint exists and the live fingerprint matches → mark clean.
        - If no checkpoint exists → leave dirty as set by _mark_document_dirty (never clear speculatively).
        """
        touched: set = set()
        for delta in op.deltas:
            fp = getattr(delta, "file_path", None)
            if fp:
                try:
                    touched.add(Path(fp).resolve())
                except Exception:
                    pass
            elif hasattr(delta, "per_file"):
                for item in delta.per_file:
                    try:
                        fpath_str = item[0]
                        touched.add(Path(fpath_str).resolve())
                    except Exception:
                        pass
        if self.current_file_path:
            try:
                touched.add(Path(self.current_file_path).resolve())
            except Exception:
                pass

        for p in touched:
            key = str(p)
            entry = self.open_documents.get(p)
            if entry is None and hasattr(self, "_find_open_doc_key"):
                open_k = self._find_open_doc_key(p)
                if open_k is not None:
                    entry = self.open_documents.get(open_k)
                    key = str(open_k)
            if entry is not None:
                if entry.get("stale_disk_diverged", False):
                    entry["dirty"] = True
                    if self.current_file_path:
                        try:
                            if self._norm_meta_path_key(self.current_file_path) == self._norm_meta_path_key(p):
                                self.is_dirty = True
                        except Exception:
                            pass
                    continue
                saved_fp = self._saved_state_checkpoints.get(key)
                if not isinstance(saved_fp, str) or not saved_fp:
                    # Baseline absent or invalidated (e.g. failed checkpoint snapshot):
                    # consult undo_journal revision when file has recorded journal history.
                    journal = getattr(self, "undo_journal", None)
                    if journal is not None and hasattr(journal, "_lock"):
                        try:
                            with journal._lock:
                                j_state = journal._get_state(p)
                                has_history = bool(j_state.undo_stack or j_state.redo_stack or j_state.saved_revision != 0)
                                is_clean = (j_state.revision == j_state.saved_revision)
                            if has_history:
                                entry["dirty"] = not is_clean
                                if self.current_file_path:
                                    try:
                                        if self._norm_meta_path_key(self.current_file_path) == self._norm_meta_path_key(p):
                                            self.is_dirty = not is_clean
                                    except Exception:
                                        pass
                        except Exception as exc:
                            if getattr(self, "logger", None):
                                self.logger.warning("Checkpoint", f"Fallback dirty evaluation failed for '{key}': {exc}")
                    continue
                try:
                    doc = entry["subtitle"].doc if entry.get("subtitle") else entry.get("doc")
                    live_content = self._doc_checkpoint_content(doc, entry.get("plain_text", ""))
                    live_fp = hashlib.sha256(live_content.encode("utf-8", errors="replace")).hexdigest()
                except Exception as exc:
                    if getattr(self, "logger", None):
                        self.logger.warning("Checkpoint", f"Failed computing live checkpoint for '{key}': {exc}")
                    if any(getattr(d, "native_adv_override", None) is not None for d in op.deltas):
                        raise
                    continue

                is_clean = (live_fp == saved_fp)
                entry["dirty"] = not is_clean
                if self.current_file_path:
                    try:
                        if self._norm_meta_path_key(self.current_file_path) == self._norm_meta_path_key(p):
                            self.is_dirty = not is_clean
                    except Exception:
                        pass
            elif self.current_file_path:
                try:
                    if Path(self.current_file_path).resolve() == p and hasattr(self, "undo_journal"):
                        is_clean = self.undo_journal.is_clean(p)
                        self.is_dirty = not is_clean
                except Exception:
                    pass

    def _sync_clean_view_to_current_box(self) -> None:
        """
        Synchronize Page View dialogue and header controls to current_box_idx
        without tearing down the entire Continuous View canvas.
        """
        if getattr(self, "is_box0_active", False):
            return
        if not self.current_doc or not self.current_doc.boxes:
            return
        total = len(self.current_doc.boxes)
        self.current_box_idx = max(0, min(self.current_box_idx, total - 1))
        box = self.current_doc.boxes[self.current_box_idx]

        self._sync_speaker_controls_for_doc(self.current_doc, box)
        self._speaker_ac_user_typed = False
        if hasattr(self, "lbl_box_counter"):
            sync_pa01_nav_capsule(self, self.current_box_idx, total, False)
        if hasattr(self, "lbl_voice_cue"):
            update_voice_cue_badge(self, box.voice_cue, len(box.segs))
        if hasattr(self, "lbl_segs_badge"):
            self.lbl_segs_badge.config(text="")
        self._update_dialogue_select_box_ui()

        if hasattr(self, "txt_dialogue") and self.txt_dialogue.winfo_exists() and not self.var_continuous_view.get():
            self.txt_dialogue.config(state="normal")
            self.txt_dialogue.delete("1.0", tk.END)
            if self.var_preview_compiled.get():
                self._insert_compiled_ngui_text(self.txt_dialogue, "1.0", box.clean_text)
                self.txt_dialogue.config(state="disabled")
                self._clear_widget_owners("dialogue")
            else:
                self.txt_dialogue.insert("1.0", box.clean_text)
                self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
                self._highlight_ngui_tags()
                self._highlight_dialogue_matches()
            self._auto_resize_dialogue_box()
        self._update_char_overflow_indicator()

        if hasattr(self, "btn_prev"):
            can_prev = (self.current_box_idx > 0) or (self.current_doc and self.current_doc.has_metadata())
            self.btn_prev.config(state="normal" if can_prev else "disabled")
        if hasattr(self, "btn_next"):
            self.btn_next.config(state="normal" if self.current_box_idx < total - 1 else "disabled")

        self._update_raw_view()

    def _track_modified_box_uid(self, box_or_index: Any) -> None:
        """Keep stable box UIDs aligned with modified indices before XUAT resync."""
        box = box_or_index
        if isinstance(box_or_index, int):
            doc = getattr(self, "current_doc", None)
            if doc is None or not (0 <= box_or_index < len(getattr(doc, "boxes", []) or [])):
                return
            box = doc.boxes[box_or_index]
        b_uid = _get_box_uid(box)
        if b_uid is not None:
            if not hasattr(self, "_modified_box_uids"):
                self._modified_box_uids = set()
            self._modified_box_uids.add(b_uid)

    def _sync_modified_uids_from_indices(self) -> None:
        """Lift valid _modified_boxes indices into _modified_box_uids before structural AST mutations."""
        if not hasattr(self, "_modified_box_uids"):
            self._modified_box_uids = set()
        if not self.current_doc or not getattr(self.current_doc, "boxes", None):
            return
        for idx in getattr(self, "_modified_boxes", set()):
            if 0 <= idx < len(self.current_doc.boxes):
                b_uid = _get_box_uid(self.current_doc.boxes[idx])
                if b_uid is not None:
                    self._modified_box_uids.add(b_uid)

    def on_box_new(self) -> None:
        """Create and insert a new dialogue box after current box."""
        if vars(self).get("subtitle_session"):
            return
        if not self.current_doc:
            self.show_toast("No story document loaded")
            return
        if self._reject_unsupported_structural_op("New dialogue box"):
            return
        self._flush_quick_edit_session()
        self._sync_modified_uids_from_indices()
        sel_uids, box0_sel = self._snapshot_selected_box_uids()

        if getattr(self, "_is_speaker_pinned", False) and self._pinned_speaker_name is not None:
            cur_sp = self._pinned_speaker_name
        else:
            cur_sp = ""
        ins_idx = self.current_box_idx + 1 if self.current_doc.boxes else 0
        new_snap = BoxSnapshot(
            speaker=cur_sp,
            voice_cue="",
            kind="print" if cur_sp else "tag",
            seg_texts=[""],
        )
        inserted_box = self.current_doc.insert_box(ins_idx, new_snap)
        new_uid = _get_box_uid(inserted_box)
        if not hasattr(self, "_modified_box_uids"):
            self._modified_box_uids = set()
        if new_uid is not None:
            self._modified_box_uids.add(new_uid)
        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
        self.undo_journal.record(
            BoxStructuralDelta(
                op_type="insert",
                box_index=ins_idx,
                snapshots=[new_snap],
                file_path=str(self.current_file_path or ""),
                jp_keys=[None],
            ),
            label="New Box"
        )
        self.current_box_idx = ins_idx
        self._restore_selected_box_uids(sel_uids, box0_sel)
        self._resync_box_indices_from_uids()
        self._mark_document_dirty(self.current_file_path)
        self._modified_boxes.add(ins_idx)
        self._track_modified_box_uid(ins_idx)
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            self._render_continuous_view()
        self._sync_clean_view_to_current_box()
        self._dirty_state_changed()
        self.show_toast(f"➕ Created new Dialogue Box #{ins_idx + 1}")

    def on_insert_continuation_box(self) -> bool:
        """Insert a graduated 1-segment continuation box after the active dialogue box (PA-04)."""
        if vars(self).get("subtitle_session"):
            return False
        if not getattr(self, "current_doc", None) or not getattr(self.current_doc, "boxes", None):
            self.show_toast("No dialogue box available to insert a continuation box")
            return False
        if self._reject_unsupported_structural_op("Continuation box"):
            return False
        if getattr(self, "is_box0_active", False):
            self.show_toast("Cannot insert a continuation box from Meta (Dialogue Box #0)")
            return False

        raw_idx = getattr(self, "current_box_idx", -1)
        if isinstance(raw_idx, bool) or not isinstance(raw_idx, int) or not (0 <= raw_idx < len(self.current_doc.boxes)):
            self.show_toast("Invalid active dialogue box for continuation insertion")
            return False

        # Guard against active undo batches before flushing or mutating.
        journal = getattr(self, "undo_journal", None)
        if journal is not None:
            j_lock = getattr(journal, "_lock", None)
            if j_lock is not None:
                with j_lock:
                    in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
            else:
                in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
            if in_batch:
                self.show_toast("Cannot insert continuation box while an undo batch is active", is_error=True)
                return False

        # Flush all pending editor surfaces (Quick Edit, All Script cards, Dialogue/Speaker).
        if hasattr(self, "_flush_quick_edit_session"):
            self._flush_quick_edit_session()
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            if hasattr(self, "_flush_continuous_card_edits"):
                self._flush_continuous_card_edits()
        if hasattr(self, "_flush_active_widget"):
            if self._flush_active_widget() is False:
                return False

        # Re-verify preconditions after flush.
        doc = getattr(self, "current_doc", None)
        if doc is None or not getattr(doc, "boxes", None) or getattr(self, "is_box0_active", False):
            self.show_toast("No active dialogue box available after flushing edits")
            return False
        source_idx = getattr(self, "current_box_idx", -1)
        if isinstance(source_idx, bool) or not isinstance(source_idx, int) or not (0 <= source_idx < len(doc.boxes)):
            self.show_toast("Invalid active dialogue box after flushing edits")
            return False

        hazards = scan_continuation_hazards(doc, source_idx)

        # Lift valid modified indices into stable UIDs before structural mutation.
        self._sync_modified_uids_from_indices()
        if not hasattr(self, "_modified_box_uids"):
            self._modified_box_uids = set()
        if not hasattr(self, "_selected_boxes") or not isinstance(self._selected_boxes, set):
            self._selected_boxes = set()

        old_records = copy.deepcopy(doc.records)
        old_removed = set(doc.removed_records)
        old_locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())
        old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
        old_modified_uids = set(self._modified_box_uids)
        old_selected_boxes = set(self._selected_boxes)
        box0_selected = (-1 in old_selected_boxes)
        selected_uids = {
            _get_box_uid(doc.boxes[i])
            for i in old_selected_boxes
            if isinstance(i, int) and 0 <= i < len(doc.boxes) and _get_box_uid(doc.boxes[i]) is not None
        }

        self._clear_widget_owners()
        try:
            ins_idx = insert_continuation_box(doc, source_idx)
        except Exception as exc:
            doc.records = old_records
            doc.removed_records = old_removed
            doc._rebuild_boxes()
            self.logger.error("AST", f"Failed to insert continuation box after #{source_idx + 1}: {exc}")
            self.show_toast(f"Failed to insert continuation box: {exc}", is_error=True)
            return False

        inserted_box = doc.boxes[ins_idx]
        new_uid = _get_box_uid(inserted_box)
        if new_uid is not None:
            self._modified_box_uids.add(new_uid)
        new_modified_uids = set(self._modified_box_uids)
        new_records = copy.deepcopy(doc.records)
        new_removed = set(doc.removed_records)

        # Record one atomic DocumentRecordsDelta (zero JP-key registration per MAP-025 / DEC-19).
        delta = DocumentRecordsDelta(
            file_path=str(self.current_file_path or ""),
            old_records=old_records,
            new_records=new_records,
            old_removed_records=old_removed,
            new_removed_records=new_removed,
            old_box_idx=source_idx,
            new_box_idx=ins_idx,
            old_is_box0=False,
            new_is_box0=False,
            old_locked_uids=old_locked_uids,
            new_locked_uids=set(old_locked_uids),
            old_jp_by_uid=old_jp_by_uid,
            new_jp_by_uid=dict(old_jp_by_uid),
            old_modified_uids=old_modified_uids,
            new_modified_uids=new_modified_uids,
        )
        try:
            self.undo_journal.record(delta, label=f"Insert Continuation Box #{ins_idx + 1}")
        except Exception as exc:
            doc.records = old_records
            doc.removed_records = old_removed
            doc._rebuild_boxes()
            self._modified_box_uids = old_modified_uids
            self._selected_boxes = old_selected_boxes
            self._resync_box_indices_from_uids()
            self.logger.error("AST", f"Failed to record continuation box undo delta: {exc}")
            self.show_toast(f"Failed to record continuation box undo state: {exc}", is_error=True)
            return False

        # Remap selected boxes safely by surviving UID so shifted indices never point to wrong boxes.
        remapped_sel = {
            i for i, b in enumerate(doc.boxes)
            if _get_box_uid(b) in selected_uids
        }
        if box0_selected and doc.has_metadata():
            remapped_sel.add(-1)
        self._selected_boxes = remapped_sel
        self._reset_as_selection_anchor()

        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
                self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)

        self._resync_box_indices_from_uids()
        self.is_box0_active = False
        self.current_box_idx = ins_idx
        self._mark_document_dirty(self.current_file_path)

        self._update_views()
        self._sync_clean_view_to_current_box()
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None:
            dual.refresh_source()
            if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
                sync_cards = getattr(dual, "_sync_pool_cards", None)
                if callable(sync_cards):
                    sync_cards()
        self._dirty_state_changed()
        self._sync_edit_menu_states()

        if (
            not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
            and not (getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())
            and hasattr(self, "txt_dialogue")
        ):
            try:
                if self.txt_dialogue.winfo_exists():
                    self.txt_dialogue.focus_set()
            except Exception:
                pass

        if hazards:
            self.show_toast(
                f"Inserted continuation Dialogue Box #{ins_idx + 1} (near ADV control command)"
            )
        else:
            self.show_toast(f"Inserted continuation Dialogue Box #{ins_idx + 1}")
        if getattr(self, "logger", None):
            self.logger.info(
                "Edit",
                f"Inserted continuation box #{ins_idx + 1} after #{source_idx + 1} (hazards={len(hazards)})",
            )
        return True

    def on_delete_artificial_box(self) -> bool:
        """Delete artificial (inserted continuation) box(es) only; supports single pointer or _selected_boxes."""
        if vars(self).get("subtitle_session"):
            return False
        if not getattr(self, "current_doc", None) or not getattr(self.current_doc, "boxes", None):
            self.show_toast("No dialogue box available to delete")
            return False
        if self._reject_unsupported_structural_op("Delete inserted box"):
            return False

        journal = getattr(self, "undo_journal", None)
        if journal is not None:
            j_lock = getattr(journal, "_lock", None)
            if j_lock is not None:
                with j_lock:
                    in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
            else:
                in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
            if in_batch:
                self.show_toast("Cannot delete inserted box while an undo batch is active", is_error=True)
                return False

        if hasattr(self, "_flush_quick_edit_session"):
            self._flush_quick_edit_session()
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            if hasattr(self, "_flush_continuous_card_edits"):
                self._flush_continuous_card_edits()
        if hasattr(self, "_flush_active_widget"):
            if self._flush_active_widget() is False:
                return False

        doc = getattr(self, "current_doc", None)
        if doc is None or not getattr(doc, "boxes", None):
            self.show_toast("No active dialogue box available after flushing edits")
            return False

        if not hasattr(self, "_selected_boxes") or not isinstance(self._selected_boxes, set):
            self._selected_boxes = set()

        sel_dialogue = sorted(
            i for i in self._selected_boxes
            if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(doc.boxes)
        )
        old_box_idx = int(getattr(self, "current_box_idx", 0))
        old_is_box0 = bool(getattr(self, "is_box0_active", False))

        multi_mode = bool(sel_dialogue)
        skipped_protected = 0
        if multi_mode:
            deletable_indices = [
                i for i in sel_dialogue
                if is_artificial_box(doc, i) and not self.is_box_locked(i)
            ]
            skipped_protected = len(sel_dialogue) - len(deletable_indices)
            if not deletable_indices:
                self.show_toast("No deletable inserted boxes in selection — original story boxes are protected")
                return False
        else:
            if old_is_box0:
                self.show_toast("Meta (Dialogue Box #0) cannot be deleted")
                return False
            if not (0 <= old_box_idx < len(doc.boxes)):
                self.show_toast("Invalid active dialogue box after flushing edits")
                return False
            if not is_artificial_box(doc, old_box_idx):
                self.show_toast("Original story boxes are protected and cannot be deleted")
                return False
            if self.is_box_locked(old_box_idx):
                self.show_toast("Unlock this inserted box (Ctrl+L) before deleting")
                return False
            deletable_indices = [old_box_idx]

        self._sync_modified_uids_from_indices()
        if not hasattr(self, "_modified_box_uids"):
            self._modified_box_uids = set()

        target_uids = {
            _get_box_uid(doc.boxes[i])
            for i in deletable_indices
            if _get_box_uid(doc.boxes[i]) is not None
        }
        old_records = copy.deepcopy(doc.records)
        old_removed = set(doc.removed_records)
        old_locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())
        old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
        old_modified_uids = set(self._modified_box_uids)
        old_selected_boxes = set(self._selected_boxes)
        box0_selected = (-1 in old_selected_boxes)
        surviving_selected_uids = {
            _get_box_uid(doc.boxes[i])
            for i in old_selected_boxes
            if isinstance(i, int) and 0 <= i < len(doc.boxes)
            and _get_box_uid(doc.boxes[i]) is not None
            and i not in deletable_indices
        }
        active_uid = (
            _get_box_uid(doc.boxes[old_box_idx])
            if (not old_is_box0 and 0 <= old_box_idx < len(doc.boxes))
            else None
        )

        self._clear_widget_owners()
        next_idx = 0
        try:
            for d_idx in sorted(deletable_indices, reverse=True):
                next_idx = delete_artificial_box(doc, d_idx)
        except Exception as exc:
            doc.records = old_records
            doc.removed_records = old_removed
            doc._rebuild_boxes()
            if getattr(self, "logger", None):
                self.logger.error("AST", f"Failed to delete inserted box(es): {exc}")
            self.show_toast(f"Failed to delete inserted box(es): {exc}", is_error=True)
            return False

        if active_uid is not None and active_uid not in target_uids and doc.boxes:
            resolved_active = next(
                (i for i, b in enumerate(doc.boxes) if _get_box_uid(b) == active_uid),
                None,
            )
            if resolved_active is not None:
                next_idx = resolved_active
        elif doc.boxes:
            next_idx = max(0, min(next_idx, len(doc.boxes) - 1))
        else:
            next_idx = 0

        for t_uid in target_uids:
            self._modified_box_uids.discard(t_uid)
            if hasattr(self, "_original_jp_by_uid") and t_uid in self._original_jp_by_uid:
                self._original_jp_by_uid.pop(t_uid, None)
        new_modified_uids = set(self._modified_box_uids)
        new_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
        new_locked_uids = set(old_locked_uids) - target_uids
        new_records = copy.deepcopy(doc.records)
        new_removed = set(doc.removed_records)
        new_is_box0 = bool(old_is_box0 and doc.has_metadata() and multi_mode)

        label = (
            f"Delete {len(deletable_indices)} Inserted Boxes"
            if len(deletable_indices) > 1
            else f"Delete Inserted Box #{deletable_indices[0] + 1}"
        )
        delta = DocumentRecordsDelta(
            file_path=str(self.current_file_path or ""),
            old_records=old_records,
            new_records=new_records,
            old_removed_records=old_removed,
            new_removed_records=new_removed,
            old_box_idx=old_box_idx,
            new_box_idx=next_idx,
            old_is_box0=old_is_box0,
            new_is_box0=new_is_box0,
            old_locked_uids=old_locked_uids,
            new_locked_uids=new_locked_uids,
            old_jp_by_uid=old_jp_by_uid,
            new_jp_by_uid=new_jp_by_uid,
            old_modified_uids=old_modified_uids,
            new_modified_uids=new_modified_uids,
        )
        try:
            self.undo_journal.record(delta, label=label)
        except Exception as exc:
            doc.records = old_records
            doc.removed_records = old_removed
            doc._rebuild_boxes()
            self._modified_box_uids = old_modified_uids
            self._original_jp_by_uid = old_jp_by_uid
            self._selected_boxes = old_selected_boxes
            self._resync_box_indices_from_uids()
            if getattr(self, "logger", None):
                self.logger.error("AST", f"Failed to record inserted box deletion undo delta: {exc}")
            self.show_toast(f"Failed to record deletion undo state: {exc}", is_error=True)
            return False

        if target_uids and hasattr(self, "sync_manager") and self.sync_manager is not None:
            if hasattr(self.sync_manager, "unregister_jp_keys"):
                self.sync_manager.unregister_jp_keys(target_uids)

        remapped_sel = {
            i for i, b in enumerate(doc.boxes)
            if _get_box_uid(b) in surviving_selected_uids
        }
        if box0_selected and doc.has_metadata():
            remapped_sel.add(-1)
        self._selected_boxes = remapped_sel
        self._reset_as_selection_anchor()
        self._locked_box_uids = new_locked_uids

        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
                self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
                self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)

        self._resync_box_indices_from_uids()
        self.is_box0_active = new_is_box0
        self.current_box_idx = next_idx
        self._mark_document_dirty(self.current_file_path)

        self._update_views()
        self._sync_clean_view_to_current_box()
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None:
            dual.refresh_source()
            if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
                sync_cards = getattr(dual, "_sync_pool_cards", None)
                if callable(sync_cards):
                    sync_cards()
        self._dirty_state_changed()
        self._sync_edit_menu_states()

        if (
            not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
            and not (getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())
            and hasattr(self, "txt_dialogue")
        ):
            try:
                if self.txt_dialogue.winfo_exists():
                    self.txt_dialogue.focus_set()
            except Exception:
                pass

        if len(deletable_indices) == 1 and not skipped_protected:
            toast_msg = f"Deleted inserted Dialogue Box #{deletable_indices[0] + 1}"
        elif skipped_protected:
            toast_msg = f"Deleted {len(deletable_indices)} inserted Dialogue Box(es) ({skipped_protected} protected/locked skipped)"
        else:
            toast_msg = f"Deleted {len(deletable_indices)} inserted Dialogue Box(es)"
        self.show_toast(toast_msg)
        if getattr(self, "logger", None):
            self.logger.info("Edit", toast_msg)
        return True

    def on_box_copy(self) -> None:
        """Copy selected box(es) or current box to box clipboard using CSIF format (Part C.1)."""
        if vars(self).get("subtitle_session"):
            return
        if not self.current_doc or not self.current_doc.boxes:
            self.show_toast("No story document loaded")
            return
        self._commit_widget_edit()
        sel_set = set(getattr(self, "_selected_boxes", set()) or ())
        box0_active = bool(getattr(self, "is_box0_active", False))
        copy_meta_only = (not sel_set) and box0_active
        if sel_set:
            targets = sorted(sel_set)
        elif box0_active:
            targets = []
        else:
            targets = [self.current_box_idx]
        targets = [idx for idx in targets if 0 <= idx < len(self.current_doc.boxes)]
        if not targets:
            if (copy_meta_only or -1 in sel_set) and self.current_doc.has_metadata():
                meta_csif = serialize(self.current_doc, scope="metadata", include_metadata=True)
                if meta_csif:
                    if self.safe_clipboard_set(meta_csif) is False:
                        self.show_toast("Failed to copy Meta (Dialogue Box #0) metadata to clipboard", is_error=True)
                        self.set_status("Failed to copy Meta (Dialogue Box #0) metadata (OS clipboard busy).", is_error=True)
                        return
                    self._box_clipboard = []
                    self._box_clipboard_jp_keys = None
                    self._box_clipboard_text = meta_csif
                    self.show_toast("📋📦 Copied Meta (Dialogue Box #0) metadata (CSIF)")
                    self.lbl_status.config(text="Copied Meta (Dialogue Box #0) metadata in CSIF format to clipboard")
                    return
            self.show_toast("No dialogue boxes selected to copy")
            return

        include_meta = True if (-1 in sel_set) else "auto"

        csif_str = serialize(
            self.current_doc,
            scope="selection",
            box_indices=targets,
            include_metadata=include_meta
        )

        if self.safe_clipboard_set(csif_str) is False:
            self.show_toast("Failed to copy dialogue box(es) to clipboard", is_error=True)
            self.set_status("Failed to copy dialogue box(es) to clipboard (OS clipboard busy).", is_error=True)
            return

        self._box_clipboard = [self._snapshot_box(self.current_doc.boxes[idx]) for idx in targets]
        orig_jp_map = getattr(self, "_original_jp_by_uid", {}) or {}
        self._box_clipboard_jp_keys = [
            orig_jp_map.get(_get_box_uid(self.current_doc.boxes[idx]))
            for idx in targets
        ]
        self._box_clipboard_text = csif_str
        self.show_toast(f"📋📦 Copied {len(targets)} dialogue box(es) (CSIF)")
        self.lbl_status.config(text=f"Copied {len(targets)} dialogue box(es) in CSIF format to clipboard")

    def on_box_cut(self) -> None:
        """Cut selected box(es) or current box in one undo batch."""
        if vars(self).get("subtitle_session"):
            return
        if not self.current_doc or not self.current_doc.boxes:
            self.show_toast("No story document loaded")
            return
        if self._reject_unsupported_structural_op("Cut dialogue box"):
            return
        self._flush_quick_edit_session()
        raw_targets = sorted(self._selected_boxes) if self._selected_boxes else [self.current_box_idx]
        raw_targets = [idx for idx in raw_targets if 0 <= idx < len(self.current_doc.boxes)]
        if not raw_targets:
            return

        unlocked_targets = [idx for idx in raw_targets if not self.is_box_locked(idx)]
        locked_count = len(raw_targets) - len(unlocked_targets)
        if locked_count > 0:
            self.show_toast(f"🔒 Skipped {locked_count} locked dialogue box(es).")
        if not unlocked_targets:
            return

        self._sync_modified_uids_from_indices()
        targets = unlocked_targets
        self._selected_boxes = set(targets)
        self.on_box_copy()
        orig_jp_map = getattr(self, "_original_jp_by_uid", None)
        deleted_uids = [_get_box_uid(self.current_doc.boxes[idx]) for idx in targets]
        deleted_jp_keys = [
            (orig_jp_map.get(uid) if isinstance(orig_jp_map, dict) else None)
            for uid in deleted_uids
        ]
        deleted_snapshots = self.current_doc.delete_boxes(targets)
        for duid in deleted_uids:
            if duid is not None:
                if isinstance(orig_jp_map, dict):
                    orig_jp_map.pop(duid, None)
                if hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids.discard(duid)
                if hasattr(self, "_locked_box_uids"):
                    self._locked_box_uids.discard(duid)
        if hasattr(self, "sync_manager") and self.sync_manager is not None and hasattr(self.sync_manager, "unregister_jp_keys"):
            self.sync_manager.unregister_jp_keys(deleted_uids)
        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                if isinstance(orig_jp_map, dict):
                    self.open_documents[open_k]["original_jp_by_uid"] = dict(orig_jp_map)
                if hasattr(self, "_modified_box_uids"):
                    self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
        self.undo_journal.record(
            BoxStructuralDelta(
                op_type="delete",
                box_index=targets[0],
                snapshots=deleted_snapshots,
                indices=list(targets),
                file_path=str(self.current_file_path or ""),
                jp_keys=deleted_jp_keys,
            ),
            label="Cut Box(es)"
        )
        self._selected_boxes.clear()
        if hasattr(self, "_reset_as_selection_anchor"):
            self._reset_as_selection_anchor()
        var_sel = getattr(self, "var_select_box_mode", None)
        if var_sel is not None and hasattr(var_sel, "set"):
            try:
                var_sel.set(False)
            except Exception:
                pass
        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["selected_boxes"] = set()
        self._resync_box_indices_from_uids()
        if self.current_box_idx >= len(self.current_doc.boxes):
            self.current_box_idx = max(0, len(self.current_doc.boxes) - 1)
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
        self.show_toast(f"✂📦 Cut {len(targets)} dialogue box(es)")

    @staticmethod
    def _clone_box_snapshot(snap: BoxSnapshot) -> BoxSnapshot:
        """Return an independent deep copy of a BoxSnapshot preserving all 6 fields."""
        return BoxSnapshot(
            speaker=snap.speaker,
            voice_cue=snap.voice_cue,
            kind=snap.kind,
            seg_texts=list(snap.seg_texts),
            raw_breaks=list(snap.raw_breaks) if snap.raw_breaks is not None else None,
            extra_args=[list(ea) for ea in snap.extra_args] if snap.extra_args is not None else None,
        )

    def _show_box_paste_mode_dialog(
        self,
        block_count: int,
        sp_desc: str,
        selected_targets: List[int],
        total_boxes: int,
        is_box0: bool = False,
    ) -> Optional[str]:
        """Modal 3-way Paste Box chooser: Insert after Box #N (or before #1 on Box 0), Replace selected, or Cancel."""
        t = self.theme
        dlg = tk.Toplevel(self)
        dlg.title("Paste Box(es)")
        dlg.transient(self)
        dlg.resizable(False, False)
        dlg.configure(bg=t["bg_panel"])

        choice: List[Optional[str]] = [None]

        def _choose(val: Optional[str]) -> None:
            choice[0] = val
            safe_grab_release(dlg)
            if dlg.winfo_exists():
                dlg.destroy()

        frame = tk.Frame(dlg, bg=t["bg_panel"], padx=16, pady=14)
        frame.pack(fill="both", expand=True)

        tk.Label(
            frame,
            text=f"Paste {block_count} Box(es) from Clipboard",
            font=("Segoe UI", 11, "bold"),
            fg=t["misora_pink"],
            bg=t["bg_panel"],
        ).pack(anchor="w", pady=(0, 6))

        if is_box0 or total_boxes == 0:
            ins_desc = "before Box #1" if total_boxes > 0 else "at beginning"
        else:
            ins_desc = f"after Box #{self.current_box_idx + 1}"

        sel_count = len(selected_targets)
        has_box0_sel = any(i < 0 for i in selected_targets)
        locked_targets = [i for i in selected_targets if 0 <= i < total_boxes and self.is_box_locked(i)]
        can_replace = (
            total_boxes > 0
            and sel_count > 0
            and not has_box0_sel
            and sel_count == block_count
            and not locked_targets
        )

        notes = [f"Speakers: {sp_desc}"]
        if sel_count == 0:
            notes.append("Select target box(es) first to Replace")
        elif has_box0_sel:
            notes.append("Box 0 (metadata) cannot be replaced.")
        elif sel_count != block_count:
            notes.append(f"Selected {sel_count} boxes, but clipboard contains {block_count} boxes.")
        elif locked_targets:
            locked_str = ", ".join(f"#{i + 1}" for i in locked_targets)
            notes.append(f"Locked target(s) {locked_str} block Replace.")
        else:
            sel_str = ", ".join(f"#{i + 1}" for i in selected_targets[:5])
            if sel_count > 5:
                sel_str += f", ... (+{sel_count - 5})"
            notes.append(f"Replace targets: {sel_str}")

        tk.Label(
            frame,
            text="\n".join(notes),
            font=("Segoe UI", 9),
            fg=t["fg_text"],
            bg=t["bg_panel"],
            justify="left",
        ).pack(anchor="w", pady=(0, 12))

        ico_ins = self.get_icon("BoxInsert", (20, 20), dpi_aware=True)
        ico_rep = self.get_icon("BoxReplace", (20, 20), dpi_aware=True)
        setattr(dlg, "_paste_mode_icons", (ico_ins, ico_rep))

        btn_ins_kw: Dict[str, Any] = {}
        if ico_ins is not None:
            btn_ins_kw["image"] = ico_ins
            btn_ins_kw["compound"] = "left"

        btn_ins = tk.Button(
            frame,
            text=f"Insert {ins_desc}",
            font=("Segoe UI", 9, "bold"),
            bg=t["highlight_bg"],
            fg=best_contrast_fg(t["highlight_bg"]),
            relief="raised",
            bd=1,
            padx=10,
            pady=5,
            cursor="hand2" if bool(getattr(getattr(self, "current_doc", None), "supports_structural_edits", True)) else "arrow",
            state="normal" if bool(getattr(getattr(self, "current_doc", None), "supports_structural_edits", True)) else "disabled",
            command=lambda: _choose("insert"),
            **btn_ins_kw,
        )
        btn_ins.pack(fill="x", pady=2)

        rep_label = (
            f"Replace {sel_count} Selected Box(es)"
            if sel_count > 0
            else "Replace (Select target box(es) first to Replace)"
        )
        btn_rep_kw: Dict[str, Any] = {}
        if ico_rep is not None:
            btn_rep_kw["image"] = ico_rep
            btn_rep_kw["compound"] = "left"

        btn_rep = tk.Button(
            frame,
            text=rep_label,
            font=("Segoe UI", 9),
            bg=t["bg_editor"],
            fg=t["fg_text"] if can_replace else t["fg_muted"],
            relief="raised",
            bd=1,
            padx=10,
            pady=5,
            cursor="hand2" if can_replace else "arrow",
            state="normal" if can_replace else "disabled",
            command=lambda: _choose("replace"),
            **btn_rep_kw,
        )
        btn_rep.pack(fill="x", pady=2)

        btn_cancel = tk.Button(
            frame,
            text="Cancel",
            font=("Segoe UI", 9),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            relief="groove",
            bd=1,
            padx=10,
            pady=5,
            cursor="hand2",
            command=lambda: _choose(None),
        )
        btn_cancel.pack(fill="x", pady=(6, 0))

        dlg.bind("<Escape>", lambda e: _choose(None))
        dlg.protocol("WM_DELETE_WINDOW", lambda: _choose(None))
        dlg.update_idletasks()
        try:
            px = self.winfo_rootx() + max(0, (self.winfo_width() - dlg.winfo_width()) // 2)
            py = self.winfo_rooty() + max(0, (self.winfo_height() - dlg.winfo_height()) // 2)
            dlg.geometry(f"+{px}+{py}")
        except Exception:
            pass
        try:
            dlg.grab_set()
            dlg.focus_set()
            self.wait_window(dlg)
        except Exception:
            pass
        return choice[0]

    def on_box_paste(self, confirm: bool = True, mode: Optional[str] = None) -> None:
        """Paste box(es) from clipboard: Insert after cursor (or before Box #1 on Box 0) or Replace _selected_boxes (U-01)."""
        if vars(self).get("subtitle_session"):
            return
        if not self.current_doc:
            self.show_toast("No story document loaded")
            return
        self._flush_quick_edit_session()

        clip_text = self.safe_clipboard_get()
        if self._is_glossary_armed() and has_glossary_envelope(clip_text):
            self.on_paste_glossary_response(script_text=clip_text, source_label="Box Paste Clipboard", confirm=confirm)
            return
        if getattr(self, "_box_clipboard_text", None) != clip_text:
            self._box_clipboard = None
            self._box_clipboard_text = None
            self._box_clipboard_jp_keys = None

        snaps_to_apply: List[BoxSnapshot] = []
        clip_jp_keys: List[Optional[str]] = []
        parsed_meta_only = False
        if getattr(self, "_box_clipboard", None):
            snaps_to_apply = [self._clone_box_snapshot(snap) for snap in self._box_clipboard]
            raw_clip_jp = getattr(self, "_box_clipboard_jp_keys", None)
            if isinstance(raw_clip_jp, list) and len(raw_clip_jp) == len(snaps_to_apply):
                clip_jp_keys = list(raw_clip_jp)
            else:
                clip_jp_keys = [None] * len(snaps_to_apply)
        elif clip_text.strip():
            try:
                result = parse(clip_text)
            except Exception as exc:
                self.show_toast(f"Invalid clipboard script: {exc}")
                self.set_status(f"Paste aborted: {exc}", is_error=True)
                return
            parsed_blocks = result.blocks
            if parsed_blocks:
                snaps_to_apply = [
                    BoxSnapshot(
                        speaker="" if b.is_narration else b.speaker,
                        voice_cue="",
                        kind="tag" if (b.is_narration or not b.speaker) else "print",
                        seg_texts=[b.text],
                    )
                    for b in parsed_blocks
                ]
                clip_jp_keys = [None] * len(snaps_to_apply)
            elif not result.metadata.is_empty() and self.current_doc.has_metadata():
                parsed_meta_only = True

        if not snaps_to_apply:
            if parsed_meta_only and (mode is None or mode == "replace"):
                self._show_paste_preview_and_apply(
                    clip_text, source_label="Box Paste Clipboard", confirm=confirm
                )
                return
            self.show_toast("Dialogue Box clipboard is empty")
            return

        if self._is_glossary_armed():
            box_leaks = []
            for s_idx, snap in enumerate(snaps_to_apply):
                sp_f = scan_xu003_text(getattr(snap, "speaker", "") or "", location=f"BoxClipboard[{s_idx + 1}] speaker")
                box_leaks.extend(sp_f)
                for seg_i, st in enumerate(getattr(snap, "seg_texts", ()) or ()):
                    box_leaks.extend(scan_xu003_text(st or "", location=f"BoxClipboard[{s_idx + 1}] seg[{seg_i}]"))
            if box_leaks:
                summary = format_xu003_summary(box_leaks)
                messagebox.showerror(
                    "Placeholder Leak Blocked",
                    f"Cannot paste box(es) containing glossary placeholder tokens:\n\n{summary}",
                    parent=self,
                )
                return

        block_count = len(snaps_to_apply)
        first_speakers = [(s.speaker if s.speaker else "(Narration)") for s in snaps_to_apply[:3]]
        sp_desc = ", ".join(first_speakers)
        if block_count > 3:
            sp_desc += f", ... (+{block_count - 3} more)"

        total_boxes = len(self.current_doc.boxes)
        selected_targets = sorted(getattr(self, "_selected_boxes", set()))
        is_box0 = bool(getattr(self, "is_box0_active", False))

        if mode is None:
            if confirm:
                reason, can_paste = box_action_state(self)
                if not can_paste:
                    self.show_toast(reason or "Cannot paste dialogue boxes here")
                    return
                chosen = self._show_box_paste_mode_dialog(
                    block_count=block_count,
                    sp_desc=sp_desc,
                    selected_targets=selected_targets,
                    total_boxes=total_boxes,
                    is_box0=is_box0,
                )
                if not chosen:
                    return
                mode = chosen
            else:
                mode = "replace" if self._is_lipsync_doc(self.current_doc) else "insert"

        if mode == "insert":
            if self._reject_unsupported_structural_op("Insert dialogue box(es)"):
                return
            sel_uids, box0_sel = self._snapshot_selected_box_uids()
            if is_box0 or not self.current_doc.boxes:
                ins_idx = 0
            else:
                ins_idx = self.current_box_idx + 1
            inserted_jp_keys: List[Optional[str]] = []
            pending_jp_regs = []
            try:
                with _document_edit_checkpoint(self), self.undo_journal.batch(f"Paste {block_count} Box(es)"):
                    self._sync_modified_uids_from_indices()
                    if not hasattr(self, "_original_jp_by_uid") or self._original_jp_by_uid is None:
                        self._original_jp_by_uid = {}
                    for offset, snap in enumerate(snaps_to_apply):
                        target_idx = ins_idx + offset
                        inserted_box = self.current_doc.insert_box(target_idx, snap)
                        new_uid = _get_box_uid(inserted_box)
                        jp_val = clip_jp_keys[offset] if offset < len(clip_jp_keys) else None
                        inserted_jp_keys.append(jp_val)
                        if new_uid is not None:
                            self._modified_box_uids.add(new_uid)
                            if jp_val:
                                self._original_jp_by_uid[new_uid] = jp_val
                                pending_jp_regs.append((new_uid, jp_val))
                        self._modified_boxes.add(target_idx)
                        self._track_modified_box_uid(target_idx)

                    self.undo_journal.record(
                        BoxStructuralDelta(
                            op_type="insert",
                            box_index=ins_idx,
                            snapshots=snaps_to_apply,
                            file_path=str(self.current_file_path or ""),
                            jp_keys=inserted_jp_keys,
                        )
                    )
            except Exception as exc:
                self.logger.exception("Box Insert paste failed; rolled back document:", exc)
                self.set_status(f"Insert paste failed (rolled back): {exc}", is_error=True)
                return

            if vars(self).get("sync_manager") is not None:
                for new_uid, jp_val in pending_jp_regs:
                    self.sync_manager.register_jp_key(new_uid, jp_val)

            if self.current_file_path and hasattr(self, "open_documents"):
                open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
                    self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
            self.is_box0_active = False
            self.current_box_idx = ins_idx + len(snaps_to_apply) - 1
            self._restore_selected_box_uids(sel_uids, box0_sel)
            self._resync_box_indices_from_uids()
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()
            self.show_toast(f"📥📦 Inserted {len(snaps_to_apply)} dialogue box(es)")
            return

        if mode != "replace":
            return

        # Strict Replace Mode Contract (U-01):
        if not selected_targets:
            self.show_toast("No dialogue boxes selected to replace.")
            self.set_status("Paste Replace aborted: no dialogue boxes selected.", is_error=True)
            return

        if any(i < 0 or i >= total_boxes for i in selected_targets):
            self.show_toast("Meta (Dialogue Box #0) cannot be replaced.")
            self.set_status("Paste Replace aborted: Meta (Dialogue Box #0) cannot be replaced.", is_error=True)
            return

        if len(selected_targets) != block_count:
            msg = f"Selected {len(selected_targets)} dialogue boxes, but clipboard contains {block_count} dialogue boxes."
            self.show_toast(msg)
            self.set_status(f"Paste Replace aborted: {msg}", is_error=True)
            return

        locked_list = [i for i in selected_targets if self.is_box_locked(i)]
        if locked_list:
            locked_str = ", ".join(f"#{i + 1}" for i in locked_list)
            msg = f"Dialogue Box(es) {locked_str} are locked. No dialogue boxes replaced."
            self.show_toast(f"🔒 {msg}")
            self.set_status(f"Paste Replace aborted: {msg}", is_error=True)
            return

        # Stage & validate all replacement targets BEFORE mutating any record
        staged_ops: List[Tuple[int, BoxSnapshot]] = []
        is_ls_doc = self._is_lipsync_doc(self.current_doc)
        doc_rec_uids = (
            {r.uid for r in self.current_doc.all_records}
            if is_ls_doc
            else {r.uid for r in self.current_doc.records}
        )

        for t_idx, snap in zip(selected_targets, snaps_to_apply):
            if not isinstance(snap, BoxSnapshot) or snap.kind not in ("print", "tag", "lipsync") or not snap.seg_texts:
                self.set_status("Paste Replace aborted: invalid BoxSnapshot.", is_error=True)
                self.show_toast("Paste Replace aborted: invalid snapshot")
                return
            t_box = self.current_doc.boxes[t_idx]
            if any(seg.record.uid not in doc_rec_uids for seg in t_box.segs):
                self.set_status("Paste Replace aborted: unowned record in target box.", is_error=True)
                return
            staged_ops.append((t_idx, self._clone_box_snapshot(snap)))

        file_str = str(self.current_file_path or "")
        recorded_deltas: List[BoxSnapshotReplaceDelta] = []
        replaced_old_uids: List[int] = []
        pending_jp_regs: List[Tuple[int, str]] = []

        try:
            with _document_edit_checkpoint(self), self.undo_journal.batch(f"Replace {len(staged_ops)} Box(es)"):
                self._sync_modified_uids_from_indices()
                for t_idx, new_snap in staged_ops:
                    old_uid = self.current_doc.boxes[t_idx].uid
                    if is_ls_doc:
                        old_snap = self._snapshot_box(self.current_doc.boxes[t_idx])
                        self.current_doc.replace_box(t_idx, new_snap)
                        effective_new_snap = self._snapshot_box(self.current_doc.boxes[t_idx])
                    else:
                        old_snap = self.current_doc.replace_box(t_idx, new_snap)
                        effective_new_snap = self._clone_box_snapshot(new_snap)
                    new_uid = self.current_doc.boxes[t_idx].uid
                    if old_uid is not None:
                        replaced_old_uids.append(old_uid)
                    if old_uid in self._original_jp_by_uid:
                        jp_val = self._original_jp_by_uid.pop(old_uid)
                        self._original_jp_by_uid[new_uid] = jp_val
                        if new_uid is not None and jp_val:
                            pending_jp_regs.append((new_uid, jp_val))
                    if not hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids = set()
                    self._modified_box_uids.discard(old_uid)
                    if new_uid is not None:
                        self._modified_box_uids.add(new_uid)
                    recorded_deltas.append(
                        BoxSnapshotReplaceDelta(
                            box_index=t_idx,
                            old_snapshot=old_snap,
                            new_snapshot=effective_new_snap,
                            file_path=file_str,
                            box_uid=None,
                            source="box_replace",
                        )
                    )
                for delta in recorded_deltas:
                    self.undo_journal.record(delta)
        except Exception as exc:
            self.logger.exception("Box Replace paste failed; rolled back document:", exc)
            self.set_status(f"Replace paste failed (rolled back): {exc}", is_error=True)
            self.show_toast("Replace paste failed; document unchanged")
            return

        if hasattr(self, "sync_manager") and self.sync_manager is not None:
            if replaced_old_uids and hasattr(self.sync_manager, "unregister_jp_keys"):
                self.sync_manager.unregister_jp_keys(replaced_old_uids)
            for n_uid, jp_val in pending_jp_regs:
                self.sync_manager.register_jp_key(n_uid, jp_val)

        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)

        self.is_box0_active = False
        self.current_box_idx = staged_ops[-1][0]
        self._resync_box_indices_from_uids()
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()

        msg = f"Replaced {len(recorded_deltas)} dialogue box(es)"
        self.show_toast(f"🔄📦 {msg}")
        self.lbl_status.config(text=msg)

    def _on_card_paste_caret(self, box_idx: int, txt_widget: tk.Text) -> str:
        """Intercept paste on card editors to perform caret-aware paste or CSIF handling."""
        clip_text = self.safe_clipboard_get()
        if not clip_text:
            return ""

        if self._is_glossary_armed() and has_glossary_envelope(clip_text):
            self.on_paste_glossary_response(script_text=clip_text, source_label="Card Clipboard")
            return "break"

        if sniff_format(clip_text) == "csif":
            self._handle_editor_csif_paste(txt_widget, clip_text)
            return "break"

        if "\n\n\n" not in clip_text:
            return ""

        chunks = clip_text.split("\n\n\n")
        if len(chunks) <= 1:
            return ""

        if self._is_glossary_armed():
            chunk_leaks = []
            for ci, ch_txt in enumerate(chunks):
                chunk_leaks.extend(scan_xu003_text(ch_txt, location=f"CardPaste chunk {ci + 1}"))
            if chunk_leaks:
                summary = format_xu003_summary(chunk_leaks)
                messagebox.showerror(
                    "Placeholder Leak Blocked",
                    f"Cannot paste multi-box text containing glossary placeholder tokens:\n\n{summary}",
                    parent=self,
                )
                return "break"

        try:
            sel_ranges = txt_widget.tag_ranges("sel")
            if sel_ranges:
                head = txt_widget.get("1.0", sel_ranges[0])
                tail = txt_widget.get(sel_ranges[1], "end-1c")
            else:
                ins = txt_widget.index("insert")
                head = txt_widget.get("1.0", ins)
                tail = txt_widget.get(ins, "end-1c")
        except Exception:
            head = txt_widget.get("1.0", "end-1c")
            tail = ""

        if not self.current_doc or not self.current_doc.boxes:
            return "break"

        # Check if all target boxes are locked (Technical Guard 2 / BUG-10)
        total_boxes = len(self.current_doc.boxes)
        targets_to_mutate = []
        for offset in range(len(chunks)):
            t_idx = box_idx + offset
            if t_idx < total_boxes:
                if not self.is_box_locked(t_idx):
                    targets_to_mutate.append(t_idx)
            else:
                targets_to_mutate.append(t_idx)

        if not targets_to_mutate:
            self.show_toast("🔒 All target dialogue boxes are locked against edits.")
            return "break"

        mutated_count = 0
        structural_inserted = False
        self._flush_quick_edit_session()
        self._sync_modified_uids_from_indices()
        sel_uids, box0_sel = self._snapshot_selected_box_uids()
        self.undo_journal.begin_batch("Multi-box Delimiter Paste")
        try:
            if not self.is_box_locked(box_idx):
                b0 = self.current_doc.boxes[box_idx]
                first_text = head + chunks[0]
                self.current_doc.inject_box(box_idx, None, first_text)
                self.undo_journal.record(
                    BoxEditDelta(
                        box_index=box_idx,
                        old_speaker=b0.speaker,
                        new_speaker=b0.speaker,
                        old_text=b0.clean_text,
                        new_text=first_text,
                        file_path=str(self.current_file_path or ""),
                        box_uid=b0.uid,
                        source="paste_caret",
                    )
                )
                self._modified_boxes.add(box_idx)
                self._track_modified_box_uid(box_idx)
                if not hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids = set()
                b0_uid = _get_box_uid(self.current_doc.boxes[box_idx])
                if b0_uid is not None:
                    self._modified_box_uids.add(b0_uid)
                mutated_count += 1

            for offset, chunk in enumerate(chunks[1:], start=1):
                target_idx = box_idx + offset
                if target_idx < len(self.current_doc.boxes) and self.is_box_locked(target_idx):
                    continue
                is_last = (offset == len(chunks) - 1)
                if target_idx < len(self.current_doc.boxes):
                    orig_b = self.current_doc.boxes[target_idx]
                    orig_text = orig_b.clean_text
                    new_text = (chunk + tail + orig_text) if is_last else (chunk + orig_text)
                    self.current_doc.inject_box(target_idx, None, new_text)
                    self.undo_journal.record(
                        BoxEditDelta(
                            box_index=target_idx,
                            old_speaker=orig_b.speaker,
                            new_speaker=orig_b.speaker,
                            old_text=orig_text,
                            new_text=new_text,
                            file_path=str(self.current_file_path or ""),
                            box_uid=orig_b.uid,
                            source="paste_caret",
                        )
                    )
                    self._modified_boxes.add(target_idx)
                    self._track_modified_box_uid(target_idx)
                    if not hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids = set()
                    ob_uid = _get_box_uid(self.current_doc.boxes[target_idx])
                    if ob_uid is not None:
                        self._modified_box_uids.add(ob_uid)
                    mutated_count += 1
                else:
                    new_text = (chunk + tail) if is_last else chunk
                    snap = BoxSnapshot(speaker="", voice_cue="", kind="tag", seg_texts=[new_text])
                    inserted_box = self.current_doc.insert_box(target_idx, snap)
                    ins_uid = _get_box_uid(inserted_box)
                    if not hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids = set()
                    if ins_uid is not None:
                        self._modified_box_uids.add(ins_uid)
                    self.undo_journal.record(
                        BoxStructuralDelta(
                            op_type="insert",
                            box_index=target_idx,
                            snapshots=[snap],
                            file_path=str(self.current_file_path or ""),
                            jp_keys=[None],
                        )
                    )
                    self._modified_boxes.add(target_idx)
                    self._track_modified_box_uid(target_idx)
                    structural_inserted = True
                    mutated_count += 1
        finally:
            self.undo_journal.end_batch()

        if mutated_count > 0:
            if structural_inserted:
                self._restore_selected_box_uids(sel_uids, box0_sel)
            if self.current_file_path and hasattr(self, "open_documents") and hasattr(self, "_modified_box_uids"):
                open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
            self._resync_box_indices_from_uids()
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
                self._render_continuous_view()
            self._sync_clean_view_to_current_box()
            self.show_toast(f"Pasted across {mutated_count} dialogue box(es)")
        else:
            self.show_toast("🔒 Target dialogue box(es) were locked; no edits applied.")
        return "break"

    def _on_size_dropdown_clicked(self) -> None:
        """Inspect native size first. Inline markup remains an explicit legacy choice."""
        previous = getattr(self, "_size_menu", None)
        if previous is not None:
            previous.destroy()
        menu = self._size_menu = tk.Menu(self, tearoff=0)
        state = self._current_adv_state()
        if state is not None:
            self.adv_inspector.populate_menu(menu, size_only=True)
            menu.add_separator()
        legacy = tk.Menu(menu, tearoff=0)
        for title, value in (("Small (80%)", "80%"), ("Large (130%)", "130%"),
                             ("Extra Large / Roar (160%)", "160%"), ("Huge (200%)", "200%"),
                             ("Close size tag", None)):
            legacy.add_command(label=title, command=lambda size=value: self.on_insert_font_size(size))
        menu.add_cascade(label="Inline size (Legacy)", menu=legacy)
        try:
            menu.tk_popup(self.btn_size.winfo_rootx(),
                          self.btn_size.winfo_rooty() + self.btn_size.winfo_height())
        finally:
            menu.grab_release()

    def on_insert_font_size(self, size_val: Optional[str]) -> None:
        """Insert font size tags (<size=...>...</size>) around selection or at caret."""
        if not getattr(self, "is_box0_active", False) and self.current_doc and self.is_box_locked(self.current_box_idx):
            self.show_toast(f"Dialogue Box #{self.current_box_idx + 1} is locked.")
            return

        if self.var_continuous_view.get() and self.current_doc:
            self.var_continuous_view.set(False)
            self._on_toggle_continuous_view()

        target = self.txt_dialogue
        if self.var_continuous_view.get() and hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
            target = self._get_card_text_widget(self.current_box_idx)

        if size_val:
            open_t = f"<size={size_val}>"
            close_t = "</size>"
            try:
                sel_first = target.index("sel.first")
                sel_last = target.index("sel.last")
                sel_txt = target.get(sel_first, sel_last)
                target.delete(sel_first, sel_last)
                target.insert(sel_first, f"{open_t}{sel_txt}{close_t}")
            except tk.TclError:
                target.insert(tk.INSERT, f"{open_t}{close_t}")
                target.mark_set(tk.INSERT, f"{tk.INSERT} - {len(close_t)}c")
        else:
            target.insert(tk.INSERT, "</size>")

        target.focus_set()
        self._commit_widget_edit(target)

    # -------------------------------------------------------------------------
    # S10 Virtualized All Script Card Pool (U-15, U-17, U-20, U-04) & Quick Edit (U-03)
    # -------------------------------------------------------------------------










































    def on_clear_search_highlights(self, *, silent: bool = False) -> None:
        """Clear editor `search_hit` presentation tags without mutating results, text, dirty state, or Undo."""
        if vars(self).get("_subtitle_workspace"):
            self._subtitle_workspace.text.tag_remove("search_hit", "1.0", "end")
        self._search_highlights_active = False
        for attr in ("txt_dialogue", "txt_continuous", "txt_box0_summary", "txt_all_script"):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    if not hasattr(w, "winfo_exists") or w.winfo_exists():
                        w.tag_remove("search_hit", "1.0", tk.END)
                except Exception:
                    pass
        seen_cards = set()
        for seq_cards in (
            getattr(self, "_as_visible_cards", {}).values(),
            getattr(self, "_as_card_pool", ()),
        ):
            for card in list(seq_cards):
                if card is None or id(card) in seen_cards:
                    continue
                seen_cards.add(id(card))
                body = getattr(card, "txt_body", None)
                if body is not None:
                    try:
                        if not hasattr(body, "winfo_exists") or body.winfo_exists():
                            body.tag_remove("search_hit", "1.0", tk.END)
                    except Exception:
                        pass
        if not silent and hasattr(self, "show_toast"):
            self.show_toast("Cleared search highlights (results preserved)")

    def _highlight_dialogue_matches(self, explicit_span: Optional[Tuple[int, int]] = None) -> None:
        """Highlight active search keyword spans inside the single-box dialogue editor."""
        if self.var_preview_compiled.get():
            return

        self.txt_dialogue.tag_remove("search_hit", "1.0", tk.END)

        if explicit_span is not None:
            s, e = explicit_span
            if e > s:
                start_idx = f"1.0 + {s}c"
                end_idx = f"1.0 + {e}c"
                self.txt_dialogue.tag_add("search_hit", start_idx, end_idx)
                self.txt_dialogue.see(start_idx)
                return

        if not getattr(self, "_search_highlights_active", True):
            return

        if not self.active_search_options or not self.active_search_options.query.strip():
            return

        text = self.txt_dialogue.get("1.0", "end-1c")
        if not text:
            return

        try:
            matcher = self.search_engine._compile_matcher(self.active_search_options)
            matches = matcher(text)
            for s, e, _ in matches:
                if e > s:
                    self.txt_dialogue.tag_add("search_hit", f"1.0 + {s}c", f"1.0 + {e}c")
            if matches:
                self.txt_dialogue.see(f"1.0 + {matches[0][0]}c")
        except Exception:
            pass


    def _rebuild_quick_edit_widgets(self, box: Optional[Box], box_idx: Optional[int]) -> None:
        """Show/hide unified single-box Quick Edit surface with idempotent pack geometry (Q-22)."""
        if not hasattr(self, "txt_quick_edit") or not self.txt_quick_edit.winfo_exists():
            return

        if not self.current_doc:
            for w in (self.txt_quick_edit, self.qe_scroll_x, self.qe_scroll_y):
                if self._is_widget_packed(w):
                    w.pack_forget()
            self.lbl_qe_title.config(text="Quick Edit — No Story Document")
            self.lbl_qe_segs_badge.config(text="")
            self.lbl_qe_placeholder.config(text="Open a story bundle or v2 script to use Quick Edit.")
            if not self._is_widget_packed(self.lbl_qe_placeholder):
                self.lbl_qe_placeholder.pack(fill="both", expand=True)
            self._qe_seg_widgets = []
            self._qe_session = None
            self._qe_stale = False
            self._clear_widget_owners("quick_edit")
            return

        if getattr(self, "is_box0_active", False) or box is None or box_idx is None:
            for w in (self.txt_quick_edit, self.qe_scroll_x, self.qe_scroll_y):
                if self._is_widget_packed(w):
                    w.pack_forget()
            if getattr(self, "is_box0_active", False):
                self.lbl_qe_title.config(text="Quick Edit — Box 0 (Story Metadata)")
                placeholder_msg = "Box 0 metadata is edited in Dialogue Box 0 Metadata mode."
            else:
                self.lbl_qe_title.config(text="Quick Edit — 0 Dialogue Boxes")
                placeholder_msg = "Select a dialogue box to edit."
            self.lbl_qe_segs_badge.config(text="")
            self.lbl_qe_placeholder.config(text=placeholder_msg)
            if not self._is_widget_packed(self.lbl_qe_placeholder):
                self.lbl_qe_placeholder.pack(fill="both", expand=True)
            self._qe_seg_widgets = []
            self._qe_session = None
            self._qe_stale = False
            self._clear_widget_owners("quick_edit")
            return

        if self._is_widget_packed(self.lbl_qe_placeholder):
            self.lbl_qe_placeholder.pack_forget()
        if not self._is_widget_packed(self.txt_quick_edit):
            for w in (self.qe_scroll_y, self.qe_scroll_x, self.txt_quick_edit):
                if self._is_widget_packed(w):
                    w.pack_forget()
            self.qe_scroll_y.pack(side="right", fill="y")
            self.qe_scroll_x.pack(side="bottom", fill="x")
            self.txt_quick_edit.pack(side="left", fill="both", expand=True)
        self._qe_seg_widgets = [self.txt_quick_edit]

        sp_disp = box.speaker if box.speaker else "(Narration)"
        n_segs = len(box.segs)
        self.lbl_qe_title.config(text=f"Quick Edit — Box #{box_idx + 1}: {sp_disp}")
        self.lbl_qe_segs_badge.config(text=f"[{n_segs} segs]" if n_segs > 1 else "")

        self._suppress_qe_events = True
        try:
            self.txt_quick_edit.config(state="normal")
            self.txt_quick_edit.delete("1.0", tk.END)
            self.txt_quick_edit.insert("1.0", box.clean_text)
            self.txt_quick_edit.edit_modified(False)
            self._qe_session = {
                "file_path": str(self.current_file_path or ""),
                "doc": self.current_doc,
                "box_uid": _get_box_uid(box),
                "box_index": box_idx,
                "old_snapshot": self._snapshot_box(box),
                "dirty": False,
            }
            self._stamp_widget_owner(
                "quick_edit",
                (id(self.current_doc), _get_box_uid(box), str(self.current_file_path or "")),
            )
            self._qe_stale = False
        finally:
            self._suppress_qe_events = False

    def _refresh_quick_edit_pane(self, force: bool = False) -> None:
        """Populate Quick Edit when Quick Edit tab is active; skip redundant builds when Raw Commands is active."""
        if getattr(self, "_bottom_tab", "raw") != "quick_edit":
            self._qe_stale = True
            # Keep an already-bound same-document Quick Edit text mirror fresh without rebuilding.
            if (
                self.current_doc
                and self.current_doc.boxes
                and not getattr(self, "is_box0_active", False)
                and hasattr(self, "txt_quick_edit")
                and self.txt_quick_edit.winfo_exists()
                and self._qe_seg_widgets == [self.txt_quick_edit]
                and self._widget_owner_matches("quick_edit")
            ):
                idx = max(0, min(self.current_box_idx, len(self.current_doc.boxes) - 1))
                model_text = self.current_doc.boxes[idx].clean_text
                if self.txt_quick_edit.get("1.0", "end-1c") != model_text:
                    self._suppress_qe_events = True
                    try:
                        self.txt_quick_edit.delete("1.0", tk.END)
                        self.txt_quick_edit.insert("1.0", model_text)
                        self.txt_quick_edit.edit_modified(False)
                        live_sess = getattr(self, "_qe_session", None)
                        if isinstance(live_sess, dict) and live_sess.get("doc") is self.current_doc:
                            live_sess["old_snapshot"] = self._snapshot_box(self.current_doc.boxes[idx])
                            live_sess["box_index"] = idx
                            live_sess["dirty"] = False
                    finally:
                        self._suppress_qe_events = False
            return
        if not self.current_doc or not self.current_doc.boxes or getattr(self, "is_box0_active", False):
            self._rebuild_quick_edit_widgets(None, None)
            return
        idx = max(0, min(self.current_box_idx, len(self.current_doc.boxes) - 1))
        box = self.current_doc.boxes[idx]
        b_uid = _get_box_uid(box)
        sess = getattr(self, "_qe_session", None)
        if (
            not force
            and not getattr(self, "_qe_stale", False)
            and sess is not None
            and sess.get("doc") is self.current_doc
            and sess.get("box_uid") == b_uid
            and hasattr(self, "txt_quick_edit")
            and self.txt_quick_edit.winfo_exists()
            and self._qe_seg_widgets == [self.txt_quick_edit]
        ):
            widget_text = self.txt_quick_edit.get("1.0", "end-1c")
            model_text = box.clean_text
            if widget_text != model_text:
                # External mutation (Dialogue Editor, MTL Apply, Replace, Undo/Redo, etc.):
                # Flush dirty session with sync_from_widget=False so stale widget text
                # never overwrites the external model mutation.
                if sess.get("dirty"):
                    self._flush_quick_edit_session(sync_from_widget=False)
                self._suppress_qe_events = True
                try:
                    self.txt_quick_edit.delete("1.0", tk.END)
                    self.txt_quick_edit.insert("1.0", model_text)
                    self.txt_quick_edit.edit_modified(False)
                    live_sess = getattr(self, "_qe_session", None)
                    snap = self._snapshot_box(box)
                    if (
                        live_sess is None
                        or live_sess.get("doc") is not self.current_doc
                        or live_sess.get("box_uid") != b_uid
                    ):
                        self._qe_session = {
                            "file_path": str(self.current_file_path or ""),
                            "doc": self.current_doc,
                            "box_uid": b_uid,
                            "box_index": idx,
                            "old_snapshot": snap,
                            "dirty": False,
                        }
                    else:
                        live_sess["old_snapshot"] = snap
                        live_sess["box_index"] = idx
                        live_sess["dirty"] = False
                finally:
                    self._suppress_qe_events = False
            sp_disp = box.speaker if box.speaker else "(Narration)"
            n_segs = len(box.segs)
            self.lbl_qe_title.config(text=f"Quick Edit — Box #{idx + 1}: {sp_disp}")
            self.lbl_qe_segs_badge.config(text=f"[{n_segs} segs]" if n_segs > 1 else "")
            return
        self._rebuild_quick_edit_widgets(box, idx)

    def _on_quick_edit_focus_out(self, _event: tk.Event) -> None:
        """Flush Quick Edit session when focus leaves Quick Edit for a non-QE widget."""
        def _deferred() -> None:
            if getattr(self, "_destroyed", False):
                return
            try:
                focused = self.focus_get()
            except Exception:
                focused = None
            if focused is not None and focused in getattr(self, "_qe_seg_widgets", ()):
                return
            self._flush_quick_edit_session()
        try:
            self.after_idle(_deferred)
        except Exception:
            pass

    def _on_quick_edit_changed(self) -> bool:
        """Live-update StoryDocument records & active view surface from unified Quick Edit without rebuilding All Script."""
        if getattr(self, "_suppress_qe_events", False):
            return False
        if not self.current_doc or not self.current_doc.boxes or getattr(self, "is_box0_active", False):
            return False
        if not hasattr(self, "txt_quick_edit") or not self.txt_quick_edit.winfo_exists() or not self._qe_seg_widgets:
            return False
        if not self._widget_owner_matches("quick_edit"):
            return False

        sess = getattr(self, "_qe_session", None)
        if not sess or sess.get("doc") is not self.current_doc:
            box_idx = max(0, min(self.current_box_idx, len(self.current_doc.boxes) - 1))
            box = self.current_doc.boxes[box_idx]
            box_uid = _get_box_uid(box)
            sess = {
                "file_path": str(self.current_file_path or ""),
                "doc": self.current_doc,
                "box_uid": box_uid,
                "box_index": box_idx,
                "old_snapshot": self._snapshot_box(box),
                "dirty": False,
            }
            self._qe_session = sess
        else:
            box_uid = sess.get("box_uid")
            box_idx = sess.get("box_index", self.current_box_idx)
            if box_uid is not None:
                found_idx = next(
                    (i for i, b in enumerate(self.current_doc.boxes) if _get_box_uid(b) == box_uid),
                    None,
                )
                if found_idx is not None:
                    box_idx = found_idx
            if not (0 <= box_idx < len(self.current_doc.boxes)):
                return False
            box = self.current_doc.boxes[box_idx]
            if sess.get("old_snapshot") is None:
                sess["old_snapshot"] = self._snapshot_box(box)

        new_tx = self.txt_quick_edit.get("1.0", "end-1c")
        if new_tx == box.clean_text:
            return False

        try:
            self.current_doc.inject_box(box_idx, None, new_tx)
        except Exception as exc:
            self.logger.exception(f"Quick Edit inject_box failed for box {box_idx}:", exc)
            self.set_status(f"Error updating box #{box_idx + 1}: {exc}", is_error=True)
            return False

        updated_box = self.current_doc.boxes[box_idx]
        updated_uid = _get_box_uid(updated_box)
        self._stamp_widget_owner("quick_edit", (id(self.current_doc), updated_uid, str(self.current_file_path or "")))
        was_session_dirty = bool(sess.get("dirty"))
        sess["dirty"] = True
        sess["box_index"] = box_idx
        self._modified_boxes.add(box_idx)
        self._track_modified_box_uid(box_idx)
        if box_uid is not None and hasattr(self, "_modified_box_uids"):
            self._modified_box_uids.add(box_uid)

        n_segs = len(updated_box.segs)
        if hasattr(self, "lbl_qe_segs_badge") and self.lbl_qe_segs_badge.winfo_exists():
            self.lbl_qe_segs_badge.config(text=f"[{n_segs} segs]" if n_segs > 1 else "")

        # Guardrail #6: only trigger dirty UI sync on initial clean->dirty transition
        if not was_session_dirty or not self.is_dirty:
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()

        # View-Aware Live Sync (never calls _render_continuous_view)
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            self._patch_as_visible_card_body(box_idx)
        elif getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
            self._render_dialogue_preview_frame(updated_box.speaker, updated_box.clean_text)
        else:
            # Guardrail #5: suppress _on_dialogue_edited loop and reset edit_modified(False)
            if hasattr(self, "txt_dialogue") and self.txt_dialogue.winfo_exists():
                prev_sup = self._suppress_continuous_events
                self._suppress_continuous_events = True
                try:
                    self.txt_dialogue.config(state="normal")
                    self.txt_dialogue.delete("1.0", tk.END)
                    self.txt_dialogue.insert("1.0", updated_box.clean_text)
                    self.txt_dialogue.edit_modified(False)
                    self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
                    self._highlight_ngui_tags()
                    self._highlight_dialogue_matches()
                    self._update_gutter_clean()
                    self._auto_resize_dialogue_box()
                finally:
                    self._suppress_continuous_events = prev_sup

        self._update_char_overflow_indicator(updated_box.clean_text)
        try:
            self._update_raw_view()
        except Exception:
            pass
        return True

    def _flush_quick_edit_session(self, sync_from_widget: bool = True) -> bool:
        """Commit any pending Quick Edit session as ONE BoxSnapshotReplaceDelta Undo transaction."""
        sess = getattr(self, "_qe_session", None)
        if not sess:
            return True
        if (
            sync_from_widget
            and getattr(self, "_bottom_tab", "raw") == "quick_edit"
            and self._qe_seg_widgets
            and hasattr(self, "txt_quick_edit")
            and self.txt_quick_edit.winfo_exists()
            and sess.get("doc") is self.current_doc
        ):
            self._on_quick_edit_changed()

        if not sess.get("dirty"):
            return True

        doc = sess.get("doc")
        if doc is None or doc is not self.current_doc:
            sess["dirty"] = False
            return True

        box_uid = sess.get("box_uid")
        box_idx = sess.get("box_index", 0)
        if box_uid is not None:
            found_idx = next(
                (i for i, b in enumerate(doc.boxes) if _get_box_uid(b) == box_uid),
                None,
            )
            if found_idx is not None:
                box_idx = found_idx
        if not (0 <= box_idx < len(doc.boxes)):
            sess["dirty"] = False
            return True

        updated_box = doc.boxes[box_idx]
        old_snap: BoxSnapshot = sess["old_snapshot"]
        new_snap = self._snapshot_box(updated_box)
        if new_snap != old_snap:
            self.undo_journal.record(
                BoxSnapshotReplaceDelta(
                    box_index=box_idx,
                    old_snapshot=old_snap,
                    new_snapshot=new_snap,
                    file_path=sess.get("file_path", ""),
                    box_uid=box_uid,
                    source="quick_edit",
                ),
                label=f"Edit box #{box_idx + 1}",
            )
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()

        if (
            sess.get("doc") is self.current_doc
            and self._qe_seg_widgets
            and hasattr(self, "txt_quick_edit")
            and self.txt_quick_edit.winfo_exists()
            and box_idx == getattr(self, "current_box_idx", -1)
        ):
            sess["old_snapshot"] = new_snap
            sess["box_index"] = box_idx
            sess["dirty"] = False
        else:
            self._qe_session = None
        return True

    def _commit_speaker_edit(self, source: str = "keyboard") -> bool:
        """Central edit commit path for speaker entry edits (Rule 11, F20, U-4).
        Returns True if a mutation occurred, False if no-op, locked, or aborted.
        """
        if getattr(self, "_suppress_continuous_events", False):
            return False
        if getattr(self, "is_box0_active", False):
            return False
        self._flush_quick_edit_session()
        if not self.current_doc or not self.current_doc.boxes:
            return False
        if not bool(getattr(self.current_doc, "supports_speaker_edit", True)):
            return False
        if not (0 <= self.current_box_idx < len(self.current_doc.boxes)):
            return False
        if not self._widget_owner_matches("speaker"):
            return False

        idx = self.current_box_idx
        box = self.current_doc.boxes[idx]
        old_sp = box.speaker
        new_sp = self.speaker_var.get()

        # Resolve current text cleanly from active view
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            if hasattr(self, "_card_widgets") and idx in self._card_widgets:
                cur_tx = self._card_widgets[idx]["txt"].get("1.0", "end-1c")
            else:
                cur_tx = box.clean_text
        else:
            if getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
                cur_tx = box.clean_text
            elif (
                hasattr(self, "txt_dialogue")
                and self.txt_dialogue.winfo_exists()
                and self._widget_owner_matches("dialogue")
            ):
                cur_tx = self.txt_dialogue.get("1.0", "end-1c")
            else:
                cur_tx = box.clean_text

        old_text = box.clean_text
        norm_new_sp = PLAYER_PLACEHOLDER_RE.sub("{0}", new_sp)
        norm_cur_tx = game_to_xuat(cur_tx)

        # No-op check FIRST (speaker-only normalized check; prevents FocusOut lock toasts & test_08 regressions)
        if norm_new_sp == old_sp:
            if new_sp != old_sp:
                self.speaker_var.set(old_sp)
            return False

        # Lock check SECOND (U-02 Lock-Before-Unpin: preserve Speaker Pin when blocked)
        if self.is_box_locked(idx):
            self.speaker_var.set(old_sp)
            self.show_toast(f"Dialogue Box #{idx + 1} is locked; speaker rename blocked.")
            return False

        box_uid = _get_box_uid(box)
        pre_box_count = len(self.current_doc.boxes)
        orig_seg_count = len(box.segs)
        old_seg_texts = [game_to_xuat(s.text) for s in box.segs] if orig_seg_count > 1 else None
        saved_records = copy.deepcopy(self.current_doc.records)
        saved_removed = set(self.current_doc.removed_records)
        saved_locked_uids = set(getattr(self, "_locked_box_uids", set()))
        saved_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))
        seg_texts_arg = old_seg_texts if norm_cur_tx == old_text else None

        try:
            self.current_doc.inject_box(idx, new_sp, cur_tx, seg_texts=seg_texts_arg)
        except Exception as ex:
            self.current_doc.records = saved_records
            self.current_doc.removed_records = saved_removed
            self.current_doc._rebuild_boxes()
            self.speaker_var.set(old_sp)
            self.logger.error("AST", f"Failed to inject speaker rename: {ex}")
            return False

        updated_idx = None
        updated_box = None
        if box_uid is not None:
            for b_i, b_obj in enumerate(self.current_doc.boxes):
                if _get_box_uid(b_obj) == box_uid:
                    updated_idx = b_i
                    updated_box = b_obj
                    break
        if updated_box is None and len(self.current_doc.boxes) == pre_box_count and 0 <= idx < len(self.current_doc.boxes):
            updated_idx = idx
            updated_box = self.current_doc.boxes[idx]

        merged = (
            len(self.current_doc.boxes) != pre_box_count
            or updated_box is None
            or len(updated_box.segs) != orig_seg_count
        )

        resolved_idx = updated_idx
        resolved_box = updated_box
        if resolved_box is None and box_uid is not None:
            for b_i, b_obj in enumerate(self.current_doc.boxes):
                if any(getattr(s.record, "uid", None) == box_uid for s in b_obj.segs):
                    resolved_idx = b_i
                    resolved_box = b_obj
                    break
        if resolved_box is None and self.current_doc.boxes:
            resolved_idx = max(0, min(idx, len(self.current_doc.boxes) - 1))
            resolved_box = self.current_doc.boxes[resolved_idx]

        target_idx = resolved_idx if resolved_idx is not None else 0
        if merged:
            delta_obj: Any = DocumentRecordsDelta(
                file_path=str(self.current_file_path or ""),
                old_records=saved_records,
                new_records=copy.deepcopy(self.current_doc.records),
                old_removed_records=saved_removed,
                new_removed_records=set(self.current_doc.removed_records),
                old_box_idx=idx,
                new_box_idx=target_idx,
                old_is_box0=False,
                new_is_box0=False,
                old_locked_uids=saved_locked_uids,
                new_locked_uids=set(getattr(self, "_locked_box_uids", saved_locked_uids)),
                old_jp_by_uid=saved_jp_by_uid,
                new_jp_by_uid=dict(getattr(self, "_original_jp_by_uid", saved_jp_by_uid)),
            )
        else:
            new_speaker = resolved_box.speaker if resolved_box is not None else norm_new_sp
            new_text = resolved_box.clean_text if resolved_box is not None else norm_cur_tx
            new_seg_texts = (
                [game_to_xuat(s.text) for s in resolved_box.segs]
                if resolved_box is not None and len(resolved_box.segs) > 1
                else None
            )
            delta_obj = BoxEditDelta(
                box_index=target_idx,
                old_speaker=old_sp,
                new_speaker=new_speaker,
                old_text=old_text,
                new_text=new_text,
                file_path=str(self.current_file_path or ""),
                box_uid=box_uid,
                source=source,
                old_seg_texts=old_seg_texts,
                new_seg_texts=new_seg_texts,
            )

        try:
            self.undo_journal.record(delta_obj, label=f"Rename speaker #{idx + 1}")
        except Exception as ex:
            self.current_doc.records = saved_records
            self.current_doc.removed_records = saved_removed
            self.current_doc._rebuild_boxes()
            self.speaker_var.set(old_sp)
            self.logger.error("AST", f"Failed to record speaker rename undo delta: {ex}")
            return False

        # Release Speaker Pin ONLY after both inject_box() and undo_journal.record() succeed
        pin_released = False
        if getattr(self, "_is_speaker_pinned", False):
            self._reset_speaker_pin(notify=False)
            pin_released = True

        self.current_box_idx = target_idx
        self._modified_boxes.add(target_idx)
        self._track_modified_box_uid(target_idx)
        if resolved_box is None and box_uid is not None:
            self._modified_box_uids.add(box_uid)
        self._mark_document_dirty(self.current_file_path)

        updated_sp = resolved_box.speaker if resolved_box is not None else ""
        if self.speaker_var.get() != updated_sp:
            self.speaker_var.set(updated_sp)

        if merged:
            if hasattr(self, "_resync_box_indices_from_uids"):
                self._resync_box_indices_from_uids()
            prev_sup = getattr(self, "_suppress_continuous_events", False)
            self._suppress_continuous_events = True
            try:
                self._update_views()
            finally:
                self._suppress_continuous_events = prev_sup
        elif getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            if (
                resolved_box is not None
                and hasattr(self, "_card_widgets")
                and target_idx in self._card_widgets
                and cur_tx != resolved_box.clean_text
            ):
                card_txt = self._card_widgets[target_idx].get("txt")
                if card_txt and card_txt.winfo_exists():
                    prev_sup = getattr(self, "_suppress_continuous_events", False)
                    self._suppress_continuous_events = True
                    try:
                        card_txt.config(state="normal")
                        card_txt.delete("1.0", tk.END)
                        card_txt.insert("1.0", resolved_box.clean_text)
                        card_txt.edit_modified(False)
                    finally:
                        self._suppress_continuous_events = prev_sup
            self._patch_as_visible_card_header(target_idx)
            self._set_as_active_card(None, target_idx)
            self._refresh_quick_edit_pane()
        elif getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
            if resolved_box is not None:
                self._render_dialogue_preview_frame(updated_sp, resolved_box.clean_text)
        else:
            if (
                resolved_box is not None
                and hasattr(self, "txt_dialogue")
                and self.txt_dialogue.winfo_exists()
                and cur_tx != resolved_box.clean_text
            ):
                prev_sup = getattr(self, "_suppress_continuous_events", False)
                self._suppress_continuous_events = True
                try:
                    self.txt_dialogue.config(state="normal")
                    self.txt_dialogue.delete("1.0", tk.END)
                    self.txt_dialogue.insert("1.0", resolved_box.clean_text)
                    self.txt_dialogue.edit_modified(False)
                    self._highlight_ngui_tags()
                    self._highlight_dialogue_matches()
                    self._auto_resize_dialogue_box()
                    self._update_gutter_clean()
                    self._update_char_overflow_indicator(resolved_box.clean_text)
                finally:
                    self._suppress_continuous_events = prev_sup

        if not merged:
            if hasattr(self, "_refresh_continuous_box_header"):
                self._refresh_continuous_box_header(target_idx)
            elif hasattr(self, "_card_widgets") and target_idx in self._card_widgets:
                lbl_sp = self._card_widgets[target_idx].get("lbl_sp")
                if lbl_sp and lbl_sp.winfo_exists():
                    lbl_sp.config(text=updated_sp if updated_sp else "(Narration)")

        self._update_raw_view()
        self._stamp_widget_owner("speaker", self._expected_widget_owner("speaker"))
        if (
            not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
            and not (getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())
            and hasattr(self, "txt_dialogue")
            and self.txt_dialogue.winfo_exists()
        ):
            self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None:
            dual.refresh_source()
        self._dirty_state_changed()
        if pin_released:
            disp_sp = updated_sp or "(Narration)"
            self.show_toast(f"Speaker Pin released — speaker changed to {disp_sp}. Click 📌 to pin {disp_sp}.")
        else:
            self.show_toast(f"Renamed Dialogue Box #{idx + 1} speaker to {updated_sp or '(Narration)'}")
        return True

    def _on_speaker_edited(self) -> None:
        """Triggered when editing the pinned Speaker entry in either Page or Continuous mode."""
        self._commit_speaker_edit()

    def _refresh_continuous_box_header(self, box_idx: int) -> None:
        """Update a single box header in Continuous View in-place when its speaker changes."""
        if not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        if not hasattr(self, "_card_widgets") or box_idx not in self._card_widgets:
            return
        box = self.current_doc.boxes[box_idx]
        card_info = self._card_widgets[box_idx]
        lbl_sp = card_info.get("lbl_sp")
        if lbl_sp:
            t = self.theme
            speaker_disp = box.speaker if box.speaker else "(Narration)"
            speaker_color = t["misora_pink"] if box.speaker else t["fg_muted"]
            lbl_sp.config(text=speaker_disp, fg=speaker_color)

    def _on_dialogue_key_up(self, _event: tk.Event) -> Optional[str]:
        """Navigate to previous box when pressing Up at top line of Clean Dialogue View."""
        if self.txt_dialogue.compare("insert linestart", "==", "1.0"):
            if self.current_box_idx > 0:
                self.on_prev_box()
                self.txt_dialogue.mark_set("insert", "end-1c")
                self.txt_dialogue.see("insert")
                return "break"
        return None

    def _on_dialogue_key_down(self, _event: tk.Event) -> Optional[str]:
        """Navigate to next box when pressing Down at bottom line of Clean Dialogue View."""
        if self.txt_dialogue.compare("insert lineend", ">=", "end-1c"):
            if self.current_doc and self.current_box_idx < len(self.current_doc.boxes) - 1:
                self.on_next_box()
                self.txt_dialogue.mark_set("insert", "1.0")
                self.txt_dialogue.see("insert")
                return "break"
        return None

    def _commit_widget_edit(self, widget: Optional[tk.Widget] = None) -> None:
        """Central edit commit path for all widget edits, ribbon wrappers, cut/paste, and metadata (Rule 11)."""
        if vars(self).get("subtitle_session"):
            return
        if getattr(self, "_suppress_continuous_events", False):
            return
        if getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
            return

        if widget is None:
            widget = self._get_active_text_widget()
        if widget is None:
            return

        # Quick Edit segment widgets (flush whole session if committed)
        if widget in getattr(self, "_qe_seg_widgets", ()):
            self._on_quick_edit_changed()
            self._flush_quick_edit_session()
            return

        # Read-only All Script widgets never mutate document directly
        if getattr(widget, "_as_pool_card", None) is not None or widget == getattr(self, "txt_all_script", None):
            return

        # 1. Continuous View Box 0 Metadata Card (-1)
        if (
            self.current_doc
            and self.current_doc.has_metadata()
            and -1 in getattr(self, "_card_widgets", {})
            and widget == self._card_widgets[-1].get("txt")
        ):
            new_sum = widget.get("1.0", "end-1c")
            meta = self.current_doc.get_metadata()
            old_sum = meta.get("summary", "")
            if old_sum != new_sum:
                self.undo_journal.record(
                    MetadataDelta(
                        file_path=str(self.current_file_path or ""),
                        old_title=meta.get("title", ""),
                        new_title=meta.get("title", ""),
                        old_subtitle=meta.get("subtitle", ""),
                        new_subtitle=meta.get("subtitle", ""),
                        old_summary=old_sum,
                        new_summary=new_sum,
                    ),
                    label="Edit Synopsis"
                )
                self.current_doc.set_metadata(summary=new_sum)
                self._mark_document_dirty(self.current_file_path)
                if hasattr(self, "txt_box0_summary") and self.txt_box0_summary.winfo_exists():
                    self.txt_box0_summary.delete("1.0", tk.END)
                    self.txt_box0_summary.insert("1.0", new_sum)
                self._update_raw_view()
                self._dirty_state_changed()
            return

        # 2. Page View Box 0 Metadata Widgets
        is_box0 = (
            getattr(self, "is_box0_active", False)
            or widget in (
                getattr(self, "txt_box0_summary", None),
                getattr(self, "entry_box0_title", None),
                getattr(self, "entry_box0_subtitle", None),
            )
        )
        if is_box0:
            if (
                getattr(self, "is_box0_active", False)
                and (not getattr(self, "var_continuous_view", None) or not self.var_continuous_view.get())
                and (not hasattr(self, "panel_box0_metadata") or self._is_widget_packed(self.panel_box0_metadata))
            ):
                if self._on_box0_metadata_edited():
                    self._dirty_state_changed()
                self._update_box0_char_counter()
            return

        # 2. Speaker Entry
        if widget == getattr(self, "entry_speaker", None):
            self._commit_speaker_edit()
            return

        # 3. Page View Dialogue Editor (txt_dialogue)
        if widget == getattr(self, "txt_dialogue", None):
            if self._on_dialogue_edited():
                self._dirty_state_changed()
            return

        # 4. Continuous View Card text widgets
        if hasattr(self, "_card_widgets") and self._card_widgets:
            for b_idx, card_dict in list(self._card_widgets.items()):
                if card_dict.get("txt") == widget and b_idx >= 0:
                    gutter = card_dict.get("gutter")
                    if self._on_card_text_edited(b_idx, widget, gutter):
                        self._dirty_state_changed()
                    return

        # 5. Continuous View plain text fallback
        if widget == getattr(self, "txt_continuous", None):
            new_tx = widget.get("1.0", "end-1c")
            if new_tx != getattr(self, "_plain_text_content", ""):
                self.undo_journal.record(
                    PlainTextDelta(
                        file_path=str(self.current_file_path or ""),
                        old_content=self._plain_text_content,
                        new_content=new_tx,
                    ),
                    label=f"Edit {self.current_file_path.name if self.current_file_path else 'text'}"
                )
                self._plain_text_content = new_tx
                if self.current_file_path and self.current_file_path in self.open_documents:
                    self.open_documents[self.current_file_path]["plain_text"] = new_tx
                self._mark_document_dirty(self.current_file_path)
                self._dirty_state_changed()
            return

    def _on_dialogue_edited(self) -> bool:
        """Triggered on every keystroke in the single-box Game Display dialogue editor.

        Returns True if a real mutation occurred (content changed), False if no-op (S2).
        Only marks dirty and records undo when content actually changed.
        """
        if self.var_preview_compiled.get():
            return False
        if getattr(self, "is_box0_active", False):
            return False
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            return False
        if not self._widget_owner_matches("dialogue"):
            return False

        if self.current_doc and self.current_doc.boxes:
            self._flush_quick_edit_session()
            idx = self.current_box_idx
            box = self.current_doc.boxes[idx]
            old_sp = box.speaker
            old_tx = box.clean_text
            new_tx = self.txt_dialogue.get("1.0", "end-1c")
            # S2: guard no-op — dirty/undo only on actual change
            if old_tx == new_tx:
                self._auto_resize_dialogue_box()
                self._highlight_ngui_tags()
                self._highlight_dialogue_matches()
                return False
            box_uid = box.segs[0].record.uid if box.segs else None
            old_segs = [s.text for s in box.segs] if len(box.segs) > 1 else None
            previous_boxes = self.current_doc.boxes
            try:
                self.current_doc.inject_box(idx, None, new_tx)
            except Exception as e:
                self.logger.exception(f"Failed to inject box {idx}:", e)
                self.set_status(f"Error updating box #{idx + 1}: {e}", is_error=True)
                return False

            # inject_box rebuilds even for typing. Only carry over a projection
            # for this text-only write to unchanged PRINT / narration records.
            projection = getattr(self, "_adv_projection", None)
            updated = self.current_doc.boxes
            if (projection and projection[0] is self.current_doc and projection[1] is previous_boxes
                    and len(previous_boxes) == len(updated)
                    and all(seg.record.cmd_id in (6, 35) for seg in box.segs)
                    and [seg.record.uid for seg in box.segs] == [seg.record.uid for seg in updated[idx].segs]):
                self._adv_projection = (self.current_doc, updated, projection[2])

            new_segs = None
            if old_segs is not None:
                refreshed_box = next((b for b in self.current_doc.boxes if b.segs and b.segs[0].record.uid == box_uid), None)
                if refreshed_box:
                    new_segs = [s.text for s in refreshed_box.segs]
            self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
            self._stamp_widget_owner("speaker", self._expected_widget_owner("speaker"))

            delta = BoxEditDelta(
                box_index=idx,
                old_speaker=old_sp,
                new_speaker=old_sp,
                old_text=old_tx,
                new_text=new_tx,
                file_path=str(self.current_file_path or ""),
                box_uid=box_uid,
                source=getattr(self, "_current_edit_source", "keyboard"),
                old_seg_texts=old_segs,
                new_seg_texts=new_segs,
            )
            self.undo_journal.record(delta, label=f"Edit box #{idx + 1}")
            self._modified_boxes.add(idx)
            self._track_modified_box_uid(idx)
            self._mark_document_dirty(self.current_file_path)
            try:
                self._update_raw_view()
            except Exception as exc:
                if vars(self).get("logger"):
                    self.logger.warning("Dialogue", f"Could not refresh raw view: {exc}")
            self._auto_resize_dialogue_box()
            self._highlight_ngui_tags()
            self._highlight_dialogue_matches()
            self._update_gutter_clean()
            self._update_char_overflow_indicator(new_tx)
            self._refresh_quick_edit_pane()
            return True
        else:
            old_content = self._plain_text_content
            new_content = self.txt_dialogue.get("1.0", "end-1c")
            # S2: guard no-op
            if old_content == new_content:
                self._auto_resize_dialogue_box()
                return False
            self.undo_journal.record(
                PlainTextDelta(
                    file_path=str(self.current_file_path or ""),
                    old_content=old_content,
                    new_content=new_content,
                ),
                label=f"Edit {self.current_file_path.name if self.current_file_path else 'text'}"
            )
            self._plain_text_content = new_content
            if self.current_file_path and self.current_file_path in self.open_documents:
                self.open_documents[self.current_file_path]["plain_text"] = new_content
            self._mark_document_dirty(self.current_file_path)
            self._auto_resize_dialogue_box()
            self._highlight_ngui_tags()
            self._highlight_dialogue_matches()
            self._update_gutter_clean()
            self._update_char_overflow_indicator(new_content)
            return True

    def _update_box0_char_counter(self) -> None:
        if not hasattr(self, "lbl_box0_summary_len") or not hasattr(self, "txt_box0_summary"):
            return
        txt = self.txt_box0_summary.get("1.0", "end-1c")
        chars = len(txt)
        lines = txt.count("\n") + (1 if txt else 0)
        self.lbl_box0_summary_len.config(
            text=f"Summary: {chars} chars | {lines} lines (In-game capacity: {BOX0_SUMMARY_MAX_DIGITS}d × {BOX0_SUMMARY_MAX_LINES}L)"
        )

    def _on_box0_metadata_edited(self) -> bool:
        """Triggered on keystroke when editing Episode Title, Subtitle, or Synopsis in Box 0. Returns True if mutated (BUG-30)."""
        if not self.current_doc or not self.current_doc.has_metadata():
            return False
        if not getattr(self, "is_box0_active", False):
            return False
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            return False
        if hasattr(self, "panel_box0_metadata") and not self._is_widget_packed(self.panel_box0_metadata):
            return False
        if not self._widget_owner_matches("box0"):
            return False
        self._flush_quick_edit_session()
        meta = self.current_doc.get_metadata()
        old_title = meta.get("title", "")
        old_subtitle = meta.get("subtitle", "")
        old_summary = meta.get("summary", "")

        new_title = self.var_box0_title.get()
        new_subtitle = self.var_box0_subtitle.get()
        new_summary = self.txt_box0_summary.get("1.0", "end-1c")

        if (old_title, old_subtitle, old_summary) != (new_title, new_subtitle, new_summary):
            self.undo_journal.record(
                MetadataDelta(
                    file_path=str(self.current_file_path or ""),
                    old_title=old_title,
                    new_title=new_title,
                    old_subtitle=old_subtitle,
                    new_subtitle=new_subtitle,
                    old_summary=old_summary,
                    new_summary=new_summary,
                ),
                label="Edit story metadata (Box 0)"
            )
            self.current_doc.set_metadata(title=new_title, subtitle=new_subtitle, summary=new_summary)
            self._mark_document_dirty(self.current_file_path)
            if hasattr(self, "_card_widgets") and -1 in self._card_widgets:
                c0_txt = self._card_widgets[-1].get("txt")
                if c0_txt and c0_txt.winfo_exists():
                    c0_txt.delete("1.0", tk.END)
                    c0_txt.insert("1.0", new_summary)
            self._update_box0_char_counter()
            self._update_char_overflow_indicator()
            self._update_raw_view()
            return True
        return False

    def _navigate_pinned_speaker(self, direction: str) -> None:
        """Navigate Prev/Next strictly within current StoryDocument matching _pinned_speaker_name (no wrap-around; U-02)."""
        self._flush_quick_edit_session()
        doc = self.current_doc
        if not doc or not doc.boxes:
            return
        target_sp = self._pinned_speaker_name
        matches = [i for i, b in enumerate(doc.boxes) if b.speaker == target_sp]
        disp = target_sp if target_sp else "(Narration)"
        total_m = len(matches)

        if direction == "next":
            start = 0 if getattr(self, "is_box0_active", False) else (self.current_box_idx + 1)
            nxt = next((i for i in matches if i >= start), None)
            if nxt is None:
                self.show_toast(f"Speaker {disp} — this is the last time speaking in this chapter")
                return
            self.is_box0_active = False
            self.current_box_idx = nxt
            k = matches.index(nxt) + 1
        else:
            if getattr(self, "is_box0_active", False):
                self.show_toast(f"Speaker {disp} — this is the first time speaking in this chapter")
                return
            prv = next((i for i in reversed(matches) if i < self.current_box_idx), None)
            if prv is None:
                self.show_toast(f"Speaker {disp} — this is the first time speaking in this chapter")
                return
            self.is_box0_active = False
            self.current_box_idx = prv
            k = matches.index(prv) + 1

        if self.var_continuous_view.get():
            self._focus_continuous_box(self.current_box_idx, move_cursor=True)
        else:
            self._update_views()
        self.show_toast(f"Speaker {disp} — Box #{self.current_box_idx + 1} ({k} of {total_m})")

    def on_prev_box(self) -> None:
        if vars(self).get("subtitle_session"):
            return self._subtitle_workspace.move(-1)
        self._flush_quick_edit_session()
        self._commit_widget_edit()
        self._close_speaker_autocomplete()
        if hasattr(self, "_cancel_mtl_box_requests"):
            self._cancel_mtl_box_requests()
        if getattr(self, "_is_speaker_pinned", False) and self._pinned_speaker_name is not None:
            self._navigate_pinned_speaker("prev")
            return
        if self.is_box0_active:
            return

        if self.current_doc and self.current_box_idx == 0:
            if self.current_doc.has_metadata():
                self.is_box0_active = True
                if self.var_continuous_view.get():
                    self._as_shift_range = None
                    self._as_shift_cursor = None
                    self._as_selection_anchor = -1
                    self._focus_continuous_box(-1, move_cursor=True)
                else:
                    self._update_views()
            return

        if self.current_doc and self.current_box_idx > 0:
            self.current_box_idx -= 1
            if self.var_continuous_view.get():
                self._as_shift_range = None
                self._as_shift_cursor = None
                self._as_selection_anchor = self.current_box_idx
                self._focus_continuous_box(self.current_box_idx, move_cursor=True)
            else:
                self._update_views()

    def on_next_box(self) -> None:
        if vars(self).get("subtitle_session"):
            return self._subtitle_workspace.move(1)
        self._flush_quick_edit_session()
        self._commit_widget_edit()
        self._close_speaker_autocomplete()
        if hasattr(self, "_cancel_mtl_box_requests"):
            self._cancel_mtl_box_requests()
        if getattr(self, "_is_speaker_pinned", False) and self._pinned_speaker_name is not None:
            self._navigate_pinned_speaker("next")
            return
        if self.is_box0_active:
            self.is_box0_active = False
            self.current_box_idx = 0
            if self.var_continuous_view.get():
                self._as_shift_range = None
                self._as_shift_cursor = None
                self._as_selection_anchor = 0
                self._focus_continuous_box(0, move_cursor=True)
            else:
                self._update_views()
            return

        if self.current_doc and self.current_box_idx < len(self.current_doc.boxes) - 1:
            self.current_box_idx += 1
            if self.var_continuous_view.get():
                self._as_shift_range = None
                self._as_shift_cursor = None
                self._as_selection_anchor = self.current_box_idx
                self._focus_continuous_box(self.current_box_idx, move_cursor=True)
            else:
                self._update_views()

    def is_box_locked(self, box_idx: int) -> bool:
        """Check if dialogue box at box_idx is locked against translation / batch mutations (Rule 20 D8 / S06)."""
        if self.current_doc and 0 <= box_idx < len(self.current_doc.boxes):
            b_uid = _get_box_uid(self.current_doc.boxes[box_idx])
            if b_uid is not None and b_uid in getattr(self, "_locked_box_uids", set()):
                return True
        return box_idx in getattr(self, "_locked_boxes", set())

    def _on_toggle_card_lock(self, box_idx: int) -> None:
        """Toggle Translation Lock on a specific dialogue box card."""
        if not self.current_doc or not self.current_doc.boxes:
            return
        if not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        self.current_box_idx = box_idx
        self.is_box0_active = False
        sync_box_actions(self)
        self.on_toggle_lock_current_box()

    def on_toggle_lock_current_box(self) -> None:
        """Toggle Translation Lock on active dialogue box (Ctrl+L / Rule 20 D8 / S06)."""
        if vars(self).get("subtitle_session"):
            return self._subtitle_workspace.toggle_lock()
        if not self.current_doc or not self.current_doc.boxes:
            return
        if getattr(self, "is_box0_active", False):
            self.show_toast("Meta (Dialogue Box #0) cannot be locked.")
            return
        b_idx = self.current_box_idx
        if not (0 <= b_idx < len(self.current_doc.boxes)):
            return
        box = self.current_doc.boxes[b_idx]
        b_uid = _get_box_uid(box)

        if not hasattr(self, "_locked_box_uids"):
            self._locked_box_uids = set()
        if not hasattr(self, "_locked_boxes"):
            self._locked_boxes = set()

        if vars(self).get("adv_inspector"):
            self.adv_inspector.cancel_edit()
        is_currently_locked = (b_uid is not None and b_uid in self._locked_box_uids) or (b_idx in self._locked_boxes)
        if is_currently_locked:
            if b_uid is not None:
                self._locked_box_uids.discard(b_uid)
            self._locked_boxes.discard(b_idx)
            self.show_toast(f"🔓 Dialogue Box #{b_idx + 1} unlocked")
        else:
            if b_uid is not None:
                self._locked_box_uids.add(b_uid)
            self._locked_boxes.add(b_idx)
            self.show_toast(f"🔒 Dialogue Box #{b_idx + 1} locked from batch/paste edits")

        if self.current_file_path:
            cur_p = Path(self.current_file_path).resolve()
            if cur_p in self.open_documents:
                self.open_documents[cur_p]["locked_box_uids"] = set(self._locked_box_uids)
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            if hasattr(self, "_patch_as_visible_card_header"):
                self._patch_as_visible_card_header(b_idx)
            if hasattr(self, "_sync_as_active_highlight"):
                self._sync_as_active_highlight()
            self._update_raw_view()
        else:
            self._update_views()

    def _resync_box_indices_from_uids(self) -> None:
        """Re-sync positional indices (_locked_boxes, _modified_boxes, _original_box_texts) from authoritative UIDs (S06 / S07)."""
        if self.current_doc and self.current_doc.boxes:
            if hasattr(self, "_locked_box_uids"):
                self._locked_boxes = {i for i, b in enumerate(self.current_doc.boxes) if _get_box_uid(b) in self._locked_box_uids}
            if hasattr(self, "_modified_box_uids"):
                self._modified_boxes = {i for i, b in enumerate(self.current_doc.boxes) if _get_box_uid(b) in self._modified_box_uids}
            if hasattr(self, "_original_jp_by_uid"):
                self._original_box_texts = {i: self._original_jp_by_uid.get(_get_box_uid(b), "") for i, b in enumerate(self.current_doc.boxes)}
        else:
            self._locked_boxes = set()
            self._modified_boxes = set()
            self._original_box_texts = {}

    def _get_dialogue_measure_font(self) -> tkfont.Font:
        """Return a cached tkfont.Font matching the active dialogue editor font."""
        d_fam, d_weight = self._resolve_active_dialogue_font_parts()
        d_sz = self.dialogue_font_size
        weight = d_weight or "normal"
        cached = getattr(self, "_dialogue_measure_font", None)
        if cached is None:
            cached = tkfont.Font(root=self, family=d_fam, size=d_sz, weight=weight)
            self._dialogue_measure_font = cached
        else:
            try:
                if (
                    cached.cget("family") != d_fam
                    or int(cached.cget("size")) != d_sz
                    or cached.cget("weight") != weight
                ):
                    cached.configure(family=d_fam, size=d_sz, weight=weight)
            except Exception:
                cached = tkfont.Font(root=self, family=d_fam, size=d_sz, weight=weight)
                self._dialogue_measure_font = cached
        return cached

    def _get_ruler_measure_font(self) -> tkfont.Font:
        """Return the active dialogue measurement font so 54d ruler/overflow/cards align 1:1 (BUG-NEW-01)."""
        return self._get_dialogue_measure_font()

    def _get_tier_reference_widths(self) -> Dict[int, int]:
        """Return empirical auto-resize tier pixel boundaries {54, 59, 66, 74} for the active dialogue font."""
        rf = self._get_ruler_measure_font()
        return compute_tier_reference_widths(rf.measure)

    def _get_54d_reference_safe_w(self) -> int:
        """Return canonical 54 digit-width pixel boundary calibrated to the active dialogue font."""
        return self._get_tier_reference_widths()[DIALOGUE_MAX_DIGITS]

    def _adv_settings(self):
        modal = self._open_options_dialog("appearance")
        if modal is not None:
            self.after_idle(modal.focus_adv_editing)

    def _adv_facts(self):
        doc = self.current_doc
        path = Path(self.current_file_path).resolve()
        entry = self.open_documents.get(path, {})
        journal = self.undo_journal
        clean = (self.adv_command_editing is True and self._current_adv_state() is not None
                 and not getattr(self, "_raw_edit_mode", False)
                 and entry.get("doc") is doc and not entry.get("stale_disk_diverged")
                 and not journal._batch_depth and journal._get_key(path) == journal._active_file)
        trusted = (getattr(doc, "_adv_lifetime", None) is not None
                   and not getattr(doc, "_adv_raw_replaced", False)
                   and str(path) in vars(self).get("_adv_baselines", {}))
        return dict(clean=clean, trusted=trusted,
                    locked=frozenset(i for i in range(len(doc.boxes)) if self.is_box_locked(i)),
                    bundle=self.is_bundle_file)

    def _adv_availability(self, command):
        if vars(self).get("adv_command_editing") is not True:
            return adv_edits.AdvEditAvailability("locked", "Locked · enable editing in Appearance")
        if not self._current_adv_state() or not self.current_file_path:
            return adv_edits.AdvEditAvailability("mode", "Story dialogue required")
        return adv_edits.assess_adv_scopes(
            self.current_doc, self.current_box_idx, command, **self._adv_facts())

    def _adv_flush(self):
        if not self._adv_facts()["clean"] or vars(self).get("_speaker_focus_out_after_id"):
            return False
        doc, i = self.current_doc, self.current_box_idx
        box = doc.boxes[i]
        session = vars(self).get("_qe_session")
        quick = getattr(self, "_bottom_tab", "raw") == "quick_edit" and bool(self._qe_seg_widgets)
        kinds = ("dialogue", "speaker", "quick_edit") if quick else ("dialogue", "speaker")
        if (any(not self._widget_owner_matches(k) or self._widget_owners.get(k) != self._expected_widget_owner(k)
                for k in kinds)
                or (session and session.get("dirty") and
                    (session.get("doc") is not doc or session.get("box_uid") != box.uid))):
            return False
        text = self.txt_dialogue.get("1.0", "end-1c")
        qe = self.txt_quick_edit.get("1.0", "end-1c") if quick else box.clean_text
        speaker = self.speaker_var.get()
        if sum((text != box.clean_text, qe != box.clean_text, speaker != box.speaker)) > 1:
            return False
        expected = qe if qe != box.clean_text else text
        if qe != box.clean_text and not self._on_quick_edit_changed():
            return False
        if not self._flush_quick_edit_session(sync_from_widget=False):
            return False
        if speaker != box.speaker and not self._commit_speaker_edit(source="flush"):
            return False
        if text != box.clean_text:
            self._commit_widget_edit(self.txt_dialogue)
        return (doc is self.current_doc and i == self.current_box_idx and i < len(doc.boxes)
                and doc.boxes[i].uid == box.uid and doc.boxes[i].speaker == speaker
                and doc.boxes[i].clean_text == expected == self.txt_dialogue.get("1.0", "end-1c")
                and (not quick or self.txt_quick_edit.get("1.0", "end-1c") == expected))

    def _adv_propose(self, command, value, scope=None):
        if scope not in (None, "local", "shared", "replace"):
            return adv_edits.AdvEditAvailability("scope", "Unknown edit scope")
        doc = self.current_doc
        facts = self._adv_facts()
        path = Path(self.current_file_path).resolve()
        token = (vars(self).get("_adv_epoch", 0), str(path), id(self.open_documents.get(path)), id(doc), id(doc.boxes),
                 id(getattr(doc, "_adv_lifetime", None)), facts["locked"], adv_edits.snapshot(doc),
                 tuple(sorted(doc.removed_records)), self._resolve_active_dialogue_font_parts(),
                 self.dialogue_font_size, self.tk.call("tk", "scaling"), facts["bundle"])
        if scope == "local":
            return adv_edits.plan_local_adv_override(doc, self.current_box_idx, command,
                                                    value, token=token + ("local",), **facts)
        proposal = adv_edits.plan_existing_adv_edit(doc, self.current_box_idx, command,
                                                    value, token=token, **facts)
        if isinstance(proposal, adv_edits.AdvEditProposal):
            actual = "shared" if proposal.target.shared else "replace"
            if scope is not None and scope != actual:
                return adv_edits.AdvEditAvailability("scope", "Command reach changed")
        return proposal

    def _adv_forecast(self, proposal):
        try:
            font = self._get_dialogue_measure_font()
            widths = measure_resize_widths(font.measure, PROFILE_CALIBRATED_S23_NORMAL)
            text = self.current_doc.boxes[self.current_box_idx].clean_text
            metrics = self._measure_dialogue_lines(text, font, widths, proposal.projected)
            return ruler_help(metrics)
        except (tk.TclError, ValueError, TypeError, OverflowError):
            return "Normal reference unavailable"

    def _refresh_native_adv(self):
        self._adv_projection = self._clean_metrics = None
        try:
            self.adv_inspector.cancel_edit()
            self._dirty_state_changed()
            self._update_raw_view()
            self._update_char_overflow_indicator()
            self._apply_overflow_highlights(self.txt_dialogue)
            self._schedule_pixel_ruler_redraw()
        except Exception as exc:
            self.logger.warning("ADV", f"Refresh failed: {exc}")

    def _apply_native_adv(self, proposal):
        if (not isinstance(proposal, adv_edits.AdvEditProposal)
                or self._adv_pending is not proposal or vars(self).get("_adv_busy")
                or (proposal.target.shared and vars(self).get("_adv_consent") is not proposal)):
            return False
        self._adv_busy = True
        try:
            t = proposal.target
            local = isinstance(t, adv_edits.LocalAdvTarget)
            scope = "local" if local else "shared" if t.shared else "replace"
            if (not self._adv_flush() or self._adv_pending is not proposal
                    or (t.shared and vars(self).get("_adv_consent") is not proposal)
                    or self._adv_propose(t.command, proposal.value, scope) != proposal):
                return False
            doc = self.current_doc
            path = Path(self.current_file_path).resolve()
            locks = set(self._locked_box_uids)
            jp = dict(self._original_jp_by_uid or {})
            if local:
                specs, updated = adv_edits.prepare_local_override(doc, proposal)
                reach = f"box #{t.active + 1}"
            else:
                updated = copy.deepcopy(doc.records)
                updated[t.row].args[0] = proposal.argument
                reach = f"boxes #{t.first+1}–#{t.last+1}"
            delta = DocumentRecordsDelta(
                str(path), copy.deepcopy(doc.records), updated,
                set(doc.removed_records), set(doc.removed_records), t.active, t.active,
                old_locked_uids=locks, new_locked_uids=locks.copy(),
                old_jp_by_uid=jp, new_jp_by_uid=jp.copy(),
                native_adv=None if local else (doc._adv_lifetime, t, proposal.argument),
                native_adv_override=(doc._adv_lifetime, t, specs) if local else None)
            _commit_adv_change(self, delta, label=f"{format_official_command_label(t.command)} {reach}")
            self._refresh_native_adv()
            return True
        except Exception as exc:
            self.logger.warning("ADV", f"Could not commit command: {exc}")
            self._refresh_native_adv()
            return False
        finally:
            self._adv_busy = False
            self._adv_pending = self._adv_consent = None

    def _current_adv_state(self) -> Optional[BoxAdvState]:
        """The box list is replaced on every structural rebuild, even at equal count."""
        doc = getattr(self, "current_doc", None)
        if (not isinstance(doc, StoryDocument) or not doc.boxes
                or getattr(self, "is_box0_active", False) or vars(self).get("subtitle_session")
                or self.var_continuous_view.get() or self.var_preview_compiled.get()):
            return None
        index = self.current_box_idx
        if not 0 <= index < len(doc.boxes):
            return None
        cache = getattr(self, "_adv_projection", None)
        if cache is None or cache[0] is not doc or cache[1] is not doc.boxes:
            self._adv_projection = (doc, doc.boxes, resolve_document_adv_state(doc))
        return self._adv_projection[2].get(index)

    def _clear_dialogue_estimate(self) -> None:
        inspector = getattr(self, "adv_inspector", None)
        if inspector is not None:
            inspector.hide()
        if getattr(self, "_clean_metrics", None) is not None:
            self._clean_metrics = None
            self._last_ruler_tier_state = (1, 1)
            self._schedule_pixel_ruler_redraw()
            widget = self.txt_dialogue
            for tag in ("line_overflow_vertical", "line_overflow_tier2", "line_overflow"):
                widget.tag_remove(tag, "1.0", "end")
        if hasattr(self, "lbl_char_overflow"):
            set_tooltip_text(self.lbl_char_overflow, "Dialogue · legacy wrap target 54d")
            self.lbl_char_overflow.configure(text="—", fg=self.theme["fg_muted"])

    def _measure_dialogue_metrics(self, text: str) -> Dict[str, Any]:
        """Legacy fixed-view, preview, wrap and import contract."""
        widths = self._get_tier_reference_widths()
        return self._measure_dialogue_lines(text, self._get_dialogue_measure_font(), widths)

    def _measure_clean_dialogue(self, text: str, state: BoxAdvState) -> Dict[str, Any]:
        """Share one measurement across overlays, indicator and ruler."""
        font = self._get_dialogue_measure_font()
        try:
            widths = measure_resize_widths(font.measure, PROFILE_CALIBRATED_S23_NORMAL)
        except (tk.TclError, ValueError, TypeError, OverflowError):
            widths = {}
        key = (text, font, self._resolve_active_dialogue_font_parts(), self.dialogue_font_size,
               self.tk.call("tk", "scaling"),
               tuple(widths.items()))
        cache = getattr(self, "_clean_metrics", None)
        if (cache and cache["adv_state"] is state and cache["key"] == key
                and cache["resize_result"].range_status != "unavailable"):
            return cache
        try:
            metrics = self._measure_dialogue_lines(text, font, widths, state)
        except (tk.TclError, ValueError, TypeError, OverflowError):
            metrics = self._measure_dialogue_lines(text, font, {}, state)
        metrics["key"] = key
        metrics["paint_key"] = (metrics["resize_result"], key[1:])
        if not cache or cache["paint_key"] != metrics["paint_key"]:
            self._schedule_pixel_ruler_redraw()
        self._clean_metrics = metrics
        return metrics

    def _measure_dialogue_lines(self, text, f, tier_widths, state=None):
        clean = state is not None
        baseline, warning = (57, 60) if clean else (DIALOGUE_MAX_DIGITS, 59)
        safe_w = tier_widths.get(baseline, 0)
        tier2_w = tier_widths.get(warning, 0)
        digit_w = safe_w / float(baseline)
        placeholder_sample = "PlayerName"

        raw_lines = text.split("\n") if text else [""]
        line_metrics: List[Dict[str, Any]] = []

        for line_no, raw_line in enumerate(raw_lines, start=1):
            units: List[Tuple[int, str]] = []
            pos = 0
            for m in NGUI_TOKEN_RE.finditer(raw_line):
                if m.start() > pos:
                    for j in range(pos, m.start()):
                        units.append((j, raw_line[j]))
                tok = m.group(0)
                ruby_m = RUBY_RE.fullmatch(tok)
                if ruby_m:
                    base_start = m.start(3)
                    base_end = m.end(3)
                    if base_start >= 0 and base_end >= base_start:
                        for j in range(base_start, base_end):
                            units.append((j, raw_line[j]))
                elif PLACEHOLDER_RE.fullmatch(tok):
                    units.append((m.start(), placeholder_sample))
                pos = m.end()
            if pos < len(raw_line):
                for j in range(pos, len(raw_line)):
                    units.append((j, raw_line[j]))

            full_rendered = "".join(piece for _, piece in units)
            pixel_width = int(f.measure(full_rendered)) if full_rendered and safe_w else 0
            overflow_raw_start: Optional[int] = None
            tier2_overflow_raw_start: Optional[int] = None

            if pixel_width > safe_w and units:
                lo, hi = 1, len(units)
                while lo < hi:
                    mid = (lo + hi) // 2
                    w_mid = int(f.measure("".join(piece for _, piece in units[:mid])))
                    if w_mid > safe_w:
                        hi = mid
                    else:
                        lo = mid + 1
                overflow_raw_start = units[lo - 1][0]

            if pixel_width > tier2_w and units:
                lo, hi = 1, len(units)
                while lo < hi:
                    mid = (lo + hi) // 2
                    w_mid = int(f.measure("".join(piece for _, piece in units[:mid])))
                    if w_mid > tier2_w:
                        hi = mid
                    else:
                        lo = mid + 1
                tier2_overflow_raw_start = units[lo - 1][0]

            line_metrics.append({
                "line_no": line_no,
                "pixel_width": pixel_width,
                "overflow_raw_start": overflow_raw_start,
                "tier2_overflow_raw_start": tier2_overflow_raw_start,
                "raw_len": len(raw_line),
            })

        line_count = len(raw_lines)
        max_px = max((l["pixel_width"] for l in line_metrics), default=0)
        if clean:
            tier_info = evaluate_dialogue_resize(
                max_px, line_count, tier_widths, PROFILE_CALIBRATED_S23_NORMAL,
                state, inline_size=bool(SIZE_RE.search(text)),
            )
        else:
            tier_info = compute_dialogue_tier(max_px, line_count, tier_widths)
        metrics = {
            "safe_w": safe_w,
            "digit_w": digit_w,
            "line_count": line_count,
            "has_line_overflow": line_count >= 4,
            "has_width_overflow": any(l["overflow_raw_start"] is not None for l in line_metrics),
            "lines": line_metrics,
            "tier_widths_px": tier_widths,
            "tier": tier_info.tier,
            "horiz_tier": tier_info.horiz_tier,
            "vert_tier": tier_info.vert_tier,
            "effective_limit_digits": tier_info.effective_limit_digits,
            "exceeds_tier2": tier_info.exceeds_tier2,
        }
        if clean:
            metrics.update(resize_result=tier_info, adv_state=state,
                           effective_cap_w=tier_info.effective_cap_w)
        return metrics

    def _update_char_overflow_indicator(self, text: Optional[str] = None) -> None:
        """Show a fitted estimate only for clean story Dialogue."""
        lbl = getattr(self, "lbl_char_overflow", None)
        if not lbl or not lbl.winfo_exists():
            return
        t = self.theme
        palette = get_tier_palette(self._is_light_theme())
        state = self._current_adv_state()
        if state is None:
            self._clear_dialogue_estimate()
        if getattr(self, "is_box0_active", False):
            set_tooltip_text(lbl, "Box 0 summary · 57d × 5 lines")
            ov_fg = palette[5]["fg"]
            if text is None:
                if hasattr(self, "txt_box0_summary") and self.txt_box0_summary.winfo_exists():
                    text = self.txt_box0_summary.get("1.0", "end-1c")
                elif self.current_doc and hasattr(self.current_doc, "get_metadata"):
                    text = str(self.current_doc.get_metadata().get("summary", "") or "")
                else:
                    text = ""
            f = self._get_dialogue_measure_font()
            ref_54d_w = self._get_54d_reference_safe_w()
            d_equiv, line_count, is_ov = measure_box0_summary_metrics(text, f.measure, ref_54d_w)
            lbl.config(
                text=f"{d_equiv}/{BOX0_SUMMARY_MAX_DIGITS}d · {line_count}/{BOX0_SUMMARY_MAX_LINES}L",
                bg=t["bg_panel"],
                fg=ov_fg if is_ov else t["fg_muted"],
            )
            self._last_ruler_tier_state = (1, 1)
            return
        if text is None:
            if (state is None and getattr(self, "current_doc", None)
                    and self.current_doc.boxes and 0 <= self.current_box_idx < len(self.current_doc.boxes)):
                text = self.current_doc.boxes[self.current_box_idx].clean_text
            elif hasattr(self, "txt_dialogue") and self.txt_dialogue.winfo_exists():
                text = self.txt_dialogue.get("1.0", "end-1c")
            else:
                text = ""
        metrics = (self._measure_clean_dialogue(text, state) if state is not None
                   else self._measure_dialogue_metrics(text))
        digit_w = max(1e-6, float(metrics["digit_w"]))
        max_px = max((l["pixel_width"] for l in metrics["lines"]), default=0)
        d_equiv = int(round(max_px / digit_w))
        line_count = metrics["line_count"]
        fit = metrics.get("resize_result")
        if fit is not None:
            help_text = ruler_help(metrics)
            set_tooltip_text(lbl, help_text)
            self.adv_inspector.refresh(state, help_text, bool(SIZE_RE.search(text)))
            observed = ">57" if fit.width_pressure and d_equiv <= 57 else str(d_equiv)
            if fit.range_status == "unavailable":
                observed = "?"
            prefix = "~" if fit.assumptions and fit.selected_step else ""
            limit = fit.effective_limit_digits or "?"
            cap_lines = (PROFILE_CALIBRATED_S23_NORMAL.steps[fit.selected_step - 1].lines
                         if fit.selected_step else None)
            lines_label = f"{line_count}/{cap_lines}L" if cap_lines else f"{line_count}L"
            color = t["fg_muted"] if fit.tier == 1 else palette[fit.tier]["fg"]
            if wcag_contrast_ratio(t["bg_panel"], color) < 4.5:
                color = best_contrast_fg(t["bg_panel"])
            lbl.config(text=f"{prefix}{observed}/{limit}d · {lines_label}",
                       bg=t["bg_panel"], fg=color)
            return
        if "tier" in metrics and "vert_tier" in metrics:
            tier = int(metrics["tier"])
            vert_tier = int(metrics["vert_tier"])
            eff_limit = metrics.get("effective_limit_digits")
        else:
            fallback_widths = metrics.get("tier_widths_px") or {
                DIALOGUE_MAX_DIGITS: int(metrics["safe_w"]),
            }
            tier_info = compute_dialogue_tier(max_px, line_count, fallback_widths)
            tier = tier_info.tier
            vert_tier = tier_info.vert_tier
            eff_limit = tier_info.effective_limit_digits
        limit_str = f"{eff_limit}d" if eff_limit is not None else "75+d"
        suffix = "" if tier == 1 else f" · T{tier}"
        d_prefix = ">" if (metrics["has_width_overflow"] and d_equiv <= DIALOGUE_MAX_DIGITS) else ""
        fg = t["fg_muted"] if tier == 1 else palette[min(5, max(2, tier))]["fg"]
        lbl.config(
            text=f"{d_prefix}{d_equiv}/{limit_str} · {line_count}/{DIALOGUE_MAX_LINES}L{suffix}",
            bg=t["bg_panel"],
            fg=fg,
        )
        new_tier_state = (tier, vert_tier)
        if new_tier_state != getattr(self, "_last_ruler_tier_state", (1, 1)):
            self._last_ruler_tier_state = new_tier_state
            if not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get()):
                self._schedule_pixel_ruler_redraw()

    @staticmethod
    def _raise_dialogue_tags(widget: tk.Text) -> None:
        available = widget.tag_names()
        for tag in ("line_overflow_vertical", "line_overflow_tier2", "line_overflow",
                    "ngui_tag", "search_hit", "sel"):
            if tag in available:
                widget.tag_raise(tag)

    def _apply_overflow_highlights(self, widget: Optional[tk.Text]) -> None:
        """Draw disjoint width bands and an independent logical-line underline."""
        if not widget or not widget.winfo_exists():
            return
        if widget is not getattr(self, "txt_dialogue", None):
            if widget is getattr(self, "txt_dialogue_preview", None):
                for tag in ("line_overflow_vertical", "line_overflow_tier2", "line_overflow"):
                    widget.tag_remove(tag, "1.0", "end")
            return
        for tag in ("line_overflow_vertical", "line_overflow_tier2", "line_overflow"):
            widget.tag_remove(tag, "1.0", "end")
        state = self._current_adv_state()
        if state is None:
            return
        text = widget.get("1.0", "end-1c")
        metrics = self._measure_clean_dialogue(text, state)
        if metrics["resize_result"].range_status == "unavailable":
            return
        for line in metrics["lines"]:
            number = line["line_no"]
            end = f"{number}.end"
            amber = line["overflow_raw_start"]
            red = line["tier2_overflow_raw_start"]
            if number >= 4 and line["raw_len"]:
                widget.tag_add("line_overflow_vertical", f"{number}.0", end)
            # Tk's +Nc walks characters even when line.column counts UTF-16 units.
            if amber is not None and (red is None or amber < red):
                stop = end if red is None else f"{number}.0 + {red}c"
                widget.tag_add("line_overflow_tier2", f"{number}.0 + {amber}c", stop)
            if red is not None:
                widget.tag_add("line_overflow", f"{number}.0 + {red}c", end)
        self._raise_dialogue_tags(widget)

    def _apply_gutter_overflow_tag(self, gutter_widget: Optional[tk.Text]) -> None:
        """Color vertical line-number gutter red from line 4+ (3 or more linebreaks)."""
        if not gutter_widget or not gutter_widget.winfo_exists():
            return
        if getattr(self, "is_box0_active", False) and gutter_widget == getattr(self, "gutter_clean", None):
            try:
                gutter_widget.tag_remove("gutter_overflow", "1.0", tk.END)
            except Exception:
                pass
            return
        try:
            ov_fg = "#ff5c7c" if not self._is_light_theme() else "#c9184a"
            d_sz = self.dialogue_font_size
            gutter_widget.tag_configure(
                "gutter_overflow",
                foreground=ov_fg,
                font=self._get_dialogue_font_tuple(d_sz, "bold"),
            )
            gutter_widget.tag_remove("gutter_overflow", "1.0", tk.END)
            total_lines = int(gutter_widget.index("end-1c").split(".")[0])
            if total_lines >= 4:
                gutter_widget.tag_add("gutter_overflow", "4.0", tk.END)
        except Exception:
            pass

    def _draw_single_pixel_ruler(
        self,
        canvas: tk.Canvas,
        x0: int,
        *,
        active_tier: int = 1,
        active_vert_tier: int = 1,
    ) -> None:
        """Render active-font multi-tier auto-resize ruler (54d / 59 / 66 / 74 / 75+) with dynamic 4L/5L highlight."""
        if not canvas or not canvas.winfo_exists():
            return
        t = self.theme
        light = self._is_light_theme()
        palette = get_tier_palette(light)
        gutter_bg = palette[1]["band"]
        gutter_fg = palette[1]["tick"]
        marker_fg = t["misora_pink"]

        canvas.configure(bg=gutter_bg)
        clean = canvas is getattr(self, "ruler_clean", None)
        keep_item = getattr(self, "_pa01_select_box_canvas_item", None) if clean else None
        for item_id in canvas.find_all():
            if item_id != keep_item:
                canvas.delete(item_id)

        state = self._current_adv_state() if clean else None
        if state is not None:
            metrics = self._measure_clean_dialogue(self.txt_dialogue.get("1.0", "end-1c"), state)
            canvas.configure(bg=t["bg_panel"])
            draw_calibrated_ruler(canvas, x0, metrics["tier_widths_px"], metrics["resize_result"],
                                  palette, self._get_ruler_measure_font(), keep_item)
            return

        tier_widths = self._get_tier_reference_widths()
        safe_w = tier_widths[DIALOGUE_MAX_DIGITS]
        w59 = tier_widths[59]
        w66 = tier_widths[66]
        w74 = tier_widths[74]
        digit_w = safe_w / float(DIALOGUE_MAX_DIGITS)
        ch = max(20, int(canvas.winfo_height() or 20))
        cw = max(int(canvas.winfo_width() or 0), int(x0 + w74 + 120))

        x54 = x0 + safe_w
        x59 = x0 + w59
        x66 = x0 + w66
        x74 = x0 + w74

        # Subtle tier bands
        canvas.create_rectangle(x54, 0, x59, ch, fill=palette[2]["band"], outline="")
        canvas.create_rectangle(x59, 0, x66, ch, fill=palette[3]["band"], outline="")
        canvas.create_rectangle(x66, 0, x74, ch, fill=palette[4]["band"], outline="")
        canvas.create_rectangle(x74, 0, cw, ch, fill=palette[5]["band"], outline="")
        canvas.create_line(x0, ch - 1, cw, ch - 1, fill=gutter_fg)

        # Active coupled-tier capacity bar (highlights 66d on 4L, 75+d on 5L+, or active horiz tier)
        eff_active = max(1, min(5, int(active_tier or 1)))
        if eff_active >= 2 or int(active_vert_tier or 1) >= 3:
            cap_x = {2: x59, 3: x66, 4: x74, 5: cw}.get(eff_active, x54)
            canvas.create_rectangle(x0, ch - 3, cap_x, ch - 1, fill=palette[eff_active]["tick"], outline="")

        occupied_spans: List[Tuple[int, int]] = []

        def _try_label(x: float, text: str, anchor: str, fill: str, bold: bool = False) -> None:
            item = canvas.create_text(
                x,
                2,
                text=text,
                anchor=anchor,
                fill=fill,
                font=("Segoe UI", 7, "bold" if bold else "normal"),
            )
            bb = canvas.bbox(item)
            if bb is not None:
                left, right = bb[0], bb[2]
                if any(not (right + 2 <= s_left or left >= s_right + 2) for s_left, s_right in occupied_spans):
                    canvas.delete(item)
                else:
                    occupied_spans.append((left, right))

        # Tier boundary vertical lines & priority labels FIRST so decade ticks never suppress them.
        tier_specs = (
            (54, x54, f"{DIALOGUE_MAX_DIGITS}d", marker_fg, 1),
            (59, x59, "59", palette[2]["tick"], 2),
            (66, x66, "66", palette[3]["tick"], 3),
            (74, x74, "74", palette[4]["tick"], 4),
        )
        for _digits, bx, b_label, b_color, t_num in tier_specs:
            is_emphasized = (eff_active == t_num and eff_active >= 2) or (
                t_num == 3 and int(active_vert_tier or 1) == 3
            )
            lw = 3 if is_emphasized else (2 if t_num == 1 else 1)
            canvas.create_line(bx, 0, bx, ch, fill=b_color, width=lw)
            _try_label(bx - 2, b_label, "ne", b_color, bold=True)

        _try_label(x74 + 4, "75+", "nw", palette[5]["tick"], bold=True)

        # Standard ticks (skip numeric labels near 50/60/70 or any span overlapping tier labels)
        col = 0
        while True:
            tx = x0 + int(round(col * digit_w))
            if tx > cw - 8:
                break
            if col not in (54, 59, 66, 74):
                is_major = col % 10 == 0
                tick_h = 8 if is_major else 4
                if col < 54:
                    t_col = gutter_fg
                elif col < 59:
                    t_col = palette[2]["tick"]
                elif col < 66:
                    t_col = palette[3]["tick"]
                elif col < 74:
                    t_col = palette[4]["tick"]
                else:
                    t_col = palette[5]["tick"]
                canvas.create_line(tx, ch - tick_h - 1, tx, ch - 1, fill=t_col, width=1)
                if is_major and col not in (50, 60, 70):
                    _try_label(tx + 2, str(col), "nw", t_col, bold=False)
            col += 5

        if keep_item is not None and canvas is getattr(self, "ruler_clean", None):
            try:
                canvas.tag_raise(keep_item)
            except Exception:
                pass

    def _schedule_pixel_ruler_redraw(self) -> None:
        """Coalesce and defer pixel ruler redraw until after Tk geometry layout settles."""
        if getattr(self, "_is_closing", False):
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        prev = getattr(self, "_pixel_ruler_redraw_job", None)
        if prev is not None:
            try:
                self.after_cancel(prev)
            except Exception:
                pass
            self._pixel_ruler_redraw_job = None

        def _run() -> None:
            self._pixel_ruler_redraw_job = None
            if getattr(self, "_is_closing", False):
                return
            try:
                if not self.winfo_exists():
                    return
            except Exception:
                return
            self._redraw_pixel_rulers()

        try:
            self._pixel_ruler_redraw_job = self.after_idle(_run)
        except Exception:
            self._pixel_ruler_redraw_job = None

    def _redraw_pixel_rulers(self) -> None:
        """Redraw both Clean and All Script Canvas rulers aligned to editor text origins."""
        if hasattr(self, "ruler_clean") and self.ruler_clean.winfo_exists():
            x0_clean = (self.gutter_clean.winfo_reqwidth() + 2 if getattr(self, "show_line_numbers", True) and hasattr(self, "gutter_clean") else 0) + 11
            try:
                if self.txt_dialogue.winfo_ismapped() and self.ruler_clean.winfo_ismapped():
                    x0_clean = (self.txt_dialogue.winfo_rootx() - self.ruler_clean.winfo_rootx()) + int(self.txt_dialogue.cget("bd") or 1) + int(self.txt_dialogue.cget("padx") or 10)
            except Exception:
                pass
            active_tier, active_vert = (
                (1, 1)
                if getattr(self, "is_box0_active", False)
                else getattr(self, "_last_ruler_tier_state", (1, 1))
            )
            self._draw_single_pixel_ruler(
                self.ruler_clean,
                max(0, x0_clean),
                active_tier=active_tier,
                active_vert_tier=active_vert,
            )

        if hasattr(self, "ruler_cont") and self.ruler_cont.winfo_exists():
            x0_cont = 33
            try:
                vis_cards = getattr(self, "_as_visible_cards", {})
                first_txt = next(
                    (c.txt_body for _, c in sorted(vis_cards.items()) if c and c.winfo_exists() and getattr(c, "bound_box_idx", None) is not None and c.txt_body.winfo_exists() and c.txt_body.winfo_width() > 1 and c.txt_body.winfo_ismapped() and c.txt_body.winfo_rootx() >= self.ruler_cont.winfo_rootx()),
                    None,
                )
                if first_txt is not None and self.ruler_cont.winfo_ismapped():
                    x0_cont = (
                        (first_txt.winfo_rootx() - self.ruler_cont.winfo_rootx())
                        + int(first_txt.cget("bd") or 0)
                        + int(first_txt.cget("highlightthickness") or 0)
                        + int(first_txt.cget("padx") or 8)
                    )
            except Exception:
                pass
            self._draw_single_pixel_ruler(self.ruler_cont, max(0, x0_cont))

    def on_revert_box(self) -> None:
        if self.current_file_path:
            self.open_file(self.current_file_path, reload_from_disk=True)

    def on_insert_playername(self) -> None:
        self.apply_ngui_wrapper("{playername}", "")

    def _build_xuat_batch_targets(
        self,
        doc: Any,
        boxes_or_indices: Iterable[Any],
        orig_jp_map: Dict[int, str],
    ) -> Tuple[List[BatchSyncTarget], Dict[str, Any]]:
        """Resolve modified boxes/indices to deterministic BatchSyncTargets and caller metadata."""
        targets: List[BatchSyncTarget] = []
        meta: Dict[str, Any] = {
            "uid_to_indices": {},
            "index_to_uid": {},
            "token_to_indices": {},
            "token_to_uid": {},
            "ineligible_indices": set(),
            "ineligible_uids": set(),
            "ineligible_box_count": 0,
        }
        ineligible_tokens: Set[str] = set()
        boxes = getattr(doc, "boxes", None) if doc else None
        for seq, item in enumerate(boxes_or_indices):
            if isinstance(item, int):
                b_idx = item
                if not boxes or not (0 <= b_idx < len(boxes)):
                    meta["ineligible_indices"].add(b_idx)
                    ineligible_tokens.add(f"idx:{b_idx}")
                    continue
                box_obj = boxes[b_idx]
            else:
                box_obj = item
                if box_obj is None:
                    continue
                b_idx = getattr(box_obj, "index", -1)

            b_uid = _get_box_uid(box_obj)
            if b_idx >= 0:
                meta["index_to_uid"][b_idx] = b_uid
                if b_uid is not None:
                    meta["uid_to_indices"].setdefault(b_uid, set()).add(b_idx)

            orig_key = ""
            if b_uid is not None:
                # Prefer document's orig_jp_map before global sync_manager cache; no positional fallback
                orig_key = orig_jp_map.get(b_uid, "") or self.sync_manager.get_jp_key(b_uid, "")
            elif boxes and hasattr(self, "_original_box_texts") and 0 <= b_idx < len(boxes):
                orig_key = self._original_box_texts.get(b_idx, "")

            if not orig_key:
                if b_idx >= 0:
                    meta["ineligible_indices"].add(b_idx)
                if b_uid is not None:
                    meta["ineligible_uids"].add(b_uid)
                ineligible_tokens.add(f"uid:{b_uid}" if b_uid is not None else (f"idx:{b_idx}" if b_idx >= 0 else f"pos:{seq}"))
                continue

            token = f"uid:{b_uid}" if b_uid is not None else (f"idx:{b_idx}" if b_idx >= 0 else f"pos:{seq}")
            meta["token_to_uid"][token] = b_uid
            if b_idx >= 0:
                meta["token_to_indices"].setdefault(token, set()).add(b_idx)

            norm_exact = normalize_xuat_key(orig_key, strip_ngui=False)
            norm_stripped = normalize_xuat_key(orig_key, strip_ngui=True)
            targets.append(
                BatchSyncTarget(
                    target_token=token,
                    box_uid=b_uid,
                    jp_key=orig_key,
                    norm_key=norm_exact,
                    new_english=box_obj.clean_text,
                    box_index=b_idx,
                    norm_key_stripped=norm_stripped,
                )
            )
        meta["ineligible_box_count"] = len(ineligible_tokens)
        return targets, meta

    @staticmethod
    def _clearable_xuat_sets(result: BatchSyncResult, meta: Dict[str, Any], extra_uids: Optional[Set[int]] = None) -> Tuple[Set[int], Set[int], Set[str]]:
        """Map BatchSyncResult token outcomes back to clearable UIDs, indices, and retained failed tokens."""
        clearable_tokens = result.succeeded_tokens | result.unmatched_tokens
        failed_tokens = (
            result.conflict_skipped_tokens
            | result.freshness_failed_tokens
            | result.io_failed_tokens
        )
        clearable_uids: Set[int] = {
            uid for tok, uid in meta["token_to_uid"].items()
            if uid is not None and tok in clearable_tokens
        } | set(meta["ineligible_uids"]) | (set(extra_uids) if extra_uids else set())

        clearable_indices: Set[int] = set(meta["ineligible_indices"])
        for tok in clearable_tokens:
            clearable_indices.update(meta["token_to_indices"].get(tok, ()))
        for uid, idxs in meta["uid_to_indices"].items():
            if uid in clearable_uids:
                clearable_indices.update(idxs)
        return clearable_uids, clearable_indices, failed_tokens

    def _sync_modified_boxes_to_xuat(
        self,
        doc: Any,
        boxes_or_indices: Iterable[Any],
        orig_jp_map: Dict[int, str],
        backup_dir: Optional[Path] = None,
    ) -> Tuple[BatchSyncResult, Dict[str, Any]]:
        """
        Synchronize modified boxes to XUAT dictionaries in a single bounded pass (S11b2 / Q-02b)
        with immutable JP keys, strict Translation\\en\\Text alignment, single batched conflict gate,
        pre-write freshness check, and granular outcome reporting.
        """
        targets, meta = self._build_xuat_batch_targets(doc, boxes_or_indices, orig_jp_map)
        ineligible_count = int(meta.get("ineligible_box_count", 0) or 0)
        if not self.var_sync_xuat.get() or not self.xuat_search_roots or not doc or not getattr(doc, "boxes", None):
            return BatchSyncResult(), meta
        if not targets:
            if ineligible_count > 0:
                self.logger.info(
                    "XUAT Sync",
                    f"Synced 0/0 box(es) across 0 XUAT file(s) in 0.000s (scanned 0 files, 0 lines); "
                    f"skipped {ineligible_count} ineligible box(es) without JP key",
                )
            return BatchSyncResult(), meta

        def _prompt_c1_batch(conflicts: List[BatchConflictItem]) -> bool:
            if len(conflicts) == 1:
                c = conflicts[0]
                files_str = ", ".join(c.matched_files)
                prompt_msg = (
                    f"Conflicting translations found in XUAT dictionaries for:\n"
                    f"'{c.jp_key}'\n\n"
                    f"Conflicting file(s): {files_str}\n\n"
                    f"Do you want to overwrite all occurrences with:\n"
                    f"'{c.new_english}'?"
                )
            else:
                preview_lines = [
                    f"- '{c.jp_key}' ({', '.join(c.matched_files)})"
                    for c in conflicts[:8]
                ]
                if len(conflicts) > 8:
                    preview_lines.append(f"...and {len(conflicts) - 8} more key(s)")
                prompt_msg = (
                    f"Conflicting translations found in XUAT dictionaries for {len(conflicts)} keys:\n"
                    + "\n".join(preview_lines)
                    + "\n\nDo you want to overwrite all conflicting occurrences with the new translations?"
                )
            return bool(messagebox.askyesno("XUAT Translation Conflict", prompt_msg))

        if self._is_glossary_armed():
            preflight_items = [
                (
                    f"Box #{t.box_index + 1}" if t.box_index >= 0 else t.target_token,
                    t.new_english,
                    escape_xuat_value(t.new_english),
                )
                for t in targets
            ]
            xu_findings = scan_xuat_batch_targets_xu003(preflight_items)
            if xu_findings:
                summary = format_xu003_summary(xu_findings)
                logger = _safe_host_attr(self, "logger", None)
                if logger is not None:
                    logger.warning(
                        "XUAT Sync",
                        f"Aborted secondary XUAT batch due to armed XU003 placeholder leak(s):\n{summary}",
                    )
                set_status_fn = _safe_host_attr(self, "set_status", None)
                if callable(set_status_fn):
                    set_status_fn(
                        "Primary Save ok; XUAT Sync aborted due to leaked [[G_...]] placeholder token.",
                        is_error=True,
                    )
                aborted = BatchSyncResult(
                    io_failed_tokens={t.target_token for t in targets},
                )
                return aborted, meta

        result = self.sync_manager.batch_sync(
            targets=targets,
            search_roots=self.xuat_search_roots,
            backup=True,
            backup_dir=backup_dir,
            conflict_callback=_prompt_c1_batch,
            is_excluded_fn=_is_excluded_xuat_file,
            resolve_roots_fn=resolve_xuat_text_roots,
            backup_path_fn=make_collision_resistant_backup_path,
        )

        if result.c3_conflict_keys:
            self.logger.warning(
                "XUAT Sync",
                f"Skipped C3 (Same-JP/Different-EN) conflict key(s) and retained boxes for retry: {', '.join(result.c3_conflict_keys)}",
            )
        if result.c1_declined_keys:
            self.logger.warning(
                "XUAT Sync",
                f"Skipped declined C1 conflict key(s) and retained boxes for retry: {', '.join(result.c1_declined_keys)}",
            )
        if result.freshness_aborted_files:
            self.logger.warning(
                "XUAT Sync",
                f"Aborted Stage 4 freshness-modified XUAT file(s) and retained boxes for retry: {', '.join(result.freshness_aborted_files)}",
            )
        if result.io_failed_files:
            self.logger.warning(
                "XUAT Sync",
                f"Failed atomic write on XUAT file(s) and retained boxes for retry: {', '.join(result.io_failed_files)}",
            )

        ineligible_suffix = f"; skipped {ineligible_count} ineligible box(es) without JP key" if ineligible_count > 0 else ""
        self.logger.info(
            "XUAT Sync",
            f"Synced {len(result.succeeded_tokens)}/{len(targets)} box(es) across {len(result.synced_files)} XUAT file(s) "
            f"in {result.elapsed_seconds:.3f}s (scanned {result.files_scanned} files, {result.total_lines_scanned} lines){ineligible_suffix}",
        )
        return result, meta

    # -------------------------------------------------------------------------
    # Save & Patch Actions (Byte-Exact In-Place Repack)
    # -------------------------------------------------------------------------
    @staticmethod
    def _box_structural_signature(
        box: Any,
        text_override: Optional[str] = None,
    ) -> Tuple[str, str, int, str, Tuple[int, ...]]:
        """Build per-box structural identity signature (MAP-011 / DEC-21)."""
        kind = str(getattr(box, "kind", "") or "")
        speaker = str(getattr(box, "speaker", "") or "")
        segs = getattr(box, "segs", None) or []
        seg_count = len(segs)
        text_val = getattr(box, "clean_text", "") if text_override is None else text_override
        cmd_ids = tuple(
            int(seg.record.cmd_id)
            if hasattr(seg.record, "cmd_id")
            else int(getattr(seg.record, "record_index", -1))
            for seg in segs
            if getattr(seg, "record", None) is not None
        )
        return (kind, speaker, seg_count, text_val, cmd_ids)

    @classmethod
    def _build_doc_structural_signatures(
        cls,
        doc: Any,
        text_overrides: Optional[Dict[int, str]] = None,
    ) -> List[Tuple[str, str, int, str, Tuple[int, ...]]]:
        """Return ordered per-box structural signatures for a StoryDocument (MAP-011)."""
        if not doc or not getattr(doc, "boxes", None):
            return []
        overrides = text_overrides or {}
        return [
            cls._box_structural_signature(box, text_override=overrides.get(i))
            for i, box in enumerate(doc.boxes)
        ]

    def _snapshot_and_remap_doc_metadata(
        self,
        old_doc: Any,
        old_entry: Optional[Dict[str, Any]],
        new_doc: Any,
        expected_doc: Optional[Any] = None,
        allow_unlocked_mismatch: bool = False,
    ) -> Tuple[bool, Set[int], Dict[int, str], Set[int], str]:
        """Verify structural box identity and remap locks, JP keys, and modified UIDs (MAP-011).

        len(new_doc.boxes) == len(old_doc.boxes) is ONLY a necessary pre-check, never
        sufficient proof of identity. Requires full ordered structural signature parity
        (allowing ordinal tie-breaking only when the full box sequence is unchanged)
        alongside get_document_stable_locks() / restore_stable_locks().
        Returns (ok, new_locked_uids, new_jp_by_uid, new_modified_uids, error_reason).
        """
        entry = old_entry if isinstance(old_entry, dict) else {}
        old_locked_uids = set(entry.get("locked_box_uids", set()) or ())
        old_jp_by_uid = dict(entry.get("original_jp_by_uid", {}) or {})
        old_modified_uids = set(entry.get("modified_box_uids", set()) or ())

        new_boxes = getattr(new_doc, "boxes", None) or []
        if old_doc is None:
            new_jp = {
                _get_box_uid(b): b.clean_text
                for b in new_boxes
                if _get_box_uid(b) is not None
            }
            return True, set(), new_jp, set(), ""

        old_boxes = getattr(old_doc, "boxes", None) or []
        ref_doc = expected_doc if expected_doc is not None else old_doc
        ref_boxes = getattr(ref_doc, "boxes", None) or []

        stable_locks = get_document_stable_locks(old_doc, old_locked_uids, old_jp_by_uid)

        if len(new_boxes) != len(ref_boxes):
            return False, set(), {}, set(), f"box count mismatch ({len(new_boxes)} != {len(ref_boxes)})"

        if len(new_boxes) != len(old_boxes):
            if old_locked_uids or not allow_unlocked_mismatch:
                return False, set(), {}, set(), f"box count mismatch ({len(new_boxes)} != {len(old_boxes)})"

        ref_sigs = self._build_doc_structural_signatures(ref_doc)
        new_sigs = self._build_doc_structural_signatures(new_doc)

        if new_sigs != ref_sigs:
            if old_locked_uids or expected_doc is not None or not allow_unlocked_mismatch:
                if sorted(new_sigs) == sorted(ref_sigs):
                    reason = "boxes reordered or swapped on disk"
                else:
                    old_sigs = self._build_doc_structural_signatures(old_doc)
                    locked_ambiguous = any(
                        old_sigs.count(old_sigs[i]) > 1 or new_sigs.count(old_sigs[i]) > 1
                        for i, b in enumerate(old_boxes)
                        if _get_box_uid(b) in old_locked_uids
                    )
                    reason = (
                        "ambiguous duplicate locked box under changed layout"
                        if locked_ambiguous
                        else "structural box signature mismatch"
                    )
                return False, set(), {}, set(), reason
            new_jp = {
                _get_box_uid(b): b.clean_text
                for b in new_boxes
                if _get_box_uid(b) is not None
            }
            return True, set(), new_jp, set(), ""

        if not old_locked_uids and allow_unlocked_mismatch:
            new_jp = {
                _get_box_uid(b): b.clean_text
                for b in new_boxes
                if _get_box_uid(b) is not None
            }
            return True, set(), new_jp, set(), ""

        for i, old_box in enumerate(old_boxes):
            old_uid = _get_box_uid(old_box)
            if old_uid is not None and old_uid in old_locked_uids:
                if self._box_structural_signature(new_boxes[i]) != self._box_structural_signature(old_box):
                    return False, set(), {}, set(), f"locked box {i} changed content or structure"

        new_locked_uids: Set[int] = set()
        new_jp_by_uid: Dict[int, str] = {}
        new_modified_uids: Set[int] = set()

        for i, new_box in enumerate(new_boxes):
            new_uid = _get_box_uid(new_box)
            if new_uid is None:
                continue
            old_box = old_boxes[i]
            old_uid = _get_box_uid(old_box)
            if old_uid is not None and old_uid in old_locked_uids:
                new_locked_uids.add(new_uid)
            if old_uid is not None and old_uid in old_modified_uids:
                new_modified_uids.add(new_uid)
            if old_uid is not None and old_uid in old_jp_by_uid:
                new_jp_by_uid[new_uid] = old_jp_by_uid[old_uid]
            else:
                new_jp_by_uid[new_uid] = new_box.clean_text

        if stable_locks:
            verified_uids, unresolved = restore_stable_locks(new_doc, stable_locks, new_jp_by_uid)
            if unresolved or verified_uids != new_locked_uids:
                return False, set(), {}, set(), "stable lock verification failed"

        return True, new_locked_uids, new_jp_by_uid, new_modified_uids, ""

    def _reload_diverged_entry_from_disk(self, file_path: Path, entry: Dict[str, Any]) -> bool:
        """Reload an inactive diverged open_documents entry from disk without switching tabs (DEC-21)."""
        new_env = None
        try:
            old_doc = entry.get("doc")
            old_env = entry.get("env")
            old_jp = entry.get("original_jp_by_uid", {})
            old_uids = list(old_jp.keys()) if isinstance(old_jp, dict) else []
            sync_mgr = getattr(self, "sync_manager", None)

            if entry.get("is_bundle", False):
                b_doc, new_env, b_obj, _, _bundle_kind = self._load_supported_bundle(file_path)
                new_fp = self._extract_or_compute_bundle_fingerprint(b_doc, file_path)
                new_jp = {
                    _get_box_uid(b): b.clean_text
                    for b in (getattr(b_doc, "boxes", None) or [])
                    if _get_box_uid(b) is not None
                }
                if sync_mgr is not None:
                    if hasattr(sync_mgr, "register_jp_keys"):
                        sync_mgr.register_jp_keys(new_jp)
                    elif hasattr(sync_mgr, "register_jp_key"):
                        for b_uid, jp_txt in new_jp.items():
                            sync_mgr.register_jp_key(b_uid, jp_txt)
                if old_doc is not b_doc and hasattr(self, "_prune_document_caches"):
                    self._prune_document_caches(
                        file_path,
                        old_doc,
                        extra_uids=[u for u in old_uids if u not in new_jp],
                    )
                if hasattr(self, "_norm_meta_path_key") and hasattr(self, "_original_metadata_by_path"):
                    meta_key = self._norm_meta_path_key(file_path)
                    if meta_key:
                        self._original_metadata_by_path.pop(meta_key, None)
                if old_env is not None and old_env is not new_env:
                    dispose_unity_env(old_env)
                sub = SubtitleSession(b_doc) if _bundle_kind == "movie_subtitle" else None
                if sub or entry.get("subtitle"):
                    self.undo_journal.prune_file(str(file_path))
                entry["subtitle"] = sub
                entry["doc"] = None if sub else b_doc
                entry["env"] = new_env
                entry["obj"] = b_obj
                entry["plain_text"] = ""
                entry["dirty"] = False
                entry["stale_disk_diverged"] = False
                entry["source_fingerprint"] = new_fp
                entry["boxes_count"] = 0 if sub else len(b_doc.boxes)
                entry["locked_box_uids"] = set()
                entry["modified_box_uids"] = set()
                entry["original_jp_by_uid"] = dict(new_jp)
                entry["current_box_idx"] = 0
                entry["is_box0_active"] = False
                self._record_saved_checkpoint(file_path, b_doc, "")
                self._refresh_opened_files_list()
                return True

            decoded = read_text_file_strictly(file_path)
            v2_doc = StoryDocument.from_v2_text(decoded.text) if decoded.text.startswith("#!priconne-story") else None
            if v2_doc is not None:
                new_jp = {
                    _get_box_uid(b): b.clean_text
                    for b in (getattr(v2_doc, "boxes", None) or [])
                    if _get_box_uid(b) is not None
                }
                if sync_mgr is not None:
                    if hasattr(sync_mgr, "register_jp_keys"):
                        sync_mgr.register_jp_keys(new_jp)
                    elif hasattr(sync_mgr, "register_jp_key"):
                        for b_uid, jp_txt in new_jp.items():
                            sync_mgr.register_jp_key(b_uid, jp_txt)
            else:
                new_jp = {}

            if old_doc is not v2_doc and hasattr(self, "_prune_document_caches"):
                self._prune_document_caches(
                    file_path,
                    old_doc,
                    extra_uids=[u for u in old_uids if u not in new_jp],
                )
            if hasattr(self, "_norm_meta_path_key") and hasattr(self, "_original_metadata_by_path"):
                meta_key = self._norm_meta_path_key(file_path)
                if meta_key:
                    self._original_metadata_by_path.pop(meta_key, None)
            if old_env is not None:
                dispose_unity_env(old_env)

            entry["encoding"] = decoded.encoding
            entry["has_bom"] = decoded.has_bom
            entry["newline"] = decoded.newline
            if v2_doc is not None:
                entry["doc"] = v2_doc
                entry["env"] = None
                entry["obj"] = None
                entry["plain_text"] = ""
                entry["boxes_count"] = len(v2_doc.boxes)
                entry["original_jp_by_uid"] = dict(new_jp)
                self._record_saved_checkpoint(file_path, v2_doc, "")
            else:
                entry["doc"] = None
                entry["env"] = None
                entry["obj"] = None
                entry["plain_text"] = decoded.text
                entry["boxes_count"] = 0
                entry["original_jp_by_uid"] = {}
                self._record_saved_checkpoint(file_path, None, decoded.text)
            entry["dirty"] = False
            entry["stale_disk_diverged"] = False
            self._invalidate_glossary_lifetime(entry.get("glossary_lifetime_id"))
            entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
            entry["locked_box_uids"] = set()
            entry["modified_box_uids"] = set()
            entry["current_box_idx"] = 0
            entry["is_box0_active"] = False
            self._refresh_opened_files_list()
            return True
        except Exception as ex_reload:
            if new_env is not None and new_env is not entry.get("env"):
                try:
                    dispose_unity_env(new_env)
                except Exception:
                    pass
            self.logger.exception(f"Failed reloading diverged file '{file_path.name}':", ex_reload)
            messagebox.showerror("Reload Failed", f"Failed to reload '{file_path.name}' from disk:\n{ex_reload}")
        return False

    def _prompt_external_bundle_conflict(
        self,
        file_path: Path,
        entry: Optional[Dict[str, Any]],
        is_active: bool,
        is_missing: bool = False,
    ) -> bool:
        """Prompt user on external .unity3d modification/deletion before save (DEC-18).

        Returns True ONLY when user explicitly chooses Overwrite Anyway (No).
        Returns False on Reload (Yes) or Cancel (None).
        """
        if is_missing:
            title = "Bundle Missing on Disk"
            prompt_msg = (
                f"'{file_path.name}' no longer exists on disk (deleted or moved externally).\n\n"
                "Yes = Reload from Disk (unavailable while missing; keeps edits in memory)\n"
                "No = Overwrite Anyway (recreates bundle from current in-memory edits)\n"
                "Cancel = Cancel Save"
            )
        else:
            title = "External Bundle Modified"
            prompt_msg = (
                f"'{file_path.name}' was modified externally on disk since it was loaded.\n\n"
                "Yes = Reload from Disk (discards unsaved edits)\n"
                "No = Overwrite Anyway (overwrites external changes on disk)\n"
                "Cancel = Cancel Save"
            )
        ans = messagebox.askyesnocancel(
            title,
            prompt_msg,
            default=messagebox.CANCEL,
            icon=messagebox.WARNING,
            parent=self,
        )
        if ans is None:
            return False
        if ans:
            if is_missing or not Path(file_path).is_file():
                if isinstance(entry, dict):
                    entry["dirty"] = True
                    entry["stale_disk_diverged"] = True
                if is_active:
                    self.is_dirty = True
                err_msg = (
                    f"Cannot reload '{file_path.name}' because the file is missing on disk. "
                    "Unsaved edits in memory have been preserved."
                )
                if getattr(self, "logger", None):
                    self.logger.warning("File I/O", err_msg)
                messagebox.showerror("Reload Failed", err_msg, parent=self)
                return False
            if is_active:
                old_doc = entry.get("doc") if isinstance(entry, dict) else None
                reloaded = self.open_file(file_path, reload_from_disk=True)
                if reloaded:
                    matched_k = self._find_open_doc_key(file_path) if hasattr(self, "_find_open_doc_key") else None
                    if matched_k and matched_k in self.open_documents:
                        reloaded_entry = self.open_documents[matched_k]
                        if reloaded_entry is not entry or reloaded_entry.get("doc") is not old_doc:
                            reloaded_entry["stale_disk_diverged"] = False
            elif isinstance(entry, dict):
                self._reload_diverged_entry_from_disk(file_path, entry)
            return False
        return True

    def _check_external_bundle_conflict_before_save(
        self,
        file_path: Path,
        entry: Optional[Dict[str, Any]],
        is_active: bool,
    ) -> Tuple[bool, Optional[str]]:
        """Run Layer 1 DEC-18 external modification preflight for .unity3d bundles.

        Returns (proceed_with_save, expected_source_sha256).
        """
        stored = entry.get("source_fingerprint") if isinstance(entry, dict) else None
        if not isinstance(stored, FileFingerprint):
            return True, None

        try:
            st = file_path.stat()
        except FileNotFoundError:
            overwrite = self._prompt_external_bundle_conflict(
                file_path, entry, is_active=is_active, is_missing=True
            )
            return (True, None) if overwrite else (False, None)
        except OSError as exc:
            if getattr(self, "logger", None):
                self.logger.error("File I/O", f"Failed inspecting bundle '{file_path}': {exc}")
            messagebox.showerror(
                "Save Failed",
                f"Cannot inspect bundle '{file_path.name}' on disk:\n{exc}",
                parent=self,
            )
            return False, None

        if (st.st_size, st.st_mtime_ns) == (stored.size, stored.mtime_ns):
            return True, stored.sha256

        try:
            live = compute_file_fingerprint(file_path)
        except FileNotFoundError:
            overwrite = self._prompt_external_bundle_conflict(
                file_path, entry, is_active=is_active, is_missing=True
            )
            return (True, None) if overwrite else (False, None)
        except (OSError, BundleIOError) as exc:
            if getattr(self, "logger", None):
                self.logger.error("File I/O", f"Failed hashing bundle '{file_path}': {exc}")
            messagebox.showerror(
                "Save Failed",
                f"Cannot read bundle '{file_path.name}' on disk:\n{exc}",
                parent=self,
            )
            return False, None

        if live.sha256 == stored.sha256:
            if isinstance(entry, dict):
                entry["source_fingerprint"] = live
            return True, live.sha256

        overwrite = self._prompt_external_bundle_conflict(
            file_path, entry, is_active=is_active, is_missing=False
        )
        return (True, None) if overwrite else (False, None)

    def _handle_stale_disk_diverged_before_save(
        self,
        file_path: Path,
        entry: Optional[Dict[str, Any]],
        is_active: bool,
    ) -> Tuple[bool, bool]:
        """Enforce DEC-21 save guard before DEC-18 or disk write when stale_disk_diverged is set.

        Returns (proceed_with_save, restore_flag_if_save_fails).
        """
        if not isinstance(entry, dict) or not entry.get("stale_disk_diverged", False):
            return True, False

        ans = messagebox.askyesnocancel(
            "Disk Copy Diverged",
            f"'{file_path.name}' was updated on disk, but reloading its in-memory cache failed.\n\n"
            "Yes: Reload from Disk (discard stale in-memory state)\n"
            "No: Overwrite Disk with Stale Memory\n"
            "Cancel: Abort Save",
            default=messagebox.CANCEL,
            icon=messagebox.WARNING,
        )
        if ans is None:
            return False, False
        if ans:
            reloaded = False
            if is_active:
                old_doc = entry.get("doc")
                self.open_file(file_path, reload_from_disk=True)
                matched_k = self._find_open_doc_key(file_path)
                if matched_k and matched_k in self.open_documents:
                    reloaded_entry = self.open_documents[matched_k]
                    if reloaded_entry is not entry or reloaded_entry.get("doc") is not old_doc:
                        reloaded_entry["stale_disk_diverged"] = False
                        reloaded = True
            else:
                reloaded = self._reload_diverged_entry_from_disk(file_path, entry)
            if reloaded:
                self.set_status("Reloaded from disk — press Save again to persist")
            else:
                self.set_status("Reload failed. The stale document was not saved.", is_error=True)
            return False, False

        entry["stale_disk_diverged"] = False
        return True, True

    def _sync_active_doc_from_widgets(self) -> None:
        """Commit active box0/speaker/dialogue widget edits into current_doc before save/inject."""
        if not getattr(self, "current_doc", None):
            return
        if getattr(self, "is_box0_active", False):
            self._on_box0_metadata_edited()
            return
        if not 0 <= self.current_box_idx < len(self.current_doc.boxes):
            return
        if not self.var_preview_compiled.get():
            if self.var_continuous_view.get():
                self._sync_continuous_box_from_widget()
            elif (vars(self).get("_widget_owners") and self._widget_owner_matches("dialogue")
                  and self.txt_dialogue.get("1.0", "end-1c") != self.current_doc.boxes[self.current_box_idx].clean_text):
                if not self._on_dialogue_edited():
                    raise ValueError("Could not commit the active dialogue before saving.")

        # Use the speaker transaction so a merge retains its full records undo.
        if (getattr(self.current_doc, "supports_speaker_edit", True)
                and vars(self).get("_widget_owners") and self._widget_owner_matches("speaker")):
            box = self.current_doc.boxes[self.current_box_idx]
            if PLAYER_PLACEHOLDER_RE.sub("{0}", self.speaker_var.get()) != box.speaker:
                if not self._commit_speaker_edit(source="flush"):
                    raise ValueError("Could not commit the active speaker before saving.")

    def _resolve_inject_destination_info(self) -> InjectDestinationInfo:
        """Resolve canonical RedirectedResources target folder for Inject / Export."""
        wf_cfg = getattr(self, "_story_workflow_config", None)
        wf_root = wf_cfg.get("translation_root") if isinstance(wf_cfg, dict) else None
        proj = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
        return resolve_redirected_resources_dir(
            configured_dest=getattr(self, "inject_destination_dir", None),
            project_folder=proj,
            story_workflow_translation_root=wf_root,
            xuat_search_roots=getattr(self, "xuat_search_roots", ()),
        )

    def _collect_open_doc_descriptors(
        self, *, preferred_active: Optional[Union[str, Path]] = None
    ) -> List[OpenDocDescriptor]:
        """Build deterministic OpenDocDescriptor list for InjectDialog."""
        cur_p = Path(self.current_file_path).resolve() if getattr(self, "current_file_path", None) else None
        cur_key = canonical_path_key(cur_p) if cur_p is not None else ""
        pref_key = canonical_path_key(preferred_active) if preferred_active else cur_key

        descriptors: List[OpenDocDescriptor] = []
        seen_keys: set[str] = set()
        open_docs = getattr(self, "open_documents", None) or {}
        for raw_p, entry in open_docs.items():
            p = Path(raw_p).resolve()
            key = canonical_path_key(p)
            seen_keys.add(key)
            info = entry if isinstance(entry, dict) else {}
            is_actual_active = bool(cur_key and key == cur_key)
            sub = info.get("subtitle") or (vars(self).get("subtitle_session") if is_actual_active else None)
            doc = sub.doc if sub is not None else (
                getattr(self, "current_doc", None) if is_actual_active and getattr(self, "current_doc", None) is not None else info.get("doc")
            )
            is_bundle = bool(info.get("is_bundle", False) or (is_actual_active and getattr(self, "is_bundle_file", False)) or sub is not None)
            if sub is not None or getattr(doc, "doc_kind", None) == "movie_subtitle":
                doc_kind = "movie_subtitle"
                is_bundle = True
            elif doc is not None and self._is_lipsync_doc(doc):
                doc_kind = "lipsync_others"
                is_bundle = True
            elif is_bundle:
                doc_kind = "story"
            elif doc is not None:
                doc_kind = "v2_text"
            else:
                doc_kind = "plain_text"
            is_dirty = bool((is_actual_active and getattr(self, "is_dirty", False)) or info.get("dirty", False))
            descriptors.append(
                OpenDocDescriptor(
                    path=p,
                    is_bundle=is_bundle,
                    doc_kind=doc_kind,
                    is_dirty=is_dirty,
                    is_active=(key == pref_key),
                    stale_disk_diverged=bool(info.get("stale_disk_diverged", False)),
                )
            )

        if cur_p is not None and cur_key not in seen_keys:
            sub = vars(self).get("subtitle_session")
            doc = sub.doc if sub is not None else getattr(self, "current_doc", None)
            is_bundle = bool(getattr(self, "is_bundle_file", False) or sub is not None)
            if sub is not None or getattr(doc, "doc_kind", None) == "movie_subtitle":
                doc_kind = "movie_subtitle"
                is_bundle = True
            elif doc is not None and self._is_lipsync_doc(doc):
                doc_kind = "lipsync_others"
                is_bundle = True
            elif is_bundle:
                doc_kind = "story"
            elif doc is not None:
                doc_kind = "v2_text"
            else:
                doc_kind = "plain_text"
            descriptors.append(
                OpenDocDescriptor(
                    path=cur_p,
                    is_bundle=is_bundle,
                    doc_kind=doc_kind,
                    is_dirty=bool(getattr(self, "is_dirty", False)),
                    is_active=(cur_key == pref_key),
                    stale_disk_diverged=False,
                )
            )

        if descriptors and not any(d.is_active for d in descriptors) and cur_key:
            descriptors = [
                OpenDocDescriptor(
                    path=d.path,
                    is_bundle=d.is_bundle,
                    doc_kind=d.doc_kind,
                    is_dirty=d.is_dirty,
                    is_active=(canonical_path_key(d.path) == cur_key),
                    stale_disk_diverged=d.stale_disk_diverged,
                )
                for d in descriptors
            ]
        return descriptors

    def _inject_document_entry(
        self,
        path: Union[str, Path],
        *,
        dest_path: Path,
        is_active: bool,
    ) -> Tuple[bool, str]:
        """Execute a single planned inject target (in-place delegation or separate destination)."""
        cur_p = Path(path).resolve()
        target_dest = Path(os.path.abspath(str(dest_path)))

        # Branch A: In-place save preserves 100% of DEC-18, DEC-21, .bak, XU003, registry, and XUAT sync.
        if canonical_path_key(target_dest) == canonical_path_key(cur_p):
            ok = self.on_save() if is_active else self._save_document_entry(cur_p)
            if ok:
                return True, f"Saved in-place: {cur_p.name}"
            return False, f"{cur_p.name}: In-place save failed or was cancelled."

        # Branch B: Separate destination bundle inject (source file on disk remains untouched).
        matched_k = self._find_open_doc_key(cur_p) if hasattr(self, "_find_open_doc_key") else None
        if matched_k is None and hasattr(self, "open_documents") and cur_p in self.open_documents:
            matched_k = cur_p
        entry = self.open_documents.get(matched_k) if (matched_k is not None and hasattr(self, "open_documents")) else None
        info = entry if isinstance(entry, dict) else {}

        sub = info.get("subtitle") or (vars(self).get("subtitle_session") if is_active else None)
        doc = sub.doc if sub is not None else (
            getattr(self, "current_doc", None) if is_active and getattr(self, "current_doc", None) is not None else info.get("doc")
        )
        env = info.get("env") if info.get("env") is not None else (getattr(self, "current_unity_env", None) if is_active else None)
        obj = info.get("obj") if info.get("obj") is not None else (getattr(self, "current_text_obj", None) if is_active else None)
        is_bundle = bool(info.get("is_bundle", False) or (is_active and getattr(self, "is_bundle_file", False)) or sub is not None)
        if not is_bundle or doc is None:
            return False, f"{cur_p.name}: Only .unity3d bundles can be injected to a separate destination."

        valid_dir, dir_err = validate_inject_destination_dir(target_dest.parent)
        if valid_dir is None or dir_err is not None:
            return False, f"{cur_p.name}: {dir_err or 'Invalid destination folder.'}"
        try:
            safe_dest = _assert_no_reparse_in_path(valid_dir / target_dest.name, must_exist=False)
        except _StoryPathError as path_exc:
            return False, f"{cur_p.name}: {path_exc}"

        if not self._guard_save_story_xu003(doc, cur_p):
            return False, f"{cur_p.name}: Blocked by unresolved glossary placeholder (XU003)."

        backup_dir = self._get_backup_dir()
        try:
            safe_parent = _ensure_safe_directory(safe_dest.parent)
            safe_dest = _assert_no_reparse_in_path(safe_parent / target_dest.name, must_exist=False)
            if safe_parent.resolve(strict=True) != safe_parent:
                raise _StoryPathError(
                    f"Inject destination directory resolved outside validated path: '{safe_parent}'"
                )
            if safe_dest.exists() and not safe_dest.is_file():
                raise _StoryPathError(f"Inject destination is not a regular file: '{safe_dest}'")
            if safe_dest.is_file() and backup_dir:
                bak_path = make_collision_resistant_backup_path(safe_dest, backup_dir, tag="bak")
                shutil.copy2(safe_dest, bak_path)

            # Pass expected_source_sha256=None so destination is never compared against source_path SHA-256.
            written_size = self._save_bundle_for_doc(
                env,
                obj,
                doc,
                safe_dest,
                backup_dir=None,
                expected_source_sha256=None,
            )
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.exception(f"Destination inject failed for '{cur_p}' -> '{safe_dest}':", exc)
            return False, f"{cur_p.name}: {exc}"

        # Preserve entry["source_fingerprint"] & entry["stale_disk_diverged"] untouched (source file did not change).
        if isinstance(entry, dict):
            entry["last_injected_path"] = safe_dest

        if isinstance(doc, StoryDocument):
            try:
                dest_sha = compute_file_fingerprint(safe_dest).sha256
                if dest_sha:
                    save_artificial_box_registry_entry(
                        self._get_artificial_box_registry_path(),
                        dest_sha,
                        doc,
                        source_path=str(safe_dest),
                        is_bundle=True,
                    )
            except Exception as reg_exc:
                if getattr(self, "logger", None):
                    self.logger.warning(
                        "PA-04",
                        f"Reopen recovery unverified. Could not save artificial-box registry for '{safe_dest.name}': {reg_exc}",
                    )

        if isinstance(entry, dict):
            entry["dirty"] = False
        if is_active:
            self.is_dirty = False
        self._record_saved_checkpoint(cur_p, doc, "")
        self.undo_journal.mark_saved(str(cur_p))
        if sub is not None:
            sub.mark_saved()

        if getattr(self, "logger", None):
            self.logger.info("File I/O", f"Injected bundle '{cur_p}' -> '{safe_dest}' ({written_size} bytes)")

        # Secondary DEC-19 XUAT sync (only sync genuinely modified boxes; never fail verified bundle inject).
        xuat_note = ""
        modified_uids = set(info.get("modified_box_uids", set()))
        if is_active:
            modified_indices = set(getattr(self, "_modified_boxes", set()))
            active_uids = set(getattr(self, "_modified_box_uids", set()))
            modified_uids |= active_uids
        else:
            modified_indices = set()

        if (
            getattr(self, "var_sync_xuat", None) is not None
            and self.var_sync_xuat.get()
            and getattr(self, "xuat_search_roots", None)
            and sub is None
            and getattr(doc, "boxes", None)
            and (modified_indices or modified_uids)
        ):
            try:
                if is_active and getattr(self, "_original_jp_by_uid", None) is None:
                    self._original_jp_by_uid = {
                        _get_box_uid(b): b.clean_text
                        for i, b in enumerate(doc.boxes)
                        if _get_box_uid(b) is not None and not is_artificial_box(doc, i)
                    }
                    if getattr(self, "sync_manager", None) is not None:
                        for b_uid, jp in self._original_jp_by_uid.items():
                            self.sync_manager.register_jp_key(b_uid, jp)

                orig_map = (
                    getattr(self, "_original_jp_by_uid", {})
                    if is_active
                    else info.get("original_jp_by_uid", {})
                )
                if is_active and modified_indices:
                    boxes_to_sync: Any = sorted(modified_indices)
                    orphan_uids: set = set()
                else:
                    boxes_to_sync = [b for b in doc.boxes if _get_box_uid(b) in modified_uids]
                    found_uids = {_get_box_uid(b) for b in boxes_to_sync if _get_box_uid(b) is not None}
                    orphan_uids = modified_uids - found_uids

                result, meta = self._sync_modified_boxes_to_xuat(
                    doc=doc,
                    boxes_or_indices=boxes_to_sync,
                    orig_jp_map=orig_map,
                    backup_dir=backup_dir,
                )
                clearable_uids, clearable_indices, failed_tokens = self._clearable_xuat_sets(
                    result, meta, extra_uids=orphan_uids
                )
                if is_active:
                    if hasattr(self, "_modified_boxes"):
                        self._modified_boxes -= clearable_indices
                    if hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids -= clearable_uids
                if isinstance(entry, dict):
                    cached_uids = entry.get("modified_box_uids", set())
                    entry["modified_box_uids"] = cached_uids - clearable_uids
                if result.synced_files:
                    xuat_note = f" | Synced XUAT: {', '.join(sorted(result.synced_files))}"
                if failed_tokens:
                    xuat_note += f" | (XUAT retained {len(failed_tokens)} box(es))"
                ineligible_count = int(meta.get("ineligible_box_count", 0) or 0)
                if ineligible_count > 0:
                    xuat_note += f" | (XUAT skipped {ineligible_count} box(es) without JP key)"
            except Exception as xuat_err:
                if getattr(self, "logger", None):
                    self.logger.warning(
                        "XUAT Sync",
                        f"Secondary XUAT sync failed after destination inject (bundle succeeded): {xuat_err}",
                    )
                xuat_note = f" | (XUAT sync failed: {xuat_err})"
        else:
            if is_active:
                if hasattr(self, "_modified_boxes"):
                    self._modified_boxes.clear()
                if hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids.clear()
            if isinstance(entry, dict):
                entry["modified_box_uids"] = set()

        return True, f"Injected {safe_dest.name} ({written_size / 1024:.1f} KB) -> {safe_dest.parent.name}{xuat_note}"

    def on_inject(
        self,
        *,
        default_scope: Optional[str] = None,
        target_path: Optional[Union[str, Path]] = None,
    ) -> bool:
        """Open Inject Confirmation & Scope modal and execute the confirmed InjectPlan."""
        if not getattr(self, "current_file_path", None) and not getattr(self, "open_documents", None):
            messagebox.showinfo("Nothing to Inject", "No active file is open.", parent=self)
            return False

        if not self._flush_active_widget():
            return False
        if not vars(self).get("subtitle_session") and getattr(self, "current_doc", None) is not None:
            self._sync_active_doc_from_widgets()
        self._save_active_document_state()

        docs = self._collect_open_doc_descriptors(preferred_active=target_path)
        if not docs:
            messagebox.showinfo("Nothing to Inject", "No open files are available to inject.", parent=self)
            return False

        dest_info = self._resolve_inject_destination_info()
        initial_scope = resolve_default_inject_scope(docs, requested_scope=default_scope)
        has_any_bundle = any(d.is_bundle for d in docs)
        saved_mode = getattr(self, "inject_mode", "destination")
        initial_mode = saved_mode if (has_any_bundle and saved_mode in ("destination", "in_place")) else "in_place"

        plan = ask_inject_plan(
            self,
            docs=docs,
            initial_scope=initial_scope,
            initial_mode=initial_mode,
            dest_info=dest_info,
            theme=getattr(self, "theme", None),
        )
        if plan is None or not plan.can_execute:
            return False

        # Persist user preferences only when changed.
        prefs_changed = False
        has_bundle_target = any(t.is_bundle for t in plan.targets)
        if plan.mode == "destination" and plan.dest_dir is not None and has_bundle_target:
            same_as_auto = (
                dest_info.auto_detected
                and dest_info.path is not None
                and canonical_path_key(plan.dest_dir) == canonical_path_key(dest_info.path)
            )
            if not same_as_auto:
                cur_cfg = getattr(self, "inject_destination_dir", None)
                if cur_cfg is None or canonical_path_key(cur_cfg) != canonical_path_key(plan.dest_dir):
                    self.inject_destination_dir = plan.dest_dir
                    prefs_changed = True
            if getattr(self, "inject_mode", "destination") != "destination":
                self.inject_mode = "destination"
                prefs_changed = True
        elif plan.mode == "in_place" and has_bundle_target:
            if getattr(self, "inject_mode", "destination") != "in_place":
                self.inject_mode = "in_place"
                prefs_changed = True
        if prefs_changed and hasattr(self, "_save_user_prefs"):
            self._save_user_prefs(silent=True)

        active_key = (
            canonical_path_key(self.current_file_path)
            if getattr(self, "current_file_path", None)
            else ""
        )
        succeeded: List[str] = []
        failed: List[str] = []
        for target in plan.targets:
            if target.dest_path is None:
                failed.append(f"{target.source_path.name}: Missing destination folder.")
                continue
            actual_is_active = bool(active_key and canonical_path_key(target.source_path) == active_key)
            ok, msg = self._inject_document_entry(
                target.source_path,
                dest_path=target.dest_path,
                is_active=actual_is_active,
            )
            if ok:
                succeeded.append(msg)
            else:
                failed.append(msg)

        self._dirty_state_changed()
        if vars(self).get("subtitle_session"):
            ws = vars(self).get("_subtitle_workspace")
            if ws is not None and hasattr(ws, "refresh"):
                try:
                    ws.refresh()
                except Exception:
                    pass

        skipped_n = len(plan.skipped_clean)
        skip_suffix = f" ({skipped_n} clean skipped)" if skipped_n > 0 else ""
        if failed:
            detail = "\n".join(failed[:8])
            if len(failed) > 8:
                detail += f"\n... (+{len(failed) - 8} more)"
            if succeeded:
                summary = f"Injected {len(succeeded)} file(s), {len(failed)} failed{skip_suffix}."
                messagebox.showwarning("Inject Completed with Errors", f"{summary}\n\n{detail}", parent=self)
                if hasattr(self, "lbl_status"):
                    self.lbl_status.config(text=summary)
            else:
                summary = f"Inject failed ({len(failed)} file(s))."
                messagebox.showerror("Inject Failed", f"{detail}", parent=self)
                if hasattr(self, "lbl_status"):
                    self.lbl_status.config(text=summary)
            return False

        if len(succeeded) == 1:
            summary = f"[INJECTED] {succeeded[0]}{skip_suffix}"
        else:
            dest_label = plan.dest_dir.name if (plan.mode == "destination" and plan.dest_dir is not None) else "in-place"
            summary = f"[INJECTED] {len(succeeded)} file(s) -> {dest_label}{skip_suffix}"
        if hasattr(self, "lbl_status"):
            self.lbl_status.config(text=summary)
        if hasattr(self, "show_toast"):
            self.show_toast(summary)
        return True

    def on_inject_all(self) -> bool:
        """Open Inject Confirmation modal pre-selected to All Dirty Opened Files."""
        return self.on_inject(default_scope="all_dirty")

    def on_save(self) -> bool:
        """Repack and save the active file in-place, with optional XUAT dictionary sync.

        Returns True on successful primary save, False on failure or no active file (S2).
        Secondary XUAT failure logs a warning, retains _modified_boxes, and returns True.
        """
        if not self.current_file_path:
            messagebox.showinfo("Nothing to Save", "No active file is open.")
            return False

        if vars(self).get("subtitle_session"):
            return self._save_document_entry(self.current_file_path)
        self._flush_quick_edit_session()
        cur_p = Path(self.current_file_path).resolve()
        matched_k = self._find_open_doc_key(cur_p)
        doc_key = matched_k if matched_k is not None else cur_p
        active_entry = self.open_documents.get(doc_key)
        proceed_save, restore_stale_on_fail = self._handle_stale_disk_diverged_before_save(
            cur_p, active_entry, is_active=True
        )
        if not proceed_save:
            return False

        bypass_dec18 = bool(restore_stale_on_fail)
        expected_bundle_sha256: Optional[str] = None
        if self.is_bundle_file and not bypass_dec18:
            proceed_dec18, expected_bundle_sha256 = self._check_external_bundle_conflict_before_save(
                cur_p, active_entry, is_active=True
            )
            if not proceed_dec18:
                return False

        try:
            backup_dir = self._get_backup_dir()

            if not self.is_bundle_file and not self.current_doc:
                if not getattr(self, "var_preview_compiled", None) or not self.var_preview_compiled.get():
                    content = self.txt_continuous.get("1.0", "end-1c") if self.var_continuous_view.get() else self.txt_dialogue.get("1.0", "end-1c")
                    self._plain_text_content = content
                else:
                    content = self._plain_text_content
                if not self._guard_save_plain_text_xu003(content, cur_p):
                    if restore_stale_on_fail and isinstance(active_entry, dict):
                        active_entry["stale_disk_diverged"] = True
                    return False
                if self.current_file_path.is_file() and backup_dir:
                    bak_path = make_collision_resistant_backup_path(self.current_file_path, backup_dir, tag="bak")
                    shutil.copy2(self.current_file_path, bak_path)
                doc_entry = self.open_documents.get(doc_key, {})
                enc = doc_entry.get("encoding", "utf-8")
                has_bom = bool(doc_entry.get("has_bom", False))
                nl = doc_entry.get("newline", None)
                write_atomic_encoded(self.current_file_path, content, encoding=enc, has_bom=has_bom, newline=nl)
                if doc_key in self.open_documents:
                    self.open_documents[doc_key]["dirty"] = False
                    self.open_documents[doc_key]["plain_text"] = content
                self.is_dirty = False
                self._record_saved_checkpoint(self.current_file_path, None, content)
                self.undo_journal.mark_saved(str(self.current_file_path))
                self._dirty_state_changed()
                self.lbl_status.config(text=f"[SAVED] {self.current_file_path.name} saved successfully!")
                self.logger.info("File I/O", f"Saved plain text file '{self.current_file_path}' (backup in {backup_dir.name if backup_dir else 'none'})")
                return True

            self._sync_active_doc_from_widgets()
            baseline = vars(self).get("_adv_baselines", {}).get(str(Path(cur_p).resolve()))
            native_only = bool(baseline and isinstance(self.current_doc, StoryDocument)
                               and adv_edits.command_only(baseline, adv_edits.snapshot(self.current_doc)))
            uncertain = not baseline and getattr(self.current_doc, "_adv_outstanding", False) is True
            pending_uids = set(vars(self).get("_modified_box_uids", ()))

            if self.is_bundle_file:
                if not self._guard_save_story_xu003(self.current_doc, cur_p):
                    if restore_stale_on_fail and isinstance(active_entry, dict):
                        active_entry["stale_disk_diverged"] = True
                    return False
                if self.current_file_path.is_file() and backup_dir:
                    bak_path = make_collision_resistant_backup_path(self.current_file_path, backup_dir, tag="bak")
                    shutil.copy2(self.current_file_path, bak_path)
                try:
                    written_size = self._save_bundle_for_doc(
                        self.current_unity_env,
                        self.current_text_obj,
                        self.current_doc,
                        self.current_file_path,
                        backup_dir=None,
                        expected_source_sha256=expected_bundle_sha256,
                    )
                except ExternalBundleModifiedError:
                    if not self._prompt_external_bundle_conflict(
                        cur_p, active_entry, is_active=True, is_missing=not cur_p.is_file()
                    ):
                        if restore_stale_on_fail and isinstance(active_entry, dict):
                            active_entry["stale_disk_diverged"] = True
                        return False
                    if not self._guard_save_story_xu003(self.current_doc, cur_p):
                        if restore_stale_on_fail and isinstance(active_entry, dict):
                            active_entry["stale_disk_diverged"] = True
                        return False
                    written_size = self._save_bundle_for_doc(
                        self.current_unity_env,
                        self.current_text_obj,
                        self.current_doc,
                        self.current_file_path,
                        backup_dir=None,
                        expected_source_sha256=None,
                    )
                saved_fp = self._refresh_entry_source_fingerprint(active_entry, cur_p)
                if isinstance(self.current_doc, StoryDocument):
                    saved_sha = getattr(saved_fp, "sha256", "") if saved_fp is not None else ""
                    if not saved_sha:
                        saved_sha = self._get_file_sha256_safe(cur_p, active_entry)
                    if saved_sha:
                        try:
                            save_artificial_box_registry_entry(
                                self._get_artificial_box_registry_path(),
                                saved_sha,
                                self.current_doc,
                                source_path=str(cur_p),
                                is_bundle=True,
                            )
                        except Exception as reg_exc:
                            if getattr(self, "logger", None):
                                self.logger.warning(
                                    "PA-04",
                                    f"Reopen recovery unverified. Could not save artificial-box registry for '{cur_p.name}': {reg_exc}",
                                )
                if isinstance(active_entry, dict):
                    active_entry["dirty"] = False
                elif doc_key in self.open_documents:
                    self.open_documents[doc_key]["dirty"] = False
                self.is_dirty = False
                self._record_saved_checkpoint(self.current_file_path, self.current_doc, "")
                self.undo_journal.mark_saved(str(self.current_file_path))
                self._dirty_state_changed()
                self.lbl_status.config(text=f"[SAVED & PATCHED] {self.current_file_path.name} ({written_size / 1024:.1f} KB) in-place successfully!")
                self.logger.info("File I/O", f"Patched bundle '{self.current_file_path}' ({written_size} bytes)")
            else:
                v2_text = self.current_doc.to_v2_text()
                if not self._guard_save_story_xu003(self.current_doc, cur_p, serialized_v2_text=v2_text):
                    if restore_stale_on_fail and isinstance(active_entry, dict):
                        active_entry["stale_disk_diverged"] = True
                    return False
                if self.current_file_path.is_file() and backup_dir:
                    bak_path = make_collision_resistant_backup_path(self.current_file_path, backup_dir, tag="bak")
                    shutil.copy2(self.current_file_path, bak_path)
                doc_entry = self.open_documents.get(doc_key, {})
                enc = doc_entry.get("encoding", "utf-8")
                has_bom = bool(doc_entry.get("has_bom", False))
                nl = doc_entry.get("newline", None)
                write_atomic_utf8(self.current_file_path, v2_text, encoding=enc, has_bom=has_bom, newline=nl)
                if isinstance(self.current_doc, StoryDocument):
                    saved_sha = self._get_file_sha256_safe(cur_p)
                    if saved_sha:
                        try:
                            save_artificial_box_registry_entry(
                                self._get_artificial_box_registry_path(),
                                saved_sha,
                                self.current_doc,
                                source_path=str(cur_p),
                                is_bundle=False,
                            )
                        except Exception as reg_exc:
                            if getattr(self, "logger", None):
                                self.logger.warning(
                                    "PA-04",
                                    f"Reopen recovery unverified. Could not save artificial-box registry for '{cur_p.name}': {reg_exc}",
                                )
                if doc_key in self.open_documents:
                    self.open_documents[doc_key]["dirty"] = False
                self.is_dirty = False
                self._record_saved_checkpoint(self.current_file_path, self.current_doc, "")
                self.undo_journal.mark_saved(str(self.current_file_path))
                self._dirty_state_changed()
                self.lbl_status.config(text=f"[SAVED] {self.current_file_path.name} saved successfully!")
                self.logger.info("File I/O", f"Saved v2 script '{self.current_file_path}'")

            # The active UID set includes retained retries. Undo may have cleared cached entries.
            if active_entry is not None:
                active_entry["modified_box_uids"] = pending_uids.copy()
            if ((native_only or uncertain) and not self._modified_boxes and not pending_uids
                    and self.var_sync_xuat.get() and self.xuat_search_roots):
                if uncertain:
                    self.logger.warning("ADV", "Saved comparison unavailable. Withholding speculative XUAT sync.")
            elif self.var_sync_xuat.get() and self.xuat_search_roots:
                if uncertain:
                    self.logger.warning("ADV", "Saved comparison unavailable; syncing only explicitly modified boxes.")
                try:
                    if self.current_doc and getattr(self.current_doc, "boxes", None) and getattr(self, "_original_jp_by_uid", None) is None:
                        self._original_jp_by_uid = {
                            _get_box_uid(b): b.clean_text
                            for i, b in enumerate(self.current_doc.boxes)
                            if _get_box_uid(b) is not None and not is_artificial_box(self.current_doc, i)
                        }
                        for b_uid, jp in self._original_jp_by_uid.items():
                            self.sync_manager.register_jp_key(b_uid, jp)

                    if self._modified_boxes or pending_uids:
                        by_uid = {}
                        for i, box in enumerate(self.current_doc.boxes):
                            by_uid.setdefault(_get_box_uid(box), []).append(i)
                        pending = set(self._modified_boxes)
                        for uid in pending_uids:
                            indices = by_uid.get(uid, ())
                            if len(indices) == 1:
                                pending.add(indices[0])
                            else:
                                self.logger.warning("XUAT Sync", f"Retained unresolved retry UID {uid}")
                        boxes_to_sync = sorted(pending)
                    elif (
                        self.current_doc
                        and getattr(self.current_doc, "boxes", None)
                        and not getattr(self, "is_box0_active", False)
                        and 0 <= self.current_box_idx < len(self.current_doc.boxes)
                    ):
                        boxes_to_sync = [self.current_box_idx]
                    else:
                        boxes_to_sync = []
                    result, meta = self._sync_modified_boxes_to_xuat(
                        doc=self.current_doc,
                        boxes_or_indices=boxes_to_sync,
                        orig_jp_map=getattr(self, "_original_jp_by_uid", {}),
                        backup_dir=backup_dir,
                    )
                    if result.synced_files:
                        files_str = ", ".join(sorted(result.synced_files))
                        self.lbl_status.config(text=self.lbl_status.cget("text") + f" | Synced XUAT file(s): {files_str}")
                        self.logger.info("XUAT Sync", f"Synced XUAT file(s): {files_str}")

                    clearable_uids, clearable_indices, failed_tokens = self._clearable_xuat_sets(result, meta)
                    if failed_tokens:
                        self.lbl_status.config(text=self.lbl_status.cget("text") + f" | (XUAT retained {len(failed_tokens)} box(es))")
                    ineligible_count = int(meta.get("ineligible_box_count", 0) or 0)
                    lbl = getattr(self, "lbl_status", None)
                    if ineligible_count > 0 and lbl is not None and (not hasattr(lbl, "winfo_exists") or lbl.winfo_exists()):
                        lbl.config(
                            text=lbl.cget("text") + f" | (XUAT skipped {ineligible_count} box(es) without JP key)"
                        )

                    self._modified_boxes -= clearable_indices
                    if hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids -= clearable_uids
                    if doc_key in self.open_documents:
                        cached_uids = self.open_documents[doc_key].get("modified_box_uids", set())
                        self.open_documents[doc_key]["modified_box_uids"] = cached_uids - clearable_uids
                except Exception as xuat_err:
                    self.logger.warning("XUAT Sync", f"Secondary XUAT sync failed (primary save succeeded): {xuat_err}")
                    self.lbl_status.config(text=self.lbl_status.cget("text") + f" | (XUAT sync failed: {xuat_err})")
            else:
                self._modified_boxes.clear()
                if hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids.clear()
                if doc_key in self.open_documents:
                    self.open_documents[doc_key]["modified_box_uids"] = set()

            return True

        except Exception as e:
            if restore_stale_on_fail and isinstance(active_entry, dict):
                active_entry["stale_disk_diverged"] = True
            self.logger.exception(f"Save/Patch failed for '{self.current_file_path}':", e)
            messagebox.showerror("Save Failed", f"Failed to repack or save:\n{e}")
            return False

    def _save_active_document_state(self) -> None:
        """Save mutable UI/view state for active document into open_documents cache (S06 / BUG-12)."""
        if not self.current_file_path:
            return
        cur_p = Path(self.current_file_path).resolve()
        if cur_p not in self.open_documents:
            return

        if not hasattr(self, "_modified_box_uids"):
            self._modified_box_uids = set()
        if not hasattr(self, "_locked_box_uids"):
            self._locked_box_uids = set()

        if self.current_doc and self.current_doc.boxes:
            for idx in getattr(self, "_modified_boxes", set()):
                if 0 <= idx < len(self.current_doc.boxes):
                    b_uid = _get_box_uid(self.current_doc.boxes[idx])
                    if b_uid is not None:
                        self._modified_box_uids.add(b_uid)
            for idx in getattr(self, "_locked_boxes", set()):
                if 0 <= idx < len(self.current_doc.boxes):
                    b_uid = _get_box_uid(self.current_doc.boxes[idx])
                    if b_uid is not None:
                        self._locked_box_uids.add(b_uid)

        entry = self.open_documents[cur_p]
        entry["current_box_idx"] = getattr(self, "current_box_idx", 0)
        entry["is_box0_active"] = getattr(self, "is_box0_active", False)
        entry["selected_boxes"] = set(getattr(self, "_selected_boxes", set()))
        entry["locked_box_uids"] = set(getattr(self, "_locked_box_uids", set()))
        entry["modified_box_uids"] = set(getattr(self, "_modified_box_uids", set()))
        if hasattr(self, "_original_jp_by_uid"):
            entry["original_jp_by_uid"] = dict(self._original_jp_by_uid)
        meta_key = self._norm_meta_path_key(cur_p)
        if meta_key and "original_metadata" not in entry and meta_key in getattr(self, "_original_metadata_by_path", {}):
            entry["original_metadata"] = dict(self._original_metadata_by_path[meta_key])
        if not self.current_doc:
            entry["plain_text"] = getattr(self, "_plain_text_content", "")
        entry["dirty"] = getattr(self, "is_dirty", False)

    def _find_open_doc_key(self, path: Union[str, Path]) -> Optional[Path]:
        """Find matching canonical Path key in open_documents normalized for Windows path casing (BUG-24)."""
        if not path or not hasattr(self, "open_documents") or not self.open_documents:
            return None
        try:
            target_norm = os.path.normcase(str(Path(path).resolve()))
        except Exception:
            target_norm = os.path.normcase(str(path))
        for k in self.open_documents.keys():
            try:
                k_norm = os.path.normcase(str(Path(k).resolve()))
            except Exception:
                k_norm = os.path.normcase(str(k))
            if k_norm == target_norm:
                return k if isinstance(k, Path) else Path(k)
        return None

    def _save_document_entry(self, path: Union[str, Path]) -> bool:
        """Save an open document entry to disk without switching active UI context (S06 / BUG-12)."""
        cur_p = Path(path).resolve()
        active = cur_p == (Path(self.current_file_path).resolve() if self.current_file_path else None)
        if active:
            if not vars(self).get("subtitle_session"):
                return self.on_save()
            if not self._flush_active_widget():
                return False

        matched_k = self._find_open_doc_key(cur_p)
        if matched_k is None or matched_k not in self.open_documents:
            self.logger.warning("File I/O", f"Cannot save non-open document: {cur_p}")
            return False

        entry = self.open_documents[matched_k]
        proceed_save, restore_stale_on_fail = self._handle_stale_disk_diverged_before_save(
            cur_p, entry, is_active=active
        )
        if not proceed_save:
            return False

        bypass_dec18 = bool(restore_stale_on_fail)
        expected_bundle_sha256: Optional[str] = None
        if entry.get("is_bundle", False) and not bypass_dec18:
            proceed_dec18, expected_bundle_sha256 = self._check_external_bundle_conflict_before_save(
                cur_p, entry, is_active=active
            )
            if not proceed_dec18:
                return False

        backup_dir = self._get_backup_dir()
        modified_uids = set(entry.get("modified_box_uids", set()))

        try:
            if entry.get("is_bundle", False):
                env = entry.get("env")
                obj = entry.get("obj")
                sub = entry.get("subtitle")
                doc = sub.doc if sub else entry.get("doc")
                if not doc:
                    if restore_stale_on_fail and isinstance(entry, dict):
                        entry["stale_disk_diverged"] = True
                    return False
                if not self._guard_save_story_xu003(doc, cur_p):
                    if restore_stale_on_fail and isinstance(entry, dict):
                        entry["stale_disk_diverged"] = True
                    return False
                if cur_p.is_file() and backup_dir:
                    bak_path = make_collision_resistant_backup_path(cur_p, backup_dir, tag="bak")
                    shutil.copy2(cur_p, bak_path)
                try:
                    written_size = self._save_bundle_for_doc(
                        env,
                        obj,
                        doc,
                        cur_p,
                        backup_dir=None,
                        expected_source_sha256=expected_bundle_sha256,
                    )
                except ExternalBundleModifiedError:
                    if not self._prompt_external_bundle_conflict(
                        cur_p, entry, is_active=active, is_missing=not cur_p.is_file()
                    ):
                        if restore_stale_on_fail and isinstance(entry, dict):
                            entry["stale_disk_diverged"] = True
                        return False
                    if not self._guard_save_story_xu003(doc, cur_p):
                        if restore_stale_on_fail and isinstance(entry, dict):
                            entry["stale_disk_diverged"] = True
                        return False
                    written_size = self._save_bundle_for_doc(
                        env,
                        obj,
                        doc,
                        cur_p,
                        backup_dir=None,
                        expected_source_sha256=None,
                    )
                saved_fp = self._refresh_entry_source_fingerprint(entry, cur_p)
                if isinstance(doc, StoryDocument):
                    saved_sha = getattr(saved_fp, "sha256", "") if saved_fp is not None else ""
                    if not saved_sha:
                        saved_sha = self._get_file_sha256_safe(cur_p, entry)
                    if saved_sha:
                        try:
                            save_artificial_box_registry_entry(
                                self._get_artificial_box_registry_path(),
                                saved_sha,
                                doc,
                                source_path=str(cur_p),
                                is_bundle=True,
                            )
                        except Exception as reg_exc:
                            if getattr(self, "logger", None):
                                self.logger.warning(
                                    "PA-04",
                                    f"Reopen recovery unverified. Could not save artificial-box registry for '{cur_p.name}': {reg_exc}",
                                )
                entry["dirty"] = False
                self._record_saved_checkpoint(cur_p, doc, "")
                self.undo_journal.mark_saved(str(cur_p))
                self.logger.info("File I/O", f"Saved bundle '{cur_p}' ({written_size} bytes)")
                if sub:
                    sub.mark_saved()
                    self._dirty_state_changed()
                    if active:
                        self.set_status(f"Repacked {cur_p.name} · {len(doc.rows)} subtitle cues")
                    return True
            elif entry.get("doc") is not None:
                doc = entry.get("doc")
                v2_text = doc.to_v2_text()
                if not self._guard_save_story_xu003(doc, cur_p, serialized_v2_text=v2_text):
                    if restore_stale_on_fail and isinstance(entry, dict):
                        entry["stale_disk_diverged"] = True
                    return False
                if cur_p.is_file() and backup_dir:
                    bak_path = make_collision_resistant_backup_path(cur_p, backup_dir, tag="bak")
                    shutil.copy2(cur_p, bak_path)
                enc = entry.get("encoding", "utf-8")
                has_bom = bool(entry.get("has_bom", False))
                nl = entry.get("newline", None)
                write_atomic_encoded(cur_p, v2_text, encoding=enc, has_bom=has_bom, newline=nl)
                if isinstance(doc, StoryDocument):
                    saved_sha = self._get_file_sha256_safe(cur_p)
                    if saved_sha:
                        try:
                            save_artificial_box_registry_entry(
                                self._get_artificial_box_registry_path(),
                                saved_sha,
                                doc,
                                source_path=str(cur_p),
                                is_bundle=False,
                            )
                        except Exception as reg_exc:
                            if getattr(self, "logger", None):
                                self.logger.warning(
                                    "PA-04",
                                    f"Reopen recovery unverified. Could not save artificial-box registry for '{cur_p.name}': {reg_exc}",
                                )
                entry["dirty"] = False
                self._record_saved_checkpoint(cur_p, doc, "")
                self.undo_journal.mark_saved(str(cur_p))
                self.logger.info("File I/O", f"Saved inactive v2 script '{cur_p}'")
            else:
                content = entry.get("plain_text", "")
                if not self._guard_save_plain_text_xu003(content, cur_p):
                    if restore_stale_on_fail and isinstance(entry, dict):
                        entry["stale_disk_diverged"] = True
                    return False
                if cur_p.is_file() and backup_dir:
                    bak_path = make_collision_resistant_backup_path(cur_p, backup_dir, tag="bak")
                    shutil.copy2(cur_p, bak_path)
                enc = entry.get("encoding", "utf-8")
                has_bom = bool(entry.get("has_bom", False))
                nl = entry.get("newline", None)
                write_atomic_encoded(cur_p, content, encoding=enc, has_bom=has_bom, newline=nl)
                entry["dirty"] = False
                self._record_saved_checkpoint(cur_p, None, content)
                self.undo_journal.mark_saved(str(cur_p))
                self.logger.info("File I/O", f"Saved inactive plain text file '{cur_p}'")

            if self.var_sync_xuat.get() and self.xuat_search_roots and entry.get("doc") and modified_uids:
                doc = entry.get("doc")
                orig_by_uid = entry.get("original_jp_by_uid", {})
                try:
                    boxes_to_sync = [b for b in doc.boxes if _get_box_uid(b) in modified_uids]
                    found_uids = {_get_box_uid(b) for b in boxes_to_sync if _get_box_uid(b) is not None}
                    orphan_uids = modified_uids - found_uids
                    result, meta = self._sync_modified_boxes_to_xuat(
                        doc=doc,
                        boxes_or_indices=boxes_to_sync,
                        orig_jp_map=orig_by_uid,
                        backup_dir=backup_dir,
                    )
                    if orphan_uids:
                        self.logger.info(
                            "XUAT Sync",
                            f"Cleared {len(orphan_uids)} orphan modified box UID(s) for '{cur_p.name}' without active status mutation.",
                        )
                    clearable_uids, _clear_idx, _failed = self._clearable_xuat_sets(result, meta, extra_uids=orphan_uids)
                    entry["modified_box_uids"] = modified_uids - clearable_uids
                except Exception as e:
                    entry["modified_box_uids"] = modified_uids
                    self.logger.warning("XUAT Sync", f"Secondary XUAT sync failed for inactive doc: {e}")
            else:
                entry["modified_box_uids"] = set()

            self._refresh_opened_files_list()
            return True
        except Exception as exc:
            if restore_stale_on_fail and isinstance(entry, dict):
                entry["stale_disk_diverged"] = True
            self.logger.exception(f"Failed saving document entry '{cur_p}':", exc)
            if active:
                messagebox.showerror("Subtitle save failed", str(exc), parent=self)
            return False

    def _has_pending_reload_edits(self) -> bool:
        """Read live editors without committing, closing sessions or touching undo on Cancel."""
        state = vars(self)
        doc = state.get("current_doc")
        if doc is not None and state.get("_raw_edit_mode"):
            if self.txt_raw.get("1.0", "end-1c") != doc.to_v2_text():
                return True
        quick = state.get("_qe_session")
        if quick and quick.get("doc") is doc and quick.get("dirty"):
            return True
        if not state.get("_widget_owners"):
            return False

        session = state.get("subtitle_session")
        if session:
            workspace = state.get("_subtitle_workspace")
            if not workspace or workspace.session is not session or not self._widget_owner_matches("subtitle"):
                return False
            row = workspace.row
            if not row:
                return False
            if workspace.text.get("1.0", "end-1c") != row.text:
                return True
            if session.timing_unlocked:
                from ui.subtitle_editor import _time
                return (workspace.start.get(), workspace.end.get()) != (_time(row.start_time), _time(row.end_time))
            return False

        if self._widget_owner_matches("box0"):
            meta = doc.get_metadata()
            return (self.var_box0_title.get() != meta.get("title", "")
                    or self.var_box0_subtitle.get() != meta.get("subtitle", "")
                    or self.txt_box0_summary.get("1.0", "end-1c") != meta.get("summary", ""))
        if doc is None:
            if not self._widget_owner_matches("dialogue") or self.var_preview_compiled.get():
                return False
            widget = self.txt_continuous if self.var_continuous_view.get() else self.txt_dialogue
            return widget.get("1.0", "end-1c") != self._plain_text_content
        if not 0 <= self.current_box_idx < len(doc.boxes):
            return False
        box = doc.boxes[self.current_box_idx]
        if (getattr(doc, "supports_speaker_edit", True) and self._widget_owner_matches("speaker")
                and self.speaker_var.get() != box.speaker):
            return True
        if (not state.get("_qe_stale") and self._widget_owner_matches("quick_edit")
                and self.txt_quick_edit.get("1.0", "end-1c") != box.clean_text):
            return True
        return (self._widget_owner_matches("dialogue") and not self.var_preview_compiled.get()
                and not self.var_continuous_view.get()
                and self.txt_dialogue.get("1.0", "end-1c") != box.clean_text)

    def on_reload(self) -> None:
        path = self.current_file_path
        if not path:
            return
        state = vars(self)
        docs = state.get("open_documents", {})
        key = self._find_open_doc_key(path) if docs else None
        entry = docs.get(key) or docs.get(str(key)) or docs.get(path) or {}
        dirty = bool(state.get("is_dirty", False)) or bool(entry.get("dirty", False))
        try:
            dirty = dirty or self._has_pending_reload_edits()
        except tk.TclError:
            dirty = True  # An inaccessible editor cannot be assumed clean.
        if dirty and not messagebox.askyesno(
            "Reload from Disk", "You have unsaved changes. Discard unsaved changes and reload from disk?",
            parent=self,
        ):
            return
        self.open_file(path, reload_from_disk=True)

    # -------------------------------------------------------------------------
    # Search Engine, Background Worker & Substring Result Highlighting
    # -------------------------------------------------------------------------










    # -------------------------------------------------------------------------
    # Dialogs & Helpers
    # -------------------------------------------------------------------------


    def on_open_file(self) -> None:
        init_dir = str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) and self.last_opened_dir.exists() else None
        raw_files = filedialog.askopenfilenames(
            initialdir=init_dir,
            title="Open Story Asset or Script",
            filetypes=[
                ("Priconne Assets & Scripts", "*.unity3d;*.asset;*.txt;*.json"),
                ("Unity3D Bundles", "*.unity3d;*.asset"),
                ("Text Scripts", "*.txt;*.json"),
                ("All Files", "*.*")
            ]
        )
        if not raw_files:
            return
        if isinstance(raw_files, str):
            files = [raw_files] if raw_files else []
        else:
            files = [f for f in raw_files if f]
        if not files:
            return

        opened_any = False
        last_success: Optional[Path] = None
        last_refreshed = False
        last_idx = len(files) - 1
        for idx_f, f in enumerate(files):
            try:
                p = Path(f).resolve()
                is_last = idx_f == last_idx
                if self.open_file(p, refresh_ui=is_last) and p in self.open_documents:
                    opened_any = True
                    last_success = p
                    last_refreshed = is_last
            except Exception as e:
                self.logger.exception(f"Failed to open '{f}':", e)

        if opened_any and last_success is not None:
            self.last_opened_dir = last_success.parent
            if not last_refreshed:
                self.open_file(last_success, refresh_ui=True)
            self._save_user_prefs(silent=True)

    def on_open_folder(self) -> None:
        """Open a folder from menu; prompts user to open all files or set search scope."""
        init_dir = str(self.selected_search_folder) if getattr(self, "selected_search_folder", None) and self.selected_search_folder.exists() else (
            str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) and self.last_opened_dir.exists() else None
        )
        f = filedialog.askdirectory(initialdir=init_dir, title="Open Folder (Story Files or Search Scope)")
        if f:
            self._process_opened_folder(Path(f), source_label="Open Folder")






    # -------------------------------------------------------------------------
    # Search & Replace Actions (Find, Replace, Replace All, Multi-File Confirmation)
    # -------------------------------------------------------------------------





    def _replace_box_preserving_segments(
        self,
        doc: Any,
        box_index: int,
        matcher: Callable[[str], List[Any]],
        replace_text: str,
        is_regex: bool = False,
        ignore_ws: bool = False,
        regex_pattern: Optional[re.Pattern] = None,
        count: int = 0,
    ) -> Tuple[bool, int, bool]:
        """Replace matches in a box while preserving multi-segment pause boundaries (MAP-011 / STAB-W1-02).

        When len(box.segs) > 1, applies replacement independently per segment and passes
        uniform clean/XUAT seg_texts to doc.inject_box(). If matcher hits box.clean_text
        across a segment boundary with 0 per-segment hits, skips that boundary-spanning
        match so pause boundaries are never flattened.
        Returns (modified, replacements_applied, skipped_cross_segment).
        """
        box = doc.boxes[box_index]
        flat_matches = matcher(box.clean_text)
        if not flat_matches:
            return False, 0, False

        segs = getattr(box, "segs", None) or []
        if len(segs) <= 1:
            new_tx, hits = self._apply_compiled_replacement(
                box.clean_text,
                matcher,
                replace_text,
                is_regex=is_regex,
                ignore_ws=ignore_ws,
                count=count,
                regex_pattern=regex_pattern,
            )
            if hits <= 0 or new_tx == box.clean_text:
                return False, 0, False
            doc.inject_box(box_index, None, new_tx)
            return True, hits, False

        new_seg_texts: List[str] = []
        orig_seg_cleans: List[str] = []
        total_seg_hits = 0
        for seg in segs:
            seg_clean = game_to_xuat(seg.text)
            orig_seg_cleans.append(seg_clean)
            remaining = max(0, count - total_seg_hits) if count > 0 else 0
            if count > 0 and remaining == 0:
                new_seg_texts.append(seg_clean)
                continue
            new_seg_tx, seg_hits = self._apply_compiled_replacement(
                seg_clean,
                matcher,
                replace_text,
                is_regex=is_regex,
                ignore_ws=ignore_ws,
                count=remaining,
                regex_pattern=regex_pattern,
            )
            if seg_hits > 0:
                new_seg_texts.append(new_seg_tx)
                total_seg_hits += seg_hits
            else:
                new_seg_texts.append(seg_clean)

        if total_seg_hits <= 0:
            return False, 0, True

        if new_seg_texts == orig_seg_cleans:
            return False, 0, False

        new_flat_text = "".join(new_seg_texts)
        doc.inject_box(box_index, None, new_flat_text, seg_texts=new_seg_texts)
        return True, total_seg_hits, False

    def _confirm_closed_files_for_op(self, op: Any, is_undo: bool = True) -> bool:
        """Prompt before modifying closed files on disk during Undo/Redo (BUG-24 / AGENTS.md §16)."""
        if not op or not hasattr(op, "deltas"):
            return True

        closed_paths: List[Path] = []
        all_paths: List[Path] = []
        for delta in op.deltas:
            if isinstance(delta, BulkFileDelta):
                for item in delta.per_file:
                    fp = Path(item[0]).resolve()
                    all_paths.append(fp)
                    if self._find_open_doc_key(fp) is None:
                        closed_paths.append(fp)

        if not closed_paths:
            return True

        action = "Undo" if is_undo else "Redo"
        file_lines = []
        for p in all_paths:
            status = " (closed - will touch disk)" if p in closed_paths else " (open tab)"
            file_lines.append(f"  • {p.name}{status}")

        msg = (
            f"{action} across multiple files:\n\n"
            f"Operation: {getattr(op, 'label', 'Bulk Operation')}\n\n"
            f"The following {len(all_paths)} file(s) will be modified on disk,\n"
            f"including {len(closed_paths)} file(s) not currently open:\n\n"
            + "\n".join(file_lines)
            + f"\n\nProceed with {action} across these files?"
        )
        ans = messagebox.askyesno(
            f"Confirm Multi-File {action}",
            msg,
            default=messagebox.NO,
            icon=messagebox.WARNING,
        )
        return bool(ans)

    def on_replace_next(self) -> None:
        """Find and replace the next occurrence in the active file."""
        find_text = self.search_var.get()
        replace_text = self.replace_var.get()
        if not find_text:
            return

        if not self.current_file_path:
            messagebox.showinfo("Replace", "No active file open to replace in.")
            return

        match_case = bool(getattr(self, "var_case", None) and self.var_case.get())
        use_regex = bool(getattr(self, "var_regex", None) and self.var_regex.get())
        ignore_ws = bool(getattr(self, "var_ignore_ws", None) and self.var_ignore_ws.get()) if getattr(self, "var_ignore_ws", None) is not None else False

        try:
            opts = SearchOptions(
                query=find_text,
                match_case=match_case,
                use_regex=use_regex,
                ignore_whitespace=ignore_ws,
            )
            search_engine = getattr(self, "search_engine", None)
            compile_fn = search_engine._compile_matcher if search_engine else ProjectSearchEngine._compile_matcher
            matcher = compile_fn(opts)
        except Exception as e:
            self.set_status(f"Invalid search pattern: {e}", is_error=True)
            messagebox.showerror("Search Error", f"Invalid search pattern:\n{e}")
            return

        if vars(self).get("subtitle_session"):
            return self._subtitle_workspace.replace(matcher, replace_text, use_regex, ignore_ws, all_rows=False)
        if self.current_doc and self.current_doc.boxes:
            if getattr(self, "is_box0_active", False):
                notice = "Replace Next is not available on Box 0 metadata."
                self.show_toast(notice)
                self.set_status(notice)
                return
            self._flush_quick_edit_session()
            if not 0 <= self.current_box_idx < len(self.current_doc.boxes):
                return
            box = self.current_doc.boxes[self.current_box_idx]
            matches = matcher(box.clean_text)
            if matches:
                if self.is_box_locked(self.current_box_idx):
                    self.show_toast(f"🔒 Box {self.current_box_idx + 1} is locked against edits.")
                else:
                    old_sp = box.speaker
                    old_tx = box.clean_text
                    box_uid = _get_box_uid(box)
                    old_seg_texts = [game_to_xuat(seg.text) for seg in box.segs] if len(box.segs) > 1 else None
                    try:
                        box_mod, num_replaced, skipped_cross_seg = self._replace_box_preserving_segments(
                            self.current_doc,
                            self.current_box_idx,
                            matcher,
                            replace_text,
                            is_regex=use_regex,
                            ignore_ws=ignore_ws,
                            count=1,
                        )
                    except Exception as e:
                        self.logger.exception(f"Failed to replace in box {self.current_box_idx}:", e)
                        self.set_status(f"Error replacing in box #{self.current_box_idx + 1}: {e}", is_error=True)
                        return

                    if skipped_cross_seg and num_replaced == 0:
                        notice = "Replace Next skipped: match spans a segment boundary; pause boundaries were preserved."
                        self.show_toast(notice)
                        self.set_status(notice)
                        return
                    if not box_mod or num_replaced <= 0:
                        return

                    updated_idx = _resolve_edited_box_index(self.current_doc.boxes, box_uid, self.current_box_idx)
                    if updated_idx is None:
                        self.set_status("Box disappeared during replacement.", is_error=True)
                        return
                    refreshed_box = self.current_doc.boxes[updated_idx]
                    new_tx = refreshed_box.clean_text
                    new_seg_texts = (
                        [game_to_xuat(seg.text) for seg in refreshed_box.segs]
                        if old_seg_texts is not None else None
                    )
                    self.undo_journal.record(
                        BoxEditDelta(
                            box_index=updated_idx,
                            old_speaker=old_sp,
                            new_speaker=old_sp,
                            old_text=old_tx,
                            new_text=new_tx,
                            file_path=str(self.current_file_path),
                            box_uid=box_uid,
                            source="replace",
                            old_seg_texts=old_seg_texts,
                            new_seg_texts=new_seg_texts,
                        ),
                        label=f"Replace in box #{updated_idx + 1}"
                    )
                    self.current_box_idx = updated_idx
                    self._modified_boxes.add(self.current_box_idx)
                    self._track_modified_box_uid(self.current_box_idx)
                    self._mark_document_dirty(self.current_file_path)
                    self._dirty_state_changed()
                    self._update_views()
                    self.lbl_status.config(text=f"Replaced 1 occurrence in Box #{self.current_box_idx + 1}")
                    return

            total = len(self.current_doc.boxes)
            for i in range(1, total):
                next_idx = (self.current_box_idx + i) % total
                if self.is_box_locked(next_idx):
                    continue
                if matcher(self.current_doc.boxes[next_idx].clean_text):
                    self.current_box_idx = next_idx
                    self._update_views()
                    self.lbl_status.config(text=f"Found match in Box #{next_idx + 1}. Press Replace again to replace.")
                    return
            messagebox.showinfo("Replace", f"No more occurrences of '{find_text}' found.")
        elif not self.current_doc and self.current_file_path:
            cur_tx = self._plain_text_content
            matches = matcher(cur_tx)
            if matches:
                new_tx, _ = self._apply_compiled_replacement(
                    cur_tx, matcher, replace_text, is_regex=use_regex, ignore_ws=ignore_ws, count=1
                )
                self.undo_journal.record(
                    PlainTextDelta(
                        file_path=str(self.current_file_path),
                        old_content=cur_tx,
                        new_content=new_tx,
                    ),
                    label=f"Replace in {self.current_file_path.name}"
                )
                self._plain_text_content = new_tx
                matched_k = self._find_open_doc_key(self.current_file_path)
                if matched_k and matched_k in self.open_documents:
                    self.open_documents[matched_k]["plain_text"] = new_tx
                self._mark_document_dirty(self.current_file_path)
                self._dirty_state_changed()
                self._update_views()
                self.lbl_status.config(text=f"Replaced 1 occurrence in {self.current_file_path.name}")
            else:
                messagebox.showinfo("Replace", f"'{find_text}' not found in current file.")

    def on_replace_all(self) -> None:
        """Replace all occurrences in current file or across project/folder (BUG-24)."""
        find_text = self.search_var.get()
        replace_text = self.replace_var.get()
        if not find_text:
            return

        match_case = bool(getattr(self, "var_case", None) and self.var_case.get())
        use_regex = bool(getattr(self, "var_regex", None) and self.var_regex.get())
        ignore_ws = bool(getattr(self, "var_ignore_ws", None) and self.var_ignore_ws.get()) if getattr(self, "var_ignore_ws", None) is not None else False

        try:
            opts = SearchOptions(
                query=find_text,
                match_case=match_case,
                use_regex=use_regex,
                ignore_whitespace=ignore_ws,
            )
            search_engine = getattr(self, "search_engine", None)
            compile_fn = search_engine._compile_matcher if search_engine else ProjectSearchEngine._compile_matcher
            matcher = compile_fn(opts)
        except Exception as e:
            self.set_status(f"Invalid search pattern: {e}", is_error=True)
            messagebox.showerror("Search Error", f"Invalid search pattern:\n{e}")
            return

        self._flush_quick_edit_session()
        scope = self.scope_var.get()
        if scope == "current":
            if not self.current_file_path:
                messagebox.showinfo("Replace All", "No active file open.")
                return
            if vars(self).get("subtitle_session"):
                return self._subtitle_workspace.replace(matcher, replace_text, use_regex, ignore_ws, all_rows=True)
            if self.current_doc and self.current_doc.boxes:
                count = 0
                skipped_locked = 0
                cross_segment_skipped_count = 0
                unchanged_matches = 0
                replace_exc: Optional[Exception] = None
                self.undo_journal.begin_batch(
                    f"Replace All '{find_text}' in {self.current_file_path.name}",
                    file_path=self.current_file_path,
                )
                try:
                    for idx in range(len(self.current_doc.boxes)):
                        if idx >= len(self.current_doc.boxes):
                            break
                        box = self.current_doc.boxes[idx]
                        flat_matches = matcher(box.clean_text)
                        if not flat_matches:
                            continue
                        if self.is_box_locked(idx):
                            skipped_locked += 1
                            continue
                        old_sp = box.speaker
                        old_tx = box.clean_text
                        box_uid = _get_box_uid(box)
                        old_seg_texts = [game_to_xuat(s.text) for s in box.segs] if len(box.segs) > 1 else None
                        box_mod, _, skipped_cross = self._replace_box_preserving_segments(
                            self.current_doc,
                            idx,
                            matcher,
                            replace_text,
                            is_regex=use_regex,
                            ignore_ws=ignore_ws,
                        )
                        if skipped_cross:
                            cross_segment_skipped_count += 1
                            continue
                        if not box_mod:
                            unchanged_matches += 1
                            continue
                        updated_idx = _resolve_edited_box_index(self.current_doc.boxes, box_uid, idx)
                        if updated_idx is None:
                            raise ValueError(f"Box #{idx + 1} disappeared during replacement.")
                        updated_box = self.current_doc.boxes[updated_idx]
                        new_tx = updated_box.clean_text
                        new_seg_texts = [game_to_xuat(s.text) for s in updated_box.segs] if len(updated_box.segs) > 1 else None
                        if new_tx == old_tx and new_seg_texts == old_seg_texts:
                            unchanged_matches += 1
                            continue
                        try:
                            self.undo_journal.record(
                                BoxEditDelta(
                                    box_index=updated_idx,
                                    old_speaker=old_sp,
                                    new_speaker=old_sp,
                                    old_text=old_tx,
                                    new_text=new_tx,
                                    file_path=str(self.current_file_path),
                                    box_uid=box_uid,
                                    source="replace",
                                    old_seg_texts=old_seg_texts,
                                    new_seg_texts=new_seg_texts,
                                )
                            )
                        except Exception:
                            try:
                                self.current_doc.inject_box(updated_idx, None, old_tx, seg_texts=old_seg_texts)
                            except Exception as rb_exc:
                                if getattr(self, "logger", None):
                                    self.logger.exception(f"Rollback failed for box {idx}:", rb_exc)
                            raise
                        count += 1
                        self._modified_boxes.add(updated_idx)
                        self._track_modified_box_uid(updated_idx)
                        if box_uid is not None and box_uid != 0:
                            if not hasattr(self, "_modified_box_uids"):
                                self._modified_box_uids = set()
                            self._modified_box_uids.add(box_uid)
                except Exception as exc:
                    replace_exc = exc
                finally:
                    self.undo_journal.end_batch()
                if count > 0:
                    self._mark_document_dirty(self.current_file_path)
                    self._dirty_state_changed()
                    self._update_views()
                if replace_exc is not None:
                    err_msg = f"Replace All error after {count} replacement(s): {replace_exc}"
                    if getattr(self, "logger", None):
                        self.logger.exception("Replace All error:", replace_exc)
                    self.set_status(err_msg, is_error=True)
                    messagebox.showerror("Replace All Error", err_msg)
                    return
                if count > 0:
                    msg = f"Replaced in {count} box(es) in {self.current_file_path.name}"
                    if skipped_locked > 0:
                        msg += f" ({skipped_locked} locked box(es) preserved)"
                    if cross_segment_skipped_count > 0:
                        msg += f" ({cross_segment_skipped_count} cross-segment match(es) skipped)"
                    self.set_status(msg)
                    self.show_toast(f"✓ {msg}")
                    if getattr(self, "logger", None):
                        self.logger.info("Search", f"Replaced all '{find_text}' -> '{replace_text}' in {count} boxes of {self.current_file_path.name}")
                elif skipped_locked > 0 and cross_segment_skipped_count > 0:
                    self.set_status(f"All matching boxes: {skipped_locked} locked, {cross_segment_skipped_count} cross-segment skipped.")
                    messagebox.showinfo(
                        "Replace All",
                        f"Matches were found, but {skipped_locked} box(es) are locked and {cross_segment_skipped_count} match(es) span across segment boundaries.",
                    )
                elif skipped_locked > 0:
                    self.set_status(f"All matching boxes ({skipped_locked}) are locked.")
                    messagebox.showinfo("Replace All", f"Matches were found in {skipped_locked} box(es), but they are all protected by Translation Lock.")
                elif cross_segment_skipped_count > 0:
                    self.set_status(f"{cross_segment_skipped_count} cross-segment match(es) skipped to preserve pause boundaries.")
                    messagebox.showinfo(
                        "Replace All",
                        f"{cross_segment_skipped_count} match(es) span across segment boundaries and were skipped to preserve pause boundaries.",
                    )
                elif unchanged_matches > 0:
                    self.set_status(f"No changes needed — {unchanged_matches} match(es) already equal replacement.")
                    messagebox.showinfo(
                        "Replace All",
                        f"'{find_text}' found in {unchanged_matches} box(es), but no changes needed (text already matches replacement).",
                    )
                else:
                    messagebox.showinfo("Replace All", f"'{find_text}' not found in current file.")
            elif not self.current_doc and self.current_file_path:
                cur_tx = self._plain_text_content
                matches = matcher(cur_tx)
                if matches:
                    occurrences = len(matches)
                    new_tx, _ = self._apply_compiled_replacement(
                        cur_tx, matcher, replace_text, is_regex=use_regex, ignore_ws=ignore_ws, count=0
                    )
                    self.undo_journal.record(
                        PlainTextDelta(
                            file_path=str(self.current_file_path),
                            old_content=cur_tx,
                            new_content=new_tx,
                        ),
                        label=f"Replace All in {self.current_file_path.name}"
                    )
                    self._plain_text_content = new_tx
                    matched_k = self._find_open_doc_key(self.current_file_path)
                    if matched_k and matched_k in self.open_documents:
                        self.open_documents[matched_k]["plain_text"] = new_tx
                    self._mark_document_dirty(self.current_file_path)
                    self._dirty_state_changed()
                    self._update_views()
                    self.lbl_status.config(text=f"Replaced {occurrences} occurrence(s) in {self.current_file_path.name}")
                else:
                    messagebox.showinfo("Replace All", f"'{find_text}' not found in current file.")
        else:
            # Multi-file Replace All (MAP-010 / MAP-011 / DEC-21)
            self._save_active_document_state()
            target_roots: List[Path] = []
            if scope == "folder":
                fp = self.folder_path_var.get().strip() or (str(self.selected_search_folder) if self.selected_search_folder else "")
                if fp and Path(fp).exists():
                    target_roots = [Path(fp)]
                else:
                    messagebox.showerror("Replace All", "Please select a valid folder for Folder scope.")
                    return
            else:
                active_proj = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
                resolved_roots = self._resolve_project_search_roots(active_proj) if active_proj else []
                target_roots = list(resolved_roots)
                target_roots.extend(root for root in self.xuat_search_roots if root not in target_roots)

            inc_bdl = bool(getattr(self, "var_inc_bundles", None) and self.var_inc_bundles.get())
            inc_txt = bool(getattr(self, "var_inc_text", None) and self.var_inc_text.get()) if getattr(self, "var_inc_text", None) is not None else True

            seen_paths: Set[str] = set()
            candidate_files: List[Path] = []
            for root in target_roots:
                root_p = Path(root).resolve()
                if root_p.is_file():
                    norm_fp = os.path.normcase(os.path.abspath(str(root_p)))
                    if norm_fp not in seen_paths:
                        seen_paths.add(norm_fp)
                        candidate_files.append(root_p)
                elif root_p.is_dir():
                    if inc_bdl:
                        for pat in ("*.unity3d", "*.asset"):
                            for f in root_p.rglob(pat):
                                fp = f.resolve()
                                norm_fp = os.path.normcase(os.path.abspath(str(fp)))
                                if norm_fp not in seen_paths and fp.is_file():
                                    seen_paths.add(norm_fp)
                                    candidate_files.append(fp)
                    if inc_txt:
                        for f in root_p.rglob("*.txt"):
                            fp = f.resolve()
                            if _is_excluded_xuat_file(fp):
                                continue
                            norm_fp = os.path.normcase(os.path.abspath(str(fp)))
                            if norm_fp not in seen_paths and fp.is_file():
                                seen_paths.add(norm_fp)
                                candidate_files.append(fp)

            active_k = self._find_open_doc_key(self.current_file_path) if self.current_file_path else None
            matching_files: Dict[Path, int] = {}
            total_matches = 0
            scan_errors: List[Tuple[str, str]] = []
            skipped_unsupported_lipsync = 0
            skipped_movies = 0

            for cf in candidate_files:
                try:
                    if cf.suffix.lower() in (".unity3d", ".asset"):
                        bundle_env = None
                        try:
                            try:
                                b_doc, bundle_env, _, _, _bkind = self._load_supported_bundle(cf)
                            except UnsupportedLipSyncBundleError:
                                skipped_unsupported_lipsync += 1
                                continue
                            except MonoBehaviourNotFoundError:
                                continue
                            if _bkind == "movie_subtitle":
                                skipped_movies += 1
                                continue
                            open_k = self._find_open_doc_key(cf)
                            locked_uids: Set[int] = set()
                            if open_k and open_k in self.open_documents:
                                entry = self.open_documents[open_k]
                                old_doc = entry.get("doc")
                                old_locked_uids = set(entry.get("locked_box_uids", set()) or ())
                                is_entry_dirty = bool(entry.get("dirty", False)) or (
                                    open_k == active_k and bool(getattr(self, "is_dirty", False))
                                )
                                if old_doc is not None and old_locked_uids:
                                    if not is_entry_dirty:
                                        ok, target_locked_uids, _, _, err_reason = self._snapshot_and_remap_doc_metadata(
                                            old_doc, entry, b_doc
                                        )
                                        if not ok:
                                            scan_errors.append((str(cf), f"Locked box verification failed: {err_reason}"))
                                            if getattr(self, "logger", None):
                                                self.logger.warning(
                                                    "Search",
                                                    f"Skipped '{cf}' during Replace All scan: {err_reason}",
                                                )
                                            continue
                                        locked_uids = target_locked_uids
                                    else:
                                        old_boxes = getattr(old_doc, "boxes", None) or []
                                        disk_boxes = getattr(b_doc, "boxes", None) or []
                                        if len(old_boxes) == len(disk_boxes):
                                            for i, ob in enumerate(old_boxes):
                                                ouid = _get_box_uid(ob)
                                                if ouid in old_locked_uids and (
                                                    self._box_structural_signature(disk_boxes[i])
                                                    == self._box_structural_signature(ob)
                                                ):
                                                    duid = _get_box_uid(disk_boxes[i])
                                                    if duid is not None:
                                                        locked_uids.add(duid)
                            elif open_k is not None and open_k == active_k:
                                locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())

                            c = 0
                            for box in b_doc.boxes:
                                b_uid = _get_box_uid(box)
                                if b_uid is not None and b_uid in locked_uids:
                                    continue
                                c += len(matcher(box.clean_text))
                            if c > 0:
                                matching_files[cf] = c
                                total_matches += c
                        finally:
                            if bundle_env is not None:
                                dispose_unity_env(bundle_env)
                    else:
                        decoded = read_text_file_strictly(cf)
                        c = len(matcher(decoded.text))
                        if c > 0:
                            matching_files[cf] = c
                            total_matches += c
                except Exception as scan_ex:
                    scan_errors.append((str(cf), str(scan_ex)))
                    if getattr(self, "logger", None):
                        self.logger.warning("Search", f"Failed scanning '{cf}' during Replace All: {scan_ex}")

            movie_note = (f"\n\nSkipped {skipped_movies} movie bundle(s). Use Current File to replace cues."
                          if skipped_movies else "")
            if skipped_unsupported_lipsync and getattr(self, "logger", None):
                self.logger.info(
                    "Search",
                    f"Replace All skipped {skipped_unsupported_lipsync} dummy/empty LipSyncOthers bundle(s).",
                )

            if not matching_files:
                no_match_msg = f"No matches for '{find_text}' found across {len(candidate_files)} files."
                no_match_msg += movie_note
                if skipped_unsupported_lipsync:
                    no_match_msg += f"\n\nSkipped {skipped_unsupported_lipsync} dummy/empty LipSyncOthers bundle(s)."
                if scan_errors:
                    err_lines = "\n".join(f"  • {Path(p).name}: {err}" for p, err in scan_errors[:5])
                    if len(scan_errors) > 5:
                        err_lines += f"\n  ... and {len(scan_errors) - 5} more (see log)"
                    no_match_msg += f"\n\nSkipped/unreadable file(s) ({len(scan_errors)}):\n{err_lines}"
                    self.lbl_status.config(
                        text=f"Replace All: 0 matches ({len(scan_errors)} file(s) skipped/failed)."
                    )
                messagebox.showinfo("Replace All", no_match_msg)
                return

            # Refuse/prompt before overwriting dirty open documents (BUG-24)
            dirty_open: List[Path] = []
            for fp in matching_files:
                open_k = self._find_open_doc_key(fp)
                if open_k and open_k in self.open_documents:
                    is_active_dirty = (open_k == active_k and getattr(self, "is_dirty", False))
                    if self.open_documents[open_k].get("dirty", False) or is_active_dirty:
                        dirty_open.append(open_k)

            if dirty_open:
                dirty_list = "\n".join(f"  • {p.name} ({p})" for p in dirty_open)
                ans = messagebox.askyesno(
                    "Unsaved Changes in Open Files",
                    f"The following {len(dirty_open)} open document(s) have unsaved changes that would be overwritten by Replace All:\n\n"
                    f"{dirty_list}\n\n"
                    f"Proceed and overwrite these unsaved changes?",
                    default=messagebox.NO,
                    icon=messagebox.WARNING,
                )
                if not ans:
                    self.lbl_status.config(text="Replace All cancelled: open documents have unsaved changes.")
                    return

            confirm_msg = (
                f"Replace All across multiple files:\n\n"
                f"Search query: '{find_text}'\n"
                f"Replacement:  '{replace_text}'\n\n"
                f"Found ~{total_matches} match(es) across {len(matching_files)} file(s)."
            )
            if scan_errors:
                err_lines = "\n".join(f"  • {Path(p).name}: {err}" for p, err in scan_errors[:5])
                if len(scan_errors) > 5:
                    err_lines += f"\n  ... and {len(scan_errors) - 5} more (see log)"
                confirm_msg += (
                    f"\n\nWarning: {len(scan_errors)} file(s) failed scan/verification and will be skipped:\n"
                    f"{err_lines}"
                )
            confirm_msg += movie_note + "\n\nProceed with replacement?"
            ans = messagebox.askyesno(
                "Confirm Multi-File Replace All",
                confirm_msg,
                default=messagebox.NO,
                icon=messagebox.WARNING
            )
            if not ans:
                return

            replaced_files_count = 0
            per_file_deltas: List[Any] = []
            replace_errors: List[Tuple[str, str]] = []
            refresh_errors: List[Tuple[str, str]] = []
            cross_segment_skipped_count = 0
            pre_replace_snapshots: Dict[Path, Dict[str, Any]] = {}
            dirty_open_set = set(dirty_open)

            for fpath in matching_files:
                try:
                    if fpath.suffix.lower() in (".unity3d", ".asset"):
                        bundle_env = None
                        try:
                            doc, bundle_env, obj, _, _bkind = self._load_supported_bundle(fpath)
                            rep_fp = self._extract_or_compute_bundle_fingerprint(doc, fpath)
                            open_k = self._find_open_doc_key(fpath)
                            locked_uids = set()
                            if open_k and open_k in self.open_documents:
                                entry = self.open_documents[open_k]
                                old_doc = entry.get("doc")
                                old_locked_uids = set(entry.get("locked_box_uids", set()) or ())
                                old_jp_by_uid = dict(entry.get("original_jp_by_uid", {}) or {})
                                old_modified_uids = set(entry.get("modified_box_uids", set()) or {})
                                was_dirty = open_k in dirty_open_set
                                if old_doc is not None:
                                    if old_locked_uids or not was_dirty:
                                        ok, mapped_locked_uids, _, _, err_reason = self._snapshot_and_remap_doc_metadata(
                                            old_doc, entry, doc, allow_unlocked_mismatch=was_dirty
                                        )
                                        if not ok:
                                            replace_errors.append((str(fpath), f"Aborted ({err_reason})"))
                                            if getattr(self, "logger", None):
                                                self.logger.warning(
                                                    "Search",
                                                    f"Aborted Replace All for '{fpath}': {err_reason}",
                                                )
                                            continue
                                        locked_uids = mapped_locked_uids
                                    pre_replace_snapshots[open_k] = {
                                        "doc": old_doc,
                                        "locked_box_uids": old_locked_uids,
                                        "original_jp_by_uid": old_jp_by_uid,
                                        "modified_box_uids": old_modified_uids,
                                        "was_dirty": was_dirty,
                                    }
                            elif open_k is not None and open_k == active_k:
                                locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())

                            modified = False
                            for idx, _box in enumerate(doc.boxes):
                                b_uid = _get_box_uid(_box)
                                if b_uid is not None and b_uid in locked_uids:
                                    continue
                                box_mod, _, skipped_cross = self._replace_box_preserving_segments(
                                    doc,
                                    idx,
                                    matcher,
                                    replace_text,
                                    is_regex=use_regex,
                                    ignore_ws=ignore_ws,
                                )
                                if skipped_cross:
                                    cross_segment_skipped_count += 1
                                if box_mod:
                                    modified = True

                            if modified:
                                if not self._guard_save_story_xu003(doc, fpath):
                                    raise ValueError("XU003 blocked bundle replacement.")
                                bak_dir = self._get_backup_dir()
                                orig_bak_path = make_collision_resistant_backup_path(fpath, bak_dir, tag="orig")
                                shutil.copy2(fpath, orig_bak_path)

                                self._save_bundle_for_doc(
                                    bundle_env,
                                    obj,
                                    doc,
                                    fpath,
                                    backup_dir=None,
                                    expected_source_sha256=(rep_fp.sha256 if rep_fp is not None else None),
                                )

                                try:
                                    mod_bak_path = make_collision_resistant_backup_path(fpath, bak_dir, tag="mod")
                                    shutil.copy2(fpath, mod_bak_path)
                                except Exception as backup_exc:
                                    try:
                                        self._restore_bundle_atomic(orig_bak_path, fpath)
                                    except Exception as restore_exc:
                                        # The write landed, but there is no valid redo image.
                                        replaced_files_count += 1
                                        if open_k in self.open_documents:
                                            self.open_documents[open_k]["stale_disk_diverged"] = True
                                        warning = (
                                            f"Disk updated without Undo. Modified backup failed ({backup_exc}) "
                                            f"and restore failed ({restore_exc}). Original backup: {orig_bak_path}"
                                        )
                                        replace_errors.append((str(fpath), warning))
                                        if getattr(self, "logger", None):
                                            self.logger.warning("Search", f"{fpath}: {warning}")
                                        continue
                                    raise RuntimeError(
                                        f"Modified backup failed, original restored: {backup_exc}"
                                    ) from backup_exc

                                if open_k and open_k in pre_replace_snapshots:
                                    pre_replace_snapshots[open_k]["expected_doc"] = doc

                                per_file_deltas.append((str(fpath), str(orig_bak_path), str(mod_bak_path), True))
                                replaced_files_count += 1
                        finally:
                            if bundle_env is not None:
                                dispose_unity_env(bundle_env)
                    else:
                        decoded = read_text_file_strictly(fpath)
                        old_txt = decoded.text
                        if matcher(old_txt):
                            new_txt, _ = self._apply_compiled_replacement(
                                old_txt, matcher, replace_text, is_regex=use_regex, ignore_ws=ignore_ws, count=0
                            )
                            if not self._guard_save_plain_text_xu003(new_txt, fpath):
                                raise ValueError("XU003 blocked text replacement.")
                            bak_dir = self._get_backup_dir()
                            bak_path = make_collision_resistant_backup_path(fpath, bak_dir, tag="bak")
                            shutil.copy2(fpath, bak_path)
                            if decoded.has_bom or (decoded.newline and decoded.newline != "\n"):
                                write_atomic_utf8(
                                    fpath,
                                    new_txt,
                                    encoding=decoded.encoding,
                                    has_bom=decoded.has_bom,
                                    newline=decoded.newline,
                                )
                            else:
                                write_atomic_utf8(fpath, new_txt, encoding=decoded.encoding)
                            per_file_deltas.append((str(fpath), old_txt, new_txt))
                            replaced_files_count += 1
                except Exception as ex:
                    replace_errors.append((str(fpath), str(ex)))
                    if getattr(self, "logger", None):
                        self.logger.error("Search", f"Failed replacing in {fpath}: {ex}")

            # Refresh ALL affected open document caches (including inactive tabs) & do NOT mark disk-saved files dirty
            for item in per_file_deltas:
                fpath_str = item[0]
                fp = Path(fpath_str).resolve()
                open_k = self._find_open_doc_key(fp)
                if open_k and open_k in self.open_documents:
                    entry = self.open_documents[open_k]
                    is_bdl = len(item) >= 4 and bool(item[3])
                    if is_bdl:
                        try:
                            b_doc, b_env, b_obj, _, _bkind = self._load_supported_bundle(fp)
                            new_fp = self._extract_or_compute_bundle_fingerprint(b_doc, fp)
                            snap = pre_replace_snapshots.get(open_k)
                            old_doc = snap["doc"] if snap else entry.get("doc")
                            old_env = entry.get("env")
                            old_jp_map = snap["original_jp_by_uid"] if snap else entry.get("original_jp_by_uid", {})
                            old_uids_set: Set[int] = set()
                            if isinstance(old_jp_map, dict):
                                for u in old_jp_map.keys():
                                    if u is not None:
                                        old_uids_set.add(u)
                            if old_doc is not None and getattr(old_doc, "boxes", None):
                                for ob in old_doc.boxes:
                                    ou = _get_box_uid(ob)
                                    if ou is not None:
                                        old_uids_set.add(ou)
                            old_uids = list(old_uids_set)

                            expected_doc = snap.get("expected_doc") if snap else None
                            was_dirty = bool(snap.get("was_dirty")) if snap else False
                            if snap is not None and old_doc is not None:
                                remap_ok, new_locked_uids, new_jp_by_uid, new_mod_uids, remap_err = (
                                    self._snapshot_and_remap_doc_metadata(
                                        old_doc,
                                        snap,
                                        b_doc,
                                        expected_doc=expected_doc,
                                        allow_unlocked_mismatch=was_dirty,
                                    )
                                )
                                if not remap_ok:
                                    raise RuntimeError(f"Post-replace reload verification failed: {remap_err}")
                            else:
                                new_locked_uids = set(entry.get("locked_box_uids", set()) or ())
                                new_jp_by_uid = {
                                    _get_box_uid(b): b.clean_text
                                    for b in (getattr(b_doc, "boxes", None) or [])
                                    if _get_box_uid(b) is not None
                                }
                                new_mod_uids = set()

                            has_prune = hasattr(self, "_prune_document_caches")
                            if has_prune:
                                self._prune_document_caches(open_k, old_doc, extra_uids=old_uids)
                            if old_env is not None and old_env is not b_env:
                                dispose_unity_env(old_env)

                            sync_mgr = getattr(self, "sync_manager", None)
                            if sync_mgr is not None:
                                if not has_prune and hasattr(sync_mgr, "unregister_jp_keys") and old_uids:
                                    sync_mgr.unregister_jp_keys(old_uids)
                                if hasattr(sync_mgr, "register_jp_keys"):
                                    sync_mgr.register_jp_keys(new_jp_by_uid)
                                elif hasattr(sync_mgr, "register_jp_key"):
                                    for b_uid, jp_txt in new_jp_by_uid.items():
                                        sync_mgr.register_jp_key(b_uid, jp_txt)

                            entry["doc"] = b_doc
                            entry["env"] = b_env
                            entry["obj"] = b_obj
                            entry["dirty"] = False
                            entry["stale_disk_diverged"] = False
                            entry["source_fingerprint"] = new_fp
                            entry["boxes_count"] = len(b_doc.boxes)
                            entry["locked_box_uids"] = set(new_locked_uids)
                            entry["original_jp_by_uid"] = dict(new_jp_by_uid)
                            entry["modified_box_uids"] = set(new_mod_uids)
                            if b_doc.boxes:
                                entry["current_box_idx"] = max(0, min(int(entry.get("current_box_idx", 0)), len(b_doc.boxes) - 1))
                            else:
                                entry["current_box_idx"] = 0
                                entry["is_box0_active"] = False
                            self._record_saved_checkpoint(open_k, b_doc)
                            if open_k == active_k:
                                self.current_doc = b_doc
                                self.current_unity_env = b_env
                                self.current_text_obj = b_obj
                                self.is_dirty = False
                                self._locked_box_uids = set(new_locked_uids)
                                self._original_jp_by_uid = dict(new_jp_by_uid)
                                self._modified_box_uids = set(new_mod_uids)
                                self.current_box_idx = entry["current_box_idx"]
                                self.is_box0_active = bool(entry.get("is_box0_active", False) and b_doc.has_metadata())
                                if hasattr(self, "_resync_box_indices_from_uids"):
                                    self._resync_box_indices_from_uids()
                        except Exception as ex_refresh:
                            entry["stale_disk_diverged"] = True
                            refresh_errors.append(
                                (str(fp), f"Cache refresh failed (stale_disk_diverged): {ex_refresh}")
                            )
                            if getattr(self, "logger", None):
                                self.logger.error("Search", f"Failed refreshing bundle cache for {fp}: {ex_refresh}")
                    else:
                        new_txt = item[2]
                        refreshed, _is_active = self._sync_open_text_after_disk_restore(
                            open_k, fp, new_txt, active_k
                        )
                        if not refreshed:
                            refresh_errors.append(
                                (str(fp), "Text cache refresh failed (stale_disk_diverged).")
                            )

            if per_file_deltas:
                self.undo_journal.record(
                    BulkFileDelta(
                        description=f"Replace '{find_text}' -> '{replace_text}' in {len(per_file_deltas)} files",
                        per_file=per_file_deltas,
                    )
                )

            if active_k and any(Path(it[0]).resolve() == active_k for it in per_file_deltas):
                self._update_views()
                self._dirty_state_changed()

            all_issues = scan_errors + replace_errors + refresh_errors
            status_msg = f"Bulk Replace Complete: Updated {replaced_files_count} file(s)."
            summary_msg = f"Successfully replaced '{find_text}' across {replaced_files_count} file(s)."
            if cross_segment_skipped_count > 0:
                status_msg += f" ({cross_segment_skipped_count} cross-segment skipped)"
                summary_msg += (
                    f"\n\nSkipped {cross_segment_skipped_count} cross-segment match(es) "
                    f"to preserve pause boundaries."
                )
            summary_msg += movie_note
            if skipped_movies:
                status_msg += f" ({skipped_movies} movies skipped)"
            if skipped_unsupported_lipsync > 0:
                status_msg += f" ({skipped_unsupported_lipsync} dummy/empty LipSyncOthers skipped)"
                summary_msg += (
                    f"\n\nSkipped {skipped_unsupported_lipsync} dummy/empty LipSyncOthers bundle(s)."
                )
            if all_issues:
                issue_lines = "\n".join(f"  • {Path(p).name}: {err}" for p, err in all_issues[:8])
                if len(all_issues) > 8:
                    issue_lines += f"\n  ... and {len(all_issues) - 8} more (see log)"
                status_msg += f" | {len(all_issues)} warning(s)/error(s)"
                summary_msg += f"\n\nWarnings / Errors ({len(all_issues)}):\n{issue_lines}"

            self.lbl_status.config(text=status_msg)
            if getattr(self, "logger", None):
                self.logger.info(
                    "Search",
                    f"Bulk replaced '{find_text}' -> '{replace_text}' in {replaced_files_count} file(s) "
                    f"(issues={len(all_issues)}, cross_seg_skipped={cross_segment_skipped_count})",
                )
            messagebox.showinfo("Replace All Complete", summary_msg)

    # -------------------------------------------------------------------------
    # Undo / Redo Actions (#3A)
    # -------------------------------------------------------------------------
    def _restore_failed_undo_op(self, cur_fp: Optional[str], op: Any, was_undo: bool) -> None:
        """Restore undo_journal stack & revision if applying an operation fails or aborts (MAP-013/032)."""
        journal = getattr(self, "undo_journal", None)
        if journal is None or not hasattr(journal, "_lock"):
            return
        with journal._lock:
            state = journal._get_state(cur_fp)
            if was_undo:
                if state.redo_stack and state.redo_stack[-1] is op:
                    state.redo_stack.pop()
                    state.undo_stack.append(op)
                    state.revision += 1
            else:
                if state.undo_stack and state.undo_stack[-1] is op:
                    state.undo_stack.pop()
                    state.redo_stack.append(op)
                    state.revision -= 1

    def _should_sync_clean_view_after_history(self) -> bool:
        """Return True only when Page View dialogue editor is active (not Box 0, All Script, or Preview)."""
        if getattr(self, "is_box0_active", False):
            return False
        var_cont = getattr(self, "var_continuous_view", None)
        if var_cont is not None and var_cont.get():
            return False
        var_prev = getattr(self, "var_preview_compiled", None)
        if var_prev is not None and var_prev.get():
            return False
        return True

    def _after_undo_redo_jump(self, prev_target: int) -> str:
        """Sync open-doc state, scroll/focus jumped editor, and return destination suffix when target changed."""
        new_target = -1 if getattr(self, "is_box0_active", False) else int(getattr(self, "current_box_idx", 0))
        cur_p = getattr(self, "current_file_path", None)
        open_docs = getattr(self, "open_documents", None)
        if cur_p and isinstance(open_docs, dict) and open_docs:
            open_k = self._find_open_doc_key(cur_p) if hasattr(self, "_find_open_doc_key") else Path(cur_p).resolve()
            if open_k and open_k in open_docs:
                open_docs[open_k]["current_box_idx"] = max(0, int(getattr(self, "current_box_idx", 0)))
                open_docs[open_k]["is_box0_active"] = bool(getattr(self, "is_box0_active", False))

        if new_target != prev_target:
            var_cont = getattr(self, "var_continuous_view", None)
            var_prev = getattr(self, "var_preview_compiled", None)
            if not (var_cont is not None and var_cont.get()):
                grab_fn = getattr(self, "grab_current", None)
                try:
                    cur_grab = grab_fn() if callable(grab_fn) else None
                except Exception:
                    cur_grab = None
                if cur_grab is None or cur_grab == self:
                    target_w = None
                    if getattr(self, "is_box0_active", False):
                        target_w = getattr(self, "txt_box0_summary", None)
                    elif not (var_prev is not None and var_prev.get()):
                        target_w = getattr(self, "txt_dialogue", None)
                    if target_w is not None:
                        try:
                            if target_w.winfo_exists():
                                target_w.see("1.0")
                                if str(target_w.cget("state")) != "disabled":
                                    target_w.focus_set()
                        except Exception:
                            pass
            return " (Meta)" if new_target < 0 else f" (Box #{new_target + 1})"
        return ""

    def on_undo(self) -> None:
        """Undo the most recent operation, restoring atomicity on partial batch failure."""
        if vars(self).get("_raw_edit_mode"):
            with self.undo_journal._lock:
                stack = self.undo_journal._get_state(self.current_file_path).undo_stack
                if stack and any(getattr(d, "is_native_adv", False) for d in stack[-1].deltas):
                    self.lbl_status.config(text="Finish Raw editing before replaying a native command.")
                    return
        if vars(self).get("subtitle_session"):
            if not self._flush_active_widget():
                return
        else:
            self._flush_quick_edit_session()
            self._commit_widget_edit()
        cur_fp = str(self.current_file_path) if self.current_file_path else None
        prev_target = -1 if getattr(self, "is_box0_active", False) else int(getattr(self, "current_box_idx", 0))

        with self.undo_journal._lock:
            state = self.undo_journal._get_state(cur_fp)
            next_op = state.undo_stack[-1] if state.undo_stack else None

        if next_op and not self._confirm_closed_files_for_op(next_op, is_undo=True):
            self.lbl_status.config(text="Undo cancelled.")
            return

        op = self.undo_journal.pop_undo(cur_fp)
        if not op:
            self.lbl_status.config(text="Nothing to undo.")
            return

        applied_deltas: List[Any] = []
        failure_reason: Optional[str] = None
        failure_exc: Optional[Exception] = None
        for delta in reversed(op.deltas):
            try:
                if self._apply_delta(delta, reverse=True, refresh_ui=False) is False:
                    failure_reason = "a delta could not be applied"
                    break
            except Exception as exc:
                failure_reason = "a delta raised an exception"
                failure_exc = exc
                break
            applied_deltas.append(delta)

        if failure_reason is not None:
            rollback_ok = True
            rollback_error: Optional[Exception] = None
            if not applied_deltas:
                self._restore_failed_undo_op(cur_fp, op, was_undo=True)
            else:
                for applied_delta in reversed(applied_deltas):
                    try:
                        if self._apply_delta(applied_delta, reverse=False, refresh_ui=False) is False:
                            rollback_ok = False
                            break
                    except Exception as exc:
                        rollback_ok = False
                        rollback_error = exc
                        break
                if rollback_ok:
                    self._restore_failed_undo_op(cur_fp, op, was_undo=True)

            self._update_views()
            if self._should_sync_clean_view_after_history():
                self._sync_clean_view_to_current_box()
            self._dirty_state_changed()
            self._sync_edit_menu_states()
            if rollback_ok:
                detail = f"Undo aborted; the batch was rolled back and restored: {failure_reason}."
                if failure_exc is not None:
                    detail += f" {failure_exc}"
            else:
                detail = "Undo aborted; rollback failed. The operation was not restored to the Undo stack; reload or verify the document before retrying history operations."
                if rollback_error is not None:
                    detail += f" {rollback_error}"
            msg = f"{detail} ({op.label})"
            if hasattr(self, "set_status"):
                self.set_status(msg, is_error=True)
            elif getattr(self, "lbl_status", None) is not None:
                self.lbl_status.config(text=msg)
            if getattr(self, "logger", None):
                self.logger.warning("Edit", msg)
            return

        if len(op.deltas) == 1 and getattr(op.deltas[0], "is_native_adv", False):
            if op.deltas[0].native_adv_override is None:
                self._evaluate_checkpoints_for_op(op)
            self._refresh_native_adv()
            dest_suffix = ""
        else:
            self._update_views()
            if self._should_sync_clean_view_after_history():
                self._sync_clean_view_to_current_box()
            dest_suffix = self._after_undo_redo_jump(prev_target)
            self._evaluate_checkpoints_for_op(op)
            self._dirty_state_changed()
            if vars(self).get("adv_inspector"):
                self.adv_inspector.cancel_edit()
                self._update_char_overflow_indicator()
        self._sync_edit_menu_states()
        self.lbl_status.config(text=f"Undid: {op.label}{dest_suffix}")
        self.logger.info("Edit", f"Undid operation: {op.label}{dest_suffix}")

    def on_redo(self) -> None:
        """Redo the most recent operation, restoring atomicity on partial batch failure."""
        if vars(self).get("_raw_edit_mode"):
            with self.undo_journal._lock:
                stack = self.undo_journal._get_state(self.current_file_path).redo_stack
                if stack and any(getattr(d, "is_native_adv", False) for d in stack[-1].deltas):
                    self.lbl_status.config(text="Finish Raw editing before replaying a native command.")
                    return
        if vars(self).get("subtitle_session"):
            if not self._flush_active_widget():
                return
        else:
            self._flush_quick_edit_session()
            self._commit_widget_edit()
        cur_fp = str(self.current_file_path) if self.current_file_path else None
        prev_target = -1 if getattr(self, "is_box0_active", False) else int(getattr(self, "current_box_idx", 0))

        with self.undo_journal._lock:
            state = self.undo_journal._get_state(cur_fp)
            next_op = state.redo_stack[-1] if state.redo_stack else None

        if next_op and not self._confirm_closed_files_for_op(next_op, is_undo=False):
            self.lbl_status.config(text="Redo cancelled.")
            return

        op = self.undo_journal.pop_redo(cur_fp)
        if not op:
            self.lbl_status.config(text="Nothing to redo.")
            return

        applied_deltas: List[Any] = []
        failure_reason: Optional[str] = None
        failure_exc: Optional[Exception] = None
        for delta in op.deltas:
            try:
                if self._apply_delta(delta, reverse=False, refresh_ui=False) is False:
                    failure_reason = "a delta could not be applied"
                    break
            except Exception as exc:
                failure_reason = "a delta raised an exception"
                failure_exc = exc
                break
            applied_deltas.append(delta)

        if failure_reason is not None:
            rollback_ok = True
            rollback_error: Optional[Exception] = None
            if not applied_deltas:
                self._restore_failed_undo_op(cur_fp, op, was_undo=False)
            else:
                for applied_delta in reversed(applied_deltas):
                    try:
                        if self._apply_delta(applied_delta, reverse=True, refresh_ui=False) is False:
                            rollback_ok = False
                            break
                    except Exception as exc:
                        rollback_ok = False
                        rollback_error = exc
                        break
                if rollback_ok:
                    self._restore_failed_undo_op(cur_fp, op, was_undo=False)

            self._update_views()
            if self._should_sync_clean_view_after_history():
                self._sync_clean_view_to_current_box()
            self._dirty_state_changed()
            self._sync_edit_menu_states()
            if rollback_ok:
                detail = f"Redo aborted; the batch was rolled back and restored: {failure_reason}."
                if failure_exc is not None:
                    detail += f" {failure_exc}"
            else:
                detail = "Redo aborted; rollback failed. The operation was not restored to the Redo stack; reload or verify the document before retrying history operations."
                if rollback_error is not None:
                    detail += f" {rollback_error}"
            msg = f"{detail} ({op.label})"
            if hasattr(self, "set_status"):
                self.set_status(msg, is_error=True)
            elif getattr(self, "lbl_status", None) is not None:
                self.lbl_status.config(text=msg)
            if getattr(self, "logger", None):
                self.logger.warning("Edit", msg)
            return

        if len(op.deltas) == 1 and getattr(op.deltas[0], "is_native_adv", False):
            if op.deltas[0].native_adv_override is None:
                self._evaluate_checkpoints_for_op(op)
            self._refresh_native_adv()
            dest_suffix = ""
        else:
            self._update_views()
            if self._should_sync_clean_view_after_history():
                self._sync_clean_view_to_current_box()
            dest_suffix = self._after_undo_redo_jump(prev_target)
            self._evaluate_checkpoints_for_op(op)
            self._dirty_state_changed()
            if vars(self).get("adv_inspector"):
                self.adv_inspector.cancel_edit()
                self._update_char_overflow_indicator()
        self._sync_edit_menu_states()
        self.lbl_status.config(text=f"Redid: {op.label}{dest_suffix}")
        self.logger.info("Edit", f"Redid operation: {op.label}{dest_suffix}")

    @staticmethod
    def _restore_bundle_atomic(src_bak_path: Union[str, Path], dst_path: Path) -> None:
        """Atomically restore a binary bundle file from a backup snapshot (S9b)."""
        src_p = Path(src_bak_path)
        if not src_p.is_file():
            raise FileNotFoundError(f"Bundle backup file not found: {src_p}")
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dst_path.with_name(f"{dst_path.name}.{os.getpid()}_{time.time_ns()}.tmp")
        shutil.copy2(src_p, tmp_path)
        retries = 5
        for attempt in range(retries):
            try:
                os.replace(tmp_path, dst_path)
                break
            except PermissionError:
                if attempt == retries - 1:
                    if tmp_path.exists():
                        try:
                            tmp_path.unlink()
                        except Exception:
                            pass
                    raise
                time.sleep(0.05 * (attempt + 1))
            except Exception:
                if tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except Exception:
                        pass
                raise

    def _ensure_delta_target_active(self, target_file: Optional[Path]) -> bool:
        """Ensure target_file is canonically active before applying a delta (MAP-014/032)."""
        if not target_file:
            return True
        target_norm = self._norm_meta_path_key(target_file)
        cur_path = getattr(self, "current_file_path", None)
        cur_norm = self._norm_meta_path_key(cur_path) if cur_path else ""
        if target_norm == cur_norm:
            return True
        opened = self.open_file(target_file)
        new_cur = getattr(self, "current_file_path", None)
        new_norm = self._norm_meta_path_key(new_cur) if new_cur else ""
        if opened is False or new_norm != target_norm:
            msg = f"Undo/Redo aborted: could not activate '{target_file.name}'"
            if getattr(self, "logger", None):
                self.logger.warning("Undo", f"{msg} (opened={opened!r}, active={new_cur!r})")
            if hasattr(self, "set_status"):
                self.set_status(msg, is_error=True)
            return False
        return True

    def _sync_open_bundle_after_disk_restore(
        self, open_k: Path, fp: Path, active_k: Optional[Path]
    ) -> Tuple[bool, bool]:
        """Reload open bundle entry after disk restore; set stale_disk_diverged on failure (MAP-012/013, DEC-21)."""
        entry = self.open_documents[open_k]
        try:
            b_doc, b_env, b_obj, _, _bkind = self._load_supported_bundle(fp)
            new_fp = self._extract_or_compute_bundle_fingerprint(b_doc, fp)
            old_doc = entry.get("doc")
            old_env = entry.get("env")
            old_jp_map = entry.get("original_jp_by_uid", {})
            old_jp_uids = old_jp_map.keys() if isinstance(old_jp_map, dict) else ()
            old_locked = set(entry.get("locked_box_uids", set()) or ())
            if old_doc is not None and hasattr(self, "_snapshot_and_remap_doc_metadata"):
                old_boxes = getattr(old_doc, "boxes", None) or []
                new_boxes = getattr(b_doc, "boxes", None) or []
                allow_mismatch = (not old_locked) and (len(old_boxes) != len(new_boxes))
                remap_ok, new_locked_uids, new_jp_by_uid, _, remap_err = self._snapshot_and_remap_doc_metadata(
                    old_doc,
                    entry,
                    b_doc,
                    expected_doc=b_doc,
                    allow_unlocked_mismatch=allow_mismatch,
                )
                if not remap_ok:
                    raise RuntimeError(f"Metadata remap verification failed: {remap_err}")
            else:
                new_locked_uids = set(old_locked)
                new_jp_by_uid = (
                    {_get_box_uid(b): b.clean_text for b in b_doc.boxes if _get_box_uid(b) is not None}
                    if b_doc and b_doc.boxes
                    else {}
                )
            if hasattr(self, "_prune_document_caches"):
                self._prune_document_caches(open_k, old_doc, extra_uids=old_jp_uids)
            if old_env is not None and old_env is not b_env:
                dispose_unity_env(old_env)
            if hasattr(self, "sync_manager") and self.sync_manager is not None:
                for b_uid, jp_txt in new_jp_by_uid.items():
                    self.sync_manager.register_jp_key(b_uid, jp_txt)
            entry["doc"] = b_doc
            entry["env"] = b_env
            entry["obj"] = b_obj
            entry["dirty"] = False
            entry["stale_disk_diverged"] = False
            self._invalidate_glossary_lifetime(entry.get("glossary_lifetime_id"))
            entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
            entry["source_fingerprint"] = new_fp
            entry["boxes_count"] = len(b_doc.boxes)
            entry["locked_box_uids"] = set(new_locked_uids)
            entry["original_jp_by_uid"] = dict(new_jp_by_uid)
            entry["modified_box_uids"] = set()
            if b_doc.boxes:
                entry["current_box_idx"] = max(0, min(int(entry.get("current_box_idx", 0)), len(b_doc.boxes) - 1))
            else:
                entry["current_box_idx"] = 0
                entry["is_box0_active"] = False
            self._record_saved_checkpoint(open_k, b_doc)
            is_active = active_k is not None and self._norm_meta_path_key(open_k) == self._norm_meta_path_key(active_k)
            if is_active:
                self._active_doc_lifetime_id = str(entry.get("glossary_lifetime_id") or "")
                self.current_doc = b_doc
                self.current_unity_env = b_env
                self.current_text_obj = b_obj
                self.is_bundle_file = True
                self._plain_text_content = ""
                self.is_dirty = False
                self._locked_box_uids = set(new_locked_uids)
                self._original_jp_by_uid = dict(new_jp_by_uid)
                self._modified_box_uids = set()
                self._modified_boxes = set()
                self.current_box_idx = entry["current_box_idx"]
                self.is_box0_active = bool(entry.get("is_box0_active", False) and b_doc.has_metadata())
                if hasattr(self, "_resync_box_indices_from_uids"):
                    self._resync_box_indices_from_uids()
                return True, True
            return True, False
        except Exception as ex_load:
            entry["stale_disk_diverged"] = True
            entry["dirty"] = True
            is_active = active_k is not None and self._norm_meta_path_key(open_k) == self._norm_meta_path_key(active_k)
            if is_active:
                self.is_dirty = True
            if getattr(self, "logger", None):
                self.logger.error("File I/O", f"Failed reloading bundle cache for {fp}: {ex_load}")
            return False, is_active

    def _sync_open_text_after_disk_restore(
        self, open_k: Path, fp: Path, text_to_set: str, active_k: Optional[Path]
    ) -> Tuple[bool, bool]:
        """Reload open v2 or plain-text entry after disk restore; never fall back v2 to plain_text (MAP-012)."""
        entry = self.open_documents[open_k]
        is_active = active_k is not None and self._norm_meta_path_key(open_k) == self._norm_meta_path_key(active_k)
        if text_to_set.startswith("#!priconne-story") and entry.get("doc") is not None:
            try:
                v2_doc = StoryDocument.from_v2_text(text_to_set)
                old_doc = entry.get("doc")
                old_jp_map = entry.get("original_jp_by_uid", {})
                old_jp_uids = old_jp_map.keys() if isinstance(old_jp_map, dict) else ()
                old_locked = set(entry.get("locked_box_uids", set()) or ())
                if old_doc is not None and hasattr(self, "_snapshot_and_remap_doc_metadata"):
                    old_boxes = getattr(old_doc, "boxes", None) or []
                    new_boxes = getattr(v2_doc, "boxes", None) or []
                    allow_mismatch = (not old_locked) and (len(old_boxes) != len(new_boxes))
                    remap_ok, new_locked_uids, new_jp_by_uid, _, remap_err = self._snapshot_and_remap_doc_metadata(
                        old_doc,
                        entry,
                        v2_doc,
                        expected_doc=v2_doc,
                        allow_unlocked_mismatch=allow_mismatch,
                    )
                    if not remap_ok:
                        raise RuntimeError(f"v2 metadata remap verification failed: {remap_err}")
                else:
                    new_locked_uids = set(old_locked)
                    new_jp_by_uid = {
                        _get_box_uid(b): b.clean_text
                        for b in v2_doc.boxes
                        if _get_box_uid(b) is not None
                    }
                if hasattr(self, "_prune_document_caches"):
                    self._prune_document_caches(open_k, old_doc, extra_uids=old_jp_uids)
                if hasattr(self, "sync_manager") and self.sync_manager is not None:
                    for b_uid, jp_txt in new_jp_by_uid.items():
                        self.sync_manager.register_jp_key(b_uid, jp_txt)
                entry["doc"] = v2_doc
                entry["plain_text"] = ""
                entry["dirty"] = False
                entry["stale_disk_diverged"] = False
                self._invalidate_glossary_lifetime(entry.get("glossary_lifetime_id"))
                entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
                entry["boxes_count"] = len(v2_doc.boxes)
                entry["locked_box_uids"] = set(new_locked_uids)
                entry["original_jp_by_uid"] = dict(new_jp_by_uid)
                self._record_saved_checkpoint(open_k, v2_doc)
                if is_active:
                    self._active_doc_lifetime_id = str(entry.get("glossary_lifetime_id") or "")
                    self.current_doc = v2_doc
                    self._plain_text_content = ""
                    self.is_dirty = False
                    self._locked_box_uids = set(new_locked_uids)
                    self._original_jp_by_uid = dict(new_jp_by_uid)
                    if hasattr(self, "_resync_box_indices_from_uids"):
                        self._resync_box_indices_from_uids()
                    return True, True
                return True, False
            except Exception as ex_v2:
                entry["stale_disk_diverged"] = True
                entry["dirty"] = True
                if is_active:
                    self.is_dirty = True
                msg = f"Failed parsing v2 script cache for '{fp.name}': {ex_v2}"
                if getattr(self, "logger", None):
                    self.logger.error("File I/O", msg)
                if hasattr(self, "set_status"):
                    self.set_status(msg, is_error=True)
                return False, is_active
        entry["plain_text"] = text_to_set
        entry["dirty"] = False
        entry["stale_disk_diverged"] = False
        self._invalidate_glossary_lifetime(entry.get("glossary_lifetime_id"))
        entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
        self._record_saved_checkpoint(open_k, None, plain_text=text_to_set)
        if is_active:
            self._active_doc_lifetime_id = str(entry.get("glossary_lifetime_id") or "")
            self._plain_text_content = text_to_set
            self.is_dirty = False
            return True, True
        return True, False

    def _apply_delta(self, delta: Any, reverse: bool = False, refresh_ui: bool = True) -> bool:
        """Apply a recorded delta forwards or backwards, preserving cursor position."""
        if isinstance(delta, DocumentRecordsDelta) and delta.is_native_adv:
            if (not self.current_file_path or Path(self.current_file_path).resolve() != Path(delta.file_path).resolve()
                    or self.undo_journal._batch_depth or not adv_edits.valid_native_payload(delta)):
                return False
            doc = self.current_doc
            if delta.native_adv_override is not None:
                path = Path(delta.file_path).resolve()
                entry = self.open_documents.get(path)
                if (not entry or entry.get("doc") is not doc or entry.get("stale_disk_diverged")
                        or vars(self).get("_raw_edit_mode") or getattr(doc, "_adv_raw_replaced", False)
                        or self.undo_journal._get_key(path) != self.undo_journal._active_file
                        or not adv_edits.replay_local_override_matches(doc, delta, reverse)):
                    return False
                _commit_adv_change(self, delta, reverse=reverse)
                if refresh_ui:
                    self._refresh_native_adv()
                return True
            lifetime, target, argument = delta.native_adv
            if (getattr(doc, "_adv_lifetime", None) is not lifetime
                    or getattr(self, "_raw_edit_mode", False)):
                return False
            if not adv_edits.replay_matches(doc, delta, reverse):
                return False
            found = [r for r in doc.records if r.uid == target.source_uid]
            expected, replacement = (argument, target.args[0]) if reverse else (target.args[0], argument)
            if (len(found) != 1 or target.source_uid in doc.removed_records
                    or found[0].cmd_id != target.command or found[0].args != [expected]
                    or found[0].cmd_name != delta.old_records[target.row].cmd_name):
                return False
            entry = self.open_documents.get(Path(delta.file_path).resolve())
            if not entry or entry.get("doc") is not doc:
                return False
            old_dirty = self.is_dirty, entry.get("dirty", False)
            try:
                found[0].args[0] = replacement
                self._mark_document_dirty(delta.file_path)
            except Exception:
                found[0].args[0] = expected
                self.is_dirty, entry["dirty"] = old_dirty
                raise
            doc._adv_outstanding = True
            self._adv_projection = None
            if refresh_ui:
                self._refresh_native_adv()
            return True
        if isinstance(delta, (SubtitleEditDelta, SubtitleRowsDelta)):
            if not self._ensure_delta_target_active(Path(delta.file_path)):
                return False
            if not vars(self).get("subtitle_session") or not self.subtitle_session.replay(delta, reverse):
                return False
            self._mark_document_dirty(self.current_file_path)
            if refresh_ui:
                self._update_views()
            return True
        prev_caret = None
        try:
            target_w = self._get_active_text_widget()
            if target_w and target_w.winfo_exists():
                prev_caret = target_w.index(tk.INSERT)
        except Exception:
            pass

        if isinstance(delta, BoxEditDelta):
            target_sp = delta.old_speaker if reverse else delta.new_speaker
            target_tx = delta.old_text if reverse else delta.new_text
            target_segs = delta.old_seg_texts if reverse else delta.new_seg_texts
            target_file = Path(delta.file_path) if delta.file_path else None
            if not self._ensure_delta_target_active(target_file):
                return False
            if not self.current_doc:
                return False
            target_idx = delta.box_index
            if delta.box_uid is not None:
                found_idx = next(
                    (i for i, b in enumerate(self.current_doc.boxes) if b.segs and b.segs[0].record.uid == delta.box_uid),
                    None
                )
                if found_idx is not None:
                    target_idx = found_idx
            if not (0 <= target_idx < len(self.current_doc.boxes)):
                if getattr(self, "logger", None):
                    self.logger.warning("Undo", f"Undo/Redo skipped: box index {target_idx} out of range")
                return False
            target_box = self.current_doc.boxes[target_idx]
            modified_uid = delta.box_uid if delta.box_uid is not None else _get_box_uid(target_box)
            if target_segs is not None and len(target_segs) != len(target_box.segs):
                msg = (
                    f"Undo/Redo skipped for box #{target_idx + 1}: segment count mismatch "
                    f"(delta={len(target_segs)}, box={len(target_box.segs)})"
                )
                if getattr(self, "logger", None):
                    self.logger.warning("Undo", msg)
                if hasattr(self, "set_status"):
                    self.set_status(msg, is_error=True)
                return False
            injected = False
            try:
                with _document_edit_checkpoint(self):
                    self.current_doc.inject_box(target_idx, target_sp, target_tx, seg_texts=target_segs)
                    injected = True
                    self.is_box0_active = False
                    self.current_box_idx = target_idx
                    self._modified_boxes.add(target_idx)
                    self._track_modified_box_uid(target_idx)
                    if modified_uid is not None:
                        self._modified_box_uids.add(modified_uid)
                    self._mark_document_dirty(target_file or self.current_file_path)
                    if refresh_ui:
                        self._update_views()
            except ValueError as exc:
                if injected:
                    raise
                msg = f"Undo/Redo aborted for box #{target_idx + 1}: {exc}"
                if getattr(self, "logger", None):
                    self.logger.warning("Undo", msg)
                if hasattr(self, "set_status"):
                    self.set_status(msg, is_error=True)
                return False
        elif isinstance(delta, MetadataDelta):
            target_title = delta.old_title if reverse else delta.new_title
            target_sub = delta.old_subtitle if reverse else delta.new_subtitle
            target_summary = delta.old_summary if reverse else delta.new_summary
            target_file = Path(delta.file_path) if delta.file_path else None
            if not self._ensure_delta_target_active(target_file):
                return False
            if not self.current_doc:
                return False
            with _document_edit_checkpoint(self):
                self.current_doc.set_metadata(title=target_title, subtitle=target_sub, summary=target_summary)
                self.is_box0_active = True
                self.current_box_idx = 0
                self._mark_document_dirty(target_file or self.current_file_path)
                if refresh_ui:
                    self._update_views()
        elif isinstance(delta, DocumentRecordsDelta):
            target_file = Path(delta.file_path) if delta.file_path else None
            if not self._ensure_delta_target_active(target_file):
                return False
            self._exit_raw_edit_mode(refresh=False)
            if not self.current_doc:
                return False
            self._clear_widget_owners()
            prev_box_uids = {_get_box_uid(b) for b in (self.current_doc.boxes or ()) if _get_box_uid(b) is not None}
            prev_jp_uids = set(getattr(self, "_original_jp_by_uid", {}) or ())
            prev_sel = set(getattr(self, "_selected_boxes", set()) or ())
            prev_box0_sel = (-1 in prev_sel)
            prev_sel_uids = {
                _get_box_uid(self.current_doc.boxes[i])
                for i in prev_sel
                if isinstance(i, int) and 0 <= i < len(self.current_doc.boxes) and _get_box_uid(self.current_doc.boxes[i]) is not None
            }
            target_recs = delta.old_records if reverse else delta.new_records
            target_removed = delta.old_removed_records if reverse else delta.new_removed_records
            prev_records = self.current_doc.records
            prev_removed = self.current_doc.removed_records
            try:
                self.current_doc.records = copy.deepcopy(target_recs)
                self.current_doc.removed_records = set(target_removed)
                self.current_doc._rebuild_boxes()
            except Exception:
                self.current_doc.records = prev_records
                self.current_doc.removed_records = prev_removed
                try:
                    self.current_doc._rebuild_boxes()
                except Exception:
                    pass
                raise

            self._locked_box_uids = set(delta.old_locked_uids if reverse else delta.new_locked_uids)
            self._original_jp_by_uid = dict(delta.old_jp_by_uid if reverse else delta.new_jp_by_uid)
            target_mod_uids = (
                getattr(delta, "old_modified_uids", None)
                if reverse
                else getattr(delta, "new_modified_uids", None)
            )
            if target_mod_uids is not None:
                self._modified_box_uids = set(target_mod_uids)
            remapped_sel = {
                i for i, b in enumerate(self.current_doc.boxes or ())
                if _get_box_uid(b) in prev_sel_uids
            }
            if prev_box0_sel and self.current_doc.has_metadata():
                remapped_sel.add(-1)
            self._selected_boxes = remapped_sel
            self._reset_as_selection_anchor()
            new_box_uids = {_get_box_uid(b) for b in (self.current_doc.boxes or ()) if _get_box_uid(b) is not None}
            outgoing_uids = (prev_box_uids | prev_jp_uids) - (new_box_uids | set(self._original_jp_by_uid.keys()))
            if hasattr(self, "sync_manager") and self.sync_manager is not None:
                if outgoing_uids and hasattr(self.sync_manager, "unregister_jp_keys"):
                    self.sync_manager.unregister_jp_keys(outgoing_uids)
                for b_uid, jp_txt in self._original_jp_by_uid.items():
                    if jp_txt:
                        self.sync_manager.register_jp_key(b_uid, jp_txt)
            target_p = target_file or self.current_file_path
            if target_p and hasattr(self, "open_documents"):
                open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else Path(target_p).resolve()
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
                    self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
                    self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)
                    if target_mod_uids is not None:
                        self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
            self._resync_box_indices_from_uids()

            target_box_idx = delta.old_box_idx if reverse else delta.new_box_idx
            if self.current_doc.boxes:
                self.current_box_idx = max(0, min(target_box_idx, len(self.current_doc.boxes) - 1))
            else:
                self.current_box_idx = 0
            target_is_box0 = delta.old_is_box0 if reverse else delta.new_is_box0
            self.is_box0_active = bool(target_is_box0 and self.current_doc.has_metadata())
            self._mark_document_dirty(target_p)
            if refresh_ui:
                self._update_views()
        elif isinstance(delta, BoxSnapshotReplaceDelta):
            target_snap = delta.old_snapshot if reverse else delta.new_snapshot
            target_file = Path(delta.file_path) if delta.file_path else None
            if not self._ensure_delta_target_active(target_file):
                return False
            if not self.current_doc or not (0 <= delta.box_index < len(self.current_doc.boxes)):
                return False
            old_uid = self.current_doc.boxes[delta.box_index].uid
            self.current_doc.replace_box(delta.box_index, target_snap)
            new_uid = self.current_doc.boxes[delta.box_index].uid
            target_p = target_file or self.current_file_path
            open_k = None
            if target_p and hasattr(self, "open_documents"):
                open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else Path(target_p).resolve()
            if hasattr(self, "_original_jp_by_uid") and old_uid in self._original_jp_by_uid:
                jp_val = self._original_jp_by_uid.pop(old_uid)
                self._original_jp_by_uid[new_uid] = jp_val
                if hasattr(self, "sync_manager") and self.sync_manager is not None:
                    if hasattr(self.sync_manager, "unregister_jp_keys"):
                        self.sync_manager.unregister_jp_keys([old_uid])
                    self.sync_manager.register_jp_key(new_uid, jp_val)
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
            if hasattr(self, "_locked_box_uids") and old_uid in self._locked_box_uids:
                self._locked_box_uids.discard(old_uid)
                self._locked_box_uids.add(new_uid)
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
            if hasattr(self, "_modified_box_uids"):
                self._modified_box_uids.discard(old_uid)
                self._modified_box_uids.add(new_uid)
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
            self.is_box0_active = False
            self.current_box_idx = delta.box_index
            self._resync_box_indices_from_uids()
            self._mark_document_dirty(target_p)
            if refresh_ui:
                self._update_views()
        elif isinstance(delta, BoxStructuralDelta):
            target_file = Path(delta.file_path) if delta.file_path else None
            if not self._ensure_delta_target_active(target_file):
                return False
            if not self.current_doc:
                return False
            is_insert = (delta.op_type == "insert") if not reverse else (delta.op_type != "insert")
            indices = getattr(delta, "indices", None)
            delta_jp_keys = getattr(delta, "jp_keys", None)
            if not hasattr(self, "_original_jp_by_uid") or self._original_jp_by_uid is None:
                self._original_jp_by_uid = {}
            if not hasattr(self, "_modified_box_uids"):
                self._modified_box_uids = set()
            prev_records = copy.deepcopy(self.current_doc.records)
            prev_removed = set(self.current_doc.removed_records)
            prev_box_idx = getattr(self, "current_box_idx", 0)
            prev_is_box0 = getattr(self, "is_box0_active", False)
            prev_orig_jp = dict(self._original_jp_by_uid)
            prev_mod_uids = set(self._modified_box_uids)
            prev_locked_uids = (
                set(self._locked_box_uids)
                if hasattr(self, "_locked_box_uids") and self._locked_box_uids is not None
                else None
            )
            has_selected_boxes = hasattr(self, "_selected_boxes") and isinstance(self._selected_boxes, set)
            prev_selected_boxes = set(self._selected_boxes) if has_selected_boxes else None
            prev_anchor = getattr(self, "_as_selection_anchor", None)
            raw_prev_range = getattr(self, "_as_shift_range", None)
            prev_shift_range = set(raw_prev_range) if isinstance(raw_prev_range, set) else raw_prev_range
            prev_shift_cursor = getattr(self, "_as_shift_cursor", None)
            if has_selected_boxes and hasattr(self, "_snapshot_selected_box_uids"):
                sel_uids, box0_sel = self._snapshot_selected_box_uids()
            else:
                sel_uids, box0_sel = set(), False
            pending_jp_register: List[Tuple[int, str]] = []
            pending_jp_unregister: List[int] = []
            try:
                if is_insert:
                    if indices is not None and len(indices) == len(delta.snapshots):
                        iter_pairs = list(zip(indices, delta.snapshots))
                        self.current_box_idx = indices[0] if indices else delta.box_index
                    else:
                        iter_pairs = [(delta.box_index + offset, snap) for offset, snap in enumerate(delta.snapshots)]
                        self.current_box_idx = delta.box_index
                    for offset, (idx, snap) in enumerate(iter_pairs):
                        inserted_box = self.current_doc.insert_box(idx, snap)
                        new_uid = _get_box_uid(inserted_box)
                        jp_val = (
                            delta_jp_keys[offset]
                            if isinstance(delta_jp_keys, list) and offset < len(delta_jp_keys)
                            else None
                        )
                        if new_uid is not None:
                            self._modified_box_uids.add(new_uid)
                            if jp_val:
                                self._original_jp_by_uid[new_uid] = jp_val
                                pending_jp_register.append((new_uid, jp_val))
                else:
                    if indices is not None:
                        delete_indices = list(indices)
                    else:
                        delete_indices = list(range(delta.box_index, delta.box_index + len(delta.snapshots)))
                    deleted_uids = [
                        _get_box_uid(self.current_doc.boxes[i])
                        for i in delete_indices
                        if 0 <= i < len(self.current_doc.boxes)
                    ]
                    self.current_doc.delete_boxes(delete_indices)
                    for duid in deleted_uids:
                        if duid is not None:
                            self._original_jp_by_uid.pop(duid, None)
                            self._modified_box_uids.discard(duid)
                            if hasattr(self, "_locked_box_uids"):
                                self._locked_box_uids.discard(duid)
                            pending_jp_unregister.append(duid)
                    target_box = indices[0] if indices else delta.box_index
                    self.current_box_idx = max(0, min(target_box, len(self.current_doc.boxes) - 1)) if self.current_doc.boxes else 0
            except Exception:
                self.current_doc.records = prev_records
                self.current_doc.removed_records = prev_removed
                try:
                    self.current_doc._rebuild_boxes()
                except Exception:
                    pass
                self.current_box_idx = prev_box_idx
                self.is_box0_active = prev_is_box0
                self._original_jp_by_uid = prev_orig_jp
                self._modified_box_uids = prev_mod_uids
                if prev_locked_uids is not None:
                    self._locked_box_uids = prev_locked_uids
                if prev_selected_boxes is not None:
                    self._selected_boxes = prev_selected_boxes
                if hasattr(self, "_as_selection_anchor"):
                    self._as_selection_anchor = prev_anchor
                if hasattr(self, "_as_shift_range"):
                    self._as_shift_range = prev_shift_range
                if hasattr(self, "_as_shift_cursor"):
                    self._as_shift_cursor = prev_shift_cursor
                if hasattr(self, "_resync_box_indices_from_uids"):
                    self._resync_box_indices_from_uids()
                raise
            if hasattr(self, "sync_manager") and self.sync_manager is not None:
                for new_uid, jp_val in pending_jp_register:
                    self.sync_manager.register_jp_key(new_uid, jp_val)
                if pending_jp_unregister and hasattr(self.sync_manager, "unregister_jp_keys"):
                    self.sync_manager.unregister_jp_keys(pending_jp_unregister)
            self.is_box0_active = bool((not self.current_doc.boxes) and self.current_doc.has_metadata())
            if has_selected_boxes and hasattr(self, "_restore_selected_box_uids"):
                self._restore_selected_box_uids(sel_uids, box0_sel)
            elif hasattr(self, "_reset_as_selection_anchor"):
                self._reset_as_selection_anchor()
            target_p = target_file or self.current_file_path
            if target_p and hasattr(self, "open_documents"):
                open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else Path(target_p).resolve()
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
                    self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
                    if hasattr(self, "_locked_box_uids"):
                        self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
            self._resync_box_indices_from_uids()
            self._mark_document_dirty(target_file or self.current_file_path)
            if refresh_ui:
                self._update_views()
                if self._should_sync_clean_view_after_history():
                    self._sync_clean_view_to_current_box()
                self._dirty_state_changed()
        elif isinstance(delta, PlainTextDelta):
            target_tx = delta.old_content if reverse else delta.new_content
            target_file = Path(delta.file_path) if delta.file_path else None
            if not self._ensure_delta_target_active(target_file):
                return False
            self._plain_text_content = target_tx
            target_p = target_file or self.current_file_path
            if target_p and hasattr(self, "open_documents"):
                open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else Path(target_p).resolve()
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["plain_text"] = target_tx
            self._mark_document_dirty(target_p)
            if refresh_ui:
                self._update_views()
        elif isinstance(delta, BulkFileDelta):
            applied_files: List[Tuple[Path, bool, Any, Optional[str], bool, Optional[str]]] = []
            active_k = self._find_open_doc_key(self.current_file_path) if self.current_file_path else None
            active_updated = False
            try:
                # Check all outgoing snapshots before the first write. Never obstruct rollback.
                if self._is_glossary_armed():
                    for item in delta.per_file:
                        target = Path(item[0])
                        outgoing = item[1] if reverse else item[2]
                        if len(item) >= 4 and item[3]:
                            snapshot, env, _, _, _ = self._load_supported_bundle(Path(outgoing))
                            try:
                                if not self._guard_save_story_xu003(snapshot, target):
                                    return False
                            finally:
                                dispose_unity_env(env)
                        elif not self._guard_save_plain_text_xu003(outgoing, target):
                            return False
                for item in delta.per_file:
                    is_bundle = len(item) >= 4 and bool(item[3])
                    fpath_str = item[0]
                    fp = Path(fpath_str).resolve()
                    if is_bundle:
                        orig_bak_str = item[1]
                        mod_bak_str = item[2]
                        src_bak = orig_bak_str if reverse else mod_bak_str
                        prev_bak = mod_bak_str if reverse else orig_bak_str
                        self._restore_bundle_atomic(src_bak, fp)
                        applied_files.append((fp, True, prev_bak, None, False, None))

                        open_k = self._find_open_doc_key(fp)
                        if open_k and open_k in self.open_documents:
                            _ok, was_active = self._sync_open_bundle_after_disk_restore(open_k, fp, active_k)
                            if was_active:
                                active_updated = True
                    else:
                        old_tx = item[1]
                        new_tx = item[2]
                        text_to_set = old_tx if reverse else new_tx
                        prev_text = new_tx if reverse else old_tx
                        open_k = self._find_open_doc_key(fp)
                        doc_entry = self.open_documents.get(open_k, {}) if open_k else {}
                        enc = doc_entry.get("encoding")
                        has_bom = doc_entry.get("has_bom")
                        nl = doc_entry.get("newline")
                        if enc is None and fp.is_file():
                            try:
                                det = read_text_file_strictly(fp)
                                enc = det.encoding
                                has_bom = det.has_bom if has_bom is None else has_bom
                                nl = det.newline if nl is None else nl
                            except Exception:
                                enc = "utf-8"
                        enc = enc or "utf-8"
                        has_bom = bool(has_bom) if has_bom is not None else False
                        if has_bom or (nl and nl != "\n"):
                            write_atomic_utf8(fp, text_to_set, encoding=enc, has_bom=has_bom, newline=nl)
                        else:
                            write_atomic_utf8(fp, text_to_set, encoding=enc)
                        applied_files.append((fp, False, prev_text, enc, has_bom, nl))

                        if open_k and open_k in self.open_documents:
                            _ok, was_active = self._sync_open_text_after_disk_restore(open_k, fp, text_to_set, active_k)
                            if was_active:
                                active_updated = True
            except Exception as ex:
                self.logger.error("File I/O", f"Failed applying bulk delta: {ex}")
                rollback_disk_failures: List[Tuple[Path, str]] = []
                rollback_reload_failures: List[Tuple[Path, str]] = []
                # S5/S9b: Rollback applied files in reverse order to ensure all-or-nothing transaction safety
                for rolled_fp, is_bdl, prev_val, r_enc, r_bom, r_nl in reversed(applied_files):
                    try:
                        open_k = self._find_open_doc_key(rolled_fp)
                        if is_bdl:
                            self._restore_bundle_atomic(prev_val, rolled_fp)
                            if open_k and open_k in self.open_documents:
                                rb_ok, _ = self._sync_open_bundle_after_disk_restore(open_k, rolled_fp, active_k)
                                if not rb_ok:
                                    rollback_reload_failures.append((rolled_fp, "bundle cache reload failed"))
                        else:
                            if r_bom or (r_nl and r_nl != "\n"):
                                write_atomic_utf8(rolled_fp, prev_val, encoding=r_enc, has_bom=r_bom, newline=r_nl)
                            else:
                                write_atomic_utf8(rolled_fp, prev_val, encoding=r_enc)
                            if open_k and open_k in self.open_documents:
                                rb_ok, _ = self._sync_open_text_after_disk_restore(open_k, rolled_fp, prev_val, active_k)
                                if not rb_ok:
                                    rollback_reload_failures.append((rolled_fp, "v2 cache reload failed"))
                    except Exception as rb_ex:
                        self.logger.critical("File I/O", f"Rollback failed for '{rolled_fp}': {rb_ex}")
                        rollback_disk_failures.append((rolled_fp, str(rb_ex)))
                if rollback_disk_failures or rollback_reload_failures:
                    detail_parts = []
                    if rollback_disk_failures:
                        detail_parts.append(
                            f"Disk rollback failed for {len(rollback_disk_failures)} file(s): "
                            + ", ".join(p.name for p, _ in rollback_disk_failures)
                        )
                    if rollback_reload_failures:
                        detail_parts.append(
                            f"Cache reload failed (stale_disk_diverged set) for {len(rollback_reload_failures)} file(s): "
                            + ", ".join(p.name for p, _ in rollback_reload_failures)
                        )
                    err_text = f"Failed applying bulk file changes:\n{ex}\n\n" + "\n".join(detail_parts)
                    if hasattr(self, "set_status"):
                        self.set_status("Undo/Redo rollback incomplete — see error details.", is_error=True)
                    messagebox.showerror("Undo/Redo Error", err_text)
                else:
                    messagebox.showerror(
                        "Undo/Redo Error",
                        f"Failed applying bulk file changes:\n{ex}\n\nOperation was safely rolled back."
                    )
                raise

            if active_updated and refresh_ui:
                self._update_views()
                self._dirty_state_changed()
                if hasattr(self, "_sync_edit_menu_states"):
                    self._sync_edit_menu_states()

        if prev_caret:
            try:
                target_w = self._get_active_text_widget()
                if target_w and target_w.winfo_exists():
                    target_w.mark_set(tk.INSERT, prev_caret)
            except Exception:
                pass
        return True


    # -------------------------------------------------------------------------
    # Left Dock Tabs & Opened Files Cache Actions (#3B)
    # -------------------------------------------------------------------------
    def _switch_dock_tab(self, tab_name: str) -> None:
        """Switch left dock between Search Results and Opened Files."""
        prev_tab = getattr(self, "_left_dock_tab", "search")
        self._left_dock_tab = tab_name
        if prev_tab == "search" and tab_name != "search":
            clear_hl = getattr(self, "on_clear_search_highlights", None)
            if callable(clear_hl):
                clear_hl(silent=True)
        t = self.theme
        active_fg = best_contrast_fg(t["misora_pink"])
        normal_fg = best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")

        if tab_name == "files":
            self.tab_search_frame.pack_forget()
            self.tab_files_frame.pack(fill="both", expand=True)
            self.btn_tab_files.configure(bg=t["misora_pink"], fg=active_fg)
            self.btn_tab_search.configure(bg=t["bg_panel"], fg=normal_fg)
            self._refresh_opened_files_list()
        else:
            self.tab_files_frame.pack_forget()
            self.tab_search_frame.pack(fill="both", expand=True)
            self.btn_tab_search.configure(bg=t["misora_pink"], fg=active_fg)
            self.btn_tab_files.configure(bg=t["bg_panel"], fg=normal_fg)

    def _refresh_opened_files_list(self) -> None:
        """Re-render the list of cached opened files in the Opened Files dock tab."""
        if not hasattr(self, "txt_opened_files"):
            return
        self.txt_opened_files.config(state="normal")
        self.txt_opened_files.delete("1.0", tk.END)
        self._opened_files_line_map: Dict[int, Path] = {}

        count = len(self.open_documents)
        self.lbl_files_title.config(text=f"Opened Files ({count})")

        active_line: Optional[int] = None
        cur_key = self._norm_meta_path_key(self.current_file_path) if self.current_file_path else ""
        for idx, (fpath, info) in enumerate(self.open_documents.items(), start=1):
            line_no = idx
            self._opened_files_line_map[line_no] = fpath
            is_active = bool(cur_key and self._norm_meta_path_key(fpath) == cur_key)
            if is_active:
                active_line = line_no
            is_dirty = bool(info.get("dirty", False))

            prefix = "● " if is_active else "  "
            dirty_mark = "* " if is_dirty else "  "
            tag_name = "file_active" if is_active else ("file_dirty" if is_dirty else "file_normal")

            self.txt_opened_files.insert(tk.END, prefix, ("file_close",))
            self.txt_opened_files.insert(tk.END, dirty_mark, ("file_dirty" if is_dirty else "file_dim",))
            self.txt_opened_files.insert(tk.END, fpath.name, (tag_name,))

            boxes = info.get("boxes_count", 0)
            detail = f" ({boxes} boxes)" if boxes else f" ({fpath.suffix})"
            if info.get("subtitle"):
                detail = f"  [SUB · {len(info['subtitle'].doc.rows)} cues]"
            self.txt_opened_files.insert(tk.END, detail, ("file_dim",))
            self.txt_opened_files.insert(tk.END, "  [×]\n", ("file_close",))

        self.txt_opened_files.config(state="disabled")
        if active_line is not None:
            try:
                self.txt_opened_files.see(f"{active_line}.0")
            except tk.TclError:
                pass

    def _on_opened_files_click(self, event: tk.Event) -> str:
        """Clicking an opened file switches to it; clicking [×] closes it."""
        try:
            self.txt_opened_files.focus_set()
        except tk.TclError:
            pass
        idx_str = self.txt_opened_files.index(f"@{event.x},{event.y}")
        line_no = int(idx_str.split(".")[0])
        col_no = int(idx_str.split(".")[1])
        fpath = getattr(self, "_opened_files_line_map", {}).get(line_no)
        if not fpath:
            return "break"

        line_text = self.txt_opened_files.get(f"{line_no}.0", f"{line_no}.end")
        if "[×]" in line_text and col_no >= line_text.rfind("[×]"):
            self.close_file(fpath)
        else:
            if fpath != self.current_file_path:
                self.open_file(fpath)
        return "break"

    def _on_opened_files_step(self, delta: int) -> str:
        """Navigate opened files via Up/Down/Home/End while keeping focus on the list (WISH-05)."""
        line_map = getattr(self, "_opened_files_line_map", None) or {}
        entries = sorted(line_map.items(), key=lambda kv: kv[0])
        if not entries and getattr(self, "open_documents", None):
            entries = list(enumerate(self.open_documents.keys(), start=1))
        if not entries:
            return "break"

        cur_key = self._norm_meta_path_key(self.current_file_path) if self.current_file_path else ""
        cur_idx: Optional[int] = None
        if cur_key:
            for idx, (_line_no, fpath) in enumerate(entries):
                if self._norm_meta_path_key(fpath) == cur_key:
                    cur_idx = idx
                    break

        if cur_idx is None:
            target_idx = len(entries) - 1 if delta < 0 else 0
        else:
            target_idx = max(0, min(len(entries) - 1, cur_idx + delta))

        target_line, target_path = entries[target_idx]
        if self._norm_meta_path_key(target_path) != cur_key:
            self.open_file(target_path)

        if hasattr(self, "txt_opened_files") and self.txt_opened_files.winfo_exists():
            refreshed = getattr(self, "_opened_files_line_map", {}) or {}
            tgt_key = self._norm_meta_path_key(target_path)
            scroll_line = next(
                (ln for ln, fp in refreshed.items() if self._norm_meta_path_key(fp) == tgt_key),
                target_line,
            )
            try:
                self.txt_opened_files.see(f"{scroll_line}.0")
                self.txt_opened_files.focus_set()
            except tk.TclError:
                pass
        return "break"

    def _on_opened_files_activate(self, _event: Optional[tk.Event] = None) -> str:
        """Transfer keyboard focus from Opened Files into the active mapped editor widget (WISH-05 / AUD-04)."""
        def _focusable(w: Any) -> bool:
            if w is None:
                return False
            try:
                return bool(w.winfo_exists() and w.winfo_ismapped())
            except tk.TclError:
                return False

        candidates: List[Any] = []
        if vars(self).get("subtitle_session"):
            sub_ws = vars(self).get("_subtitle_workspace")
            candidates.append(getattr(sub_ws, "text", None) if sub_ws is not None else None)
        elif getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            canvas = getattr(self, "cont_canvas", None)
            if _focusable(canvas):
                if getattr(self, "is_box0_active", False):
                    box0_card = getattr(self, "_as_box0_card", None)
                    if not _focusable(getattr(box0_card, "txt_summary", None)) and hasattr(self, "_focus_continuous_box"):
                        try:
                            self._focus_continuous_box(-1)
                        except Exception:
                            pass
                        box0_card = getattr(self, "_as_box0_card", None)
                    candidates.append(getattr(box0_card, "txt_summary", None))
                else:
                    vis = getattr(self, "_as_visible_cards", {}) or {}
                    cur_idx = getattr(self, "current_box_idx", 0)
                    card = vis.get(cur_idx)
                    if not _focusable(getattr(card, "txt_body", None)) and hasattr(self, "_focus_continuous_box"):
                        try:
                            self._focus_continuous_box(cur_idx)
                        except Exception:
                            pass
                        vis = getattr(self, "_as_visible_cards", {}) or {}
                        card = vis.get(cur_idx)
                    candidates.append(getattr(card, "txt_body", None))
                candidates.append(canvas)
            else:
                candidates.append(getattr(self, "txt_continuous", None))
        elif getattr(self, "is_box0_active", False):
            candidates.append(getattr(self, "txt_box0_summary", None))
            candidates.append(getattr(self, "entry_box0_title", None))
        else:
            candidates.append(getattr(self, "txt_dialogue", None))

        for target in candidates:
            if _focusable(target):
                try:
                    target.focus_set()
                    break
                except tk.TclError:
                    continue
        return "break"

    def _prune_document_caches(
        self,
        file_path: Optional[Union[str, Path]],
        doc: Optional[Any],
        extra_uids: Optional[Iterable[Any]] = None,
    ) -> None:
        """Prune all document-scoped MTL & XUAT JP caches for a closed or reloaded document (BUG-03 / BONUS-01)."""
        fp_str = str(Path(file_path).resolve()) if file_path else ""
        doc_id = id(doc) if doc is not None else None
        meta_key = self._norm_meta_path_key(file_path) if file_path else ""
        if meta_key and hasattr(self, "_original_metadata_by_path"):
            self._original_metadata_by_path.pop(meta_key, None)

        doc_uids: Set[Any] = set()
        if doc is not None and getattr(doc, "boxes", None):
            for b in doc.boxes:
                u = _get_box_uid(b)
                if u is not None:
                    doc_uids.add(u)
        if extra_uids is not None:
            for u in extra_uids:
                if u is not None:
                    doc_uids.add(u)

        # Exclude any UIDs still referenced by other open documents
        other_uids: Set[Any] = set()
        for open_p, open_entry in getattr(self, "open_documents", {}).items():
            if fp_str and str(Path(open_p).resolve()) == fp_str:
                continue
            if not isinstance(open_entry, dict):
                continue
            other_doc = open_entry.get("doc")
            if other_doc is doc:
                continue
            if other_doc is not None and getattr(other_doc, "boxes", None):
                for ob in other_doc.boxes:
                    ou = _get_box_uid(ob)
                    if ou is not None:
                        other_uids.add(ou)
            other_jp = open_entry.get("original_jp_by_uid")
            if isinstance(other_jp, dict):
                other_uids.update(other_jp.keys())
        uids_to_prune = doc_uids - other_uids

        def _matches_ctx(k: Any) -> bool:
            if not isinstance(k, tuple) or len(k) < 2:
                return False
            if fp_str and k[0] == fp_str:
                return True
            if doc_id is not None and k[1] == doc_id:
                return True
            return False

        for attr in ("_mtl_all_results", "_mtl_all_statuses", "_mtl_all_errors", "_mtl_all_provenance", "_xuat_choices"):
            mapping = getattr(self, attr, None)
            if isinstance(mapping, dict):
                for k in [key for key in mapping if _matches_ctx(key)]:
                    mapping.pop(k, None)

        req_seqs = getattr(self, "_mtl_all_req_seqs", None)
        if isinstance(req_seqs, dict) and uids_to_prune:
            for k in [key for key in req_seqs if isinstance(key, tuple) and key and key[0] in uids_to_prune]:
                req_seqs.pop(k, None)

        latest_seq_map = getattr(self, "_latest_applied_mtl_seq", None)
        if isinstance(latest_seq_map, dict) and uids_to_prune:
            for u in uids_to_prune:
                latest_seq_map.pop(u, None)

        last_ctx = getattr(self, "_mtl_all_last_ctx", None)
        if last_ctx is not None and _matches_ctx(last_ctx):
            self._mtl_all_last_ctx = None

        is_active_match = (
            (fp_str and str(getattr(self, "current_file_path", "") or "") == fp_str)
            or (doc is not None and getattr(self, "current_doc", None) is doc)
        )
        if is_active_match:
            self._mtl_all_selected_uid = None
            self._mtl_all_block_ranges = []
            self._mtl_all_last_ctx = None
            self._mtl_drawer_active_context = None
            if hasattr(self, "_mtl_drawer_latest_seq") and isinstance(self._mtl_drawer_latest_seq, dict):
                self._mtl_drawer_latest_seq.clear()

        if hasattr(self, "sync_manager") and self.sync_manager is not None and uids_to_prune:
            if hasattr(self.sync_manager, "unregister_jp_keys"):
                self.sync_manager.unregister_jp_keys(uids_to_prune)

        if file_path:
            self._invalidate_doc_glossary_by_path(file_path, reassign_active=False)

    def _reset_editor_to_empty_state(self) -> None:
        """Reset active editor state cleanly when no open tab can be activated (MAP-014/039)."""
        self._current_project_path = None
        self._active_doc_lifetime_id = ""
        self._clear_widget_owners()
        self._qe_session = None
        self._qe_stale = True
        if vars(self).get("_subtitle_workspace"):
            self._subtitle_workspace.hide()
        self.subtitle_session = None
        self.current_file_path = None
        self.current_doc = None
        self._adv_projection = None
        self.current_unity_env = None
        self.current_text_obj = None
        self.is_bundle_file = False
        self.is_dirty = False
        self._plain_text_content = ""
        self._locked_boxes = set()
        self._locked_box_uids = set()
        self._modified_boxes = set()
        self._modified_box_uids = set()
        self._original_box_texts = {}
        self._original_jp_by_uid = {}
        if hasattr(self, "_selected_boxes") and isinstance(self._selected_boxes, set):
            self._selected_boxes.clear()
        self._reset_as_selection_anchor()
        if hasattr(self, "_clear_hidden_box0_widgets"):
            self._clear_hidden_box0_widgets()
        if hasattr(self, "_reset_speaker_pin"):
            self._reset_speaker_pin(notify=False)
        self._as_highlighted_idx = None
        if hasattr(self, "_clear_card_registry"):
            self._clear_card_registry()  # S4: prune stale card refs before view reset
        if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "set_active_file"):
            self.undo_journal.set_active_file("")
        self._update_views()
        self._sync_edit_menu_states()
        try:
            self.title(self._build_window_title())
        except Exception:
            pass
        if getattr(self, "lbl_status", None) is not None:
            try:
                self.lbl_status.config(text="Ready. No files open.")
            except tk.TclError:
                pass

    def close_file(self, file_path: Path) -> bool:
        """Close an opened file from in-memory cache, prompting if dirty (S3).

        Returns True if the file was closed, False if close was cancelled or aborted.
        """
        file_path = Path(file_path).resolve()
        matched_k = self._find_open_doc_key(file_path) if hasattr(self, "_find_open_doc_key") else None
        doc_key = matched_k if matched_k is not None else file_path
        is_active = bool(
            self.current_file_path
            and self._norm_meta_path_key(file_path) == self._norm_meta_path_key(self.current_file_path)
        )
        if is_active:
            if not self._flush_active_widget():
                return False

        info = self.open_documents.get(doc_key)
        is_dirty = (is_active and self.is_dirty) or bool(info and info.get("dirty", False))

        if is_dirty:
            ans = messagebox.askyesnocancel(
                "Unsaved Changes",
                f"'{file_path.name}' has unsaved changes.\nSave before closing?",
                parent=self,
            )
            if ans is None:
                return False
            if ans:
                if not self._save_document_entry(doc_key):
                    return False

        if is_active:
            self._as_highlighted_idx = None
        if is_active and hasattr(self, "_cancel_mtl_box_requests"):
            self._cancel_mtl_box_requests()
        if is_active and hasattr(self, "_cancel_mtl_all_batch"):
            self._cancel_mtl_all_batch()

        closed_env = None
        closed_doc = None
        closed_jp_uids: Iterable[Any] = ()
        if doc_key in self.open_documents:
            entry_dict = self.open_documents[doc_key] if isinstance(self.open_documents[doc_key], dict) else {}
            self._invalidate_glossary_lifetime(entry_dict.get("glossary_lifetime_id"))
            closed_env = entry_dict.get("env")
            closed_doc = entry_dict.get("doc")
            orig_jp = entry_dict.get("original_jp_by_uid")
            if isinstance(orig_jp, dict):
                closed_jp_uids = list(orig_jp.keys())
            del self.open_documents[doc_key]
            self.undo_journal.prune_file(str(doc_key))
            if closed_env is not None:
                dispose_unity_env(closed_env)
                if is_active and entry_dict.get("subtitle") and self.current_unity_env is closed_env:
                    self.current_unity_env = self.current_text_obj = None

        if is_active and closed_doc is None:
            closed_doc = getattr(self, "current_doc", None)
        if is_active:
            closed_jp_uids = set(closed_jp_uids) | set(getattr(self, "_original_jp_by_uid", {}).keys())
        self._prune_document_caches(doc_key, closed_doc, extra_uids=closed_jp_uids)

        self._saved_state_checkpoints.pop(str(file_path), None)
        self._saved_state_checkpoints.pop(str(doc_key), None)
        vars(self).get("_adv_baselines", {}).pop(str(Path(file_path).resolve()), None)
        vars(self).get("_adv_saved_sources", {}).pop(str(Path(file_path).resolve()), None)
        vars(self).get("_adv_saved_effective", {}).pop(str(Path(file_path).resolve()), None)

        if is_active:
            if self.current_unity_env is not None and (self.current_unity_env is closed_env or not self.open_documents):
                dispose_unity_env(self.current_unity_env)
                self.current_unity_env = None
                self.current_text_obj = None
            if self.open_documents:
                switched = False
                for candidate_file in list(self.open_documents.keys()):
                    if self.open_file(candidate_file):
                        switched = True
                        break
                    if getattr(self, "logger", None):
                        self.logger.warning(
                            "File I/O",
                            f"Could not activate remaining open tab '{candidate_file}' after closing '{file_path.name}'",
                        )
                if not switched:
                    self._reset_editor_to_empty_state()
            else:
                self._reset_editor_to_empty_state()

        self._refresh_opened_files_list()
        return True

    def close_others(self, keep_path: Path) -> None:
        """Close all opened files except keep_path."""
        keep_path = Path(keep_path).resolve()
        to_close = [p for p in list(self.open_documents.keys()) if p != keep_path]
        for p in to_close:
            if not self.close_file(p):
                break

    def close_all_unmodified(self) -> None:
        """Close all opened files that do not have unsaved changes."""
        to_close = []
        for p, info in list(self.open_documents.items()):
            is_dirty = (p == self.current_file_path and self.is_dirty) or info.get("dirty", False)
            if not is_dirty:
                to_close.append(p)
        for p in to_close:
            if not self.close_file(p):
                break

    def close_all_files(self) -> None:
        """Close all opened files, prompting on any unsaved changes."""
        for p in list(self.open_documents.keys()):
            if not self.close_file(p):
                break

    def _close_all_documents_without_prompt(self) -> None:
        """Close all open documents cleanly without prompting (used after ProjectDiffDialog confirmation)."""
        if hasattr(self, "_cancel_mtl_box_requests"):
            self._cancel_mtl_box_requests()
        if hasattr(self, "_cancel_mtl_all_batch"):
            self._cancel_mtl_all_batch()
        for p, info in list(self.open_documents.items()):
            if isinstance(info, dict):
                self._invalidate_glossary_lifetime(info.get("glossary_lifetime_id"))
            env = info.get("env") if isinstance(info, dict) else None
            doc = info.get("doc") if isinstance(info, dict) else None
            jp_uids = list(info.get("original_jp_by_uid", {}).keys()) if isinstance(info, dict) and isinstance(info.get("original_jp_by_uid"), dict) else ()
            if hasattr(self, "_prune_document_caches"):
                self._prune_document_caches(p, doc, extra_uids=jp_uids)
            if env is not None:
                dispose_unity_env(env)
            if hasattr(self, "undo_journal"):
                self.undo_journal.prune_file(str(p))
            if hasattr(self, "_saved_state_checkpoints"):
                self._saved_state_checkpoints.pop(str(p), None)
                vars(self).get("_adv_baselines", {}).pop(str(Path(p).resolve()), None)
                vars(self).get("_adv_saved_sources", {}).pop(str(Path(p).resolve()), None)
                vars(self).get("_adv_saved_effective", {}).pop(str(Path(p).resolve()), None)
        if hasattr(self, "_prune_document_caches") and (self.current_file_path or self.current_doc):
            self._prune_document_caches(
                self.current_file_path,
                self.current_doc,
                extra_uids=getattr(self, "_original_jp_by_uid", {}).keys(),
            )
        self.open_documents.clear()
        if self.current_unity_env is not None and not vars(self).get("subtitle_session"):
            dispose_unity_env(self.current_unity_env)
        self._current_project_path = None
        self._active_doc_lifetime_id = ""
        self._clear_widget_owners()
        self._qe_session = None
        self._qe_stale = True
        if vars(self).get("_subtitle_workspace"):
            self._subtitle_workspace.hide()
        self.subtitle_session = None
        self.current_file_path = None
        self.current_doc = None
        self._adv_projection = None
        self.current_unity_env = None
        self.current_text_obj = None
        self.is_bundle_file = False
        self.is_dirty = False
        self._plain_text_content = ""
        self._locked_boxes = set()
        self._locked_box_uids = set()
        self._modified_boxes = set()
        self._modified_box_uids = set()
        self._original_box_texts = {}
        self._original_jp_by_uid = {}
        self._original_metadata_by_path = {}
        self._clear_card_registry()
        if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "set_active_file"):
            self.undo_journal.set_active_file("")

    def on_save_project(self, save_as: bool = False) -> bool:
        """Save current workspace session to _current_project_path (Ctrl+S), or prompt (first save / Save As)."""
        if not self.open_documents:
            messagebox.showinfo("Save Project", "No files are currently open to save in a project.", parent=self)
            return False
        cur_ws = getattr(self, "_current_project_path", None)
        if not save_as and cur_ws is not None:
            return self.save_project(cur_ws)
        last_proj = getattr(self, "last_project_dir", None)
        last_open = getattr(self, "last_opened_dir", None)
        if cur_ws is not None:
            init_dir = str(cur_ws.parent)
        elif last_proj and last_proj.exists():
            init_dir = str(last_proj)
        elif last_open and last_open.exists():
            init_dir = str(last_open)
        else:
            init_dir = None
        init_file = cur_ws.name if cur_ws is not None else ""
        target = filedialog.asksaveasfilename(
            initialdir=init_dir,
            initialfile=init_file,
            title="Save Misora Project",
            defaultextension=MISORA_WORKSPACE_EXT,
            filetypes=[("Misora Project", f"*{MISORA_WORKSPACE_EXT}"), ("All Files", "*.*")],
        )
        if target:
            return self.save_project(Path(target))
        return False

    def save_project(self, workspace_path: Union[str, Path]) -> bool:
        """Save .misora v1 workspace session (strictly refs + state + stable locks ONLY)."""
        if not self._flush_active_widget():
            return False
        self._save_active_document_state()
        self._exit_raw_edit_mode(refresh=False)
        if hasattr(self, "_cancel_mtl_box_requests"):
            self._cancel_mtl_box_requests()
        if hasattr(self, "_cancel_mtl_all_batch"):
            self._cancel_mtl_all_batch()

        ws_path = Path(workspace_path).resolve()
        ws_dir = ws_path.parent

        file_entries: List[WorkspaceFileEntry] = []
        for raw_p, entry in self.open_documents.items():
            p = Path(raw_p).resolve()
            rel = safe_relpath(p, ws_dir)
            doc = entry.get("doc") if isinstance(entry, dict) else None
            locked_uids = set(entry.get("locked_box_uids", set())) if isinstance(entry, dict) else set()
            orig_jp_by_uid = dict(entry.get("original_jp_by_uid", {})) if isinstance(entry, dict) else {}
            sub = entry.get("subtitle")
            if sub:
                stable_pairs = [compute_stable_lock_key(r.orig_index, r.text)
                                for r in sub.saved.rows if r.uid in sub.locked]
            else:
                stable_pairs = get_document_stable_locks(doc, locked_uids, orig_jp_by_uid)
            locked_keys = [LockedKeyEntry(box_ordinal=o, jp_sha256=h) for o, h in stable_pairs]
            file_entries.append(WorkspaceFileEntry(rel_path=rel, abs_path=str(p), locked_keys=locked_keys))

        active_file_str: Optional[str] = None
        if self.current_file_path is not None:
            cur_p = Path(self.current_file_path).resolve()
            rel_active = safe_relpath(cur_p, ws_dir)
            active_file_str = rel_active if rel_active else str(cur_p)

        view_mode = "continuous" if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get() else "dialogue"
        search_scope = self.scope_var.get() if hasattr(self, "scope_var") else "project"

        session = WorkspaceSession(
            files=file_entries,
            active_file=active_file_str,
            active_box_idx=(self.subtitle_session.index if vars(self).get("subtitle_session")
                            else int(getattr(self, "current_box_idx", 0))),
            is_box0_active=bool(getattr(self, "is_box0_active", False)),
            view_mode=view_mode,
            search_scope=search_scope,
        )
        try:
            save_workspace(ws_path, session)
        except Exception as exc:
            self.logger.exception(f"Failed to save project '{ws_path.name}':", exc)
            messagebox.showerror("Save Project Error", f"Could not save project '{ws_path.name}':\n{exc}", parent=self)
            return False

        self._current_project_path = ws_path
        self.last_project_dir = ws_path.parent
        self.lbl_status.config(
            text=(
                f"Saved project '{ws_path.name}' ({len(file_entries)} file(s)) — "
                "story edits are not yet written to bundle/XUAT (Ctrl+Shift+S to inject)."
            )
        )
        self.show_toast(
            "Project (.misora) saved — story edits are not yet written to bundle/XUAT (use Ctrl+Shift+S to inject)."
        )
        return True

    def on_open_project(self) -> None:
        """Prompt for a .misora file and open the workspace session."""
        last_proj = getattr(self, "last_project_dir", None)
        last_open = getattr(self, "last_opened_dir", None)
        if last_proj and last_proj.exists():
            init_dir = str(last_proj)
        elif last_open and last_open.exists():
            init_dir = str(last_open)
        else:
            init_dir = None
        target = filedialog.askopenfilename(
            initialdir=init_dir,
            title="Open Misora Project",
            filetypes=[("Misora Project", f"*{MISORA_WORKSPACE_EXT}"), ("All Files", "*.*")],
        )
        if target:
            self.open_project(Path(target))

    def open_project(self, workspace_path: Union[str, Path]) -> bool:
        """Open a .misora v1 workspace session with U-B18 diff dialog and stable lock matching."""
        ws_path = Path(workspace_path).resolve()
        ws_dir = ws_path.parent
        try:
            session = load_workspace(ws_path)
        except (WorkspaceError, UnicodeDecodeError, OSError) as exc:
            self.logger.error("Workspace", f"Failed to load '{ws_path}': {exc}")
            messagebox.showerror("Open Project Error", f"Could not open project '{ws_path.name}':\n{exc}", parent=self)
            return False

        resolved_entries: List[Tuple[WorkspaceFileEntry, Optional[Path]]] = []
        missing_labels: List[str] = []
        for entry in session.files:
            resolved = resolve_workspace_file_path(ws_dir, entry.rel_path, entry.abs_path)
            resolved_entries.append((entry, resolved))
            if resolved is None:
                missing_labels.append(entry.rel_path or entry.abs_path)

        target_paths = [resolved for _, resolved in resolved_entries if resolved is not None]

        # Safeguard 3: Flush active widget & save active state BEFORE computing diff
        if self.open_documents:
            if not self._flush_active_widget():
                return False
            self._save_active_document_state()
            diff_entries = compute_workspace_diff(
                self.open_documents,
                target_paths,
                current_file_path=self.current_file_path,
                current_is_dirty=getattr(self, "is_dirty", False),
            )
            dlg = ProjectDiffDialog(self, diff_entries, ws_path.name)
            choice = getattr(dlg, "result", "cancel")
            if choice == "cancel":
                return False
            if choice == "save":
                for p in list(self.open_documents.keys()):
                    info = self.open_documents.get(p, {})
                    is_doc_dirty = (p == self.current_file_path and getattr(self, "is_dirty", False)) or bool(
                        info.get("dirty", False) if isinstance(info, dict) else False
                    )
                    if is_doc_dirty and not self._save_document_entry(p):
                        return False

        self._close_all_documents_without_prompt()

        unresolved_notices: List[str] = []
        opened_entries: List[Tuple[WorkspaceFileEntry, Path]] = []
        for entry, resolved in resolved_entries:
            if resolved is None:
                continue
            try:
                self.open_file(resolved, refresh_ui=False)
            except Exception as exc:
                self.logger.error("Workspace", f"Failed opening '{resolved}': {exc}")
                missing_labels.append(str(resolved))
                continue

            doc_key = self._find_open_doc_key(resolved)
            if doc_key is not None and doc_key in self.open_documents:
                opened_entries.append((entry, doc_key))
                doc_entry = self.open_documents[doc_key]
                doc = doc_entry.get("doc")
                orig_map = doc_entry.get("original_jp_by_uid", {})
                stable_pairs = [(lk.box_ordinal, lk.jp_sha256) for lk in entry.locked_keys]
                sub = doc_entry.get("subtitle")
                if sub:
                    keys = set(stable_pairs)
                    sub.locked = {r.uid for r in sub.saved.rows
                                  if compute_stable_lock_key(r.orig_index, r.text) in keys}
                    if len(keys) != len(sub.locked):
                        unresolved_notices.append(f"{doc_key.name}: {len(keys) - len(sub.locked)} cue lock(s) unresolved")
                    continue
                if stable_pairs:
                    matched_uids, unresolved = restore_stable_locks(doc, stable_pairs, orig_map)
                    doc_entry["locked_box_uids"] = set(matched_uids)
                    if doc_key == self.current_file_path:
                        self._locked_box_uids = set(matched_uids)
                        self._resync_box_indices_from_uids()
                    if unresolved:
                        unresolved_notices.append(
                            f"{doc_key.name}: {len(unresolved)} lock(s) unresolved"
                        )

        # Restore view_mode & search_scope (Safeguard 4)
        if hasattr(self, "var_continuous_view"):
            self.var_continuous_view.set(session.view_mode == "continuous")
        if hasattr(self, "scope_var"):
            self.scope_var.set(session.search_scope)

        # Safeguard 3: All files missing grace -> restore empty state cleanly
        if not opened_entries:
            self._current_project_path = None
            self._update_top_header_title()
            self._sync_scope_widgets()
            self._update_views()
            self._refresh_opened_files_list()
            self._dirty_state_changed()
            self._sync_edit_menu_states()
            if missing_labels:
                msg = f"All {len(missing_labels)} file(s) referenced by '{ws_path.name}' were not found on disk."
                self.logger.warning("Workspace", msg)
                messagebox.showwarning("Missing Project Files", msg, parent=self)
                self.lbl_status.config(text=msg)
            return True

        # Safeguard 1 & 2: Match active_file against rel_path & abs_path, then apply cursor AFTER activation
        target_active = match_active_file(session.active_file, ws_dir, resolved_entries)
        if target_active is None:
            target_active = opened_entries[0][1]
        self.open_file(target_active, refresh_ui=False)
        if vars(self).get("subtitle_session"):
            self.subtitle_session.index = max(0, min(session.active_box_idx, len(self.subtitle_session.doc.rows) - 1))

        if self.current_doc and self.current_doc.boxes:
            self.current_box_idx = max(0, min(session.active_box_idx, len(self.current_doc.boxes) - 1))
        else:
            self.current_box_idx = 0
        self.is_box0_active = bool(session.is_box0_active)

        active_key = self._find_open_doc_key(target_active)
        if active_key is not None and active_key in self.open_documents:
            self._locked_box_uids = set(self.open_documents[active_key].get("locked_box_uids", set()))
            self._resync_box_indices_from_uids()

        # Safeguard 4: Sync view, header title, and scope UI controls together
        self._update_top_header_title()
        self._sync_scope_widgets()
        self._update_views()
        self._refresh_opened_files_list()
        self._dirty_state_changed()
        self._sync_edit_menu_states()

        notices: List[str] = []
        if missing_labels:
            notices.append(f"Missing file(s) skipped ({len(missing_labels)}): " + ", ".join(missing_labels[:5]))
        if unresolved_notices:
            notices.append("Unresolved Translation Locks (not transferred): " + "; ".join(unresolved_notices))
        if notices:
            full_notice = "\n".join(notices)
            self.logger.warning("Workspace", full_notice)
            messagebox.showwarning("Project Open Notice", full_notice, parent=self)

        self._current_project_path = ws_path
        self.last_project_dir = ws_path.parent
        self.lbl_status.config(text=f"Opened project '{ws_path.name}' ({len(opened_entries)} file(s)).")
        return True

    # -------------------------------------------------------------------------
    # Right-Click Context Menus & External Editor Launching (#4D)
    # -------------------------------------------------------------------------
    # -------------------------------------------------------------------------
    # Datamine Tool Launcher (#4C)
    # -------------------------------------------------------------------------
    # -------------------------------------------------------------------------
    # Folders & Files Configuration Dialog (#4B)
    # -------------------------------------------------------------------------
    # -------------------------------------------------------------------------
    # Translator Suite Callbacks & Handlers (#4A, #16, #17)
    # -------------------------------------------------------------------------
    def on_open_mtl_settings(self) -> None:
        """Open the Machine Translation sources & configuration dialog."""
        MTLSettingsDialog(self)

    def on_open_ai_prompt_settings(self) -> None:
        """Open the AI / LLM translation prompt header and exporter dialog."""
        AIPromptSettingsDialog(self)


    # -------------------------------------------------------------------------
    # Docked Right-Side MTL Drawer — Dialogue Multi-Engine Stack (FEAT-12)
    # -------------------------------------------------------------------------
















    def _on_mtl_drawer_apply_engine(self, engine_name: str) -> bool:
        """Apply a card's scratchpad text to the active box (enforces lock, preserves whitespace)."""
        self._flush_quick_edit_session(sync_from_widget=False)
        active = self._get_mtl_drawer_active_box()
        if active is None:
            self.show_toast("Select a dialogue box before applying translation.")
            return False
        b_idx, old_box = active

        if self.is_box_locked(b_idx):
            self.show_toast(f"🔒 Box {b_idx + 1} is locked against translation.")
            if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
                self.lbl_status.config(text=f"Box {b_idx + 1} is locked against translation.")
            return False

        card = self._mtl_drawer_cards.get(engine_name)
        if not card or not card["scratchpad"].winfo_exists():
            return False

        if engine_name == "XUAT Cache":
            from ui.xuat_cache import card_valid
            if not card_valid(self, old_box, card):
                self.show_toast("Refresh and resolve the XUAT source first.")
                return False
        else:
            from ui.xuat_cache import external_card_valid, external_gated, lookup, usable
            if external_gated(self) and not external_card_valid(self, old_box, card):
                if not usable(self):
                    self.show_toast("Refresh XUAT Cache before applying external translation.")
                elif lookup(self, old_box).rows:
                    self.show_toast("XUAT matched. Refresh and apply from XUAT Cache.")
                else:
                    self.show_toast("XUAT changed. Refresh and re-translate first.")
                return False

        new_text = card["scratchpad"].get("1.0", "end-1c")
        old_sp = old_box.speaker
        old_tx = old_box.clean_text
        box_uid = _get_box_uid(old_box)
        old_segs = [s.text for s in old_box.segs]

        try:
            self.current_doc.inject_box(b_idx, old_sp, new_text)
        except Exception as exc:
            self.logger.exception(f"MTL drawer apply failed for box {b_idx}:", exc)
            self.set_status(f"Error applying translation to Box #{b_idx + 1}: {exc}", is_error=True)
            return False

        new_segs = [s.text for s in self.current_doc.boxes[b_idx].segs]
        self.undo_journal.record(
            BoxEditDelta(
                box_index=b_idx,
                old_speaker=old_sp,
                new_speaker=old_sp,
                old_text=old_tx,
                new_text=new_text,
                file_path=str(self.current_file_path) if self.current_file_path else "",
                box_uid=box_uid,
                source="mtl",
                old_seg_texts=old_segs,
                new_seg_texts=new_segs,
            )
        )
        self._modified_boxes.add(b_idx)
        self._track_modified_box_uid(b_idx)
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
        self.show_toast(f"✓ Applied {engine_name} translation to Box {b_idx + 1}")
        return True

    # -------------------------------------------------------------------------
    # Docked Right-Side MTL Drawer — All Script Mode Helpers (FEAT-13)
    # -------------------------------------------------------------------------





    def _cancel_mtl_all_batch(self) -> None:
        """Cooperatively cancel any in-flight All Script Translate All batch and shut down its executor.

        Note: Blocking urllib socket reads already in flight cannot always be forcefully killed
        mid-flight; pending queued items abort immediately, no new requests start, and any late
        in-flight reply is discarded by batch_gen/doc_id/req_seq guards on arrival.
        """
        old_gen = getattr(self, "_mtl_all_batch_gen", 0)
        self._mtl_all_batch_gen = old_gen + 1
        if hasattr(self, "_mtl_batch_pending"):
            self._mtl_batch_pending.pop(old_gen, None)
        for ctx_key, status in getattr(self, "_mtl_all_statuses", {}).items():
            if status == "translating":
                cached_result = getattr(self, "_mtl_all_results", {}).get(ctx_key)
                self._mtl_all_statuses[ctx_key] = (
                    "ready" if isinstance(cached_result, str) and cached_result.strip() else "empty"
                )
        if getattr(self, "_mtl_drawer_mode", "dialogue") == "all_script":
            try:
                self._refresh_mtl_all_script_view(
                    preserve_scroll=True,
                    reload_scratchpad=False,
                )
            except Exception as exc:
                logger = getattr(self, "logger", None)
                if logger is not None:
                    logger.warning("MTL", f"Failed refreshing All Script view after batch cancellation: {exc}")
        cancel_ev = getattr(self, "_mtl_all_batch_cancel", None)
        if cancel_ev is not None:
            try:
                cancel_ev.set()
            except Exception:
                pass
        executor = getattr(self, "_mtl_all_executor", None)
        if executor is not None:
            try:
                executor.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
            self._mtl_all_executor = None
        if (
            getattr(self, "_mtl_single_pending", 0) == 0
            and not any(getattr(self, "_mtl_batch_pending", {}).values())
            and getattr(self, "_mtl_drawer_queue", None) is not None
            and self._mtl_drawer_queue.empty()
            and getattr(self, "_mtl_drawer_poll_id", None) is not None
        ):
            try:
                self.after_cancel(self._mtl_drawer_poll_id)
            except tk.TclError:
                pass
            except Exception:
                pass
            self._mtl_drawer_poll_id = None






    def _on_mtl_all_script_apply_selected(self) -> bool:
        """Apply scratchpad text to the selected box by box.uid (enforces lock, preserves whitespace)."""
        self._flush_quick_edit_session(sync_from_widget=False)
        self._flush_mtl_all_scratchpad()
        doc = getattr(self, "current_doc", None)
        if not doc or not doc.boxes:
            self.show_toast("Open a story document first.")
            return False
        found = self._find_box_index_by_uid(getattr(self, "_mtl_all_selected_uid", None))
        if found is None:
            self.show_toast("Select a box before applying translation.")
            return False
        b_idx, old_box = found
        if self.is_box_locked(b_idx):
            self.show_toast(f"🔒 Box {b_idx + 1} is locked against translation.")
            return False

        all_eng = self.var_mtl_all_engine.get() if vars(self).get("var_mtl_all_engine") is not None else None
        if all_eng == "XUAT Cache":
            from ui.xuat_cache import valid
            if (self._mtl_all_last_ctx != self._mtl_all_ctx_key(_get_box_uid(old_box), "XUAT Cache")
                    or not valid(self, old_box)):
                self.show_toast("Refresh and resolve the selected XUAT source first.")
                return False
        elif all_eng is not None:
            from ui.xuat_cache import all_result_valid, external_gated, lookup, usable
            ctx_key = self._mtl_all_ctx_key(_get_box_uid(old_box), all_eng)
            if external_gated(self) and not all_result_valid(
                self,
                old_box,
                ctx_key,
                allow_untracked=True,
                allow_manual_override=True,
            ):
                if not usable(self):
                    self.show_toast("Refresh XUAT Cache before applying external translation.")
                elif lookup(self, old_box).rows:
                    self.show_toast("XUAT matched. Refresh and apply from XUAT Cache.")
                else:
                    self.show_toast("XUAT changed. Refresh and re-translate first.")
                return False
        new_text = self.txt_mtl_all_scratchpad.get("1.0", "end-1c")
        old_sp = old_box.speaker
        old_tx = old_box.clean_text
        box_uid = _get_box_uid(old_box)
        old_segs = [s.text for s in old_box.segs]

        try:
            doc.inject_box(b_idx, old_sp, new_text)
        except Exception as exc:
            self.logger.exception(f"All Script Apply Selected failed for box {b_idx}:", exc)
            self.set_status(f"Error applying translation to Box #{b_idx + 1}: {exc}", is_error=True)
            return False

        new_segs = [s.text for s in doc.boxes[b_idx].segs]
        self.undo_journal.record(
            BoxEditDelta(
                box_index=b_idx,
                old_speaker=old_sp,
                new_speaker=old_sp,
                old_text=old_tx,
                new_text=new_text,
                file_path=str(self.current_file_path) if self.current_file_path else "",
                box_uid=box_uid,
                source="mtl",
                old_seg_texts=old_segs,
                new_seg_texts=new_segs,
            )
        )
        self._modified_boxes.add(b_idx)
        self._track_modified_box_uid(b_idx)
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
        self.show_toast(f"✓ Applied translation to Box {b_idx + 1}")
        return True

    def _on_mtl_all_script_translate_all(self, *, verified_misses=None) -> None:
        """Batch-translate all unlocked, non-empty boxes using bounded workers + finite pending backpressure (BUG-02)."""
        doc = getattr(self, "current_doc", None)
        if not doc or not doc.boxes:
            self.show_toast("Open a story document to translate.")
            return
        eng = self.var_mtl_all_engine.get()

        if eng != "XUAT Cache":
            from ui.mixins.mtl_drawer import _check_offline_engine_readiness, _engine_display_label

            readiness = _check_offline_engine_readiness(self, eng)
            if readiness is not None:
                short_st, detail = readiness
                if hasattr(self, "show_toast"):
                    self.show_toast(f"{_engine_display_label(eng)}: {short_st} — configure and save in MTL Settings.")
                if hasattr(self, "lbl_status") and hasattr(self.lbl_status, "winfo_exists") and self.lbl_status.winfo_exists():
                    self.lbl_status.config(text=detail)
                return

        if verified_misses is None and (eng == "XUAT Cache" or self.mtl_config.use_xuat_cache):
            from ui.xuat_cache import refresh
            self._cancel_mtl_all_batch()
            targets = [(i, box) for i, box in enumerate(doc.boxes) if not self.is_box_locked(i)]

            if eng == "XUAT Cache":
                refresh(self, targets, batch=self._mtl_all_batch_gen)
                return

            def ready(status, message, decisions):
                if getattr(self, "_destroyed", False) or eng != self.var_mtl_all_engine.get():
                    return
                if status != "success":
                    self.show_toast(message)
                    return
                misses = {i: match for i, (match, _) in decisions.items() if not match.rows}
                if len(misses) != len(decisions):
                    self.show_toast("Matched boxes are available under XUAT Cache.")
                if misses:
                    self._on_mtl_all_script_translate_all(verified_misses=misses)

            refresh(self, targets, batch=self._mtl_all_batch_gen, on_terminal=ready)
            return

        generation = vars(self).get("_xuat_index_cancel") if verified_misses is not None else None
        request_path, request_batch = self.current_file_path, self._mtl_all_batch_gen
        if eng in self._MTL_DRAWER_PAID_ENGINES:
            from ui.xuat_cache import cached_external
            uncached_count = 0
            for idx, box in enumerate(doc.boxes):
                if verified_misses is not None and idx not in verified_misses:
                    continue
                if self.is_box_locked(idx) or self._is_mtl_empty_or_punct(box.clean_text):
                    continue
                if cached_external(self, eng, _hash_mtl_source(box.clean_text), box) is None:
                    uncached_count += 1
            if uncached_count > 0:
                ok = messagebox.askyesno(
                    "Confirm Paid API Batch Call",
                    f"Translate All will call paid API '{eng}' for {uncached_count} uncached box(es).\n\nContinue?",
                    parent=self,
                )
                if not ok:
                    return

        if verified_misses is not None:
            from ui.xuat_cache import lookup, usable
            if (self.current_doc is not doc or self.current_file_path != request_path
                    or request_batch != self._mtl_all_batch_gen or not usable(self)
                    or (generation and generation.is_set())
                    or eng != self.var_mtl_all_engine.get()
                    or any(match.rows or i >= len(doc.boxes) or lookup(self, doc.boxes[i]) != match
                           for i, match in verified_misses.items())):
                return
        else:
            self._cancel_mtl_all_batch()
        batch_cancel = threading.Event()
        self._mtl_all_batch_cancel = batch_cancel
        batch_gen = self._mtl_all_batch_gen

        file_p_str = str(self.current_file_path or "")
        doc_id = id(doc)
        xuat_cache = getattr(self, "xuat_entries", None)
        base_cfg = MTLConfig.from_dict(self.mtl_config.to_dict())
        base_cfg.active_engine = eng
        base_cfg.use_xuat_cache = eng == "XUAT Cache"
        base_cfg.protect_tags = True

        from ui.xuat_cache import cached_external, external_gated, external_miss_decision, record_all_result
        gated = external_gated(self)
        tasks: List[Tuple[str, Tuple[Any, ...]]] = []
        for idx, box in enumerate(doc.boxes):
            if verified_misses is not None and idx not in verified_misses:
                continue
            b_uid = _get_box_uid(box)
            ctx = self._mtl_all_ctx_key(b_uid, eng)
            orig_text = box.clean_text
            if self.is_box_locked(idx):
                self._mtl_all_statuses[ctx] = "locked"
                continue
            if self._is_mtl_empty_or_punct(orig_text):
                self._mtl_all_statuses[ctx] = "empty"
                continue
            src_hash = _hash_mtl_source(orig_text)
            cached_val = cached_external(self, eng, src_hash, box)
            if cached_val is not None:
                self._mtl_all_results[ctx] = cached_val
                record_all_result(
                    self,
                    ctx,
                    external_miss_decision(self, box) if gated else ("ungated",),
                )
                self._mtl_all_statuses[ctx] = "ready"
                continue

            miss_decision = None
            if gated:
                miss_decision = external_miss_decision(self, box)
                if miss_decision is None:
                    self._mtl_all_statuses[ctx] = "empty"
                    continue

            self._mtl_all_statuses[ctx] = "translating"
            self._mtl_drawer_req_seq += 1
            req_seq = self._mtl_drawer_req_seq
            self._mtl_all_req_seqs[(b_uid, eng)] = req_seq
            req_meta = (file_p_str, doc_id, b_uid, src_hash, req_seq, eng, "all_script", batch_gen)
            if gated:
                req_meta += (self._xuat_index_seq, miss_decision)
            tasks.append((orig_text, req_meta))

        if tasks:
            self._mtl_batch_pending[batch_gen] = self._mtl_batch_pending.get(batch_gen, 0) + len(tasks)
            out_q = self._mtl_drawer_queue
            use_monkeypatched_async = translate_async is not _ORIG_TRANSLATE_ASYNC
            self_vars = vars(self) if hasattr(self, "__dict__") else {}
            plugin_runtime = self_vars.get("_mtl_plugin_runtime")
            prov_rev = self_vars.get("_mtl_provider_rev", 0)
            req_revs = self_vars.get("_mtl_drawer_req_revs")
            if isinstance(req_revs, dict):
                for _orig_t, _rmeta in tasks:
                    req_revs[_rmeta[4]] = prov_rev
            pending_sem = threading.Semaphore(8)  # Finite pending-work bound (never 100s of queued Futures)
            worker_local = threading.local()

            def _run_one(orig_text: str, req_meta: Tuple[Any, ...]) -> None:
                try:
                    if batch_cancel.is_set():
                        return
                    count = getattr(worker_local, "count", 0)
                    delay = float(getattr(base_cfg, "rate_limit_delay", 0.0) or 0.0)
                    if count > 0 and delay > 0.0:
                        if batch_cancel.wait(delay):
                            return
                    worker_local.count = count + 1
                    if generation and generation.is_set():
                        out_q.put(("error", req_meta, "XUAT request superseded"))
                        return
                    if use_monkeypatched_async:
                        t = _call_with_supported_kwargs(
                            translate_async,
                            orig_text,
                            base_cfg,
                            out_queue=out_q,
                            metadata=req_meta,
                            xuat_cache=xuat_cache,
                            cancel_event=batch_cancel,
                            plugin_runtime=plugin_runtime,
                        )
                        if isinstance(t, threading.Thread) and t.is_alive():
                            t.join()
                    else:
                        engine = _call_with_supported_kwargs(MTLEngine, base_cfg, plugin_runtime=plugin_runtime)
                        res = _call_with_supported_kwargs(
                            engine.translate,
                            orig_text,
                            config=base_cfg,
                            xuat_cache=xuat_cache,
                            cancel_event=batch_cancel,
                            plugin_runtime=plugin_runtime,
                        )
                        if not batch_cancel.is_set():
                            out_q.put(("success", req_meta, res))
                except RequestCancelledError:
                    return
                except Exception as exc:
                    if not batch_cancel.is_set():
                        out_q.put(("error", req_meta, str(exc)))
                finally:
                    pending_sem.release()

            worker_logger = getattr(self, "logger", None)

            class _DaemonMTLPool:
                """Lightweight daemon-thread worker pool replacing ThreadPoolExecutor (MAP-004)."""

                def __init__(self, max_workers: int, cancel_ev: threading.Event):
                    self._q: queue.Queue = queue.Queue(maxsize=max_workers * 4)
                    self._batch_cancel = cancel_ev
                    self._shutdown_ev = threading.Event()
                    self._cancel_ev = threading.Event()
                    self._workers: List[threading.Thread] = []
                    for i in range(max_workers):
                        t = threading.Thread(
                            target=self._worker_loop,
                            name=f"MisoraMTLAll-{i}",
                            daemon=True,
                        )
                        t.start()
                        self._workers.append(t)

                def _worker_loop(self) -> None:
                    while not self._cancel_ev.is_set():
                        if self._shutdown_ev.is_set() and self._q.empty():
                            break
                        try:
                            fn, args = self._q.get(timeout=0.05)
                        except queue.Empty:
                            if self._shutdown_ev.is_set():
                                break
                            continue
                        if self._cancel_ev.is_set():
                            break
                        try:
                            fn(*args)
                        except Exception as exc:
                            if worker_logger is not None:
                                worker_logger.exception("Unexpected MTL All Script worker failure:", exc)
                            req_meta = args[1] if len(args) > 1 else None
                            if not self._batch_cancel.is_set() and isinstance(req_meta, tuple):
                                out_q.put(("error", req_meta, str(exc)))

                def submit(self, fn: Any, *args: Any) -> None:
                    if self._shutdown_ev.is_set() or self._cancel_ev.is_set():
                        raise RuntimeError("Pool is shut down")
                    while not self._shutdown_ev.is_set() and not self._cancel_ev.is_set():
                        try:
                            self._q.put((fn, args), timeout=0.05)
                            return
                        except queue.Full:
                            continue
                    raise RuntimeError("Pool is shut down")

                def shutdown(self, wait: bool = False, cancel_futures: bool = False) -> None:
                    self._shutdown_ev.set()
                    if cancel_futures:
                        self._cancel_ev.set()
                        while not self._q.empty():
                            try:
                                self._q.get_nowait()
                            except queue.Empty:
                                break
                    if wait:
                        for t in self._workers:
                            if t.is_alive():
                                t.join(timeout=1.0)

            executor = _DaemonMTLPool(max_workers=3, cancel_ev=batch_cancel)
            self._mtl_all_executor = executor  # type: ignore[assignment]

            def _dispatch_loop() -> None:
                try:
                    for orig_text, req_meta in tasks:
                        if batch_cancel.is_set():
                            break
                        while not pending_sem.acquire(timeout=0.05):
                            if batch_cancel.is_set():
                                return
                        if batch_cancel.is_set():
                            pending_sem.release()
                            break
                        try:
                            executor.submit(_run_one, orig_text, req_meta)
                        except RuntimeError:
                            pending_sem.release()
                            break
                finally:
                    try:
                        executor.shutdown(wait=False, cancel_futures=batch_cancel.is_set())
                    except Exception:
                        pass
                    if getattr(self, "_mtl_all_executor", None) is executor:
                        self._mtl_all_executor = None

            threading.Thread(target=_dispatch_loop, name="MisoraMTLDispatcher", daemon=True).start()
            if self._mtl_drawer_poll_id is None and self.winfo_exists():
                self._mtl_drawer_poll_id = self.after(50, self._poll_mtl_drawer_queue)

        self._refresh_mtl_all_script_view(preserve_scroll=True)

    def _on_mtl_all_script_apply_all(self) -> int:
        """Apply all ready/edited translations to unlocked boxes in one Undo batch."""
        self._flush_quick_edit_session(sync_from_widget=False)
        self._flush_mtl_all_scratchpad()
        doc = getattr(self, "current_doc", None)
        if not doc or not doc.boxes:
            self.show_toast("Open a story document first.")
            return 0
        eng = self.var_mtl_all_engine.get()

        from ui.xuat_cache import all_result_valid, cached_external, valid
        candidates: List[Tuple[Any, str]] = []
        for idx, box in enumerate(doc.boxes):
            if self.is_box_locked(idx):
                continue
            b_uid = _get_box_uid(box)
            ctx = self._mtl_all_ctx_key(b_uid, eng)
            st = self._mtl_all_statuses.get(ctx)
            if st in ("locked", "translating", "error"):
                continue
            tr_text = self._mtl_all_results.get(ctx)
            if eng == "XUAT Cache":
                if not valid(self, box):
                    continue
            elif tr_text is not None:
                if not all_result_valid(self, box, ctx):
                    continue
            else:
                src_hash = _hash_mtl_source(box.clean_text)
                tr_text = cached_external(self, eng, src_hash, box)
            if tr_text is None or tr_text == "":
                continue
            candidates.append((b_uid, tr_text))

        if not candidates:
            self.show_toast("No ready translations to apply.")
            return 0

        applied_count = 0
        self.undo_journal.begin_batch("MTL Apply All")
        try:
            for b_uid, new_text in candidates:
                found = self._find_box_index_by_uid(b_uid)
                if found is None:
                    continue
                b_idx, old_box = found
                if self.is_box_locked(b_idx):
                    continue
                old_sp = old_box.speaker
                old_tx = old_box.clean_text
                old_segs = [s.text for s in old_box.segs]
                try:
                    doc.inject_box(b_idx, old_sp, new_text)
                except Exception as exc:
                    self.logger.exception(f"MTL Apply All failed for box {b_idx}:", exc)
                    continue
                new_segs = [s.text for s in doc.boxes[b_idx].segs]
                self.undo_journal.record(
                    BoxEditDelta(
                        box_index=b_idx,
                        old_speaker=old_sp,
                        new_speaker=old_sp,
                        old_text=old_tx,
                        new_text=new_text,
                        file_path=str(self.current_file_path) if self.current_file_path else "",
                        box_uid=b_uid,
                        source="mtl",
                        old_seg_texts=old_segs,
                        new_seg_texts=new_segs,
                    )
                )
                self._modified_boxes.add(b_idx)
                self._track_modified_box_uid(b_idx)
                applied_count += 1
        finally:
            self.undo_journal.end_batch()

        if applied_count > 0:
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()
            self.show_toast(f"✓ Applied {eng} translations to {applied_count} box(es)")
        else:
            self.show_toast("No translations were applied.")
        return applied_count

    def on_translate_current_box(self) -> None:
        """Translate the dialogue in the active box using configured active engine (F8 / Rule 15 / BUG-27)."""
        if getattr(self, "is_box0_active", False):
            notice = "F8 translation is unavailable while Box 0 metadata is active. Select a dialogue box first."
            self.show_toast(notice)
            self.lbl_status.config(text=notice)
            return
        if not self.current_doc or not self.current_doc.boxes:
            self.show_toast("No story document loaded")
            return
        b_idx = self.current_box_idx
        if b_idx < 0 or b_idx >= len(self.current_doc.boxes):
            return
        if self.is_box_locked(b_idx):
            self.show_toast(f"🔒 Box {b_idx + 1} is locked against translation edits.")
            return
        box = self.current_doc.boxes[b_idx]
        raw_text = box.clean_text
        if not raw_text.strip():
            self.show_toast("Current box has no text to translate")
            return
        orig_text = raw_text if self.mtl_config.active_engine == "ATLAS V14 (32-bit Bridge)" else raw_text.strip()

        cfg = MTLConfig.from_dict(self.mtl_config.to_dict())
        engine_name = cfg.active_engine
        self.show_toast(f"Translating Box {b_idx + 1} with {engine_name}...")
        self.lbl_status.config(text=f"Translating Box {b_idx + 1} with {engine_name}...")

        b_uid = _get_box_uid(box)
        doc_id = id(self.current_doc)
        file_path_str = str(self.current_file_path or "")
        src_hash = _hash_mtl_source(raw_text)
        self._mtl_request_seq += 1
        req_seq = self._mtl_request_seq
        req_meta = (file_path_str, doc_id, b_uid, src_hash, req_seq)

        self_vars = vars(self) if hasattr(self, "__dict__") else {}
        prev_ev = self_vars.get("_mtl_box_cancel_event")
        if prev_ev is not None:
            try:
                prev_ev.set()
            except Exception:
                pass
        cancel_ev = threading.Event()
        self._mtl_box_cancel_event = cancel_ev
        plugin_runtime = self_vars.get("_mtl_plugin_runtime")
        req_revs = self_vars.get("_mtl_box_req_revs")
        if isinstance(req_revs, dict):
            req_revs[req_seq] = self_vars.get("_mtl_provider_rev", 0)

        mtl_q = self._mtl_queue

        def on_success(result: str):
            mtl_q.put(("box_success", req_meta, result, engine_name))

        def on_error(err: str):
            mtl_q.put(("box_error", req_meta, str(err), engine_name))

        def on_cancel():
            mtl_q.put(("box_cancelled", req_meta, "", engine_name))

        def dispatch():
            # The UI already checked the registered key. Do not look up edited text again.
            cfg.use_xuat_cache = False
            self._mtl_pending = getattr(self, "_mtl_pending", 0) + 1
            _call_with_supported_kwargs(
                translate_async,
                orig_text,
                cfg,
                on_success=on_success,
                on_error=on_error,
                xuat_cache=None,
                cancel_event=cancel_ev,
                plugin_runtime=plugin_runtime,
                on_cancel=on_cancel,
            )
            if getattr(self, "_mtl_poll_job", None) is None and self.winfo_exists():
                self._mtl_poll_job = self.after(50, self._poll_mtl_queue)

        if engine_name != "XUAT Cache" and not cfg.use_xuat_cache:
            dispatch()
            return

        from ui.xuat_cache import refresh

        def resolved(status, message, decisions):
            nonlocal req_meta
            if getattr(self, "_destroyed", False) or req_seq != self._mtl_request_seq:
                return
            if status != "success":
                self.lbl_status.config(text=message)
                return
            if (engine_name != self.mtl_config.active_engine or b_idx != self.current_box_idx
                    or self.is_box_locked(b_idx) or self.is_box0_active):
                self.lbl_status.config(text="Translation target changed. Retry F8.")
                return
            match, row = decisions[b_idx]
            req_meta += (self._xuat_index_seq, match)
            if not match.rows and engine_name != "XUAT Cache":
                dispatch()
                return
            if row is None or not row.value:
                self.show_toast("No resolved XUAT translation.")
                self.lbl_status.config(text="No resolved XUAT translation.")
                return
            self._mtl_pending += 1
            mtl_q.put(("box_success", req_meta, row.value, "XUAT Cache"))
            if self._mtl_poll_job is None:
                self._mtl_poll_job = self.after(50, self._poll_mtl_queue)

        refresh(self, [(b_idx, box)], on_terminal=resolved)

    def _poll_mtl_queue(self) -> None:
        """Poll queued machine translation results on the main UI thread (Rule 15 / BUG-27 / BONUS-03)."""
        self._mtl_poll_job = None
        if not self.winfo_exists() or getattr(self, "_destroyed", False):
            return

        try:
            while True:
                msg = self._mtl_queue.get_nowait()
                try:
                    self._mtl_pending = max(0, getattr(self, "_mtl_pending", 0) - 1)
                    kind = msg[0]
                    if kind in ("box_success", "success"):
                        if kind == "box_success":
                            _, req_meta, result, engine_name = msg
                        else:
                            _, req_meta, result = msg
                            engine_name = self.mtl_config.active_engine
                        file_path_str, doc_id, b_uid, src_hash, req_seq = req_meta[:5]
                        req_revs = vars(self).get("_mtl_box_req_revs") if hasattr(self, "__dict__") else None
                        req_rev = req_revs.pop(req_seq, None) if isinstance(req_revs, dict) else None
                        cur_rev = vars(self).get("_mtl_provider_rev", 0) if hasattr(self, "__dict__") else 0
                        if req_rev is not None and req_rev != cur_rev:
                            continue

                        # Identity guard 1: Verify active document has not changed
                        if not self.current_doc or id(self.current_doc) != doc_id:
                            self.logger.info("MTL", f"Discarded stale MTL result for doc_id {doc_id} (active doc switched)")
                            continue
                        if str(self.current_file_path or "") != file_path_str:
                            self.logger.info("MTL", f"Discarded stale MTL result for path {file_path_str} (path changed)")
                            continue

                        # Identity guard 2: Re-resolve target box by box_uid
                        found_idx = None
                        if b_uid is not None and b_uid != 0:
                            for idx, b in enumerate(self.current_doc.boxes):
                                if _get_box_uid(b) == b_uid:
                                    found_idx = idx
                                    break
                        if found_idx is None:
                            self.logger.info("MTL", f"Discarded stale MTL result: box_uid {b_uid} not found in document")
                            continue

                        # Identity guard 3: Re-verify source text has not changed in flight
                        target_box = self.current_doc.boxes[found_idx]
                        from ui.xuat_cache import external_gated, lookup, usable
                        if len(req_meta) > 5:
                            if (not usable(self) or req_seq != self._mtl_request_seq
                                    or req_meta[5:] != (self._xuat_index_seq, lookup(self, target_box))):
                                continue
                        elif external_gated(self):
                            continue
                        curr_hash = _hash_mtl_source(target_box.clean_text)
                        if curr_hash != src_hash:
                            self.logger.info("MTL", f"Discarded stale MTL result: source text for box {found_idx + 1} changed in flight")
                            continue

                        # Identity guard 4: Re-verify box is not locked against edits
                        if self.is_box_locked(found_idx):
                            self.logger.info("MTL", f"Discarded MTL result: box {found_idx + 1} is locked")
                            continue

                        # Identity guard 5: Re-verify monotonic request sequence
                        min_seq = vars(self).get("_mtl_min_request_seq", 0) if hasattr(self, "__dict__") else 0
                        latest_seq = max(self._latest_applied_mtl_seq.get(b_uid, 0), min_seq)
                        if req_seq < latest_seq:
                            self.logger.info("MTL", f"Discarded superseded MTL seq {req_seq} < {latest_seq} for box {b_uid}")
                            continue

                        # Mutate AST first (S07 / BUG-13 mutate-before-undo)
                        self._flush_quick_edit_session(sync_from_widget=False)
                        old_speaker = target_box.speaker
                        old_text = target_box.clean_text
                        old_segs = [s.text for s in target_box.segs]
                        try:
                            self.current_doc.inject_box(found_idx, old_speaker, result)
                        except Exception as exc:
                            self.logger.warning(
                                "MTL",
                                f"Failed applying translation to Box {found_idx + 1}: {exc}",
                            )
                            notice = f"Translation result could not be applied: {exc}"
                            self.show_toast(notice)
                            self.lbl_status.config(text=notice)
                            continue
                        updated_idx = _resolve_edited_box_index(self.current_doc.boxes, b_uid, found_idx)
                        if updated_idx is None:
                            self.logger.warning("MTL", f"Box {b_uid} disappeared after injection, skipping undo record")
                            continue
                        found_idx = updated_idx
                        new_box = self.current_doc.boxes[found_idx]
                        new_segs = [s.text for s in new_box.segs]

                        self.undo_journal.record(
                            BoxEditDelta(
                                box_index=found_idx,
                                old_speaker=old_speaker,
                                new_speaker=old_speaker,
                                old_text=old_text,
                                new_text=new_box.clean_text,
                                file_path=str(self.current_file_path) if self.current_file_path else "",
                                box_uid=b_uid,
                                source="mtl",
                                old_seg_texts=old_segs,
                                new_seg_texts=new_segs,
                            )
                        )
                        self._latest_applied_mtl_seq[b_uid] = req_seq
                        self._modified_boxes.add(found_idx)
                        self._track_modified_box_uid(found_idx)
                        self._mark_document_dirty(self.current_file_path)
                        self._dirty_state_changed()
                        self._update_views()
                        self.show_toast(f"✓ Translated Box {found_idx + 1} via {engine_name}")
                        self.lbl_status.config(text=f"Box {found_idx + 1} translated via {engine_name}")

                    elif kind in ("box_error", "error"):
                        if kind == "box_error":
                            _, req_meta, err_str, engine_name = msg
                        else:
                            _, req_meta, err_str = msg
                            engine_name = self.mtl_config.active_engine
                        file_path_str, doc_id, b_uid, src_hash, req_seq = req_meta[:5]
                        req_revs = vars(self).get("_mtl_box_req_revs") if hasattr(self, "__dict__") else None
                        req_rev = req_revs.pop(req_seq, None) if isinstance(req_revs, dict) else None
                        cur_rev = vars(self).get("_mtl_provider_rev", 0) if hasattr(self, "__dict__") else 0
                        if req_rev is not None and req_rev != cur_rev:
                            self.logger.info("MTL", f"Discarded superseded MTL error seq {req_seq} (provider changed)")
                            continue
                        from ui.xuat_cache import external_gated
                        min_seq = vars(self).get("_mtl_min_request_seq", 0) if hasattr(self, "__dict__") else 0
                        if (req_seq != self._mtl_request_seq
                                or req_seq < min_seq
                                or (len(req_meta) > 5 and req_meta[5] != self._xuat_index_seq)
                                or (len(req_meta) <= 5 and external_gated(self))):
                            self.logger.info("MTL", f"Discarded superseded MTL error seq {req_seq} for box {b_uid}")
                            continue
                        if self.current_doc and id(self.current_doc) == doc_id:
                            self.logger.error("MTL", f"Translation failed via {engine_name}: {err_str}")
                            self.show_toast(f"❌ Translation failed: {err_str}")
                            self.lbl_status.config(text=f"Translation failed: {err_str}")

                    elif kind == "box_cancelled":
                        req_meta = msg[1] if len(msg) > 1 and isinstance(msg[1], tuple) else ()
                        if len(req_meta) >= 5:
                            req_revs = vars(self).get("_mtl_box_req_revs") if hasattr(self, "__dict__") else None
                            if isinstance(req_revs, dict):
                                req_revs.pop(req_meta[4], None)
                except Exception as exc:
                    self.logger.exception("MTL", exc)

        except queue.Empty:
            pass
        finally:
            if (
                (getattr(self, "_mtl_pending", 0) > 0 or not self._mtl_queue.empty())
                and self.winfo_exists()
                and not getattr(self, "_destroyed", False)
            ):
                self._mtl_poll_job = self.after(50, self._poll_mtl_queue)

    def on_batch_translate(self) -> None:
        """Open automated batch translation dialog."""
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
            return
        BatchTranslateDialog(self)

    # -------------------------------------------------------------------------
    # Canonical Glossary v4 Host Integration (Default-OFF)
    # -------------------------------------------------------------------------
    def _new_doc_lifetime_id(self) -> str:
        seq = _safe_host_attr(self, "_doc_lifetime_seq", None)
        if seq is None:
            seq = itertools.count(1)
            self._doc_lifetime_seq = seq
        return f"doc-{next(seq)}"

    def _get_glossary_config(self) -> GlossaryConfig:
        cfg = _safe_host_attr(self, "glossary_config", None)
        return cfg if isinstance(cfg, GlossaryConfig) else GlossaryConfig()

    def _is_glossary_armed(self) -> bool:
        get_cfg = _safe_host_attr(self, "_get_glossary_config", None)
        cfg = get_cfg() if callable(get_cfg) else MisoraApp._get_glossary_config(self)
        return bool(cfg.is_armed) if isinstance(cfg, GlossaryConfig) else False

    def _get_glossary_store(self) -> Optional[GlossarySessionStore]:
        store = _safe_host_attr(self, "_glossary_store", None)
        return store if isinstance(store, GlossarySessionStore) else None

    def _invalidate_glossary_lifetime(self, lifetime_id: Optional[str]) -> None:
        if not lifetime_id:
            return
        store = self._get_glossary_store()
        if store is not None:
            store.invalidate_document(str(lifetime_id))

    def _invalidate_doc_glossary_by_path(
        self,
        file_path: Optional[Union[str, Path]],
        *,
        reassign_active: bool = False,
    ) -> None:
        if not file_path:
            return
        cur_active = _safe_host_attr(self, "_active_doc_lifetime_id", "")
        is_cur = False
        cur_fp = _safe_host_attr(self, "current_file_path", None)
        if cur_fp:
            try:
                is_cur = self._norm_meta_path_key(file_path) == self._norm_meta_path_key(cur_fp)
            except Exception:
                is_cur = False
        if is_cur and cur_active:
            self._invalidate_glossary_lifetime(cur_active)
            if reassign_active:
                new_id = self._new_doc_lifetime_id()
                self._active_doc_lifetime_id = new_id
            else:
                new_id = ""
                self._active_doc_lifetime_id = ""
        else:
            new_id = self._new_doc_lifetime_id() if reassign_active else ""

        open_docs = _safe_host_attr(self, "open_documents", None)
        if isinstance(open_docs, dict):
            find_key = _safe_host_attr(self, "_find_open_doc_key", None)
            open_k = find_key(file_path) if callable(find_key) else None
            if open_k is not None and open_k in open_docs and isinstance(open_docs[open_k], dict):
                old_id = open_docs[open_k].get("glossary_lifetime_id")
                self._invalidate_glossary_lifetime(old_id)
                if reassign_active:
                    open_docs[open_k]["glossary_lifetime_id"] = new_id or self._new_doc_lifetime_id()
                else:
                    open_docs[open_k]["glossary_lifetime_id"] = ""

    def _has_active_glossary_session(self) -> bool:
        if not self._is_glossary_armed():
            return False
        store = self._get_glossary_store()
        lt_id = _safe_host_attr(self, "_active_doc_lifetime_id", "")
        if store is None or not lt_id:
            return False
        gen = store.get_generation(lt_id)
        return gen is not None and bool(gen.remaining_target_uids)

    def _refresh_glossary_ui_surfaces(self) -> None:
        ai_panel = _safe_host_attr(self, "_ai_prompt_panel", None)
        if ai_panel is not None and callable(getattr(ai_panel, "refresh_glossary_status", None)):
            try:
                ai_panel.refresh_glossary_status()
            except Exception:
                pass
        modal = _safe_host_attr(self, "_options_modal", None)
        if modal is not None and callable(getattr(modal, "refresh_glossary_status", None)):
            try:
                modal.refresh_glossary_status()
            except Exception:
                pass

    def _commit_glossary_config(
        self,
        candidate: GlossaryConfig,
        *,
        parent: Optional[tk.Widget] = None,
    ) -> bool:
        """Transactional settings commit for GlossaryConfig (DL-01)."""
        if not isinstance(candidate, GlossaryConfig):
            return False
        prev = self._get_glossary_config()
        store = self._get_glossary_store()
        try:
            candidate.validate()
        except Exception as exc:
            messagebox.showerror(
                "Invalid Glossary v4 Directory",
                f"Could not accept the selected folder.\n\n{exc}\n\nPrevious settings are unchanged.",
                parent=parent or self,
            )
            return False

        if candidate != prev and store is not None and store.has_outstanding_sessions():
            ok_warn = messagebox.askyesno(
                "Glossary Session Warning",
                "Changing or disabling the Canonical Glossary will invalidate active glossary export sessions.\n\n"
                "Continue and save Glossary settings?",
                parent=parent or self,
            )
            if not ok_warn:
                return False

        if not self._save_user_prefs(silent=True, glossary_config_override=candidate):
            show_toast_fn = _safe_host_attr(self, "show_toast", None)
            if callable(show_toast_fn):
                show_toast_fn("Failed to save Glossary settings — previous settings preserved.", is_error=True)
            return False

        self.glossary_config = candidate
        if store is not None and candidate != prev:
            store.clear_all()
        self._glossary_last_load_status = "ready" if candidate.is_armed else "unchecked"
        self._glossary_last_error = ""

        self._refresh_glossary_ui_surfaces()
        state_lbl = candidate.runtime_state(_safe_host_attr(self, "_glossary_last_load_status", "unchecked"))
        show_toast_fn = _safe_host_attr(self, "show_toast", None)
        if callable(show_toast_fn):
            show_toast_fn(f"Glossary v4: {state_lbl}")
        return True

    def _on_toggle_glossary_from_panel(self, desired_enabled: bool) -> bool:
        prev = self._get_glossary_config()
        if desired_enabled and not prev.glossary_dir.strip():
            messagebox.showinfo(
                "Glossary v4 Folder Required",
                "Select the folder containing manifest.json in Options → MTL & XUAT Settings first.",
                parent=self,
            )
            self._refresh_glossary_ui_surfaces()
            return False
        candidate = GlossaryConfig(enabled=bool(desired_enabled), glossary_dir=prev.glossary_dir)
        return self._commit_glossary_config(candidate)

    def _guard_save_plain_text_xu003(self, content: str, file_path: Path) -> bool:
        if not self._is_glossary_armed():
            return True
        findings = scan_xu003_text(content or "", location="Plain text")
        if not findings:
            return True
        summary = format_xu003_summary(findings)
        logger = _safe_host_attr(self, "logger", None)
        if logger is not None:
            logger.error("Save Guard", f"Blocked plain-text save for '{file_path.name}' (XU003):\n{summary}")
        messagebox.showerror(
            "Save Blocked — Placeholder Leak (XU003)",
            f"Cannot save '{file_path.name}': unresolved glossary placeholder token(s) detected:\n\n{summary}",
            parent=self,
        )
        set_status_fn = _safe_host_attr(self, "set_status", None)
        if callable(set_status_fn):
            set_status_fn(f"Save blocked ({file_path.name}): leaked [[G_...]] placeholder token.", is_error=True)
        return False

    def _guard_save_story_xu003(
        self,
        doc: Any,
        file_path: Path,
        *,
        serialized_v2_text: Optional[str] = None,
    ) -> bool:
        if not self._is_glossary_armed():
            return True
        if getattr(doc, "doc_kind", None) == "movie_subtitle":
            return self._guard_save_plain_text_xu003("\n".join(row.text for row in doc.rows), file_path)
        findings = scan_story_doc_xu003(doc, serialized_v2_text=serialized_v2_text)
        if not findings:
            return True
        summary = format_xu003_summary(findings)
        logger = _safe_host_attr(self, "logger", None)
        if logger is not None:
            logger.error("Save Guard", f"Blocked story save for '{file_path.name}' (XU003):\n{summary}")
        messagebox.showerror(
            "Save Blocked — Placeholder Leak (XU003)",
            f"Cannot save '{file_path.name}': unresolved glossary placeholder token(s) detected:\n\n{summary}",
            parent=self,
        )
        set_status_fn = _safe_host_attr(self, "set_status", None)
        if callable(set_status_fn):
            set_status_fn(f"Save blocked ({file_path.name}): leaked [[G_...]] placeholder token.", is_error=True)
        return False

    def _build_live_glossary_snapshots(self, doc: Any) -> Dict[int, LiveTargetSnapshot]:
        if doc is None or not getattr(doc, "boxes", None):
            return {}
        locked_indices = {i for i in range(len(doc.boxes)) if self.is_box_locked(i)}
        return build_live_target_snapshots(doc, locked_indices=locked_indices)

    def on_copy_ordinary_script(self) -> None:
        """Export active story in ordinary CSIF format with active AI Prompt preset header."""
        current_doc = _safe_host_attr(self, "current_doc", None)
        if not current_doc:
            self.show_toast("No story document loaded")
            return

        flush_qe = _safe_host_attr(self, "_flush_quick_edit_session", None)
        if callable(flush_qe):
            flush_qe()
        commit_edit = _safe_host_attr(self, "_commit_widget_edit", None)
        if callable(commit_edit):
            commit_edit()

        ai_panel = _safe_host_attr(self, "_ai_prompt_panel", None)
        if ai_panel is not None and callable(getattr(ai_panel, "flush_edits", None)):
            ai_panel.flush_edits(save=True)

        has_boxes = bool(getattr(current_doc, "boxes", None))
        has_meta = bool(
            callable(getattr(current_doc, "has_metadata", None))
            and current_doc.has_metadata()
        )
        if not has_boxes and not has_meta:
            self.show_toast("No story document loaded")
            return

        csif_body = serialize(current_doc, scope="all", include_metadata="auto")
        if not csif_body:
            self.show_toast("No story document loaded")
            return

        if ai_panel is not None and callable(getattr(ai_panel, "get_current_prompt_text", None)):
            header_text = ai_panel.get_current_prompt_text()
        else:
            header_text = get_active_preset_text(_safe_host_attr(self, "_ai_prompt_presets", None))

        full_prompt = compose_ai_prompt_payload(header_text, csif_body)
        if self.safe_clipboard_set(full_prompt) is False:
            self.show_toast("Failed to copy AI prompt to clipboard", is_error=True)
            set_status_fn = _safe_host_attr(self, "set_status", None)
            if callable(set_status_fn):
                set_status_fn("Failed to copy AI prompt to clipboard (OS clipboard busy).", is_error=True)
            return

        box_count = len(getattr(current_doc, "boxes", ()))
        if box_count > 0:
            self.show_toast(f"📋 Copied AI prompt for {box_count} boxes (CSIF)")
            status_msg = f"Copied AI prompt ({box_count} boxes in CSIF) to clipboard"
        else:
            self.show_toast("📋 Copied AI prompt for story metadata (CSIF)")
            status_msg = "Copied AI prompt (Box 0 metadata in CSIF) to clipboard"
        lbl_status = _safe_host_attr(self, "lbl_status", None)
        if lbl_status is not None:
            lbl_status.config(text=status_msg)

    def on_copy_ai_prompt(self) -> None:
        """Export active story in CSIF format (or Glossary v4 masked sparse export when armed)."""
        is_armed_fn = _safe_host_attr(self, "_is_glossary_armed", None)
        armed = bool(is_armed_fn()) if callable(is_armed_fn) else MisoraApp._is_glossary_armed(self)
        if not armed:
            ordinary_fn = _safe_host_attr(self, "on_copy_ordinary_script", None)
            if callable(ordinary_fn):
                ordinary_fn()
            else:
                MisoraApp.on_copy_ordinary_script(self)
            return

        doc = _safe_host_attr(self, "current_doc", None)
        if not doc:
            self.show_toast("No story document loaded")
            return

        flush_qe = _safe_host_attr(self, "_flush_quick_edit_session", None)
        if callable(flush_qe):
            flush_qe()
        commit_edit = _safe_host_attr(self, "_commit_widget_edit", None)
        if callable(commit_edit):
            commit_edit()

        ai_panel = _safe_host_attr(self, "_ai_prompt_panel", None)
        if ai_panel is not None and callable(getattr(ai_panel, "flush_edits", None)):
            ai_panel.flush_edits(save=True)

        if _safe_host_attr(self, "_raw_edit_mode", False):
            messagebox.showwarning(
                "Raw Commands Edit Active",
                "Apply or cancel pending Raw Commands edits before Glossary Copy.",
                parent=self,
            )
            return

        if not getattr(doc, "boxes", None):
            if callable(getattr(doc, "has_metadata", None)) and doc.has_metadata():
                if messagebox.askyesno(
                    "Metadata Only",
                    "This story has Box 0 metadata only and no eligible dialogue boxes for Glossary masking.\n\n"
                    "Copy ordinary unmasked CSIF instead?",
                    parent=self,
                ):
                    ordinary_fn = _safe_host_attr(self, "on_copy_ordinary_script", None)
                    if callable(ordinary_fn):
                        ordinary_fn()
                    else:
                        MisoraApp.on_copy_ordinary_script(self)
            else:
                self.show_toast("No story document loaded")
            return

        store = self._get_glossary_store()
        if store is None:
            store = GlossarySessionStore()
            self._glossary_store = store

        if not isinstance(doc, StoryDocument):
            messagebox.showwarning(
                "Glossary v4", "Glossary export requires a story. Use ordinary copy for this format.", parent=self,
            )
            return
        cfg = self._get_glossary_config()
        try:
            catalogue = load_directory(cfg.glossary_dir)
        except Exception as exc:
            self._glossary_last_load_status = "unavailable"
            self._glossary_last_error = str(exc)
            self._refresh_glossary_ui_surfaces()
            self.logger.error("Glossary", f"External glossary unavailable: {exc}")
            messagebox.showerror(
                "Glossary Unavailable",
                f"Could not load the v4 glossary folder:\n\n{exc}\n\n"
                "Any existing active glossary session remains preserved.",
                parent=self,
            )
            return

        self._glossary_last_load_status = "ready"
        self._glossary_last_error = ""
        self._refresh_glossary_ui_surfaces()

        # Quick pre-check for zero eligible targets so users get the ordinary-copy fallback prompt
        locked_indices: Set[int] = set()
        excluded_locked = 0
        excluded_continuation = 0
        has_eligible = False

        for idx, box in enumerate(doc.boxes):
            segs = getattr(box, "segs", ()) or ()
            if self.is_box_locked(idx):
                locked_indices.add(idx)
                excluded_locked += 1
                continue
            if any(is_continuation_record(s.record) for s in segs if getattr(s, "record", None) is not None):
                excluded_continuation += 1
                continue
            has_eligible = True

        excluded_summary = (
            f"Excluded: {excluded_locked} locked, {excluded_continuation} continuation."
        )
        if not has_eligible:
            if messagebox.askyesno(
                "No Eligible Glossary Targets",
                f"No eligible unlocked dialogue boxes were found.\n{excluded_summary}\n\n"
                "Copy ordinary unmasked CSIF instead?",
                parent=self,
            ):
                ordinary_fn = _safe_host_attr(self, "on_copy_ordinary_script", None)
                if callable(ordinary_fn):
                    ordinary_fn()
                else:
                    MisoraApp.on_copy_ordinary_script(self)
            return

        if ai_panel is not None and callable(getattr(ai_panel, "get_current_prompt_text", None)):
            header_text = ai_panel.get_current_prompt_text()
        else:
            header_text = get_active_preset_text(_safe_host_attr(self, "_ai_prompt_presets", None))

        try:
            if not _safe_host_attr(self, "_active_doc_lifetime_id", ""):
                self._active_doc_lifetime_id = self._new_doc_lifetime_id()
                cur_fp = _safe_host_attr(self, "current_file_path", None)
                open_docs = _safe_host_attr(self, "open_documents", None)
                if cur_fp and isinstance(open_docs, dict):
                    find_key = _safe_host_attr(self, "_find_open_doc_key", None)
                    ok_key = find_key(cur_fp) if callable(find_key) else None
                    if ok_key and ok_key in open_docs and isinstance(open_docs[ok_key], dict):
                        open_docs[ok_key]["glossary_lifetime_id"] = self._active_doc_lifetime_id

            doc_lifetime_id = self._active_doc_lifetime_id
            plan = prepare_story_glossary_export(
                doc,
                catalogue,
                document_lifetime_id=doc_lifetime_id,
                store=store,
                locked_indices=locked_indices,
                header_text=header_text,
            )
            gen = plan.generation
            previous_generation = store.get_generation(doc_lifetime_id)
        except Exception as exc:
            self.logger.error("Glossary", f"Glossary export aborted: {exc}")
            messagebox.showerror("Glossary Copy Failed", f"Cannot export Glossary prompt:\n\n{exc}", parent=self)
            return

        full_payload = plan.full_payload

        # Publish to clipboard: require explicit Boolean True (never mocked None)
        clip_res = self.safe_clipboard_set(full_payload)
        if clip_res is not True:
            self.show_toast("Failed to copy Glossary prompt to clipboard", is_error=True)
            set_status_fn = _safe_host_attr(self, "set_status", None)
            if callable(set_status_fn):
                set_status_fn("Glossary Copy failed (OS clipboard did not confirm publication); retry.", is_error=True)
            return

        # Test hook for post-clipboard publication drift injection
        hook = _safe_host_attr(self, "_glossary_test_hook", None)
        if callable(hook):
            hook("after_clipboard_set", gen)

        # Post-publication revalidation after safe_clipboard_set()'s update_idletasks()
        reval_ok = (
            not _safe_host_attr(self, "_destroyed", False)
            and self._is_glossary_armed()
            and store.configuration_epoch == gen.configuration_epoch
            and _safe_host_attr(self, "current_doc", None) is doc
            and _safe_host_attr(self, "_active_doc_lifetime_id", "") == doc_lifetime_id
        )
        if reval_ok:
            try:
                reval_ok = (
                    not _safe_host_attr(self, "_raw_edit_mode", False)
                    and self._get_glossary_store() is store
                    and store.get_generation(doc_lifetime_id) is previous_generation
                    and gen.matches(self._build_live_glossary_snapshots(doc))
                )
            except Exception as exc:
                self.logger.warning("Glossary", f"Could not revalidate clipboard export: {exc}")
                reval_ok = False
        if not reval_ok:
            self.show_toast("Glossary Copy invalidated during clipboard publication; please retry.", is_error=True)
            set_status_fn = _safe_host_attr(self, "set_status", None)
            if callable(set_status_fn):
                set_status_fn("Glossary Copy aborted: document or config changed during clipboard write.", is_error=True)
            return

        try:
            store.publish_generation(gen)
        except Exception as exc:
            messagebox.showerror("Glossary Session Error", f"Could not publish glossary session:\n{exc}", parent=self)
            return

        ms_note = (
            f", {plan.multisegment_count} multi-seg ({MULTISEGMENT_POLICY_FLAT_FIRST}: text placed in first nonblank segment)"
            if plan.multisegment_count
            else ""
        )
        msg = (
            f"Copied Glossary v4 prompt ({len(gen.exported_targets)} boxes, "
            f"{plan.diagnostics}{ms_note}). {excluded_summary}"
        )
        self.show_toast(f"📋 {msg}")
        lbl_status = _safe_host_attr(self, "lbl_status", None)
        if lbl_status is not None:
            lbl_status.config(text=msg)

    def on_paste_ordinary_script(self, confirm: bool = True) -> None:
        """Explicitly paste an ordinary CSIF/text script from clipboard."""
        self._flush_quick_edit_session()
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
            return
        clip = self.safe_clipboard_get()
        if not clip.strip():
            messagebox.showwarning("Clipboard Empty", "Clipboard does not contain any readable text.")
            return
        if self._is_glossary_armed() and has_glossary_envelope(clip):
            if messagebox.askyesno(
                "Glossary Response Detected",
                "The clipboard contains a GLOSS-SESSION glossary response envelope.\n\n"
                "Open in Glossary Response Review instead?",
                parent=self,
            ):
                self.on_paste_glossary_response(script_text=clip, source_label="Clipboard", confirm=confirm)
            return
        self._show_paste_preview_and_apply(
            clip,
            source_label="Ordinary Clipboard Paste",
            confirm=confirm,
            _force_ordinary=True,
        )

    def on_paste_glossary_response(
        self,
        script_text: Optional[str] = None,
        *,
        source_label: str = "Glossary Clipboard",
        confirm: bool = True,
        auto_word_wrap: bool = False,
    ) -> bool:
        """Validate, review, and atomically apply a Glossary v4 sparse response (DL-04/DL-07)."""
        if not self._is_glossary_armed():
            messagebox.showwarning(
                "Glossary Disabled",
                "Enable Canonical Glossary v4 in Options -> MTL & XUAT Settings first.",
                parent=self,
            )
            return False

        self._flush_quick_edit_session()
        commit_edit = _safe_host_attr(self, "_commit_widget_edit", None)
        if callable(commit_edit):
            commit_edit()

        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
            return False

        if _safe_host_attr(self, "_raw_edit_mode", False):
            messagebox.showwarning(
                "Raw Commands Edit Active",
                "Apply or cancel pending Raw Commands edits before applying a Glossary response.",
                parent=self,
            )
            return False

        if script_text is None:
            script_text = self.safe_clipboard_get()
        if not script_text or not script_text.strip():
            messagebox.showwarning("Clipboard Empty", "No glossary response text provided.", parent=self)
            return False

        store = self._get_glossary_store()
        lt_id = _safe_host_attr(self, "_active_doc_lifetime_id", "")
        gen = store.get_generation(lt_id) if (store is not None and lt_id) else None
        doc = self.current_doc

        def _make_wrap_fn(enabled: bool):
            if not enabled:
                return None
            measure_fn, safe_w = self._get_word_wrap_params()
            return lambda txt: wrap_text(txt, measure_fn, safe_w, reflow_existing_breaks=False).wrapped_text

        def _run_verify(wrap_enabled: bool) -> ResponseVerificationResult:
            if (gen is None or store is None or not self._is_glossary_armed()
                    or self._get_glossary_store() is not store or store.get_generation(lt_id) is not gen
                    or store.configuration_epoch != gen.configuration_epoch or self.current_doc is not doc
                    or _safe_host_attr(self, "_active_doc_lifetime_id", "") != lt_id
                    or _safe_host_attr(self, "_raw_edit_mode", False)):
                return ResponseVerificationResult(hard_errors=(
                    "No matching active glossary export. Finish raw edits and copy a fresh prompt.",
                ))
            try:
                return verify_and_restore_response(
                    script_text, generation=gen,
                    live_targets_by_uid=self._build_live_glossary_snapshots(doc),
                    wrap_fn=_make_wrap_fn(wrap_enabled),
                )
            except Exception as exc:
                return ResponseVerificationResult(hard_errors=(f"Could not verify the live story: {exc}",))

        vres = _run_verify(bool(auto_word_wrap))
        if not vres.ok:
            err_msg = "\n".join(vres.hard_errors[:12])
            if len(vres.hard_errors) > 12:
                err_msg += f"\n...and {len(vres.hard_errors) - 12} more error(s)."
            logger = _safe_host_attr(self, "logger", None)
            if logger is not None:
                logger.warning("Glossary", f"Glossary response rejected: {err_msg}")
            set_status_fn = _safe_host_attr(self, "set_status", None)
            if callable(set_status_fn):
                set_status_fn("Glossary response rejected (hard validation failure).", is_error=True)
            messagebox.showerror("Glossary Response Rejected", err_msg, parent=self)
            return False

        # Soft flags ALWAYS require affirmative review even when confirm=False or headless
        if confirm or vres.requires_review:
            if messagebox.askyesno.__module__ != "tkinter.messagebox" or _safe_host_attr(self, "_test_bypass_dialogs", False):
                summary_parts = [
                    f"Changed: {len(vres.changed_candidates)}, No-op (kept): {len(vres.noop_candidates)}"
                ]
                if vres.soft_flags:
                    summary_parts.append("Review flags:\n" + "\n".join(f"- {s}" for s in vres.soft_flags[:6]))
                if vres.avoid_warnings:
                    summary_parts.append("Advisories:\n" + "\n".join(f"- {w}" for w in vres.avoid_warnings[:6]))
                summary_parts.append("Apply verified glossary response?")
                if not messagebox.askyesno("Glossary Response Review", "\n\n".join(summary_parts), parent=self):
                    return False
            else:
                dlg = GlossaryResponsePreviewDialog(
                    self,
                    vres,
                    source_label=source_label,
                    auto_word_wrap=auto_word_wrap,
                    reverify_fn=_run_verify,
                )
                self.wait_window(dlg)
                if not dlg.confirmed:
                    return False
                vres = dlg.verification
                auto_word_wrap = dlg.auto_word_wrap

        # Never apply a different wrap or a replacement session after review.
        reviewed = vres
        vres = _run_verify(bool(auto_word_wrap))
        if vres.ok and vres.candidates != reviewed.candidates:
            messagebox.showerror(
                "Glossary Preview Changed", "The proposed text changed. Review the response again.", parent=self,
            )
            return False
        if not vres.ok:
            err_msg = "\n".join(vres.hard_errors[:12])
            messagebox.showerror("Glossary Response Rejected (Pre-Commit)", err_msg, parent=self)
            return False

        if not vres.changed_candidates:
            msg = f"Glossary response verified with {len(vres.noop_candidates)} unchanged box(es); no Undo entry created."
            self.show_toast(msg)
            set_status_fn = _safe_host_attr(self, "set_status", None)
            if callable(set_status_fn):
                set_status_fn(msg)
            return False

        return self._apply_glossary_candidates_atomically(vres, gen)

    def _apply_glossary_candidates_atomically(self, vres: Any, gen: Any) -> bool:
        """Stage, verify, and atomically commit changed glossary targets with full rollback."""
        doc = self.current_doc
        if doc is None or gen is None:
            return False
        store = self._get_glossary_store()
        if store is None:
            return False

        # Never silently join an existing active undo batch
        with self.undo_journal._lock:
            if self.undo_journal._batch is not None or self.undo_journal._batch_depth > 0:
                messagebox.showerror(
                    "Undo Batch Active",
                    "Cannot apply Glossary response while another undo batch is open.",
                    parent=self,
                )
                return False

        self._sync_modified_uids_from_indices()
        cur_fp = _safe_host_attr(self, "current_file_path", None)
        file_key_str = str(cur_fp or "")
        open_docs = _safe_host_attr(self, "open_documents", None)
        open_k = None
        if cur_fp and isinstance(open_docs, dict):
            find_key = _safe_host_attr(self, "_find_open_doc_key", None)
            open_k = find_key(cur_fp) if callable(find_key) else Path(cur_fp).resolve()
            if open_k not in open_docs:
                open_k = None

        # Full state + journal snapshots for atomic rollback
        saved_records = copy.deepcopy(doc.records)
        saved_removed = set(doc.removed_records)
        saved_modified_boxes = set(_safe_host_attr(self, "_modified_boxes", set()))
        saved_modified_uids = set(_safe_host_attr(self, "_modified_box_uids", set()))
        saved_is_dirty = bool(_safe_host_attr(self, "is_dirty", False))
        saved_doc_entry_dirty = bool(open_docs[open_k].get("dirty", False)) if open_k else False
        saved_doc_entry_mod_uids = set(open_docs[open_k].get("modified_box_uids", set())) if open_k else set()
        saved_box_idx = int(_safe_host_attr(self, "current_box_idx", 0))
        saved_is_box0 = bool(_safe_host_attr(self, "is_box0_active", False))

        with self.undo_journal._lock:
            j_state = self.undo_journal._get_state(file_key_str)
            saved_undo_stack = list(j_state.undo_stack)
            saved_redo_stack = list(j_state.redo_stack)
            saved_revision = j_state.revision
            saved_saved_revision = j_state.saved_revision
            saved_last_active = self.undo_journal._last_active_file

        hook = _safe_host_attr(self, "_glossary_test_hook", None)

        try:
            # Stage all mutations on a private StoryDocument copy via shared bridge
            locked_indices = {i for i in range(len(doc.boxes)) if self.is_box_locked(i)}
            after_hook = (
                (lambda c_idx, cand, sdoc: hook("after_target_mutate", c_idx, cand, sdoc))
                if callable(hook)
                else None
            )
            staged_doc, committed_uids = stage_glossary_candidates(
                doc,
                vres.changed_candidates,
                locked_indices=locked_indices,
                after_target_hook=after_hook,
            )

            new_records = copy.deepcopy(staged_doc.records)
            new_removed = set(staged_doc.removed_records)
            new_mod_uids = saved_modified_uids | committed_uids
            locked_uids = set(_safe_host_attr(self, "_locked_box_uids", set()) or ())
            jp_by_uid = dict(_safe_host_attr(self, "_original_jp_by_uid", {}) or {})

            delta = DocumentRecordsDelta(
                file_path=file_key_str,
                old_records=saved_records,
                new_records=new_records,
                old_removed_records=saved_removed,
                new_removed_records=new_removed,
                old_box_idx=saved_box_idx,
                new_box_idx=saved_box_idx,
                old_is_box0=saved_is_box0,
                new_is_box0=saved_is_box0,
                old_locked_uids=set(locked_uids),
                new_locked_uids=set(locked_uids),
                old_jp_by_uid=dict(jp_by_uid),
                new_jp_by_uid=dict(jp_by_uid),
                old_modified_uids=set(saved_modified_uids),
                new_modified_uids=set(new_mod_uids),
            )

            if callable(hook):
                hook("before_journal_record", delta)
            self.undo_journal.record(
                delta,
                label=f"Apply Glossary Response ({len(committed_uids)} box(es))",
            )
            if callable(hook):
                hook("after_journal_record", delta)

            # Publish staged AST & dirty state
            doc.records = copy.deepcopy(staged_doc.records)
            doc.removed_records = set(staged_doc.removed_records)
            doc._rebuild_boxes()
            self._modified_box_uids = set(new_mod_uids)
            self._modified_boxes = {
                i for i, b in enumerate(doc.boxes)
                if _get_box_uid(b) in self._modified_box_uids
            }
            if open_k:
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
            self._mark_document_dirty(self.current_file_path)

            # Consume committed targets ONLY AFTER Undo and document commit succeed
            store.consume_targets(gen.document_lifetime_id, gen.generation_nonce, committed_uids)
        except Exception as exc:
            # Atomic rollback across document, caches, dirty state, and Undo journal
            doc.records = saved_records
            doc.removed_records = saved_removed
            doc._rebuild_boxes()
            self._modified_boxes = saved_modified_boxes
            self._modified_box_uids = saved_modified_uids
            self.is_dirty = saved_is_dirty
            self.current_box_idx = saved_box_idx
            self.is_box0_active = saved_is_box0
            if open_k:
                self.open_documents[open_k]["dirty"] = saved_doc_entry_dirty
                self.open_documents[open_k]["modified_box_uids"] = saved_doc_entry_mod_uids
            with self.undo_journal._lock:
                j_state = self.undo_journal._get_state(file_key_str)
                j_state.undo_stack = saved_undo_stack
                j_state.redo_stack = saved_redo_stack
                j_state.revision = saved_revision
                j_state.saved_revision = saved_saved_revision
                self.undo_journal._last_active_file = saved_last_active
                self.undo_journal._batch = None
                self.undo_journal._batch_depth = 0
                self.undo_journal._batch_file = ""
            logger = _safe_host_attr(self, "logger", None)
            if logger is not None:
                logger.exception("Glossary response apply failed; rolled back atomically:", exc)
            set_status_fn = _safe_host_attr(self, "set_status", None)
            if callable(set_status_fn):
                set_status_fn(f"Glossary apply failed (rolled back): {exc}", is_error=True)
            messagebox.showerror(
                "Glossary Apply Failed",
                f"Failed to apply glossary response; all changes were rolled back:\n\n{exc}",
                parent=self,
            )
            return False

        self._dirty_state_changed()
        self._update_views()
        noop_count = len(vres.noop_candidates)
        noop_suffix = f" ({noop_count} unchanged kept)" if noop_count else ""
        msg = f"Applied glossary response to {len(committed_uids)} box(es){noop_suffix}"
        self.show_toast(f"✓ {msg}")
        lbl_status = _safe_host_attr(self, "lbl_status", None)
        if lbl_status is not None:
            lbl_status.config(text=msg)
        return True

    def _show_paste_preview_and_apply(
        self,
        script_text: str = "",
        source_label: str = "Script Paste",
        confirm: bool = True,
        auto_word_wrap: bool = False,
        _force_ordinary: bool = False,
        *,
        parsed_result: Optional[ParseResult] = None,
        start_box_index: Optional[int] = None,
    ) -> bool:
        """Unified method to parse, preview, and atomically apply script content to the open document (Phase 4 / Phase 5)."""
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
            return False

        if parsed_result is not None:
            result = parsed_result
        else:
            if not script_text or not script_text.strip():
                messagebox.showwarning("Empty Script", "The provided script text contains no readable content.")
                return False

            if self._is_glossary_armed():
                if has_glossary_envelope(script_text):
                    return self.on_paste_glossary_response(
                        script_text=script_text,
                        source_label=source_label,
                        confirm=confirm,
                        auto_word_wrap=auto_word_wrap,
                    )
                if not _force_ordinary and self._has_active_glossary_session():
                    if messagebox.askyesno.__module__ != "tkinter.messagebox" or _safe_host_attr(self, "_test_bypass_dialogs", False):
                        use_glossary = messagebox.askyesno(
                            "Glossary Session Active",
                            f"An active Glossary v4 session exists, but {source_label} has no GLOSS-SESSION envelope.\n\n"
                            "Yes = Validate as Glossary Response\nNo = Paste as Ordinary Script",
                            parent=self,
                        )
                        if use_glossary:
                            return self.on_paste_glossary_response(
                                script_text=script_text,
                                source_label=source_label,
                                confirm=confirm,
                                auto_word_wrap=auto_word_wrap,
                            )
                    else:
                        route = ask_glossary_or_ordinary_route(self, source_label=source_label)
                        if route == "cancel":
                            return False
                        if route == "glossary":
                            return self.on_paste_glossary_response(
                                script_text=script_text,
                                source_label=source_label,
                                confirm=confirm,
                                auto_word_wrap=auto_word_wrap,
                            )

            result = parse(script_text)

        if self._is_glossary_armed():
            ingress_leaks = []
            if result.metadata:
                for m_key in ("title", "subtitle", "summary"):
                    m_val = getattr(result.metadata, m_key, None)
                    if isinstance(m_val, str) and m_val:
                        ingress_leaks.extend(scan_xu003_text(m_val, location=f"Metadata ({m_key})"))
            for b_i, blk in enumerate(result.blocks):
                if getattr(blk, "speaker", None):
                    ingress_leaks.extend(scan_xu003_text(blk.speaker, location=f"Block #{blk.index or (b_i + 1)} speaker"))
                if getattr(blk, "text", None):
                    ingress_leaks.extend(scan_xu003_text(blk.text, location=f"Block #{blk.index or (b_i + 1)} body"))
                if getattr(blk, "seg_texts", None):
                    for s_i, s_val in enumerate(blk.seg_texts):
                        if s_val:
                            ingress_leaks.extend(
                                scan_xu003_text(s_val, location=f"Block #{blk.index or (b_i + 1)} segment {s_i + 1}")
                            )
            if ingress_leaks:
                summary = format_xu003_summary(ingress_leaks)
                messagebox.showerror(
                    "Placeholder Leak Blocked",
                    f"Cannot apply ordinary script containing glossary placeholder token(s):\n\n{summary}",
                    parent=self,
                )
                return False

        # Route @@! metadata-only payloads to Box 0 (AGENTS.md Rule 20 D4)
        if not result.blocks and not result.metadata.is_empty():
            if not self.current_doc.has_metadata():
                msg = "Metadata paste is not supported for this document type."
                self.show_toast(msg)
                self.set_status(msg, is_error=True)
                return False
            self._commit_widget_edit()
            old_meta = self.current_doc.get_metadata()
            saved_records = copy.deepcopy(self.current_doc.records)
            saved_removed = set(self.current_doc.removed_records)
            self.undo_journal.begin_batch("Paste Metadata (Box 0)", file_path=self.current_file_path)
            with self.undo_journal._lock:
                batch_start_len = len(self.undo_journal._batch.deltas) if self.undo_journal._batch else 0
            try:
                self.current_doc.set_metadata(
                    title=result.metadata.title,
                    subtitle=result.metadata.subtitle,
                    summary=result.metadata.summary,
                )
                post_meta = self.current_doc.get_metadata()
                if post_meta == old_meta:
                    self.current_doc.records = saved_records
                    self.current_doc.removed_records = saved_removed
                    self.current_doc._rebuild_boxes()
                    self.show_toast("Metadata unchanged")
                    return False
                self.undo_journal.record(
                    MetadataDelta(
                        file_path=str(self.current_file_path or ""),
                        old_title=old_meta.get("title", ""),
                        old_subtitle=old_meta.get("subtitle", ""),
                        old_summary=old_meta.get("summary", ""),
                        new_title=post_meta.get("title", ""),
                        new_subtitle=post_meta.get("subtitle", ""),
                        new_summary=post_meta.get("summary", ""),
                    )
                )
            except Exception as ex:
                self.current_doc.records = saved_records
                self.current_doc.removed_records = saved_removed
                self.current_doc._rebuild_boxes()
                with self.undo_journal._lock:
                    if self.undo_journal._batch is not None:
                        del self.undo_journal._batch.deltas[batch_start_len:]
                self.logger.exception("Failed applying metadata paste:", ex)
                self.set_status(f"Failed applying metadata paste: {ex}", is_error=True)
                messagebox.showerror("Paste Failed", f"Failed to apply metadata:\n{ex}")
                return False
            finally:
                self.undo_journal.end_batch()
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()
            self.show_toast("✓ Metadata applied to Box 0")
            return True

        if not result.blocks:
            messagebox.showwarning("No Dialogue Found", "No valid dialogue blocks found in script.")
            return False

        total_boxes = len(self.current_doc.boxes)
        if result.is_sparse:
            targets = []
            for blk in result.blocks:
                if blk.index is None or not (1 <= blk.index <= total_boxes):
                    raise IndexError(f"Sparse index #{blk.index} is out of range. Document has {total_boxes} boxes.")
                targets.append((blk.index - 1, blk))
            count = len(targets)
            start_idx = 0
        else:
            start_idx = max(0, self.current_box_idx) if start_box_index is None else max(0, int(start_box_index))
            if start_idx >= total_boxes:
                start_idx = 0
            count = min(len(result.blocks), total_boxes - start_idx)
            if count <= 0:
                messagebox.showwarning("Target Full", "No remaining boxes available to paste into.")
                return False
            targets = [(start_idx + k, result.blocks[k]) for k in range(count)]

        supports_speaker_edit = bool(getattr(self.current_doc, "supports_speaker_edit", True))
        apply_speakers = supports_speaker_edit and any(
            bool(b.speaker.strip())
            or (result.format in ("csif", "unity3d") and b.is_narration and bool(b.raw_header))
            for _, b in targets
        )
        apply_meta = not result.metadata.is_empty()
        wrap_enabled = bool(auto_word_wrap)

        if confirm:
            # Headless / mocked test compatibility check
            if messagebox.askyesno.__module__ != "tkinter.messagebox" or getattr(self, "_test_bypass_dialogs", False):
                preview_lines = []
                for i in range(min(len(targets), 3)):
                    t_idx, blk = targets[i]
                    target_box_num = t_idx + 1
                    snippet = " ".join(blk.text.splitlines())[:50]
                    preview_lines.append(f"  Box {target_box_num} [{blk.speaker or 'Narration'}]: {snippet}")
                if len(targets) > 3:
                    preview_lines.append(f"  ... and {len(targets) - 3} more boxes")
                if result.is_sparse:
                    target_desc = ", ".join(f"Box {t_idx + 1}" for t_idx, _ in targets)
                    prompt = (
                        f"Detected {len(result.blocks)} blocks ({result.format}).\n\n"
                        f"Target boxes: {target_desc} (sparse, of {total_boxes}).\n\n"
                        f"Preview:\n" + "\n".join(preview_lines) + "\n\n"
                        "Apply this script across these boxes?"
                    )
                else:
                    prompt = (
                        f"Detected {len(result.blocks)} blocks ({result.format}).\n\n"
                        f"Target range: Box {start_idx + 1} to Box {start_idx + count} (of {total_boxes}).\n\n"
                        f"Preview:\n" + "\n".join(preview_lines) + "\n\n"
                    )
                    if len(result.blocks) > count:
                        prompt += f"Note: {len(result.blocks) - count} excess blocks will be ignored.\n\n"
                    prompt += "Apply this script across these boxes?"
                if not messagebox.askyesno("Paste Across Boxes", prompt, parent=self):
                    return False
            else:
                dlg = ScriptPastePreviewDialog(self, result, start_idx if not result.is_sparse else 0, source_label=source_label)
                self.wait_window(dlg)
                if not dlg.confirmed:
                    return False
                apply_speakers = dlg.apply_speakers
                apply_meta = dlg.apply_metadata
                wrap_enabled = bool(getattr(dlg, "auto_word_wrap", False))

        # Atomic commit via batch undo
        self._commit_widget_edit()
        locked_set = {
            idx for idx in range(total_boxes) if self.is_box_locked(idx)
        }
        skipped_locked = 0
        still_over_3 = 0

        effective_result = result
        effective_targets = targets
        if wrap_enabled:
            measure_fn, safe_w = self._get_word_wrap_params()
            wrapped_blocks: List[DialogueBlock] = []
            for blk in result.blocks:
                w_res = wrap_text(blk.text, measure_fn, safe_w, reflow_existing_breaks=False)
                wrapped_blocks.append(
                    DialogueBlock(
                        speaker=blk.speaker,
                        text=w_res.wrapped_text,
                        is_narration=blk.is_narration,
                        index=blk.index,
                        raw_header=blk.raw_header,
                    )
                )
            effective_result = ParseResult(
                blocks=wrapped_blocks,
                metadata=result.metadata,
                is_sparse=result.is_sparse,
                format=result.format,
                warnings=list(result.warnings),
            )
            if result.is_sparse:
                effective_targets = [
                    (blk.index - 1, blk) for blk in wrapped_blocks if blk.index is not None
                ]
            else:
                effective_targets = [(start_idx + k, wrapped_blocks[k]) for k in range(count)]

        is_ls_doc = self._is_lipsync_doc(self.current_doc)
        old_meta = self.current_doc.get_metadata()
        pre_box_count = len(self.current_doc.boxes)
        saved_state = self.current_doc.snapshot_state() if is_ls_doc else None
        saved_records = None if is_ls_doc else copy.deepcopy(self.current_doc.records)
        saved_removed = None if is_ls_doc else set(self.current_doc.removed_records)
        saved_locked_uids = set(getattr(self, "_locked_box_uids", set()))
        saved_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))
        saved_box_idx = self.current_box_idx
        saved_is_box0 = getattr(self, "is_box0_active", False)
        new_box_idx = saved_box_idx

        target_snapshots = []
        for b_idx, new_blk in effective_targets:
            if b_idx in locked_set:
                skipped_locked += 1
                continue
            old_box = self.current_doc.boxes[b_idx]
            old_uid = _get_box_uid(old_box)
            old_seg_texts = [game_to_xuat(s.text) for s in old_box.segs] if len(old_box.segs) > 1 else None
            if wrap_enabled and self._measure_dialogue_metrics(new_blk.text)["has_line_overflow"]:
                still_over_3 += 1
            target_snapshots.append(
                (b_idx, old_uid, old_box.speaker, old_box.clean_text, old_seg_texts, len(old_box.segs), new_blk)
            )

        self.undo_journal.begin_batch(f"Apply Script ({source_label})", file_path=self.current_file_path)
        with self.undo_journal._lock:
            batch_start_len = len(self.undo_journal._batch.deltas) if self.undo_journal._batch else 0
        applied_count = 0
        meta_applied = False
        has_changes = False
        try:
            applied_count = apply_to_document(
                self.current_doc,
                effective_result,
                mode="replace",
                overflow="ignore",
                start_box_index=start_idx if not effective_result.is_sparse else 0,
                apply_speakers=apply_speakers,
                apply_metadata=apply_meta,
                locked_indices=locked_set,
            )

            post_meta = self.current_doc.get_metadata()
            meta_applied = bool(apply_meta and not effective_result.metadata.is_empty() and post_meta != old_meta)

            resolved_targets = []
            merged = (len(self.current_doc.boxes) != pre_box_count)
            for b_idx, old_uid, old_sp, old_tx, old_seg_texts, orig_seg_count, _new_blk in target_snapshots:
                updated_idx = None
                updated_box = None
                if old_uid is not None:
                    for cur_i, cur_b in enumerate(self.current_doc.boxes):
                        if _get_box_uid(cur_b) == old_uid:
                            updated_idx = cur_i
                            updated_box = cur_b
                            break
                if updated_box is None and not merged and 0 <= b_idx < len(self.current_doc.boxes):
                    updated_idx = b_idx
                    updated_box = self.current_doc.boxes[b_idx]
                if updated_box is None or len(updated_box.segs) != orig_seg_count:
                    merged = True
                    break
                resolved_targets.append((updated_idx, old_uid, old_sp, old_tx, old_seg_texts, updated_box))

            pending_deltas: List[Any] = []
            mutated_box_uids: List[Tuple[int, Optional[int]]] = []
            if merged:
                new_box_idx = max(0, min(saved_box_idx, len(self.current_doc.boxes) - 1)) if self.current_doc.boxes else 0
                pending_deltas.append(
                    DocumentRecordsDelta(
                        file_path=str(self.current_file_path or ""),
                        old_records=saved_records,
                        new_records=copy.deepcopy(self.current_doc.records),
                        old_removed_records=saved_removed,
                        new_removed_records=set(self.current_doc.removed_records),
                        old_box_idx=saved_box_idx,
                        new_box_idx=new_box_idx,
                        old_is_box0=saved_is_box0,
                        new_is_box0=saved_is_box0,
                        old_locked_uids=saved_locked_uids,
                        new_locked_uids=set(getattr(self, "_locked_box_uids", saved_locked_uids)),
                        old_jp_by_uid=saved_jp_by_uid,
                        new_jp_by_uid=dict(getattr(self, "_original_jp_by_uid", saved_jp_by_uid)),
                    )
                )
                for _b_idx, old_uid, _osp, _otx, _osegs, _osc, _nblk in target_snapshots:
                    if old_uid is None:
                        continue
                    for cur_i, cur_b in enumerate(self.current_doc.boxes):
                        if any(getattr(s.record, "uid", None) == old_uid for s in cur_b.segs):
                            mutated_box_uids.append((cur_i, _get_box_uid(cur_b)))
                            break
            else:
                if meta_applied:
                    pending_deltas.append(
                        MetadataDelta(
                            file_path=str(self.current_file_path or ""),
                            old_title=old_meta.get("title", ""),
                            old_subtitle=old_meta.get("subtitle", ""),
                            old_summary=old_meta.get("summary", ""),
                            new_title=post_meta.get("title", ""),
                            new_subtitle=post_meta.get("subtitle", ""),
                            new_summary=post_meta.get("summary", ""),
                        )
                    )
                for updated_idx, old_uid, old_sp, old_tx, old_seg_texts, updated_box in resolved_targets:
                    new_sp = updated_box.speaker
                    new_tx = updated_box.clean_text
                    new_seg_texts = [game_to_xuat(s.text) for s in updated_box.segs] if len(updated_box.segs) > 1 else None
                    if new_sp == old_sp and new_tx == old_tx and new_seg_texts == old_seg_texts:
                        continue
                    pending_deltas.append(
                        BoxEditDelta(
                            box_index=updated_idx,
                            old_speaker=old_sp,
                            new_speaker=new_sp,
                            old_text=old_tx,
                            new_text=new_tx,
                            file_path=str(self.current_file_path or ""),
                            box_uid=old_uid,
                            old_seg_texts=old_seg_texts,
                            new_seg_texts=new_seg_texts,
                            source="paste_script",
                        )
                    )
                    mutated_box_uids.append((updated_idx, _get_box_uid(updated_box)))

            for d_obj in pending_deltas:
                self.undo_journal.record(d_obj)

            has_changes = bool(pending_deltas)
            if mutated_box_uids:
                if not hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids = set()
                for m_idx, m_uid in mutated_box_uids:
                    self._modified_boxes.add(m_idx)
                    self._track_modified_box_uid(m_idx)
                    if m_uid is not None:
                        self._modified_box_uids.add(m_uid)
            if merged:
                self.current_box_idx = new_box_idx
                if hasattr(self, "_resync_box_indices_from_uids"):
                    self._resync_box_indices_from_uids()
        except Exception as ex:
            if is_ls_doc and saved_state is not None:
                self.current_doc.restore_state(saved_state)
            else:
                self.current_doc.records = saved_records
                self.current_doc.removed_records = saved_removed
                self.current_doc._rebuild_boxes()
            with self.undo_journal._lock:
                if self.undo_journal._batch is not None:
                    del self.undo_journal._batch.deltas[batch_start_len:]
            self.logger.exception("Failed applying script paste:", ex)
            self.set_status(f"Failed applying script paste: {ex}", is_error=True)
            messagebox.showerror("Paste Failed", f"Failed to apply script:\n{ex}")
            return False
        finally:
            self.undo_journal.end_batch()

        if applied_count > 0 or meta_applied:
            if has_changes:
                self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()
        msg = f"✓ Applied script across {applied_count} boxes"
        if skipped_locked > 0:
            msg += f" ({skipped_locked} locked boxes preserved)"
        if wrap_enabled:
            msg += f" | {still_over_3} still >3 lines"
        self.show_toast(msg)
        self.lbl_status.config(text=f"Applied {source_label} across {applied_count} boxes.")
        return True

    def on_paste_cross_box(self, confirm: bool = True) -> None:
        """Apply multi-box translation from clipboard using CSIF codec with mode='replace' (Part C.3 / Phase 4)."""
        self._flush_quick_edit_session()
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
            return

        clip = self.safe_clipboard_get()
        if not clip.strip():
            messagebox.showwarning("Clipboard Empty", "Clipboard does not contain any readable text.")
            return

        self._show_paste_preview_and_apply(clip, source_label="Clipboard Paste", confirm=confirm)

    def on_import_script(self, file_path: Optional[Union[str, Path]] = None, confirm: bool = True) -> None:
        """Import script from a file (CSIF / Text) and apply it via preview dialog (Ctrl+Shift+I)."""
        if vars(self).get("subtitle_session"):
            return self._subtitle_workspace.import_script(file_path)
        self._flush_quick_edit_session()
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
            return

        if not file_path:
            file_types = [
                ("CSIF / Text Files", "*.txt;*.csif;*.md"),
                ("Text Files (*.txt)", "*.txt"),
                ("CSIF Files (*.csif)", "*.csif"),
                ("All Files (*.*)", "*.*"),
            ]
            selected = filedialog.askopenfilename(
                title="Import Script (CSIF / Text)",
                filetypes=file_types,
                parent=self,
            )
            if not selected:
                return
            target_file = Path(selected)
        else:
            target_file = Path(file_path)

        if not target_file.is_file():
            messagebox.showerror("File Not Found", f"Cannot find import file:\n{target_file}", parent=self)
            return

        try:
            decoded = read_text_file_strictly(target_file)
            content = decoded.text
        except UnicodeDecodeError as exc:
            self.logger.exception("Failed to decode import file:", exc)
            messagebox.showerror("Import Failed", f"Could not decode script file:\n{exc}", parent=self)
            return
        except Exception as exc:
            self.logger.exception("Failed to read import file:", exc)
            messagebox.showerror("Import Failed", f"Could not read script file:\n{exc}", parent=self)
            return

        self._show_paste_preview_and_apply(content, source_label=f"Import ({target_file.name})", confirm=confirm)

    def _is_point_in_editor_workspace(self, drop_screen_xy: Optional[Tuple[int, int]]) -> bool:
        """Return True iff screen coordinates fall inside the active editor workspace (self.v_paned)."""
        if drop_screen_xy is None:
            return False
        v_paned = getattr(self, "v_paned", None)
        if v_paned is None:
            return False
        try:
            if not v_paned.winfo_exists() or not v_paned.winfo_ismapped():
                return False
            sx, sy = int(drop_screen_xy[0]), int(drop_screen_xy[1])
            x0 = int(v_paned.winfo_rootx())
            y0 = int(v_paned.winfo_rooty())
            w = int(v_paned.winfo_width())
            h = int(v_paned.winfo_height())
            if not (x0 <= sx < x0 + w and y0 <= sy < y0 + h):
                return False
            excluded = [
                ex
                for name in ("left_frame", "left_rail", "right_rail", "side_drawer")
                if (ex := getattr(self, name, None)) is not None
            ]
            hit = self.winfo_containing(sx, sy)
            if hit is None:
                # On Windows, winfo_containing returns None when another OS window covers (sx, sy)
                # (e.g., Explorer during drag-and-drop or a backgrounded test window). Still reject
                # excluded docks and any mapped child Toplevel covering the drop point.
                for ex in excluded:
                    try:
                        if ex.winfo_exists() and ex.winfo_ismapped():
                            ex0, ey0 = int(ex.winfo_rootx()), int(ex.winfo_rooty())
                            ew, eh = int(ex.winfo_width()), int(ex.winfo_height())
                            if ex0 <= sx < ex0 + ew and ey0 <= sy < ey0 + eh:
                                return False
                    except Exception:
                        pass
                pending = list(self.winfo_children())
                while pending:
                    child = pending.pop()
                    if isinstance(child, tk.Toplevel):
                        try:
                            if (
                                child.winfo_exists()
                                and child.winfo_ismapped()
                                and child.state() not in ("withdrawn", "iconic")
                            ):
                                tx0, ty0 = int(child.winfo_rootx()), int(child.winfo_rooty())
                                tw, th = int(child.winfo_width()), int(child.winfo_height())
                                if tx0 <= sx < tx0 + tw and ty0 <= sy < ty0 + th:
                                    return False
                        except Exception:
                            pass
                        try:
                            pending.extend(child.winfo_children())
                        except Exception:
                            pass
                return True
            top_fn = getattr(hit, "winfo_toplevel", None)
            if callable(top_fn) and top_fn() is not self:
                return False
            saw_v_paned = False
            while hit is not None:
                for ex in excluded:
                    if hit is ex:
                        return False
                if hit is v_paned:
                    saw_v_paned = True
                    break
                hit = getattr(hit, "master", None)
            return saw_v_paned
        except Exception:
            return False

    def _handle_workspace_unity3d_drop(
        self,
        bundle_path: Path,
        drop_screen_xy: Optional[Tuple[int, int]],
    ) -> bool:
        """Prompt Replace vs Open when one .unity3d/.asset is dropped onto the editor workspace (WISH-06)."""
        if not self._is_point_in_editor_workspace(drop_screen_xy):
            return False
        sub_session = vars(self).get("subtitle_session")
        has_story = bool(getattr(self, "current_doc", None) and getattr(self.current_doc, "boxes", None))
        if not sub_session and not has_story:
            return False
        if self.current_file_path is None:
            return False
        try:
            if self.grab_current() is not None:
                self.set_status("Drop cancelled while another dialog is open.")
                return True
        except Exception:
            pass

        if sub_session:
            active_kind_label = bundle_kind_label("movie_subtitle")
        elif self._is_lipsync_doc(self.current_doc):
            active_kind_label = bundle_kind_label("lipsync_others")
        else:
            active_kind_label = bundle_kind_label("story")

        choice = ask_workspace_bundle_drop_action(
            self,
            bundle_path,
            self.current_file_path,
            active_kind_label=active_kind_label,
        )
        if choice == "open":
            return False
        if choice == "replace":
            self.on_import_from_unity3d(bundle_path, confirm=True)
            return True
        self.set_status("Bundle drop cancelled.")
        return True

    def on_import_from_unity3d(
        self,
        file_path: Optional[Union[str, Path]] = None,
        confirm: bool = True,
    ) -> bool:
        """Import dialogue/rows/cues from another .unity3d/.asset bundle via preview, locks, and 1-step Undo (WISH-06)."""
        sub_session = vars(self).get("subtitle_session")
        if sub_session:
            sub_ws = vars(self).get("_subtitle_workspace")
            if sub_ws is not None and not sub_ws.flush_pending_edits():
                return False
            active_kind = "movie_subtitle"
        else:
            self._flush_quick_edit_session()
            if not self.current_doc or not self.current_doc.boxes:
                messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
                return False
            active_kind = "lipsync_others" if self._is_lipsync_doc(self.current_doc) else "story"

        if not file_path:
            init_dir = str(self.current_file_path.parent) if self.current_file_path else (
                str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) else ""
            )
            kw: Dict[str, Any] = {
                "title": "Import from .unity3d Bundle",
                "filetypes": [
                    ("Unity3D Bundles", "*.unity3d;*.asset"),
                    ("All Files (*.*)", "*.*"),
                ],
                "parent": self,
            }
            if init_dir and Path(init_dir).is_dir():
                kw["initialdir"] = init_dir
            selected = filedialog.askopenfilename(**kw)
            if not selected:
                return False
            target_file = Path(selected)
        else:
            target_file = Path(file_path)

        if not target_file.is_file():
            messagebox.showerror("File Not Found", f"Cannot find bundle file:\n{target_file}", parent=self)
            return False

        try:
            payload = extract_bundle_import_payload(target_file)
        except Exception as exc:
            self.logger.exception("Failed to read import bundle:", exc)
            messagebox.showerror("Import from .unity3d Failed", f"Could not load bundle:\n{exc}", parent=self)
            return False

        if payload.bundle_kind != active_kind:
            messagebox.showerror(
                "Bundle Type Mismatch",
                f"Cannot import a {bundle_kind_label(payload.bundle_kind)} bundle into an active "
                f"{bundle_kind_label(active_kind)} document.",
                parent=self,
            )
            return False

        if active_kind == "movie_subtitle":
            sub_ws = vars(self).get("_subtitle_workspace")
            if sub_ws is None:
                messagebox.showerror("Subtitle Workspace Unavailable", "Open a movie subtitle bundle first.", parent=self)
                return False
            return bool(
                sub_ws.import_cues(
                    target_file,
                    list(payload.subtitle_cues),
                    [f"Imported from .unity3d bundle '{target_file.name}' ({payload.asset_name})."],
                )
            )

        parsed = payload.parse_result
        if parsed is None or (not parsed.blocks and parsed.metadata.is_empty()):
            messagebox.showwarning(
                "Empty Bundle",
                f"No dialogue blocks or metadata found in '{target_file.name}'.",
                parent=self,
            )
            return False

        return self._show_paste_preview_and_apply(
            script_text="",
            source_label=f"Import .unity3d ({target_file.name})",
            confirm=confirm,
            _force_ordinary=True,
            parsed_result=parsed,
            start_box_index=0,
        )

    def _xuat_candidates(self):
        """Capture settings only. Resolve paths inside the scanner."""
        return tuple(vars(self).get("xuat_search_roots") or
                     ([self.project_folder] if vars(self).get("project_folder") else []))

    def _get_xuat_index_roots(self) -> List[Path]:
        return resolve_xuat_text_roots(self._xuat_candidates())

    def _cache_sources(self, include_disabled=False) -> CacheSources:
        # _get_backup_dir creates directories and must never be called by a reader.
        base = Path(self.backup_folder or SCRIPT_DIR / "backups")
        backup = base if base.name.casefold() == "backup translation" else base / "BackUp Translation"
        enabled = dict.fromkeys(self.xuat_cache_enabled, True) if include_disabled else self.xuat_cache_enabled
        return CacheSources(enabled["active"], backup if enabled["backup"] else None,
                            self._get_xuat_archive_dir() if enabled["archive"] else None)

    def _supersede_xuat_build(self):
        if self._xuat_loading and getattr(self, "_progress_mgr", None):
            self._progress_mgr.cancel("reload_xuat", self._xuat_index_seq)
        self._xuat_index_seq += 1
        if self._xuat_index_cancel is not None:
            self._xuat_index_cancel.set()
        self._xuat_index_cancel = None
        self._xuat_index_callbacks.clear()
        cancelled = vars(self).pop("_xuat_on_superseded", None)
        self._xuat_loading = False
        self._xuat_state = CacheState.UNINITIALIZED
        if self._xuat_index_poll_id is not None:
            self.after_cancel(self._xuat_index_poll_id)
            self._xuat_index_poll_id = None
        seq = self._xuat_index_seq
        if cancelled:
            cancelled()
        return seq

    def _publish_xuat(self, snapshot, *, unavailable=CacheState.FAILED):
        self._xuat_loading = False
        self._xuat_state = snapshot.state if snapshot is not None else unavailable
        snapshot_changed = snapshot != self.xuat_entries
        if snapshot_changed:
            self._xuat_revision += 1
            self._xuat_choices.clear()
            for mapping in (self._mtl_all_results, self._mtl_all_statuses, self._mtl_all_errors):
                for ctx in list(mapping):
                    if ctx[-1] == "XUAT Cache":
                        del mapping[ctx]
        self.xuat_index = snapshot.game if snapshot is not None else None
        self.xuat_entries = snapshot
        from ui.xuat_cache import external_gated, invalidate_external, sync_card, usable
        if snapshot_changed or not usable(self):
            invalidate_external(self)
        if self._mtl_drawer_cards:
            sync_card(self)
        if vars(self).get("_mtl_drawer_mode", "dialogue") == "all_script" and (
            (vars(self).get("var_mtl_all_engine") is not None and self.var_mtl_all_engine.get() == "XUAT Cache")
            or external_gated(self)
        ) and hasattr(self, "_refresh_mtl_all_script_view"):
            self._refresh_mtl_all_script_view(preserve_scroll=True)

    def _refresh_xuat_index_async(
        self,
        on_ready: Optional[Callable[[Optional[XuatIndex], Optional[str]], None]] = None,
        show_progress: bool = True,
        on_superseded: Optional[Callable[[], None]] = None,
    ) -> int:
        """Start background XUAT dictionary indexing and report via unified progress controller (Rule 15 / U-13)."""
        seq = self._supersede_xuat_build()
        if seq != self._xuat_index_seq:
            if on_superseded:
                on_superseded()
            return seq
        candidates = self._xuat_candidates()
        self._xuat_build_candidates = candidates
        sources = self._cache_sources()
        previous = self.xuat_entries
        old_game = self.xuat_index
        cancel_ev = self._xuat_index_cancel = threading.Event()
        if not candidates and not sources.backup and not sources.archive:
            # No configured paths to probe. Preserve the empty Import callback.
            self._publish_xuat(CacheSnapshot(sources, XuatIndex(), XuatIndex(), XuatIndex()))
            if on_ready is not None:
                on_ready(None, None)
            return seq

        self._xuat_loading = True
        self._xuat_state = CacheState.LOADING
        if self._mtl_drawer_cards:
            from ui.xuat_cache import sync_card
            sync_card(self)
        self._xuat_on_superseded = on_superseded
        if on_ready is not None:
            self._xuat_index_callbacks.append((seq, on_ready))

        mgr = getattr(self, "_progress_mgr", None) if show_progress else None
        if mgr is not None:
            mgr.start("reload_xuat", seq, "Reloading XUAT translations...", cancel_event=cancel_ev)

        # Capture pure-Python locals only (NEVER capture self/Tk widgets in worker closure!)
        out_q = self._xuat_index_queue
        progress_lock = mgr._progress_lock if mgr is not None else None
        latest_progress = mgr._latest_progress if mgr is not None else None

        def _on_idx_progress(cnt: int, fname: str) -> None:
            if cancel_ev.is_set() or progress_lock is None or latest_progress is None:
                return
            with progress_lock:
                latest_progress["reload_xuat"] = (seq, -1.0, f"Reloading XUAT ({cnt} files): {fname}")

        def _worker() -> None:
            try:
                idx = build_xuat_index(candidates, cancel_event=cancel_ev, progress_cb=_on_idx_progress,
                                       previous=old_game)
                snapshot = CacheSnapshot.build(sources, idx, previous, cancel_ev)
                if cancel_ev.is_set():
                    out_q.put(("xuat_index_error", seq, "Refresh cancelled"))
                else:
                    out_q.put(("xuat_index_ready", seq, snapshot))
            except Exception as exc:
                out_q.put(("xuat_index_error", seq, str(exc)))

        t = threading.Thread(target=_worker, daemon=True)
        try:
            t.start()
        except RuntimeError as exc:
            out_q.put(("xuat_index_error", seq, str(exc)))
        self._xuat_index_thread = t
        if self._xuat_index_poll_id is None and self.winfo_exists():
            self._xuat_index_poll_id = self.after(50, self._poll_xuat_index_queue)
        return seq

    def _poll_xuat_index_queue(self) -> None:
        """Poll background XUAT index builds strictly while a build is in flight (BUG-27 / U-13)."""
        self._xuat_index_poll_id = None
        if not self.winfo_exists() or getattr(self, "_destroyed", False):
            return
        processing_seq = self._xuat_index_seq
        latest_applied = False
        latest_idx: Optional[XuatIndex] = None
        latest_err: Optional[str] = None
        mgr = getattr(self, "_progress_mgr", None)

        try:
            while True:
                kind, seq, payload = self._xuat_index_queue.get_nowait()
                if seq != self._xuat_index_seq:
                    continue
                token = vars(self).get("_xuat_index_cancel")
                if token is not None and token.is_set():
                    kind, payload = "xuat_index_error", "Refresh cancelled"
                if kind == "xuat_index_ready":
                    snapshot = payload if isinstance(payload, CacheSnapshot) else None
                    if snapshot is not None:
                        if (snapshot.sources != self._cache_sources()
                                or vars(self).get("_xuat_build_candidates", ()) != self._xuat_candidates()):
                            self._refresh_xuat_index_async()
                            return
                        self._publish_xuat(payload)
                        payload = payload.game
                    else:
                        # Legacy queue producers supply a bare active-game index.
                        self.xuat_index = payload
                        self.xuat_entries = None
                        self._xuat_state = CacheState.UNINITIALIZED
                        self._xuat_loading = False
                    latest_idx = payload
                    latest_applied = True
                    # Report all enabled categories before legacy Import receives game only.
                    if snapshot is not None:
                        total_fail = snapshot.total_failure_count() if hasattr(snapshot, "total_failure_count") else 0
                        n_warn = snapshot.decode_warning_count() if hasattr(snapshot, "decode_warning_count") else 0
                        logger = vars(self).get("logger") if hasattr(self, "__dict__") else getattr(self, "logger", None)
                        if logger is not None:
                            if not snapshot.complete or total_fail > 0:
                                logger.warning(
                                    "XUAT Index",
                                    f"XUAT scan incomplete ({total_fail} failure(s)): {snapshot.problem}",
                                )
                                for diag_line in snapshot.diagnostic_lines(max_items=20):
                                    logger.warning("XUAT Index", f"  {diag_line}")
                            if n_warn > 0:
                                logger.warning(
                                    "XUAT Index",
                                    f"XUAT scan skipped {n_warn} corrupt file(s); healthy files remain active (missing entries may fall back to external MTL).",
                                )
                                if hasattr(snapshot, "warning_diagnostic_lines"):
                                    for warn_line in snapshot.warning_diagnostic_lines(max_items=20):
                                        logger.warning("XUAT Index", f"  {warn_line}")
                            excluded_rows = [
                                (cat_name, ex_path)
                                for cat_name, idx in snapshot.enabled.items()
                                for ex_path in getattr(idx, "excluded_paths", ())
                            ]
                            if excluded_rows:
                                logger.info(
                                    "XUAT Index",
                                    f"XUAT excluded {len(excluded_rows)} path(s): "
                                    + ", ".join(f"[{c}] {p}" for c, p in excluded_rows[:10]),
                                )
                        if mgr is not None:
                            if snapshot.complete:
                                if n_warn > 0:
                                    first_warn = snapshot.first_warning_summary() if hasattr(snapshot, "first_warning_summary") else ""
                                    warn_msg = f"{snapshot.summary()} — {first_warn}" if first_warn else snapshot.summary()
                                    mgr.complete("reload_xuat", seq, warn_msg)
                                else:
                                    mgr.complete("reload_xuat", seq, snapshot.summary())
                            else:
                                first_diag = snapshot.first_failure_summary() if hasattr(snapshot, "first_failure_summary") else ""
                                fail_msg = f"{snapshot.summary()} — {first_diag}" if first_diag else snapshot.summary()
                                mgr.fail("reload_xuat", seq, fail_msg)
                    elif mgr is not None:
                        n_indexed = len(getattr(payload, "files_indexed", ())) if payload is not None else 0
                        n_scanned = getattr(payload, "files_scanned", n_indexed) if payload is not None else 0
                        n_skipped = len(getattr(payload, "skipped_files", ())) if payload is not None else 0
                        n_entries = getattr(payload, "entries_read", getattr(payload, "entry_count", 0)) if payload is not None else 0
                        n_unique = getattr(payload, "unique_keys", 0) if payload is not None else 0
                        n_dup = getattr(payload, "duplicate_entries", 0) if payload is not None else 0
                        skip_part = f", Skipped: {n_skipped}" if n_skipped else ""
                        mgr.complete(
                            "reload_xuat",
                            seq,
                            (
                                f"XUAT index reloaded (Scanned: {n_scanned}, Indexed: {n_indexed}"
                                f"{skip_part} | Entries: {n_entries}, Unique: {n_unique}, Dup: {n_dup})."
                            ),
                        )
                elif kind == "xuat_index_error":
                    if vars(self).get("_xuat_loading"):
                        self._publish_xuat(None)
                    self.logger.warning("XUAT Index", f"Background XUAT index failed: {payload}")
                    latest_err = str(payload)
                    latest_applied = True
                    if mgr is not None:
                        if payload == "Refresh cancelled":
                            mgr.cancel("reload_xuat", seq, payload)
                        else:
                            mgr.fail("reload_xuat", seq, f"XUAT index reload failed: {payload}")
        except queue.Empty:
            pass

        if latest_applied:
            self._xuat_on_superseded = None
            pending_cbs = list(getattr(self, "_xuat_index_callbacks", ()))
            self._xuat_index_callbacks = []
            for _cb_seq, cb in pending_cbs:
                if processing_seq != self._xuat_index_seq or getattr(self, "_destroyed", False):
                    break
                try:
                    cb(latest_idx, latest_err)
                except Exception as exc:
                    self.logger.exception("XUAT refresh callback failed", exc)
        elif self.winfo_exists() and not getattr(self, "_destroyed", False):
            self._xuat_index_poll_id = self.after(50, self._poll_xuat_index_queue)

    def _get_or_build_xuat_index(self, force_rebuild: bool = False) -> XuatIndex:
        """Return unified XuatIndex (D11), building synchronously if not yet cached."""
        strict_roots = self._get_xuat_index_roots()
        self._supersede_xuat_build()
        # The synchronous Import API never discovers auxiliary sources or
        # authorizes a cache-enabled request. Those require a fresh worker scan.
        previous = None if force_rebuild else self.xuat_index
        self._publish_xuat(None, unavailable=CacheState.UNINITIALIZED)
        idx = self.xuat_index = build_xuat_index(strict_roots, previous=previous)
        return idx

    def on_import_from_xuat(self, xuat_index: Optional[XuatIndex] = None) -> Optional["ImportFromXUATDialog"]:
        """Open separate floating Import from XUAT resolver; auto-closes MTL drawer (FEAT-14 / U-B34)."""
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
            return None

        # Auto-close docked MTL drawer when opening Import from XUAT
        if getattr(self, "_side_drawer_visible", False) and getattr(self, "_side_drawer_tab", "") == "mtl":
            self._close_side_drawer()

        idx = xuat_index if xuat_index is not None else self._get_or_build_xuat_index()
        existing = getattr(self, "_import_xuat_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
                    return existing
            except Exception:
                pass

        dlg = ImportFromXUATDialog(self, idx)
        self._import_xuat_dialog = dlg
        return dlg

    def _get_xuat_archive_dir(self) -> Path:
        """Return configured XUAT archive directory, defaulting to SCRIPT_DIR/backups/xuat_archive."""
        raw_dir = getattr(self, "xuat_archive_dir", None)
        if raw_dir:
            return Path(raw_dir)
        return default_archive_dir(SCRIPT_DIR)

    def _on_toggle_xuat_safety_backup(self) -> None:
        """Toggle automatic XUAT safety backups (Debug > Safety), requiring confirmation to turn OFF."""
        new_val = bool(self.var_xuat_safety_backup.get())
        if not new_val:
            ok = messagebox.askyesno(
                "Disable Automatic XUAT Safety Backups?",
                "Disabling 'Auto-backup XUAT files before cleanup edits' means modified or emptied "
                "XUAT files will NOT receive a per-file safety backup before cleanup writes.\n\n"
                "Disable automatic XUAT safety backups?",
                icon="warning",
                default=messagebox.NO,
                parent=self,
            )
            if not ok:
                self.var_xuat_safety_backup.set(True)
                self.xuat_safety_backup_enabled = True
                return
        self.xuat_safety_backup_enabled = new_val
        self._save_user_prefs(silent=True)
        state_lbl = "ON" if new_val else "OFF (Not Recommended)"
        self.logger.info("UI / Theme / Config", f"XUAT cleanup safety backup toggled: {state_lbl}")
        self.lbl_status.config(text=f"XUAT cleanup safety backup: {state_lbl}")
        cleanup_dlg = getattr(self, "_xuat_cleanup_dialog", None)
        if cleanup_dlg is not None:
            try:
                if cleanup_dlg.winfo_exists():
                    cleanup_dlg._refresh_safety_banner()
            except Exception:
                pass

    def _on_xuat_cleanup_settings_dialog(self) -> Optional["XuatCleanupSettingsDialog"]:
        """Open Debug > Safety > XUAT Cleanup & Archive Settings... modal dialog."""
        existing = getattr(self, "_xuat_cleanup_settings_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
                    return existing
            except Exception:
                pass
        dlg = XuatCleanupSettingsDialog(self)
        self._xuat_cleanup_settings_dialog = dlg
        return dlg

    def _close_existing_xuat_cleanup_dialog(self) -> bool:
        """Close any existing _xuat_cleanup_dialog safely; clear reference only when destroyed (MAP-019)."""
        existing = getattr(self, "_xuat_cleanup_dialog", None)
        if existing is None:
            return True
        still_exists = False
        try:
            still_exists = bool(existing.winfo_exists())
        except tk.TclError:
            still_exists = False
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.warning("XUAT Cleanup", f"Failed checking XUAT cleanup dialog state: {exc}")
            return False

        if still_exists:
            try:
                if hasattr(existing, "_on_close"):
                    existing._on_close(interactive=False)
                else:
                    existing.destroy()
            except tk.TclError as exc:
                if getattr(self, "logger", None):
                    self.logger.warning("XUAT Cleanup", f"TclError closing XUAT cleanup dialog: {exc}")
            except Exception as exc:
                if getattr(self, "logger", None):
                    self.logger.error("XUAT Cleanup", f"Failed closing existing XUAT cleanup dialog: {exc}")
                return False

            try:
                still_exists = bool(existing.winfo_exists())
            except tk.TclError:
                still_exists = False
            except Exception as exc:
                if getattr(self, "logger", None):
                    self.logger.warning("XUAT Cleanup", f"Failed verifying XUAT cleanup dialog teardown: {exc}")
                return False

        if still_exists:
            if getattr(self, "logger", None):
                self.logger.warning("XUAT Cleanup", "Existing XUAT cleanup dialog remains alive after close; keeping reference.")
            return False

        self._xuat_cleanup_dialog = None
        return True

    def on_clean_archive_xuat(self, xuat_index: Optional[XuatIndex] = None) -> Optional["XuatCleanupDialog"]:
        """Open XUAT Translation Archiving dialog asynchronously against the active story (Tools -> XUAT Translation Archiving...)."""
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
            return None

        if not self._close_existing_xuat_cleanup_dialog():
            existing = getattr(self, "_xuat_cleanup_dialog", None)
            if existing is not None:
                try:
                    if existing.winfo_exists():
                        existing.lift()
                        existing.focus_force()
                except tk.TclError:
                    pass
            return existing

        fps = dict(getattr(xuat_index, "file_fingerprints", {}) or {}) if xuat_index is not None else {}
        dlg = XuatCleanupDialog(
            self,
            xuat_index=xuat_index,
            doc=self.current_doc,
            applied_records=(),
            source_fingerprints=fps,
            mode="manual",
            xuat_roots=self._get_xuat_index_roots() if xuat_index is None else None,
        )
        self._xuat_cleanup_dialog = dlg
        return dlg

    def on_export_script(self, file_path: Optional[Union[str, Path]] = None) -> Optional[Path]:
        """Export active story in CSIF format to a file (Ctrl+Shift+E)."""
        if vars(self).get("subtitle_session"):
            return self._subtitle_workspace.export_script(file_path)
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
            return None

        if not file_path:
            init_name = f"{self.current_file_path.stem}.csif.txt" if self.current_file_path else "story_export.csif.txt"
            file_types = [
                ("CSIF Text File (*.txt)", "*.txt"),
                ("CSIF Script (*.csif)", "*.csif"),
                ("All Files (*.*)", "*.*"),
            ]
            selected = filedialog.asksaveasfilename(
                title="Export Script (CSIF)",
                defaultextension=".txt",
                initialfile=init_name,
                filetypes=file_types,
                parent=self,
            )
            if not selected:
                return None
            target_path = Path(selected)
        else:
            target_path = Path(file_path)

        self._commit_widget_edit()
        try:
            csif_text = serialize(self.current_doc, scope="all", include_metadata="auto")
            if not self._guard_save_plain_text_xu003(csif_text, target_path):
                return None
            target_path.parent.mkdir(parents=True, exist_ok=True)
            write_atomic_encoded(target_path, csif_text, encoding="utf-8", newline="\n")
        except Exception as exc:
            self.logger.exception("Failed to export script:", exc)
            messagebox.showerror("Export Failed", f"Could not write export file:\n{exc}", parent=self)
            return None

        box_count = len(self.current_doc.boxes)
        self.show_toast(f"✓ Exported {box_count} boxes to {target_path.name}")
        self.lbl_status.config(text=f"Exported script to {target_path}")
        return target_path

    # Universal alias for cross-box script pasting
    on_apply_translation_clipboard = on_paste_cross_box

    def _get_word_wrap_params(self) -> Tuple[Callable[[str], int], int]:
        """Return (measure_fn, constant_54d_safe_width) calibrated to Nunito Bold 54d."""
        f = self._get_dialogue_measure_font()
        safe_w = self._get_54d_reference_safe_w()
        return f.measure, safe_w

    def apply_auto_word_wrap(
        self,
        scope: str = "all",
        reflow_existing_breaks: bool = False,
        *,
        allow_tier2_tolerance: bool = False,
        auto_insert_boxes: bool = False,
    ) -> Dict[str, int]:
        """Apply lossless active-font Auto Word Wrap with optional Tier-2 tolerance and auto-insert spillover."""
        stats = {
            "wrapped": 0,
            "skipped_locked": 0,
            "still_over_3": 0,
            "total_targets": 0,
            "inserted_boxes": 0,
            "skipped_tolerance": 0,
            "skipped_multiseg_split": 0,
        }
        doc = self.current_doc
        if not doc or not doc.boxes:
            self.show_toast("No story document loaded")
            return stats

        effective_auto_insert = bool(
            auto_insert_boxes and getattr(doc, "supports_structural_edits", True)
        )
        if effective_auto_insert:
            journal = getattr(self, "undo_journal", None)
            if journal is not None:
                j_lock = getattr(journal, "_lock", None)
                if j_lock is not None:
                    with j_lock:
                        in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
                else:
                    in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
                if in_batch:
                    self.show_toast("Cannot auto-insert continuation boxes while an undo batch is active", is_error=True)
                    return stats

        self._commit_widget_edit()
        self._flush_quick_edit_session()
        if effective_auto_insert and getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            if hasattr(self, "_flush_continuous_card_edits"):
                self._flush_continuous_card_edits()

        total = len(doc.boxes)
        if scope == "current":
            if getattr(self, "is_box0_active", False):
                self.show_toast("Box 0 metadata cannot be word-wrapped.")
                return stats
            targets = [self.current_box_idx] if 0 <= self.current_box_idx < total else []
        elif scope == "selected":
            targets = sorted(i for i in getattr(self, "_selected_boxes", set()) if 0 <= i < total)
        else:
            targets = list(range(total))

        stats["total_targets"] = len(targets)
        if not targets:
            self.show_toast("No dialogue boxes selected for Auto Word Wrap.")
            return stats

        measure_fn, safe_w = self._get_word_wrap_params()
        tier_widths = self._get_tier_reference_widths()
        tol_w = tier_widths[59] if allow_tier2_tolerance else None

        has_state_snapshot = callable(getattr(doc, "snapshot_state", None)) and callable(
            getattr(doc, "restore_state", None)
        )
        old_doc_state: Any = None
        old_records: Optional[List[Any]] = None
        old_removed: Optional[Set[int]] = None
        old_locked_uids: Optional[Set[int]] = None
        old_jp_by_uid: Optional[Dict[int, str]] = None
        old_modified_boxes: Set[int] = set(getattr(self, "_modified_boxes", set()) or ())
        old_modified_uids: Optional[Set[int]] = None
        old_selected_boxes: Optional[Set[int]] = None
        box0_selected = False
        selected_uids: Set[int] = set()
        active_box_uid: Optional[int] = None
        old_box_idx = int(getattr(self, "current_box_idx", 0))
        old_is_box0 = bool(getattr(self, "is_box0_active", False))

        self._sync_modified_uids_from_indices()
        if not hasattr(self, "_modified_box_uids"):
            self._modified_box_uids = set()
        if not hasattr(self, "_selected_boxes") or not isinstance(self._selected_boxes, set):
            self._selected_boxes = set()
        if has_state_snapshot:
            old_doc_state = doc.snapshot_state()
        else:
            old_records = copy.deepcopy(doc.records)
            old_removed = set(doc.removed_records)
        old_modified_uids = set(self._modified_box_uids)
        old_selected_boxes = set(self._selected_boxes)

        if effective_auto_insert:
            old_locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())
            old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
            box0_selected = (-1 in old_selected_boxes)
            selected_uids = {
                _get_box_uid(doc.boxes[i])
                for i in old_selected_boxes
                if isinstance(i, int) and 0 <= i < len(doc.boxes) and _get_box_uid(doc.boxes[i]) is not None
            }
            if not old_is_box0 and 0 <= old_box_idx < len(doc.boxes):
                active_box_uid = _get_box_uid(doc.boxes[old_box_idx])

        def _restore_wrap_snapshot() -> None:
            if has_state_snapshot:
                doc.restore_state(old_doc_state)
            elif old_records is not None and old_removed is not None:
                doc.records = old_records
                doc.removed_records = old_removed
                doc._rebuild_boxes()
            if hasattr(self, "_modified_boxes"):
                self._modified_boxes = set(old_modified_boxes)
            if old_modified_uids is not None:
                self._modified_box_uids = set(old_modified_uids)
            if old_selected_boxes is not None:
                self._selected_boxes = set(old_selected_boxes)
            self._resync_box_indices_from_uids()

        wrapped_count = 0
        skipped_locked = 0
        still_over_3 = 0
        inserted_boxes = 0
        skipped_tolerance = 0
        skipped_multiseg_split = 0
        pending_deltas: List[BoxEditDelta] = []
        iter_targets = list(reversed(targets)) if effective_auto_insert else targets

        try:
            for b_idx in iter_targets:
                if not (0 <= b_idx < len(doc.boxes)):
                    continue
                if self.is_box_locked(b_idx):
                    skipped_locked += 1
                    continue

                box = doc.boxes[b_idx]
                b_uid = _get_box_uid(box)
                old_sp = box.speaker
                old_tx = box.clean_text

                if len(box.segs) > 1:
                    if tol_w is not None:
                        combined_check = wrap_text(
                            old_tx,
                            measure_fn,
                            safe_w,
                            reflow_existing_breaks=reflow_existing_breaks,
                            tolerance_max_width_px=tol_w,
                            max_lines=DIALOGUE_MAX_LINES,
                        )
                        if combined_check.skipped_tolerance and not combined_check.changed:
                            skipped_tolerance += 1
                            continue
                    old_segs = [game_to_xuat(s.text) for s in box.segs]
                    new_segs = [
                        wrap_text(
                            seg_tx,
                            measure_fn,
                            safe_w,
                            reflow_existing_breaks=reflow_existing_breaks,
                            max_lines=DIALOGUE_MAX_LINES,
                        ).wrapped_text
                        if seg_tx
                        else ""
                        for seg_tx in old_segs
                    ]
                    if new_segs != old_segs:
                        joined_tx = "".join(new_segs)
                        doc.inject_box(b_idx, old_sp, joined_tx, seg_texts=new_segs)
                        refreshed_box = doc.boxes[b_idx]
                        committed_tx = refreshed_box.clean_text
                        committed_new_segs = [game_to_xuat(s.text) for s in refreshed_box.segs]
                        pending_deltas.append(
                            BoxEditDelta(
                                box_index=b_idx,
                                old_speaker=old_sp,
                                new_speaker=old_sp,
                                old_text=old_tx,
                                new_text=committed_tx,
                                file_path=str(self.current_file_path or ""),
                                box_uid=b_uid,
                                source="word_wrap",
                                old_seg_texts=old_segs,
                                new_seg_texts=committed_new_segs,
                            )
                        )
                        self._modified_boxes.add(b_idx)
                        self._track_modified_box_uid(b_idx)
                        if b_uid is not None and hasattr(self, "_modified_box_uids"):
                            self._modified_box_uids.add(b_uid)
                        wrapped_count += 1
                else:
                    res = wrap_text(
                        old_tx,
                        measure_fn,
                        safe_w,
                        reflow_existing_breaks=reflow_existing_breaks,
                        tolerance_max_width_px=tol_w,
                        max_lines=DIALOGUE_MAX_LINES,
                    )
                    if res.skipped_tolerance and not res.changed:
                        skipped_tolerance += 1
                        continue
                    chunks = (
                        split_wrapped_lines_into_boxes(res.wrapped_text, max_lines=DIALOGUE_MAX_LINES)
                        if (effective_auto_insert and res.new_lines > DIALOGUE_MAX_LINES)
                        else [res.wrapped_text]
                    )
                    if len(chunks) > 1:
                        doc.inject_box(b_idx, old_sp, chunks[0])
                        self._modified_boxes.add(b_idx)
                        self._track_modified_box_uid(b_idx)
                        if b_uid is not None and hasattr(self, "_modified_box_uids"):
                            self._modified_box_uids.add(b_uid)
                        prev_idx = b_idx
                        for chunk_tx in chunks[1:]:
                            ins_idx = insert_continuation_box(doc, prev_idx)
                            ins_box = doc.boxes[ins_idx]
                            doc.inject_box(ins_idx, ins_box.speaker, chunk_tx)
                            ins_uid = _get_box_uid(doc.boxes[ins_idx])
                            if ins_uid is not None and hasattr(self, "_modified_box_uids"):
                                self._modified_box_uids.add(ins_uid)
                            prev_idx = ins_idx
                            inserted_boxes += 1
                        wrapped_count += 1
                    elif res.changed:
                        doc.inject_box(b_idx, old_sp, res.wrapped_text)
                        refreshed_box = doc.boxes[b_idx]
                        committed_tx = refreshed_box.clean_text
                        pending_deltas.append(
                            BoxEditDelta(
                                box_index=b_idx,
                                old_speaker=old_sp,
                                new_speaker=old_sp,
                                old_text=old_tx,
                                new_text=committed_tx,
                                file_path=str(self.current_file_path or ""),
                                box_uid=b_uid,
                                source="word_wrap",
                                old_seg_texts=None,
                                new_seg_texts=None,
                            )
                        )
                        self._modified_boxes.add(b_idx)
                        self._track_modified_box_uid(b_idx)
                        if b_uid is not None and hasattr(self, "_modified_box_uids"):
                            self._modified_box_uids.add(b_uid)
                        wrapped_count += 1

                if self._measure_dialogue_metrics(doc.boxes[b_idx].clean_text)["has_line_overflow"]:
                    still_over_3 += 1
                    if effective_auto_insert and len(doc.boxes[b_idx].segs) > 1:
                        skipped_multiseg_split += 1
        except Exception as exc:
            _restore_wrap_snapshot()
            if getattr(self, "logger", None):
                self.logger.error("WordWrap", f"Auto Word Wrap failed: {exc}")
            self.show_toast(f"Auto Word Wrap failed: {exc}", is_error=True)
            return stats

        if inserted_boxes > 0 and old_records is not None and old_removed is not None:
            new_box_idx = old_box_idx
            if active_box_uid is not None:
                resolved = next(
                    (i for i, b in enumerate(doc.boxes) if _get_box_uid(b) == active_box_uid),
                    None,
                )
                if resolved is not None:
                    new_box_idx = resolved
            delta = DocumentRecordsDelta(
                file_path=str(self.current_file_path or ""),
                old_records=old_records,
                new_records=copy.deepcopy(doc.records),
                old_removed_records=old_removed,
                new_removed_records=set(doc.removed_records),
                old_box_idx=old_box_idx,
                new_box_idx=new_box_idx,
                old_is_box0=old_is_box0,
                new_is_box0=old_is_box0,
                old_locked_uids=old_locked_uids or set(),
                new_locked_uids=set(old_locked_uids or ()),
                old_jp_by_uid=old_jp_by_uid or {},
                new_jp_by_uid=dict(old_jp_by_uid or {}),
                old_modified_uids=old_modified_uids,
                new_modified_uids=set(self._modified_box_uids),
            )
            try:
                self._clear_widget_owners()
                self.undo_journal.record(delta, label="Auto Word Wrap (+Insert Boxes)")
            except Exception as exc:
                doc.records = old_records
                doc.removed_records = old_removed
                doc._rebuild_boxes()
                if old_modified_uids is not None:
                    self._modified_box_uids = old_modified_uids
                if old_selected_boxes is not None:
                    self._selected_boxes = old_selected_boxes
                self._resync_box_indices_from_uids()
                if getattr(self, "logger", None):
                    self.logger.error("WordWrap", f"Failed to record Auto Word Wrap undo delta: {exc}")
                self.show_toast(f"Failed to record Auto Word Wrap undo state: {exc}", is_error=True)
                return stats

            remapped_sel = {
                i for i, b in enumerate(doc.boxes)
                if _get_box_uid(b) in selected_uids
            }
            if box0_selected and doc.has_metadata():
                remapped_sel.add(-1)
            self._selected_boxes = remapped_sel
            self._reset_as_selection_anchor()
            self.current_box_idx = max(0, min(new_box_idx, len(doc.boxes) - 1))
            if self.current_file_path and hasattr(self, "open_documents"):
                open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else Path(self.current_file_path).resolve()
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
                    self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)
            self._resync_box_indices_from_uids()
        elif pending_deltas:
            try:
                with self.undo_journal.batch(
                    "Auto Word Wrap",
                    file_path=str(self.current_file_path or ""),
                ):
                    for b_delta in pending_deltas:
                        self.undo_journal.record(b_delta)
            except Exception as exc:
                _restore_wrap_snapshot()
                if getattr(self, "logger", None):
                    self.logger.error("WordWrap", f"Failed to record Auto Word Wrap undo delta: {exc}")
                self.show_toast(f"Failed to record Auto Word Wrap undo state: {exc}", is_error=True)
                return stats

        if wrapped_count > 0 or inserted_boxes > 0:
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()
            if inserted_boxes > 0:
                dual = getattr(self, "_dual_view_controller", None)
                if dual is not None:
                    dual.refresh_source()
                    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
                        sync_cards = getattr(dual, "_sync_pool_cards", None)
                        if callable(sync_cards):
                            sync_cards()
                self._sync_edit_menu_states()
            self._update_char_overflow_indicator()

        parts = [f"Wrapped {wrapped_count}"]
        if inserted_boxes > 0:
            parts.append(f"Inserted {inserted_boxes} continuation box(es)")
        if skipped_tolerance > 0:
            parts.append(f"Kept {skipped_tolerance} in Tier-2 tolerance")
        parts.append(f"Skipped {skipped_locked} locked")
        parts.append(f"{still_over_3} still >3 lines")
        summary = " | ".join(parts)
        self.show_toast(summary)
        if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
            self.lbl_status.config(text=summary)
        return {
            "wrapped": wrapped_count,
            "skipped_locked": skipped_locked,
            "still_over_3": still_over_3,
            "total_targets": len(targets),
            "inserted_boxes": inserted_boxes,
            "skipped_tolerance": skipped_tolerance,
            "skipped_multiseg_split": skipped_multiseg_split,
        }

    def on_open_auto_word_wrap(self) -> Optional["AutoWordWrapDialog"]:
        """Open the Auto Word Wrap dialog (Tools -> Auto Word Wrap...)."""
        if not self.current_doc or not self.current_doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
            return None
        self._commit_widget_edit()
        dlg = AutoWordWrapDialog(self)
        self._auto_word_wrap_dialog = dlg
        return dlg

    def on_clear_dialogue_skeleton(self) -> None:
        """Clear all dialogue text across all boxes, keeping speaker names and skeleton intact."""
        if not self.current_doc or not self.current_doc.boxes:
            self.show_toast("No story document loaded")
            return
        if self._reject_unsupported_structural_op("Clear dialogue skeleton"):
            return
        total = len(self.current_doc.boxes)
        ans = messagebox.askyesno(
            "Clear Dialogue Skeleton",
            f"Clear all dialogue text across all {total} boxes?\n\n"
            "This preserves speaker names, tags, and box timing while resetting dialogue to blank for a fresh translation pass.\n\n"
            "This operation can be undone via Ctrl+Z."
        )
        if not ans:
            return

        cleared_count = 0
        preserved_count = 0
        self._flush_quick_edit_session()
        self.undo_journal.begin_batch("Clear Dialogue Skeleton")
        try:
            for i, box in enumerate(self.current_doc.boxes):
                if self.is_box_locked(i):
                    preserved_count += 1
                    continue
                if box.clean_text:
                    old_sp = box.speaker
                    old_tx = box.clean_text
                    box_uid = box.uid
                    try:
                        self.current_doc.inject_box(i, old_sp, "")
                    except Exception as e:
                        self.logger.exception(f"Failed to clear box {i}:", e)
                        continue

                    self.undo_journal.record(
                        BoxEditDelta(
                            box_index=i,
                            old_speaker=old_sp,
                            new_speaker=old_sp,
                            old_text=old_tx,
                            new_text="",
                            file_path=str(self.current_file_path) if self.current_file_path else "",
                            box_uid=box_uid,
                            source="clear",
                        )
                    )
                    self._modified_boxes.add(i)
                    self._track_modified_box_uid(i)
                    cleared_count += 1
        finally:
            self.undo_journal.end_batch()

        if cleared_count > 0:
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()

        msg = f"Cleared dialogue skeleton for {cleared_count} boxes"
        if preserved_count > 0:
            msg += f" (preserved {preserved_count} locked)"
        self.show_toast(f"✓ {msg}")
        self.lbl_status.config(text=f"{msg}.")

    def on_about(self) -> None:
        """Show modal About dialog with Support Me launcher (U05, Rule 3)."""
        existing = getattr(self, "_about_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_set()
                    return
            except Exception:
                pass

        t = self.theme
        fg_panel = best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
        fg_muted = _wcag_muted_fg(t["fg_muted"], t["bg_panel"], fg_panel)

        dlg = tk.Toplevel(self)
        self._about_dialog = dlg
        dlg.title("About Misora: Story Editor")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.configure(bg=t["bg_panel"])
        apply_window_icon(dlg)

        body = tk.Frame(dlg, bg=t["bg_panel"], padx=22, pady=18)
        body.pack(fill="both", expand=True)

        tk.Label(
            body,
            text="PriconneRe:TL",
            font=("Segoe UI", 16, "bold"),
            bg=t["bg_panel"],
            fg=t["misora_pink"],
        ).pack(anchor="center")

        tk.Label(
            body,
            text="Misora: Story Editor",
            font=("Segoe UI", 13, "bold"),
            bg=t["bg_panel"],
            fg=fg_panel,
        ).pack(anchor="center", pady=(2, 0))

        tk.Label(
            body,
            text=f"v{__version__}",
            font=("Segoe UI", 10, "bold"),
            bg=t["bg_panel"],
            fg=fg_panel,
        ).pack(anchor="center", pady=(2, 10))

        tk.Label(
            body,
            text=(
                "A specialized GUI text editor for Princess Connect! Re:Dive\n"
                "Unity3D story bundles (.unity3d) and XUAT translation files.\n\n"
                "Created by Cornelia · PriconneRe:TL\n"
                "MIT License — Built for the Princess Connect! Re:Dive Modding Community."
            ),
            font=("Segoe UI", 9),
            bg=t["bg_panel"],
            fg=fg_muted,
            justify="center",
        ).pack(anchor="center", pady=(0, 14))

        def _close_about(_e: Optional[tk.Event] = None) -> None:
            if self._about_dialog is dlg:
                self._about_dialog = None
            safe_grab_release(dlg)
            try:
                if dlg.winfo_exists():
                    dlg.destroy()
            except Exception:
                pass

        def _launch_support() -> None:
            _close_about()
            self.on_support_me()

        btn_row = tk.Frame(body, bg=t["bg_panel"])
        btn_row.pack(fill="x")

        ttk.Button(
            btn_row,
            text="Support the Creator",
            style="Pink.TButton",
            command=_launch_support,
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))

        ttk.Button(
            btn_row,
            text="Close",
            style="TButton",
            command=_close_about,
        ).pack(side="right", expand=True, fill="x", padx=(6, 0))

        dlg.protocol("WM_DELETE_WINDOW", _close_about)
        dlg.bind("<Escape>", _close_about)

        dlg.update_idletasks()
        try:
            px = self.winfo_rootx() + (self.winfo_width() - dlg.winfo_width()) // 2
            py = self.winfo_rooty() + (self.winfo_height() - dlg.winfo_height()) // 2
            dlg.geometry(f"+{max(0, px)}+{max(0, py)}")
        except Exception:
            pass
        try:
            dlg.grab_set()
        except Exception:
            pass

    def on_support_me(self) -> None:
        """Open the SupportMeDialog with sequential-frame GIF streaming (U05)."""
        existing = getattr(self, "_support_me_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_set()
                    return
            except Exception:
                pass
        self._support_me_dialog = SupportMeDialog(self)


# =============================================================================
# Support Me Dialog (U05 — Sequential-Frame GIF Streaming)
# =============================================================================
# =============================================================================
# Script Paste / Import Preview Dialog (Phase 4)
# =============================================================================
# =============================================================================
# Auto Word Wrap Dialog (S06 / U07)
# =============================================================================
# =============================================================================
# Floating Import from XUAT Resolver Dialog (S22 / FEAT-14 / U-B34)
# =============================================================================


# =============================================================================
# Translator Suite Dialogs (#4A, #16, #17)
# =============================================================================

def main():
    """
    Application entry point.

    Initializes MisoraApp with a fast, lightweight splash screen
    running as a Toplevel of the root application window to avoid
    multi-root Tkinter event loop conflicts and variable orphaning.
    """
    init_process_dpi_awareness()

    initial_file = None
    show_splash = True
    no_wizard = False
    for arg in sys.argv[1:]:
        if arg in ("--no-splash", "-ns"):
            show_splash = False
        elif arg == "--no-wizard":
            no_wizard = True
        elif not arg.startswith("-") and initial_file is None:
            initial_file = arg

    app = MisoraApp(
        initial_file,
        show_splash=show_splash,
        allow_first_run_wizard=(not no_wizard and initial_file is None),
    )
    app.mainloop()


if __name__ == "__main__":
    main()
