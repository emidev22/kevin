"""Application queries used by the Discord command groups."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import discord
import pytest
from sqlalchemy.dialects import postgresql

from src.application import inventory_delivery, ledger, onboarding
from src.models.transaction import ResourceType
from src.views.discord.permissions import roles


@pytest.mark.asyncio
async def test_pending_applications_only_lists_oldest_pending_players():
    result = MagicMock()
    result.all.return_value = []
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)

    assert await onboarding.pending_applications(session) == []
    query = session.exec.await_args.args[0]
    sql = str(query.compile(dialect=postgresql.dialect()))
    assert "registrations.state" in sql and "registrations.is_character IS false" in sql
    assert "ORDER BY registrations.created_at" in sql and "LIMIT" in sql


@pytest.mark.asyncio
async def test_recent_transactions_are_scoped_to_character_and_resource():
    result = MagicMock()
    result.all.return_value = []
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    character_id = uuid4()

    assert await ledger.recent_transactions(session, character_id, ResourceType.CREDITS) == []
    query = session.exec.await_args.args[0]
    compiled = query.compile(dialect=postgresql.dialect())
    assert character_id in compiled.params.values()
    assert ResourceType.CREDITS in compiled.params.values()
    assert "ledger_transactions.character_id" in str(compiled) and "ledger_transactions.resource" in str(compiled)


@pytest.mark.asyncio
async def test_recent_deliveries_are_scoped_to_character():
    result = MagicMock()
    result.all.return_value = []
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    character_id = uuid4()

    assert await inventory_delivery.recent_deliveries(session, character_id) == []
    query = session.exec.await_args.args[0]
    compiled = query.compile(dialect=postgresql.dialect())
    assert character_id in compiled.params.values()
    assert "inventory_deliveries.character_id" in str(compiled) and "LIMIT" in str(compiled)


def test_role_ids_are_read_from_guild_members_only():
    member = MagicMock(spec=discord.Member)
    member.roles = [MagicMock(id=3), MagicMock(id=7)]
    user = MagicMock(spec=discord.User)
    assert roles(member) == {3, 7}
    assert roles(user) == set()
