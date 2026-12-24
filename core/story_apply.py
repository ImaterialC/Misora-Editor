"""Local-only installation transactions. No code or paths from returned jobs."""
import shutil
import tempfile
from pathlib import Path

from .bundle_io import save_bundle_story
from .lipsync_others import is_placeholder_lines, save_bundle_lipsync
from .story_family import ADV, LIPSYNC, MOVIE, family_for
from .story_files import (
    assert_no_reparse_in_path,
    ensure_safe_directory,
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
        local = Path(__file__).resolve().parents[1] / "fonts" / "Nunito-Bold.ttf"
        try:
            font = ImageFont.truetype("Nunito-Bold.ttf", 32)
        except OSError:
            font = ImageFont.truetype(str(local), 32)
    except (OSError, ImportError) as exc:
        raise ValueError("word_wrap needs Pillow and Nunito-Bold.ttf installed or in fonts/") from exc

    def measure(text):
        return round(font.getlength(text))

    width = measure(("1234567890" * 6)[:54])
    return lambda text: wrap_text(text, measure, width, reflow_existing_breaks=False).wrapped_text


def inject(doc, addresses, restored, wrap):
    """Edit only bound arguments and retain even mixed native break sequences."""
    for field in addresses:
        parts = field["parts"].copy()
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
    with opened(scratch, family, sid) as loaded:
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
    with opened(scratch) as check:
        if (check.asset_path_id != binding["path_id"] or check.asset_name != binding["asset"]
                or check.raw_script_bytes != binary or check.doc.to_binary() != binary
                or [(b.kind, len(b.segs)) for b in check.doc.boxes] != layout):
            raise ValueError("DEF-01 reopen mismatch")


def install(sid, source, output, binding, addresses, restored, wrap, journal, occupied,
            *, report_movie=None):
    dest = output / family_for(sid).filename(sid)
    ensure_safe_directory(output)
    with tempfile.TemporaryDirectory(dir=output, prefix=".stage-") as tmp:
        scratch = Path(tmp) / source.name
        diagnostics = rebuild(source, scratch, binding, addresses, restored, wrap, sid=sid)
        if report_movie is not None:
            report_movie(diagnostics)
        if occupied() or digest(source.read_bytes()) != binding["sha"]:
            raise ValueError("installed elsewhere or source changed")
        receipt = {"sha": digest(scratch.read_bytes()), "file": dest.name, "state": "pending"}
        save(journal, receipt)
        publish_file_atomic(scratch, dest, overwrite=False)
        if digest(dest.read_bytes()) != receipt["sha"]:
            raise ValueError("installation changed")
        save(journal, receipt | {"state": "installed"})


def owned_output(sid, output, receipt):
    """Verify the same ownership evidence for repeated apply and undo."""
    dest = assert_no_reparse_in_path(output / family_for(sid).filename(sid), must_exist=False)
    if (receipt.get("state") != "installed" or receipt.get("file") != dest.name
            or not dest.is_file() or digest(dest.read_bytes()) != receipt.get("sha")):
        raise ValueError("ownership uncertain, missing or edited")
    return dest


def undo(sid, output, journal):
    receipt = read(journal)
    if receipt.get("state") == "undone":
        return
    owned_output(sid, output, receipt).unlink()
    save(journal, receipt | {"state": "undone"})
