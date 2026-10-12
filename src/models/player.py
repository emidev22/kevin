"""Player database model."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel


class Player(SQLModel, table=True):
    """Represents a campaign player linked to a Discord user."""

    __tablename__ = "players"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    discord_id: int = Field(unique=True, index=True)
    player_name: str
    credits: int = Field(default=0)  # Cached scalar balance
    ledger_thread_id: int | None = Field(default=None, unique=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
