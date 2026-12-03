from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from pydantic import SecretStr

from src.application import character_lifecycle
from src.integrations.foundry import APIError, TransportError
from src.models.character import Character, CharacterStatus


@pytest.mark.asyncio
@pytest.mark.parametrize("deceased", [False, True])
async def test_retirement_moves_existing_actor_without_replaying_an_acknowledged_move(monkeypatch, deceased):
    monkeypatch.setattr(character_lifecycle.settings, "DISCORD_GUILD_ID", 1)
    monkeypatch.setattr(character_lifecycle.settings, "DISCORD_GM_ROLE_IDS", {8})
    monkeypatch.setattr(character_lifecycle.settings, "FOUNDRY_MIDDLEWARE_URL", "https://middleware.example")
    monkeypatch.setattr(character_lifecycle.settings, "FOUNDRY_API_KEY", SecretStr("test"))
    monkeypatch.setattr(character_lifecycle, "lock_member", AsyncMock())
    player = SimpleNamespace(
        id=uuid4(), discord_id=2, foundry_user_id="a" * 16, foundry_folder_id="b" * 16, foundry_retired_folder_id=None
    )
    character = Character(player_id=player.id, cohort_id=uuid4(), name="Pilot", foundry_actor_id="c" * 16)
    monkeypatch.setattr(character_lifecycle.PlayerService, "get_by_discord_id", AsyncMock(return_value=player))
    monkeypatch.setattr(character_lifecycle.PlayerService, "get_active_character", AsyncMock(return_value=character))

    session = MagicMock()
    session.get = AsyncMock(return_value=character)
    session.commit = AsyncMock()
    actor = SimpleNamespace(
        id=character.foundry_actor_id, folder_id=player.foundry_folder_id, ownership={player.foundry_user_id: 3}
    )
    folder = SimpleNamespace(id=None, name="Retired", parent_id=player.foundry_folder_id)
    client = MagicMock()
    client.__aenter__.return_value = client
    client.actors.get = AsyncMock(return_value=actor)
    client.folders.get = AsyncMock(side_effect=[APIError(404, "not_found", ""), folder])
    client.folders.list = AsyncMock(return_value=[])
    monkeypatch.setattr(character_lifecycle, "FoundryClient", MagicMock(return_value=client))

    async def create_folder(**values):
        session.commit.assert_awaited()
        assert values["id"] == player.foundry_retired_folder_id
        folder.id = values["id"]
        return folder

    async def move_actor(actor_id, folder_id):
        assert actor_id == character.foundry_actor_id
        actor.folder_id = folder_id
        raise TransportError("response lost after move")

    client.folders.create = AsyncMock(side_effect=create_folder)
    client.actors.move = AsyncMock(side_effect=move_actor)

    message, queued = await character_lifecycle.retire(session, 2, 1, {8}, deceased=deceased)
    assert queued
    assert "queued" in message
    assert character.status is (CharacterStatus.DECEASED if deceased else CharacterStatus.RETIRED)
    assert character.foundry_folder_move_pending
    assert character.foundry_folder_move_error == "TransportError"

    assert await character_lifecycle.move_actor(session, character.id, 2)
    assert not character.foundry_folder_move_pending
    assert character.foundry_folder_move_error is None
    client.folders.create.assert_awaited_once_with(name="Retired", parent_id=player.foundry_folder_id, id=folder.id)
    client.actors.move.assert_awaited_once_with(character.foundry_actor_id, folder.id)


@pytest.mark.asyncio
async def test_uses_existing_retired_folder_only_under_the_player_folder():
    player = SimpleNamespace(foundry_folder_id="b" * 16, foundry_retired_folder_id="c" * 16)
    existing = SimpleNamespace(id="d" * 16, name="Retired", parent_id=player.foundry_folder_id)
    elsewhere = SimpleNamespace(id="e" * 16, name="Retired", parent_id="f" * 16)
    client = MagicMock()
    client.folders.get = AsyncMock(side_effect=APIError(404, "not_found", ""))
    client.folders.list = AsyncMock(return_value=[elsewhere, existing])
    client.folders.create = AsyncMock()

    assert await character_lifecycle.retired_folder(client, player) is existing
    assert player.foundry_retired_folder_id == existing.id
    client.folders.create.assert_not_awaited()
