from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import inventory_delivery, shop_catalog
from src.application.inventory_delivery import reconcile
from src.config import settings
from src.integrations.foundry import APIError, TransportError
from src.integrations.foundry.models import Operation
from src.models.inventory_delivery import InventoryDelivery
from src.views.discord.character_ledgers import send_inventory_receipt
from src.views.discord.cogs import inventory


@pytest.mark.asyncio
async def test_catalog_suggestions_display_names_and_keep_distinct_variants(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", 10)
    name = "A very long Medpatch name " * 6
    items = [
        SimpleNamespace(name=name, level=1, pack_id="sf2e.equipment", uuid=f"Compendium.sf2e.equipment.Item.{suffix}")
        for suffix in ("0000000000000001", "0000000000000002")
    ]
    search = AsyncMock(return_value=items)
    monkeypatch.setattr(shop_catalog, "search_items", search)
    session = MagicMock()
    session.__aenter__.return_value = session
    monkeypatch.setattr(inventory, "async_session_maker", lambda: session)

    choices = await inventory.InventoryCog(MagicMock()).catalog_choices(SimpleNamespace(guild_id=10), " Medpatch ")

    search.assert_awaited_once_with(session, "Medpatch", limit=25)
    assert [choice.value for choice in choices] == [item.uuid for item in items]
    assert len({choice.name for choice in choices}) == 2
    assert all(choice.name.startswith("A very long Medpatch") and len(choice.name) <= 100 for choice in choices)


@pytest.mark.asyncio
async def test_inventory_requests_can_target_other_players_in_the_campaign_server(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", 10)
    monkeypatch.setattr(inventory_delivery, "lock_member", AsyncMock())
    monkeypatch.setattr(
        inventory_delivery,
        "active_character",
        AsyncMock(return_value=SimpleNamespace(id=uuid4(), foundry_actor_id="a" * 16)),
    )
    item = SimpleNamespace(uuid="Compendium.custom." + "x" * 110, name="Medpatch")
    choice = shop_catalog.item_choice_value(item)
    assert len(choice) <= 100
    session = MagicMock()
    session.exec = AsyncMock(
        side_effect=[
            MagicMock(one_or_none=lambda: None),
            MagicMock(all=lambda: [item]),
            MagicMock(one_or_none=lambda: None),
        ]
    )
    session.commit = AsyncMock()
    common = {"author_id": 1, "owner_id": 2, "quantity": 1, "note": None}

    grant = await inventory_delivery.request(
        session, **common, guild_id=10, interaction_id=123, kind="add_item", item_ref=choice
    )
    assert grant.item_ref == item.uuid
    assert grant.requested_by == 1
    with pytest.raises(inventory_delivery.DeliveryError, match="campaign server"):
        await inventory_delivery.request(
            session, **common, guild_id=11, interaction_id=124, kind="remove_item", item_ref="b" * 16
        )
    removal = await inventory_delivery.request(
        session, **common, guild_id=10, interaction_id=125, kind="remove_item", item_ref="b" * 16
    )
    assert removal.kind == "remove_item"
    assert removal.requested_by == 1
    inventory_delivery.active_character.assert_awaited_with(session, 2)
    assert session.commit.await_count == 2


@pytest.mark.asyncio
async def test_delivery_reuses_remote_id_and_only_polls_after_handoff():
    delivery = InventoryDelivery(
        character_id=uuid4(),
        actor_id="a" * 16,
        interaction_id=123,
        requested_by=456,
        kind="add_item",
        item_ref="Compendium.sf2e.equipment.Item." + "b" * 16,
        quantity=2,
    )
    queued = Operation(
        id=str(delivery.id),
        type="add_item",
        item_uuid=delivery.item_ref,
        quantity=2,
        sequence=1,
        created_at="2026-12-03T00:00:00Z",
        status="pending",
    )
    session = MagicMock()
    session.exec = AsyncMock(return_value=MagicMock(one_or_none=lambda: delivery, first=lambda: None))
    session.commit = AsyncMock()
    inventory = MagicMock()
    inventory.queue_add = AsyncMock(side_effect=[TransportError("response lost"), queued])
    inventory.operation = AsyncMock(
        side_effect=[
            APIError(404, "not_found", "temporarily missing"),
            queued.model_copy(update={"status": "failed", "error": "Execution failed"}),
        ]
    )

    await reconcile(session, delivery.id, inventory)
    assert delivery.status == "requested"
    assert delivery.last_error
    await reconcile(session, delivery.id, inventory)
    assert delivery.status == "pending"
    assert inventory.queue_add.await_args_list[0] == inventory.queue_add.await_args_list[1]
    assert inventory.queue_add.await_args.kwargs["operation_id"] == str(delivery.id)
    await reconcile(session, delivery.id, inventory)
    assert delivery.status == "pending"
    await reconcile(session, delivery.id, inventory)
    assert delivery.status == "failed"
    assert delivery.last_error == "Execution failed"
    await reconcile(session, delivery.id, inventory)
    assert inventory.queue_add.await_count == inventory.operation.await_count == 2


@pytest.mark.asyncio
async def test_applied_receipt_edits_existing_discord_message_after_lost_acknowledgement():
    delivery = InventoryDelivery(
        character_id=uuid4(),
        actor_id="a" * 16,
        interaction_id=123,
        requested_by=456,
        kind="remove_item",
        item_ref="b" * 16,
        item_name="Medpatch",
        quantity=2,
        note="Used during the mission",
    )
    thread = MagicMock()
    thread.history.return_value.__aiter__.return_value = []
    thread.send = AsyncMock(return_value=SimpleNamespace(id=789))
    assert await send_inventory_receipt(thread, 42, delivery, "queued") == 789
    queued = thread.send.await_args.kwargs["embed"]
    assert queued.description.startswith("**Queued** · Remove 2 x Medpatch")

    # Simulate Discord accepting the first send before Kevin saved its message ID.
    message = SimpleNamespace(id=789, author=SimpleNamespace(id=42), embeds=[queued])
    thread.history.return_value.__aiter__.return_value = [message]
    thread.get_partial_message.return_value.edit = AsyncMock()
    assert await send_inventory_receipt(thread, 42, delivery, "completed") == 789

    thread.send.assert_awaited_once()
    thread.get_partial_message.assert_called_once_with(789)
    applied = thread.get_partial_message.return_value.edit.await_args.kwargs["embed"]
    assert applied.description.startswith("**Applied** · Remove 2 x Medpatch")
    assert applied.description.endswith(delivery.note)
    assert applied.footer.text == queued.footer.text
