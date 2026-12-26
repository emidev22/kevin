"""Translate Discord members into inputs for application authorization."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, TypeVar

import discord
from discord import app_commands

from src.application import ledger
from src.application.campaign_access import can_review, is_campaign_guild
from src.database import async_session_maker
from src.services.player_service import PlayerService

if TYPE_CHECKING:
    from collections.abc import Callable

Command = TypeVar("Command")
Permission = Literal["admin", "gm", "player", "any"]


class AccessDenied(app_commands.CheckFailure):
    """A public explanation for a rejected campaign command."""


def roles(member: discord.Member | discord.User) -> set[int]:
    """Return current role IDs, or an empty set outside a guild."""
    return {role.id for role in member.roles} if isinstance(member, discord.Member) else set()


def require_player_access(interaction: discord.Interaction, target_id: int) -> None:
    """Check a protected target using the caller's current Discord roles."""
    ledger.authorize(interaction.guild_id, roles(interaction.user), interaction.user.id, target_id)


def campaign_guild() -> Callable[[Command], Command]:
    """Restrict a slash command to the configured campaign server."""

    async def check(interaction: discord.Interaction) -> bool:
        if not is_campaign_guild(interaction.guild_id):
            raise AccessDenied("Use this command in the campaign server.")
        return True

    return app_commands.check(check)


def permission(level: Permission) -> Callable[[Command], Command]:
    """Check independent Discord roles or campaign membership at invocation time."""

    async def check(interaction: discord.Interaction) -> bool:
        member = interaction.user
        if level == "any":
            return True
        if level == "gm":
            if not can_review(interaction.guild_id, roles(member)):
                raise AccessDenied("GM access required.")
        elif level == "admin":
            if not isinstance(member, discord.Member) or not member.guild_permissions.administrator:
                raise AccessDenied("This command requires Discord administrator permission.")
        elif level == "player":
            async with async_session_maker() as session:
                player = await PlayerService.get_by_discord_id(session, member.id)
            if player is None:
                raise AccessDenied("Register as a player first with /register player.")
        else:
            raise ValueError(f"Unknown permission: {level}")
        return True

    return app_commands.check(check)
