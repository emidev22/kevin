"""Player registration use case."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.services.cohort_service import CohortService
from src.services.player_service import PlayerService

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession

    from src.models.player import Player


async def register_player(
    session: AsyncSession,
    discord_id: int,
    player_name: str,
) -> Player | None:
    """Register a Discord user to Vanguard; return None if already registered."""
    existing_player = await PlayerService.get_by_discord_id(session, discord_id)
    if existing_player is not None:
        return None

    cohort = await CohortService.get_default_cohort(session)
    if cohort is None:
        raise RuntimeError("Default Vanguard cohort is missing.")

    return await PlayerService.create_player(
        session,
        discord_id=discord_id,
        player_name=player_name,
        cohort_id=cohort.id,
    )
