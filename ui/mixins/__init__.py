"""UI mixins extracted from MisoraApp."""

from .chrome import ChromeMixin, _ReplaceRowProxy
from .panels import PanelsMixin

__all__ = ["ChromeMixin", "PanelsMixin", "_ReplaceRowProxy"]
