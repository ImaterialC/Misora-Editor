#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Workpack exporter: glossary snapshot pinning, sparse locks, Box 0 metadata, chunking, and manifests.

Zero Tk imports; lazy UnityPy only via `extract.open_bundle_story()`.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple, Union

import core.bundle_io as bundle_io
from core.continuation_box import is_continuation_record
from core.glossary_plugin.context import collect_active_cast_briefing
from core.glossary_plugin.engine import GlossaryEngine, compute_source_signature
from core.glossary_plugin.loader import acquire_glossary_bytes, decode_strict_json_bytes
from core.glossary_plugin.models import (
    ActiveUnmaskedTerm,
    GlossaryError,
    ImmutableCatalogue,
    LedgerItem,
    MAX_AGGREGATE_SOURCE_BYTES,
    MAX_CANDIDATES_PER_OPERATION,
    MAX_EXPORT_TARGETS,
    MAX_LEDGER_PER_GENERATION,
    MAX_MICRO_PROMPT_CHARS,
    MAX_WORK_CHAR_INSPECTIONS,
    ProtectedSignature,
    StutterSkip,
)
from core.glossary_plugin.prompt_builder import build_glossary_micro_prompt
from core.glossary_plugin.session import (
    METADATA_DIRECTIVE_ORDER,
    compute_text_sha256,
    extract_glossary_envelope,
    generate_session_nonce,
    parse_canonical_sparse_csif_with_metadata,
)
from core.glossary_plugin.validation import build_validated_catalogue
from core.glossary_plugin.context import resolve_referent_evidence
from core.script_codec import CSIF_BODY_ESCAPE_RE
from core.story_ast import StoryDocument
from core.story_glossary import (
    _normalize_csif_header_for_box,
    prepare_story_glossary_export,
)

from .extract import (
    METADATA_FIELD_TO_CMD_ID,
    discover_unity3d_bundles,
    inspect_metadata_records,
    open_bundle_story,
)
from .models import (
    BATCH_MANIFEST_SCHEMA_VERSION,
    BatchBundleEntry,
    BatchWorkpackManifest,
    LOCK_SCHEMA_VERSION,
    MAX_LOCK_FILE_BYTES,
    MULTISEGMENT_POLICY,
    StoryBatchValidationError,
    StoryWorkpackManifest,
    WORKPACK_SCHEMA_VERSION,
    WorkpackBoxTarget,
    WorkpackMetadataTarget,
    WorkpackPartManifest,
    assert_non_overlapping_paths,
    compute_binding_sha256,
    ensure_safe_directory,
    make_bundle_slug,
    normalize_cli_absolute_path,
    read_bounded_bytes,
    read_strict_json_file,
    require_dict_keys,
    require_int,
    require_sha256,
    require_signed_int_str,
    require_str,
    validate_safe_relative_path,
    write_bytes_atomic,
    write_json_atomic,
    write_text_atomic,
)


@dataclass(frozen=True)
class LockedBundleSpec:
    """Validated per-bundle entry from a sparse `--locked-boxes` JSON sidecar."""

    relative_path: str
    source_bundle_sha256: str
    asset_name: str
    asset_path_id: str
    locked_addresses: Tuple[int, ...]


@dataclass(frozen=True)
class PreparedMetadataTarget:
    """In-memory masked Box 0 metadata field used by both `workpack.py` and `verify.py`."""

    descriptor: WorkpackMetadataTarget
    original_text: str
    masked_text: str
    occurrence_ledger: Tuple[LedgerItem, ...]
    active_unmasked_terms: Tuple[ActiveUnmaskedTerm, ...]
    stutter_skips: Tuple[StutterSkip, ...]
    protected_signature: ProtectedSignature


def prepare_metadata_targets(
    doc: StoryDocument,
    catalogue: ImmutableCatalogue,
) -> Tuple[PreparedMetadataTarget, ...]:
    """Validate unique active Box 0 metadata (`cmd_id` 0/32/1) and mask non-blank fields.

    Uses `context="dialogue"` and `ReferentEvidence(authority="none")` consistently across
    `title`, `subtitle`, and `summary`. Accounts for `story_ast.get_metadata()` where
    `summary` (`cmd_id=1`) is normalized via `game_to_xuat` while `title`/`subtitle` are raw.
    """
    meta = inspect_metadata_records(doc, require_unique=True)
    engine = GlossaryEngine(catalogue)
    ref_ev = resolve_referent_evidence(authority="none")
    work_remaining = MAX_WORK_CHAR_INSPECTIONS

    prepared: List[PreparedMetadataTarget] = []
    for field_name in METADATA_DIRECTIVE_ORDER:
        raw_val = meta.get(field_name, "")
        if not isinstance(raw_val, str) or not raw_val.strip():
            continue
        try:
            sub = engine.substitute(
                raw_val,
                context="dialogue",
                referent_evidence=ref_ev,
                work_budget_remaining=work_remaining,
            )
        except GlossaryError as exc:
            raise StoryBatchValidationError(
                f"Failed masking Box 0 metadata field {field_name!r}: {exc}"
            ) from exc
        work_remaining -= sub.work_units
        desc = WorkpackMetadataTarget(
            field=field_name,
            cmd_id=METADATA_FIELD_TO_CMD_ID[field_name],
            source_sha256=compute_text_sha256(raw_val),
            masked_sha256=compute_text_sha256(sub.masked_jp),
            source_chars=len(raw_val),
            masked_chars=len(sub.masked_jp),
        )
        prepared.append(
            PreparedMetadataTarget(
                descriptor=desc,
                original_text=raw_val,
                masked_text=sub.masked_jp,
                occurrence_ledger=sub.ledger,
                active_unmasked_terms=sub.active_unmasked_terms,
                stutter_skips=sub.stutter_skips,
                protected_signature=compute_source_signature(raw_val),
            )
        )
    return tuple(prepared)


def serialize_metadata_csif(prepared_meta: Sequence[PreparedMetadataTarget]) -> str:
    """Serialize masked Box 0 metadata directives in canonical order with LF and `\\@@` escaping."""
    if not prepared_meta:
        return ""
    lines: List[str] = []
    for item in prepared_meta:
        lines.append(f"@@!{item.descriptor.field}")
        norm = item.masked_text.replace("\r\n", "\n").replace("\r", "\n")
        for body_line in norm.split("\n"):
            if CSIF_BODY_ESCAPE_RE.match(body_line):
                lines.append(f"\\{body_line}")
            else:
                lines.append(body_line)
    return "\n".join(lines) + "\n"


def build_part_binding_payload(
    *,
    bundle_id: str,
    relative_path: str,
    source_bundle_sha256: str,
    asset_name: str,
    asset_path_id: str,
    raw_script_sha256: str,
    glossary_sha256: str,
    include_metadata: bool,
    locked_addresses: Sequence[int],
    part_index: int,
    part_count: int,
    generation_nonce: str,
    metadata_targets: Sequence[WorkpackMetadataTarget],
    box_targets: Sequence[WorkpackBoxTarget],
) -> Dict[str, Any]:
    """Build canonical payload dictionary for `compute_binding_sha256()` (shared by export & verify)."""
    return {
        "schema_version": WORKPACK_SCHEMA_VERSION,
        "bundle_id": bundle_id,
        "relative_path": relative_path,
        "source_bundle_sha256": source_bundle_sha256.lower(),
        "asset_name": asset_name,
        "asset_path_id": asset_path_id,
        "raw_script_sha256": raw_script_sha256.lower(),
        "glossary_sha256": glossary_sha256.lower(),
        "multisegment_policy": MULTISEGMENT_POLICY,
        "include_metadata": bool(include_metadata),
        "locked_addresses": sorted(int(a) for a in locked_addresses),
        "part_index": int(part_index),
        "part_count": int(part_count),
        "generation_nonce": generation_nonce,
        "metadata_targets": [m.to_dict() for m in metadata_targets],
        "box_targets": [b.to_dict() for b in box_targets],
    }


def load_locked_boxes_file(
    locked_boxes_path: Union[str, Path],
    *,
    discovered_rel_paths: Iterable[str],
    require_all_rows: bool = False,
) -> Dict[str, LockedBundleSpec]:
    """Load and strictly validate a sparse `--locked-boxes` JSON sidecar (schema v1)."""
    abs_path = normalize_cli_absolute_path(
        locked_boxes_path, allow_relative=True, must_exist=True, field_name="locked_boxes_path"
    )
    raw_obj = read_strict_json_file(abs_path, max_bytes=MAX_LOCK_FILE_BYTES, label="locked-boxes file")
    root = require_dict_keys(
        raw_obj,
        required=("schema_version", "files"),
        context="locked-boxes sidecar",
    )
    ver = require_int(root["schema_version"], "schema_version", minimum=1)
    if ver != LOCK_SCHEMA_VERSION:
        raise StoryBatchValidationError(
            f"Unsupported locked-boxes schema_version {ver} (expected {LOCK_SCHEMA_VERSION})."
        )
    files_map = root["files"]
    if not isinstance(files_map, dict):
        raise StoryBatchValidationError("locked-boxes 'files' must be a JSON object mapping relative_path -> row.")

    discovered_set = set(discovered_rel_paths)
    specs: Dict[str, LockedBundleSpec] = {}

    for raw_rel, row_obj in files_map.items():
        rel = validate_safe_relative_path(raw_rel, field_name="locked-boxes relative_path")
        if rel not in discovered_set:
            raise StoryBatchValidationError(
                f"locked-boxes sidecar contains unmatched/extra file row {rel!r} not in input bundle set."
            )
        if rel in specs:
            raise StoryBatchValidationError(f"Duplicate relative_path row {rel!r} in locked-boxes sidecar.")
        row = require_dict_keys(
            row_obj,
            required=("source_bundle_sha256", "asset_name", "asset_path_id", "locked_addresses"),
            context=f"locked-boxes row {rel!r}",
        )
        addrs_raw = row["locked_addresses"]
        if not isinstance(addrs_raw, list):
            raise StoryBatchValidationError(f"locked_addresses for {rel!r} must be a list of integers.")
        seen_addrs: Set[int] = set()
        clean_addrs: List[int] = []
        for a in addrs_raw:
            addr = require_int(a, f"locked_addresses[{rel}]", minimum=1)
            if addr in seen_addrs:
                raise StoryBatchValidationError(
                    f"Duplicate locked box address #{addr} in locked-boxes row {rel!r}."
                )
            seen_addrs.add(addr)
            clean_addrs.append(addr)
        clean_addrs.sort()
        specs[rel] = LockedBundleSpec(
            relative_path=rel,
            source_bundle_sha256=require_sha256(row["source_bundle_sha256"], "source_bundle_sha256"),
            asset_name=require_str(row["asset_name"], "asset_name", allow_empty=True),
            asset_path_id=require_signed_int_str(row["asset_path_id"], "asset_path_id"),
            locked_addresses=tuple(clean_addrs),
        )

    if require_all_rows:
        missing = sorted(discovered_set - set(specs.keys()))
        if missing:
            raise StoryBatchValidationError(
                f"--require-all-locked-rows failed; missing bundle row(s): {missing}."
            )

    return specs


@dataclass(frozen=True)
class _BoxBudgetMeasure:
    box_index: int
    csif_chars: int
    source_bytes: int
    ledger_count: int
    candidate_count: int


def _measure_eligible_boxes(
    doc: StoryDocument,
    catalogue: ImmutableCatalogue,
    *,
    locked_indices: Set[int],
) -> Tuple[List[_BoxBudgetMeasure], int, int]:
    """Pre-measure eligible boxes for deterministic chunking and plugin limit compliance."""
    engine = GlossaryEngine(catalogue)
    ref_ev = resolve_referent_evidence(authority="none")
    measures: List[_BoxBudgetMeasure] = []
    excluded_locked = 0
    excluded_continuation = 0

    for idx, box in enumerate(doc.boxes):
        if idx in locked_indices:
            excluded_locked += 1
            continue
        segs = getattr(box, "segs", ()) or ()
        if any(is_continuation_record(s.record) for s in segs if getattr(s, "record", None) is not None):
            excluded_continuation += 1
            continue
        if not segs:
            raise StoryBatchValidationError(f"Box #{idx + 1} has zero underlying segment records.")

        try:
            sub = engine.substitute(
                box.clean_text,
                context="dialogue",
                referent_evidence=ref_ev,
                work_budget_remaining=MAX_WORK_CHAR_INSPECTIONS,
            )
        except GlossaryError as exc:
            raise StoryBatchValidationError(f"Box #{idx + 1} glossary masking failed: {exc}") from exc

        norm_hdr, _is_narr = _normalize_csif_header_for_box(box)
        header_line = f"@@#{idx + 1}|{norm_hdr}"
        body_len = len(sub.masked_jp)
        csif_chars = len(header_line) + 1 + body_len + 1
        src_bytes = len(box.clean_text.encode("utf-8"))
        if src_bytes > MAX_AGGREGATE_SOURCE_BYTES:
            raise StoryBatchValidationError(
                f"Box #{idx + 1} alone ({src_bytes} bytes) exceeds plugin source byte limit ({MAX_AGGREGATE_SOURCE_BYTES})."
            )
        measures.append(
            _BoxBudgetMeasure(
                box_index=idx,
                csif_chars=csif_chars,
                source_bytes=src_bytes,
                ledger_count=len(sub.ledger),
                candidate_count=len(sub.ledger) + len(sub.active_unmasked_terms),
            )
        )

    return measures, excluded_locked, excluded_continuation


def _chunk_targets(
    measures: Sequence[_BoxBudgetMeasure],
    prepared_meta: Sequence[PreparedMetadataTarget],
    *,
    max_boxes: int,
    max_chars: int,
) -> List[Tuple[Tuple[PreparedMetadataTarget, ...], Tuple[int, ...]]]:
    """Deterministically partition metadata (Part 1 only) + eligible dialogue boxes into parts.

    Enforces `max_boxes`, `max_chars`, and all `core.glossary_plugin` per-part bounds across
    dialogue + metadata combined. Emits a metadata-only Part 1 when needed (including bundles
    with zero eligible dialogue boxes and non-blank Box 0 metadata).
    """
    meta_tuple = tuple(prepared_meta)
    meta_csif_chars = len(serialize_metadata_csif(meta_tuple)) if meta_tuple else 0
    meta_src_bytes = sum(len(m.original_text.encode("utf-8")) for m in meta_tuple)
    meta_ledger = sum(len(m.occurrence_ledger) for m in meta_tuple)
    meta_cands = sum(len(m.occurrence_ledger) + len(m.active_unmasked_terms) for m in meta_tuple)

    if meta_src_bytes > MAX_AGGREGATE_SOURCE_BYTES:
        raise StoryBatchValidationError(
            f"Box 0 metadata ({meta_src_bytes} bytes) exceeds plugin source limit ({MAX_AGGREGATE_SOURCE_BYTES})."
        )
    if meta_ledger > MAX_LEDGER_PER_GENERATION:
        raise StoryBatchValidationError(
            f"Box 0 metadata ledger count ({meta_ledger}) exceeds plugin limit ({MAX_LEDGER_PER_GENERATION})."
        )
    if meta_cands > MAX_CANDIDATES_PER_OPERATION:
        raise StoryBatchValidationError(
            f"Box 0 metadata candidate count ({meta_cands}) exceeds plugin limit ({MAX_CANDIDATES_PER_OPERATION})."
        )

    if not measures and not meta_tuple:
        raise StoryBatchValidationError(
            "No eligible dialogue boxes or Box 0 metadata fields were found for workpack export."
        )

    if not measures:
        return [(meta_tuple, ())]

    parts: List[Tuple[Tuple[PreparedMetadataTarget, ...], Tuple[int, ...]]] = []
    eff_max_boxes = min(max_boxes, MAX_EXPORT_TARGETS)

    cur_meta: Tuple[PreparedMetadataTarget, ...] = meta_tuple
    cur_boxes: List[int] = []
    cur_chars = meta_csif_chars
    cur_bytes = meta_src_bytes
    cur_ledger = meta_ledger
    cur_cands = meta_cands

    for m in measures:
        would_exceed_boxes = (len(cur_boxes) + 1) > eff_max_boxes
        would_exceed_chars = (cur_chars + m.csif_chars) > max_chars
        would_exceed_bytes = (cur_bytes + m.source_bytes) > MAX_AGGREGATE_SOURCE_BYTES
        would_exceed_ledger = (cur_ledger + m.ledger_count) > MAX_LEDGER_PER_GENERATION
        would_exceed_cands = (cur_cands + m.candidate_count) > MAX_CANDIDATES_PER_OPERATION

        has_existing_content = bool(cur_boxes or cur_meta)
        if has_existing_content and (
            would_exceed_boxes
            or would_exceed_chars
            or would_exceed_bytes
            or would_exceed_ledger
            or would_exceed_cands
        ):
            parts.append((cur_meta, tuple(cur_boxes)))
            cur_meta = ()
            cur_boxes = []
            cur_chars = 0
            cur_bytes = 0
            cur_ledger = 0
            cur_cands = 0

        cur_boxes.append(m.box_index)
        cur_chars += m.csif_chars
        cur_bytes += m.source_bytes
        cur_ledger += m.ledger_count
        cur_cands += m.candidate_count

    if cur_boxes or cur_meta:
        parts.append((cur_meta, tuple(cur_boxes)))

    return parts


def _preflight_part_input(
    input_csif: str,
    *,
    expected_nonce: str,
    part_meta: Sequence[PreparedMetadataTarget],
    expected_box_targets: Sequence[Tuple[int, str, str]],
) -> None:
    """Round-trip preflight generated part input through the strict envelope + metadata + sparse parser."""
    try:
        rt_nonce, rt_body = extract_glossary_envelope(input_csif)
        parsed = parse_canonical_sparse_csif_with_metadata(
            rt_body,
            allow_metadata=bool(part_meta),
            allow_metadata_only=(len(expected_box_targets) == 0),
            allowed_metadata_fields=[m.descriptor.field for m in part_meta] if part_meta else None,
        )
    except GlossaryError as exc:
        raise StoryBatchValidationError(f"Generated workpack input failed round-trip preflight: {exc}") from exc

    if rt_nonce != expected_nonce:
        raise StoryBatchValidationError("Generated workpack nonce round-trip mismatch.")
    expected_meta_fields = tuple(m.descriptor.field for m in part_meta)
    if parsed.metadata_order != expected_meta_fields:
        raise StoryBatchValidationError(
            f"Generated metadata round-trip field mismatch: {parsed.metadata_order!r} != {expected_meta_fields!r}."
        )
    for m in part_meta:
        if parsed.metadata.get(m.descriptor.field) != m.masked_text:
            raise StoryBatchValidationError(
                f"Generated metadata body round-trip mismatch for @@!{m.descriptor.field}."
            )
    if len(parsed.blocks) != len(expected_box_targets):
        raise StoryBatchValidationError(
            f"Generated dialogue block count mismatch ({len(parsed.blocks)} != {len(expected_box_targets)})."
        )
    for blk, (exp_addr, exp_hdr, exp_masked) in zip(parsed.blocks, expected_box_targets):
        if (
            blk.sparse_address != exp_addr
            or blk.normalized_header != exp_hdr
            or blk.text != exp_masked
        ):
            raise StoryBatchValidationError(
                f"Generated dialogue round-trip mismatch at Box #{exp_addr}."
            )


def _write_deduplicated_glossary_snapshot(
    out_dir: Path,
    raw_bytes: bytes,
    sha256_hex: str,
) -> str:
    """Write verbatim glossary JSON once as `glossary_snapshot.<sha12>.json` (logically read-only)."""
    snapshot_name = f"glossary_snapshot.{sha256_hex[:12]}.json"
    snapshot_path = out_dir / snapshot_name
    if snapshot_path.exists():
        _existing_bytes, existing_sha = read_bounded_bytes(
            snapshot_path, max_bytes=len(raw_bytes) + 64, label="glossary snapshot"
        )
        if existing_sha != sha256_hex:
            raise StoryBatchValidationError(
                f"Existing glossary snapshot '{snapshot_name}' digest mismatch ({existing_sha} != {sha256_hex})."
            )
        return snapshot_name
    write_bytes_atomic(snapshot_path, raw_bytes, overwrite=False)
    return snapshot_name


def export_workpacks(
    input_path: Union[str, Path],
    *,
    glossary_path: Union[str, Path],
    out_dir: Union[str, Path],
    asset_name: Optional[str] = None,
    include_metadata: bool = True,
    locked_boxes_path: Optional[Union[str, Path]] = None,
    require_all_locked_rows: bool = False,
    max_boxes: int = 60,
    max_chars: int = 12_000,
    max_prompt_chars: int = MAX_MICRO_PROMPT_CHARS,
    header_text: str = "",
    overwrite: bool = False,
) -> BatchWorkpackManifest:
    """Export one or more `.unity3d` story bundles into deterministic, durable translation workpacks."""
    require_int(max_boxes, "max_boxes", minimum=1)
    require_int(max_chars, "max_chars", minimum=1)
    require_int(max_prompt_chars, "max_prompt_chars", minimum=256)

    root_input, _is_single, discovered = discover_unity3d_bundles(input_path)
    out_root = normalize_cli_absolute_path(out_dir, allow_relative=True, must_exist=False, field_name="out_dir")
    glossary_abs = normalize_cli_absolute_path(
        glossary_path, allow_relative=True, must_exist=True, field_name="glossary_path"
    )
    assert_non_overlapping_paths(root_input, out_root, label_a="input", label_b="out_dir")
    assert_non_overlapping_paths(glossary_abs, out_root, label_a="glossary", label_b="out_dir")

    try:
        acquired = acquire_glossary_bytes(glossary_abs)
        decoded_glossary = decode_strict_json_bytes(acquired.raw_bytes)
        catalogue = build_validated_catalogue(
            decoded_glossary,
            sha256=acquired.sha256,
            byte_size=acquired.byte_size,
        )
    except GlossaryError as exc:
        raise StoryBatchValidationError(f"Failed loading glossary '{glossary_abs}': {exc}") from exc

    locked_specs: Dict[str, LockedBundleSpec] = {}
    if locked_boxes_path is not None:
        locked_specs = load_locked_boxes_file(
            locked_boxes_path,
            discovered_rel_paths=[rel for rel, _p in discovered],
            require_all_rows=require_all_locked_rows,
        )
    elif require_all_locked_rows:
        raise StoryBatchValidationError("--require-all-locked-rows requires --locked-boxes FILE.")

    ensure_safe_directory(out_root)
    glossary_snapshot_file = _write_deduplicated_glossary_snapshot(
        out_root, acquired.raw_bytes, catalogue.sha256
    )

    batch_entries: List[BatchBundleEntry] = []

    for rel_path, bundle_path in discovered:
        loaded = open_bundle_story(bundle_path, asset_name=asset_name, verify_roundtrip=True)
        try:
            doc = loaded.doc
            bundle_id = make_bundle_slug(rel_path)

            locked_addrs: Tuple[int, ...] = ()
            if rel_path in locked_specs:
                spec = locked_specs[rel_path]
                if spec.source_bundle_sha256 != loaded.fingerprint.sha256:
                    raise StoryBatchValidationError(
                        f"locked-boxes SHA-256 mismatch for {rel_path!r}: "
                        f"sidecar={spec.source_bundle_sha256}, live={loaded.fingerprint.sha256}."
                    )
                if spec.asset_name != loaded.asset_name or spec.asset_path_id != loaded.asset_path_id:
                    raise StoryBatchValidationError(
                        f"locked-boxes asset identity mismatch for {rel_path!r}: "
                        f"sidecar=({spec.asset_name!r}, {spec.asset_path_id}), "
                        f"live=({loaded.asset_name!r}, {loaded.asset_path_id})."
                    )
                total_boxes = len(doc.boxes)
                for addr in spec.locked_addresses:
                    if addr > total_boxes:
                        raise StoryBatchValidationError(
                            f"locked-boxes address #{addr} out of range for {rel_path!r} ({total_boxes} boxes)."
                        )
                locked_addrs = spec.locked_addresses

            locked_indices = {addr - 1 for addr in locked_addrs}
            prepared_meta: Tuple[PreparedMetadataTarget, ...] = (
                prepare_metadata_targets(doc, catalogue) if include_metadata else ()
            )
            measures, excluded_locked, excluded_continuation = _measure_eligible_boxes(
                doc, catalogue, locked_indices=locked_indices
            )
            chunk_specs = _chunk_targets(
                measures,
                prepared_meta,
                max_boxes=max_boxes,
                max_chars=max_chars,
            )

            bundle_dir = ensure_safe_directory(out_root / "bundles" / bundle_id)
            ensure_safe_directory(bundle_dir / "responses")

            part_manifests: List[WorkpackPartManifest] = []
            part_count = len(chunk_specs)
            total_dialogue_targets = 0
            total_multiseg = 0

            for part_idx, (part_meta, part_box_indices) in enumerate(chunk_specs, start=1):
                part_tag = f"part_{part_idx:03d}"
                prompt_rel = f"{part_tag}.prompt.md"
                input_rel = f"{part_tag}.input.csif.txt"
                resp_rel = f"responses/{part_tag}.response.txt"

                meta_csif = serialize_metadata_csif(part_meta)
                meta_ledger = tuple(it for pm in part_meta for it in pm.occurrence_ledger)
                meta_unmasked = tuple(t for pm in part_meta for t in pm.active_unmasked_terms)
                meta_stutters = tuple(sk for pm in part_meta for sk in pm.stutter_skips)
                meta_fields = tuple(pm.descriptor.field for pm in part_meta)

                if part_box_indices:
                    try:
                        plan = prepare_story_glossary_export(
                            doc,
                            catalogue,
                            document_lifetime_id=f"{bundle_id}:{part_tag}",
                            configuration_epoch=1,
                            box_indices=part_box_indices,
                            locked_indices=locked_indices,
                            allow_multisegment=True,
                            header_text=header_text,
                            max_prompt_chars=max_prompt_chars,
                            extra_ledger_items=meta_ledger,
                            extra_unmasked_terms=meta_unmasked,
                            extra_stutters=meta_stutters,
                            include_metadata_directives=bool(part_meta),
                            metadata_fields=meta_fields,
                        )
                    except GlossaryError as exc:
                        raise StoryBatchValidationError(
                            f"Workpack export failed for {rel_path!r} ({part_tag}): {exc}"
                        ) from exc

                    nonce = plan.generation.generation_nonce
                    combined_csif = f"{meta_csif}{plan.sparse_csif}" if meta_csif else plan.sparse_csif
                    input_csif = f"GLOSS-SESSION: {nonce}\n{combined_csif}"
                    if isinstance(header_text, str) and header_text.strip():
                        prompt_md = f"{header_text.rstrip()}\n\n{plan.prompt_result.text}\n\n{input_csif}"
                    else:
                        prompt_md = f"{plan.prompt_result.text}\n\n{input_csif}"

                    box_targets = tuple(
                        WorkpackBoxTarget(
                            sparse_address=dt.sparse_address,
                            box_index=dt.box_index,
                            kind=dt.kind,
                            original_speaker=dt.original_speaker,
                            normalized_header=dt.normalized_header,
                            source_sha256=dt.source_sha256,
                            segment_signature=dt.segment_signature,
                            raw_segments_sha256=dt.raw_segments_sha256,
                            masked_sha256=compute_text_sha256(dt.masked_text),
                            voice_cue=dt.voice_cue,
                            is_multisegment=(dt.segment_signature[0] > 1),
                        )
                        for dt in plan.durable_targets
                    )
                    preflight_boxes = tuple(
                        (dt.sparse_address, dt.normalized_header, dt.masked_text)
                        for dt in plan.durable_targets
                    )
                    pr = plan.prompt_result
                    total_dialogue_targets += len(box_targets)
                    total_multiseg += plan.multisegment_count
                else:
                    # Metadata-only part (0 dialogue boxes, >= 1 Box 0 metadata field)
                    nonce = generate_session_nonce()
                    cast_items = collect_active_cast_briefing(
                        catalogue,
                        speaker_evidences=(),
                        ledger_items=meta_ledger,
                    )
                    try:
                        pr = build_glossary_micro_prompt(
                            catalogue,
                            nonce=nonce,
                            ledger_items=meta_ledger,
                            active_unmasked_terms=meta_unmasked,
                            stutter_skips=meta_stutters,
                            authorized_speakers=(),
                            max_chars=max_prompt_chars,
                            cast_items=cast_items,
                            withheld_speakers=(),
                            include_metadata_directives=True,
                            metadata_fields=meta_fields,
                        )
                    except GlossaryError as exc:
                        raise StoryBatchValidationError(
                            f"Metadata-only prompt build failed for {rel_path!r} ({part_tag}): {exc}"
                        ) from exc

                    input_csif = f"GLOSS-SESSION: {nonce}\n{meta_csif}"
                    if isinstance(header_text, str) and header_text.strip():
                        prompt_md = f"{header_text.rstrip()}\n\n{pr.text}\n\n{input_csif}"
                    else:
                        prompt_md = f"{pr.text}\n\n{input_csif}"
                    box_targets = ()
                    preflight_boxes = ()

                _preflight_part_input(
                    input_csif,
                    expected_nonce=nonce,
                    part_meta=part_meta,
                    expected_box_targets=preflight_boxes,
                )

                meta_descriptors = tuple(pm.descriptor for pm in part_meta)
                binding_payload = build_part_binding_payload(
                    bundle_id=bundle_id,
                    relative_path=rel_path,
                    source_bundle_sha256=loaded.fingerprint.sha256,
                    asset_name=loaded.asset_name,
                    asset_path_id=loaded.asset_path_id,
                    raw_script_sha256=loaded.raw_script_sha256,
                    glossary_sha256=catalogue.sha256,
                    include_metadata=include_metadata,
                    locked_addresses=locked_addrs,
                    part_index=part_idx,
                    part_count=part_count,
                    generation_nonce=nonce,
                    metadata_targets=meta_descriptors,
                    box_targets=box_targets,
                )
                binding_sha = compute_binding_sha256(binding_payload)

                prompt_stats = {
                    "prompt_chars": len(pr.text),
                    "included_voices": pr.included_voices,
                    "omitted_voices": pr.omitted_voices,
                    "included_cast": pr.included_cast,
                    "omitted_cast": pr.omitted_cast,
                    "included_hints": pr.included_hints,
                    "omitted_hints": pr.omitted_hints,
                    "truncated": pr.truncated,
                }

                write_text_atomic(bundle_dir / prompt_rel, prompt_md, overwrite=overwrite)
                write_text_atomic(bundle_dir / input_rel, input_csif, overwrite=overwrite)

                part_manifests.append(
                    WorkpackPartManifest(
                        part_index=part_idx,
                        part_count=part_count,
                        generation_nonce=nonce,
                        binding_sha256=binding_sha,
                        prompt_file=prompt_rel,
                        input_file=input_rel,
                        default_response_file=resp_rel,
                        metadata_targets=meta_descriptors,
                        box_targets=box_targets,
                        prompt_stats=prompt_stats,
                    )
                )

            bundle_manifest = StoryWorkpackManifest(
                schema_version=WORKPACK_SCHEMA_VERSION,
                bundle_id=bundle_id,
                relative_path=rel_path,
                source_bundle_sha256=loaded.fingerprint.sha256,
                asset_name=loaded.asset_name,
                asset_path_id=loaded.asset_path_id,
                raw_script_sha256=loaded.raw_script_sha256,
                glossary_snapshot_file=glossary_snapshot_file,
                glossary_sha256=catalogue.sha256,
                multisegment_policy=MULTISEGMENT_POLICY,
                include_metadata=include_metadata,
                locked_addresses=locked_addrs,
                excluded_locked=excluded_locked,
                excluded_continuation=excluded_continuation,
                multisegment_count=total_multiseg,
                parts=tuple(part_manifests),
            )
            write_json_atomic(bundle_dir / "manifest.json", bundle_manifest.to_dict(), overwrite=overwrite)

            batch_entries.append(
                BatchBundleEntry(
                    bundle_id=bundle_id,
                    relative_path=rel_path,
                    source_bundle_sha256=loaded.fingerprint.sha256,
                    asset_name=loaded.asset_name,
                    asset_path_id=loaded.asset_path_id,
                    manifest_file=f"bundles/{bundle_id}/manifest.json",
                    part_count=part_count,
                    dialogue_target_count=total_dialogue_targets,
                    metadata_field_count=len(prepared_meta),
                )
            )
        finally:
            bundle_io.dispose_unity_env(loaded.env)

    batch_manifest = BatchWorkpackManifest(
        schema_version=BATCH_MANIFEST_SCHEMA_VERSION,
        glossary_snapshot_file=glossary_snapshot_file,
        glossary_sha256=catalogue.sha256,
        multisegment_policy=MULTISEGMENT_POLICY,
        include_metadata=include_metadata,
        max_boxes=max_boxes,
        max_chars=max_chars,
        bundles=tuple(batch_entries),
    )
    # Publish root batch_manifest.json LAST after all bundle manifests and part files are atomic on disk
    write_json_atomic(out_root / "batch_manifest.json", batch_manifest.to_dict(), overwrite=overwrite)
    return batch_manifest
