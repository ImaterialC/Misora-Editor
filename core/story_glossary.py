#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lean zero-Tk bridge between StoryDocument, CSIF codec, and Canonical Glossary v3.

Shared by both interactive Misora GUI (`misora.py`) and headless batch CLI (`core/story_batch/`).
Owns NO session store, clipboard, filesystem I/O, Tk widgets, or Undo state.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .continuation_box import is_continuation_record
from .glossary_plugin import (
    ActiveUnmaskedTerm,
    ExportGeneration,
    ExportTarget,
    GlossaryEngine,
    GlossaryError,
    LedgerItem,
    LiveTargetSnapshot,
    PromptBuildResult,
    ProtectedSignature,
    ReferentEvidence,
    SpeakerEvidence,
    StutterSkip,
    WithheldSpeakerNote,
    build_export_generation,
    build_glossary_micro_prompt,
    collect_active_cast_briefing,
    compute_source_signature,
    compute_text_sha256,
    format_xu003_summary,
    parse_canonical_sparse_csif,
    resolve_referent_evidence,
    resolve_story_speaker_evidence,
    scan_story_doc_xu003,
)
from .glossary_plugin.context import _build_active_character_surface_index
from .glossary_plugin.models import (
    ImmutableCatalogue,
    MAX_CANDIDATES_PER_OPERATION,
    MAX_MICRO_PROMPT_CHARS,
    MAX_WORK_CHAR_INSPECTIONS,
)
from .script_codec import parse, sanitize_speaker, serialize
from .story_ast import PLAYER_PLACEHOLDER_RE, StoryDocument

MULTISEGMENT_POLICY_FLAT_FIRST: str = "dec17_flat_first"


def _get_box_primary_uid(box: Any) -> Optional[int]:
    """Return runtime UID from a Box, falling back to its primary segment record UID."""
    if box is None:
        return None
    uid = getattr(box, "uid", None)
    if uid is not None and uid != 0:
        return int(uid)
    segs = getattr(box, "segs", None)
    if segs and getattr(segs[0], "record", None) is not None:
        rec_uid = getattr(segs[0].record, "uid", None)
        return int(rec_uid) if rec_uid is not None else None
    return int(uid) if uid is not None else None


def compute_segment_signature(box: Any) -> Tuple[int, Tuple[int, ...]]:
    """Return `(segment_count, ordered_cmd_ids)` for a projected Box."""
    segs = getattr(box, "segs", ()) or ()
    return (len(segs), tuple(int(s.record.cmd_id) for s in segs))


def compute_raw_segments_sha256(box: Any) -> str:
    """Compute an unambiguous length-prefixed UTF-8 SHA-256 over ordered raw segment strings."""
    hasher = hashlib.sha256()
    segs = getattr(box, "segs", ()) or ()
    hasher.update(str(len(segs)).encode("ascii"))
    hasher.update(b":")
    for seg in segs:
        raw_val = getattr(seg, "raw", "")
        raw_bytes = (raw_val if isinstance(raw_val, str) else str(raw_val)).encode("utf-8")
        hasher.update(str(len(raw_bytes)).encode("ascii"))
        hasher.update(b":")
        hasher.update(raw_bytes)
        hasher.update(b"|")
    return hasher.hexdigest()


def _normalize_csif_header_for_box(box: Any) -> Tuple[str, bool]:
    is_narr = (box.kind == "tag" or not (box.speaker or "").strip())
    if is_narr:
        return "_", True
    sp_norm = PLAYER_PLACEHOLDER_RE.sub("{playername}", box.speaker)
    return (sanitize_speaker(sp_norm) or "_"), False


def _validate_box_segments_owned(
    box: Any,
    box_idx: int,
    *,
    doc_record_uids: Set[int],
    removed_uids: Set[int],
    seen_segment_uids: Set[int],
) -> None:
    segs = getattr(box, "segs", ()) or ()
    if not segs:
        raise GlossaryError(f"Box #{box_idx + 1} has no underlying segment records.")
    for seg in segs:
        rec = getattr(seg, "record", None)
        if rec is None:
            raise GlossaryError(f"Box #{box_idx + 1} contains a segment without a backing Record.")
        ruid = getattr(rec, "uid", None)
        if ruid is None:
            raise GlossaryError(f"Box #{box_idx + 1} contains a segment record with missing UID.")
        if ruid in removed_uids:
            raise GlossaryError(f"Box #{box_idx + 1} references a removed/tombstoned record UID {ruid}.")
        if ruid not in doc_record_uids:
            raise GlossaryError(f"Box #{box_idx + 1} references a foreign record UID {ruid}.")
        if ruid in seen_segment_uids:
            raise GlossaryError(f"Duplicate segment record UID {ruid} detected at Box #{box_idx + 1}.")
        seen_segment_uids.add(ruid)


@dataclass(frozen=True)
class DurableTargetDescriptor:
    """Process-independent dialogue target descriptor (never stores ephemeral Record.uid)."""

    sparse_address: int
    box_index: int
    kind: str
    original_speaker: str
    normalized_header: str
    source_sha256: str
    segment_signature: Tuple[int, Tuple[int, ...]]
    raw_segments_sha256: str
    voice_cue: str
    original_clean_text: str
    speaker_evidence: SpeakerEvidence
    referent_evidence: ReferentEvidence
    masked_text: str
    occurrence_ledger: Tuple[LedgerItem, ...]
    active_unmasked_terms: Tuple[ActiveUnmaskedTerm, ...]
    stutter_skips: Tuple[StutterSkip, ...]
    protected_signature: ProtectedSignature
    ambiguous_abstentions: Tuple[str, ...] = ()


@dataclass(frozen=True)
class StoryExportPlan:
    """Immutable export plan produced by `prepare_story_glossary_export()`."""

    generation: ExportGeneration
    durable_targets: Tuple[DurableTargetDescriptor, ...]
    sparse_csif: str
    prompt_result: PromptBuildResult
    full_payload: str
    excluded_locked: int
    excluded_continuation: int
    excluded_multiseg: int
    multisegment_count: int
    multisegment_policy: str
    withheld_speakers: Tuple[WithheldSpeakerNote, ...]


def build_live_target_snapshots(
    doc: Optional[StoryDocument],
    *,
    locked_indices: Optional[Iterable[int]] = None,
) -> Dict[int, LiveTargetSnapshot]:
    """Build current runtime `LiveTargetSnapshot` entries keyed by primary record UID."""
    snapshots: Dict[int, LiveTargetSnapshot] = {}
    if doc is None or not getattr(doc, "boxes", None):
        return snapshots

    locked_set: Set[int] = set(locked_indices or ())
    doc_record_uids: Set[int] = {r.uid for r in getattr(doc, "records", ()) if getattr(r, "uid", None) is not None}
    removed_uids: Set[int] = set(getattr(doc, "removed_records", set()) or ())
    seen_segment_uids: Set[int] = set()

    for idx, box in enumerate(doc.boxes):
        _validate_box_segments_owned(
            box,
            idx,
            doc_record_uids=doc_record_uids,
            removed_uids=removed_uids,
            seen_segment_uids=seen_segment_uids,
        )
        uid = _get_box_primary_uid(box)
        if uid is None:
            raise GlossaryError(f"Box #{idx + 1} has a missing primary record UID.")
        if uid in snapshots:
            raise GlossaryError(f"Ambiguous duplicate primary record UID {uid} at Box #{idx + 1}.")
        segs = getattr(box, "segs", ()) or ()
        is_cont = any(is_continuation_record(s.record) for s in segs if getattr(s, "record", None) is not None)
        snapshots[uid] = LiveTargetSnapshot(
            sparse_address=idx + 1,
            primary_record_uid=uid,
            current_clean_text=box.clean_text,
            current_speaker=box.speaker,
            current_kind=box.kind,
            segment_signature=compute_segment_signature(box),
            is_locked=(idx in locked_set),
            is_continuation=is_cont,
        )
    return snapshots


def prepare_story_glossary_export(
    doc: StoryDocument,
    catalogue: ImmutableCatalogue,
    *,
    document_lifetime_id: str,
    configuration_epoch: int,
    box_indices: Optional[Sequence[int]] = None,
    locked_indices: Optional[Iterable[int]] = None,
    allow_multisegment: bool = True,
    header_text: str = "",
    generation_nonce: Optional[str] = None,
    max_prompt_chars: int = MAX_MICRO_PROMPT_CHARS,
    speaker_unit_ids: Optional[Mapping[int, int]] = None,
    verified_speaker_ids: Optional[Mapping[int, int]] = None,
    extra_ledger_items: Sequence[LedgerItem] = (),
    extra_unmasked_terms: Sequence[ActiveUnmaskedTerm] = (),
    extra_stutters: Sequence[StutterSkip] = (),
    include_metadata_directives: bool = False,
    metadata_fields: Sequence[str] = (),
) -> StoryExportPlan:
    """Prepare a nonce-bound masked sparse CSIF export and 3-tier dynamic prompt.

    Raises `GlossaryError` if no eligible targets exist, if any segment/UID invariant
    fails, if matching budgets are exceeded, or if CSIF round-trip preflight fails.
    """
    if doc is None or not getattr(doc, "boxes", None):
        raise GlossaryError("No dialogue boxes available for glossary export.")

    locked_set: Set[int] = set(locked_indices or ())
    total_boxes = len(doc.boxes)
    if box_indices is None:
        candidate_indices = list(range(total_boxes))
    else:
        seen_idx: Set[int] = set()
        candidate_indices = []
        for raw_i in box_indices:
            if isinstance(raw_i, bool) or not isinstance(raw_i, int):
                raise GlossaryError(f"Invalid box index {raw_i!r}.")
            if not (0 <= raw_i < total_boxes):
                raise GlossaryError(f"Box index {raw_i} out of range (0..{total_boxes - 1}).")
            if raw_i in seen_idx:
                raise GlossaryError(f"Duplicate box index {raw_i} in glossary export selection.")
            seen_idx.add(raw_i)
            candidate_indices.append(raw_i)

    doc_record_uids: Set[int] = {r.uid for r in getattr(doc, "records", ()) if getattr(r, "uid", None) is not None}
    removed_uids: Set[int] = set(getattr(doc, "removed_records", set()) or ())
    seen_seg_uids: Set[int] = set()

    eligible_items: List[Tuple[int, Any, int]] = []
    excluded_locked = 0
    excluded_continuation = 0
    excluded_multiseg = 0
    seen_primary_uids: Set[int] = set()

    for idx in candidate_indices:
        box = doc.boxes[idx]
        segs = getattr(box, "segs", ()) or ()
        if idx in locked_set:
            excluded_locked += 1
            continue
        if any(is_continuation_record(s.record) for s in segs if getattr(s, "record", None) is not None):
            excluded_continuation += 1
            continue
        if not segs:
            raise GlossaryError(f"Box #{idx + 1} has zero underlying segments.")
        if not allow_multisegment and len(segs) != 1:
            excluded_multiseg += 1
            continue
        _validate_box_segments_owned(
            box,
            idx,
            doc_record_uids=doc_record_uids,
            removed_uids=removed_uids,
            seen_segment_uids=seen_seg_uids,
        )
        uid = _get_box_primary_uid(box)
        if uid is None or uid in seen_primary_uids:
            raise GlossaryError(
                f"Box #{idx + 1} has a missing or ambiguous primary record UID; glossary export aborted."
            )
        seen_primary_uids.add(uid)
        eligible_items.append((idx, box, uid))

    if not eligible_items:
        raise GlossaryError(
            "No eligible dialogue boxes were found "
            f"(excluded: {excluded_locked} locked, {excluded_continuation} continuation, "
            f"{excluded_multiseg} multi-segment)."
        )

    engine = GlossaryEngine(catalogue)
    surface_index = _build_active_character_surface_index(catalogue)
    work_remaining = MAX_WORK_CHAR_INSPECTIONS
    total_candidates = len(extra_ledger_items) + len(extra_unmasked_terms)

    export_targets: List[ExportTarget] = []
    durable_targets: List[DurableTargetDescriptor] = []
    masked_body_by_idx: Dict[int, str] = {}
    all_ledger_items: List[LedgerItem] = list(extra_ledger_items)
    all_unmasked_terms: List[ActiveUnmaskedTerm] = list(extra_unmasked_terms)
    all_stutters: List[StutterSkip] = list(extra_stutters)
    all_speakers: List[SpeakerEvidence] = []
    withheld_notes: List[WithheldSpeakerNote] = []
    multisegment_count = 0

    for idx, box, uid in eligible_items:
        clean_text = box.clean_text
        norm_hdr, is_narr = _normalize_csif_header_for_box(box)
        unit_id = speaker_unit_ids.get(idx) if speaker_unit_ids is not None else None
        verified_eid = verified_speaker_ids.get(idx) if verified_speaker_ids is not None else None

        sp_ev, withheld_note = resolve_story_speaker_evidence(
            catalogue,
            speaker_label=box.speaker,
            is_narration=is_narr,
            unit_id=unit_id,
            verified_speaker_entity_id=verified_eid,
            _surface_index=surface_index,
        )
        if withheld_note is not None:
            withheld_notes.append(withheld_note)

        # DL-03: Never promote inferred speaker IDs to referent authority.
        ref_ev = resolve_referent_evidence(authority="none")
        sub = engine.substitute(
            clean_text,
            context="dialogue",
            referent_evidence=ref_ev,
            work_budget_remaining=work_remaining,
        )
        work_remaining -= sub.work_units
        total_candidates += len(sub.ledger) + len(sub.active_unmasked_terms)
        if total_candidates > MAX_CANDIDATES_PER_OPERATION:
            raise GlossaryError(
                f"Total candidate count ({total_candidates}) exceeds operation limit ({MAX_CANDIDATES_PER_OPERATION})."
            )

        seg_sig = compute_segment_signature(box)
        if seg_sig[0] > 1:
            multisegment_count += 1
        raw_segs_sha = compute_raw_segments_sha256(box)
        prot_sig = compute_source_signature(clean_text)
        src_sha = compute_text_sha256(clean_text)

        export_targets.append(
            ExportTarget(
                sparse_address=idx + 1,
                primary_record_uid=uid,
                source_sha256=src_sha,
                original_clean_text=clean_text,
                normalized_header=norm_hdr,
                original_speaker=box.speaker,
                kind=box.kind,
                segment_signature=seg_sig,
                eligibility="eligible",
                speaker_evidence=sp_ev,
                referent_evidence=ref_ev,
                masked_text=sub.masked_jp,
                occurrence_ledger=sub.ledger,
                active_unmasked_terms=sub.active_unmasked_terms,
                stutter_skips=sub.stutter_skips,
                protected_signature=prot_sig,
                ambiguous_abstentions=sub.ambiguous_abstentions,
            )
        )
        durable_targets.append(
            DurableTargetDescriptor(
                sparse_address=idx + 1,
                box_index=idx,
                kind=box.kind,
                original_speaker=box.speaker,
                normalized_header=norm_hdr,
                source_sha256=src_sha,
                segment_signature=seg_sig,
                raw_segments_sha256=raw_segs_sha,
                voice_cue=getattr(box, "voice_cue", "") or "",
                original_clean_text=clean_text,
                speaker_evidence=sp_ev,
                referent_evidence=ref_ev,
                masked_text=sub.masked_jp,
                occurrence_ledger=sub.ledger,
                active_unmasked_terms=sub.active_unmasked_terms,
                stutter_skips=sub.stutter_skips,
                protected_signature=prot_sig,
                ambiguous_abstentions=sub.ambiguous_abstentions,
            )
        )
        masked_body_by_idx[idx] = sub.masked_jp
        all_ledger_items.extend(sub.ledger)
        all_unmasked_terms.extend(sub.active_unmasked_terms)
        all_stutters.extend(sub.stutter_skips)
        all_speakers.append(sp_ev)

    gen = build_export_generation(
        document_lifetime_id=document_lifetime_id,
        configuration_epoch=configuration_epoch,
        catalogue=catalogue,
        targets=export_targets,
        generation_nonce=generation_nonce,
    )

    eligible_indices = [idx for idx, _b, _u in eligible_items]
    sparse_csif = serialize(
        doc,
        scope="dialogue",
        box_indices=eligible_indices,
        include_metadata=False,
        explicit_sparse=True,
        body_overrides=masked_body_by_idx,
    )

    # Dual round-trip preflight through both codec parser and strict canonical sparse parser
    rt_parsed = parse(sparse_csif, format="csif")
    rt_canonical = parse_canonical_sparse_csif(sparse_csif)
    if (
        not rt_parsed.is_sparse
        or len(rt_parsed.blocks) != len(export_targets)
        or len(rt_canonical) != len(export_targets)
    ):
        raise GlossaryError("CSIF sparse round-trip preflight failed block-count check.")
    for blk_p, blk_c, tgt in zip(rt_parsed.blocks, rt_canonical, export_targets):
        if (
            blk_p.index != tgt.sparse_address
            or blk_c.sparse_address != tgt.sparse_address
            or blk_c.normalized_header != tgt.normalized_header
            or blk_p.text != tgt.masked_text
            or blk_c.text != tgt.masked_text
        ):
            raise GlossaryError(
                f"CSIF round-trip preflight mismatch at Box #{tgt.sparse_address}."
            )

    cast_items = collect_active_cast_briefing(
        catalogue,
        speaker_evidences=all_speakers,
        ledger_items=all_ledger_items,
    )
    prompt_result = build_glossary_micro_prompt(
        catalogue,
        nonce=gen.generation_nonce,
        ledger_items=all_ledger_items,
        active_unmasked_terms=all_unmasked_terms,
        stutter_skips=all_stutters,
        authorized_speakers=all_speakers,
        max_chars=max_prompt_chars,
        cast_items=cast_items,
        withheld_speakers=withheld_notes,
        include_metadata_directives=include_metadata_directives,
        metadata_fields=metadata_fields,
    )

    envelope_payload = f"GLOSS-SESSION: {gen.generation_nonce}\n{sparse_csif}"
    if isinstance(header_text, str) and header_text.strip():
        full_payload = f"{header_text.rstrip()}\n\n{prompt_result.text}\n\n{envelope_payload}"
    else:
        full_payload = f"{prompt_result.text}\n\n{envelope_payload}"

    return StoryExportPlan(
        generation=gen,
        durable_targets=tuple(durable_targets),
        sparse_csif=sparse_csif,
        prompt_result=prompt_result,
        full_payload=full_payload,
        excluded_locked=excluded_locked,
        excluded_continuation=excluded_continuation,
        excluded_multiseg=excluded_multiseg,
        multisegment_count=multisegment_count,
        multisegment_policy=MULTISEGMENT_POLICY_FLAT_FIRST,
        withheld_speakers=prompt_result.withheld_speakers,
    )


def stage_glossary_candidates(
    doc: StoryDocument,
    candidates: Sequence[Any],
    *,
    locked_indices: Optional[Iterable[int]] = None,
    allow_multisegment: bool = True,
    after_target_hook: Optional[Callable[[int, Any, StoryDocument], None]] = None,
) -> Tuple[StoryDocument, Set[int]]:
    """Stage changed glossary candidates on a private StoryDocument clone and verify invariants.

    Uses `DEC-17` `inject_box(..., new_speaker=None, new_text=..., seg_texts=None)` flat-first
    redistribution for changed boxes while leaving unchanged (no-op) boxes' original segment
    splits untouched. Raises on any UID/ordinal/structure/lock/continuation/XU003 violation.
    """
    locked_set: Set[int] = set(locked_indices or ())
    staged_doc = StoryDocument(copy.deepcopy(doc.records))
    staged_doc.removed_records = set(doc.removed_records)
    staged_doc._rebuild_boxes()
    if len(staged_doc.boxes) != len(doc.boxes):
        raise RuntimeError("Staged StoryDocument box projection mismatch.")

    pre_meta = doc.get_metadata()
    pre_box_snapshots = [
        (
            _get_box_primary_uid(b),
            b.kind,
            b.speaker,
            compute_segment_signature(b),
            compute_raw_segments_sha256(b),
            b.clean_text,
        )
        for b in doc.boxes
    ]

    committed_uids: Set[int] = set()
    changed_list = [c for c in candidates if not getattr(c, "is_noop", False)]

    for c_idx, cand in enumerate(changed_list):
        matched_idx: Optional[int] = None
        for b_idx, box in enumerate(staged_doc.boxes):
            if _get_box_primary_uid(box) == cand.primary_record_uid:
                matched_idx = b_idx
                break
        if matched_idx is None or matched_idx + 1 != cand.sparse_address:
            raise RuntimeError(
                f"Strict UID resolution failed for Box #{cand.sparse_address} (uid={cand.primary_record_uid})."
            )
        t_box = staged_doc.boxes[matched_idx]
        if any(is_continuation_record(s.record) for s in t_box.segs if getattr(s, "record", None) is not None):
            raise RuntimeError(f"Target Box #{cand.sparse_address} is a continuation box (ineligible).")
        if not allow_multisegment and len(t_box.segs) != 1:
            raise RuntimeError(f"Target Box #{cand.sparse_address} is no longer single-segment.")
        if len(t_box.segs) < 1:
            raise RuntimeError(f"Target Box #{cand.sparse_address} has no segments.")
        if matched_idx in locked_set:
            raise RuntimeError(f"Target Box #{cand.sparse_address} is locked.")

        staged_doc.inject_box(matched_idx, new_speaker=None, new_text=cand.wrapped_text)
        committed_uids.add(cand.primary_record_uid)
        if callable(after_target_hook):
            after_target_hook(c_idx, cand, staged_doc)

    # Post-stage structural invariants
    if len(staged_doc.boxes) != len(pre_box_snapshots):
        raise RuntimeError("Glossary apply altered dialogue box count.")
    if staged_doc.get_metadata() != pre_meta:
        raise RuntimeError("Glossary apply unexpectedly altered Box 0 metadata.")

    for idx, (pre_uid, pre_kind, pre_spk, pre_sig, pre_raw_sha, pre_txt) in enumerate(pre_box_snapshots):
        post_b = staged_doc.boxes[idx]
        post_uid = _get_box_primary_uid(post_b)
        post_sig = compute_segment_signature(post_b)
        if post_uid != pre_uid or post_b.kind != pre_kind or post_b.speaker != pre_spk or post_sig != pre_sig:
            raise RuntimeError(f"Box #{idx + 1} identity/kind/speaker/segment structure changed unexpectedly.")
        if pre_uid not in committed_uids:
            if post_b.clean_text != pre_txt or compute_raw_segments_sha256(post_b) != pre_raw_sha:
                raise RuntimeError(f"Untargeted Box #{idx + 1} was mutated during staged apply.")

    xu003_findings = scan_story_doc_xu003(staged_doc)
    if xu003_findings:
        raise RuntimeError(
            "Glossary placeholder leak detected after staging:\n" + format_xu003_summary(xu003_findings)
        )

    return staged_doc, committed_uids
