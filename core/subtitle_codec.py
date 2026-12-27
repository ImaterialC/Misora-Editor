#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.subtitle_codec - Pure-Python subtitle interchange codecs.

Zero Tk, zero UnityPy, zero ``misora`` imports. Provides:
- Timecode formatting and parsing (``MM:SS.cc``, ``MM:SS.mmm``, ``HH:MM:SS,mmm``, decimal seconds).
- SubRip (``.srt``) export and strict parsing.
- Kyouka Schema v1 (``.subtitle.json``) lossless export and strict parsing.
- Numbered subtitle AI prompt script serialization and fail-closed parsing.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any, Dict, List, Optional, Tuple, Union

from .subtitle_doc import (
    MAX_SUBTITLE_RECORDS,
    MAX_SUBTITLE_TEXT_LENGTH,
    SubtitleDocument,
    canonical_f32,
)

SUBTITLE_SCHEMA_VERSION = 1

_SRT_ARROW_RE = re.compile(r"^\s*(.+?)\s*-->\s*(.+?)\s*$")
_HMS_RE = re.compile(r"^(\d+):([0-5]\d):([0-5]\d)(?:[.,](\d{1,6}))?$")
_MS_RE = re.compile(r"^(\d+):([0-5]\d)(?:[.,](\d{1,6}))?$")
_SEC_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*s?$", re.IGNORECASE)
_PROMPT_HEADER_RE = re.compile(r"^#(\d+)(?:\s+\[[^\]]*\])?\s*$")
_OUTER_FENCE_RE = re.compile(r"^\s*```[^\n]*\n(.*?)\n```\s*$", re.DOTALL)


# -----------------------------------------------------------------------------
# Timecode formatting & parsing
# -----------------------------------------------------------------------------
def format_timecode(seconds: float, mode: str = "mmss_cc") -> str:
    """Format ``seconds`` for UI display or SRT export.

    Supported ``mode`` values:
    - ``"mmss_cc"``: ``00:12.05`` (default compact UI display)
    - ``"mmss_ms"``: ``00:12.050``
    - ``"srt"``: ``00:00:12,050`` (clamps negative inputs to ``00:00:00,000``)
    - ``"seconds"``: ``12.050s``
    """
    val = float(seconds)
    if not math.isfinite(val):
        raise ValueError(f"Cannot format non-finite timestamp: {seconds!r}")
    if mode == "seconds":
        return f"{val:.3f}s"

    sign = "-" if val < 0.0 else ""
    abs_val = abs(val)

    if mode == "srt":
        total_ms = max(0, int(round(max(0.0, val) * 1000.0)))
        hrs, rem = divmod(total_ms, 3_600_000)
        mins, rem = divmod(rem, 60_000)
        secs, ms = divmod(rem, 1_000)
        return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"

    if mode == "mmss_ms":
        total_ms = int(round(abs_val * 1000.0))
        mins, rem = divmod(total_ms, 60_000)
        secs, ms = divmod(rem, 1_000)
        return f"{sign}{mins:02d}:{secs:02d}.{ms:03d}"

    if mode == "mmss_cc":
        total_cs = int(round(abs_val * 100.0))
        mins, rem = divmod(total_cs, 6_000)
        secs, cs = divmod(rem, 100)
        return f"{sign}{mins:02d}:{secs:02d}.{cs:02d}"

    raise ValueError(f"Unsupported timecode format mode: {mode!r}")


def _parse_frac_seconds(frac_str: Optional[str]) -> float:
    if not frac_str:
        return 0.0
    return int(frac_str) / (10 ** len(frac_str))


def parse_timecode(raw: str) -> float:
    """Parse ``HH:MM:SS,mmm``, ``MM:SS.mmm``, or decimal seconds into canonical float32."""
    if not isinstance(raw, str):
        raise ValueError(f"Timecode must be a string, got {type(raw).__name__}.")
    s = raw.strip()
    if not s:
        raise ValueError("Timecode cannot be empty.")

    m = _HMS_RE.match(s)
    if m:
        hrs, mins, secs = int(m.group(1)), int(m.group(2)), int(m.group(3))
        total = hrs * 3600.0 + mins * 60.0 + secs + _parse_frac_seconds(m.group(4))
        return canonical_f32(total)

    m = _MS_RE.match(s)
    if m:
        mins, secs = int(m.group(1)), int(m.group(2))
        total = mins * 60.0 + secs + _parse_frac_seconds(m.group(3))
        return canonical_f32(total)

    m = _SEC_RE.match(s)
    if m:
        return canonical_f32(float(m.group(1)))

    raise ValueError(f"Invalid subtitle timecode: {raw!r}")


# -----------------------------------------------------------------------------
# SubRip (.srt)
# -----------------------------------------------------------------------------
def export_srt(doc: SubtitleDocument) -> Tuple[str, List[str]]:
    """Export ``doc`` as UTF-8 LF SubRip text plus any non-blocking export warnings.

    Never mutates ``doc``; negative-duration cues are clamped (``end = start``) only in
    the exported ``.srt`` representation and recorded in ``warnings``.
    """
    blocks: List[str] = []
    warnings: List[str] = []
    for idx, row in enumerate(doc.rows, start=1):
        st = row.start_time
        en = row.end_time
        if st < 0.0:
            warnings.append(f"Cue #{idx}: clamped negative startTime ({st:.3f}s) to 0.000s in SRT export.")
            st = 0.0
        if en < st:
            warnings.append(
                f"Cue #{idx}: clamped negative duration (start={row.start_time:.3f}s, "
                f"end={row.end_time:.3f}s) to 0.000s in SRT export."
            )
            en = st
        tc_line = f"{format_timecode(st, 'srt')} --> {format_timecode(en, 'srt')}"
        blocks.append(f"{idx}\n{tc_line}\n{row.text}")
    body = ("\n\n".join(blocks) + "\n") if blocks else ""
    return body, warnings


def parse_srt(text: str) -> List[Tuple[float, float, str]]:
    """Parse SubRip (``.srt``) text into ``[(start_time, end_time, text), ...]``."""
    if not isinstance(text, str):
        raise ValueError("SRT input must be a string.")
    cleaned = text[1:] if text.startswith("\ufeff") else text
    normalized = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.strip():
        return []

    # Only the blank line before a timecode (optionally numbered) separates cues.
    # The exporter also adds one final LF independent of the last cue's text.
    raw_blocks = re.split(
        r"\n\n(?=(?:[ \t]*\d+[ \t]*\n)?[ \t]*\d[0-9:.,]*[ \t]*[sS]?[ \t]*-->)",
        normalized.lstrip("\n").removesuffix("\n"),
    )
    parsed: List[Tuple[float, float, str]] = []
    for block_idx, block in enumerate(raw_blocks, start=1):
        lines = block.split("\n")
        if not lines or all(not ln.strip() for ln in lines):
            continue
        cursor = 0
        if lines[0].strip().isdigit() and len(lines) >= 2 and "-->" in lines[1]:
            cursor = 1
        if cursor >= len(lines):
            raise ValueError(f"SRT block #{block_idx} is missing a timecode line.")
        m = _SRT_ARROW_RE.match(lines[cursor])
        if not m:
            raise ValueError(f"SRT block #{block_idx} has malformed timecode line: {lines[cursor]!r}")
        st = parse_timecode(m.group(1))
        # Strip optional SRT positioning metadata after end timecode (e.g. "00:00:02,000 X1:0")
        end_token = m.group(2).strip().split()[0]
        en = parse_timecode(end_token)
        cue_text = "\n".join(lines[cursor + 1 :])
        if len(cue_text) > MAX_SUBTITLE_TEXT_LENGTH:
            raise ValueError(
                f"SRT block #{block_idx} text length ({len(cue_text)}) exceeds "
                f"MAX_SUBTITLE_TEXT_LENGTH ({MAX_SUBTITLE_TEXT_LENGTH})."
            )
        parsed.append((st, en, cue_text))
        if len(parsed) > MAX_SUBTITLE_RECORDS:
            raise ValueError(f"SRT cue count exceeds MAX_SUBTITLE_RECORDS ({MAX_SUBTITLE_RECORDS}).")
    return parsed


# -----------------------------------------------------------------------------
# Kyouka Schema v1 (.subtitle.json)
# -----------------------------------------------------------------------------
def export_subtitle_json(
    doc: SubtitleDocument,
    source_bundle: str = "",
) -> Dict[str, Any]:
    """Export ``doc`` in Kyouka Schema v1 ``.subtitle.json`` format."""
    records = [
        {
            "index": idx,
            "startTime": row.start_time,
            "endTime": row.end_time,
            "text": row.text,
        }
        for idx, row in enumerate(doc.rows)
    ]
    return {
        "schema_version": SUBTITLE_SCHEMA_VERSION,
        "source_type": "Elements.SubtitleData",
        "name": doc.asset_name or doc.meta.asset_name,
        "source_bundle": source_bundle or doc.meta.filename,
        "status": "complete",
        "record_count": len(records),
        "invalid_row_count": 0,
        "clipped_text_count": 0,
        "truncated": False,
        "records": records,
    }


def parse_subtitle_json(
    payload: Union[str, Mapping[str, Any]],
) -> List[Tuple[float, float, str]]:
    """Parse a Kyouka Schema v1 ``.subtitle.json`` payload fail-closed."""
    if isinstance(payload, str):
        raw_str = payload[1:] if payload.startswith("\ufeff") else payload
        try:
            data = json.loads(raw_str)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in .subtitle.json: {exc}") from exc
    elif isinstance(payload, Mapping):
        data = payload
    else:
        raise ValueError("Subtitle JSON payload must be a JSON string or mapping.")

    if not isinstance(data, Mapping):
        raise ValueError("Subtitle JSON root must be a JSON object.")

    schema_ver = data.get("schema_version")
    if type(schema_ver) is not int or schema_ver != SUBTITLE_SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported .subtitle.json schema_version {schema_ver!r}; expected {SUBTITLE_SCHEMA_VERSION}."
        )
    source_type = data.get("source_type")
    if source_type is not None and source_type != "Elements.SubtitleData":
        raise ValueError(
            f"Unsupported .subtitle.json source_type {source_type!r}; expected 'Elements.SubtitleData'."
        )

    records = data.get("records")
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes, bytearray, memoryview)):
        raise ValueError(".subtitle.json is missing a valid 'records' array.")
    if len(records) > MAX_SUBTITLE_RECORDS:
        raise ValueError(
            f".subtitle.json record count ({len(records)}) exceeds MAX_SUBTITLE_RECORDS ({MAX_SUBTITLE_RECORDS})."
        )

    parsed: List[Tuple[float, float, str]] = []
    for idx, item in enumerate(records):
        if not isinstance(item, Mapping):
            raise ValueError(f".subtitle.json records[{idx}] is not an object.")
        if "startTime" not in item or "endTime" not in item or "text" not in item:
            raise ValueError(
                f".subtitle.json records[{idx}] must contain 'startTime', 'endTime', and 'text'."
            )
        st = canonical_f32(item["startTime"])
        en = canonical_f32(item["endTime"])
        txt = item["text"]
        if not isinstance(txt, str):
            raise ValueError(f".subtitle.json records[{idx}].text must be a string.")
        if len(txt) > MAX_SUBTITLE_TEXT_LENGTH:
            raise ValueError(
                f".subtitle.json records[{idx}].text exceeds MAX_SUBTITLE_TEXT_LENGTH ({MAX_SUBTITLE_TEXT_LENGTH})."
            )
        parsed.append((st, en, txt))
    return parsed


# -----------------------------------------------------------------------------
# Numbered Subtitle AI Prompt Script
# -----------------------------------------------------------------------------
def serialize_subtitle_prompt_script(
    doc: SubtitleDocument,
    indices: Optional[Sequence[int]] = None,
) -> str:
    """Serialize cues into the numbered timestamp format for AI translation workflows."""
    if indices is None:
        target_indices = list(range(len(doc.rows)))
    else:
        target_indices = []
        for idx in indices:
            if isinstance(idx, bool) or not isinstance(idx, int) or not (0 <= idx < len(doc.rows)):
                raise IndexError(f"Subtitle prompt index out of range: {idx!r}")
            target_indices.append(idx)

    blocks: List[str] = []
    for idx in target_indices:
        row = doc.rows[idx]
        st_str = format_timecode(row.start_time, "mmss_cc")
        en_str = format_timecode(row.end_time, "mmss_cc")
        blocks.append(f"#{idx + 1} [{st_str} -> {en_str}]\n{row.text}")
    return "\n\n".join(blocks)


def parse_subtitle_prompt_script(
    raw: str,
    expected_count: int,
) -> Dict[int, str]:
    """Parse numbered ``#N [mm:ss.cc -> mm:ss.cc]`` blocks into ``{0-based idx: text}``.

    Fail-closed: strips a single outer Markdown fence if present, and rejects duplicate,
    out-of-range, or unaddressed non-blank lines.
    """
    if not isinstance(raw, str):
        raise ValueError("Subtitle prompt script must be a string.")
    if isinstance(expected_count, bool) or not isinstance(expected_count, int) or expected_count < 0:
        raise ValueError(f"expected_count must be a non-negative int, got {expected_count!r}.")

    body = raw[1:] if raw.startswith("\ufeff") else raw
    body = body.replace("\r\n", "\n").replace("\r", "\n")
    fence_match = _OUTER_FENCE_RE.match(body)
    if fence_match:
        body = fence_match.group(1)

    result: Dict[int, str] = {}
    current_idx: Optional[int] = None
    current_lines: List[str] = []

    def _flush(*, between_cues: bool = False) -> None:
        nonlocal current_idx, current_lines
        if current_idx is None:
            return
        if between_cues and current_lines and current_lines[-1] == "":
            current_lines.pop()
        text_val = "\n".join(current_lines)
        if len(text_val) > MAX_SUBTITLE_TEXT_LENGTH:
            raise ValueError(
                f"Cue #{current_idx + 1} text exceeds MAX_SUBTITLE_TEXT_LENGTH ({MAX_SUBTITLE_TEXT_LENGTH})."
            )
        result[current_idx] = text_val
        current_idx = None
        current_lines = []

    for line_no, line in enumerate(body.split("\n"), start=1):
        m = _PROMPT_HEADER_RE.match(line.strip())
        if m:
            _flush(between_cues=True)
            one_based = int(m.group(1))
            if one_based < 1 or one_based > expected_count:
                raise ValueError(
                    f"Line {line_no}: cue address #{one_based} is out of range (1..{expected_count})."
                )
            zero_based = one_based - 1
            if zero_based in result:
                raise ValueError(f"Line {line_no}: duplicate cue address #{one_based}.")
            current_idx = zero_based
            current_lines = []
        else:
            if current_idx is None:
                if line.strip():
                    raise ValueError(f"Line {line_no}: unexpected text before first '#N' cue header.")
                continue
            current_lines.append(line)

    _flush()
    return result


__all__ = [
    "SUBTITLE_SCHEMA_VERSION",
    "export_srt",
    "export_subtitle_json",
    "format_timecode",
    "parse_srt",
    "parse_subtitle_json",
    "parse_subtitle_prompt_script",
    "parse_timecode",
    "serialize_subtitle_prompt_script",
]
