"""Cohort and milestone progression database models."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint
from sqlalchemy.orm import Mapped
from sqlmodel import Field, Relationship

from src.models.base import BaseTable

if TYPE_CHECKING:
    from src.models.character import Character
    from src.models.turn import Turn
MAX_LEVEL = 20  # Maximum milestone level for a cohort


class Cohort(BaseTable, table=True):
    """Milestone progression group governing character levels across the campaign."""

    __table_args__ = (CheckConstraint(f"level BETWEEN 1 AND {MAX_LEVEL}", name="ck_cohorts_level_range"),)

    name: str = Field(unique=True, index=True, nullable=False)
    level: int = Field(default=1, nullable=False, description="Milestone character level (1-15)")
    description: str | None = Field(default=None)

    # Relationships
    milestones: Mapped[list[CohortMilestone]] = Relationship(back_populates="cohort")
    characters: Mapped[list[Character]] = Relationship(back_populates="cohort")


class CohortMilestone(BaseTable, table=True):
    """Historical record of when a cohort advanced in level."""

    __table_args__ = (
        CheckConstraint(f"reached_level BETWEEN 1 AND {MAX_LEVEL}", name="ck_cohort_milestones_level_range"),
    )

    turn_id: UUID = Field(foreign_key="turns.id", index=True, nullable=False)
    cohort_id: UUID = Field(foreign_key="cohorts.id", index=True, nullable=False)
    reached_level: int = Field(nullable=False, description="Milestone level achieved")
    leveled_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    turn: Mapped[Turn] = Relationship(back_populates="milestones")
    cohort: Mapped[Cohort] = Relationship(back_populates="milestones")
