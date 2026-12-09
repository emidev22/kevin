"""Check purchase confirmation and compensation against the resource ledger."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import purchases
from src.models.inventory_delivery import InventoryDelivery
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType


@pytest.mark.asyncio
@pytest.mark.parametrize(("rarity", "downtime"), [("common", 0), ("uncommon", 1), ("rare", 1)])
async def test_purchase_revalidates_quote_and_charges_downtime_once(monkeypatch, rarity, downtime):
    character = SimpleNamespace(id=uuid4(), level=4, foundry_actor_id="actor", credits=200, downtime=10)
    item = SimpleNamespace(
        uuid="Compendium.pack.Item.test", name="Toolkit", level=4, price={"value": {"sp": 20}}, rarity=rarity
    )
    session = MagicMock(commit=AsyncMock())
    existing = MagicMock()
    existing.first.side_effect = [None, None, uuid4()]
    session.exec = AsyncMock(return_value=existing)
    monkeypatch.setattr(purchases, "lock_member", AsyncMock())
    monkeypatch.setattr(purchases.ledger, "active_character", AsyncMock(return_value=character))
    monkeypatch.setattr(purchases.shop_catalog, "get_selected_item", AsyncMock(return_value=item))

    offered = await purchases.quote(session, character, item_choice=item.uuid, quantity=8)
    assert (offered.total, offered.downtime) == (160, downtime)
    args = {"discord_id": 7, "interaction_id": 8, "offered": offered, "comment": "Field gear"}
    item.price = {"value": {"sp": 21}}
    with pytest.raises(purchases.ledger.LedgerError, match="changed"):
        await purchases.confirm(session, **args)
    session.add.assert_not_called()
    session.commit.assert_not_awaited()

    item.price = {"value": {"sp": 20}}
    delivery = await purchases.confirm(session, **args)
    assert isinstance(delivery, InventoryDelivery)
    assert (delivery.quantity, delivery.note, delivery.purchase_downtime) == (8, "Field gear", downtime)
    assert (character.credits, character.downtime) == (40, 10 - downtime)
    debits = [call.args[0] for call in session.add.call_args_list if isinstance(call.args[0], LedgerTransaction)]
    expected = [(ResourceType.CREDITS, -160, 8)]
    if downtime:
        expected.append((ResourceType.DOWNTIME, -1, None))
    assert [(debit.resource, debit.amount, debit.interaction_id) for debit in debits] == expected
    assert all(debit.transaction_type == TransactionType.PURCHASE for debit in debits)
    assert await purchases.confirm(session, **args) is None
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_purchase_requires_known_rarity_and_enough_downtime(monkeypatch):
    character = SimpleNamespace(id=uuid4(), level=4, foundry_actor_id="actor", credits=200, downtime=0)
    item = SimpleNamespace(
        uuid="Compendium.pack.Item.test", name="Toolkit", level=4, price={"value": {"sp": 20}}, rarity=None
    )
    session = MagicMock(commit=AsyncMock())
    existing = MagicMock()
    existing.first.return_value = None
    session.exec = AsyncMock(return_value=existing)
    monkeypatch.setattr(purchases, "lock_member", AsyncMock())
    monkeypatch.setattr(purchases.ledger, "active_character", AsyncMock(return_value=character))
    monkeypatch.setattr(purchases.shop_catalog, "get_selected_item", AsyncMock(return_value=item))

    with pytest.raises(purchases.ledger.LedgerError, match="rarity is unavailable"):
        await purchases.quote(session, character, item_choice=item.uuid, quantity=8)
    item.rarity = "rare"
    offered = await purchases.quote(session, character, item_choice=item.uuid, quantity=8)
    with pytest.raises(purchases.ledger.LedgerError, match="need 1 DT"):
        await purchases.confirm(session, discord_id=7, interaction_id=8, offered=offered, comment=None)
    assert (character.credits, character.downtime) == (200, 0)
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(("credit_cost", "downtime"), [(40, 0), (40, 1), (0, 1)])
async def test_failed_delivery_refunds_purchase_costs(monkeypatch, credit_cost, downtime):
    character = SimpleNamespace(id=uuid4(), credits=60, downtime=9)
    delivery = InventoryDelivery(
        character_id=character.id,
        actor_id="actor",
        interaction_id=8,
        requested_by=7,
        kind="add_item",
        item_ref="item",
        quantity=2,
        status="executing",
        purchase_downtime=downtime,
    )
    session = MagicMock(get=AsyncMock(return_value=character))
    debit = MagicMock()
    debit.first.return_value = SimpleNamespace(amount=-credit_cost) if credit_cost else None
    owner = MagicMock()
    owner.one.return_value = 7
    session.exec = AsyncMock(side_effect=[debit, owner])
    monkeypatch.setattr(purchases, "lock_member", AsyncMock())

    await purchases.refund_failed_delivery(session, delivery)
    session.exec.assert_not_awaited()
    delivery.status = "failed"
    await purchases.refund_failed_delivery(session, delivery)
    refunds = {call.args[0].resource: call.args[0].amount for call in session.add.call_args_list}
    assert refunds == {
        resource: amount
        for resource, amount in ((ResourceType.CREDITS, credit_cost), (ResourceType.DOWNTIME, downtime))
        if amount
    }
    assert (character.credits, character.downtime) == (60 + credit_cost, 9 + downtime)
    session.commit.assert_not_called()
