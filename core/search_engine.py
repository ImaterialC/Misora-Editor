#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.search_engine - Multi-file search engine across Unity3D bundles and plain text files.
Supports case-sensitive, regex, and XUnity whitespace-insensitive / playername-aware searching
with exact character-span tracking for UI keyword highlighting.
"""
from __future__ import annotations

import os
import re
import threading
import unicodedata
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from .bundle_io import NoTextAssetBundleError, load_bundle_story, dispose_unity_env
from .lipsync_others import (
    LipSyncOthersDocument,
    UnsupportedLipSyncBundleError,
    load_bundle_lipsync,
)
from .monobehaviour_io import MonoBehaviourNotFoundError
from .subtitle_codec import format_timecode
from .subtitle_doc import SubtitleDocument
from .subtitle_io import load_bundle_subtitle
from .text_encoding import read_text_file_strictly, split_lines_preserve_eol
from .story_ast import (
    ALL_WS_RE,
    BREAK_RE,
    DASH_MAP,
    PLAYER_PLACEHOLDER_RE,
    StoryDocument,
    norm_search,
)

_TOKEN_RE = re.compile(
    r"\{(?:player_?name|0)\}|\\n|\r\n|[\r\n\v\f\x85\u2028\u2029]|.",
    re.IGNORECASE | re.DOTALL,
)

MAX_REGEX_PATTERN_LEN = 512
MAX_REGEX_LINE_LEN = 65536
MAX_REGEX_GROUP_DEPTH = 16
MAX_FINITE_REPEAT = 1000

MAX_SEARCH_FILE_CACHE = 256
PARALLEL_SEARCH_THRESHOLD = 4
MAX_SEARCH_WORKERS = 24

_REAL_LOAD_BUNDLE_STORY = load_bundle_story
_REAL_LOAD_BUNDLE_SUBTITLE = load_bundle_subtitle
_REAL_LOAD_BUNDLE_LIPSYNC = load_bundle_lipsync
_REAL_READ_TEXT_FILE_STRICTLY = read_text_file_strictly

try:
    import re._parser as _re_parser  # type: ignore[attr-defined]
except Exception:
    try:
        import sre_parse as _re_parser  # type: ignore[no-redef]
    except Exception:
        _re_parser = None  # type: ignore[assignment]


_CharSig = Tuple[bool, Tuple[Tuple[int, int], ...]]


def _merge_ranges(ranges: List[Tuple[int, int]]) -> Tuple[Tuple[int, int], ...]:
    if not ranges:
        return ()
    ordered = sorted(ranges)
    merged: List[Tuple[int, int]] = [ordered[0]]
    for lo, hi in ordered[1:]:
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi + 1:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        else:
            merged.append((lo, hi))
    return tuple(merged)


def _expand_ignorecase_ranges(ranges: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    out = list(ranges)
    for lo, hi in ranges:
        if lo <= ord("Z") and hi >= ord("A"):
            out.append((max(lo, ord("A")) + 32, min(hi, ord("Z")) + 32))
        if lo <= ord("z") and hi >= ord("a"):
            out.append((max(lo, ord("a")) - 32, min(hi, ord("z")) - 32))
        if hi == lo and lo > 127:
            ch = chr(lo)
            for alt in (ch.lower(), ch.upper()):
                if len(alt) == 1 and ord(alt) != lo:
                    out.append((ord(alt), ord(alt)))
    return out


def _ranges_overlap(a: Tuple[Tuple[int, int], ...], b: Tuple[Tuple[int, int], ...]) -> bool:
    ia = ib = 0
    while ia < len(a) and ib < len(b):
        alo, ahi = a[ia]
        blo, bhi = b[ib]
        if alo <= bhi and blo <= ahi:
            return True
        if ahi < blo:
            ia += 1
        else:
            ib += 1
    return False


def _sig_overlaps(a: _CharSig, b: _CharSig) -> bool:
    if a[0] or b[0]:
        return True
    return _ranges_overlap(a[1], b[1])


def _category_sig(cat: Any) -> _CharSig:
    name = str(cat).upper()
    if name.endswith("NOT_DIGIT") or name.endswith("NOT_SPACE") or name.endswith("NOT_WORD"):
        return (True, ())
    if name.endswith("DIGIT"):
        return (False, ((ord("0"), ord("9")),))
    if name.endswith("SPACE"):
        return (False, _merge_ranges([(ord(c), ord(c)) for c in " \t\n\r\f\v"]))
    if name.endswith("WORD"):
        return (
            False,
            _merge_ranges([
                (ord("0"), ord("9")),
                (ord("A"), ord("Z")),
                (ord("_"), ord("_")),
                (ord("a"), ord("z")),
            ]),
        )
    return (True, ())


def _item_sig(op: Any, av: Any, ignorecase: bool) -> _CharSig:
    op_name = str(op).upper()
    if op_name == "LITERAL":
        rs = [(int(av), int(av))]
        if ignorecase:
            rs = _expand_ignorecase_ranges(rs)
        return (False, _merge_ranges(rs))
    if op_name == "IN":
        ranges: List[Tuple[int, int]] = []
        for sub_op, sub_av in av:
            sub_name = str(sub_op).upper()
            if sub_name == "NEGATE":
                return (True, ())
            if sub_name == "LITERAL":
                ranges.append((int(sub_av), int(sub_av)))
            elif sub_name == "RANGE":
                ranges.append((int(sub_av[0]), int(sub_av[1])))
            elif sub_name == "CATEGORY":
                c_any, c_ranges = _category_sig(sub_av)
                if c_any:
                    return (True, ())
                ranges.extend(c_ranges)
            else:
                return (True, ())
        if ignorecase:
            ranges = _expand_ignorecase_ranges(ranges)
        return (False, _merge_ranges(ranges))
    if op_name == "CATEGORY":
        return _category_sig(av)
    if op_name in ("ANY", "NOT_LITERAL"):
        return (True, ())
    if op_name == "SUBPATTERN":
        sub_ic = (ignorecase or bool(av[1] & re.IGNORECASE)) and not bool(av[2] & re.IGNORECASE)
        return _seq_first_sig(av[3], sub_ic)
    if op_name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
        return _seq_first_sig(av[2], ignorecase)
    if op_name == "ATOMIC_GROUP":
        return _seq_first_sig(av, ignorecase)
    if op_name == "BRANCH":
        ranges = []
        for branch in av[1]:
            b_any, b_ranges = _seq_first_sig(branch, ignorecase)
            if b_any:
                return (True, ())
            ranges.extend(b_ranges)
        return (False, _merge_ranges(ranges))
    return (True, ())


def _is_zero_width_op(op_name: str) -> bool:
    return op_name in ("AT", "ASSERT", "ASSERT_NOT")


def _is_nullable_seq(seq: Any) -> bool:
    for op, av in seq:
        op_name = str(op).upper()
        if _is_zero_width_op(op_name):
            continue
        if op_name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            if av[0] == 0 or _is_nullable_seq(av[2]):
                continue
            return False
        if op_name == "SUBPATTERN":
            if _is_nullable_seq(av[3]):
                continue
            return False
        if op_name == "ATOMIC_GROUP":
            if _is_nullable_seq(av):
                continue
            return False
        if op_name == "BRANCH":
            if any(_is_nullable_seq(b) for b in av[1]):
                continue
            return False
        return False
    return True


def _seq_first_sig(seq: Any, ignorecase: bool) -> _CharSig:
    ranges: List[Tuple[int, int]] = []
    for op, av in seq:
        op_name = str(op).upper()
        if _is_zero_width_op(op_name):
            continue
        s_any, s_ranges = _item_sig(op, av, ignorecase)
        if s_any:
            return (True, ())
        ranges.extend(s_ranges)
        if op_name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT") and av[0] == 0:
            continue
        if op_name == "SUBPATTERN" and _is_nullable_seq(av[3]):
            continue
        if op_name == "BRANCH" and any(_is_nullable_seq(b) for b in av[1]):
            continue
        break
    return (False, _merge_ranges(ranges))


def _leading_literal_prefix(seq: Any, ignorecase: bool) -> Optional[str]:
    chars: List[str] = []
    for op, av in seq:
        op_name = str(op).upper()
        if _is_zero_width_op(op_name):
            continue
        if op_name == "LITERAL":
            ch = chr(int(av))
            chars.append(ch.lower() if ignorecase else ch)
        else:
            break
    return "".join(chars) if chars else None


def _is_pure_literal_seq(seq: Any) -> bool:
    seen = False
    for op, _av in seq:
        op_name = str(op).upper()
        if _is_zero_width_op(op_name):
            continue
        if op_name != "LITERAL":
            return False
        seen = True
    return seen


def _check_branch_list_overlap(branches: Any, ignorecase: bool) -> None:
    if len(branches) < 2:
        return
    if any(_is_nullable_seq(b) for b in branches):
        raise re.error(
            "Unsafe regex pattern (potential catastrophic backtracking): "
            "quantified nullable alternation."
        )
    sigs = [_seq_first_sig(b, ignorecase) for b in branches]
    lit_prefixes = [
        _leading_literal_prefix(b, ignorecase) if _is_pure_literal_seq(b) else None
        for b in branches
    ]
    for i in range(len(branches)):
        for j in range(i + 1, len(branches)):
            if not _sig_overlaps(sigs[i], sigs[j]):
                continue
            pi, pj = lit_prefixes[i], lit_prefixes[j]
            if pi is not None and pj is not None:
                if not pi.startswith(pj) and not pj.startswith(pi):
                    continue
            raise re.error(
                "Unsafe regex pattern (potential catastrophic backtracking): "
                "quantified overlapping alternation."
            )


def _quantifier_is_repeated(pattern: str, pos: int) -> bool:
    n = len(pattern)
    if pos >= n:
        return False
    ch = pattern[pos]
    if ch in ("*", "+"):
        return True
    if ch == "?":
        return False
    if ch != "{":
        return False
    close = pattern.find("}", pos + 1)
    if close == -1:
        return False
    body = pattern[pos + 1:close]
    if "," not in body:
        return body.isdigit() and int(body) > 1
    lo_s, hi_s = body.split(",", 1)
    if lo_s and not lo_s.isdigit():
        return False
    if not hi_s:
        return True
    if not hi_s.isdigit():
        return False
    return int(hi_s) > 1


def _check_raw_folded_alternations(pattern: str, flags: int, root_ic: bool) -> None:
    """Catch quantified overlapping alternations even when re._parser folds single-char branches into IN."""
    if "|" not in pattern:
        return
    base_flags = flags & (re.ASCII | re.DOTALL | re.MULTILINE | re.UNICODE)
    frames: List[Dict[str, Any]] = [{
        "ignorecase": root_ic,
        "parent": None,
        "is_atomic": False,
        "is_lookaround": False,
        "quantified": False,
        "branches": [],  # list of (start, end)
        "branch_start": 0,
        "has_pipe": False,
    }]
    all_frames: List[Dict[str, Any]] = []
    i = 0
    n = len(pattern)
    in_charclass = False
    cc_just_opened = False

    while i < n:
        ch = pattern[i]
        if ch == "\\":
            i += 2
            cc_just_opened = False
            continue
        if in_charclass:
            if ch == "]" and not cc_just_opened:
                in_charclass = False
            elif cc_just_opened and ch == "^":
                i += 1
                continue
            cc_just_opened = False
            i += 1
            continue
        if ch == "[":
            in_charclass = True
            cc_just_opened = True
            i += 1
            continue
        if ch == "(":
            parent = frames[-1]
            cur_ic = parent["ignorecase"]
            is_atomic = False
            is_lookaround = False
            body_start = i + 1
            if i + 1 < n and pattern[i + 1] == "?":
                if i + 2 < n and pattern[i + 2] == "#":
                    close = pattern.find(")", i + 3)
                    i = close + 1 if close != -1 else n
                    continue
                if i + 2 < n and pattern[i + 2] == ":":
                    body_start = i + 3
                elif i + 2 < n and pattern[i + 2] == ">":
                    is_atomic = True
                    body_start = i + 3
                elif i + 2 < n and pattern[i + 2] in ("=", "!"):
                    is_lookaround = True
                    body_start = i + 3
                elif i + 3 < n and pattern[i + 2] == "<" and pattern[i + 3] in ("=", "!"):
                    is_lookaround = True
                    body_start = i + 4
                elif i + 2 < n and pattern[i + 2] == "P":
                    if i + 3 < n and pattern[i + 3] == "=":
                        close = pattern.find(")", i + 4)
                        i = close + 1 if close != -1 else n
                        continue
                    if i + 3 < n and pattern[i + 3] == "<":
                        close = pattern.find(">", i + 4)
                        body_start = close + 1 if close != -1 else i + 4
                elif i + 2 < n and pattern[i + 2] == "(":
                    # Conditional group (?(id/name)yes|no): skip condition header.
                    close = pattern.find(")", i + 3)
                    body_start = close + 1 if close != -1 else i + 3
                else:
                    j = i + 2
                    add_f = ""
                    del_f = ""
                    in_del = False
                    while j < n and pattern[j] not in (":", ")"):
                        if pattern[j] == "-":
                            in_del = True
                        elif in_del:
                            del_f += pattern[j]
                        else:
                            add_f += pattern[j]
                        j += 1
                    if j < n and pattern[j] == ")":
                        if "i" in add_f:
                            parent["ignorecase"] = True
                        if "i" in del_f:
                            parent["ignorecase"] = False
                        i = j + 1
                        continue
                    if j < n and pattern[j] == ":":
                        if "i" in add_f:
                            cur_ic = True
                        if "i" in del_f:
                            cur_ic = False
                        body_start = j + 1
            frame = {
                "ignorecase": cur_ic,
                "parent": parent,
                "is_atomic": is_atomic,
                "is_lookaround": is_lookaround,
                "quantified": False,
                "branches": [],
                "branch_start": body_start,
                "has_pipe": False,
            }
            frames.append(frame)
            all_frames.append(frame)
            i = body_start
            continue
        if ch == "|":
            top = frames[-1]
            top["has_pipe"] = True
            top["branches"].append((top["branch_start"], i))
            top["branch_start"] = i + 1
            i += 1
            continue
        if ch == ")" and len(frames) > 1:
            top = frames.pop()
            if top["has_pipe"]:
                top["branches"].append((top["branch_start"], i))
            # Unanchored search retries the entire run at every offset on
            # suffix failure, even for disjoint branches such as (a|b)*abb.
            if (top["has_pipe"] and not pattern.startswith(("^", r"\A"))
                    and re.match(r"(?:[*+]|\{\d*,\})\??\w(?![?*{])", pattern[i + 1:])):
                raise re.error("Unsafe regex pattern: unanchored repeated alternation can retry at each offset on suffix failure.")
            top["quantified"] = _quantifier_is_repeated(pattern, i + 1)
            i += 1
            continue
        i += 1

    def _effective_in_repeat(frame: Dict[str, Any]) -> bool:
        if frame["is_atomic"] or frame["is_lookaround"]:
            return False
        if frame["quantified"]:
            return True
        cur = frame["parent"]
        while cur is not None:
            if cur["is_atomic"] or cur["is_lookaround"]:
                return False
            if cur["quantified"]:
                return True
            cur = cur["parent"]
        return False

    for frame in all_frames:
        if not frame["has_pipe"] or len(frame["branches"]) < 2:
            continue
        if not _effective_in_repeat(frame):
            continue
        b_flags = base_flags | (re.IGNORECASE if frame["ignorecase"] else 0)
        parsed_branches = []
        parse_ok = True
        for b_start, b_end in frame["branches"]:
            b_src = pattern[b_start:b_end]
            try:
                parsed_branches.append(_re_parser.parse(b_src, b_flags))
            except re.error:
                parse_ok = False
                break
        if parse_ok:
            _check_branch_list_overlap(parsed_branches, frame["ignorecase"])


def validate_safe_regex_pattern(pattern: str, flags: int = 0) -> None:
    """Validate a user-supplied regex against catastrophic backtracking (ReDoS).

    Raises `re.error` on overly long, overly nested, or backtracking-prone patterns
    while permitting normal translator regexes (character classes, NGUI tags,
    disjoint alternations, fixed repeats).
    """
    if not isinstance(pattern, str):
        raise re.error("Regex pattern must be a string.")
    if len(pattern) > MAX_REGEX_PATTERN_LEN:
        raise re.error(f"Regex pattern is too long (max {MAX_REGEX_PATTERN_LEN} characters).")
    if not pattern:
        return

    if _re_parser is None:
        # Minimal pure-stdlib fallback if re._parser/sre_parse is unavailable.
        re.compile(pattern, flags)
        return

    parsed = _re_parser.parse(pattern, flags)
    maxrepeat = getattr(_re_parser, "MAXREPEAT", 4294967295)
    root_ic = bool((flags | getattr(parsed.state, "flags", 0)) & re.IGNORECASE)

    def _check_seq(seq: Any, *, in_repeat: bool, depth: int, ignorecase: bool) -> None:
        if depth > MAX_REGEX_GROUP_DEPTH:
            raise re.error(
                f"Unsafe regex pattern: nesting depth exceeds {MAX_REGEX_GROUP_DEPTH} levels."
            )
        previous_unbounded: Optional[_CharSig] = None
        for op, av in seq:
            op_name = str(op).upper()
            if op_name in ("MAX_REPEAT", "MIN_REPEAT"):
                min_c, max_c, inner = av
                if min_c > MAX_FINITE_REPEAT or (max_c != maxrepeat and max_c > MAX_FINITE_REPEAT):
                    raise re.error(
                        f"Unsafe regex pattern: repetition bound too large (max {MAX_FINITE_REPEAT})."
                    )
                is_variable = (max_c == maxrepeat) or (max_c > min_c)
                if in_repeat and is_variable:
                    raise re.error(
                        "Unsafe regex pattern (potential catastrophic backtracking): "
                        "nested variable quantifiers."
                    )
                if max_c == maxrepeat:
                    cur_sig = _seq_first_sig(inner, ignorecase)
                    if previous_unbounded is not None and _sig_overlaps(previous_unbounded, cur_sig):
                        raise re.error(
                            "Unsafe regex pattern: adjacent unbounded quantifiers "
                            "can consume overlapping characters."
                        )
                    previous_unbounded = cur_sig
                else:
                    previous_unbounded = None
                child_in_repeat = in_repeat or (max_c == maxrepeat or max_c > 1)
                _check_seq(inner, in_repeat=child_in_repeat, depth=depth + 1, ignorecase=ignorecase)
            elif op_name == "POSSESSIVE_REPEAT":
                min_c, max_c, inner = av
                if min_c > MAX_FINITE_REPEAT or (max_c != maxrepeat and max_c > MAX_FINITE_REPEAT):
                    raise re.error(
                        f"Unsafe regex pattern: repetition bound too large (max {MAX_FINITE_REPEAT})."
                    )
                previous_unbounded = None
                _check_seq(inner, in_repeat=in_repeat, depth=depth + 1, ignorecase=ignorecase)
            elif op_name == "ATOMIC_GROUP":
                previous_unbounded = None
                _check_seq(av, in_repeat=False, depth=depth + 1, ignorecase=ignorecase)
            elif op_name == "SUBPATTERN":
                previous_unbounded = None
                _grp, add_f, del_f, inner = av
                sub_ic = (ignorecase or bool(add_f & re.IGNORECASE)) and not bool(del_f & re.IGNORECASE)
                _check_seq(inner, in_repeat=in_repeat, depth=depth + 1, ignorecase=sub_ic)
            elif op_name == "BRANCH":
                previous_unbounded = None
                branches = av[1]
                if in_repeat and len(branches) >= 2:
                    _check_branch_list_overlap(branches, ignorecase)
                for b in branches:
                    _check_seq(b, in_repeat=in_repeat, depth=depth + 1, ignorecase=ignorecase)
            elif op_name == "GROUPREF":
                previous_unbounded = None
                if in_repeat:
                    raise re.error(
                        "Unsafe regex pattern (potential catastrophic backtracking): "
                        "quantified backreference."
                    )
            elif op_name in ("ASSERT", "ASSERT_NOT"):
                _check_seq(av[1], in_repeat=False, depth=depth + 1, ignorecase=ignorecase)
            else:
                if not _is_zero_width_op(op_name):
                    previous_unbounded = None

    # Diagnose the original branches before the parser's common-prefix
    # factoring can turn a duplicate literal into two empty alternatives.
    _check_raw_folded_alternations(pattern, flags, root_ic)
    _check_seq(parsed, in_repeat=False, depth=0, ignorecase=root_ic)


@dataclass
class SearchOptions:
    query: str
    match_case: bool = False
    use_regex: bool = False
    ignore_whitespace: bool = True
    include_bundles: bool = True
    include_text: bool = True


@dataclass
class SearchResult:
    file_path: Path
    file_type: str  # "bundle" (.unity3d) or "text" (.txt, .json)
    line_number: int
    box_index: Optional[int]
    speaker: str
    full_text: str
    match_snippet: str
    start_pos: int
    end_pos: int
    snippet_start: int = 0
    snippet_end: int = 0
    match_in_speaker: bool = False


@dataclass(frozen=True)
class _CachedSearchEntry:
    """Immutable pure-Python parsed file snapshot for thread-safe LRU search caching."""
    kind: str  # "story", "subtitle", "lipsync", "text", "skipped_lipsync", "ignored_bundle"
    metadata: Tuple[Tuple[str, str], ...] = ()
    story_boxes: Tuple[Tuple[str, str, str], ...] = ()
    subtitle_rows: Tuple[Tuple[str, str], ...] = ()
    lipsync_tag: str = ""
    lipsync_boxes: Tuple[Tuple[str, str], ...] = ()
    text_lines: Tuple[str, ...] = ()
    skipped_reason: str = ""


@dataclass(frozen=True)
class _FileSearchOutcome:
    """Immutable per-file worker outcome preserving deterministic merge order and thread-safe callbacks."""
    order_idx: int
    file_path: Path
    results: List[SearchResult]
    errors: List[Tuple[Path, str]]
    skipped_lipsync: List[Tuple[Path, str]]


def _search_worker_count(candidate_count: int) -> int:
    """Return bounded worker count for parallel search scanning."""
    return min(MAX_SEARCH_WORKERS, max(2, os.cpu_count() or 2), max(1, candidate_count))


class ProjectSearchEngine:
    """
    Search engine supporting both binary Unity3D assets and standard text files.
    """

    def __init__(self, max_cache_entries: int = MAX_SEARCH_FILE_CACHE) -> None:
        self._max_cache_entries = max(0, int(max_cache_entries))
        self._cache_lock = threading.Lock()
        self._file_cache: "OrderedDict[Tuple[str, int, int], _CachedSearchEntry]" = OrderedDict()
        self._path_to_cache_key: Dict[str, Tuple[str, int, int]] = {}

    def _ensure_cache_state(
        self,
    ) -> Tuple[
        threading.Lock,
        "OrderedDict[Tuple[str, int, int], _CachedSearchEntry]",
        Dict[str, Tuple[str, int, int]],
        int,
    ]:
        lock = getattr(self, "_cache_lock", None)
        if lock is None:
            lock = threading.Lock()
            self._cache_lock = lock
            self._file_cache = OrderedDict()
            self._path_to_cache_key = {}
            self._max_cache_entries = MAX_SEARCH_FILE_CACHE
        return lock, self._file_cache, self._path_to_cache_key, self._max_cache_entries

    @staticmethod
    def _norm_cache_path(path: Union[str, Path]) -> str:
        try:
            resolved = Path(path).resolve()
        except (OSError, RuntimeError, ValueError):
            resolved = Path(os.path.abspath(os.fspath(path)))
        return os.path.normcase(os.path.normpath(str(resolved)))

    def _cache_get(
        self, norm_path: str, mtime_ns: int, size: int
    ) -> Optional[_CachedSearchEntry]:
        lock, cache, path_index, _max_entries = self._ensure_cache_state()
        key = (norm_path, mtime_ns, size)
        with lock:
            hit = cache.get(key)
            if hit is not None:
                cache.move_to_end(key)
                return hit
            old_key = path_index.get(norm_path)
            if old_key is not None and old_key != key:
                cache.pop(old_key, None)
                path_index.pop(norm_path, None)
            return None

    def _cache_put(
        self, norm_path: str, mtime_ns: int, size: int, entry: _CachedSearchEntry
    ) -> None:
        lock, cache, path_index, max_entries = self._ensure_cache_state()
        if max_entries <= 0:
            return
        key = (norm_path, mtime_ns, size)
        with lock:
            old_key = path_index.get(norm_path)
            if old_key is not None and old_key != key:
                cache.pop(old_key, None)
            cache[key] = entry
            cache.move_to_end(key)
            path_index[norm_path] = key
            while len(cache) > max_entries:
                evicted_key, _ = cache.popitem(last=False)
                if path_index.get(evicted_key[0]) == evicted_key:
                    path_index.pop(evicted_key[0], None)

    def invalidate_path(self, path: Union[str, Path]) -> bool:
        """Evict any cached parsed entry for `path` from the session LRU cache."""
        lock, cache, path_index, _max_entries = self._ensure_cache_state()
        norm_path = self._norm_cache_path(path)
        with lock:
            removed = False
            old_key = path_index.pop(norm_path, None)
            if old_key is not None and cache.pop(old_key, None) is not None:
                removed = True
            stale = [k for k in cache if k[0] == norm_path]
            for k in stale:
                cache.pop(k, None)
                removed = True
            return removed

    def clear_cache(self) -> None:
        """Clear all entries from the session parsed-file LRU cache."""
        lock, cache, path_index, _max_entries = self._ensure_cache_state()
        with lock:
            cache.clear()
            path_index.clear()

    def cache_size(self) -> int:
        """Return the current number of cached parsed-file entries."""
        lock, cache, _path_index, _max_entries = self._ensure_cache_state()
        with lock:
            return len(cache)

    @staticmethod
    def _norm_search_with_spans(text: str, match_case: bool = False) -> Tuple[str, List[Tuple[int, int]]]:
        """
        Normalize text identically to story_ast.norm_search() while preserving
        a 1-to-1 mapping from each normalized character back to its (start, end)
        character span in the original `text`.
        """
        if not text:
            return "", []

        raw_chars: List[str] = []
        raw_spans: List[Tuple[int, int]] = []

        e_idx = 0
        while e_idx < len(text):
            m = _TOKEN_RE.match(text, e_idx)
            tok = m.group(0)
            s_idx, e_idx = m.span()

            if PLAYER_PLACEHOLDER_RE.fullmatch(tok):
                expanded = "{playername}"
            elif tok == "\\n" or BREAK_RE.fullmatch(tok):
                continue
            else:
                while e_idx < len(text):
                    ch = text[e_idx]
                    if ch not in "\uff9e\uff9f" and not unicodedata.category(ch).startswith("M"):
                        # Hangul L+V(+T) and LV+T compose across letter boundaries.
                        # Include compatibility jamo, but never cross markup.
                        if not ("\u1161" <= unicodedata.normalize("NFKC", ch) <= "\u11c2"):
                            break
                        prefix = unicodedata.normalize("NFKC", text[s_idx:e_idx])
                        if unicodedata.normalize("NFKC", prefix + ch) == prefix + unicodedata.normalize("NFKC", ch):
                            break
                    e_idx += 1
                expanded = text[s_idx:e_idx]

            norm_tok = unicodedata.normalize("NFKC", expanded).translate(DASH_MAP)
            if not match_case:
                norm_tok = norm_tok.casefold()
            norm_tok = ALL_WS_RE.sub("", norm_tok)
            for ch in norm_tok:
                raw_chars.append(ch)
                raw_spans.append((s_idx, e_idx))

        # Collapse consecutive dashes ('--' -> '-') while merging their source spans
        collapsed_chars: List[str] = []
        collapsed_spans: List[Tuple[int, int]] = []
        i = 0
        n = len(raw_chars)
        while i < n:
            if raw_chars[i] == "-":
                j = i + 1
                while j < n and raw_chars[j] == "-":
                    j += 1
                collapsed_chars.append("-")
                collapsed_spans.append((raw_spans[i][0], raw_spans[j - 1][1]))
                i = j
            else:
                collapsed_chars.append(raw_chars[i])
                collapsed_spans.append(raw_spans[i])
                i += 1

        return "".join(collapsed_chars), collapsed_spans

    # Public aliases
    norm_search_with_spans = _norm_search_with_spans
    normalize_with_spans = _norm_search_with_spans

    @staticmethod
    def _build_highlighted_snippet(
        source_text: str,
        start: int,
        end: int,
        max_len: int = 84
    ) -> Tuple[str, int, int]:
        """
        Flatten newlines into spaces and produce a preview snippet centered around
        [start, end), returning (snippet, snippet_start, snippet_end).
        """
        flat_chars: List[str] = []
        orig_to_flat: List[int] = [0] * (len(source_text) + 1)
        idx = 0
        src_len = len(source_text)

        while idx < src_len:
            orig_to_flat[idx] = len(flat_chars)
            if source_text[idx] == "\r" and idx + 1 < src_len and source_text[idx + 1] == "\n":
                orig_to_flat[idx + 1] = len(flat_chars)
                flat_chars.append(" ")
                idx += 2
            elif source_text[idx] in ("\n", "\r"):
                flat_chars.append(" ")
                idx += 1
            else:
                flat_chars.append(source_text[idx])
                idx += 1
        orig_to_flat[src_len] = len(flat_chars)

        flat_text = "".join(flat_chars)
        s_clamped = max(0, min(src_len, start))
        e_clamped = max(s_clamped, min(src_len, end))
        flat_s = orig_to_flat[s_clamped]
        flat_e = orig_to_flat[e_clamped]

        if len(flat_text) <= max_len:
            return flat_text, flat_s, flat_e

        win_body = max_len - 6  # Reserve room for "..." on both sides
        win_start = max(0, flat_s - 24)
        win_end = min(len(flat_text), max(win_start + win_body, flat_e + 16))
        if win_end - win_start > win_body:
            win_end = win_start + win_body
        if win_end == len(flat_text):
            win_start = max(0, win_end - win_body)

        prefix = "..." if win_start > 0 else ""
        suffix = "..." if win_end < len(flat_text) else ""
        snippet = prefix + flat_text[win_start:win_end] + suffix

        hs = len(prefix) + max(0, min(win_end - win_start, flat_s - win_start))
        he = len(prefix) + max(hs - len(prefix), min(win_end - win_start, flat_e - win_start))
        return snippet, hs, he

    @classmethod
    def _compile_matcher(cls, options: SearchOptions) -> Callable[[str], List[Tuple[int, int, str]]]:
        """Compile a matching function returning exact (start, end, matched_text) tuples."""
        q = options.query
        flags = 0 if options.match_case else re.IGNORECASE

        if options.use_regex:
            try:
                validate_safe_regex_pattern(q, flags)
                rx = re.compile(q, flags)
            except re.error as e:
                raise ValueError(f"Invalid regex '{q}': {e}")

            def regex_matcher(text: str):
                if len(text) > MAX_REGEX_LINE_LEN:
                    return []
                matches = []
                for m in rx.finditer(text):
                    if m.end() > m.start():
                        matches.append((m.start(), m.end(), m.group()))
                return matches

            return regex_matcher

        if options.ignore_whitespace:
            norm_q = norm_search(q, match_case=options.match_case)
            if not norm_q:
                return lambda _text: []

            def whitespace_matcher(text: str):
                norm_t, spans = cls._norm_search_with_spans(text, match_case=options.match_case)
                if not norm_t or norm_q not in norm_t:
                    return []
                matches: List[Tuple[int, int, str]] = []
                pos = 0
                q_len = len(norm_q)
                while True:
                    hit = norm_t.find(norm_q, pos)
                    if hit == -1:
                        break
                    orig_start = spans[hit][0]
                    orig_end = spans[hit + q_len - 1][1]
                    matches.append((orig_start, orig_end, text[orig_start:orig_end]))
                    pos = hit + max(1, q_len)
                return matches

            return whitespace_matcher

        # Standard substring matching. Regex IGNORECASE keeps offsets in the original
        # string even when lower() would expand a Unicode character (for example U+0130).
        if not options.match_case:
            case_insensitive_rx = re.compile(re.escape(q), re.IGNORECASE)

            def case_insensitive_matcher(text: str):
                return [
                    (m.start(), m.end(), m.group())
                    for m in case_insensitive_rx.finditer(text)
                ]

            return case_insensitive_matcher

        def exact_matcher(text: str):
            matches = []
            start = 0
            while True:
                pos = text.find(q, start)
                if pos == -1:
                    break
                matches.append((pos, pos + len(q), text[pos:pos + len(q)]))
                start = pos + max(1, len(q))
            return matches

        return exact_matcher

    @staticmethod
    def _build_raw_to_clean_map(raw_text: str) -> List[int]:
        """
        Map character offsets in raw box.text to corresponding offsets in box.clean_text
        (game_to_xuat(raw_text)), accounting for {0} -> {playername} and break conversions.
        """
        if not raw_text:
            return [0]
        mapping = [0] * (len(raw_text) + 1)
        raw_idx = 0
        clean_idx = 0
        for m in re.finditer(r"\{(?:player_?name|0)\}|\\n|\r\n|[\r\n\v\f\x85\u2028\u2029]|.", raw_text, re.DOTALL):
            tok = m.group(0)
            s, e = m.start(), m.end()
            while raw_idx < s:
                mapping[raw_idx] = clean_idx
                raw_idx += 1
            if PLAYER_PLACEHOLDER_RE.fullmatch(tok):
                clean_len = len("{playername}")
            elif tok == "\\n" or BREAK_RE.fullmatch(tok):
                clean_len = 1
            else:
                clean_len = len(tok)
            for _ in range(s, e):
                mapping[raw_idx] = clean_idx
                raw_idx += 1
            clean_idx += clean_len
        mapping[len(raw_text)] = clean_idx
        return mapping

    def _search_subtitle_document(
        self,
        subtitle_doc: SubtitleDocument,
        file_path: Path,
        matcher: Callable[[str], List[Tuple[int, int, str]]],
        results: List[SearchResult],
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> None:
        """Append matches from an ``Elements.SubtitleData`` SubtitleDocument."""
        for row_idx, row in enumerate(subtitle_doc.rows):
            if should_cancel and should_cancel():
                break
            matches = matcher(row.text)
            if not matches:
                continue
            tc_label = f"[{format_timecode(row.start_time)}–{format_timecode(row.end_time)}]"
            for start, end, _match_text in matches:
                snippet, hs, he = self._build_highlighted_snippet(row.text, start, end)
                results.append(SearchResult(
                    file_path=file_path,
                    file_type="subtitle_bundle",
                    line_number=row_idx + 1,
                    box_index=row_idx,
                    speaker=tc_label,
                    full_text=row.text,
                    match_snippet=snippet,
                    start_pos=start,
                    end_pos=end,
                    snippet_start=hs,
                    snippet_end=he,
                    match_in_speaker=False,
                ))

    def _search_lipsync_document(
        self,
        lipsync_doc: LipSyncOthersDocument,
        file_path: Path,
        matcher: Callable[[str], List[Tuple[int, int, str]]],
        results: List[SearchResult],
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> None:
        """Append matches from an ``Elements.LipSyncOthersData`` LipSyncOthersDocument."""
        asset_name = getattr(getattr(lipsync_doc, "meta", None), "asset_name", "") or file_path.stem
        tag_label = f"[{asset_name}]"
        for box_idx, box in enumerate(lipsync_doc.boxes):
            if should_cancel and should_cancel():
                break
            clean_text = box.clean_text
            diag_matches = matcher(clean_text)
            if not diag_matches and box.text != clean_text:
                raw_matches = matcher(box.text)
                if raw_matches:
                    diag_matches = []
                    raw_map = self._build_raw_to_clean_map(box.text)
                    for r_s, r_e, _ in raw_matches:
                        c_s = raw_map[min(r_s, len(raw_map) - 1)]
                        c_e = raw_map[min(r_e, len(raw_map) - 1)]
                        if c_e <= c_s:
                            c_e = min(len(clean_text), c_s + max(1, r_e - r_s))
                        diag_matches.append((c_s, c_e, clean_text[c_s:c_e]))
            for start, end, _match_text in diag_matches:
                snippet, hs, he = self._build_highlighted_snippet(clean_text, start, end)
                results.append(SearchResult(
                    file_path=file_path,
                    file_type="lipsync_bundle",
                    line_number=box_idx + 1,
                    box_index=box_idx,
                    speaker=tag_label,
                    full_text=clean_text,
                    match_snippet=snippet,
                    start_pos=start,
                    end_pos=end,
                    snippet_start=hs,
                    snippet_end=he,
                    match_in_speaker=False,
                ))

    @staticmethod
    def _build_story_cache_entry(story_doc: StoryDocument) -> _CachedSearchEntry:
        metadata_items: List[Tuple[str, str]] = []
        if story_doc.has_metadata():
            meta = story_doc.get_metadata()
            for f_name, f_val in (
                ("Title", meta.get("title", "")),
                ("Subtitle", meta.get("subtitle", "")),
                ("Summary", meta.get("summary", "")),
            ):
                if f_val:
                    metadata_items.append((f_name, f_val))
        boxes = tuple(
            (box.clean_text, box.text, box.speaker or "")
            for box in story_doc.boxes
        )
        return _CachedSearchEntry(
            kind="story",
            metadata=tuple(metadata_items),
            story_boxes=boxes,
        )

    @staticmethod
    def _build_subtitle_cache_entry(subtitle_doc: SubtitleDocument) -> _CachedSearchEntry:
        rows = tuple(
            (f"[{format_timecode(row.start_time)}–{format_timecode(row.end_time)}]", row.text)
            for row in subtitle_doc.rows
        )
        return _CachedSearchEntry(kind="subtitle", subtitle_rows=rows)

    @staticmethod
    def _build_lipsync_cache_entry(
        lipsync_doc: LipSyncOthersDocument, file_path: Path
    ) -> _CachedSearchEntry:
        asset_name = getattr(getattr(lipsync_doc, "meta", None), "asset_name", "") or file_path.stem
        boxes = tuple((box.clean_text, box.text) for box in lipsync_doc.boxes)
        return _CachedSearchEntry(
            kind="lipsync",
            lipsync_tag=f"[{asset_name}]",
            lipsync_boxes=boxes,
        )

    def _search_cached_story_entry(
        self,
        entry: _CachedSearchEntry,
        file_path: Path,
        matcher: Callable[[str], List[Tuple[int, int, str]]],
        results: List[SearchResult],
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> None:
        for f_name, f_val in entry.metadata:
            for start, end, _match_text in matcher(f_val):
                snippet, hs, he = self._build_highlighted_snippet(f_val, start, end)
                results.append(SearchResult(
                    file_path=file_path,
                    file_type="bundle",
                    line_number=0,
                    box_index=-1,
                    speaker=f"[Metadata: {f_name}]",
                    full_text=f_val,
                    match_snippet=snippet,
                    start_pos=start,
                    end_pos=end,
                    snippet_start=hs,
                    snippet_end=he,
                    match_in_speaker=False,
                ))

        for box_idx, (clean_text, raw_text, speaker) in enumerate(entry.story_boxes):
            if should_cancel and should_cancel():
                break
            diag_matches = matcher(clean_text)
            if not diag_matches and raw_text != clean_text:
                raw_matches = matcher(raw_text)
                if raw_matches:
                    diag_matches = []
                    raw_map = self._build_raw_to_clean_map(raw_text)
                    for r_s, r_e, _ in raw_matches:
                        c_s = raw_map[min(r_s, len(raw_map) - 1)]
                        c_e = raw_map[min(r_e, len(raw_map) - 1)]
                        if c_e <= c_s:
                            c_e = min(len(clean_text), c_s + max(1, r_e - r_s))
                        diag_matches.append((c_s, c_e, clean_text[c_s:c_e]))

            for start, end, _match_text in diag_matches:
                snippet, hs, he = self._build_highlighted_snippet(clean_text, start, end)
                results.append(SearchResult(
                    file_path=file_path,
                    file_type="bundle",
                    line_number=box_idx + 1,
                    box_index=box_idx,
                    speaker=speaker or "System",
                    full_text=clean_text,
                    match_snippet=snippet,
                    start_pos=start,
                    end_pos=end,
                    snippet_start=hs,
                    snippet_end=he,
                    match_in_speaker=False,
                ))

            if speaker:
                spk_matches = matcher(speaker)
                for start, end, _match_text in spk_matches:
                    snippet, hs, he = self._build_highlighted_snippet(speaker, start, end)
                    results.append(SearchResult(
                        file_path=file_path,
                        file_type="bundle",
                        line_number=box_idx + 1,
                        box_index=box_idx,
                        speaker=speaker,
                        full_text=clean_text,
                        match_snippet=snippet,
                        start_pos=start,
                        end_pos=end,
                        snippet_start=hs,
                        snippet_end=he,
                        match_in_speaker=True,
                    ))

    def _search_cached_subtitle_entry(
        self,
        entry: _CachedSearchEntry,
        file_path: Path,
        matcher: Callable[[str], List[Tuple[int, int, str]]],
        results: List[SearchResult],
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> None:
        for row_idx, (tc_label, row_text) in enumerate(entry.subtitle_rows):
            if should_cancel and should_cancel():
                break
            matches = matcher(row_text)
            if not matches:
                continue
            for start, end, _match_text in matches:
                snippet, hs, he = self._build_highlighted_snippet(row_text, start, end)
                results.append(SearchResult(
                    file_path=file_path,
                    file_type="subtitle_bundle",
                    line_number=row_idx + 1,
                    box_index=row_idx,
                    speaker=tc_label,
                    full_text=row_text,
                    match_snippet=snippet,
                    start_pos=start,
                    end_pos=end,
                    snippet_start=hs,
                    snippet_end=he,
                    match_in_speaker=False,
                ))

    def _search_cached_lipsync_entry(
        self,
        entry: _CachedSearchEntry,
        file_path: Path,
        matcher: Callable[[str], List[Tuple[int, int, str]]],
        results: List[SearchResult],
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> None:
        tag_label = entry.lipsync_tag
        for box_idx, (clean_text, raw_text) in enumerate(entry.lipsync_boxes):
            if should_cancel and should_cancel():
                break
            diag_matches = matcher(clean_text)
            if not diag_matches and raw_text != clean_text:
                raw_matches = matcher(raw_text)
                if raw_matches:
                    diag_matches = []
                    raw_map = self._build_raw_to_clean_map(raw_text)
                    for r_s, r_e, _ in raw_matches:
                        c_s = raw_map[min(r_s, len(raw_map) - 1)]
                        c_e = raw_map[min(r_e, len(raw_map) - 1)]
                        if c_e <= c_s:
                            c_e = min(len(clean_text), c_s + max(1, r_e - r_s))
                        diag_matches.append((c_s, c_e, clean_text[c_s:c_e]))
            for start, end, _match_text in diag_matches:
                snippet, hs, he = self._build_highlighted_snippet(clean_text, start, end)
                results.append(SearchResult(
                    file_path=file_path,
                    file_type="lipsync_bundle",
                    line_number=box_idx + 1,
                    box_index=box_idx,
                    speaker=tag_label,
                    full_text=clean_text,
                    match_snippet=snippet,
                    start_pos=start,
                    end_pos=end,
                    snippet_start=hs,
                    snippet_end=he,
                    match_in_speaker=False,
                ))

    def _search_text_lines(
        self,
        lines: Sequence[str],
        file_path: Path,
        matcher: Callable[[str], List[Tuple[int, int, str]]],
        results: List[SearchResult],
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> None:
        for line_idx, line in enumerate(lines, 1):
            if should_cancel and should_cancel():
                break
            matches = matcher(line)
            for start, end, _match_text in matches:
                snippet, hs, he = self._build_highlighted_snippet(line, start, end)
                results.append(SearchResult(
                    file_path=file_path,
                    file_type="text",
                    line_number=line_idx,
                    box_index=None,
                    speaker="",
                    full_text=line,
                    match_snippet=snippet,
                    start_pos=start,
                    end_pos=end,
                    snippet_start=hs,
                    snippet_end=he,
                    match_in_speaker=False,
                ))

    def _load_disk_bundle_cached(self, file_path: Path) -> _CachedSearchEntry:
        """Load a disk .unity3d/.asset bundle with (norm_path, mtime_ns, size) LRU caching."""
        use_cache = (
            load_bundle_story is _REAL_LOAD_BUNDLE_STORY
            and load_bundle_subtitle is _REAL_LOAD_BUNDLE_SUBTITLE
            and load_bundle_lipsync is _REAL_LOAD_BUNDLE_LIPSYNC
        )
        norm_path: Optional[str] = None
        stat_before: Optional[Tuple[int, int]] = None
        if use_cache:
            try:
                st = file_path.stat()
                stat_before = (st.st_mtime_ns, st.st_size)
                norm_path = self._norm_cache_path(file_path)
                cached = self._cache_get(norm_path, stat_before[0], stat_before[1])
                if cached is not None:
                    return cached
            except OSError:
                use_cache = False

        entry: _CachedSearchEntry
        try:
            story_doc, env_to_free, _, _ = load_bundle_story(file_path)
            try:
                entry = self._build_story_cache_entry(story_doc)
            finally:
                dispose_unity_env(env_to_free)
        except NoTextAssetBundleError:
            sub_env = None
            try:
                sub_doc, sub_env, _, _ = load_bundle_subtitle(file_path)
                entry = self._build_subtitle_cache_entry(sub_doc)
            except MonoBehaviourNotFoundError:
                ls_env = None
                try:
                    ls_doc, ls_env, _, _ = load_bundle_lipsync(file_path)
                    entry = self._build_lipsync_cache_entry(ls_doc, file_path)
                except UnsupportedLipSyncBundleError as ls_exc:
                    entry = _CachedSearchEntry(kind="skipped_lipsync", skipped_reason=str(ls_exc))
                except MonoBehaviourNotFoundError:
                    entry = _CachedSearchEntry(kind="ignored_bundle")
                finally:
                    if ls_env is not None:
                        dispose_unity_env(ls_env)
            finally:
                if sub_env is not None:
                    dispose_unity_env(sub_env)

        if use_cache and norm_path is not None and stat_before is not None:
            try:
                st_after = file_path.stat()
                if (st_after.st_mtime_ns, st_after.st_size) == stat_before:
                    self._cache_put(norm_path, stat_before[0], stat_before[1], entry)
            except OSError:
                pass
        return entry

    def _load_disk_text_cached(self, file_path: Path) -> Tuple[str, ...]:
        """Read and split a disk text file with (norm_path, mtime_ns, size) LRU caching."""
        use_cache = read_text_file_strictly is _REAL_READ_TEXT_FILE_STRICTLY
        norm_path: Optional[str] = None
        stat_before: Optional[Tuple[int, int]] = None
        if use_cache:
            try:
                st = file_path.stat()
                stat_before = (st.st_mtime_ns, st.st_size)
                norm_path = self._norm_cache_path(file_path)
                cached = self._cache_get(norm_path, stat_before[0], stat_before[1])
                if cached is not None and cached.kind == "text":
                    return cached.text_lines
            except OSError:
                use_cache = False

        decoded = read_text_file_strictly(file_path)
        lines = tuple(line for line, _eol in split_lines_preserve_eol(decoded.text))

        if use_cache and norm_path is not None and stat_before is not None:
            try:
                st_after = file_path.stat()
                if (st_after.st_mtime_ns, st_after.st_size) == stat_before:
                    self._cache_put(
                        norm_path,
                        stat_before[0],
                        stat_before[1],
                        _CachedSearchEntry(kind="text", text_lines=lines),
                    )
            except OSError:
                pass
        return lines

    @staticmethod
    def _make_cancel_checker(
        should_cancel: Optional[Callable[[], bool]],
        cancel_event: Optional[threading.Event],
    ) -> Optional[Callable[[], bool]]:
        if should_cancel is None and cancel_event is None:
            return None
        if cancel_event is None:
            return should_cancel
        if should_cancel is None:
            return cancel_event.is_set
        return lambda: cancel_event.is_set() or bool(should_cancel())

    def _search_file_with_matcher(
        self,
        file_path: Union[str, Path],
        options: SearchOptions,
        matcher: Callable[[str], List[Tuple[int, int, str]]],
        doc: Optional[Union[StoryDocument, SubtitleDocument, LipSyncOthersDocument, str]] = None,
        on_error: Optional[Callable[[Path, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        on_skipped_lipsync: Optional[Callable[[Path, str], None]] = None,
    ) -> List[SearchResult]:
        if should_cancel and should_cancel():
            return []
        file_path = Path(file_path)
        if not file_path.is_file() and doc is None:
            return []

        results: List[SearchResult] = []
        ext = file_path.suffix.lower()

        # 0. In-memory open SubtitleDocument / LipSyncOthersDocument snapshot (never touches disk/cache).
        if isinstance(doc, SubtitleDocument):
            if options.include_bundles:
                self._search_subtitle_document(doc, file_path, matcher, results, should_cancel)
            return results
        if isinstance(doc, LipSyncOthersDocument):
            if options.include_bundles:
                self._search_lipsync_document(doc, file_path, matcher, results, should_cancel)
            return results

        # 1. Search in Unity3D bundles and open v2 StoryDocument snapshots.
        story_text_snapshot = (
            isinstance(doc, StoryDocument) and ext == ".txt" and options.include_text
        )
        if (
            ext in (".unity3d", ".asset")
            or (doc is not None and isinstance(doc, StoryDocument))
        ) and (options.include_bundles or story_text_snapshot):
            if should_cancel and should_cancel():
                return results
            try:
                if isinstance(doc, StoryDocument):
                    entry = self._build_story_cache_entry(doc)
                else:
                    entry = self._load_disk_bundle_cached(file_path)

                if entry.kind == "story":
                    self._search_cached_story_entry(entry, file_path, matcher, results, should_cancel)
                elif entry.kind == "subtitle":
                    self._search_cached_subtitle_entry(entry, file_path, matcher, results, should_cancel)
                elif entry.kind == "lipsync":
                    self._search_cached_lipsync_entry(entry, file_path, matcher, results, should_cancel)
                elif entry.kind == "skipped_lipsync":
                    if on_skipped_lipsync:
                        on_skipped_lipsync(file_path, entry.skipped_reason)
                # "ignored_bundle" -> non-ADV/non-subtitle/non-LipSync MonoBehaviour; return [] cleanly.
            except Exception as e:
                if on_error:
                    on_error(file_path, f"Bundle load error: {e}")

        # 2. Search in plain text files
        elif ext in (".txt", ".json", ".csv", ".tsv") and options.include_text:
            try:
                if isinstance(doc, str):
                    lines: Sequence[str] = [line for line, _eol in split_lines_preserve_eol(doc)]
                else:
                    lines = self._load_disk_text_cached(file_path)
                self._search_text_lines(lines, file_path, matcher, results, should_cancel)
            except Exception as e:
                if on_error:
                    on_error(file_path, f"Text read error: {e}")

        return results

    def search_file(
        self,
        file_path: Union[str, Path],
        options: SearchOptions,
        doc: Optional[Union[StoryDocument, SubtitleDocument, LipSyncOthersDocument, str]] = None,
        on_error: Optional[Callable[[Path, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        on_skipped_lipsync: Optional[Callable[[Path, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[SearchResult]:
        """Search inside a single file (.unity3d bundle or plain text), optionally using in-memory StoryDocument, SubtitleDocument, LipSyncOthersDocument, or text."""
        cancel_fn = self._make_cancel_checker(should_cancel, cancel_event)
        if cancel_fn and cancel_fn():
            return []
        file_path = Path(file_path)
        if not file_path.is_file() and doc is None:
            return []
        matcher = self._compile_matcher(options)
        return self._search_file_with_matcher(
            file_path,
            options,
            matcher,
            doc=doc,
            on_error=on_error,
            should_cancel=cancel_fn,
            on_skipped_lipsync=on_skipped_lipsync,
        )

    def search_files(
        self,
        files: Iterable[Union[str, Path]],
        options: SearchOptions,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        in_memory_docs: Optional[Dict[Path, Any]] = None,
        on_error: Optional[Callable[[Path, str], None]] = None,
        skip_paths: Optional[set] = None,
        on_skipped_lipsync: Optional[Callable[[Path, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[SearchResult]:
        """Search an explicit sequence of files with bounded parallelism and deterministic result ordering."""
        cancel_fn = self._make_cancel_checker(should_cancel, cancel_event)
        if cancel_fn and cancel_fn():
            return []

        raw_files = [Path(f) for f in files]
        total_files = len(raw_files)
        if total_files == 0:
            return []

        resolved_mem_docs: Dict[Path, Any] = {}
        if in_memory_docs:
            for k, v in in_memory_docs.items():
                try:
                    rk = Path(k).resolve()
                except (OSError, RuntimeError):
                    rk = Path(k)
                resolved_mem_docs[rk] = v

        candidates: List[Tuple[int, int, Path, Any]] = []
        for idx, fp in enumerate(raw_files, 1):
            if cancel_fn and cancel_fn():
                return []
            try:
                resolved_fp = fp.resolve()
            except (OSError, RuntimeError):
                resolved_fp = fp
            if skip_paths and (fp in skip_paths or resolved_fp in skip_paths):
                continue
            mem_doc = None
            if in_memory_docs:
                if fp in in_memory_docs:
                    mem_doc = in_memory_docs[fp]
                elif resolved_fp in in_memory_docs:
                    mem_doc = in_memory_docs[resolved_fp]
                elif resolved_fp in resolved_mem_docs:
                    mem_doc = resolved_mem_docs[resolved_fp]
            candidates.append((len(candidates), idx, fp, mem_doc))

        if not candidates:
            return []

        matcher = self._compile_matcher(options)
        use_fast_path = type(self).search_file is ProjectSearchEngine.search_file
        all_results: List[SearchResult] = []

        if len(candidates) < PARALLEL_SEARCH_THRESHOLD:
            for _order_idx, orig_idx, fp, mem_doc in candidates:
                if cancel_fn and cancel_fn():
                    break
                if on_progress:
                    on_progress(orig_idx, total_files, fp.name)
                if cancel_fn and cancel_fn():
                    break
                if use_fast_path:
                    res = self._search_file_with_matcher(
                        fp,
                        options,
                        matcher,
                        doc=mem_doc,
                        on_error=on_error,
                        should_cancel=cancel_fn,
                        on_skipped_lipsync=on_skipped_lipsync,
                    )
                else:
                    res = self.search_file(
                        fp,
                        options,
                        doc=mem_doc,
                        on_error=on_error,
                        should_cancel=cancel_fn,
                        on_skipped_lipsync=on_skipped_lipsync,
                    )
                all_results.extend(res)
            return all_results

        local_cancel = threading.Event()

        def _worker_is_cancelled() -> bool:
            return local_cancel.is_set() or (cancel_fn is not None and bool(cancel_fn()))

        def _scan_worker(order_idx: int, fp: Path, mem_doc: Any) -> _FileSearchOutcome:
            if _worker_is_cancelled():
                return _FileSearchOutcome(order_idx, fp, [], [], [])
            local_errors: List[Tuple[Path, str]] = []
            local_skipped: List[Tuple[Path, str]] = []

            def _rec_err(err_fp: Path, reason: str) -> None:
                local_errors.append((err_fp, reason))

            def _rec_skip(sk_fp: Path, reason: str) -> None:
                local_skipped.append((sk_fp, reason))

            if use_fast_path:
                res = self._search_file_with_matcher(
                    fp,
                    options,
                    matcher,
                    doc=mem_doc,
                    on_error=_rec_err if on_error else None,
                    should_cancel=_worker_is_cancelled,
                    on_skipped_lipsync=_rec_skip if on_skipped_lipsync else None,
                )
            else:
                res = self.search_file(
                    fp,
                    options,
                    doc=mem_doc,
                    on_error=_rec_err if on_error else None,
                    should_cancel=_worker_is_cancelled,
                    on_skipped_lipsync=_rec_skip if on_skipped_lipsync else None,
                )
            return _FileSearchOutcome(order_idx, fp, res, local_errors, local_skipped)

        outcomes: List[Optional[_FileSearchOutcome]] = [None] * len(candidates)
        cancelled = False
        pool = ThreadPoolExecutor(
            max_workers=_search_worker_count(len(candidates)),
            thread_name_prefix="misora-search",
        )
        try:
            future_to_order: Dict[Any, int] = {}
            for order_idx, _orig_idx, fp, mem_doc in candidates:
                if _worker_is_cancelled():
                    local_cancel.set()
                    cancelled = True
                    break
                fut = pool.submit(_scan_worker, order_idx, fp, mem_doc)
                future_to_order[fut] = order_idx

            if not cancelled:
                completed = 0
                for fut in as_completed(future_to_order):
                    if _worker_is_cancelled():
                        local_cancel.set()
                        cancelled = True
                        break
                    outcome = fut.result()
                    outcomes[outcome.order_idx] = outcome
                    completed += 1
                    if on_progress:
                        on_progress(completed, total_files, outcome.file_path.name)
                    if _worker_is_cancelled():
                        local_cancel.set()
                        cancelled = True
                        break
        except Exception:
            local_cancel.set()
            cancelled = True
            raise
        finally:
            if cancelled:
                pool.shutdown(wait=False, cancel_futures=True)
            else:
                pool.shutdown(wait=True)

        # Merge strictly in canonical discovery order (file_order, box_idx, match_start).
        for outcome in outcomes:
            if outcome is None:
                continue
            if on_error:
                for err_fp, err_msg in outcome.errors:
                    on_error(err_fp, err_msg)
            if on_skipped_lipsync:
                for sk_fp, sk_msg in outcome.skipped_lipsync:
                    on_skipped_lipsync(sk_fp, sk_msg)
            all_results.extend(outcome.results)

        return all_results

    def search_directory(
        self,
        directory: Union[str, Path],
        options: SearchOptions,
        recursive: bool = True,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        in_memory_docs: Optional[Dict[Path, Any]] = None,
        on_error: Optional[Callable[[Path, str], None]] = None,
        skip_paths: Optional[set] = None,
        on_skipped_lipsync: Optional[Callable[[Path, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[SearchResult]:
        """
        Search recursively through all candidate files in a directory.
        Provides live progress callbacks, error reporting, and cancellation checks.
        """
        cancel_fn = self._make_cancel_checker(should_cancel, cancel_event)
        if cancel_fn and cancel_fn():
            return []
        directory = Path(directory)
        if not directory.is_dir():
            return []

        all_files: List[Path] = []
        exts = []
        if options.include_bundles:
            exts.extend([".unity3d", ".asset"])
        if options.include_text:
            exts.extend([".txt", ".json", ".csv", ".tsv"])

        def _on_walk_error(err: OSError):
            if on_error:
                on_error(Path(err.filename or directory), f"Filesystem walk error: {err}")

        for root, dirs, files in os.walk(directory, onerror=_on_walk_error):
            root_parts = [part.casefold() for part in Path(root).parts]
            if any(
                root_parts[index] == "bepinex"
                and index + 1 < len(root_parts)
                and root_parts[index + 1] in {"plugins", "config"}
                for index in range(len(root_parts))
            ):
                dirs[:] = []
                continue
            if Path(root).name.casefold() == "bepinex":
                dirs[:] = [name for name in dirs if name.casefold() not in {"plugins", "config"}]
            dirs.sort(key=str.casefold)
            if cancel_fn and cancel_fn():
                dirs[:] = []
                break
            for f in sorted(files, key=str.casefold):
                if cancel_fn and cancel_fn():
                    break
                ext = Path(f).suffix.lower()
                if ext in exts:
                    all_files.append(Path(root) / f)
            if not recursive:
                break

        if cancel_fn and cancel_fn():
            return []

        return self.search_files(
            all_files,
            options,
            on_progress=on_progress,
            should_cancel=cancel_fn,
            in_memory_docs=in_memory_docs,
            on_error=on_error,
            skip_paths=skip_paths,
            on_skipped_lipsync=on_skipped_lipsync,
        )