#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic substitution, verification, and restoration engine for GLOSS-01 (DL-03 / DL-07).

Pure Python standard library only. Never mutates catalogue state.
"""
from __future__ import annotations

from collections import Counter
import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .guardrails import (
    ANY_BRACKET_TOKEN_RE,
    RAW_SENTINEL,
    TOKEN_RE,
    XU003_LEAK_RE,
    check_avoid_terms,
    check_tl_note_leak,
    collect_avoid_audit_ids,
    normalize_for_inspection,
)
from .models import (
    ALLOWED_CONTEXTS,
    ActiveUnmaskedTerm,
    GlossaryDiagnostic,
    GlossaryEntry,
    GlossaryLimitError,
    ImmutableCatalogue,
    IntegrityReport,
    LedgerItem,
    MAX_CANDIDATES_PER_BOX,
    MAX_LEDGER_PER_BOX,
    MAX_RESPONSE_BODY_CHARS,
    MAX_SOURCE_BODY_CHARS,
    MAX_WORK_CHAR_INSPECTIONS,
    ProtectedSignature,
    ReferentEvidence,
    SpeakerEvidence,
    StutterSkip,
    SubstituteResult,
)
from .spans import (
    build_shadow_view,
    compute_protected_signature,
    compute_protected_spans,
    find_all_intervals,
    find_malformed_ruby_error,
    is_unexplained_bracket_adjacent,
    overlaps_any,
    shadow_exclude_intervals,
    validate_protected_output,
)

# ---------------------------------------------------------------------------
# Pinned Matching Regexes (CONTRACT.md §§3, 4)
# ---------------------------------------------------------------------------
PURE_KATAKANA_RE: re.Pattern[str] = re.compile(r"^[ァ-ヶー・＝=＆&]+$")
KATAKANA_CHAR_RE: re.Pattern[str] = re.compile(r"[ァ-ヶー]")
TRAILING_ELONGATION_RE: re.Pattern[str] = re.compile(
    r"^([ーッっ]+)(?=$|[\s。、！？!?…「」『』（）()♪☆♡～〜・,.:;\"'\\])"
)
ELONGATED_HONORIFIC_RE: re.Pattern[str] = re.compile(
    r"^(?:さ[ー～〜]+ん|く[ー～〜]+ん|ちゃ[ー～〜]+ん|さま[ー～〜]+|せんぱ[ー～〜]+い|せんせ[ー～〜]+い|きゅ[ー～〜]+ん|は[ー～〜]+ん|た[ー～〜]+ん|っち[ー～〜]+)"
)
KATAKANA_STUTTER_RE: re.Pattern[str] = re.compile(r"([ァ-ヶ]{1,2})[ーッっ]?([、・… \t\u3000]+)$")
KISHI_STUTTER_RE: re.Pattern[str] = re.compile(r"(?:^|[\s「『（(。！？!?…　]|\\n)き[、・…]+$")
FIRST_PERSON_EN_RE: re.Pattern[str] = re.compile(
    r"\b(?:I|I'm|I'll|I've|I'd|me|my|mine|myself|we|we're|we'll|we've|we'd|us|our|ours|ourselves)\b",
    re.IGNORECASE,
)


class GlossaryEngine:
    """Stateless-friendly consumer engine operating on an ImmutableCatalogue."""

    def __init__(self, catalogue: ImmutableCatalogue) -> None:
        self.catalogue = catalogue
        self.entries_by_id = catalogue.entries_by_id

        # Suffixes sorted longest-JP-first, then lexicographically
        suffix_list: List[Tuple[str, str, str]] = []
        for s_obj in catalogue.honorific_suffixes:
            for sjp in s_obj.jp:
                suffix_list.append((sjp, s_obj.slot, s_obj.en))
        suffix_list.sort(key=lambda x: (-len(x[0]), x[0]))
        self.suffixes: Tuple[Tuple[str, str, str], ...] = tuple(suffix_list)

        # Indexed candidate dispatch buckets keyed by surface[0]
        self._maskable_by_first_char: Dict[str, List[Tuple[str, GlossaryEntry]]] = {}
        self._unmasked_by_first_char: Dict[str, List[Tuple[str, GlossaryEntry]]] = {}
        self._maskable_entries_by_surface: Dict[str, List[GlossaryEntry]] = {}

        for entry in catalogue.entries:
            if entry.status != "active":
                continue
            surfaces = entry.surfaces
            if entry.category in ("character", "nickname") and entry.mode in ("auto", "context_gated"):
                for s in surfaces:
                    if s:
                        self._maskable_by_first_char.setdefault(s[0], []).append((s, entry))
                        self._maskable_entries_by_surface.setdefault(s, []).append(entry)
            elif entry.category in ("character", "guild", "term", "nickname") and entry.mode == "prompt_only":
                for s in surfaces:
                    if s:
                        self._unmasked_by_first_char.setdefault(s[0], []).append((s, entry))

    def resolve_canonical(self, entry: GlossaryEntry) -> GlossaryEntry:
        if entry.entity_id is not None:
            return self.entries_by_id[entry.entity_id]
        return entry

    def derive_tag(self, entry: GlossaryEntry) -> str:
        canon = self.resolve_canonical(entry)
        if canon.number == "plural":
            return "PL"
        pronoun = canon.pronoun or "they"
        if pronoun == "she":
            return "F"
        if pronoun == "he":
            return "M"
        if pronoun == "it":
            return "IT"
        return "U"

    def token_id_for(self, entry: GlossaryEntry) -> int:
        """Same-EN alias collapses to canonical entity_id; distinct-EN alias or nickname emits own ID."""
        if entry.surface_role == "alias" and entry.entity_id is not None:
            canon = self.entries_by_id[entry.entity_id]
            if entry.en == canon.en:
                return canon.id
        return entry.id

    @staticmethod
    def _effective_boundary(entry: GlossaryEntry, surface: str) -> str:
        if entry.boundary_override is not None:
            return entry.boundary_override
        if PURE_KATAKANA_RE.match(surface):
            return "katakana_word"
        return "none"

    @staticmethod
    def _allow_honorific_slot(entry: GlossaryEntry) -> bool:
        if entry.allow_honorific_slot is not None:
            return entry.allow_honorific_slot
        return entry.category == "character" and entry.number == "singular"

    @staticmethod
    def _context_allows(entry: GlossaryEntry, context: str) -> bool:
        return "all" in entry.contexts or context in entry.contexts

    @staticmethod
    def _is_stuttered(jp_text: str, start: int, surface: str) -> bool:
        if surface.startswith("騎士") and start >= 2:
            prefix = jp_text[max(0, start - 8) : start]
            if KISHI_STUTTER_RE.search(prefix):
                return True
        if start < 2 or not PURE_KATAKANA_RE.match(surface):
            return False
        prefix_window = jp_text[max(0, start - 6) : start]
        m = KATAKANA_STUTTER_RE.search(prefix_window)
        if not m:
            return False
        return surface.startswith(m.group(1))

    @staticmethod
    def _check_katakana_boundary(jp_text: str, start: int, end: int) -> Tuple[bool, Optional[str]]:
        if start > 0 and KATAKANA_CHAR_RE.match(jp_text[start - 1]):
            return False, None
        if end < len(jp_text) and KATAKANA_CHAR_RE.match(jp_text[end]):
            m = TRAILING_ELONGATION_RE.match(jp_text[end:])
            if m:
                return True, m.group(1)
            return False, None
        return True, None

    @staticmethod
    def _is_gated_occurrence_authorized(
        entity_id: int,
        start: int,
        end: int,
        *,
        referent_evidence: Optional[ReferentEvidence],
        active_entity_ids: Optional[Set[int]],
    ) -> bool:
        if referent_evidence is not None:
            if referent_evidence.authority != "verified":
                return False
            if referent_evidence.span_entity_ids:
                return (start, end, entity_id) in referent_evidence.span_entity_ids
            return entity_id in referent_evidence.active_entity_ids
        if active_entity_ids is not None:
            return entity_id in active_entity_ids
        return False

    def substitute(
        self,
        jp_text: str,
        *,
        context: str = "dialogue",
        referent_evidence: Optional[ReferentEvidence] = None,
        active_entity_ids: Optional[Set[int]] = None,
        is_regex_line: bool = False,
        protect_full_ruby: bool = True,
        fail_on_malformed_ruby: bool = True,
        skip_unexplained_brackets: bool = True,
        work_budget_remaining: int = MAX_WORK_CHAR_INSPECTIONS,
    ) -> SubstituteResult:
        """Substitute eligible JP terms with deterministic placeholders and build an immutable ledger."""
        if context not in ALLOWED_CONTEXTS:
            raise ValueError(f"Invalid context {context!r}; expected one of {ALLOWED_CONTEXTS}")
        if not isinstance(jp_text, str):
            raise ValueError("Source text must be a string.")
        if len(jp_text) > MAX_SOURCE_BODY_CHARS:
            raise GlossaryLimitError(
                f"Source body length {len(jp_text)} exceeds {MAX_SOURCE_BODY_CHARS} character limit."
            )
        if RAW_SENTINEL.lower() in jp_text.lower():
            raise ValueError(f"Raw JP input contains forbidden placeholder sentinel {RAW_SENTINEL!r}")

        work_units = len(jp_text) + 1
        if work_units > work_budget_remaining:
            raise GlossaryLimitError("Matching work budget exceeded before substitution.")

        protected, recognized_bracket_markup = compute_protected_spans(
            jp_text,
            is_regex_line=is_regex_line,
            protect_full_ruby=protect_full_ruby,
            fail_on_malformed_ruby=fail_on_malformed_ruby,
        )
        shadow_text, shadow_to_raw = build_shadow_view(jp_text)
        unique_chars = set(jp_text)

        candidates: List[Tuple[int, int, str, GlossaryEntry, Optional[str], bool]] = []
        stutter_skips: List[StutterSkip] = []
        active_unmasked: List[ActiveUnmaskedTerm] = []
        seen_unmasked: Set[int] = set()
        ambiguous_abstentions: List[str] = []

        def _charge_work(cost: int) -> None:
            nonlocal work_units
            work_units += cost
            if work_units > work_budget_remaining:
                raise GlossaryLimitError(
                    f"Matching work budget exceeded ({work_units} > {work_budget_remaining})."
                )

        # Indexed candidate dispatch over maskable surfaces whose first char occurs in jp_text
        text_len = max(1, len(jp_text))
        for ch in sorted(unique_chars):
            bucket = self._maskable_by_first_char.get(ch)
            if not bucket:
                continue
            for surface, entry in bucket:
                if not self._context_allows(entry, context):
                    continue
                _charge_work(text_len)
                if surface not in jp_text:
                    continue
                mode = entry.mode
                entity_id = entry.canonical_entity_id
                if mode == "context_gated" and referent_evidence is None and active_entity_ids is None:
                    continue

                excl_intervals = (
                    shadow_exclude_intervals(jp_text, shadow_text, shadow_to_raw, entry.jp_exclude)
                    if entry.jp_exclude
                    else []
                )
                boundary = self._effective_boundary(entry, surface)

                for start, end in find_all_intervals(jp_text, surface):
                    if mode == "context_gated" and not self._is_gated_occurrence_authorized(
                        entity_id,
                        start,
                        end,
                        referent_evidence=referent_evidence,
                        active_entity_ids=active_entity_ids,
                    ):
                        continue
                    if overlaps_any(start, end, protected):
                        continue
                    if excl_intervals and overlaps_any(start, end, excl_intervals):
                        continue
                    if skip_unexplained_brackets and is_unexplained_bracket_adjacent(
                        jp_text, start, end, recognized_bracket_markup
                    ):
                        continue
                    elong: Optional[str] = None
                    if boundary == "katakana_word":
                        ok, elong = self._check_katakana_boundary(jp_text, start, end)
                        if not ok:
                            continue
                    is_stuttered = self._is_stuttered(jp_text, start, surface)
                    candidates.append((start, end, surface, entry, elong, is_stuttered))
                    if len(candidates) > MAX_CANDIDATES_PER_BOX:
                        raise GlossaryLimitError(
                            f"Candidate occurrences exceed per-box limit of {MAX_CANDIDATES_PER_BOX}."
                        )

        # Deterministic ranking: longest span -> nickname priority -> earliest start
        candidates.sort(
            key=lambda c: (
                -(c[1] - c[0]),
                0 if c[3].category == "nickname" else 1,
                c[0],
            )
        )

        # Group equal-priority ties on identical span to prevent arbitrary fallback (DL-03)
        tie_groups: Dict[Tuple[int, int, int], List[int]] = {}
        for c in candidates:
            key = (c[0], c[1], 0 if c[3].category == "nickname" else 1)
            tie_groups.setdefault(key, []).append(c[3].id)

        winning: List[Tuple[int, int, str, GlossaryEntry, Optional[str], bool]] = []
        occupied: List[Tuple[int, int]] = []
        abstained_keys: Set[Tuple[int, int, int]] = set()
        for cand in candidates:
            if overlaps_any(cand[0], cand[1], occupied):
                continue
            tkey = (cand[0], cand[1], 0 if cand[3].category == "nickname" else 1)
            ids_at_key = tie_groups[tkey]
            if len(set(ids_at_key)) > 1:
                if tkey not in abstained_keys:
                    abstained_keys.add(tkey)
                    occupied.append((cand[0], cand[1]))
                    ambiguous_abstentions.append(
                        f"Abstained on ambiguous equal-priority span {cand[2]!r} (entries {sorted(set(ids_at_key))})."
                    )
                continue
            winning.append(cand)
            occupied.append((cand[0], cand[1]))
        winning.sort(key=lambda c: c[0])

        accepted: List[Tuple[int, int, str, GlossaryEntry, Optional[str]]] = []
        for start, end, surface, entry, elong, is_stuttered in winning:
            if is_stuttered:
                snippet = jp_text[max(0, start - 6) : min(len(jp_text), end + 4)]
                stutter_skips.append(StutterSkip(snippet=snippet, surface=surface, entry_ids=(entry.id,)))
                if entry.id not in seen_unmasked:
                    seen_unmasked.add(entry.id)
                    active_unmasked.append(
                        ActiveUnmaskedTerm(
                            entry_id=entry.id,
                            category=entry.category,
                            jp=entry.jp,
                            en=entry.en,
                            target_hint=entry.target_hint,
                            speaker_hint=entry.speaker_hint,
                        )
                    )
            else:
                accepted.append((start, end, surface, entry, elong))

        if len(accepted) > MAX_LEDGER_PER_BOX:
            raise GlossaryLimitError(
                f"Ledger occurrences ({len(accepted)}) exceed per-box limit of {MAX_LEDGER_PER_BOX}."
            )

        out_parts: List[str] = []
        ledger: List[LedgerItem] = []
        cursor = 0

        for idx_i, (start, end, _surface, entry, elong) in enumerate(accepted):
            next_start = accepted[idx_i + 1][0] if idx_i + 1 < len(accepted) else len(jp_text)
            out_parts.append(jp_text[cursor:start])

            tag = self.derive_tag(entry)
            token_id = self.token_id_for(entry)
            entity_id = entry.canonical_entity_id
            restore_en = self.entries_by_id[token_id].en

            slot: Optional[str] = None
            slot_en: Optional[str] = None
            consume_end = end

            if self._allow_honorific_slot(entry) and elong is None and end < next_start:
                tail = jp_text[end:next_start]
                if not ELONGATED_HONORIFIC_RE.match(tail):
                    blocked = any(tail.startswith(lex) for lex in self.catalogue.suffix_lexeme_excludes)
                    if not blocked:
                        for suf_jp, suf_slot, suf_en in self.suffixes:
                            if tail.startswith(suf_jp) and not overlaps_any(
                                end, end + len(suf_jp), protected
                            ):
                                slot = suf_slot
                                slot_en = suf_en
                                consume_end = end + len(suf_jp)
                                break

            token = (
                f"[[G_{tag}_{token_id:04d}:{slot}]]"
                if slot
                else f"[[G_{tag}_{token_id:04d}]]"
            )
            out_parts.append(token)
            ledger.append(
                LedgerItem(
                    token=token,
                    tag=tag,
                    token_id=token_id,
                    entity_id=entity_id,
                    source_entry_id=entry.id,
                    en=restore_en,
                    slot=slot,
                    slot_en=slot_en,
                    matched_jp=jp_text[start:consume_end],
                )
            )
            cursor = consume_end

        out_parts.append(jp_text[cursor:])
        masked_jp = "".join(out_parts)

        # Indexed dispatch for active-line unmasked prompt_only terms
        for ch in sorted(unique_chars):
            bucket = self._unmasked_by_first_char.get(ch)
            if not bucket:
                continue
            for surface, entry in bucket:
                if entry.id in seen_unmasked or not self._context_allows(entry, context):
                    continue
                _charge_work(text_len)
                if surface not in jp_text:
                    continue
                excl_intervals = (
                    shadow_exclude_intervals(jp_text, shadow_text, shadow_to_raw, entry.jp_exclude)
                    if entry.jp_exclude
                    else []
                )
                boundary = self._effective_boundary(entry, surface)
                matched = False
                for s, e in find_all_intervals(jp_text, surface):
                    if overlaps_any(s, e, protected):
                        continue
                    if excl_intervals and overlaps_any(s, e, excl_intervals):
                        continue
                    if skip_unexplained_brackets and is_unexplained_bracket_adjacent(
                        jp_text, s, e, recognized_bracket_markup
                    ):
                        continue
                    if boundary == "katakana_word":
                        ok, _ = self._check_katakana_boundary(jp_text, s, e)
                        if not ok:
                            continue
                    matched = True
                    break
                if matched:
                    seen_unmasked.add(entry.id)
                    active_unmasked.append(
                        ActiveUnmaskedTerm(
                            entry_id=entry.id,
                            category=entry.category,
                            jp=entry.jp,
                            en=entry.en,
                            target_hint=entry.target_hint,
                            speaker_hint=entry.speaker_hint,
                        )
                    )

        return SubstituteResult(
            masked_jp=masked_jp,
            ledger=tuple(ledger),
            active_unmasked_terms=tuple(active_unmasked),
            stutter_skips=tuple(stutter_skips),
            ambiguous_abstentions=tuple(ambiguous_abstentions),
            work_units=work_units,
        )

    def verify_and_restore(
        self,
        en_text: str,
        ledger: Sequence[LedgerItem],
        *,
        context: str = "dialogue",
        speaker_evidence: Optional[SpeakerEvidence] = None,
        speaker_id: Optional[int] = None,
        active_unmasked_terms: Sequence[ActiveUnmaskedTerm] = (),
        stutter_skips: Sequence[StutterSkip] = (),
        source_signature: Optional[ProtectedSignature] = None,
        reject_token_bracket_drift: bool = True,
    ) -> IntegrityReport:
        """Verify placeholders, occurrence waivers, protected markup, and guardrails; restore EN."""
        if context not in ALLOWED_CONTEXTS:
            raise ValueError(f"Invalid context {context!r}; expected one of {ALLOWED_CONTEXTS}")
        if not isinstance(en_text, str):
            raise ValueError("Response text must be a string.")
        if len(en_text) > MAX_RESPONSE_BODY_CHARS:
            raise GlossaryLimitError(
                f"Response body length {len(en_text)} exceeds {MAX_RESPONSE_BODY_CHARS} character limit."
            )

        hard_errors: List[str] = []
        soft_flags: List[str] = []
        avoid_warnings: List[str] = []
        review_reasons: List[str] = []
        diagnostics: List[GlossaryDiagnostic] = []

        # Determine effective verified speaker_id (unknown/display-only never grants waivers)
        effective_speaker_id: Optional[int]
        if speaker_evidence is not None:
            effective_speaker_id = (
                speaker_evidence.speaker_entity_id if speaker_evidence.source == "verified" else None
            )
        else:
            effective_speaker_id = speaker_id

        norm_en = normalize_for_inspection(en_text)
        _, norm_bracket_markup = compute_protected_spans(
            norm_en,
            protect_full_ruby=True,
            fail_on_malformed_ruby=False,
        )

        expected_counts = Counter(item.token for item in ledger)
        expected_by_id: Dict[int, Set[str]] = {}
        item_by_token: Dict[str, LedgerItem] = {}
        for item in ledger:
            expected_by_id.setdefault(item.token_id, set()).add(item.token)
            item_by_token[item.token] = item

        found_tokens: List[str] = []
        for m in ANY_BRACKET_TOKEN_RE.finditer(norm_en):
            raw_tok = m.group(0)
            tm = TOKEN_RE.fullmatch(raw_tok)
            if not tm:
                msg = f"Malformed placeholder token syntax: {raw_tok!r}"
                hard_errors.append(msg)
                diagnostics.append(GlossaryDiagnostic(code="MALFORMED_TOKEN", severity="error", message=msg))
                continue
            tid = int(tm.group(2))
            if raw_tok not in expected_counts:
                if tid in expected_by_id:
                    msg = f"Mutated tag/slot on token {raw_tok!r}; expected one of {sorted(expected_by_id[tid])}"
                    code = "MUTATED_TOKEN"
                else:
                    msg = f"Unknown placeholder ID not in ledger: {raw_tok!r}"
                    code = "UNKNOWN_TOKEN"
                hard_errors.append(msg)
                diagnostics.append(GlossaryDiagnostic(code=code, severity="error", message=msg))
                continue
            if reject_token_bracket_drift and is_unexplained_bracket_adjacent(
                norm_en, m.start(), m.end(), norm_bracket_markup
            ):
                msg = f"Unexplained bracket adjacency around placeholder token {raw_tok!r}"
                hard_errors.append(msg)
                diagnostics.append(GlossaryDiagnostic(code="BRACKET_ADJACENCY_DRIFT", severity="error", message=msg))
                continue
            found_tokens.append(raw_tok)

        # Residual leaks after removing valid exact tokens
        stripped_valid = TOKEN_RE.sub("", norm_en)
        for lm in XU003_LEAK_RE.finditer(stripped_valid):
            msg = f"Leaked or malformed placeholder remnant: {lm.group(0)!r}"
            hard_errors.append(msg)
            diagnostics.append(GlossaryDiagnostic(code="XU003_RESIDUAL_LEAK", severity="error", message=msg))

        # Occurrence-level ledger verification
        output_counts = Counter(found_tokens)
        has_first_person_en = bool(FIRST_PERSON_EN_RE.search(norm_en))

        for tok, in_count in expected_counts.items():
            out_count = output_counts.get(tok, 0)
            item = item_by_token[tok]
            canon = self.entries_by_id[item.entity_id]

            if out_count == in_count:
                continue
            if out_count > in_count:
                msg = f"In-ledger token duplication for {tok}: input={in_count}, output={out_count}"
                soft_flags.append(msg)
                review_reasons.append("token_duplication")
                diagnostics.append(GlossaryDiagnostic(code="TOKEN_DUPLICATION", severity="soft_flag", message=msg))
                continue

            if out_count >= 1 and in_count >= 2:
                continue

            # out_count == 0
            if context in ("ui", "unit_name", "profile"):
                msg = f"Required {context} placeholder dropped (output==0): {tok}"
                hard_errors.append(msg)
                diagnostics.append(GlossaryDiagnostic(code="STRUCTURED_DROP", severity="error", message=msg))
                continue

            if effective_speaker_id is not None and item.entity_id == effective_speaker_id:
                if not canon.has_explicit_self_ref_style:
                    msg = f"Self-reference drop for {tok} with absent self_ref_style requires review."
                    soft_flags.append(msg)
                    review_reasons.append("missing_self_ref_style")
                    diagnostics.append(
                        GlossaryDiagnostic(code="SELF_REF_STYLE_ABSENT", severity="soft_flag", message=msg)
                    )
                    continue
                if canon.self_ref_style == "first_person":
                    continue
                if canon.self_ref_style == "mixed" and has_first_person_en:
                    continue
                msg = (
                    f"Self-reference drop for {tok} (self_ref_style={canon.self_ref_style!r}): "
                    f"input={in_count}, output=0"
                )
                soft_flags.append(msg)
                review_reasons.append("self_ref_review")
                diagnostics.append(GlossaryDiagnostic(code="SELF_REF_DROP", severity="soft_flag", message=msg))
                continue

            if effective_speaker_id is not None and effective_speaker_id in canon.members:
                # Inherited group member waiver (distinguished from self-ref)
                continue

            msg = f"Token drop for {tok}: input={in_count}, output=0"
            soft_flags.append(msg)
            review_reasons.append("token_drop")
            diagnostics.append(GlossaryDiagnostic(code="TOKEN_DROP", severity="soft_flag", message=msg))

        if hard_errors:
            return IntegrityReport(
                status="hard_reject",
                restored_en=None,
                hard_errors=tuple(hard_errors),
                soft_flags=tuple(soft_flags),
                avoid_warnings=tuple(avoid_warnings),
                review_reasons=tuple(review_reasons),
                diagnostics=tuple(diagnostics),
            )

        # Order-independent 1:1 restoration using callable replacement
        def _replace_token(m: re.Match[str]) -> str:
            item = item_by_token[m.group(0)]
            if item.slot_en is not None:
                return f"{item.en}{item.slot_en}"
            if item.slot:
                return f"{item.en}{self.catalogue.slot_to_en[item.slot]}"
            return item.en

        restored = TOKEN_RE.sub(_replace_token, en_text)

        # Duplicate trailing honorific suffix deduplication using callable replacement
        for item in ledger:
            if item.slot_en:
                replacement = f"{item.en}{item.slot_en}"
                dup_pat = re.compile(
                    rf"{re.escape(item.en)}{re.escape(item.slot_en)}(?:\s*{re.escape(item.slot_en)})+",
                    re.IGNORECASE,
                )
                restored = dup_pat.sub(lambda _m, rep=replacement: rep, restored)

        # Post-restoration leak check
        if XU003_LEAK_RE.search(restored):
            msg = "Post-restoration placeholder leak detected."
            diagnostics.append(GlossaryDiagnostic(code="POST_RESTORE_LEAK", severity="error", message=msg))
            return IntegrityReport(
                status="hard_reject",
                restored_en=None,
                hard_errors=(msg,),
                soft_flags=tuple(soft_flags),
                avoid_warnings=tuple(avoid_warnings),
                review_reasons=tuple(review_reasons),
                diagnostics=tuple(diagnostics),
            )

        # Source-aware protected markup check (distinguishes structural markup from layout wrapping)
        if source_signature is not None:
            prot_errs = validate_protected_output(source_signature, restored)
            for pe in prot_errs:
                hard_errors.append(pe)
                diagnostics.append(GlossaryDiagnostic(code="PROTECTED_MARKUP_DRIFT", severity="error", message=pe))
        else:
            ruby_err = find_malformed_ruby_error(restored)
            if ruby_err is not None:
                hard_errors.append(ruby_err)
                diagnostics.append(GlossaryDiagnostic(code="PROTECTED_MARKUP_DRIFT", severity="error", message=ruby_err))

        # Post-restoration guardrails on normalized inspection copy
        norm_restored = normalize_for_inspection(restored)
        tl_err = check_tl_note_leak(norm_restored)
        if tl_err is not None:
            hard_errors.append(tl_err)
            diagnostics.append(GlossaryDiagnostic(code="TL_NOTE_LEAK", severity="error", message=tl_err))

        stutter_entry_ids: List[int] = []
        for sk in stutter_skips:
            for e in self._maskable_entries_by_surface.get(sk.surface, ()):
                if self._context_allows(e, context):
                    stutter_entry_ids.append(e.id)

        audit_ids = collect_avoid_audit_ids(
            ledger=ledger,
            expected_counts=dict(expected_counts),
            output_counts=dict(output_counts),
            active_unmasked_entry_ids=[t.entry_id for t in active_unmasked_terms],
            stutter_entry_ids=stutter_entry_ids,
            entries_by_id=self.entries_by_id,
            token_id_fn=self.token_id_for,
        )
        av_hard, av_soft, av_warn = check_avoid_terms(norm_restored, audit_ids, self.entries_by_id)
        for h in av_hard:
            hard_errors.append(h)
            diagnostics.append(GlossaryDiagnostic(code="AVOID_ERROR", severity="error", message=h))
        for s in av_soft:
            soft_flags.append(s)
            review_reasons.append("avoid_warning")
            diagnostics.append(GlossaryDiagnostic(code="AVOID_WARNING", severity="soft_flag", message=s))
        for w in av_warn:
            avoid_warnings.append(w)
            diagnostics.append(GlossaryDiagnostic(code="AVOID_ADVISORY", severity="advisory", message=w))

        if hard_errors:
            return IntegrityReport(
                status="hard_reject",
                restored_en=None,
                hard_errors=tuple(hard_errors),
                soft_flags=tuple(soft_flags),
                avoid_warnings=tuple(avoid_warnings),
                review_reasons=tuple(review_reasons),
                diagnostics=tuple(diagnostics),
            )

        status = "soft_flag" if soft_flags else "pass"
        return IntegrityReport(
            status=status,
            restored_en=restored,
            hard_errors=(),
            soft_flags=tuple(soft_flags),
            avoid_warnings=tuple(avoid_warnings),
            review_reasons=tuple(review_reasons),
            diagnostics=tuple(diagnostics),
        )


def compute_source_signature(text: str) -> ProtectedSignature:
    """Public helper returning source ProtectedSignature for session capture."""
    return compute_protected_signature(text)
