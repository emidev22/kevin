from unittest.mock import AsyncMock, MagicMock

import pytest

from src.views.discord.autocomplete import autocomplete_from


@pytest.mark.asyncio
async def test_autocomplete_from_limits_choices_and_uses_current_input(monkeypatch) -> None:
    session = MagicMock()
    session_context = MagicMock()
    session_context.__aenter__ = AsyncMock(return_value=session)
    session_context.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(
        "src.database.async_session_maker",
        lambda: session_context,
    )
    query = AsyncMock(return_value=[f"Cohort {index}" for index in range(30)])
    autocomplete = autocomplete_from(query)

    monkeypatch.setattr("src.config.settings.DISCORD_GUILD_ID", 1)
    assert await autocomplete(MagicMock(guild_id=None), "Co") == []
    choices = await autocomplete(MagicMock(guild_id=1), "Co")

    query.assert_awaited_once_with(session, "Co")
    assert len(choices) == 25
    assert choices[0].name == "Cohort 0"
    assert choices[-1].value == "Cohort 24"
