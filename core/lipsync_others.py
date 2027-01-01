#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.lipsync_others - Elements.LipSyncOthersData document model and bundle I/O.

Zero Tk, zero ``misora`` imports, lazy UnityPy. Shared by the Misora desktop editor (future
LIPSYNC-02) and headless CLI automation (future Glossary v4 track).

Scope:
- Translatable categories: ``love``, ``shiori`` (mandatory) and ``gacha`` (mixed; JP rows only).
- All other ``lipsync_<category>_<id>`` categories are lip-sync dummy data and are rejected
  (``DummyLipSyncBundleError``) or classified as ``dummy_category`` by ``inspect_lipsync_bundle``.
- Placeholder rows (``lines`` / ``Lines`` / ``lipsync`` / blank) and disabled rows are never
  exposed as editable boxes; they are preserved verbatim at their original indices.

Round-trip contract: the verbatim original TypeTree is retained and only
``recordList[i]["lines"]`` of edited translatable rows is patched on save. Untouched rows keep
their original string bit-for-bit (literal ``\\n``, raw LF, raw CRLF, or mixed). Edited rows
serialize line breaks in the row's homogeneous native style (CRLF / LF), otherwise literal
``\\n`` (the dominant game convention). The ADV ``DEF-01`` single-space sentinel never applies.
"""
from __future__ import annotations

import copy
import itertools
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .bundle_io import BundleIOError, FileFingerprint, dispose_unity_env
from .monobehaviour_io import (
    MonoBehaviourNotFoundError,
    find_unique_monobehaviour,
    load_unity_env_with_fingerprint,
    save_monobehaviour_typetree,
)
from .story_ast import BoxSnapshot

# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------
LIPSYNC_NAMESPACE = "Elements"
LIPSYNC_CLASS_NAME = "LipSyncOthersData"
LIPSYNC_SCRIPT = (LIPSYNC_NAMESPACE, LIPSYNC_CLASS_NAME)

LIPSYNC_MANDATORY_CATEGORIES = frozenset({"love", "shiori"})
LIPSYNC_MIXED_CATEGORIES = frozenset({"gacha"})
TRANSLATABLE_LIPSYNC_CATEGORIES = LIPSYNC_MANDATORY_CATEGORIES | LIPSYNC_MIXED_CATEGORIES
LIPSYNC_PLACEHOLDER_LITERALS = frozenset({"lines", "lipsync"})

LIPSYNC_MNAME_RE = re.compile(r"^lipsync_([a-z0-9]+)_([0-9]+)$")
LIPSYNC_FILENAME_RE = re.compile(r"^lipsyncothers_lipsync_([a-z0-9]+)_([0-9]+)\.unity3d$", re.IGNORECASE)
JAPANESE_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9f]")

_LITERAL_BS_N = chr(92) + "n"

SKIP_NONE = ""
SKIP_PLACEHOLDER = "placeholder"
SKIP_DISABLED = "disabled"
SKIP_NON_JAPANESE = "non_japanese"
SKIP_DUMMY_CATEGORY = "dummy_category"

INSPECT_TRANSLATABLE = "translatable"
INSPECT_DUMMY_CATEGORY = "dummy_category"
INSPECT_ZERO_ROWS = "zero_translatable_rows"
INSPECT_NOT_LIPSYNC = "not_lipsync"
INSPECT_ERROR = "error"

_next_lipsync_uid = itertools.count(1)


# -----------------------------------------------------------------------------
# Exceptions
# -----------------------------------------------------------------------------
class UnsupportedLipSyncBundleError(BundleIOError):
    """Base class for LipSyncOthers bundles that cannot be opened for editing."""


class DummyLipSyncBundleError(UnsupportedLipSyncBundleError):
    """Raised for lip-sync dummy categories outside love / shiori / gacha."""


class EmptyLipSyncBundleError(UnsupportedLipSyncBundleError):
    """Raised when a translatable-category bundle exposes zero editable rows."""


# -----------------------------------------------------------------------------
# Pure helpers
# -----------------------------------------------------------------------------
def parse_lipsync_identity(m_name: str, filename: str = "") -> Tuple[str, str]:
    """Return ``(category, asset_id)`` from ``m_Name`` (preferred) or the bundle filename."""
    m = LIPSYNC_MNAME_RE.match(str(m_name or ""))
    if m:
        return m.group(1), m.group(2)
    m = LIPSYNC_FILENAME_RE.match(Path(str(filename or "")).name)
    if m:
        return m.group(1).lower(), m.group(2)
    raise UnsupportedLipSyncBundleError(
        f"Cannot determine LipSyncOthers category/id from m_Name={m_name!r} filename={filename!r}."
    )


def is_placeholder_lines(text: str) -> bool:
    """True for blank rows and the lip-sync dummy literals ``lines`` / ``lipsync`` (any case)."""
    stripped = str(text or "").strip()
    return not stripped or stripped.casefold() in LIPSYNC_PLACEHOLDER_LITERALS


def contains_japanese(text: str) -> bool:
    return bool(JAPANESE_CHAR_RE.search(str(text or "")))


def detect_newline_style(raw: str) -> str:
    """Classify a row's line-break convention: ``crlf``, ``lf``, ``literal_bs_n``, ``mixed`` or ``none``."""
    s = str(raw or "")
    has_lit = _LITERAL_BS_N in s
    has_crlf = "\r\n" in s
    rest = s.replace("\r\n", "")
    has_lf = ("\n" in rest) or ("\r" in rest)
    kinds = [k for k, present in (("literal_bs_n", has_lit), ("crlf", has_crlf), ("lf", has_lf)) if present]
    if not kinds:
        return "none"
    if len(kinds) == 1:
        return kinds[0]
    return "mixed"


def lipsync_raw_to_display(raw: str) -> str:
    """Normalize CRLF / CR / literal ``\\n`` to ``\\n`` for display and editing."""
    s = str(raw or "")
    return s.replace("\r\n", "\n").replace("\r", "\n").replace(_LITERAL_BS_N, "\n")


def display_to_lipsync_raw(display_text: str, *, original_raw: str, newline_style: str) -> str:
    """Serialize display text back to the row's native line-break convention.

    Returns ``original_raw`` verbatim when the normalized text is unchanged.
    """
    norm = lipsync_raw_to_display(display_text)
    if norm == lipsync_raw_to_display(original_raw):
        return original_raw
    if newline_style == "crlf":
        return norm.replace("\n", "\r\n")
    if newline_style == "lf":
        return norm
    return norm.replace("\n", _LITERAL_BS_N)


def _is_disabled(value: Any) -> bool:
    if isinstance(value, bool):
        return value is False
    if isinstance(value, int):
        return value == 0
    return False


# -----------------------------------------------------------------------------
# Data model
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class LipSyncFaceCue:
    time: Optional[float]
    skin: str


@dataclass(frozen=True)
class LipSyncBundleMeta:
    category: str
    asset_id: str
    asset_name: str
    filename: str
    path_id: int
    serialized_file: str
    common_param: Any
    params_count: int
    total_record_count: int
    translatable_count: int
    japanese_count: int
    skipped_placeholder_count: int
    disabled_count: int

    @property
    def is_translatable_category(self) -> bool:
        return self.category in TRANSLATABLE_LIPSYNC_CATEGORIES


@dataclass(frozen=True)
class LipSyncInspection:
    path: Path
    status: str
    meta: Optional[LipSyncBundleMeta] = None
    fingerprint: Optional[FileFingerprint] = None
    message: str = ""


@dataclass
class LipSyncRecord:
    """One ``recordList`` row. ``uid`` is runtime-only and never serialized."""

    record_index: int
    voice_id: str
    original_lines: str
    lines: str
    time_spec: str
    is_enable: Any
    faces: Tuple[LipSyncFaceCue, ...]
    is_translatable: bool
    has_japanese: bool
    skip_reason: str
    newline_style: str
    uid: int = field(default_factory=lambda: next(_next_lipsync_uid))

    @property
    def args(self) -> List[str]:
        """Read-only duck-typing shim for generic scanners (e.g. XU003)."""
        return [self.lines]

    @property
    def is_modified(self) -> bool:
        return self.lines != self.original_lines


class LipSyncSeg:
    """Single-segment projection; text/raw always reflect the live record."""

    __slots__ = ("record",)

    def __init__(self, record: LipSyncRecord) -> None:
        self.record = record

    @property
    def text(self) -> str:
        return self.record.lines

    @property
    def raw(self) -> str:
        return self.record.lines


class LipSyncBox:
    """Read/edit projection of one translatable row, duck-typing Misora's ``Box`` contract."""

    kind = "lipsync"
    speaker = ""
    voice_record = None

    def __init__(self, record: LipSyncRecord) -> None:
        self.record = record
        self.segs: List[LipSyncSeg] = [LipSyncSeg(record)]

    @property
    def uid(self) -> int:
        return self.record.uid

    @property
    def record_index(self) -> int:
        return self.record.record_index

    @property
    def voice_cue(self) -> str:
        return self.record.voice_id

    @property
    def text(self) -> str:
        return self.record.lines

    @property
    def raw(self) -> str:
        return self.record.lines

    @property
    def clean_text(self) -> str:
        return lipsync_raw_to_display(self.record.lines)

    @property
    def face_summary(self) -> str:
        parts = []
        for cue in self.record.faces:
            t = "?" if cue.time is None else f"{cue.time:g}s"
            parts.append(f"{cue.skin}@{t}")
        return ", ".join(parts)

    def snapshot(self) -> BoxSnapshot:
        return BoxSnapshot(
            speaker="",
            voice_cue=self.record.voice_id,
            kind=self.kind,
            seg_texts=[self.record.lines],
            raw_breaks=[self.record.lines],
            extra_args=[[]],
        )

    def __deepcopy__(self, memo: Any) -> Any:
        raise TypeError("Direct deepcopy of LipSyncBox is forbidden. Use LipSyncBox.snapshot() instead.")


def _parse_faces(raw_face: Any) -> Tuple[LipSyncFaceCue, ...]:
    if not isinstance(raw_face, (list, tuple)):
        return ()
    cues = []
    for item in raw_face:
        if not isinstance(item, Mapping):
            continue
        t = item.get("Time")
        t_val = float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else None
        cues.append(LipSyncFaceCue(time=t_val, skin=str(item.get("Skin") or "")))
    return tuple(cues)


class LipSyncOthersDocument:
    """Editable document over one ``Elements.LipSyncOthersData`` TypeTree.

    ``all_records`` holds every row (authoritative indices); ``boxes`` exposes only the
    translatable rows. Structural, speaker, metadata and raw-command edits are unsupported.
    """

    doc_kind = "lipsync_others"
    supports_structural_edits = False
    supports_speaker_edit = False
    supports_raw_commands_edit = False
    break_char = "\n"

    def __init__(
        self,
        raw_typetree: Dict[str, Any],
        meta: LipSyncBundleMeta,
        all_records: List[LipSyncRecord],
        *,
        require_japanese: bool,
    ) -> None:
        self._raw_typetree: Dict[str, Any] = raw_typetree
        self.meta = meta
        self.all_records: List[LipSyncRecord] = all_records
        self.require_japanese = bool(require_japanese)
        self.boxes: List[LipSyncBox] = [LipSyncBox(r) for r in all_records if r.is_translatable]
        self._source_fingerprint: Optional[FileFingerprint] = None

    # -- construction ---------------------------------------------------------
    @classmethod
    def from_typetree(
        cls,
        tree: Mapping[str, Any],
        *,
        asset_name: str = "",
        filename: str = "",
        path_id: int = 0,
        serialized_file: str = "",
        require_japanese: bool = False,
        enforce_category: bool = True,
    ) -> "LipSyncOthersDocument":
        if not isinstance(tree, Mapping):
            raise UnsupportedLipSyncBundleError("LipSyncOthersData TypeTree must be a mapping.")
        raw = copy.deepcopy(dict(tree))
        name = asset_name or str(raw.get("m_Name") or "")
        category, asset_id = parse_lipsync_identity(name, filename)
        translatable_category = category in TRANSLATABLE_LIPSYNC_CATEGORIES
        if enforce_category and not translatable_category:
            raise DummyLipSyncBundleError(
                f"LipSyncOthers category '{category}' ({name or filename}) is lip-sync dummy data."
            )

        record_list = raw.get("recordList")
        if not isinstance(record_list, list):
            raise UnsupportedLipSyncBundleError(f"'{name}' recordList is missing or not a list.")

        records: List[LipSyncRecord] = []
        jp_count = placeholder_count = disabled_count = 0
        for idx, item in enumerate(record_list):
            if not isinstance(item, Mapping) or not isinstance(item.get("lines"), str):
                raise UnsupportedLipSyncBundleError(f"'{name}' recordList[{idx}] has no string 'lines'.")
            lines = item["lines"]
            has_jp = contains_japanese(lines)
            placeholder = is_placeholder_lines(lines)
            disabled = _is_disabled(item.get("is_enable"))
            jp_count += int(has_jp)
            placeholder_count += int(placeholder)
            disabled_count += int(disabled)

            if not translatable_category:
                reason = SKIP_DUMMY_CATEGORY
            elif placeholder:
                reason = SKIP_PLACEHOLDER
            elif disabled:
                reason = SKIP_DISABLED
            elif require_japanese and not has_jp:
                reason = SKIP_NON_JAPANESE
            else:
                reason = SKIP_NONE

            raw_time = item.get("time")
            records.append(LipSyncRecord(
                record_index=idx,
                voice_id="" if item.get("voice_id") is None else str(item.get("voice_id")),
                original_lines=lines,
                lines=lines,
                time_spec="" if raw_time is None else str(raw_time),
                is_enable=item.get("is_enable"),
                faces=_parse_faces(item.get("face")),
                is_translatable=(reason == SKIP_NONE),
                has_japanese=has_jp,
                skip_reason=reason,
                newline_style=detect_newline_style(lines),
            ))

        params = raw.get("Params")
        meta = LipSyncBundleMeta(
            category=category,
            asset_id=asset_id,
            asset_name=name,
            filename=Path(str(filename or "")).name,
            path_id=int(path_id),
            serialized_file=str(serialized_file or ""),
            common_param=raw.get("CommonParam"),
            params_count=len(params) if isinstance(params, list) else 0,
            total_record_count=len(records),
            translatable_count=sum(1 for r in records if r.is_translatable),
            japanese_count=jp_count,
            skipped_placeholder_count=placeholder_count,
            disabled_count=disabled_count,
        )
        return cls(raw, meta, records, require_japanese=require_japanese)

    # -- Box-document compatibility surface -------------------------------------
    @property
    def records(self) -> Tuple[()]:
        """ADV record list compatibility shim: always empty (no ADV commands exist)."""
        return ()

    @property
    def removed_records(self) -> frozenset:
        return frozenset()

    def has_metadata(self) -> bool:
        return False

    def get_metadata(self) -> Dict[str, str]:
        return {"title": "", "subtitle": "", "summary": ""}

    def actors(self) -> List[str]:
        return []

    @property
    def is_modified(self) -> bool:
        return any(r.is_modified for r in self.all_records)

    # -- editing --------------------------------------------------------------
    def inject_box(
        self,
        box_index: int,
        new_speaker: Optional[str],
        new_text: str,
        fill: str = "",
        seg_texts: Optional[Sequence[str]] = None,
    ) -> None:
        """Replace one translatable row's text. ``new_speaker`` and ``fill`` are ignored.

        Rejects blank or placeholder-literal text (which would hide the row on reopen).
        """
        if not (0 <= box_index < len(self.boxes)):
            raise IndexError(f"Box index {box_index} out of range (0-{len(self.boxes) - 1})")
        if seg_texts is not None:
            if len(seg_texts) != 1:
                raise ValueError(f"seg_texts length ({len(seg_texts)}) must be 1 for LipSyncOthers boxes")
            text = seg_texts[0]
        else:
            text = new_text
        if not isinstance(text, str):
            raise TypeError("LipSyncOthers box text must be a string.")
        if is_placeholder_lines(text):
            raise ValueError("LipSyncOthers box text must not be blank or a placeholder literal.")
        rec = self.boxes[box_index].record
        rec.lines = display_to_lipsync_raw(
            text, original_raw=rec.original_lines, newline_style=rec.newline_style
        )

    def replace_box(self, box_index: int, snapshot: Union[BoxSnapshot, Mapping[str, Any]]) -> LipSyncBox:
        """Replace row text from a BoxSnapshot (or dict), preserving uid and record_index."""
        if isinstance(snapshot, Mapping):
            texts = snapshot.get("seg_texts") or [snapshot.get("clean_text", "")]
        else:
            texts = list(getattr(snapshot, "seg_texts", None) or [""])
        self.inject_box(box_index, None, "".join(str(t) for t in texts))
        return self.boxes[box_index]

    def snapshot_state(self) -> Tuple[Tuple[int, str], ...]:
        return tuple((r.uid, r.lines) for r in self.all_records)

    def restore_state(self, state: Sequence[Tuple[int, str]]) -> None:
        state = tuple(state)
        if len({uid for uid, _ in state}) != len(state):
            raise ValueError("Duplicate LipSyncOthers row UID.")
        if len(state) != len(self.all_records) or any(
            uid != rec.uid for (uid, _), rec in zip(state, self.all_records)
        ):
            raise ValueError("LipSyncOthers state snapshot does not belong to this document.")
        for (_uid, lines), rec in zip(state, self.all_records):
            rec.lines = lines

    # -- serialization --------------------------------------------------------
    def to_typetree(self) -> Dict[str, Any]:
        """Return a deep copy of the original TypeTree with only edited rows' ``lines`` patched."""
        tree = copy.deepcopy(self._raw_typetree)
        record_list = tree["recordList"]
        for rec in self.all_records:
            if rec.is_modified:
                if not rec.is_translatable:
                    raise BundleIOError(f"Non-translatable recordList[{rec.record_index}] was modified.")
                record_list[rec.record_index]["lines"] = rec.lines
        return tree

    def mark_saved_baseline(self, saved_tree: Mapping[str, Any]) -> None:
        """Adopt a verified saved TypeTree as the new baseline (post-save)."""
        self._raw_typetree = copy.deepcopy(dict(saved_tree))
        for rec in self.all_records:
            rec.original_lines = rec.lines

    def to_checkpoint_text(self) -> str:
        """Deterministic content fingerprint text for dirty-state checkpoints."""
        return json.dumps(
            [[r.record_index, r.voice_id, r.lines] for r in self.all_records],
            ensure_ascii=False,
            separators=(",", ":"),
        )

    def render_raw_view_lines(self, active_box_idx: Optional[int] = None) -> Tuple[List[str], Optional[int]]:
        """Read-only inspector lines and the 1-based line number of the active row (if any)."""
        active_index: Optional[int] = None
        if active_box_idx is not None and 0 <= active_box_idx < len(self.boxes):
            active_index = self.boxes[active_box_idx].record_index
        params = self._raw_typetree.get("Params")
        lines = [
            f"    m_Name       {self.meta.asset_name!r}",
            f"    category     {self.meta.category}  asset_id={self.meta.asset_id}",
            f"    CommonParam  {self._raw_typetree.get('CommonParam')!r}",
            f"    Params       {params!r}",
            f"    recordList   {len(self.all_records)} row(s), {len(self.boxes)} editable",
        ]
        active_line: Optional[int] = None
        for rec in self.all_records:
            is_active = rec.record_index == active_index
            marker = " >> " if is_active else "    "
            faces = ", ".join(
                f"{c.skin}@{'?' if c.time is None else format(c.time, 'g')}s" for c in rec.faces
            )
            row = (
                f"{marker}[{rec.record_index:03d}] voice_id={rec.voice_id} is_enable={rec.is_enable!r} "
                f"face=[{faces}] time={rec.time_spec!r} lines={rec.lines!r}"
            )
            if rec.skip_reason:
                row += f"  [SKIPPED: {rec.skip_reason}]"
            lines.append(row)
            if is_active and active_line is None:
                active_line = len(lines)
        return lines, active_line


# -----------------------------------------------------------------------------
# Bundle I/O
# -----------------------------------------------------------------------------
def load_bundle_lipsync_with_fingerprint(
    path: Union[str, Path],
    *,
    require_japanese: bool = False,
    allow_empty: bool = False,
) -> Tuple[LipSyncOthersDocument, Any, Any, str, FileFingerprint]:
    """Open a ``lipsyncothers_*`` bundle for editing.

    ``require_japanese=True`` exposes only Japanese-bearing rows (CLI extraction);
    ``False`` (default) also exposes already-translated rows (desktop reopen).

    Returns ``(doc, env, mb_obj, asset_name, fingerprint)``; caller owns ``env``.
    """
    p = Path(path)
    env, fp = load_unity_env_with_fingerprint(p)
    try:
        mb_obj, m_name, sf_name, pid, tree = find_unique_monobehaviour(
            env, namespace=LIPSYNC_NAMESPACE, class_name=LIPSYNC_CLASS_NAME, bundle_name=p.name
        )
        doc = LipSyncOthersDocument.from_typetree(
            tree,
            asset_name=m_name,
            filename=p.name,
            path_id=pid,
            serialized_file=sf_name,
            require_japanese=require_japanese,
        )
        if not doc.boxes and not allow_empty:
            raise EmptyLipSyncBundleError(
                f"'{p.name}' ({doc.meta.category}) has no editable dialogue rows "
                f"({doc.meta.total_record_count} row(s), {doc.meta.skipped_placeholder_count} placeholder(s))."
            )
        doc._source_fingerprint = fp
        return doc, env, mb_obj, m_name, fp
    except Exception:
        dispose_unity_env(env)
        raise


def load_bundle_lipsync(
    path: Union[str, Path],
    *,
    require_japanese: bool = False,
    allow_empty: bool = False,
) -> Tuple[LipSyncOthersDocument, Any, Any, str]:
    doc, env, mb_obj, name, _fp = load_bundle_lipsync_with_fingerprint(
        path, require_japanese=require_japanese, allow_empty=allow_empty
    )
    return doc, env, mb_obj, name


def inspect_lipsync_bundle(path: Union[str, Path], *, require_japanese: bool = True) -> LipSyncInspection:
    """Non-raising read-only classifier for inventory scans. Always disposes its env."""
    from .story_resilience import validate_unity_bundle_preflight

    p = Path(path)
    ok, reason = validate_unity_bundle_preflight(p)
    if not ok:
        return LipSyncInspection(p, INSPECT_ERROR, None, None, reason)
    env = None
    try:
        env, fp = load_unity_env_with_fingerprint(p)
        try:
            _mb, m_name, sf_name, pid, tree = find_unique_monobehaviour(
                env, namespace=LIPSYNC_NAMESPACE, class_name=LIPSYNC_CLASS_NAME, bundle_name=p.name
            )
        except MonoBehaviourNotFoundError as exc:
            return LipSyncInspection(p, INSPECT_NOT_LIPSYNC, None, fp, str(exc))
        doc = LipSyncOthersDocument.from_typetree(
            tree,
            asset_name=m_name,
            filename=p.name,
            path_id=pid,
            serialized_file=sf_name,
            require_japanese=require_japanese,
            enforce_category=False,
        )
        if not doc.meta.is_translatable_category:
            status = INSPECT_DUMMY_CATEGORY
        elif not doc.boxes:
            status = INSPECT_ZERO_ROWS
        else:
            status = INSPECT_TRANSLATABLE
        return LipSyncInspection(p, status, doc.meta, fp, "")
    except Exception as exc:
        return LipSyncInspection(p, INSPECT_ERROR, None, None, f"{type(exc).__name__}: {exc}")
    finally:
        if env is not None:
            dispose_unity_env(env)


def save_bundle_lipsync(
    env: Any,
    mb_obj: Any,
    doc: LipSyncOthersDocument,
    out_path: Union[str, Path],
    *,
    backup_dir: Optional[Path] = None,
    expected_source_sha256: Optional[str] = None,
) -> int:
    """Verified atomic repack of an edited LipSyncOthersDocument. Returns written size."""
    if not isinstance(doc, LipSyncOthersDocument):
        raise BundleIOError("save_bundle_lipsync requires a LipSyncOthersDocument.")
    pid = getattr(mb_obj, "path_id", None)
    if pid != doc.meta.path_id:
        raise BundleIOError(
            f"Target MonoBehaviour path_id {pid!r} does not match document path_id {doc.meta.path_id!r}."
        )
    patched = doc.to_typetree()
    written = save_monobehaviour_typetree(
        env,
        mb_obj,
        patched,
        out_path,
        original_tree=doc._raw_typetree,
        expected_script=LIPSYNC_SCRIPT,
        backup_dir=backup_dir,
        expected_source_sha256=expected_source_sha256,
        verify_raw_noop=True,
    )
    doc.mark_saved_baseline(patched)
    return written


__all__ = [
    "DummyLipSyncBundleError",
    "EmptyLipSyncBundleError",
    "INSPECT_DUMMY_CATEGORY",
    "INSPECT_ERROR",
    "INSPECT_NOT_LIPSYNC",
    "INSPECT_TRANSLATABLE",
    "INSPECT_ZERO_ROWS",
    "LIPSYNC_CLASS_NAME",
    "LIPSYNC_NAMESPACE",
    "LIPSYNC_PLACEHOLDER_LITERALS",
    "LipSyncBox",
    "LipSyncBundleMeta",
    "LipSyncFaceCue",
    "LipSyncInspection",
    "LipSyncOthersDocument",
    "LipSyncRecord",
    "LipSyncSeg",
    "TRANSLATABLE_LIPSYNC_CATEGORIES",
    "UnsupportedLipSyncBundleError",
    "contains_japanese",
    "detect_newline_style",
    "display_to_lipsync_raw",
    "inspect_lipsync_bundle",
    "is_placeholder_lines",
    "lipsync_raw_to_display",
    "load_bundle_lipsync",
    "load_bundle_lipsync_with_fingerprint",
    "parse_lipsync_identity",
    "save_bundle_lipsync",
]
