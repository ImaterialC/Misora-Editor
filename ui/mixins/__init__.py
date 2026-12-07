"""UI mixins extracted from MisoraApp."""

from .chrome import ChromeMixin, _ReplaceRowProxy
from .panels import PanelsMixin
from .bottom_dock import BottomDockMixin
from .side_drawer import SideDrawerMixin, NGUI_GLOSSARY_ITEMS
from .speaker_autocomplete import SpeakerAutocompleteMixin
from .all_script_view import AllScriptViewMixin, _AllScriptPoolCard, _AllScriptBox0Card
from .shell_integration import ShellIntegrationMixin
from .mtl_drawer import MtlDrawerMixin
from .search_replace import SearchReplaceMixin

__all__ = [
    "ChromeMixin",
    "PanelsMixin",
    "BottomDockMixin",
    "SideDrawerMixin",
    "SpeakerAutocompleteMixin",
    "AllScriptViewMixin",
    "_ReplaceRowProxy",
    "NGUI_GLOSSARY_ITEMS",
    "_AllScriptPoolCard",
    "_AllScriptBox0Card",
    "ShellIntegrationMixin",
    "MtlDrawerMixin",
    "SearchReplaceMixin",
]
