from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from discord import app_commands
from discord.ext import commands

import src.views.discord.cogs.registration as registration_module
import src.views.discord.cogs.status as status_module
from src.views.discord.cogs.registration import RegistrationCog
from src.views.discord.cogs.status import StatusCog


@pytest.mark.asyncio
async def test_command_extensions_register_cogs_and_groups() -> None:
    bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
    try:
        for extension in (
            "src.views.discord.cogs.cohorts",
            "src.views.discord.cogs.registration",
            "src.views.discord.cogs.health",
            "src.views.discord.cogs.info",
            "src.views.discord.cogs.status",
        ):
            await bot.load_extension(extension)

        command_names = {command.name for command in bot.tree.get_commands()}
        registration_group = bot.tree.get_command("register")
        info_group = bot.tree.get_command("info")

        assert {"cohorts", "hello", "register", "info", "status"} <= command_names
        assert isinstance(registration_group, app_commands.Group)
        player_command = registration_group.get_command("player")
        assert isinstance(player_command, app_commands.Command)
        parameters = {parameter.name: parameter for parameter in player_command.parameters}
        assert parameters["player_name"].required
        assert not parameters["member"].required
        character_command = registration_group.get_command("character")
        assert isinstance(character_command, app_commands.Command)
        character_parameters = {parameter.name: parameter for parameter in character_command.parameters}
        assert {"name", "character_class", "species"} <= character_parameters.keys()
        assert all(character_parameters[name].required for name in ("name", "character_class", "species"))
        assert {choice.value for choice in character_parameters["character_class"].choices} == {
            "Envoy",
            "Mechanic",
            "Mystic",
            "Operative",
            "Solarian",
            "Soldier",
            "Witchwarper",
        }
        assert isinstance(info_group, app_commands.Group)
        assert {command.name for command in info_group.commands} == {"player", "character", "cohort"}
        cohort_command = info_group.get_command("cohort")
        assert isinstance(cohort_command, app_commands.Command)
        assert cohort_command.parameters[0].autocomplete is not None
    finally:
        await bot.close()


@pytest.mark.asyncio
async def test_register_player_uses_supplied_name_and_sends_public_confirmation(monkeypatch) -> None:
    target = MagicMock(id=123, mention="<@123>")
    interaction = MagicMock()
    interaction.user = target
    interaction.response.send_message = AsyncMock()

    session = MagicMock()
    session_context = MagicMock()
    session_context.__aenter__ = AsyncMock(return_value=session)
    session_context.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(registration_module, "async_session_maker", lambda: session_context)
    register_player = AsyncMock(return_value=MagicMock())
    monkeypatch.setattr(registration_module, "register_player", register_player)

    await RegistrationCog.player.callback(RegistrationCog(), interaction, "Pilot Name")

    register_player.assert_awaited_once_with(session, discord_id=123, player_name="Pilot Name")
    interaction.response.send_message.assert_awaited_once_with(
        "Registered **Pilot Name** (<@123>) to the **Vanguard** cohort.",
        ephemeral=False,
    )


@pytest.mark.asyncio
async def test_status_command_delegates_to_character_info(monkeypatch) -> None:
    interaction = MagicMock()
    show_character_info = AsyncMock()
    monkeypatch.setattr(status_module, "show_character_info", show_character_info)

    await StatusCog.status.callback(StatusCog(), interaction)

    show_character_info.assert_awaited_once_with(interaction)
