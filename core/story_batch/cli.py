#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Headless CLI for STORY-BATCH-01 (`python -B -m core.story_batch {extract,export,verify,rebuild}`).

Pure Python stdlib argparse interface. Zero Tk imports; lazy UnityPy only on bundle access.
Exit codes: 0 clean, 2 validation/review rejection, 1 I/O or runtime failure (1 takes precedence).
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, List, Optional, Sequence

from core.glossary_plugin.models import MAX_MICRO_PROMPT_CHARS

from .extract import extract_bundles
from .models import (
    StoryBatchError,
    StoryBatchIOError,
    StoryBatchValidationError,
    normalize_cli_absolute_path,
    read_bounded_bytes,
)
from .rebuild import rebuild_bundles
from .verify import verify_workpacks
from .workpack import export_workpacks

_MAX_HEADER_FILE_BYTES: int = 65_536


def _emit_json(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def _parse_code_list(raw: Optional[str]) -> Sequence[str]:
    if not raw:
        return ()
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -B -m core.story_batch",
        description=(
            "Zero-Tk headless story batch pipeline for Priconne ADV .unity3d bundles "
            "(extract, export workpacks, verify responses, rebuild separate outputs)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # extract
    p_ext = sub.add_parser("extract", help="Extract durable story metadata and dialogue boxes from .unity3d bundles.")
    p_ext.add_argument("--input", required=True, help="Input .unity3d file or directory.")
    p_ext.add_argument("--out", default=None, help="Optional output directory for .extract.json (+ optional CSIF/v2).")
    p_ext.add_argument("--asset-name", default=None, help="Explicit TextAsset m_Name selector for multi-TextAsset bundles.")
    p_ext.add_argument("--emit-jp-csif", action="store_true", help="Also write sparse JP CSIF (.jp.csif.txt).")
    p_ext.add_argument("--emit-v2", action="store_true", help="Also write readable v2 script (.v2.txt).")
    p_ext.add_argument("--overwrite", action="store_true", help="Permit replacing existing extracted files.")
    p_ext.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON to stdout.")

    # export
    p_exp = sub.add_parser("export", help="Export deterministic glossary-masked workpacks and prompts.")
    p_exp.add_argument("--input", required=True, help="Input .unity3d file or directory.")
    p_exp.add_argument("--glossary", required=True, help="Path to Canonical Glossary v3 JSON file.")
    p_exp.add_argument("--out", required=True, help="Output workpack directory.")
    p_exp.add_argument("--asset-name", default=None, help="Explicit TextAsset m_Name selector for multi-TextAsset bundles.")
    p_exp.add_argument("--no-metadata", action="store_true", help="Exclude Box 0 metadata (title/subtitle/summary) from Part 1.")
    p_exp.add_argument("--locked-boxes", default=None, help="Optional sparse locked-boxes JSON sidecar (schema v1).")
    p_exp.add_argument(
        "--require-all-locked-rows",
        action="store_true",
        help="Require --locked-boxes sidecar to contain a row for every discovered bundle.",
    )
    p_exp.add_argument("--max-boxes", type=int, default=60, help="Maximum dialogue boxes per part (default: 60).")
    p_exp.add_argument("--max-chars", type=int, default=12_000, help="Target CSIF character budget per part (default: 12000).")
    p_exp.add_argument(
        "--max-prompt-chars",
        type=int,
        default=MAX_MICRO_PROMPT_CHARS,
        help=f"Maximum glossary micro-prompt characters per part (default: {MAX_MICRO_PROMPT_CHARS}).",
    )
    p_exp.add_argument("--header-file", default=None, help="Optional UTF-8 prompt header file prepended to each part prompt.")
    p_exp.add_argument("--overwrite", action="store_true", help="Permit replacing existing workpack files.")
    p_exp.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON to stdout.")

    # verify
    p_ver = sub.add_parser("verify", help="Verify responses against live source bundles and pinned glossary snapshot.")
    p_ver.add_argument("--pack", required=True, help="Workpack root directory (or single bundle directory).")
    p_ver.add_argument("--source", required=True, help="Original source .unity3d file or directory.")
    p_ver.add_argument("--responses-dir", default=None, help="Optional directory containing part response files.")
    p_ver.add_argument("--glossary", default=None, help="Optional explicit glossary JSON (must match manifest glossary_sha256).")
    p_ver.add_argument("--only", default=None, help="Restrict verification to one bundle_id or relative_path.")
    p_ver.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON to stdout.")

    # rebuild
    p_reb = sub.add_parser("rebuild", help="Re-verify in-process and rebuild verified separate-output .unity3d bundles.")
    p_reb.add_argument("--pack", required=True, help="Workpack root directory (or single bundle directory).")
    p_reb.add_argument("--source", required=True, help="Original source .unity3d file or directory.")
    p_reb.add_argument("--out", required=True, help="Separate output .unity3d file (single bundle) or directory.")
    p_reb.add_argument("--responses-dir", default=None, help="Optional directory containing part response files.")
    p_reb.add_argument("--glossary", default=None, help="Optional explicit glossary JSON (must match manifest glossary_sha256).")
    p_reb.add_argument("--only", default=None, help="Restrict rebuild to one bundle_id or relative_path.")
    p_reb.add_argument("--overwrite", action="store_true", help="Opt-in atomic replace of an existing output bundle.")
    p_reb.add_argument(
        "--accept-soft-flag-codes",
        default=None,
        help="Comma-separated soft-flag codes to accept after review (requires --review-sha256 and single-bundle scope).",
    )
    p_reb.add_argument(
        "--review-sha256",
        default=None,
        help="Per-bundle 64-hex review_sha256 from verify output (requires --accept-soft-flag-codes).",
    )
    p_reb.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON to stdout.")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "extract":
            extracts = extract_bundles(
                args.input,
                out_dir=args.out,
                asset_name=args.asset_name,
                emit_jp_csif=args.emit_jp_csif,
                emit_v2=args.emit_v2,
                overwrite=args.overwrite,
            )
            if args.as_json:
                _emit_json({"ok": True, "count": len(extracts), "bundles": [e.to_dict() for e in extracts]})
            else:
                for ext in extracts:
                    print(
                        f"EXTRACTED {ext.relative_path}: asset={ext.asset_name!r} "
                        f"path_id={ext.asset_path_id} boxes={ext.box_count} "
                        f"multiseg={ext.multisegment_count} sha256={ext.source_bundle_sha256[:12]}"
                    )
            return 0

        if args.command == "export":
            header_text = ""
            if args.header_file:
                hdr_path = normalize_cli_absolute_path(
                    args.header_file, allow_relative=True, must_exist=True, field_name="header_file"
                )
                raw_hdr, _ = read_bounded_bytes(hdr_path, max_bytes=_MAX_HEADER_FILE_BYTES, label="header file")
                try:
                    header_text = raw_hdr.decode("utf-8", errors="strict")
                except UnicodeDecodeError as exc:
                    raise StoryBatchValidationError(f"Header file '{hdr_path}' is not valid UTF-8: {exc}") from exc

            batch = export_workpacks(
                args.input,
                glossary_path=args.glossary,
                out_dir=args.out,
                asset_name=args.asset_name,
                include_metadata=(not args.no_metadata),
                locked_boxes_path=args.locked_boxes,
                require_all_locked_rows=args.require_all_locked_rows,
                max_boxes=args.max_boxes,
                max_chars=args.max_chars,
                max_prompt_chars=args.max_prompt_chars,
                header_text=header_text,
                overwrite=args.overwrite,
            )
            if args.as_json:
                _emit_json(batch.to_dict())
            else:
                print(
                    f"EXPORTED {len(batch.bundles)} bundle(s) -> {args.out} "
                    f"(snapshot={batch.glossary_snapshot_file}, metadata={batch.include_metadata})"
                )
                for b in batch.bundles:
                    print(
                        f"  - {b.relative_path} [{b.bundle_id}]: parts={b.part_count} "
                        f"dialogue={b.dialogue_target_count} metadata={b.metadata_field_count}"
                    )
            return 0

        if args.command == "verify":
            report = verify_workpacks(
                args.pack,
                source_path=args.source,
                responses_dir=args.responses_dir,
                glossary_path=args.glossary,
                only=args.only,
            )
            if args.as_json:
                _emit_json(report.to_dict())
            else:
                for b in report.bundles:
                    print(
                        f"VERIFY {b.status.upper()} {b.relative_path} [{b.bundle_id}]: "
                        f"dialogue={b.verified_dialogue_count} (changed={b.changed_dialogue_count}) "
                        f"meta={b.verified_metadata_count} (changed={b.changed_metadata_count}) "
                        f"soft_flags={len(b.soft_flags)} hard_errors={len(b.hard_errors)}"
                    )
                    if b.soft_flags:
                        codes = ",".join(sorted({f.code for f in b.soft_flags}))
                        print(f"  review_sha256={b.review_sha256} codes={codes}")
                    for err in b.hard_errors:
                        print(f"  ERROR: {err}", file=sys.stderr)
            return report.exit_code

        if args.command == "rebuild":
            codes = _parse_code_list(args.accept_soft_flag_codes)
            report = rebuild_bundles(
                args.pack,
                source_path=args.source,
                out_path=args.out,
                responses_dir=args.responses_dir,
                glossary_path=args.glossary,
                only=args.only,
                overwrite=args.overwrite,
                accept_soft_flag_codes=codes,
                review_sha256=args.review_sha256,
            )
            if args.as_json:
                _emit_json(report.to_dict())
            else:
                for b in report.bundles:
                    print(
                        f"REBUILD {b.status.upper()} {b.relative_path} -> {b.output_path} "
                        f"(dialogue_changed={b.changed_dialogue_count}, meta_changed={b.changed_metadata_count}, "
                        f"reopen_verified={b.reopen_verified}, xu003_clean={b.xu003_clean})"
                    )
                    for err in b.errors:
                        print(f"  ERROR: {err}", file=sys.stderr)
            return report.exit_code

        raise StoryBatchValidationError(f"Unknown command: {args.command!r}")

    except StoryBatchValidationError as exc:
        if getattr(args, "as_json", False):
            _emit_json({"ok": False, "exit_code": 2, "error": str(exc)})
        else:
            print(f"VALIDATION ERROR: {exc}", file=sys.stderr)
        return 2
    except StoryBatchIOError as exc:
        if getattr(args, "as_json", False):
            _emit_json({"ok": False, "exit_code": 1, "error": str(exc)})
        else:
            print(f"IO ERROR: {exc}", file=sys.stderr)
        return 1
    except StoryBatchError as exc:
        code = getattr(exc, "exit_code", 1)
        if getattr(args, "as_json", False):
            _emit_json({"ok": False, "exit_code": code, "error": str(exc)})
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return code
    except Exception as exc:
        if getattr(args, "as_json", False):
            _emit_json({"ok": False, "exit_code": 1, "error": str(exc)})
        else:
            print(f"RUNTIME ERROR: {exc}", file=sys.stderr)
        return 1
