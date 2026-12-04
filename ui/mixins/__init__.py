"""UI mixins extracted from MisoraApp."""

from .chrome import ChromeMixin, _ReplaceRowProxy
from .panels import PanelsMixin
from .side_drawer import SideDrawerMixin, NGUI_GLOSSARY_ITEMS
from .speaker_autocomplete import SpeakerAutocompleteMixin

__all__ = ["ChromeMixin", "PanelsMixin", "SideDrawerMixin", "SpeakerAutocompleteMixin", "_ReplaceRowProxy", "NGUI_GLOSSARY_ITEMS"]
