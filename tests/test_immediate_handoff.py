"""Check purchase and crafting hand off committed deliveries immediately."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.views.discord.cogs import crafting, shopping


def session_factory():
    session = MagicMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return session


def interaction():
    result = MagicMock()
    result.response.defer = AsyncMock()
    result.edit_original_response = AsyncMock()
    return result


@pytest.mark.asyncio
async def test_purchase_confirmation_hands_off_delivery(monkeypatch):
    delivery_id = uuid4()
    offered = SimpleNamespace(item_name="Item", quantity=1, total=10, downtime=0)
    view = shopping.BuyConfirmation(SimpleNamespace(user=SimpleNamespace(id=1), guild_id=2, id=3), offered, None)
    monkeypatch.setattr(shopping, "async_session_maker", session_factory)
    monkeypatch.setattr(shopping.purchases, "confirm", AsyncMock(return_value=SimpleNamespace(id=delivery_id)))
    handoff = AsyncMock()
    monkeypatch.setattr(shopping, "handoff_delivery", handoff)
    await view.buy.callback(interaction())
    handoff.assert_awaited_once_with(delivery_id)


@pytest.mark.asyncio
async def test_purchase_handoff_continues_when_discord_edit_fails(monkeypatch):
    delivery_id = uuid4()
    offered = SimpleNamespace(item_name="Item", quantity=1, total=10, downtime=0)
    view = shopping.BuyConfirmation(SimpleNamespace(user=SimpleNamespace(id=1), guild_id=2, id=3), offered, None)
    monkeypatch.setattr(shopping, "async_session_maker", session_factory)
    monkeypatch.setattr(shopping.purchases, "confirm", AsyncMock(return_value=SimpleNamespace(id=delivery_id)))
    handoff = AsyncMock()
    monkeypatch.setattr(shopping, "handoff_delivery", handoff)
    failed_interaction = interaction()
    failed_interaction.edit_original_response.side_effect = RuntimeError("Discord unavailable")
    with pytest.raises(RuntimeError, match="Discord unavailable"):
        await view.buy.callback(failed_interaction)
    handoff.assert_awaited_once_with(delivery_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("delivery_id", [None, uuid4()])
async def test_craft_hands_off_only_when_item_was_queued(monkeypatch, delivery_id):
    view = crafting.CraftConfirmation(discord_id=1, guild_id=2, interaction_id=3, offered=MagicMock())
    project = SimpleNamespace(delivery_id=delivery_id)
    monkeypatch.setattr(crafting, "async_session_maker", session_factory)
    monkeypatch.setattr(crafting.crafting, "confirm", AsyncMock(return_value=project))
    monkeypatch.setattr(crafting, "summary", lambda _: "Craft complete")
    handoff = AsyncMock()
    monkeypatch.setattr(crafting, "handoff_delivery", handoff)
    await view.confirm.callback(interaction())
    if delivery_id is None:
        handoff.assert_not_awaited()
    else:
        handoff.assert_awaited_once_with(delivery_id)
