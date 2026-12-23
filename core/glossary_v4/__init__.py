"""Native Canonical Glossary v4, contract revision 3.

Adapted from https://github.com/ImaterialC/PriconneRe-TL (tools/glossary:
catalog, validate_glossary, glossary_placeholder, worker, unit_name_composer
and units). MIT, Copyright (c) 2023 Cornelia. See adjacent LICENSE.
"""

from .catalog import Snapshot, load
from .masking import GlossaryPlaceholderEngine, IntegrityReport, LedgerItem, SubstituteOutput
from .unit_name_composer import UnitNameComposer
from . import units
from .worker import Assignment, state_digest

UPSTREAM_REVISION = "b3b12dedc33a9ba6d0c340cfe92c627c94198b7f"
GLOSSARY_REVISION = "52cec857e57f5665a72448cc8c3e17b201db7960"

__all__ = (
    "Assignment", "Snapshot", "load", "units", "UnitNameComposer", "state_digest",
    "GlossaryPlaceholderEngine", "IntegrityReport", "LedgerItem", "SubstituteOutput",
    "UPSTREAM_REVISION", "GLOSSARY_REVISION",
)
