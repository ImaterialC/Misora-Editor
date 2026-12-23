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
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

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
    r"\{(?:player_?name|0)\}|\\n|\r\n|[\r\n\v\f\x85\u2028\u2029]|.[\u0300-\u036f\u3099\u309a\uff9e\uff9f]*",
    re.IGNORECASE | re.DOTALL,
)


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


class ProjectSearchEngine:
    """
    Search engine supporting both binary Unity3D assets and standard text files.
    """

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

        for m in _TOKEN_RE.finditer(text):
            tok = m.group(0)
            s_idx, e_idx = m.start(), m.end()

            if PLAYER_PLACEHOLDER_RE.fullmatch(tok):
                expanded = "{playername}"
            elif tok == "\\n" or BREAK_RE.fullmatch(tok):
                continue
            else:
                expanded = tok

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
                rx = re.compile(q, flags)
            except re.error as e:
                raise ValueError(f"Invalid regex '{q}': {e}")

            def regex_matcher(text: str):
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

    def search_file(
        self,
        file_path: Union[str, Path],
        options: SearchOptions,
        doc: Optional[Union[StoryDocument, SubtitleDocument, LipSyncOthersDocument, str]] = None,
        on_error: Optional[Callable[[Path, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        on_skipped_lipsync: Optional[Callable[[Path, str], None]] = None,
    ) -> List[SearchResult]:
        """Search inside a single file (.unity3d bundle or plain text), optionally using in-memory StoryDocument, SubtitleDocument, LipSyncOthersDocument, or text."""
        if should_cancel and should_cancel():
            return []
        file_path = Path(file_path)
        if not file_path.is_file() and doc is None:
            return []

        matcher = self._compile_matcher(options)
        results: List[SearchResult] = []
        ext = file_path.suffix.lower()

        # 0. In-memory open SubtitleDocument / LipSyncOthersDocument snapshot.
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
                story_doc = doc if isinstance(doc, StoryDocument) else None
                if story_doc is None:
                    try:
                        story_doc, env_to_free, _, _ = load_bundle_story(file_path)
                        dispose_unity_env(env_to_free)
                    except NoTextAssetBundleError:
                        sub_env = None
                        try:
                            sub_doc, sub_env, _, _ = load_bundle_subtitle(file_path)
                        except MonoBehaviourNotFoundError:
                            ls_env = None
                            try:
                                ls_doc, ls_env, _, _ = load_bundle_lipsync(file_path)
                            except UnsupportedLipSyncBundleError as ls_exc:
                                # Dummy category (home, lose, etc.) or zero-JP gacha bundle; skip silently.
                                if on_skipped_lipsync:
                                    on_skipped_lipsync(file_path, str(ls_exc))
                                return results
                            except MonoBehaviourNotFoundError:
                                # Non-ADV/non-subtitle/non-LipSync MonoBehaviour bundle (e.g. UIAtlas); ignore cleanly.
                                return results
                            finally:
                                if ls_env is not None:
                                    dispose_unity_env(ls_env)
                            self._search_lipsync_document(ls_doc, file_path, matcher, results, should_cancel)
                            return results
                        finally:
                            if sub_env is not None:
                                dispose_unity_env(sub_env)
                        self._search_subtitle_document(sub_doc, file_path, matcher, results, should_cancel)
                        return results

                # Check Story Metadata (Box 0: Title, Subtitle, Summary)
                if story_doc.has_metadata():
                    meta = story_doc.get_metadata()
                    for f_name, f_val in (
                        ("Title", meta.get("title", "")),
                        ("Subtitle", meta.get("subtitle", "")),
                        ("Summary", meta.get("summary", "")),
                    ):
                        if not f_val:
                            continue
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

                for box_idx, box in enumerate(story_doc.boxes):
                    if should_cancel and should_cancel():
                        break
                    # Check dialogue text matches
                    diag_matches = matcher(box.clean_text)
                    if not diag_matches and box.text != box.clean_text:
                        raw_matches = matcher(box.text)
                        if raw_matches:
                            # Map raw spans accurately to clean_text rather than fabricating full box (QW-E06)
                            diag_matches = []
                            raw_map = self._build_raw_to_clean_map(box.text)
                            for r_s, r_e, _ in raw_matches:
                                c_s = raw_map[min(r_s, len(raw_map) - 1)]
                                c_e = raw_map[min(r_e, len(raw_map) - 1)]
                                if c_e <= c_s:
                                    c_e = min(len(box.clean_text), c_s + max(1, r_e - r_s))
                                diag_matches.append((c_s, c_e, box.clean_text[c_s:c_e]))

                    for start, end, _match_text in diag_matches:
                        snippet, hs, he = self._build_highlighted_snippet(box.clean_text, start, end)
                        results.append(SearchResult(
                            file_path=file_path,
                            file_type="bundle",
                            line_number=box_idx + 1,
                            box_index=box_idx,
                            speaker=box.speaker or "System",
                            full_text=box.clean_text,
                            match_snippet=snippet,
                            start_pos=start,
                            end_pos=end,
                            snippet_start=hs,
                            snippet_end=he,
                            match_in_speaker=False,
                        ))

                    # Check speaker matches (independent of dialogue matches)
                    if box.speaker:
                        spk_matches = matcher(box.speaker)
                        for start, end, _match_text in spk_matches:
                            snippet, hs, he = self._build_highlighted_snippet(box.speaker, start, end)
                            results.append(SearchResult(
                                file_path=file_path,
                                file_type="bundle",
                                line_number=box_idx + 1,
                                box_index=box_idx,
                                speaker=box.speaker,
                                full_text=box.clean_text,
                                match_snippet=snippet,
                                start_pos=start,
                                end_pos=end,
                                snippet_start=hs,
                                snippet_end=he,
                                match_in_speaker=True,
                            ))
            except Exception as e:
                if on_error:
                    on_error(file_path, f"Bundle load error: {e}")

        # 2. Search in plain text files
        elif ext in (".txt", ".json", ".csv", ".tsv") and options.include_text:
            try:
                if isinstance(doc, str):
                    lines = [line for line, _eol in split_lines_preserve_eol(doc)]
                else:
                    decoded = read_text_file_strictly(file_path)
                    lines = [line for line, _eol in split_lines_preserve_eol(decoded.text)]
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
            except Exception as e:
                if on_error:
                    on_error(file_path, f"Text read error: {e}")

        return results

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
    ) -> List[SearchResult]:
        """
        Search recursively through all candidate files in a directory.
        Provides live progress callbacks, error reporting, and cancellation checks.
        """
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
            if should_cancel and should_cancel():
                dirs[:] = []
                break
            for f in files:
                if should_cancel and should_cancel():
                    break
                ext = Path(f).suffix.lower()
                if ext in exts:
                    all_files.append(Path(root) / f)
            if not recursive:
                break

        total_files = len(all_files)
        all_results: List[SearchResult] = []

        for idx, fp in enumerate(all_files, 1):
            if should_cancel and should_cancel():
                break
            resolved_fp = fp.resolve()
            if skip_paths and (fp in skip_paths or resolved_fp in skip_paths):
                continue
            if on_progress:
                on_progress(idx, total_files, fp.name)
            mem_doc = None
            if in_memory_docs:
                mem_doc = in_memory_docs.get(fp)
                if mem_doc is None:
                    mem_doc = in_memory_docs.get(resolved_fp)
            res = self.search_file(
                fp,
                options,
                doc=mem_doc,
                on_error=on_error,
                should_cancel=should_cancel,
                on_skipped_lipsync=on_skipped_lipsync,
            )
            all_results.extend(res)

        return all_results