"""Compatibility exports for XUAT import, cleanup and document snapshots."""

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from assets.icon import apply_window_icon
from core.story_ast import Box
from core.word_wrap import wrap_text
from core.undo_journal import BoxEditDelta, MetadataDelta
from core.xuat_cleanup import (
    DEFAULT_ARCHIVE_EXT, VALID_ARCHIVE_STRATEGIES, AppliedXuatRecord, ArchiveTargetError,
    StaleSourceError, CleanupAnalysis, CleanupCandidate, CleanupReport, apply_duplicate_scope,
    classify_cleanup_candidates, default_archive_dir, delete_empty_xuat_files,
    execute_cleanup, validate_archive_target,
)
from core.xuat_index import (
    XuatIndex, XuatLookupResult, analyze_story_matches, build_xuat_index, normalize_xuat_key,
)
from ui.dialogs.common import DIALOGUE_MAX_DIGITS, DIALOGUE_MAX_LINES, safe_grab_release
from ui.theme_utils import best_contrast_fg
from ui.widgets import create_tooltip

from .xuat_cleanup_dialog import XuatCleanupDialog, XuatCleanupSettingsDialog
from .xuat_import_dialog import ImportFromXUATDialog
from .xuat_snapshots import (
    SCRIPT_DIR,
    _XuatBoxSnapshot,
    _XuatDocSnapshot,
    _fallback_get_box_uid,
    _fallback_make_collision_resistant_backup_path,
    _resolve_legacy_callable,
    _resolve_legacy_symbol,
)
