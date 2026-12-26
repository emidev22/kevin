"""Check sale accounting across delivery retries."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import inventory_delivery, sales
from src.models.inventory_delivery import InventoryDelivery
from src.models.transaction import TransactionType


@pytest.mark.asyncio
@pytest.mark.parametrize("status,expected", [("failed", 0), ("completed", 7)])
async def test_sale_settles_once(monkeypatch, status, expected):
    character = SimpleNamespace(id=uuid4(), credits=10)
    quote = sales.SaleQuote(character.id, "actor", "item", "Kit", "catalog", 3, 5)
    delivery = InventoryDelivery(
        character_id=character.id,
        actor_id="actor",
        item_ref="item",
        item_name="Kit",
        kind="remove_item",
        quantity=3,
        requested_by=5,
        interaction_id=1,
        sale_credits=quote.payout,
        status="pending",
    )
    session = MagicMock(exec=AsyncMock(), get=AsyncMock(return_value=character), commit=AsyncMock())
    session.exec.return_value = MagicMock(one_or_none=MagicMock(return_value=delivery))
    monkeypatch.setattr(sales, "lock_member", AsyncMock())
    operation = SimpleNamespace(
        id=str(delivery.id),
        type="remove_item",
        item_id="item",
        quantity=3,
        note=None,
        status=status,
        error=None,
        item_name="Kit",
    )
    inventory = SimpleNamespace(operation=AsyncMock(return_value=operation))
    for _ in range(2):
        await inventory_delivery.reconcile(session, delivery.id, inventory)
    assert character.credits == 10 + expected
    assert session.add.call_count == int(bool(expected))
    if expected:
        assert session.add.call_args.args[0].transaction_type == TransactionType.SALE
    inventory.operation.assert_awaited_once()
