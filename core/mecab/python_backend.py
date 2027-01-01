#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mecab.python_backend — Optional lock-serialized 64-bit Python fallback (fugashi / MeCab).

Zero requirements.txt additions; lazily imports fugashi (preferred) or MeCab off the UI thread.
"""
from __future__ import annotations

import importlib
import importlib.util
import threading
from typing import Any, List, Optional, Tuple

from core.mecab.formatter import extract_reading_from_features, parse_feature_csv


def detect_python_backend() -> Tuple[bool, str]:
    """Detect whether fugashi or MeCab is importable without constructing a tagger."""
    try:
        if importlib.util.find_spec("fugashi") is not None:
            return True, "fugashi"
    except Exception:
        pass
    try:
        if importlib.util.find_spec("MeCab") is not None:
            return True, "MeCab"
    except Exception:
        pass
    return False, ""


class PythonMecabBackend:
    """Thread-safe, lazily initialized in-process Python MeCab/fugashi tokenizer."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._tagger: Optional[Any] = None
        self._kind: str = ""
        self._shutting_down: bool = False

    def _ensure_tagger_locked(self) -> Tuple[Any, str]:
        if self._shutting_down:
            raise RuntimeError("Python MeCab backend is shutting down.")
        if self._tagger is not None:
            return self._tagger, self._kind

        last_err: Optional[Exception] = None
        if importlib.util.find_spec("fugashi") is not None:
            try:
                fugashi = importlib.import_module("fugashi")
                try:
                    tagger = fugashi.Tagger()
                except Exception:
                    tagger = fugashi.GenericTagger()
                self._tagger = tagger
                self._kind = "fugashi"
                return self._tagger, self._kind
            except Exception as exc:
                last_err = exc

        if importlib.util.find_spec("MeCab") is not None:
            try:
                mecab_mod = importlib.import_module("MeCab")
                tagger = mecab_mod.Tagger()
                self._tagger = tagger
                self._kind = "MeCab"
                return self._tagger, self._kind
            except Exception as exc:
                last_err = exc

        if last_err is not None:
            raise RuntimeError(f"Failed to initialize Python MeCab backend: {last_err}") from None
        raise RuntimeError("No Python MeCab backend installed (install fugashi + unidic-lite, or mecab-python3).")

    def tokenize_line(self, line: str) -> Tuple[List[Tuple[str, str]], str]:
        """Tokenize a single line without CR/LF/NUL; returns ([(surface, reading), ...], backend_kind)."""
        if not isinstance(line, str):
            raise ValueError("line must be a string.")
        if "\r" in line or "\n" in line or "\x00" in line:
            raise ValueError("tokenize_line rejects embedded CR, LF, or NUL characters.")
        if not line:
            return [], (self._kind or "python")

        with self._lock:
            tagger, kind = self._ensure_tagger_locked()
            rows: List[Tuple[str, str]] = []
            if kind == "fugashi":
                for node in tagger(line):
                    surface = str(getattr(node, "surface", "") or "")
                    if not surface:
                        continue
                    feat = getattr(node, "feature", None)
                    named_kana = getattr(feat, "kana", None) if feat is not None else None
                    if isinstance(feat, (tuple, list)):
                        cols = ["" if c is None else str(c) for c in feat]
                    elif isinstance(getattr(node, "feature_raw", None), str):
                        cols = parse_feature_csv(node.feature_raw)
                    elif feat is not None:
                        cols = parse_feature_csv(str(feat))
                    else:
                        cols = []
                    reading = extract_reading_from_features(cols, named_kana=named_kana)
                    rows.append((surface, reading))
                return rows, "python:fugashi"

            # Standard MeCab.Tagger
            parsed = tagger.parse(line)
            if isinstance(parsed, str):
                for raw_line in parsed.splitlines():
                    if raw_line == "EOS" or not raw_line:
                        continue
                    if "\t" not in raw_line:
                        continue
                    surface, feat_str = raw_line.split("\t", 1)
                    cols = parse_feature_csv(feat_str)
                    reading = extract_reading_from_features(cols)
                    rows.append((surface, reading))
            return rows, "python:MeCab"

    def shutdown(self) -> None:
        # Fence new calls before waiting for a native tokenizer to release.
        self._shutting_down = True
        with self._lock:
            self._tagger = None
            self._kind = ""
