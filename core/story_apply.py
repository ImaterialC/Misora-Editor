"""Local-only installation transactions. No code or paths from returned jobs."""
import json
import logging
import os
import time
import re
import shutil
import stat
import tempfile
from pathlib import Path

from . import continuation_box
from .boot_guard import application_directory
from .bundle_io import save_bundle_story
from .lipsync_others import is_placeholder_lines, save_bundle_lipsync
from .story_family import ADV, LIPSYNC, MOVIE, family_for
from .story_files import (
    StoryError,
    StoryValidationError,
    assert_no_reparse_in_path,
    ensure_safe_directory,
    fsync_directory_best_effort,
    publish_file_atomic,
    write_bytes_atomic,
)
from .story_packet import identity, opened
from .story_worker import digest, read, save, unique
from .subtitle_doc import capture_subtitle_snapshot
from .subtitle_io import save_bundle_subtitle


def wrapper(enabled):
    if not enabled:
        return lambda text: text
    from .word_wrap import wrap_text
    try:
        from PIL import ImageFont
        root = Path(__file__).resolve().parents[1]
        for folder in (root / "assets" / "fonts", root / "fonts"):
            try:
                font = ImageFont.truetype(str(folder / "Nunito-Bold.ttf"), 32)
                break
            except OSError:
                continue
        else:
            font = ImageFont.truetype("Nunito-Bold.ttf", 32)
    except (OSError, ImportError) as exc:
        raise ValueError("word_wrap needs Pillow and Nunito-Bold.ttf in assets/fonts/ or installed") from exc

    def measure(text):
        return round(font.getlength(text))

    width = measure(("1234567890" * 6)[:54])
    return lambda text: wrap_text(text, measure, width, reflow_existing_breaks=False).wrapped_text


def inject(doc, addresses, restored, wrap):
    """Edit only bound arguments and retain even mixed native break sequences.

    Returns the set of modified dialogue/narration record UIDs so optional
    PA-04 auto-insert box splitting knows which boxes changed.
    """
    from .story_qc import glued_adv_boundaries

    source_by_slot = {}
    for field in addresses:
        parts = field["parts"].copy()
        for offset, value in field.get("auto", {}).items():
            parts[int(offset)] = value
        for offset, key in field["ids"].items():
            value = restored[key]
            if field["role"] in ("dialogue", "narration"):
                value = wrap(value).replace("\n", doc.break_char)
            parts[int(offset)] = value
        for row in field["rows"]:
            rec = doc.records[row]
            args = rec.args
            if args[field["arg"]] != "".join(field["parts"]):
                raise ValueError("source address changed")
            args[field["arg"]] = "".join(parts)
            if field["role"] in ("dialogue", "narration"):
                if field["ids"] or field.get("auto"):
                    source_by_slot[rec.uid, field["arg"]] = "".join(field["parts"])
    for _, left, i, right, j, _ in glued_adv_boundaries(doc, source_by_slot):
        if (left.uid, i) in source_by_slot:
            left.args[i] += " "
        else:
            # Only the right argument was bound. Never enlist its neighbor.
            right.args[j] = " " + right.args[j]
    return {uid for uid, _ in source_by_slot}


def _normalize_box_lines(text: str, break_char: str) -> str:
    if not text:
        return ""
    if break_char and break_char != "\n":
        text = text.replace(break_char, "\n")
    return text.replace("\\n", "\n")


def apply_auto_insert_boxes(doc, modified_uids=None, *, max_lines: int = 3, skipped_out: list | None = None) -> int:
    """Split >max_lines modified ADV dialogue/narration boxes into PA-04 continuation boxes.

    Processes candidate boxes in strict reverse ``box_idx`` order so earlier indices
    stay valid. Skips Box 0, multi-segment boxes, and boxes adjacent to PA-04 ADV
    control-flow hazards without corrupting ``doc``, optionally reporting skipped
    overflow boxes via ``skipped_out`` so callers never silently hide unsplit boxes.
    """
    from .word_wrap import split_wrapped_lines_into_boxes

    doc._rebuild_boxes()
    if not doc.boxes:
        return 0
    limit = max(1, int(max_lines))
    candidates: list[tuple[int, list[str]]] = []
    for box_idx, box in enumerate(doc.boxes):
        if len(box.segs) != 1:
            if skipped_out is not None:
                if modified_uids is None or any(seg.record.uid in modified_uids for seg in box.segs):
                    combined = "".join(
                        seg.record.args[1 if seg.record.cmd_name == "print" else 0]
                        for seg in box.segs
                        if (seg.record.cmd_name == "print" and len(seg.record.args) >= 2)
                        or (seg.record.cmd_name == "tag" and len(seg.record.args) >= 1)
                    )
                    if len(split_wrapped_lines_into_boxes(_normalize_box_lines(combined, doc.break_char), max_lines=limit)) > 1:
                        skipped_out.append((box_idx + 1, "PA04_SPLIT_SKIPPED_MULTISEG"))
            continue
        rec = box.segs[0].record
        if modified_uids is not None and rec.uid not in modified_uids:
            continue
        if continuation_box.is_continuation_record(rec):
            continue
        if rec.cmd_name == "print" and len(rec.args) >= 2:
            raw_text = rec.args[1]
        elif rec.cmd_name == "tag" and len(rec.args) >= 1:
            raw_text = rec.args[0]
        else:
            continue
        norm_text = _normalize_box_lines(raw_text, doc.break_char)
        chunks = split_wrapped_lines_into_boxes(norm_text, max_lines=limit)
        if len(chunks) <= 1:
            continue
        if continuation_box.scan_continuation_hazards(doc, box_idx):
            if skipped_out is not None:
                skipped_out.append((box_idx + 1, "PA04_SPLIT_SKIPPED_HAZARD"))
            continue
        candidates.append((box_idx, chunks))

    inserted_total = 0
    for box_idx, chunks in sorted(candidates, key=lambda pair: pair[0], reverse=True):
        try:
            _split_box(doc, box_idx, chunks)
        except (ValueError, IndexError, RuntimeError):
            continue
        inserted_total += len(chunks) - 1
    return inserted_total


@continuation_box._atomic_structure
def _split_box(doc, box_idx, chunks):
    src_rec = doc.boxes[box_idx].segs[0].record
    text_arg_idx = 1 if src_rec.cmd_name == "print" else 0
    src_rec.args[text_arg_idx] = chunks[0].replace("\n", doc.break_char)
    prev_idx = box_idx
    for chunk in chunks[1:]:
        new_idx = continuation_box.insert_continuation_box(doc, prev_idx)
        new_rec = doc.boxes[new_idx].segs[0].record
        new_arg_idx = 1 if new_rec.cmd_name == "print" else 0
        new_rec.args[new_arg_idx] = chunk.replace("\n", doc.break_char)
        prev_idx = new_idx
    doc._rebuild_boxes()


def patch_rows(loaded, family, addresses, restored):
    doc = loaded.doc
    snapshot = capture_subtitle_snapshot(doc) if family is MOVIE else None
    for field in addresses:
        index, = field["rows"]
        if field["role"] != family.name or type(index) is not int or index < 0:
            raise ValueError("invalid narrative address")
        parts = field["parts"].copy()
        for offset, value in field.get("auto", {}).items():
            parts[int(offset)] = value
        for offset, key in field["ids"].items():
            parts[int(offset)] = restored[key]
        original, text = "".join(field["parts"]), "".join(parts)
        if family is LIPSYNC:
            record = doc.all_records[index]
            if not record.is_translatable or record.lines != original or is_placeholder_lines(text):
                raise ValueError(f"invalid LipSync edit at row {index}")
            # Display conversion normalizes mixed separators. Retain the exact raw delimiters.
            record.lines = text
        else:
            if doc.rows[index].text != original:
                raise ValueError(f"subtitle source changed at row {index}")
            doc.set_row_text(index, text)
    if snapshot is not None:
        # Group by original text even when translations of siblings differ.
        return [{"row": d.index, "flags": d.flags, "chars": doc.rows[d.index].char_count,
                     "cps": d.cps, "duration": d.duration, "repeat_group": d.repeat_siblings[0]
                     if len(d.repeat_siblings) > 1 else None}
                for d in doc.analyze_row_diagnostics(snapshot)]


def rebuild(source, scratch, binding, addresses, restored, wrap, *, sid=None,
            auto_insert_box: bool = False, return_continuation_doc: bool = False,
            wrap_enabled: bool | None = None):
    from . import story_qc

    shutil.copyfile(source, scratch)
    family = family_for(sid) if sid is not None else ADV
    expected_texts: dict[int, str] | None = None
    expected_timings: list[tuple[float, float]] | None = None
    artificial_rec_indices: frozenset[int] | None = None
    synth_breaker_indices: frozenset[int] | None = None
    with opened(scratch, family, sid, asset_name=binding["asset"]) as loaded:
        if any(binding[k] != v for k, v in identity(loaded).items()):
            raise ValueError("source or asset changed")
        doc = loaded.doc
        if family is not ADV:
            if family is MOVIE:
                expected_timings = [(r.start, r.end) for r in doc.rows]
            diagnostics = patch_rows(loaded, family, addresses, restored)
            if family is LIPSYNC:
                expected_texts = {f["rows"][0]: doc.all_records[f["rows"][0]].lines for f in addresses}
            else:
                expected_texts = {f["rows"][0]: doc.rows[f["rows"][0]].text for f in addresses}
            writer = save_bundle_lipsync if family is LIPSYNC else save_bundle_subtitle
            writer(loaded.env, loaded.mb_obj, doc, scratch, expected_source_sha256=binding["sha"])
        else:
            diagnostics = None
            layout = [(b.kind, len(b.segs)) for b in doc.boxes]
            modified_uids = inject(doc, addresses, restored, wrap)
            artificial_rec_indices = synth_breaker_indices = frozenset()
            inserted_boxes = 0
            skipped_splits: list[tuple[int, str]] = []
            if auto_insert_box:
                inserted_boxes = apply_auto_insert_boxes(
                    doc, modified_uids, max_lines=3, skipped_out=skipped_splits
                )
                if skipped_splits:
                    logging.getLogger("misora.story_apply").warning(
                        "PA-04 auto_insert_box skipped %d overflow box(es) in %s: %s",
                        len(skipped_splits),
                        sid or binding.get("file", ""),
                        ", ".join(f"box#{b}:{code}" for b, code in skipped_splits[:5]),
                    )
            if inserted_boxes > 0:
                art_descs, synth_brks = continuation_box.build_artificial_box_descriptors(doc, is_bundle=True)
                artificial_rec_indices = frozenset(d["record_idx"] for d in art_descs)
                synth_breaker_indices = frozenset(b["record_idx"] for b in synth_brks)
            expected_layout = [(b.kind, len(b.segs)) for b in doc.boxes] if inserted_boxes else layout
            binary = doc.to_binary()
            save_bundle_story(loaded.env, loaded.text_asset_obj, doc, scratch, backup_dir=None,
                              expected_source_sha256=binding["sha"])

    # Mandatory Check 1 (Compiled Bundle Health) + Check 2b (Post-Compile Linebreak Compliance)
    # across ALL 3 families (ADV, LipSync, Movie) before installation.
    eff_wrap = bool(wrap_enabled) if wrap_enabled is not None else (
        family is ADV and wrap("A " * 40) != ("A " * 40)
    )
    qc_errors, _qc_warnings = story_qc.check_compiled_bundle_health(
        scratch,
        family,
        sid or binding.get("file", ""),
        binding,
        addresses,
        restored,
        wrap_enabled=eff_wrap,
        auto_insert_box=bool(auto_insert_box and family is ADV),
        expected_layout=expected_layout if family is ADV else None,
        expected_binary=binary if family is ADV else None,
        expected_texts=expected_texts,
        expected_timings=expected_timings,
        artificial_rec_indices=artificial_rec_indices if family is ADV else None,
        synth_breaker_indices=synth_breaker_indices if family is ADV else None,
    )
    if qc_errors:
        summary = "; ".join(f"[{e.code}] {e.message}" for e in qc_errors[:3])
        raise ValueError(f"Post-compile health/QC check failed: {summary}")
    if family is not ADV:
        return diagnostics
    if return_continuation_doc and inserted_boxes > 0:
        return doc
    return None


def default_artificial_box_registry() -> Path:
    return application_directory() / "misora_artificial_boxes.json"


def install(sid, source, output, binding, addresses, restored, wrap, journal, occupied,
            *, report_movie=None, run_id=None, auto_insert_box: bool = False,
            registry_path: Path | None = None, wrap_enabled: bool | None = None):
    family = family_for(sid)
    dest = output / family.filename(sid)
    ensure_safe_directory(output)
    with tempfile.TemporaryDirectory(dir=output, prefix=".stage-") as tmp:
        scratch = Path(tmp) / source.name
        rebuild_kw = {"wrap_enabled": bool(wrap_enabled)} if wrap_enabled is not None else {}
        if auto_insert_box and family is ADV:
            result = rebuild(source, scratch, binding, addresses, restored, wrap, sid=sid,
                             auto_insert_box=True, return_continuation_doc=True,
                             **rebuild_kw)
            diagnostics, continuation_doc = None, result
        else:
            diagnostics = rebuild(source, scratch, binding, addresses, restored, wrap, sid=sid,
                                  **rebuild_kw)
            continuation_doc = None
        if report_movie is not None:
            report_movie(diagnostics)
        if occupied() or digest(source.read_bytes()) != binding["sha"]:
            raise ValueError("installed elsewhere or source changed")
        final_sha = digest(scratch.read_bytes())
        receipt = {"sha": final_sha, "file": dest.name, "state": "pending",
                   "sid": str(sid), "source_sha": binding["sha"]}
        if run_id is not None:
            receipt["run"] = str(run_id)
        if continuation_doc is not None:
            boxes, breakers = continuation_box.build_artificial_box_descriptors(continuation_doc, is_bundle=True)
            receipt["pa04"] = {"boxes": boxes, "synth_breakers": breakers}
        publish_install(scratch, dest, journal, receipt, registry_path=registry_path)


def publish_install(scratch, dest, journal, receipt, *, registry_path=None):
    """Both publishers run under the workflow lock. Never replace unresolved intent."""
    sid = receipt["sid"]
    run, source = receipt.get("run"), receipt["source_sha"]
    if _receipt_destination(sid, dest.parent, receipt, run, source) != dest:
        raise ValueError("unexpected installation destination")
    status, _ = reconcile_pending_receipt(sid, dest.parent, journal, expected_run=run,
                                          expected_source_sha=source, registry_path=registry_path)
    if status not in ("missing", "cleared_unpublished"):
        raise ValueError(f"existing installation receipt: {status}")
    save(journal, receipt)
    try:
        publish_file_atomic(scratch, dest, overwrite=False)
    except StoryValidationError as exc:
        if isinstance(exc.__cause__, FileExistsError):
            save(journal, receipt | {"state": "blocked"})
        raise
    _finish_install(dest, journal, receipt, registry_path)


def _finish_install(dest, journal, receipt, registry_path):
    if not _matches_output(assert_no_reparse_in_path(dest, must_exist=True), receipt):
        raise ValueError("installation changed")
    if "pa04" in receipt:
        path = assert_no_reparse_in_path(Path(registry_path or default_artificial_box_registry()))
        _merge_pa04(path, dest, receipt["sha"], receipt["pa04"])
        if not _matches_output(dest, receipt):
            raise ValueError("installation changed during registry update")
    save(journal, receipt | {"state": "installed"})


def _merge_pa04(path, dest, sha, intent):
    # Desktop's tolerant loader would turn a corrupt registry into an empty one.
    schema = continuation_box.ARTIFICIAL_BOX_REGISTRY_SCHEMA
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raw = None
    data = (json.loads(raw, object_pairs_hook=unique) if raw is not None
            else {"schema_version": schema, "entries": {}})
    if (not isinstance(data, dict) or data.get("schema_version") != schema
            or not isinstance(data.get("entries"), dict)):
        raise ValueError("invalid PA-04 registry")
    entries = data["entries"]
    if sha not in entries:
        entries[sha] = dict(intent, is_bundle=True, source_path=str(dest), updated_at=time.time())
        ensure_safe_directory(path.parent)
        write_bytes_atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode(),
                           expected_dest_sha256=digest(raw) if raw is not None else None,
                           must_exist=raw is not None)
    verified = json.loads(path.read_bytes(), object_pairs_hook=unique)
    entry = verified["entries"][sha]
    if (not isinstance(entry, dict) or entry.get("is_bundle") is not True
            or any(entry.get(k) != v for k, v in intent.items())):
        raise ValueError("conflicting PA-04 registry entry")


def _validate_pa04(intent):
    def index(value):
        return type(value) is int and value >= 0

    if (not isinstance(intent, dict) or set(intent) != {"boxes", "synth_breakers"}
            or not isinstance(intent["boxes"], list) or not intent["boxes"]
            or not isinstance(intent["synth_breakers"], list)):
        raise ValueError("invalid PA-04 intent")
    boxes, records = set(), set()
    for box in intent["boxes"]:
        if (not isinstance(box, dict) or set(box) != {
                "box_idx", "parent_box_idx", "record_idx", "kind", "speaker", "text_sha256", "extra_args"}
                or not index(box["box_idx"]) or box["box_idx"] in boxes
                or not index(box["parent_box_idx"]) or box["parent_box_idx"] != box["box_idx"] - 1
                or not index(box["record_idx"]) or box["record_idx"] in records
                or box["kind"] not in ("print", "tag") or not isinstance(box["speaker"], str)
                or not isinstance(box["text_sha256"], str) or not _SHA.fullmatch(box["text_sha256"])
                or not isinstance(box["extra_args"], list)
                or not all(isinstance(a, str) for a in box["extra_args"])):
            raise ValueError("invalid PA-04 box")
        boxes.add(box["box_idx"])
        records.add(box["record_idx"])
    for item in intent["synth_breakers"]:
        if (not isinstance(item, dict) or set(item) != {"record_idx", "owner_box_idx"}
                or not index(item["record_idx"]) or item["record_idx"] in records
                or not index(item["owner_box_idx"]) or item["owner_box_idx"] not in boxes):
            raise ValueError("invalid PA-04 breaker")
        records.add(item["record_idx"])


_SHA = re.compile(r"[0-9a-fA-F]{64}")
_LEGACY_KEYS = {"sha", "file", "state"}
_BOUND_KEYS = _LEGACY_KEYS | {"sid", "source_sha"}


def _receipt_destination(sid, output, receipt, expected_run, expected_source_sha, *,
                         require_provenance: bool = False):
    leaf = family_for(sid).filename(sid)
    if (not isinstance(receipt, dict)
            or set(receipt) not in (_LEGACY_KEYS, _BOUND_KEYS, _BOUND_KEYS | {"run"},
                                    _BOUND_KEYS | {"pa04"}, _BOUND_KEYS | {"run", "pa04"})
            or receipt["file"] != leaf or not isinstance(receipt["sha"], str)
            or not _SHA.fullmatch(receipt["sha"])
            or receipt["state"] not in ("pending", "installed", "undone", "blocked", "undo_pending")):
        raise ValueError("invalid receipt or output filename")
    if "pa04" in receipt:
        if family_for(sid) is not ADV:
            raise ValueError("unexpected PA-04 intent")
        _validate_pa04(receipt["pa04"])
    scoped = require_provenance or expected_run is not None or expected_source_sha is not None
    if scoped and ("sid" not in receipt or (expected_run is not None and "run" not in receipt)):
        raise ValueError("missing receipt provenance")
    if "sid" in receipt:
        source = receipt["source_sha"]
        if (receipt["sid"] != sid or not isinstance(source, str) or not _SHA.fullmatch(source)
                or (expected_source_sha is not None and source != expected_source_sha)):
            raise ValueError("receipt source binding mismatch")
    if "run" in receipt and (not isinstance(receipt["run"], str) or not receipt["run"].strip()
                             or (expected_run is not None and receipt["run"] != expected_run)):
        raise ValueError("receipt run mismatch")
    return assert_no_reparse_in_path(output / leaf, must_exist=False)


def _matches_output(dest, receipt):
    info = os.lstat(dest)
    return (stat.S_ISREG(info.st_mode) and info.st_size > 0
            and digest(dest.read_bytes()) == receipt["sha"].lower())


def _inspect(sid, output, journal, expected_run, expected_source_sha):
    # Keep the exact receipt we inspected for any subsequent locked transition.
    dest = None
    try:
        assert_no_reparse_in_path(journal)
        try:
            os.lstat(journal)
        except FileNotFoundError:
            return "missing", None, "", None
        receipt = read(journal)
        dest = _receipt_destination(sid, output, receipt, expected_run, expected_source_sha)
        state = receipt["state"]
        if state == "undone":
            return state, dest, "", receipt
        if state in ("blocked", "pending", "undo_pending"):
            try:
                os.lstat(dest)
            except FileNotFoundError:
                if state == "blocked":
                    return "recoverable_clear", dest, "collision cleared", receipt
                if state == "undo_pending":
                    return "recoverable_clear", dest, "interrupted undo after unlink", receipt
                return "recoverable_clear", dest, "interrupted before publish", receipt
            if state == "blocked":
                return "conflict_blocked", dest, "publish collision blocked", receipt
            if _matches_output(dest, receipt):
                if state == "undo_pending":
                    return "recoverable_undo", dest, "interrupted undo before unlink", receipt
                return "recoverable_promote", dest, "interrupted after publish", receipt
            return "conflict_blocked", dest, f"{state} receipt conflicts with destination", receipt
        if dest.is_file() and _matches_output(dest, receipt):
            return "installed", dest, "", receipt
        return "conflict_blocked", dest, "ownership uncertain, missing or edited", receipt
    except (StoryError, OSError, ValueError) as exc:
        return "conflict_blocked", dest, str(exc), None


def inspect_receipt(sid, output, journal, *, expected_run=None, expected_source_sha=None):
    """Classify ownership without changing the journal or output."""
    status, dest, reason, _ = _inspect(sid, output, journal, expected_run, expected_source_sha)
    return status, dest, reason


def reconcile_pending_receipt(sid, output, journal, *, expected_run=None, expected_source_sha=None,
                              for_undo=False, registry_path=None):
    """Recover interrupted publish or undo under the caller's workflow lock."""
    status, dest, _, receipt = _inspect(sid, output, journal, expected_run, expected_source_sha)
    if status == "recoverable_promote" or (status == "recoverable_undo" and not for_undo):
        _finish_install(dest, journal, receipt, registry_path)
        return "promoted", dest
    if status == "recoverable_undo":
        dest.unlink()
        fsync_directory_best_effort(dest.parent)
    if status in ("recoverable_clear", "recoverable_undo"):
        save(journal, receipt | {"state": "undone"})
        return "cleared_unpublished", dest
    return {"installed": "already_installed", "undone": "cleared_unpublished"}.get(status, status), dest


def owned_output(sid, output, receipt, *, expected_run=None, expected_source_sha=None):
    """Verify the same ownership evidence for repeated apply and undo."""
    dest = _receipt_destination(sid, output, receipt, expected_run, expected_source_sha)
    if receipt["state"] != "installed" or not dest.is_file() or not _matches_output(dest, receipt):
        raise ValueError("ownership uncertain, missing or edited")
    return dest


def undo(sid, output, journal, *, expected_run=None, expected_source_sha=None):
    status, _ = reconcile_pending_receipt(sid, output, journal, expected_run=expected_run,
                                          expected_source_sha=expected_source_sha, for_undo=True)
    if status in ("missing", "cleared_unpublished"):
        return
    if status == "conflict_blocked":
        raise ValueError("ownership uncertain, missing or edited")
    receipt = read(assert_no_reparse_in_path(journal, must_exist=True))
    dest = owned_output(sid, output, receipt, expected_run=expected_run,
                        expected_source_sha=expected_source_sha)
    save(journal, receipt | {"state": "undo_pending"})
    dest.unlink()
    fsync_directory_best_effort(dest.parent)
    save(journal, receipt | {"state": "undone"})
