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
BOOT_GUARD_CONSOLE = _boot_guard_module.install_boot_guard(_boot_guard_module.application_directory(), _boot_sys.argv)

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

# The frozen app loads code only from the bundle, never from writable state.
SCRIPT_DIR = _boot_guard_module.application_directory()
if not getattr(sys, "frozen", False):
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
from ui.legacy_seam import is_alt_modifier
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
        DecodedText, ExternalFileModifiedError, detect_encoding_and_decode, encode_with_metadata,
        read_text_file_strictly, write_atomic_bytes, write_atomic_encoded,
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
        game_to_xuat, UnwrapResult, WrapResult, split_wrapped_lines_into_boxes, strip_carryover_tag_seam, unwrap_text, wrap_text,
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
        merge_artificial_continuation_boxes,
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
        DecodedText, ExternalFileModifiedError, detect_encoding_and_decode, encode_with_metadata,
        read_text_file_strictly, write_atomic_bytes, write_atomic_encoded,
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
        game_to_xuat, UnwrapResult, WrapResult, split_wrapped_lines_into_boxes, strip_carryover_tag_seam, unwrap_text, wrap_text,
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
        merge_artificial_continuation_boxes,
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

from ui.kernels import (
    adv_host_kernel,
    box_clipboard_raw_kernel,
    box_edit_kernel,
    bundle_tools_kernel,
    document_io_kernel,
    glossary_host_kernel,
    lifecycle_prefs_kernel,
    mtl_host_kernel,
    persistence_kernel,
    replace_kernel,
    theme_style_kernel,
    undo_kernel,
    word_wrap_kernel,
    xuat_host_kernel,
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


def _put_queue_cancellable(q: queue.Queue, item: Any, cancel_event: Optional[threading.Event] = None,
        legacy_flag_getter: Optional[Callable[[], bool]] = None) -> bool:
    return mtl_host_kernel._put_queue_cancellable(q, item, cancel_event, legacy_flag_getter)


def _get_app_version() -> str:
    """Retrieve application version string from root __init__.py as single source of truth (Rule 21)."""
    try:
        import __init__ as _root_init
        if hasattr(_root_init, "__version__"):
            return _root_init.__version__
    except Exception:
        pass
    try:
        init_file = Path(__file__).resolve().with_name("__init__.py")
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
    *,
    expected_source_sha256: Optional[str] = None,
    verify_postimage: bool = False,
) -> None:
    """Write text content atomically: delegates to write_atomic_encoded (S3 / S8b-3 / S04-B08)."""
    kwargs: Dict[str, Any] = {
        "encoding": encoding,
        "has_bom": has_bom,
        "newline": newline,
    }
    if expected_source_sha256 is not None:
        kwargs["expected_source_sha256"] = expected_source_sha256
    if verify_postimage:
        kwargs["verify_postimage"] = True
    write_atomic_encoded(path, content, **kwargs)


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
    return adv_host_kernel._commit_adv_change(app, delta, label=label, reverse=reverse)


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
    except Exception as primary:
        try:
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
            resync = _safe_host_attr(app, "_resync_box_indices_from_uids")
            if callable(resync):
                resync()
        except Exception as cleanup:
            raise primary from cleanup
        finally:
            # Index-only modifications may not yet have been lifted to UIDs.
            state["_modified_boxes"] = prev_mod_boxes
        raise


def _hash_mtl_source(text: str) -> str:
    return mtl_host_kernel._hash_mtl_source(text)


def compute_stable_lock_key(box_ordinal: int, original_jp_text: str) -> Tuple[int, str]:
    return mtl_host_kernel.compute_stable_lock_key(box_ordinal, original_jp_text)


def get_document_stable_locks(doc: Any, locked_uids: Set[int], original_jp_by_uid: Dict[int, str]) -> List[Tuple[int, str]]:
    return mtl_host_kernel.get_document_stable_locks(doc, locked_uids, original_jp_by_uid)


def restore_stable_locks(doc: Any, stable_locks: Iterable[Tuple[int, str]],
        original_jp_by_uid: Optional[Dict[int, str]] = None) -> Tuple[Set[int], List[Tuple[int, str]]]:
    return mtl_host_kernel.restore_stable_locks(doc, stable_locks, original_jp_by_uid)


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
        lifecycle_prefs_kernel.init_mecab_runtime(self)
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
        self.adv_default_edit_scope = "local"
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
        self._workspace_baseline = None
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
        self._mtl_auto_after_id: Optional[str] = None
        self._mtl_auto_token: Optional[object] = None
        self._mtl_auto_requests: Dict[str, int] = {}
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
            enabled = eng == "XUAT Cache" or bool(self._mtl_drawer_enabled_engines.get(eng, eng == "Google"))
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
            self.menubar = self._all_menus[0]
            self._build_search_bar()

            _rpt(0.70, "Initializing editor panels…")
            self._build_main_panels()
            self._build_side_drawer()
            self._build_status_bar()
            self._bind_shortcuts()
            from ui.live_preview import install_box_wheel
            install_box_wheel(self)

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

            lifecycle_prefs_kernel.restore_window_state(self)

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
        return lifecycle_prefs_kernel._close_splash_safely(self)

    def withdraw(self) -> None:  # type: ignore[override]
        return lifecycle_prefs_kernel.withdraw(self, __class__)

    def deiconify(self) -> None:  # type: ignore[override]
        return lifecycle_prefs_kernel.deiconify(self, __class__)

    def _apply_windows_title_bar_theme(self, window: Any = None) -> None:
        return theme_style_kernel._apply_windows_title_bar_theme(self, window)

    def _on_toplevel_map_win_chrome(self, event: Any) -> None:
        return theme_style_kernel._on_toplevel_map_win_chrome(self, event)

    def _clamp_window_to_work_area(self) -> None:
        return lifecycle_prefs_kernel._clamp_window_to_work_area(self)

    def get_icon(self, name: str, size: Tuple[int, int] = (20, 20), dpi_aware: bool = False) -> Optional[tk.PhotoImage]:
        return theme_style_kernel.get_icon(self, name, size, dpi_aware)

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
        return lifecycle_prefs_kernel._install_exception_hooks(self)

    def report_callback_exception(self, exc, val, tb) -> None:  # type: ignore[override]
        return lifecycle_prefs_kernel.report_callback_exception(self, exc, val, tb)

    def _on_app_exit(self) -> None:
        return lifecycle_prefs_kernel._on_app_exit(self)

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
        return lifecycle_prefs_kernel._teardown_app_resources(self)

    def _on_root_destroy(self, event: tk.Event) -> None:
        return lifecycle_prefs_kernel._on_root_destroy(self, event)

    def destroy(self) -> None:
        return lifecycle_prefs_kernel.destroy(self, __class__)

    # -------------------------------------------------------------------------
    # Persistent Preferences & Contrast-Safe Theme Helpers (#2 & #13)
    # -------------------------------------------------------------------------
    def _cleanup_config_tmp_file(self, tmp_path: Path) -> bool:
        return lifecycle_prefs_kernel._cleanup_config_tmp_file(self, tmp_path)

    def _load_user_prefs(self) -> Dict[str, Any]:
        return lifecycle_prefs_kernel._load_user_prefs(self)

    @staticmethod
    def _migrate_legacy_localhost_url(raw_url: str) -> str:
        return lifecycle_prefs_kernel._migrate_legacy_localhost_url(raw_url)

    def _cancel_mtl_box_requests(self) -> None:
        return mtl_host_kernel._cancel_mtl_box_requests(self)

    def _schedule_mecab_poll(self) -> None:
        return lifecycle_prefs_kernel._schedule_mecab_poll(self)

    def _poll_mecab_queue(self) -> None:
        return lifecycle_prefs_kernel._poll_mecab_queue(self)

    def _on_mecab_config_committed(self) -> None:
        return lifecycle_prefs_kernel._on_mecab_config_committed(self)

    def _save_user_prefs(self, silent: bool = False, *, mtl_config_override: Optional[MTLConfig] = None,
                         mecab_config_override: Optional[MecabConfig] = None, glossary_config_override: Optional[GlossaryConfig] = None,
                         adv_command_editing_override: Optional[bool] = None, story_workflow_updates: Optional[Mapping[str, Any]] = None) -> bool:
        return lifecycle_prefs_kernel._save_user_prefs(self, silent, mtl_config_override, mecab_config_override, glossary_config_override, adv_command_editing_override, story_workflow_updates)

    # -------------------------------------------------------------------------
    # First-Run Setup Wizard & Unified CDN Folder (WISH-04)
    # -------------------------------------------------------------------------
    def get_cdn_folder(self) -> Optional[Path]:
        return lifecycle_prefs_kernel.get_cdn_folder(self)

    def set_cdn_folder(self, folder: Optional[Union[str, Path]]) -> Tuple[bool, str]:
        return lifecycle_prefs_kernel.set_cdn_folder(self, folder)

    def _maybe_open_first_run_wizard(self) -> bool:
        return lifecycle_prefs_kernel._maybe_open_first_run_wizard(self)

    def on_open_setup_wizard(self, *, first_run: bool = False,
            from_options: bool = False) -> Optional[SetupWizardResult]:
        return lifecycle_prefs_kernel.on_open_setup_wizard(self, first_run=first_run, from_options=from_options)

    def _apply_setup_wizard_result(self, res: Optional[SetupWizardResult],
            *, from_options: bool = False) -> bool:
        return lifecycle_prefs_kernel._apply_setup_wizard_result(self, res, from_options=from_options)

    def _detect_active_preset_name(self) -> str:
        return theme_style_kernel._detect_active_preset_name(self)

    @staticmethod
    def _is_dark_color(hex_color: str) -> bool:
        return theme_style_kernel._is_dark_color(hex_color)

    def _is_light_theme(self) -> bool:
        return theme_style_kernel._is_light_theme(self)

    @staticmethod
    def _shift_hex(hex_color: str, delta: int) -> str:
        return theme_style_kernel._shift_hex(hex_color, delta)

    def _tag_role(self, widget: tk.Widget, role: str) -> tk.Widget:
        return theme_style_kernel._tag_role(self, widget, role)

    @property
    def dialogue_font_family(self) -> str:
        return theme_style_kernel.get_dialogue_font_family(self)

    @dialogue_font_family.setter
    def dialogue_font_family(self, value: str) -> None:
        return theme_style_kernel.set_dialogue_font_family(self, value)

    @property
    def dialogue_font_size(self) -> int:
        return theme_style_kernel.get_dialogue_font_size(self)

    @dialogue_font_size.setter
    def dialogue_font_size(self, value: int) -> None:
        return theme_style_kernel.set_dialogue_font_size(self, value)

    def _get_available_font_families(self) -> Tuple[str, ...]:
        return theme_style_kernel._get_available_font_families(self)

    def _resolve_active_dialogue_font_parts(self) -> Tuple[str, Optional[str]]:
        return theme_style_kernel._resolve_active_dialogue_font_parts(self)

    def _get_dialogue_font_tuple(self, size: Optional[int] = None, *styles: str) -> Tuple[Any, ...]:
        return theme_style_kernel._get_dialogue_font_tuple(self, size, *styles)

    def _apply_theme_and_fonts_live(self, save: bool = True) -> None:
        return theme_style_kernel._apply_theme_and_fonts_live(self, save)

    def _apply_theme_preset(self, preset_name: str) -> None:
        return theme_style_kernel._apply_theme_preset(self, preset_name)

    def _sweep_cstyle_tags(self, widget: Optional[tk.Text]) -> None:
        return theme_style_kernel._sweep_cstyle_tags(self, widget)

    def _configure_editor_rich_tags(self, widget: tk.Text, d_fam: str, d_sz: int) -> None:
        return theme_style_kernel._configure_editor_rich_tags(self, widget, d_fam, d_sz)

    # -------------------------------------------------------------------------
    # Native Windows Drag & Drop — Crash-Safe Single-HWND Subclassing (#1)
    # -------------------------------------------------------------------------
    def on_force_open_file(self) -> None:
        return document_io_kernel.on_force_open_file(self)

    def _process_opened_folder(self, folder: Path, source_label: str = "Folder") -> None:
        return document_io_kernel._process_opened_folder(self, folder, source_label)

    # -------------------------------------------------------------------------
    # Environment & WCAG Contrast-Safe ttk Styling (#13, #4, #7)
    # -------------------------------------------------------------------------
    def _set_project_folder(self, folder: Union[str, Path]) -> None:
        return document_io_kernel._set_project_folder(self, folder)

    def _resolve_xuat_text_root(self, proj_dir: Optional[Path]) -> Optional[Path]:
        return document_io_kernel._resolve_xuat_text_root(self, proj_dir)

    def _detect_environment(self) -> None:
        return lifecycle_prefs_kernel._detect_environment(self)

    def _get_backup_dir(self) -> Path:
        return persistence_kernel._get_backup_dir(self)

    def _apply_styles(self) -> None:
        return theme_style_kernel._apply_styles(self)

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
        return lifecycle_prefs_kernel._on_debug_settings_changed(self)

    def _on_clear_debug_log_file(self) -> None:
        return lifecycle_prefs_kernel._on_clear_debug_log_file(self)

    # -------------------------------------------------------------------------
    # Speaker Cyclic Jump & Focus-Safe Autocomplete (U-3, U-4)
    # -------------------------------------------------------------------------
    def _get_monitor_work_area(self, x: int, y: int) -> Tuple[int, int, int, int]:
        return lifecycle_prefs_kernel._get_monitor_work_area(self, x, y)

    def _assign_speaker_to_current_box(self, new_speaker: str) -> None:
        return adv_host_kernel._assign_speaker_to_current_box(self, new_speaker)

    def _append_speaker_attribute(self, attr_suffix: str) -> None:
        return adv_host_kernel._append_speaker_attribute(self, attr_suffix)

    def _prompt_append_speaker_attribute(self) -> None:
        return adv_host_kernel._prompt_append_speaker_attribute(self)

    # -------------------------------------------------------------------------
    # Line Numbers Gutter & Column Ruler Synchronization (#12)
    # -------------------------------------------------------------------------
    @staticmethod
    def _is_widget_packed(w: tk.Widget) -> bool:
        return theme_style_kernel._is_widget_packed(w)

    def _on_toggle_edit_ribbon(self) -> None:
        return theme_style_kernel._on_toggle_edit_ribbon(self)

    def _on_toggle_line_numbers(self) -> None:
        return theme_style_kernel._on_toggle_line_numbers(self)

    def _on_toggle_column_ruler(self) -> None:
        return theme_style_kernel._on_toggle_column_ruler(self)

    def _update_gutter_clean(self) -> None:
        return theme_style_kernel._update_gutter_clean(self)

    def _highlight_secret_whitespace(self, text_widget: tk.Text) -> None:
        return theme_style_kernel._highlight_secret_whitespace(self, text_widget)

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

        if not self.current_doc and self.var_preview_compiled.get():
            self.var_preview_compiled.set(False)
            self._update_views()
        else:
            from ui.live_preview import is_legacy_mode, set_preview_mode
            if is_legacy_mode(self):
                set_preview_mode(self, "off", render=False)
                self._auto_resize_dialogue_box()
                self._update_top_header_title()
        if self.var_continuous_view.get() and self.current_doc:
            self.var_continuous_view.set(False)
            self._on_toggle_continuous_view()
        if self.var_continuous_view.get() and self.current_doc:
            self.var_continuous_view.set(False)
            self._on_toggle_continuous_view()
        cur_target = self._get_active_text_widget()
        if cur_target not in getattr(self, "_qe_seg_widgets", ()):
            self._flush_quick_edit_session()
        mutated = self._insert_text_wrapper(open_tag, close_tag, default_inner=default_inner)
        target = mutated or self._get_active_text_widget()
        if target:
            self._commit_widget_edit(target)

    def _hide_dialogue_preview_and_restore_editor(self) -> None:
        return theme_style_kernel._hide_dialogue_preview_and_restore_editor(self)

    def _render_dialogue_preview_frame(self, speaker: str, raw_text: str) -> None:
        return theme_style_kernel._render_dialogue_preview_frame(self, speaker, raw_text)

    def _on_toggle_preview_compiled(self) -> None:
        """Cycle story Dialogue Preview (Off -> Split Bottom-Anchored -> Legacy Full -> Off) or toggle plain-text preview."""
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            from ui.live_preview import set_preview_mode
            set_preview_mode(self, "off", render=False)
            if getattr(self, "var_preview_compiled", None):
                self.var_preview_compiled.set(False)
            self._sync_preview_toggle_availability()
            self._update_top_header_title()
            self.lbl_status.config(text="All Script presents one clean read-only view (Preview is for Dialogue mode).")
            return
        if getattr(self, "is_box0_active", False):
            from ui.live_preview import set_preview_mode
            set_preview_mode(self, "off", render=False)
            if getattr(self, "var_preview_compiled", None):
                self.var_preview_compiled.set(False)
            self._sync_preview_toggle_availability()
            self._update_top_header_title()
            self.lbl_status.config(text="Meta (Box 0) does not have a compiled game preview.")
            return
        self._flush_quick_edit_session()
        if self.current_doc and self.current_doc.boxes:
            from ui.live_preview import cycle_preview_mode
            eff_mode, reason = cycle_preview_mode(self)
            self._auto_resize_dialogue_box()
            self._update_top_header_title()
            if eff_mode == "split":
                msg = "Preview: Split (Bottom-Anchored) — click Preview again for Full Legacy Preview."
            elif eff_mode == "legacy":
                if reason == "editor_full":
                    msg = "Preview: Legacy Full (Auto — editor workspace full) — click Preview to turn off."
                elif reason == "viewport_small":
                    msg = "Preview: Legacy Full (Auto — window too small for split) — click Preview to turn off."
                else:
                    msg = "Preview: Legacy Full (Read-Only) — click Preview again to turn off."
            else:
                msg = "Dialogue Preview OFF."
            self.lbl_status.config(text=msg)
            return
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

    def _get_or_create_compiled_style_tag(self, widget: tk.Text, bold: bool, italic: bool, underline: bool,
            strike: bool, sub_mode: int, fg_color: Optional[str], font_scale: float = 1.0) -> str:
        return theme_style_kernel._get_or_create_compiled_style_tag(
            self, widget, bold, italic, underline, strike, sub_mode, fg_color, font_scale)

    def _insert_compiled_ngui_text(self, widget: tk.Text, insert_pos: str,
            raw_text: str, base_tags: Tuple[str, ...] = ()) -> None:
        return theme_style_kernel._insert_compiled_ngui_text(self, widget, insert_pos, raw_text, base_tags)

    def _insert_text_wrapper(self, open_tag: str, close_tag: str, default_inner: str = "", *, replace_selection: bool = False) -> Optional[tk.Text]:
        """Wrap the current selection (or insert at caret) in the active dialogue editor."""
        self._current_edit_source = "format"
        mutated: Optional[tk.Text] = None
        try:
            if self.is_box0_active and not self.var_continuous_view.get():
                target = self.txt_box0_summary
                try:
                    sel_first = target.index("sel.first")
                    sel_last = target.index("sel.last")
                    selected_txt = default_inner if replace_selection else target.get(sel_first, sel_last)
                    target.delete(sel_first, sel_last)
                    target.insert(sel_first, f"{open_tag}{selected_txt}{close_tag}")
                except tk.TclError:
                    target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                self._on_box0_metadata_edited()
                target.focus_set()
                mutated = target
                return mutated

            if self.var_continuous_view.get():
                if hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
                    target = self._get_card_text_widget(self.current_box_idx)
                    try:
                        sel_first = target.index("sel.first")
                        sel_last = target.index("sel.last")
                        selected_txt = default_inner if replace_selection else target.get(sel_first, sel_last)
                        target.delete(sel_first, sel_last)
                        target.insert(sel_first, f"{open_tag}{selected_txt}{close_tag}")
                    except tk.TclError:
                        target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                    target.focus_set()
                    mutated = target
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
                            selected_txt = default_inner if replace_selection else target.get(sel_first, sel_last)
                            target.delete(sel_first, sel_last)
                            target.insert(sel_first, f"{open_tag}{selected_txt}{close_tag}")
                        else:
                            target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                    except tk.TclError:
                        target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                    self._sync_continuous_box_from_widget()
                    target.focus_set()
                    mutated = target
            else:
                target = self.txt_dialogue
                try:
                    sel_first = target.index("sel.first")
                    sel_last = target.index("sel.last")
                    selected_txt = default_inner if replace_selection else target.get(sel_first, sel_last)
                    target.delete(sel_first, sel_last)
                    target.insert(sel_first, f"{open_tag}{selected_txt}{close_tag}")
                except tk.TclError:
                    target.insert(tk.INSERT, f"{open_tag}{default_inner}{close_tag}")
                target.focus_set()
                mutated = target
            return mutated
        finally:
            self._current_edit_source = "keyboard"

    def on_insert_ruby(self) -> None:
        """Open a compact modal prompt to wrap base text with [rub:ruby]base[/rub]."""
        if not getattr(self, "is_box0_active", False) and self.current_doc and self.is_box_locked(self.current_box_idx):
            self.show_toast(f"Dialogue Box #{self.current_box_idx + 1} is locked.")
            return

        if not self.current_doc and self.var_preview_compiled.get():
            self.var_preview_compiled.set(False)
            self._update_views()
        else:
            from ui.live_preview import is_legacy_mode, set_preview_mode
            if is_legacy_mode(self):
                set_preview_mode(self, "off", render=False)
                self._auto_resize_dialogue_box()
                self._update_top_header_title()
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
                mutated = self._insert_text_wrapper(f"[rub:{r_txt}]", "[/rub]")
            else:
                mutated = self._insert_text_wrapper(f"[rub:{r_txt}]", "[/rub]", default_inner=b_txt, replace_selection=True)
            target = mutated or self._get_active_text_widget()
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
        return theme_style_kernel._highlight_ngui_tags(self)

    def _sync_gd_scroll_bounds(self, _event: Optional[tk.Event] = None) -> None:
        return theme_style_kernel._sync_gd_scroll_bounds(self, _event)

    def _on_gd_scrollbar(self, *args: Any) -> None:
        return theme_style_kernel._on_gd_scrollbar(self, *args)

    def _on_gd_mousewheel(self, event: tk.Event) -> Optional[str]:
        return theme_style_kernel._on_gd_mousewheel(self, event)

    def _auto_resize_dialogue_box(self) -> None:
        return theme_style_kernel._auto_resize_dialogue_box(self)

    # -------------------------------------------------------------------------
    # Status & Action Bar
    # -------------------------------------------------------------------------

    def _get_active_text_widget(self) -> Optional[tk.Text]:
        """Resolve the currently active editable workspace Text widget without aliasing (Rule 3)."""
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
            editable_candidates = [
                getattr(self, "txt_dialogue", None),
                getattr(self, "txt_continuous", None),
                getattr(self, "txt_quick_edit", None),
            ]
            editable_candidates.extend(getattr(self, "_qe_seg_widgets", ()) or ())
            if box0_visible and box0_summary is not None:
                editable_candidates.append(box0_summary)
            if getattr(self, "_raw_edit_mode", False):
                editable_candidates.append(getattr(self, "txt_raw", None))
            card_widgets = getattr(self, "_card_widgets", None)
            if isinstance(card_widgets, dict):
                for entry in card_widgets.values():
                    if isinstance(entry, dict) and entry.get("txt") is not None:
                        editable_candidates.append(entry["txt"])
            if focused in editable_candidates:
                try:
                    if focused.winfo_exists() and str(focused.cget("state")) != "disabled":
                        return focused
                except Exception:
                    pass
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

    def _is_auxiliary_input_widget(self, widget: Any) -> bool:
        """Return True when widget is an auxiliary text/entry input isolated from story-mutating shortcuts."""
        if widget is None:
            return False
        aux = [
            getattr(self, "search_entry", None),
            getattr(self, "replace_entry", None),
            getattr(self, "folder_path_entry", None),
            getattr(self, "txt_mtl_all_scratchpad", None),
            getattr(getattr(self, "debug_console_view", None), "text", None),
            getattr(getattr(self, "_ai_prompt_panel", None), "txt_ai_prompt", None),
        ]
        if getattr(self, "_raw_edit_mode", False):
            aux.append(getattr(self, "txt_raw", None))
        if widget in aux:
            return True
        cards = getattr(self, "_mtl_drawer_cards", None)
        if isinstance(cards, dict):
            for entry in cards.values():
                if isinstance(entry, dict) and entry.get("scratchpad") is widget:
                    return True
        if isinstance(widget, (tk.Entry, ttk.Entry)):
            story_entries = (
                getattr(self, "entry_speaker", None),
                getattr(self, "entry_box0_title", None),
                getattr(self, "entry_box0_subtitle", None),
            )
            if widget not in story_entries:
                return True
        return False

    def _is_readonly_viewer_widget(self, widget: Any) -> bool:
        """Return True when widget is a read-only viewer surface (search list, raw viewer, ruby, source)."""
        if widget is None:
            return False
        dual = getattr(self, "_dual_view_controller", None)
        viewers = [
            getattr(self, "txt_results", None),
            getattr(self, "txt_opened_files", None),
            getattr(self, "txt_raw_text", None),
            getattr(self, "txt_glossary", None),
            getattr(self, "txt_dialogue_preview", None),
            getattr(self, "txt_mtl_all_list", None),
            getattr(getattr(self, "raw_text_ruby_view", None), "canvas", None),
            getattr(dual, "source_text", None) if dual is not None else None,
            getattr(getattr(dual, "source_ruby_view", None), "canvas", None) if dual is not None else None,
        ]
        if not getattr(self, "_raw_edit_mode", False):
            viewers.append(getattr(self, "txt_raw", None))
        return widget in viewers

    def _guard_root_shortcut(
        self,
        event: Optional[tk.Event],
        callback: Callable[[], Any],
        *,
        allow_alt: bool = False,
        block_auxiliary: bool = False,
        return_break: bool = False,
    ) -> Optional[str]:
        """Guard root-level shortcut bindings against modal grabs, AltGr, and auxiliary text inputs."""
        current_grab = self.grab_current()
        if current_grab is not None and current_grab != self:
            return None
        state = int(getattr(event, "state", 0) or 0) if event is not None else 0
        is_alt = is_alt_modifier(state)
        if not allow_alt and is_alt:
            return None
        if allow_alt and not is_alt:
            return None
        if block_auxiliary:
            try:
                focused = self.focus_get()
            except Exception:
                focused = getattr(event, "widget", None) if event is not None else None
            if any(self._is_auxiliary_input_widget(w) or self._is_readonly_viewer_widget(w)
                   for w in (focused, getattr(event, "widget", None))):
                return None
        callback()
        return "break" if return_break else None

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

        # Modifier bitmasks (platform-safe: on Windows 0x0008 is NumLock, 0x0020 is ScrollLock, 0x20000 is Alt)
        is_shift = bool(state & 0x0001)
        is_ctrl = bool(state & 0x0004)
        is_alt = is_alt_modifier(state)
        widget = getattr(event, "widget", None)

        # 2a. Auxiliary input isolation: allow only global non-mutating search/file shortcuts;
        # keep Ctrl+Z/Y/C/X/V/A/B/I/U/R/P/N/L/T strictly local to the auxiliary widget.
        if self._is_auxiliary_input_widget(widget):
            if is_ctrl:
                if is_alt and not is_shift and key_lower == "s":
                    self.on_save()
                    return "break"
                if not is_alt:
                    if not is_shift:
                        if key_lower == "f":
                            self.on_show_find()
                            return "break"
                        elif key_lower == "h":
                            self.on_show_replace()
                            return "break"
                        elif key_lower == "s":
                            self.on_save_project()
                            return "break"
                        elif key_lower == "o":
                            self.on_open_file()
                            return "break"
                    else:
                        if key_lower == "f":
                            self.on_show_find_in_files()
                            return "break"
                        elif key_lower == "s":
                            self.on_inject()
                            return "break"
                        elif key_lower == "o":
                            self.on_open_folder()
                            return "break"
            return None

        # 2b. Read-only viewers: keep Ctrl+C/A native and block stray text-mutating keys from leaking to root.
        if self._is_readonly_viewer_widget(widget) and is_ctrl:
            if is_alt:
                return None
            if key_lower in ("p", "b", "i", "u", "r", "v", "x", "z", "y", "l", "n", "t"):
                return "break"
            if key_lower in ("c", "a"):
                return None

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
            if not isinstance(widget, tk.Text) or str(widget.cget("state")) != "normal":
                return None
            clip_text = self.safe_clipboard_get()
            if clip_text and sniff_format(clip_text) == "csif":
                self._handle_editor_csif_paste(widget, clip_text)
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
                if key_lower == "f":
                    self.on_show_find_in_files()
                    return "break"
                elif key_lower == "o":
                    self.on_open_folder()
                    return "break"
                elif key_lower == "s":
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
        return glossary_host_kernel._show_csif_paste_chooser(self, clip_text)

    def _handle_editor_csif_paste(self, widget: tk.Widget, clip_text: str) -> None:
        return glossary_host_kernel._handle_editor_csif_paste(self, widget, clip_text)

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

    def _on_entry_select_all(self, event: tk.Event) -> Optional[str]:
        """Select all text in tk.Entry widgets on Ctrl+A (AltGr-safe, overrides Emacs line-start)."""
        if is_alt_modifier(getattr(event, "state", 0)):
            return None
        w = getattr(event, "widget", None)
        if not isinstance(w, (tk.Entry, ttk.Entry)):
            return None
        try:
            if not w.winfo_exists():
                return "break"
            w.selection_range(0, tk.END)
            w.icursor(tk.END)
        except tk.TclError:
            pass
        return "break"

    def _bind_shortcuts(self) -> None:
        self.bind_class("MisoraShortcuts", "<KeyPress>", self._on_misora_shortcut)
        self.bind_class("Text", "<<SelectAll>>", self._on_text_select_all)
        self.bind_class("Text", "<<Copy>>", self._on_text_copy)
        self.bind_class("Text", "<<Cut>>", self._on_text_cut)
        for cls in ("Entry", "TEntry"):
            self.bind_class(cls, "<Control-a>", self._on_entry_select_all)
            self.bind_class(cls, "<Control-A>", self._on_entry_select_all)
        dual = getattr(self, "_dual_view_controller", None)
        for w in (
            getattr(self, "txt_dialogue", None),
            getattr(self, "entry_speaker", None),
            getattr(self, "txt_continuous", None),
            getattr(self, "txt_box0_summary", None),
            getattr(self, "entry_box0_title", None),
            getattr(self, "entry_box0_subtitle", None),
            getattr(self, "txt_results", None),
            getattr(self, "txt_opened_files", None),
            getattr(self, "txt_raw", None),
            getattr(self, "txt_raw_text", None),
            getattr(self, "txt_glossary", None),
            getattr(self, "txt_dialogue_preview", None),
            getattr(getattr(self, "raw_text_ruby_view", None), "canvas", None),
            getattr(getattr(self, "debug_console_view", None), "text", None),
            getattr(self, "search_entry", None),
            getattr(self, "replace_entry", None),
            getattr(self, "folder_path_entry", None),
            getattr(dual, "source_text", None) if dual is not None else None,
            getattr(getattr(dual, "source_ruby_view", None), "canvas", None) if dual is not None else None,
        ):
            if w is not None:
                self._install_shortcuts_bindtag(w)

        if getattr(self, "txt_dialogue", None) is not None:
            from ui.live_preview import on_dialogue_focus_out
            self.txt_dialogue.bind("<FocusOut>", lambda e: on_dialogue_focus_out(self), add="+")
            self.txt_dialogue.bind(
                "<Button-1>",
                lambda e: box_edit_kernel.ensure_dialogue_workspace_ready(self, e),
                add="+",
            )
            self.txt_dialogue.bind(
                "<FocusIn>",
                lambda e: box_edit_kernel.ensure_dialogue_workspace_ready(self, e),
                add="+",
            )
        if getattr(self, "txt_box0_summary", None) is not None:
            self.txt_box0_summary.bind(
                "<<Cut>>",
                lambda _e: self.after_idle(lambda: self._commit_widget_edit(self.txt_box0_summary)),
                add="+",
            )
            self.txt_box0_summary.bind(
                "<<Paste>>",
                lambda _e: self.after_idle(lambda: self._commit_widget_edit(self.txt_box0_summary)),
                add="+",
            )

        def _on_ctrl_o(e: tk.Event) -> Optional[str]:
            is_shift = bool(int(getattr(e, "state", 0) or 0) & 0x0001)
            return self._guard_root_shortcut(
                e,
                self.on_open_folder if is_shift else self.on_open_file,
                return_break=True,
            )

        self.bind("<Control-o>", _on_ctrl_o)
        self.bind("<Control-O>", _on_ctrl_o)
        self.bind("<Control-s>", lambda e: self._guard_root_shortcut(e, self.on_save_project, return_break=True))
        self.bind("<Control-S>", lambda e: None if e.state & 1 else self._guard_root_shortcut(e, self.on_save_project, return_break=True))
        self.bind("<Control-Shift-S>", lambda e: self._guard_root_shortcut(e, self.on_inject, return_break=True))
        self.bind("<Control-Shift-s>", lambda e: self._guard_root_shortcut(e, self.on_inject, return_break=True))
        self.bind("<Control-Alt-s>", lambda e: self._guard_root_shortcut(e, self.on_save, allow_alt=True, return_break=True))
        self.bind("<Control-Alt-S>", lambda e: self._guard_root_shortcut(e, self.on_save, allow_alt=True, return_break=True))
        self.bind("<Control-q>", lambda e: self._guard_root_shortcut(e, self._on_app_exit, return_break=True))
        self.bind("<Control-Q>", lambda e: None if e.state & 1 else self._guard_root_shortcut(e, self._on_app_exit, return_break=True))
        self.bind("<Control-r>", lambda e: self._guard_root_shortcut(e, self.on_insert_ruby, block_auxiliary=True, return_break=True))
        self.bind("<Control-R>", lambda e: self._guard_root_shortcut(e, self.on_insert_ruby, block_auxiliary=True, return_break=True))
        self.bind("<Control-p>", lambda e: self._guard_root_shortcut(e, self.on_insert_playername, block_auxiliary=True, return_break=True))
        self.bind("<Control-P>", lambda e: self._guard_root_shortcut(e, self.on_insert_playername, block_auxiliary=True, return_break=True))
        self.bind_all("<Control-f>", self._on_ctrl_f)
        self.bind_all("<Control-F>", self._on_ctrl_shift_f)
        self.bind_all("<Control-h>", self._on_ctrl_h)
        self.bind_all("<Control-H>", self._on_ctrl_h)
        self.bind("<Control-z>", lambda e: self._guard_root_shortcut(e, self.on_undo, block_auxiliary=True, return_break=True))
        self.bind("<Control-Z>", lambda e: self._guard_root_shortcut(e, self.on_undo, block_auxiliary=True, return_break=True))
        self.bind("<Control-y>", lambda e: self._guard_root_shortcut(e, self.on_redo, block_auxiliary=True, return_break=True))
        self.bind("<Control-Y>", lambda e: self._guard_root_shortcut(e, self.on_redo, block_auxiliary=True, return_break=True))
        self.bind("<Control-Shift-Z>", lambda e: self._guard_root_shortcut(e, self.on_redo, block_auxiliary=True, return_break=True))
        self.bind("<Control-Shift-z>", lambda e: self._guard_root_shortcut(e, self.on_redo, block_auxiliary=True, return_break=True))
        self.bind("<Control-comma>", lambda e: self._guard_root_shortcut(e, lambda: self._open_options_dialog("appearance"), return_break=True))
        self.bind("<F1>", lambda e: self._guard_root_shortcut(e, lambda: None if vars(self).get("subtitle_session") else self._toggle_side_drawer("glossary"), return_break=True))
        self.bind("<F5>", lambda e: self._guard_root_shortcut(e, self.on_reload))
        self.bind("<F9>", lambda e: self._guard_root_shortcut(e, self.on_launch_datamine))
        self.bind("<Alt-Left>", lambda e: self._guard_root_shortcut(e, self.on_prev_box, allow_alt=True))
        self.bind("<Alt-Right>", lambda e: self._guard_root_shortcut(e, self.on_next_box, allow_alt=True))
        self.bind("<Alt-Up>", lambda e: self._guard_root_shortcut(e, self.on_prev_box, allow_alt=True))
        self.bind("<Alt-Down>", lambda e: self._guard_root_shortcut(e, self.on_next_box, allow_alt=True))
        self.bind("<Control-t>", lambda e: self._guard_root_shortcut(e, self.on_open_translator_assistant, block_auxiliary=True))
        self.bind("<Control-T>", lambda e: None if e.state & 1 else self._guard_root_shortcut(e, self.on_open_translator_assistant, block_auxiliary=True))
        self.bind("<Control-Shift-T>", lambda e: self._guard_root_shortcut(e, self.on_copy_ai_prompt, block_auxiliary=True))
        self.bind("<Control-Shift-t>", lambda e: self._guard_root_shortcut(e, self.on_copy_ai_prompt, block_auxiliary=True))
        self.bind("<Control-Shift-C>", lambda e: self._guard_root_shortcut(e, self.on_copy_script, block_auxiliary=True))
        self.bind("<Control-Shift-c>", lambda e: self._guard_root_shortcut(e, self.on_copy_script, block_auxiliary=True))
        self.bind("<Control-Shift-V>", lambda e: self._guard_root_shortcut(e, self.on_paste_cross_box, block_auxiliary=True))
        self.bind("<Control-Shift-v>", lambda e: self._guard_root_shortcut(e, self.on_paste_cross_box, block_auxiliary=True))
        self.bind("<Control-Shift-I>", lambda e: self._guard_root_shortcut(e, self.on_import_script, block_auxiliary=True))
        self.bind("<Control-Shift-i>", lambda e: self._guard_root_shortcut(e, self.on_import_script, block_auxiliary=True))
        self.bind("<Control-Shift-E>", lambda e: self._guard_root_shortcut(e, self.on_export_script, block_auxiliary=True))
        self.bind("<Control-Shift-e>", lambda e: self._guard_root_shortcut(e, self.on_export_script, block_auxiliary=True))
        self.bind("<Control-l>", lambda e: self._guard_root_shortcut(e, self.on_toggle_lock_current_box, block_auxiliary=True))
        self.bind("<Control-L>", lambda e: self._guard_root_shortcut(e, self.on_toggle_lock_current_box, block_auxiliary=True))
        self.bind("<Control-Alt-x>", lambda e: self._guard_root_shortcut(e, self.on_box_cut, allow_alt=True, block_auxiliary=True))
        self.bind("<Control-Alt-X>", lambda e: self._guard_root_shortcut(e, self.on_box_cut, allow_alt=True, block_auxiliary=True))
        self.bind("<Control-Alt-c>", lambda e: self._guard_root_shortcut(e, self.on_box_copy, allow_alt=True, block_auxiliary=True))
        self.bind("<Control-Alt-C>", lambda e: self._guard_root_shortcut(e, self.on_box_copy, allow_alt=True, block_auxiliary=True))
        self.bind("<Control-Alt-v>", lambda e: self._guard_root_shortcut(e, self.on_box_paste, allow_alt=True, block_auxiliary=True))
        self.bind("<Control-Alt-V>", lambda e: self._guard_root_shortcut(e, self.on_box_paste, allow_alt=True, block_auxiliary=True))
        self.bind("<Control-Alt-a>", lambda e: self._guard_root_shortcut(e, self.on_select_whole_story, allow_alt=True, block_auxiliary=True))
        self.bind("<Control-Alt-A>", lambda e: self._guard_root_shortcut(e, self.on_select_whole_story, allow_alt=True, block_auxiliary=True))
        self.bind("<Control-Alt-BackSpace>", lambda e: self._guard_root_shortcut(e, self.on_delete_artificial_box, allow_alt=True, block_auxiliary=True, return_break=True))
        self.bind("<F8>", lambda e: self._guard_root_shortcut(e, lambda: None if vars(self).get("subtitle_session") else self.on_translate_current_box(), block_auxiliary=True, return_break=True))
        self.bind_class("Toplevel", "<Map>", self._on_toplevel_map_win_chrome, add="+")

    def _on_ctrl_h(self, _e: Optional[tk.Event] = None) -> Optional[str]:
        """Bind_all handler for Ctrl+H (Find & Replace bar) returning 'break' (HYG-07)."""
        current_grab = self.grab_current()
        if current_grab is not None and current_grab != self:
            return None
        if _e is not None and is_alt_modifier(getattr(_e, "state", 0)):
            return None
        self.on_show_replace()
        return "break"

    def _on_ctrl_f(self, _e: Optional[tk.Event] = None) -> Optional[str]:
        """Bind_all handler for Ctrl+F / Ctrl+Shift+F (CapsLock-safe) returning 'break'."""
        current_grab = self.grab_current()
        if current_grab is not None and current_grab != self:
            return None
        if _e is not None and is_alt_modifier(getattr(_e, "state", 0)):
            return None
        is_shift = bool(int(getattr(_e, "state", 0) or 0) & 0x0001) if _e is not None else False
        if is_shift:
            self.on_show_find_in_files()
        else:
            self.on_show_find()
        return "break"

    def _on_ctrl_shift_f(self, _e: Optional[tk.Event] = None) -> Optional[str]:
        """Bind_all handler for Ctrl+Shift+F (CapsLock-safe) returning 'break'."""
        current_grab = self.grab_current()
        if current_grab is not None and current_grab != self:
            return None
        if _e is not None and is_alt_modifier(getattr(_e, "state", 0)):
            return None
        is_shift = bool(int(getattr(_e, "state", 0) or 0) & 0x0001) if _e is not None else True
        if is_shift:
            self.on_show_find_in_files()
        else:
            self.on_show_find()
        return "break"

    # -------------------------------------------------------------------------
    # Document Loading & Box Display (Page Mode + Continuous Stream Mode)
    # -------------------------------------------------------------------------
    def _clear_hidden_box0_widgets(self) -> None:
        return persistence_kernel._clear_hidden_box0_widgets(self)

    def _expected_widget_owner(self, kind: str) -> Optional[Tuple[Any, Any, str]]:
        return persistence_kernel._expected_widget_owner(self, kind)

    def _stamp_widget_owner(self, kind: str, owner: Optional[Tuple[Any, Any, str]]) -> None:
        return persistence_kernel._stamp_widget_owner(self, kind, owner)

    def _clear_widget_owners(self, *kinds: str) -> None:
        return persistence_kernel._clear_widget_owners(self, *kinds)

    def _widget_owner_matches(self, kind: str) -> bool:
        return persistence_kernel._widget_owner_matches(self, kind)

    def on_restore_original_source(self) -> None:
        from ui.tier2_restore_dialog import show_restore
        show_restore(self)

    def on_xuat_backup(self) -> None:
        from ui.tier2_restore_dialog import show_xuat_backup
        show_xuat_backup(self)

    def _tier2_original(self, index: int) -> Optional[BoxSnapshot]:
        from ui.kernels.tier2_kernel import original_for_index
        return original_for_index(self, index)

    def _flush_active_widget(self) -> bool:
        return persistence_kernel._flush_active_widget(self)

    @staticmethod
    def _norm_meta_path_key(fp: Optional[Union[str, Path]]) -> str:
        return document_io_kernel._norm_meta_path_key(fp)

    def _extract_or_compute_bundle_fingerprint(
        self, doc: Any, file_path: Path
    ) -> Optional[FileFingerprint]:
        return document_io_kernel._extract_or_compute_bundle_fingerprint(self, doc, file_path)

    @staticmethod
    def _is_lipsync_doc(doc: Any) -> bool:
        return document_io_kernel._is_lipsync_doc(doc)

    @classmethod
    def _lipsync_context_tag(cls, doc: Any) -> str:
        return document_io_kernel._lipsync_context_tag(cls, doc)

    @staticmethod
    def _snapshot_box(box: Any) -> BoxSnapshot:
        """Return a BoxSnapshot for either ADV Box or LipSyncBox."""
        snap_fn = getattr(box, "snapshot", None)
        if callable(snap_fn):
            return snap_fn()
        return BoxSnapshot.from_box(box)

    @staticmethod
    def _doc_checkpoint_content(doc: Any, plain_text: str = "") -> str:
        return persistence_kernel._doc_checkpoint_content(doc, plain_text)

    @classmethod
    def _load_supported_bundle(
        cls, file_path: Path
    ) -> Tuple[Any, Any, Any, str, str]:
        return document_io_kernel._load_supported_bundle(cls, file_path)

    def _save_bundle_for_doc(self, env: Any, obj: Any, doc: Any, out_path: Union[str, Path], *,
            backup_dir: Optional[Path] = None, expected_source_sha256: Optional[str] = None) -> int:
        return persistence_kernel._save_bundle_for_doc(
            self, env, obj, doc, out_path, backup_dir=backup_dir, expected_source_sha256=expected_source_sha256)

    def _sync_speaker_controls_for_doc(self, doc: Any, box: Any) -> None:
        return document_io_kernel._sync_speaker_controls_for_doc(self, doc, box)

    def _reject_unsupported_structural_op(self, op_label: str) -> bool:
        return document_io_kernel._reject_unsupported_structural_op(self, op_label)

    def _refresh_entry_source_fingerprint(
        self, entry: Optional[Dict[str, Any]], file_path: Path
    ) -> Optional[FileFingerprint]:
        return persistence_kernel._refresh_entry_source_fingerprint(self, entry, file_path)

    def _get_artificial_box_registry_path(self) -> Path:
        return persistence_kernel._get_artificial_box_registry_path(self)

    def _get_file_sha256_safe(self, file_path: Path, entry: Optional[Dict[str, Any]] = None) -> str:
        return persistence_kernel._get_file_sha256_safe(self, file_path, entry)

    def open_file(self, file_path: Union[str, Path], reload_from_disk: bool = False, refresh_ui: bool = True) -> bool:
        return document_io_kernel.open_file(self, file_path, reload_from_disk, refresh_ui)

    def _update_views(self) -> None:
        return document_io_kernel._update_views(self)

    def _update_raw_view(self) -> None:
        return document_io_kernel._update_raw_view(self)

    def _sync_raw_edit_buttons(self) -> None:
        return document_io_kernel._sync_raw_edit_buttons(self)

    def _exit_raw_edit_mode(self, refresh: bool = True) -> None:
        return box_clipboard_raw_kernel._exit_raw_edit_mode(self, refresh)

    def on_enter_raw_edit_mode(self) -> None:
        return box_clipboard_raw_kernel.on_enter_raw_edit_mode(self)

    def on_cancel_raw_edit_mode(self) -> None:
        return box_clipboard_raw_kernel.on_cancel_raw_edit_mode(self)

    @staticmethod
    def _parse_and_validate_raw_v2(v2_text: str) -> StoryDocument:
        return box_clipboard_raw_kernel._parse_and_validate_raw_v2(v2_text)

    def _remap_locks_and_jp_keys(self, stable_locks: List[Tuple[int, str]], old_jp_by_ordinal: Dict[int, Optional[str]],
            old_clean_by_ordinal: Dict[int, str], old_boxes: Optional[List[Any]] = None, old_locked_uids: Optional[Set[int]] = None) -> None:
        return mtl_host_kernel._remap_locks_and_jp_keys(self, stable_locks,
            old_jp_by_ordinal, old_clean_by_ordinal, old_boxes, old_locked_uids)

    def on_apply_raw_commands(self, *, confirm: bool = True, preserve_draft_on_error: bool = False) -> bool:
        return box_clipboard_raw_kernel.on_apply_raw_commands(
            self, confirm=confirm, preserve_draft_on_error=preserve_draft_on_error
        )

    # -------------------------------------------------------------------------
    # Continuous View: Box Card Stream Architecture & Two-Way Sync
    # -------------------------------------------------------------------------
    def _flush_continuous_card_edits(self) -> None:
        return box_edit_kernel._flush_continuous_card_edits(self)

    def _on_card_text_edited(self, box_idx: int, txt_w: tk.Text, gutter: Optional[tk.Text] = None) -> bool:
        return box_edit_kernel._on_card_text_edited(self, box_idx, txt_w, gutter)

    def _on_card_focus_in(self, box_idx: int) -> None:
        return adv_host_kernel._on_card_focus_in(self, box_idx)

    def _clear_card_registry(self) -> None:
        return lifecycle_prefs_kernel._clear_card_registry(self)

    def _highlight_active_card_header(self, active_idx: int) -> None:
        return theme_style_kernel._highlight_active_card_header(self, active_idx)

    def _sync_header_controls_for_card(self, box_idx: int) -> None:
        return adv_host_kernel._sync_header_controls_for_card(self, box_idx)

    def _copy_single_card_dialogue(self, box_idx: int) -> None:
        return adv_host_kernel._copy_single_card_dialogue(self, box_idx)

    def _card_shortcut_wrap(self, w: tk.Text, open_t: str, close_t: str) -> None:
        return adv_host_kernel._card_shortcut_wrap(self, w, open_t, close_t)

    def _highlight_ngui_tags_for_widget(self, w: tk.Text) -> None:
        return theme_style_kernel._highlight_ngui_tags_for_widget(self, w)

    def on_copy_script(self) -> None:
        return box_clipboard_raw_kernel.on_copy_script(self)

    on_copy_script_triple_enter = on_copy_script

    def _reset_speaker_pin(self, notify: bool = False) -> None:
        return adv_host_kernel._reset_speaker_pin(self, notify)

    def _on_toggle_pin_speaker(self) -> None:
        return adv_host_kernel._on_toggle_pin_speaker(self)

    def on_select_whole_story(self) -> None:
        return box_clipboard_raw_kernel.on_select_whole_story(self)

    def on_text_cut(self) -> None:
        return box_clipboard_raw_kernel.on_text_cut(self)

    def on_text_copy(self) -> None:
        return box_clipboard_raw_kernel.on_text_copy(self)

    def on_text_paste(self) -> None:
        return box_clipboard_raw_kernel.on_text_paste(self)

    def _push_undo(self, label: str = "Edit") -> None:
        """Fallback hook for callers expecting _push_undo; structural handlers record typed deltas."""
        pass

    # -------------------------------------------------------------------------
    # S2: Per-Document Dirty Contract Helpers
    # -------------------------------------------------------------------------

    def _mark_document_dirty(self, file_path: Optional[Union[str, Path]]) -> None:
        return persistence_kernel._mark_document_dirty(self, file_path)

    def _reset_as_selection_anchor(self) -> None:
        return box_clipboard_raw_kernel._reset_as_selection_anchor(self)

    def _snapshot_selected_box_uids(self) -> Tuple[Set[int], bool]:
        return box_clipboard_raw_kernel._snapshot_selected_box_uids(self)

    def _restore_selected_box_uids(self, selected_uids: Set[int], box0_selected: bool) -> None:
        return box_clipboard_raw_kernel._restore_selected_box_uids(self, selected_uids, box0_selected)

    def _as_apply_shift_range(self, target_idx: int, *, move_pointer: bool) -> None:
        return box_clipboard_raw_kernel._as_apply_shift_range(self, target_idx, move_pointer=move_pointer)

    def _on_as_shift_arrow(self, delta: int) -> str:
        return box_clipboard_raw_kernel._on_as_shift_arrow(self, delta)

    def _on_as_escape_clear_selection(self) -> Optional[str]:
        return box_clipboard_raw_kernel._on_as_escape_clear_selection(self)

    def _build_window_title(self) -> str:
        return lifecycle_prefs_kernel._build_window_title(self)

    def _dirty_state_changed(self) -> None:
        return persistence_kernel._dirty_state_changed(self)

    def _record_saved_checkpoint(self, file_path: Optional[Union[str, Path]],
                                  doc: Optional[Any], plain_text: str = "") -> None:
        return undo_kernel._record_saved_checkpoint(self, file_path, doc, plain_text)

    def _evaluate_checkpoints_for_op(self, op: Any) -> None:
        return undo_kernel._evaluate_checkpoints_for_op(self, op)

    def _sync_clean_view_to_current_box(self) -> None:
        return document_io_kernel._sync_clean_view_to_current_box(self)

    def _track_modified_box_uid(self, box_or_index: Any) -> None:
        return persistence_kernel._track_modified_box_uid(self, box_or_index)

    def _sync_modified_uids_from_indices(self) -> None:
        return persistence_kernel._sync_modified_uids_from_indices(self)

    def on_box_new(self) -> None:
        return box_edit_kernel.on_box_new(self)

    def on_insert_continuation_box(self) -> bool:
        return box_edit_kernel.on_insert_continuation_box(self)

    def on_delete_artificial_box(self) -> bool:
        return box_edit_kernel.on_delete_artificial_box(self)

    def on_box_copy(self) -> bool:
        return box_clipboard_raw_kernel.on_box_copy(self)

    def on_box_cut(self) -> None:
        return box_clipboard_raw_kernel.on_box_cut(self)

    @staticmethod
    def _clone_box_snapshot(snap: BoxSnapshot) -> BoxSnapshot:
        return box_clipboard_raw_kernel._clone_box_snapshot(snap)

    def _show_box_paste_mode_dialog(self, block_count: int, sp_desc: str,
            selected_targets: List[int], total_boxes: int, is_box0: bool = False) -> Optional[str]:
        return box_clipboard_raw_kernel._show_box_paste_mode_dialog(self, block_count, sp_desc, selected_targets, total_boxes, is_box0)

    def on_box_paste(self, confirm: bool = True, mode: Optional[str] = None) -> None:
        return box_clipboard_raw_kernel.on_box_paste(self, confirm, mode)

    def _on_card_paste_caret(self, box_idx: int, txt_widget: tk.Text) -> str:
        return box_clipboard_raw_kernel._on_card_paste_caret(self, box_idx, txt_widget)

    def _on_size_dropdown_clicked(self) -> None:
        return adv_host_kernel._on_size_dropdown_clicked(self)

    def on_insert_font_size(self, size_val: Optional[str]) -> None:
        return adv_host_kernel.on_insert_font_size(self, size_val)

    # -------------------------------------------------------------------------
    # S10 Virtualized All Script Card Pool (U-15, U-17, U-20, U-04) & Quick Edit (U-03)
    # -------------------------------------------------------------------------

    def on_hide_search(self, event=None):
        self._hide_search_bar()
        return "break"

    def on_clear_search_highlights(self, *, silent: bool = False) -> None:
        return adv_host_kernel.on_clear_search_highlights(self, silent=silent)

    def _highlight_dialogue_matches(
        self,
        explicit_span: Optional[Tuple[int, int]] = None,
        *,
        scroll_to_first: bool = True,
    ) -> None:
        return adv_host_kernel._highlight_dialogue_matches(
            self, explicit_span, scroll_to_first=scroll_to_first
        )

    def _rebuild_quick_edit_widgets(self, box: Optional[Box], box_idx: Optional[int]) -> None:
        return adv_host_kernel._rebuild_quick_edit_widgets(self, box, box_idx)

    def _refresh_quick_edit_pane(self, force: bool = False) -> None:
        return adv_host_kernel._refresh_quick_edit_pane(self, force)

    def _on_quick_edit_focus_out(self, _event: tk.Event) -> None:
        return adv_host_kernel._on_quick_edit_focus_out(self, _event)

    def _on_quick_edit_changed(self) -> bool:
        return adv_host_kernel._on_quick_edit_changed(self)

    def _flush_quick_edit_session(self, sync_from_widget: bool = True) -> bool:
        return adv_host_kernel._flush_quick_edit_session(self, sync_from_widget)

    def _commit_speaker_edit(self, source: str = "keyboard") -> bool:
        return box_edit_kernel._commit_speaker_edit(self, source)

    def _on_speaker_edited(self) -> None:
        return box_edit_kernel._on_speaker_edited(self)

    def _refresh_continuous_box_header(self, box_idx: int) -> None:
        return adv_host_kernel._refresh_continuous_box_header(self, box_idx)

    def _on_dialogue_key_up(self, _event: tk.Event) -> Optional[str]:
        return adv_host_kernel._on_dialogue_key_up(self, _event)

    def _on_dialogue_key_down(self, _event: tk.Event) -> Optional[str]:
        return adv_host_kernel._on_dialogue_key_down(self, _event)

    def _commit_widget_edit(self, widget: Optional[tk.Widget] = None) -> None:
        return box_edit_kernel._commit_widget_edit(self, widget)

    def _on_dialogue_edited(self) -> bool:
        return box_edit_kernel._on_dialogue_edited(self)

    def _update_box0_char_counter(self) -> None:
        return adv_host_kernel._update_box0_char_counter(self)

    def _on_box0_metadata_edited(self) -> bool:
        return box_edit_kernel._on_box0_metadata_edited(self)

    def _navigate_pinned_speaker(self, direction: str) -> None:
        return adv_host_kernel._navigate_pinned_speaker(self, direction)

    def on_prev_box(self) -> None:
        return adv_host_kernel.on_prev_box(self)

    def on_next_box(self) -> None:
        return adv_host_kernel.on_next_box(self)

    def is_box_locked(self, box_idx: int) -> bool:
        return mtl_host_kernel.is_box_locked(self, box_idx)

    def _on_toggle_card_lock(self, box_idx: int) -> None:
        return mtl_host_kernel._on_toggle_card_lock(self, box_idx)

    def on_toggle_lock_current_box(self) -> None:
        return mtl_host_kernel.on_toggle_lock_current_box(self)

    def _resync_box_indices_from_uids(self) -> None:
        return mtl_host_kernel._resync_box_indices_from_uids(self)

    def _get_dialogue_measure_font(self) -> tkfont.Font:
        return theme_style_kernel._get_dialogue_measure_font(self)

    def _get_ruler_measure_font(self) -> tkfont.Font:
        return theme_style_kernel._get_ruler_measure_font(self)

    def _get_tier_reference_widths(self) -> Dict[int, int]:
        return theme_style_kernel._get_tier_reference_widths(self)

    def _get_54d_reference_safe_w(self) -> int:
        return theme_style_kernel._get_54d_reference_safe_w(self)

    def _adv_settings(self):
        return adv_host_kernel._adv_settings(self)

    def _adv_facts(self):
        return adv_host_kernel._adv_facts(self)

    def _adv_availability(self, command):
        return adv_host_kernel._adv_availability(self, command)

    def _adv_flush(self):
        return adv_host_kernel._adv_flush(self)

    def _adv_propose(self, command, value, scope=None):
        return adv_host_kernel._adv_propose(self, command, value, scope)

    def _adv_forecast(self, proposal):
        return adv_host_kernel._adv_forecast(self, proposal)

    def _refresh_native_adv(self):
        return adv_host_kernel._refresh_native_adv(self)

    def _apply_native_adv(self, proposal):
        return adv_host_kernel._apply_native_adv(self, proposal)

    def _current_adv_state(self) -> Optional[BoxAdvState]:
        return adv_host_kernel._current_adv_state(self)

    def _clear_dialogue_estimate(self) -> None:
        return adv_host_kernel._clear_dialogue_estimate(self)

    def _measure_dialogue_metrics(self, text: str) -> Dict[str, Any]:
        return adv_host_kernel._measure_dialogue_metrics(self, text)

    def _measure_clean_dialogue(self, text: str, state: BoxAdvState) -> Dict[str, Any]:
        return adv_host_kernel._measure_clean_dialogue(self, text, state)

    def _measure_dialogue_lines(self, text, f, tier_widths, state=None):
        return adv_host_kernel._measure_dialogue_lines(self, text, f, tier_widths, state)

    def _update_char_overflow_indicator(self, text: Optional[str] = None) -> None:
        return adv_host_kernel._update_char_overflow_indicator(self, text)

    @staticmethod
    def _raise_dialogue_tags(widget: tk.Text) -> None:
        return adv_host_kernel._raise_dialogue_tags(widget)

    def _apply_overflow_highlights(self, widget: Optional[tk.Text]) -> None:
        return adv_host_kernel._apply_overflow_highlights(self, widget)

    def _apply_gutter_overflow_tag(self, gutter_widget: Optional[tk.Text]) -> None:
        return adv_host_kernel._apply_gutter_overflow_tag(self, gutter_widget)

    def _draw_single_pixel_ruler(self, canvas: tk.Canvas, x0: int, *, active_tier: int = 1, active_vert_tier: int = 1) -> None:
        return adv_host_kernel._draw_single_pixel_ruler(self, canvas,
            x0, active_tier=active_tier, active_vert_tier=active_vert_tier)

    def _schedule_pixel_ruler_redraw(self) -> None:
        return adv_host_kernel._schedule_pixel_ruler_redraw(self)

    def _redraw_pixel_rulers(self) -> None:
        return adv_host_kernel._redraw_pixel_rulers(self)

    def on_revert_box(self) -> None:
        return adv_host_kernel.on_revert_box(self)

    def on_insert_playername(self) -> None:
        return adv_host_kernel.on_insert_playername(self)

    def _build_xuat_batch_targets(self, doc: Any, boxes_or_indices: Iterable[Any],
            orig_jp_map: Dict[int, str]) -> Tuple[List[BatchSyncTarget], Dict[str, Any]]:
        return xuat_host_kernel._build_xuat_batch_targets(self, doc, boxes_or_indices, orig_jp_map)

    @staticmethod
    def _clearable_xuat_sets(result: BatchSyncResult, meta: Dict[str, Any], extra_uids: Optional[Set[int]] = None) -> Tuple[Set[int], Set[int], Set[str]]:
        return persistence_kernel._clearable_xuat_sets(result, meta, extra_uids)

    def _sync_modified_boxes_to_xuat(self, doc: Any, boxes_or_indices: Iterable[Any], orig_jp_map: Dict[int, str],
            backup_dir: Optional[Path] = None) -> Tuple[BatchSyncResult, Dict[str, Any]]:
        return xuat_host_kernel._sync_modified_boxes_to_xuat(self, doc, boxes_or_indices, orig_jp_map, backup_dir)

    # -------------------------------------------------------------------------
    # Save & Patch Actions (Byte-Exact In-Place Repack)
    # -------------------------------------------------------------------------
    @staticmethod
    def _box_structural_signature(box: Any,
            text_override: Optional[str] = None) -> Tuple[str, str, int, str, Tuple[int, ...]]:
        return document_io_kernel._box_structural_signature(box, text_override)

    @classmethod
    def _build_doc_structural_signatures(cls, doc: Any,
            text_overrides: Optional[Dict[int, str]] = None) -> List[Tuple[str, str, int, str, Tuple[int, ...]]]:
        return document_io_kernel._build_doc_structural_signatures(cls, doc, text_overrides)

    def _snapshot_and_remap_doc_metadata(self, old_doc: Any, old_entry: Optional[Dict[str, Any]], new_doc: Any,
            expected_doc: Optional[Any] = None, allow_unlocked_mismatch: bool = False) -> Tuple[bool, Set[int], Dict[int, str], Set[int], str]:
        return document_io_kernel._snapshot_and_remap_doc_metadata(
            self, old_doc, old_entry, new_doc, expected_doc, allow_unlocked_mismatch)

    def _reload_diverged_entry_from_disk(self, file_path: Path, entry: Dict[str, Any]) -> bool:
        return document_io_kernel._reload_diverged_entry_from_disk(self, file_path, entry)

    def _prompt_external_text_conflict(self, file_path: Path,
            entry: Optional[Dict[str, Any]], is_active: bool, is_missing: bool = False) -> bool:
        return document_io_kernel._prompt_external_text_conflict(self, file_path, entry, is_active, is_missing)

    def _check_external_text_conflict_before_save(self, file_path: Path,
            entry: Optional[Dict[str, Any]], is_active: bool) -> Tuple[bool, Optional[str]]:
        return document_io_kernel._check_external_text_conflict_before_save(self, file_path, entry, is_active)

    def _prompt_external_bundle_conflict(self, file_path: Path,
            entry: Optional[Dict[str, Any]], is_active: bool, is_missing: bool = False) -> bool:
        return document_io_kernel._prompt_external_bundle_conflict(self, file_path, entry, is_active, is_missing)

    def _check_external_bundle_conflict_before_save(self, file_path: Path,
            entry: Optional[Dict[str, Any]], is_active: bool) -> Tuple[bool, Optional[str]]:
        return document_io_kernel._check_external_bundle_conflict_before_save(self, file_path, entry, is_active)

    def _handle_stale_disk_diverged_before_save(self, file_path: Path,
            entry: Optional[Dict[str, Any]], is_active: bool) -> Tuple[bool, bool]:
        return document_io_kernel._handle_stale_disk_diverged_before_save(self, file_path, entry, is_active)

    def _sync_active_doc_from_widgets(self) -> None:
        return persistence_kernel._sync_active_doc_from_widgets(self)

    def on_open_bundle_integrity_checker(self):
        return bundle_tools_kernel.open_dialog(self, inspect=False)

    def on_open_translation_inspector(self):
        return bundle_tools_kernel.open_dialog(self, inspect=True)

    def _resolve_inject_destination_info(self) -> InjectDestinationInfo:
        return document_io_kernel._resolve_inject_destination_info(self)

    def _collect_open_doc_descriptors(
        self, *, preferred_active: Optional[Union[str, Path]] = None
    ) -> List[OpenDocDescriptor]:
        return document_io_kernel._collect_open_doc_descriptors(self, preferred_active=preferred_active)

    def _inject_document_entry(self, path: Union[str, Path], *,
            dest_path: Path, is_active: bool) -> Tuple[bool, str]:
        return document_io_kernel._inject_document_entry(self, path, dest_path=dest_path, is_active=is_active)

    def on_inject(self, *, default_scope: Optional[str] = None,
            target_path: Optional[Union[str, Path]] = None) -> bool:
        return document_io_kernel.on_inject(self, default_scope=default_scope, target_path=target_path)

    def on_inject_all(self) -> bool:
        return document_io_kernel.on_inject_all(self)

    def on_save(self) -> bool:
        return persistence_kernel.on_save(self)

    def _save_active_document_state(self) -> None:
        return persistence_kernel._save_active_document_state(self)

    def _find_open_doc_key(self, path: Union[str, Path]) -> Optional[Path]:
        return document_io_kernel._find_open_doc_key(self, path)

    def _save_document_entry(self, path: Union[str, Path]) -> bool:
        return persistence_kernel._save_document_entry(self, path)

    def _has_pending_reload_edits(self) -> bool:
        return persistence_kernel._has_pending_reload_edits(self)

    def on_reload(self) -> None:
        return persistence_kernel.on_reload(self)

    # -------------------------------------------------------------------------
    # Search Engine, Background Worker & Substring Result Highlighting
    # -------------------------------------------------------------------------

    # -------------------------------------------------------------------------
    # Dialogs & Helpers
    # -------------------------------------------------------------------------

    def on_open_file(self) -> None:
        return document_io_kernel.on_open_file(self)

    def on_open_folder(self) -> None:
        return document_io_kernel.on_open_folder(self)

    # -------------------------------------------------------------------------
    # Search & Replace Actions (Find, Replace, Replace All, Multi-File Confirmation)
    # -------------------------------------------------------------------------

    def _replace_box_preserving_segments(self, doc: Any, box_index: int, matcher: Callable[[str], List[Any]], replace_text: str,
            is_regex: bool = False, ignore_ws: bool = False, regex_pattern: Optional[re.Pattern] = None, count: int = 0) -> Tuple[bool, int, bool]:
        return replace_kernel._replace_box_preserving_segments(self, doc,
            box_index, matcher, replace_text, is_regex, ignore_ws, regex_pattern, count)

    def _confirm_closed_files_for_op(self, op: Any, is_undo: bool = True) -> bool:
        return undo_kernel._confirm_closed_files_for_op(self, op, is_undo)

    def on_replace_next(self) -> None:
        return replace_kernel.on_replace_next(self)

    def on_replace_all(self) -> None:
        return replace_kernel.on_replace_all(self)

    # -------------------------------------------------------------------------
    # Undo / Redo Actions (#3A)
    # -------------------------------------------------------------------------
    def _restore_failed_undo_op(self, cur_fp: Optional[str], op: Any, was_undo: bool) -> None:
        return undo_kernel._restore_failed_undo_op(self, cur_fp, op, was_undo)

    def _should_sync_clean_view_after_history(self) -> bool:
        return undo_kernel._should_sync_clean_view_after_history(self)

    def _after_undo_redo_jump(self, prev_target: int) -> str:
        return undo_kernel._after_undo_redo_jump(self, prev_target)

    def on_undo(self) -> None:
        return undo_kernel.on_undo(self)

    def on_redo(self) -> None:
        return undo_kernel.on_redo(self)

    @staticmethod
    def _restore_bundle_atomic(
        src_bak_path: Union[str, Path],
        dst_path: Path,
        *,
        expected_source_sha256: Optional[str] = None,
        verify_postimage_sha256: Optional[str] = None,
    ) -> None:
        return persistence_kernel._restore_bundle_atomic(
            src_bak_path,
            dst_path,
            expected_source_sha256=expected_source_sha256,
            verify_postimage_sha256=verify_postimage_sha256,
        )

    def _ensure_delta_target_active(self, target_file: Optional[Path]) -> bool:
        return undo_kernel._ensure_delta_target_active(self, target_file)

    def _sync_open_bundle_after_disk_restore(
        self, open_k: Path, fp: Path, active_k: Optional[Path]
    ) -> Tuple[bool, bool]:
        return persistence_kernel._sync_open_bundle_after_disk_restore(self, open_k, fp, active_k)

    def _sync_open_text_after_disk_restore(
        self, open_k: Path, fp: Path, text_to_set: str, active_k: Optional[Path]
    ) -> Tuple[bool, bool]:
        return persistence_kernel._sync_open_text_after_disk_restore(self, open_k, fp, text_to_set, active_k)

    def _apply_delta(self, delta: Any, reverse: bool = False, refresh_ui: bool = True) -> bool:
        return undo_kernel._apply_delta(self, delta, reverse, refresh_ui)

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
        from ui.pa01_layout import sync_dock_tabs
        sync_dock_tabs(self)

        if tab_name == "files":
            self.tab_search_frame.pack_forget()
            self.tab_files_frame.pack(fill="both", expand=True)
            self._refresh_opened_files_list()
        else:
            self.tab_files_frame.pack_forget()
            self.tab_search_frame.pack(fill="both", expand=True)

    def _refresh_opened_files_list(self) -> None:
        return lifecycle_prefs_kernel._refresh_opened_files_list(self)

    def _on_opened_files_click(self, event: tk.Event) -> str:
        return lifecycle_prefs_kernel._on_opened_files_click(self, event)

    def _on_opened_files_step(self, delta: int) -> str:
        return lifecycle_prefs_kernel._on_opened_files_step(self, delta)

    def _on_opened_files_activate(self, _event: Optional[tk.Event] = None) -> str:
        return lifecycle_prefs_kernel._on_opened_files_activate(self, _event)

    def _prune_document_caches(self, file_path: Optional[Union[str, Path]],
            doc: Optional[Any], extra_uids: Optional[Iterable[Any]] = None) -> None:
        return lifecycle_prefs_kernel._prune_document_caches(self, file_path, doc, extra_uids)

    def _reset_editor_to_empty_state(self) -> None:
        return lifecycle_prefs_kernel._reset_editor_to_empty_state(self)

    def close_file(self, file_path: Path) -> bool:
        return lifecycle_prefs_kernel.close_file(self, file_path)

    def close_others(self, keep_path: Path) -> None:
        return lifecycle_prefs_kernel.close_others(self, keep_path)

    def close_all_unmodified(self) -> None:
        return lifecycle_prefs_kernel.close_all_unmodified(self)

    def close_all_files(self) -> None:
        return lifecycle_prefs_kernel.close_all_files(self)

    def _close_all_documents_without_prompt(self) -> None:
        return lifecycle_prefs_kernel._close_all_documents_without_prompt(self)

    def on_save_project(self, save_as: bool = False) -> bool:
        return persistence_kernel.on_save_project(self, save_as)

    @property
    def _workspace_dirty(self) -> bool:
        """Compare on demand so undoing a session change also clears the prompt."""
        path = vars(self).get("_current_project_path")
        baseline = vars(self).get("_workspace_baseline")
        return bool(path and baseline is not None and
                    persistence_kernel.workspace_session(self, path).to_dict() != baseline)

    def save_project(self, workspace_path: Union[str, Path]) -> bool:
        return persistence_kernel.save_project(self, workspace_path)

    def on_open_project(self) -> None:
        return document_io_kernel.on_open_project(self)

    def open_project(self, workspace_path: Union[str, Path]) -> bool:
        return document_io_kernel.open_project(self, workspace_path)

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
        return mtl_host_kernel.on_open_mtl_settings(self)

    def on_open_ai_prompt_settings(self) -> None:
        return glossary_host_kernel.on_open_ai_prompt_settings(self)

    # -------------------------------------------------------------------------
    # Docked Right-Side MTL Drawer — Dialogue Multi-Engine Stack (FEAT-12)
    # -------------------------------------------------------------------------

    def _on_mtl_drawer_apply_engine(self, engine_name: str) -> bool:
        return mtl_host_kernel._on_mtl_drawer_apply_engine(self, engine_name)

    # -------------------------------------------------------------------------
    # Docked Right-Side MTL Drawer — All Script Mode Helpers (FEAT-13)
    # -------------------------------------------------------------------------

    def _cancel_mtl_all_batch(self) -> None:
        return mtl_host_kernel._cancel_mtl_all_batch(self)

    def _on_mtl_all_script_apply_selected(self) -> bool:
        return mtl_host_kernel._on_mtl_all_script_apply_selected(self)

    def _on_mtl_all_script_translate_all(self, *, verified_misses=None) -> None:
        return mtl_host_kernel._on_mtl_all_script_translate_all(self, verified_misses=verified_misses)

    def _on_mtl_all_script_apply_all(self) -> int:
        return mtl_host_kernel._on_mtl_all_script_apply_all(self)

    def on_translate_current_box(self) -> None:
        return mtl_host_kernel.on_translate_current_box(self)

    def _poll_mtl_queue(self) -> None:
        return mtl_host_kernel._poll_mtl_queue(self)

    def on_batch_translate(self) -> None:
        return mtl_host_kernel.on_batch_translate(self)

    # -------------------------------------------------------------------------
    # Canonical Glossary v4 Host Integration (Default-OFF)
    # -------------------------------------------------------------------------
    def _new_doc_lifetime_id(self) -> str:
        return glossary_host_kernel._new_doc_lifetime_id(self)

    def _get_glossary_config(self) -> GlossaryConfig:
        return glossary_host_kernel._get_glossary_config(self)

    def _is_glossary_armed(self) -> bool:
        return glossary_host_kernel._is_glossary_armed(self)

    def _get_glossary_store(self) -> Optional[GlossarySessionStore]:
        return glossary_host_kernel._get_glossary_store(self)

    def _invalidate_glossary_lifetime(self, lifetime_id: Optional[str]) -> None:
        return glossary_host_kernel._invalidate_glossary_lifetime(self, lifetime_id)

    def _invalidate_doc_glossary_by_path(self, file_path: Optional[Union[str, Path]], *, reassign_active: bool = False) -> None:
        return glossary_host_kernel._invalidate_doc_glossary_by_path(self, file_path, reassign_active=reassign_active)

    def _has_active_glossary_session(self) -> bool:
        return glossary_host_kernel._has_active_glossary_session(self)

    def _refresh_glossary_ui_surfaces(self) -> None:
        return glossary_host_kernel._refresh_glossary_ui_surfaces(self)

    def _commit_glossary_config(self, candidate: GlossaryConfig, *, parent: Optional[tk.Widget] = None) -> bool:
        return glossary_host_kernel._commit_glossary_config(self, candidate, parent=parent)

    def _on_toggle_glossary_from_panel(self, desired_enabled: bool) -> bool:
        return glossary_host_kernel._on_toggle_glossary_from_panel(self, desired_enabled)

    def _guard_save_plain_text_xu003(self, content: str, file_path: Path) -> bool:
        return glossary_host_kernel._guard_save_plain_text_xu003(self, content, file_path)

    def _guard_save_story_xu003(self, doc: Any, file_path: Path, *, serialized_v2_text: Optional[str] = None) -> bool:
        return glossary_host_kernel._guard_save_story_xu003(self, doc, file_path, serialized_v2_text=serialized_v2_text)

    def _build_live_glossary_snapshots(self, doc: Any) -> Dict[int, LiveTargetSnapshot]:
        return glossary_host_kernel._build_live_glossary_snapshots(self, doc)

    def on_copy_ordinary_script(self) -> None:
        return glossary_host_kernel.on_copy_ordinary_script(self)

    def on_copy_ai_prompt(self) -> None:
        return glossary_host_kernel.on_copy_ai_prompt(self)

    def on_paste_ordinary_script(self, confirm: bool = True) -> None:
        return glossary_host_kernel.on_paste_ordinary_script(self, confirm)

    def on_paste_glossary_response(self, script_text: Optional[str] = None, *,
            source_label: str = "Glossary Clipboard", confirm: bool = True, auto_word_wrap: bool = False) -> bool:
        return glossary_host_kernel.on_paste_glossary_response(self, script_text,
            source_label=source_label, confirm=confirm, auto_word_wrap=auto_word_wrap)

    def _apply_glossary_candidates_atomically(self, vres: Any, gen: Any) -> bool:
        return glossary_host_kernel._apply_glossary_candidates_atomically(self, vres, gen)

    def _show_paste_preview_and_apply(self, script_text: str = "", source_label: str = "Script Paste", confirm: bool = True,
            auto_word_wrap: bool = False, _force_ordinary: bool = False, *, parsed_result: Optional[ParseResult] = None, start_box_index: Optional[int] = None) -> bool:
        return glossary_host_kernel._show_paste_preview_and_apply(self, script_text, source_label, confirm,
            auto_word_wrap, _force_ordinary, parsed_result=parsed_result, start_box_index=start_box_index)

    def on_paste_cross_box(self, confirm: bool = True) -> None:
        return glossary_host_kernel.on_paste_cross_box(self, confirm)

    def on_import_script(self, file_path: Optional[Union[str, Path]] = None, confirm: bool = True) -> None:
        return document_io_kernel.on_import_script(self, file_path, confirm)

    def _is_point_in_editor_workspace(self, drop_screen_xy: Optional[Tuple[int, int]]) -> bool:
        return document_io_kernel._is_point_in_editor_workspace(self, drop_screen_xy)

    def _handle_workspace_unity3d_drop(self, bundle_path: Path,
            drop_screen_xy: Optional[Tuple[int, int]]) -> bool:
        return document_io_kernel._handle_workspace_unity3d_drop(self, bundle_path, drop_screen_xy)

    def on_import_from_unity3d(self, file_path: Optional[Union[str, Path]] = None,
            confirm: bool = True) -> bool:
        return document_io_kernel.on_import_from_unity3d(self, file_path, confirm)

    def _xuat_candidates(self):
        return xuat_host_kernel._xuat_candidates(self)

    def _get_xuat_index_roots(self) -> List[Path]:
        return xuat_host_kernel._get_xuat_index_roots(self)

    def _cache_sources(self, include_disabled=False) -> CacheSources:
        return xuat_host_kernel._cache_sources(self, include_disabled)

    def _supersede_xuat_build(self):
        return xuat_host_kernel._supersede_xuat_build(self)

    def _publish_xuat(self, snapshot, *, unavailable=CacheState.FAILED):
        return xuat_host_kernel._publish_xuat(self, snapshot, unavailable=unavailable)

    def _refresh_xuat_index_async(self, on_ready: Optional[Callable[[Optional[XuatIndex], Optional[str]], None]] = None,
            show_progress: bool = True, on_superseded: Optional[Callable[[], None]] = None) -> int:
        return xuat_host_kernel._refresh_xuat_index_async(self, on_ready, show_progress, on_superseded)

    def _poll_xuat_index_queue(self) -> None:
        return xuat_host_kernel._poll_xuat_index_queue(self)

    def _get_or_build_xuat_index(self, force_rebuild: bool = False) -> XuatIndex:
        return xuat_host_kernel._get_or_build_xuat_index(self, force_rebuild)

    def on_import_from_xuat(self, xuat_index: Optional[XuatIndex] = None) -> Optional["ImportFromXUATDialog"]:
        return xuat_host_kernel.on_import_from_xuat(self, xuat_index)

    def _get_xuat_archive_dir(self) -> Path:
        return xuat_host_kernel._get_xuat_archive_dir(self)

    def _on_toggle_xuat_safety_backup(self) -> None:
        return xuat_host_kernel._on_toggle_xuat_safety_backup(self)

    def _on_xuat_cleanup_settings_dialog(self) -> Optional["XuatCleanupSettingsDialog"]:
        return xuat_host_kernel._on_xuat_cleanup_settings_dialog(self)

    def _close_existing_xuat_cleanup_dialog(self) -> bool:
        return xuat_host_kernel._close_existing_xuat_cleanup_dialog(self)

    def on_clean_archive_xuat(self, xuat_index: Optional[XuatIndex] = None) -> Optional["XuatCleanupDialog"]:
        return xuat_host_kernel.on_clean_archive_xuat(self, xuat_index)

    def on_export_script(self, file_path: Optional[Union[str, Path]] = None) -> Optional[Path]:
        return persistence_kernel.on_export_script(self, file_path)

    # Universal alias for cross-box script pasting
    on_apply_translation_clipboard = on_paste_cross_box

    def _get_word_wrap_params(self) -> Tuple[Callable[[str], int], int]:
        return word_wrap_kernel._get_word_wrap_params(self)

    def apply_auto_word_wrap(self, scope: str = "all", reflow_existing_breaks: bool = False, *,
            allow_tier2_tolerance: bool = False, auto_insert_boxes: bool = False) -> Dict[str, int]:
        return word_wrap_kernel.apply_auto_word_wrap(self, scope, reflow_existing_breaks,
            allow_tier2_tolerance=allow_tier2_tolerance, auto_insert_boxes=auto_insert_boxes)

    def revert_auto_word_wrap(self, scope: str = "all", *, merge_continuations: bool = True,
            preserve_blank_paragraphs: bool = True) -> Dict[str, int]:
        return word_wrap_kernel.revert_auto_word_wrap(self, scope,
            merge_continuations=merge_continuations, preserve_blank_paragraphs=preserve_blank_paragraphs)

    def on_open_auto_word_wrap(self) -> Optional["AutoWordWrapDialog"]:
        return word_wrap_kernel.on_open_auto_word_wrap(self)

    def on_clear_dialogue_skeleton(self) -> None:
        return box_edit_kernel.on_clear_dialogue_skeleton(self)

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
