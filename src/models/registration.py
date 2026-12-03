"""Persistent registration applications and Foundry setup identifiers."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, Text
from sqlmodel import Field

from src.models.base import BaseTable


class Registration(BaseTable, table=True):
    """A Discord member's application and its provisioning state."""

    discord_id: int = Field(sa_type=BigInteger, index=True)
    name: str
    is_character: bool = False
    character_id: UUID | None = Field(default=None, foreign_key="characters.id", unique=True)
    state: str = "pending"
    reviewer_id: int | None = Field(default=None, sa_type=BigInteger)
    reason: str | None = None
    foundry_user_id: str | None = None
    foundry_folder_id: str | None = None
    foundry_actor_id: str | None = None
    provisioned: bool = False
    provision_attempts: int = 0
    provision_last_attempt_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    provision_error: str | None = Field(default=None, sa_type=Text)
