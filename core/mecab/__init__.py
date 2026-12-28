#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""misora.core.mecab — Render-only MeCab dual-backend tokenizer & DEC-26 runtime package."""
from __future__ import annotations

from core.mecab.config import (
    BACKEND_LABEL_TO_MODE,
    BACKEND_MODE_LABELS,
    BACKEND_MODES,
    NON_SANDBOX_DISCLOSURE,
    READING_LABEL_TO_TARGET,
    READING_TARGET_LABELS,
    READING_TARGETS,
    RENDER_LABEL_TO_STYLE,
    RENDER_STYLE_LABELS,
    RENDER_STYLES,
    RUBY_LABEL_TO_SCOPE,
    RUBY_SCOPE_LABELS,
    RUBY_SCOPES,
    MecabConfig,
    MecabResult,
    MecabToken,
    canonical_mecab_identity,
)
from core.mecab.python_backend import PythonMecabBackend, detect_python_backend
from core.mecab.runtime import MecabRuntime
from core.mecab.supervisor import MecabProbeMetadata, MecabSupervisor, RequestCancelledError

__all__ = [
    "BACKEND_MODES",
    "BACKEND_MODE_LABELS",
    "BACKEND_LABEL_TO_MODE",
    "RENDER_STYLES",
    "RENDER_STYLE_LABELS",
    "RENDER_LABEL_TO_STYLE",
    "RUBY_SCOPES",
    "RUBY_SCOPE_LABELS",
    "RUBY_LABEL_TO_SCOPE",
    "READING_TARGETS",
    "READING_TARGET_LABELS",
    "READING_LABEL_TO_TARGET",
    "NON_SANDBOX_DISCLOSURE",
    "MecabConfig",
    "MecabToken",
    "MecabResult",
    "MecabProbeMetadata",
    "MecabSupervisor",
    "MecabRuntime",
    "PythonMecabBackend",
    "RequestCancelledError",
    "canonical_mecab_identity",
    "detect_python_backend",
]
