#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reparse-safe bundle discovery, strict TextAsset inspection, and extraction for STORY-BATCH-01.

Zero Tk imports. Uses lazy UnityPy through unmodified `core/bundle_io.py` (`get_unitypy`,
`extract_raw_story_bytes`, `dispose_unity_env`).
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat
from typing import Any, Dict, List, Optional, Tuple, Union

import core.bundle_io as bundle_io
from core.continuation_box import is_continuation_record
from core.glossary_plugin.session import compute_text_sha256
from core.script_codec import serialize as serialize_csif
from core.story_ast import StoryDocument
from core.story_glossary import (
    _normalize_csif_header_for_box,
    compute_raw_segments_sha256,
    compute_segment_signature,
)

from .models import (
    EXTRACT_SCHEMA_VERSION,
    ExtractedBox,
    StoryBatchError,
    StoryBatchIOError,
    StoryBatchValidationError,
    StoryExtract,
    assert_no_reparse_in_path,
    assert_non_overlapping_paths,
    ensure_safe_directory,
    is_reparse_or_symlink,
    make_bundle_slug,
    normalize_cli_absolute_path,
    validate_safe_relative_path,
    write_json_atomic,
    write_text_atomic,
)

METADATA_CMD_IDS: Tuple[int, ...] = (0, 32, 1)
METADATA_FIELD_TO_CMD_ID: Dict[str, int] = {"title": 0, "subtitle": 32, "summary": 1}


@dataclass(frozen=True)
class LoadedBundleStory:
    """In-memory handle to a strictly validated story TextAsset inside a loaded UnityPy env."""

    doc: StoryDocument
    env: Any
    text_asset_obj: Any
    asset_name: str
    asset_path_id: str
    raw_script_bytes: bytes
    raw_script_sha256: str
    fingerprint: bundle_io.FileFingerprint


def _read_bundle_bytes_with_fingerprint(path: Path) -> Tuple[bytes, bundle_io.FileFingerprint]:
    """Single-FD zero-TOCTOU read of a non-reparse regular bundle file."""
    target = assert_no_reparse_in_path(path, must_exist=True)
    open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow:
        open_flags |= nofollow

    for _attempt in range(2):
        try:
            fd = os.open(str(target), open_flags)
        except OSError as exc:
            raise StoryBatchIOError(f"Failed to open bundle '{target}': {exc}") from exc
        try:
            with os.fdopen(fd, "rb", closefd=True) as fh:
                st_before = os.fstat(fh.fileno())
                if not stat.S_ISREG(st_before.st_mode):
                    raise StoryBatchValidationError(f"Bundle path '{target}' is not a regular file.")
                buf = fh.read()
                st_after = os.fstat(fh.fileno())
        except StoryBatchError:
            raise
        except OSError as exc:
            raise StoryBatchIOError(f"Failed to read bundle '{target}': {exc}") from exc

        if (
            (st_before.st_size, st_before.st_mtime_ns) == (st_after.st_size, st_after.st_mtime_ns)
            and len(buf) == st_after.st_size
        ):
            fp = bundle_io.FileFingerprint(
                size=len(buf),
                mtime_ns=st_after.st_mtime_ns,
                sha256=hashlib.sha256(buf).hexdigest(),
            )
            return buf, fp

    raise StoryBatchIOError(f"Bundle '{target.name}' was modified concurrently while reading.")


def _format_text_asset_inventory(items: List[Tuple[Optional[str], str, bool, Any]]) -> str:
    formatted = []
    for name, pid_str, readable, _obj in items:
        label = repr(name) if readable else "<unreadable>"
        formatted.append(f"({label}, path_id={pid_str})")
    return ", ".join(formatted)


def open_bundle_story(
    path: Union[str, Path],
    *,
    asset_name: Optional[str] = None,
    verify_roundtrip: bool = True,
) -> LoadedBundleStory:
    """Open a `.unity3d` bundle via lazy UnityPy and strictly validate its `TextAsset` inventory.

    Caller MUST call `core.bundle_io.dispose_unity_env(loaded.env)` in a `finally:` block.

    Guarantees:
    - Zero edits to `core/bundle_io.py`; routes UnityPy loading through `bundle_io.get_unitypy()`.
    - Counts ALL `TextAsset` objects in `env.objects`, including unreadable ones.
    - Requires unique non-bool integral `path_id` across all `TextAsset` objects; serializes as
      canonical signed decimal string.
    - When `asset_name is None`: accepts ONLY a single readable parseable `TextAsset`.
    - When `asset_name` is given: requires an exact unique readable `m_Name == asset_name` match
      (rejecting duplicate `m_Name`s and unreadable `TextAsset`s).
    - Verifies `extract_raw_story_bytes(selected) == doc.to_binary()` when `verify_roundtrip=True`.
    """
    bundle_path = normalize_cli_absolute_path(path, allow_relative=True, must_exist=True, field_name="bundle_path")
    raw_bundle_bytes, fp = _read_bundle_bytes_with_fingerprint(bundle_path)

    try:
        env = bundle_io.get_unitypy().load(raw_bundle_bytes)
    except bundle_io.BundleIOError as exc:
        raise StoryBatchIOError(str(exc)) from exc
    except Exception as exc:
        raise StoryBatchIOError(f"Failed to open Unity3D bundle '{bundle_path.name}': {exc}") from exc

    try:
        text_assets: List[Tuple[Optional[str], str, bool, Any]] = []
        seen_path_ids: set[int] = set()

        for obj in env.objects:
            obj_type = getattr(obj, "type", None)
            if getattr(obj_type, "name", None) != "TextAsset":
                continue

            raw_pid = getattr(obj, "path_id", None)
            if isinstance(raw_pid, bool) or not isinstance(raw_pid, int):
                raise StoryBatchValidationError(
                    f"Bundle '{bundle_path.name}' contains a TextAsset with non-integral path_id {raw_pid!r}."
                )
            if raw_pid in seen_path_ids:
                raise StoryBatchValidationError(
                    f"Bundle '{bundle_path.name}' contains duplicate TextAsset path_id {raw_pid}."
                )
            seen_path_ids.add(raw_pid)
            pid_str = str(raw_pid)

            try:
                data = obj.read()
                nm = getattr(data, "m_Name", "")
                nm_str = "" if nm is None else str(nm)
                text_assets.append((nm_str, pid_str, True, obj))
            except Exception:
                text_assets.append((None, pid_str, False, obj))

        if not text_assets:
            raise StoryBatchValidationError(f"No TextAsset found inside bundle '{bundle_path.name}'.")

        unreadable = [item for item in text_assets if not item[2]]
        if unreadable:
            inv = _format_text_asset_inventory(text_assets)
            raise StoryBatchValidationError(
                f"Bundle '{bundle_path.name}' contains {len(unreadable)} unreadable TextAsset(s); "
                f"inventory: [{inv}]."
            )

        if asset_name is None:
            if len(text_assets) != 1:
                inv = _format_text_asset_inventory(text_assets)
                raise StoryBatchValidationError(
                    f"Bundle '{bundle_path.name}' contains {len(text_assets)} TextAssets; "
                    f"refusing ambiguous selection (pass --asset-name NAME). Inventory: [{inv}]."
                )
            sel_name, sel_pid_str, _ok, sel_obj = text_assets[0]
        else:
            matches = [item for item in text_assets if item[0] == asset_name]
            if len(matches) != 1:
                inv = _format_text_asset_inventory(text_assets)
                if not matches:
                    raise StoryBatchValidationError(
                        f"Bundle '{bundle_path.name}' has no TextAsset matching --asset-name {asset_name!r}. "
                        f"Inventory: [{inv}]."
                    )
                raise StoryBatchValidationError(
                    f"Bundle '{bundle_path.name}' has {len(matches)} duplicate TextAssets matching "
                    f"--asset-name {asset_name!r}. Inventory: [{inv}]."
                )
            sel_name, sel_pid_str, _ok, sel_obj = matches[0]

        try:
            raw_script_bytes = bundle_io.extract_raw_story_bytes(sel_obj)
        except bundle_io.BundleIOError as exc:
            raise StoryBatchValidationError(
                f"Failed to extract script bytes from TextAsset {sel_name!r} (path_id={sel_pid_str}): {exc}"
            ) from exc

        try:
            doc = StoryDocument.from_binary(raw_script_bytes)
        except ValueError as exc:
            raise StoryBatchValidationError(
                f"Corrupted or non-story binary data in TextAsset {sel_name!r} (path_id={sel_pid_str}): {exc}"
            ) from exc

        if verify_roundtrip:
            rt_bytes = doc.to_binary()
            if rt_bytes != raw_script_bytes:
                raise StoryBatchValidationError(
                    f"Source bundle '{bundle_path.name}' TextAsset {sel_name!r} failed binary round-trip "
                    f"verification ({len(rt_bytes)} != {len(raw_script_bytes)} bytes)."
                )

        doc._source_fingerprint = fp
        return LoadedBundleStory(
            doc=doc,
            env=env,
            text_asset_obj=sel_obj,
            asset_name=sel_name or "",
            asset_path_id=sel_pid_str,
            raw_script_bytes=raw_script_bytes,
            raw_script_sha256=hashlib.sha256(raw_script_bytes).hexdigest(),
            fingerprint=fp,
        )
    except Exception:
        bundle_io.dispose_unity_env(env)
        raise


def inspect_metadata_records(
    doc: StoryDocument,
    *,
    require_unique: bool = True,
) -> Dict[str, str]:
    """Validate active Box 0 metadata record uniqueness (`cmd_id` 0/32/1) and return `doc.get_metadata()`."""
    if require_unique:
        removed = set(getattr(doc, "removed_records", set()) or ())
        counts: Dict[int, int] = {0: 0, 1: 0, 32: 0}
        for rec in getattr(doc, "records", ()) or ():
            if getattr(rec, "uid", None) in removed:
                continue
            cid = getattr(rec, "cmd_id", None)
            if cid in counts:
                counts[cid] += 1
        dups = {cid: cnt for cid, cnt in counts.items() if cnt > 1}
        if dups:
            raise StoryBatchValidationError(
                f"Ambiguous duplicate active Box 0 metadata record(s) detected: {dups}. "
                "Pass --no-metadata to exclude Box 0 metadata."
            )
    return doc.get_metadata()


def discover_unity3d_bundles(
    input_path: Union[str, Path],
) -> Tuple[Path, bool, Tuple[Tuple[str, Path], ...]]:
    """Discover a single `.unity3d` file or recursively walk a directory without following symlinks.

    Returns `(root_path, is_single_file, ((relative_posix_path, abs_path), ...))` sorted by `relative_posix_path`.
    """
    target = normalize_cli_absolute_path(input_path, allow_relative=True, must_exist=True, field_name="input_path")
    try:
        st = os.lstat(target)
    except OSError as exc:
        raise StoryBatchIOError(f"Cannot inspect input path '{target}': {exc}") from exc
    if is_reparse_or_symlink(st):
        raise StoryBatchValidationError(f"Symlink or reparse point rejected at '{target}'.")

    if stat.S_ISREG(st.st_mode):
        rel = validate_safe_relative_path(target.name, field_name="relative_path")
        return target, True, ((rel, target),)

    if not stat.S_ISDIR(st.st_mode):
        raise StoryBatchValidationError(f"Input path '{target}' is neither a regular file nor a directory.")

    found: List[Tuple[str, Path]] = []

    def _walk(cur_dir: Path, rel_prefix: str) -> None:
        try:
            entries = sorted(os.scandir(cur_dir), key=lambda e: e.name)
        except OSError as exc:
            raise StoryBatchIOError(f"Failed to scan directory '{cur_dir}': {exc}") from exc

        for entry in entries:
            entry_path = cur_dir / entry.name
            try:
                est = os.lstat(entry_path)
            except OSError as exc:
                raise StoryBatchIOError(f"Cannot inspect '{entry_path}': {exc}") from exc
            if is_reparse_or_symlink(est):
                raise StoryBatchValidationError(
                    f"Symlink or reparse point rejected during bundle discovery: '{entry_path}'"
                )
            rel_here = f"{rel_prefix}/{entry.name}" if rel_prefix else entry.name
            if stat.S_ISDIR(est.st_mode):
                _walk(entry_path, rel_here)
            elif stat.S_ISREG(est.st_mode) and entry.name.lower().endswith(".unity3d"):
                clean_rel = validate_safe_relative_path(rel_here, field_name="relative_path")
                found.append((clean_rel, entry_path))

    _walk(target, "")
    if not found:
        raise StoryBatchValidationError(f"No .unity3d bundle files found under '{target}'.")

    found.sort(key=lambda pair: pair[0])
    return target, False, tuple(found)


def build_story_extract(
    loaded: LoadedBundleStory,
    *,
    relative_path: str,
) -> StoryExtract:
    """Build a durable `StoryExtract` (zero Record.uid) from an open `LoadedBundleStory`."""
    doc = loaded.doc
    meta = inspect_metadata_records(doc, require_unique=False)
    boxes: List[ExtractedBox] = []
    multiseg_count = 0

    for idx, box in enumerate(doc.boxes):
        norm_hdr, _is_narr = _normalize_csif_header_for_box(box)
        seg_sig = compute_segment_signature(box)
        is_multi = seg_sig[0] > 1
        if is_multi:
            multiseg_count += 1
        segs = getattr(box, "segs", ()) or ()
        is_cont = any(is_continuation_record(s.record) for s in segs if getattr(s, "record", None) is not None)
        boxes.append(
            ExtractedBox(
                sparse_address=idx + 1,
                box_index=idx,
                kind=box.kind,
                speaker=box.speaker,
                normalized_header=norm_hdr,
                clean_text=box.clean_text,
                source_sha256=compute_text_sha256(box.clean_text),
                segment_signature=seg_sig,
                raw_segments_sha256=compute_raw_segments_sha256(box),
                voice_cue=getattr(box, "voice_cue", "") or "",
                is_continuation=is_cont,
                is_multisegment=is_multi,
            )
        )

    removed = set(getattr(doc, "removed_records", set()) or ())
    active_record_count = sum(1 for r in doc.records if getattr(r, "uid", None) not in removed)

    return StoryExtract(
        schema_version=EXTRACT_SCHEMA_VERSION,
        bundle_id=make_bundle_slug(relative_path),
        relative_path=relative_path,
        source_bundle_sha256=loaded.fingerprint.sha256,
        source_bundle_size=loaded.fingerprint.size,
        asset_name=loaded.asset_name,
        asset_path_id=loaded.asset_path_id,
        raw_script_sha256=loaded.raw_script_sha256,
        record_count=active_record_count,
        box_count=len(boxes),
        multisegment_count=multiseg_count,
        metadata=meta,
        boxes=tuple(boxes),
    )


def extract_bundles(
    input_path: Union[str, Path],
    *,
    out_dir: Optional[Union[str, Path]] = None,
    asset_name: Optional[str] = None,
    emit_jp_csif: bool = False,
    emit_v2: bool = False,
    overwrite: bool = False,
) -> Tuple[StoryExtract, ...]:
    """Extract structured durable metadata and boxes from one or more `.unity3d` bundles."""
    root_path, _is_single, discovered = discover_unity3d_bundles(input_path)
    out_path: Optional[Path] = None
    if out_dir is not None:
        out_path = normalize_cli_absolute_path(out_dir, allow_relative=True, must_exist=False, field_name="out_dir")
        assert_non_overlapping_paths(root_path, out_path, label_a="input", label_b="out_dir")
        ensure_safe_directory(out_path)

    extracts: List[StoryExtract] = []
    for rel_path, bundle_path in discovered:
        loaded = open_bundle_story(bundle_path, asset_name=asset_name, verify_roundtrip=True)
        try:
            ext = build_story_extract(loaded, relative_path=rel_path)
            extracts.append(ext)
            if out_path is not None:
                slug = ext.bundle_id
                write_json_atomic(out_path / f"{slug}.extract.json", ext.to_dict(), overwrite=overwrite)
                if emit_jp_csif:
                    csif_text = serialize_csif(
                        loaded.doc,
                        scope="all",
                        include_metadata="auto",
                        explicit_sparse=True,
                    )
                    write_text_atomic(out_path / f"{slug}.jp.csif.txt", csif_text, overwrite=overwrite)
                if emit_v2:
                    write_text_atomic(
                        out_path / f"{slug}.v2.txt",
                        loaded.doc.to_v2_text() + "\n",
                        overwrite=overwrite,
                    )
        finally:
            bundle_io.dispose_unity_env(loaded.env)

    return tuple(extracts)
