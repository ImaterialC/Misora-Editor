"""
misora.core - Self-contained engine for Misora: Unity3D Revision Tool & Story Editor.
"""
from .story_ast import StoryDocument, Box, BoxSnapshot, Seg, Record, game_to_xuat, xuat_to_game, norm_search
from .bundle_io import (
    DEFAULT_FALLBACK_UNITY_VERSION,
    FileFingerprint, ExternalBundleModifiedError, compute_file_fingerprint,
    load_bundle_story_with_fingerprint, load_bundle_story, save_bundle_story,
    BundleIOError, NoTextAssetBundleError, dispose_unity_env,
)
from .monobehaviour_io import (
    MonoBehaviourNotFoundError,
    read_monoscript_metadata,
    has_embedded_game_typetree,
    find_unique_monobehaviour,
    save_monobehaviour_typetree,
)
from .lipsync_others import (
    LipSyncOthersDocument, LipSyncBundleMeta, LipSyncInspection,
    LipSyncRecord, LipSyncBox, LipSyncFaceCue,
    UnsupportedLipSyncBundleError, DummyLipSyncBundleError, EmptyLipSyncBundleError,
    inspect_lipsync_bundle, load_bundle_lipsync_with_fingerprint,
    load_bundle_lipsync, save_bundle_lipsync,
)
from .subtitle_doc import (
    SUBTITLE_NAMESPACE, SUBTITLE_CLASS_NAME, SUBTITLE_SCRIPT,
    MAX_SUBTITLE_RECORDS, MAX_SUBTITLE_TEXT_LENGTH,
    SubtitleBundleMeta, SubtitleRow, SubtitleRowSnapshot, SubtitleLoadSnapshot,
    RowDiagnostics, SubtitleDocument,
    canonical_f32, f32_bytes, parse_movie_id, capture_subtitle_snapshot,
)
from .subtitle_io import (
    INSPECT_SUBTITLE, INSPECT_NOT_SUBTITLE, INSPECT_ERROR,
    LoadedSubtitleBundle, SubtitleInspection,
    verify_subtitle_typetree, inspect_subtitle_bundle,
    load_bundle_subtitle_with_fingerprint, load_bundle_subtitle,
    open_bundle_subtitle, opened_subtitle, save_bundle_subtitle,
)
from .subtitle_codec import (
    SUBTITLE_SCHEMA_VERSION,
    format_timecode, parse_timecode,
    export_srt, parse_srt,
    export_subtitle_json, parse_subtitle_json,
    serialize_subtitle_prompt_script, parse_subtitle_prompt_script,
)
from .search_engine import ProjectSearchEngine, SearchOptions, SearchResult
from .xunity_sync import XUnitySyncManager, SyncMatch
from .logger import MisoraLogger, LogEntry, LOG_CATEGORIES, LOG_LEVELS, ALWAYS_ON_CATEGORY
from .undo_journal import (
    MasterUndoJournal, UndoOperation, BoxEditDelta, BoxStructuralDelta,
    BoxSnapshotReplaceDelta, PlainTextDelta, BulkFileDelta, MetadataDelta,
    DocumentRecordsDelta, SubtitleEditDelta, SubtitleRowsDelta,
)
from .mtl_engine import MTLConfig, MTLEngine, TagMasker, translate_async, MTL_ENGINES, DEFAULT_LLM_PROMPT
from .script_codec import serialize, parse, sniff_format, apply_to_document, sanitize_speaker, DialogueBlock, MetadataBlock, ParseResult
from .ngui_tags import (
    NGUI_TAG_RE, NGUI_TOKEN_RE, RUBY_RE, SIZE_RE, STYLE_RE, COLOR_HEX_RE, GRADIENT_RE,
    PLACEHOLDER_RE, normalize_gradient_syntax, strip_tags, get_rendered_length, measure_line_lengths,
)
from .security import protect_secret, unprotect_secret, redact_secret
from .text_encoding import (
    DecodedText, ExternalFileModifiedError, detect_encoding_and_decode, encode_with_metadata,
    read_text_file_strictly, write_atomic_bytes, write_atomic_encoded,
)
from .workspace import (
    WORKSPACE_SCHEMA_VERSION, MISORA_WORKSPACE_EXT, WorkspaceError,
    LockedKeyEntry, WorkspaceFileEntry, WorkspaceDiffEntry, WorkspaceSession,
    safe_relpath, resolve_workspace_file_path, match_active_file,
    compute_workspace_diff, save_workspace, load_workspace,
)
from .xuat_index import (
    XuatEntry, XuatLookupResult, XuatIndex,
    unescape_xuat_value, unescape_xuat_key, normalize_xuat_key,
    resolve_xuat_text_roots, build_xuat_index, build_xuat_index_async,
    analyze_story_matches, compute_file_sha256,
)
from .xuat_cleanup import (
    DEFAULT_ARCHIVE_EXT, VALID_ARCHIVE_STRATEGIES, VALID_LINEBREAK_POLICIES, VALID_DUPLICATE_SCOPES,
    StaleSourceError, ArchiveTargetError, AppliedXuatRecord, CleanupCandidate,
    CleanupAnalysis, ArchiveTargetValidation, EmptyFileInfo, CleanupReport,
    default_archive_dir, capture_source_fingerprints, verify_source_fingerprints,
    validate_archive_target, is_xuat_file_meaningfully_empty, apply_duplicate_scope,
    classify_cleanup_candidates, execute_cleanup, delete_empty_xuat_files,
)
from .font_manager import (
    FontManager, PRESET_GLOBAL, PRESET_JP, BUILTIN_FONT_PRESETS,
)
from . import adv_edits
from .adv_commands import (
    OFFICIAL_COMMAND_NAMES, TEXT_SIZE, WINDOW_VISIBLE,
    CHANGE_WINDOW, TEXT_COLOR, CHOICE_TEXT_COLOR,
    NAME_COLOR, TEXT_OFFSET, TEXT_START,
    TEXT_SPACING_Y, BRANCH_COMMANDS, AdvSetting,
    SegmentAdvState, BoxAdvState, format_official_command_label,
    resolve_document_adv_state,
)
from .ruler_tiers import (
    ResizeStepSpec, RulerCalibrationProfile, DialogueResizeResult,
    PROFILE_LEGACY_54, PROFILE_CALIBRATED_S23_NORMAL, measure_resize_widths,
    evaluate_dialogue_resize,
    TIER_1_MAX_DIGITS, TIER_2_MAX_DIGITS, TIER_3_MAX_DIGITS, TIER_4_MAX_DIGITS,
    TIER_BOUNDARY_DIGITS, DIALOGUE_SAFE_MAX_LINES, DialogueTierResult,
    digit_sample, compute_tier_reference_widths, compute_dialogue_tier, get_tier_palette,
)
from .word_wrap import (
    UnwrapResult,
    WrapResult,
    iter_graphemes,
    split_wrapped_lines_into_boxes,
    strip_carryover_tag_seam,
    needs_inter_segment_space,
    unwrap_text,
    wrap_text,
)

__all__ = [
    "ResizeStepSpec", "RulerCalibrationProfile", "DialogueResizeResult",
    "PROFILE_LEGACY_54", "PROFILE_CALIBRATED_S23_NORMAL", "measure_resize_widths",
    "evaluate_dialogue_resize", "OFFICIAL_COMMAND_NAMES", "TEXT_SIZE",
    "WINDOW_VISIBLE", "CHANGE_WINDOW", "TEXT_COLOR",
    "CHOICE_TEXT_COLOR", "NAME_COLOR", "TEXT_OFFSET",
    "TEXT_START", "TEXT_SPACING_Y", "BRANCH_COMMANDS",
    "AdvSetting", "SegmentAdvState", "BoxAdvState",
    "format_official_command_label", "resolve_document_adv_state",
    "StoryDocument", "Box", "BoxSnapshot", "Seg", "Record", "game_to_xuat", "xuat_to_game", "norm_search",
    "DEFAULT_FALLBACK_UNITY_VERSION",
    "FileFingerprint", "ExternalBundleModifiedError", "compute_file_fingerprint",
    "load_bundle_story_with_fingerprint", "load_bundle_story", "save_bundle_story",
    "BundleIOError", "NoTextAssetBundleError", "dispose_unity_env",
    "MonoBehaviourNotFoundError",
    "read_monoscript_metadata", "has_embedded_game_typetree",
    "find_unique_monobehaviour", "save_monobehaviour_typetree",
    "LipSyncOthersDocument", "LipSyncBundleMeta", "LipSyncInspection",
    "LipSyncRecord", "LipSyncBox", "LipSyncFaceCue",
    "UnsupportedLipSyncBundleError", "DummyLipSyncBundleError", "EmptyLipSyncBundleError",
    "inspect_lipsync_bundle", "load_bundle_lipsync_with_fingerprint",
    "load_bundle_lipsync", "save_bundle_lipsync",
    "SUBTITLE_NAMESPACE", "SUBTITLE_CLASS_NAME", "SUBTITLE_SCRIPT",
    "MAX_SUBTITLE_RECORDS", "MAX_SUBTITLE_TEXT_LENGTH",
    "SubtitleBundleMeta", "SubtitleRow", "SubtitleRowSnapshot", "SubtitleLoadSnapshot",
    "RowDiagnostics", "SubtitleDocument",
    "canonical_f32", "f32_bytes", "parse_movie_id", "capture_subtitle_snapshot",
    "INSPECT_SUBTITLE", "INSPECT_NOT_SUBTITLE", "INSPECT_ERROR",
    "LoadedSubtitleBundle", "SubtitleInspection",
    "verify_subtitle_typetree", "inspect_subtitle_bundle",
    "load_bundle_subtitle_with_fingerprint", "load_bundle_subtitle",
    "open_bundle_subtitle", "opened_subtitle", "save_bundle_subtitle",
    "SUBTITLE_SCHEMA_VERSION",
    "format_timecode", "parse_timecode",
    "export_srt", "parse_srt",
    "export_subtitle_json", "parse_subtitle_json",
    "serialize_subtitle_prompt_script", "parse_subtitle_prompt_script",
    "ProjectSearchEngine", "SearchOptions", "SearchResult",
    "XUnitySyncManager", "SyncMatch",
    "MisoraLogger", "LogEntry", "LOG_CATEGORIES", "LOG_LEVELS", "ALWAYS_ON_CATEGORY",
    "MasterUndoJournal", "UndoOperation", "BoxEditDelta", "BoxStructuralDelta", "BoxSnapshotReplaceDelta", "PlainTextDelta", "BulkFileDelta", "MetadataDelta", "DocumentRecordsDelta", "SubtitleEditDelta", "SubtitleRowsDelta",
    "MTLConfig", "MTLEngine", "TagMasker", "translate_async", "MTL_ENGINES", "DEFAULT_LLM_PROMPT",
    "serialize", "parse", "sniff_format", "apply_to_document", "sanitize_speaker", "DialogueBlock", "MetadataBlock", "ParseResult",
    "NGUI_TAG_RE", "NGUI_TOKEN_RE", "RUBY_RE", "SIZE_RE", "STYLE_RE", "COLOR_HEX_RE", "GRADIENT_RE",
    "PLACEHOLDER_RE", "normalize_gradient_syntax", "strip_tags", "get_rendered_length", "measure_line_lengths",
    "protect_secret", "unprotect_secret", "redact_secret",
    "DecodedText", "ExternalFileModifiedError", "detect_encoding_and_decode", "encode_with_metadata",
    "read_text_file_strictly", "write_atomic_bytes", "write_atomic_encoded",
    "WORKSPACE_SCHEMA_VERSION", "MISORA_WORKSPACE_EXT", "WorkspaceError",
    "LockedKeyEntry", "WorkspaceFileEntry", "WorkspaceDiffEntry", "WorkspaceSession",
    "safe_relpath", "resolve_workspace_file_path", "match_active_file",
    "compute_workspace_diff", "save_workspace", "load_workspace",
    "XuatEntry", "XuatLookupResult", "XuatIndex",
    "unescape_xuat_value", "unescape_xuat_key", "normalize_xuat_key",
    "resolve_xuat_text_roots", "build_xuat_index", "build_xuat_index_async",
    "analyze_story_matches", "compute_file_sha256",
    "DEFAULT_ARCHIVE_EXT", "VALID_ARCHIVE_STRATEGIES", "VALID_LINEBREAK_POLICIES", "VALID_DUPLICATE_SCOPES",
    "StaleSourceError", "ArchiveTargetError", "AppliedXuatRecord", "CleanupCandidate",
    "CleanupAnalysis", "ArchiveTargetValidation", "EmptyFileInfo", "CleanupReport",
    "default_archive_dir", "capture_source_fingerprints", "verify_source_fingerprints",
    "validate_archive_target", "is_xuat_file_meaningfully_empty", "apply_duplicate_scope",
    "classify_cleanup_candidates", "execute_cleanup", "delete_empty_xuat_files",
    "FontManager", "PRESET_GLOBAL", "PRESET_JP", "BUILTIN_FONT_PRESETS",
    "TIER_1_MAX_DIGITS", "TIER_2_MAX_DIGITS", "TIER_3_MAX_DIGITS", "TIER_4_MAX_DIGITS",
    "TIER_BOUNDARY_DIGITS", "DIALOGUE_SAFE_MAX_LINES", "DialogueTierResult",
    "digit_sample", "compute_tier_reference_widths", "compute_dialogue_tier", "get_tier_palette",
    "WrapResult", "iter_graphemes", "split_wrapped_lines_into_boxes", "wrap_text",
    "UnwrapResult", "needs_inter_segment_space", "strip_carryover_tag_seam", "unwrap_text",
]
