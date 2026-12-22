#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.subtitle_io - Verified UnityPy bundle I/O for Elements.SubtitleData.

Zero Tk, zero ``misora`` imports, lazy UnityPy (through ``core/monobehaviour_io.py`` and
``core/bundle_io.py``). Reuses ``core/monobehaviour_io.py`` verbatim:
- ``load_unity_env_with_fingerprint``
- ``find_unique_monobehaviour``
- ``save_monobehaviour_typetree`` (with ``expected_script=("Elements", "SubtitleData")``,
  strict 4-byte IEEE-754 ``float32`` ``verify_tree_fn``, and ``verify_raw_noop=True``)
"""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Tuple, Union

from .bundle_io import BundleIOError, FileFingerprint, dispose_unity_env
from .monobehaviour_io import (
    MonoBehaviourNotFoundError,
    find_unique_monobehaviour,
    load_unity_env_with_fingerprint,
    save_monobehaviour_typetree,
)
from .subtitle_doc import (
    SUBTITLE_CLASS_NAME,
    SUBTITLE_NAMESPACE,
    SUBTITLE_SCRIPT,
    SubtitleBundleMeta,
    SubtitleDocument,
    f32_bytes,
)

INSPECT_SUBTITLE = "subtitle"
INSPECT_NOT_SUBTITLE = "not_subtitle"
INSPECT_ERROR = "error"


@dataclass
class LoadedSubtitleBundle:
    """Open handle to a movie subtitle bundle (caller owns ``env`` disposal)."""

    doc: SubtitleDocument
    env: Any
    mb_obj: Any
    asset_name: str
    asset_path_id: int
    serialized_file_name: str
    fingerprint: FileFingerprint


@dataclass(frozen=True)
class SubtitleInspection:
    """Non-raising read-only inspection result for inventory scans."""

    path: Path
    status: str
    meta: Optional[SubtitleBundleMeta]
    fingerprint: Optional[FileFingerprint]
    error: str = ""


# -----------------------------------------------------------------------------
# Strict TypeTree parity verifier
# -----------------------------------------------------------------------------
def verify_subtitle_typetree(
    patched: Dict[str, Any],
    reopened: Dict[str, Any],
) -> bool:
    """Verify exact header, row count, UTF-8 text, and 4-byte IEEE-754 float32 parity.

    Passed as ``verify_tree_fn`` into ``core.monobehaviour_io.save_monobehaviour_typetree``.
    Raises ``BundleIOError`` with a concrete diagnostic on any mismatch.
    """
    if not isinstance(patched, Mapping) or not isinstance(reopened, Mapping):
        raise BundleIOError("Subtitle verification failed: TypeTree is not a mapping.")

    patched_keys = set(patched.keys())
    reopened_keys = set(reopened.keys())
    if patched_keys != reopened_keys:
        raise BundleIOError(
            f"Subtitle verification failed: top-level keys mismatch "
            f"(expected {sorted(patched_keys)}, got {sorted(reopened_keys)})."
        )

    for key in patched_keys:
        if key == "recordList":
            continue
        if patched[key] != reopened[key]:
            raise BundleIOError(
                f"Subtitle verification failed: header field '{key}' changed during repack."
            )

    p_rows = patched.get("recordList")
    r_rows = reopened.get("recordList")
    if not isinstance(p_rows, list) or not isinstance(r_rows, list):
        raise BundleIOError("Subtitle verification failed: recordList is not a list.")
    if len(p_rows) != len(r_rows):
        raise BundleIOError(
            f"Subtitle verification failed: recordList length mismatch "
            f"({len(r_rows)} != {len(p_rows)})."
        )

    for idx, (p_row, r_row) in enumerate(zip(p_rows, r_rows)):
        if not isinstance(p_row, Mapping) or not isinstance(r_row, Mapping):
            raise BundleIOError(f"Subtitle verification failed: recordList[{idx}] is not a mapping.")
        p_keys = set(p_row.keys())
        r_keys = set(r_row.keys())
        if p_keys != r_keys:
            raise BundleIOError(
                f"Subtitle verification failed: recordList[{idx}] keys mismatch "
                f"(expected {sorted(p_keys)}, got {sorted(r_keys)})."
            )
        if p_row["text"] != r_row["text"]:
            raise BundleIOError(f"Subtitle verification failed: recordList[{idx}].text mismatch.")
        try:
            p_st = f32_bytes(p_row["startTime"])
            r_st = f32_bytes(r_row["startTime"])
            p_en = f32_bytes(p_row["endTime"])
            r_en = f32_bytes(r_row["endTime"])
        except ValueError as exc:
            raise BundleIOError(
                f"Subtitle verification failed: invalid float32 timestamp at recordList[{idx}]: {exc}"
            ) from exc
        if p_st != r_st:
            raise BundleIOError(
                f"Subtitle verification failed: recordList[{idx}].startTime float32 mismatch "
                f"({r_st.hex()} != {p_st.hex()})."
            )
        if p_en != r_en:
            raise BundleIOError(
                f"Subtitle verification failed: recordList[{idx}].endTime float32 mismatch "
                f"({r_en.hex()} != {p_en.hex()})."
            )
        for extra_k in p_keys - {"startTime", "endTime", "text"}:
            if p_row[extra_k] != r_row[extra_k]:
                raise BundleIOError(
                    f"Subtitle verification failed: recordList[{idx}].{extra_k} mismatch."
                )

    return True


# -----------------------------------------------------------------------------
# Load / Inspect / Save
# -----------------------------------------------------------------------------
def load_bundle_subtitle_with_fingerprint(
    path: Union[str, Path],
) -> Tuple[SubtitleDocument, Any, Any, str, FileFingerprint]:
    """Load an ``Elements.SubtitleData`` bundle into memory with zero-TOCTOU fingerprint.

    Returns ``(SubtitleDocument, env, mb_obj, asset_name, FileFingerprint)``.
    Caller owns ``env`` and must call ``dispose_unity_env(env)`` when finished.
    """
    p = Path(path)
    env, fp = load_unity_env_with_fingerprint(p)
    try:
        mb_obj, m_name, sf_name, pid, tree = find_unique_monobehaviour(
            env,
            namespace=SUBTITLE_NAMESPACE,
            class_name=SUBTITLE_CLASS_NAME,
            bundle_name=p.name,
        )
        try:
            doc = SubtitleDocument.from_typetree(
                tree,
                asset_name=m_name,
                filename=p.name,
                path_id=pid,
                serialized_file=sf_name,
            )
        except ValueError as exc:
            raise BundleIOError(f"Invalid SubtitleData TypeTree in '{p.name}': {exc}") from exc
        doc._source_fingerprint = fp
        return doc, env, mb_obj, doc.asset_name or m_name, fp
    except Exception:
        dispose_unity_env(env)
        raise


def load_bundle_subtitle(
    path: Union[str, Path],
) -> Tuple[SubtitleDocument, Any, Any, str]:
    """Load an ``Elements.SubtitleData`` bundle into memory.

    Returns ``(SubtitleDocument, env, mb_obj, asset_name)``.
    """
    doc, env, mb_obj, asset_name, _fp = load_bundle_subtitle_with_fingerprint(path)
    return doc, env, mb_obj, asset_name


def open_bundle_subtitle(path: Union[str, Path]) -> LoadedSubtitleBundle:
    """Open a movie subtitle bundle and return a structured ``LoadedSubtitleBundle`` handle."""
    doc, env, mb_obj, asset_name, fp = load_bundle_subtitle_with_fingerprint(path)
    return LoadedSubtitleBundle(
        doc=doc,
        env=env,
        mb_obj=mb_obj,
        asset_name=asset_name,
        asset_path_id=doc.meta.path_id,
        serialized_file_name=doc.meta.serialized_file,
        fingerprint=fp,
    )


@contextmanager
def opened_subtitle(path: Union[str, Path]) -> Iterator[LoadedSubtitleBundle]:
    """Context manager that opens a movie subtitle bundle and always disposes ``env``."""
    loaded = open_bundle_subtitle(path)
    try:
        yield loaded
    finally:
        dispose_unity_env(loaded.env)


def inspect_subtitle_bundle(path: Union[str, Path]) -> SubtitleInspection:
    """Non-raising read-only classifier for inventory scans. Always disposes its env."""
    p = Path(path)
    env = None
    try:
        env, fp = load_unity_env_with_fingerprint(p)
        try:
            _mb, m_name, sf_name, pid, tree = find_unique_monobehaviour(
                env,
                namespace=SUBTITLE_NAMESPACE,
                class_name=SUBTITLE_CLASS_NAME,
                bundle_name=p.name,
            )
        except MonoBehaviourNotFoundError as exc:
            return SubtitleInspection(p, INSPECT_NOT_SUBTITLE, None, fp, str(exc))
        doc = SubtitleDocument.from_typetree(
            tree,
            asset_name=m_name,
            filename=p.name,
            path_id=pid,
            serialized_file=sf_name,
        )
        return SubtitleInspection(p, INSPECT_SUBTITLE, doc.meta, fp, "")
    except Exception as exc:
        return SubtitleInspection(p, INSPECT_ERROR, None, None, f"{type(exc).__name__}: {exc}")
    finally:
        if env is not None:
            dispose_unity_env(env)


def save_bundle_subtitle(
    env: Any,
    mb_obj: Any,
    doc: SubtitleDocument,
    out_path: Union[str, Path],
    *,
    backup_dir: Optional[Path] = None,
    expected_source_sha256: Optional[str] = None,
) -> int:
    """Verified atomic repack of a ``SubtitleDocument`` into ``out_path``. Returns written size."""
    if not isinstance(doc, SubtitleDocument):
        raise BundleIOError("save_bundle_subtitle requires a SubtitleDocument.")
    pid = getattr(mb_obj, "path_id", None)
    if pid != doc.meta.path_id:
        raise BundleIOError(
            f"Target MonoBehaviour path_id {pid!r} does not match document path_id {doc.meta.path_id!r}."
        )
    try:
        patched = doc.to_typetree()
    except ValueError as exc:
        raise BundleIOError(f"Cannot serialize SubtitleDocument: {exc}") from exc

    written = save_monobehaviour_typetree(
        env,
        mb_obj,
        patched,
        out_path,
        original_tree=doc._raw_typetree,
        expected_script=SUBTITLE_SCRIPT,
        verify_tree_fn=verify_subtitle_typetree,
        backup_dir=backup_dir,
        expected_source_sha256=expected_source_sha256,
        verify_raw_noop=True,
    )
    doc.mark_saved_baseline(patched)
    return written


__all__ = [
    "INSPECT_ERROR",
    "INSPECT_NOT_SUBTITLE",
    "INSPECT_SUBTITLE",
    "LoadedSubtitleBundle",
    "SubtitleInspection",
    "inspect_subtitle_bundle",
    "load_bundle_subtitle",
    "load_bundle_subtitle_with_fingerprint",
    "open_bundle_subtitle",
    "opened_subtitle",
    "save_bundle_subtitle",
    "verify_subtitle_typetree",
]
