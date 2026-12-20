#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Immutable export generations, envelope validation, session budget, and response verification.

Pure Python standard library only. Zero Tk or Misora host dependencies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
import secrets
from typing import Callable, Dict, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .engine import GlossaryEngine
from .guardrails import (
    XU003_LEAK_RE,
    check_avoid_terms,
    check_tl_note_leak,
    normalize_for_inspection,
)
from .models import (
    ActiveUnmaskedTerm,
    CONTRACT_REVISION,
    CONSUMER_PROFILE,
    GlossaryDiagnostic,
    GlossaryLimitError,
    GlossarySessionError,
    ImmutableCatalogue,
    IntegrityReport,
    LedgerItem,
    MAX_AGGREGATE_RESPONSE_BYTES,
    MAX_AGGREGATE_SOURCE_BYTES,
    MAX_EXPORT_TARGETS,
    MAX_RESPONSE_BODY_CHARS,
    MAX_SESSION_PAYLOAD_BYTES,
    MAX_WORK_CHAR_INSPECTIONS,
    ProtectedSignature,
    ReferentEvidence,
    SCHEMA_VERSION,
    SpeakerEvidence,
    StutterSkip,
    freeze_mapping,
)
from .spans import validate_protected_output

_OUTER_FENCE_START_RE = re.compile(r"^\s*(`{3,}|~{3,})[a-zA-Z0-9_-]*\s*$")
_OUTER_FENCE_END_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
_ENVELOPE_HEADER_RE = re.compile(r"^GLOSS-SESSION:\s*([A-Za-z0-9_-]{22,128})\s*$")
_ENVELOPE_DETECT_RE = re.compile(r"^GLOSS-SESSION\s*:", re.IGNORECASE)
_SPARSE_ASCII_HEADER_RE = re.compile(r"^@@#([0-9]+)\|(.*)$")
_META_DIRECTIVE_RE = re.compile(r"^@@!(?:title|subtitle|summary)\b", re.IGNORECASE)
_STRICT_META_DIRECTIVE_RE = re.compile(r"^@@!(title|subtitle|summary)$")
_CSIF_BODY_UNESCAPE_RE = re.compile(r"^\\+@@")

METADATA_DIRECTIVE_ORDER: Tuple[str, ...] = ("title", "subtitle", "summary")
_METADATA_ORDER_RANK: Mapping[str, int] = {
    name: idx for idx, name in enumerate(METADATA_DIRECTIVE_ORDER)
}


def generate_session_nonce() -> str:
    """Generate a CSPRNG session nonce (>= 128 bits entropy, URL-safe ASCII)."""
    return secrets.token_urlsafe(24)


def compute_text_sha256(text: str) -> str:
    """Compute canonical UTF-8 SHA-256 digest of a source text."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _try_unwrap_fence_lines(lines: List[str], *, strict: bool) -> Optional[str]:
    if len(lines) < 2:
        return None
    m_open = _OUTER_FENCE_START_RE.match(lines[0])
    m_close = _OUTER_FENCE_END_RE.match(lines[-1])
    if not m_open or not m_close:
        return None
    open_seq = m_open.group(1)
    close_seq = m_close.group(1)
    fence_char = open_seq[0]
    fence_len = len(open_seq)
    if close_seq[0] != fence_char or len(close_seq) < fence_len:
        if strict:
            raise GlossarySessionError(
                "Mismatched Markdown code fence delimiters in glossary response."
            )
        return None
    interior = lines[1:-1]
    same_fence_re = re.compile(
        rf"^\s*{re.escape(fence_char)}{{{fence_len},}}(?:[a-zA-Z0-9_-]*)?\s*$"
    )
    for inner_line in interior:
        if same_fence_re.match(inner_line):
            if strict:
                raise GlossarySessionError(
                    "Multiple Markdown code fences are forbidden in glossary responses."
                )
            return None
    return "\n".join(interior)


def _strip_optional_outer_fence(text: str, *, strict: bool = False) -> Tuple[str, bool]:
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    lines = normalized.split("\n")
    unwrapped = _try_unwrap_fence_lines(lines, strict=strict)
    if unwrapped is not None:
        return unwrapped, True
    # Also tolerate leading/trailing empty lines around a single clean outer fence
    stripped_lines = normalized.strip().split("\n")
    unwrapped = _try_unwrap_fence_lines(stripped_lines, strict=strict)
    if unwrapped is not None:
        return unwrapped, True
    return normalized, False


def has_glossary_envelope(text: str) -> bool:
    """Return True if clipboard/import text carries a GLOSS-SESSION envelope marker."""
    if not text:
        return False
    body, _ = _strip_optional_outer_fence(text, strict=False)
    for raw_line in body.split("\n"):
        s = raw_line.strip()
        if not s:
            continue
        if _ENVELOPE_DETECT_RE.match(s):
            return True
        if s.startswith("@@"):
            # Stop at first CSIF header if no envelope preceded it
            break
    # Also check anywhere at line start in case of preamble before GLOSS-SESSION:
    for raw_line in body.split("\n"):
        if _ENVELOPE_DETECT_RE.match(raw_line.lstrip()):
            return True
    return False


def extract_glossary_envelope(text: str) -> Tuple[str, str]:
    """Validate and remove the GLOSS-SESSION envelope; reject unsolicited preamble."""
    if not isinstance(text, str) or not text.strip():
        raise GlossarySessionError("Glossary response is empty.")

    raw_bytes = len(text.encode("utf-8"))
    if raw_bytes > MAX_AGGREGATE_RESPONSE_BYTES:
        raise GlossaryLimitError(
            f"Glossary response payload ({raw_bytes} bytes) exceeds {MAX_AGGREGATE_RESPONSE_BYTES} byte limit."
        )

    unwrapped, _ = _strip_optional_outer_fence(text, strict=True)
    lines = unwrapped.split("\n")
    if not lines:
        raise GlossarySessionError("Glossary response is empty.")

    first_line = lines[0].rstrip("\r")
    m = _ENVELOPE_HEADER_RE.fullmatch(first_line)
    if not m:
        if any(_ENVELOPE_DETECT_RE.match(l.lstrip()) for l in lines):
            raise GlossarySessionError(
                "Malformed GLOSS-SESSION envelope or unsolicited preamble before GLOSS-SESSION header."
            )
        raise GlossarySessionError("Missing required 'GLOSS-SESSION: <nonce>' header on line 1.")

    nonce = m.group(1)
    csif_body = "\n".join(lines[1:])
    return nonce, csif_body


@dataclass(frozen=True)
class ParsedSparseBlock:
    """Canonical sparse CSIF block parsed from a glossary response."""

    sparse_address: int
    normalized_header: str
    text: str
    raw_header: str


@dataclass(frozen=True)
class ParsedSparseDocument:
    """Canonical sparse CSIF response with optional leading Box 0 metadata directives."""

    metadata: Mapping[str, str]
    metadata_order: Tuple[str, ...] = ()
    blocks: Tuple[ParsedSparseBlock, ...] = ()


def parse_canonical_sparse_csif_with_metadata(
    csif_body: str,
    *,
    allow_metadata: bool = False,
    allow_metadata_only: bool = False,
    allowed_metadata_fields: Optional[Sequence[str]] = None,
) -> ParsedSparseDocument:
    """Parse strict canonical sparse CSIF with optional leading Box 0 metadata directives.

    When `allow_metadata=False` (GUI GLOSS-01 default), all `@@!title`/`@@!subtitle`/
    `@@!summary` directives are hard-rejected. When `allow_metadata=True`, only exact
    standalone lowercase directives in canonical order (`title` -> `subtitle` -> `summary`)
    strictly before the first `@@#N|...` block are accepted.
    """
    allowed_meta_set: FrozenSet[str]
    if allowed_metadata_fields is not None:
        unknown = [f for f in allowed_metadata_fields if f not in _METADATA_ORDER_RANK]
        if unknown:
            raise GlossarySessionError(f"Unsupported allowed metadata field(s): {unknown!r}")
        allowed_meta_set = frozenset(allowed_metadata_fields)
    else:
        allowed_meta_set = frozenset(METADATA_DIRECTIVE_ORDER)

    normalized = (csif_body or "").replace("\r\n", "\n").replace("\r", "\n")
    if normalized.endswith("\n"):
        normalized = normalized[:-1]
    lines = normalized.split("\n")

    metadata: Dict[str, str] = {}
    metadata_order: List[str] = []
    last_meta_rank = -1
    seen_dialogue = False

    blocks: List[ParsedSparseBlock] = []
    seen_addresses: Set[int] = set()
    current_meta_key: Optional[str] = None
    current_addr: Optional[int] = None
    current_header_suffix: str = ""
    current_raw_header: str = ""
    current_body: List[str] = []

    def _flush() -> None:
        nonlocal current_meta_key, current_addr, current_header_suffix, current_raw_header, current_body
        if current_meta_key is not None:
            body_text = "\n".join(current_body)
            if len(body_text) > MAX_RESPONSE_BODY_CHARS:
                raise GlossaryLimitError(
                    f"Response body for metadata @@!{current_meta_key} exceeds {MAX_RESPONSE_BODY_CHARS} characters."
                )
            metadata[current_meta_key] = body_text
            metadata_order.append(current_meta_key)
            current_meta_key = None
            current_body = []
        elif current_addr is not None:
            body_text = "\n".join(current_body)
            if len(body_text) > MAX_RESPONSE_BODY_CHARS:
                raise GlossaryLimitError(
                    f"Response body for Box #{current_addr} exceeds {MAX_RESPONSE_BODY_CHARS} characters."
                )
            blocks.append(
                ParsedSparseBlock(
                    sparse_address=current_addr,
                    normalized_header=current_header_suffix,
                    text=body_text,
                    raw_header=current_raw_header,
                )
            )
            current_addr = None
            current_header_suffix = ""
            current_raw_header = ""
            current_body = []

    for line in lines:
        stripped_ws = line.lstrip(" \t")
        if stripped_ws.startswith("@@"):
            if line != stripped_ws:
                raise GlossarySessionError(
                    f"Indented CSIF header is forbidden in canonical glossary responses: {line!r}"
                )
            if line.startswith("@@!"):
                if not allow_metadata:
                    if _META_DIRECTIVE_RE.match(line):
                        raise GlossarySessionError(
                            "Metadata directives (@@!title/@@!subtitle/@@!summary) are forbidden in glossary responses."
                        )
                    raise GlossarySessionError(
                        f"Non-sparse or non-canonical CSIF header in glossary response: {line!r}"
                    )
                if seen_dialogue:
                    raise GlossarySessionError(
                        f"Metadata directive {line!r} must appear strictly before the first sparse @@#N|... block."
                    )
                m_meta = _STRICT_META_DIRECTIVE_RE.fullmatch(line)
                if not m_meta:
                    raise GlossarySessionError(
                        f"Malformed or inline metadata directive is forbidden in canonical glossary responses: {line!r}"
                    )
                field_name = m_meta.group(1)
                if field_name not in allowed_meta_set:
                    raise GlossarySessionError(
                        f"Unrequested metadata directive @@!{field_name} in glossary response."
                    )
                if field_name in metadata or current_meta_key == field_name:
                    raise GlossarySessionError(
                        f"Duplicate metadata directive @@!{field_name} in glossary response."
                    )
                rank = _METADATA_ORDER_RANK[field_name]
                if rank <= last_meta_rank:
                    raise GlossarySessionError(
                        f"Out-of-order metadata directive @@!{field_name}; expected canonical order title -> subtitle -> summary."
                    )
                _flush()
                last_meta_rank = rank
                current_meta_key = field_name
                continue

            if _META_DIRECTIVE_RE.match(line):
                raise GlossarySessionError(
                    "Metadata directives (@@!title/@@!subtitle/@@!summary) are forbidden in glossary responses."
                )
            m = _SPARSE_ASCII_HEADER_RE.fullmatch(line)
            if not m:
                raise GlossarySessionError(
                    f"Non-sparse or non-canonical CSIF header in glossary response: {line!r}"
                )
            idx_str, suffix = m.group(1), m.group(2)
            if not idx_str.isascii() or not idx_str.isdigit():
                raise GlossarySessionError(f"Non-ASCII sparse address in header: {line!r}")
            addr = int(idx_str)
            if addr < 1:
                raise GlossarySessionError(f"Sparse address must be >= 1, got #{addr}.")
            if addr in seen_addresses:
                raise GlossarySessionError(f"Duplicate sparse address #{addr} in glossary response.")
            seen_addresses.add(addr)
            _flush()
            seen_dialogue = True
            current_addr = addr
            current_header_suffix = suffix
            current_raw_header = line
            continue

        if current_addr is None and current_meta_key is None:
            if line.strip() == "":
                continue
            raise GlossarySessionError(
                f"Unsolicited preamble before first sparse CSIF header: {line!r}"
            )

        if _CSIF_BODY_UNESCAPE_RE.match(line):
            current_body.append(line[1:])
        else:
            current_body.append(line)

    _flush()
    if not blocks:
        if allow_metadata and allow_metadata_only and metadata_order:
            return ParsedSparseDocument(
                metadata=freeze_mapping(metadata),
                metadata_order=tuple(metadata_order),
                blocks=(),
            )
        raise GlossarySessionError("Glossary response contains no sparse dialogue blocks.")
    if len(blocks) > MAX_EXPORT_TARGETS:
        raise GlossaryLimitError(
            f"Glossary response block count ({len(blocks)}) exceeds {MAX_EXPORT_TARGETS}."
        )
    return ParsedSparseDocument(
        metadata=freeze_mapping(metadata),
        metadata_order=tuple(metadata_order),
        blocks=tuple(blocks),
    )


def parse_canonical_sparse_csif(csif_body: str) -> Tuple[ParsedSparseBlock, ...]:
    """Parse strict canonical sparse CSIF without preamble or metadata directives."""
    return parse_canonical_sparse_csif_with_metadata(
        csif_body,
        allow_metadata=False,
        allow_metadata_only=False,
    ).blocks


@dataclass(frozen=True)
class ExportTarget:
    """Immutable snapshot of one eligible exported dialogue/narration box."""

    sparse_address: int
    primary_record_uid: int
    source_sha256: str
    original_clean_text: str
    normalized_header: str
    original_speaker: str
    kind: str
    segment_signature: Tuple[int, Tuple[int, ...]]
    eligibility: str
    speaker_evidence: SpeakerEvidence
    referent_evidence: ReferentEvidence
    masked_text: str
    occurrence_ledger: Tuple[LedgerItem, ...]
    active_unmasked_terms: Tuple[ActiveUnmaskedTerm, ...]
    stutter_skips: Tuple[StutterSkip, ...]
    protected_signature: ProtectedSignature
    ambiguous_abstentions: Tuple[str, ...] = ()

    def estimate_bytes(self) -> int:
        size = (
            len(self.original_clean_text) * 2
            + len(self.masked_text) * 2
            + len(self.normalized_header) * 2
            + len(self.original_speaker) * 2
            + 256
        )
        size += len(self.occurrence_ledger) * 192
        size += len(self.active_unmasked_terms) * 128
        size += len(self.stutter_skips) * 96
        return size


@dataclass(frozen=True)
class ExportGeneration:
    """Immutable export session bound to one document lifetime and catalogue digest."""

    document_lifetime_id: str
    generation_nonce: str
    configuration_epoch: int
    schema_version: int
    contract_revision: int
    profile: str
    catalogue_sha256: str
    immutable_catalogue: ImmutableCatalogue
    exported_targets: Tuple[ExportTarget, ...]
    targets_by_uid: Mapping[int, ExportTarget]
    targets_by_address: Mapping[int, ExportTarget]
    remaining_target_uids: FrozenSet[int]
    consumed_target_uids: FrozenSet[int]
    estimated_bytes: int

    def with_consumed_uids(self, newly_consumed: Iterable[int]) -> "ExportGeneration":
        added = frozenset(int(u) for u in newly_consumed) & self.remaining_target_uids
        if not added:
            return self
        return ExportGeneration(
            document_lifetime_id=self.document_lifetime_id,
            generation_nonce=self.generation_nonce,
            configuration_epoch=self.configuration_epoch,
            schema_version=self.schema_version,
            contract_revision=self.contract_revision,
            profile=self.profile,
            catalogue_sha256=self.catalogue_sha256,
            immutable_catalogue=self.immutable_catalogue,
            exported_targets=self.exported_targets,
            targets_by_uid=self.targets_by_uid,
            targets_by_address=self.targets_by_address,
            remaining_target_uids=self.remaining_target_uids - added,
            consumed_target_uids=self.consumed_target_uids | added,
            estimated_bytes=self.estimated_bytes,
        )


def build_export_generation(
    *,
    document_lifetime_id: str,
    configuration_epoch: int,
    catalogue: ImmutableCatalogue,
    targets: Sequence[ExportTarget],
    generation_nonce: Optional[str] = None,
) -> ExportGeneration:
    """Construct a privately owned immutable ExportGeneration from validated ExportTargets."""
    if not targets:
        raise GlossarySessionError("Cannot publish an ExportGeneration with zero eligible targets.")
    if len(targets) > MAX_EXPORT_TARGETS:
        raise GlossaryLimitError(f"Export target count ({len(targets)}) exceeds {MAX_EXPORT_TARGETS}.")

    agg_source_bytes = sum(len(t.original_clean_text.encode("utf-8")) for t in targets)
    if agg_source_bytes > MAX_AGGREGATE_SOURCE_BYTES:
        raise GlossaryLimitError(
            f"Aggregate source payload ({agg_source_bytes} bytes) exceeds {MAX_AGGREGATE_SOURCE_BYTES} limit."
        )

    total_ledger = sum(len(t.occurrence_ledger) for t in targets)
    if total_ledger > 16_384:
        raise GlossaryLimitError(
            f"Aggregate generation ledger occurrences ({total_ledger}) exceeds 16384 limit."
        )

    targets_by_uid: Dict[int, ExportTarget] = {}
    targets_by_address: Dict[int, ExportTarget] = {}
    for t in targets:
        if t.primary_record_uid in targets_by_uid:
            raise GlossarySessionError(f"Ambiguous duplicate target record UID {t.primary_record_uid}.")
        if t.sparse_address in targets_by_address:
            raise GlossarySessionError(f"Duplicate sparse address #{t.sparse_address}.")
        targets_by_uid[t.primary_record_uid] = t
        targets_by_address[t.sparse_address] = t

    nonce = generation_nonce if generation_nonce is not None else generate_session_nonce()
    est_bytes = sum(t.estimate_bytes() for t in targets) + 1024

    return ExportGeneration(
        document_lifetime_id=document_lifetime_id,
        generation_nonce=nonce,
        configuration_epoch=configuration_epoch,
        schema_version=SCHEMA_VERSION,
        contract_revision=CONTRACT_REVISION,
        profile=CONSUMER_PROFILE,
        catalogue_sha256=catalogue.sha256,
        immutable_catalogue=catalogue,
        exported_targets=tuple(targets),
        targets_by_uid=freeze_mapping(targets_by_uid),
        targets_by_address=freeze_mapping(targets_by_address),
        remaining_target_uids=frozenset(targets_by_uid.keys()),
        consumed_target_uids=frozenset(),
        estimated_bytes=est_bytes,
    )


class GlossarySessionStore:
    """Per-document-lifetime immutable session store enforcing aggregate payload budgets."""

    def __init__(self, *, max_payload_bytes: int = MAX_SESSION_PAYLOAD_BYTES) -> None:
        self._max_payload_bytes = max_payload_bytes
        self._generations: Dict[str, ExportGeneration] = {}
        self._configuration_epoch: int = 1
        self._last_catalogue: Optional[ImmutableCatalogue] = None

    @property
    def configuration_epoch(self) -> int:
        return self._configuration_epoch

    @property
    def last_catalogue(self) -> Optional[ImmutableCatalogue]:
        return self._last_catalogue

    def set_last_catalogue(self, catalogue: Optional[ImmutableCatalogue]) -> None:
        self._last_catalogue = catalogue

    def bump_configuration_epoch(self) -> int:
        self._configuration_epoch += 1
        return self._configuration_epoch

    def get_generation(self, document_lifetime_id: str) -> Optional[ExportGeneration]:
        return self._generations.get(document_lifetime_id)

    def active_document_ids(self) -> Tuple[str, ...]:
        return tuple(self._generations.keys())

    def has_outstanding_sessions(self) -> bool:
        return any(bool(g.remaining_target_uids) for g in self._generations.values())

    def total_retained_bytes(
        self,
        *,
        replacing_doc_id: Optional[str] = None,
        candidate_generation: Optional[ExportGeneration] = None,
    ) -> int:
        total = 0
        seen_catalogues: Set[int] = set()
        for doc_id, gen in self._generations.items():
            if doc_id == replacing_doc_id:
                continue
            total += gen.estimated_bytes
            cat_id = id(gen.immutable_catalogue)
            if cat_id not in seen_catalogues:
                seen_catalogues.add(cat_id)
                total += gen.immutable_catalogue.estimate_payload_bytes()
        if candidate_generation is not None:
            total += candidate_generation.estimated_bytes
            cat_id = id(candidate_generation.immutable_catalogue)
            if cat_id not in seen_catalogues:
                seen_catalogues.add(cat_id)
                total += candidate_generation.immutable_catalogue.estimate_payload_bytes()
        return total

    def publish_generation(self, generation: ExportGeneration) -> None:
        """Publish a new generation after checking the aggregate session budget.

        Never silently evicts another document's active generation; rejects the
        new operation if total retained memory would exceed `max_payload_bytes`.
        """
        projected = self.total_retained_bytes(
            replacing_doc_id=generation.document_lifetime_id,
            candidate_generation=generation,
        )
        if projected > self._max_payload_bytes:
            raise GlossaryLimitError(
                f"Session memory budget exceeded ({projected} > {self._max_payload_bytes} bytes); "
                "close unused tabs or re-export after committing open sessions."
            )
        self._generations[generation.document_lifetime_id] = generation

    def consume_targets(
        self,
        document_lifetime_id: str,
        generation_nonce: str,
        committed_uids: Iterable[int],
    ) -> Optional[ExportGeneration]:
        """Mark committed UIDs as consumed without affecting no-op targets."""
        gen = self._generations.get(document_lifetime_id)
        if gen is None or gen.generation_nonce != generation_nonce:
            return None
        updated = gen.with_consumed_uids(committed_uids)
        self._generations[document_lifetime_id] = updated
        return updated

    def invalidate_document(self, document_lifetime_id: str) -> None:
        self._generations.pop(document_lifetime_id, None)

    def clear_all(self) -> None:
        self._generations.clear()
        self._last_catalogue = None


@dataclass(frozen=True)
class LiveTargetSnapshot:
    """Current live document state for a target sparse address / record UID."""

    sparse_address: int
    primary_record_uid: Optional[int]
    current_clean_text: str
    current_speaker: str
    current_kind: str
    segment_signature: Tuple[int, Tuple[int, ...]]
    is_locked: bool
    is_continuation: bool = False


@dataclass(frozen=True)
class RestoredTargetCandidate:
    """Verified & restored candidate for one sparse target."""

    sparse_address: int
    primary_record_uid: int
    normalized_header: str
    original_clean_text: str
    raw_response_body: str
    restored_text: str
    wrapped_text: str
    is_noop: bool
    report: IntegrityReport


@dataclass(frozen=True)
class ResponseVerificationResult:
    """Complete verification outcome across envelope, session, live state, and restoration."""

    ok: bool
    requires_review: bool
    hard_errors: Tuple[str, ...] = ()
    soft_flags: Tuple[str, ...] = ()
    avoid_warnings: Tuple[str, ...] = ()
    candidates: Tuple[RestoredTargetCandidate, ...] = ()
    changed_candidates: Tuple[RestoredTargetCandidate, ...] = ()
    noop_candidates: Tuple[RestoredTargetCandidate, ...] = ()
    generation: Optional[ExportGeneration] = None
    diagnostics: Tuple[GlossaryDiagnostic, ...] = ()


def verify_and_restore_sparse_blocks(
    blocks: Sequence[ParsedSparseBlock],
    *,
    generation: Optional[ExportGeneration],
    active_document_lifetime_id: str,
    active_configuration_epoch: int,
    live_targets_by_uid: Mapping[int, LiveTargetSnapshot],
    live_box_count: int,
    wrap_fn: Optional[Callable[[str], str]] = None,
) -> ResponseVerificationResult:
    """Verify parsed sparse CSIF blocks against an ExportGeneration and live document state."""
    if generation is None:
        return ResponseVerificationResult(
            ok=False,
            requires_review=False,
            hard_errors=("No active glossary export session exists for this document.",),
        )
    if generation.document_lifetime_id != active_document_lifetime_id:
        return ResponseVerificationResult(
            ok=False,
            requires_review=False,
            hard_errors=("Glossary session belongs to a different document lifetime.",),
            generation=generation,
        )
    if generation.configuration_epoch != active_configuration_epoch:
        return ResponseVerificationResult(
            ok=False,
            requires_review=False,
            hard_errors=("Glossary configuration changed since export; re-export required.",),
            generation=generation,
        )

    hard_errors: List[str] = []
    soft_flags: List[str] = []
    avoid_warnings: List[str] = []
    diagnostics: List[GlossaryDiagnostic] = []
    candidates: List[RestoredTargetCandidate] = []
    work_units = 0

    engine = GlossaryEngine(generation.immutable_catalogue)

    for blk in blocks:
        addr = blk.sparse_address
        box_idx = addr - 1
        target = generation.targets_by_address.get(addr)
        if target is None:
            hard_errors.append(
                f"Box #{addr}: sparse address #{addr} was not part of the active glossary export."
            )
            continue
        if target.primary_record_uid in generation.consumed_target_uids:
            hard_errors.append(
                f"Box #{addr}: target was already applied/consumed in an earlier paste."
            )
            continue
        if target.primary_record_uid not in generation.remaining_target_uids:
            hard_errors.append(f"Box #{addr}: target is no longer active in this generation.")
            continue

        if blk.normalized_header != target.normalized_header:
            hard_errors.append(
                f"Box #{addr}: speaker/header mismatch (expected {target.normalized_header!r}, got {blk.normalized_header!r})."
            )
            continue

        # Live document state & structural integrity revalidation
        if not (1 <= addr <= live_box_count):
            hard_errors.append(
                f"Box #{addr}: sparse address #{addr} is out of range for live document ({live_box_count} boxes)."
            )
            continue

        live = live_targets_by_uid.get(target.primary_record_uid)
        if live is None:
            hard_errors.append(
                f"Box #{addr}: target record UID {target.primary_record_uid} no longer exists in live document."
            )
            continue
        if live.sparse_address != addr:
            hard_errors.append(
                f"Box #{addr}: live document box shifted to #{live.sparse_address}; re-export required."
            )
            continue
        if live.is_locked:
            hard_errors.append(f"Box #{addr}: dialogue box is currently locked.")
            continue
        if live.is_continuation:
            hard_errors.append(f"Box #{addr}: target is an experimental continuation box (ineligible).")
            continue
        if live.current_kind != target.kind or live.current_speaker != target.original_speaker:
            hard_errors.append(
                f"Box #{addr}: speaker or box kind changed since export (re-export required)."
            )
            continue
        if live.segment_signature != target.segment_signature:
            hard_errors.append(
                f"Box #{addr}: segment structure changed since export (re-export required)."
            )
            continue
        if compute_text_sha256(live.current_clean_text) != target.source_sha256:
            hard_errors.append(
                f"Box #{addr}: live dialogue text changed since export (stale target)."
            )
            continue

        work_units += len(blk.text) + 1
        if work_units > MAX_WORK_CHAR_INSPECTIONS:
            hard_errors.append("Verification work budget exceeded.")
            break

        try:
            report = engine.verify_and_restore(
                blk.text,
                target.occurrence_ledger,
                context="dialogue",
                speaker_evidence=target.speaker_evidence,
                active_unmasked_terms=target.active_unmasked_terms,
                stutter_skips=target.stutter_skips,
                source_signature=target.protected_signature,
                reject_token_bracket_drift=True,
            )
        except GlossaryLimitError as exc:
            hard_errors.append(f"Box #{addr}: {exc}")
            continue

        for err in report.hard_errors:
            hard_errors.append(f"Box #{addr}: {err}")
        for sf in report.soft_flags:
            soft_flags.append(f"Box #{addr}: {sf}")
        for aw in report.avoid_warnings:
            avoid_warnings.append(f"Box #{addr}: {aw}")
        for diag in report.diagnostics:
            diagnostics.append(
                GlossaryDiagnostic(
                    code=diag.code,
                    severity=diag.severity,
                    message=diag.message,
                    box_index=box_idx,
                    detail=diag.detail or f"box #{addr}",
                )
            )

        if report.status == "hard_reject" or report.restored_en is None:
            continue

        restored_text = report.restored_text if hasattr(report, "restored_text") else report.restored_en
        final_text = restored_text
        if wrap_fn is not None:
            final_text = wrap_fn(restored_text)
            # Step 10: rescan wrapped candidate
            post_wrap_leaks = XU003_LEAK_RE.findall(final_text)
            if post_wrap_leaks:
                msg = f"placeholder leak after wrapping: {post_wrap_leaks[0]!r}"
                hard_errors.append(f"Box #{addr}: {msg}")
                diagnostics.append(
                    GlossaryDiagnostic(
                        code="POST_WRAP_LEAK",
                        severity="error",
                        message=msg,
                        box_index=box_idx,
                        detail=f"box #{addr}",
                    )
                )
                continue
            prot_errs = validate_protected_output(target.protected_signature, final_text)
            if prot_errs:
                for pe in prot_errs:
                    hard_errors.append(f"Box #{addr} (post-wrap): {pe}")
                    diagnostics.append(
                        GlossaryDiagnostic(
                            code="PROTECTED_MARKUP_DRIFT",
                            severity="error",
                            message=pe,
                            box_index=box_idx,
                            detail=f"box #{addr} (post-wrap)",
                        )
                    )
                continue
            norm_final = normalize_for_inspection(final_text)
            tl_err = check_tl_note_leak(norm_final)
            if tl_err is not None:
                hard_errors.append(f"Box #{addr} (post-wrap): {tl_err}")
                diagnostics.append(
                    GlossaryDiagnostic(
                        code="TL_NOTE_LEAK",
                        severity="error",
                        message=tl_err,
                        box_index=box_idx,
                        detail=f"box #{addr} (post-wrap)",
                    )
                )
                continue
            # Also audit active unmasked/stutter avoid rules on wrapped text
            av_hard, av_soft, _av_warn = check_avoid_terms(
                norm_final,
                [t.entry_id for t in target.active_unmasked_terms],
                generation.immutable_catalogue.entries_by_id,
            )
            if av_hard:
                for h in av_hard:
                    hard_errors.append(f"Box #{addr} (post-wrap): {h}")
                    diagnostics.append(
                        GlossaryDiagnostic(
                            code="AVOID_ERROR",
                            severity="error",
                            message=h,
                            box_index=box_idx,
                            detail=f"box #{addr} (post-wrap)",
                        )
                    )
                continue
            for sf in av_soft:
                msg = f"Box #{addr} (post-wrap): {sf}"
                if msg not in soft_flags:
                    soft_flags.append(msg)
                    diagnostics.append(
                        GlossaryDiagnostic(
                            code="AVOID_WARNING",
                            severity="soft_flag",
                            message=sf,
                            box_index=box_idx,
                            detail=f"box #{addr} (post-wrap)",
                        )
                    )

        is_noop = (final_text == target.original_clean_text)
        candidates.append(
            RestoredTargetCandidate(
                sparse_address=addr,
                primary_record_uid=target.primary_record_uid,
                normalized_header=target.normalized_header,
                original_clean_text=target.original_clean_text,
                raw_response_body=blk.text,
                restored_text=restored_text,
                wrapped_text=final_text,
                is_noop=is_noop,
                report=report,
            )
        )

    if hard_errors:
        return ResponseVerificationResult(
            ok=False,
            requires_review=False,
            hard_errors=tuple(hard_errors),
            soft_flags=tuple(soft_flags),
            avoid_warnings=tuple(avoid_warnings),
            candidates=(),
            changed_candidates=(),
            noop_candidates=(),
            generation=generation,
            diagnostics=tuple(diagnostics),
        )

    changed = tuple(c for c in candidates if not c.is_noop)
    noops = tuple(c for c in candidates if c.is_noop)
    requires_review = bool(soft_flags)
    return ResponseVerificationResult(
        ok=True,
        requires_review=requires_review,
        hard_errors=(),
        soft_flags=tuple(soft_flags),
        avoid_warnings=tuple(avoid_warnings),
        candidates=tuple(candidates),
        changed_candidates=changed,
        noop_candidates=noops,
        generation=generation,
        diagnostics=tuple(diagnostics),
    )


def verify_and_restore_response(
    response_text: str,
    *,
    generation: Optional[ExportGeneration],
    active_document_lifetime_id: str,
    active_configuration_epoch: int,
    live_targets_by_uid: Mapping[int, LiveTargetSnapshot],
    live_box_count: int,
    wrap_fn: Optional[Callable[[str], str]] = None,
) -> ResponseVerificationResult:
    """Verify envelope, session identity, sparse CSIF, live state, placeholders, markup, and guardrails."""
    if generation is None:
        return ResponseVerificationResult(
            ok=False,
            requires_review=False,
            hard_errors=("No active glossary export session exists for this document.",),
        )
    if generation.document_lifetime_id != active_document_lifetime_id:
        return ResponseVerificationResult(
            ok=False,
            requires_review=False,
            hard_errors=("Glossary session belongs to a different document lifetime.",),
            generation=generation,
        )
    if generation.configuration_epoch != active_configuration_epoch:
        return ResponseVerificationResult(
            ok=False,
            requires_review=False,
            hard_errors=("Glossary configuration changed since export; re-export required.",),
            generation=generation,
        )

    try:
        nonce, csif_body = extract_glossary_envelope(response_text)
        if nonce != generation.generation_nonce:
            return ResponseVerificationResult(
                ok=False,
                requires_review=False,
                hard_errors=(
                    "Glossary session nonce mismatch (stale or foreign response); re-export or paste the matching response.",
                ),
                generation=generation,
            )
        blocks = parse_canonical_sparse_csif(csif_body)
    except (GlossarySessionError, GlossaryLimitError) as exc:
        return ResponseVerificationResult(
            ok=False,
            requires_review=False,
            hard_errors=(str(exc),),
            generation=generation,
        )

    return verify_and_restore_sparse_blocks(
        blocks,
        generation=generation,
        active_document_lifetime_id=active_document_lifetime_id,
        active_configuration_epoch=active_configuration_epoch,
        live_targets_by_uid=live_targets_by_uid,
        live_box_count=live_box_count,
        wrap_fn=wrap_fn,
    )
