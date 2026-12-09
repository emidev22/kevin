"""Shared entry registry model."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from pydantic import PrivateAttr
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declared_attr
from sqlmodel import Field

if TYPE_CHECKING:
    from compendium.models.category import CategoryModel

from compendium.models.metadata import CompendiumModel


class Entry(CompendiumModel, table=True):
    """Searchable registry record for one Wayfinder document."""

    @declared_attr.directive
    @classmethod
    def __tablename__(cls) -> str:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the registry table name."""
        return "entries"

    id: str = Field(primary_key=True)
    name: str
    category: str
    type: str | None = None
    table_name: str
    source_url: str | None = None
    summary: str | None = None
    text: str | None = None
    markdown: str | None = None
    raw_data: dict[str, Any] = Field(sa_type=JSONB)
    content_hash: str
    created_at: datetime
    updated_at: datetime
    last_synced_at: datetime

    _compendium: Any = PrivateAttr(default=None)

    async def load(self) -> CategoryModel | None:
        """Load this entry's registered category-specific record."""
        private_attributes = self.__pydantic_private__
        compendium = private_attributes.get("_compendium") if private_attributes is not None else None
        if compendium is None:
            raise RuntimeError("This entry is detached; retrieve it through a Compendium instance")
        return await compendium.get_from(self.id, self.table_name)
