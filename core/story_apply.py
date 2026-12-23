"""Local-only installation transactions. No code or paths from returned jobs."""
from pathlib import Path
import shutil
import tempfile

from .bundle_io import save_bundle_story
from .story_files import assert_no_reparse_in_path, ensure_safe_directory, publish_file_atomic
from .story_packet import identity, opened
from .story_worker import digest, read, save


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


def rebuild(source, scratch, binding, addresses, restored, wrap):
    shutil.copyfile(source, scratch)
    with opened(scratch) as loaded:
        if any(binding[k] != v for k, v in identity(loaded).items()):
            raise ValueError("source or asset changed")
        doc = loaded.doc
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


def install(sid, source, output, binding, addresses, restored, wrap, journal, occupied):
    dest = output / f"storydata_{sid}.unity3d"
    ensure_safe_directory(output)
    with tempfile.TemporaryDirectory(dir=output, prefix=".stage-") as tmp:
        scratch = Path(tmp) / source.name
        rebuild(source, scratch, binding, addresses, restored, wrap)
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
