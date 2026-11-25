"""Transaction database model for campaign resources."""

import enum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import BigInteger
from sqlalchemy.orm import Mapped, relationship
from sqlmodel import AutoString, Field, Index, Relationship

from src.models.base import BaseTable

if TYPE_CHECKING:
    from src.models.character import Character
    from src.models.turn import Turn


class ResourceType(enum.StrEnum):
    """Resources tracked in the campaign."""

    CREDITS = "credits"
    DOWNTIME = "downtime"
    UPBS = "upbs"


class TransactionType(enum.StrEnum):
    """Event classification tag for economy auditing."""

    GAIN = "gain"
    SPEND = "spend"
    SALARY = "salary"  # Monthly turn salary
    LOOT = "loot"  # Mission loot payout
    TRANSFER = "transfer"  # Player-to-player transfer (+/-)
    DOWNTIME = "downtime"  # Spent during downtime
    MANUAL = "manual"  # GM manual adjustment


class LedgerTransaction(BaseTable, table=True):
    """Immutable ledger entry for a campaign resource."""

    __table_args__ = (
        Index("idx_char_resource_turn", "character_id", "resource", "turn_id"),
        Index("uq_ledger_interaction_character", "interaction_id", "character_id", unique=True),
    )

    character_id: UUID = Field(foreign_key="characters.id", index=True, nullable=False)
    turn_id: UUID | None = Field(default=None, foreign_key="turns.id", index=True)
    interaction_id: int | None = Field(default=None, sa_type=BigInteger)

    resource: ResourceType = Field(default=ResourceType.CREDITS, sa_type=AutoString, index=True, nullable=False)
    amount: int = Field(nullable=False, description="+/- amount")

    transaction_type: TransactionType = Field(sa_type=AutoString, nullable=False)
    description: str = Field(nullable=False, description="System context (e.g. 'Turn 4 Salary', 'Bought Medpatch')")
    user_notes: str | None = Field(default=None, description="Player/GM roleplay note (added via modal or reply)")

    # Audit & Discord Linking
    authorizer_discord_id: int = Field(sa_type=BigInteger, nullable=False)
    originating_message_url: str | None = Field(default=None, description="Jump link to command")
    ledger_message_id: int | None = Field(
        default=None, sa_type=BigInteger, index=True, description="Receipt post ID in thread"
    )

    # Relationships
    character: Mapped[Character] = Relationship(back_populates="transactions")
    turn: Mapped[Turn | None] = Relationship(sa_relationship=relationship("Turn"))
