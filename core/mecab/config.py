#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mecab.config — Configuration and frozen token/result models for render-only MeCab (DEC-26).

Pure Python, zero Tk imports, zero module-scope import misora.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

BACKEND_MODES: Tuple[str, ...] = ("auto", "mecab_exe", "python")
BACKEND_MODE_LABELS: Dict[str, str] = {
    "auto": "Auto (mecab.exe -> Python)",
    "mecab_exe": "mecab.exe (Supervised)",
    "python": "Python (fugashi / MeCab)",
}
BACKEND_LABEL_TO_MODE: Dict[str, str] = {v: k for k, v in BACKEND_MODE_LABELS.items()}

RENDER_STYLES: Tuple[str, ...] = ("ruby", "inline")
RENDER_STYLE_LABELS: Dict[str, str] = {
    "ruby": "Above-Text Ruby",
    "inline": "Inline Parentheses",
}
RENDER_LABEL_TO_STYLE: Dict[str, str] = {v: k for k, v in RENDER_STYLE_LABELS.items()}

READING_TARGETS: Tuple[str, ...] = ("none", "hiragana", "katakana", "romaji")
READING_TARGET_LABELS: Dict[str, str] = {
    "hiragana": "Hiragana",
    "katakana": "Katakana",
    "romaji": "Romaji",
    "none": "None",
}
READING_LABEL_TO_TARGET: Dict[str, str] = {v: k for k, v in READING_TARGET_LABELS.items()}

RUBY_SCOPES: Tuple[str, ...] = ("kanji_only", "all_japanese")
RUBY_SCOPE_LABELS = {
    "kanji_only": "Kanji Only (Furigana)",
    "all_japanese": "All Japanese Text (Kanji + Kana)",
}
RUBY_LABEL_TO_SCOPE = {v: k for k, v in RUBY_SCOPE_LABELS.items()}

NON_SANDBOX_DISCLOSURE: str = (
    "Note: Windows Job Object supervision provides process lifecycle containment only "
    "— it is not a security sandbox."
)


def canonical_mecab_identity(exe_path: str, dic_dir: str = "") -> str:
    """Return canonical non-resolving identity '<norm_exe>|<norm_dic>' (DEC-26 S1/S2).

    Intentionally avoids Path.resolve() so symlink/reparse checks in supervisor.py
    remain authoritative.
    """
    if not isinstance(exe_path, str):
        return ""
    exe_str = exe_path.strip()
    if not exe_str:
        return ""
    dic_str = dic_dir.strip() if isinstance(dic_dir, str) else ""
    norm_exe = os.path.normcase(os.path.normpath(exe_str))
    norm_dic = os.path.normcase(os.path.normpath(dic_str)) if dic_str else ""
    return f"{norm_exe}|{norm_dic}"


@dataclass
class MecabConfig:
    """User configuration for render-only MeCab furigana and tokenization (DEC-26)."""

    backend: str = "auto"
    exe_path: str = ""
    dic_dir: str = ""
    trusted: bool = False
    trusted_identity: str = ""
    render_style: str = "ruby"
    reading_target: str = "hiragana"
    wakati: bool = False
    ruby_scope: str = "kanji_only"

    @property
    def current_identity(self) -> str:
        return canonical_mecab_identity(self.exe_path, self.dic_dir)

    @property
    def is_exe_trusted(self) -> bool:
        ident = self.current_identity
        return bool(self.trusted) and bool(ident) and (self.trusted_identity == ident)

    @property
    def config_signature(self) -> Tuple[Any, ...]:
        """Hashable signature covering every rendering/backend setting for UI dedup & invalidation."""
        return (
            self.backend,
            self.current_identity,
            self.is_exe_trusted,
            self.render_style,
            self.reading_target,
            self.wakati,
            self.ruby_scope,
        )

    @classmethod
    def from_dict(cls, data: Any) -> "MecabConfig":
        """Total, fail-closed deserialization from misora_config.json['mecab'].

        Never raises on None, non-dict, malformed types, or unknown enum values.
        Clears S1 trust whenever exe_path is empty or trusted_identity mismatches.
        """
        if not isinstance(data, dict):
            return cls()

        raw_backend = data.get("backend")
        backend = raw_backend if isinstance(raw_backend, str) and raw_backend in BACKEND_MODES else "auto"

        raw_exe = data.get("exe_path")
        exe_path = raw_exe.strip() if isinstance(raw_exe, str) else ""

        raw_dic = data.get("dic_dir")
        dic_dir = raw_dic.strip() if isinstance(raw_dic, str) else ""

        raw_trusted = data.get("trusted")
        trusted_flag = raw_trusted if isinstance(raw_trusted, bool) else False

        raw_trusted_ident = data.get("trusted_identity")
        trusted_ident = raw_trusted_ident.strip() if isinstance(raw_trusted_ident, str) else ""

        raw_style = data.get("render_style")
        render_style = raw_style if isinstance(raw_style, str) and raw_style in RENDER_STYLES else "ruby"

        raw_target = data.get("reading_target")
        wakati = data.get("wakati") is True
        if raw_target == "wakati":
            raw_target, wakati = "none", True
        scope = data.get("ruby_scope")
        reading_target = raw_target if isinstance(raw_target, str) and raw_target in READING_TARGETS else "hiragana"

        cur_ident = canonical_mecab_identity(exe_path, dic_dir)
        is_bound = bool(trusted_flag and cur_ident and trusted_ident == cur_ident)

        return cls(
            backend=backend,
            exe_path=exe_path,
            dic_dir=dic_dir,
            trusted=is_bound,
            trusted_identity=cur_ident if is_bound else "",
            render_style=render_style,
            reading_target=reading_target,
            wakati=wakati,
            ruby_scope=scope if scope in RUBY_SCOPES else "kanji_only",
        )

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to additive top-level 'mecab' block in misora_config.json."""
        cur_ident = self.current_identity
        is_bound = bool(self.trusted and cur_ident and self.trusted_identity == cur_ident)
        return {
            "backend": self.backend if self.backend in BACKEND_MODES else "auto",
            "exe_path": self.exe_path if isinstance(self.exe_path, str) else "",
            "dic_dir": self.dic_dir if isinstance(self.dic_dir, str) else "",
            "trusted": is_bound,
            "trusted_identity": cur_ident if is_bound else "",
            "render_style": self.render_style if self.render_style in RENDER_STYLES else "ruby",
            "reading_target": "none" if self.reading_target == "wakati" else (
                self.reading_target if self.reading_target in READING_TARGETS else "hiragana"
            ),
            "wakati": self.wakati is True or self.reading_target == "wakati",
            "ruby_scope": self.ruby_scope if self.ruby_scope in RUBY_SCOPES else "kanji_only",
        }


@dataclass(frozen=True)
class MecabToken:
    """One render-only token aligned verbatim to a slice of the original source text."""

    surface: str
    reading: str = ""
    has_ruby: bool = False
    is_protected: bool = False
    is_newline: bool = False
    word_break_after: bool = False


@dataclass(frozen=True)
class MecabResult:
    """Immutable render-only tokenization result preserving clean_text == original_text."""

    tokens: Tuple[MecabToken, ...]
    inline_text: str
    clean_text: str
    backend_used: str
    reading_target: str
    error: Optional[str] = None
