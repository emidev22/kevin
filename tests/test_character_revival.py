from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from pydantic import SecretStr

from src.application import character_lifecycle
from src.integrations.foundry import TransportError
from src.models.character import Character, CharacterStatus


@pytest.mark.asyncio
@pytest.mark.parametrize("status", character_lifecycle.CLOSED_STATUSES)
async def test_revive_preserves_actor_and_ledger_and_retries_return_move(monkeypatch, status):
    monkeypatch.setattr(character_lifecycle, "can_review", lambda *args: True)
    monkeypatch.setattr(character_lifecycle, "lock_member", AsyncMock())
    monkeypatch.setattr(character_lifecycle.settings, "FOUNDRY_MIDDLEWARE_URL", "https://middleware.example")
    monkeypatch.setattr(character_lifecycle.settings, "FOUNDRY_API_KEY", SecretStr("test"))
    player = SimpleNamespace(id=uuid4(), discord_id=12, foundry_user_id="a" * 16, foundry_folder_id="b" * 16)
    character = Character(
        player_id=player.id,
        cohort_id=uuid4(),
        name="Pilot",
        foundry_actor_id="c" * 16,
        ledger_thread_id=456,
        credits=20,
        status=status,
        foundry_folder_move_pending=True,
    )
    monkeypatch.setattr(character_lifecycle.PlayerService, "get_by_discord_id", AsyncMock(return_value=player))
    monkeypatch.setattr(character_lifecycle.PlayerService, "get_active_character", AsyncMock(return_value=None))
    actor = SimpleNamespace(id=character.foundry_actor_id, folder_id="d" * 16, ownership={player.foundry_user_id: 3})
    client = MagicMock()
    client.__aenter__.return_value = client
    client.actors.get = AsyncMock(side_effect=[TransportError("offline"), actor])
    client.actors.move = AsyncMock(return_value=SimpleNamespace(id=actor.id, folder_id=player.foundry_folder_id))
    monkeypatch.setattr(character_lifecycle, "FoundryClient", MagicMock(return_value=client))
    session = MagicMock()
    session.commit = AsyncMock()
    session.get = AsyncMock(return_value=character)

    message, queued = await character_lifecycle.revive(session, player.discord_id, character.id, 1, {8})
    assert queued and message.startswith("Character revived.")
    assert character.status is CharacterStatus.ACTIVE
    assert character.foundry_actor_id == actor.id
    assert character.ledger_thread_id == 456
    assert character.credits == 20

    assert await character_lifecycle.move_actor(session, character.id, player.discord_id)
    client.actors.move.assert_awaited_once_with(actor.id, player.foundry_folder_id)
    assert not character.foundry_folder_move_pending


@pytest.mark.asyncio
async def test_revive_rejects_another_active_character(monkeypatch):
    monkeypatch.setattr(character_lifecycle, "can_review", lambda *args: True)
    monkeypatch.setattr(character_lifecycle, "lock_member", AsyncMock())
    player = SimpleNamespace(id=uuid4(), discord_id=12)
    character = Character(player_id=player.id, cohort_id=uuid4(), name="Pilot", status=CharacterStatus.DECEASED)
    monkeypatch.setattr(character_lifecycle.PlayerService, "get_by_discord_id", AsyncMock(return_value=player))
    monkeypatch.setattr(character_lifecycle.PlayerService, "get_active_character", AsyncMock(return_value=object()))
    session = MagicMock()
    session.commit = AsyncMock()
    session.get = AsyncMock(return_value=character)

    message, queued = await character_lifecycle.revive(session, player.discord_id, character.id, 1, {8})
    assert "already has an active character" in message
    assert not queued
    assert character.status is CharacterStatus.DECEASED
    session.commit.assert_not_awaited()
