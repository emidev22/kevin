"""Reusable database-backed Discord autocomplete helpers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from discord import Interaction, app_commands

from src.application.campaign_access import is_campaign_guild

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession

DatabaseAutocompleteQuery = Callable[["AsyncSession", str], Awaitable[list[str]]]


def autocomplete_from(
    query: DatabaseAutocompleteQuery,
) -> Callable[[Interaction, str], Awaitable[list[app_commands.Choice[str]]]]:
    """Create an autocomplete callback from a query returning matching option names."""

    async def autocomplete(interaction: Interaction, current: str) -> list[app_commands.Choice[str]]:
        from src.database import async_session_maker

        if not is_campaign_guild(interaction.guild_id):
            return []
        async with async_session_maker() as session:
            matches = await query(session, current)

        return [app_commands.Choice(name=match, value=match) for match in matches if len(match) <= 100][:25]

    return autocomplete
