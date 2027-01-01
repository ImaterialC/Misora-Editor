"""Scriptable 2-Gate Story Validation: Compiled Bundle Health (Check 1) & Zero-FP Quality Control (Check 2).

Pure Python (Rule 22: zero tkinter imports).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import AbstractSet, Any, Callable, Mapping, Sequence

from . import word_wrap, continuation_box, installed_bundles, story_worker as worker, translation_inspector
from .glossary_v4.masking import PROTECTED_SPAN_RE
from .lipsync_others import is_placeholder_lines
from .story_family import ADV, LIPSYNC, MOVIE, Family
from .story_packet import BREAK, opened as story_packet_opened, sources

# Illegal break-escape hacks an Agent might smuggle inside a single slot.
_ILLEGAL_BREAK_HACK_RE = re.compile(r"<\s*br\s*/?\s*>|(?<![A-Za-z0-9:/\\])/n(?![A-Za-z0-9_])", re.IGNORECASE)
_JP_CHAR_RE = re.compile(r"[ぁ-ゖァ-ヺ一-鿿㐀-䶿]")
_EN_VISIBLE_RE = re.compile(r"[A-Za-z0-9]")
_JP_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?]+")
_UNITY_HEADERS = (b"UnityFS\0", b"UnityRaw\0", b"UnityWeb\0")
_FORMAT_TAG_RE = re.compile(
    r"\[(?:color=[^\]]*|size=[^\]]*|rub:[^\]]*|/(?:color|size|rub|b|i|u|s|sub|sup)|b|i|u|s|sub|sup|-)\]"
    r"|</?(?:size|color|b|i|rub)[^<>]*>",
    re.IGNORECASE,
)
_PROPER_VAR_RE = re.compile(r"\[\[G_[^\]\r\n]+\]\]|\{[^}\n]*\}|%[sd]")
_LEAD_PUNCT_RE = re.compile(r'^[\s"\'“‘「『(\[（]+')
_EN_ELLIPSIS_LEAD_RE = re.compile(r'^[\s"\'“‘「『(\[（]*(?:\.\.\.|…|—|--|-|~|～)')
_JP_CONT_LEAD_RE = re.compile(r'^[\s…・ー―─、,）)』」~～]+')
_EN_LOWER_START_RE = re.compile(r'^[a-z]')

# Conservative zero-false-positive thresholds for undeniable "penggundulan" (extreme stripping).
SINGLE_SLOT_MIN_JP_CHARS = 25
SINGLE_SLOT_MIN_EN_CHARS = 15
MULTI_SENTENCE_MIN_JP_SENTENCES = 3
MULTI_SENTENCE_MIN_JP_CHARS = 35
MULTI_SENTENCE_MIN_EN_CHARS = 20
EPISODE_MIN_SPOKEN_LINES = 15
EPISODE_MIN_JP_CHARS = 400
EPISODE_HARD_MIN_RATIO = 0.55
EPISODE_SOFT_WARN_RATIO = 0.95
SPOKEN_ROLES = frozenset({"dialogue", "narration", "lipsync", "movie"})


@dataclass(frozen=True)
class QCFinding:
    gate: str       # "health" or "qc"
    severity: str   # "error" (hard reject) or "warning" (non-blocking review flag)
    code: str
    message: str
    slot: str = ""

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class QCReport:
    sid: str
    family: str
    ok: bool
    health_ok: bool
    qc_ok: bool
    errors: tuple[QCFinding, ...] = ()
    warnings: tuple[QCFinding, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "sid": self.sid,
            "family": self.family,
            "ok": self.ok,
            "health_ok": self.health_ok,
            "qc_ok": self.qc_ok,
            "errors": [f.to_dict() for f in self.errors],
            "warnings": [f.to_dict() for f in self.warnings],
        }


def _strip_markup(text: str) -> str:
    return PROTECTED_SPAN_RE.sub("", worker.TOKEN.sub("", text or ""))


def _jp_char_count(text: str) -> int:
    return len(_JP_CHAR_RE.findall(_strip_markup(text)))


def _en_visible_count(text: str) -> int:
    return len(_EN_VISIBLE_RE.findall(_strip_markup(text)))


def _jp_sentence_count(text: str) -> int:
    parts = [p for p in _JP_SENTENCE_SPLIT_RE.split(_strip_markup(text)) if _JP_CHAR_RE.search(p)]
    return len(parts)


def _is_lowercase_continuation(src_text: str, dst_text: str) -> bool:
    """Detect English sentence-continuation fragments at a fresh utterance boundary.

    Preserves {0}/{playername}/[[G_...]] as capitalized proper-noun tokens so
    '{0} and Akari...' is never misclassified as starting with lowercase 'and'.
    """
    if not dst_text or _JP_CONT_LEAD_RE.match(src_text or ""):
        return False
    stripped = _FORMAT_TAG_RE.sub("", dst_text)
    if _EN_ELLIPSIS_LEAD_RE.match(stripped):
        return False
    normalized = _LEAD_PUNCT_RE.sub("", _PROPER_VAR_RE.sub("X", stripped))
    return bool(_EN_LOWER_START_RE.match(normalized))


def check_translation_qc(
    packet: Mapping[str, Any],
    restored: Mapping[str, str],
    addresses: Sequence[Mapping[str, Any]],
    *,
    family: Family = ADV,
    sid: str = "",
) -> tuple[list[QCFinding], list[QCFinding]]:
    """Check 2a — Pre-compile deterministic QC (linebreak hacks, intra-box dupes, anti-stripping,
    choice alignment, cross-speaker shift detection, and box-level mask drop warnings).

    Returns ``(hard_errors, soft_warnings)``. Hard errors are strictly calibrated for zero
    false positives on valid natural English translations.
    """
    errors: list[QCFinding] = []
    warnings: list[QCFinding] = []
    src_map = sources(addresses)
    pkt_lines = packet.get("lines") if isinstance(packet, Mapping) else None
    pkt_tokens = packet.get("tokens") if isinstance(packet, Mapping) else None

    # 1. Per-slot break hacks, anti-stripping, choice alignment & speaker-boundary shift tracking
    total_spoken_lines = 0
    total_jp_chars = 0
    total_en_chars = 0
    choice_shift_hits: list[str] = []
    speaker_boundary_hits: list[tuple[str, str]] = []
    seen_boxes: set[int] = set()
    box_slots: dict[int, list[str]] = {}
    prev_slot: tuple[str, Any, int, int] | None = None

    groups = {}
    for field_idx, field in enumerate(addresses):
        role = field.get("role", "dialogue")
        box_id = field.get("box")
        who = field.get("who")
        ids_map = field.get("ids") or {}
        group = (("box", box_id) if family is ADV and box_id is not None
                 and role in ("dialogue", "narration") else ("field", field_idx))
        for _offset, key in ids_map.items():
            if key not in restored:
                errors.append(QCFinding("qc", "error", "missing_slot", f"missing translated slot #{key}", key))
                continue
            src_text = src_map.get(key, "")
            dst_text = restored[key]
            if role in SPOKEN_ROLES:
                groups.setdefault(group, []).append((key, src_text, dst_text))

            if _ILLEGAL_BREAK_HACK_RE.search(dst_text) and not _ILLEGAL_BREAK_HACK_RE.search(src_text):
                errors.append(QCFinding(
                    "qc", "error", "illegal_break_hack",
                    f"slot #{key}: contains illegal linebreak escape (<br> or /n)", key,
                ))

            jp_n = _jp_char_count(src_text)
            en_n = _en_visible_count(dst_text)

            if role == "choice":
                if _is_lowercase_continuation(src_text, dst_text) and en_n >= 6:
                    choice_shift_hits.append(key)
                    errors.append(QCFinding(
                        "qc", "error", "choice_continuation_fragment",
                        f"slot #{key}: player choice starts like a mid-sentence continuation ({dst_text[:60]!r})",
                        key,
                    ))
                elif ((jp_n <= 6 and en_n >= 32 and any(sep in dst_text for sep in (", ", "—", " - ")))
                      or (jp_n >= 14 and en_n < 4 and not re.fullmatch(
                          r"(?:yes|no|ok|okay|sure|fine|yep|nope|agreed)[.!?…]*", dst_text.strip(), re.I
                      ))):
                    choice_shift_hits.append(key)
                    errors.append(QCFinding(
                        "qc", "error", "choice_length_mismatch",
                        f"slot #{key}: player choice length disagrees sharply with JP ({jp_n} JP vs {en_n} EN chars)",
                        key,
                    ))
                prev_slot = (role, who, jp_n, en_n)
                continue

            if role in SPOKEN_ROLES:
                total_spoken_lines += 1
                total_jp_chars += jp_n
                total_en_chars += en_n

                if box_id is not None and role in ("dialogue", "narration"):
                    box_slots.setdefault(box_id, []).append(key)
                    if box_id not in seen_boxes:
                        seen_boxes.add(box_id)
                        if prev_slot is not None and (role, who) != (prev_slot[0], prev_slot[1]):
                            if _is_lowercase_continuation(src_text, dst_text):
                                speaker_boundary_hits.append((key, "lowercase continuation at speaker change"))
                            elif ((jp_n <= 4 and en_n >= 35 and prev_slot[2] >= 14 and prev_slot[3] <= 8)
                                  or (prev_slot[2] <= 4 and prev_slot[3] >= 35 and jp_n >= 14 and en_n <= 8)):
                                speaker_boundary_hits.append((key, "length inversion across speaker change"))

                # Rule A: Extreme single-slot truncation on substantial JP sentence (>=25 kana/kanji -> <15 EN chars)
                if jp_n >= SINGLE_SLOT_MIN_JP_CHARS and en_n < SINGLE_SLOT_MIN_EN_CHARS:
                    errors.append(QCFinding(
                        "qc", "error", "extreme_stripping_slot",
                        f"slot #{key}: severe truncation ({jp_n} JP chars stripped to {en_n} EN chars)", key,
                    ))
                # Rule B: Multi-sentence deletion (>=3 JP sentences & >=35 JP chars -> <20 EN chars)
                elif (jp_n >= MULTI_SENTENCE_MIN_JP_CHARS
                      and _jp_sentence_count(src_text) >= MULTI_SENTENCE_MIN_JP_SENTENCES
                      and en_n < MULTI_SENTENCE_MIN_EN_CHARS):
                    errors.append(QCFinding(
                        "qc", "error", "multi_sentence_stripping",
                        f"slot #{key}: multi-sentence JP ({jp_n} chars) stripped to {en_n} EN chars", key,
                    ))
                elif jp_n >= 20 and en_n < 16:
                    warnings.append(QCFinding(
                        "qc", "warning", "short_translation",
                        f"slot #{key}: unusually terse ({jp_n} JP -> {en_n} EN chars)", key,
                    ))
                prev_slot = (role, who, jp_n, en_n)

    # 2. Distinct segments of one ADV box can live in separate fields.
    for pairs in groups.values():
        seen_en = {}
        for key, src_text, dst_text in pairs:
            norm_src = _strip_markup(src_text).strip()
            length = _jp_char_count(src_text)
            norm_dst = " ".join(dst_text.casefold().split())
            if length < 4 or not norm_dst:
                continue
            prev = seen_en.get(norm_dst)
            if prev and prev[1] != norm_src:
                hard = min(prev[2], length) >= 7
                (errors if hard else warnings).append(QCFinding(
                    "qc", "error" if hard else "warning", "duplicate_multiline_slot",
                    f"slot #{key}: duplicates slot #{prev[0]} inside the same multi-line box", key,
                ))
            if not prev or length > prev[2]:
                seen_en[norm_dst] = (key, norm_src, length)

    # 3. Rule C: Episode-level severe systematic stripping ("penggundulan")
    if total_spoken_lines >= EPISODE_MIN_SPOKEN_LINES and total_jp_chars >= EPISODE_MIN_JP_CHARS:
        ratio = total_en_chars / max(1, total_jp_chars)
        if ratio < EPISODE_HARD_MIN_RATIO:
            errors.append(QCFinding(
                "qc", "error", "episode_severe_stripping",
                f"{sid or family.name}: episode severely stripped "
                f"({total_en_chars} EN chars / {total_jp_chars} JP chars = {ratio:.2f}x < {EPISODE_HARD_MIN_RATIO:.2f}x)",
            ))
        elif ratio < EPISODE_SOFT_WARN_RATIO:
            warnings.append(QCFinding(
                "qc", "warning", "episode_terse_ratio",
                f"{sid or family.name}: terse episode translation ratio ({ratio:.2f}x)",
            ))

    # 4. Rule D: Cross-speaker boundary shift detection (calibrated zero-FP threshold)
    if len(speaker_boundary_hits) >= 2 or (choice_shift_hits and speaker_boundary_hits):
        sample_slots = ", ".join(f"#{k}" for k, _ in speaker_boundary_hits[:5])
        errors.append(QCFinding(
            "qc", "error", "speaker_shift_detected",
            f"{sid or family.name}: possible dialogue shift across {len(speaker_boundary_hits)} speaker "
            f"boundaries ({sample_slots})",
            speaker_boundary_hits[0][0],
        ))
    elif len(speaker_boundary_hits) == 1:
        k, why = speaker_boundary_hits[0]
        warnings.append(QCFinding(
            "qc", "warning", "speaker_boundary_suspect",
            f"slot #{k}: {why}",
            k,
        ))

    # 5. Rule E: Non-blocking box-level non-self mask drop visibility
    if isinstance(pkt_lines, Mapping) and isinstance(pkt_tokens, Mapping) and box_slots:
        for box_id, keys in box_slots.items():
            non_self_expected: dict[str, str] = {}
            for k in keys:
                line = pkt_lines.get(k)
                if not isinstance(line, Mapping):
                    continue
                self_set = set(line.get("self", ()))
                for tok in worker.MASK.findall(line.get("text", "")):
                    if tok not in self_set and tok in pkt_tokens:
                        non_self_expected[tok] = str(pkt_tokens[tok])
            if not non_self_expected:
                continue
            combined_en = "\n".join(restored.get(k, "") for k in keys).casefold()
            missing_names = [
                f"{tok} ({en_val})"
                for tok, en_val in sorted(non_self_expected.items())
                if en_val and en_val.casefold() not in combined_en
            ]
            if missing_names:
                warnings.append(QCFinding(
                    "qc", "warning", "box_mask_drop",
                    f"box #{box_id} (slots #{keys[0]}..#{keys[-1]}): non-self glossary term absent from box: "
                    + ", ".join(missing_names[:3]),
                    keys[0],
                ))

    return errors, warnings


def _normalize_breaks(text: str, break_char: str = "\n") -> str:
    if not text:
        return ""
    out = text
    if break_char and break_char != "\n":
        out = out.replace(break_char, "\n")
    out = out.replace("\r\n", "\n").replace("\r", "\n").replace("\\n", "\n")
    return out


def _measure_px_54d() -> tuple[Callable[[str], int], int] | tuple[None, None]:
    """Optional Nunito-Bold 54d pixel measurer matching story_apply.wrapper()."""
    try:
        from PIL import ImageFont
        root = Path(__file__).resolve().parents[1]
        font = None
        for folder in (root / "assets" / "fonts", root / "fonts"):
            try:
                font = ImageFont.truetype(str(folder / "Nunito-Bold.ttf"), 32)
                break
            except OSError:
                continue
        if font is None:
            font = ImageFont.truetype("Nunito-Bold.ttf", 32)
        measure = lambda text: round(font.getlength(text))
        width = measure(("1234567890" * 6)[:54])
        return measure, width
    except (OSError, ImportError):
        return None, None


def _has_wrappable_space(line: str) -> bool:
    plain = _strip_markup(line).strip()
    return " " in plain and len(plain.split()) >= 3


def glued_adv_boundaries(doc, source_by_slot):
    """Inspect live arguments, since Seg.text may still contain pre-injection text."""
    brk = doc.break_char or "\n"
    for box_num, box in enumerate(doc.boxes, 1):
        for prev, nxt in zip(box.segs, box.segs[1:]):
            left, right = prev.record, nxt.record
            i = 1 if left.cmd_name == "print" else 0
            j = 1 if right.cmd_name == "print" else 0
            if i >= len(left.args) or j >= len(right.args):
                continue
            left_key, right_key = (left.uid, i), (right.uid, j)
            if left_key not in source_by_slot and right_key not in source_by_slot:
                continue
            a, b = left.args[i], right.args[j]
            edges = word_wrap.missing_space_edges(a, b, break_char=brk)
            if edges and not word_wrap.needs_inter_segment_space(
                source_by_slot.get(left_key, a), source_by_slot.get(right_key, b), break_char=brk
            ):
                yield box_num, left, i, right, j, edges


def check_compiled_bundle_health(
    scratch: Path,
    family: Family,
    sid: str,
    binding: Mapping[str, Any],
    addresses: Sequence[Mapping[str, Any]],
    restored: Mapping[str, str],
    *,
    wrap_enabled: bool = False,
    auto_insert_box: bool = False,
    expected_layout: Sequence[tuple[Any, int]] | None = None,
    expected_binary: bytes | None = None,
    expected_texts: Mapping[int, str] | None = None,
    expected_timings: Sequence[tuple[float, float]] | None = None,
    artificial_rec_indices: Sequence[int] | AbstractSet[int] | None = None,
    synth_breaker_indices: Sequence[int] | AbstractSet[int] | None = None,
) -> tuple[list[QCFinding], list[QCFinding]]:
    """Check 1 (Compiled Bundle Health) + Check 2b (Post-Compile Linebreak Compliance).

    Reopens the compiled scratch ``.unity3d`` bundle BEFORE installation across ALL 3 families
    (ADV, LipSync, Movie). Raises nothing on findings — returns ``(hard_errors, soft_warnings)``
    so callers can reject/quarantine cleanly or emit JSON reports.
    """
    errors: list[QCFinding] = []
    warnings: list[QCFinding] = []

    try:
        raw = scratch.read_bytes()
    except OSError as exc:
        return [QCFinding("health", "error", "unreadable_bundle", f"cannot read compiled bundle: {exc}")], warnings

    if not raw or not raw.startswith(_UNITY_HEADERS):
        return [QCFinding("health", "error", "invalid_unity_header", "compiled bundle lacks valid Unity container header")], warnings

    try:
        opener = (
            story_packet_opened(scratch, family, sid, asset_name=binding["asset"])
            if family is ADV else installed_bundles.opened(scratch, family, sid)
        )
        with opener as check:
            doc = check.doc
            if check.asset_name != binding["asset"]:
                errors.append(QCFinding(
                    "health", "error", "asset_name_mismatch",
                    f"compiled asset name {check.asset_name!r} != expected {binding['asset']!r}",
                ))
            target_obj = getattr(check, "text_asset_obj", None) if family is ADV else getattr(check, "mb_obj", None)
            actual_pid = getattr(check, "asset_path_id", getattr(target_obj, "path_id", None))
            if actual_pid != binding["path_id"]:
                errors.append(QCFinding(
                    "health", "error", "path_id_mismatch",
                    f"compiled path_id {actual_pid!r} != expected {binding['path_id']!r}",
                ))

            if family is ADV:
                if expected_binary is not None:
                    if check.raw_script_bytes != expected_binary or doc.to_binary() != expected_binary:
                        errors.append(QCFinding("health", "error", "def01_binary_mismatch", "DEF-01 reopen binary mismatch"))
                if expected_layout is not None:
                    actual_layout = [(b.kind, len(b.segs)) for b in doc.boxes]
                    if actual_layout != list(expected_layout):
                        errors.append(QCFinding("health", "error", "def01_layout_mismatch", "DEF-01 reopen box layout mismatch"))

                # Build exact pre-insertion -> post-insertion record index map so PA-04
                # insertions never shift address checks or leave continuations unverified.
                art_set: set[int] = set(artificial_rec_indices or ())
                brk_set: set[int] = set(synth_breaker_indices or ())
                inserted_set = art_set | brk_set
                orig_to_post = [i for i in range(len(doc.records)) if i not in inserted_set]

                # Verify PA-04 continuation boxes are non-empty and clean.
                if art_set:
                    for art_idx in sorted(art_set):
                        if not (0 <= art_idx < len(doc.records)):
                            errors.append(QCFinding(
                                "health", "error", "missing_record",
                                f"compiled ADV missing PA-04 continuation record #{art_idx}",
                            ))
                            continue
                        rec = doc.records[art_idx]
                        text_arg = rec.args[1] if rec.cmd_name == "print" and len(rec.args) >= 2 else (
                            rec.args[0] if rec.args else ""
                        )
                        if not text_arg.strip():
                            errors.append(QCFinding(
                                "health", "error", "empty_continuation_box",
                                f"compiled PA-04 continuation record #{art_idx} is empty",
                            ))
                            continue
                        if translation_inspector.japanese(text_arg):
                            errors.append(QCFinding(
                                "health", "error", "compiled_japanese_remains",
                                f"continuation record #{art_idx}: untranslated Japanese remains in compiled bundle",
                            ))
                        hz = tuple(installed_bundles.hazards(text_arg))
                        if hz:
                            errors.append(QCFinding(
                                "health", "error", "compiled_markup_hazard",
                                f"continuation record #{art_idx}: compiled markup hazard: {', '.join(hz)}",
                            ))
                        if _ILLEGAL_BREAK_HACK_RE.search(text_arg):
                            errors.append(QCFinding(
                                "qc", "error", "compiled_illegal_break",
                                f"continuation record #{art_idx}: illegal <br> or /n in compiled bundle",
                            ))
                elif artificial_rec_indices is None:
                    for idx, rec in enumerate(doc.records):
                        if continuation_box.is_continuation_record(rec):
                            text_arg = rec.args[1] if rec.cmd_name == "print" and len(rec.args) >= 2 else (
                                rec.args[0] if rec.args else ""
                            )
                            if not text_arg.strip():
                                errors.append(QCFinding(
                                    "health", "error", "empty_continuation_box",
                                    f"compiled PA-04 continuation record #{idx} is empty",
                                ))

                # Check every modified dialogue/narration/label/meta field in compiled doc.
                measure_fn, safe_width = _measure_px_54d() if wrap_enabled else (None, None)
                source_by_slot = {}
                seen_boxes: set[int] = set()
                for field in addresses:
                    role = field.get("role", "dialogue")
                    orig_raw = "".join(field["parts"])
                    orig_breaks = len(BREAK.findall(orig_raw))
                    arg_idx = field["arg"]
                    for row_idx in field["rows"]:
                        if row_idx < 0 or row_idx >= len(orig_to_post):
                            errors.append(QCFinding(
                                "health", "error", "missing_record",
                                f"compiled ADV missing record index {row_idx}",
                            ))
                            continue
                        post_idx = orig_to_post[row_idx]
                        rec = doc.records[post_idx]
                        if arg_idx >= len(rec.args):
                            errors.append(QCFinding(
                                "health", "error", "missing_record",
                                f"compiled ADV record #{post_idx} missing arg {arg_idx}",
                            ))
                            continue
                        if role in ("dialogue", "narration"):
                            source_by_slot[rec.uid, arg_idx] = orig_raw
                        compiled_text = rec.args[arg_idx]
                        if not compiled_text.strip() and orig_raw.strip():
                            errors.append(QCFinding(
                                "health", "error", "blank_compiled_slot",
                                f"record #{post_idx} ({role}): compiled text became blank",
                            ))
                            continue
                        if role != "label" and translation_inspector.japanese(compiled_text):
                            errors.append(QCFinding(
                                "health", "error", "compiled_japanese_remains",
                                f"record #{post_idx} ({role}): untranslated Japanese remains in compiled bundle",
                            ))
                        hz = tuple(installed_bundles.hazards(compiled_text))
                        if hz:
                            errors.append(QCFinding(
                                "health", "error", "compiled_markup_hazard",
                                f"record #{post_idx} ({role}): compiled markup hazard: {', '.join(hz)}",
                            ))
                        if _ILLEGAL_BREAK_HACK_RE.search(compiled_text) and not _ILLEGAL_BREAK_HACK_RE.search(orig_raw):
                            errors.append(QCFinding(
                                "qc", "error", "compiled_illegal_break",
                                f"record #{post_idx} ({role}): illegal <br> or /n in compiled bundle",
                            ))

                        # Post-compile linebreak preservation check (Check 2b):
                        # If PA-04 auto_insert_box split this box into continuation boxes, lines live across
                        # the split boxes so only enforce orig_breaks directly when box wasn't split.
                        norm = _normalize_breaks(compiled_text, doc.break_char)
                        compiled_breaks = norm.count("\n")
                        if art_set:
                            next_orig_post = (
                                orig_to_post[row_idx + 1]
                                if (row_idx + 1) < len(orig_to_post)
                                else len(doc.records)
                            )
                            was_split = any(post_idx < a < next_orig_post for a in art_set)
                        elif artificial_rec_indices is None:
                            was_split = (
                                auto_insert_box
                                and post_idx + 1 < len(doc.records)
                                and any(
                                    continuation_box.is_continuation_record(r)
                                    for r in doc.records[post_idx + 1:min(len(doc.records), post_idx + 8)]
                                )
                            )
                        else:
                            was_split = False
                        if role in ("dialogue", "narration") and orig_breaks >= 1 and compiled_breaks < orig_breaks and not was_split:
                            errors.append(QCFinding(
                                "qc", "error", "stripped_native_linebreaks",
                                f"record #{post_idx}: compiled breaks ({compiled_breaks}) < original ({orig_breaks})",
                            ))

                        # When word_wrap is ON, verify long dialogue lines actually received linebreaks
                        # (catches stripped/bypassed wrapping without false positives on unbreakable tokens).
                        if (wrap_enabled and role in ("dialogue", "narration")
                                and post_idx not in seen_boxes):
                            seen_boxes.add(post_idx)
                            for line_part in norm.split("\n"):
                                if not _has_wrappable_space(line_part):
                                    continue
                                plain_line = _strip_markup(line_part)
                                if measure_fn is not None and safe_width is not None:
                                    if measure_fn(plain_line) > int(safe_width * 1.25):
                                        errors.append(QCFinding(
                                            "qc", "error", "unwrapped_overflow_line",
                                            f"record #{post_idx}: compiled line exceeds 54d wrap width without break "
                                            f"({len(plain_line)} chars)",
                                        ))
                                        break
                                elif len(plain_line) > 80:
                                    errors.append(QCFinding(
                                        "qc", "error", "unwrapped_overflow_line",
                                        f"record #{post_idx}: compiled line exceeds safe length ({len(plain_line)} chars) without break",
                                    ))
                                    break
                            if len(norm.split("\n")) > 3:
                                warnings.append(QCFinding(
                                    "qc", "warning", "over_3_lines_box",
                                    f"record #{post_idx}: compiled box has {len(norm.split(chr(10)))} lines (>3)",
                                ))

                for box_num, _, _, _, _, edges in glued_adv_boundaries(doc, source_by_slot):
                    errors.append(QCFinding(
                        "qc", "error", "glued_multisegment_boundary",
                        f"box #{box_num}: missing space across multi-segment boundary "
                        f"({edges[0]!r} + {edges[1]!r})",
                    ))

            elif family is LIPSYNC:
                if expected_texts is not None:
                    for row_idx, expected_val in expected_texts.items():
                        if row_idx >= len(doc.all_records):
                            errors.append(QCFinding(
                                "health", "error", "missing_lipsync_row",
                                f"compiled LipSync missing row #{row_idx}",
                            ))
                            continue
                        actual_val = doc.all_records[row_idx].lines
                        if actual_val != expected_val:
                            errors.append(QCFinding(
                                "health", "error", "lipsync_roundtrip_mismatch",
                                f"compiled LipSync row #{row_idx} disagrees with written text",
                            ))
                        if is_placeholder_lines(actual_val):
                            errors.append(QCFinding(
                                "health", "error", "lipsync_placeholder",
                                f"compiled LipSync row #{row_idx} became placeholder",
                            ))
                        if translation_inspector.japanese(actual_val):
                            errors.append(QCFinding(
                                "health", "error", "compiled_japanese_remains",
                                f"compiled LipSync row #{row_idx} still contains Japanese",
                            ))
                        hz = tuple(installed_bundles.hazards(actual_val))
                        if hz:
                            errors.append(QCFinding(
                                "health", "error", "compiled_markup_hazard",
                                f"compiled LipSync row #{row_idx} markup hazard: {', '.join(hz)}",
                            ))
                for field in addresses:
                    row_idx = field["rows"][0]
                    orig_breaks = len(BREAK.findall("".join(field["parts"])))
                    if orig_breaks >= 1 and row_idx < len(doc.all_records):
                        comp_breaks = len(BREAK.findall(doc.all_records[row_idx].lines))
                        if comp_breaks < orig_breaks:
                            errors.append(QCFinding(
                                "qc", "error", "stripped_native_linebreaks",
                                f"LipSync row #{row_idx}: compiled breaks ({comp_breaks}) < original ({orig_breaks})",
                            ))

            elif family is MOVIE:
                if expected_timings is not None:
                    if len(doc.rows) != len(expected_timings):
                        errors.append(QCFinding(
                            "health", "error", "movie_row_count_mismatch",
                            f"compiled Movie rows ({len(doc.rows)}) != original ({len(expected_timings)})",
                        ))
                    else:
                        for idx, (exp_start, exp_end) in enumerate(expected_timings):
                            row = doc.rows[idx]
                            if row.start != exp_start or row.end != exp_end:
                                errors.append(QCFinding(
                                    "health", "error", "movie_timing_drift",
                                    f"compiled Movie cue #{idx}: float32 timing drifted "
                                    f"({row.start},{row.end}) != ({exp_start},{exp_end})",
                                ))
                                break
                if expected_texts is not None:
                    for row_idx, expected_val in expected_texts.items():
                        if row_idx >= len(doc.rows):
                            errors.append(QCFinding(
                                "health", "error", "missing_movie_row",
                                f"compiled Movie missing cue #{row_idx}",
                            ))
                            continue
                        actual_val = doc.rows[row_idx].text
                        if actual_val != expected_val:
                            errors.append(QCFinding(
                                "health", "error", "movie_roundtrip_mismatch",
                                f"compiled Movie cue #{row_idx} disagrees with written text",
                            ))
                        if not actual_val.strip() and expected_val.strip():
                            errors.append(QCFinding(
                                "health", "error", "blank_compiled_slot",
                                f"compiled Movie cue #{row_idx} became blank",
                            ))
                        if translation_inspector.japanese(actual_val):
                            errors.append(QCFinding(
                                "health", "error", "compiled_japanese_remains",
                                f"compiled Movie cue #{row_idx} still contains Japanese",
                            ))
                        hz = tuple(installed_bundles.hazards(actual_val))
                        if hz:
                            errors.append(QCFinding(
                                "health", "error", "compiled_markup_hazard",
                                f"compiled Movie cue #{row_idx} markup hazard: {', '.join(hz)}",
                            ))
                for field in addresses:
                    row_idx = field["rows"][0]
                    orig_breaks = len(BREAK.findall("".join(field["parts"])))
                    if orig_breaks >= 1 and row_idx < len(doc.rows):
                        comp_breaks = len(BREAK.findall(doc.rows[row_idx].text))
                        if comp_breaks < orig_breaks:
                            errors.append(QCFinding(
                                "qc", "error", "stripped_native_linebreaks",
                                f"Movie cue #{row_idx}: compiled breaks ({comp_breaks}) < original ({orig_breaks})",
                            ))
    except Exception as exc:  # noqa: BLE001
        errors.append(QCFinding("health", "error", "reopen_failed", f"compiled bundle failed reopen: {exc}"))

    return errors, warnings
