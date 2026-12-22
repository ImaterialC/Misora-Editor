"""Local-only installation transactions. No code or paths from returned jobs."""
from pathlib import Path
import shutil
import tempfile

from .bundle_io import save_bundle_story
from .story_batch.models import assert_no_reparse_in_path, ensure_safe_directory, publish_file_atomic
from .story_packet import build, opened, segments
from .story_worker import audit, digest, read, save


def wrapper(enabled):
    if not enabled:
        return lambda text: text
    from .word_wrap import wrap_text
    try:
        from PIL import ImageFont
        font = ImageFont.truetype("Nunito-Bold.ttf", 32)
    except (OSError, ImportError) as exc:
        raise ValueError("word_wrap needs Pillow and Nunito-Bold.ttf installed") from exc
    measure = lambda text: round(font.getlength(text))
    width = measure(("1234567890" * 6)[:54])
    return lambda text: wrap_text(text, measure, width, reflow_existing_breaks=False).wrapped_text


def inject(doc, result, speakers, wrap):
    before = [(r.cmd_id, tuple(r.args)) for r in doc.records]
    mutable = {}
    metadata = {k: v for k, v in result["meta"].items() if v}
    for key, cmd in (("title", 0), ("subtitle", 32), ("summary", 1)):
        if key in metadata:
            mutable[next(r.uid for r in doc.records if r.cmd_id == cmd)] = 1
    native_break = doc.break_char
    doc.set_metadata(**metadata)
    expected = []
    for index, box in enumerate(list(doc.boxes)):
        key = str(index + 1)
        if key not in result["t"]:
            continue
        text = result["t"][key]
        parts = iter(text if isinstance(text, list) else [text])
        lines = [wrap(next(parts)) if line.strip() else line for line in segments(box)]
        speaker = speakers.get(key) if box.kind == "print" and box.speaker else None
        for seg in box.segs:
            mutable[seg.record.uid] = 2 if box.kind == "print" else 1
        expected.append((index, box.kind, speaker or box.speaker, lines))
        doc.break_char = native_break
        doc.inject_box(index, speaker, "", seg_texts=lines)
    for (cmd, args), record in zip(before, doc.records, strict=True):
        start = mutable.get(record.uid, 0)
        if cmd != record.cmd_id or tuple(record.args[start:]) != args[start:]:
            raise ValueError("control record changed")
    return expected


def rebuild(source, scratch, glossary, packet, binding, answer, wrap):
    shutil.copyfile(source, scratch)
    with opened(scratch) as loaded:
        current, identity = build(loaded, glossary, packet["batch"])
        if identity != binding or current != packet:
            raise ValueError("source, glossary or packet changed")
        result, errors = audit(current, answer)
        if errors or result.get("hold"):
            raise ValueError(f"hold: {errors or result['hold']}")
        doc = loaded.doc
        count = len(doc.boxes)
        expected = inject(doc, result, identity["speakers"], wrap)
        binary = doc.to_binary()
        save_bundle_story(loaded.env, loaded.text_asset_obj, doc, scratch, backup_dir=None,
                          expected_source_sha256=identity["sha"])
    with opened(scratch) as check:
        doc = check.doc
        if (check.asset_path_id != identity["path_id"] or check.asset_name != identity["asset"]
                or check.raw_script_bytes != binary or doc.to_binary() != binary
                or len(doc.boxes) != count or doc.get_metadata() != result["meta"]):
            raise ValueError("DEF-01 reopen mismatch")
        for index, kind, speaker, lines in expected:
            box = doc.boxes[index]
            if (box.kind != kind or box.speaker != speaker
                    or segments(box) != [s or " " for s in lines]):
                raise ValueError(f"box {index + 1} reopen mismatch")


def install(sid, source, output, glossary, packet, binding, answer, wrap, journal, occupied):
    dest = output / f"storydata_{sid}.unity3d"
    ensure_safe_directory(output)
    with tempfile.TemporaryDirectory(dir=output, prefix=".stage-") as tmp:
        scratch = Path(tmp) / source.name
        rebuild(source, scratch, glossary, packet, binding, answer, wrap)
        if occupied() or digest(source.read_bytes()) != binding["sha"]:
            raise ValueError("installed elsewhere or source changed")
        receipt = {"sha": digest(scratch.read_bytes()), "file": dest.name, "state": "pending"}
        save(journal, receipt)
        publish_file_atomic(scratch, dest, overwrite=False)
        if digest(dest.read_bytes()) != receipt["sha"]:
            raise ValueError("installation changed")
        save(journal, receipt | {"state": "installed"})


def undo(sid, output, journal):
    receipt = read(journal)
    dest = assert_no_reparse_in_path(output / f"storydata_{sid}.unity3d", must_exist=False)
    if receipt["state"] == "undone":
        return
    if (receipt["state"] != "installed" or receipt["file"] != dest.name
            or not dest.is_file() or digest(dest.read_bytes()) != receipt["sha"]):
        raise ValueError("ownership uncertain, missing or edited")
    dest.unlink()
    save(journal, receipt | {"state": "undone"})

