"""Common standalone dialogs for Misora."""

from .common import (
    safe_grab_release,
    ProjectDiffDialog,
    SupportMeDialog,
    ScriptPastePreviewDialog,
    AutoWordWrapDialog,
)

from .mtl import (
    MTLSettingsDialog,
    AIPromptSettingsDialog,
    TranslatorAssistantDialog,
    BatchTranslateDialog,
)

__all__ = [
    "safe_grab_release",
    "ProjectDiffDialog",
    "SupportMeDialog",
    "ScriptPastePreviewDialog",
    "AutoWordWrapDialog",
    "MTLSettingsDialog",
    "AIPromptSettingsDialog",
    "TranslatorAssistantDialog",
    "BatchTranslateDialog",
]
