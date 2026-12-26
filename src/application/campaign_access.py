"""Campaign authorization and per-member transaction locks."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import text

from src.config import settings

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession


def is_campaign_guild(guild_id: int | None) -> bool:
    """Require a configured campaign server and an exact match."""
    return guild_id is not None and guild_id == settings.DISCORD_GUILD_ID


def can_review(guild_id: int | None, role_ids: set[int]) -> bool:
    """Authorize campaign review using configured guild and GM roles."""
    return bool(is_campaign_guild(guild_id) and role_ids.intersection(settings.DISCORD_GM_ROLE_IDS))


def can_act_for(guild_id: int | None, role_ids: set[int], actor_id: int, target_id: int) -> bool:
    """Allow self-service or GM delegation for a protected player action."""
    if actor_id == target_id:
        return is_campaign_guild(guild_id)
    return can_review(guild_id, role_ids)


async def lock_member(session: AsyncSession, discord_id: int) -> None:
    """Serialize transactions affecting a campaign member."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:member)"), {"member": discord_id})
