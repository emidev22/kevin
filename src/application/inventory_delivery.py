"""Persist inventory intent and reconcile it with Starforge."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from sqlmodel import col, select

from src.application import crafting, purchases, sales, shop_catalog
from src.application.campaign_access import lock_member
from src.application.ledger import active_character
from src.config import settings
from src.integrations.foundry import APIError, FoundryClientError
from src.integrations.foundry.models import AddItem, RemoveItem
from src.models.inventory_delivery import InventoryDelivery

if TYPE_CHECKING:
    from uuid import UUID

    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.integrations.foundry.client import Inventory

TERMINAL_STATUSES = ("completed", "failed")


class DeliveryError(ValueError):
    """An inventory request was rejected before being saved."""


def require_campaign_guild(guild_id: int | None) -> None:
    """Allow inventory changes from the campaign server."""
    if guild_id is None or guild_id != settings.DISCORD_GUILD_ID:
        raise DeliveryError("Use this command in the campaign server.")


async def recent_deliveries(session: AsyncSession, character_id: UUID, *, limit: int = 6) -> list[InventoryDelivery]:
    """Return a character's most recent inventory requests."""
    result = await session.exec(
        select(InventoryDelivery)
        .where(InventoryDelivery.character_id == character_id)
        .order_by(col(InventoryDelivery.created_at).desc())
        .limit(limit)
    )
    return list(result.all())


async def request(
    session: AsyncSession,
    *,
    author_id: int,
    owner_id: int,
    guild_id: int | None,
    interaction_id: int,
    kind: Literal["add_item", "remove_item"],
    item_ref: str,
    quantity: int,
    note: str | None,
) -> InventoryDelivery:
    """Save one authorized Discord request before calling Foundry."""
    require_campaign_guild(guild_id)
    await lock_member(session, owner_id)
    existing = (
        await session.exec(select(InventoryDelivery).where(InventoryDelivery.interaction_id == interaction_id))
    ).one_or_none()
    if existing is not None:
        return existing

    item_name = None
    if kind == "add_item":
        item = await shop_catalog.get_selected_item(session, item_ref)
        if item is None:
            raise DeliveryError("Select a listed item from the Shop Catalog.")
        item_ref = item.uuid
        item_name = item.name
        AddItem(type=kind, item_uuid=item_ref, quantity=quantity, note=note)
    else:
        RemoveItem(type=kind, item_id=item_ref, quantity=quantity, note=note)

    character = await active_character(session, owner_id)
    if not character.foundry_actor_id:
        raise DeliveryError("That character does not have a linked Foundry actor.")
    delivery = InventoryDelivery(
        character_id=character.id,
        actor_id=character.foundry_actor_id,
        interaction_id=interaction_id,
        requested_by=author_id,
        kind=kind,
        item_ref=item_ref,
        item_name=item_name,
        quantity=quantity,
        note=note,
    )
    session.add(delivery)
    await session.commit()
    return delivery


async def reconcile(
    session: AsyncSession, delivery_id: UUID, inventory: Inventory, *, checked_before: datetime | None = None
) -> InventoryDelivery | None:
    """Queue a saved request or refresh its outcome, serializing concurrent retries."""
    delivery = (
        await session.exec(
            select(InventoryDelivery).where(InventoryDelivery.id == delivery_id).with_for_update(skip_locked=True)
        )
    ).one_or_none()
    if delivery is None or delivery.status in TERMINAL_STATUSES:
        return delivery
    if (
        checked_before is not None
        and delivery.last_checked_at is not None
        and delivery.last_checked_at >= checked_before
    ):
        return delivery

    remote_id = str(delivery.id)
    delivery.last_checked_at = datetime.now(UTC)
    try:
        if delivery.status != "requested":
            operation = await inventory.operation(delivery.actor_id, remote_id)
        elif delivery.kind == "add_item":
            operation = await inventory.queue_add(
                delivery.actor_id,
                item_uuid=delivery.item_ref,
                quantity=delivery.quantity,
                operation_id=remote_id,
                note=delivery.note,
            )
        else:
            operation = await inventory.queue_remove(
                delivery.actor_id,
                item_id=delivery.item_ref,
                quantity=delivery.quantity,
                operation_id=remote_id,
                note=delivery.note,
            )
    except APIError as exc:
        delivery.last_error = f"Starforge HTTP {exc.status_code} ({exc.code})"
    except FoundryClientError:
        delivery.last_error = "Could not verify the operation with Starforge."
    else:
        if (
            operation.id != remote_id
            or operation.type != delivery.kind
            or (operation.item_uuid if delivery.kind == "add_item" else operation.item_id) != delivery.item_ref
            or operation.quantity != delivery.quantity
            or operation.note != delivery.note
        ):
            delivery.last_error = "Starforge returned a different operation. GM review required."
        else:
            delivery.status = operation.status
            if operation.item_name:
                delivery.item_name = operation.item_name
            delivery.last_error = operation.error
            if delivery.status in TERMINAL_STATUSES:
                if delivery.sale_credits is not None:
                    await sales.settle(session, delivery)
                else:
                    await crafting.settle_delivery(session, delivery)
                    await purchases.refund_failed_delivery(session, delivery)
    await session.commit()
    return delivery


async def due_deliveries(session: AsyncSession, before: datetime) -> list[UUID]:
    """Return a bounded batch of the oldest unchecked or due requests."""
    checked = col(InventoryDelivery.last_checked_at)
    return list(
        (
            await session.exec(
                select(InventoryDelivery.id)
                .where(col(InventoryDelivery.status).not_in(TERMINAL_STATUSES))
                .where(checked.is_(None) | (checked <= before))
                .order_by(checked.asc().nulls_first(), col(InventoryDelivery.created_at))
                .limit(10)
            )
        ).all()
    )
