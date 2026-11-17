from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application.register_character import CharacterRegistrationError, register_character
from src.models.character import Character, CharacterClass
from src.models.player import Player
from src.services.character_service import CharacterService
from src.services.player_service import PlayerService


@pytest.mark.asyncio
async def test_register_character_rejects_unregistered_player(monkeypatch) -> None:
    get_by_discord_id = AsyncMock(return_value=None)
    create_character = AsyncMock()
    monkeypatch.setattr(PlayerService, "get_by_discord_id", get_by_discord_id)
    monkeypatch.setattr(CharacterService, "create_character", create_character)

    result = await register_character(
        MagicMock(),
        discord_id=123,
        name="Nova",
        class_name=CharacterClass.OPERATIVE,
        species="Human",
    )

    assert result is CharacterRegistrationError.PLAYER_NOT_REGISTERED
    create_character.assert_not_awaited()


@pytest.mark.asyncio
async def test_register_character_rejects_player_with_active_character(monkeypatch) -> None:
    player = Player(discord_id=123, player_name="Test", cohort_id=uuid4())
    get_by_discord_id = AsyncMock(return_value=player)
    get_active_character = AsyncMock(return_value=MagicMock())
    create_character = AsyncMock()
    monkeypatch.setattr(PlayerService, "get_by_discord_id", get_by_discord_id)
    monkeypatch.setattr(PlayerService, "get_active_character", get_active_character)
    monkeypatch.setattr(CharacterService, "create_character", create_character)

    result = await register_character(
        MagicMock(),
        discord_id=123,
        name="Nova",
        class_name=CharacterClass.OPERATIVE,
        species="Human",
    )

    assert result is CharacterRegistrationError.ACTIVE_CHARACTER_EXISTS
    create_character.assert_not_awaited()


@pytest.mark.asyncio
async def test_register_character_uses_player_cohort_and_supplied_details(monkeypatch) -> None:
    player = Player(discord_id=123, player_name="Test", cohort_id=uuid4())
    character = MagicMock(spec=Character)
    create_character = AsyncMock(return_value=character)
    monkeypatch.setattr(PlayerService, "get_by_discord_id", AsyncMock(return_value=player))
    monkeypatch.setattr(PlayerService, "get_active_character", AsyncMock(return_value=None))
    monkeypatch.setattr(CharacterService, "create_character", create_character)
    session = MagicMock()

    result = await register_character(
        session,
        discord_id=123,
        name="Nova",
        class_name=CharacterClass.OPERATIVE,
        species="Human",
    )

    assert result is character
    create_character.assert_awaited_once_with(
        session,
        player_id=player.id,
        cohort_id=player.cohort_id,
        name="Nova",
        class_name=CharacterClass.OPERATIVE,
        species="Human",
    )
