"""Player database model."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy.orm import Mapped
from sqlmodel import BigInteger, Field, Relationship

from src.models.base import BaseTable

if TYPE_CHECKING:
    from src.models.character import Character
    from src.models.cohort import Cohort


class Player(BaseTable, table=True):
    """Represents a campaign player linked to a Discord user."""

    discord_id: int = Field(sa_type=BigInteger, unique=True, index=True, nullable=False)
    player_name: str = Field(nullable=False)
    is_gm: bool = Field(default=False, nullable=False)
    foundry_user_id: str | None = Field(default=None, unique=True)
    foundry_folder_id: str | None = Field(default=None, unique=True)
    foundry_retired_folder_id: str | None = Field(default=None, unique=True)

    # Assigned player tier/cohort (defaults newly created characters to this cohort)
    cohort_id: UUID = Field(foreign_key="cohorts.id", index=True, nullable=False)

    # Relationships
    cohort: Mapped[Cohort] = Relationship()
    characters: Mapped[list[Character]] = Relationship(back_populates="player")
