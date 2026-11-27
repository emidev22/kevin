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
    from src.models.cycle import Cycle

MIN_LEVEL = 1
MAX_LEVEL = 20


class Cohort(BaseTable, table=True):
    """Milestone progression group governing character levels across the campaign."""

    __table_args__ = (CheckConstraint(f"level BETWEEN {MIN_LEVEL} AND {MAX_LEVEL}", name="ck_cohorts_level_range"),)

    name: str = Field(unique=True, index=True, nullable=False)
    level: int = Field(
        default=MIN_LEVEL,
        nullable=False,
        description=f"Milestone character level ({MIN_LEVEL}-{MAX_LEVEL})",
    )
    description: str | None = Field(default=None)

    # Relationships
    milestones: Mapped[list[CohortMilestone]] = Relationship(back_populates="cohort")
    characters: Mapped[list[Character]] = Relationship(back_populates="cohort")


class CohortMilestone(BaseTable, table=True):
    """Historical record of when a cohort advanced in level."""

    __table_args__ = (
        CheckConstraint(
            f"reached_level BETWEEN {MIN_LEVEL} AND {MAX_LEVEL}",
            name="ck_cohort_milestones_level_range",
        ),
    )

    cycle_id: UUID = Field(foreign_key="cycles.id", index=True, nullable=False)
    cohort_id: UUID = Field(foreign_key="cohorts.id", index=True, nullable=False)
    reached_level: int = Field(nullable=False, description="Milestone level achieved")
    leveled_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    cycle: Mapped[Cycle] = Relationship(back_populates="milestones")
    cohort: Mapped[Cohort] = Relationship(back_populates="milestones")
