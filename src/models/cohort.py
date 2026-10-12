"""Cohort and milestone progression database models."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlmodel import Field, Relationship

from src.models.base import BaseTable

if TYPE_CHECKING:
    from src.models.character import Character
    from src.models.turn import Turn


class Cohort(BaseTable, table=True):
    """Milestone progression group governing character levels across the campaign."""

    name: str = Field(unique=True, index=True, nullable=False)
    level: int = Field(default=1, nullable=False, description="Milestone character level (1-15)")
    description: str | None = Field(default=None)

    # Relationships
    milestones: list[CohortMilestone] = Relationship(back_populates="cohort")
    characters: list[Character] = Relationship(back_populates="cohort")  # 👈 ADD THIS LINE


class CohortMilestone(BaseTable, table=True):
    """Historical record of when a cohort advanced in level."""

    turn_id: UUID = Field(foreign_key="turns.id", index=True, nullable=False)
    cohort_id: UUID = Field(foreign_key="cohorts.id", index=True, nullable=False)
    reached_level: int = Field(nullable=False, description="Milestone level achieved")
    leveled_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    turn: Turn = Relationship(back_populates="milestones")
    cohort: Cohort = Relationship(back_populates="milestones")
