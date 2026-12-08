"""Campaign authorization and per-member transaction locks."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import text

from src.config import settings

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession


def can_review(guild_id: int | None, role_ids: set[int]) -> bool:
    """Authorize campaign review using configured guild and GM roles."""
    return bool(
        guild_id and guild_id == settings.DISCORD_GUILD_ID and role_ids.intersection(settings.DISCORD_GM_ROLE_IDS)
    )


async def lock_member(session: AsyncSession, discord_id: int) -> None:
    """Serialize transactions affecting a campaign member."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:member)"), {"member": discord_id})
