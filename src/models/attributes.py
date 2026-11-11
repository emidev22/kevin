"""Character attribute modifiers database model."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped
from sqlmodel import Field, Relationship

from src.models.base import BaseTable

if TYPE_CHECKING:
    from src.models.character import Character


class CharacterAttributes(BaseTable, table=True):
    """SF2e Remaster Attribute Modifiers (+0 to +7)."""

    __table_args__ = (UniqueConstraint("character_id", name="uq_character_attributes_character_id"),)

    character_id: UUID = Field(foreign_key="characters.id", nullable=False)

    str_mod: int = Field(default=0)
    dex_mod: int = Field(default=0)
    con_mod: int = Field(default=0)
    int_mod: int = Field(default=0)
    wis_mod: int = Field(default=0)
    cha_mod: int = Field(default=0)

    # Relationships
    character: Mapped[Character] = Relationship(back_populates="attributes")
