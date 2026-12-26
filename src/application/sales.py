"""Quote live inventory and settle completed sales."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlmodel import col, select

from src.application import ledger, shop_catalog
from src.application.campaign_access import lock_member
from src.integrations.foundry import FoundryClientError
from src.models.character import Character
from src.models.foundry_compendium import FoundryCompendiumItem
from src.models.inventory_delivery import InventoryDelivery
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.integrations.foundry.client import Inventory
    from src.integrations.foundry.models import Item


@dataclass(frozen=True)
class SaleQuote:
    """The exact stack and price the seller reviewed."""

    character_id: UUID
    actor_id: str
    item_id: str
    name: str
    catalog_uuid: str
    quantity: int
    unit_price: int

    @property
    def payout(self) -> int:
        """Round down once for the entire stack."""
        return self.quantity * self.unit_price // 2


async def catalog_entry(session: AsyncSession, item: Item) -> FoundryCompendiumItem:
    """Resolve legacy items only when their metadata identifies a single listing."""
    if item.source_uuid:
        entry = await shop_catalog.get_item(session, item.source_uuid)
        if entry is not None and entry.item_type == item.type:
            return entry
    else:
        candidates = await session.exec(
            select(FoundryCompendiumItem).where(
                col(FoundryCompendiumItem.listed),
                FoundryCompendiumItem.name == item.name,
                FoundryCompendiumItem.item_type == item.type,
                FoundryCompendiumItem.level == item.level,
                FoundryCompendiumItem.rarity == item.rarity,
            )
        )
        matches = [candidate for candidate in candidates if candidate.price == item.price]
        if len(matches) == 1:
            return matches[0]
    raise ledger.LedgerError("This item needs a unique match in the Shop Catalog.")


async def quote(session: AsyncSession, inventory: Inventory, discord_id: int, item_id: str, quantity: int) -> SaleQuote:
    """Check ownership and quantity against Foundry before pricing a sale."""
    character = await ledger.active_character(session, discord_id)
    if not character.foundry_actor_id:
        raise ledger.LedgerError("Your character needs a linked Foundry actor.")
    if not 1 <= quantity <= ledger.MAX_BALANCE:
        raise ledger.LedgerError("Enter a valid sale quantity.")
    try:
        item = await inventory.get(character.foundry_actor_id, item_id)
    except FoundryClientError as exc:
        raise ledger.LedgerError("Could not verify this item in Foundry. Check /inventory view and try again.") from exc
    if item.id != item_id or item.uuid != f"Actor.{character.foundry_actor_id}.Item.{item_id}":
        raise ledger.LedgerError("Foundry returned a different item.")
    if item.quantity is None or item.quantity < quantity:
        raise ledger.LedgerError("Foundry could not confirm that many copies in your inventory.")
    entry = await catalog_entry(session, item)
    try:
        price = shop_catalog.unit_price_credits(entry.price)
    except shop_catalog.CatalogPriceError as exc:
        raise ledger.LedgerError(str(exc)) from exc
    offered = SaleQuote(character.id, character.foundry_actor_id, item.id, item.name, entry.uuid, quantity, price)
    if not 1 <= offered.payout <= ledger.MAX_BALANCE - character.credits:
        raise ledger.LedgerError("The sale must pay at least one credit and fit your balance limit.")
    return offered


async def confirm(
    session: AsyncSession,
    inventory: Inventory,
    discord_id: int,
    interaction_id: int,
    offered: SaleQuote,
    comment: str | None,
) -> InventoryDelivery | None:
    """Recheck the offer and queue one removal per confirmation."""
    await lock_member(session, discord_id)
    existing = await session.exec(
        select(InventoryDelivery.id).where(InventoryDelivery.interaction_id == interaction_id)
    )
    if existing.first() is not None:
        return None
    current = await quote(session, inventory, discord_id, offered.item_id, offered.quantity)
    if current != offered:
        raise ledger.LedgerError("The item, destination or price changed. Run /sell again.")
    pending = await session.exec(
        select(InventoryDelivery.id).where(
            InventoryDelivery.character_id == offered.character_id,
            InventoryDelivery.kind == "remove_item",
            InventoryDelivery.item_ref == offered.item_id,
            col(InventoryDelivery.status).not_in(("failed", "completed")),
        )
    )
    if pending.first() is not None:
        raise ledger.LedgerError("A removal is already pending for this item.")
    delivery = InventoryDelivery(
        character_id=offered.character_id,
        actor_id=offered.actor_id,
        interaction_id=interaction_id,
        requested_by=discord_id,
        kind="remove_item",
        item_ref=offered.item_id,
        item_name=offered.name,
        quantity=offered.quantity,
        note=comment,
        sale_credits=offered.payout,
    )
    session.add(delivery)
    await session.commit()
    return delivery


async def settle(session: AsyncSession, delivery: InventoryDelivery) -> None:
    """Pay the original character in the same transaction as terminal delivery status."""
    if delivery.sale_credits is None or delivery.status != "completed":
        return
    await lock_member(session, delivery.requested_by)
    character = await session.get(Character, delivery.character_id)
    assert character is not None
    if character.credits + delivery.sale_credits > ledger.MAX_BALANCE:
        raise ledger.LedgerError("Sale payout exceeds the credit limit.")
    character.credits += delivery.sale_credits
    session.add(
        LedgerTransaction(
            character_id=character.id,
            resource=ResourceType.CREDITS,
            amount=delivery.sale_credits,
            transaction_type=TransactionType.SALE,
            description=f"Sold {delivery.quantity} x {(delivery.item_name or delivery.item_ref)[:150]}",
            user_notes=delivery.note,
            authorizer_discord_id=delivery.requested_by,
            interaction_id=delivery.interaction_id,
        )
    )
