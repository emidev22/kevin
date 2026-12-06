"""Cycle lifecycle and Discord command checks."""

from datetime import date
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from discord.ext import commands

from src.application import cycles
from src.models.cycle import Cycle, CycleStatus


@pytest.mark.asyncio
async def test_open_rejects_invalid_dates_without_database_changes():
    session = MagicMock()
    session.exec = AsyncMock()
    with pytest.raises(cycles.CycleError, match="end date"):
        await cycles.open_cycle(
            session, title="One", start=date(2026, 2, 2), end=date(2026, 2, 1), directive=None, rules=None
        )
    session.exec.assert_not_awaited()


@pytest.mark.asyncio
async def test_open_rejects_an_existing_cycle(monkeypatch):
    session = MagicMock()
    session.exec = AsyncMock()
    monkeypatch.setattr(cycles, "current", AsyncMock(return_value=Cycle(number=1)))
    with pytest.raises(cycles.CycleError, match="already open"):
        await cycles.open_cycle(
            session, title="Two", start=date(2026, 2, 1), end=date(2026, 2, 2), directive=None, rules=None
        )
    session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_close_preserves_cycle_and_sets_completion(monkeypatch):
    session = MagicMock()
    session.exec = AsyncMock()
    session.commit = AsyncMock()
    cycle = Cycle(number=1, status=CycleStatus.ACTIVE)
    monkeypatch.setattr(cycles, "current", AsyncMock(return_value=cycle))
    assert await cycles.close_cycle(session) is cycle
    assert cycle.status == CycleStatus.COMPLETED
    assert cycle.ended_at is not None
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_cycle_commands_and_persistent_button_register():
    bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
    try:
        await bot.load_extension("src.views.discord.cogs.cycles")
        group = bot.tree.get_command("cycle")
        assert {command.name for command in group.commands} == {"open", "status", "close", "publish", "extend"}
        assert any(view.is_persistent() for view in bot.persistent_views)
    finally:
        await bot.close()


@pytest.mark.asyncio
async def test_announcement_mentions_only_configured_role(monkeypatch):
    from src.views.discord.cogs import cycles as cog_module

    bot = MagicMock()
    channel = MagicMock(spec=discord.TextChannel)
    channel.guild.id = 100
    role = MagicMock()
    role.mention = "<@&200>"
    role.mentionable = True
    role.is_default.return_value = False
    channel.guild.get_role.return_value = role
    message = MagicMock(id=999, jump_url="https://discord.test/message")
    channel.send = AsyncMock(return_value=message)
    bot.get_channel.return_value = channel
    monkeypatch.setattr(cog_module.settings, "DISCORD_GUILD_ID", 100)
    monkeypatch.setattr(cog_module.settings, "DISCORD_CYCLE_CHANNEL_ID", 300)
    monkeypatch.setattr(cog_module.settings, "DISCORD_CYCLE_NOTIFY_ROLE_ID", 200)
    session = MagicMock()
    stored = Cycle(number=1)
    session.get = AsyncMock(return_value=stored)
    session.commit = AsyncMock()
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(cog_module, "async_session_maker", lambda: context)

    cog = cog_module.CyclesCog(bot)
    result = await cog.publish(Cycle(number=1, title="Test"))

    assert result == "Announcement: https://discord.test/message"
    args, kwargs = channel.send.await_args
    assert args[0].startswith("<@&200>\n")
    assert kwargs["allowed_mentions"].roles == [role]
    assert stored.announcement_id == 999
