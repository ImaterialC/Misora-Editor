"""Plain dialogue interchange for the movie workspace. Never touches a live document."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .subtitle_codec import (
    export_srt, export_subtitle_json, format_timecode, parse_srt, parse_subtitle_json, parse_timecode,
)
from .subtitle_doc import MAX_SUBTITLE_RECORDS, MAX_SUBTITLE_TEXT_LENGTH, SubtitleDocument
from .text_encoding import detect_encoding_and_decode, write_atomic_encoded

FORMATS = {
    ".srt": "SubRip",
    ".ass": "Advanced SubStation Alpha",
    ".ssa": "SubStation Alpha",
    ".vtt": "WebVTT",
    ".subtitle.json": "Subtitle JSON (exact times)",
}
MAX_SCRIPT_BYTES = 32 * 1024 * 1024
Cue = tuple[float, float, str]


def script_format(path: Path) -> str:
    return next((ext for ext in FORMATS if path.name.lower().endswith(ext)), "")


def _parse_ass(text: str, notes: list[str]) -> list[Cue]:
    in_events = False
    fields = "layer start end style name marginl marginr marginv effect text".split()
    cues = []
    comments = overrides = 0
    for number, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("["):
            in_events = line.strip().lower() == "[events]"
            continue
        if not in_events or not line.strip() or line.lstrip().startswith(";"):
            continue
        kind, sep, payload = line.partition(":")
        kind = kind.strip().lower()
        if kind == "comment":
            comments += 1
            continue
        if kind == "format":
            fields = [field.strip().lower() for field in payload.split(",")]
            if (fields[-1] != "text" or not {"start", "end"} <= set(fields)
                    or len(set(fields)) != len(fields)):
                raise ValueError(f"Line {number} needs Start, End and a final Text field.")
            continue
        if kind != "dialogue" or not sep:
            raise ValueError(f"Unsupported event on line {number}. Export dialogue events only.")
        parts = payload.split(",", len(fields) - 1)
        if len(parts) != len(fields):
            raise ValueError(f"Incomplete Dialogue on line {number}. Check the Events format.")
        event = dict(zip(fields, parts))
        value = event["text"]
        if re.search(r"\{[^{}]*\\p[1-9]", value, re.I):
            raise ValueError(f"Line {number} contains a vector drawing. Remove it before import.")
        value, stripped = re.subn(r"\{[^{}]*\}", "", value)
        overrides += stripped
        value = value.replace(r"\N", "\n").replace(r"\n", "\n").replace(r"\h", "\u00a0")
        cues.append((parse_timecode(event["start"]), parse_timecode(event["end"]), value))
        if len(cues) > MAX_SUBTITLE_RECORDS:
            raise ValueError("Too many dialogue events.")
    notes.append(f"Dialogue only. Ignored {comments} comments and {overrides} override blocks. "
                 r"\N and \n become line breaks, \h becomes a nonbreaking space.")
    return cues


def _parse_vtt(text: str, notes: list[str]) -> list[Cue]:
    blocks = re.split(r"\n(?:[ \t]*\n)+", text.strip("\n"))
    if not re.fullmatch(r"WEBVTT(?:[ \t].*)?", blocks[0].split("\n")[0]) or "-->" in blocks[0]:
        raise ValueError("Expected WEBVTT followed by a blank line.")
    cues = []
    for idx, block in enumerate(blocks[1:], 1):
        lines = block.split("\n")
        if re.match(r"^(NOTE|STYLE|REGION)(?:[ \t]|$)", lines[0]):
            continue
        if "-->" not in lines[0]:
            lines.pop(0)  # optional cue identifier
        if not lines or "-->" not in lines[0]:
            raise ValueError(f"Missing WebVTT timing in block {idx}.")
        start, end = lines[0].split("-->", 1)
        if not end.strip() or "-->" in end:
            raise ValueError(f"Invalid WebVTT timing in block {idx}.")
        cues.append((parse_timecode(start), parse_timecode(end.split()[0]), "\n".join(lines[1:])))
        if len(cues) > MAX_SUBTITLE_RECORDS:
            raise ValueError("Too many WebVTT cues.")
    notes.append("WebVTT identifiers, placement, notes and styles are ignored.")
    return cues


def read_script(path: Path, doc: SubtitleDocument) -> tuple[list[Cue], list[str]]:
    ext = script_format(path)
    if not ext or not path.is_file():
        raise ValueError("Choose one .srt, .ass, .ssa, .vtt or .subtitle.json file.")
    with path.open("rb") as stream:
        data = stream.read(MAX_SCRIPT_BYTES + 1)
    if len(data) > MAX_SCRIPT_BYTES:
        raise ValueError("The subtitle script exceeds 32 MiB.")
    decoded = detect_encoding_and_decode(data)
    text = decoded.text.replace("\r\n", "\n").replace("\r", "\n").removeprefix("\ufeff")
    notes = [f"{FORMATS[ext]} · {decoded.encoding}"]
    if ext == ".subtitle.json":
        payload = json.loads(text)
        cues = parse_subtitle_json(payload)
        if (payload.get("truncated") or payload.get("invalid_row_count") or payload.get("clipped_text_count")
                or payload.get("record_count", len(cues)) != len(cues)
                or payload.get("status", "complete") != "complete"):
            raise ValueError("Incomplete or clipped subtitle JSON. Export a complete script first.")
        if payload.get("name") and payload["name"] != doc.asset_name:
            notes.append(f"Different asset name! Source is {str(payload['name'])[:100]}.")
    elif ext in (".ass", ".ssa"):
        cues = _parse_ass(text, notes)
    else:
        cues = _parse_vtt(text, notes) if ext == ".vtt" else parse_srt(re.sub(r"(?m)^[ \t]+$", "", text))
        markup = re.compile(r"</?(?:b|i|u|s|font|ruby|rt|v|c|lang)(?:[ .\t][^<>]*)?>|<[\d:.]+>", re.I)
        entity = re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
        cues = [(a, b, entity.sub(lambda m: html.unescape(m.group()), markup.sub("", value)))
                for a, b, value in cues]
        notes.append("Common formatting tags are removed and HTML entities decoded.")
    if not cues:
        raise ValueError("No dialogue cues found. The movie has not been changed.")
    for i, (start, end, value) in enumerate(cues, 1):
        if min(start, end) < 0 or "\x00" in value or len(value) > MAX_SUBTITLE_TEXT_LENGTH:
            raise ValueError(f"Invalid timestamp, NUL or oversized text at cue {i}.")
        if ext in (".srt", ".vtt") and re.search(r"(?m)^\s*[\d:.,]+\s*-->", value):
            raise ValueError(f"Missing blank separator after cue {i}.")
        value.encode("utf-8", errors="strict")
    return cues, notes


def _ass_time(value: float) -> str:
    hours, rem = divmod(round(value * 100), 360000)
    minutes, rem = divmod(rem, 6000)
    seconds, fraction = divmod(rem, 100)
    return f"{hours}:{minutes:02}:{seconds:02}.{fraction:02}"


def _export_ass(cues: list[Cue], ssa: bool) -> str:
    version = "v4.00" if ssa else "v4.00+"
    styles = "V4 Styles" if ssa else "V4+ Styles"
    colors = "TertiaryColour" if ssa else "OutlineColour"
    extra = "" if ssa else "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
    tail = "AlphaLevel, Encoding" if ssa else "Encoding"
    values = ("16777215,65535,0,0,0,0,1,2,0,2,20,20,20,0,1" if ssa else
              "&H00FFFFFF,&H0000FFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1")
    first = "Marked" if ssa else "Layer"
    lines = [
        "[Script Info]", f"ScriptType: {version}", "PlayResX: 1280", "PlayResY: 720", "",
        f"[{styles}]",
        f"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, {colors}, BackColour, "
        f"Bold, Italic, {extra}BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, {tail}",
        f"Style: Default,Arial,40,{values}", "", "[Events]",
        f"Format: {first}, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    layer = "Marked=0" if ssa else "0"
    for start, end, value in cues:
        if re.search(r"\\[Nnh]|[{}]", value):
            raise ValueError("Literal ASS escapes or braces may be interpreted as tags. Use JSON or VTT.")
        value = value.replace("\n", r"\N")
        lines.append(f"Dialogue: {layer},{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{value}")
    return "\n".join(lines) + "\n"


def render_script(doc: SubtitleDocument, ext: str) -> tuple[str, list[str]]:
    if ext == ".subtitle.json":
        return json.dumps(export_subtitle_json(doc), ensure_ascii=False, indent=2) + "\n", []
    if ext not in FORMATS:
        raise ValueError("Use .srt, .ass, .ssa, .vtt or .subtitle.json.")
    warnings = []
    cues = []
    for i, row in enumerate(doc.rows, 1):
        start = max(0.0, row.start_time)
        end = max(start, row.end_time)
        if start != row.start_time or end != row.end_time:
            warnings.append(f"Cue {i} has been clamped in this export only.")
        value = row.text.replace("\r\n", "\n").replace("\r", "\n")
        if ext in (".srt", ".vtt") and value and any(not line.strip() for line in value.split("\n")):
            raise ValueError(f"Cue {i} contains a blank line. Use JSON or ASS to preserve it.")
        cues.append((start, end, value))
    if ext in (".ass", ".ssa"):
        return _export_ass(cues, ext == ".ssa"), warnings
    if ext == ".srt":
        # Escape literal markup for the plain-text import path.
        import copy
        escaped = copy.copy(doc)
        escaped.rows = [r.clone() for r in doc.rows]
        for row, (_, _, value) in zip(escaped.rows, cues):
            row.text = html.escape(value, quote=False)
        return export_srt(escaped)
    lines = ["WEBVTT", ""]
    for start, end, value in cues:
        a = format_timecode(start, "srt").replace(",", ".")
        b = format_timecode(end, "srt").replace(",", ".")
        lines.extend([f"{a} --> {b}", html.escape(value, quote=False), ""])
    return "\n".join(lines) + "\n", warnings


def write_script(path: Path, content: str) -> None:
    write_atomic_encoded(path, content, has_bom=script_format(path) in (".ass", ".ssa"))
