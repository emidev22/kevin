"""Character database model."""

import random
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped
from sqlmodel import AutoString, Field, Index, Relationship

from src.models.base import BaseTable
from src.models.skills import SkillAccessor

if TYPE_CHECKING:
    from src.models.attributes import CharacterAttributes
    from src.models.cohort import Cohort
    from src.models.player import Player
    from src.models.skills import CharacterSkill
    from src.models.transaction import LedgerTransaction


class CharacterStatus(StrEnum):
    """Lifecycle status of a character."""

    ACTIVE = "active"
    RETIRED = "retired"
    DECEASED = "deceased"


class CharacterClass(StrEnum):
    """Supported character classes for initial registration."""

    ENVOY = "Envoy"
    MECHANIC = "Mechanic"
    MYSTIC = "Mystic"
    OPERATIVE = "Operative"
    SOLARIAN = "Solarian"
    SOLDIER = "Soldier"
    WITCHWARPER = "Witchwarper"


class Character(BaseTable, table=True):
    """Represents a player character."""

    __table_args__ = (
        CheckConstraint("credits >= 0", name="ck_characters_credits_nonnegative"),
        CheckConstraint("downtime >= 0", name="ck_characters_downtime_nonnegative"),
        CheckConstraint("upbs >= 0", name="ck_characters_upbs_nonnegative"),
        Index(
            "idx_one_active_character_per_player",
            "player_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    player_id: UUID = Field(foreign_key="players.id", index=True, nullable=False)
    cohort_id: UUID = Field(foreign_key="cohorts.id", index=True, nullable=False)

    name: str = Field(index=True, nullable=False)
    class_name: CharacterClass | None = Field(default=None, sa_type=AutoString)
    species: str | None = None
    foundry_actor_id: str | None = Field(default=None, unique=True)
    foundry_statistics: dict[str, Any] | None = Field(default=None, sa_type=JSONB(none_as_null=True))
    foundry_folder_move_pending: bool = False
    foundry_folder_move_attempt_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    foundry_folder_move_error: str | None = None
    ledger_thread_id: int | None = Field(default=None, sa_type=BigInteger, unique=True)
    ledger_last_attempt_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    credits: int = Field(default=0, nullable=False)
    downtime: int = Field(default=0, nullable=False)
    upbs: int = Field(default=0, nullable=False)

    # sa_type=AutoString stores as string in Postgres, validates as StrEnum in Python
    status: CharacterStatus = Field(default=CharacterStatus.ACTIVE, sa_type=AutoString, nullable=False)

    # Relationships (quoted strings avoid runtime NameError from TYPE_CHECKING)
    player: Mapped[Player] = Relationship(back_populates="characters")
    cohort: Mapped[Cohort] = Relationship(back_populates="characters")
    attributes: Mapped[CharacterAttributes] = Relationship(back_populates="character")
    skill_entries: Mapped[list[CharacterSkill]] = Relationship(back_populates="character")
    transactions: Mapped[list[LedgerTransaction]] = Relationship(back_populates="character")

    @property
    def level(self) -> int:
        """Derived dynamically from the cohort."""
        return self.cohort.level if self.cohort else 1

    @property
    def skills(self) -> SkillAccessor:
        """Enables character.skills.athletics.bonus syntax."""
        return SkillAccessor(self)

    def roll_skill(self, skill_name: str) -> tuple[int, int, int]:
        """Rolls a d20 check, returning (d20_roll, skill_bonus, total)."""
        skill = self.skills[skill_name]
        d20 = random.randint(1, 20)
        return d20, skill.bonus, d20 + skill.bonus
