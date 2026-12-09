"""Foundry equipment metadata cached for campaign operations."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, LargeBinary, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class FoundryCompendiumItem(SQLModel, table=True):
    """Indexed metadata for a physical item, keyed by its Foundry UUID."""

    __tablename__ = "foundry_compendium_items"  # pyright: ignore[reportAssignmentType]

    uuid: str = Field(primary_key=True, sa_type=Text)
    pack_id: str = Field(index=True, sa_type=Text)
    name: str = Field(sa_type=Text)
    item_type: str = Field(sa_type=Text)
    level: int | None = None
    rarity: str | None = None
    price: dict[str, Any] | None = Field(default=None, sa_type=JSONB(none_as_null=True))
    img: str | None = Field(default=None, sa_type=Text)
    description: str | None = Field(default=None, sa_type=Text)
    listed: bool = True
    synced_at: datetime = Field(sa_type=DateTime(timezone=True))


class FoundryCompendiumImage(SQLModel, table=True):
    """One cached image file shared by all equipment rows with that path."""

    __tablename__ = "foundry_compendium_images"  # pyright: ignore[reportAssignmentType]

    path: str = Field(primary_key=True, sa_type=Text)
    media_type: str = Field(sa_type=Text)
    content: bytes = Field(sa_type=LargeBinary)
