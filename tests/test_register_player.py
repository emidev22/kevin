from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.application.register_player import register_player
from src.models.cohort import Cohort
from src.models.player import Player
from src.services.cohort_service import CohortService
from src.services.player_service import PlayerService


@pytest.mark.asyncio
async def test_register_player_uses_default_cohort(monkeypatch) -> None:
    cohort = Cohort(name="Vanguard")
    player = Player(
        discord_id=123,
        player_name="Test Player",
        cohort_id=cohort.id,
    )
    get_by_discord_id = AsyncMock(return_value=None)
    get_default_cohort = AsyncMock(return_value=cohort)
    create_player = AsyncMock(return_value=player)
    monkeypatch.setattr(PlayerService, "get_by_discord_id", get_by_discord_id)
    monkeypatch.setattr(CohortService, "get_default_cohort", get_default_cohort)
    monkeypatch.setattr(PlayerService, "create_player", create_player)
    session = MagicMock()

    result = await register_player(session=session, discord_id=123, player_name="Test Player")

    assert result is player
    create_player.assert_awaited_once_with(
        session,
        discord_id=123,
        player_name="Test Player",
        cohort_id=cohort.id,
    )


@pytest.mark.asyncio
async def test_register_player_returns_none_when_user_is_already_registered(monkeypatch) -> None:
    existing_player = Player(
        discord_id=123,
        player_name="Test Player",
        cohort_id=uuid4(),
    )
    get_by_discord_id = AsyncMock(return_value=existing_player)
    get_default_cohort = AsyncMock()
    create_player = AsyncMock()
    monkeypatch.setattr(PlayerService, "get_by_discord_id", get_by_discord_id)
    monkeypatch.setattr(CohortService, "get_default_cohort", get_default_cohort)
    monkeypatch.setattr(PlayerService, "create_player", create_player)
    session = MagicMock()

    result = await register_player(session=session, discord_id=123, player_name="Test Player")

    assert result is None
    get_default_cohort.assert_not_awaited()
    create_player.assert_not_awaited()


@pytest.mark.asyncio
async def test_register_player_fails_if_default_cohort_is_missing(monkeypatch) -> None:
    monkeypatch.setattr(PlayerService, "get_by_discord_id", AsyncMock(return_value=None))
    monkeypatch.setattr(CohortService, "get_default_cohort", AsyncMock(return_value=None))
    session = MagicMock()

    with pytest.raises(RuntimeError, match="Default Vanguard cohort is missing"):
        await register_player(session=session, discord_id=123, player_name="Test Player")
