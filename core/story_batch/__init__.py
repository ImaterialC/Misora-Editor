#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zero-Tk headless story batch pipeline and Python API (`STORY-BATCH-01`).

Pure Python with lazy UnityPy via unmodified `core/bundle_io.py`. Importing this
package never imports `tkinter`, `misora`, `ui`, or `UnityPy`.
"""
from __future__ import annotations

from .extract import (
    LoadedBundleStory,
    build_story_extract,
    discover_unity3d_bundles,
    extract_bundles,
    inspect_metadata_records,
    open_bundle_story,
)
from .models import (
    BATCH_MANIFEST_SCHEMA_VERSION,
    BatchBundleEntry,
    BatchRebuildReport,
    BatchVerifyReport,
    BatchWorkpackManifest,
    BundleRebuildReport,
    BundleVerifyReport,
    EXTRACT_SCHEMA_VERSION,
    ExtractedBox,
    LOCK_SCHEMA_VERSION,
    MULTISEGMENT_POLICY,
    REBUILD_SCHEMA_VERSION,
    SoftFlagFinding,
    StoryBatchError,
    StoryBatchIOError,
    StoryBatchValidationError,
    StoryExtract,
    StoryWorkpackManifest,
    VERIFY_SCHEMA_VERSION,
    WORKPACK_SCHEMA_VERSION,
    WorkpackBoxTarget,
    WorkpackMetadataTarget,
    WorkpackPartManifest,
    compute_binding_sha256,
    compute_review_sha256,
)
from .rebuild import rebuild_bundles
from .verify import verify_workpacks
from .workpack import (
    LockedBundleSpec,
    PreparedMetadataTarget,
    export_workpacks,
    load_locked_boxes_file,
    prepare_metadata_targets,
)

__all__ = [
    "BATCH_MANIFEST_SCHEMA_VERSION",
    "BatchBundleEntry",
    "BatchRebuildReport",
    "BatchVerifyReport",
    "BatchWorkpackManifest",
    "BundleRebuildReport",
    "BundleVerifyReport",
    "EXTRACT_SCHEMA_VERSION",
    "ExtractedBox",
    "LOCK_SCHEMA_VERSION",
    "LoadedBundleStory",
    "LockedBundleSpec",
    "MULTISEGMENT_POLICY",
    "PreparedMetadataTarget",
    "REBUILD_SCHEMA_VERSION",
    "SoftFlagFinding",
    "StoryBatchError",
    "StoryBatchIOError",
    "StoryBatchValidationError",
    "StoryExtract",
    "StoryWorkpackManifest",
    "VERIFY_SCHEMA_VERSION",
    "WORKPACK_SCHEMA_VERSION",
    "WorkpackBoxTarget",
    "WorkpackMetadataTarget",
    "WorkpackPartManifest",
    "build_story_extract",
    "compute_binding_sha256",
    "compute_review_sha256",
    "discover_unity3d_bundles",
    "export_workpacks",
    "extract_bundles",
    "inspect_metadata_records",
    "load_locked_boxes_file",
    "open_bundle_story",
    "prepare_metadata_targets",
    "rebuild_bundles",
    "verify_workpacks",
]
