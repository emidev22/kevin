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
    from src.models.cycle import Cycle


class ResourceType(enum.StrEnum):
    """Resources tracked in the campaign."""

    CREDITS = "credits"
    DOWNTIME = "downtime"
    UPBS = "upbs"


class TransactionType(enum.StrEnum):
    """Event classification tag for economy auditing."""

    GAIN = "gain"
    SPEND = "spend"
    PURCHASE = "purchase"
    SALE = "sale"
    SALARY = "salary"  # Monthly cycle salary
    LOOT = "loot"  # Mission loot payout
    TRANSFER = "transfer"  # Player-to-player transfer (+/-)
    DOWNTIME = "downtime"  # Spent during downtime
    MANUAL = "manual"  # GM manual adjustment
    ACTIVITY = "activity"  # Nonfinancial campaign activity


class LedgerTransaction(BaseTable, table=True):
    """Immutable ledger entry for a campaign resource."""

    __table_args__ = (
        Index("idx_char_resource_cycle", "character_id", "resource", "cycle_id"),
        Index("uq_ledger_interaction_character", "interaction_id", "character_id", unique=True),
    )

    character_id: UUID = Field(foreign_key="characters.id", index=True, nullable=False)
    cycle_id: UUID | None = Field(default=None, foreign_key="cycles.id", index=True)
    interaction_id: int | None = Field(default=None, sa_type=BigInteger)

    resource: ResourceType = Field(default=ResourceType.CREDITS, sa_type=AutoString, index=True, nullable=False)
    amount: int = Field(nullable=False, description="+/- amount")

    transaction_type: TransactionType = Field(sa_type=AutoString, nullable=False)
    description: str = Field(nullable=False, description="System context (e.g. 'Cycle 4 Salary', 'Bought Medpatch')")
    user_notes: str | None = Field(default=None, description="Player/GM roleplay note (added via modal or reply)")

    # Audit & Discord Linking
    authorizer_discord_id: int = Field(sa_type=BigInteger, nullable=False)
    originating_message_url: str | None = Field(default=None, description="Jump link to command")
    ledger_message_id: int | None = Field(
        default=None, sa_type=BigInteger, index=True, description="Receipt post ID in thread"
    )

    # Relationships
    character: Mapped[Character] = Relationship(back_populates="transactions")
    cycle: Mapped[Cycle | None] = Relationship(sa_relationship=relationship("Cycle"))


class PendingPayment(BaseTable, table=True):
    """A confirmed payout waiting for enough room in a character balance."""

    character_id: UUID = Field(foreign_key="characters.id", index=True)
    resource: ResourceType = Field(sa_type=AutoString)
    amount: int
    transaction_type: TransactionType = Field(sa_type=AutoString)
    description: str
    user_notes: str | None = None
    authorizer_discord_id: int = Field(sa_type=BigInteger)
    interaction_id: int | None = Field(default=None, sa_type=BigInteger)
