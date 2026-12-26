"""Durable Kevin requests for changes to Foundry inventories."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Text
from sqlmodel import Field

from src.models.base import BaseTable


class InventoryDelivery(BaseTable, table=True):
    """One request and its latest observed Starforge outcome."""

    __tablename__ = "inventory_deliveries"  # pyright: ignore[reportAssignmentType]
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_inventory_deliveries_quantity"),
        CheckConstraint("kind IN ('add_item', 'remove_item')", name="ck_inventory_deliveries_kind"),
        CheckConstraint(
            "status IN ('requested', 'pending', 'executing', 'completed', 'failed')",
            name="ck_inventory_deliveries_status",
        ),
    )

    character_id: UUID = Field(foreign_key="characters.id", index=True)
    actor_id: str
    interaction_id: int = Field(sa_type=BigInteger, unique=True)
    requested_by: int = Field(sa_type=BigInteger)
    kind: str
    item_ref: str = Field(sa_type=Text)
    item_name: str | None = Field(default=None, sa_type=Text)
    quantity: int = Field(sa_type=BigInteger)
    note: str | None = Field(default=None, sa_type=Text)
    purchase_downtime: int = 0
    sale_credits: int | None = None
    status: str = "requested"
    last_checked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    last_error: str | None = Field(default=None, sa_type=Text)
    ledger_message_id: int | None = Field(default=None, sa_type=BigInteger)
    ledger_status: str | None = None
    ledger_checked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
