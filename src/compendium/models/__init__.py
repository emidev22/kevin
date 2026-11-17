"""Static SQLModel definitions for compendium entries."""

from compendium.models.auxiliary import EntryCategory, EntryField, EntryFieldValue, EntrySearch
from compendium.models.base import Entry
from compendium.models.registry import CATEGORY_MODELS, TABLE_MODELS

__all__ = [
    "CATEGORY_MODELS",
    "TABLE_MODELS",
    "Entry",
    "EntryCategory",
    "EntryField",
    "EntryFieldValue",
    "EntrySearch",
]
