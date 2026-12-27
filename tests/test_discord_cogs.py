from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from discord import app_commands
from discord.ext import commands

import src.application.onboarding as onboarding
import src.views.discord.cogs.registration as registration_module
import src.views.discord.cogs.status as status_module
from src.main import DISCORD_EXTENSIONS
from src.views.discord import permissions
from src.views.discord.cogs.cohorts import CohortCog
from src.views.discord.cogs.registration import RegistrationCog
from src.views.discord.cogs.status import StatusCog


@pytest.mark.asyncio
async def test_cohort_gm_access_uses_current_roles_and_campaign_guild(monkeypatch) -> None:
    monkeypatch.setattr(onboarding.settings, "DISCORD_GUILD_ID", 100)
    monkeypatch.setattr(onboarding.settings, "DISCORD_GM_ROLE_IDS", [200])
    member = MagicMock(spec=discord.Member)
    member.roles = [MagicMock(id=200)]
    interaction = MagicMock(guild_id=100, user=member)

    assign = CohortCog().cohort.get_command("assign")
    for check in assign.checks:
        assert await check(interaction)
    member.roles = []
    with pytest.raises(permissions.AccessDenied, match="GM access"):
        for check in assign.checks:
            await check(interaction)
    member.roles = [MagicMock(id=200)]
    interaction.guild_id = 101
    with pytest.raises(permissions.AccessDenied, match="campaign server"):
        for check in assign.checks:
            await check(interaction)


@pytest.mark.asyncio
async def test_command_extensions_register_cogs_and_groups(monkeypatch) -> None:
    bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
    try:
        for extension in DISCORD_EXTENSIONS:
            await bot.load_extension(extension)

        monkeypatch.setattr(onboarding.settings, "DISCORD_GUILD_ID", None)
        dm = MagicMock(guild_id=None)
        for command in bot.tree.walk_commands():
            if isinstance(command, app_commands.Command):
                assert len(command.checks) == 2, command.qualified_name
                with pytest.raises(permissions.AccessDenied, match="campaign server"):
                    await command.checks[0](dm)

        command_names = {command.name for command in bot.tree.get_commands()}
        assert {"sell", "sync"} <= command_names
        assert not bot.tree.get_command("sync").parameters[0].required
        mission_group = bot.tree.get_command("mission")
        assert {command.name for command in mission_group.commands} == {"publish", "refresh", "cancel"}
        monkeypatch.setattr(onboarding.settings, "DISCORD_GUILD_ID", 100)
        member = MagicMock(spec=discord.Member, roles=[])
        for command in mission_group.commands:
            with pytest.raises(permissions.AccessDenied, match="GM access"):
                await command.checks[1](MagicMock(guild_id=100, user=member))
        assert {parameter.name for parameter in bot.tree.get_command("buy").parameters} == {
            "item",
            "amount",
            "comment",
        }
        assert {parameter.name for parameter in bot.tree.get_command("craft").parameters} == {
            "item",
            "work_dt",
            "formula",
        }
        assert {command.name for command in bot.tree.get_command("character").commands} == {"import", "skills"}
        assert {command.name for command in bot.tree.get_command("roll").commands} == {"check", "d20"}
        assert bot.get_cog("GlobalUpdateClockCog") is not None
        registration_group = bot.tree.get_command("register")
        info_group = bot.tree.get_command("info")

        assert {"cohorts", "hello", "register", "info", "status"} <= command_names
        inventory_group = bot.tree.get_command("inventory")
        assert isinstance(inventory_group, app_commands.Group)
        assert {command.name for command in inventory_group.commands} == {
            "grant",
            "remove",
            "check",
            "view",
            "deliveries",
        }
        for name in ("grant", "remove"):
            command = inventory_group.get_command(name)
            assert isinstance(command, app_commands.Command)
            options = {parameter.display_name: parameter for parameter in command.parameters}
            assert options["item"].autocomplete is not None
            assert not options["player"].required
            assert not options["comment"].required
        for name in ("credits", "dt", "upb"):
            group = bot.tree.get_command(name)
            assert isinstance(group, app_commands.Group)
            expected = {"balance", "history", "spend", "gain"}
            assert {command.name for command in group.commands} == (
                expected | ({"earn-income", "retrain"} if name == "dt" else {"transfer"})
            )
            assert not group.get_command("spend").parameters[1].required
        assert isinstance(registration_group, app_commands.Group)
        player_command = registration_group.get_command("player")
        assert isinstance(player_command, app_commands.Command)
        parameters = {parameter.name: parameter for parameter in player_command.parameters}
        assert parameters["player_name"].required
        assert set(parameters) == {"player_name"}
        assert {command.name for command in registration_group.commands} == {
            "player",
            "character",
            "pending",
            "approve",
            "reject",
            "retry",
            "retire",
            "revive",
        }
        assert isinstance(info_group, app_commands.Group)
        assert {command.name for command in info_group.commands} == {"player", "character", "cohort"}
        cohort_command = info_group.get_command("cohort")
        assert isinstance(cohort_command, app_commands.Command)
        assert cohort_command.parameters[0].autocomplete is not None
    finally:
        await bot.close()


@pytest.mark.asyncio
async def test_register_player_uses_supplied_name_and_sends_private_confirmation(monkeypatch) -> None:
    target = MagicMock(id=123, mention="<@123>")
    interaction = MagicMock()
    interaction.user = target
    interaction.guild_id = 456
    monkeypatch.setattr(registration_module.settings, "DISCORD_GUILD_ID", 456)
    interaction.response.send_message = AsyncMock()

    session = MagicMock()
    session_context = MagicMock()
    session_context.__aenter__ = AsyncMock(return_value=session)
    session_context.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(registration_module, "async_session_maker", lambda: session_context)
    register_player = AsyncMock(return_value="Application submitted for GM review.")
    monkeypatch.setattr(registration_module.onboarding, "apply", register_player)
    monkeypatch.setattr(registration_module, "pending_application_id", AsyncMock(return_value=None))

    await RegistrationCog.player.callback(RegistrationCog(), interaction, "Pilot Name")

    register_player.assert_awaited_once_with(session, 123, "Pilot Name")
    interaction.response.send_message.assert_awaited_once_with(
        "Application submitted for GM review.",
    )


@pytest.mark.asyncio
async def test_status_command_delegates_to_character_info(monkeypatch) -> None:
    interaction = MagicMock()
    show_character_info = AsyncMock()
    monkeypatch.setattr(status_module, "show_character_info", show_character_info)

    await StatusCog.status.callback(StatusCog(), interaction)

    show_character_info.assert_awaited_once_with(interaction)


@pytest.mark.asyncio
async def test_admin_and_gm_permissions_are_independent(monkeypatch):
    monkeypatch.setattr(onboarding.settings, "DISCORD_GUILD_ID", 100)
    monkeypatch.setattr(onboarding.settings, "DISCORD_GM_ROLE_IDS", [200])
    member = MagicMock(spec=discord.Member, roles=[])
    member.guild_permissions.administrator = True
    interaction = MagicMock(guild_id=100, user=member)
    group = CohortCog().cohort
    admin = group.get_command("create").checks[1]
    gm = group.get_command("assign").checks[1]
    assert await admin(interaction)
    with pytest.raises(permissions.AccessDenied):
        await gm(interaction)
    member.guild_permissions.administrator = False
    member.roles = [MagicMock(id=200)]
    assert await gm(interaction)
    with pytest.raises(permissions.AccessDenied):
        await admin(interaction)


@pytest.mark.asyncio
async def test_player_permission_requires_registration(monkeypatch):
    context = MagicMock()
    context.__aenter__ = AsyncMock()
    context.__aexit__ = AsyncMock()
    monkeypatch.setattr(permissions, "async_session_maker", lambda: context)
    lookup = AsyncMock(side_effect=[None, MagicMock()])
    monkeypatch.setattr(permissions.PlayerService, "get_by_discord_id", lookup)
    interaction = MagicMock(guild_id=100)
    check = RegistrationCog.character.checks[1]
    with pytest.raises(permissions.AccessDenied, match="Register"):
        await check(interaction)
    assert await check(interaction)
