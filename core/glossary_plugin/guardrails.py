#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fixed guardrails, XU003 leak scanner, TL_NOTE_LEAK, and avoid-term rules.

Exact pinned regular expressions bound locally; external catalogues never compile regexes.
Pure Python standard library only.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable, List, Optional, Sequence, Set, Tuple, Union

from .models import GlossaryEntry, LedgerItem

# ---------------------------------------------------------------------------
# Fixed Pinned Declarations (CONTRACT.md §§3, 5, 6)
# ---------------------------------------------------------------------------
RAW_SENTINEL: str = "[[G_"
SUPPORTED_PLACEHOLDER_TEMPLATE: str = "[[G_{tag}_{id}]]"
SUPPORTED_SLOTTED_TEMPLATE: str = "[[G_{tag}_{id}:{slot}]]"
SUPPORTED_TOKEN_REGEX_STR: str = r"\[\[G_(F|M|PL|IT|U)_(\d{4,})(?::([a-z0-9_]+))?\]\]"
SUPPORTED_LEAK_REGEX_STR: str = (
    r"\[\[[Gg]_[^\]]*\]\]|\[\[[Gg]_|(?<![A-Za-z0-9_])[Gg]_[A-Za-z]+_\d{4,}(?::[A-Za-z0-9_]+)?(?![A-Za-z0-9_])"
)
SUPPORTED_RULE_ID: str = "TL_NOTE_LEAK"
SUPPORTED_RULE_PATTERN: str = r"\bTL\s*Note\s*:"

SUPPORTED_HONORIFIC_MAP: dict[str, str] = {
    "san": "-san",
    "kun": "-kun",
    "chan": "-chan",
    "sama": "-sama",
    "senpai": "-senpai",
    "sensei": "-sensei",
    "dono": "-dono",
    "han": "-han",
    "tan": "-tan",
    "cchi": "-cchi",
}

TOKEN_RE: re.Pattern[str] = re.compile(SUPPORTED_TOKEN_REGEX_STR)
ANY_BRACKET_TOKEN_RE: re.Pattern[str] = re.compile(r"\[\[G_[^\]]*\]\]", re.IGNORECASE)

# Exact fixed XU003 pattern: default Python Unicode semantics, NO IGNORECASE, NO ASCII
XU003_LEAK_RE: re.Pattern[str] = re.compile(SUPPORTED_LEAK_REGEX_STR)

# Exact fixed TL_NOTE_LEAK pattern: Python Unicode \b / \s with re.IGNORECASE
TL_NOTE_LEAK_RE: re.Pattern[str] = re.compile(SUPPORTED_RULE_PATTERN, re.IGNORECASE)

_WRAP_NORM_RE: re.Pattern[str] = re.compile(r"\\n|\r\n|\r|\n")


@dataclass(frozen=True)
class XU003Finding:
    """One XU003 placeholder leak match."""

    token: str
    start: int
    end: int
    line: int = 1
    location: str = ""


def normalize_for_inspection(text: str) -> str:
    """Replace literal \\n, CRLF, CR, LF with single spaces for guardrail inspection only."""
    return _WRAP_NORM_RE.sub(" ", text)


def scan_xu003_text(text: str, *, location: str = "") -> Tuple[XU003Finding, ...]:
    """Scan raw text with the exact fixed XU003 leak regex."""
    if not text:
        return ()
    findings: List[XU003Finding] = []
    for m in XU003_LEAK_RE.finditer(text):
        line_no = text.count("\n", 0, m.start()) + 1
        findings.append(
            XU003Finding(
                token=m.group(0),
                start=m.start(),
                end=m.end(),
                line=line_no,
                location=location,
            )
        )
    return tuple(findings)


def _is_escaped_char(text: str, index: int) -> bool:
    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and text[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return (backslashes % 2) == 1


def _first_unescaped_equals(text: str) -> Optional[int]:
    for idx, ch in enumerate(text):
        if ch == "=" and not _is_escaped_char(text, idx):
            return idx
    return None


def scan_xuat_mapping_lines(data_or_text: Union[bytes, str]) -> Tuple[XU003Finding, ...]:
    """Raw XUnity mapping-line XU003 adapter matching upstream validate_xunity.py.

    Scans RHS after the first unescaped ASCII '=' on non-comment mapping lines,
    preserving literal \\n and Unicode digit semantics without Misora's extra
    split_xuat_line exclusions.
    """
    if isinstance(data_or_text, bytes):
        text = data_or_text.decode("utf-8", errors="replace")
    else:
        text = data_or_text or ""

    findings: List[XU003Finding] = []
    for line_no, raw_line in enumerate(text.split("\n"), start=1):
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        stripped = line.lstrip()
        if not stripped or stripped.startswith(("#", "//")):
            continue
        eq_idx = _first_unescaped_equals(line)
        if eq_idx is None:
            continue
        rhs = line[eq_idx + 1 :]
        for m in XU003_LEAK_RE.finditer(rhs):
            findings.append(
                XU003Finding(
                    token=m.group(0),
                    start=m.start(),
                    end=m.end(),
                    line=line_no,
                    location=f"line {line_no}",
                )
            )
    return tuple(findings)


def scan_plain_text_xu003(text: str) -> Tuple[XU003Finding, ...]:
    """Scan complete outgoing plain-text document for XU003 leaks."""
    if not text:
        return ()
    findings: List[XU003Finding] = []
    for line_no, raw_line in enumerate(text.split("\n"), start=1):
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        for m in XU003_LEAK_RE.finditer(line):
            findings.append(
                XU003Finding(
                    token=m.group(0),
                    start=m.start(),
                    end=m.end(),
                    line=line_no,
                    location=f"line {line_no}",
                )
            )
    return tuple(findings)


def scan_story_doc_xu003(doc: Any, *, serialized_v2_text: Optional[str] = None) -> Tuple[XU003Finding, ...]:
    """Scan all non-removed persisted Record args, metadata, projected boxes, and optional v2 text."""
    findings: List[XU003Finding] = []
    if doc is None:
        return ()

    removed: Set[int] = set(getattr(doc, "removed_records", set()) or ())
    for rec_idx, rec in enumerate(getattr(doc, "records", ()) or ()):
        if getattr(rec, "uid", None) in removed:
            continue
        cmd_name = getattr(rec, "cmd_name", f"cmd_{getattr(rec, 'cmd_id', '?')}")
        for arg_idx, arg in enumerate(getattr(rec, "args", ()) or ()):
            if not isinstance(arg, str):
                continue
            for m in XU003_LEAK_RE.finditer(arg):
                findings.append(
                    XU003Finding(
                        token=m.group(0),
                        start=m.start(),
                        end=m.end(),
                        line=rec_idx + 1,
                        location=f"record[{rec_idx}] ({cmd_name}) arg[{arg_idx}]",
                    )
                )

    get_meta = getattr(doc, "get_metadata", None)
    if callable(get_meta):
        meta = get_meta() or {}
        if isinstance(meta, dict):
            for key in ("title", "subtitle", "summary"):
                val = meta.get(key)
                if isinstance(val, str) and val:
                    for m in XU003_LEAK_RE.finditer(val):
                        findings.append(
                            XU003Finding(
                                token=m.group(0),
                                start=m.start(),
                                end=m.end(),
                                line=0,
                                location=f"Box 0 metadata ({key})",
                            )
                        )

    for box_idx, box in enumerate(getattr(doc, "boxes", ()) or ()):
        speaker = getattr(box, "speaker", "") or ""
        for m in XU003_LEAK_RE.finditer(speaker):
            findings.append(
                XU003Finding(
                    token=m.group(0),
                    start=m.start(),
                    end=m.end(),
                    line=box_idx + 1,
                    location=f"Box #{box_idx + 1} speaker",
                )
            )
        clean_text = getattr(box, "clean_text", "") or ""
        for m in XU003_LEAK_RE.finditer(clean_text):
            findings.append(
                XU003Finding(
                    token=m.group(0),
                    start=m.start(),
                    end=m.end(),
                    line=box_idx + 1,
                    location=f"Box #{box_idx + 1} dialogue",
                )
            )

    if serialized_v2_text is not None:
        for line_no, raw_line in enumerate(serialized_v2_text.split("\n"), start=1):
            line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
            for m in XU003_LEAK_RE.finditer(line):
                findings.append(
                    XU003Finding(
                        token=m.group(0),
                        start=m.start(),
                        end=m.end(),
                        line=line_no,
                        location=f"v2 script line {line_no}",
                    )
                )

    # Deduplicate exact (location, start, end, token) while preserving order
    seen: Set[Tuple[str, int, int, str]] = set()
    unique: List[XU003Finding] = []
    for f in findings:
        k = (f.location, f.start, f.end, f.token)
        if k not in seen:
            seen.add(k)
            unique.append(f)
    return tuple(unique)


def scan_xuat_batch_targets_xu003(
    targets: Sequence[Tuple[str, str, str]],
) -> Tuple[XU003Finding, ...]:
    """Scan (label, new_english, escaped_rhs) triples before secondary XUAT batch_sync."""
    findings: List[XU003Finding] = []
    for label, new_english, escaped_rhs in targets:
        for field_name, val in (("translation", new_english), ("escaped_rhs", escaped_rhs)):
            if not val:
                continue
            for m in XU003_LEAK_RE.finditer(val):
                findings.append(
                    XU003Finding(
                        token=m.group(0),
                        start=m.start(),
                        end=m.end(),
                        line=0,
                        location=f"{label} ({field_name})",
                    )
                )
    return tuple(findings)


def format_xu003_summary(findings: Sequence[XU003Finding], *, max_items: int = 8) -> str:
    """Build actionable location summary without leaking sensitive unrelated content."""
    lines = []
    for f in findings[:max_items]:
        loc = f.location or (f"line {f.line}" if f.line > 0 else "text")
        lines.append(f"- {loc}: leaked token {f.token!r}")
    if len(findings) > max_items:
        lines.append(f"...and {len(findings) - max_items} more leak(s).")
    return "\n".join(lines)


def check_tl_note_leak(norm_restored_text: str) -> Optional[str]:
    """Run fixed TL_NOTE_LEAK check on normalized inspection copy."""
    m = TL_NOTE_LEAK_RE.search(norm_restored_text)
    if m:
        return f"[{SUPPORTED_RULE_ID}] Forbidden translator note leak detected ({m.group(0)!r})."
    return None


def compile_avoid_regex(term: str, *, case_sensitive: bool = False) -> re.Pattern[str]:
    """Compile escaped literal avoid pattern with exact asymmetric boundary classes."""
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(
        rf"(?<![A-Za-z0-9'\u2019]){re.escape(term)}(?![A-Za-z0-9])",
        flags,
    )


def avoid_pattern_for_entry(term: str, entry: GlossaryEntry) -> re.Pattern[str]:
    """Use case-sensitive avoid check when case-insensitive pattern matches canonical EN."""
    pat = compile_avoid_regex(term, case_sensitive=False)
    if (entry.en and pat.search(entry.en)) or (entry.plural_en and pat.search(entry.plural_en)):
        return compile_avoid_regex(term, case_sensitive=True)
    return pat


def check_avoid_terms(
    norm_restored_text: str,
    audit_entry_ids: Iterable[int],
    entries_by_id: dict[int, GlossaryEntry] | Any,
) -> Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[str, ...]]:
    """Run avoid enforcement on normalized inspection copy.

    Returns (hard_errors, soft_flags, avoid_warnings).
    """
    hard_errors: List[str] = []
    soft_flags: List[str] = []
    avoid_warnings: List[str] = []
    seen_ids: Set[int] = set()

    for eid in audit_entry_ids:
        if eid in seen_ids:
            continue
        seen_ids.add(eid)
        entry = entries_by_id.get(eid)
        if entry is None:
            continue
        enforce = entry.enforce or "advisory"
        if enforce == "none" or not entry.avoid:
            continue
        for bad in entry.avoid:
            if avoid_pattern_for_entry(bad, entry).search(norm_restored_text):
                msg = f"Found forbidden '{bad}' for '{entry.jp}' (expected '{entry.en}')"
                if enforce == "error":
                    hard_errors.append(msg)
                elif enforce == "warning":
                    avoid_warnings.append(msg)
                    soft_flags.append(msg)
                elif enforce == "advisory":
                    avoid_warnings.append(msg)

    return tuple(hard_errors), tuple(soft_flags), tuple(avoid_warnings)


def collect_avoid_audit_ids(
    ledger: Sequence[LedgerItem],
    expected_counts: dict[str, int],
    output_counts: dict[str, int],
    active_unmasked_entry_ids: Sequence[int],
    stutter_entry_ids: Sequence[int],
    entries_by_id: Any,
    token_id_fn: Any,
) -> Tuple[int, ...]:
    """Collect entry IDs subject to avoid auditing (1:1 clean ledger items remain exempt)."""
    audit_ids: List[int] = []
    seen: Set[int] = set()

    def _add(eid: int) -> None:
        if eid not in seen:
            seen.add(eid)
            audit_ids.append(eid)

    for item in ledger:
        if output_counts.get(item.token, 0) < expected_counts[item.token]:
            _add(item.source_entry_id)
            _add(item.token_id)

    for eid in active_unmasked_entry_ids:
        _add(eid)
        entry = entries_by_id.get(eid)
        if entry is not None:
            _add(token_id_fn(entry))

    for eid in stutter_entry_ids:
        _add(eid)
        entry = entries_by_id.get(eid)
        if entry is not None:
            _add(token_id_fn(entry))

    return tuple(audit_ids)
