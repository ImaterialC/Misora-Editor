#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Workpack verifier: pinned snapshot loading, live anti-drift, fresh UID rebinding, and review digests.

Zero Tk imports; lazy UnityPy only via `extract.open_bundle_story()`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple, Union

import core.bundle_io as bundle_io
from core.glossary_plugin.engine import GlossaryEngine
from core.glossary_plugin.loader import load_glossary_file
from core.glossary_plugin.models import (
    GlossaryError,
    ImmutableCatalogue,
    MAX_AGGREGATE_RESPONSE_BYTES,
    SpeakerEvidence,
)
from core.glossary_plugin.session import (
    RestoredTargetCandidate,
    compute_text_sha256,
    extract_glossary_envelope,
    parse_canonical_sparse_csif_with_metadata,
    verify_and_restore_sparse_blocks,
)
from core.story_ast import StoryDocument
from core.story_glossary import (
    build_live_target_snapshots,
    prepare_story_glossary_export,
)

from .extract import open_bundle_story
from .models import (
    BatchVerifyReport,
    BatchWorkpackManifest,
    BundleVerifyReport,
    SoftFlagFinding,
    StoryBatchError,
    StoryBatchIOError,
    StoryBatchValidationError,
    StoryWorkpackManifest,
    VERIFY_SCHEMA_VERSION,
    compute_binding_sha256,
    compute_review_sha256,
    normalize_cli_absolute_path,
    read_bounded_bytes,
    read_strict_json_file,
    resolve_contained_path,
    validate_safe_basename,
)
from .workpack import (
    PreparedMetadataTarget,
    build_part_binding_payload,
    prepare_metadata_targets,
)


@dataclass(frozen=True)
class LoadedPackBundle:
    """Resolved bundle manifest + pack/bundle directory coordinates."""

    pack_root: Path
    bundle_dir: Path
    manifest: StoryWorkpackManifest


@dataclass(frozen=True)
class VerifiedBundleState:
    """In-process verification state consumed directly by `rebuild.py` (never serialized as trust)."""

    report: BundleVerifyReport
    manifest: StoryWorkpackManifest
    source_bundle_path: Path
    doc: Optional[StoryDocument]
    locked_indices: FrozenSet[int]
    dialogue_candidates: Tuple[RestoredTargetCandidate, ...]
    restored_metadata: Mapping[str, str]
    original_metadata: Mapping[str, str]


def load_pack_bundles(
    pack_dir: Union[str, Path],
    *,
    only: Optional[str] = None,
) -> Tuple[Path, bool, Tuple[LoadedPackBundle, ...]]:
    """Load `batch_manifest.json` (or single-bundle `manifest.json`) from `pack_dir`.

    Returns `(pack_root, is_batch_pack, selected_bundles)`.
    """
    pack_root = normalize_cli_absolute_path(
        pack_dir, allow_relative=True, must_exist=True, field_name="pack_dir"
    )
    if not pack_root.is_dir():
        raise StoryBatchValidationError(f"Workpack path '{pack_root}' is not a directory.")

    batch_manifest_path = pack_root / "batch_manifest.json"
    single_manifest_path = pack_root / "manifest.json"

    loaded_bundles: List[LoadedPackBundle] = []
    is_batch = False

    if batch_manifest_path.is_file():
        is_batch = True
        raw_batch = read_strict_json_file(batch_manifest_path, label="batch_manifest.json")
        batch = BatchWorkpackManifest.from_dict(raw_batch)
        for entry in batch.bundles:
            m_path = resolve_contained_path(
                pack_root, entry.manifest_file, must_exist=True, field_name="manifest_file"
            )
            raw_m = read_strict_json_file(m_path, label=f"manifest ({entry.bundle_id})")
            manifest = StoryWorkpackManifest.from_dict(raw_m)
            if (
                manifest.bundle_id != entry.bundle_id
                or manifest.relative_path != entry.relative_path
                or manifest.source_bundle_sha256 != entry.source_bundle_sha256
                or manifest.asset_name != entry.asset_name
                or manifest.asset_path_id != entry.asset_path_id
                or manifest.glossary_sha256 != batch.glossary_sha256
                or manifest.glossary_snapshot_file != batch.glossary_snapshot_file
            ):
                raise StoryBatchValidationError(
                    f"Bundle manifest '{entry.manifest_file}' disagrees with root batch_manifest.json."
                )
            loaded_bundles.append(
                LoadedPackBundle(pack_root=pack_root, bundle_dir=m_path.parent, manifest=manifest)
            )
    elif single_manifest_path.is_file():
        raw_m = read_strict_json_file(single_manifest_path, label="manifest.json")
        manifest = StoryWorkpackManifest.from_dict(raw_m)
        loaded_bundles.append(
            LoadedPackBundle(pack_root=pack_root, bundle_dir=pack_root, manifest=manifest)
        )
    else:
        raise StoryBatchValidationError(
            f"Neither batch_manifest.json nor manifest.json found in workpack directory '{pack_root}'."
        )

    if only is not None:
        only_norm = only.strip().replace("\\", "/")
        matched = [
            lb for lb in loaded_bundles
            if lb.manifest.bundle_id == only_norm or lb.manifest.relative_path == only_norm
        ]
        if not matched:
            raise StoryBatchValidationError(
                f"--only {only!r} did not match any bundle_id or relative_path in '{pack_root}'."
            )
        loaded_bundles = matched

    return pack_root, is_batch, tuple(loaded_bundles)


def _resolve_bundle_source_path(
    source_root: Path,
    *,
    is_single_file_source: bool,
    total_selected: int,
    manifest: StoryWorkpackManifest,
) -> Path:
    if is_single_file_source:
        if total_selected != 1:
            raise StoryBatchValidationError(
                f"Single source file '{source_root}' cannot be used for a {total_selected}-bundle pack (pass a directory or --only)."
            )
        return source_root
    return resolve_contained_path(
        source_root, manifest.relative_path, must_exist=True, field_name="relative_path"
    )


def _resolve_part_response_path(
    bundle_dir: Path,
    manifest: StoryWorkpackManifest,
    default_response_file: str,
    *,
    responses_root: Optional[Path],
    is_multi_bundle_pack: bool,
) -> Path:
    if responses_root is None:
        return resolve_contained_path(
            bundle_dir, default_response_file, must_exist=True, field_name="default_response_file"
        )
    resp_name = validate_safe_basename(Path(default_response_file).name, field_name="response_file")
    if is_multi_bundle_pack:
        return resolve_contained_path(
            responses_root,
            f"{manifest.bundle_id}/{resp_name}",
            must_exist=True,
            field_name="response_file",
        )
    # Single-bundle convenience: accept either <responses_dir>/<resp_name> or <responses_dir>/<bundle_id>/<resp_name>
    direct = responses_root / resp_name
    if direct.exists():
        return resolve_contained_path(responses_root, resp_name, must_exist=True, field_name="response_file")
    return resolve_contained_path(
        responses_root,
        f"{manifest.bundle_id}/{resp_name}",
        must_exist=True,
        field_name="response_file",
    )


def _load_pinned_catalogue(
    pack_root: Path,
    manifest: StoryWorkpackManifest,
    *,
    explicit_glossary_abs: Optional[Path],
    cache: Dict[str, ImmutableCatalogue],
) -> ImmutableCatalogue:
    if explicit_glossary_abs is not None:
        g_path = explicit_glossary_abs
    else:
        snap_name = validate_safe_basename(
            manifest.glossary_snapshot_file, field_name="glossary_snapshot_file"
        )
        g_path = resolve_contained_path(
            pack_root, snap_name, must_exist=True, field_name="glossary_snapshot_file"
        )

    cache_key = f"{g_path}|{manifest.glossary_sha256}"
    if cache_key in cache:
        return cache[cache_key]

    try:
        cat = load_glossary_file(g_path)
    except GlossaryError as exc:
        raise StoryBatchValidationError(
            f"Failed loading pinned glossary '{g_path}': {exc}"
        ) from exc

    if cat.sha256 != manifest.glossary_sha256:
        raise StoryBatchValidationError(
            f"Glossary SHA-256 mismatch for '{g_path}': expected {manifest.glossary_sha256}, "
            f"got {cat.sha256} (refusing drifted glossary)."
        )
    cache[cache_key] = cat
    return cat


def verify_bundle_in_process(
    loaded_pack: LoadedPackBundle,
    *,
    source_bundle_path: Path,
    responses_root: Optional[Path],
    is_multi_bundle_pack: bool,
    explicit_glossary_abs: Optional[Path],
    catalogue_cache: Dict[str, ImmutableCatalogue],
) -> VerifiedBundleState:
    """Run full live-source anti-drift verification and response restoration for one bundle."""
    manifest = loaded_pack.manifest
    locked_indices = frozenset(addr - 1 for addr in manifest.locked_addresses)

    hard_errors: List[str] = []
    soft_flags: List[SoftFlagFinding] = []
    avoid_warnings: List[str] = []
    all_dialogue_candidates: List[RestoredTargetCandidate] = []
    restored_metadata: Dict[str, str] = {}
    original_metadata: Dict[str, str] = {}
    part_response_digests: List[Tuple[int, str, str]] = []
    verified_meta_count = 0
    changed_meta_count = 0

    try:
        catalogue = _load_pinned_catalogue(
            loaded_pack.pack_root,
            manifest,
            explicit_glossary_abs=explicit_glossary_abs,
            cache=catalogue_cache,
        )
    except StoryBatchValidationError as exc:
        rep = BundleVerifyReport(
            bundle_id=manifest.bundle_id,
            relative_path=manifest.relative_path,
            status="hard_reject",
            source_bundle_sha256=manifest.source_bundle_sha256,
            asset_name=manifest.asset_name,
            asset_path_id=manifest.asset_path_id,
            glossary_sha256=manifest.glossary_sha256,
            part_count=len(manifest.parts),
            verified_dialogue_count=0,
            changed_dialogue_count=0,
            verified_metadata_count=0,
            changed_metadata_count=0,
            hard_errors=(str(exc),),
        )
        return VerifiedBundleState(
            report=rep,
            manifest=manifest,
            source_bundle_path=source_bundle_path,
            doc=None,
            locked_indices=locked_indices,
            dialogue_candidates=(),
            restored_metadata={},
            original_metadata={},
        )

    loaded = open_bundle_story(
        source_bundle_path,
        asset_name=manifest.asset_name,
        verify_roundtrip=True,
    )
    try:
        doc = loaded.doc
        if loaded.fingerprint.sha256 != manifest.source_bundle_sha256:
            hard_errors.append(
                f"Source bundle SHA-256 drift: manifest={manifest.source_bundle_sha256}, "
                f"live={loaded.fingerprint.sha256}."
            )
        if loaded.asset_name != manifest.asset_name or loaded.asset_path_id != manifest.asset_path_id:
            hard_errors.append(
                f"Source bundle TextAsset drift: manifest=({manifest.asset_name!r}, {manifest.asset_path_id}), "
                f"live=({loaded.asset_name!r}, {loaded.asset_path_id})."
            )
        if loaded.raw_script_sha256 != manifest.raw_script_sha256:
            hard_errors.append(
                f"Source raw script SHA-256 drift: manifest={manifest.raw_script_sha256}, "
                f"live={loaded.raw_script_sha256}."
            )

        if hard_errors:
            rep = BundleVerifyReport(
                bundle_id=manifest.bundle_id,
                relative_path=manifest.relative_path,
                status="hard_reject",
                source_bundle_sha256=manifest.source_bundle_sha256,
                asset_name=manifest.asset_name,
                asset_path_id=manifest.asset_path_id,
                glossary_sha256=manifest.glossary_sha256,
                part_count=len(manifest.parts),
                verified_dialogue_count=0,
                changed_dialogue_count=0,
                verified_metadata_count=0,
                changed_metadata_count=0,
                hard_errors=tuple(hard_errors),
            )
            return VerifiedBundleState(
                report=rep,
                manifest=manifest,
                source_bundle_path=source_bundle_path,
                doc=None,
                locked_indices=locked_indices,
                dialogue_candidates=(),
                restored_metadata={},
                original_metadata={},
            )

        for addr in manifest.locked_addresses:
            if not (1 <= addr <= len(doc.boxes)):
                hard_errors.append(
                    f"Manifest locked address #{addr} out of range for live document ({len(doc.boxes)} boxes)."
                )

        try:
            live_snaps = build_live_target_snapshots(doc, locked_indices=locked_indices)
        except GlossaryError as exc:
            hard_errors.append(f"Live target snapshot validation failed: {exc}")
            live_snaps = {}

        prepared_meta_map: Dict[str, PreparedMetadataTarget] = {}
        if manifest.include_metadata:
            try:
                live_meta_targets = prepare_metadata_targets(doc, catalogue)
                for pm in live_meta_targets:
                    prepared_meta_map[pm.descriptor.field] = pm
                    original_metadata[pm.descriptor.field] = pm.original_text
            except StoryBatchValidationError as exc:
                hard_errors.append(str(exc))
        else:
            original_metadata = doc.get_metadata()

        engine = GlossaryEngine(catalogue)
        seen_dialogue_addrs: Set[int] = set()
        seen_nonces: Set[str] = set()

        for part in manifest.parts:
            part_tag = f"part_{part.part_index:03d}"

            if part.generation_nonce in seen_nonces:
                hard_errors.append(f"{part_tag}: duplicate generation_nonce in manifest.")
            seen_nonces.add(part.generation_nonce)

            # 1. Verify part binding_sha256 consistency digest
            expected_binding = compute_binding_sha256(
                build_part_binding_payload(
                    bundle_id=manifest.bundle_id,
                    relative_path=manifest.relative_path,
                    source_bundle_sha256=manifest.source_bundle_sha256,
                    asset_name=manifest.asset_name,
                    asset_path_id=manifest.asset_path_id,
                    raw_script_sha256=manifest.raw_script_sha256,
                    glossary_sha256=manifest.glossary_sha256,
                    include_metadata=manifest.include_metadata,
                    locked_addresses=manifest.locked_addresses,
                    part_index=part.part_index,
                    part_count=part.part_count,
                    generation_nonce=part.generation_nonce,
                    metadata_targets=part.metadata_targets,
                    box_targets=part.box_targets,
                )
            )
            if expected_binding != part.binding_sha256:
                hard_errors.append(
                    f"{part_tag}: binding_sha256 mismatch (manifest tampered or corrupted)."
                )
                continue

            if not part.metadata_targets and not part.box_targets:
                hard_errors.append(f"{part_tag}: manifest part has neither metadata nor dialogue targets.")
                continue

            # 2. Verify metadata targets (Part 1 only) against live re-derived descriptors
            if part.metadata_targets and part.part_index != 1:
                hard_errors.append(f"{part_tag}: metadata targets are only permitted in part 1.")
                continue
            if part.metadata_targets and not manifest.include_metadata:
                hard_errors.append(f"{part_tag}: manifest has metadata targets while include_metadata=False.")
                continue

            part_live_meta: List[PreparedMetadataTarget] = []
            for mt in part.metadata_targets:
                pm = prepared_meta_map.get(mt.field)
                if pm is None:
                    hard_errors.append(
                        f"{part_tag}: Box 0 metadata field {mt.field!r} missing or blank in live bundle."
                    )
                    continue
                if pm.descriptor != mt:
                    hard_errors.append(
                        f"{part_tag}: Box 0 metadata field {mt.field!r} drifted from live bundle/glossary."
                    )
                    continue
                part_live_meta.append(pm)

            # 3. Re-derive dialogue targets and bind fresh runtime Record.uid via PR 1 bridge
            fresh_gen = None
            expected_addrs = [bt.sparse_address for bt in part.box_targets]
            if expected_addrs != sorted(expected_addrs) or len(set(expected_addrs)) != len(expected_addrs):
                hard_errors.append(f"{part_tag}: manifest box_targets must be strictly ascending and unique.")
                continue
            for addr in expected_addrs:
                if addr in seen_dialogue_addrs:
                    hard_errors.append(f"{part_tag}: duplicate sparse address #{addr} across parts.")
                seen_dialogue_addrs.add(addr)

            if part.box_targets:
                box_indices = [bt.box_index for bt in part.box_targets]
                try:
                    live_plan = prepare_story_glossary_export(
                        doc,
                        catalogue,
                        document_lifetime_id=f"verify:{manifest.bundle_id}:{part_tag}",
                        configuration_epoch=1,
                        box_indices=box_indices,
                        locked_indices=locked_indices,
                        allow_multisegment=True,
                        generation_nonce=part.generation_nonce,
                        extra_ledger_items=tuple(it for pm in part_live_meta for it in pm.occurrence_ledger),
                        extra_unmasked_terms=tuple(t for pm in part_live_meta for t in pm.active_unmasked_terms),
                        extra_stutters=tuple(sk for pm in part_live_meta for sk in pm.stutter_skips),
                        include_metadata_directives=bool(part_live_meta),
                        metadata_fields=tuple(pm.descriptor.field for pm in part_live_meta),
                    )
                except GlossaryError as exc:
                    hard_errors.append(f"{part_tag}: live target re-derivation failed: {exc}")
                    continue

                if len(live_plan.durable_targets) != len(part.box_targets):
                    hard_errors.append(
                        f"{part_tag}: live target count mismatch ({len(live_plan.durable_targets)} != {len(part.box_targets)})."
                    )
                    continue

                drift_found = False
                for dt, bt in zip(live_plan.durable_targets, part.box_targets):
                    if (
                        dt.sparse_address != bt.sparse_address
                        or dt.box_index != bt.box_index
                        or dt.kind != bt.kind
                        or dt.original_speaker != bt.original_speaker
                        or dt.normalized_header != bt.normalized_header
                        or dt.source_sha256 != bt.source_sha256
                        or dt.segment_signature != bt.segment_signature
                        or dt.raw_segments_sha256 != bt.raw_segments_sha256
                        or compute_text_sha256(dt.masked_text) != bt.masked_sha256
                    ):
                        hard_errors.append(
                            f"{part_tag}: Box #{bt.sparse_address} descriptor drifted from live bundle/glossary."
                        )
                        drift_found = True
                if drift_found:
                    continue
                fresh_gen = live_plan.generation

            # 4. Read & parse response file ONCE (single-pass envelope + metadata + sparse CSIF)
            try:
                resp_path = _resolve_part_response_path(
                    loaded_pack.bundle_dir,
                    manifest,
                    part.default_response_file,
                    responses_root=responses_root,
                    is_multi_bundle_pack=is_multi_bundle_pack,
                )
            except StoryBatchError as exc:
                hard_errors.append(f"{part_tag}: missing or invalid response file: {exc}")
                continue

            try:
                resp_raw, resp_sha256 = read_bounded_bytes(
                    resp_path,
                    max_bytes=MAX_AGGREGATE_RESPONSE_BYTES,
                    label=f"response ({part_tag})",
                )
                resp_text = resp_raw.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                hard_errors.append(f"{part_tag}: response file is not valid UTF-8: {exc}")
                continue
            except StoryBatchValidationError as exc:
                hard_errors.append(f"{part_tag}: {exc}")
                continue

            part_response_digests.append((part.part_index, part.binding_sha256, resp_sha256))

            try:
                nonce, csif_body = extract_glossary_envelope(resp_text)
                if nonce != part.generation_nonce:
                    hard_errors.append(
                        f"{part_tag}: GLOSS-SESSION nonce mismatch (expected {part.generation_nonce!r}, got {nonce!r})."
                    )
                    continue
                parsed = parse_canonical_sparse_csif_with_metadata(
                    csif_body,
                    allow_metadata=bool(part.metadata_targets),
                    allow_metadata_only=(len(part.box_targets) == 0),
                    allowed_metadata_fields=[m.field for m in part.metadata_targets]
                    if part.metadata_targets
                    else None,
                )
            except GlossaryError as exc:
                hard_errors.append(f"{part_tag}: {exc}")
                continue

            # 5. Enforce complete coverage & exact exported order (zero missing, zero extra, zero reorder)
            expected_meta_order = tuple(m.field for m in part.metadata_targets)
            if parsed.metadata_order != expected_meta_order:
                hard_errors.append(
                    f"{part_tag}: metadata directive coverage/order mismatch "
                    f"(expected {expected_meta_order!r}, got {parsed.metadata_order!r})."
                )
                continue

            actual_addrs = [b.sparse_address for b in parsed.blocks]
            if actual_addrs != expected_addrs:
                missing_addrs = sorted(set(expected_addrs) - set(actual_addrs))
                extra_addrs = sorted(set(actual_addrs) - set(expected_addrs))
                if missing_addrs or extra_addrs:
                    hard_errors.append(
                        f"{part_tag}: incomplete or unexpected dialogue blocks "
                        f"(missing={missing_addrs}, extra={extra_addrs})."
                    )
                else:
                    hard_errors.append(
                        f"{part_tag}: dialogue blocks are out of ascending exported order "
                        f"(expected {expected_addrs}, got {actual_addrs})."
                    )
                continue

            # 6. Verify Box 0 metadata fields (Part 1) with strict non-blank + exact placeholder retention
            for pm in part_live_meta:
                field_name = pm.descriptor.field
                raw_meta_body = parsed.metadata[field_name]
                try:
                    m_report = engine.verify_and_restore(
                        raw_meta_body,
                        pm.occurrence_ledger,
                        context="dialogue",
                        speaker_evidence=SpeakerEvidence(source="narration"),
                        active_unmasked_terms=pm.active_unmasked_terms,
                        stutter_skips=pm.stutter_skips,
                        source_signature=pm.protected_signature,
                        reject_token_bracket_drift=True,
                    )
                except GlossaryError as exc:
                    hard_errors.append(f"{part_tag} @@!{field_name}: {exc}")
                    continue

                for err in m_report.hard_errors:
                    hard_errors.append(f"{part_tag} @@!{field_name}: {err}")
                for aw in m_report.avoid_warnings:
                    avoid_warnings.append(f"{part_tag} @@!{field_name}: {aw}")

                meta_hard_dropped = False
                for diag in m_report.diagnostics:
                    if diag.severity == "soft_flag":
                        if diag.code == "TOKEN_DROP":
                            # Edge-case policy: Box 0 metadata must never silently drop a canonical token
                            hard_errors.append(
                                f"{part_tag} @@!{field_name}: required Box 0 metadata placeholder dropped ({diag.message})"
                            )
                            meta_hard_dropped = True
                        else:
                            soft_flags.append(
                                SoftFlagFinding(
                                    part_index=part.part_index,
                                    target_kind="metadata",
                                    target_id=field_name,
                                    code=diag.code,
                                    message=diag.message,
                                )
                            )

                if m_report.status == "hard_reject" or m_report.restored_en is None or meta_hard_dropped:
                    continue
                if not m_report.restored_en.strip():
                    hard_errors.append(
                        f"{part_tag} @@!{field_name}: Box 0 metadata response must not be blank."
                    )
                    continue

                restored_metadata[field_name] = m_report.restored_en
                verified_meta_count += 1
                if m_report.restored_en != pm.original_text:
                    changed_meta_count += 1

            # 7. Verify dialogue blocks via shared single-pass `verify_and_restore_sparse_blocks()`
            if part.box_targets and fresh_gen is not None:
                vres = verify_and_restore_sparse_blocks(
                    parsed.blocks,
                    generation=fresh_gen,
                    active_document_lifetime_id=f"verify:{manifest.bundle_id}:{part_tag}",
                    active_configuration_epoch=1,
                    live_targets_by_uid=live_snaps,
                    live_box_count=len(doc.boxes),
                    wrap_fn=None,
                )
                for err in vres.hard_errors:
                    hard_errors.append(f"{part_tag} {err}")
                for aw in vres.avoid_warnings:
                    avoid_warnings.append(f"{part_tag} {aw}")
                for diag in vres.diagnostics:
                    if diag.severity == "soft_flag":
                        target_id = (
                            f"#{diag.box_index + 1}"
                            if diag.box_index is not None
                            else (diag.detail or "box")
                        )
                        soft_flags.append(
                            SoftFlagFinding(
                                part_index=part.part_index,
                                target_kind="box",
                                target_id=target_id,
                                code=diag.code,
                                message=diag.message,
                            )
                        )
                if vres.ok:
                    all_dialogue_candidates.extend(vres.candidates)

        review_sha = compute_review_sha256(
            bundle_id=manifest.bundle_id,
            relative_path=manifest.relative_path,
            source_bundle_sha256=manifest.source_bundle_sha256,
            asset_name=manifest.asset_name,
            asset_path_id=manifest.asset_path_id,
            glossary_sha256=manifest.glossary_sha256,
            part_response_digests=part_response_digests,
            soft_flags=soft_flags,
        )

        if hard_errors:
            status = "hard_reject"
        elif soft_flags:
            status = "soft_flag"
        else:
            status = "pass"

        changed_dialogue = sum(1 for c in all_dialogue_candidates if not c.is_noop)
        rep = BundleVerifyReport(
            bundle_id=manifest.bundle_id,
            relative_path=manifest.relative_path,
            status=status,
            source_bundle_sha256=manifest.source_bundle_sha256,
            asset_name=manifest.asset_name,
            asset_path_id=manifest.asset_path_id,
            glossary_sha256=manifest.glossary_sha256,
            part_count=len(manifest.parts),
            verified_dialogue_count=len(all_dialogue_candidates),
            changed_dialogue_count=changed_dialogue,
            verified_metadata_count=verified_meta_count,
            changed_metadata_count=changed_meta_count,
            hard_errors=tuple(hard_errors),
            soft_flags=tuple(soft_flags),
            avoid_warnings=tuple(avoid_warnings),
            review_sha256=review_sha,
        )
        return VerifiedBundleState(
            report=rep,
            manifest=manifest,
            source_bundle_path=source_bundle_path,
            doc=doc if not hard_errors else None,
            locked_indices=locked_indices,
            dialogue_candidates=tuple(all_dialogue_candidates) if not hard_errors else (),
            restored_metadata=dict(restored_metadata) if not hard_errors else {},
            original_metadata=dict(original_metadata),
        )
    finally:
        bundle_io.dispose_unity_env(loaded.env)


def verify_workpacks(
    pack_dir: Union[str, Path],
    *,
    source_path: Union[str, Path],
    responses_dir: Optional[Union[str, Path]] = None,
    glossary_path: Optional[Union[str, Path]] = None,
    only: Optional[str] = None,
) -> BatchVerifyReport:
    """Verify all responses in a workpack against the live source bundles and pinned glossary snapshot."""
    pack_root, is_batch, loaded_bundles = load_pack_bundles(pack_dir, only=only)
    source_root = normalize_cli_absolute_path(
        source_path, allow_relative=True, must_exist=True, field_name="source_path"
    )
    is_single_file_source = source_root.is_file()
    responses_root: Optional[Path] = None
    if responses_dir is not None:
        responses_root = normalize_cli_absolute_path(
            responses_dir, allow_relative=True, must_exist=True, field_name="responses_dir"
        )
    explicit_glossary_abs: Optional[Path] = None
    if glossary_path is not None:
        explicit_glossary_abs = normalize_cli_absolute_path(
            glossary_path, allow_relative=True, must_exist=True, field_name="glossary_path"
        )

    is_multi_bundle_pack = is_batch and len(loaded_bundles) > 1
    catalogue_cache: Dict[str, ImmutableCatalogue] = {}
    reports: List[BundleVerifyReport] = []
    has_io_error = False
    has_validation_reject = False

    for lb in loaded_bundles:
        try:
            bundle_source = _resolve_bundle_source_path(
                source_root,
                is_single_file_source=is_single_file_source,
                total_selected=len(loaded_bundles),
                manifest=lb.manifest,
            )
            state = verify_bundle_in_process(
                lb,
                source_bundle_path=bundle_source,
                responses_root=responses_root,
                is_multi_bundle_pack=is_multi_bundle_pack,
                explicit_glossary_abs=explicit_glossary_abs,
                catalogue_cache=catalogue_cache,
            )
            reports.append(state.report)
            if state.report.status in ("hard_reject", "soft_flag"):
                has_validation_reject = True
        except StoryBatchIOError as exc:
            has_io_error = True
            reports.append(
                BundleVerifyReport(
                    bundle_id=lb.manifest.bundle_id,
                    relative_path=lb.manifest.relative_path,
                    status="io_error",
                    source_bundle_sha256=lb.manifest.source_bundle_sha256,
                    asset_name=lb.manifest.asset_name,
                    asset_path_id=lb.manifest.asset_path_id,
                    glossary_sha256=lb.manifest.glossary_sha256,
                    part_count=len(lb.manifest.parts),
                    verified_dialogue_count=0,
                    changed_dialogue_count=0,
                    verified_metadata_count=0,
                    changed_metadata_count=0,
                    hard_errors=(str(exc),),
                )
            )
        except StoryBatchValidationError as exc:
            has_validation_reject = True
            reports.append(
                BundleVerifyReport(
                    bundle_id=lb.manifest.bundle_id,
                    relative_path=lb.manifest.relative_path,
                    status="hard_reject",
                    source_bundle_sha256=lb.manifest.source_bundle_sha256,
                    asset_name=lb.manifest.asset_name,
                    asset_path_id=lb.manifest.asset_path_id,
                    glossary_sha256=lb.manifest.glossary_sha256,
                    part_count=len(lb.manifest.parts),
                    verified_dialogue_count=0,
                    changed_dialogue_count=0,
                    verified_metadata_count=0,
                    changed_metadata_count=0,
                    hard_errors=(str(exc),),
                )
            )

    # Exit code precedence: 1 (I/O/runtime) > 2 (validation/review rejection) > 0 (clean pass)
    if has_io_error:
        exit_code = 1
    elif has_validation_reject:
        exit_code = 2
    else:
        exit_code = 0

    return BatchVerifyReport(
        schema_version=VERIFY_SCHEMA_VERSION,
        ok=(exit_code == 0),
        exit_code=exit_code,
        bundles=tuple(reports),
    )
