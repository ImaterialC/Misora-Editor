"""Local-only installation transactions. No code or paths from returned jobs."""
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path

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
)
from .story_packet import identity, opened
from .story_worker import digest, read, save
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
    """Edit only bound arguments and retain even mixed native break sequences."""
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
            args = doc.records[row].args
            if args[field["arg"]] != "".join(field["parts"]):
                raise ValueError("source address changed")
            args[field["arg"]] = "".join(parts)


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


def rebuild(source, scratch, binding, addresses, restored, wrap, *, sid=None):
    shutil.copyfile(source, scratch)
    family = family_for(sid) if sid is not None else ADV
    with opened(scratch, family, sid, asset_name=binding["asset"]) as loaded:
        if any(binding[k] != v for k, v in identity(loaded).items()):
            raise ValueError("source or asset changed")
        doc = loaded.doc
        if family is not ADV:
            diagnostics = patch_rows(loaded, family, addresses, restored)
            writer = save_bundle_lipsync if family is LIPSYNC else save_bundle_subtitle
            writer(loaded.env, loaded.mb_obj, doc, scratch, expected_source_sha256=binding["sha"])
            return diagnostics
        layout = [(b.kind, len(b.segs)) for b in doc.boxes]
        inject(doc, addresses, restored, wrap)
        binary = doc.to_binary()
        save_bundle_story(loaded.env, loaded.text_asset_obj, doc, scratch, backup_dir=None,
                          expected_source_sha256=binding["sha"])
    with opened(scratch, family, sid, asset_name=binding["asset"]) as check:
        if (check.asset_path_id != binding["path_id"] or check.asset_name != binding["asset"]
                or check.raw_script_bytes != binary or check.doc.to_binary() != binary
                or [(b.kind, len(b.segs)) for b in check.doc.boxes] != layout):
            raise ValueError("DEF-01 reopen mismatch")


def install(sid, source, output, binding, addresses, restored, wrap, journal, occupied,
            *, report_movie=None, run_id=None):
    dest = output / family_for(sid).filename(sid)
    ensure_safe_directory(output)
    with tempfile.TemporaryDirectory(dir=output, prefix=".stage-") as tmp:
        scratch = Path(tmp) / source.name
        diagnostics = rebuild(source, scratch, binding, addresses, restored, wrap, sid=sid)
        if report_movie is not None:
            report_movie(diagnostics)
        if occupied() or digest(source.read_bytes()) != binding["sha"]:
            raise ValueError("installed elsewhere or source changed")
        receipt = {"sha": digest(scratch.read_bytes()), "file": dest.name, "state": "pending",
                   "sid": str(sid), "source_sha": binding["sha"]}
        if run_id is not None:
            receipt["run"] = str(run_id)
        save(journal, receipt)
        try:
            publish_file_atomic(scratch, dest, overwrite=False)
        except StoryValidationError as exc:
            if isinstance(exc.__cause__, FileExistsError):
                save(journal, receipt | {"state": "blocked"})
            raise
        if not _matches_output(assert_no_reparse_in_path(dest, must_exist=True), receipt):
            raise ValueError("installation changed")
        save(journal, receipt | {"state": "installed"})


_SHA = re.compile(r"[0-9a-fA-F]{64}")
_LEGACY_KEYS = {"sha", "file", "state"}
_BOUND_KEYS = _LEGACY_KEYS | {"sid", "source_sha"}


def _receipt_destination(sid, output, receipt, expected_run, expected_source_sha, *,
                         require_provenance: bool = False):
    leaf = family_for(sid).filename(sid)
    if (not isinstance(receipt, dict)
            or set(receipt) not in (_LEGACY_KEYS, _BOUND_KEYS, _BOUND_KEYS | {"run"})
            or receipt["file"] != leaf or not isinstance(receipt["sha"], str)
            or not _SHA.fullmatch(receipt["sha"])
            or receipt["state"] not in ("pending", "installed", "undone", "blocked", "undo_pending")):
        raise ValueError("invalid receipt or output filename")
    if require_provenance and ("sid" not in receipt or (expected_run is not None and "run" not in receipt)):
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
                              for_undo=False):
    """Recover interrupted publish or undo under the caller's workflow lock."""
    status, dest, _, receipt = _inspect(sid, output, journal, expected_run, expected_source_sha)
    if status == "recoverable_promote" or (status == "recoverable_undo" and not for_undo):
        save(journal, receipt | {"state": "installed"})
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
