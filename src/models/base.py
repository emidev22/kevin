"""Base model providing common entity fields and automatic plural table naming."""

import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.orm import declared_attr
from sqlmodel import Field, SQLModel


def to_snake_plural(name: str) -> str:
    """Converts 'CohortMilestone' -> 'cohort_milestones'."""
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()
    return snake if snake.endswith("s") else f"{snake}s"


class BaseTable(SQLModel):
    """Abstract base model providing UUID primary key, timestamps, and automatic table names."""

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        nullable=False,
        description="Unique identifier (UUIDv4).",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        nullable=False,
        description="UTC timestamp of record creation.",
    )

    @declared_attr.directive
    @classmethod
    def __tablename__(cls) -> str:  # pyright: ignore[reportIncompatibleMethodOverride, reportIncompatibleVariableOverride]
        """Automatically generates plural snake_case table names."""
        return to_snake_plural(cls.__name__)
