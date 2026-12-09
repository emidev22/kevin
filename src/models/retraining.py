"""Persistent downtime retraining requests."""

from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, Index, text
from sqlmodel import Field

from src.models.base import BaseTable

OPEN_RETRAINING = "status = 'pending'"


class RetrainingProject(BaseTable, table=True):
    """One proposed change to a character's Foundry sheet."""

    __table_args__ = (
        Index("uq_open_retraining_character", "character_id", unique=True, postgresql_where=text(OPEN_RETRAINING)),
        CheckConstraint("days_required > 0", name="ck_retraining_positive_cost"),
        CheckConstraint("days_spent BETWEEN 0 AND days_required", name="ck_retraining_progress"),
    )

    character_id: UUID = Field(foreign_key="characters.id", index=True)
    change: str
    days_required: int
    days_spent: int = 0
    status: str = "pending"
    request_channel_id: int | None = Field(default=None, sa_type=BigInteger)
    request_message_id: int | None = Field(default=None, sa_type=BigInteger)
