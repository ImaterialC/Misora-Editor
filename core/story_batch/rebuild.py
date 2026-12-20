#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Separate-output bundle rebuilder: in-process re-verify, private scratch copy, DEF-01 reopen, atomic publish.

Zero Tk imports. Zero modifications to `core/bundle_io.py`: patches a private scratch copy
via unmodified `save_bundle_story(..., expected_source_sha256=source_bundle_sha256)`.
"""
from __future__ import annotations

import copy
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple, Union

import core.bundle_io as bundle_io
from core.glossary_plugin.guardrails import format_xu003_summary, scan_story_doc_xu003
from core.glossary_plugin.models import ImmutableCatalogue
from core.story_ast import StoryDocument
from core.story_glossary import (
    _get_box_primary_uid,
    compute_raw_segments_sha256,
    compute_segment_signature,
    stage_glossary_candidates,
)

from .extract import open_bundle_story
from .models import (
    BatchRebuildReport,
    BundleRebuildReport,
    REBUILD_SCHEMA_VERSION,
    SoftFlagFinding,
    StoryBatchError,
    StoryBatchIOError,
    StoryBatchValidationError,
    assert_no_reparse_in_path,
    assert_non_overlapping_paths,
    ensure_safe_directory,
    normalize_cli_absolute_path,
    publish_file_atomic,
    require_sha256,
    validate_safe_relative_path,
    validate_soft_flag_code,
)
from .verify import (
    VerifiedBundleState,
    _resolve_bundle_source_path,
    load_pack_bundles,
    verify_bundle_in_process,
)


def _active_record_tuples(doc: StoryDocument) -> List[Tuple[int, str, List[str]]]:
    removed = set(getattr(doc, "removed_records", set()) or ())
    return [
        (int(r.cmd_id), str(r.cmd_name), list(r.args))
        for r in doc.records
        if getattr(r, "uid", None) not in removed
    ]


def _box_invariance_snapshot(doc: StoryDocument) -> List[Tuple[Optional[int], str, str, Tuple[int, Tuple[int, ...]], str, str]]:
    return [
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


def _stage_verified_document(state: VerifiedBundleState) -> Tuple[StoryDocument, int, int]:
    """Stage verified dialogue candidates and changed Box 0 metadata on a private StoryDocument clone."""
    if state.doc is None:
        raise StoryBatchValidationError("Cannot stage document without a verified in-process StoryDocument.")

    if state.dialogue_candidates:
        try:
            staged_doc, committed_uids = stage_glossary_candidates(
                state.doc,
                state.dialogue_candidates,
                locked_indices=state.locked_indices,
                allow_multisegment=True,
            )
            changed_dialogue_count = len(committed_uids)
        except Exception as exc:
            raise StoryBatchValidationError(f"Staged dialogue apply failed: {exc}") from exc
    else:
        staged_doc = StoryDocument(copy.deepcopy(state.doc.records))
        staged_doc.removed_records = set(state.doc.removed_records)
        staged_doc._rebuild_boxes()
        changed_dialogue_count = 0

    changed_meta = {
        k: v
        for k, v in state.restored_metadata.items()
        if v != state.original_metadata.get(k, "")
    }
    if changed_meta:
        pre_removed = set(staged_doc.removed_records)
        pre_active_uids = {r.uid for r in staged_doc.records if r.uid not in pre_removed}
        pre_boxes = _box_invariance_snapshot(staged_doc)
        expected_meta = dict(staged_doc.get_metadata())
        expected_meta.update(changed_meta)

        staged_doc.set_metadata(
            title=changed_meta.get("title"),
            subtitle=changed_meta.get("subtitle"),
            summary=changed_meta.get("summary"),
        )

        post_removed = set(staged_doc.removed_records)
        post_active_records = [r for r in staged_doc.records if r.uid not in post_removed]
        inserted_records = [r for r in post_active_records if r.uid not in pre_active_uids]
        if len(inserted_records) > len(changed_meta) or len(inserted_records) > 3:
            raise StoryBatchValidationError(
                f"Box 0 set_metadata() inserted unexpected record count ({len(inserted_records)})."
            )
        for ins in inserted_records:
            if ins.cmd_id not in (0, 1, 32):
                raise StoryBatchValidationError(
                    f"Box 0 set_metadata() inserted non-metadata record cmd_id={ins.cmd_id}."
                )
        if staged_doc.get_metadata() != expected_meta:
            raise StoryBatchValidationError("Box 0 set_metadata() post-state did not match expected metadata.")
        if _box_invariance_snapshot(staged_doc) != pre_boxes:
            raise StoryBatchValidationError("Box 0 set_metadata() unexpectedly altered dialogue boxes.")

    xu003_findings = scan_story_doc_xu003(staged_doc, serialized_v2_text=staged_doc.to_v2_text())
    if xu003_findings:
        raise StoryBatchValidationError(
            "XU003 placeholder leak detected in staged document:\n" + format_xu003_summary(xu003_findings)
        )

    return staged_doc, changed_dialogue_count, len(changed_meta)


def _copy_verified_source_to_scratch(
    source_path: Path,
    scratch_path: Path,
    expected_sha256: str,
) -> None:
    """Stream-copy source bundle bytes into private scratch file and verify exact SHA-256."""
    assert_no_reparse_in_path(source_path, must_exist=True)
    h = hashlib.sha256()
    try:
        with open(source_path, "rb") as src_fh, open(scratch_path, "wb") as dst_fh:
            while True:
                chunk = src_fh.read(65536)
                if not chunk:
                    break
                h.update(chunk)
                dst_fh.write(chunk)
            dst_fh.flush()
            try:
                os.fsync(dst_fh.fileno())
            except OSError:
                pass
    except OSError as exc:
        raise StoryBatchIOError(f"Failed copying source bundle to scratch: {exc}") from exc

    actual_sha = h.hexdigest()
    if actual_sha != expected_sha256.lower():
        raise StoryBatchValidationError(
            f"Source bundle '{source_path.name}' changed concurrently during scratch copy "
            f"(expected {expected_sha256}, got {actual_sha})."
        )


def _resolve_bundle_dest_path(
    out_root: Path,
    *,
    single_file_out: bool,
    relative_path: str,
) -> Path:
    if single_file_out:
        return out_root
    clean_rel = validate_safe_relative_path(relative_path, field_name="relative_path")
    dest = out_root.joinpath(*clean_rel.split("/"))
    return assert_no_reparse_in_path(dest, must_exist=False)


def _rebuild_one_verified_bundle(
    state: VerifiedBundleState,
    *,
    dest_path: Path,
    overwrite: bool,
    accepted_soft_flags: Tuple[SoftFlagFinding, ...],
) -> BundleRebuildReport:
    manifest = state.manifest
    source_path = state.source_bundle_path

    # Early non-clobber check before heavy work (atomic create-if-absent still enforced at publish)
    assert_no_reparse_in_path(dest_path, must_exist=False)
    if dest_path.exists():
        if not overwrite:
            raise StoryBatchValidationError(
                f"Output destination already exists (pass --overwrite to replace): '{dest_path}'"
            )
        if dest_path.is_dir():
            raise StoryBatchValidationError(f"Output destination is a directory, not a file: '{dest_path}'")
        try:
            if os.path.samefile(dest_path, source_path):
                raise StoryBatchValidationError(
                    f"Output destination '{dest_path}' is aliased/hardlinked to source bundle '{source_path}'."
                )
        except OSError:
            pass

    staged_doc, changed_dialogue_count, changed_metadata_count = _stage_verified_document(state)
    expected_binary = staged_doc.to_binary()
    expected_reopened = StoryDocument.from_binary(expected_binary)
    expected_records = _active_record_tuples(expected_reopened)
    expected_meta = expected_reopened.get_metadata()
    expected_box_count = len(expected_reopened.boxes)

    ensure_safe_directory(dest_path.parent)
    scratch_dir = Path(tempfile.mkdtemp(prefix=".misora_rebuild_", dir=str(dest_path.parent)))
    try:
        scratch_bundle = scratch_dir / dest_path.name
        _copy_verified_source_to_scratch(
            source_path, scratch_bundle, manifest.source_bundle_sha256
        )

        # Patch private scratch bundle via unmodified core/bundle_io.py:save_bundle_story()
        scratch_loaded = open_bundle_story(
            scratch_bundle, asset_name=manifest.asset_name, verify_roundtrip=False
        )
        try:
            if (
                scratch_loaded.asset_name != manifest.asset_name
                or scratch_loaded.asset_path_id != manifest.asset_path_id
            ):
                raise StoryBatchValidationError("Scratch copy TextAsset identity mismatch.")
            try:
                bundle_io.save_bundle_story(
                    scratch_loaded.env,
                    scratch_loaded.text_asset_obj,
                    staged_doc,
                    scratch_bundle,
                    backup_dir=None,
                    expected_source_sha256=manifest.source_bundle_sha256,
                )
            except bundle_io.ExternalBundleModifiedError as exc:
                raise StoryBatchValidationError(str(exc)) from exc
            except bundle_io.BundleIOError as exc:
                raise StoryBatchIOError(str(exc)) from exc
        finally:
            bundle_io.dispose_unity_env(scratch_loaded.env)

        # Independent DEF-01 binary fixed-point reopen verification in a fresh UnityPy env
        reopened = open_bundle_story(
            scratch_bundle, asset_name=manifest.asset_name, verify_roundtrip=False
        )
        try:
            if (
                reopened.asset_name != manifest.asset_name
                or reopened.asset_path_id != manifest.asset_path_id
            ):
                raise StoryBatchValidationError(
                    "Reopened bundle TextAsset identity mismatch after save."
                )
            if reopened.raw_script_bytes != expected_binary:
                raise StoryBatchValidationError(
                    "Reopened raw script bytes do not match staged_doc.to_binary()."
                )
            if reopened.doc.to_binary() != expected_binary:
                raise StoryBatchValidationError(
                    "DEF-01 binary fixed-point check failed: reopened.to_binary() != staged_doc.to_binary()."
                )
            if _active_record_tuples(reopened.doc) != expected_records:
                raise StoryBatchValidationError(
                    "Reopened active record/argument equality check failed against StoryDocument.from_binary(B)."
                )
            if reopened.doc.get_metadata() != expected_meta:
                raise StoryBatchValidationError("Reopened Box 0 metadata mismatch after save.")
            if len(reopened.doc.boxes) != expected_box_count:
                raise StoryBatchValidationError(
                    f"Reopened box count mismatch ({len(reopened.doc.boxes)} != {expected_box_count})."
                )
            reopen_xu003 = scan_story_doc_xu003(
                reopened.doc, serialized_v2_text=reopened.doc.to_v2_text()
            )
            if reopen_xu003:
                raise StoryBatchValidationError(
                    "XU003 leak detected in reopened bundle:\n" + format_xu003_summary(reopen_xu003)
                )
            out_sha256 = reopened.fingerprint.sha256
            out_size = reopened.fingerprint.size
        finally:
            bundle_io.dispose_unity_env(reopened.env)

        # Independently verify original source bundle was untouched & unmodified
        try:
            src_post_fp = bundle_io.compute_file_fingerprint(source_path)
        except Exception as exc:
            raise StoryBatchIOError(
                f"Failed post-staging fingerprint check on source bundle '{source_path}': {exc}"
            ) from exc
        if src_post_fp.sha256 != manifest.source_bundle_sha256:
            raise StoryBatchValidationError(
                f"Original source bundle '{source_path.name}' changed during rebuild; aborting publish."
            )

        # Atomic publish (create-if-absent by default; pre-replace stat check on --overwrite)
        publish_file_atomic(
            scratch_bundle,
            dest_path,
            overwrite=overwrite,
            forbidden_samefile_path=source_path,
        )

        return BundleRebuildReport(
            bundle_id=manifest.bundle_id,
            relative_path=manifest.relative_path,
            status="rebuilt",
            source_bundle_sha256=manifest.source_bundle_sha256,
            output_path=str(dest_path),
            output_bundle_sha256=out_sha256,
            output_bundle_size=out_size,
            changed_dialogue_count=changed_dialogue_count,
            changed_metadata_count=changed_metadata_count,
            xu003_clean=True,
            reopen_verified=True,
            accepted_soft_flags=accepted_soft_flags,
            review_sha256=state.report.review_sha256,
            errors=(),
        )
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)


def rebuild_bundles(
    pack_dir: Union[str, Path],
    *,
    source_path: Union[str, Path],
    out_path: Union[str, Path],
    responses_dir: Optional[Union[str, Path]] = None,
    glossary_path: Optional[Union[str, Path]] = None,
    only: Optional[str] = None,
    overwrite: bool = False,
    accept_soft_flag_codes: Sequence[str] = (),
    review_sha256: Optional[str] = None,
) -> BatchRebuildReport:
    """Re-verify workpack responses in-process and rebuild separate output `.unity3d` bundles."""
    pack_root, is_batch, loaded_bundles = load_pack_bundles(pack_dir, only=only)
    source_root = normalize_cli_absolute_path(
        source_path, allow_relative=True, must_exist=True, field_name="source_path"
    )
    out_root = normalize_cli_absolute_path(
        out_path, allow_relative=True, must_exist=False, field_name="out_path"
    )
    assert_non_overlapping_paths(source_root, out_root, label_a="source", label_b="out")
    assert_non_overlapping_paths(pack_root, out_root, label_a="pack_dir", label_b="out")

    responses_root: Optional[Path] = None
    if responses_dir is not None:
        responses_root = normalize_cli_absolute_path(
            responses_dir, allow_relative=True, must_exist=True, field_name="responses_dir"
        )
        assert_non_overlapping_paths(responses_root, out_root, label_a="responses_dir", label_b="out")

    explicit_glossary_abs: Optional[Path] = None
    if glossary_path is not None:
        explicit_glossary_abs = normalize_cli_absolute_path(
            glossary_path, allow_relative=True, must_exist=True, field_name="glossary_path"
        )

    # Validate review-digest-bound soft-flag acceptance flags
    clean_accept_codes = tuple(sorted({validate_soft_flag_code(c) for c in accept_soft_flag_codes if c.strip()}))
    has_accept_codes = bool(clean_accept_codes)
    has_review_digest = review_sha256 is not None and bool(review_sha256.strip())
    if has_accept_codes != has_review_digest:
        raise StoryBatchValidationError(
            "--accept-soft-flag-codes and --review-sha256 must be provided together."
        )
    norm_review_digest: Optional[str] = None
    if has_review_digest:
        norm_review_digest = require_sha256(review_sha256, "review_sha256")
        if len(loaded_bundles) != 1:
            raise StoryBatchValidationError(
                "Soft-flag acceptance (--accept-soft-flag-codes + --review-sha256) is restricted "
                "to a single bundle; pass --only <bundle_id_or_relative_path>."
            )

    is_single_file_source = source_root.is_file()
    single_file_out = (
        len(loaded_bundles) == 1
        and out_root.suffix.lower() == ".unity3d"
        and not out_root.is_dir()
    )
    is_multi_bundle_pack = is_batch and len(loaded_bundles) > 1
    catalogue_cache: Dict[str, ImmutableCatalogue] = {}

    reports: List[BundleRebuildReport] = []
    has_io_error = False
    has_validation_reject = False

    # Serial per-bundle processing (never concurrent)
    for lb in loaded_bundles:
        dest_path = _resolve_bundle_dest_path(
            out_root, single_file_out=single_file_out, relative_path=lb.manifest.relative_path
        )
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

            if state.report.status == "hard_reject":
                has_validation_reject = True
                reports.append(
                    BundleRebuildReport(
                        bundle_id=lb.manifest.bundle_id,
                        relative_path=lb.manifest.relative_path,
                        status="rejected",
                        source_bundle_sha256=lb.manifest.source_bundle_sha256,
                        output_path=str(dest_path),
                        review_sha256=state.report.review_sha256,
                        errors=state.report.hard_errors,
                    )
                )
                continue

            accepted_flags: Tuple[SoftFlagFinding, ...] = ()
            if state.report.status == "soft_flag":
                present_codes = sorted({f.code for f in state.report.soft_flags})
                if not has_review_digest or norm_review_digest != state.report.review_sha256:
                    has_validation_reject = True
                    reports.append(
                        BundleRebuildReport(
                            bundle_id=lb.manifest.bundle_id,
                            relative_path=lb.manifest.relative_path,
                            status="rejected",
                            source_bundle_sha256=lb.manifest.source_bundle_sha256,
                            output_path=str(dest_path),
                            review_sha256=state.report.review_sha256,
                            errors=(
                                f"Soft-flag review required (codes={','.join(present_codes)}, "
                                f"review_sha256={state.report.review_sha256}); pass matching "
                                "--accept-soft-flag-codes and --review-sha256 after human review.",
                            ),
                        )
                    )
                    continue
                unaccepted = sorted(set(present_codes) - set(clean_accept_codes))
                if unaccepted:
                    has_validation_reject = True
                    reports.append(
                        BundleRebuildReport(
                            bundle_id=lb.manifest.bundle_id,
                            relative_path=lb.manifest.relative_path,
                            status="rejected",
                            source_bundle_sha256=lb.manifest.source_bundle_sha256,
                            output_path=str(dest_path),
                            review_sha256=state.report.review_sha256,
                            errors=(
                                f"Unaccepted soft-flag code(s): {','.join(unaccepted)} "
                                f"(provided: {','.join(clean_accept_codes)}).",
                            ),
                        )
                    )
                    continue
                accepted_flags = state.report.soft_flags

            rep = _rebuild_one_verified_bundle(
                state,
                dest_path=dest_path,
                overwrite=overwrite,
                accepted_soft_flags=accepted_flags,
            )
            reports.append(rep)
        except StoryBatchIOError as exc:
            has_io_error = True
            reports.append(
                BundleRebuildReport(
                    bundle_id=lb.manifest.bundle_id,
                    relative_path=lb.manifest.relative_path,
                    status="io_error",
                    source_bundle_sha256=lb.manifest.source_bundle_sha256,
                    output_path=str(dest_path),
                    errors=(str(exc),),
                )
            )
        except StoryBatchValidationError as exc:
            has_validation_reject = True
            reports.append(
                BundleRebuildReport(
                    bundle_id=lb.manifest.bundle_id,
                    relative_path=lb.manifest.relative_path,
                    status="rejected",
                    source_bundle_sha256=lb.manifest.source_bundle_sha256,
                    output_path=str(dest_path),
                    errors=(str(exc),),
                )
            )

    if has_io_error:
        exit_code = 1
    elif has_validation_reject:
        exit_code = 2
    else:
        exit_code = 0

    return BatchRebuildReport(
        schema_version=REBUILD_SCHEMA_VERSION,
        ok=(exit_code == 0),
        exit_code=exit_code,
        bundles=tuple(reports),
    )
