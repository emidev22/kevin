"""Cycle lifecycle and Discord command checks."""

from datetime import date, datetime
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import discord
import pytest
from discord.ext import commands

from src.application import cycles
from src.models.cycle import Cycle, CycleStatus


@pytest.mark.parametrize(
    ("text", "today", "expected"),
    [
        ("13-01", date(2026, 12, 8), date(2027, 1, 13)),
        ("7-1", date(2026, 12, 8), date(2027, 1, 7)),
        ("07-1", date(2026, 12, 8), date(2027, 1, 7)),
        ("7-01", date(2026, 12, 8), date(2027, 1, 7)),
        ("08-12", date(2026, 12, 8), date(2026, 12, 8)),
        ("29-02", date(2026, 12, 8), date(2028, 2, 29)),
        ("7-1-2026", date(2026, 12, 8), date(2026, 1, 7)),
        ("07-01-2027", date(2026, 12, 8), date(2027, 1, 7)),
        ("29-2-2024", date(2026, 12, 8), date(2024, 2, 29)),
    ],
)
def test_short_date_uses_next_occurrence(text, today, expected):
    assert cycles.parse_date(text, timezone="America/Santiago", today=today) == expected


@pytest.mark.parametrize("value", ["31-02", "13-13", "001-1", "2026-01-13", "29-02-2026", "1-1-26", "1-1-0000"])
def test_short_date_rejects_invalid_input(value):
    with pytest.raises(ValueError):
        cycles.parse_date(value, timezone="America/Santiago", today=date(2026, 12, 8))


def test_announcement_dates_use_discord_timestamps(monkeypatch):
    from src.views.discord.cogs.cycles import cycle_text, settings

    monkeypatch.setattr(settings, "CYCLE_TIMEZONE", "America/Santiago")
    rendered = cycle_text(Cycle(number=1, start_date=date(2026, 12, 8), end_date=date(2026, 12, 9)))
    start = int(datetime(2026, 12, 8, 0, 0, tzinfo=ZoneInfo("America/Santiago")).timestamp())
    end = int(datetime(2026, 12, 9, 23, 59, tzinfo=ZoneInfo("America/Santiago")).timestamp())
    assert f"Starts: <t:{start}:D> (<t:{start}:R>)" in rendered
    assert f"Ends: <t:{end}:D> (<t:{end}:R>)" in rendered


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
        open_parameters = {parameter.name: parameter for parameter in group.get_command("open").parameters}
        assert open_parameters["start"].required and open_parameters["end"].required
        assert group.get_command("extend").parameters[0].required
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
    counts = MagicMock()
    counts.all.return_value = [("Vanguard", 0)]
    session.exec = AsyncMock(return_value=counts)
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
    assert "Vanguard: 0" in args[0]
    assert stored.announcement_id == 999
    assert await cog.publish(stored) == "The current cycle already has an announcement."
    channel.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_closed_announcement_shows_cohort_counts_and_removes_button(monkeypatch):
    from src.views.discord.cogs import cycles as cog_module

    cycle = Cycle(number=1, title="Test", status=CycleStatus.COMPLETED, announcement_id=123)
    result = MagicMock()
    result.first.return_value = cycle
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(cog_module, "async_session_maker", lambda: context)
    monkeypatch.setattr(cog_module.cycles, "interest_counts", AsyncMock(return_value=[("Vanguard", 2), ("Other", 0)]))
    message = MagicMock(id=123)
    message.edit = AsyncMock()

    assert await cog_module.refresh_announcement(message)
    kwargs = message.edit.await_args.kwargs
    assert "**Closed**" in kwargs["content"]
    assert "Vanguard: 2" in kwargs["content"] and "Other: 0" in kwargs["content"]
    assert kwargs["view"] is None
    assert not kwargs["allowed_mentions"].roles


@pytest.mark.asyncio
async def test_interest_confirmation_is_ephemeral_and_refreshes_announcement(monkeypatch):
    from src.views.discord.cogs import cycles as cog_module

    cycle = Cycle(number=1, status=CycleStatus.ACTIVE, announcement_id=123)
    player = MagicMock()
    player.id = cycle.id
    player_result = MagicMock()
    player_result.first.return_value = player
    existing_result = MagicMock()
    existing_result.first.return_value = None
    session = MagicMock()
    session.exec = AsyncMock(side_effect=[MagicMock(), player_result, existing_result])
    session.commit = AsyncMock()
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(cog_module, "async_session_maker", lambda: context)
    monkeypatch.setattr(cog_module.settings, "DISCORD_GUILD_ID", 100)
    monkeypatch.setattr(cog_module.cycles, "current", AsyncMock(return_value=cycle))
    refresh = AsyncMock(return_value=True)
    monkeypatch.setattr(cog_module, "refresh_announcement", refresh)
    interaction = MagicMock()
    interaction.guild_id = 100
    interaction.user.id = 55
    interaction.message.id = 123
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()

    await cog_module.InterestView().interest.callback(interaction)

    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    interaction.followup.send.assert_awaited_once_with("Your participation interest was recorded.", ephemeral=True)
    refresh.assert_awaited_once_with(interaction.message)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_open_with_text_dates_opens_without_picker(monkeypatch):
    from src.views.discord.cogs import cycles as cog_module

    monkeypatch.setattr(cog_module.campaign_access, "can_review", lambda *_: True)
    monkeypatch.setattr(cog_module, "roles", lambda *_: set())
    monkeypatch.setattr(
        cog_module.cycles,
        "parse_date",
        lambda value, **kwargs: {"13-01": date(2027, 1, 13), "15-01": date(2027, 1, 15)}[value],
    )
    cycle = Cycle(number=2)
    open_cycle = AsyncMock(return_value=cycle)
    monkeypatch.setattr(cog_module.cycles, "open_cycle", open_cycle)
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=MagicMock())
    context.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(cog_module, "async_session_maker", lambda: context)
    interaction = MagicMock()
    interaction.message = None
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()
    cog = cog_module.CyclesCog(MagicMock())
    cog.publish = AsyncMock(return_value="Announcement posted.")

    await cog_module.CyclesCog.open.callback(cog, interaction, "Test", start="13-01", end="15-01")

    assert open_cycle.await_args.kwargs["start"] == date(2027, 1, 13)
    assert open_cycle.await_args.kwargs["end"] == date(2027, 1, 15)
    interaction.followup.send.assert_awaited_once_with("Cycle 2 opened. Announcement posted.")
