"""Attempt immediate handoff of saved inventory requests to Starforge."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.application import inventory_delivery
from src.config import settings
from src.database import async_session_maker
from src.integrations.foundry import FoundryClient
from src.utils import log

if TYPE_CHECKING:
    from uuid import UUID

    from src.models.inventory_delivery import InventoryDelivery


async def handoff_delivery(delivery_id: UUID) -> InventoryDelivery | None:
    """Try a committed request once and leave failed handoffs for background retry."""
    if not settings.FOUNDRY_MIDDLEWARE_URL:
        return None
    try:
        async with (
            FoundryClient(settings.FOUNDRY_MIDDLEWARE_URL, settings.FOUNDRY_API_KEY.get_secret_value()) as client,
            async_session_maker() as session,
        ):
            return await inventory_delivery.reconcile(session, delivery_id, client.inventory)
    except Exception as exc:
        log.warning("Inventory delivery {} handoff deferred ({})", delivery_id, type(exc).__name__)
        return None
