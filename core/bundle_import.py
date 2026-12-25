#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lossless Unity3D bundle extraction for cross-bundle script/subtitle import.

Zero tkinter and zero misora imports; UnityPy loads lazily inside bundle loaders (Rule 22).
Always disposes temporary UnityPy environments on every exit path.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional, Tuple, Union

from core.bundle_io import (
    BundleIOError,
    NoTextAssetBundleError,
    dispose_unity_env,
    load_bundle_story,
)
from core.lipsync_others import load_bundle_lipsync_with_fingerprint
from core.monobehaviour_io import MonoBehaviourNotFoundError
from core.script_codec import DialogueBlock, MetadataBlock, ParseResult
from core.story_ast import PLAYER_PLACEHOLDER_RE, game_to_xuat
from core.subtitle_io import opened_subtitle

BUNDLE_KIND_LABELS = {
    "story": "ADV Story",
    "lipsync_others": "LipSyncOthers",
    "movie_subtitle": "Movie Subtitle",
}


@dataclass(frozen=True)
class BundleImportPayload:
    source_path: Path
    bundle_kind: str  # "story" | "lipsync_others" | "movie_subtitle"
    asset_name: str
    box_count: int
    has_metadata: bool
    parse_result: Optional[ParseResult] = None
    subtitle_cues: Tuple[Tuple[float, float, str], ...] = ()


def bundle_kind_label(kind: str) -> str:
    return BUNDLE_KIND_LABELS.get(kind, kind)


def build_parse_result_from_document(
    doc: Any,
    *,
    format_name: str = "unity3d",
) -> ParseResult:
    """Losslessly project a StoryDocument or LipSyncOthersDocument into a ParseResult.

    Bypasses CSIF text round-tripping so speakers starting with '#'/'!' and body lines
    with leading horizontal whitespace before '@@' cannot split boxes or fail parsing.
    """
    meta = MetadataBlock()
    if callable(getattr(doc, "has_metadata", None)) and doc.has_metadata():
        raw_meta = doc.get_metadata() or {}
        if raw_meta.get("title"):
            meta.title = str(raw_meta["title"])
        if raw_meta.get("subtitle"):
            meta.subtitle = str(raw_meta["subtitle"])
        if raw_meta.get("summary"):
            meta.summary = str(raw_meta["summary"])

    blocks: List[DialogueBlock] = []
    supports_speaker = bool(getattr(doc, "supports_speaker_edit", True))
    for box in getattr(doc, "boxes", ()):
        if supports_speaker:
            raw_sp = str(getattr(box, "speaker", "") or "")
            is_narr = getattr(box, "kind", "") == "tag" or not raw_sp.strip()
            sp = "" if is_narr else PLAYER_PLACEHOLDER_RE.sub("{playername}", raw_sp)
            raw_hdr = "@@_" if is_narr else f"@@{sp}"
            segs = getattr(box, "segs", ()) or ()
            seg_texts = tuple(game_to_xuat(s.text) for s in segs) if len(segs) > 1 else None
        else:
            is_narr = True
            sp = ""
            raw_hdr = ""
            seg_texts = None

        blocks.append(
            DialogueBlock(
                speaker=sp,
                text=str(getattr(box, "clean_text", "")),
                is_narration=is_narr,
                index=None,
                raw_header=raw_hdr,
                seg_texts=seg_texts,
            )
        )

    return ParseResult(
        blocks=blocks,
        metadata=meta,
        is_sparse=False,
        format=format_name,
        warnings=[],
    )


def extract_bundle_import_payload(bundle_path: Union[str, Path]) -> BundleImportPayload:
    """Read a .unity3d/.asset bundle into an immutable import payload and dispose its env."""
    p = Path(bundle_path)
    if not p.is_file():
        raise BundleIOError(f"Bundle file not found: '{p}'")
    try:
        if p.stat().st_size == 0:
            raise BundleIOError(f"Bundle file is empty (0 bytes): '{p.name}'")
    except OSError as exc:
        raise BundleIOError(f"Cannot inspect bundle '{p}': {exc}") from exc

    try:
        doc, env, _obj, asset_name = load_bundle_story(p)
        try:
            parse_result = build_parse_result_from_document(doc, format_name="unity3d")
            return BundleImportPayload(
                source_path=p,
                bundle_kind="story",
                asset_name=str(asset_name or ""),
                box_count=len(parse_result.blocks),
                has_metadata=not parse_result.metadata.is_empty(),
                parse_result=parse_result,
            )
        finally:
            dispose_unity_env(env)
    except NoTextAssetBundleError:
        pass

    try:
        doc, env, _obj, asset_name, _fp = load_bundle_lipsync_with_fingerprint(
            p, require_japanese=False
        )
        try:
            parse_result = build_parse_result_from_document(doc, format_name="unity3d")
            return BundleImportPayload(
                source_path=p,
                bundle_kind="lipsync_others",
                asset_name=str(asset_name or ""),
                box_count=len(parse_result.blocks),
                has_metadata=False,
                parse_result=parse_result,
            )
        finally:
            dispose_unity_env(env)
    except MonoBehaviourNotFoundError:
        pass

    with opened_subtitle(p) as loaded:
        cues = tuple(
            (r.start_time, r.end_time, r.text)
            for r in loaded.doc.rows
        )
        return BundleImportPayload(
            source_path=p,
            bundle_kind="movie_subtitle",
            asset_name=str(loaded.asset_name or ""),
            box_count=len(cues),
            has_metadata=False,
            subtitle_cues=cues,
        )
