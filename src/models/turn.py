"""Campaign Turn database models."""

import enum
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy.orm import Mapped
from sqlmodel import Field, Relationship

from src.models.base import BaseTable

if TYPE_CHECKING:
    from src.models.cohort import CohortMilestone


class TurnStatus(enum.StrEnum):
    """Lifecycle phases of a West Marches operational turn."""

    INTAKE = "intake"  # Availability submission & mission pitching open
    ACTIVE = "active"  # Table rosters locked; sessions executing
    WRAPUP = "wrapup"  # AARs & salary escrow pending; milestone review
    COMPLETED = "completed"  # Turn closed and archived


class Turn(BaseTable, table=True):
    """Represents a structured monthly operational cycle (~30 turns total)."""

    number: int = Field(unique=True, index=True, nullable=False, description="Sequential turn counter (1, 2, ...)")
    title: str | None = Field(default=None, description="Optional narrative title")
    status: TurnStatus = Field(default=TurnStatus.INTAKE, index=True, nullable=False)

    started_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        nullable=False,
    )
    ended_at: datetime | None = Field(default=None)
    coordinator_notes: str | None = Field(default=None)

    # Relationships
    milestones: Mapped[list[CohortMilestone]] = Relationship(back_populates="turn")
