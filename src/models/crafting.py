"""Persistent item crafting projects."""

from uuid import UUID

from sqlmodel import Field

from src.models.base import BaseTable


class CraftingProject(BaseTable, table=True):
    """Snapshot the price and progress for one catalog item."""

    character_id: UUID = Field(foreign_key="characters.id", index=True)
    item_ref: str
    item_name: str
    price: int
    setup_days: int
    check_result: str
    extra_days: int = 0
    upbs_spent: int = 0
    status: str
    delivery_id: UUID | None = Field(default=None, foreign_key="inventory_deliveries.id", unique=True)
