"""Quote catalog purchases and account for their Foundry delivery."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlmodel import select

from src.application import ledger, shop_catalog
from src.application.campaign_access import lock_member
from src.models.character import Character
from src.models.inventory_delivery import InventoryDelivery
from src.models.player import Player
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.models.foundry_compendium import FoundryCompendiumItem


@dataclass(frozen=True)
class PurchaseQuote:
    """Price, item, and destination reviewed by the buyer."""

    character_id: UUID
    actor_id: str
    item_ref: str
    item_name: str
    quantity: int
    unit_price: int
    rarity: str

    @property
    def total(self) -> int:
        """Total price in campaign credits."""
        return self.quantity * self.unit_price

    @property
    def downtime(self) -> int:
        """Charge downtime once per order for uncommon and rare items."""
        return int(self.rarity in {"uncommon", "rare"})


def check_availability(item: FoundryCompendiumItem, character: Character) -> None:
    """Check the campaign level limit and require a known rarity."""
    if (item.level if item.level is not None else 0) > character.level:
        raise ledger.LedgerError("Choose an item at or below your character's level.")
    if item.rarity not in {"common", "uncommon", "rare", "unique"}:
        raise ledger.LedgerError("The item's rarity is unavailable. Refresh the Foundry catalog before buying it.")


async def quote(session: AsyncSession, character: Character, *, item_choice: str, quantity: int) -> PurchaseQuote:
    """Resolve a listed item without making a ledger or inventory change."""
    if not character.foundry_actor_id:
        raise ledger.LedgerError("Your character needs a linked Foundry actor.")
    if not 1 <= quantity <= ledger.MAX_BALANCE:
        raise ledger.LedgerError("Enter a valid purchase quantity.")
    item = await shop_catalog.get_selected_item(session, item_choice)
    if item is None:
        raise ledger.LedgerError("Choose an item from the Foundry catalog.")
    check_availability(item, character)
    try:
        price = shop_catalog.unit_price_credits(item.price)
    except shop_catalog.CatalogPriceError as exc:
        raise ledger.LedgerError(str(exc)) from exc
    assert item.rarity is not None
    offered = PurchaseQuote(
        character.id, character.foundry_actor_id, item.uuid, item.name, quantity, price, item.rarity
    )
    if offered.total > ledger.MAX_BALANCE:
        raise ledger.LedgerError("The total price exceeds the supported range.")
    return offered


async def confirm(
    session: AsyncSession, *, discord_id: int, interaction_id: int, offered: PurchaseQuote, comment: str | None
) -> InventoryDelivery | None:
    """Charge the purchase and save a delivery together once per confirmation."""
    await lock_member(session, discord_id)
    existing = await session.exec(
        select(InventoryDelivery.id).where(InventoryDelivery.interaction_id == interaction_id)
    )
    if existing.first() is not None:
        return None
    character = await ledger.active_character(session, discord_id)
    current = await quote(session, character, item_choice=offered.item_ref, quantity=offered.quantity)
    if offered != current:
        raise ledger.LedgerError("The catalog entry or destination changed. Run /buy for a new quote.")
    if character.credits < offered.total:
        raise ledger.LedgerError(f"You need {offered.total:,} credits to buy this item.")
    if character.downtime < offered.downtime:
        raise ledger.LedgerError(f"You need {offered.downtime} DT for this purchase.")

    delivery = InventoryDelivery(
        character_id=character.id,
        actor_id=offered.actor_id,
        interaction_id=interaction_id,
        requested_by=discord_id,
        kind="add_item",
        item_ref=offered.item_ref,
        item_name=offered.item_name,
        quantity=offered.quantity,
        note=comment,
        purchase_downtime=offered.downtime,
    )
    session.add(delivery)
    for resource, amount in ((ResourceType.CREDITS, offered.total), (ResourceType.DOWNTIME, offered.downtime)):
        if not amount:
            continue
        setattr(character, resource.value, ledger.balance(character, resource) - amount)
        session.add(
            LedgerTransaction(
                character_id=character.id,
                resource=resource,
                amount=-amount,
                transaction_type=TransactionType.PURCHASE,
                description=f"Bought {offered.quantity} x {offered.item_name[:150]}",
                user_notes=comment,
                authorizer_discord_id=discord_id,
                interaction_id=interaction_id if resource == ResourceType.CREDITS else None,
            )
        )
    await session.commit()
    return delivery


async def refund_failed_delivery(session: AsyncSession, delivery: InventoryDelivery) -> None:
    """Reverse purchase charges while the delivery row is locked for reconciliation."""
    if delivery.status != "failed":
        return
    debit = (
        await session.exec(
            select(LedgerTransaction).where(
                LedgerTransaction.interaction_id == delivery.interaction_id,
                LedgerTransaction.character_id == delivery.character_id,
                LedgerTransaction.resource == ResourceType.CREDITS,
                LedgerTransaction.transaction_type == TransactionType.PURCHASE,
                LedgerTransaction.amount < 0,
            )
        )
    ).first()
    if debit is None and not delivery.purchase_downtime:
        return
    owner_id = (
        await session.exec(select(Player.discord_id).join(Character).where(Character.id == delivery.character_id))
    ).one()
    await lock_member(session, owner_id)
    character = await session.get(Character, delivery.character_id)
    assert character is not None
    for resource, amount in (
        (ResourceType.CREDITS, -debit.amount if debit is not None else 0),
        (ResourceType.DOWNTIME, delivery.purchase_downtime),
    ):
        if not amount:
            continue
        balance = ledger.balance(character, resource) + amount
        if balance > ledger.MAX_BALANCE:
            raise ledger.LedgerError(f"The purchase refund would exceed the supported {resource.value} balance.")
        setattr(character, resource.value, balance)
        session.add(
            LedgerTransaction(
                character_id=character.id,
                resource=resource,
                amount=amount,
                transaction_type=TransactionType.GAIN,
                description=f"Purchase refund · {delivery.item_name or delivery.item_ref}",
                user_notes=f"Foundry delivery {delivery.id} failed.",
                authorizer_discord_id=owner_id,
            )
        )
