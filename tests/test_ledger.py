from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application import campaign_access, ledger
from src.config import settings
from src.models.transaction import LedgerTransaction, ResourceType, TransactionType
from src.views.discord.character_ledgers import receipt


def test_receipt_formats_resource_loaded_as_a_string():
    entry = LedgerTransaction(
        character_id=uuid4(),
        resource=ResourceType.UPBS,
        amount=-5,
        transaction_type=TransactionType.TRANSFER,
        description="Transfer to Recipient",
        authorizer_discord_id=20,
    )
    # The AutoString column hydrates a plain string from PostgreSQL.
    entry.resource = cast("ResourceType", "upbs")
    assert receipt(entry).startswith("**-5 UPBs** · Transfer to Recipient · <@20>")


@pytest.mark.asyncio
async def test_transfer_records_both_sides_and_replay_is_a_noop(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", 1)
    owner = SimpleNamespace(id=uuid4(), name="Owner", upbs=9)
    recipient = SimpleNamespace(id=uuid4(), name="Recipient", upbs=2)
    lock = AsyncMock()
    monkeypatch.setattr(ledger, "lock_member", lock)
    monkeypatch.setattr(ledger, "active_character", AsyncMock(side_effect=[owner, recipient]))
    session = MagicMock()
    session.exec = AsyncMock(side_effect=[MagicMock(first=lambda: None), MagicMock(first=uuid4)])
    session.commit = AsyncMock()
    arguments = {
        "resource": ResourceType.UPBS,
        "kind": TransactionType.TRANSFER,
        "amount": 5,
        "interaction_id": 80,
        "author_id": 20,
        "owner_id": 20,
        "recipient_id": 10,
        "guild_id": 1,
        "role_ids": set(),
        "comment": "Supplies",
    }
    assert await ledger.transact(session, **arguments)
    assert not await ledger.transact(session, **arguments)
    assert (owner.upbs, recipient.upbs) == (4, 7)
    assert [call.args[1] for call in lock.await_args_list] == [10, 20, 10, 20]
    entries = [call.args[0] for call in session.add.call_args_list]
    assert [(entry.character_id, entry.amount, entry.user_notes) for entry in entries] == [
        (owner.id, -5, "Supplies"),
        (recipient.id, 5, "Supplies"),
    ]
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_invalid_transactions_do_not_write(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", 1)
    monkeypatch.setattr(ledger, "lock_member", AsyncMock())
    owner = SimpleNamespace(id=uuid4(), name="Owner", downtime=1)
    monkeypatch.setattr(ledger, "active_character", AsyncMock(return_value=owner))
    session = MagicMock()
    session.exec = AsyncMock(return_value=MagicMock(first=lambda: None))
    kwargs = {
        "resource": ResourceType.DOWNTIME,
        "amount": 2,
        "interaction_id": 80,
        "author_id": 20,
        "owner_id": 20,
        "guild_id": 1,
        "role_ids": set(),
    }
    with pytest.raises(ledger.LedgerError, match="Insufficient"):
        await ledger.transact(session, kind=TransactionType.SPEND, **kwargs)
    with pytest.raises(ledger.LedgerError, match="transferable"):
        await ledger.transact(session, kind=TransactionType.TRANSFER, recipient_id=10, **kwargs)
    with pytest.raises(ledger.LedgerError, match="Only GMs"):
        await ledger.transact(session, kind=TransactionType.GAIN, **(kwargs | {"author_id": 10}))
    assert owner.downtime == 1
    session.add.assert_not_called()
    session.commit.assert_not_called()


@pytest.mark.parametrize(
    ("guild_id", "actor", "target", "roles", "allowed"),
    [
        (1, 2, 2, set(), True),
        (1, 2, 3, set(), False),
        (1, 2, 3, {10}, True),
        (9, 2, 3, {10}, False),
        (None, 2, 2, {10}, False),
    ],
)
def test_can_act_for(monkeypatch, guild_id, actor, target, roles, allowed):
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", 1)
    monkeypatch.setattr(settings, "DISCORD_GM_ROLE_IDS", [10])
    assert campaign_access.can_act_for(guild_id, roles, actor, target) is allowed
