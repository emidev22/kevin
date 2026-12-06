"""Campaign Cycle database models."""

import enum
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import BigInteger, UniqueConstraint
from sqlalchemy.orm import Mapped
from sqlmodel import Field, Relationship

from src.models.base import BaseTable

if TYPE_CHECKING:
    from src.models.cohort import CohortMilestone


class CycleStatus(enum.StrEnum):
    """Lifecycle phases of a West Marches operational cycle."""

    INTAKE = "intake"  # Availability submission & mission pitching open
    ACTIVE = "active"  # Table rosters locked; sessions executing
    WRAPUP = "wrapup"  # AARs & salary escrow pending; milestone review
    COMPLETED = "completed"  # Cycle closed and archived


class Cycle(BaseTable, table=True):
    """Represents a structured monthly phase of the campaign."""

    number: int = Field(unique=True, index=True, nullable=False, description="Sequential cycle counter (1, 2, ...)")
    title: str | None = Field(default=None, description="Optional narrative title")
    status: CycleStatus = Field(default=CycleStatus.INTAKE, index=True, nullable=False)

    started_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        nullable=False,
    )
    ended_at: datetime | None = Field(default=None)
    coordinator_notes: str | None = Field(default=None)
    start_date: date | None = Field(default=None)
    end_date: date | None = Field(default=None)
    rules: str | None = Field(default=None)
    announcement_id: int | None = Field(default=None, sa_type=BigInteger)

    # Relationships
    milestones: Mapped[list[CohortMilestone]] = Relationship(back_populates="cycle")


class CycleInterest(BaseTable, table=True):
    """A registered player's interest in participating during a cycle."""

    __table_args__ = (UniqueConstraint("cycle_id", "player_id", name="uq_cycle_interest_player"),)

    cycle_id: UUID = Field(foreign_key="cycles.id", index=True, nullable=False)
    player_id: UUID = Field(foreign_key="players.id", index=True, nullable=False)
