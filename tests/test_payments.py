"""Check blocked inventory payments and recovery."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import payments
from src.models.transaction import LedgerTransaction, PendingPayment, ResourceType, TransactionType


@pytest.mark.asyncio
@pytest.mark.parametrize("resource", list(ResourceType))
async def test_payment_waits_for_room_and_is_consumed_once(monkeypatch, resource):
    character = SimpleNamespace(id=uuid4())
    setattr(character, resource.value, payments.ledger.MAX_BALANCE)
    session = MagicMock(commit=AsyncMock(), delete=AsyncMock(), get=AsyncMock(return_value=character))
    entry = LedgerTransaction(
        character_id=character.id,
        resource=resource,
        amount=7,
        transaction_type=TransactionType.GAIN,
        description="Refund",
        authorizer_discord_id=5,
    )
    payments.credit(session, character, entry)
    pending = session.add.call_args_list[0].args[0]
    assert isinstance(pending, PendingPayment)
    assert session.add.call_args.args[0].amount == 0
    result = MagicMock()
    result.first.side_effect = [pending, pending, None]
    session.exec = AsyncMock(return_value=result)
    monkeypatch.setattr(payments, "lock_member", AsyncMock())
    await payments.apply(session, pending.id)
    session.commit.assert_not_awaited()
    setattr(character, resource.value, payments.ledger.MAX_BALANCE - 7)
    await payments.apply(session, pending.id)
    await payments.apply(session, pending.id)
    assert getattr(character, resource.value) == payments.ledger.MAX_BALANCE
    session.delete.assert_awaited_once_with(pending)
    session.commit.assert_awaited_once()
    assert session.add.call_args.args[0].amount == 7
